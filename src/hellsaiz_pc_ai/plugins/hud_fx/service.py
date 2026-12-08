"""HUD FX service: the object the rest of the application sees.

It implements the small provider API declared by ``app.fx_bridge`` on top of the
scheduler and the Qt driver, and it enforces the two hard rules from the HUD FX
specification:

* a page that contains child graphics effects is never faded (that combination
  is what produced ``QPainter: Painter not active``);
* disabling the plugin, or switching the profile to ``off``, leaves every widget
  in its final state with no timers running.
"""

from __future__ import annotations

import itertools
import logging
from typing import Any, Callable

from PySide6.QtCore import QObject

from hellsaiz_pc_ai.app import fx_bridge
from hellsaiz_pc_ai.plugins.hud_fx.driver import QtDriver
from hellsaiz_pc_ai.plugins.hud_fx.scheduler import SchedulerCore
from hellsaiz_pc_ai.plugins.hud_fx.toast import ToastLayer

logger = logging.getLogger("plugin.hud-fx")


def has_child_effects(widget: Any) -> bool:
    """Reuse the app's existing rule instead of re-implementing it."""
    from hellsaiz_pc_ai.app.hud_components import has_child_effects as rule

    return bool(rule(widget))


class HudFxService(QObject):
    """Provider implementation registered into ``app.fx_bridge``."""

    def __init__(
        self,
        core: SchedulerCore,
        driver: QtDriver,
        *,
        theme: Callable[[], dict[str, str]] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.core = core
        self.driver = driver
        self._theme = theme or (lambda: {})
        self._toasts: ToastLayer | None = None
        self._window: Any = None
        self._last_page = ""
        self._keys = itertools.count(1)

    # ------------------------------------------------------------------ provider api
    def is_enabled(self) -> bool:
        self._sync_reduce_motion()
        return not self.core.is_off()

    def reduce_motion(self) -> bool:
        return fx_bridge.env_reduce_motion() or fx_bridge.system_reduce_motion()

    def duration(self, effect: str) -> int:
        self._sync_reduce_motion()
        return self.core.duration(effect)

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
    ) -> bool:
        self._sync_reduce_motion()
        self.driver.animate_value(
            key, effect, start, end, apply, context=context, on_finish=on_finish
        )
        return True

    def animate_property(
        self,
        key: str,
        effect: str,
        target: Any,
        prop: bytes,
        start: Any,
        end: Any,
        *,
        context: str = "",
        on_finish: Callable[[], None] | None = None,
    ) -> bool:
        self._sync_reduce_motion()
        self.driver.animate_property(
            key, effect, target, prop, start, end, context=context, on_finish=on_finish
        )
        return True

    def fade(
        self,
        widget: Any,
        key: str,
        *,
        effect: str = "reveal",
        start: float = 0.0,
        end: float = 1.0,
        context: str = "",
        on_finish: Callable[[], None] | None = None,
    ) -> bool:
        if widget is None:
            return False
        self._sync_reduce_motion()
        if self.core.is_off():
            return False
        if has_child_effects(widget):
            # Opacity over nested effects is the known painter-error source.
            return False
        self.driver.fade(
            widget, key, effect=effect, start=start, end=end, context=context, on_finish=on_finish
        )
        return True

    def page_enter(self, widget: Any, key: str) -> bool:
        if widget is None or not self.is_enabled():
            return False
        if has_child_effects(widget):
            logger.debug("page %s has child effects: switching instantly", key)
            return False
        self.driver.fade(
            widget,
            f"fx.page:{key}",
            effect="page.enter",
            start=0.0,
            end=1.0,
            context=f"page:{key}",
        )
        return True

    def page_leave(self, key: str) -> int:
        return self.driver.stop_context(f"page:{key}")

    def reveal(self, widget: Any, key: str = "") -> bool:
        if widget is None or not self.is_enabled():
            return False
        token = key or f"widget:{self._next_key()}"
        try:
            is_window = bool(widget.isWindow())
        except RuntimeError:
            return False
        if is_window:
            self.driver.fade_window(
                widget, f"fx.reveal:{token}", effect="reveal", context="overlay"
            )
        else:
            self.fade(widget, f"fx.reveal:{token}", effect="reveal", context="overlay")
        return True

    def hover(self, widget: Any, value: float, *, key: str = "") -> bool:
        if widget is None or not self.is_enabled():
            return False
        token = key or getattr(widget, "_fx_key", "") or f"widget:{self._next_key()}"
        try:
            current = float(widget.property("hoverLevel") or 0.0)
        except (RuntimeError, TypeError, ValueError):
            current = 0.0
        effect = "hover.in" if float(value) > current else "hover.out"
        try:
            self.driver.animate_property(
                f"fx.hover:{token}", effect, widget, b"hoverLevel", current, float(value),
                context="hover",
            )
        except (RuntimeError, TypeError):
            return False
        return True

    def tick_subscribe(self, key: str, callback: Callable[[], None], interval_ms: int = 16) -> bool:
        self._sync_reduce_motion()
        if self.core.is_off():
            return False
        self.driver.tick_subscribe(key, callback, interval_ms)
        return True

    def tick_unsubscribe(self, key: str) -> None:
        self.driver.tick_unsubscribe(key)

    def tick_active(self) -> bool:
        return self.driver.ticker_active()

    def notify(self, text: str, level: str = "info", msec: int = 2600) -> bool:
        layer = self._ensure_toasts()
        if layer is None:
            return False
        layer.show(text, level=level, msec=msec)
        return True

    def cancel(self, key: str) -> None:
        self.driver.stop(key)

    def cancel_context(self, context: str, *, prefix: bool = False) -> int:
        return self.driver.stop_context(context, prefix=prefix)

    # ------------------------------------------------------------------ lifecycle
    def attach_window(self, window: Any) -> None:
        self._window = window

    def on_page_changed(self, key: str) -> None:
        key = str(key)
        previous = self._last_page
        self._last_page = key
        # Every page-scoped animation except the incoming one is cancelled: the
        # interface must never show a half-played transition from the old page.
        target = f"page:{key}"
        for context in self.core.active_contexts():
            if context.startswith("page:") and context != target:
                self.driver.stop_context(context)
        if previous and previous != key:
            self.driver.stop_context(f"page:{previous}")
        host = fx_bridge.page_host(key)
        if host is not None and host.widget is not None:
            self.page_enter(host.widget, key)

    def sync_theme(self) -> None:
        """Re-read tokens after a live theme change; effects repaint themselves."""
        self._toasts_palette_changed()

    def shutdown(self) -> None:
        self.driver.tick_clear()
        self.driver.stop_all()
        if self._toasts is not None:
            self._toasts.destroy()
            self._toasts = None
        self._last_page = ""

    # ------------------------------------------------------------------ settings
    def set_profile(self, profile: str) -> bool:
        try:
            self.core.set_profile(profile)
        except Exception:  # noqa: BLE001
            logger.exception("[plugin:hud-fx] cannot set profile %r", profile)
            return False
        return True

    def settings_snapshot(self) -> dict[str, Any]:
        snapshot = self.core.describe()
        snapshot["ticks"] = self.driver.tick_count()
        snapshot["toasts"] = self._toasts is not None
        return snapshot

    # ------------------------------------------------------------------ internals
    def _next_key(self) -> int:
        return next(self._keys)

    def _sync_reduce_motion(self) -> None:
        try:
            self.core.set_reduce_motion(self.reduce_motion())
        except Exception:  # noqa: BLE001 - the OS probe is best-effort
            logger.exception("[plugin:hud-fx] reduce-motion probe failed")

    def _ensure_toasts(self) -> ToastLayer | None:
        if self._toasts is not None:
            return self._toasts
        window = self._window
        if window is None:
            return None
        try:
            self._toasts = ToastLayer(window, self.driver, self._palette)
        except RuntimeError:
            return None
        return self._toasts

    def _toasts_palette_changed(self) -> None:
        if self._toasts is None:
            return
        for card in list(self._toasts._cards):  # noqa: SLF001 - internal refresh
            try:
                card.setStyleSheet(card.styleSheet())
            except RuntimeError:
                pass

    def _palette(self) -> dict[str, str]:
        try:
            tokens = self._theme() or {}
        except Exception:  # noqa: BLE001 - tokens are cosmetic
            tokens = {}
        return {
            "accent": str(tokens.get("accent", "#9BE1FF")),
            "text": str(tokens.get("text", "#FFFFFF")),
            "surface": str(tokens.get("toast_surface", "rgba(16, 18, 21, 240)")),
            "hairline": str(tokens.get("hairline", "rgba(255, 255, 255, 30)")),
            "ok": str(tokens.get("ok", "#6EE7B7")),
            "warn": str(tokens.get("warn", "#F7CE84")),
            "danger": str(tokens.get("danger", "#FF8E86")),
            "info": str(tokens.get("accent", "#9BE1FF")),
        }


__all__ = ["HudFxService", "has_child_effects"]
