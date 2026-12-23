#!/usr/bin/env bash
# =============================================================================
#  install_ollama.sh - install and configure Ollama for the Odoo "rag_pdf_chat" module
#
#  What it does:
#    1. installs Ollama (official installer on Linux, Homebrew on macOS)
#    2. optionally makes it listen on all interfaces (Odoo on another server)
#    3. starts the service and waits until the API answers
#    4. pulls the chat model and the embedding model
#    5. runs a smoke test of both models and prints the Odoo settings to use
#
#  Usage:
#    ./install_ollama.sh [options]
#
#  Examples:
#    ./install_ollama.sh                                   # Odoo and Ollama on the same machine
#    ./install_ollama.sh --listen-all                      # Ollama on a dedicated server
#    ./install_ollama.sh --chat-model qwen2.5:7b --embed-model mxbai-embed-large
#
#  Safe to run several times: every step is skipped when already done.
# =============================================================================
set -euo pipefail

CHAT_MODEL="llama3.2:3b"
EMBED_MODEL="nomic-embed-text"
OLLAMA_PORT="11434"
LISTEN_ALL=false
SKIP_MODELS=false
SKIP_TEST=false
WAIT_SECONDS=60

# ---------------------------------------------------------------- helpers ---
if [[ -t 1 ]]; then
    BOLD=$'\e[1m'; GREEN=$'\e[32m'; YELLOW=$'\e[33m'; RED=$'\e[31m'; BLUE=$'\e[34m'; RESET=$'\e[0m'
else
    BOLD=""; GREEN=""; YELLOW=""; RED=""; BLUE=""; RESET=""
fi
step()  { echo; echo "${BOLD}${BLUE}==> $*${RESET}"; }
info()  { echo "    $*"; }
ok()    { echo "    ${GREEN}✔ $*${RESET}"; }
warn()  { echo "    ${YELLOW}! $*${RESET}"; }
die()   { echo "${RED}✘ $*${RESET}" >&2; exit 1; }

usage() {
    cat <<EOF
Install Ollama and the models used by the Odoo rag_pdf_chat module.

Options:
  --chat-model NAME    model that writes the answers       (default: ${CHAT_MODEL})
  --embed-model NAME   model that creates the embeddings   (default: ${EMBED_MODEL})
  --listen-all         listen on 0.0.0.0:${OLLAMA_PORT} instead of 127.0.0.1
                       (needed when Odoo runs on another server, see the security notes)
  --skip-models        install Ollama only, do not pull any model
  --skip-test          do not run the smoke test at the end
  -h, --help           show this help

Recommended chat models (pick one that fits your RAM):
  llama3.2:1b  (~1.3 GB)  llama3.2:3b (~2 GB)  qwen2.5:7b (~4.7 GB)  llama3.1:8b (~4.9 GB)
EOF
}

# -------------------------------------------------------------- arguments ---
while [[ $# -gt 0 ]]; do
    case "$1" in
        --chat-model)  [[ $# -ge 2 ]] || die "--chat-model needs a value"; CHAT_MODEL="$2"; shift 2 ;;
        --embed-model) [[ $# -ge 2 ]] || die "--embed-model needs a value"; EMBED_MODEL="$2"; shift 2 ;;
        --listen-all)  LISTEN_ALL=true; shift ;;
        --skip-models) SKIP_MODELS=true; shift ;;
        --skip-test)   SKIP_TEST=true; shift ;;
        -h|--help)     usage; exit 0 ;;
        *)             usage; die "Unknown option: $1" ;;
    esac
done

OS="$(uname -s)"
API_URL="http://127.0.0.1:${OLLAMA_PORT}"

SUDO=""
if [[ "${OS}" == "Linux" && "${EUID}" -ne 0 ]]; then
    command -v sudo >/dev/null 2>&1 || die "Run this script as root or install sudo."
    SUDO="sudo"
fi

has_systemd() { [[ -d /run/systemd/system ]] && command -v systemctl >/dev/null 2>&1; }

api_ready() { curl -fsS --max-time 3 "${API_URL}/api/tags" >/dev/null 2>&1; }

wait_for_api() {
    local waited=0
    until api_ready; do
        if (( waited >= WAIT_SECONDS )); then
            return 1
        fi
        sleep 2; waited=$((waited + 2))
    done
}

# ---------------------------------------------------------- 1. prerequisites ---
step "Checking prerequisites"
case "${OS}" in
    Linux|Darwin) ok "Operating system: ${OS} ($(uname -m))" ;;
    *) die "Unsupported OS '${OS}'. On Windows, use the installer from https://ollama.com/download or WSL2." ;;
esac

if ! command -v curl >/dev/null 2>&1; then
    if [[ "${OS}" == "Linux" ]] && command -v apt-get >/dev/null 2>&1; then
        info "Installing curl..."
        ${SUDO} apt-get update -qq && ${SUDO} apt-get install -y -qq curl
    elif [[ "${OS}" == "Linux" ]] && command -v dnf >/dev/null 2>&1; then
        ${SUDO} dnf install -y -q curl
    else
        die "curl is required, please install it first."
    fi
fi
ok "curl is available"

if [[ "${OS}" == "Linux" ]]; then
    total_ram_gb=$(awk '/MemTotal/ {printf "%d", $2 / 1024 / 1024}' /proc/meminfo)
    info "RAM: ${total_ram_gb} GB"
    if (( total_ram_gb < 8 )); then
        warn "Less than 8 GB of RAM: prefer a small chat model such as llama3.2:1b."
    fi
    if command -v nvidia-smi >/dev/null 2>&1; then
        ok "NVIDIA GPU detected: $(nvidia-smi --query-gpu=name --format=csv,noheader | head -n1)"
    else
        info "No NVIDIA GPU detected: Ollama will run on the CPU (slower, but it works)."
    fi
