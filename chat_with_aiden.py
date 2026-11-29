#!/usr/bin/env python3
"""
Chat with Aiden - Text Interface
Test Aiden's memory without needing a microphone
"""

import os
import paho.mqtt.client as mqtt
import json
import time
from datetime import datetime

MQTT_BROKER = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
ROOM = "chat_interface"

class AidenChatInterface:
    def __init__(self):
        self.mqtt_client = mqtt.Client(client_id="chat_interface")
        self.mqtt_client.on_connect = self.on_connect
        self.mqtt_client.on_message = self.on_message
        self.waiting_for_response = False
        self.current_user = os.environ.get("AIDEN_USER", "user")
        
    def on_connect(self, client, userdata, flags, rc):
        print(f"✅ Connected to Aiden Core")
        client.subscribe(f"aiden/{ROOM}/chat_response")
    
    def on_message(self, client, userdata, msg):
        if '/chat_response' in msg.topic:
            payload = json.loads(msg.payload)
            print(f"\n🤖 Aiden: {payload['text']}\n")
            self.waiting_for_response = False
    
    def send_message(self, text):
        """Send text message to Aiden"""
        payload = {
            'text': text,
            'user': self.current_user,
            'timestamp': datetime.now().timestamp()
        }
        
        self.mqtt_client.publish(f"aiden/{ROOM}/chat", json.dumps(payload))
        self.waiting_for_response = True
    
    def switch_user(self, name):
        """Switch between users"""
        self.current_user = name
        print(f"👤 Switched to: {name}")
    
    def run(self):
        """Main chat loop"""
        print("=" * 60)
        print("💬 AIDEN CHAT INTERFACE")
        print("=" * 60)
        print("🧠 Full memory enabled - Aiden remembers everything!")
        print("")
        print("Commands:")
        print("  /user NAME    - Switch user")
        print("  /quit         - Exit")
        print("")
        print("=" * 60)
        print(f"👤 Current user: {self.current_user}")
        print("")
        
        # Connect to MQTT
        self.mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        self.mqtt_client.loop_start()
        
        time.sleep(1)
        
        try:
            while True:
                # Get user input
                user_input = input(f"💬 {self.current_user}: ").strip()
                
                if not user_input:
                    continue
                
                # Handle commands
                if user_input.startswith('/'):
                    if user_input == '/quit':
                        print("\n👋 Goodbye!")
                        break
                    elif user_input.startswith('/user '):
                        name = user_input.split(' ', 1)[1]
                        self.switch_user(name)
                        continue
                    else:
                        print("❌ Unknown command")
                        continue
                
                # Send message to Aiden
                self.send_message(user_input)
                
                # Wait for response (with timeout)
                timeout = 30
                elapsed = 0
                while self.waiting_for_response and elapsed < timeout:
                    time.sleep(0.1)
                    elapsed += 0.1
                
                if self.waiting_for_response:
                    print("⚠️  Response timeout - is Aiden Core running?")
                    self.waiting_for_response = False
                
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
        finally:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()

if __name__ == "__main__":
    chat = AidenChatInterface()
    chat.run()
