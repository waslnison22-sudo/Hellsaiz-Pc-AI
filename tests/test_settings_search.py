"""Settings search matching rules (pure, no Qt)."""

from __future__ import annotations

from hellsaiz_pc_ai.app.settings_search import (
    find_settings_tab,
    normalise_query,
    search_result_text,
)


class _FakeSidebar:
    def __init__(self, titles: list[str]) -> None:
        self._titles = titles

    def count(self) -> int:
        return len(self._titles)

    def tabText(self, index: int) -> str:  # noqa: N802 - Qt naming
        return self._titles[index]


TITLES = ["Речь", "Оформление", "Сеть и Telegram", "Файлы и автозапуск", "Плагины"]
TEXTS = [
    ["Микрофон", "Основной движок"],
    ["Обои", "Тема"],
    ["Прокси", "Telegram-бот"],
    ["Автозапуск Windows"],
    ["HUD FX", "Плагины"],
]


def test_query_is_normalised():
    assert normalise_query("  Сеть   и TELEGRAM ") == "сеть и telegram"
    assert normalise_query("\t\n ") == ""


def test_tab_title_wins_over_page_text():
    sidebar = _FakeSidebar(TITLES)

    assert find_settings_tab(sidebar, "плагины", TEXTS) == 4
    assert find_settings_tab(sidebar, "TELEGRAM", TEXTS) == 2


def test_page_text_finds_a_tab_when_the_title_does_not_match():
    sidebar = _FakeSidebar(TITLES)

    assert find_settings_tab(sidebar, "микрофон", TEXTS) == 0
    assert find_settings_tab(sidebar, "автозапуск", TEXTS) == 3


def test_unknown_and_empty_queries_find_nothing():
    sidebar = _FakeSidebar(TITLES)

    assert find_settings_tab(sidebar, "нейросеть", TEXTS) == -1
    assert find_settings_tab(sidebar, "", TEXTS) == -1
    assert find_settings_tab(sidebar, None, TEXTS) == -1


def test_result_text_says_what_happened():
    sidebar = _FakeSidebar(TITLES)

    assert search_result_text(sidebar, "речь", 0) == "Открыт раздел «Речь»"
    assert "Ничего не найдено" in search_result_text(sidebar, "нейросеть", -1)
    assert search_result_text(sidebar, "   ", 0) == ""