fi

# ------------------------------------------------------------- 2. install ---
step "Installing Ollama"
if command -v ollama >/dev/null 2>&1; then
    ok "Ollama is already installed ($(ollama --version 2>/dev/null | tail -n1))"
else
    if [[ "${OS}" == "Darwin" ]]; then
        command -v brew >/dev/null 2>&1 || die "Install Homebrew (https://brew.sh) or the app from https://ollama.com/download"
        brew install ollama
    else
        info "Running the official installer from https://ollama.com/install.sh"
        curl -fsSL https://ollama.com/install.sh | sh
    fi
    ok "Ollama installed ($(ollama --version 2>/dev/null | tail -n1))"
fi

# ----------------------------------------------------------- 3. configure ---
step "Configuring the service"
if [[ "${OS}" == "Linux" ]] && has_systemd; then
    DROPIN_DIR="/etc/systemd/system/ollama.service.d"
    DROPIN_FILE="${DROPIN_DIR}/rag_pdf_chat.conf"
    if [[ "${LISTEN_ALL}" == true ]]; then
        ${SUDO} mkdir -p "${DROPIN_DIR}"
        printf '[Service]\nEnvironment="OLLAMA_HOST=0.0.0.0:%s"\nEnvironment="OLLAMA_KEEP_ALIVE=30m"\n' "${OLLAMA_PORT}" \
            | ${SUDO} tee "${DROPIN_FILE}" >/dev/null
        ok "Ollama will listen on 0.0.0.0:${OLLAMA_PORT} (${DROPIN_FILE})"
        warn "Protect port ${OLLAMA_PORT} with a firewall: Ollama has no authentication!"
        info "Example: sudo ufw allow from <ODOO_SERVER_IP> to any port ${OLLAMA_PORT} proto tcp"
    else
        info "Ollama listens on 127.0.0.1:${OLLAMA_PORT} (use --listen-all if Odoo is on another server)"
    fi
    ${SUDO} systemctl daemon-reload
    ${SUDO} systemctl enable ollama >/dev/null 2>&1 || true
    ${SUDO} systemctl restart ollama
    ok "systemd service 'ollama' enabled and (re)started"
else
    if ! api_ready; then
        info "No systemd: starting 'ollama serve' in the background (log: /tmp/ollama.log)"
        if [[ "${LISTEN_ALL}" == true ]]; then
            OLLAMA_HOST="0.0.0.0:${OLLAMA_PORT}" nohup ollama serve >/tmp/ollama.log 2>&1 &
        else
            nohup ollama serve >/tmp/ollama.log 2>&1 &
        fi
    fi
fi

info "Waiting for the API on ${API_URL} ..."
wait_for_api || die "Ollama did not start within ${WAIT_SECONDS}s. Check: journalctl -u ollama -n 50 (or /tmp/ollama.log)"
ok "Ollama API is up"

# --------------------------------------------------------------- 4. models ---
if [[ "${SKIP_MODELS}" == false ]]; then
    for model in "${EMBED_MODEL}" "${CHAT_MODEL}"; do
        step "Pulling model ${model}"
        ollama pull "${model}"
        ok "${model} is ready"
    done
fi

# ---------------------------------------------------------- 5. smoke test ---
if [[ "${SKIP_MODELS}" == false && "${SKIP_TEST}" == false ]]; then
    step "Smoke test"
    if curl -fsS --max-time 120 "${API_URL}/api/embed" \
        -d "{\"model\": \"${EMBED_MODEL}\", \"input\": [\"hello world\"]}" | grep -q '"embeddings"'; then
        ok "Embedding model answers"
    else
        die "The embedding test failed. Is '${EMBED_MODEL}' an embedding model? Is Ollama >= 0.3.4?"
    fi
    info "Asking the chat model a question (can take a minute on CPU)..."
    if curl -fsS --max-time 300 "${API_URL}/api/chat" \
        -d "{\"model\": \"${CHAT_MODEL}\", \"stream\": false, \"messages\": [{\"role\": \"user\", \"content\": \"Reply with the single word OK\"}]}" \
        | grep -q '"content"'; then
        ok "Chat model answers"
    else
        die "The chat test failed. Check: journalctl -u ollama -n 50"
    fi
fi

# ------------------------------------------------------------------ done ---
SERVER_IP="127.0.0.1"
if [[ "${LISTEN_ALL}" == true ]]; then
    SERVER_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
    SERVER_IP="${SERVER_IP:-<this-server-ip>}"
fi

cat <<EOF

${GREEN}${BOLD}Ollama is ready for Odoo!${RESET}

In Odoo, open ${BOLD}RAG PDF Chat > Configuration > Settings${RESET} and set:
    Ollama URL       http://${SERVER_IP}:${OLLAMA_PORT}
    Chat Model       ${CHAT_MODEL}
    Embedding Model  ${EMBED_MODEL}
then click ${BOLD}Test Connection${RESET}.

Useful commands:
    ollama list                     # installed models
    ollama ps                       # models loaded in memory
    systemctl status ollama         # service status (Linux)
    journalctl -u ollama -f         # live logs (Linux)
    ./check_ollama.sh http://${SERVER_IP}:${OLLAMA_PORT}   # health check from the Odoo server
EOF
