"""Local chat history with conversations.

The store used to keep a flat ``messages`` table. History needs conversations:
a migration adds ``conversations`` and a nullable ``conversation_id`` on messages
(backfilling the old rows into a «История» conversation), so existing databases
keep working.
"""

from __future__ import annotations

import logging

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

DEFAULT_CONVERSATION_TITLE = "История"


def _now() -> datetime:
    return datetime.now(UTC)


class ChatStore:
    """Local text history; audio and API secrets are deliberately excluded."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.available = True
        self._degraded_reason = ""
        try:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as connection:
                self._migrate(connection)
        except (OSError, sqlite3.Error) as exc:
            # Full disk / permission problems must not kill the whole app.
            self.available = False
            self._degraded_reason = str(exc) or exc.__class__.__name__
            logging.error(
                "Chat history is unavailable (%s); the session continues without saving.",
                self._degraded_reason,
                exc_info=True,
            )

    def _connect(self) -> sqlite3.Connection:
        try:
            db = sqlite3.connect(self.database_path)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=5000")
        except sqlite3.Error as exc:
            raise OSError(f"История чата недоступна: {exc}") from exc
        return db

    # ------------------------------------------------------------------ schema
    def _migrate(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(messages)").fetchall()
        }
        if "conversation_id" not in columns:
            connection.execute("ALTER TABLE messages ADD COLUMN conversation_id INTEGER")
        # backfill messages that predate conversations
        orphan = connection.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id IS NULL"
        ).fetchone()[0]
        if orphan:
            stamp = _now().isoformat()
            cursor = connection.execute(
                "INSERT INTO conversations(title, created_at, updated_at, is_active) VALUES (?, ?, ?, 1)",
                (DEFAULT_CONVERSATION_TITLE, stamp, stamp),
            )
            connection.execute(
                "UPDATE messages SET conversation_id = ? WHERE conversation_id IS NULL",
                (cursor.lastrowid,),
            )
        if not self._active_id(connection):
            row = connection.execute(
                "SELECT id FROM conversations ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
            if row:
                connection.execute(
                    "UPDATE conversations SET is_active = 1 WHERE id = ?", (row[0],)
                )
            else:
                stamp = _now().isoformat()
                connection.execute(
                    "INSERT INTO conversations(title, created_at, updated_at, is_active) VALUES (?, ?, ?, 1)",
                    (DEFAULT_CONVERSATION_TITLE, stamp, stamp),
                )

    @staticmethod
    def _active_id(connection: sqlite3.Connection) -> int | None:
        row = connection.execute(
            "SELECT id FROM conversations WHERE is_active = 1 ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        return int(row[0]) if row else None

    # ------------------------------------------------------------- conversations
    def active_conversation(self) -> int:
        with self._connect() as db:
            active = self._active_id(db)
            if active is not None:
                return active
            stamp = _now().isoformat()
            cursor = db.execute(
                "INSERT INTO conversations(title, created_at, updated_at, is_active) VALUES (?, ?, ?, 1)",
                (DEFAULT_CONVERSATION_TITLE, stamp, stamp),
            )
            return int(cursor.lastrowid)

    def create_conversation(self, title: str = "Новый чат") -> int:
        stamp = _now().isoformat()
        clean = " ".join(str(title or "").split())[:80] or "Новый чат"
        with self._connect() as db:
            db.execute("UPDATE conversations SET is_active = 0")
            cursor = db.execute(
                "INSERT INTO conversations(title, created_at, updated_at, is_active) VALUES (?, ?, ?, 1)",
                (clean, stamp, stamp),
            )
            return int(cursor.lastrowid)

    def select_conversation(self, conversation_id: int) -> None:
        with self._connect() as db:
            db.execute("UPDATE conversations SET is_active = 0")
            db.execute(
                "UPDATE conversations SET is_active = 1 WHERE id = ?", (int(conversation_id),)
            )

    def rename_conversation(self, conversation_id: int, title: str) -> None:
        clean = " ".join(str(title or "").split())[:80]
        if not clean:
            return
        with self._connect() as db:
            db.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (clean, _now().isoformat(), int(conversation_id)),
            )

    def delete_conversation(self, conversation_id: int) -> bool:
        with self._connect() as db:
            db.execute("DELETE FROM messages WHERE conversation_id = ?", (int(conversation_id),))
            db.execute("DELETE FROM conversations WHERE id = ?", (int(conversation_id),))
            if not self._active_id(db):
                row = db.execute(
                    "SELECT id FROM conversations ORDER BY updated_at DESC LIMIT 1"
                ).fetchone()
                if row:
                    db.execute("UPDATE conversations SET is_active = 1 WHERE id = ?", (row[0],))
            return True

    def list_conversations(self, limit: int = 50) -> list[dict[str, object]]:
        if not self.available:
            return []
        limit = max(1, min(int(limit), 200))
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT c.id, c.title, c.updated_at, c.is_active,
                       (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id)
                FROM conversations c
                ORDER BY c.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": int(row[0]),
                "title": str(row[1]),
                "updated_at": str(row[2]),
                "is_active": bool(row[3]),
                "messages": int(row[4]),
            }
            for row in rows
        ]

    # ------------------------------------------------------------------ messages
    def add_message(self, role: str, content: str, conversation_id: int | None = None) -> None:
        if not self.available:
            logging.warning("Chat message not persisted: %s", self._degraded_reason)
            return
        if role not in {"user", "assistant"}:
            raise ValueError("Unsupported role")
        stamp = _now().isoformat()
        with self._connect() as db:
            target = int(conversation_id) if conversation_id is not None else self._active_id(db)
            if target is None:
                cursor = db.execute(
                    "INSERT INTO conversations(title, created_at, updated_at, is_active) VALUES (?, ?, ?, 1)",
                    (DEFAULT_CONVERSATION_TITLE, stamp, stamp),
                )
                target = int(cursor.lastrowid)
            db.execute(
                "INSERT INTO messages(created_at, role, content, conversation_id) VALUES (?, ?, ?, ?)",
                (stamp, role, content, target),
            )
            db.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?", (stamp, target)
            )

    def recent_messages(self, limit: int = 30, conversation_id: int | None = None) -> list[dict[str, str]]:
        if not self.available:
            return []
        limit = max(1, min(int(limit), 200))
        with self._connect() as db:
            target = int(conversation_id) if conversation_id is not None else self._active_id(db)
            rows = db.execute(
                "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
                (target, limit),
            ).fetchall()
        return [{"role": role, "content": content} for role, content in reversed(rows)]

    def clear(self, conversation_id: int | None = None) -> None:
        if not self.available:
            return
        with self._connect() as db:
            target = int(conversation_id) if conversation_id is not None else self._active_id(db)
            db.execute("DELETE FROM messages WHERE conversation_id = ?", (target,))


def group_conversations(
    conversations: list[dict[str, object]], now: datetime | None = None
) -> list[tuple[str, list[dict[str, object]]]]:
    """Group conversations into «Сегодня / Вчера / Раньше» for the history panel."""
    current = now or _now()
    today = current.date()
    yesterday = today - timedelta(days=1)
    buckets: dict[str, list[dict[str, object]]] = {"Сегодня": [], "Вчера": [], "Раньше": []}
    for entry in conversations:
        try:
            stamp = datetime.fromisoformat(str(entry.get("updated_at") or "")).date()
        except ValueError:
            buckets["Раньше"].append(entry)
            continue
        if stamp == today:
            buckets["Сегодня"].append(entry)
        elif stamp == yesterday:
            buckets["Вчера"].append(entry)
        else:
            buckets["Раньше"].append(entry)
    return [(title, items) for title, items in buckets.items() if items]
