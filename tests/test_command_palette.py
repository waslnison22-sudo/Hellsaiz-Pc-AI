"""Command palette contracts: fuzzy filtering and action wiring."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

# The palette module imports Qt widgets (icons, focus helpers).
try:
    from hellsaiz_pc_ai.app.command_palette import PaletteAction, filter_actions  # noqa: E402
except Exception:  # noqa: BLE001 - Qt may be missing or unloadable (libEGL)
    pytest.skip("Qt widgets are unavailable", allow_module_level=True)


def make_actions() -> list[PaletteAction]:
    return [
        PaletteAction("home", "Главная", "Хаб", "домой старт"),
        PaletteAction("chat", "Чат", "Диалог с ассистентом", "сообщения диалог"),
        PaletteAction("scenarios", "Сценарии", "Автоматизации", "сценарий автоматизация"),
        PaletteAction("voices", "Голоса", "STT и TTS", "озвучка речь микрофон"),
        PaletteAction("settings", "Настройки", "Параметры приложения", "конфиг параметры"),
        PaletteAction("screen", "Прочитай экран", "OCR текущего экрана", "скриншот распознать ocr"),
        PaletteAction("mini", "Открыть мини-ИИ", "Быстрый вопрос", "мини окно ai"),
    ]


def test_empty_query_returns_everything():
    actions = make_actions()
    assert filter_actions(actions, "") == actions
    assert filter_actions(actions, "   ") == actions


def test_single_token_matches_title_and_keywords():
    actions = make_actions()

    assert [a.action_id for a in filter_actions(actions, "голос")] == ["voices"]
    assert [a.action_id for a in filter_actions(actions, "ocr")] == ["screen"]


def test_multiple_tokens_must_all_match():
    actions = make_actions()

    result = filter_actions(actions, "открыть мини")

    assert [a.action_id for a in result] == ["mini"]


def test_noisy_query_falls_back_to_loose_title_match():
    actions = make_actions()

    result = filter_actions(actions, "главн")

    assert result and result[0].action_id == "home"


def test_ordering_is_stable():
    actions = make_actions()
    first = filter_actions(actions, "а")
    second = filter_actions(actions, "а")
    assert [a.action_id for a in first] == [a.action_id for a in second]


def test_action_haystack_includes_subtitle():
    action = PaletteAction("x", "Название", "Подзаголовок", "")
    assert "подзаголовок" in action.haystack
