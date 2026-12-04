"""Contracts for the 0.4.0 additions: TTS registry, screen reading, media cache."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hellsaiz_pc_ai.app import media_cache, screen_reader
from hellsaiz_pc_ai.speech import tts_engines


def test_engine_registry_lists_known_engines():
    engines = tts_engines.list_engines()

    ids = [engine.engine_id for engine in engines]
    assert ids == ["sapi5", "piper", "silero", "edge"]
    for engine in engines:
        assert engine.title
        assert engine.kind in {"offline", "online"}
        assert isinstance(engine.available, bool)
        if not engine.available:
            assert engine.reason, engine.engine_id


def test_get_engine_is_case_insensitive():
    assert tts_engines.get_engine("SAPI5") is not None
    assert tts_engines.get_engine("нет-такого") is None


def test_unavailable_engine_keeps_a_hint():
    silero = tts_engines.get_engine("silero")
    assert silero is not None
    if not silero.available:
        assert "pip install" in silero.reason


def test_prefs_roundtrip_and_normalisation(tmp_path: Path):
    path = tts_engines.prefs_path(tmp_path)
    prefs = tts_engines.VoicePrefs(engine="  Piper ", voice=" denis ")

    tts_engines.save_prefs(path, prefs)
    restored = tts_engines.load_prefs(path)

    assert restored.engine == "piper"
    assert restored.voice == "denis"


def test_broken_prefs_fall_back_to_defaults(tmp_path: Path):
    path = tts_engines.prefs_path(tmp_path)
    path.write_text("{oops", encoding="utf-8")

    prefs = tts_engines.load_prefs(path)

    assert prefs.engine == "sapi5"


def test_unknown_engine_raises_readable_error():
    with pytest.raises(ValueError, match="Неизвестный движок"):
        tts_engines.make_speaker(tts_engines.VoicePrefs(engine="nope"))


def test_describe_mentions_unavailable_reason():
    text = tts_engines.describe(tts_engines.VoicePrefs(engine="silero"))
    assert "Silero" in text


def test_screen_answer_formats_lines_without_ellipsis():
    result = screen_reader.ScreenReadResult(text="первая строка\nвторая строка")

    answer = screen_reader.format_answer(result)

    assert "распознано 2 строк" in answer
    assert "• первая строка" in answer
    assert "ещё" not in answer


def test_screen_answer_truncates_long_text():
    result = screen_reader.ScreenReadResult(text="\n".join(f"строка {i}" for i in range(20)))

    answer = screen_reader.format_answer(result)

    assert "ещё 8 строк" in answer


def test_screen_error_is_human_readable():
    result = screen_reader.ScreenReadResult(text="", error="нет прав на захват")

    assert screen_reader.format_answer(result) == "Не получилось прочитать экран: нет прав на захват."


def test_media_cache_roundtrip(tmp_path: Path):
    path = media_cache.cache_path(tmp_path)
    track = media_cache.CachedTrack(
        title="Creep",
        artist="Radiohead",
        status="играет",
        position_seconds=12.0,
        duration_seconds=240.0,
    )

    media_cache.save_track(path, track)
    restored = media_cache.load_track(path)

    assert restored is not None
    assert restored.display_line() == "Radiohead — Creep"
    assert restored.position_seconds == 12.0


def test_media_cache_ignores_empty_and_broken(tmp_path: Path):
    path = media_cache.cache_path(tmp_path)
    media_cache.save_track(path, media_cache.CachedTrack())
    assert media_cache.load_track(path) is None

    path.write_text("[not a dict]", encoding="utf-8")
    assert media_cache.load_track(path) is None


def test_media_cache_expires_old_entries(tmp_path: Path):
    path = media_cache.cache_path(tmp_path)
    media_cache.save_track(path, media_cache.CachedTrack(title="Old"))
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["saved_at"] = 0.0
    path.write_text(json.dumps(raw), encoding="utf-8")

    assert media_cache.load_track(path, max_age_seconds=1) is None
