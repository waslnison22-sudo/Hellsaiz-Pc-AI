"""Plugin lifecycle: failure isolation, auto-disable, permissions, persistence."""

from __future__ import annotations

import json
from pathlib import Path

from hellsaiz_pc_ai.plugins.api import PLUGIN_API_VERSION, Permission
from hellsaiz_pc_ai.plugins.loader import (
    MAX_CONSECUTIVE_ERRORS,
    STATUS_DISABLED,
    STATUS_ENABLED,
    STATUS_ERROR,
    STATUS_INCOMPATIBLE,
    PluginHost,
)

DEMO_SOURCE = '''
from __future__ import annotations

from hellsaiz_pc_ai.plugins.api import PluginBase


class Demo(PluginBase):
    def __init__(self):
        self.calls = []
        self.context = None

    def on_load(self, ctx):
        self.calls.append("load")
        self.context = ctx

    def on_enable(self):
        self.calls.append("enable")

    def on_disable(self):
        self.calls.append("disable")

    def on_unload(self):
        self.calls.append("unload")

    def shutdown(self):
        self.calls.append("shutdown")


PLUGIN = Demo
'''

BROKEN_ON_LOAD = '''
from hellsaiz_pc_ai.plugins.api import PluginBase


class Broken(PluginBase):
    def on_load(self, ctx):
        raise RuntimeError("boom in load")
'''

BROKEN_ON_ENABLE = '''
from hellsaiz_pc_ai.plugins.api import PluginBase


class Broken(PluginBase):
    def on_enable(self):
        raise RuntimeError("boom in enable")
'''

BROKEN_ON_DISABLE = '''
from hellsaiz_pc_ai.plugins.api import PluginBase


class Broken(PluginBase):
    def on_disable(self):
        raise RuntimeError("boom in disable")
'''


