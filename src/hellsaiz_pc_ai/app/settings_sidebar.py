"""Settings sidebar: a vertical list of sections with a stacked page area.

``QTabWidget`` with a West tab bar rotates its labels, which reads badly. This
widget keeps the familiar ``addTab``/``setCurrentIndex`` API but renders the
sections as a real sidebar list.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QWidget,
)


class SettingsSidebar(QWidget):
    """Sidebar + stack with the small QTabWidget API surface the app uses."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        self._list = QListWidget()
        self._list.setObjectName("settingsSidebar")
        self._list.setFixedWidth(196)
        self._list.setFrameShape(QListWidget.Shape.NoFrame)
        self._list.setAccessibleName("Разделы настроек")
        self._list.setToolTip("Разделы настроек: стрелки вверх и вниз переключают раздел.")
        self._list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout.addWidget(self._list, 0)

        self._stack = QStackedWidget()
        self._stack.setObjectName("settingsStack")
        layout.addWidget(self._stack, 1)

        self._list.currentRowChanged.connect(self._on_row)

    # -- QTabWidget-like API -------------------------------------------------
    def addTab(self, widget: QWidget, title: str) -> int:  # noqa: N802 - Qt naming
        item = QListWidgetItem(title)
        item.setSizeHint(QSize(180, 36))
        self._list.addItem(item)
        self._stack.addWidget(widget)
        if self._list.count() == 1:
            self._list.setCurrentRow(0)
        return self._stack.count() - 1

    def count(self) -> int:
        return self._stack.count()

    def widget(self, index: int) -> QWidget | None:
        return self._stack.widget(index)

    def tabText(self, index: int) -> str:  # noqa: N802 - Qt naming
        item = self._list.item(index)
        return item.text() if item is not None else ""

    def currentIndex(self) -> int:  # noqa: N802 - Qt naming
        return self._stack.currentIndex()

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802 - Qt naming
        if 0 <= index < self._stack.count():
            self._list.setCurrentRow(index)
            self._stack.setCurrentIndex(index)

    # kept for compatibility with code that tuned the old tab bar
    def setDocumentMode(self, _mode: bool) -> None:  # noqa: N802 - Qt naming
        return

    def setIconSize(self, _size: QSize) -> None:  # noqa: N802 - Qt naming
        return

    def setTabPosition(self, _position) -> None:  # noqa: N802 - Qt naming
        return

    def tabBar(self):  # noqa: N802 - Qt naming
        class _Bar:
            @staticmethod
            def setExpanding(_value: bool) -> None:
                return

        return _Bar()

    def _on_row(self, row: int) -> None:
        if row >= 0:
            self._stack.setCurrentIndex(row)
