from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import PAGES_ERP, RagCommon


@tagged('post_install', '-at_install', 'rag_pdf_chat')
class TestSecurity(RagCommon):

    def test_user_can_index_own_document(self):
        document = self.create_document(PAGES_ERP, user=self.user_a)
        document.action_process()
        self.assertEqual(document.state, 'ready')
        self.assertEqual(document.chunk_count, 2)

    def test_documents_are_shared_but_not_editable(self):
        document = self.create_document(PAGES_ERP, user=self.user_a, process=True)
        document_b = document.with_user(self.user_b)

        self.assertEqual(document_b.name, document.name)  # can read
        self.assertTrue(document_b.chunk_ids.mapped('content'))  # can read the chunks
        with self.assertRaises(AccessError):
            document_b.write({'name': "Hacked"})
        with self.assertRaises(AccessError):
            document_b.action_process()
        with self.assertRaises(AccessError):
            document_b.unlink()

    def test_user_cannot_write_chunks(self):
        document = self.create_document(PAGES_ERP, user=self.user_a, process=True)
        with self.assertRaises(AccessError):
            document.chunk_ids.with_user(self.user_a).write({'content': "changed"})

    def test_manager_can_edit_any_document(self):
        document = self.create_document(PAGES_ERP, user=self.user_a)
        document.with_user(self.manager).write({'name': "Renamed by manager"})
        self.assertEqual(document.name, "Renamed by manager")

    def test_chats_are_private(self):
        self.create_document(PAGES_ERP, user=self.user_a, process=True)
        chat_a = self.env['rag.chat'].with_user(self.user_a).create({})
        chat_a.ask("How many vacation days do employees get?")

        chat_for_b = chat_a.with_user(self.user_b)
        with self.assertRaises(AccessError):
            chat_for_b.read(['name'])
        with self.assertRaises(AccessError):
            chat_for_b.ask("Can I read your chat?")
        with self.assertRaises(AccessError):
            chat_a.message_ids.with_user(self.user_b).read(['content'])

        chats_of_b = self.env['rag.chat'].with_user(self.user_b).get_chat_list()
        self.assertNotIn(chat_a.id, [chat['id'] for chat in chats_of_b])

    def test_user_can_chat(self):
        self.create_document(PAGES_ERP, user=self.user_b, process=True)
        chat = self.env['rag.chat'].with_user(self.user_a).create({})
        result = chat.ask("How many vacation days do employees get?")
        self.assertTrue(result['sources'])
        self.assertEqual(chat.user_id, self.user_a)