def write_plugin(
    root: Path,
    slug: str = "demo",
    *,
    source: str = DEMO_SOURCE,
    permissions: list[str] | None = None,
    api_version: int = PLUGIN_API_VERSION,
    entry: str = "plugin",
    directory_name: str | None = None,
) -> Path:
    directory = root / (directory_name or slug)
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {
        "slug": slug,
        "name": "Демо плагин",
        "version": "1.2.3",
        "api_version": api_version,
        "entry": entry,
        "permissions": permissions if permissions is not None else ["ui_effects", "data_write"],
        "description": "тестовый плагин",
    }
    (directory / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    (directory / f"{entry}.py").write_text(source, encoding="utf-8")
    return directory


def make_host(tmp_path: Path, *, app_version: str = "1.0.3") -> PluginHost:
    return PluginHost(
        user_dir=tmp_path / "plugins",
        state_path=tmp_path / "plugins.json",
        app_version=app_version,
    )


def test_load_calls_hooks_in_order(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    host = make_host(tmp_path)
    host.discover()

    records = host.load_all()

    record = records[0]
    assert record.status == STATUS_ENABLED
    assert record.active is True
    assert record.instance.calls == ["load", "enable"]


def test_disable_calls_on_disable_and_unload(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    host = make_host(tmp_path)
    host.discover()
    host.load_all()
    instance = host.record("demo").instance

    assert host.disable("demo") is True

    assert instance.calls == ["load", "enable", "disable", "unload"]
    assert host.record("demo").active is False
    assert host.record("demo").status == STATUS_DISABLED


def test_re_enable_loads_again(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    host = make_host(tmp_path)
    host.discover()
    host.load_all()
    host.disable("demo")

    assert host.enable("demo") is True
    second = host.record("demo").instance

    assert second.calls == ["load", "enable"]


def test_exception_in_on_load_is_isolated(tmp_path: Path):
    write_plugin(tmp_path / "plugins", source=BROKEN_ON_LOAD)
    host = make_host(tmp_path)
    host.discover()

    records = host.load_all()

    record = records[0]
    assert record.status == STATUS_ERROR
    assert record.active is False
    assert "on_load" in record.detail
    assert record.instance is None


def test_exception_in_on_enable_auto_disables_after_threshold(tmp_path: Path):
    write_plugin(tmp_path / "plugins", source=BROKEN_ON_ENABLE)
    host = make_host(tmp_path)
    host.discover()

    for _ in range(MAX_CONSECUTIVE_ERRORS):
        assert host.enable("demo") is False

    record = host.record("demo")
    assert record.active is False
    assert record.enabled is False
    assert record.status == STATUS_ERROR
    assert record.instance is None
    assert "ошибок" in record.detail


def test_exception_in_on_disable_still_disables(tmp_path: Path):
    write_plugin(tmp_path / "plugins", source=BROKEN_ON_DISABLE)
    host = make_host(tmp_path)
    host.discover()
    host.load_all()

    assert host.disable("demo") is True
    assert host.record("demo").active is False
    assert host.record("demo").status == STATUS_DISABLED


def test_incompatible_api_version_is_not_imported(tmp_path: Path):
    # The entry module would explode if it were imported: the manifest gate runs first.
    write_plugin(tmp_path / "plugins", source="raise RuntimeError('must not import')", api_version=2)
    host = make_host(tmp_path)
    host.discover()

    records = host.load_all()

    record = records[0]
    assert record.status == STATUS_INCOMPATIBLE
    assert record.enabled is False
    assert "api_version" in record.detail


def test_min_app_version_blocks_older_applications(tmp_path: Path):
    directory = write_plugin(tmp_path / "plugins")
    payload = json.loads((directory / "plugin.json").read_text(encoding="utf-8"))
    payload["min_app_version"] = "9.9.9"
    (directory / "plugin.json").write_text(json.dumps(payload), encoding="utf-8")
    host = make_host(tmp_path, app_version="1.0.3")
    host.discover()

    assert host.records()[0].status == STATUS_INCOMPATIBLE


def test_state_is_persisted_and_restored(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    first = make_host(tmp_path)
    first.discover()
    first.load_all()
    first.disable("demo")

    second = make_host(tmp_path)
    second.discover()

    record = second.record("demo")
    assert record.enabled is False
    second.load_all()
    assert second.record("demo").status == STATUS_DISABLED


def test_data_write_permission_controls_storage(tmp_path: Path):
    write_plugin(tmp_path / "plugins", permissions=["ui_effects"])
    host = make_host(tmp_path)
    host.discover()
    host.load_all()

    context = host.record("demo").instance.context
    assert context.has(Permission.UI_EFFECTS) is True
    assert context.has(Permission.DATA_WRITE) is False
    try:
        context.storage.ensure()
    except Exception as error:  # noqa: BLE001 - the exact type is the contract
        assert "data_write" in str(error)
    else:  # pragma: no cover - the directory must stay read-only
        raise AssertionError("storage without data_write must not be writable")


def test_storage_is_writable_with_permission(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    host = make_host(tmp_path)
    host.discover()
    host.load_all()

    context = host.record("demo").instance.context
    target = context.storage.write_text("settings.json", '{"profile": "subtle"}')

    assert target.is_file()
    assert context.storage.read_text("settings.json").startswith("{")
    assert target.parent.name == "data"


def test_ui_effects_permission_controls_pages_facade(tmp_path: Path):
    write_plugin(tmp_path / "plugins", permissions=["data_write"])
    host = make_host(tmp_path)
    host.services = {"pages": object()}
    host.discover()
    host.load_all()

    assert host.record("demo").instance.context.pages is None


def test_builtin_slug_may_use_an_underscored_package(tmp_path: Path):
    builtin = tmp_path / "builtin"
    write_plugin(builtin, slug="hud-fx", directory_name="hud_fx")
    host = PluginHost(builtin_dir=builtin, app_version="1.0.3")

    records = host.discover()

    assert records[0].slug == "hud-fx"
    assert records[0].status != STATUS_INCOMPATIBLE


def test_builtin_directory_must_match_the_slug(tmp_path: Path):
    builtin = tmp_path / "builtin"
    write_plugin(builtin, slug="hud-fx", directory_name="something_else")
    host = PluginHost(builtin_dir=builtin, app_version="1.0.3")

    records = host.discover()

    assert records[0].status == STATUS_INCOMPATIBLE


def test_shutdown_calls_every_shutdown_hook(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    host = make_host(tmp_path)
    host.discover()
    host.load_all()
    instance = host.record("demo").instance

    host.shutdown()

    assert "shutdown" in instance.calls


def test_rows_are_plain_data_for_the_panel(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    host = make_host(tmp_path)
    host.discover()
    host.load_all()

    row = host.rows()[0]

    assert row["slug"] == "demo"
    assert row["status"] == STATUS_ENABLED
    assert row["preferred"] is True
    assert row["enabled"] is True
    assert row["permissions"] == ["ui_effects", "data_write"]
    assert isinstance(row["version"], str)


def test_unload_all_stops_plugins(tmp_path: Path):
    write_plugin(tmp_path / "plugins")
    host = make_host(tmp_path)
    host.discover()
    host.load_all()
    instance = host.record("demo").instance

    host.unload_all()

    assert host.record("demo").active is False
    assert "unload" in instance.calls
