"""HUD 3 motion: fast, calm, purposeful.

Every transition is short (140–220 ms) and only communicates a state change:
page enter (fade + 8 px rise), sidebar collapse (width), hover (surface fade),
pressed (2 % scale via opacity), focus (border pulse). Reduce-motion is honoured.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QTimer
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

FAST = 140
BASE = 200
SLOW = 320
EASE = QEasingCurve.Type.OutCubic
EASE_IN_OUT = QEasingCurve.Type.InOutQuad


def reduce_motion() -> bool:
    if os.environ.get("HELLSAIZ_REDUCE_MOTION", "").strip().lower() in {"1", "true", "yes"}:
        return True
    try:
        from hellsaiz_pc_ai.app.chat_page import reduce_motion as app_reduce

        return bool(app_reduce())
    except Exception:  # noqa: BLE001 - motion is cosmetic
        return False


def fade(widget: QWidget, start: float = 0.0, end: float = 1.0, duration: int = BASE):
    if reduce_motion():
        return None
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(start)
    widget.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(duration)
    animation.setStartValue(start)
    animation.setEndValue(end)
    animation.setEasingCurve(EASE)
    animation.start()

    def _cleanup() -> None:
        # Drop the page-level effect once the fade is over: a lingering effect
        # breaks nested widget effects (bubble shadows) and hides messages.
        # Deferred: deleting an effect from inside its own animation callback is
        # a use-after-free inside Qt (0xC0000409 fast-fail).
        try:
            if widget.graphicsEffect() is effect:
                widget.setGraphicsEffect(None)
        except RuntimeError:
            pass

    animation.finished.connect(lambda: QTimer.singleShot(0, _cleanup))
    return animation


def enter(widget: QWidget, offset: int = 8, duration: int = BASE):
    """Fade in with a small upward rise; the standard page/card entrance."""
    if reduce_motion():
        return None
    start = widget.pos()
    widget.move(start.x(), start.y() + offset)
    animation = QPropertyAnimation(widget, b"pos", widget)
    animation.setDuration(duration)
    animation.setStartValue(QPoint(start.x(), start.y() + offset))
    animation.setEndValue(start)
    animation.setEasingCurve(EASE)
    animation.start()
    widget._enter_animation = animation  # type: ignore[attr-defined]
    fade(widget, 0.0, 1.0, duration)
    return animation


def animate_width(widget: QWidget, target: int, duration: int = BASE):
    if reduce_motion():
        widget.setFixedWidth(target)
        return None
    animation = QPropertyAnimation(widget, b"maximumWidth", widget)
    animation.setDuration(duration)
    animation.setStartValue(widget.width())
    animation.setEndValue(target)
    animation.setEasingCurve(EASE_IN_OUT)
    animation.start()
    widget._width_animation = animation  # type: ignore[attr-defined]
    return animation


def stagger(widgets: list[QWidget], step_ms: int = 40, offset: int = 6) -> None:
    """Entrance for lists: each row appears a bit later than the previous one."""
    if reduce_motion():
        return
    for index, widget in enumerate(widgets):
        widget.setVisible(False)
        def reveal(w=widget, i=index) -> None:
            w.setVisible(True)
            enter(w, offset)
        QTimer.singleShot(index * step_ms, reveal)
