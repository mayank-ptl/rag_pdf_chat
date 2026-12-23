# Installing Ollama

RAG PDF Chat needs an [Ollama](https://ollama.com) server with two models:

| Role | Default model | Size | Purpose |
|---|---|---|---|
| Embedding | `nomic-embed-text` | ~275 MB | Turns text into 768-dimension vectors |
| Chat | `llama3.2:3b` | ~2 GB | Writes the answers |

Ollama can run on the Odoo server itself or on a separate machine, for example one with a GPU.

- [Option A: the install script (recommended)](#option-a-the-install-script-recommended)
- [Option B: manual install on Linux](#option-b-manual-install-on-linux)
- [Option C: Docker](#option-c-docker)
- [macOS and Windows](#macos-and-windows)
- [Odoo and Ollama on different servers](#odoo-and-ollama-on-different-servers)
- [Hardware sizing](#hardware-sizing)
- [Security](#security)
- [Checking the installation](#checking-the-installation)

---

## Option A: the install script (recommended)

```bash
cd rag_pdf_chat/scripts
./install_ollama.sh --help        # see all options
./install_ollama.sh               # same machine as Odoo
```

It works on Ubuntu, Debian, RHEL, Fedora and other Linux distributions with systemd, and on macOS. It:

1. checks the prerequisites (curl, RAM, NVIDIA GPU);
2. installs Ollama with the official installer (`https://ollama.com/install.sh`), or with Homebrew on macOS;
3. enables and starts the `ollama` systemd service;
4. pulls the embedding model and the chat model;
5. runs a smoke test of both models;
6. prints the values to enter in the Odoo settings.

Every step is skipped when it is already done, so the script is safe to run again, for example to pull another model.

| Option | Effect |
|---|---|
| `--chat-model NAME` | Chat model to pull (default `llama3.2:3b`) |
| `--embed-model NAME` | Embedding model to pull (default `nomic-embed-text`) |
| `--listen-all` | Listen on `0.0.0.0:11434` instead of `127.0.0.1` (Odoo on another server) |
| `--skip-models` | Install Ollama only |
| `--skip-test` | Skip the final smoke test |

Examples:

```bash
./install_ollama.sh --chat-model llama3.2:1b                           # small server (≤ 8 GB RAM)
./install_ollama.sh --listen-all --chat-model qwen2.5:7b               # dedicated GPU server
./install_ollama.sh --embed-model mxbai-embed-large --skip-test
```

## Option B: manual install on Linux

```bash
# 1. install (creates the "ollama" user and the systemd service)
curl -fsSL https://ollama.com/install.sh | sh

# 2. start it at boot
sudo systemctl enable --now ollama

# 3. pull the models
ollama pull nomic-embed-text
ollama pull llama3.2:3b

# 4. test
curl http://localhost:11434/api/embed -d '{"model": "nomic-embed-text", "input": ["hello"]}'
ollama run llama3.2:3b "Say hello in one word"
```

## Option C: Docker

CPU only:

```bash
docker run -d --name ollama --restart unless-stopped \
  -p 127.0.0.1:11434:11434 -v ollama:/root/.ollama ollama/ollama

docker exec ollama ollama pull nomic-embed-text
docker exec ollama ollama pull llama3.2:3b
```

NVIDIA GPU (requires the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html)):

```bash
docker run -d --name ollama --restart unless-stopped --gpus=all \
  -p 127.0.0.1:11434:11434 -v ollama:/root/.ollama ollama/ollama
```

`docker-compose.yml` next to an Odoo container:

```yaml
services:
  ollama:
    image: ollama/ollama
    restart: unless-stopped
    volumes:
      - ollama:/root/.ollama
    # no "ports:" needed: Odoo reaches it at http://ollama:11434 on the compose network
  odoo:
    image: odoo:20   # or your own image
    depends_on: [ollama]
    # ... in RAG PDF Chat settings, set the Ollama URL to http://ollama:11434
volumes:
  ollama:
```

## macOS and Windows

- **macOS:** `brew install ollama && brew services start ollama`, or the app from https://ollama.com/download.
  Apple Silicon Macs run models on the GPU.
- **Windows:** download the installer from https://ollama.com/download. It runs in the background and listens
  on `http://localhost:11434`. If Odoo runs in WSL2 or Docker, use the Windows host IP instead of `localhost`.

## Odoo and Ollama on different servers

By default Ollama only listens on `127.0.0.1`. To accept connections from the Odoo server:

```bash
./install_ollama.sh --listen-all
```

The script writes a systemd drop-in file. To do it by hand:

```bash
sudo systemctl edit ollama
# add:
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
Environment="OLLAMA_KEEP_ALIVE=30m"

sudo systemctl daemon-reload && sudo systemctl restart ollama
```

Then, **on the Odoo server**, run:

```bash
./scripts/check_ollama.sh http://OLLAMA_SERVER_IP:11434
```

and set `http://OLLAMA_SERVER_IP:11434` as the Ollama URL in the RAG PDF Chat settings.

`OLLAMA_KEEP_ALIVE` keeps the model in memory between questions. Without it, the first question after five
idle minutes is slow because the model has to be loaded again.

## Hardware sizing

| Chat model | RAM / VRAM needed | Speed on 8-core CPU | Quality |
|---|---|---|---|
| `llama3.2:1b` | ~2 GB | fast | basic, fine for simple questions |
| `llama3.2:3b` (default) | ~4 GB | ok (5–20 s per answer) | good |
| `qwen2.5:7b` / `llama3.1:8b` | ~8 GB | slow on CPU, fast on GPU | very good |
| `mistral-nemo:12b` | ~12 GB | GPU recommended | excellent |

The embedding model is small (~0.5 GB of RAM). Indexing on a CPU takes roughly a few seconds per 100 chunks.

Rule of thumb: with a **CPU only**, stay at 3B parameters or fewer. With a **GPU of 8 GB or more**, 7–8B models
give clearly better answers.

## Security

Ollama has **no authentication**. Anyone who can reach port 11434 can use your models, and can also pull or
delete them.

- Keep the default `127.0.0.1` binding when Odoo and Ollama share a machine.
- When it runs on a separate server, allow **only the Odoo server**:
  ```bash
  sudo ufw allow from <ODOO_SERVER_IP> to any port 11434 proto tcp
  sudo ufw deny 11434
  ```
- Never expose port 11434 on the internet. To cross networks, use a VPN (WireGuard, Tailscale), or a reverse proxy
  (nginx) with TLS and authentication.
- Use Docker `-p 127.0.0.1:11434:11434` rather than `-p 11434:11434`. Docker bypasses ufw rules.

## Checking the installation

```bash
./scripts/check_ollama.sh http://localhost:11434 llama3.2:3b nomic-embed-text
```

```
Checking Ollama at http://localhost:11434
  [ OK ] API reachable
  [ OK ] Ollama version 0.x.y
  [ OK ] Model llama3.2:3b is installed
  [ OK ] Model nomic-embed-text is installed
  [ OK ] Embedding works
All checks passed.
```

Then, in Odoo, open **RAG PDF Chat → Configuration → Settings → Test Connection**.

Ollama **0.3.4 or newer** is required (for the `/api/embed` batch endpoint). Upgrade by running the installer again.
