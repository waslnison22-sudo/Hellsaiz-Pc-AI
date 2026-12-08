"""Neutral bridge between the interface and whatever provides visual effects.

Pages and widgets never talk to a plugin. They ask this module for motion, and
this module forwards the request to the active effect provider — the built-in
HUD FX plugin. With no provider (plugin disabled, profile ``off``, headless
test) every helper degrades to the correct final state without any animation.

The module itself is Qt-free: it only forwards calls.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable

logger = logging.getLogger(__name__)

#: Effects provider (duck-typed). Registered by the HUD FX plugin on enable.
_PROVIDER: Any = None
_GENERATION = 0


# --------------------------------------------------------------------------- provider
def set_provider(provider: Any) -> None:
    global _PROVIDER, _GENERATION
    _PROVIDER = provider
    _GENERATION += 1


def clear_provider(provider: Any = None) -> None:
    """Drop the provider (only if it is still the one being torn down)."""
    global _PROVIDER, _GENERATION
    if provider is not None and _PROVIDER is not provider:
        return
    _PROVIDER = None
    _GENERATION += 1
    _PAGES.clear()


def get_provider() -> Any:
    return _PROVIDER


def generation() -> int:
    return _GENERATION


def is_enabled() -> bool:
    return _call("is_enabled", default=False) is True


def _call(name: str, *args: Any, default: Any = None, **kwargs: Any) -> Any:
    provider = _PROVIDER
    if provider is None:
        return default
    method = getattr(provider, name, None)
    if method is None:
        return default
    try:
        return method(*args, **kwargs)
    except Exception:  # noqa: BLE001 - a broken effect must never break the UI
        logger.exception("[fx] provider.%s failed", name)
        return default


# --------------------------------------------------------------------------- motion
def reduce_motion() -> bool:
    """One predicate for the whole app: provider, then env, then the OS hint."""
    provider = _PROVIDER
    if provider is not None:
        method = getattr(provider, "reduce_motion", None)
        if callable(method):
            try:
                return bool(method())
            except Exception:  # noqa: BLE001
                logger.exception("[fx] reduce_motion failed")
    if env_reduce_motion():
        return True
    return system_reduce_motion()


def env_reduce_motion() -> bool:
    raw = os.environ.get("HELLSAIZ_REDUCE_MOTION", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def system_reduce_motion() -> bool:
    """Windows/desktop "reduce motion" hint; False without a Qt application."""
    try:
        from PySide6.QtGui import QGuiApplication
    except ImportError:
        return False
    instance = QGuiApplication.instance()
    if instance is None:
        return False
    try:
        hints = instance.styleHints()
        accessor = getattr(hints, "reduceMotion", None)
        if callable(accessor):
            return bool(accessor())
    except (RuntimeError, AttributeError, TypeError):
        return False
    return False


def duration(effect: str) -> int:
    """Profile-adjusted duration in milliseconds (0 means "jump to the end")."""
    value = _call("duration", effect, default=0)
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def animate_value(
    key: str,
    effect: str,
    start: Any,
    end: Any,
    apply: Callable[[Any], None],
    *,
    context: str = "",
    on_finish: Callable[[], None] | None = None,
) -> bool:
    return bool(
        _call(
            "animate_value",
            key,
            effect,
            start,
            end,
            apply,
            context=context,
            on_finish=on_finish,
            default=False,
        )
    )


def animate_property(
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
    return bool(
        _call(
            "animate_property",
            key,
            effect,
            target,
            prop,
            start,
            end,
            context=context,
            on_finish=on_finish,
            default=False,
        )
    )


def fade(widget: Any, key: str, *, effect: str = "reveal", start: float = 0.0, end: float = 1.0,
         context: str = "", on_finish: Callable[[], None] | None = None) -> bool:
    return bool(
        _call(
            "fade",
            widget,
            key,
            effect=effect,
            start=start,
            end=end,
            context=context,
            on_finish=on_finish,
            default=False,
        )
    )


def reveal(widget: Any, key: str = "") -> bool:
    return bool(_call("reveal", widget, key=key, default=False))


def page_enter(widget: Any, key: str) -> bool:
    return bool(_call("page_enter", widget, key, default=False))


def hover(widget: Any, value: float, *, key: str = "") -> bool:
    return bool(_call("hover", widget, value, key=key, default=False))


def cancel(key: str) -> None:
    _call("cancel", key)


def cancel_context(context: str, *, prefix: bool = False) -> int:
    value = _call("cancel_context", context, prefix=prefix, default=0)
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------- heartbeat
def tick_subscribe(key: str, callback: Callable[[], None], interval_ms: int = 16) -> bool:
    return bool(_call("tick_subscribe", key, callback, interval_ms=interval_ms, default=False))


def tick_unsubscribe(key: str) -> None:
    _call("tick_unsubscribe", key)


def tick_active() -> bool:
    return bool(_call("tick_active", default=False))


# --------------------------------------------------------------------------- toasts
def notify(text: str, level: str = "info", msec: int = 2600) -> bool:
    """Queue a short event toast; silently ignored when no provider is active."""
    return bool(_call("notify", text, level=level, msec=msec, default=False))


# --------------------------------------------------------------------------- page hosts
class PageHost:
    """A page plus the transparent overlay the effect layer may draw into."""

    __slots__ = ("key", "widget", "overlay")

    def __init__(self, key: str, widget: Any, overlay: Any = None) -> None:
        self.key = key
        self.widget = widget
        self.overlay = overlay

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<PageHost {self.key}>"


_PAGES: dict[str, PageHost] = {}
_CURRENT_KEY = ""


def register_page(key: str, widget: Any, overlay: Any = None) -> PageHost:
    host = PageHost(str(key), widget, overlay)
    _PAGES[host.key] = host
    return host


def unregister_page(key: str) -> None:
    _PAGES.pop(str(key), None)


def page_hosts() -> dict[str, PageHost]:
    return dict(_PAGES)


def page_host(key: str) -> PageHost | None:
    return _PAGES.get(str(key))


def page_keys() -> tuple[str, ...]:
    return tuple(_PAGES)


def effect_host(key: str) -> Any:
    host = _PAGES.get(str(key))
    return host.overlay if host is not None else None


def set_current_page(key: str) -> None:
    global _CURRENT_KEY
    _CURRENT_KEY = str(key)


def current_page() -> str:
    return _CURRENT_KEY


def window_of(key: str) -> Any:
    host = _PAGES.get(str(key))
    if host is None or host.widget is None:
        return None
    try:
        return host.widget.window()
    except (RuntimeError, AttributeError):
        return None


__all__ = [
    "PageHost",
    "animate_property",
    "animate_value",
    "cancel",
    "cancel_context",
    "clear_provider",
    "current_page",
    "duration",
    "effect_host",
    "env_reduce_motion",
    "fade",
    "generation",
    "get_provider",
    "hover",
    "is_enabled",
    "notify",
    "page_enter",
    "page_host",
    "page_hosts",
    "page_keys",
    "reduce_motion",
    "register_page",
    "reveal",
    "set_current_page",
    "set_provider",
    "system_reduce_motion",
    "tick_subscribe",
    "tick_unsubscribe",
    "unregister_page",
    "window_of",
]
