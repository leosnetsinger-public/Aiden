# Project notes for Claude

## What this repo is
AIDEN: a local-first, privacy-first home AI voice assistant. It is also Leo's main hands-on Python learning project, so explain the why behind changes and prefer plan-first over large unexplained edits.

This is a **public** repo under `leosnetsinger-public`.

## Stack
- LLM: Gemma via Ollama (custom Modelfile, model name `aiden`)
- Memory and RAG: ChromaDB + SQLite, Redis for short-term memory
- Voice: faster-whisper (speech to text), Piper (text to speech), openWakeWord ("hey aiden")
- Messaging: MQTT between the core server and room nodes (Raspberry Pi + mic array)
- Planned: Google ADK agents, FastAPI

## How to run
<not set up yet: add install, test and run commands as the code lands>

## Guardrails
- Pre-commit hooks guard every commit (`.pre-commit-config.yaml`); CI runs the same checks (`.github/workflows/guard.yml`). Never bypass them with `--no-verify`.
- Hostnames, home IP addresses, API keys and tokens go in `.env` (gitignored). Add placeholders to `.env.example`.
- Never commit data, databases, ChromaDB folders, audio recordings, wake-word training data or model files.
- The LinkedIn web-capture code stays out of this repo.
- Work on branches and open pull requests into `main`.
- Personal notes for this repo go in `CLAUDE.local.md` (gitignored).
