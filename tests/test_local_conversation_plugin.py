"""Offline conversation plugin, database and corpus-import contracts."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from hellsaiz_pc_ai.plugins.api import Permission, PluginContext, PluginStorage
from hellsaiz_pc_ai.plugins.local_conversation.engine import ConversationEngine
from hellsaiz_pc_ai.plugins.local_conversation.plugin import LocalConversationPlugin


def write_jsonl(path: Path, rows: list[dict[str, str]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def test_engine_seeds_curated_offline_dialogue(tmp_path: Path):
    engine = ConversationEngine(tmp_path / "conversation.sqlite3")

    assert engine.count_rows() >= 100
    assert engine.search("привет")
    assert engine.reply("Привет!")
    assert engine.reply("Как дела?")


def test_jsonl_import_is_searchable_and_idempotent(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    source = data_dir / "corpus.jsonl"
    write_jsonl(
        source,
        [
            {
                "input": "Расскажи о телескопе Джеймса Уэбба",
                "response": "Это космическая обсерватория для наблюдений в инфракрасном диапазоне.",
                "intent": "science",
            },
            {"question": "Что такое спектр?", "answer": "Это распределение излучения по длинам волн."},
            {"input": "", "response": "пустой запрос должен быть пропущен"},
            {"not_a_dialogue": "пропустить"},
        ],
    )
    engine = ConversationEngine(data_dir / "conversation.sqlite3", seed=False)

    first = engine.import_jsonl(source)
    second = engine.import_jsonl(source)

    assert first.imported == 2
    assert first.skipped == 2
    assert second.imported == 0
    assert engine.count_rows() == 2
    assert any("инфракрасном" in answer for _, answer in engine.search("телескоп Джеймса Уэбба"))


def test_import_stops_at_exact_configured_row_limit(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    source = data_dir / "corpus.jsonl"
    write_jsonl(
        source,
        [
            {"input": f"вопрос номер {number}", "response": f"ответ номер {number}"}
            for number in range(8)
        ],
    )
    engine = ConversationEngine(
        data_dir / "conversation.sqlite3",
        max_rows=3,
        seed=False,
    )

    stats = engine.import_jsonl(source)

    assert stats.imported == 3
    assert stats.total_rows == 3
    assert stats.reached_limit is True
    assert engine.count_rows() == 3


def test_import_rejects_files_outside_data_folder(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    outside = tmp_path / "outside.jsonl"
    outside.write_text('{"input":"hi","response":"hello"}\n', encoding="utf-8")
    engine = ConversationEngine(data_dir / "conversation.sqlite3", seed=False)

    with pytest.raises(ValueError, match="inside"):
        engine.import_jsonl(outside)


def test_short_follow_up_reuses_recent_dialogue_context(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    source = data_dir / "corpus.jsonl"
    write_jsonl(
        source,
        [
            {
                "input": "Почему Луна видна ночью",
                "response": "Луна видна, потому что отражает солнечный свет.",
            }
        ],
    )
    engine = ConversationEngine(data_dir / "conversation.sqlite3", seed=False)
    engine.import_jsonl(source)

    first = engine.reply("Почему Луна видна ночью")
    follow_up = engine.reply("А почему?")

    assert "отражает солнечный свет" in first
    assert "отражает солнечный свет" in follow_up


def test_plugin_publishes_service_only_while_enabled(tmp_path: Path, monkeypatch):
    from hellsaiz_pc_ai import config

    monkeypatch.setattr(config, "user_data_dir", lambda: tmp_path)
    shared: dict[str, object] = {}
    context = PluginContext(
        slug="local-conversation",
        plugin_dir=tmp_path / "plugin",
        storage=PluginStorage(tmp_path / "plugin-data", writable=True),
        logger=logging.getLogger("test.local-conversation"),
        permissions=frozenset({Permission.DATA_WRITE}),
        shared=shared,
    )
    plugin = LocalConversationPlugin()

    plugin.on_load(context)
    plugin.on_enable()

    assert shared["local_conversation"] is plugin
    assert plugin.reply("Привет!")
    plugin.on_disable()
    assert "local_conversation" not in shared

    plugin.on_unload()


def test_plugin_refuses_to_write_without_declared_permission(tmp_path: Path):
    context = PluginContext(
        slug="local-conversation",
        plugin_dir=tmp_path / "plugin",
        storage=PluginStorage(tmp_path / "plugin-data", writable=False),
        logger=logging.getLogger("test.local-conversation"),
        permissions=frozenset(),
    )

    with pytest.raises(Exception, match="data_write"):
        LocalConversationPlugin().on_load(context)
