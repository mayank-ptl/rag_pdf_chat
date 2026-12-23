import json
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class RagChunk(models.Model):
    """A piece of a document together with its embedding vector.

    The embedding is stored as a JSON array in a plain text column so the
    module runs on any PostgreSQL. See docs/ARCHITECTURE.md for the pgvector
    alternative.
    """
    _name = 'rag.chunk'
    _description = "RAG Document Chunk"
    _order = 'document_id, sequence, id'

    document_id = fields.Many2one(
        'rag.document', required=True, ondelete='cascade', index=True,
    )
    sequence = fields.Integer(default=1)
    page = fields.Integer(help="Page of the PDF the chunk comes from (1-based).")
    content = fields.Text(required=True)
    char_count = fields.Integer(compute='_compute_char_count', store=True)
    embedding = fields.Text(help="Embedding vector, JSON encoded.")
    embed_model = fields.Char(string="Embedding Model", index=True)

    @api.depends('document_id.name', 'page', 'sequence')
    def _compute_display_name(self):
        for chunk in self:
            chunk.display_name = f"{chunk.document_id.name} - p.{chunk.page} #{chunk.sequence}"

    @api.depends('content')
    def _compute_char_count(self):
        for chunk in self:
            chunk.char_count = len(chunk.content or '')

    def _get_vector(self):
        """Decode the stored embedding; returns ``None`` when it is invalid."""
        self.ensure_one()
        if not self.embedding:
            return None
        try:
            return json.loads(self.embedding)
        except ValueError:
            _logger.warning("RAG PDF Chat: chunk %s has an invalid embedding", self.id)
            return None
