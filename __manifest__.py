{
    'name': "RAG PDF Chat (Ollama)",
    'summary': "Upload PDFs and ask questions about them with a local LLM "
               "(Retrieval-Augmented Generation powered by Ollama)",
    'description': """
RAG PDF Chat
========
A Retrieval-Augmented Generation (RAG) module for Odoo Community.

* Upload PDF documents: text is extracted, split into chunks and embedded
  with a local Ollama embedding model.
* Chat with your documents: the most relevant chunks are retrieved with
  cosine similarity and sent to a local LLM, which answers with citations.
* 100% self-hosted: no data leaves your servers.
    """,
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'author': "Mayank Patel",
    'website': "https://github.com/<your-github-username>/rag_pdf_chat",
    'license': 'LGPL-3',
    'depends': ['base', 'web', 'mail'],
    'external_dependencies': {
        'python': ['requests'],
    },
    'data': [
        'security/rag_security.xml',
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'views/rag_document_views.xml',
        'views/rag_chat_views.xml',
        'views/res_config_settings_views.xml',
        'views/rag_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'rag_pdf_chat/static/src/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
    'application': True,
    'installable': True,
}
