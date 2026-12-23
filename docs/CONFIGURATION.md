# Configuration

To change these settings, go to **RAG PDF Chat → Configuration → Settings**. This menu needs the
*RAG PDF Chat / Administrator* group. The values are stored as system parameters (`rag_pdf_chat.*` keys in
**Settings → Technical → System Parameters**).

## Ollama server

| Setting | Key | Default | Description |
|---|---|---|---|
| Ollama URL | `rag_pdf_chat.ollama_url` | `http://localhost:11434` | Base URL of the Ollama API |
| Timeout | `rag_pdf_chat.timeout` | `120` | Seconds to wait for a response. Increase it for big models on a CPU. |
| Chat Model | `rag_pdf_chat.chat_model` | `llama3.2:3b` | Writes the answers |
| Embedding Model | `rag_pdf_chat.embed_model` | `nomic-embed-text` | Creates the vectors |

The **Test Connection** button checks that the server answers and that both models are pulled. If a model is
missing, it shows the `ollama pull` command to run.

> ⚠️ **Changing the embedding model:** vectors from different models cannot be compared. After you change the
> model, open **Documents**, select them all and choose **Index Now** again. Until then, only documents indexed
> with the current model are searched.

## Indexing

| Setting | Key | Default | Guidance |
|---|---|---|---|
| Chunk Size | `rag_pdf_chat.chunk_size` | `1000` | Characters per chunk. **Smaller** (400–800) gives more precise retrieval but less context per chunk. **Larger** (1500–2000) gives more context but noisier matches. |
| Chunk Overlap | `rag_pdf_chat.chunk_overlap` | `150` | Characters repeated between consecutive chunks. 10–20 % of the chunk size is typical. Must be smaller than the chunk size. |

Re-index the documents after changing these values.

## Answering

| Setting | Key | Default | Guidance |
|---|---|---|---|
| Chunks per Answer (top-k) | `rag_pdf_chat.top_k` | `4` | How many passages are sent to the LLM. More passages mean better recall, but a longer prompt and slower answers. Keep top-k × chunk size under about 6 000 characters for 3B models. |
| Minimum Similarity | `rag_pdf_chat.min_score` | `0.3` | Cosine similarity threshold (0–1). If **no** chunk reaches it, the assistant answers "not found" without calling the LLM. Raise it to reduce off-topic answers; lower it if relevant questions return "not found". |
| Temperature | `rag_pdf_chat.temperature` | `0.2` | 0 = deterministic and factual; 1 = creative. Keep it low for document Q&A. |
| Conversation Memory | `rag_pdf_chat.history_size` | `6` | Previous messages (questions and answers) sent with each new question, so users can ask follow-ups such as "and for managers?". 0 turns the memory off. |

## Choosing models

**Embedding models** (`ollama pull <name>`):

| Model | Dimensions | Notes |
|---|---|---|
| `nomic-embed-text` | 768 | Default. Good quality for English, fast. |
| `mxbai-embed-large` | 1024 | Better quality, slower. |
| `bge-m3` | 1024 | **Multilingual**: use it for non-English documents. |
| `all-minilm` | 384 | Very small and fast, lower quality. |

**Chat models:** any chat model from https://ollama.com/library works. Good choices for RAG are `llama3.2:3b`,
`qwen2.5:7b`, `llama3.1:8b` and `mistral-nemo`. See the hardware table in [INSTALL_OLLAMA.md](INSTALL_OLLAMA.md#hardware-sizing).

## Scheduled action

**RAG PDF Chat: Index Queued Documents** runs every 5 minutes. It indexes up to 10 documents in the *Queued* state.
Clicking **Index in Background** on a document also triggers it right away. You can change the interval in
**Settings → Technical → Scheduled Actions**.

## Access rights

To give users access, go to **Settings → Users → RAG PDF Chat**:

- **User:** can upload documents, index and edit their own documents, and chat with every indexed document.
  Their chats are private.
- **Administrator:** manages all documents and chats and the settings.
