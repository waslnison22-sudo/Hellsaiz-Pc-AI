"""Qt bootstrap for the plugin layer.

Creates the host, gives plugins their facades (theme tokens, page hosts, event
bus) and loads the built-in plugins. Everything is wrapped so a broken plugin —
or a broken plugin *layer* — can never prevent the application from starting.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

from hellsaiz_pc_ai import config
from hellsaiz_pc_ai.app import fx_bridge
from hellsaiz_pc_ai.plugins.loader import PluginHost
from hellsaiz_pc_ai.version import APP_VERSION

logger = logging.getLogger("hellsaiz.plugins")

HUD_FX_SLUG = "hud-fx"


def builtin_plugins_dir() -> Path:
    import hellsaiz_pc_ai.plugins as package

    return Path(package.__file__).resolve().parent


def user_plugins_dir() -> Path:
    return config.user_data_dir() / "plugins"


def plugins_state_path() -> Path:
    return config.user_data_dir() / "plugins.json"


class _ThemeFacade:
    """Token access for plugins: they read the theme, they never set colours."""

    def __init__(self) -> None:
        self._subscribers: list[Callable[[str], None]] = []

    def tokens(self) -> dict[str, Any]:
        import dataclasses

        from hellsaiz_pc_ai.app.hud2.tokens import TOKENS

        return dataclasses.asdict(TOKENS)

    def token(self, name: str, default: Any = "") -> Any:
        return self.tokens().get(str(name), default)

    def subscribe(self, callback: Callable[[str], None]) -> Callable[[], None]:
        self._subscribers.append(callback)

        def _unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return _unsubscribe

    def notify_changed(self, name: str = "") -> None:
        for callback in list(self._subscribers):
            try:
                callback(name)
            except Exception:  # noqa: BLE001 - theme refresh is cosmetic
                logger.exception("theme subscriber failed")


class _EventsFacade:
    """Tiny named event bus for plugins (page changes, theme, pending work)."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[[Any], None]]] = {}

    def subscribe(self, name: str, callback: Callable[[Any], None]) -> Callable[[], None]:
        self._subscribers.setdefault(str(name), []).append(callback)

        def _unsubscribe() -> None:
            bucket = self._subscribers.get(str(name), [])
            if callback in bucket:
                bucket.remove(callback)

        return _unsubscribe

    def emit(self, name: str, payload: Any = None) -> None:
        for callback in list(self._subscribers.get(str(name), [])):
            try:
                callback(payload)
            except Exception:  # noqa: BLE001 - one listener must not break the app
                logger.exception("plugin event listener for %r failed", name)


class _PagesFacade:
    """Page hosts: named anchors instead of widget internals."""

    def __init__(self, runtime: "PluginRuntime") -> None:
        self._runtime = runtime

    def keys(self) -> tuple[str, ...]:
        return fx_bridge.page_keys()

    def host(self, key: str) -> Any:
        return fx_bridge.page_host(key)

    def effect_host(self, key: str) -> Any:
        return fx_bridge.effect_host(key)

    def current_key(self) -> str:
        return fx_bridge.current_page()

    def window(self) -> Any:
        shell = self._runtime.shell
        if shell is not None:
            try:
                return shell.window()
            except RuntimeError:
                return None
        return self._runtime.window

    def subscribe(self, callback: Callable[[str], None]) -> Callable[[], None]:
        shell = self._runtime.shell
        if shell is None:
            return lambda: None
        try:
            shell.page_changed.connect(callback)
        except (RuntimeError, TypeError):
            logger.warning("cannot subscribe to page changes", exc_info=True)
            return lambda: None

        def _unsubscribe() -> None:
            try:
                shell.page_changed.disconnect(callback)
            except (RuntimeError, TypeError):
                pass

        return _unsubscribe


class _ContributionsRegistry:
    """Per-plugin facades behind one aggregator the host UI can read."""

    def __init__(self) -> None:
        self._facades: dict[str, Any] = {}

    def facade_for(self, slug: str) -> Any:
        from hellsaiz_pc_ai.plugins.api import ContributionsFacade

        slug = str(slug)
        if slug not in self._facades:
            self._facades[slug] = ContributionsFacade(slug)
        return self._facades[slug]

    def palette_actions(self) -> list[Any]:
        actions: list[Any] = []
        for slug in sorted(self._facades):
            actions.extend(self._facades[slug].palette_actions())
        return actions

    def clear(self) -> None:
        for facade in self._facades.values():
            facade.clear()
        self._facades.clear()


