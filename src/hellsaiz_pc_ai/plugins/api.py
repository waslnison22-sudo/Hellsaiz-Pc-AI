"""Plugin API: the contract between the core app and a plugin.

Nothing in this module imports Qt. The layer has to be importable on a headless
machine (CI runs the core test group without Qt libraries), so a plugin that
needs widgets imports Qt itself, lazily, inside its own hooks.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

#: Frozen for the whole 1.x line of the app. Bumping it is a breaking change for
#: every installed plugin, so tests pin it (see ``tests/test_plugin_contract.py``).
PLUGIN_API_VERSION = 1


class PluginError(Exception):
    """Base class for everything the plugin layer raises on purpose."""


class ManifestError(PluginError):
    """A manifest is missing, malformed, unsafe or built for another API."""

    def __init__(self, message: str, *, code: str = "schema") -> None:
        super().__init__(message)
        self.code = code


class Permission(str, Enum):
    """Declarative capability a plugin must ask for in its manifest."""

    UI_EFFECTS = "ui_effects"
    NETWORK = "network"
    DATA_WRITE = "data_write"
    COMPANION = "companion"
    HOTKEYS = "hotkeys"


class EffectProfile(str, Enum):
    """How much motion the user wants. ``OFF`` must still be fully usable."""

    OFF = "off"
    SUBTLE = "subtle"
    STANDARD = "standard"
    RICH = "rich"

    @classmethod
    def coerce(cls, value: Any, default: "EffectProfile" = None) -> "EffectProfile":
        fallback = default or cls.STANDARD
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).strip().lower())
        except (ValueError, TypeError):
            return fallback


@runtime_checkable
class ThemeFacade(Protocol):
    """Read-only view of the active theme; a plugin never invents colours."""

    def tokens(self) -> Mapping[str, Any]: ...

    def token(self, name: str, default: Any = "") -> Any: ...

    def subscribe(self, callback: Any) -> Any: ...


@runtime_checkable
class SchedulerFacade(Protocol):
    """The animation registry owned by the plugin layer's effect plugin."""

    def duration(self, effect: str) -> int: ...

    def begin(self, key: str, effect: str, context: str = "") -> Any: ...

    def cancel_context(self, context: str) -> None: ...


@runtime_checkable
class PagesFacade(Protocol):
    """Named per-page effect hosts. Pages themselves know nothing about this."""

    def keys(self) -> tuple[str, ...]: ...

    def host(self, key: str) -> Any: ...

    def effect_host(self, key: str) -> Any: ...

    def current_key(self) -> str: ...


@runtime_checkable
class EventsFacade(Protocol):
    """Read-only subscription to core application events."""

    def subscribe(self, name: str, callback: Any) -> Any: ...

    def emit(self, name: str, payload: Any = None) -> None: ...


