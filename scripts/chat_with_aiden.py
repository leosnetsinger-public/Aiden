#!/usr/bin/env python3
"""Text chat with AIDEN over MQTT, for testing memory without a microphone.

Commands: /user NAME switches user, /quit exits.
"""

import json
import os
import threading
from datetime import datetime
from typing import Any

import paho.mqtt.client as mqtt

MQTT_BROKER = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
ROOM = "chat_interface"
REPLY_TIMEOUT = 30  # seconds


class AidenChatInterface:
    def __init__(self) -> None:
        self.current_user = os.environ.get("AIDEN_USER", "user")
        self.connected = threading.Event()
        self.reply_received = threading.Event()
        self.mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="chat_interface")
        self.mqtt_client.on_connect = self.on_connect
        self.mqtt_client.on_message = self.on_message

    def on_connect(self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any) -> None:
        client.subscribe(f"aiden/{ROOM}/chat_response")
        self.connected.set()

    def on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        payload = json.loads(msg.payload)
        print(f"\naiden: {payload['text']}\n")
        self.reply_received.set()

    def send_message(self, text: str) -> None:
        self.reply_received.clear()
        payload = {
            "text": text,
            "user": self.current_user,
            "timestamp": datetime.now().timestamp(),
        }
        self.mqtt_client.publish(f"aiden/{ROOM}/chat", json.dumps(payload))

    def run(self) -> None:
        self.mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        self.mqtt_client.loop_start()
        if not self.connected.wait(timeout=5):
            print(f"Could not connect to MQTT at {MQTT_BROKER}:{MQTT_PORT}")
            return
        print(f"Connected. Chatting as {self.current_user}. /user NAME to switch, /quit to exit.")

        try:
            while True:
                user_input = input(f"{self.current_user}: ").strip()
                if not user_input:
                    continue
                if user_input == "/quit":
                    break
                if user_input.startswith("/user "):
                    self.current_user = user_input.split(" ", 1)[1]
                    print(f"Now chatting as {self.current_user}")
                    continue
                if user_input.startswith("/"):
                    print("Unknown command")
                    continue

                self.send_message(user_input)
                if not self.reply_received.wait(timeout=REPLY_TIMEOUT):
                    print("No reply. Is the aiden service running?")
        except (KeyboardInterrupt, EOFError):
            print()
        finally:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()


if __name__ == "__main__":
    AidenChatInterface().run()
