# AIDEN

A local-first, privacy-first home AI voice assistant. Speech recognition, the language model, memory and text to speech all run on hardware at home. No audio or conversation data leaves the network.

## Architecture
- **Core server:** runs the LLM, memory and speech services.
- **Room nodes:** Raspberry Pi devices with a microphone array listen for the wake word and stream audio to the core server.
- **Messaging:** nodes and services communicate over MQTT.

## Stack
| Area | Technology |
|---|---|
| Language model | Gemma via [Ollama](https://ollama.com) |
| Memory / RAG | ChromaDB, SQLite, Redis |
| Speech to text | faster-whisper |
| Text to speech | Piper |
| Wake word | openWakeWord |
| Messaging | MQTT |

Planned: agent workflows with Google ADK and an HTTP API with FastAPI.

## Status
In active development. Components are being added to this repository incrementally.

## Setup
Copy `.env.example` to `.env` and fill in your own values. `.env` is never committed.

This repo uses pre-commit hooks and a CI workflow to keep secrets, data, audio and model files out of git:

```bash
pip install pre-commit
pre-commit install
```
