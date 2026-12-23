"""Framework-independent building blocks of the RAG pipeline.

Nothing in this package imports Odoo, so every piece can be read, reused and
unit-tested on its own:

* :mod:`.text_splitter` - cut long text into overlapping chunks
* :mod:`.vector_utils`  - cosine similarity and top-k ranking
* :mod:`.ollama_client` - a tiny HTTP client for the Ollama REST API
"""

from .ollama_client import OllamaClient, OllamaError
from .text_splitter import split_text
from .vector_utils import cosine_similarity, top_k
