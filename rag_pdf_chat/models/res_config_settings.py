from odoo import fields, models
from odoo.exceptions import UserError

from ..services import OllamaClient, OllamaError
from .rag_config import config_default


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    rag_ollama_url = fields.Char(
        string="Ollama URL", config_parameter='rag_pdf_chat.ollama_url',
        default=config_default('ollama_url'),
        help="Base URL of the Ollama server, e.g. http://localhost:11434",
    )
    rag_chat_model = fields.Char(
        string="Chat Model", config_parameter='rag_pdf_chat.chat_model',
        default=config_default('chat_model'),
        help="Model that writes the answers (ollama pull <model>), e.g. llama3.2:3b, mistral, qwen2.5",
    )
    rag_embed_model = fields.Char(
        string="Embedding Model", config_parameter='rag_pdf_chat.embed_model',
        default=config_default('embed_model'),
        help="Model that turns text into vectors, e.g. nomic-embed-text, mxbai-embed-large. "
             "Changing it requires reprocessing the documents.",
    )
    rag_chunk_size = fields.Integer(
        string="Chunk Size", config_parameter='rag_pdf_chat.chunk_size',
        default=config_default('chunk_size'),
        help="Maximum number of characters per chunk.",
    )
    rag_chunk_overlap = fields.Integer(
        string="Chunk Overlap", config_parameter='rag_pdf_chat.chunk_overlap',
        default=config_default('chunk_overlap'),
        help="Characters repeated between two consecutive chunks.",
    )
    rag_top_k = fields.Integer(
        string="Chunks per Answer", config_parameter='rag_pdf_chat.top_k',
        default=config_default('top_k'),
        help="Number of chunks sent to the LLM as context (top-k).",
    )
    rag_min_score = fields.Float(
        string="Minimum Similarity", config_parameter='rag_pdf_chat.min_score',
        default=config_default('min_score'),
        help="Chunks with a cosine similarity below this value are ignored (0 - 1).",
    )
    rag_temperature = fields.Float(
        string="Temperature", config_parameter='rag_pdf_chat.temperature',
        default=config_default('temperature'),
        help="0 = factual and deterministic, 1 = creative.",
    )
    rag_history_size = fields.Integer(
        string="Conversation Memory", config_parameter='rag_pdf_chat.history_size',
        default=config_default('history_size'),
        help="Number of previous messages sent to the LLM for follow-up questions.",
    )
    rag_timeout = fields.Integer(
        string="Timeout (s)", config_parameter='rag_pdf_chat.timeout',
        default=config_default('timeout'),
        help="Seconds to wait for Ollama before giving up.",
    )

    def set_values(self):
        for settings in self:
            if settings.rag_chunk_size <= 0:
                raise UserError(self.env._("The chunk size must be a positive number."))
            if not 0 <= settings.rag_chunk_overlap < settings.rag_chunk_size:
                raise UserError(self.env._(
                    "The chunk overlap must be between 0 and the chunk size."))
            if not 0.0 <= settings.rag_min_score <= 1.0:
                raise UserError(self.env._("The minimum similarity must be between 0 and 1."))
        return super().set_values()

    def action_rag_test_connection(self):
        """Check that Ollama answers and that both models are pulled."""
        self.ensure_one()
        client = OllamaClient(
            base_url=self.rag_ollama_url or config_default('ollama_url'),
            timeout=min(self.rag_timeout or 10, 10),
        )
        try:
            available = client.list_models()
        except OllamaError as exc:
            return self._rag_notify(self.env._("Connection failed"), str(exc), 'danger')

        def is_available(model):
            # "llama3.2" matches "llama3.2:latest"
            return any(name == model or name.split(':')[0] == model for name in available)

        missing = [
            model for model in (self.rag_chat_model, self.rag_embed_model)
            if model and not is_available(model)
        ]
        if missing:
            return self._rag_notify(
                self.env._("Connected, but models are missing"),
                self.env._("Run on the Ollama server: %(commands)s",
                           commands=" && ".join(f"ollama pull {m}" for m in missing)),
                'warning',
            )
        return self._rag_notify(
            self.env._("Connection successful"),
            self.env._("Ollama is reachable. Available models: %(models)s",
                       models=", ".join(available) or "-"),
            'success',
        )

    def _rag_notify(self, title, message, notif_type):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': title, 'message': message, 'type': notif_type, 'sticky': False},
        }
