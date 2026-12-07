"""Command palette (Ctrl+K): keyboard-first launcher.

Raycast-style surface in the HUD 3 language: one rounded window, a search field
with a key hint, two-line result rows with icons, and a quiet footer with the
shortcuts. Actions are plain callables provided by the application.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyledItemDelegate,
    QVBoxLayout,
)

from hellsaiz_pc_ai.app.hud2 import icons as hud_icons
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T

WIDTH = 620
HEIGHT = 460
RADIUS = 16
ROW_HEIGHT = 44


@dataclass(frozen=True)
class PaletteAction:
    action_id: str
    title: str
    subtitle: str = ""
    keywords: str = ""
    run: Callable[[], None] | None = field(default=None, compare=False)
    icon_name: str = ""

    @property
    def haystack(self) -> str:
        return f"{self.title} {self.subtitle} {self.keywords}".casefold()

    @property
    def icon(self) -> str:
        if self.icon_name:
            return self.icon_name
        key = self.action_id.lower()
        for marker, name in (
            ("chat", "chat"),
            ("scenarios", "workflow"),
            ("voices", "voices"),
            ("settings", "settings"),
            ("home", "home"),
            ("screen", "expand"),
            ("mini", "spark"),
            ("agent", "agent"),
            ("theme", "theme"),
            ("clear", "trash"),
        ):
            if marker in key:
                return name
        return "command"


def filter_actions(actions: list[PaletteAction], query: str) -> list[PaletteAction]:
    """Order-preserving fuzzy filter: every query token must be a substring."""
    tokens = [token for token in str(query or "").casefold().split() if token]
    if not tokens:
        return list(actions)
    matched = [action for action in actions if all(token in action.haystack for token in tokens)]
    if matched:
        return matched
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


class _RowDelegate(QStyledItemDelegate):
    """Two-line row: icon plate, title, subtitle, accent bar when selected."""

    def sizeHint(self, option, index) -> QSize:  # noqa: N802 - Qt naming
        return QSize(option.rect.width(), ROW_HEIGHT)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRect(option.rect)
        row = rect.adjusted(6, 2, -6, -2)
        selected = bool(option.state & option.state.__class__.State_Selected)
        if option.state & option.state.__class__.State_MouseOver or selected:
            path = QPainterPath()
            path.addRoundedRect(row, 10, 10)
            painter.fillPath(path, QColor(T.surface_high))
            if selected:
                painter.fillRect(QRect(row.left(), row.top() + 10, 3, row.height() - 20), QColor(T.accent))
        icon_name = index.data(Qt.ItemDataRole.UserRole + 2) or "command"
        pixmap = hud_icons.pixmap(str(icon_name), T.accent if selected else T.text_soft, 18)
        painter.drawPixmap(row.left() + 12, row.center().y() - 9, pixmap)

        font = QFont()
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(T.text if selected else T.text_soft))
        title_rect = QRect(row.left() + 42, row.top() + 6, row.width() - 240, 18)
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(index.data(Qt.ItemDataRole.DisplayRole)))

        subtitle = str(index.data(Qt.ItemDataRole.UserRole + 1) or "")
        if subtitle:
            font.setPixelSize(11)
            font.setWeight(QFont.Weight.Normal)
            painter.setFont(font)
            painter.setPen(QColor(T.text_muted))
            painter.drawText(
                QRect(row.left() + 42, row.top() + 23, row.width() - 240, 16),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                subtitle,
            )
        painter.restore()


class CommandPalette(QDialog):
    """Frameless launcher window."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("commandPalette")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFixedSize(WIDTH, HEIGHT)
        self._actions: list[PaletteAction] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(10)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search_icon = QLabel()
        self.search_icon.setPixmap(hud_icons.pixmap("search", T.text_muted, 16))
        self.search_icon.setFixedSize(16, 16)
        search_row.addWidget(self.search_icon)
        self.input = QLineEdit()
        self.input.setObjectName("paletteInput")
        self.input.setPlaceholderText("Куда идём или что сделать?")
        self.input.setFixedHeight(30)
        self.input.textChanged.connect(self._refilter)
        self._shown_once = False
        search_row.addWidget(self.input, 1)
        esc = QLabel("Esc")
        esc.setObjectName("hudKeyHint")
        search_row.addWidget(esc)
        layout.addLayout(search_row)

        self.list = QListWidget()
        self.list.setObjectName("paletteList")
        self.list.setFrameShape(QListWidget.Shape.NoFrame)
        self.list.setItemDelegate(_RowDelegate(self.list))
        self.list.itemActivated.connect(lambda _item: self.run_current())
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        layout.addWidget(self.list, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        for hint in ("↑↓ — выбор", "Enter — открыть", "Ctrl+K — палитра"):
            text = QLabel(hint)
            text.setObjectName("paletteHint")
            footer.addWidget(text)
        footer.addStretch(1)
        layout.addLayout(footer)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        if self._shown_once:
            return
        self._shown_once = True
        try:
            from hellsaiz_pc_ai.app.hud2 import motion

            motion.fade(self, 0.0, 1.0, motion.FAST)
        except Exception:  # noqa: BLE001 - cosmetic
            pass

    # -- data -----------------------------------------------------------------
    def set_actions(self, actions: list[PaletteAction]) -> None:
        self._actions = list(actions)
        self._refilter("")

    def _refilter(self, query: str) -> None:
        self.list.clear()
        for action in filter_actions(self._actions, query):
            item = QListWidgetItem(action.title)
            item.setData(Qt.ItemDataRole.UserRole, action.action_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, action.subtitle)
            item.setData(Qt.ItemDataRole.UserRole + 2, action.icon)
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
        action.run()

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

    # -- painting -------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, RADIUS, RADIUS)
        painter.fillPath(path, QColor(T.chrome))
        painter.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        painter.drawPath(path)
        painter.end()
