#!/usr/bin/env python3
"""
Aiden Core with Memory - Enhanced Interactive Version
Full conversation logging, semantic search, fact extraction, speaker ID
WITH: Streaming, Enhanced Personality, Simple Chat Interface
"""

import json
import re
import base64
import logging
from datetime import datetime
from pathlib import Path
import yaml
import paho.mqtt.client as mqtt
from faster_whisper import WhisperModel
import requests
import numpy as np
import soundfile as sf
import subprocess
import tempfile
from memory_db import MemoryDB
from config import CONFIG_PATH, load_config, resolve_data_dir
import chromadb
from sentence_transformers import SentenceTransformer

# Log to stdout/stderr only; under systemd this goes to the journal,
# which rotates itself.
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
)
logger = logging.getLogger('AidenCore')


def strip_think_tags(text):
    """Remove <think>...</think> blocks from model output"""
    return re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()

class AidenCoreMemory:
    def __init__(self, config_path=CONFIG_PATH):
        logger.info("🚀 Initializing Aiden Core with MEMORY...")

        self.config = load_config(config_path)
        self.data_dir = resolve_data_dir(self.config)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        household = self.config.get('household', {})
        self.current_user = household.get('default_user', 'user')
        self.room_users = household.get('rooms', {})
        self.known_users = household.get('users', [self.current_user])

        # Initialize memory systems
        self.init_memory_db()
        self.init_semantic_memory()
        self.init_mqtt()
        self.init_stt()
        self.init_redis()

        self.conversations = {}

        logger.info("✅ Aiden Core with Memory initialized!")
        logger.info(f"🎮 GPU Mode: {self.config['stt']['device']}")
        logger.info(f"🤖 LLM: {self.config['ollama']['model']}")
        logger.info(f"💾 Data: {self.data_dir}")
        logger.info(f"🧠 Memory: ENABLED (Long-term + Semantic)")

    def init_memory_db(self):
        """Initialize long-term memory database"""
        logger.info("💾 Initializing memory database...")
        self.memory_db = MemoryDB(self.data_dir / 'aiden_memory.db')

        # Create configured users if they don't exist
        for name in self.known_users:
            if not self.memory_db.get_user(name):
                self.memory_db.add_user(name)
                logger.info(f"✅ Created user: {name}")

        logger.info("✅ Memory database ready")

    def init_semantic_memory(self):
        """Initialize ChromaDB for semantic search"""
        logger.info("🔍 Initializing semantic memory...")

        # Create ChromaDB client
        persist_dir = self.data_dir / "chromadb"
        persist_dir.mkdir(parents=True, exist_ok=True)
        
        self.chroma_client = chromadb.PersistentClient(path=str(persist_dir))
        
        # Get or create collection
        try:
            self.semantic_memory = self.chroma_client.get_collection("conversations")
        except:
            self.semantic_memory = self.chroma_client.create_collection("conversations")
        
        # Load embedding model (runs on GPU!)
        logger.info("📥 Loading embedding model...")
        self.embedder = SentenceTransformer('all-MiniLM-L6-v2')
        # Move to GPU if available, with a safe fallback to CPU
        if self.config['stt']['device'] == 'cuda':
            try:
                self.embedder = self.embedder.to('cuda')
                logger.info("✅ Embedder on GPU")
            except RuntimeError as e:
                logger.warning(
                    f"⚠️ Could not move embedder to GPU ({e}). "
                    "Falling back to CPU — embeddings will be slower, "
                    "but AIDEN will keep running. Check `nvidia-smi` "
                    "and the NVIDIA driver if this is unexpected."
                )
        
        logger.info("✅ Semantic memory ready")
    
    def init_mqtt(self):
        """Initialize MQTT"""
        logger.info("📡 Connecting to MQTT...")
        self.mqtt_client = mqtt.Client(client_id="aiden_core_memory")
        self.mqtt_client.on_connect = self.on_mqtt_connect
        self.mqtt_client.on_message = self.on_mqtt_message
        self.mqtt_client.connect(self.config['mqtt']['broker'], 
                                self.config['mqtt']['port'], 60)
        self.mqtt_client.loop_start()
    
    def on_mqtt_connect(self, client, userdata, flags, rc):
        logger.info(f"✅ MQTT Connected (rc: {rc})")
        client.subscribe("aiden/+/wake")
        client.subscribe("aiden/+/audio")
        client.subscribe("aiden/+/status")
        client.subscribe("aiden/+/chat")  # For text chat interface
        client.subscribe("aiden/+/wake/check")
    
    def on_mqtt_message(self, client, userdata, msg):
        topic = msg.topic
        room = topic.split('/')[1]
        
        try:
            if '/wake/check' in topic:
                self.handle_wake_check(room, msg.payload)
            elif '/wake' in topic:
                self.handle_wake_event(room, msg.payload)
            elif '/audio' in topic:
                self.handle_audio_message(room, msg.payload)
            elif '/chat' in topic:
                self.handle_chat_message(room, msg.payload)
        except Exception as e:
            logger.error(f"❌ Error: {e}")
            import traceback
            traceback.print_exc()
    

    def handle_wake_check(self, room, audio_data):
        """Check if audio contains the wake phrase Hey AIDEN"""
        import tempfile, os
        try:
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
                tmp.write(audio_data)
                tmp_path = tmp.name
            segments, info = self.whisper_model.transcribe(
                tmp_path, language='en', beam_size=1, vad_filter=True
            )
            text = ' '.join([s.text for s in segments]).strip().lower()
            os.unlink(tmp_path)
            detected = 'hey aiden' in text or 'hey aidan' in text or 'hey ayden' in text
            if detected:
                logger.info(f"Wake phrase detected in {room}: '{text}'")
            self.mqtt_client.publish(
                f"aiden/nodes/{room}/wake/detected",
                json.dumps({"detected": detected, "transcript": text})
            )
        except Exception as e:
            logger.error(f"Wake check error: {e}")

    def handle_wake_event(self, room, payload):
        data = json.loads(payload)
        logger.info(f"🔔 Wake word in {room}")
        self.conversations[room] = {
            'wake_time': data['timestamp'],
            'state': 'waiting_for_audio'
        }
    
    def handle_chat_message(self, room, payload):
        """Handle text chat messages (for testing without mic)"""
        data = json.loads(payload)
        user_text = data.get('text', '')
        user_name = data.get('user', self.current_user)
        
        logger.info(f"💬 Chat from {user_name} in {room}: '{user_text}'")
        
        # Generate response with memory
        response = self.generate_response_with_memory(room, user_name, user_text)
        
        logger.info(f"🤖 Response: '{response}'")
        
        # Send back via MQTT
        response_payload = {
            'target_room': room,
            'text': response,
            'user': user_name,
            'timestamp': datetime.now().timestamp()
        }
        self.mqtt_client.publish(f"aiden/{room}/chat_response", json.dumps(response_payload))
    
    def handle_audio_message(self, room, payload):
        logger.info(f"🎤 Processing audio from {room}")
        start_time = datetime.now()
        
        try:
            data = json.loads(payload)
            audio_bytes = base64.b64decode(data['audio'])
            audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
            
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
                sf.write(tmp.name, audio_array, data['sample_rate'])
                audio_path = tmp.name
            
            # STT
            stt_start = datetime.now()
            text = self.transcribe_audio(audio_path)
            stt_time = (datetime.now() - stt_start).total_seconds()
            logger.info(f"💬 [{stt_time:.2f}s] '{text}'")
            
            if not text or len(text.strip()) < 3:
                Path(audio_path).unlink()
                return
            
            # Speaker ID would go here (future)
            user_name = self.identify_speaker(audio_path, room)
            
            # LLM with memory
            llm_start = datetime.now()
            response = self.generate_response_with_memory(room, user_name, text)
            llm_time = (datetime.now() - llm_start).total_seconds()
            logger.info(f"🤖 [{llm_time:.2f}s] '{response}'")
            
            # TTS
            tts_start = datetime.now()
            audio_data = self.synthesize_speech(response)
            tts_time = (datetime.now() - tts_start).total_seconds()
            
            self.send_audio_to_node(room, audio_data, response)
            
            total = (datetime.now() - start_time).total_seconds()
            logger.info(f"⏱️  Total: {total:.2f}s")
            
            Path(audio_path).unlink()
            
        except Exception as e:
            logger.error(f"❌ Error: {e}")
            import traceback
            traceback.print_exc()
    
    def identify_speaker(self, audio_path, room):
        """Identify who is speaking (placeholder for now)"""
        # For now, use the room-to-user mapping from the local config
        return self.room_users.get(room, self.current_user)
    
    def set_user(self, user_name):
        """Set current user for chat interface"""
        self.current_user = user_name
        logger.info(f"👤 User set to: {user_name}")
    
    def chat(self, message, stream=False):
        """
        Simple chat method for text-based interaction (web/CLI)
        Can return streaming or complete response
        """
        if stream:
            # Return generator for streaming
            return self._chat_stream(message)
        else:
            # Return complete response
            return self.generate_response_with_memory("text_chat", self.current_user, message)
    
    def _chat_stream(self, message):
        """Generate streaming response"""
        # Get memory context first
        relevant_memories = self.search_semantic_memory(message, self.current_user)
        user_facts = self.memory_db.get_facts(self.current_user)
        recent_convos = self.memory_db.get_recent_conversations(self.current_user, limit=3)
        memory_context = self.build_memory_context(relevant_memories, user_facts, recent_convos)
        
        # Build enhanced system prompt
        system_prompt = f"""
{memory_context}

Use this context naturally. Never say "I remember" or "according to my memory."
"""







        
        prompt = f"{system_prompt}\n\nUser: {message}\n\nAiden:"
        
        try:
            # Stream from Ollama
            response = requests.post(
                f"{self.config['ollama']['endpoint']}/api/generate",
                json={
                    "model": self.config['ollama']['model'],
                    "prompt": prompt,
                    "stream": True,
                    "think": False,
                    "options": {
                        "temperature": self.config['ollama']['temperature'],
                        "num_predict": self.config['ollama']['max_tokens']
                    }
                },
                stream=True,
                timeout=30
            )
            
            full_response = ""
            for line in response.iter_lines():
                if line:
                    chunk = json.loads(line)
                    if 'response' in chunk:
                        token = chunk['response']
                        full_response += token
                        yield token
            
            # After streaming completes, log to memory
            import threading
            threading.Thread(
                target=self._log_after_stream,
                args=("text_chat", self.current_user, message, strip_think_tags(full_response))
            ).start()
            
        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield "I'm sorry, I encountered an error."
    
    def _log_after_stream(self, room, user_name, user_text, response):
        """Log conversation after streaming completes"""
        try:
            self.log_to_memory(room, user_name, user_text, response)
            self.extract_and_store_facts(user_name, user_text, response)
        except Exception as e:
            logger.error(f"Logging error: {e}")
    
    def generate_response_with_memory(self, room, user_name, user_text):
        """Generate response using memory context"""
        
        # 1. Search semantic memory for relevant past conversations
        relevant_memories = self.search_semantic_memory(user_text, user_name)
        
        # 2. Get recent facts about this user
        user_facts = self.memory_db.get_facts(user_name)
        
        # 3. Get recent conversation history
        recent_convos = self.memory_db.get_recent_conversations(user_name, limit=3)
        
        # 4. Build context-aware prompt
        memory_context = self.build_memory_context(relevant_memories, user_facts, recent_convos)
        
        # 5. Generate response
        response = self.generate_llm_response(user_name, user_text, memory_context)
        
        # 6. Log conversation to memory
        self.log_to_memory(room, user_name, user_text, response)
        
        # 7. Extract and store facts (async in background ideally)
        self.extract_and_store_facts(user_name, user_text, response)
        
        return response
    
    def search_semantic_memory(self, query, user_name=None, n_results=3):
        """Search past conversations by semantic similarity"""
        try:
            # Generate embedding for query
            query_embedding = self.embedder.encode(query).tolist()
            
            # Search ChromaDB
            results = self.semantic_memory.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where={"user": user_name} if user_name else None
            )
            
            return results.get('documents', [[]])[0]
        except Exception as e:
            logger.warning(f"Semantic search error: {e}")
            return []
    
    def build_memory_context(self, relevant_memories, user_facts, recent_convos):
        """Build memory context for LLM"""
        context = ""
        
        # Add relevant past conversations
        if relevant_memories:
            context += "\nRelevant past conversations:\n"
            for memory in relevant_memories[:2]:
                context += f"- {memory}\n"
        
        # Add known facts
        if user_facts:
            context += "\nKnown facts:\n"
            for fact in user_facts[:5]:
                context += f"- {fact['fact_text']}\n"
        
        # Add recent context
        if recent_convos:
            context += "\nRecent conversation:\n"
            for convo in recent_convos[:2]:
                context += f"User: {convo['user_text']}\nAiden: {convo['aiden_response']}\n"
        
        return context
    
    def generate_llm_response(self, user_name, user_text, memory_context):
        """Generate response from Ollama with memory context"""
        
        system_prompt = f"""{memory_context}

Use this context naturally. Never say "I remember" or "according to my memory."
"""
        
        prompt = f"{system_prompt}\n\nUser: {user_text}\n\nAiden:"
        
        try:
            response = requests.post(
                f"{self.config['ollama']['endpoint']}/api/generate",
                json={
                    "model": self.config['ollama']['model'],
                    "prompt": prompt,
                    "stream": False,
                    "think": False,
                    "options": {
                        "temperature": self.config['ollama']['temperature'],
                        "num_predict": self.config['ollama']['max_tokens']
                    }
                },
                timeout=30
            )
            
            raw = response.json()["response"].strip()
            return re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        except Exception as e:
            logger.error(f"LLM error: {e}")
            return "I'm sorry, I encountered an error processing that."
    
    def log_to_memory(self, room, user_name, user_text, response):
        """Log conversation to all memory systems"""
        
        # 1. Log to SQLite
        self.memory_db.log_conversation(room, user_name, user_text, response)
        
        # 2. Add to ChromaDB for semantic search
        try:
            # Create combined text for embedding
            combined_text = f"{user_text} | {response}"
            embedding = self.embedder.encode(combined_text).tolist()
            
            # Generate unique ID
            doc_id = f"{user_name}_{datetime.now().timestamp()}"
            
            self.semantic_memory.add(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[combined_text],
                metadatas=[{
                    "user": user_name,
                    "room": room,
                    "timestamp": datetime.now().isoformat()
                }]
            )
        except Exception as e:
            logger.warning(f"ChromaDB error: {e}")
    
    def extract_and_store_facts(self, user_name, user_text, response):
        """Extract facts from conversation using LLM"""
        
        # Use LLM to extract structured facts
        extract_prompt = f"""Analyze this conversation and extract important facts.
Return ONLY a JSON list of facts, or empty list [] if none.

Conversation:
User ({user_name}): {user_text}
Aiden: {response}

Extract facts about: preferences, people, dates, places, events, goals.
Format: [{{"category": "preference", "fact": "likes pizza"}}, ...]

JSON:
"""
        
        try:
            result = requests.post(
                f"{self.config['ollama']['endpoint']}/api/generate",
                json={
                    "model": self.config['ollama']['model'],
                    "prompt": extract_prompt,
                    "stream": False,
                    "think": False,
                    "options": {"temperature": 0.3, "num_predict": 200}
                },
                timeout=15
            )
            
            facts_text = result.json()['response'].strip()
            
            # Try to parse JSON
            import re
            json_match = re.search(r'\[.*\]', facts_text, re.DOTALL)
            if json_match:
                facts = json.loads(json_match.group())
                
                for fact in facts:
                    if isinstance(fact, dict) and 'category' in fact and 'fact' in fact:
                        self.memory_db.add_fact(
                            user_name,
                            fact['category'],
                            fact['fact'],
                            context=f"{user_text} -> {response}"
                        )
                        logger.info(f"💡 Learned: {fact['fact']}")
        except Exception as e:
            logger.debug(f"Fact extraction skipped: {e}")
    
    def init_stt(self):
        logger.info("🎙️  Loading Whisper (GPU)...")
        self.whisper_model = WhisperModel(
            self.config['stt']['model'],
            device=self.config['stt']['device'],
            compute_type=self.config['stt']['compute_type']
        )
        logger.info("✅ Whisper loaded")
    
    def transcribe_audio(self, audio_path):
        segments, info = self.whisper_model.transcribe(
            audio_path,
            language=self.config['stt']['language'],
            beam_size=5,
            vad_filter=True
        )
        return ' '.join([s.text for s in segments]).strip()
    
    def init_redis(self):
        logger.info("💾 Connecting to Redis...")
        try:
            import redis
            self.redis_client = redis.Redis(
                host=self.config['redis']['host'],
                port=self.config['redis']['port'],
                db=self.config['redis']['db'],
                decode_responses=True
            )
            self.redis_client.ping()
            logger.info("✅ Redis connected")
        except Exception as e:
            logger.warning(f"⚠️  Redis unavailable: {e}")
            self.redis_client = None
    
    def synthesize_speech(self, text):
        # Relative voice model paths live under the data directory
        model_path = Path(self.config['tts']['model_path']).expanduser()
        if not model_path.is_absolute():
            model_path = self.data_dir / model_path

        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
            process = subprocess.Popen(
                ['piper', '--model', str(model_path), '--output_file', tmp.name],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            process.communicate(input=text.encode('utf-8'), timeout=10)
            
            with open(tmp.name, 'rb') as f:
                audio_data = f.read()
            
            Path(tmp.name).unlink()
            return audio_data
    
    def send_audio_to_node(self, room, audio_data, text):
        if not audio_data:
            return
        
        payload = {
            'target_room': room,
            'text': text,
            'audio_b64': base64.b64encode(audio_data).decode('utf-8'),
            'timestamp': datetime.now().timestamp()
        }
        
        self.mqtt_client.publish(f"aiden/{room}/speak", json.dumps(payload))
        logger.info(f"📤 Sent to {room}")
    
    def run(self):
        logger.info("=" * 60)
        logger.info("🎙️  AIDEN CORE WITH MEMORY RUNNING")
        logger.info(f"🎮 STT device: {self.config['stt']['device']}")
        logger.info(f"🤖 Model: {self.config['ollama']['model']}")
        logger.info(f"🔊 Voice: {Path(self.config['tts']['model_path']).stem}")
        logger.info("🧠 Memory: FULL (Long-term + Semantic + Facts)")
        logger.info("✨ Enhanced: Streaming + Personality + Chat Interface")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 60)
        
        try:
            while True:
                import time
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("\n👋 Shutting down...")
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()

if __name__ == "__main__":
    aiden = AidenCoreMemory()
    aiden.run()
