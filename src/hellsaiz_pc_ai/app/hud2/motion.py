"""HUD 3 motion vocabulary.

This module no longer animates anything by itself: it is the neutral vocabulary
pages use (names, durations, convenience helpers) and every call is forwarded to
the effect layer through ``app.fx_bridge``. With HUD FX disabled — or with the
``off`` profile — each helper lands on the final state immediately, so pages
never need a second code path.

Durations mirror ``app/motion.py`` and the scheduler registry: 120 / 180 / 260 ms.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QTimer
from PySide6.QtWidgets import QWidget

from hellsaiz_pc_ai.app import fx_bridge

FAST = 120
BASE = 180
SLOW = 260
EASE = QEasingCurve.Type.OutCubic
EASE_IN_OUT = QEasingCurve.Type.InOutQuad


def reduce_motion() -> bool:
    """One predicate for every module (plugin → env → OS hint)."""
    return fx_bridge.reduce_motion()


def fade(widget: QWidget | None, start: float = 0.0, end: float = 1.0, duration: int = BASE):
    """Fade a widget through the effect layer; returns a token or ``None``."""
    if widget is None or reduce_motion():
        return None
    key = f"hudfade:{id(widget)}"
    return key if fx_bridge.fade(widget, key, effect="reveal", start=start, end=end,
                                 context="motion") else None


def enter(widget: QWidget | None, offset: int = 8, duration: int = BASE):
    """The standard entrance: a short fade, no layout-affecting movement."""
    return fade(widget, 0.0, 1.0, duration)


def animate_width(widget: QWidget | None, target: int, duration: int = BASE):
    """Ease a widget's width; also works when it had ``setFixedWidth`` applied."""
    if widget is None:
        return None
    target = int(target)
    if reduce_motion():
        widget.setFixedWidth(target)
        return None
    start = int(widget.width())

    def _apply(value) -> None:
        try:
            widget.setFixedWidth(int(value))
        except RuntimeError:
            pass

    def _finish() -> None:
        try:
            widget.setFixedWidth(target)
        except RuntimeError:
            pass

    key = f"hudwidth:{id(widget)}"
    if fx_bridge.animate_value(key, "collapse", start, target, _apply, context="layout",
                               on_finish=_finish):
        return key
    widget.setFixedWidth(target)
    return None


def stagger(widgets: list[QWidget], step_ms: int = 40, offset: int = 6) -> None:
    """Entrance for lists: each row appears a bit later than the previous one."""
    items = [widget for widget in widgets if widget is not None]
    if not items:
        return
    if reduce_motion():
        for widget in items:
            widget.setVisible(True)
        return
    step = int(fx_bridge.duration("stagger.step") or step_ms)
    for index, widget in enumerate(items):
        widget.setVisible(False)

        def reveal(current: QWidget = widget) -> None:
            current.setVisible(True)
            enter(current, offset)

        QTimer.singleShot(max(0, index * step), reveal)


__all__ = [
    "BASE",
    "EASE",
    "EASE_IN_OUT",
    "FAST",
    "SLOW",
    "animate_width",
    "enter",
    "fade",
    "reduce_motion",
    "stagger",
]
