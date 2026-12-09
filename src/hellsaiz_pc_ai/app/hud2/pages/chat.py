"""HUD 3 chat: a focused conversation studio.

The page itself is new: slim action row, centred thread, pill quick commands and
a single calm composer. The functional widgets (transcript, input, buttons) are
injected from the application so the send pipeline stays untouched.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.hud2.widgets import (
    FocusRingOverlay,
    GhostButton,
    PrimaryButton,
    label,
)

QUICK_COMMANDS = (
    ("Что умею", "что ты умеешь?"),
    ("Погода", "какая погода?"),
    ("Блокнот", "открой блокнот"),
    ("Напомни", "напомни "),
)


class HudChatPage(QWidget):
    """New chat chrome around the existing transcript and composer widgets."""

    def __init__(
        self,
        *,
        transcript: QWidget,
        input_box: QWidget,
        send_button: QWidget,
        voice_button: QWidget,
        mute_button: QWidget,
        ai_button: QWidget,
        clear_button: QWidget,
        mini_button: QWidget,
        status_bar: QWidget,
        on_history: Callable[[], None] | None = None,
        on_speech_settings: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hudChatPage")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 16, 24, 10)
        root.setSpacing(8)

        # ---------------------------------------------------------------- action row
        top = QHBoxLayout()
        top.setSpacing(8)
        self.mode_label = label("Режим", "micro")
        top.addWidget(self.mode_label)
        top.addSpacing(2)
        self.ai_button = ai_button
        try:
            self.ai_button.setObjectName("hudModePill")
            self.ai_button.setFixedHeight(28)
            self.ai_button.setMinimumWidth(0)
        except Exception:  # noqa: BLE001 - keep the legacy toggle usable
            pass
        top.addWidget(self.ai_button)
        self.stt_button = self._mode_pill("STT", "Распознавание речи включено")
        self.tts_button = self._mode_pill("TTS", "Озвучка ответов включена")
        top.addWidget(self.stt_button)
        top.addWidget(self.tts_button)
        if on_speech_settings is not None:
            self.stt_button.clicked.connect(on_speech_settings)
            self.tts_button.clicked.connect(on_speech_settings)
        top.addStretch(1)
        self.mini_button = mini_button
        self.mini_button.setFixedHeight(26)
        top.addWidget(self.mini_button)
        self.history_button = GhostButton("История", "history")
        self.history_button.setFixedHeight(26)
        if on_history is not None:
            self.history_button.clicked.connect(on_history)
        top.addWidget(self.history_button)
        self.clear_button = clear_button
        self.clear_button.setFixedSize(26, 26)
        top.addWidget(self.clear_button)
        root.addLayout(top)

        # ---------------------------------------------------------------- status + thread
        self.status_bar = status_bar
        root.addWidget(self.status_bar)

        self.thread = QWidget()
        thread_layout = QVBoxLayout(self.thread)
        thread_layout.setContentsMargins(0, 0, 0, 0)
        thread_layout.setSpacing(0)
        self.transcript = transcript
        thread_layout.addWidget(self.transcript)
        root.addWidget(self.thread, 1)

        # ---------------------------------------------------------------- quick chips
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chips: list[QPushButton] = []
        for title, command in QUICK_COMMANDS:
            chip = QPushButton(title)
            chip.setObjectName("hudChip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setFixedHeight(30)
            chip.clicked.connect(
                lambda _checked=False, value=command: self._insert_command(value)
            )
            chips.addWidget(chip)
            self.chips.append(chip)
        chips.addStretch(1)
        root.addLayout(chips)

        # ---------------------------------------------------------------- composer
        composer = QFrame()
        composer.setObjectName("hudComposer")
        composer.setFixedHeight(60)
        composer_row = QHBoxLayout(composer)
        composer_row.setContentsMargins(10, 8, 10, 8)
        composer_row.setSpacing(6)

        self.mute_button = mute_button
        self.mute_button.setFixedHeight(28)
        composer_row.addWidget(self.mute_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.input_box = input_box
        try:
            self.input_box.setStyleSheet(
                "background: transparent; border: 0; padding: 4px 6px; font-size: 15px;"
            )
            self.input_box.setPlaceholderText("Спроси Hellsaiz…")
        except Exception:  # noqa: BLE001 - keep the legacy composer alive
            pass
        composer_row.addWidget(self.input_box, 1)

        self.voice_button = voice_button
        self.voice_button.setFixedSize(34, 34)
        composer_row.addWidget(self.voice_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.send_button = send_button
        self.send_button.setFixedSize(34, 34)
        # The legacy send arrow is dark (it was drawn on an amber capsule). In
        # the glass composer there is no capsule, so the arrow vanished: give the
        # button the accent plate the home command bar uses.
        self.send_button.setStyleSheet(
            f"QPushButton#sendButton {{ background: {T.accent}; border: 0; border-radius: 9px; }}"
            "QPushButton#sendButton:hover { background: #A9E1FF; }"
            f"QPushButton#sendButton:pressed {{ background: {T.accent_line}; }}"
            f"QPushButton#sendButton:disabled {{ background: {T.surface_high}; }}"
        )
        composer_row.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(composer)
        # The container is styled by QSS, so the focus ring is a painted overlay:
        # same accent, eased through the effect layer instead of snapping.
        self.composer_ring = FocusRingOverlay(
            composer, self.input_box, key="chat-composer", radius=T.r_lg
        )

        self.hint = label("Enter — отправить · Shift+Enter — новая строка", "micro")
        root.addWidget(self.hint)

        self._on_new_chat: Callable[[], None] | None = None
        self._sidebar_widget: QWidget | None = None

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self.hint.setVisible(self.height() >= 640)

    # ------------------------------------------------------------------ api
    def _mode_pill(self, text: str, tooltip: str) -> QPushButton:
        pill = QPushButton(text)
        pill.setObjectName("hudModePill")
        pill.setFixedHeight(28)
        pill.setCursor(Qt.CursorShape.PointingHandCursor)
        pill.setToolTip(tooltip)
        return pill

    def _insert_command(self, command: str) -> None:
        setter = getattr(self.input_box, "setText", None)
        if callable(setter):
            setter(command)
        focus = getattr(self.input_box, "setFocus", None)
        if callable(focus):
            focus()

    def set_history_callbacks(
        self,
        *,
        on_open: Callable[[int], None] | None = None,
        on_new: Callable[[], None] | None = None,
        conversations: Callable[[], list[dict[str, Any]]] | None = None,
    ) -> None:
        self._on_new_chat = on_new
        if self._sidebar_widget is not None:
            return

    def set_status(self, text: str, colour: str = T.ok) -> None:
        setter = getattr(self.status_bar, "set_state", None)
        if callable(setter):
            setter(text)


class ChatSidebar(QWidget):
    """Conversation list with a clear primary action."""

    def __init__(
        self,
        *,
        conversations: Callable[[], list[dict[str, Any]]],
        on_select: Callable[[int], None],
        on_new: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._conversations = conversations
        self._on_select = on_select
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.new_button = PrimaryButton("Новый чат", "plus")
        self.new_button.clicked.connect(on_new)
        layout.addWidget(self.new_button)

        caption = label("Диалоги", "caption")
        layout.addWidget(caption)
        self.list = QListWidget()
        self.list.setObjectName("scenarioList")
        self.list.setFrameShape(QListWidget.Shape.NoFrame)
        self.list.itemClicked.connect(self._activate)
        layout.addWidget(self.list, 1)

        self.empty = label("Пока нет диалогов — начни первый.", "caption")
        layout.addWidget(self.empty)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        entries = self._conversations()
        for entry in entries:
            title = str(entry.get("title") or "Чат")
            count = int(entry.get("messages") or 0)
            item = QListWidgetItem(f"{title}" + (f"  ·  {count}" if count else ""))
            item.setData(0x0100, int(entry.get("id") or 0))
            self.list.addItem(item)
        self.empty.setVisible(not entries)

    def _activate(self, item: QListWidgetItem) -> None:
        conversation_id = int(item.data(0x0100) or 0)
        if conversation_id:
            self._on_select(conversation_id)
