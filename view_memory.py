#!/usr/bin/env python3
"""
View Aiden's Memory
See what Aiden remembers about you
"""

from memory_db import MemoryDB
from datetime import datetime
import sys

def view_conversations(db, user_name=None, limit=10):
    """View conversation history"""
    convos = db.get_recent_conversations(user_name, limit)
    
    if not convos:
        print("📭 No conversations found")
        return
    
    print(f"\n📜 Recent Conversations ({len(convos)}):")
    print("=" * 60)
    
    for convo in convos:
        timestamp = datetime.fromisoformat(convo['timestamp'])
        print(f"\n⏰ {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"👤 {convo['user_name']} (in {convo['room']})")
        print(f"💬 {convo['user_text']}")
        print(f"🤖 {convo['aiden_response']}")
        print("-" * 60)

def view_facts(db, user_name=None):
    """View stored facts"""
    facts = db.get_facts(user_name)
    
    if not facts:
        print("📭 No facts stored")
        return
    
    print(f"\n💡 Known Facts ({len(facts)}):")
    print("=" * 60)
    
    by_category = {}
    for fact in facts:
        category = fact['category'] or 'general'
        if category not in by_category:
            by_category[category] = []
        by_category[category].append(fact)
    
    for category, category_facts in by_category.items():
        print(f"\n📁 {category.upper()}:")
        for fact in category_facts:
            timestamp = datetime.fromisoformat(fact['timestamp'])
            print(f"  • {fact['fact_text']}")
            print(f"    (learned: {timestamp.strftime('%Y-%m-%d')})")

def view_users(db):
    """View all users"""
    cursor = db.conn.execute('SELECT * FROM users')
    users = cursor.fetchall()
    
    if not users:
        print("📭 No users found")
        return
    
    print(f"\n👥 Users ({len(users)}):")
    print("=" * 60)
    
    for user in users:
        created = datetime.fromisoformat(user['created_at'])
        last_seen = datetime.fromisoformat(user['last_seen'])
        print(f"\n👤 {user['name']}")
        print(f"   Created: {created.strftime('%Y-%m-%d %H:%M')}")
        print(f"   Last seen: {last_seen.strftime('%Y-%m-%d %H:%M')}")

def search_conversations(db, query):
    """Search conversations"""
    results = db.search_conversations(query=query, limit=10)
    
    if not results:
        print(f"📭 No conversations found matching '{query}'")
        return
    
    print(f"\n🔍 Search Results for '{query}' ({len(results)}):")
    print("=" * 60)
    
    for result in results:
        timestamp = datetime.fromisoformat(result['timestamp'])
        print(f"\n⏰ {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"👤 {result['user_name']}")
        print(f"💬 {result['user_text']}")
        print(f"🤖 {result['aiden_response']}")
        print("-" * 60)

def main():
    db = MemoryDB()
    
    print("=" * 60)
    print("🧠 AIDEN'S MEMORY VIEWER")
    print("=" * 60)
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == 'conversations':
            user = sys.argv[2] if len(sys.argv) > 2 else None
            view_conversations(db, user)
        
        elif command == 'facts':
            user = sys.argv[2] if len(sys.argv) > 2 else None
            view_facts(db, user)
        
        elif command == 'users':
            view_users(db)
        
        elif command == 'search':
            if len(sys.argv) < 3:
                print("Usage: python view_memory.py search <query>")
                return
            query = ' '.join(sys.argv[2:])
            search_conversations(db, query)
        
        else:
            print(f"Unknown command: {command}")
            print_help()
    else:
        # Show everything
        view_users(db)
        view_conversations(db, limit=5)
        view_facts(db)

def print_help():
    print("\nUsage:")
    print("  python view_memory.py                    - Show summary")
    print("  python view_memory.py conversations      - View all conversations")
    print("  python view_memory.py conversations NAME - View one user's conversations")
    print("  python view_memory.py facts              - View all facts")
    print("  python view_memory.py facts NAME         - View facts about one user")
    print("  python view_memory.py users              - View all users")
    print("  python view_memory.py search <query>     - Search conversations")

if __name__ == "__main__":
    main()
