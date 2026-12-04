"""Mini-AI window: a small always-on-top assistant for quick questions.

The owner asked for an extra AI window that does not require the main
application window: it lives above other windows, keeps a short feed and can
hand a question over to the main chat.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

STYLE = """
QWidget#miniAiWindow {
    background: #101113;
    border: 1px solid rgba(255, 255, 255, 26);
    border-radius: 16px;
}
QLabel#miniAiTitle {
    color: #F7F8F8;
    font-size: 13px;
    font-weight: 600;
}
QLabel#miniAiHint {
    color: #9CA3AF;
    font-size: 11px;
}
QTextEdit#miniAiFeed {
    background: #16171C;
    color: #F7F8F8;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 12px;
    font-size: 13px;
    padding: 8px;
}
QLineEdit#miniAiInput {
    background: #1E1F25;
    color: #F7F8F8;
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 12px;
    padding: 8px 12px;
    font-size: 13px;
}
QLineEdit#miniAiInput:focus {
    border: 1px solid #E8C29E;
}
QPushButton#miniAiSend {
    background: #E8C29E;
    color: #1B1B19;
    border: 0;
    border-radius: 12px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#miniAiGhost {
    background: rgba(255, 255, 255, 12);
    color: #F7F8F8;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 10px;
    padding: 6px 10px;
    font-size: 11px;
}
"""


class MiniAiWindow(QWidget):
    """Frameless quick-ask window with a short feed."""

    def __init__(
        self,
        parent: QWidget | None,
        *,
        on_ask: Callable[[str], str] | None = None,
        on_send_main: Callable[[str], None] | None = None,
        title: str = "AI рядом",
    ) -> None:
        super().__init__(parent)
        self.setObjectName("miniAiWindow")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setStyleSheet(STYLE)
        self.resize(420, 320)
        self._on_ask = on_ask
        self._on_send_main = on_send_main
        self._drag: QPoint | None = None
        self._last_answer = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(6)
        title_label = QLabel(title)
        title_label.setObjectName("miniAiTitle")
        header.addWidget(title_label)
        header.addStretch(1)
        close_button = QPushButton("✕")
        close_button.setObjectName("miniAiGhost")
        close_button.setFixedSize(26, 24)
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.clicked.connect(self.hide)
        header.addWidget(close_button)
        layout.addLayout(header)

        self.feed = QTextEdit()
        self.feed.setObjectName("miniAiFeed")
        self.feed.setReadOnly(True)
        layout.addWidget(self.feed, 1)

        self.input = QLineEdit()
        self.input.setObjectName("miniAiInput")
        self.input.setPlaceholderText("Спроси что угодно…  Enter — отправить")
        self.input.returnPressed.connect(self.ask)
        layout.addWidget(self.input)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.hint = QLabel("Ctrl+Shift+Space — открыть/скрыть")
        self.hint.setObjectName("miniAiHint")
        actions.addWidget(self.hint)
        actions.addStretch(1)
        to_chat = QPushButton("В чат")
        to_chat.setObjectName("miniAiGhost")
        to_chat.clicked.connect(self.send_to_main)
        actions.addWidget(to_chat)
        send = QPushButton("Спросить")
        send.setObjectName("miniAiSend")
        send.clicked.connect(self.ask)
        actions.addWidget(send)
        layout.addLayout(actions)

    # -- behaviour -----------------------------------------------------------
    def append(self, role: str, text: str) -> None:
        prefix = "Вы" if role == "user" else "AI"
        self.feed.append(f"<b>{prefix}:</b> {text}")

    def ask(self) -> None:
        question = self.input.text().strip()
        if not question:
            return
        self.input.clear()
        self.append("user", question)
        if self._on_ask is None:
            self.append("assistant", "Локальный ответ недоступен — открой основной чат.")
            return
        try:
            answer = self._on_ask(question)
        except Exception as exc:  # noqa: BLE001 - never break the mini window
            answer = f"Ошибка: {exc}"
        self._last_answer = answer or ""
        self.append("assistant", self._last_answer or "…")

    def send_to_main(self) -> None:
        text = self._last_answer or self.input.text().strip()
        if text and self._on_send_main is not None:
            self._on_send_main(text)

    def show_centered(self) -> None:
        self.show()
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            self.move(
                screen.center().x() - self.width() // 2,
                screen.top() + 80,
            )
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show_centered()

    # -- frameless drag ------------------------------------------------------
    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        self._drag = None
        super().mouseReleaseEvent(event)


def create_mini_ai(
    parent: QWidget | None,
    *,
    on_ask: Callable[[str], str] | None = None,
    on_send_main: Callable[[str], None] | None = None,
) -> MiniAiWindow:
    return MiniAiWindow(parent, on_ask=on_ask, on_send_main=on_send_main)
