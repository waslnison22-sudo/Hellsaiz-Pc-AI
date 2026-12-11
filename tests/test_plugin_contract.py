"""The plugin contract is frozen: api_version 1, Qt-free core, no code execution."""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

import pytest

from hellsaiz_pc_ai.plugins.api import (
    PLUGIN_API_VERSION,
    Permission,
    PluginBase,
    PluginContext,
    PluginError,
    PluginStorage,
)
from hellsaiz_pc_ai.plugins.manifest import load_manifest

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGINS_DIR = REPO_ROOT / "src" / "hellsaiz_pc_ai" / "plugins"


def run_python(code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_api_version_is_pinned():
    assert PLUGIN_API_VERSION == 1


def test_builtin_hud_fx_manifest_is_valid():
    manifest = load_manifest(PLUGINS_DIR / "hud_fx")

    assert manifest.slug == "hud-fx"
    assert manifest.api_version == PLUGIN_API_VERSION
    assert manifest.entry == "plugin"
    assert manifest.allows(Permission.UI_EFFECTS)
    assert manifest.allows(Permission.DATA_WRITE)


def test_builtin_local_conversation_manifest_is_valid():
    manifest = load_manifest(PLUGINS_DIR / "local_conversation")

    assert manifest.slug == "local-conversation"
    assert manifest.api_version == PLUGIN_API_VERSION
    assert manifest.entry == "plugin"
    assert manifest.allows(Permission.DATA_WRITE)


def test_plugin_core_imports_without_qt():
    code = (
        "import sys\n"
        "sys.modules['PySide6'] = None\n"
        "import hellsaiz_pc_ai.plugins.api\n"
        "import hellsaiz_pc_ai.plugins.manifest\n"
        "import hellsaiz_pc_ai.plugins.loader\n"
        "import hellsaiz_pc_ai.app.fx_bridge\n"
        "import hellsaiz_pc_ai.plugins.hud_fx.scheduler\n"
        "import hellsaiz_pc_ai.plugins.hud_fx.plugin\n"
        "print('HEADLESS-OK')\n"
    )

    result = run_python(code)

    assert result.returncode == 0, result.stderr
    assert "HEADLESS-OK" in result.stdout


def test_hud_fx_imports_qt_lazily():
    code = (
        "import sys\n"
        "sys.modules['PySide6'] = None\n"
        "import hellsaiz_pc_ai.plugins.hud_fx.plugin as plugin\n"
        "assert plugin.PLUGIN is not None\n"
        "assert 'hellsaiz_pc_ai.plugins.hud_fx.driver' not in sys.modules\n"
        "assert 'hellsaiz_pc_ai.plugins.hud_fx.service' not in sys.modules\n"
        "print('LAZY-OK')\n"
    )

    result = run_python(code)

    assert result.returncode == 0, result.stderr
    assert "LAZY-OK" in result.stdout


def test_plugin_layer_never_executes_external_code():
    forbidden = ("eval(", "exec(", "shell=True", "subprocess", "os.system(")
    for path in PLUGINS_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, f"{path.name} must not contain {needle!r}"


def test_default_hooks_are_no_ops():
    plugin = PluginBase()

    plugin.on_load(None)  # type: ignore[arg-type]
    plugin.on_enable()
    plugin.on_disable()
    plugin.on_unload()
    plugin.shutdown()

    assert plugin.settings_schema() == {}
    assert isinstance(plugin.describe(), str)


def test_context_require_enforces_declared_permissions(tmp_path: Path):
    context = PluginContext(
        slug="demo",
        plugin_dir=tmp_path,
        storage=PluginStorage(tmp_path),
        logger=logging.getLogger("plugin.demo"),
        permissions=frozenset({Permission.UI_EFFECTS}),
    )

    context.require(Permission.UI_EFFECTS)
    with pytest.raises(PluginError):
        context.require(Permission.NETWORK)
    assert context.has(Permission.DATA_WRITE) is False
