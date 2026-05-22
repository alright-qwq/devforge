"""SQLite database for DevForge persistence."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


class Database:
    """Persistent storage for conversations, tasks, context, and decisions."""

    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                agent       TEXT    NOT NULL,
                role        TEXT    NOT NULL,
                content     TEXT    NOT NULL,
                metadata    TEXT,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT    NOT NULL,
                description TEXT,
                status      TEXT    DEFAULT 'pending',
                priority    INTEGER DEFAULT 0,
                complexity  TEXT,
                parent_id   INTEGER,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (parent_id) REFERENCES tasks(id)
            );

            CREATE TABLE IF NOT EXISTS context_snapshots (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                key         TEXT    NOT NULL UNIQUE,
                value       TEXT    NOT NULL,
                updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS decisions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT    NOT NULL,
                context     TEXT,
                decision    TEXT    NOT NULL,
                rationale   TEXT,
                agent       TEXT,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_conv_agent   ON conversations(agent);
            CREATE INDEX IF NOT EXISTS idx_conv_time    ON conversations(created_at);
            CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
        """)
        self.conn.commit()

    # ── conversations ──────────────────────────────────────────────

    def add_message(self, agent: str, role: str, content: str, metadata: Optional[dict] = None) -> int:
        cursor = self.conn.execute(
            "INSERT INTO conversations (agent, role, content, metadata) VALUES (?, ?, ?, ?)",
            (agent, role, content, json.dumps(metadata or {}, ensure_ascii=False)),
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_messages(self, agent: str, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM conversations WHERE agent = ? ORDER BY created_at ASC LIMIT ?",
            (agent, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def clear_messages(self, agent: str) -> None:
        self.conn.execute("DELETE FROM conversations WHERE agent = ?", (agent,))
        self.conn.commit()

    # ── tasks ──────────────────────────────────────────────────────

    def add_task(
        self, title: str, description: str = "",
        priority: int = 0, parent_id: Optional[int] = None, complexity: str = ""
    ) -> int:
        cursor = self.conn.execute(
            "INSERT INTO tasks (title, description, priority, parent_id, complexity) VALUES (?, ?, ?, ?, ?)",
            (title, description, priority, parent_id, complexity),
        )
        self.conn.commit()
        return cursor.lastrowid

    def update_task(self, task_id: int, **kwargs: Any) -> None:
        allowed = {"title", "description", "status", "priority", "complexity"}
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return
        updates["updated_at"] = datetime.now().isoformat()
        pairs = ", ".join(f"{k} = ?" for k in updates)
        self.conn.execute(
            f"UPDATE tasks SET {pairs} WHERE id = ?",
            (*updates.values(), task_id),
        )
        self.conn.commit()

    def get_tasks(self, status: Optional[str] = None) -> list[dict]:
        if status:
            rows = self.conn.execute(
                "SELECT * FROM tasks WHERE status = ? ORDER BY priority DESC, created_at DESC",
                (status,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM tasks ORDER BY priority DESC, created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_task(self, task_id: int) -> None:
        self.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        self.conn.commit()

    # ── context snapshots ──────────────────────────────────────────

    def set_context(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO context_snapshots (key, value, updated_at) VALUES (?, ?, ?)",
            (key, value, datetime.now().isoformat()),
        )
        self.conn.commit()

    def get_context(self, key: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT value FROM context_snapshots WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else None

    def list_context_keys(self) -> list[str]:
        rows = self.conn.execute("SELECT key FROM context_snapshots").fetchall()
        return [r["key"] for r in rows]

    # ── decisions ──────────────────────────────────────────────────

    def add_decision(
        self, title: str, decision: str, context: str = "",
        rationale: str = "", agent: str = ""
    ) -> int:
        cursor = self.conn.execute(
            "INSERT INTO decisions (title, context, decision, rationale, agent) VALUES (?, ?, ?, ?, ?)",
            (title, context, decision, rationale, agent),
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_decisions(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self.conn.close()
