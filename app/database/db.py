"""
SQLite Database module.
Stores ingested document metadata and chat Q&A history using standard SQL.
"""

import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Set

from app.config import DB_PATH

_initialized_dbs: Set[Path] = set()


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection and return rows as dictionary-like objects."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Create the `documents` and `chat_history` tables if they do not exist."""
    resolved = Path(db_path).resolve()
    if resolved in _initialized_dbs and resolved.exists():
        return
    with get_connection(resolved) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                chunk_count INTEGER NOT NULL,
                indexed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                sources TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    _initialized_dbs.add(resolved)


def save_indexed_documents(doc_counts: Dict[str, Dict], db_path: Path = DB_PATH) -> None:
    """Replace the indexed documents table with the latest ingestion summary."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM documents")
        for filename, info in doc_counts.items():
            conn.execute(
                "INSERT INTO documents (filename, file_type, chunk_count) VALUES (?, ?, ?)",
                (filename, info["file_type"], info["chunk_count"]),
            )
        conn.commit()


def list_indexed_documents(db_path: Path = DB_PATH) -> List[Dict]:
    """Retrieve all indexed document records from SQL."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT filename, file_type, chunk_count, indexed_at FROM documents ORDER BY filename"
        ).fetchall()
    return [dict(row) for row in rows]


def save_chat_turn(
    question: str,
    answer: str,
    sources: List[Dict],
    db_path: Path = DB_PATH,
) -> None:
    """Save a user question, chatbot answer, and cited sources to SQL."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_history (question, answer, sources) VALUES (?, ?, ?)",
            (question, answer, json.dumps(sources)),
        )
        conn.commit()


def get_chat_history(limit: int = 20, db_path: Path = DB_PATH) -> List[Dict]:
    """Fetch recent chat history rows from SQL."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, question, answer, sources, created_at FROM chat_history ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()

    history = []
    for row in rows:
        item = dict(row)
        item["sources"] = json.loads(item["sources"])
        history.append(item)
    return history
