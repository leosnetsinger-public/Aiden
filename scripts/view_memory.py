#!/usr/bin/env python3
"""Inspect what AIDEN has stored.

Usage:
    python -m scripts.view_memory                     summary: users, recent conversations, facts
    python -m scripts.view_memory conversations [NAME]
    python -m scripts.view_memory facts [NAME]
    python -m scripts.view_memory users
    python -m scripts.view_memory search QUERY
"""

import sys
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from sqlite3 import Row

from Aiden.memory_db import MemoryDB

RULE = "-" * 60


def _fmt(timestamp: str, pattern: str = "%Y-%m-%d %H:%M") -> str:
    return datetime.fromisoformat(timestamp).strftime(pattern)


def print_conversations(title: str, rows: Iterable[Row]) -> None:
    rows = list(rows)
    if not rows:
        print(f"\n{title}: none")
        return
    print(f"\n{title} ({len(rows)})\n{RULE}")
    for row in rows:
        print(f"{_fmt(row['timestamp'])}  {row['user_name']} in {row['room']}")
        print(f"  {row['user_name']}: {row['user_text']}")
        print(f"  aiden: {row['aiden_response']}")


def view_conversations(db: MemoryDB, user_name: str | None = None, limit: int = 10) -> None:
    print_conversations("Recent conversations", db.get_recent_conversations(user_name, limit))


def view_facts(db: MemoryDB, user_name: str | None = None) -> None:
    facts = db.get_facts(user_name)
    if not facts:
        print("\nFacts: none")
        return

    by_category: dict[str, list[Row]] = defaultdict(list)
    for fact in facts:
        by_category[fact["category"] or "general"].append(fact)

    print(f"\nFacts ({len(facts)})\n{RULE}")
    for category, category_facts in by_category.items():
        print(f"{category}:")
        for fact in category_facts:
            print(f"  - {fact['fact_text']}  (learned {_fmt(fact['timestamp'], '%Y-%m-%d')})")


def view_users(db: MemoryDB) -> None:
    users = db.conn.execute("SELECT * FROM users").fetchall()
    if not users:
        print("\nUsers: none")
        return
    print(f"\nUsers ({len(users)})\n{RULE}")
    for user in users:
        print(f"{user['name']}  created {_fmt(user['created_at'])}, "
              f"last seen {_fmt(user['last_seen'])}")


def main(argv: list[str]) -> int:
    db = MemoryDB()
    if not argv:
        view_users(db)
        view_conversations(db, limit=5)
        view_facts(db)
        return 0

    command, args = argv[0], argv[1:]
    user = args[0] if args else None
    if command == "conversations":
        view_conversations(db, user)
    elif command == "facts":
        view_facts(db, user)
    elif command == "users":
        view_users(db)
    elif command == "search" and args:
        query = " ".join(args)
        print_conversations(f"Matches for {query!r}", db.search_conversations(query=query))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
