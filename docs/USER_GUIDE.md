# User Guide

This guide shows how to put your PDFs into RAG PDF Chat and ask questions about them.

## 1. Upload a document

1. Open **RAG PDF Chat → Documents** and click **New**.
2. Choose a PDF file. If you leave the name empty, the file name is used.
3. Optionally, add a short description.
4. Click **Index Now**.

While indexing, RAG PDF Chat reads the text of every page, cuts it into small passages (*chunks*), and asks the local AI
model to turn each passage into a vector that represents its meaning. When it finishes, the document is **Ready**,
and the **Chunks** button shows the passages that were created.

| Status | Meaning |
|---|---|
| Draft | Uploaded, not indexed yet |
| Queued | Waiting for the background job ("Index in Background", for big files) |
| Ready | Indexed and used by the chat |
| Error | Indexing failed: the red banner explains why |

> **Scanned PDFs** contain images, not text, so they cannot be indexed yet. You will get the message
> "No text could be extracted". Run them through an OCR tool first.

## 2. Chat with your documents

Open **RAG PDF Chat → Chat**.

- Type a question and press **Enter**. Press **Shift+Enter** for a new line.
- The answer contains citations such as **[1]**. Click **N source(s)** under the answer to see each passage, its
  document, its page and its similarity score. Click the document name to open it.
- Ask follow-up questions in the same conversation. The assistant remembers the last messages.
- Use **New Chat** to start a fresh topic. Your conversations are listed on the left; hover one to delete it.

By default a chat searches **all indexed documents**. To limit it to some documents:

- on a document, click **Chat with this Document**, or
- in **Configuration → Chat History**, open the chat and choose its **Documents**.

## 3. Tips for good answers

- **Be specific:** "How many vacation days do employees get per year?" works better than "vacation?".
- **Use the document's words:** search is based on meaning, but matching terms still help.
- **One question at a time:** split multi-part questions.
- If the answer is "I could not find...", rephrase the question, check that the document is **Ready**, or ask an
  administrator to lower the *Minimum Similarity* setting.
- **Always check the sources** for important decisions. The AI can still misread a passage.

## 4. FAQ

**Is my data sent to the internet?**
No. Documents, vectors and chats are stored in your Odoo database, and the AI runs on your own Ollama server.

**Why is the first answer slow?**
The model is loaded into memory on first use. The following answers are faster.

**Can other users see my chats?**
No. Chats are private. Only RAG PDF Chat administrators can see them.

**Can other users see my documents?**
Yes. Documents form a shared knowledge base: everyone can search them, but only you (and administrators) can
modify or delete yours.
