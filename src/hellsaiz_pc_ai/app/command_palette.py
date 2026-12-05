"""Command palette (Ctrl+K): keyboard-first launcher for pages and commands.

Raycast-style: one input, fuzzy filtering over titles and keywords, arrow keys to
move, Enter to run, Esc to close. The palette owns no business logic — actions are
plain callables provided by the app.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

PALETTE_STYLE = """
QDialog#commandPalette {
    background: #101113;
    border: 1px solid rgba(255, 255, 255, 26);
    border-radius: 16px;
}
QLineEdit#paletteInput {
    background: #16171C;
    color: #F7F8F8;
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 12px;
    padding: 10px 14px;
    font-size: 15px;
}
QLineEdit#paletteInput:focus {
    border: 1px solid #E8C29E;
}
QListWidget#paletteList {
    background: transparent;
    color: #F7F8F8;
    border: 0;
    font-size: 13px;
    outline: 0;
}
QListWidget#paletteList::item {
    padding: 8px 10px;
    border-radius: 10px;
}
QListWidget#paletteList::item:selected {
    background: #26272E;
    color: #F7F8F8;
}
QLabel#paletteHint {
    color: #9CA3AF;
    font-size: 11px;
}
"""


@dataclass(frozen=True)
class PaletteAction:
    action_id: str
    title: str
    subtitle: str = ""
    keywords: str = ""
    run: Callable[[], None] | None = field(default=None, compare=False)

    @property
    def haystack(self) -> str:
        return f"{self.title} {self.subtitle} {self.keywords}".casefold()


def filter_actions(actions: list[PaletteAction], query: str) -> list[PaletteAction]:
    """Order-preserving fuzzy filter: every query token must be a substring."""
    tokens = [token for token in str(query or "").casefold().split() if token]
    if not tokens:
        return list(actions)
    matched = [action for action in actions if all(token in action.haystack for token in tokens)]
    if matched:
        return matched
    # fallback: prefix/subsequence of the title
    loose: list[PaletteAction] = []
    for action in actions:
        title = action.title.casefold()
        position = 0
        for char in "".join(tokens):
            position = title.find(char, position)
            if position == -1:
                break
            position += 1
        else:
            loose.append(action)
    return loose


class CommandPalette(QDialog):
    """Frameless launcher window."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("commandPalette")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.resize(560, 420)
        self.setStyleSheet(PALETTE_STYLE)
        self._actions: list[PaletteAction] = []
        from hellsaiz_pc_ai.app.rounded import apply_rounded_corners

        self._apply_rounding = lambda: apply_rounded_corners(self, 16)
        self._apply_rounding()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)

        self.input = QLineEdit()
        self.input.setObjectName("paletteInput")
        self.input.setPlaceholderText("Куда идём или что сделать?  ↑↓ — выбор, Enter — открыть")
        self.input.textChanged.connect(self._refilter)
        layout.addWidget(self.input)

        self.list = QListWidget()
        self.list.setObjectName("paletteList")
        self.list.itemActivated.connect(lambda _item: self.run_current())
        layout.addWidget(self.list, 1)

        hint = QLabel("Esc — закрыть · Enter — выполнить · Ctrl+K — палитра")
        hint.setObjectName("paletteHint")
        layout.addWidget(hint)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._apply_rounding()

    # -- data -----------------------------------------------------------------
    def set_actions(self, actions: list[PaletteAction]) -> None:
        self._actions = list(actions)
        self._refilter("")

    def _refilter(self, query: str) -> None:
        self.list.clear()
        for action in filter_actions(self._actions, query):
            item = QListWidgetItem(action.title)
            item.setData(Qt.ItemDataRole.UserRole, action.action_id)
            if action.subtitle:
                item.setToolTip(action.subtitle)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def current_action(self) -> PaletteAction | None:
        item = self.list.currentItem()
        if item is None:
            return None
        action_id = item.data(Qt.ItemDataRole.UserRole)
        for action in self._actions:
            if action.action_id == action_id:
                return action
        return None

    # -- behaviour ------------------------------------------------------------
    def run_current(self) -> None:
        action = self.current_action()
        if action is None or action.run is None:
            return
        self.accept()
        try:
            action.run()
        finally:
            pass

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.run_current()
            return
        if key == Qt.Key.Key_Down:
            self.list.setCurrentRow(min(self.list.currentRow() + 1, self.list.count() - 1))
            return
        if key == Qt.Key.Key_Up:
            self.list.setCurrentRow(max(self.list.currentRow() - 1, 0))
            return
        if key == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)
