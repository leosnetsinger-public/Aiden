#!/usr/bin/env python3
"""Pretend to be a room node: send a recording through the full voice pipeline.

Publishes a wake event and the audio, then saves AIDEN's spoken reply to
aiden_response.wav and plays it with aplay.

Usage:
    python scripts/test_simulator.py [path/to/speech.wav]

Recordings are not committed; use any short WAV of someone speaking.
"""

import base64
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from typing import Any

import numpy as np
import paho.mqtt.client as mqtt
import soundfile as sf

MQTT_BROKER = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
ROOM_NAME = "test_room"
RESPONSE_FILE = "aiden_response.wav"


def on_connect(client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any) -> None:
    print(f"Connected to MQTT ({reason_code})")
    client.subscribe(f"aiden/{ROOM_NAME}/speak")


def on_message(client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
    payload = json.loads(msg.payload)
    print(f"Reply: {payload['text']}")
    with open(RESPONSE_FILE, "wb") as f:
        f.write(base64.b64decode(payload["audio_b64"]))
    print(f"Saved to {RESPONSE_FILE}, playing")
    subprocess.run(["aplay", RESPONSE_FILE])


def main(audio_file: str) -> None:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test_simulator")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    client.loop_start()
    time.sleep(1)

    client.publish(
        f"aiden/{ROOM_NAME}/wake",
        json.dumps({"room": ROOM_NAME, "confidence": 0.95, "timestamp": datetime.now().timestamp()}),
    )
    time.sleep(0.5)

    # The core expects 16-bit PCM; soundfile reads floats in [-1, 1].
    audio_data, sample_rate = sf.read(audio_file)
    audio_int16 = (audio_data * 32767).astype(np.int16)
    client.publish(
        f"aiden/{ROOM_NAME}/audio",
        json.dumps({
            "room": ROOM_NAME,
            "audio": base64.b64encode(audio_int16.tobytes()).decode("utf-8"),
            "sample_rate": sample_rate,
            "channels": 1,
            "format": "int16",
            "timestamp": datetime.now().timestamp(),
        }),
    )
    print(f"Sent {audio_file}; waiting for a reply (Ctrl+C to stop)")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test_audio.wav")
