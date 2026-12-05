"""Window control contracts: matching without touching the OS state."""

from __future__ import annotations

from hellsaiz_pc_ai.app.window_control import (
    WindowInfo,
    describe_windows,
    find_window,
    set_window_state,
)


def make(title: str, width: int = 800, height: int = 600) -> WindowInfo:
    return WindowInfo(handle=1, title=title, pid=0, rect=(0, 0, width, height))


def test_find_window_matches_case_insensitive_substring():
    windows = [make("Hellsaiz PC AI"), make("Яндекс Музыка")]
    assert find_window("heLLsaiz", windows).title == "Hellsaiz PC AI"
    assert find_window("музыка", windows).title == "Яндекс Музыка"


def test_find_window_falls_back_to_all_words():
    windows = [make("Документ — Word"), make("Проект Hellsaiz — проводник")]
    assert find_window("проект hellsaiz", windows).title.startswith("Проект Hellsaiz")


def test_find_window_returns_none_for_empty_or_missing():
    windows = [make("Окно")]
    assert find_window("", windows) is None
    assert find_window("нет такого", windows) is None


def test_window_size_is_never_negative():
    window = WindowInfo(handle=1, title="x", pid=0, rect=(100, 100, 50, 40))
    assert window.size == (0, 0)


def test_describe_windows_limits_and_marks_overflow():
    windows = [make(f"Окно {index}") for index in range(12)]
    text = describe_windows(windows, limit=5)
    assert text.count("•") == 5
    assert "…и ещё 7" in text


def test_describe_windows_empty():
    assert describe_windows([]) == "Окон не найдено."


def test_unknown_state_is_rejected():
    assert set_window_state(make("x"), "teleport") is False
