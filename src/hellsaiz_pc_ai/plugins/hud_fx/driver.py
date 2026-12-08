"""Qt half of HUD FX: one animation owner per key, one heartbeat for everything.

Every animated property in the interface goes through this driver, so the
scheduler's rules (replacement, context cancellation, profiles, reduce-motion)
actually hold. Interpolation is done with ``QVariantAnimation``; the tick-driven
effects (shimmer, pulse, equalizer) share a single 60 Hz timer instead of each
owning a ``QTimer``.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from PySide6.QtCore import QEasingCurve, QObject, QTimer, Qt, QVariantAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from hellsaiz_pc_ai.plugins.hud_fx.scheduler import AnimationHandle, SchedulerCore

TICK_MS = 16

EASINGS: dict[str, QEasingCurve.Type] = {
    "linear": QEasingCurve.Type.Linear,
    "out_cubic": QEasingCurve.Type.OutCubic,
    "in_out_cubic": QEasingCurve.Type.InOutCubic,
    "in_out_quad": QEasingCurve.Type.InOutQuad,
    "in_out_sine": QEasingCurve.Type.InOutSine,
    "out_quad": QEasingCurve.Type.OutQuad,
    "out_back": QEasingCurve.Type.OutBack,
}

logger = logging.getLogger("plugin.hud-fx.driver")


class _Entry:
    __slots__ = ("animation", "apply", "end", "on_finish", "widget", "target", "prop")

    def __init__(
        self,
        animation: QVariantAnimation | None,
        apply: Callable[[Any], None] | None,
        end: Any,
        on_finish: Callable[[], None] | None = None,
        widget: QWidget | None = None,
    ) -> None:
        self.animation = animation
        self.apply = apply
        self.end = end
        self.on_finish = on_finish
        self.widget = widget
        self.target: QObject | None = None
        self.prop: bytes | None = None


class QtDriver(QObject):
    """Executes the scheduler's decisions on real widgets."""

    def __init__(self, core: SchedulerCore, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.core = core
        self._entries: dict[str, _Entry] = {}
        self._ticks: dict[str, list[Any]] = {}
        self._ticker = QTimer(self)
        self._ticker.setTimerType(Qt.TimerType.PreciseTimer)
        self._ticker.setInterval(TICK_MS)
        self._ticker.timeout.connect(self._on_tick)
        self._unsubscribe = core.add_listener(self._on_cancelled)
        self._finished_slots: dict[str, Callable[[], None]] = {}

    # ------------------------------------------------------------------ timing
    def duration(self, effect: str) -> int:
        return self.core.duration(effect)

    def is_enabled(self) -> bool:
        return not self.core.is_off()

    # ------------------------------------------------------------------ animate
    def animate_value(
        self,
        key: str,
        effect: str,
        start: Any,
        end: Any,
        apply: Callable[[Any], None],
        *,
        context: str = "",
        on_finish: Callable[[], None] | None = None,
    ) -> AnimationHandle:
        """Tween a plain value and feed it to ``apply``."""
        handle = self.core.begin(key, effect, context=context)
        self._drop(key)
        entry = _Entry(None, apply, end, on_finish)
        if handle.immediate:
            try:
                apply(end)
            except RuntimeError:
                pass
            self.core.finish(key)
            self._run_finish(entry)
            return handle
        animation = QVariantAnimation(self)
        animation.setDuration(handle.duration)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.setEasingCurve(EASINGS.get(self.core.registry.easing(effect), QEasingCurve.Type.OutCubic))
        animation.valueChanged.connect(lambda value: self._apply_value(key, value))
        animation.finished.connect(lambda: self._on_finished(key))
        entry.animation = animation
        self._entries[key] = entry
        animation.start()
        return handle

    def animate_property(
        self,
        key: str,
        effect: str,
        target: QObject,
        prop: bytes,
        start: Any,
        end: Any,
        *,
        context: str = "",
        on_finish: Callable[[], None] | None = None,
    ) -> AnimationHandle:
        """Tween a real Qt property (``Property(float, get, set)`` on the target)."""
        from PySide6.QtCore import QPropertyAnimation

        handle = self.core.begin(key, effect, context=context)
        self._drop(key)
        entry = _Entry(None, None, end, on_finish)
        if handle.immediate:
            self._set_property(target, prop, end)
            self.core.finish(key)
            self._run_finish(entry)
            return handle
        animation = QPropertyAnimation(target, prop, self)
        animation.setDuration(handle.duration)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.setEasingCurve(EASINGS.get(self.core.registry.easing(effect), QEasingCurve.Type.OutCubic))
        animation.finished.connect(lambda: self._on_finished(key))
        entry.animation = animation
        entry.target = target
        entry.prop = prop
        self._entries[key] = entry
        animation.start()
        return handle

    def fade(
        self,
        widget: QWidget,
        key: str,
        *,
        effect: str = "reveal",
        start: float = 0.0,
        end: float = 1.0,
        context: str = "",
        on_finish: Callable[[], None] | None = None,
    ) -> AnimationHandle:
        """Fade a widget with an opacity effect that is always removed afterwards."""
        existing = widget.graphicsEffect()
        if isinstance(existing, QGraphicsOpacityEffect):
            effect_object = existing
        else:
            effect_object = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect_object)
        effect_object.setOpacity(float(start))

        def _apply(value: Any) -> None:
            try:
                effect_object.setOpacity(float(value))
            except RuntimeError:
                pass

        def _cleanup(widget=widget, effect_object=effect_object) -> None:
            # Deleting an effect from inside its own animation callback is a Qt
            # use-after-free; defer by one event-loop turn.
            def _deferred() -> None:
                try:
                    if widget.graphicsEffect() is effect_object:
                        widget.setGraphicsEffect(None)
                except RuntimeError:
                    pass

            QTimer.singleShot(0, _deferred)
            if on_finish is not None:
                on_finish()

        return self.animate_value(
            key,
            effect,
            float(start),
            float(end),
            _apply,
            context=context,
            on_finish=_cleanup,
        )

    def fade_window(
        self,
        widget: QWidget,
        key: str,
        *,
        effect: str = "reveal",
        context: str = "overlay",
        start: float = 0.0,
        end: float = 1.0,
    ) -> AnimationHandle:
        """Reveal a top-level window through ``windowOpacity`` (no painter tricks)."""
        try:
            widget.setWindowOpacity(float(start))
        except RuntimeError:
            return self.core.begin(key, effect, context=context)

        def _apply(value: Any) -> None:
            try:
                widget.setWindowOpacity(float(value))
            except RuntimeError:
                pass

        def _settle() -> None:
            try:
                widget.setWindowOpacity(float(end))
            except RuntimeError:
                pass

        return self.animate_value(
            key, effect, float(start), float(end), _apply, context=context, on_finish=_settle
        )

    # ------------------------------------------------------------------ control
    def stop(self, key: str) -> None:
        self.core.cancel(key)

    def stop_context(self, context: str, *, prefix: bool = False) -> int:
        return self.core.cancel_context(context, prefix=prefix)

    def stop_all(self) -> int:
        return self.core.cancel_all()

    def running(self, key: str) -> bool:
        return self.core.is_running(key)

    def active_keys(self) -> tuple[str, ...]:
        return self.core.active_keys()

    # ------------------------------------------------------------------ heartbeat
    def tick_subscribe(self, key: str, callback: Callable[[], None], interval_ms: int = TICK_MS) -> None:
        key = str(key)
        self._ticks[key] = [callback, max(TICK_MS, int(interval_ms)), 0]
        if not self._ticker.isActive():
            self._ticker.start()

    def tick_unsubscribe(self, key: str) -> None:
        self._ticks.pop(str(key), None)
        self._stop_ticker_if_idle()

    def tick_clear(self) -> None:
        self._ticks.clear()
        self._ticker.stop()

    def tick_count(self) -> int:
        return len(self._ticks)

    def ticker_active(self) -> bool:
        return self._ticker.isActive()

    def _stop_ticker_if_idle(self) -> None:
        if not self._ticks and self._ticker.isActive():
            self._ticker.stop()

    def _on_tick(self) -> None:
        if not self._ticks:
            self._ticker.stop()
            return
        for key, entry in list(self._ticks.items()):
            callback, interval, elapsed = entry
            elapsed += TICK_MS
            if elapsed < interval:
                entry[2] = elapsed
                continue
            entry[2] = 0
            try:
                callback()
            except RuntimeError:
                # The widget behind the callback is gone: drop the subscription.
                self._ticks.pop(key, None)
            except Exception:  # noqa: BLE001 - one effect must not stop the heartbeat
                logger.exception("[plugin:hud-fx] tick callback %s failed", key)
                self._ticks.pop(key, None)
        self._stop_ticker_if_idle()

    # ------------------------------------------------------------------ internals
    def _apply_value(self, key: str, value: Any) -> None:
        entry = self._entries.get(key)
        if entry is None or entry.apply is None:
            return
        try:
            entry.apply(value)
        except RuntimeError:
            self._drop(key)

    def _on_finished(self, key: str) -> None:
        entry = self._entries.get(key)
        if entry is None:
            return
        self._entries.pop(key, None)
        self.core.finish(key)
        self._run_finish(entry)
        self._dispose(entry)

    def _on_cancelled(self, handle: AnimationHandle, reason: str) -> None:
        entry = self._entries.pop(handle.key, None)
        if entry is None:
            return
        if entry.apply is not None:
            try:
                entry.apply(entry.end)
            except RuntimeError:
                pass
        elif entry.target is not None and entry.prop is not None:
            self._set_property(entry.target, entry.prop, entry.end)
        self._dispose(entry)
        self._run_finish(entry)

    def _drop(self, key: str) -> None:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._dispose(entry)

    @staticmethod
    def _dispose(entry: _Entry) -> None:
        animation = entry.animation
        if animation is None:
            return
        try:
            animation.stop()
        except RuntimeError:
            pass
        try:
            animation.deleteLater()
        except RuntimeError:
            pass
        entry.animation = None

    @staticmethod
    def _run_finish(entry: _Entry) -> None:
        callback = entry.on_finish
        entry.on_finish = None
        if callback is None:
            return
        try:
            callback()
        except RuntimeError:
            pass
        except Exception:  # noqa: BLE001 - cleanup must never crash the UI
            logger.exception("[plugin:hud-fx] animation cleanup failed")

    @staticmethod
    def _set_property(target: QObject, prop: bytes, value: Any) -> None:
        try:
            target.setProperty(prop.decode(), value)
        except (RuntimeError, TypeError):
            pass

    def shutdown(self) -> None:
        self._ticks.clear()
        self._ticker.stop()
        self.core.cancel_all()
        self._unsubscribe()
        for entry in list(self._entries.values()):
            self._dispose(entry)
        self._entries.clear()


__all__ = ["EASINGS", "QtDriver", "TICK_MS"]
