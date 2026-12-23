import { Component, onMounted, onPatched, onWillStart, proxy, signal, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const SUGGESTIONS = [
    _t("Summarize the main points of the document."),
    _t("What are the key dates or deadlines mentioned?"),
    _t("Explain the most important concept in simple words."),
];

/**
 * Client action "rag_pdf_chat.chat": a ChatGPT-like interface to ask questions
 * about the indexed PDFs. All the RAG logic lives in Python
 * (rag.chat.ask); this component only displays the conversation.
 */
export class RagChatAction extends Component {
    static template = "rag_pdf_chat.ChatAction";

    props = useProps(standardActionServiceProps);
    messagesRef = signal.ref();
    inputRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.suggestions = SUGGESTIONS;
        this.state = proxy({
            chats: [],
            chat: null, // { id, name, documents, all_documents, messages }
            question: "",
            loading: false,
            openSources: {},
        });
        this.scrollPending = true;

        onWillStart(async () => {
            await this.loadChatList();
            const chatId = this.props.action.params?.chat_id || this.state.chats[0]?.id;
            if (chatId) {
                await this.loadChat(chatId);
            }
        });
        onMounted(() => this.scrollToBottom());
        onPatched(() => {
            if (this.scrollPending) {
                this.scrollToBottom();
            }
        });
    }

    // ------------------------------------------------------------------
    // Data
    // ------------------------------------------------------------------
    async loadChatList() {
        this.state.chats = await this.orm.call("rag.chat", "get_chat_list", []);
    }

    async loadChat(chatId) {
        this.state.chat = await this.orm.call("rag.chat", "get_chat_data", [[chatId]]);
        this.state.openSources = {};
        this.scrollPending = true;
    }

    // ------------------------------------------------------------------
    // Handlers
    // ------------------------------------------------------------------
    async onNewChat() {
        const chat = await this.orm.call("rag.chat", "create_new_chat", []);
        await this.loadChatList();
        await this.loadChat(chat.id);
        this.inputRef()?.focus();
    }

    async onSelectChat(chatId) {
        if (this.state.loading || chatId === this.state.chat?.id) {
            return;
        }
        await this.loadChat(chatId);
    }

    async onDeleteChat(chatId) {
        await this.orm.unlink("rag.chat", [chatId]);
        await this.loadChatList();
        if (this.state.chat?.id === chatId) {
            this.state.chat = null;
            if (this.state.chats.length) {
                await this.loadChat(this.state.chats[0].id);
            }
        }
    }

    onUseSuggestion(text) {
        this.state.question = text;
        this.onSend();
    }

    onKeydown(ev) {
        // Enter sends, Shift+Enter inserts a new line
        if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
            ev.preventDefault();
            this.onSend();
        }
    }

    async onSend() {
        const question = this.state.question.trim();
        if (!question || this.state.loading) {
            return;
        }
        if (!this.state.chat) {
            const chat = await this.orm.call("rag.chat", "create_new_chat", []);
            await this.loadChat(chat.id);
        }
        const chat = this.state.chat;
        const pendingMessage = { id: `pending_${Date.now()}`, role: "user", content: question, sources: [] };
        chat.messages.push(pendingMessage);
        this.state.question = "";
        this.state.loading = true;
        this.scrollPending = true;
        try {
            const answer = await this.orm.call("rag.chat", "ask", [[chat.id], question]);
            chat.messages.push(answer);
            // the server names the chat after the first question
            await this.loadChatList();
            chat.name = this.state.chats.find((c) => c.id === chat.id)?.name || chat.name;
        } catch (error) {
            // give the question back so the user can retry; the standard
            // error dialog displays the server message (e.g. Ollama is down)
            chat.messages.splice(chat.messages.indexOf(pendingMessage), 1);
            this.state.question = question;
            throw error;
        } finally {
            this.state.loading = false;
            this.scrollPending = true;
        }
    }

    toggleSources(messageId) {
        this.state.openSources[messageId] = !this.state.openSources[messageId];
    }

    openDocument(documentId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "rag.document",
            res_id: documentId,
            views: [[false, "form"]],
        });
    }

    openDocuments() {
        this.action.doAction("rag_pdf_chat.rag_document_action");
    }

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------
    get documentsLabel() {
        const chat = this.state.chat;
        if (!chat || chat.all_documents) {
            return _t("All indexed documents");
        }
        return chat.documents.map((d) => d.name).join(", ") || _t("No indexed document");
    }

    formatScore(score) {
        return `${Math.round(score * 100)}%`;
    }

    scoreClass(score) {
        if (score >= 0.6) {
            return "text-bg-success";
        }
        return score >= 0.45 ? "text-bg-info" : "text-bg-secondary";
    }

    async copyAnswer(message) {
        try {
            await browser.navigator.clipboard.writeText(message.content);
            this.notification.add(_t("Answer copied to the clipboard."), { type: "success" });
        } catch {
            // clipboard API unavailable (e.g. plain http on a remote host)
            this.notification.add(_t("Could not copy the answer."), { type: "warning" });
        }
    }

    scrollToBottom() {
        const el = this.messagesRef();
        if (el) {
            el.scrollTop = el.scrollHeight;
        }
        this.scrollPending = false;
    }
}

registry.category("actions").add("rag_pdf_chat.chat", RagChatAction);
