# Server setup

How to set up an AIDEN core server from scratch. After this, updates are one command: `~/aiden/deploy.sh`.

## Requirements
- Ubuntu 24.04 with an NVIDIA GPU (12 GB VRAM is comfortable for Gemma 4 12B plus Whisper)
- NVIDIA driver with CUDA support
- Python 3.12

> **Kernel updates and the NVIDIA driver.** The driver's kernel module must match the running kernel. Install the meta package so new kernels get a matching module automatically:
> ```bash
> sudo apt install linux-modules-nvidia-580-open-generic-hwe-24.04
> ```
> After any reboot, `nvidia-smi` should list the GPU. If it says it cannot talk to the driver, install the module for the running kernel: `sudo apt install linux-modules-nvidia-580-open-$(uname -r)`.

## 1. Services AIDEN depends on
```bash
sudo apt install mosquitto redis-server
curl -fsSL https://ollama.com/install.sh | sh
```

Check them with `scripts/status.sh` once the repo is cloned.

## 2. Code
```bash
git clone <repo-url> ~/aiden
cd ~/aiden
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                                   # then edit
cp config/aiden_config.local.example.yaml config/aiden_config.local.yaml   # then edit
```

## 3. Model
```bash
ollama pull gemma4:12b
ollama create aiden-gemma4 -f infrastructure/ollama/Modelfile
```

## 4. Data directory
Databases, ChromaDB and voice models live outside the repo:

```bash
mkdir -p ~/aiden-data/piper-voices
```

Download the Piper voice named in `tts.model_path` (default `en_US-ryan-high`, both the `.onnx` and `.onnx.json` files) into `~/aiden-data/piper-voices/`. The memory databases are created on first start.

## 5. Service
```bash
sudo cp infrastructure/deploy/aiden.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aiden
journalctl -u aiden -f
```

The unit expects the repo at `~/aiden`, data at `~/aiden-data` and the virtualenv at `~/aiden/.venv`; edit it if yours differ. It stops retrying after 5 failed starts in 5 minutes rather than looping forever.

So `deploy.sh` can restart AIDEN without a password prompt, allow only that one command:

```bash
sudo visudo -f /etc/sudoers.d/aiden
# <user> ALL=(root) NOPASSWD: /usr/bin/systemctl restart aiden
```

## Troubleshooting
| Symptom | Check |
|---|---|
| AIDEN will not start | `journalctl -u aiden -n 50`, then `scripts/status.sh` |
| `no CUDA-capable device is detected` | `nvidia-smi`; see the kernel note above |
| Model not found | `ollama list` should show `aiden-gemma4` |
| No MQTT connection | `sudo ss -tlnp \| grep 1883` |
| Redis unavailable | `redis-cli ping` should return `PONG` |
| Memory empty | `ls $AIDEN_DATA_DIR` should show `aiden_memory.db` and `chromadb/` |
