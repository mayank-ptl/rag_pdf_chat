from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.rag_pdf_chat.models.rag_chat import NO_CONTEXT_ANSWER, SYSTEM_PROMPT

from .common import PAGES_ERP, PAGES_KITCHEN, RagCommon


@tagged('post_install', '-at_install', 'rag_pdf_chat')
class TestChat(RagCommon):

    def setUp(self):
        super().setUp()
        self.erp_doc = self.create_document(PAGES_ERP, name="Company Handbook", process=True)
        self.kitchen_doc = self.create_document(PAGES_KITCHEN, name="Cookbook", process=True)
        self.chat = self.env['rag.chat'].create({})
        self.config = self.env['rag.config']._get_config()

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------
    def test_retrieve_most_relevant_chunk_first(self):
        hits = self.chat._retrieve("How many vacation days do employees get?", self.fake_client, self.config)
        self.assertTrue(hits)
        best_chunk, best_score = hits[0]
        self.assertEqual(best_chunk.document_id, self.erp_doc)
        self.assertEqual(best_chunk.page, 2)
        scores = [score for _chunk, score in hits]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_retrieve_respects_top_k(self):
        self.config['top_k'] = 1
        self.config['min_score'] = 0.0
        hits = self.chat._retrieve("vacation pasta invoices", self.fake_client, self.config)
        self.assertEqual(len(hits), 1)

    def test_retrieve_only_selected_documents(self):
        self.chat.document_ids = self.kitchen_doc
        self.config['min_score'] = 0.0
        hits = self.chat._retrieve("How many vacation days do employees get?", self.fake_client, self.config)
        self.assertTrue(all(chunk.document_id == self.kitchen_doc for chunk, _score in hits))

    def test_retrieve_ignores_other_embedding_model(self):
        self.config['embed_model'] = 'another-model'
        self.assertEqual(self.chat._retrieve("vacation days", self.fake_client, self.config), [])

    def test_retrieve_ignores_documents_not_ready(self):
        self.erp_doc.action_reset_to_draft()
        hits = self.chat._retrieve("vacation days employees", self.fake_client, self.config)
        self.assertFalse([chunk for chunk, _score in hits if chunk.document_id == self.erp_doc])

    # ------------------------------------------------------------------
    # Prompt
    # ------------------------------------------------------------------
    def test_prompt_contains_context_and_question(self):
        question = "How many vacation days do employees get?"
        self.chat.ask(question)

        messages = self.fake_client.chat_calls[0]['messages']
        self.assertEqual(messages[0], {'role': 'system', 'content': SYSTEM_PROMPT})
        last = messages[-1]
        self.assertEqual(last['role'], 'user')
        self.assertIn("[1] (source: Company Handbook, page 2)", last['content'])
        self.assertIn("twenty vacation days", last['content'])
        self.assertTrue(last['content'].endswith(f"QUESTION: {question}"))
        self.assertEqual(self.fake_client.chat_calls[0]['model'], 'fake-chat')

    def test_history_is_sent_for_follow_up_questions(self):
        self.chat.ask("How many vacation days do employees get?")
        self.chat.ask("When do unused vacation days expire?")

        messages = self.fake_client.chat_calls[1]['messages']
        self.assertEqual([m['role'] for m in messages], ['system', 'user', 'assistant', 'user'])
        self.assertEqual(messages[1]['content'], "How many vacation days do employees get?")
        self.assertEqual(messages[2]['content'], self.fake_client.answer)

    def test_history_size_zero(self):
        self.env['ir.config_parameter'].sudo().set_int('rag_pdf_chat.history_size', 0)
        self.chat.ask("How many vacation days do employees get?")
        self.chat.ask("When do unused vacation days expire?")
        self.assertEqual(len(self.fake_client.chat_calls[1]['messages']), 2)

    # ------------------------------------------------------------------
    # ask()
    # ------------------------------------------------------------------
    def test_ask_stores_messages_with_sources(self):
        result = self.chat.ask("  How many vacation days do employees get?  ")

        self.assertEqual(result['role'], 'assistant')
        self.assertEqual(result['content'], "This is the answer [1].")
        self.assertTrue(result['sources'])
        source = result['sources'][0]
        self.assertEqual(source['index'], 1)
        self.assertEqual(source['document'], "Company Handbook")
        self.assertEqual(source['page'], 2)
        self.assertGreater(source['score'], 0)

        messages = self.chat.message_ids.sorted('id')
        self.assertEqual(messages.mapped('role'), ['user', 'assistant'])
        self.assertEqual(messages[0].content, "How many vacation days do employees get?")
        self.assertTrue(messages[1].source_chunk_ids)
        self.assertEqual(self.chat.message_count, 2)
        self.assertTrue(self.chat.last_message_date)

    def test_chat_is_named_after_first_question(self):
        self.chat.ask("How many vacation days do employees get?")
        self.assertEqual(self.chat.name, "How many vacation days do employees get?")
        self.chat.ask("Another question about invoices?")
        self.assertEqual(self.chat.name, "How many vacation days do employees get?")

    def test_long_question_name_is_truncated(self):
        self.chat.ask("vacation " * 20)
        self.assertEqual(len(self.chat.name), 60)
        self.assertTrue(self.chat.name.endswith("..."))

    def test_no_relevant_context(self):
        self.env['ir.config_parameter'].sudo().set_float('rag_pdf_chat.min_score', 0.99)
        result = self.chat.ask("Who won the football world cup?")
        self.assertEqual(result['content'], NO_CONTEXT_ANSWER)
        self.assertEqual(result['sources'], [])
        self.assertFalse(self.fake_client.chat_calls, "The LLM must not be called without context")

    def test_selected_documents_not_ready(self):
        self.chat.document_ids = self.erp_doc
        self.erp_doc.action_reset_to_draft()
        result = self.chat.ask("How many vacation days do employees get?")
        self.assertEqual(result['content'], NO_CONTEXT_ANSWER)

    def test_empty_question(self):
        with self.assertRaises(UserError):
            self.chat.ask("   ")

    def test_ollama_error_saves_nothing(self):
        self.fake_client.error = self.ollama_down()
        with self.assertRaisesRegex(UserError, "Cannot reach Ollama"):
            self.chat.ask("How many vacation days?")
        self.assertFalse(self.chat.message_ids)

    # ------------------------------------------------------------------
    # UI helpers
    # ------------------------------------------------------------------
    def test_get_chat_data(self):
        self.chat.ask("How many vacation days do employees get?")
        data = self.chat.get_chat_data()
        self.assertEqual(data['id'], self.chat.id)
        self.assertTrue(data['all_documents'])
        self.assertLessEqual({self.erp_doc.id, self.kitchen_doc.id}, {d['id'] for d in data['documents']})
        self.assertEqual([m['role'] for m in data['messages']], ['user', 'assistant'])

    def test_create_new_chat_and_list(self):
        new_chat = self.env['rag.chat'].create_new_chat()
        chat_ids = [chat['id'] for chat in self.env['rag.chat'].get_chat_list()]
        self.assertIn(new_chat['id'], chat_ids)
        self.assertIn(self.chat.id, chat_ids)

    def test_open_chat_action(self):
        action = self.chat.action_open_chat()
        self.assertEqual(action['tag'], 'rag_pdf_chat.chat')
        self.assertEqual(action['params'], {'chat_id': self.chat.id})

    def test_clear_messages(self):
        self.chat.ask("How many vacation days do employees get?")
        self.chat.action_clear_messages()
        self.assertFalse(self.chat.message_ids)
