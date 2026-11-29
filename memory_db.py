#!/usr/bin/env python3
"""
Aiden Memory Database
Handles conversation storage, user profiles, and facts
"""

import os
import sqlite3
from datetime import datetime
from pathlib import Path


def default_db_path():
    """Database location: $AIDEN_DATA_DIR/aiden_memory.db, or data/aiden_memory.db."""
    return Path(os.environ.get('AIDEN_DATA_DIR', 'data')).expanduser() / 'aiden_memory.db'


class MemoryDB:
    def __init__(self, db_path=None):
        """Initialize memory database"""
        db_path = Path(db_path) if db_path else default_db_path()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()
    
    def create_tables(self):
        """Create database schema"""
        
        # User profiles
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                name TEXT UNIQUE NOT NULL,
                voice_embedding BLOB,
                created_at TEXT,
                last_seen TEXT,
                preferences TEXT
            )
        ''')
        
        # Conversations
        self.conn.execute('''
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
            )
        ''')
        
        # Extracted facts
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL,
                user_id INTEGER,
                category TEXT,
                fact_text TEXT NOT NULL,
                context TEXT,
                confidence REAL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        ''')
        
        # Create indexes
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_conv_timestamp ON conversations(timestamp)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_conv_user ON conversations(user_id)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_facts_user ON facts(user_id)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_facts_category ON facts(category)')
        
        self.conn.commit()
    
    def add_user(self, name, voice_embedding=None):
        """Add or update user profile"""
        try:
            self.conn.execute('''
                INSERT INTO users (name, voice_embedding, created_at, last_seen, preferences)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    voice_embedding = excluded.voice_embedding,
                    last_seen = excluded.last_seen
            ''', (
                name,
                voice_embedding,
                datetime.now().isoformat(),
                datetime.now().isoformat(),
                '{}'
            ))
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Error adding user: {e}")
            return False
    
    def get_user(self, name):
        """Get user by name"""
        cursor = self.conn.execute('SELECT * FROM users WHERE name = ?', (name,))
        return cursor.fetchone()
    
    def get_user_by_id(self, user_id):
        """Get user by ID"""
        cursor = self.conn.execute('SELECT * FROM users WHERE id = ?', (user_id,))
        return cursor.fetchone()
    
    def log_conversation(self, room, user_name, user_text, aiden_response, embedding_id=None):
        """Log a conversation"""
        # Get user ID
        user = self.get_user(user_name)
        user_id = user['id'] if user else None
        
        self.conn.execute('''
            INSERT INTO conversations 
            (timestamp, room, user_id, user_name, user_text, aiden_response, embedding_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            datetime.now().isoformat(),
            room,
            user_id,
            user_name,
            user_text,
            aiden_response,
            embedding_id
        ))
        self.conn.commit()
    
    def add_fact(self, user_name, category, fact_text, context=None, confidence=1.0):
        """Add extracted fact"""
        user = self.get_user(user_name)
        user_id = user['id'] if user else None
        
        self.conn.execute('''
            INSERT INTO facts (timestamp, user_id, category, fact_text, context, confidence)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            datetime.now().isoformat(),
            user_id,
            category,
            fact_text,
            context,
            confidence
        ))
        self.conn.commit()
    
    def search_conversations(self, query=None, user_name=None, limit=10):
        """Search past conversations"""
        sql = 'SELECT * FROM conversations WHERE 1=1'
        params = []
        
        if query:
            sql += ' AND (user_text LIKE ? OR aiden_response LIKE ?)'
            params.extend([f'%{query}%', f'%{query}%'])
        
        if user_name:
            sql += ' AND user_name = ?'
            params.append(user_name)
        
        sql += ' ORDER BY timestamp DESC LIMIT ?'
        params.append(limit)
        
        cursor = self.conn.execute(sql, params)
        return cursor.fetchall()
    
    def get_facts(self, user_name=None, category=None):
        """Get facts about user"""
        sql = 'SELECT * FROM facts WHERE 1=1'
        params = []
        
        if user_name:
            user = self.get_user(user_name)
            if user:
                sql += ' AND user_id = ?'
                params.append(user['id'])
        
        if category:
            sql += ' AND category = ?'
            params.append(category)
        
        sql += ' ORDER BY timestamp DESC'
        
        cursor = self.conn.execute(sql, params)
        return cursor.fetchall()
    
    def get_recent_conversations(self, user_name=None, limit=5):
        """Get recent conversations"""
        sql = 'SELECT * FROM conversations WHERE 1=1'
        params = []
        
        if user_name:
            sql += ' AND user_name = ?'
            params.append(user_name)
        
        sql += ' ORDER BY timestamp DESC LIMIT ?'
        params.append(limit)
        
        cursor = self.conn.execute(sql, params)
        return cursor.fetchall()

