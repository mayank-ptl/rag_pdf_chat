import re
import zlib

from odoo.tests import TransactionCase, new_test_user
from odoo.tools.binary import BinaryBytes

from odoo.addons.rag_pdf_chat.services import OllamaError

from .pdf_factory import make_pdf

EMBED_DIM = 256


def fake_embedding(text, dim=EMBED_DIM):
    """Deterministic "bag of words" embedding.

    Every word increments one dimension (chosen by a stable hash), so texts
    that share words get similar vectors - just like a real embedding model,
    but instantaneous and without any server.
    """
    vector = [0.0] * dim
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if len(word) > 2:  # ignore tiny words ("a", "is", "of", ...)
            vector[zlib.crc32(word.encode()) % dim] += 1.0
    return vector


class FakeOllamaClient:
    """Drop-in replacement for :class:`OllamaClient` that records its calls."""

    def __init__(self, answer="This is the answer [1]."):
        self.answer = answer
        self.error = None  # set to an OllamaError to simulate a failure
        self.embed_calls = []
        self.chat_calls = []

    def embed(self, texts, model):
        if self.error:
            raise self.error
        self.embed_calls.append({'texts': list(texts), 'model': model})
        return [fake_embedding(text) for text in texts]

    def chat(self, messages, model, temperature=None, num_ctx=None):
        if self.error:
            raise self.error
        self.chat_calls.append({'messages': messages, 'model': model, 'temperature': temperature})
        return self.answer

    def list_models(self):
        return ['fake-chat:latest', 'fake-embed:latest']


PAGES_ERP = [
    "Odoo is an open source ERP platform.\nThe invoicing application creates customer invoices and vendor bills.",
    "Holiday policy: employees get twenty vacation days per year.\nUnused vacation days expire in March.",
]
PAGES_KITCHEN = [
    "Pasta recipe: boil the spaghetti in salted water for nine minutes.\nAdd tomato sauce and basil.",
]


class RagCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ICP = cls.env['ir.config_parameter'].sudo()
        ICP.set_str('rag_pdf_chat.ollama_url', 'http://ollama.test:11434')
        ICP.set_str('rag_pdf_chat.chat_model', 'fake-chat')
        ICP.set_str('rag_pdf_chat.embed_model', 'fake-embed')
        ICP.set_int('rag_pdf_chat.chunk_size', 1000)
        ICP.set_int('rag_pdf_chat.chunk_overlap', 100)
        ICP.set_int('rag_pdf_chat.top_k', 3)
        ICP.set_float('rag_pdf_chat.min_score', 0.1)
        ICP.set_int('rag_pdf_chat.history_size', 6)

        cls.user_a = new_test_user(cls.env, login='rag_user_a', groups='rag_pdf_chat.group_rag_user')
        cls.user_b = new_test_user(cls.env, login='rag_user_b', groups='rag_pdf_chat.group_rag_user')
        cls.manager = new_test_user(cls.env, login='rag_manager', groups='rag_pdf_chat.group_rag_manager')

    def setUp(self):
        super().setUp()
        self.fake_client = FakeOllamaClient()
        # Every model method asking for a client gets the fake one: no network.
        self.patch(type(self.env['rag.config']), '_get_client',
                   lambda _self, config=None: self.fake_client)

    @staticmethod
    def pdf_file(pages):
        return BinaryBytes(make_pdf(pages))

    def create_document(self, pages, name="Test Document", user=None, process=False):
        env = self.env(user=user) if user else self.env
        document = env['rag.document'].create({
            'name': name,
            'file': self.pdf_file(pages),
            'file_name': f"{name}.pdf",
        })
        if process:
            document.action_process()
            self.assertEqual(document.state, 'ready', document.error_message)
        return document

    @staticmethod
    def ollama_down():
        return OllamaError("Cannot reach Ollama at http://ollama.test:11434.")
