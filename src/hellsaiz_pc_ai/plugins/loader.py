"""Plugin loader: discovery, lifecycle, error isolation and persistence.

The loader is intentionally Qt-free. A plugin may import Qt inside its own
hooks, but the layer that decides whether it runs must not need a QApplication.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import logging
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hellsaiz_pc_ai.plugins.api import (
    ManifestError,
    Permission,
    PluginBase,
    PluginContext,
    PluginError,
    PluginStorage,
)
from hellsaiz_pc_ai.plugins.manifest import (
    MANIFEST_NAME,
    PluginManifest,
    load_manifest,
    version_tuple,
)

STATE_SCHEMA_VERSION = 1
STATE_FILE_NAME = "plugins.json"
#: Consecutive failures inside one hook before the plugin is switched off.
MAX_CONSECUTIVE_ERRORS = 3

STATUS_DISCOVERED = "discovered"
STATUS_ENABLED = "enabled"
STATUS_DISABLED = "disabled"
STATUS_ERROR = "error"
STATUS_INCOMPATIBLE = "incompatible"

LIFECYCLE_HOOKS = ("on_load", "on_enable", "on_disable", "on_unload", "shutdown")


@dataclass
class PluginRecord:
    """Everything the host knows about one plugin directory."""

    manifest: PluginManifest
    source: str
    directory: Path
    status: str = STATUS_DISCOVERED
    detail: str = ""
    module: Any = None
    instance: PluginBase | None = None
    enabled: bool = True
    active: bool = False
    errors: dict[str, int] = field(default_factory=dict)
    loaded_at: float = 0.0

    @property
    def slug(self) -> str:
        return self.manifest.slug

    @property
    def name(self) -> str:
        return self.manifest.name

    @property
    def version(self) -> str:
        return self.manifest.version

    def failure_count(self, hook: str) -> int:
        return int(self.errors.get(hook, 0))

    def as_row(self) -> dict[str, Any]:
        """Shape consumed by the settings panel (plain data, no widgets)."""
        return {
            "slug": self.slug,
            "name": self.name,
            "version": self.version,
            "source": self.source,
            "status": self.status,
            "detail": self.detail,
            "enabled": self.active,
            "preferred": self.enabled,
            "permissions": list(self.manifest.permission_values),
            "description": self.manifest.description,
        }


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    temporary.replace(path)


class PluginHost:
    """Owns discovery, loading and the full plugin lifecycle."""

    def __init__(
        self,
        *,
        builtin_dir: Path | None = None,
        user_dir: Path | None = None,
        state_path: Path | None = None,
        services: dict[str, Any] | None = None,
        app_version: str = "",
        logger: logging.Logger | None = None,
    ) -> None:
        self.builtin_dir = Path(builtin_dir) if builtin_dir is not None else None
        self.user_dir = Path(user_dir) if user_dir is not None else None
        self.state_path = Path(state_path) if state_path is not None else None
        self.services: dict[str, Any] = dict(services or {})
        self.app_version = str(app_version or "")
        self.logger = logger or logging.getLogger("hellsaiz.plugins")
        self._records: dict[str, PluginRecord] = {}
        self._state: dict[str, dict[str, Any]] = {}
        self._last_error: str = ""

    # ------------------------------------------------------------------ state
    def _user_state(self) -> dict[str, Any]:
        if self.state_path is None:
            return {}
        try:
            payload = json.loads(self.state_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}
        if not isinstance(payload, dict) or payload.get("schema_version") != STATE_SCHEMA_VERSION:
            return {}
        plugins = payload.get("plugins")
        return plugins if isinstance(plugins, dict) else {}

    def load_state(self) -> None:
        self._state = self._user_state()

    def save_state(self) -> None:
        if self.state_path is None:
            return
        payload = {
            "schema_version": STATE_SCHEMA_VERSION,
            "plugins": {
                slug: {
                    "enabled": bool(record.enabled),
                    "status": record.status,
                    "disabled_reason": record.detail if not record.enabled else "",
                }
                for slug, record in self._records.items()
            },
        }
        try:
            _atomic_write_json(self.state_path, payload)
        except OSError:
            self.logger.exception("could not persist plugin state to %s", self.state_path)

    # ------------------------------------------------------------------ discovery
    def discover(self) -> list[PluginRecord]:
        """Scan builtin and user plugin directories; never raises."""
        self.load_state()
        self._records.clear()
        if self.builtin_dir is not None and self.builtin_dir.is_dir():
            self._discover_root(self.builtin_dir, source="builtin")
        if self.user_dir is not None:
            try:
                self.user_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                self.logger.warning("cannot create plugin directory %s", self.user_dir)
            if self.user_dir.is_dir():
                self._discover_root(self.user_dir, source="user")
        self.logger.info(
            "plugin scan: %d found (%d builtin, %d user)",
            len(self._records),
            sum(1 for item in self._records.values() if item.source == "builtin"),
            sum(1 for item in self._records.values() if item.source == "user"),
        )
        return list(self._records.values())

    def _discover_root(self, root: Path, *, source: str) -> None:
        try:
            entries = sorted(root.iterdir(), key=lambda item: item.name.casefold())
        except OSError:
            self.logger.warning("cannot list plugin directory %s", root)
            return
        for directory in entries:
            if not directory.is_dir() or directory.name.startswith((".", "_")):
                continue
            if not (directory / MANIFEST_NAME).is_file():
                continue
            try:
                # User plugins must be named after their slug. Builtin plugins are
                # Python packages, so ``hud-fx`` legitimately lives in ``hud_fx/``.
                expected = None
                if source == "user":
                    expected = directory.name
                manifest = load_manifest(directory, expected_slug=expected)
                if source == "builtin" and manifest.slug.replace("-", "_") != directory.name:
                    raise ManifestError(
                        f"builtin slug {manifest.slug!r} does not match package "
                        f"{directory.name!r}",
                        code="slug",
                    )
            except ManifestError as error:
                slug = directory.name
                self._records[slug] = PluginRecord(
                    manifest=PluginManifest(
                        slug=slug,
                        name=slug,
                        version="0.0.0",
                        api_version=1,
                        entry="",
                        permissions=(),
                        min_app_version="",
                        description="",
                        directory=directory,
                    ),
                    source=source,
                    directory=directory,
                    status=STATUS_INCOMPATIBLE,
                    detail=f"{MANIFEST_NAME}: {error}",
                    enabled=False,
                )
                self.logger.warning("plugin %s rejected: %s", slug, error)
                continue
            record = PluginRecord(manifest=manifest, source=source, directory=directory)
            stored = self._state.get(manifest.slug)
            if isinstance(stored, dict):
                record.enabled = bool(stored.get("enabled", True))
            if manifest.min_app_version and self.app_version:
                if version_tuple(self.app_version) < version_tuple(manifest.min_app_version):
                    record.status = STATUS_INCOMPATIBLE
                    record.enabled = False
                    record.detail = (
                        f"требуется приложение {manifest.min_app_version}, "
                        f"установлено {self.app_version}"
                    )
            self._records[manifest.slug] = record

    # ------------------------------------------------------------------ access
    def records(self) -> list[PluginRecord]:
        return sorted(self._records.values(), key=lambda item: item.name.casefold())

    def record(self, slug: str) -> PluginRecord | None:
        return self._records.get(str(slug))

    def rows(self) -> list[dict[str, Any]]:
        return [record.as_row() for record in self.records()]

    def last_error(self) -> str:
        return self._last_error

    # ------------------------------------------------------------------ lifecycle
    def load_all(self) -> list[PluginRecord]:
        """Load every enabled plugin. A broken plugin never stops the app."""
        for record in self.records():
            if record.status == STATUS_INCOMPATIBLE or not record.enabled:
                if record.status != STATUS_INCOMPATIBLE:
                    record.status = STATUS_DISABLED
                    record.detail = record.detail or "отключён в настройках"
                continue
            self.enable(record.slug)
        self.save_state()
        return self.records()

    def enable(self, slug: str) -> bool:
        record = self._records.get(str(slug))
        if record is None:
            return False
        if record.status == STATUS_INCOMPATIBLE:
            return False
        if record.active:
            return True
        if record.instance is None and not self._load(record):
            self.save_state()
            return False
        instance = record.instance
        if instance is None:
            return False
        self._guard(record, "on_enable", instance.on_enable)
        if record.failure_count("on_enable"):
            # A failing on_enable keeps the plugin off; three in a row tear it
            # down and record the reason for the settings panel.
            record.status = STATUS_ERROR
            record.detail = record.detail or "on_enable failed"
            record.enabled = False
            record.active = False
            self.save_state()
            return False
        record.active = True
        record.status = STATUS_ENABLED
        record.detail = ""
        record.enabled = True
        self.logger.info("[plugin:%s] enabled (%s %s)", record.slug, record.name, record.version)
        self.save_state()
        return True

    def disable(self, slug: str, reason: str = "") -> bool:
        record = self._records.get(str(slug))
        if record is None:
            return False
        self._teardown(record, reason=reason or "отключён пользователем", forced=False)
        record.enabled = False
        record.detail = reason
        record.status = STATUS_DISABLED
        self.logger.info("[plugin:%s] disabled (%s)", record.slug, record.detail or "user")
        self.save_state()
        return True

    def set_enabled(self, slug: str, enabled: bool) -> bool:
        return self.enable(slug) if enabled else self.disable(slug)

    def unload_all(self) -> None:
        for record in self.records():
            self._teardown(record, reason="приложение закрывается", forced=False, call_shutdown=False)

    def shutdown(self) -> None:
        for record in self.records():
            if record.instance is not None:
                self._guard(record, "shutdown", record.instance.shutdown)
            self._teardown(record, reason="", forced=False, call_shutdown=False)
        self.save_state()

    def _teardown(self, record: PluginRecord, *, reason: str, forced: bool, call_shutdown: bool = False) -> None:
        instance = record.instance
        if instance is not None:
            if record.active:
                self._guard(record, "on_disable", instance.on_disable)
            self._guard(record, "on_unload", instance.on_unload)
            if call_shutdown:
                self._guard(record, "shutdown", instance.shutdown)
        record.active = False
        record.instance = None
        record.module = None
        record.loaded_at = 0.0
        record.detail = reason if not forced else record.detail

    def _force_disable(self, record: PluginRecord, reason: str) -> None:
        self.logger.error("[plugin:%s] disabled after repeated failures: %s", record.slug, reason)
        self._teardown(record, reason=reason, forced=True)
        record.enabled = False
        record.active = False
        record.status = STATUS_ERROR
        record.detail = reason
        self._last_error = f"{record.slug}: {reason}"
        self.save_state()

    # ------------------------------------------------------------------ loading
    def _load(self, record: PluginRecord) -> bool:
        try:
            module = self._import_entry(record)
        except Exception as error:  # noqa: BLE001 - a broken plugin must not crash the app
            record.status = STATUS_ERROR
            record.detail = f"не удалось импортировать плагин: {error}"
            record.enabled = False
            self.logger.exception("[plugin:%s] import failed", record.slug)
            return False
        try:
            instance = self._instantiate(module)
        except PluginError as error:
            record.status = STATUS_ERROR
            record.detail = str(error)
            record.enabled = False
            self.logger.error("[plugin:%s] entry point: %s", record.slug, error)
            return False
        instance.slug = record.slug
        instance.manifest = record.manifest
        context = self._build_context(record)
        try:
            instance.on_load(context)
        except Exception as error:  # noqa: BLE001 - boundary
            record.status = STATUS_ERROR
            record.detail = f"on_load: {type(error).__name__}: {error}"
            record.enabled = False
            self.logger.exception("[plugin:%s] on_load failed", record.slug)
            return False
        record.module = module
        record.instance = instance
        record.status = STATUS_DISABLED
        record.loaded_at = time.monotonic()
        self.logger.info("[plugin:%s] loaded from %s", record.slug, record.directory)
        return True

    def _import_entry(self, record: PluginRecord) -> Any:
        manifest = record.manifest
        if record.source == "builtin":
            # Slugs may contain '-'; Python package names may not.
            package = manifest.slug.replace("-", "_")
            name = f"hellsaiz_pc_ai.plugins.{package}.{manifest.entry}"
            if name in sys.modules:
                return importlib.reload(sys.modules[name])
            return importlib.import_module(name)
        relative = manifest.entry.replace(".", "/") + ".py"
        path = (record.directory / relative).resolve()
        root = record.directory.resolve()
        if root not in path.parents:
            raise PluginError(f"entry {manifest.entry!r} escapes the plugin directory")
        if not path.is_file():
            raise PluginError(f"entry module not found: {relative}")
        module_name = f"hellsaiz_plugin_{manifest.slug.replace('-', '_')}_{manifest.entry.replace('.', '_')}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise PluginError(f"cannot build an import spec for {relative}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        # Let the plugin import its own sibling modules by plain name.
        sys.path.insert(0, str(record.directory))
        try:
            spec.loader.exec_module(module)
        finally:
            try:
                sys.path.remove(str(record.directory))
            except ValueError:
                pass
        return module

    @staticmethod
    def _instantiate(module: Any) -> PluginBase:
        candidate = getattr(module, "PLUGIN", None)
        if isinstance(candidate, PluginBase):
            return candidate
        if isinstance(candidate, type) and issubclass(candidate, PluginBase):
            return candidate()
        candidate = getattr(module, "Plugin", None)
        if isinstance(candidate, type) and issubclass(candidate, PluginBase):
            return candidate()
        found: list[type[PluginBase]] = []
        for value in vars(module).values():
            if (
                isinstance(value, type)
                and issubclass(value, PluginBase)
                and value is not PluginBase
                and getattr(value, "__module__", "") == module.__name__
            ):
                found.append(value)
        if len(found) == 1:
            return found[0]()
        if not found:
            raise PluginError("no PluginBase subclass found in the entry module")
        names = ", ".join(sorted(item.__name__ for item in found))
        raise PluginError(f"ambiguous entry point, several plugins found: {names}")

    def _build_context(self, record: PluginRecord) -> PluginContext:
        manifest = record.manifest
        permissions = frozenset(manifest.permissions)
        writable = Permission.DATA_WRITE in permissions
        storage = PluginStorage(root=manifest.directory / "data", writable=writable)
        if writable:
            try:
                storage.ensure()
            except OSError:
                self.logger.warning("[plugin:%s] storage is not writable", record.slug)
        logger = logging.getLogger(f"plugin.{record.slug}")
        services = self.services
        contributions = None
        factory = services.get("contributions")
        if callable(factory):
            try:
                contributions = factory(record.slug)
            except Exception:  # noqa: BLE001 - a broken facade must not block loading
                self.logger.exception("cannot build contributions facade for %s", record.slug)
        return PluginContext(
            slug=record.slug,
            plugin_dir=manifest.directory,
            storage=storage,
            logger=logger,
            permissions=permissions,
            app_version=self.app_version,
            theme=services.get("theme"),
            scheduler=services.get("scheduler"),
            pages=services.get("pages") if Permission.UI_EFFECTS in permissions else None,
            events=services.get("events"),
            settings=(self._state.get(record.slug) or {}),
            shared=self.services,
            contributions=contributions,
        )

    # ------------------------------------------------------------------ errors
    def _guard(self, record: PluginRecord, hook: str, callback: Any, *args: Any) -> Any:
        """Run one plugin hook behind the host's error boundary."""
        try:
            result = callback(*args)
        except Exception as error:  # noqa: BLE001 - boundary by design
            self._record_failure(record, hook, error)
            return None
        record.errors[hook] = 0
        return result

    def _record_failure(self, record: PluginRecord, hook: str, error: BaseException) -> None:
        count = record.failure_count(hook) + 1
        record.errors[hook] = count
        message = f"{hook}: {type(error).__name__}: {error}"
        record.detail = message
        self._last_error = f"{record.slug}: {message}"
        self.logger.exception("[plugin:%s] %s failed (%d/%d)", record.slug, hook, count, MAX_CONSECUTIVE_ERRORS)
        if count >= MAX_CONSECUTIVE_ERRORS:
            self._force_disable(record, f"отключён после {count} ошибок в {hook}: {error}")


__all__ = [
    "MAX_CONSECUTIVE_ERRORS",
    "PluginHost",
    "PluginRecord",
    "STATUS_DISABLED",
    "STATUS_DISCOVERED",
    "STATUS_ENABLED",
    "STATUS_ERROR",
    "STATUS_INCOMPATIBLE",
]
