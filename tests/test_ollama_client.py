from unittest.mock import MagicMock

import requests

from odoo.tests import BaseCase, tagged

from odoo.addons.rag_pdf_chat.services.ollama_client import OllamaClient, OllamaError


def make_response(status=200, payload=None, text=""):
    response = MagicMock()
    response.status_code = status
    response.text = text
    if payload is None:
        response.json.side_effect = ValueError("no json")
    else:
        response.json.return_value = payload
    return response


@tagged('post_install', '-at_install', 'rag_pdf_chat')
class TestOllamaClient(BaseCase):
    """The HTTP session is mocked: these tests never touch the network."""

    def setUp(self):
        super().setUp()
        self.session = MagicMock()
        self.client = OllamaClient("http://ollama.test:11434/", timeout=5, batch_size=2, session=self.session)

    def test_base_url_is_normalized(self):
        self.assertEqual(self.client.base_url, "http://ollama.test:11434")

    def test_list_models(self):
        self.session.request.return_value = make_response(
            payload={'models': [{'name': 'llama3.2:3b'}, {'name': 'nomic-embed-text:latest'}]})
        self.assertEqual(self.client.list_models(), ['llama3.2:3b', 'nomic-embed-text:latest'])
        self.session.request.assert_called_once_with(
            'GET', 'http://ollama.test:11434/api/tags', json=None, timeout=5)

    def test_embed_in_batches(self):
        self.session.request.side_effect = lambda method, url, json, timeout: make_response(
            payload={'embeddings': [[float(len(text))] for text in json['input']]})
        vectors = self.client.embed(['a', 'bb', 'ccc', 'dddd', 'eeeee'], model='nomic-embed-text')

        self.assertEqual(vectors, [[1.0], [2.0], [3.0], [4.0], [5.0]])
        self.assertEqual(self.session.request.call_count, 3)  # 2 + 2 + 1
        method, url = self.session.request.call_args_list[0].args
        self.assertEqual((method, url), ('POST', 'http://ollama.test:11434/api/embed'))
        self.assertEqual(self.session.request.call_args_list[0].kwargs['json'],
                         {'model': 'nomic-embed-text', 'input': ['a', 'bb']})

    def test_embed_single_string(self):
        self.session.request.return_value = make_response(payload={'embeddings': [[0.1, 0.2]]})
        self.assertEqual(self.client.embed('hello', model='m'), [[0.1, 0.2]])

    def test_embed_wrong_number_of_vectors(self):
        self.session.request.return_value = make_response(payload={'embeddings': [[0.1]]})
        with self.assertRaisesRegex(OllamaError, "embedding model"):
            self.client.embed(['a', 'b'], model='llama3.2')

    def test_chat(self):
        self.session.request.return_value = make_response(
            payload={'message': {'role': 'assistant', 'content': '  The answer [1].  '}})
        messages = [{'role': 'user', 'content': 'Question?'}]
        answer = self.client.chat(messages, model='llama3.2:3b', temperature=0.2)

        self.assertEqual(answer, 'The answer [1].')
        payload = self.session.request.call_args.kwargs['json']
        self.assertEqual(payload, {
            'model': 'llama3.2:3b',
            'messages': messages,
            'stream': False,
            'options': {'temperature': 0.2},
        })

    def test_chat_empty_answer(self):
        self.session.request.return_value = make_response(payload={'done': True})
        with self.assertRaises(OllamaError):
            self.client.chat([{'role': 'user', 'content': 'Hi'}], model='m')

    def test_connection_error(self):
        self.session.request.side_effect = requests.exceptions.ConnectionError("refused")
        with self.assertRaisesRegex(OllamaError, "Cannot reach Ollama at http://ollama.test:11434"):
            self.client.list_models()

    def test_timeout(self):
        self.session.request.side_effect = requests.exceptions.Timeout()
        with self.assertRaisesRegex(OllamaError, "5 seconds"):
            self.client.list_models()

    def test_model_not_found(self):
        self.session.request.return_value = make_response(
            status=404, payload={'error': "model 'llama9' not found"})
        with self.assertRaisesRegex(OllamaError, "ollama pull"):
            self.client.chat([{'role': 'user', 'content': 'Hi'}], model='llama9')

    def test_server_error_without_json(self):
        self.session.request.return_value = make_response(status=500, text="Internal Server Error")
        with self.assertRaisesRegex(OllamaError, "500: Internal Server Error"):
            self.client.list_models()
