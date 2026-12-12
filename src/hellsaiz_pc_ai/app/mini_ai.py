"""HUD 3 mini assistant: a compact glass card that lives above other windows.

Jarvis-style quick chat: one small card with the assistant's mark, a short feed,
suggestion chips and a single glass composer. Enter sends, Esc hides, the card can
be dragged by its header, and answers can be handed to the main chat.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app.hud2 import icons as hud_icons
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.hud2.widgets import IconButton, label

WIDTH = 460
HEIGHT = 560
RADIUS = 22

SUGGESTIONS = (
    ("Что умеешь", "что ты умеешь?"),
    ("Погода", "какая погода?"),
    ("Открой блокнот", "открой блокнот"),
)


class _Bubble(QFrame):
    """Glass bubble for the mini feed."""

    def __init__(self, role: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("miniBubbleUser" if role == "user" else "miniBubbleAssistant")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(0)
        body = QLabel(text)
        body.setObjectName("miniBubbleUserText" if role == "user" else "miniBubbleText")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(body)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(), self.sizePolicy().verticalPolicy())

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)
        user = self.objectName().endswith("User")
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        if user:
            gradient.setColorAt(0.0, QColor(T.accent))
            gradient.setColorAt(1.0, QColor("#7FD2F5"))
        else:
            gradient.setColorAt(0.0, QColor(255, 255, 255, 20))
            gradient.setColorAt(1.0, QColor(255, 255, 255, 10))
        painter.fillPath(path, gradient)
        if not user:
            painter.setPen(QPen(QColor(255, 255, 255, 30), 1.0))
            painter.drawPath(path)
        painter.end()


class MiniAiWindow(QWidget):
    """Frameless glass quick-ask window."""

    def __init__(
        self,
        parent: QWidget | None,
        *,
        on_ask: Callable[[str], str] | None = None,
        on_send_main: Callable[[str], None] | None = None,
        title: str = "Hellsaiz",
    ) -> None:
        super().__init__(parent)
        self.setObjectName("miniAiWindow")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFixedSize(WIDTH, HEIGHT)
        self._on_ask = on_ask
        self._on_send_main = on_send_main
        self._drag: QPoint | None = None
        self._last_answer = ""
        self._bubbles: list[QWidget] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        # ---------------------------------------------------------------- header
        header = QHBoxLayout()
        header.setSpacing(10)
        from hellsaiz_pc_ai.app.hud2.brand import BrandMark

        self.brand = BrandMark(34)
        self.brand.setObjectName("miniBrand")
        header.addWidget(self.brand)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        name = QLabel(title)
        name.setObjectName("miniTitle")
        title_box.addWidget(name)
        self.status = QLabel("готов помочь")
        self.status.setObjectName("miniStatus")
        title_box.addWidget(self.status)
        header.addLayout(title_box)
        header.addStretch(1)
        self.to_chat_button = IconButton("chat", "Открыть ответ в основном чате", T.text_muted, 30, 15)
        self.to_chat_button.setEnabled(False)
        self.to_chat_button.clicked.connect(self.send_to_main)
        header.addWidget(self.to_chat_button)
        self.clear_button = IconButton("trash", "Очистить", T.text_muted, 30, 15)
        self.clear_button.clicked.connect(self.clear_feed)
        header.addWidget(self.clear_button)
        self.close_button = IconButton("close", "Скрыть (Esc)", T.text_muted, 30, 15)
        self.close_button.clicked.connect(self.hide)
        header.addWidget(self.close_button)
        layout.addLayout(header)

        # ---------------------------------------------------------------- feed
        self.scroll = QScrollArea()
        self.scroll.setObjectName("miniFeedScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        feed_host = QWidget()
        feed_host.setObjectName("miniFeedHost")
        self.feed_layout = QVBoxLayout(feed_host)
        self.feed_layout.setContentsMargins(0, 4, 0, 4)
        self.feed_layout.setSpacing(8)
        self.feed_layout.addStretch(1)
        self.scroll.setWidget(feed_host)
        layout.addWidget(self.scroll, 1)

        # welcome block lives inside the feed and is centred there
        self.welcome = QWidget()
        welcome_layout = QVBoxLayout(self.welcome)
        welcome_layout.setContentsMargins(0, 18, 0, 18)
        welcome_layout.setSpacing(6)
        greeting = QLabel("Готов к быстрому чату?")
        greeting.setObjectName("miniGreeting")
        greeting.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome_layout.addWidget(greeting)
        greeting_hint = QLabel("Задай вопрос — ответ появится здесь же")
        greeting_hint.setObjectName("miniGreetingHint")
        greeting_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome_layout.addWidget(greeting_hint)
        welcome_layout.addSpacing(8)
        self.chips = []
        icon_names = ("spark", "weather", "folder")
        for index, (text, _command) in enumerate(SUGGESTIONS):
            chip = QPushButton(text)
            chip.setObjectName("hudSuggestion")
            chip.setFixedHeight(42)
            chip.setIcon(hud_icons.icon(icon_names[index % len(icon_names)], T.text_soft, 16))
            chip.setIconSize(QSize(16, 16))
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(
                lambda _checked=False, value=text: self._use_suggestion(value)
            )
            welcome_layout.addWidget(chip)
            self.chips.append(chip)
        self.feed_layout.addWidget(self.welcome)
        self.feed_layout.addStretch(1)

        composer = QFrame()
        composer.setObjectName("miniComposer")
        composer.setFixedHeight(52)
        composer_row = QHBoxLayout(composer)
        composer_row.setContentsMargins(12, 8, 8, 8)
        composer_row.setSpacing(6)
        self.input = QLineEdit()
        self.input.setObjectName("miniInput")
        self.input.setPlaceholderText("Спроси Hellsaiz…")
        self.input.returnPressed.connect(self.ask)
        self.input.textChanged.connect(self._sync_send_state)
        composer_row.addWidget(self.input, 1)
        self.mic_button = IconButton("mic", "Голосовой ввод", T.text_muted, 32, 16)
        composer_row.addWidget(self.mic_button)
        self.send_button = IconButton("send", "Отправить (Enter)", T.on_accent, 32, 15)
        self.send_button.setStyleSheet(
            f"QToolButton#hudIconButton {{ background: {T.accent}; border-radius: 9px; }}"
            f"QToolButton#hudIconButton:hover {{ background: #B5EBFF; }}"
        )
        self.send_button.clicked.connect(self.ask)
        composer_row.addWidget(self.send_button)
        layout.addWidget(composer)

        hint = label("Enter — отправить · Esc — скрыть", "micro")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)

        self._sync_send_state()
        self._shown_once = False

    # ------------------------------------------------------------------ painting
    def _apply_rounding(self) -> None:
        self.setMask(QWidget().mask())  # no-op guard for exotic platforms

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, RADIUS, RADIUS)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(26, 28, 32, 242))
        gradient.setColorAt(1.0, QColor(10, 11, 13, 246))
        painter.fillPath(path, gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1.0))
        painter.drawPath(path)
        # accent bloom in the top-left corner
        from PySide6.QtGui import QRadialGradient

        bloom = QRadialGradient(rect.left() + 40, rect.top() + 10, rect.width() * 0.7)
        accent = QColor(T.accent)
        accent.setAlpha(26)
        bloom.setColorAt(0.0, accent)
        bloom.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillPath(path, bloom)
        painter.end()

    # ------------------------------------------------------------------ feed
    def append(self, role: str, text: str) -> None:
        clean = " ".join(str(text or "").split())
        if not clean:
            return
        bubble = _Bubble(role, clean, self.scroll.widget())
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        holder = QWidget()
        holder.setLayout(row)
        if role == "user":
            row.addStretch(1)
            row.addWidget(bubble)
        else:
            row.addWidget(bubble)
            row.addStretch(1)
        self.feed_layout.insertWidget(self.feed_layout.count() - 1, holder)
        self._bubbles.append(holder)
        while len(self._bubbles) > 80:
            oldest = self._bubbles.pop(0)
            oldest.setParent(None)
            oldest.deleteLater()
        self.welcome.setVisible(False)
        QTimer.singleShot(
            30,
            lambda: self.scroll.verticalScrollBar().setValue(
                self.scroll.verticalScrollBar().maximum()
            ),
        )

    def clear_feed(self) -> None:
        for widget in self._bubbles:
            widget.setParent(None)
            widget.deleteLater()
        self._bubbles.clear()
        self._last_answer = ""
        self.welcome.setVisible(True)
        self._clear_typing()
        self._sync_chat_button()

    def _use_suggestion(self, text: str) -> None:
        self.input.setText(text)
        self.input.setFocus()
        self.ask()

    def _sync_send_state(self) -> None:
        self.send_button.setEnabled(bool(self.input.text().strip()))

    def set_status(self, text: str, colour: str = T.ok) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {colour};")

    def _ensure_typing(self) -> None:
        if getattr(self, "_typing_row", None) is not None:
            return
        from PySide6.QtWidgets import QLabel

        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(2, 0, 0, 0)
        bubble = QLabel("думаю")
        bubble.setObjectName("miniBubbleText")
        self._typing_bubble = bubble
        row.addWidget(bubble)
        row.addStretch(1)
        self.feed_layout.insertWidget(self.feed_layout.count() - 1, holder)
        self._typing_row = holder
        self._typing_phase = 0
        self._typing_timer = QTimer(self)
        self._typing_timer.setInterval(350)
        self._typing_timer.timeout.connect(self._tick_typing)
        self._typing_timer.start()

    def _tick_typing(self) -> None:
        self._typing_phase = (self._typing_phase + 1) % 4
        dots = "·" * self._typing_phase
        try:
            self._typing_bubble.setText("думаю" + (f" {dots}" if dots else ""))
        except RuntimeError:
            pass

    def _clear_typing(self) -> None:
        timer = getattr(self, "_typing_timer", None)
        if timer is not None:
            timer.stop()
            self._typing_timer = None
        row = getattr(self, "_typing_row", None)
        if row is not None:
            row.setParent(None)
            row.deleteLater()
            self._typing_row = None

    def _finish_ask(self) -> None:
        self._clear_typing()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.set_status("готов помочь")
        self.input.setEnabled(True)
        self.send_button.setEnabled(bool(self.input.text().strip()))
        try:
            self.input.setFocus()
        except RuntimeError:
            pass

    def ask(self) -> None:
        question = self.input.text().strip()
        if not question:
            return
        if getattr(self, "_ask_thread", None) is not None:
            return
        self.input.clear()
        self.append("user", question)
        self.set_status("думаю…", T.accent)
        self.input.setEnabled(False)
        self.send_button.setEnabled(False)
        self.setCursor(Qt.CursorShape.BusyCursor)
        if self._on_ask is None:
            self.set_status("готов помочь")
            self.append("assistant", "Локальный ответ недоступен — открой основной чат.")
            self._finish_ask()
            return

        from hellsaiz_pc_ai.app.ui_workers import CallableWorker

        self._ensure_typing()
        ask = self._on_ask
        worker = CallableWorker(lambda: ask(question), self, name="mini ask")

        def _done(answer: object) -> None:
            self._last_answer = str(answer or "").strip()
            self.append("assistant", self._last_answer or "…")
            self._sync_chat_button()

        def _failed(message: str) -> None:
            self.append("assistant", f"Ошибка: {message}")
            self.set_status("ошибка", T.danger)
            QTimer.singleShot(2500, lambda: self.set_status("готов помочь"))

        worker.completed.connect(_done)
        worker.failed.connect(_failed)
        worker.finished.connect(self._release_ask_thread)
        self._ask_thread = worker
        worker.start()

    def _release_ask_thread(self) -> None:
        self._ask_thread = None
        self._finish_ask()

    def _sync_chat_button(self) -> None:
        button = getattr(self, "to_chat_button", None)
        if button is not None:
            button.setEnabled(bool(self._last_answer))

    def send_to_main(self) -> None:
        text = self._last_answer or self.input.text().strip()
        if text and self._on_send_main is not None:
            self._on_send_main(text)

    def show_centered(self) -> None:
        self.show()
        try:
            from hellsaiz_pc_ai.app import fx_bridge

            fx_bridge.reveal(self, key="mini-ai")
        except Exception:  # noqa: BLE001 - cosmetic
            pass
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            x = screen.center().x() - self.width() // 2
            y = screen.top() + max(40, (screen.height() - self.height()) // 3)
            self.move(max(screen.left(), x), max(screen.top(), y))
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show_centered()

    # ------------------------------------------------------------------ drag
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 80:
            self._drag = event.globalPosition().toPoint() - self.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._drag = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt naming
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
