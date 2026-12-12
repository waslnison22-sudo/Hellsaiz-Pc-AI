"""HUD FX plugin entry point.

Qt is imported lazily inside the hooks: importing this module must succeed on a
machine without PySide6 so the plugin layer can be tested headlessly.

Motion design rules this plugin enforces:

* one owner per animated key — restarting an effect cancels the previous one;
* a page that contains graphics effects is never faded, it switches instantly;
* ``off`` (and the OS "reduce motion" switch) turns every effect into an
  immediate state change, and the interface stays fully usable.
"""

from __future__ import annotations

import json
from typing import Any

from hellsaiz_pc_ai.app import fx_bridge
from hellsaiz_pc_ai.plugins.api import EffectProfile, PluginBase, PluginContext
from hellsaiz_pc_ai.plugins.hud_fx.scheduler import SchedulerCore

PROFILE_SETTING = "profile"
SETTINGS_FILE = "settings.json"
DEFAULT_PROFILE = EffectProfile.STANDARD.value
PROFILE_CHOICES = tuple(item.value for item in EffectProfile)


class HudFxPlugin(PluginBase):
    """Built-in plugin that owns the app's motion vocabulary."""

    def __init__(self) -> None:
        self.ctx: PluginContext | None = None
        self.core: SchedulerCore | None = None
        self.driver: Any = None
        self.service: Any = None
        self._profile = DEFAULT_PROFILE
        self._unsubscribe_pages = None

    # ------------------------------------------------------------------ lifecycle
    def on_load(self, ctx: PluginContext) -> None:
        # Qt is only imported when the plugin actually loads.
        from hellsaiz_pc_ai.plugins.hud_fx.driver import QtDriver
        from hellsaiz_pc_ai.plugins.hud_fx.service import HudFxService

        self.ctx = ctx
        self._profile = self._read_profile()
        profile = ProfileOverride.resolve(self._profile)
        ctx.logger.info("loading HUD FX: profile=%s", profile.value)

        self.core = SchedulerCore(
            profile=profile,
            reduce_motion=fx_bridge.env_reduce_motion(),
        )
        self.driver = QtDriver(self.core)
        self.service = HudFxService(
            self.core,
            self.driver,
            theme=self._theme,
        )
        ctx.shared["scheduler"] = self.core
        ctx.shared["fx_service"] = self.service
        # Demonstrate the peer-plugin surface: a palette entry the host appends
        # to its own command list.
        if ctx.contributions is not None:
            from hellsaiz_pc_ai.plugins.api import PaletteContribution

            try:
                ctx.contributions.add_palette_action(
                    PaletteContribution(
                        "Проверить тост HUD FX",
                        "Показать тестовый тост в углу",
                        action_id="test-toast",
                        run=lambda: fx_bridge.notify(
                            "HUD FX: тост работает", level="ok", msec=3000
                        ),
                    )
                )
            except Exception:  # noqa: BLE001 - a palette entry is optional
                ctx.logger.debug("cannot add the HUD FX palette entry", exc_info=True)
        ctx.logger.info("HUD FX ready: %s", self.settings_snapshot())

    def on_enable(self) -> None:
        if self.service is None or self.ctx is None:
            return
        window = None
        pages = self.ctx.pages
        if pages is not None:
            try:
                window = pages.window()
            except Exception:  # noqa: BLE001 - optional anchor
                window = None
        if window is not None:
            self.service.attach_window(window)
        fx_bridge.set_provider(self.service)
        if pages is not None:
            try:
                self._unsubscribe_pages = pages.subscribe(self.service.on_page_changed)
            except Exception:  # noqa: BLE001 - keep the plugin usable without signals
                self.ctx.logger.warning("cannot subscribe to page changes", exc_info=True)
        self.ctx.logger.info("HUD FX enabled (profile=%s)", self.core.profile.value if self.core else "?")

    def on_disable(self) -> None:
        if self.service is None and self._unsubscribe_pages is None:
            return
        unsubscribe = self._unsubscribe_pages
        self._unsubscribe_pages = None
        if callable(unsubscribe):
            try:
                unsubscribe()
            except Exception:  # noqa: BLE001 - best-effort
                pass
        if self.service is not None:
            self.service.shutdown()
        fx_bridge.clear_provider(self.service)
        if self.ctx is not None:
            self.ctx.logger.info("HUD FX disabled")

    def on_unload(self) -> None:
        self.on_disable()
        if self.driver is not None:
            self.driver.shutdown()
            self.driver.deleteLater()
            self.driver = None
        if self.service is not None:
            self.service.deleteLater()
            self.service = None
        self.core = None

    def shutdown(self) -> None:
        self.on_unload()

    # ------------------------------------------------------------------ settings
    def settings_schema(self) -> dict[str, Any]:
        return {
            PROFILE_SETTING: {
                "type": "choice",
                "label": "Профиль анимаций",
                "choices": list(PROFILE_CHOICES),
                "default": DEFAULT_PROFILE,
                "hint": "off — без анимации, subtle — минимум, standard — обычный, rich — выразительный",
            }
        }

    def settings_snapshot(self) -> dict[str, Any]:
        if self.service is None:
            return {"profile": self._profile, "state": "не загружен"}
        snapshot = self.service.settings_snapshot()
        snapshot["profile_setting"] = self._profile
        return snapshot

    def apply_setting(self, name: str, value: Any) -> bool:
        if name != PROFILE_SETTING:
            return False
        profile = EffectProfile.coerce(value, default=EffectProfile(self._profile))
        if self.service is None or self.core is None:
            return False
        if not self.service.set_profile(profile.value):
            return False
        self._profile = profile.value
        self._write_profile(profile.value)
        if self.ctx is not None:
            self.ctx.logger.info("HUD FX profile -> %s (%s ms page enter)", profile.value,
                                 self.core.duration("page.enter"))
        return True

    def describe(self) -> str:
        return "Анимации и визуальные эффекты: переходы, ховер, скелетоны, плеер, чат, окна."

    # ------------------------------------------------------------------ internals
    def _theme(self) -> dict[str, str]:
        """Read tokens through the context facade — the plugin never invents colours."""
        ctx = self.ctx
        if ctx is None or ctx.theme is None:
            return {}
        try:
            return dict(ctx.theme.tokens())
        except Exception:  # noqa: BLE001 - tokens are cosmetic
            return {}

    def _read_profile(self) -> str:
        ctx = self.ctx
        if ctx is None:
            return DEFAULT_PROFILE
        try:
            raw = ctx.storage.read_text(SETTINGS_FILE, "")
        except Exception:  # noqa: BLE001 - storage is optional
            raw = ""
        if not raw.strip():
            return DEFAULT_PROFILE
        try:
            payload = json.loads(raw)
        except ValueError:
            return DEFAULT_PROFILE
        if not isinstance(payload, dict):
            return DEFAULT_PROFILE
        return EffectProfile.coerce(payload.get(PROFILE_SETTING), default=EffectProfile.STANDARD).value

    def _write_profile(self, value: str) -> None:
        ctx = self.ctx
        if ctx is None:
            return
        try:
            ctx.storage.write_text(
                SETTINGS_FILE,
                json.dumps({PROFILE_SETTING: value}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:  # noqa: BLE001 - a read-only plugin dir must not break the UI
            ctx.logger.warning("cannot persist the HUD FX profile", exc_info=True)


class ProfileOverride:
    """``HELLSAIZ_FX_PROFILE`` lets frames, tests and stress runs pin a profile."""

    @staticmethod
    def resolve(default: str) -> EffectProfile:
        raw = str(default or DEFAULT_PROFILE).strip().lower()
        try:
            from os import environ

            raw = str(environ.get("HELLSAIZ_FX_PROFILE", "")).strip().lower() or raw
        except Exception:  # noqa: BLE001 - environ always exists in practice
            pass
        return EffectProfile.coerce(raw, default=EffectProfile.STANDARD)


PLUGIN = HudFxPlugin

__all__ = ["HudFxPlugin", "PLUGIN", "PROFILE_CHOICES", "PROFILE_SETTING"]
