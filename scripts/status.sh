#!/bin/bash
echo "🔍 Aiden System Status"
echo "======================================"
echo ""
echo "📡 Services:"
systemctl is-active ollama && echo "  ✅ Ollama" || echo "  ❌ Ollama"
systemctl is-active mosquitto && echo "  ✅ MQTT (Mosquitto)" || echo "  ❌ MQTT"
systemctl is-active redis-server && echo "  ✅ Redis" || echo "  ❌ Redis"
systemctl is-active aiden && echo "  ✅ AIDEN core" || echo "  ❌ AIDEN core"
echo ""
echo "🎮 GPU:"
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader
echo ""
echo "🤖 Ollama Models:"
ollama list
echo ""
echo "💾 Disk Space:"
df -h / | tail -1 | awk '{print "  Used: "$3" / "$2" ("$5")"}'
echo ""
echo "🧠 Memory:"
free -h | grep Mem | awk '{print "  Used: "$3" / "$2}'
echo ""
