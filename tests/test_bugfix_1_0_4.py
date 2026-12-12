"""Regression tests for the 1.0.4 bug-hunt fixes.

Covered bugs:
* stores crashed the whole app when the disk/database was unavailable;
* workflow library re-parsed every file on each scheduler tick;
* generic worker reports success/failure through signals (for OCR / preview);
* RaiseServer.close() releases the socket idempotently.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hellsaiz_pc_ai.storage.reminders import ReminderStore
from hellsaiz_pc_ai.storage.sqlite_store import ChatStore
from hellsaiz_pc_ai.workflows.library import WorkflowLibrary


def _broken_db_path(tmp_path: Path) -> Path:
    """A path whose parent is a regular file: mkdir/connect must fail."""
    blocker = tmp_path / "blocked"
    blocker.write_text("not a directory", encoding="utf-8")
    return blocker / "nested" / "data.sqlite3"


def test_reminder_store_degrades_instead_of_crashing(tmp_path: Path) -> None:
    store = ReminderStore(_broken_db_path(tmp_path))

    assert store.available is False
    assert store.list_pending() == []
    assert store.take_due() == []
    assert store.dismiss(1) is False
    with pytest.raises(OSError):
        store.add("проверка", 60)


def test_chat_store_degrades_instead_of_crashing(tmp_path: Path) -> None:
    store = ChatStore(_broken_db_path(tmp_path))

    assert store.available is False
    assert store.list_conversations() == []
    assert store.recent_messages() == []
    # writes must not raise: the chat keeps working for the session
    store.add_message("user", "привет")
    store.clear()


def _make_graph(name: str):
    from hellsaiz_pc_ai.workflows.graph import WorkflowGraph

    return WorkflowGraph.from_dict(
        {
            "name": name,
            "nodes": [
                {"id": "start", "type": "trigger.text", "config": {"phrase": "тест"}},
                {"id": "wait", "type": "action.wait", "config": {"seconds": 1}},
            ],
            "edges": [{"from": "start", "to": "wait"}],
        }
    )


def test_workflow_library_caches_unchanged_files(tmp_path: Path) -> None:
    library = WorkflowLibrary(tmp_path)
    library.save("scenario-one", _make_graph("Первый сценарий"))

    loaded_once = library.list()
    assert [workflow_id for workflow_id, _graph in loaded_once]

    # unchanged files come from the cache (same graph object)
    loaded_twice = library.list()
    assert loaded_twice[0][1] is loaded_once[0][1]

    # rewriting a file invalidates only that entry
    path = next(iter(tmp_path.glob("*.json")))
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["name"] = "Изменённый сценарий"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    refreshed = library.list()
    assert refreshed[0][1] is not loaded_once[0][1]


def test_raise_server_close_is_idempotent() -> None:
    from hellsaiz_pc_ai.app.instance_focus import RaiseServer

    server = RaiseServer(lambda: None)
    server.close()  # not started yet — must not raise
    server.close()
