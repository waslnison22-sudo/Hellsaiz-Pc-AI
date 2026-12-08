"""Motion tokens for the legacy HUD surfaces.

Kept as the single vocabulary for the older pages while everything actually
animates through the effect layer (``app.fx_bridge`` → HUD FX). 120 ms for
tactile feedback, 180 ms for content enters, 260 ms for larger transitions.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QTimer
from PySide6.QtWidgets import QWidget

from hellsaiz_pc_ai.app import fx_bridge

FAST_MS = 120
BASE_MS = 180
SLOW_MS = 260
SPRING = QEasingCurve.Type.OutCubic
SOFT = QEasingCurve.Type.InOutQuad


def reduce_motion() -> bool:
    return fx_bridge.reduce_motion()


def fade(widget: QWidget, start: float = 0.0, end: float = 1.0, duration: int = BASE_MS):
    """Fade a widget in/out through the effect layer; returns a token or None."""
    if widget is None or reduce_motion():
        return None
    key = f"legacyfade:{id(widget)}"
    return key if fx_bridge.fade(widget, key, effect="reveal", start=start, end=end,
                                 context="motion") else None


def slide_in(widget: QWidget, offset: int = 14, duration: int = BASE_MS):
    """Small entrance for cards and dialogs (fade only, no position fights)."""
    return fade(widget, 0.0, 1.0, duration)


def deferred(delay_ms: int, callback) -> None:
    QTimer.singleShot(max(0, int(delay_ms)), callback)


__all__ = [
    "BASE_MS",
    "FAST_MS",
    "SLOW_MS",
    "SOFT",
    "SPRING",
    "deferred",
    "fade",
    "reduce_motion",
    "slide_in",
]
