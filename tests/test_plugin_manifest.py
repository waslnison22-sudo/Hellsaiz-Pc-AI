"""Plugin manifests must fail closed: strict schema, safe paths, pinned API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hellsaiz_pc_ai.plugins.api import PLUGIN_API_VERSION, ManifestError, Permission
from hellsaiz_pc_ai.plugins.manifest import (
    MAX_MANIFEST_BYTES,
    load_manifest,
    parse_manifest,
    safe_child,
    version_tuple,
)

ANY_DIR = Path(".")

BASE: dict[str, object] = {
    "slug": "demo",
    "name": "Демо",
    "version": "1.0.0",
    "api_version": PLUGIN_API_VERSION,
    "entry": "plugin",
}


def manifest(**overrides: object) -> dict[str, object]:
    payload = dict(BASE)
    payload.update(overrides)
    return payload


def test_valid_manifest_is_parsed():
    parsed = parse_manifest(manifest(permissions=["ui_effects"]), directory=ANY_DIR)

    assert parsed.slug == "demo"
    assert parsed.name == "Демо"
    assert parsed.permissions == (Permission.UI_EFFECTS,)
    assert parsed.api_version == PLUGIN_API_VERSION


def test_api_version_mismatch_is_rejected_with_a_code():
    with pytest.raises(ManifestError) as error:
        parse_manifest(manifest(api_version=PLUGIN_API_VERSION + 1), directory=ANY_DIR)

    assert error.value.code == "api_version"


def test_unknown_fields_are_rejected():
    with pytest.raises(ManifestError):
        parse_manifest(manifest(extra="nope"), directory=ANY_DIR)


def test_missing_required_field_is_rejected():
    payload = manifest()
    payload.pop("entry")

    with pytest.raises(ManifestError):
        parse_manifest(payload, directory=ANY_DIR)


@pytest.mark.parametrize("slug", ["Demo", "../evil", "de mo", "-demo", ""])
def test_unsafe_slugs_are_rejected(slug: str):
    with pytest.raises(ManifestError):
        parse_manifest(manifest(slug=slug), directory=ANY_DIR)


@pytest.mark.parametrize("entry", ["../evil", "/abs/evil", "a..b", "", "entry module"])
def test_entry_must_be_a_relative_module(entry: str):
    with pytest.raises(ManifestError):
        parse_manifest(manifest(entry=entry), directory=ANY_DIR)


def test_unknown_permission_is_rejected():
    with pytest.raises(ManifestError) as error:
        parse_manifest(manifest(permissions=["teleport"]), directory=ANY_DIR)

    assert error.value.code == "permissions"


def test_duplicate_permissions_are_collapsed():
    parsed = parse_manifest(
        manifest(permissions=["ui_effects", "ui_effects", "data_write"]),
        directory=ANY_DIR,
    )

    assert parsed.permission_values == ("ui_effects", "data_write")


def test_non_semver_version_is_rejected():
    with pytest.raises(ManifestError) as error:
        parse_manifest(manifest(version="1.0"), directory=ANY_DIR)

    assert error.value.code == "version"


def test_load_manifest_reads_plugin_json(tmp_path: Path):
    plugin_dir = tmp_path / "demo"
    plugin_dir.mkdir()
    (plugin_dir / "plugin.json").write_text(json.dumps(manifest()), encoding="utf-8")

    parsed = load_manifest(plugin_dir, expected_slug="demo")

    assert parsed.directory == plugin_dir
    assert parsed.slug == "demo"


def test_load_manifest_rejects_directory_slug_mismatch(tmp_path: Path):
    plugin_dir = tmp_path / "demo"
    plugin_dir.mkdir()
    (plugin_dir / "plugin.json").write_text(json.dumps(manifest(slug="other")), encoding="utf-8")

    with pytest.raises(ManifestError):
        load_manifest(plugin_dir, expected_slug="demo")


def test_oversized_manifest_is_rejected(tmp_path: Path):
    plugin_dir = tmp_path / "demo"
    plugin_dir.mkdir()
    payload = json.dumps(manifest())
    (plugin_dir / "plugin.json").write_text(
        payload + " " * (MAX_MANIFEST_BYTES + 16), encoding="utf-8"
    )

    with pytest.raises(ManifestError):
        load_manifest(plugin_dir)


def test_missing_manifest_is_rejected(tmp_path: Path):
    with pytest.raises(ManifestError) as error:
        load_manifest(tmp_path)

    assert error.value.code == "missing"


def test_safe_child_refuses_to_escape(tmp_path: Path):
    assert safe_child(tmp_path, "data/settings.json").is_relative_to(tmp_path.resolve())

    with pytest.raises(ManifestError):
        safe_child(tmp_path, "../outside.json")


def test_version_tuple_ordering():
    assert version_tuple("1.0.3") == (1, 0, 3)
    assert version_tuple("0.9.10") < version_tuple("1.0.0")
    assert version_tuple("garbage") == (0, 0, 0)
