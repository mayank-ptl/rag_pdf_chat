from odoo import api, models

from ..services import OllamaClient

# Single source of truth for every setting: (ir.config_parameter key, type, default)
CONFIG_PARAMS = {
    'ollama_url': ('rag_pdf_chat.ollama_url', 'str', 'http://localhost:11434'),
    'chat_model': ('rag_pdf_chat.chat_model', 'str', 'llama3.2:3b'),
    'embed_model': ('rag_pdf_chat.embed_model', 'str', 'nomic-embed-text'),
    'chunk_size': ('rag_pdf_chat.chunk_size', 'int', 1000),
    'chunk_overlap': ('rag_pdf_chat.chunk_overlap', 'int', 150),
    'top_k': ('rag_pdf_chat.top_k', 'int', 4),
    'min_score': ('rag_pdf_chat.min_score', 'float', 0.3),
    'temperature': ('rag_pdf_chat.temperature', 'float', 0.2),
    'history_size': ('rag_pdf_chat.history_size', 'int', 6),
    'timeout': ('rag_pdf_chat.timeout', 'int', 120),
}

# Settings for which 0 or a negative value makes no sense
POSITIVE_PARAMS = {'chunk_size', 'top_k', 'timeout'}


def config_default(key):
    """Default value of a setting, used by the res.config.settings fields."""
    return CONFIG_PARAMS[key][2]


class RagConfig(models.AbstractModel):
    """Read the module settings and build the Ollama client.

    Kept in its own model so that tests can patch ``_get_client`` in a single
    place to replace the real HTTP client with a fake one.
    """
    _name = 'rag.config'
    _description = "RAG Configuration Helper"

    @api.model
    def _get_config(self):
        """Return the settings as a dict, falling back to the defaults."""
        ICP = self.env['ir.config_parameter'].sudo()
        getters = {'str': ICP.get_str, 'int': ICP.get_int, 'float': ICP.get_float}
        config = {}
        for key, (param, type_, default) in CONFIG_PARAMS.items():
            value = getters[type_](param, default)
            if type_ == 'str' and not (value or '').strip():
                value = default  # blank field in the settings
            elif key in POSITIVE_PARAMS and value <= 0:
                value = default  # 0 would break chunking / retrieval
            config[key] = value.strip() if type_ == 'str' else value
        return config

    @api.model
    def _get_client(self, config=None):
        """Return an :class:`OllamaClient` configured from the settings."""
        config = config or self._get_config()
        return OllamaClient(base_url=config['ollama_url'], timeout=config['timeout'])
