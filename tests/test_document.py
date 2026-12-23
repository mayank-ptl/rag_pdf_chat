import json

from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from .common import EMBED_DIM, PAGES_ERP, RagCommon
from .pdf_factory import make_pdf


@tagged('post_install', '-at_install', 'rag_pdf_chat')
class TestDocument(RagCommon):

    def test_name_from_file_name(self):
        document = self.env['rag.document'].create({
            'file': self.pdf_file(PAGES_ERP),
            'file_name': 'handbook.pdf',
        })
        self.assertEqual(document.name, 'handbook')
        self.assertEqual(document.state, 'draft')
        self.assertEqual(document.user_id, self.env.user)

    def test_extract_pages(self):
        document = self.create_document(PAGES_ERP)
        pages = document._extract_pdf_pages()
        self.assertEqual(len(pages), 2)
        self.assertIn('open source ERP', pages[0])
        self.assertIn('vacation days', pages[1])

    def test_process_document(self):
        document = self.create_document(PAGES_ERP)
        document.action_process()

        self.assertEqual(document.state, 'ready')
        self.assertFalse(document.error_message)
        self.assertEqual(document.page_count, 2)
        self.assertEqual(document.embed_model, 'fake-embed')
        self.assertTrue(document.processed_date)
        self.assertEqual(document.chunk_count, 2)  # one short page = one chunk

        chunks = document.chunk_ids.sorted('sequence')
        self.assertEqual(chunks.mapped('page'), [1, 2])
        self.assertEqual(chunks.mapped('sequence'), [1, 2])
        self.assertIn('invoicing', chunks[0].content)
        self.assertEqual(chunks[0].embed_model, 'fake-embed')
        self.assertEqual(len(json.loads(chunks[0].embedding)), EMBED_DIM)

        # all chunks were embedded in one call, with the configured model
        self.assertEqual(len(self.fake_client.embed_calls), 1)
        self.assertEqual(self.fake_client.embed_calls[0]['model'], 'fake-embed')
        self.assertEqual(len(self.fake_client.embed_calls[0]['texts']), 2)

    def test_chunk_size_setting_is_used(self):
        self.env['ir.config_parameter'].sudo().set_int('rag_pdf_chat.chunk_size', 40)
        self.env['ir.config_parameter'].sudo().set_int('rag_pdf_chat.chunk_overlap', 0)
        document = self.create_document(PAGES_ERP, process=True)
        self.assertGreater(document.chunk_count, 2)
        for chunk in document.chunk_ids:
            self.assertLessEqual(len(chunk.content), 40)

    def test_reindex_replaces_chunks(self):
        document = self.create_document(PAGES_ERP, process=True)
        old_chunks = document.chunk_ids
        document.action_process()
        self.assertEqual(document.chunk_count, 2)
        self.assertFalse(old_chunks.exists())

    def test_invalid_file(self):
        document = self.env['rag.document'].create({
            'name': 'Not a PDF',
            'file': BinaryBytes(b'Hello, I am a text file'),
            'file_name': 'notes.txt',
        })
        document.action_process()
        self.assertEqual(document.state, 'error')
        self.assertIn('not a valid PDF', document.error_message)
        self.assertFalse(document.chunk_ids)

    def test_pdf_without_text(self):
        document = self.create_document(["", ""], name="Scanned")
        document.action_process()
        self.assertEqual(document.state, 'error')
        self.assertIn('No text could be extracted', document.error_message)

    def test_ollama_down(self):
        self.fake_client.error = self.ollama_down()
        document = self.create_document(PAGES_ERP)
        action = document.action_process()

        self.assertEqual(document.state, 'error')
        self.assertIn('Cannot reach Ollama', document.error_message)
        self.assertFalse(document.chunk_ids)
        self.assertEqual(action['params']['type'], 'danger')

    def test_one_failure_does_not_block_others(self):
        good = self.create_document(PAGES_ERP, name="Good")
        bad = self.create_document(["", ""], name="Bad")
        (good | bad).action_process()
        self.assertEqual(good.state, 'ready')
        self.assertEqual(bad.state, 'error')

    def test_new_file_invalidates_index(self):
        document = self.create_document(PAGES_ERP, process=True)
        document.write({'file': BinaryBytes(make_pdf(["A brand new text."]))})
        self.assertEqual(document.state, 'draft')
        self.assertFalse(document.chunk_ids)

    def test_queue_and_cron(self):
        document = self.create_document(PAGES_ERP)
        document.action_queue()
        self.assertEqual(document.state, 'queued')

        self.env['rag.document']._cron_process_queued()
        self.assertEqual(document.state, 'ready')
        self.assertEqual(document.chunk_count, 2)

    def test_reset_to_draft(self):
        document = self.create_document(PAGES_ERP, process=True)
        document.action_reset_to_draft()
        self.assertEqual(document.state, 'draft')
        self.assertFalse(document.chunk_ids)
        self.assertFalse(document.embed_model)

    def test_delete_document_deletes_chunks(self):
        document = self.create_document(PAGES_ERP, process=True)
        chunks = document.chunk_ids
        document.unlink()
        self.assertFalse(chunks.exists())

    def test_start_chat_from_document(self):
        document = self.create_document(PAGES_ERP, process=True)
        action = document.action_start_chat()
        self.assertEqual(action['tag'], 'rag_pdf_chat.chat')
        chat = self.env['rag.chat'].browse(action['params']['chat_id'])
        self.assertEqual(chat.document_ids, document)
