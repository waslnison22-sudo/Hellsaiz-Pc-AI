"""Contracts for recent commands storage."""

from __future__ import annotations

from pathlib import Path

from hellsaiz_pc_ai.app.recent_commands import add_recent, load_recent


def test_empty_store(tmp_path: Path):
    assert load_recent(tmp_path) == []


def test_add_keeps_newest_first_and_deduplicates(tmp_path: Path):
    add_recent("первая", tmp_path)
    add_recent("вторая", tmp_path)
    add_recent("первая", tmp_path)

    assert load_recent(tmp_path) == ["первая", "вторая"]


def test_limit_is_respected(tmp_path: Path):
    for index in range(8):
        add_recent(f"команда {index}", tmp_path)
    assert len(load_recent(tmp_path, limit=3)) == 3


def test_blank_is_ignored(tmp_path: Path):
    add_recent("   ", tmp_path)
    assert load_recent(tmp_path) == []


def test_missing_or_broken_file_is_empty(tmp_path: Path):
    (tmp_path / "recent_commands.json").write_text("{broken", encoding="utf-8")
    assert load_recent(tmp_path) == []