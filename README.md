# AIDEN

A local-first, privacy-first home AI voice assistant. Speech recognition, the language model, memory and text to speech all run on hardware at home. No audio or conversation data leaves the network.

## Architecture

```mermaid
flowchart LR
    subgraph Room["Room node (Raspberry Pi + mic array)"]
        WW[Wake word] --> MIC[Record speech]
    end
    subgraph Core["Core server (GPU)"]
        STT[faster-whisper<br/>speech to text]
        MEM[Memory<br/>SQLite + ChromaDB]
        LLM[Ollama<br/>Gemma 4 12B]
        TTS[Piper<br/>text to speech]
        STT --> MEM --> LLM --> TTS
        LLM -.facts.-> MEM
    end
    MIC -- "MQTT: aiden/&lt;room&gt;/audio" --> STT
    TTS -- "MQTT: aiden/&lt;room&gt;/speak" --> Room
```

- **Room nodes** listen for "hey AIDEN", record the request and send it to the core over MQTT.
- **The core** (`Aiden/aiden_core_memory.py`) transcribes it, pulls relevant memories, asks the local LLM, speaks the answer with Piper and sends the audio back to the room that asked.
- **Messaging** is MQTT (Mosquitto), so new rooms are just new subscribers.

### Memory
AIDEN remembers across conversations with three layers:

| Layer | Store | Used for |
|---|---|---|
| Semantic memory | ChromaDB, `all-MiniLM-L6-v2` embeddings on GPU | The most similar past exchanges are added to each prompt |
| Facts | SQLite | After each exchange the LLM extracts facts (preferences, people, dates, places, goals); recent facts are added to prompts |
| Conversation history | SQLite | The last few exchanges keep the conversation continuous |

Memory is kept per user; rooms map to users until speaker identification is built.

### MQTT topics
| Topic | Direction | Payload |
|---|---|---|
| `aiden/<room>/wake` | node → core | Wake word detected |
| `aiden/<room>/wake/check` | node → core | Audio to confirm the wake phrase; reply on `aiden/nodes/<room>/wake/detected` |
| `aiden/<room>/audio` | node → core | Base64 16-bit PCM speech plus sample rate |
| `aiden/<room>/speak` | core → node | Response text and base64 WAV audio |
| `aiden/<room>/chat` | client → core | Text message (testing without a microphone) |
| `aiden/<room>/chat_response` | core → client | Text response |

## Stack
| Area | Technology |
|---|---|
| Language model | Gemma 4 12B via [Ollama](https://ollama.com) (`infrastructure/ollama/Modelfile`) |
| Memory / RAG | ChromaDB, SQLite, sentence-transformers, Redis |
| Speech to text | faster-whisper (CUDA) |
| Text to speech | Piper |
| Wake word | openWakeWord on the room nodes |
| Messaging | MQTT (Mosquitto) |
| Runtime | Python 3.12, systemd, Ubuntu 24.04, NVIDIA GPU |

Planned: agent workflows with Google ADK, an HTTP API with FastAPI, speaker identification, and the room node code in this repository.

## Repository layout
| Path | What it is |
|---|---|
| `Aiden/aiden_core_memory.py` | The core service: MQTT, speech to text, memory, LLM, text to speech |
| `Aiden/memory_db.py` | SQLite layer for users, conversations and facts |
| `Aiden/config.py` | Loads the shared config and the server's local overrides |
| `config/` | `aiden_config.yaml` (shared) and an example of the local config |
| `infrastructure/ollama/Modelfile` | AIDEN's model and personality |
| `scripts/chat_with_aiden.py` | Text chat over MQTT, for testing without a microphone |
| `scripts/test_simulator.py` | Plays a recording through the full voice pipeline |
| `scripts/view_memory.py` (`python -m scripts.view_memory`) | Inspect what AIDEN has stored |
| `scripts/status.sh` | Health check for the services AIDEN depends on |
| `infrastructure/deploy/aiden.service`, `deploy.sh` | systemd unit and the update script |
| `docs/server-setup.md` | Setting up a new server |

## Configuration
- `config/aiden_config.yaml` holds shared defaults and is safe to publish.
- `config/aiden_config.local.yaml` (gitignored) holds household details: user names and which room belongs to whom. Start from `config/aiden_config.local.example.yaml`.
- `AIDEN_DATA_DIR` sets where databases, ChromaDB and voice models live (default `./data`). Data never goes into git.

## Deploying
Changes reach the AIDEN server through GitHub: merge a pull request into `main`, then on the server run:

```bash
~/aiden/deploy.sh
```

The script pulls `main`, installs any new dependencies and restarts the `aiden` systemd service. If the service does not come back up, it rolls back to the previous version automatically. It refuses to run if the server has uncommitted changes or is not on `main`, so nothing on the server is ever overwritten.

Settings (`AIDEN_SERVICE`, `AIDEN_BRANCH`, `AIDEN_VENV`, `AIDEN_WAIT`) can be set in `.env`. Setting up a server from scratch is covered in [docs/server-setup.md](docs/server-setup.md).

## Development
```bash
pip install -r requirements-dev.txt
python -m pytest
```

Pre-commit hooks and CI keep secrets, data, audio and model files out of git:

```bash
pip install pre-commit
pre-commit install
```
