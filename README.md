# AIDEN

A local-first, privacy-first home AI voice assistant. Everything runs on hardware at home: no cloud speech or LLM services are required.

## Stack
- **LLM:** Gemma via [Ollama](https://ollama.com)
- **Memory / RAG:** ChromaDB + SQLite, Redis
- **Voice:** faster-whisper (STT), Piper (TTS), openWakeWord
- **Messaging:** MQTT between the core server and Raspberry Pi room nodes

## Status
Early: this repo is a fresh start. Code is being added step by step.

## Setup
Copy `.env.example` to `.env` and fill in your own values. `.env` is never committed.

This repo uses pre-commit hooks to keep secrets, data, audio and model files out of git:

```bash
pip install pre-commit
pre-commit install
```
