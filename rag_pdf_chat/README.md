<p align="center">
  <img src="static/description/banner.png" alt="RAG PDF Chat - Chat with your PDFs inside Odoo" width="720"/>
</p>

<h1 align="center">RAG PDF Chat: Chat with your PDFs in Odoo</h1>

<p align="center">
  <b>Retrieval-Augmented Generation (RAG) for Odoo 20 Community, using a local LLM through <a href="https://ollama.com">Ollama</a>.</b><br/>
  You upload PDFs and ask questions about them in a chat. The answers come with their sources, and no data leaves your servers.
</p>

<p align="center">
  <img alt="Odoo 20" src="https://img.shields.io/badge/Odoo-20.0%20Community-714B67"/>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB"/>
  <img alt="LLM" src="https://img.shields.io/badge/LLM-Ollama-000000"/>
  <img alt="License" src="https://img.shields.io/badge/License-LGPL--3-blue"/>
</p>

---

## Why this project

LLMs don't know your company's documents, and sending those documents to a cloud API is often not an option.
**RAG** fixes this. It finds the passages of your documents that answer a question, then asks an LLM to answer
using only those passages. **RAG PDF Chat** implements the full RAG pipeline inside Odoo, from scratch:

- **No black box:** chunking, embeddings and vector search are each written as a short, documented Python module
  with unit tests. No LangChain and no vector-database dependency.
- **Self-hosted:** embeddings and answers come from Ollama on your own hardware. Everything is stored in
  Odoo's PostgreSQL database.
- **Built the Odoo way:** models, security groups and record rules, a settings page, a scheduled action, an OWL
  chat interface, and tests.

## Features

| | |
|---|---|
| 📄 **PDF ingestion** | Upload PDFs. Their text is extracted page by page, split into overlapping chunks and embedded. |
| 💬 **Chat interface** | A chat screen built with OWL: a list of conversations, suggested questions, and a "thinking" indicator. |
| 🔎 **Cited answers** | Every answer lists its sources (document, page, similarity score and excerpt), so readers can check them. |
| 🧠 **Follow-up questions** | The last messages of the conversation are sent to the LLM, so users can ask follow-up questions. |
| 🎯 **Scoped search** | A chat searches all indexed documents or only the ones the user selects. |
| ⏱️ **Background indexing** | Large PDFs can be queued and indexed by a scheduled action. |
| 🔐 **Security** | User and Administrator groups. Documents are shared, but users can only modify their own. Chats are private. |
| ⚙️ **Configurable** | Models, chunk size and overlap, top-k, minimum similarity, temperature, conversation memory and timeout. |
| ✅ **Tested** | 75 unit tests. Ollama is replaced by a fake client, so the tests run offline in a few seconds. |

## How it works

```mermaid
flowchart LR
    subgraph Indexing ["1 · Indexing (once per PDF)"]
        A[PDF] -->|extract text per page| B[Pages]
        B -->|recursive splitter| C[Chunks]
        C -->|Ollama /api/embed| D[(Chunks + vectors<br/>PostgreSQL)]
    end
    subgraph Answering ["2 · Answering (every question)"]
        Q[Question] -->|Ollama /api/embed| QV[Question vector]
        QV -->|cosine similarity, top-k| D
        D --> CTX[Most relevant chunks]
        CTX -->|prompt = rules + context + history + question| LLM[Ollama /api/chat]
        LLM --> ANS[Answer with citations 1 2]
    end
```

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains each step and the design choices behind it.

## Quick start

### 1. Install Ollama and the models

Choose one of the two options below. Both give you Ollama on `http://localhost:11434` with the two models the module
uses by default: `llama3.2:3b` writes the answers and `nomic-embed-text` builds the embeddings.

#### Option A: install script (Linux)

```bash
git clone -b 20.0 https://github.com/mayank-ptl/rag_pdf_chat.git
cd rag_pdf_chat/rag_pdf_chat
./scripts/install_ollama.sh                 # Ollama on the same machine as Odoo
# or
./scripts/install_ollama.sh --listen-all    # Ollama on a dedicated (GPU) server
```

The script installs Ollama, starts it as a service, pulls both models and runs a smoke test.

#### Option B: Docker

If you prefer not to run the script, or Ollama should not be installed on the host, run the official
`ollama/ollama` image:

```bash
# CPU only
docker run -d --name ollama --restart unless-stopped \
  -p 127.0.0.1:11434:11434 -v ollama:/root/.ollama ollama/ollama

# or, with an NVIDIA GPU (requires the NVIDIA Container Toolkit)
docker run -d --name ollama --restart unless-stopped --gpus=all \
  -p 127.0.0.1:11434:11434 -v ollama:/root/.ollama ollama/ollama

# pull the models into the container
docker exec ollama ollama pull llama3.2:3b
docker exec ollama ollama pull nomic-embed-text

# check that Ollama answers and the models are there
curl http://localhost:11434/api/tags
```

