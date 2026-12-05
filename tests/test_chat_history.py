"""Chat history contracts: migration, conversations and day grouping."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hellsaiz_pc_ai.storage.sqlite_store import ChatStore, group_conversations


def test_fresh_store_has_an_active_conversation(tmp_path: Path):
    store = ChatStore(tmp_path / "history.sqlite3")

    active = store.active_conversation()

    assert active > 0
    conversations = store.list_conversations()
    assert len(conversations) == 1
    assert conversations[0]["is_active"] is True


def test_legacy_messages_are_migrated_into_a_conversation(tmp_path: Path):
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " created_at TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO messages(created_at, role, content) VALUES (?, 'user', 'привет')",
            (datetime.now(UTC).isoformat(),),
        )

    store = ChatStore(path)

    messages = store.recent_messages()
    assert [m["content"] for m in messages] == ["привет"]
    assert store.list_conversations()[0]["messages"] == 1


def test_new_conversation_becomes_active_and_isolates_messages(tmp_path: Path):
    store = ChatStore(tmp_path / "history.sqlite3")
    first = store.active_conversation()
    store.add_message("user", "первый чат")

    second = store.create_conversation("Второй")
    store.add_message("user", "второй чат")

    assert store.active_conversation() == second
    assert [m["content"] for m in store.recent_messages()] == ["второй чат"]
    assert [m["content"] for m in store.recent_messages(conversation_id=first)] == ["первый чат"]


def test_select_rename_and_delete(tmp_path: Path):
    store = ChatStore(tmp_path / "history.sqlite3")
    first = store.active_conversation()
    second = store.create_conversation("Второй")
    store.add_message("user", "привет")

    store.rename_conversation(second, "  Переименованный  ")
    titles = {c["id"]: c["title"] for c in store.list_conversations()}
    assert titles[second] == "Переименованный"

    store.select_conversation(first)
    assert store.active_conversation() == first

    store.delete_conversation(second)
    assert all(c["id"] != second for c in store.list_conversations())
    assert store.active_conversation() in {c["id"] for c in store.list_conversations()}


def test_clear_only_touches_one_conversation(tmp_path: Path):
    store = ChatStore(tmp_path / "history.sqlite3")
    first = store.active_conversation()
    store.add_message("user", "оставить")
    second = store.create_conversation("Второй")
    store.add_message("user", "удалить")

    store.clear(second)

    assert store.recent_messages(conversation_id=second) == []
    assert [m["content"] for m in store.recent_messages(conversation_id=first)] == ["оставить"]


def test_grouping_uses_today_yesterday_and_earlier():
    now = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)
    conversations = [
        {"id": 1, "updated_at": now.isoformat()},
        {"id": 2, "updated_at": (now - timedelta(days=1)).isoformat()},
        {"id": 3, "updated_at": (now - timedelta(days=9)).isoformat()},
        {"id": 4, "updated_at": "broken"},
    ]

    groups = dict(group_conversations(conversations, now=now))

    assert [c["id"] for c in groups["Сегодня"]] == [1]
    assert [c["id"] for c in groups["Вчера"]] == [2]
    assert [c["id"] for c in groups["Раньше"]] == [3, 4]


def test_empty_buckets_are_hidden():
    now = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)
    groups = group_conversations([{"id": 1, "updated_at": now.isoformat()}], now=now)
    assert [title for title, _items in groups] == ["Сегодня"]
