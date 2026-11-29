#!/usr/bin/env python3
"""
Aiden Test Simulator
Simulates a voice node sending audio to Aiden Core
"""

import os
import sys
import paho.mqtt.client as mqtt
import json
import base64
import numpy as np
import soundfile as sf
from datetime import datetime
import time

MQTT_BROKER = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
ROOM_NAME = "test_room"
# Usage: python test_simulator.py [path/to/speech.wav]
TEST_AUDIO = sys.argv[1] if len(sys.argv) > 1 else "test_audio.wav"

def on_connect(client, userdata, flags, rc):
    print(f"✅ Connected to MQTT (rc: {rc})")
    client.subscribe(f"aiden/{ROOM_NAME}/speak")
    print(f"✅ Subscribed to aiden/{ROOM_NAME}/speak")

def on_message(client, userdata, msg):
    print(f"\n📥 Received response from Aiden Core!")
    payload = json.loads(msg.payload)
    print(f"📝 Text: {payload['text']}")
    
    # Decode and save audio
    audio_b64 = payload['audio_b64']
    audio_data = base64.b64decode(audio_b64)
    
    with open('aiden_response.wav', 'wb') as f:
        f.write(audio_data)
    
    print(f"🔊 Audio saved to: aiden_response.wav")
    print(f"▶️  Playing response...")
    
    import subprocess
    subprocess.run(['aplay', 'aiden_response.wav'])
    
    print("\n✅ Test complete!")

# Create MQTT client
client = mqtt.Client(client_id="test_simulator")
client.on_connect = on_connect
client.on_message = on_message

print("🧪 Aiden Test Simulator")
print("=" * 50)

# Connect to MQTT
print(f"📡 Connecting to MQTT broker...")
client.connect(MQTT_BROKER, MQTT_PORT, 60)
client.loop_start()

time.sleep(1)

# Step 1: Send wake word event
print(f"\n🔔 Sending wake word event...")
wake_payload = {
    "room": ROOM_NAME,
    "confidence": 0.95,
    "timestamp": datetime.now().timestamp()
}
client.publish(f"aiden/{ROOM_NAME}/wake", json.dumps(wake_payload))

time.sleep(0.5)

# Step 2: Generate test audio (simulated speech)
print(f"🎤 Generating test audio...")

# Load a short recording of someone speaking (not committed: audio stays out of git)
audio_data, sample_rate = sf.read(TEST_AUDIO)

# Convert to int16
audio_int16 = (audio_data * 32767).astype(np.int16)

# Encode as base64
audio_b64 = base64.b64encode(audio_int16.tobytes()).decode('utf-8')

audio_payload = {
    "room": ROOM_NAME,
    "audio": audio_b64,
    "sample_rate": sample_rate,
    "channels": 1,
    "format": "int16",
    "timestamp": datetime.now().timestamp()
}

print(f"📤 Sending audio to Aiden Core...")
client.publish(f"aiden/{ROOM_NAME}/audio", json.dumps(audio_payload))

print(f"\n⏳ Waiting for Aiden's response...")
print(f"   (This should take 2-5 seconds with your GPU)")

# Keep running to receive response
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("\n👋 Stopping simulator...")
    client.loop_stop()
    client.disconnect()