@dataclass(frozen=True)
class PluginStorage:
    """Per-plugin writable area: ``<plugin-dir>/data`` by default."""

    root: Path
    writable: bool = False

    def path(self, name: str) -> Path:
        """Resolve ``name`` inside the plugin storage, refusing to escape it."""
        from hellsaiz_pc_ai.plugins.manifest import safe_child

        return safe_child(self.root, name)

    def ensure(self) -> Path:
        if not self.writable:
            raise PluginError(
                "storage is read-only: declare the 'data_write' permission in plugin.json"
            )
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def write_text(self, name: str, text: str) -> Path:
        root = self.ensure()
        target = self.path(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if root not in target.parents and target.parent != root:
            raise PluginError(f"path {name!r} escapes the plugin storage")
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(target)
        return target

    def read_text(self, name: str, default: str = "") -> str:
        try:
            return self.path(name).read_text(encoding="utf-8-sig")
        except OSError:
            return default


class PluginContext:
    """The facade a plugin talks to the core through.

    Deliberately narrow: logging, storage, theme tokens, the animation
    scheduler, page hosts and the event bus. No widget access, no window, no
    service locator, so a plugin cannot reach into the app's internals.
    """

    __slots__ = (
        "slug",
        "plugin_dir",
        "storage",
        "logger",
        "permissions",
        "app_version",
        "theme",
        "scheduler",
        "pages",
        "events",
        "settings",
        "shared",
        "contributions",
    )

    def __init__(
        self,
        *,
        slug: str,
        plugin_dir: Path,
        storage: PluginStorage,
        logger: logging.Logger,
        permissions: frozenset[Permission],
        app_version: str = "",
        theme: Any = None,
        scheduler: Any = None,
        pages: Any = None,
        events: Any = None,
        settings: Mapping[str, Any] | None = None,
        shared: dict[str, Any] | None = None,
        contributions: "ContributionsFacade | None" = None,
    ) -> None:
        self.slug = slug
        self.plugin_dir = plugin_dir
        self.storage = storage
        self.logger = logger
        self.permissions = permissions
        self.app_version = app_version
        self.theme = theme
        self.scheduler = scheduler
        self.pages = pages
        self.events = events
        self.settings = MappingProxyType(dict(settings or {}))
        #: Services published by other plugins (e.g. the effect scheduler).
        self.shared: dict[str, Any] = shared if shared is not None else {}
        #: Palette entries this plugin may add to the host UI.
        self.contributions = contributions

    # ------------------------------------------------------------------ caps
    def has(self, permission: Permission | str) -> bool:
        return any(permission == item.value or permission == item for item in self.permissions)

    def require(self, permission: Permission | str) -> None:
        """Raise when the manifest did not declare ``permission``."""
        if not self.has(permission):
            raise PluginError(
                f"plugin {self.slug!r} did not declare the {str(permission)!r} permission"
            )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<PluginContext {self.slug} permissions={sorted(p.value for p in self.permissions)}>"


#: Cap on palette entries one plugin may add; keeps the palette usable.
MAX_PALETTE_ACTIONS = 20


@dataclass(frozen=True)
class PaletteContribution:
    """One command-palette entry a plugin contributes."""

    title: str
    subtitle: str = ""
    action_id: str = ""
    icon: str = ""
    run: Callable[[], None] | None = None


class ContributionsFacade:
    """What a plugin may add to the host UI.

    Kept narrow on purpose: palette entries only, validated, capped and renamed
    with the plugin slug so two plugins cannot collide on an action id.
    """

    def __init__(self, slug: str, limit: int = MAX_PALETTE_ACTIONS) -> None:
        self._slug = str(slug)
        self._limit = max(1, int(limit))
        self._actions: list[PaletteContribution] = []

    @property
    def slug(self) -> str:
        return self._slug

    def _normalise(self, contribution: PaletteContribution) -> PaletteContribution:
        if not isinstance(contribution, PaletteContribution):
            raise PluginError("contribution must be a PaletteContribution")
        title = " ".join(str(contribution.title or "").split())
        if not title:
            raise PluginError("palette contribution needs a title")
        if len(title) > 80:
            raise PluginError("palette title is longer than 80 characters")
        subtitle = " ".join(str(contribution.subtitle or "").split())[:160]
        if contribution.run is not None and not callable(contribution.run):
            raise PluginError("palette action 'run' must be callable")
        action_id = str(contribution.action_id or title).strip()
        action_id = "".join(ch if ch.isalnum() else "-" for ch in action_id.casefold())
        action_id = "-".join(part for part in action_id.split("-") if part)[:48] or "action"
        return PaletteContribution(
            title=title,
            subtitle=subtitle,
            action_id=f"{self._slug}:{action_id}",
            icon=str(contribution.icon or "")[:32],
            run=contribution.run,
        )

    def add_palette_action(self, contribution: PaletteContribution) -> bool:
        """Register one entry; False when the cap or a duplicate rejects it."""
        normalised = self._normalise(contribution)
        if any(item.action_id == normalised.action_id for item in self._actions):
            return False
        if len(self._actions) >= self._limit:
            return False
        self._actions.append(normalised)
        return True

    def palette_actions(self) -> tuple[PaletteContribution, ...]:
        return tuple(self._actions)

    def clear(self) -> None:
        self._actions.clear()

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<ContributionsFacade {self._slug} actions={len(self._actions)}>"


class PluginBase:
    """Entry point every plugin implements.

    The host owns the lifecycle and wraps every call in its own error boundary:
    an exception here disables the plugin, never the application.
    """

    #: Filled by the host before ``on_load`` runs.
    manifest: Any = None
    slug: str = ""

    def on_load(self, ctx: PluginContext) -> None:
        """Register hooks. Raising here means the plugin is not loaded."""

    def on_enable(self) -> None:
        """Switch the plugin on. Must be safe to call after ``on_disable``."""

    def on_disable(self) -> None:
        """Undo everything ``on_enable`` did: timers, effects, subscriptions."""

    def on_unload(self) -> None:
        """Release resources; the instance will not be used again."""

    def shutdown(self) -> None:
        """Last call before the application exits."""

    # ------------------------------------------------------------------ info
    def settings_schema(self) -> Mapping[str, Any]:
        """Optional declarative settings the panel can render as toggles."""
        return {}

    def describe(self) -> str:
        return str(getattr(getattr(self, "manifest", None), "description", "") or "")