- The `ollama` volume keeps the downloaded models when the container is recreated.
- `127.0.0.1:` keeps Ollama reachable only from this machine. Docker bypasses firewall rules such as ufw, so do not
  publish the port as `-p 11434:11434` on a server reachable from the internet.
- If Odoo itself runs in Docker, `localhost` inside the Odoo container is not the host. Put both containers on the
  same Docker network and set the Ollama URL in Odoo to `http://ollama:11434`.
  [docs/INSTALL_OLLAMA.md](docs/INSTALL_OLLAMA.md#option-c-docker) has a ready-made `docker-compose.yml` for that.

See [docs/INSTALL_OLLAMA.md](docs/INSTALL_OLLAMA.md) for macOS, Windows, GPU sizing and security notes.

### 2. Install the Odoo module

```bash
git clone -b 20.0 https://github.com/mayank-ptl/rag_pdf_chat.git    # skip if you already cloned it in step 1
cd rag_pdf_chat

# the module is the "rag_pdf_chat" folder inside the repository:
# add the cloned repository to your addons path, or copy the module folder into one
cp -r rag_pdf_chat /path/to/your/custom/addons/

./odoo-bin -c odoo.conf -d mydb -i rag_pdf_chat
```

The module needs no extra Python package: `requests` and the PDF library are already Odoo dependencies.

### 3. Configure and use it

1. **RAG PDF Chat → Configuration → Settings**: check the Ollama URL and the models, then click **Test Connection**.
2. **RAG PDF Chat → Documents**: upload a PDF and click **Index Now**.
3. **RAG PDF Chat → Chat**: ask your questions.

[docs/USER_GUIDE.md](docs/USER_GUIDE.md) is a step-by-step guide.

## Project structure

```
rag_pdf_chat/
├── services/              # pure Python, no Odoo imports, tested in isolation
│   ├── text_splitter.py   #   recursive chunking with overlap
│   ├── vector_utils.py    #   cosine similarity + top-k
│   └── ollama_client.py   #   minimal REST client for Ollama
├── models/
│   ├── rag_document.py   # PDF → pages → chunks → embeddings
│   ├── rag_chunk.py      # chunk text + vector (JSON)
│   ├── rag_chat.py       # retrieve → augment → generate
│   ├── rag_message.py    # questions/answers + sources
│   ├── rag_config.py     # settings and client factory
│   └── res_config_settings.py # settings page + connection test
├── static/src/chat/       # OWL chat interface (JS, XML, SCSS)
├── views/  security/  data/
├── tests/                 # unit tests (fake Ollama client and in-memory PDFs)
├── scripts/
│   ├── install_ollama.sh  # one-command Ollama setup
│   └── check_ollama.sh    # health check from the Odoo server
└── docs/                  # architecture, install, configuration, user guide, testing, troubleshooting
```

## Running the tests

```bash
./odoo-bin -c odoo.conf -d rag_test -i rag_pdf_chat --test-tags /rag_pdf_chat --stop-after-init
```

The tests do not need Ollama to be running. See [docs/TESTING.md](docs/TESTING.md).

## Documentation

| Document | Content |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | RAG concepts, data model, the pipeline step by step, design decisions |
| [INSTALL_OLLAMA.md](docs/INSTALL_OLLAMA.md) | Script, manual, Docker, GPU and remote-server setup, security |
| [CONFIGURATION.md](docs/CONFIGURATION.md) | Every setting explained, and how to choose models |
| [USER_GUIDE.md](docs/USER_GUIDE.md) | Upload, index and chat, with tips for good questions |
| [TESTING.md](docs/TESTING.md) | How the tests are organised and how to run them |
| [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common errors and how to fix them |

## Roadmap

- [ ] **pgvector backend**: native `vector` column and an HNSW index for corpora of 100k+ chunks
      (the current Python scan is fine up to a few thousand chunks)
- [ ] Streaming answers (tokens shown as they are generated)
- [ ] OCR for scanned PDFs (Tesseract)
- [ ] More formats: DOCX, TXT, Markdown, web pages, Odoo Knowledge articles
- [ ] Hybrid search (BM25 + vectors) and re-ranking
- [ ] An evaluation set to measure answer quality when settings change
- [ ] Optional cloud providers (OpenAI-compatible API) next to Ollama

## Author

**Mayank Patel**, Odoo developer, learning and building AI on Odoo.
Feedback, issues and pull requests are welcome.

## License

[LGPL-3](LICENSE), like Odoo Community.
