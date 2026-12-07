"""SQLite store for AIDEN's long-term memory: users, conversations and facts."""

import logging
import os
import sqlite3
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    voice_embedding BLOB,
    created_at TEXT,
    last_seen TEXT,
    preferences TEXT
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    room TEXT,
    user_id INTEGER,
    user_name TEXT,
    user_text TEXT NOT NULL,
    aiden_response TEXT NOT NULL,
    embedding_id TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    user_id INTEGER,
    category TEXT,
    fact_text TEXT NOT NULL,
    context TEXT,
    confidence REAL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_conv_timestamp ON conversations(timestamp);
CREATE INDEX IF NOT EXISTS idx_conv_user ON conversations(user_id);
CREATE INDEX IF NOT EXISTS idx_facts_user ON facts(user_id);
CREATE INDEX IF NOT EXISTS idx_facts_category ON facts(category);
"""


def default_db_path() -> Path:
    """Database location: $AIDEN_DATA_DIR/aiden_memory.db, or data/aiden_memory.db."""
    return Path(os.environ.get("AIDEN_DATA_DIR", "data")).expanduser() / "aiden_memory.db"


def _now() -> str:
    return datetime.now().isoformat()


class MemoryDB:
    def __init__(self, db_path: Path | str | None = None) -> None:
        db_path = Path(db_path) if db_path else default_db_path()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        # The core writes from MQTT and background threads, so allow cross-thread use.
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def add_user(self, name: str, voice_embedding: bytes | None = None) -> bool:
        """Add a user, or update the voice embedding and last-seen time if they exist."""
        try:
            self.conn.execute(
                """
                INSERT INTO users (name, voice_embedding, created_at, last_seen, preferences)
                VALUES (?, ?, ?, ?, '{}')
                ON CONFLICT(name) DO UPDATE SET
                    voice_embedding = excluded.voice_embedding,
                    last_seen = excluded.last_seen
                """,
                (name, voice_embedding, _now(), _now()),
            )
            self.conn.commit()
            return True
        except sqlite3.Error:
            logger.exception("Could not add user %s", name)
            return False

    def get_user(self, name: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM users WHERE name = ?", (name,)).fetchone()

    def get_user_by_id(self, user_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    def _user_id(self, name: str) -> int | None:
        user = self.get_user(name)
        return user["id"] if user else None

    def log_conversation(
        self,
        room: str,
        user_name: str,
        user_text: str,
        aiden_response: str,
        embedding_id: str | None = None,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO conversations
                (timestamp, room, user_id, user_name, user_text, aiden_response, embedding_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (_now(), room, self._user_id(user_name), user_name, user_text, aiden_response,
             embedding_id),
        )
        self.conn.commit()

    def add_fact(
        self,
        user_name: str,
        category: str,
        fact_text: str,
        context: str | None = None,
        confidence: float = 1.0,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO facts (timestamp, user_id, category, fact_text, context, confidence)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (_now(), self._user_id(user_name), category, fact_text, context, confidence),
        )
        self.conn.commit()

    def search_conversations(
        self, query: str | None = None, user_name: str | None = None, limit: int = 10
    ) -> list[sqlite3.Row]:
        """Newest conversations whose text contains the query (a plain substring match)."""
        sql = "SELECT * FROM conversations WHERE 1=1"
        params: list[object] = []
        if query:
            sql += " AND (user_text LIKE ? OR aiden_response LIKE ?)"
            params += [f"%{query}%", f"%{query}%"]
        if user_name:
            sql += " AND user_name = ?"
            params.append(user_name)
        sql += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        return self.conn.execute(sql, params).fetchall()

    def get_facts(
        self, user_name: str | None = None, category: str | None = None
    ) -> list[sqlite3.Row]:
        """Facts, newest first. An unknown user_name returns facts for everyone."""
        sql = "SELECT * FROM facts WHERE 1=1"
        params: list[object] = []
        if user_name:
            user_id = self._user_id(user_name)
            if user_id is not None:
                sql += " AND user_id = ?"
                params.append(user_id)
        if category:
            sql += " AND category = ?"
            params.append(category)
        sql += " ORDER BY timestamp DESC"
        return self.conn.execute(sql, params).fetchall()

    def get_recent_conversations(
        self, user_name: str | None = None, limit: int = 5
    ) -> list[sqlite3.Row]:
        return self.search_conversations(user_name=user_name, limit=limit)
