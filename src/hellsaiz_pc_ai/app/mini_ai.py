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
    background: #0E0F12;
    border: 1px solid rgba(255, 255, 255, 30);
    border-radius: 18px;
}
QLabel#miniAiBrand {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #E8C29E, stop:1 #D9A87C);
    color: #1A140F;
    border-radius: 9px;
    font-size: 14px;
    font-weight: 800;
}
QLabel#miniAiTitle {
    color: #F7F8F8;
    font-size: 13px;
    font-weight: 700;
}
QLabel#miniAiStatus {
    color: #9CA3AF;
    font-size: 10px;
    font-weight: 600;
}
QLabel#miniAiHint {
    color: #6F7378;
    font-size: 10px;
}
QTextEdit#miniAiFeed {
    background: #16171C;
    color: #F7F8F8;
    border: 1px solid rgba(255, 255, 255, 18);
    border-radius: 14px;
    font-size: 13px;
    padding: 10px;
}
QLineEdit#miniAiInput {
    background: #1E1F25;
    color: #F7F8F8;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 14px;
    padding: 10px 14px;
    font-size: 13px;
}
QLineEdit#miniAiInput:focus {
    border: 1px solid #E8C29E;
}
QPushButton#miniAiSend {
    background: #E8C29E;
    color: #1B1B19;
    border: 0;
    border-radius: 14px;
    padding: 9px 16px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#miniAiSend:hover {
    background: #F2D3B6;
}
QPushButton#miniAiGhost {
    background: rgba(255, 255, 255, 10);
    color: #C9CDD2;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 10px;
    padding: 6px 10px;
    font-size: 11px;
}
QPushButton#miniAiGhost:hover {
    background: rgba(255, 255, 255, 20);
    color: #F7F8F8;
}
"""

WELCOME = (
    "Я рядом: спроси что угодно, не открывая главное окно.\n"
    "Enter — отправить, Shift+Enter — перенос, Esc — скрыть."
)


class MiniAiWindow(QWidget):
    """Frameless quick-ask window with a short feed."""

    WINDOW_RADIUS = 18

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
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(380, 300)
        self.resize(480, 400)
        self._on_ask = on_ask
        self._on_send_main = on_send_main
        self._drag: QPoint | None = None
        self._last_answer = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        brand = QLabel("H")
        brand.setObjectName("miniAiBrand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.setFixedSize(26, 26)
        header.addWidget(brand)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title_label = QLabel(title)
        title_label.setObjectName("miniAiTitle")
        title_box.addWidget(title_label)
        self.status = QLabel("локальные ответы и ИИ")
        self.status.setObjectName("miniAiStatus")
        title_box.addWidget(self.status)
        header.addLayout(title_box)
        header.addStretch(1)
        self.clear_button = QPushButton("Очистить")
        self.clear_button.setObjectName("miniAiGhost")
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_button.clicked.connect(self.clear_feed)
        header.addWidget(self.clear_button)
        close_button = QPushButton("✕")
        close_button.setObjectName("miniAiGhost")
        close_button.setFixedSize(28, 26)
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.setToolTip("Скрыть (Esc)")
        close_button.clicked.connect(self.hide)
        header.addWidget(close_button)
        layout.addLayout(header)

        self.feed = QTextEdit()
        self.feed.setObjectName("miniAiFeed")
        self.feed.setReadOnly(True)
        layout.addWidget(self.feed, 1)

        self.input = QLineEdit()
        self.input.setObjectName("miniAiInput")
        self.input.setPlaceholderText("Спроси что угодно…")
        self.input.returnPressed.connect(self.ask)
        layout.addWidget(self.input)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.hint = QLabel("Ctrl+Shift+Space — открыть · Esc — скрыть")
        self.hint.setObjectName("miniAiHint")
        actions.addWidget(self.hint)
        actions.addStretch(1)
        to_chat = QPushButton("В чат")
        to_chat.setObjectName("miniAiGhost")
        to_chat.setCursor(Qt.CursorShape.PointingHandCursor)
        to_chat.clicked.connect(self.send_to_main)
        actions.addWidget(to_chat)
        send = QPushButton("Спросить")
        send.setObjectName("miniAiSend")
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.clicked.connect(self.ask)
        actions.addWidget(send)
        layout.addLayout(actions)

        self.clear_feed()
        self._apply_rounding()

    def _apply_rounding(self) -> None:
        from hellsaiz_pc_ai.app.rounded import apply_rounded_corners

        apply_rounded_corners(self, self.WINDOW_RADIUS)

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._apply_rounding()

    # -- behaviour -----------------------------------------------------------
    def append(self, role: str, text: str) -> None:
        prefix = "Вы" if role == "user" else "AI"
        colour = "#E8C29E" if role == "user" else "#8AB4F8"
        safe = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.feed.append(
            f'<p style="margin:4px 0"><b style="color:{colour}">{prefix}:</b> {safe}</p>'
        )

    def clear_feed(self) -> None:
        self.feed.clear()
        self.feed.append(f'<p style="color:#6F7378">{WELCOME}</p>')
        self._last_answer = ""

    def ask(self) -> None:
        question = self.input.text().strip()
        if not question:
            return
        self.input.clear()
        if not self._last_answer and not self.feed.toPlainText().strip().startswith("Вы"):
            self.feed.clear()
        self.append("user", question)
        if self._on_ask is None:
            self.append("assistant", "Локальный ответ недоступен — открой основной чат.")
            return
        self.status.setText("думаю…")
        try:
            answer = self._on_ask(question)
        except Exception as exc:  # noqa: BLE001 - never break the mini window
            answer = f"Ошибка: {exc}"
        self.status.setText("локальные ответы и ИИ")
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
            x = screen.center().x() - self.width() // 2
            y = screen.top() + 80
            self.move(max(screen.left(), x), max(screen.top(), y))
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

    def keyPressEvent(self, event: Any) -> None:  # noqa: N802 - Qt naming
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)


def create_mini_ai(
    parent: QWidget | None,
    *,
    on_ask: Callable[[str], str] | None = None,
    on_send_main: Callable[[str], None] | None = None,
) -> MiniAiWindow:
    return MiniAiWindow(parent, on_ask=on_ask, on_send_main=on_send_main)
