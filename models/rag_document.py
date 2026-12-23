import io
import json
import logging
import time

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.pdf import PdfFileReader

from ..services import OllamaError, split_text

_logger = logging.getLogger(__name__)


class RagDocument(models.Model):
    """A PDF uploaded to the knowledge base.

    Ingestion pipeline (``action_process``)::

        PDF --extract--> text per page --split--> chunks --embed--> vectors
                                                                 |
                                         rag.chunk rows  <--+
    """
    _name = 'rag.document'
    _description = "RAG Document"
    _inherit = ['mail.thread']
    _order = 'create_date desc, id desc'

    name = fields.Char(required=True, tracking=True)
    description = fields.Text()
    active = fields.Boolean(default=True)
    user_id = fields.Many2one(
        'res.users', string="Uploaded By", default=lambda self: self.env.user,
        required=True, index=True,
    )
    file = fields.Binary(string="PDF File", attachment=True, required=True)
    file_name = fields.Char()
    state = fields.Selection(
        [
            ('draft', "Draft"),
            ('queued', "Queued"),
            ('ready', "Ready"),
            ('error', "Error"),
        ],
        default='draft', required=True, tracking=True, index=True,
        help="Draft: uploaded, not indexed yet.\n"
             "Queued: will be indexed by the scheduled action.\n"
             "Ready: indexed, can be used in chats.\n"
             "Error: indexing failed, see the error message.",
    )
    error_message = fields.Text(readonly=True)
    chunk_ids = fields.One2many('rag.chunk', 'document_id', string="Chunks", readonly=True)
    chunk_count = fields.Integer(compute='_compute_chunk_count', store=True)
    page_count = fields.Integer(readonly=True)
    char_count = fields.Integer(string="Characters", readonly=True)
    embed_model = fields.Char(string="Embedding Model", readonly=True)
    processed_date = fields.Datetime(string="Indexed On", readonly=True)
    processing_time = fields.Float(string="Indexing Time (s)", readonly=True, digits=(16, 2))

    @api.depends('chunk_ids')
    def _compute_chunk_count(self):
        counts = {
            document.id: count
            for document, count in self.env['rag.chunk']._read_group(
                [('document_id', 'in', self.ids)], ['document_id'], ['__count'])
        }
        for document in self:
            document.chunk_count = counts.get(document.id, 0)

    @api.onchange('file_name')
    def _onchange_file_name(self):
        if self.file_name and not self.name:
            self.name = self.file_name.rsplit('.', 1)[0]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') and vals.get('file_name'):
                vals['name'] = vals['file_name'].rsplit('.', 1)[0]
        return super().create(vals_list)

    def write(self, vals):
        # A new file invalidates the index
        if 'file' in vals and 'state' not in vals:
            vals['state'] = 'draft'
        res = super().write(vals)
        if 'file' in vals:
            self.chunk_ids.sudo().unlink()
        return res

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_process(self):
        """Index the documents now (button "Index now")."""
        self.check_access('write')
        failed = self._process_documents()
        if len(self) == 1 and failed:
            return self._notify(self.env._("Indexing failed"), self.error_message, 'danger', reload=True)
        if failed:
            return self._notify(
                self.env._("Indexing finished with errors"),
                self.env._("%(count)s document(s) failed, see their error message.", count=len(failed)),
                'warning',
                reload=True,
            )
        return self._notify(
            self.env._("Indexing done"),
            self.env._("%(chunks)s chunks created.", chunks=sum(self.mapped('chunk_count'))),
            'success',
            reload=True,
        )

    def action_queue(self):
        """Index in background with the scheduled action (large PDFs)."""
        self.check_access('write')
        self.write({'state': 'queued', 'error_message': False})
        self.env.ref('rag_pdf_chat.ir_cron_rag_process_documents')._trigger()

    def action_reset_to_draft(self):
        self.check_access('write')
        self.chunk_ids.sudo().unlink()
        self.write({
            'state': 'draft', 'error_message': False, 'page_count': 0, 'char_count': 0,
            'embed_model': False, 'processed_date': False, 'processing_time': 0.0,
        })

    def action_view_chunks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Chunks of %(name)s", name=self.name),
            'res_model': 'rag.chunk',
            'view_mode': 'list,form',
            'domain': [('document_id', '=', self.id)],
        }

    def action_start_chat(self):
        """Open a new chat restricted to these documents."""
        chat = self.env['rag.chat'].create({
            'name': self.env._("Chat about %(name)s", name=", ".join(self.mapped('name')))[:80],
            'document_ids': [fields.Command.set(self.filtered(lambda d: d.state == 'ready').ids)],
        })
        return chat.action_open_chat()

    @api.model
    def _cron_process_queued(self, limit=10):
        documents = self.search([('state', '=', 'queued')], limit=limit, order='create_date')
        _logger.info("RAG PDF Chat: indexing %s queued document(s)", len(documents))
        documents._process_documents()

    # ------------------------------------------------------------------
    # Pipeline
    # ------------------------------------------------------------------
    def _process_documents(self):
        """Run the pipeline on each document; never raises for one bad PDF.

        :return: recordset of the documents that failed
        """
        failed = self.browse()
        config = self.env['rag.config']._get_config()
        client = self.env['rag.config']._get_client(config)
        for document in self:
            start = time.monotonic()
            try:
                document._index(client, config)
            except (OllamaError, UserError, ValueError) as exc:
                _logger.warning("RAG PDF Chat: indexing of document %s failed: %s", document.id, exc)
                document.chunk_ids.sudo().unlink()
                document.write({'state': 'error', 'error_message': str(exc)})
                failed |= document
            else:
                document.processing_time = time.monotonic() - start
        return failed

    def _index(self, client, config):
        self.ensure_one()
        pages = self._extract_pdf_pages()
        chunk_vals = self._split_pages(pages, config['chunk_size'], config['chunk_overlap'])
        if not chunk_vals:
            raise UserError(self.env._(
                "No text could be extracted from this PDF. It is probably a scanned "
                "document (images only); OCR is not supported yet."))

        vectors = client.embed([vals['content'] for vals in chunk_vals], config['embed_model'])
        for vals, vector in zip(chunk_vals, vectors):
            vals.update({
                'document_id': self.id,
                'embedding': json.dumps(vector),
                'embed_model': config['embed_model'],
            })

        # Chunks are technical data: written as superuser once access to the
        # document itself has been checked.
        self.chunk_ids.sudo().unlink()
        self.env['rag.chunk'].sudo().create(chunk_vals)
        self.write({
            'state': 'ready',
            'error_message': False,
            'page_count': len(pages),
            'char_count': sum(len(text) for text in pages),
            'embed_model': config['embed_model'],
            'processed_date': fields.Datetime.now(),
        })

    def _extract_pdf_pages(self):
        """Return the text of each page of the PDF (list index = page - 1)."""
        self.ensure_one()
        if not self.file:
            raise UserError(self.env._("Please upload a PDF file first."))
        # Odoo 20: a Binary field holds a BinaryValue; .content is the raw bytes
        data = self.file.content
        if b'%PDF' not in data[:1024]:
            raise UserError(self.env._("The file %(name)s is not a valid PDF.",
                                       name=self.file_name or self.name))
        try:
            reader = PdfFileReader(io.BytesIO(data), strict=False)
            if reader.is_encrypted:
                # many "protected" PDFs only have an owner password
                reader.decrypt('')
            return [(page.extract_text() or '') for page in reader.pages]
        except Exception as exc:  # noqa: BLE001 - PDF libraries raise many types
            raise UserError(self.env._("Could not read the PDF: %(error)s", error=exc)) from exc

    @api.model
    def _split_pages(self, pages, chunk_size, chunk_overlap):
        """Split every page separately so each chunk knows its page number."""
        chunk_vals = []
        for page_number, text in enumerate(pages, start=1):
            for content in split_text(text, chunk_size, chunk_overlap):
                chunk_vals.append({
                    'sequence': len(chunk_vals) + 1,
                    'page': page_number,
                    'content': content,
                })
        return chunk_vals

    def _notify(self, title, message, notif_type, reload=False):
        params = {'title': title, 'message': message, 'type': notif_type, 'sticky': notif_type == 'danger'}
        if reload:
            params['next'] = {'type': 'ir.actions.client', 'tag': 'soft_reload'}
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': params}
