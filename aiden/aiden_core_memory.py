#!/usr/bin/env python3
"""AIDEN core service.

Listens on MQTT for wake events, audio and text chat from room nodes, then runs
speech to text (faster-whisper), a memory-aware LLM reply (Ollama) and text to
speech (Piper). Conversations go to SQLite and ChromaDB; facts extracted from
them go back into SQLite.
"""

import base64
import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import chromadb
import numpy as np
import paho.mqtt.client as mqtt
import requests
import soundfile as sf
from faster_whisper import WhisperModel
from sentence_transformers import SentenceTransformer

from aiden.config import CONFIG_PATH, load_config, resolve_data_dir
from aiden.memory_db import MemoryDB

# Log to stdout/stderr only; under systemd this goes to the journal,
# which rotates itself.
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s - %(message)s",
)
logger = logging.getLogger("AidenCore")

WAKE_PHRASES = ("hey aiden", "hey aidan", "hey ayden")
FALLBACK_REPLY = "I'm sorry, I encountered an error processing that."

# Fact extraction prompt. Doubled braces are literal braces in str.format().
FACT_PROMPT = """Analyze this conversation and extract important facts.
Return ONLY a JSON list of facts, or empty list [] if none.

Conversation:
User ({user_name}): {user_text}
Aiden: {response}

Extract facts about: preferences, people, dates, places, events, goals.
Format: [{{"category": "preference", "fact": "likes pizza"}}, ...]

JSON:
"""


