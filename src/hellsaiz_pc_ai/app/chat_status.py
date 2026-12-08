"""Chat status bar: assistant state with colour and a live equalizer.

The chat used to show the state only as a hidden label (kept for the tray/HUD).
This widget brings it back as a slim bar above the transcript: a coloured dot,
the state text and animated bars while the assistant is busy.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from hellsaiz_pc_ai.app import fx_bridge
from hellsaiz_pc_ai.app.motion import reduce_motion

FRAME_MS = 90

STATE_STYLES: dict[str, tuple[str, str]] = {
    # state: (label, colour)
    "Готов": ("Готов", "#7DD487"),
    "Слушаю": ("Слушаю…", "#5EC8E5"),
    "Слушаю…": ("Слушаю…", "#5EC8E5"),
    "Думаю": ("Думаю…", "#F5C04A"),
    "Думаю…": ("Думаю…", "#F5C04A"),
    "Говорю": ("Говорю…", "#A78BFA"),
    "Ошибка": ("Ошибка", "#FF7B72"),
    "думаю": ("Думаю…", "#F5C04A"),
    "слушаю": ("Слушаю…", "#5EC8E5"),
}


def state_label(state: str) -> tuple[str, str]:
    return STATE_STYLES.get(str(state or "").strip(), (str(state or "Готов"), "#9CA3AF"))


class _Wave(QWidget):
    """Small equalizer: decorative, driven by the effect layer's heartbeat."""

    BARS = 4

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 14)
        self._phase = 0.0
        self._active = False
        self._colour = QColor("#7DD487")
        self._tick_key = f"equalizer:{id(self):x}"
        self._running = False

    def set_state(self, colour: str, active: bool) -> None:
        self._colour = QColor(colour)
        self._active = active
        if active:
            self._start()
        else:
            self._stop()
            self._phase = 0.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        if self._active:
            self._start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().hideEvent(event)
        self._stop()

    def _start(self) -> None:
        if self._running or reduce_motion() or not self._active:
            return
        if fx_bridge.tick_subscribe(self._tick_key, self._advance, interval_ms=FRAME_MS):
            self._running = True

    def _stop(self) -> None:
        self._running = False
        fx_bridge.tick_unsubscribe(self._tick_key)

    def is_running(self) -> bool:
        return self._running

    def _advance(self) -> None:
        self._phase = (self._phase + 0.7) % 6.28318
        self.update(self.rect())

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        colour = QColor(self._colour)
        width = 3.0
        gap = 2.0
        total = self.BARS * width + (self.BARS - 1) * gap
        start = (self.width() - total) / 2
        for index in range(self.BARS):
            if self._active:
                import math

                factor = 0.45 + 0.55 * abs(math.sin(self._phase + index * 0.9))
            else:
                factor = 0.35
            height = max(3.0, (self.height() - 2) * factor)
            colour.setAlpha(230 if self._active else 120)
            painter.setBrush(colour)
            x = start + index * (width + gap)
            y = (self.height() - height) / 2
            painter.drawRoundedRect(QRectF(x, y, width, height), 1.5, 1.5)
        painter.end()


class ChatStatusBar(QWidget):
    """Row with a dot, state text and the equalizer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("chatStatusBar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(8)
        self._dot = QLabel("●")
        self._dot.setObjectName("chatStatusDot")
        layout.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._label = QLabel("Готов")
        self._label.setObjectName("chatStatusText")
        layout.addWidget(self._label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._wave = _Wave()
        layout.addWidget(self._wave, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addStretch(1)
        self.set_state("Готов")

    def set_state(self, state: str) -> None:
        label, colour = state_label(state)
        self._label.setText(label)
        self._dot.setStyleSheet(f"color: {colour}; font-size: 11px;")
        busy = label not in ("Готов",)
        self._wave.set_state(colour, busy)
