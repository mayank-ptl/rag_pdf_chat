"""Minimal client for the Ollama REST API.

Only three endpoints are needed for RAG:

* ``GET  /api/tags``  - list the models pulled on the server (health check)
* ``POST /api/embed`` - turn texts into embedding vectors
* ``POST /api/chat``  - generate an answer from a list of chat messages

API reference: https://github.com/ollama/ollama/blob/main/docs/api.md
"""

import logging

import requests

_logger = logging.getLogger(__name__)

DEFAULT_URL = "http://localhost:11434"


class OllamaError(Exception):
    """Raised for any problem talking to Ollama, with a human-readable message."""


class OllamaClient:
    """Thin wrapper around ``requests`` for the Ollama HTTP API.

    :param str base_url: e.g. ``http://localhost:11434``
    :param int timeout: seconds to wait for a response; generation on a CPU
        can be slow, so keep this generous
    :param int batch_size: number of texts sent per ``/api/embed`` call
    """

    def __init__(self, base_url=DEFAULT_URL, timeout=120, batch_size=16, session=None):
        self.base_url = (base_url or DEFAULT_URL).rstrip("/")
        self.timeout = timeout
        self.batch_size = max(1, int(batch_size))
        self.session = session or requests.Session()

    # ------------------------------------------------------------------
    # Low level
    # ------------------------------------------------------------------
    def _request(self, method, path, payload=None):
        url = f"{self.base_url}{path}"
        try:
            response = self.session.request(method, url, json=payload, timeout=self.timeout)
        except requests.exceptions.ConnectionError as exc:
            raise OllamaError(
                f"Cannot reach Ollama at {self.base_url}. Is the server running "
                f"(`systemctl status ollama`) and reachable from the Odoo server?"
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise OllamaError(
                f"Ollama did not answer within {self.timeout} seconds. "
                f"Try a smaller model or increase the timeout in the settings."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise OllamaError(f"Request to Ollama failed: {exc}") from exc

        if response.status_code >= 400:
            try:
                detail = response.json().get("error") or response.text
            except ValueError:
                detail = response.text
            if response.status_code == 404 and "not found" in (detail or "").lower():
                detail += " - pull it first with `ollama pull <model>`."
            raise OllamaError(f"Ollama error {response.status_code}: {detail}")

        try:
            return response.json()
        except ValueError as exc:
            raise OllamaError("Ollama returned an invalid JSON response.") from exc

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def list_models(self):
        """Return the names of the models available on the server."""
        data = self._request("GET", "/api/tags")
        return [model.get("name") for model in data.get("models", [])]

    def embed(self, texts, model):
        """Embed a list of texts.

        :param list[str] texts: texts to embed
        :param str model: embedding model, e.g. ``nomic-embed-text``
        :return: one vector (list of floats) per input text, in the same order
        """
        if isinstance(texts, str):
            texts = [texts]
        vectors = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            data = self._request("POST", "/api/embed", {"model": model, "input": batch})
            embeddings = data.get("embeddings")
            if not embeddings or len(embeddings) != len(batch):
                raise OllamaError(
                    f"Model '{model}' returned {len(embeddings or [])} embeddings "
                    f"for {len(batch)} texts. Is it an embedding model?"
                )
            vectors.extend(embeddings)
        return vectors

    def chat(self, messages, model, temperature=None, num_ctx=None):
        """Generate an answer.

        :param list[dict] messages: ``[{"role": "system"|"user"|"assistant", "content": str}]``
        :param str model: chat model, e.g. ``llama3.2:3b``
        :return: the assistant answer (str)
        """
        options = {}
        if temperature is not None:
            options["temperature"] = temperature
        if num_ctx:
            options["num_ctx"] = num_ctx
        payload = {"model": model, "messages": messages, "stream": False}
        if options:
            payload["options"] = options
        data = self._request("POST", "/api/chat", payload)
        content = (data.get("message") or {}).get("content")
        if content is None:
            raise OllamaError("Ollama returned an empty answer.")
        return content.strip()