class PluginRuntime(QObject):
    """Process-wide plugin runtime (one per application instance)."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.window: Any = None
        self.shell: Any = None
        self.theme = _ThemeFacade()
        self.events = _EventsFacade()
        self.pages = _PagesFacade(self)
        self.contributions = _ContributionsRegistry()
        self.host: PluginHost | None = None
        self.bootstrapped = False
        self.error = ""

    # ------------------------------------------------------------------ lifecycle
    def bootstrap(self, *, window: Any, shell: Any) -> PluginHost | None:
        """Discover and load plugins once the shell exists."""
        if self.bootstrapped:
            return self.host
        self.window = window
        self.shell = shell
        self.bootstrapped = True
        if str(os.environ.get("HELLSAIZ_PLUGINS", "1")).strip().lower() in {
            "0",
            "false",
            "no",
            "off",
        }:
            # Escape hatch: start the app without any plugin, e.g. while debugging
            # a broken plugin directory or measuring the core startup path.
            logger.info("plugin layer disabled by HELLSAIZ_PLUGINS")
            self.changed.emit()
            return None
        try:
            host = PluginHost(
                builtin_dir=builtin_plugins_dir(),
                user_dir=user_plugins_dir(),
                state_path=plugins_state_path(),
                services={
                    "theme": self.theme,
                    "pages": self.pages,
                    "events": self.events,
                    "contributions": self.contributions.facade_for,
                },
                app_version=APP_VERSION,
            )
            host.discover()
            host.load_all()
            self.host = host
            logger.info("plugins loaded: %s", [row["slug"] for row in host.rows()])
        except Exception:  # noqa: BLE001 - the app must start even if plugins cannot
            logger.exception("plugin layer failed to start")
            self.error = "Плагины не загрузились: см. журнал"
        self.changed.emit()
        return self.host

    def shutdown(self) -> None:
        host = self.host
        if host is None:
            return
        try:
            host.shutdown()
        except Exception:  # noqa: BLE001 - shutdown is best-effort
            logger.exception("plugin shutdown failed")
        self.host = None

    # ------------------------------------------------------------------ queries
    def rows(self) -> list[dict[str, Any]]:
        host = self.host
        return host.rows() if host is not None else []

    def record(self, slug: str) -> Any:
        host = self.host
        return host.record(slug) if host is not None else None

    def instance(self, slug: str) -> Any:
        record = self.record(slug)
        return record.instance if record is not None else None

    def is_enabled(self, slug: str) -> bool:
        record = self.record(slug)
        return bool(record is not None and record.active)

    def local_conversation_reply(self, text: str) -> str:
        """Use the enabled offline conversation plugin, then the safe legacy bank."""
        host = self.host
        if host is not None:
            try:
                service = host.services.get("local_conversation")
                callback = getattr(service, "reply", None)
                if callable(callback):
                    return str(callback(text))
            except Exception:  # noqa: BLE001 - optional plugin must not break chat
                logger.exception("local conversation plugin failed")
        from hellsaiz_pc_ai.app import local_talk

        return local_talk.reply(text)

    def set_enabled(self, slug: str, enabled: bool) -> bool:
        host = self.host
        if host is None:
            return False
        ok = host.set_enabled(slug, bool(enabled))
        self.changed.emit()
        return ok

    # ------------------------------------------------------------------ HUD FX
    def fx_plugin(self) -> Any:
        return self.instance(HUD_FX_SLUG)

    def fx_snapshot(self) -> dict[str, Any]:
        instance = self.fx_plugin()
        if instance is None:
            return {}
        try:
            return dict(instance.settings_snapshot())
        except Exception:  # noqa: BLE001 - reporting only
            logger.exception("HUD FX snapshot failed")
            return {}

    def set_fx_profile(self, profile: str) -> bool:
        instance = self.fx_plugin()
        if instance is None:
            return False
        try:
            ok = bool(instance.apply_setting("profile", profile))
        except Exception:  # noqa: BLE001
            logger.exception("HUD FX profile change failed")
            return False
        self.changed.emit()
        return ok

    def fx_profile(self) -> str:
        snapshot = self.fx_snapshot()
        return str(snapshot.get("profile_setting") or snapshot.get("profile") or "")

    # ------------------------------------------------------------------ housekeeping
    def open_plugin_folder(self) -> Path:
        directory = user_plugins_dir()
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.warning("cannot create %s", directory)
        return directory

    def theme_changed(self, name: str = "") -> None:
        self.theme.notify_changed(name)
        self.events.emit("theme_changed", name)
        instance = self.fx_plugin()
        if instance is not None:
            service = getattr(instance, "service", None)
            if service is not None:
                try:
                    service.sync_theme()
                except Exception:  # noqa: BLE001 - cosmetic
                    logger.exception("HUD FX theme refresh failed")


_RUNTIME: PluginRuntime | None = None


def runtime() -> PluginRuntime:
    """Process-wide runtime; created on first use (after QApplication exists)."""
    global _RUNTIME
    if _RUNTIME is None:
        _RUNTIME = PluginRuntime()
    return _RUNTIME


__all__ = [
    "HUD_FX_SLUG",
    "PluginRuntime",
    "builtin_plugins_dir",
    "plugins_state_path",
    "runtime",
    "user_plugins_dir",
]
