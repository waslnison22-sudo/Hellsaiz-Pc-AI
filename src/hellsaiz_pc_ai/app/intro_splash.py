"""Animated intro screen (HUD 2.1).

Replaces the static QSplashScreen pixmap: a rounded card with the brand mark, a
live stage line ("готовлю страницы…") and a progress bar that moves forward as
real startup phases finish. It fades out as soon as the main window is ready.
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QWidget

from hellsaiz_pc_ai.app import design

WIDTH = 520
HEIGHT = 300
CARD_RADIUS = 24


class IntroSplash(QWidget):
    """Frameless, rounded intro with real progress."""

    def __init__(self, icon: QPixmap | None = None, version: str = "") -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.SplashScreen
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAutoFillBackground(False)
        self.setWindowTitle("Hellsaiz — запуск")
        self.setFixedSize(WIDTH, HEIGHT)
        self._icon = icon if icon is not None and not icon.isNull() else None
        self._version = version
        self._stage = "запускаю Hellsaiz…"
        self._target = 0.06
        self._progress = 0.06
        self._closing = False
        self._started = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    # -- lifecycle -----------------------------------------------------------
    def start(self) -> None:
        self.show()
        self._center()
        self._timer.start()
        self._started = time.monotonic()
        # Safety net: a slow antivirus scan must never leave the splash on screen.
        QTimer.singleShot(15000, self._force_close)

    def _force_close(self) -> None:
        if self.isVisible():
            self._timer.stop()
            self.close()

    def _center(self) -> None:
        screen = self.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(
            area.center().x() - self.width() // 2,
            area.center().y() - self.height() // 2,
        )

    def set_stage(self, text: str, progress: float | None = None) -> None:
        """Update the stage line and (optionally) the progress target."""
        self._stage = str(text or self._stage)
        if progress is not None:
            self._target = max(0.0, min(1.0, float(progress)))
        else:
            self._target = min(1.0, self._target + 0.12)
        self.update()

    def finish(self, window=None) -> None:
        """Hold the card briefly, then fade out and close."""
        if self._closing:
            return
        self._closing = True
        self._target = 1.0
        elapsed_ms = (time.monotonic() - self._started) * 1000
        delay = int(max(0, 900 - elapsed_ms))
        QTimer.singleShot(delay, self._fade_out)

    def _fade_out(self) -> None:
        self._timer.stop()
        self._progress = 1.0
        self._opacity = 1.0
        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(16)
        self._fade_timer.timeout.connect(self._fade_step)
        self._fade_timer.start()

    def _fade_step(self) -> None:
        self._opacity = max(0.0, self._opacity - 0.10)
        self.setWindowOpacity(self._opacity)
        if self._opacity <= 0.0:
            self._fade_timer.stop()
            self.close()

    # -- animation -----------------------------------------------------------
    def _tick(self) -> None:
        if self._closing:
            return
        # ease toward the target so stage changes never jump
        gap = self._target - self._progress
        self._progress += gap * 0.10
        if self._progress > 0.995:
            self._progress = min(self._progress, 0.995)
        self.update()

    # -- painting ------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        theme = design.active_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        card = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(card, CARD_RADIUS, CARD_RADIUS)
        gradient = QLinearGradient(card.topLeft(), card.bottomRight())
        gradient.setColorAt(0.0, QColor(theme.backdrop))
        gradient.setColorAt(1.0, QColor(theme.ground))
        painter.fillPath(path, gradient)
        pen = QPen(QColor(theme.hairline_strong))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.setPen(Qt.PenStyle.NoPen)

        # soft accent glow behind the brand
        glow = QLinearGradient(card.topLeft(), card.topRight())
        glow.setColorAt(0.0, QColor(0, 0, 0, 0))
        glow.setColorAt(0.5, QColor(theme.accent))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setOpacity(0.05 + 0.02 * math.sin(time.monotonic() * 2.0))
        painter.setBrush(glow)
        painter.drawPath(path)
        painter.setOpacity(1.0)

        # brand mark
        mark = QRectF(card.left() + 28, card.top() + 28, 56, 56)
        mark_path = QPainterPath()
        mark_path.addRoundedRect(mark, 16, 16)
        brand = QLinearGradient(mark.topLeft(), mark.bottomRight())
        brand.setColorAt(0.0, QColor(theme.accent))
        brand.setColorAt(1.0, QColor(theme.accent_pressed))
        painter.fillPath(mark_path, brand)
        font = QFont("Segoe UI Variable Display", 22)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.on_accent))
        painter.drawText(mark, Qt.AlignmentFlag.AlignCenter, "H")
        painter.setPen(Qt.PenStyle.NoPen)

        title_font = QFont("Segoe UI Variable Display", 19)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.text_primary))
        painter.drawText(
            QRectF(mark.right() + 16, mark.top() + 2, card.width() - 140, 28),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "Hellsaiz PC AI",
        )
        sub_font = QFont("Segoe UI Variable Text", 10)
        painter.setFont(sub_font)
        painter.setPen(QColor(theme.text_secondary))
        painter.drawText(
            QRectF(mark.right() + 16, mark.top() + 30, card.width() - 140, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "персональный ассистент",
        )

        # stage line
        painter.setFont(sub_font)
        painter.setPen(QColor(theme.text_secondary))
        painter.drawText(
            QRectF(card.left() + 28, card.top() + 108, card.width() - 56, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._stage,
        )
        painter.setPen(QColor(theme.text_muted))
        painter.drawText(
            QRectF(card.left() + 28, card.top() + 108, card.width() - 56, 22),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{int(self._progress * 100)}%",
        )

        # progress track
        track = QRectF(card.left() + 28, card.top() + 140, card.width() - 56, 6)
        track_path = QPainterPath()
        track_path.addRoundedRect(track, 3, 3)
        painter.fillPath(track_path, QColor(theme.surface_3))
        fill = QRectF(track.left(), track.top(), max(6.0, track.width() * self._progress), track.height())
        fill_path = QPainterPath()
        fill_path.addRoundedRect(fill, 3, 3)
        accent = QLinearGradient(track.topLeft(), track.topRight())
        accent.setColorAt(0.0, QColor(theme.accent))
        accent.setColorAt(1.0, QColor(theme.accent_hover))
        painter.fillPath(fill_path, accent)

        # hints
        painter.setFont(sub_font)
        painter.setPen(QColor(theme.text_muted))
        painter.drawText(
            QRectF(card.left() + 28, card.bottom() - 44, 240, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"версия {self._version}",
        )
        painter.drawText(
            QRectF(card.right() - 268, card.bottom() - 44, 240, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "Ctrl+K — палитра команд",
        )

        # tiny orbit dots while loading
        centre = QPointF(card.right() - 44, card.top() + 56)
        for index in range(3):
            angle = time.monotonic() * 2.2 + index * 2.094
            dot = QPointF(
                centre.x() + math.cos(angle) * 12,
                centre.y() + math.sin(angle) * 12,
            )
            colour = QColor(theme.accent)
            colour.setAlpha(90 + 60 * index)
            painter.setBrush(colour)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(dot, 2.4, 2.4)
        painter.end()
