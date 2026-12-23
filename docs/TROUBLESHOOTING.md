# Troubleshooting

Start with the health check, run **from the Odoo server**:

```bash
./scripts/check_ollama.sh http://<ollama-host>:11434 <chat-model> <embed-model>
```

## Connection problems

**"Cannot reach Ollama at http://... Is the server running?"**

- Is it running? `systemctl status ollama` (or `docker ps`).
- Is the URL right? `curl http://<host>:11434/api/tags` from the **Odoo** machine.
- Odoo in Docker with Ollama on the host: `localhost` means the Odoo container itself. Use
  `http://host.docker.internal:11434` (Docker Desktop) or the host IP. On Linux, add
  `--add-host=host.docker.internal:host-gateway`.
- Ollama on another server: it must listen on `0.0.0.0` (`./install_ollama.sh --listen-all`) and the firewall
  must allow the Odoo server.

**"Ollama did not answer within 120 seconds"**

- The model is too big for the hardware. Try `llama3.2:1b` or `llama3.2:3b`.
- The first request loads the model. Set `OLLAMA_KEEP_ALIVE=30m` (see INSTALL_OLLAMA.md).
- Increase **Timeout** in the settings.
- If you run Odoo with `--limit-time-real`, the request can also be killed by Odoo's worker limits. Raise
  `limit_time_real` and `limit_time_cpu`, or use **Index in Background** for big PDFs.

## Model errors

**"Ollama error 404: model 'xxx' not found - pull it first"**
Run `ollama pull xxx` on the Ollama server. Use the exact name shown by `ollama list`.

**"Model 'xxx' returned 0 embeddings ... Is it an embedding model?"**
A chat model was entered as the *Embedding Model*. Use `nomic-embed-text`, `mxbai-embed-large` or `bge-m3`.

**"Ollama error 400 / 404 on /api/embed"**
Your Ollama is older than 0.3.4. Upgrade it: `curl -fsSL https://ollama.com/install.sh | sh`.

## Indexing problems

**"No text could be extracted from this PDF"**
The PDF is scanned (images only). Run OCR first, for example `ocrmypdf input.pdf output.pdf`, and upload the result.

**"The file ... is not a valid PDF"**
The file is not a PDF, even if it has a `.pdf` extension. Re-export it from the original application.

**A document stays in "Queued"**
Check that the scheduled action *RAG PDF Chat: Index Queued Documents* is active, and that Odoo runs cron workers
(not `--max-cron-threads=0`).

## Answer quality

**The answer is always "I could not find any passage related to your question"**

- Is at least one document **Ready**? Was it indexed with the **current** embedding model? (Documents → *Embedding
  Model* column.)
- Lower **Minimum Similarity** (for example 0.2).
- Non-English documents: use a multilingual embedding model (`bge-m3`) and re-index.

**The answer is wrong or invented**

- Open the sources: if the right passage is missing, increase **Chunks per Answer**, or reduce **Chunk Size** and
  re-index.
- If the right passage is present but the answer is still wrong, use a bigger chat model and keep **Temperature**
  low.

**The answer ignores the previous question**
Increase **Conversation Memory** (0 turns it off).

## The chat screen

**The Chat menu shows a blank page or a JavaScript error**

- Update the module (`-u rag_pdf_chat`) and clear the browser cache (Ctrl+Shift+R).
- Start Odoo with `--dev=xml,qweb` and check the browser console for the exact error.

## Logs

```bash
# Odoo side
grep "rag_pdf_chat" /var/log/odoo/odoo.log

# Ollama side
journalctl -u ollama -f
```
