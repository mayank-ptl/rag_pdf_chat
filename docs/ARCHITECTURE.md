# Architecture

This document explains how RAG PDF Chat implements Retrieval-Augmented Generation (RAG) in Odoo, and why it is
built this way. Read it alongside the code: every section names the file that implements it.

- [1. RAG in five minutes](#1-rag-in-five-minutes)
- [2. Components](#2-components)
- [3. Data model](#3-data-model)
- [4. Indexing pipeline](#4-indexing-pipeline)
- [5. Answering pipeline](#5-answering-pipeline)
- [6. Design decisions](#6-design-decisions)
- [7. Scaling: when to switch to pgvector](#7-scaling-when-to-switch-to-pgvector)
- [8. Security model](#8-security-model)

---

## 1. RAG in five minutes

An LLM only knows what it saw during training. To make it answer questions about **your** documents, the
relevant passages have to be put in the prompt. Whole documents don't fit there, so the question is which
passages to send.

RAG answers that in two phases:

1. **Indexing (offline).** Cut each document into small **chunks**. Turn each chunk into an **embedding**: a
   vector of a few hundred numbers that encodes its meaning. Texts with similar meanings get vectors that point
   in similar directions.
2. **Answering (online).** Embed the question with the same model. Find the chunks whose vectors are closest to
   it (**retrieval**). Paste those chunks into the prompt (**augmentation**). The LLM then writes an answer based
   on them (**generation**).

```
"How many vacation days do I get?"  ──embed──▶  [0.12, -0.40, 0.88, ...]
                                                        │ cosine similarity
   chunk 17: "employees get twenty vacation days..."  ◀─┘  0.83  ✅ sent to the LLM
   chunk  3: "invoices are created from sales..."          0.12  ❌ ignored
```

Closeness is measured with **cosine similarity**, the cosine of the angle between two vectors:
`1.0` means the same meaning and `0` means unrelated.

## 2. Components

```mermaid
flowchart TB
    subgraph Browser
        UI["OWL client action<br/>static/src/chat/"]
        Forms["Odoo views<br/>documents · settings · history"]
    end
    subgraph Odoo ["Odoo server"]
        Chat["rag.chat<br/>retrieve · augment · generate"]
        Doc["rag.document<br/>extract · split · embed"]
        Cfg["rag.config<br/>settings + client factory"]
        subgraph services ["services/ (pure Python)"]
            Split[text_splitter]
            Vec[vector_utils]
            Client[ollama_client]
        end
        Cron["ir.cron<br/>queued documents"]
    end
    DB[("PostgreSQL<br/>documents · chunks + vectors · chats")]
    Ollama["Ollama<br/>/api/embed · /api/chat"]

    UI -- "orm.call(ask)" --> Chat
    Forms --> Doc
    Cron --> Doc
    Doc --> Split
    Chat --> Vec
    Doc & Chat --> Cfg --> Client -- HTTP --> Ollama
    Doc & Chat --> DB
```

| Layer | Files | Responsibility |
|---|---|---|
| Services | `services/*.py` | Algorithms and HTTP, with **no Odoo import**, so they can be reused and tested anywhere |
| Models | `models/*.py` | Odoo persistence, access rights, orchestration of the pipeline |
| UI | `static/src/chat/*`, `views/*.xml` | Chat client action (OWL 3) and standard back-end views |
| Ops | `data/ir_cron_data.xml`, `scripts/*.sh` | Background indexing, Ollama installation and health checks |

## 3. Data model

```mermaid
erDiagram
    RAG_DOCUMENT ||--o{ RAG_CHUNK : "chunk_ids"
    RAG_CHAT }o--o{ RAG_DOCUMENT : "document_ids (empty = all)"
    RAG_CHAT ||--o{ RAG_MESSAGE : "message_ids"
    RAG_MESSAGE }o--o{ RAG_CHUNK : "source_chunk_ids"
    RES_USERS ||--o{ RAG_DOCUMENT : "user_id"
    RES_USERS ||--o{ RAG_CHAT : "user_id"

    RAG_DOCUMENT {
        char name
        binary file "ir.attachment"
        selection state "draft/queued/ready/error"
        int page_count
        int chunk_count
        char embed_model
    }
    RAG_CHUNK {
        int sequence
        int page
        text content
        text embedding "JSON array of floats"
        char embed_model
    }
    RAG_CHAT {
        char name
        datetime last_message_date
    }
    RAG_MESSAGE {
        selection role "user/assistant"
        text content
        json sources "document, page, score, excerpt"
        float response_time
    }
```

Document states:

```mermaid
stateDiagram-v2
    [*] --> draft: upload
    draft --> ready: Index Now
    draft --> queued: Index in Background
    queued --> ready: scheduled action
    draft --> error: extraction / Ollama failure
    queued --> error
    error --> ready: Index Now (retry)
    ready --> draft: Reset to Draft / new file
    ready --> ready: Re-index
```

## 4. Indexing pipeline

Implemented in `models/rag_document.py` (`_process_documents`, `_index`).

| Step | Code | Details |
|---|---|---|
| 1. Validate | `_extract_pdf_pages` | Checks the `%PDF` header. Encrypted PDFs that only have an owner password are decrypted. |
| 2. Extract | `_extract_pdf_pages` | Uses `odoo.tools.pdf.PdfFileReader`, the PyPDF2/pypdf wrapper that ships with Odoo, and returns **one string per page**. |
| 3. Split | `_split_pages` → `services/text_splitter.py` | Each page is split separately, so each chunk knows its page number for citations. |
| 4. Embed | `OllamaClient.embed` | Sends batches of 16 chunks to `POST /api/embed`. |
| 5. Store | `_index` | Old chunks are deleted and the new ones created in the same transaction, so re-indexing is atomic. |

**The splitter** (`services/text_splitter.py`) is a dependency-free "recursive character splitter":

1. It normalises whitespace (PDF extraction produces a lot of stray whitespace).
2. It splits on the coarsest boundary present (paragraphs `\n\n`, then lines, sentences, words and characters),
   and recurses only into pieces that are still too long.
3. It merges the pieces back greedily until `chunk_size` would be exceeded.
4. It starts each new chunk with the last `chunk_overlap` characters of the previous one, so a sentence cut at a
   boundary still appears whole in at least one chunk.

**Error handling:** one bad PDF never blocks the others. Each document is processed in its own `try`; on failure
it goes to the `error` state with a readable message (for example "Ollama is not reachable" or "scanned PDF,
no text"), and its partial chunks are removed.

## 5. Answering pipeline

Implemented in `models/rag_chat.py`, method `ask()`.

```mermaid
sequenceDiagram
    actor U as User
    participant UI as OWL chat
    participant C as rag.chat
    participant DB as PostgreSQL
    participant O as Ollama

    U->>UI: types a question
    UI->>C: orm.call("ask", question)
    C->>O: POST /api/embed (question)
    O-->>C: question vector
    C->>DB: load chunks of the selected documents (same embed model)
    C->>C: cosine similarity → top-k ≥ min_score
    alt no relevant chunk
        C-->>UI: "I could not find..." (the LLM is not called)
    else
        C->>O: POST /api/chat (system + history + context + question)
        O-->>C: answer with [n] citations
    end
    C->>DB: store question + answer + sources
    C-->>UI: answer + sources (document, page, score, excerpt)
```

**Retrieval** (`_retrieve`): only compares chunks embedded with the **current** embedding model. Vectors from
different models are not comparable, and usually don't even have the same dimension.

**Augmentation** (`_build_messages`) produces this message list:

```
system:    rules: answer only from the context, say when you don't know, cite as [n], answer in the user's language
user:      <history: previous question>            ┐ last `history_size`
assistant: <history: previous answer>              ┘ messages
user:      CONTEXT:
           [1] (source: Handbook, page 2)
           employees get twenty vacation days...
           [2] (source: ...)
           QUESTION: How many vacation days do I get?
```

The numbers `[1]`, `[2]` in the context match the numbers of the sources returned to the UI, so a citation in the
answer points to the exact passage and page.

**Guardrails against hallucination:**

- If no chunk reaches `min_score`, the LLM is **not called** and a fixed "not found" answer is returned.
- The system prompt forbids answers that are not based on the context.
- A low temperature (0.2 by default) gives factual, stable answers.

## 6. Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| **Ollama** (local LLM) | Free, private, works offline, and the same API runs on a laptop or a GPU server | Answer quality depends on the model size your hardware can run |
| **No LangChain / LlamaIndex** | The goal is to *learn* RAG. Each step is about 50 readable lines with no framework magic, and the module has no extra dependency | Fewer features out of the box |
| **Embeddings as JSON in PostgreSQL** | Works on **any** Odoo hosting, needs no extension or superuser rights, and is easy to inspect | O(n) scan in Python (see §7) |
| **`services/` without Odoo imports** | Fast unit tests, reusable outside Odoo, clear boundaries | One more layer |
| **Split per page** | Precise page citations | A sentence spanning two pages is split in two |
| **Synchronous "Index Now" + background queue** | Immediate feedback for small files; the cron handles large ones | Index Now blocks the browser request while it runs |
| **Non-streaming answers** | Simple request/response through `orm.call` | The user waits for the full answer (a "thinking" indicator is shown) |
| **Settings in `ir.config_parameter`** | The standard Odoo pattern, editable from the settings page | Global settings, not per company |
| **`rag.config._get_client()` factory** | One place to swap the client, so tests patch it with a fake | None |

## 7. Scaling: when to switch to pgvector

The search loads every candidate vector and computes cosine similarity in Python.

| Corpus | Chunks (≈) | JSON loaded per question | Python scan |
|---|---|---|---|
| 10 PDFs × 30 pages | 300 | ~5 MB | instant |
| 100 PDFs × 50 pages | 5 000 | ~75 MB | about 1 s |
| 1 000 PDFs × 100 pages | 100 000 | ~1.5 GB | too slow ❌ |

(768-dimension vectors at ~15 KB of JSON each.)

Past a few thousand chunks, the next step is **pgvector**:

```sql
CREATE EXTENSION vector;
ALTER TABLE rag_chunk ADD COLUMN embedding_vec vector(768);
CREATE INDEX ON rag_chunk USING hnsw (embedding_vec vector_cosine_ops);

-- retrieval becomes one indexed query
SELECT id, 1 - (embedding_vec <=> %(query)s) AS score
FROM rag_chunk
WHERE document_id = ANY(%(document_ids)s)
ORDER BY embedding_vec <=> %(query)s
LIMIT %(top_k)s;
```

This is on the roadmap as an optional backend that is turned on automatically when the extension is
available. It will plug into `rag.chat._retrieve()` without changing the rest of the pipeline.

## 8. Security model

| Group | Documents | Chunks | Chats & messages | Settings |
|---|---|---|---|---|
| **RAG PDF Chat / User** | read all · create · edit/delete **own** | read | **own only** | – |
| **RAG PDF Chat / Administrator** | everything | everything | everything (support and audit) | ✅ |

- Chunks are written by the indexing code with `sudo()`, **after** `check_access('write')` on the document. Users
  can never edit a chunk directly.
- `ask()` checks write access on the chat, so a user cannot post into someone else's conversation.
- Answers are rendered as **plain text** (`t-esc` with `white-space: pre-wrap`), never as HTML, so a prompt-injected
  answer cannot inject markup.
- Ollama has **no authentication**: keep it on localhost or a private network (see
  [INSTALL_OLLAMA.md](INSTALL_OLLAMA.md#security)).
