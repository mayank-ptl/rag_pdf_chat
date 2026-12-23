# Testing

The test suite runs **without Ollama** and without any fixture file:

- `FakeOllamaClient` (`tests/common.py`) replaces the HTTP client. Its "embedding" is a deterministic bag of words:
  each word increments one of 256 dimensions, chosen by a stable hash. Texts that share words therefore get
  similar vectors, so retrieval behaves realistically and the tests can assert *which* chunk is retrieved.
- `make_pdf()` (`tests/pdf_factory.py`) writes small but valid PDFs in memory. A PDF is a text format with an
  object table, so no PDF library is needed to write one.

## Running the tests

```bash
# Create a fresh database, install the module and run only its tests
./odoo-bin -c odoo.conf -d rag_test -i rag_pdf_chat \
    --test-tags /rag_pdf_chat --stop-after-init --log-level=test

# On an existing database where the module is already installed
./odoo-bin -c odoo.conf -d rag_test -u rag_pdf_chat \
    --test-tags /rag_pdf_chat --stop-after-init

# A single class or method
./odoo-bin -c odoo.conf -d rag_test --test-tags /rag_pdf_chat:TestChat --stop-after-init
./odoo-bin -c odoo.conf -d rag_test --test-tags /rag_pdf_chat:TestChat.test_history_is_sent_for_follow_up_questions --stop-after-init
```

All tests are tagged `post_install`, `-at_install` and `rag_pdf_chat`.

## What is covered

| File | Type | Covers |
|---|---|---|
| `test_text_splitter.py` | pure Python | chunk size limit, overlap, no lost words, paragraph boundaries, hard cut, invalid parameters, whitespace cleanup |
| `test_vector_utils.py` | pure Python | cosine similarity (identical, orthogonal, opposite, zero vector), top-k ordering, threshold, vectors from another model |
| `test_ollama_client.py` | mocked HTTP | request payloads, batching, `/api/chat` options, connection errors, timeouts, missing model, non-JSON errors |
| `test_document.py` | Odoo | PDF extraction, full indexing, settings used, re-indexing, invalid file, scanned PDF, Ollama down, one bad file among several, new file resets the index, queue + cron, reset, cascade delete |
| `test_chat.py` | Odoo | relevant chunk ranked first, top-k, document filter, embedding-model filter, prompt content, conversation memory, stored messages and sources, automatic chat name, "not found" without calling the LLM, empty question, nothing saved on Ollama errors, UI helpers |
| `test_security.py` | Odoo | users index their own documents, read but not edit others' documents, cannot write chunks, chats are private, managers can edit everything |
| `test_settings.py` | Odoo | defaults, invalid values fall back to defaults, saving settings, validation, connection test (success, missing model, failure) |

The `services/` tests use `BaseCase` and need no database. The services can also be reused outside Odoo.

## Testing against a real Ollama

Automated tests never call a real server. For an end-to-end check:

1. `./scripts/check_ollama.sh` (see [INSTALL_OLLAMA.md](INSTALL_OLLAMA.md)).
2. Upload a PDF you know well, index it, and ask 5 to 10 questions whose answers you know. Check the answers and
   their cited pages.
3. Ask an off-topic question (for example "What is the capital of France?"). The assistant should say it cannot
   find the answer in the documents.
