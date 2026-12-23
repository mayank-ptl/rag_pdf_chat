from odoo import fields, models


class RagMessage(models.Model):
    """One message of a chat: a user question or an assistant answer."""
    _name = 'rag.message'
    _description = "RAG Chat Message"
    _order = 'create_date, id'

    chat_id = fields.Many2one('rag.chat', required=True, ondelete='cascade', index=True)
    user_id = fields.Many2one(related='chat_id.user_id', store=True, index=True)
    role = fields.Selection(
        [('user', "User"), ('assistant', "Assistant")], required=True,
    )
    content = fields.Text(required=True)
    sources = fields.Json(
        help="Retrieved passages used to answer: document, page, similarity score and excerpt.",
    )
    source_chunk_ids = fields.Many2many('rag.chunk', string="Source Chunks")
    response_time = fields.Float(string="Response Time (s)", digits=(16, 2))

    def _format_for_ui(self):
        self.ensure_one()
        return {
            'id': self.id,
            'role': self.role,
            'content': self.content,
            'sources': self.sources or [],
            'response_time': round(self.response_time or 0.0, 2),
            'date': fields.Datetime.to_string(self.create_date),
        }
