"""Motion tokens and helpers for the HUD 2.1 animations.

All timings live here so screens feel consistent: 120 ms for tactile feedback,
180 ms for content enters, 260 ms for larger transitions. Reduce-motion is
respected through ``HELLSAIZ_REDUCE_MOTION=1`` and the existing app preference.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QTimer
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

FAST_MS = 120
BASE_MS = 180
SLOW_MS = 260
SPRING = QEasingCurve.Type.OutCubic
SOFT = QEasingCurve.Type.InOutQuad


def reduce_motion() -> bool:
    if os.environ.get("HELLSAIZ_REDUCE_MOTION", "").strip() in {"1", "true", "yes"}:
        return True
    try:
        from hellsaiz_pc_ai.app.chat_page import reduce_motion as app_reduce

        return bool(app_reduce())
    except Exception:  # noqa: BLE001 - motion is cosmetic
        return False


def fade(widget: QWidget, start: float = 0.0, end: float = 1.0, duration: int = BASE_MS):
    """Fade a widget in/out; returns the animation (or None when motion is off)."""
    if not reduce_motion():
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(float(start))
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", widget)
        animation.setDuration(duration)
        animation.setStartValue(float(start))
        animation.setEndValue(float(end))
        animation.setEasingCurve(SPRING)
        animation.start()
        return animation
    return None


def slide_in(widget: QWidget, offset: int = 14, duration: int = BASE_MS):
    """Small upward slide with a fade, used for cards and dialogs."""
    if reduce_motion():
        return None
    from PySide6.QtCore import QPoint, QPropertyAnimation

    start = widget.pos()
    widget.move(start.x(), start.y() + offset)
    animation = QPropertyAnimation(widget, b"pos", widget)
    animation.setDuration(duration)
    animation.setStartValue(QPoint(start.x(), start.y() + offset))
    animation.setEndValue(start)
    animation.setEasingCurve(SPRING)
    animation.start()
    widget._slide_animation = animation  # keep a reference alive
    return animation


def deferred(delay_ms: int, callback) -> None:
    QTimer.singleShot(max(0, int(delay_ms)), callback)
