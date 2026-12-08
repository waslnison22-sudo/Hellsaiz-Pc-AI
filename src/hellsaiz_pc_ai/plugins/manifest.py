"""Plugin manifest: parsing, limits and validation.

A manifest is ``plugin.json`` at the root of a plugin directory. Validation is
intentionally strict and fails closed: a plugin with a bad manifest is listed
as incompatible instead of being imported.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from hellsaiz_pc_ai.plugins.api import (
    PLUGIN_API_VERSION,
    ManifestError,
    Permission,
)

MANIFEST_NAME = "plugin.json"
MAX_MANIFEST_BYTES = 64 * 1024
MAX_DESCRIPTION = 512
MAX_NAME = 80

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}[a-z0-9]$|^[a-z0-9]{1,64}$")
SEMVER_PATTERN = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}(?:-[0-9A-Za-z.-]{1,24})?$")
ENTRY_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")

REQUIRED_KEYS = ("slug", "name", "version", "api_version", "entry")
OPTIONAL_KEYS = ("permissions", "min_app_version", "description")
ALLOWED_KEYS = frozenset(REQUIRED_KEYS + OPTIONAL_KEYS)


@dataclass(frozen=True)
class PluginManifest:
    """Validated, immutable description of a plugin."""

    slug: str
    name: str
    version: str
    api_version: int
    entry: str
    permissions: tuple[Permission, ...]
    min_app_version: str
    description: str
    directory: Path

    @property
    def permission_values(self) -> tuple[str, ...]:
        return tuple(item.value for item in self.permissions)

    def allows(self, permission: Permission | str) -> bool:
        wanted = permission.value if isinstance(permission, Permission) else str(permission)
        return wanted in self.permission_values


def _reject_path_traversal(value: str, field: str) -> str:
    """Refuse anything that tries to address a path outside the plugin dir."""
    if "\x00" in value:
        raise ManifestError(f"{field} contains a NUL byte", code="unsafe")
    if ".." in value.replace("\\", "/").split("/"):
        raise ManifestError(f"{field} must not contain '..'", code="unsafe")
    if value.startswith(("/", "\\")) or (len(value) > 1 and value[1] == ":"):
        raise ManifestError(f"{field} must be a relative name", code="unsafe")
    return value


def safe_child(root: Path, name: str) -> Path:
    """Resolve ``name`` under ``root`` and refuse to leave it."""
    candidate = Path(name)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ManifestError(f"path {name!r} escapes {root}", code="unsafe")
    resolved_root = root.resolve()
    resolved = (resolved_root / candidate).resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise ManifestError(f"path {name!r} escapes {root}", code="unsafe")
    return resolved


def _require_text(payload: Mapping[str, Any], key: str, limit: int) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"manifest field {key!r} must be a non-empty string")
    text = value.strip()
    if len(text) > limit:
        raise ManifestError(f"manifest field {key!r} is longer than {limit} characters")
    return text


def _optional_text(payload: Mapping[str, Any], key: str, limit: int, default: str = "") -> str:
    value = payload.get(key, default)
    if value is None:
        return default
    if not isinstance(value, str):
        raise ManifestError(f"manifest field {key!r} must be a string")
    text = value.strip()
    if len(text) > limit:
        raise ManifestError(f"manifest field {key!r} is longer than {limit} characters")
    return text


def parse_permissions(raw: Any) -> tuple[Permission, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, (list, tuple)):
        raise ManifestError("manifest field 'permissions' must be a list")
    if len(raw) > 16:
        raise ManifestError("manifest field 'permissions' declares too many entries")
    seen: list[Permission] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise ManifestError("every permission must be a non-empty string")
        try:
            permission = Permission(item.strip())
        except ValueError as error:
            known = ", ".join(sorted(entry.value for entry in Permission))
            raise ManifestError(
                f"unknown permission {item!r}; allowed: {known}", code="permissions"
            ) from error
        if permission not in seen:
            seen.append(permission)
    return tuple(seen)


def parse_manifest(
    payload: Any, *, directory: Path, expected_slug: str | None = None
) -> PluginManifest:
    """Validate ``payload`` (already decoded JSON) into a manifest."""
    if not isinstance(payload, Mapping):
        raise ManifestError("plugin.json must contain a JSON object")

    unknown = sorted(set(payload) - ALLOWED_KEYS)
    if unknown:
        raise ManifestError(f"unknown manifest keys: {', '.join(unknown)}")
    missing = [key for key in REQUIRED_KEYS if key not in payload]
    if missing:
        raise ManifestError(f"missing manifest keys: {', '.join(missing)}")

    slug = _require_text(payload, "slug", 64)
    if not SLUG_PATTERN.match(slug):
        raise ManifestError("slug must match a-z0-9-, start with a letter or digit", code="slug")
    _reject_path_traversal(slug, "slug")
    if expected_slug is not None and slug != expected_slug:
        raise ManifestError(
            f"manifest slug {slug!r} does not match its directory {expected_slug!r}", code="slug"
        )

    name = _require_text(payload, "name", MAX_NAME)
    _reject_path_traversal(name, "name")

    version = _require_text(payload, "version", 32)
    if not SEMVER_PATTERN.match(version):
        raise ManifestError("version must look like MAJOR.MINOR.PATCH", code="version")

    api_version = payload.get("api_version")
    if isinstance(api_version, bool) or not isinstance(api_version, int):
        raise ManifestError("api_version must be an integer")
    if api_version != PLUGIN_API_VERSION:
        raise ManifestError(
            f"api_version {api_version} is not supported (this app speaks {PLUGIN_API_VERSION})",
            code="api_version",
        )

    entry = _require_text(payload, "entry", 128)
    _reject_path_traversal(entry, "entry")
    if not ENTRY_PATTERN.match(entry):
        raise ManifestError("entry must be a dotted python module name", code="entry")

    permissions = parse_permissions(payload.get("permissions"))

    min_app_version = _optional_text(payload, "min_app_version", 32)
    if min_app_version and not SEMVER_PATTERN.match(min_app_version):
        raise ManifestError("min_app_version must look like MAJOR.MINOR.PATCH", code="version")

    description = _optional_text(payload, "description", MAX_DESCRIPTION)

    return PluginManifest(
        slug=slug,
        name=name,
        version=version,
        api_version=api_version,
        entry=entry,
        permissions=permissions,
        min_app_version=min_app_version,
        description=description,
        directory=directory,
    )


def load_manifest(directory: Path, *, expected_slug: str | None = None) -> PluginManifest:
    """Read and validate ``<directory>/plugin.json``."""
    path = Path(directory) / MANIFEST_NAME
    if not path.is_file():
        raise ManifestError(f"missing {MANIFEST_NAME}", code="missing")
    try:
        size = path.stat().st_size
    except OSError as error:
        raise ManifestError(f"cannot stat {MANIFEST_NAME}: {error}", code="io") from error
    if size > MAX_MANIFEST_BYTES:
        raise ManifestError(f"{MANIFEST_NAME} is larger than {MAX_MANIFEST_BYTES} bytes")
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise ManifestError(f"cannot read {MANIFEST_NAME}: {error}", code="io") from error
    return parse_manifest(payload, directory=Path(directory), expected_slug=expected_slug)


def version_tuple(value: str) -> tuple[int, int, int]:
    """Best-effort numeric tuple for comparing simple app versions."""
    parts: list[int] = []
    for chunk in str(value or "").split("."):
        digits = re.match(r"\d+", chunk.strip())
        parts.append(int(digits.group(0)) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])  # type: ignore[return-value]
