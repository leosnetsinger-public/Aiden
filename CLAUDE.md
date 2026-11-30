# Project notes for Claude

## What this repo is
AIDEN: a local-first, privacy-first home AI voice assistant. Everything runs on home hardware; no cloud speech or LLM services are required.

This is a **public portfolio repo** under `leosnetsinger-public`. Anyone (including hiring managers) may read the code, commits and docs, so everything here should look like production work.

## Stack
- LLM: Gemma via Ollama (custom Modelfile, model name `aiden`)
- Memory and RAG: ChromaDB + SQLite, Redis for short-term memory
- Voice: faster-whisper (speech to text), Piper (text to speech), openWakeWord ("hey aiden")
- Messaging: MQTT between the core server and room nodes (Raspberry Pi + mic array)
- Planned: Google ADK agents, FastAPI

## How to run
- Tests (no GPU needed): `pip install -r requirements-dev.txt && python -m pytest`
- The core runs only on the server (GPU, Ollama, Mosquitto, Redis): `systemctl status aiden`, logs with `journalctl -u aiden -f`. Server setup: `docs/server-setup.md`.
- Config: shared defaults in `config/aiden_config.yaml`; household details (names, rooms) only in the gitignored `config/aiden_config.local.yaml`. Data lives in `AIDEN_DATA_DIR`, never in the repo.
- Keep GPU-free logic (config, memory DB) importable without the heavy dependencies so it stays testable in CI.

## How changes reach the server
GitHub `main` is the source of truth. Change code on a branch, open a PR, merge when CI is green, then run `~/aiden/deploy.sh` on the AIDEN server. It pulls `main`, restarts the `aiden` service and rolls back if the service fails to start. Never edit code directly on the server; if a hotfix happens there, commit and push it straight away.

## Quality bar
- Clean, typed Python with docstrings where they help; small focused modules.
- Tests for new behaviour; CI must stay green.
- Clear commit messages and pull request descriptions; no "wip" or throwaway commits on `main`.
- Keep the README current: what it does, architecture, how to run it. Add a diagram when the architecture changes.
- Only document features that exist. Mark planned work as planned.

## Guardrails
- Pre-commit hooks guard every commit (`.pre-commit-config.yaml`); CI runs the same checks (`.github/workflows/guard.yml`). Never bypass them with `--no-verify`.
- Hostnames, home IP addresses, API keys and tokens go in `.env` (gitignored). Add placeholders to `.env.example`.
- Never commit data, databases, ChromaDB folders, audio recordings, wake-word training data or model files.
- No personal notes, study material or employer details in this repo.
- The LinkedIn web-capture code stays out of this repo.
- Work on branches and open pull requests into `main`.
- Personal notes for this repo go in `CLAUDE.local.md` (gitignored).
