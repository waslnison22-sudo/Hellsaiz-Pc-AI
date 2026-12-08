"""Chat history dialog: conversations grouped by day, new chat and selection."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.storage.sqlite_store import group_conversations

DIALOG_STYLE = """
QDialog#chatHistoryDialog {
    background: #101113;
    border: 1px solid rgba(255, 255, 255, 26);
    border-radius: 16px;
}
QLabel#historySection {
    color: #9CA3AF;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}
QPushButton#historyEntry {
    background: transparent;
    border: 0;
    border-radius: 10px;
    color: #F7F8F8;
    font-size: 13px;
    padding: 8px 10px;
    text-align: left;
}
QPushButton#historyEntry:hover {
    background: #1E1F25;
}
QPushButton#historyEntry:checked {
    background: #26272E;
    border-left: 3px solid #E8C29E;
}
QPushButton#historyNew {
    background: #E8C29E;
    border: 0;
    border-radius: 12px;
    color: #1B1B19;
    font-size: 12px;
    font-weight: 700;
    padding: 8px 14px;
}
"""


class ChatHistoryDialog(QDialog):
    """Modal list of conversations; emits the chosen id via callbacks."""

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        # Same reveal as the palette and the mini assistant: the panel belongs to
        # the same family, so it must not appear abruptly.
        from hellsaiz_pc_ai.app import fx_bridge

        fx_bridge.reveal(self, key="chat-history")

    def __init__(
        self,
        parent: QWidget | None,
        *,
        conversations: list[dict[str, object]],
        on_select: Callable[[int], None],
        on_new: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.setObjectName("chatHistoryDialog")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.resize(360, 480)
        self._on_select = on_select
        self._on_new = on_new
        self._apply_rounding = lambda: None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("История чатов")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch(1)
        new_button = QPushButton("Новый чат")
        new_button.setObjectName("historyNew")
        new_button.setCursor(Qt.CursorShape.PointingHandCursor)
        new_button.clicked.connect(self._start_new)
        header.addWidget(new_button)
        layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent; border: 0;")
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        self._body_layout = QVBoxLayout(body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(4)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        self._fill(conversations)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(24, 26, 30, 244))
        gradient.setColorAt(1.0, QColor(9, 10, 12, 248))
        painter.fillPath(path, gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1.0))
        painter.drawPath(path)
        painter.end()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)

    def _fill(self, conversations: list[dict[str, object]]) -> None:
        while self._body_layout.count():
            item = self._body_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for section, entries in group_conversations(conversations):
            label = QLabel(section.upper())
            label.setObjectName("historySection")
            self._body_layout.addWidget(label)
            for entry in entries:
                button = QPushButton(str(entry.get("title") or "Чат"))
                button.setObjectName("historyEntry")
                button.setCheckable(True)
                button.setChecked(bool(entry.get("is_active")))
                count = int(entry.get("messages") or 0)
                button.setToolTip(f"{count} сообщений")
                if count:
                    button.setText(f"{entry.get('title')}  ·  {count}")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                conversation_id = int(entry.get("id") or 0)
                button.clicked.connect(
                    lambda _checked=False, cid=conversation_id: self._choose(cid)
                )
                self._body_layout.addWidget(button)
        self._body_layout.addStretch(1)

    def _choose(self, conversation_id: int) -> None:
        if conversation_id <= 0:
            return
        self.accept()
        self._on_select(conversation_id)

    def _start_new(self) -> None:
        self.accept()
        self._on_new()
