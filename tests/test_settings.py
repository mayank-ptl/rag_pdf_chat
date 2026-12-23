from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.rag_pdf_chat.models.rag_config import CONFIG_PARAMS
from odoo.addons.rag_pdf_chat.services import OllamaClient, OllamaError

from .common import RagCommon


@tagged('post_install', '-at_install', 'rag_pdf_chat')
class TestSettings(RagCommon):

    def test_config_values(self):
        config = self.env['rag.config']._get_config()
        self.assertEqual(config['ollama_url'], 'http://ollama.test:11434')
        self.assertEqual(config['chat_model'], 'fake-chat')
        self.assertEqual(config['top_k'], 3)
        self.assertAlmostEqual(config['min_score'], 0.1)

    def test_config_defaults(self):
        self.env['ir.config_parameter'].sudo().search([('key', 'like', 'rag_pdf_chat.%')]).unlink()
        config = self.env['rag.config']._get_config()
        for key, (_param, _type, default) in CONFIG_PARAMS.items():
            self.assertEqual(config[key], default, key)

    def test_invalid_values_fall_back_to_defaults(self):
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_str('rag_pdf_chat.chat_model', '   ')
        ICP.set_int('rag_pdf_chat.chunk_size', 0)
        config = self.env['rag.config']._get_config()
        self.assertEqual(config['chat_model'], CONFIG_PARAMS['chat_model'][2])
        self.assertEqual(config['chunk_size'], CONFIG_PARAMS['chunk_size'][2])

    def test_settings_are_saved(self):
        settings = self.env['res.config.settings'].create({
            'rag_chat_model': 'mistral',
            'rag_top_k': 6,
            'rag_min_score': 0.25,
        })
        settings.execute()
        config = self.env['rag.config']._get_config()
        self.assertEqual(config['chat_model'], 'mistral')
        self.assertEqual(config['top_k'], 6)
        self.assertAlmostEqual(config['min_score'], 0.25)

    def test_settings_validation(self):
        with self.assertRaises(UserError):
            self.env['res.config.settings'].create({
                'rag_chunk_size': 100, 'rag_chunk_overlap': 100,
            }).execute()
        with self.assertRaises(UserError):
            self.env['res.config.settings'].create({'rag_min_score': 1.5}).execute()

    def test_connection_success(self):
        settings = self.env['res.config.settings'].create({
            'rag_chat_model': 'llama3.2:3b',
            'rag_embed_model': 'nomic-embed-text',
        })
        with patch.object(OllamaClient, 'list_models',
                          return_value=['llama3.2:3b', 'nomic-embed-text:latest']):
            action = settings.action_rag_test_connection()
        self.assertEqual(action['params']['type'], 'success')

    def test_connection_missing_model(self):
        settings = self.env['res.config.settings'].create({
            'rag_chat_model': 'llama3.2:3b',
            'rag_embed_model': 'nomic-embed-text',
        })
        with patch.object(OllamaClient, 'list_models', return_value=['llama3.2:3b']):
            action = settings.action_rag_test_connection()
        self.assertEqual(action['params']['type'], 'warning')
        self.assertIn('ollama pull nomic-embed-text', action['params']['message'])

    def test_connection_failure(self):
        settings = self.env['res.config.settings'].create({})
        with patch.object(OllamaClient, 'list_models', side_effect=OllamaError("Cannot reach Ollama")):
            action = settings.action_rag_test_connection()
        self.assertEqual(action['params']['type'], 'danger')
