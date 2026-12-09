"""Pure helpers behind the settings search field.

The settings page is one long set of sub-tabs. The search field jumps to the tab
whose title — or one of whose labels — contains the query, and says what it did
instead of failing silently. Keeping the matching rule out of the window builder
makes it testable without starting the application.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Protocol


class SettingsSidebarLike(Protocol):
    """The small part of ``SettingsSidebar`` the search needs."""

    def count(self) -> int: ...

    def tabText(self, index: int) -> str: ...


def normalise_query(query: str) -> str:
    """Collapse whitespace and casefold; empty means «no search»."""
    return " ".join(str(query).split()).casefold()


def find_settings_tab(
    sidebar: SettingsSidebarLike,
    query: str,
    page_texts: Sequence[Iterable[str]] | None = None,
) -> int:
    """Index of the first settings tab matching ``query``, or ``-1``.

    Tab titles win over page text so a section name always opens the section
    itself rather than the first tab that happens to mention it in a caption.
    """
    needle = normalise_query(query)
    if not needle:
        return -1
    count = int(sidebar.count())
    for index in range(count):
        if needle in str(sidebar.tabText(index)).casefold():
            return index
    if page_texts is not None:
        for index in range(min(count, len(page_texts))):
            for text in page_texts[index]:
                if needle in str(text).casefold():
                    return index
    return -1


def search_result_text(sidebar: SettingsSidebarLike, query: str, index: int) -> str:
    """One-line, non-blocking feedback for the search field."""
    needle = " ".join(str(query).split())
    if not needle:
        return ""
    if index < 0:
        return f"Ничего не найдено по запросу «{needle}»"
    return f"Открыт раздел «{str(sidebar.tabText(index))}»"


__all__ = ["find_settings_tab", "normalise_query", "search_result_text"]
