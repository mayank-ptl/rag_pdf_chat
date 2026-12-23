#!/usr/bin/env bash
# =============================================================================
#  check_ollama.sh - check, from the Odoo server, that Ollama is usable by rag_pdf_chat
#
#  Usage:
#    ./check_ollama.sh [OLLAMA_URL] [CHAT_MODEL] [EMBED_MODEL]
#
#  Example:
#    ./check_ollama.sh http://10.0.0.5:11434 llama3.2:3b nomic-embed-text
# =============================================================================
set -uo pipefail

URL="${1:-http://localhost:11434}"
URL="${URL%/}"
CHAT_MODEL="${2:-llama3.2:3b}"
EMBED_MODEL="${3:-nomic-embed-text}"
FAILED=0

ok()   { echo "  [ OK ] $*"; }
fail() { echo "  [FAIL] $*"; FAILED=1; }

command -v curl >/dev/null 2>&1 || { echo "curl is required"; exit 2; }

echo "Checking Ollama at ${URL}"

if tags="$(curl -fsS --max-time 5 "${URL}/api/tags")"; then
    ok "API reachable"
else
    fail "API not reachable. Is Ollama running? Is OLLAMA_HOST set to 0.0.0.0 on a remote server? Firewall?"
    exit 1
fi

version="$(curl -fsS --max-time 5 "${URL}/api/version" 2>/dev/null | sed -n 's/.*"version":"\([^"]*\)".*/\1/p')"
[[ -n "${version}" ]] && ok "Ollama version ${version}"

for model in "${CHAT_MODEL}" "${EMBED_MODEL}"; do
    # "nomic-embed-text" is listed as "nomic-embed-text:latest"
    if grep -q "\"name\":\"${model}\(:latest\)\?\"" <<<"${tags}"; then
        ok "Model ${model} is installed"
    else
        fail "Model ${model} is missing: run 'ollama pull ${model}' on the Ollama server"
    fi
done

if curl -fsS --max-time 60 "${URL}/api/embed" \
    -d "{\"model\": \"${EMBED_MODEL}\", \"input\": [\"ping\"]}" | grep -q '"embeddings"'; then
    ok "Embedding works"
else
    fail "Embedding request failed"
fi

if [[ ${FAILED} -eq 0 ]]; then
    echo "All checks passed."
else
    echo "Some checks failed."
fi
exit ${FAILED}