def strip_think_tags(text: str) -> str:
    """Remove <think>...</think> blocks from model output."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


class AidenCoreMemory:
    """The core server: MQTT in, STT -> LLM with memory -> TTS, MQTT out."""

    def __init__(self, config_path: Path | str = CONFIG_PATH) -> None:
        self.config = load_config(config_path)
        self.data_dir = resolve_data_dir(self.config)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        household = self.config.get("household", {})
        self.current_user: str = household.get("default_user", "user")
        self.room_users: dict[str, str] = household.get("rooms", {})
        self.known_users: list[str] = household.get("users", [self.current_user])

        self.conversations: dict[str, dict[str, Any]] = {}

        self.init_memory_db()
        self.init_semantic_memory()
        self.init_mqtt()
        self.init_stt()
        self.init_redis()

        logger.info(
            "Core ready: model=%s, stt_device=%s, data_dir=%s",
            self.config["ollama"]["model"],
            self.config["stt"]["device"],
            self.data_dir,
        )

    # -- Setup ---------------------------------------------------------------

    def init_memory_db(self) -> None:
        """Open the SQLite memory database and make sure configured users exist."""
        self.memory_db = MemoryDB(self.data_dir / "aiden_memory.db")
        for name in self.known_users:
            if not self.memory_db.get_user(name):
                self.memory_db.add_user(name)
                logger.info("Created user %s", name)

    def init_semantic_memory(self) -> None:
        """Open the ChromaDB collection and load the sentence embedder."""
        persist_dir = self.data_dir / "chromadb"
        persist_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_client = chromadb.PersistentClient(path=str(persist_dir))
        self.semantic_memory = self.chroma_client.get_or_create_collection("conversations")

        self.embedder = SentenceTransformer("all-MiniLM-L6-v2")
        if self.config["stt"]["device"] == "cuda":
            try:
                self.embedder = self.embedder.to("cuda")
            except RuntimeError as e:
                # Keep running on CPU; embeddings are slower but still work.
                logger.warning("Embedder stays on CPU, could not use CUDA: %s", e)

    def init_mqtt(self) -> None:
        self.mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="aiden_core_memory")
        self.mqtt_client.on_connect = self.on_mqtt_connect
        self.mqtt_client.on_message = self.on_mqtt_message
        self.mqtt_client.connect(self.config["mqtt"]["broker"], self.config["mqtt"]["port"], 60)
        self.mqtt_client.loop_start()

    def init_stt(self) -> None:
        stt = self.config["stt"]
        self.whisper_model = WhisperModel(
            stt["model"], device=stt["device"], compute_type=stt["compute_type"]
        )

    def init_redis(self) -> None:
        """Connect to Redis for short-term memory; AIDEN runs without it."""
        try:
            import redis  # optional at runtime

            redis_cfg = self.config["redis"]
            self.redis_client = redis.Redis(
                host=redis_cfg["host"],
                port=redis_cfg["port"],
                db=redis_cfg["db"],
                decode_responses=True,
            )
            self.redis_client.ping()
        except Exception as e:
            logger.warning("Redis unavailable, continuing without it: %s", e)
            self.redis_client = None

    # -- MQTT ----------------------------------------------------------------

    def on_mqtt_connect(self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any) -> None:
        logger.info("MQTT connected (%s)", reason_code)
        for topic in ("wake", "audio", "status", "chat", "wake/check"):
            client.subscribe(f"aiden/+/{topic}")

    def on_mqtt_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        topic = msg.topic
        room = topic.split("/")[1]
        try:
            # Check wake/check before wake: both contain "/wake".
            if "/wake/check" in topic:
                self.handle_wake_check(room, msg.payload)
            elif "/wake" in topic:
                self.handle_wake_event(room, msg.payload)
            elif "/audio" in topic:
                self.handle_audio_message(room, msg.payload)
            elif "/chat" in topic:
                self.handle_chat_message(room, msg.payload)
        except Exception:
            logger.exception("Failed to handle message on %s", topic)

    def handle_wake_check(self, room: str, audio_data: bytes) -> None:
        """Transcribe a short clip and report whether it contains "hey aiden"."""
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(audio_data)
                tmp_path = tmp.name
            try:
                segments, _ = self.whisper_model.transcribe(
                    tmp_path, language="en", beam_size=1, vad_filter=True
                )
                text = " ".join(s.text for s in segments).strip().lower()
            finally:
                os.unlink(tmp_path)

            detected = any(phrase in text for phrase in WAKE_PHRASES)
            if detected:
                logger.info("Wake phrase detected in %s: %r", room, text)
            self.mqtt_client.publish(
                f"aiden/nodes/{room}/wake/detected",
                json.dumps({"detected": detected, "transcript": text}),
            )
        except Exception:
            logger.exception("Wake check failed for %s", room)

    def handle_wake_event(self, room: str, payload: bytes) -> None:
        data = json.loads(payload)
        logger.info("Wake word in %s", room)
        self.conversations[room] = {
            "wake_time": data["timestamp"],
            "state": "waiting_for_audio",
        }

    def handle_chat_message(self, room: str, payload: bytes) -> None:
        """Answer a text message (lets you test without a microphone)."""
        data = json.loads(payload)
        user_text = data.get("text", "")
        user_name = data.get("user", self.current_user)
        logger.info("Chat from %s in %s: %r", user_name, room, user_text)

        response = self.generate_response_with_memory(room, user_name, user_text)
        logger.info("Response: %r", response)

        self.mqtt_client.publish(
            f"aiden/{room}/chat_response",
            json.dumps({
                "target_room": room,
                "text": response,
                "user": user_name,
                "timestamp": datetime.now().timestamp(),
            }),
        )

    def handle_audio_message(self, room: str, payload: bytes) -> None:
        """Run the full voice pipeline for one utterance and log stage timings."""
        start = time.perf_counter()
        try:
            data = json.loads(payload)
            audio_array = np.frombuffer(base64.b64decode(data["audio"]), dtype=np.int16)
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                sf.write(tmp.name, audio_array, data["sample_rate"])
                audio_path = Path(tmp.name)

            try:
                t0 = time.perf_counter()
                text = self.transcribe_audio(str(audio_path))
                stt_time = time.perf_counter() - t0
                if len(text.strip()) < 3:
                    return

                user_name = self.identify_speaker(audio_path, room)

                t0 = time.perf_counter()
                response = self.generate_response_with_memory(room, user_name, text)
                llm_time = time.perf_counter() - t0

                t0 = time.perf_counter()
                audio_data = self.synthesize_speech(response)
                tts_time = time.perf_counter() - t0

                self.send_audio_to_node(room, audio_data, response)
            finally:
                audio_path.unlink(missing_ok=True)

            logger.info(
                "%s: %r -> %r (stt %.2fs, llm %.2fs, tts %.2fs, total %.2fs)",
                room, text, response, stt_time, llm_time, tts_time,
                time.perf_counter() - start,
            )
        except Exception:
            logger.exception("Audio pipeline failed for %s", room)

    def send_audio_to_node(self, room: str, audio_data: bytes, text: str) -> None:
        if not audio_data:
            return
        self.mqtt_client.publish(
            f"aiden/{room}/speak",
            json.dumps({
                "target_room": room,
                "text": text,
                "audio_b64": base64.b64encode(audio_data).decode("utf-8"),
                "timestamp": datetime.now().timestamp(),
            }),
        )

    # -- Speech --------------------------------------------------------------

    def transcribe_audio(self, audio_path: str) -> str:
        segments, _ = self.whisper_model.transcribe(
            audio_path,
            language=self.config["stt"]["language"],
            beam_size=5,
            vad_filter=True,
        )
        return " ".join(s.text for s in segments).strip()

    def identify_speaker(self, audio_path: Path, room: str) -> str:
        """Return who is speaking.

        Speaker recognition is planned; for now each room maps to a user in the
        local config, falling back to the default user.
        """
        return self.room_users.get(room, self.current_user)

    def synthesize_speech(self, text: str) -> bytes:
        """Render text to WAV bytes with the Piper CLI."""
        # Relative voice model paths live under the data directory.
        model_path = Path(self.config["tts"]["model_path"]).expanduser()
        if not model_path.is_absolute():
            model_path = self.data_dir / model_path

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            out_path = Path(tmp.name)
        try:
            subprocess.run(
                ["piper", "--model", str(model_path), "--output_file", str(out_path)],
                input=text.encode("utf-8"),
                capture_output=True,
                timeout=10,
            )
            return out_path.read_bytes()
        finally:
            out_path.unlink(missing_ok=True)

    # -- Text chat -----------------------------------------------------------

    def set_user(self, user_name: str) -> None:
        """Set the user for the text chat interface."""
        self.current_user = user_name
        logger.info("User set to %s", user_name)

    def chat(self, message: str, stream: bool = False) -> str | Iterator[str]:
        """Text chat entry point: a full reply, or a token iterator if stream=True."""
        if stream:
            return self._chat_stream(message)
        return self.generate_response_with_memory("text_chat", self.current_user, message)

    def _chat_stream(self, message: str) -> Iterator[str]:
        """Yield reply tokens as Ollama produces them, then save the exchange."""
        prompt = self.build_prompt(message, self.build_memory_context_for(self.current_user, message))
        ollama_cfg = self.config["ollama"]
        try:
            response = requests.post(
                self._ollama_url(),
                json=self._ollama_request(prompt, stream=True),
                stream=True,
                timeout=ollama_cfg["timeout"],
            )
            full_response = ""
            for line in response.iter_lines():
                if line:
                    token = json.loads(line).get("response", "")
                    full_response += token
                    yield token
        except Exception:
            logger.exception("Streaming reply failed")
            yield "I'm sorry, I encountered an error."
            return

        # Save in the background so the caller is not kept waiting.
        threading.Thread(
            target=self._log_after_stream,
            args=("text_chat", self.current_user, message, strip_think_tags(full_response)),
        ).start()

    def _log_after_stream(self, room: str, user_name: str, user_text: str, response: str) -> None:
        try:
            self.log_to_memory(room, user_name, user_text, response)
            self.extract_and_store_facts(user_name, user_text, response)
        except Exception:
            logger.exception("Failed to save streamed conversation")

    # -- LLM and memory ------------------------------------------------------

    def generate_response_with_memory(self, room: str, user_name: str, user_text: str) -> str:
        """Answer using memory, then save the exchange and any new facts."""
        memory_context = self.build_memory_context_for(user_name, user_text)
        response = self.generate_llm_response(user_name, user_text, memory_context)
        self.log_to_memory(room, user_name, user_text, response)
        self.extract_and_store_facts(user_name, user_text, response)
        return response

    def build_memory_context_for(self, user_name: str, user_text: str) -> str:
        """Gather related past conversations, known facts and recent turns."""
        return self.build_memory_context(
            self.search_semantic_memory(user_text, user_name),
            self.memory_db.get_facts(user_name),
            self.memory_db.get_recent_conversations(user_name, limit=3),
        )

    def search_semantic_memory(
        self, query: str, user_name: str | None = None, n_results: int = 3
    ) -> list[str]:
        """Return past exchanges most similar to the query."""
        try:
            results = self.semantic_memory.query(
                query_embeddings=[self.embedder.encode(query).tolist()],
                n_results=n_results,
                where={"user": user_name} if user_name else None,
            )
            return results.get("documents", [[]])[0]
        except Exception as e:
            logger.warning("Semantic search failed: %s", e)
            return []

    @staticmethod
    def build_memory_context(
        relevant_memories: list[str], user_facts: list[Any], recent_convos: list[Any]
    ) -> str:
        """Format memory for the prompt, keeping each section short."""
        context = ""
        if relevant_memories:
            context += "\nRelevant past conversations:\n"
            context += "".join(f"- {m}\n" for m in relevant_memories[:2])
        if user_facts:
            context += "\nKnown facts:\n"
            context += "".join(f"- {f['fact_text']}\n" for f in user_facts[:5])
        if recent_convos:
            context += "\nRecent conversation:\n"
            context += "".join(
                f"User: {c['user_text']}\nAiden: {c['aiden_response']}\n" for c in recent_convos[:2]
            )
        return context

    @staticmethod
    def build_prompt(user_text: str, memory_context: str) -> str:
        system_prompt = (
            f"{memory_context}\n\n"
            'Use this context naturally. Never say "I remember" or "according to my memory."\n'
        )
        return f"{system_prompt}\n\nUser: {user_text}\n\nAiden:"

    def _ollama_url(self) -> str:
        return f"{self.config['ollama']['endpoint']}/api/generate"

    def _ollama_request(
        self, prompt: str, stream: bool = False, options: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        ollama_cfg = self.config["ollama"]
        return {
            "model": ollama_cfg["model"],
            "prompt": prompt,
            "stream": stream,
            "keep_alive": ollama_cfg["keep_alive"],
            "think": False,
            "options": options or {
                "temperature": ollama_cfg["temperature"],
                "num_predict": ollama_cfg["max_tokens"],
            },
        }

    def generate_llm_response(self, user_name: str, user_text: str, memory_context: str) -> str:
        """Get a single, complete reply from Ollama."""
        prompt = self.build_prompt(user_text, memory_context)
        ollama_cfg = self.config["ollama"]
        try:
            response = requests.post(
                self._ollama_url(), json=self._ollama_request(prompt), timeout=ollama_cfg["timeout"]
            )
            return strip_think_tags(response.json()["response"])
        except Exception:
            logger.exception("LLM request failed")
            return FALLBACK_REPLY

    def log_to_memory(self, room: str, user_name: str, user_text: str, response: str) -> None:
        """Save the exchange to SQLite and index it in ChromaDB."""
        self.memory_db.log_conversation(room, user_name, user_text, response)
        try:
            combined_text = f"{user_text} | {response}"
            now = datetime.now()
            self.semantic_memory.add(
                ids=[f"{user_name}_{now.timestamp()}"],
                embeddings=[self.embedder.encode(combined_text).tolist()],
                documents=[combined_text],
                metadatas=[{"user": user_name, "room": room, "timestamp": now.isoformat()}],
            )
        except Exception as e:
            logger.warning("Could not index conversation in ChromaDB: %s", e)

    def extract_and_store_facts(self, user_name: str, user_text: str, response: str) -> None:
        """Ask the LLM for facts in the exchange and store any it returns.

        Best effort: a slow model or malformed JSON just means no facts this turn.
        """
        prompt = FACT_PROMPT.format(user_name=user_name, user_text=user_text, response=response)
        try:
            result = requests.post(
                self._ollama_url(),
                json=self._ollama_request(prompt, options={"temperature": 0.3, "num_predict": 200}),
                timeout=15,
            )
            match = re.search(r"\[.*\]", result.json()["response"], re.DOTALL)
            if not match:
                return
            for fact in json.loads(match.group()):
                if isinstance(fact, dict) and "category" in fact and "fact" in fact:
                    self.memory_db.add_fact(
                        user_name, fact["category"], fact["fact"],
                        context=f"{user_text} -> {response}",
                    )
                    logger.info("Learned: %s", fact["fact"])
        except Exception as e:
            logger.debug("Fact extraction skipped: %s", e)

    # -- Main loop -----------------------------------------------------------

    def run(self) -> None:
        """Block until Ctrl+C; MQTT callbacks do the work on their own thread."""
        logger.info("AIDEN core running. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Shutting down")
        finally:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()


if __name__ == "__main__":
    AidenCoreMemory().run()
