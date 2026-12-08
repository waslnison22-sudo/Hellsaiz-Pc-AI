"""Skeleton loading placeholders with a soft shimmer (HUD 2.1).

Screens use these while real data is on its way: they keep the layout stable and
read as "content is coming" instead of an empty card or a jumping spinner.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QVBoxLayout, QWidget

from hellsaiz_pc_ai.app import design, fx_bridge
from hellsaiz_pc_ai.app.motion import reduce_motion

FRAME_MS = 40


class SkeletonBlock(QWidget):
    """A rounded placeholder that sweeps a highlight across its surface.

    The shimmer phase is advanced by the effect layer's shared heartbeat, so the
    whole interface has one repaint clock instead of one timer per placeholder.
    """

    def __init__(self, height: int = 14, radius: int = 8, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(int(height))
        self.setMinimumWidth(24)
        self._radius = int(radius)
        self._phase = 0.0
        self._tick_key = f"skeleton:{id(self):x}"
        self._running = False

    def start(self) -> None:
        if reduce_motion() or self._running:
            return
        if fx_bridge.tick_subscribe(self._tick_key, self._advance, interval_ms=FRAME_MS):
            self._running = True

    def stop(self) -> None:
        self._running = False
        fx_bridge.tick_unsubscribe(self._tick_key)

    def is_running(self) -> bool:
        return self._running

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self.start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().hideEvent(event)
        self.stop()

    def _advance(self) -> None:
        self._phase = (self._phase + 0.035) % 1.0
        self.update(self.rect())

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        theme = design.active_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        base = QColor(theme.surface_2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawRoundedRect(rect, self._radius, self._radius)
        if not reduce_motion():
            highlight = QColor(theme.surface_3)
            highlight.setAlpha(210)
            gradient = QLinearGradient(rect.topLeft(), rect.topRight())
            band = rect.width() * 0.35
            centre = -band + (rect.width() + 2 * band) * self._phase
            gradient.setColorAt(0.0, QColor(0, 0, 0, 0))
            gradient.setColorAt(max(0.0, min(1.0, (centre - band) / max(1.0, rect.width()))), QColor(0, 0, 0, 0))
            gradient.setColorAt(max(0.0, min(1.0, centre / max(1.0, rect.width()))), highlight)
            gradient.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setBrush(gradient)
            painter.drawRoundedRect(rect, self._radius, self._radius)
        painter.end()


class SkeletonLines(QWidget):
    """A stack of text-like shimmer lines."""

    def __init__(self, lines: int = 3, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.blocks: list[SkeletonBlock] = []
        for index in range(max(1, lines)):
            block = SkeletonBlock(height=12, radius=6, parent=self)
            if index == lines - 1:
                block.setFixedWidth(140)
            layout.addWidget(block)
            self.blocks.append(block)
        layout.addStretch(1)

    def start(self) -> None:
        for block in self.blocks:
            block.start()

    def stop(self) -> None:
        for block in self.blocks:
            block.stop()
