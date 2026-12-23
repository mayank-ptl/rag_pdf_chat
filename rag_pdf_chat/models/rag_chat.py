import logging
import time

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import OllamaError, top_k

_logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a helpful assistant that answers questions about the user's documents.

Rules:
- Answer ONLY with information found in the CONTEXT provided with the question.
- If the context does not contain the answer, say clearly that you could not find it in the documents. Never invent facts.
- Cite the passages you used with their number in square brackets, e.g. [1] or [2][3].
- Be concise and answer in the same language as the question."""

NO_CONTEXT_ANSWER = (
    "I could not find any passage related to your question in the selected documents. "
    "Try rephrasing it, selecting other documents, or lowering the minimum similarity in the settings."
)

DEFAULT_CHAT_NAME = "New Chat"


class RagChat(models.Model):
    """A conversation between a user and their documents."""
    _name = 'rag.chat'
    _description = "RAG Chat"
    _order = 'last_message_date desc, id desc'

    name = fields.Char(required=True, default=lambda self: self.env._(DEFAULT_CHAT_NAME))
    user_id = fields.Many2one(
        'res.users', string="User", default=lambda self: self.env.user,
        required=True, index=True, readonly=True,
    )
    document_ids = fields.Many2many(
        'rag.document', string="Documents", domain=[('state', '=', 'ready')],
        help="Documents used to answer. Leave empty to search all indexed documents.",
    )
    message_ids = fields.One2many('rag.message', 'chat_id', string="Messages")
    message_count = fields.Integer(compute='_compute_message_count')
    last_message_date = fields.Datetime(readonly=True, index=True)

    def _compute_message_count(self):
        counts = {
            chat.id: count
            for chat, count in self.env['rag.message']._read_group(
                [('chat_id', 'in', self.ids)], ['chat_id'], ['__count'])
        }
        for chat in self:
            chat.message_count = counts.get(chat.id, 0)

    # ------------------------------------------------------------------
    # RAG: Retrieval
    # ------------------------------------------------------------------
    def _get_search_documents(self):
        """Documents to search: the selected ones, or all indexed documents."""
        self.ensure_one()
        documents = self.document_ids.filtered(lambda d: d.state == 'ready')
        if not self.document_ids:
            documents = self.env['rag.document'].search([('state', '=', 'ready')])
        return documents

    def _retrieve(self, question, client, config):
        """Return the chunks most similar to ``question``.

        :return: list of ``(chunk record, score)`` sorted by descending score
        """
        self.ensure_one()
        documents = self._get_search_documents()
        if not documents:
            return []
        # Only compare vectors produced by the same embedding model
        chunks = self.env['rag.chunk'].search([
            ('document_id', 'in', documents.ids),
            ('embed_model', '=', config['embed_model']),
        ])
        if not chunks:
            _logger.warning(
                "RAG PDF Chat: no chunk embedded with %s; reindex the documents after "
                "changing the embedding model.", config['embed_model'])
            return []

        query_vector = client.embed([question], config['embed_model'])[0]
        ranked = top_k(
            query_vector,
            ((chunk.id, chunk._get_vector()) for chunk in chunks),
            k=config['top_k'],
            min_score=config['min_score'],
        )
        Chunk = self.env['rag.chunk']
        return [(Chunk.browse(chunk_id), score) for chunk_id, score in ranked]

    # ------------------------------------------------------------------
    # RAG: Augmentation
    # ------------------------------------------------------------------
    def _build_messages(self, question, hits, config):
        """Build the message list sent to the LLM.

        ``[system prompt] + [last N messages of history] + [context + question]``
        """
        self.ensure_one()
        messages = [{'role': 'system', 'content': SYSTEM_PROMPT}]

        history_size = config['history_size']
        if history_size > 0:
            history = self.message_ids.sorted(lambda m: (m.create_date, m.id))[-history_size:]
            messages += [{'role': m.role, 'content': m.content} for m in history]

        context = "\n\n".join(
            f"[{index}] (source: {chunk.document_id.name}, page {chunk.page})\n{chunk.content}"
            for index, (chunk, _score) in enumerate(hits, start=1)
        )
        messages.append({
            'role': 'user',
            'content': f"CONTEXT:\n{context}\n\nQUESTION: {question}",
        })
        return messages

    # ------------------------------------------------------------------
    # RAG: Generation (public API used by the chat UI)
    # ------------------------------------------------------------------
    def ask(self, question):
        """Answer ``question`` and store both messages in the conversation.

        :return: the assistant message, formatted for the UI
        """
        self.ensure_one()
        self.check_access('write')
        question = (question or '').strip()
        if not question:
            raise UserError(self.env._("Please type a question."))

        Config = self.env['rag.config']
        config = Config._get_config()
        client = Config._get_client(config)
        start = time.monotonic()
        try:
            hits = self._retrieve(question, client, config)
            if hits:
                answer = client.chat(
                    self._build_messages(question, hits, config),
                    model=config['chat_model'],
                    temperature=config['temperature'],
                )
            else:
                answer = self.env._(NO_CONTEXT_ANSWER)
        except OllamaError as exc:
            raise UserError(str(exc)) from exc
        elapsed = time.monotonic() - start

        Message = self.env['rag.message']
        Message.create({'chat_id': self.id, 'role': 'user', 'content': question})
        answer_message = Message.create({
            'chat_id': self.id,
            'role': 'assistant',
            'content': answer,
            'response_time': elapsed,
            'source_chunk_ids': [fields.Command.set([chunk.id for chunk, _score in hits])],
            'sources': [
                {
                    'index': index,
                    'chunk_id': chunk.id,
                    'document_id': chunk.document_id.id,
                    'document': chunk.document_id.name,
                    'page': chunk.page,
                    'score': round(score, 4),
                    'excerpt': chunk.content[:300],
                }
                for index, (chunk, score) in enumerate(hits, start=1)
            ],
        })
        values = {'last_message_date': fields.Datetime.now()}
        if self.name == self.env._(DEFAULT_CHAT_NAME):
            values['name'] = question if len(question) <= 60 else question[:57] + "..."
        self.write(values)
        return answer_message._format_for_ui()

    # ------------------------------------------------------------------
    # UI helpers
    # ------------------------------------------------------------------
    def get_chat_data(self):
        """Full conversation for the OWL client action."""
        self.ensure_one()
        return {
            'id': self.id,
            'name': self.name,
            'documents': [{'id': d.id, 'name': d.name} for d in self._get_search_documents()],
            'all_documents': not self.document_ids,
            'messages': [m._format_for_ui() for m in self.message_ids.sorted(lambda m: (m.create_date, m.id))],
        }

    @api.model
    def get_chat_list(self, limit=50):
        """The current user's chats, most recent first, for the sidebar."""
        chats = self.search([('user_id', '=', self.env.uid)], limit=limit)
        return [{'id': chat.id, 'name': chat.name} for chat in chats]

    @api.model
    def create_new_chat(self):
        """Create an empty chat over all indexed documents (sidebar button)."""
        chat = self.create({'last_message_date': fields.Datetime.now()})
        return {'id': chat.id, 'name': chat.name}

    def action_open_chat(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'rag_pdf_chat.chat',
            'name': self.name,
            'params': {'chat_id': self.id},
        }

    def action_clear_messages(self):
        self.message_ids.unlink()
