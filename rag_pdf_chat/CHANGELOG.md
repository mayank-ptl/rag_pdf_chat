# Changelog

## 20.0.1.0.0 - 2026-12-23 (before the first public release)

### Changed
- Module renamed from `ai_learn` to `rag_pdf_chat`; models are now `rag.document`, `rag.chunk`, `rag.chat`,
  `rag.message` and `rag.config`, and system parameters use the `rag_pdf_chat.` prefix.
- Icons use Odoo 20's Material Symbols (`<i class="oi" data-icon="..."/>`); Font Awesome is no longer shipped.
- Chat screen: copy button on answers, colour-coded source scores, rounded composer, refreshed app icon and banner.

### Fixed
- PDF indexing read the file as base64; Odoo 20 Binary fields hold a `BinaryValue`, so the raw bytes come from `.content`.

## 20.0.1.0.0 - 2026-12-22

First release.

### Added
- PDF upload and indexing: page-by-page text extraction, recursive chunking with overlap, embeddings with Ollama.
- Indexing now or in the background (scheduled action), re-indexing, and error states with readable messages.
- RAG chat: cosine-similarity retrieval (top-k and minimum score), a grounded prompt with citations,
  conversation memory, and a "not found" answer that does not call the LLM.
- OWL chat interface: list of conversations, suggested questions, collapsible sources with page and score.
- Settings page with a connection test and a check for missing models.
- Security groups (User / Administrator) and `ir.access` rules, the Odoo 20 access model (private chats, documents editable by their owner).
- `scripts/install_ollama.sh` and `scripts/check_ollama.sh`.
- Unit tests with a fake Ollama client and PDFs generated in memory.
- Documentation: architecture, installation, configuration, user guide, testing, troubleshooting.
