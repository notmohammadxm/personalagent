from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        conn = sqlite3.connect(str(self.path), timeout=20)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def initialize(self):
        schema = """
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, details TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'todo', priority TEXT NOT NULL DEFAULT 'medium',
            due_at TEXT DEFAULT '', source TEXT DEFAULT 'manual',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, chat TEXT NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sources (
            id TEXT PRIMARY KEY, service TEXT NOT NULL, value TEXT NOT NULL,
            last_marker TEXT DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL, UNIQUE(service, value)
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT, service TEXT NOT NULL,
            title TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS goals (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT DEFAULT '',
            current_budget TEXT DEFAULT '', target_price TEXT DEFAULT '',
            notes TEXT DEFAULT '', status TEXT DEFAULT 'active', created_at TEXT NOT NULL
        );
        """
        with _LOCK, self.connect() as conn:
            conn.executescript(schema)

    def get_setting(self, key: str, default: str = "") -> str:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str):
        with _LOCK, self.connect() as conn:
            conn.execute(
                "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )

    def add_task(self, title: str, details: str = "", priority: str = "medium",
                 due_at: str = "", source: str = "manual") -> tuple[dict[str, Any], bool]:
        title = " ".join(title.strip().split())[:240]
        if not title:
            raise ValueError("Task title cannot be empty")
        priority = priority.lower()
        if priority not in {"low", "medium", "high", "urgent"}:
            priority = "medium"
        with _LOCK, self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status!='done' AND lower(title)=lower(?)", (title,)
            ).fetchone()
            if rows:
                return dict(rows), False
            now = utcnow()
            task_id = str(uuid.uuid4())
            conn.execute(
                "INSERT INTO tasks(id,title,details,status,priority,due_at,source,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (task_id, title, details, "todo", priority, due_at, source, now, now),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            return dict(row), True

    def list_tasks(self, status: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM tasks"
        args: tuple[Any, ...] = ()
        if status:
            sql += " WHERE status=?"
            args = (status,)
        sql += """ ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1
                   WHEN 'medium' THEN 2 ELSE 3 END,
                   CASE WHEN due_at='' THEN 1 ELSE 0 END, due_at, created_at DESC"""
        with self.connect() as conn:
            return [dict(row) for row in conn.execute(sql, args).fetchall()]

    def update_task(self, task_id: str, **fields):
        allowed = {"title", "details", "status", "priority", "due_at"}
        patch = {k: v for k, v in fields.items() if k in allowed}
        if not patch:
            return
        if "status" in patch and patch["status"] not in {"todo", "in_progress", "done"}:
            raise ValueError("Invalid task status")
        if "priority" in patch and patch["priority"] not in {"low", "medium", "high", "urgent"}:
            raise ValueError("Invalid task priority")
        patch["updated_at"] = utcnow()
        clause = ", ".join(f"{key}=?" for key in patch)
        with _LOCK, self.connect() as conn:
            conn.execute(f"UPDATE tasks SET {clause} WHERE id=?", (*patch.values(), task_id))

    def delete_task(self, task_id: str):
        with _LOCK, self.connect() as conn:
            conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))

    def save_message(self, chat: str, role: str, content: str):
        with _LOCK, self.connect() as conn:
            conn.execute(
                "INSERT INTO messages(chat,role,content,created_at) VALUES(?,?,?,?)",
                (chat, role, content, utcnow()),
            )

    def get_messages(self, chat: str, limit: int = 80) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?", (chat, limit)
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def add_memory(self, category: str, content: str):
        content = content.strip()
        if not content:
            return
        with _LOCK, self.connect() as conn:
            conn.execute(
                "INSERT INTO memories(id,category,content,created_at) VALUES(?,?,?,?)",
                (str(uuid.uuid4()), category[:60], content[:8000], utcnow()),
            )

    def search_memories(self, query: str = "", limit: int = 12) -> list[dict[str, Any]]:
        words = [w for w in query.lower().split() if len(w) > 2][:6]
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM memories ORDER BY created_at DESC LIMIT 300").fetchall()
        data = [dict(r) for r in rows]
        if words:
            data.sort(key=lambda x: sum(w in x["content"].lower() for w in words), reverse=True)
        return data[:limit]

    def add_source(self, service: str, value: str):
        value = value.strip()
        if not value:
            return
        with _LOCK, self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO sources(id,service,value,last_marker,enabled,created_at) VALUES(?,?,?,?,1,?)",
                (str(uuid.uuid4()), service, value, "", utcnow()),
            )

    def list_sources(self, service: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if service:
                rows = conn.execute("SELECT * FROM sources WHERE service=? ORDER BY created_at", (service,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM sources ORDER BY service,created_at").fetchall()
        return [dict(r) for r in rows]

    def update_source_marker(self, source_id: str, marker: str):
        with _LOCK, self.connect() as conn:
            conn.execute("UPDATE sources SET last_marker=? WHERE id=?", (marker, source_id))

    def delete_source(self, source_id: str):
        with _LOCK, self.connect() as conn:
            conn.execute("DELETE FROM sources WHERE id=?", (source_id,))

    def add_report(self, service: str, title: str, content: str):
        with _LOCK, self.connect() as conn:
            conn.execute(
                "INSERT INTO reports(service,title,content,created_at) VALUES(?,?,?,?)",
                (service, title, content[:20000], utcnow()),
            )

    def list_reports(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM reports ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def add_goal(self, title: str, url: str = "", current_budget: str = "",
                 target_price: str = "", notes: str = ""):
        with _LOCK, self.connect() as conn:
            conn.execute(
                "INSERT INTO goals(id,title,url,current_budget,target_price,notes,created_at) VALUES(?,?,?,?,?,?,?)",
                (str(uuid.uuid4()), title, url, current_budget, target_price, notes, utcnow()),
            )

    def list_goals(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM goals ORDER BY created_at DESC").fetchall()]
