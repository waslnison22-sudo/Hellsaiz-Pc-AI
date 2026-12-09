"""Plugins can add command-palette entries through a narrow, capped facade."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hellsaiz_pc_ai.app.plugin_runtime import _ContributionsRegistry
from hellsaiz_pc_ai.plugins.api import (
    MAX_PALETTE_ACTIONS,
    PaletteContribution,
    PluginError,
)
from hellsaiz_pc_ai.plugins.loader import PluginHost

DEMO_SOURCE = '''
from __future__ import annotations

from hellsaiz_pc_ai.plugins.api import PaletteContribution, PluginBase


class Demo(PluginBase):
    def on_load(self, ctx):
        ctx.contributions.add_palette_action(
            PaletteContribution(
                "Сделать что-то",
                "Демо-действие плагина",
                action_id="do-something",
                run=lambda: None,
            )
        )


PLUGIN = Demo
'''


def write_plugin(root: Path, slug: str, source: str) -> Path:
    directory = root / slug
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "plugin.json").write_text(
        json.dumps(
            {
                "slug": slug,
                "name": slug,
                "version": "1.0.0",
                "api_version": 1,
                "entry": "plugin",
                "permissions": ["ui_effects"],
            }
        ),
        encoding="utf-8",
    )
    (directory / "plugin.py").write_text(source, encoding="utf-8")
    return directory


# --------------------------------------------------------------------------- facade
def test_contribution_is_namespaced_and_listed():
    facade = _ContributionsRegistry().facade_for("demo")

    assert facade.add_palette_action(
        PaletteContribution("Открыть демо", "Подзаголовок", run=lambda: None)
    )
    [action] = facade.palette_actions()

    assert action.action_id.startswith("demo:")
    assert action.title == "Открыть демо"
    assert callable(action.run)


def test_custom_action_id_is_slugged_and_namespaced():
    facade = _ContributionsRegistry().facade_for("demo")
    facade.add_palette_action(
        PaletteContribution("Проверка", action_id="Check  Now!", run=lambda: None)
    )

    [action] = facade.palette_actions()

    assert action.action_id == "demo:check-now"


def test_empty_and_overlong_titles_are_refused():
    facade = _ContributionsRegistry().facade_for("demo")

    with pytest.raises(PluginError):
        facade.add_palette_action(PaletteContribution("   "))
    with pytest.raises(PluginError):
        facade.add_palette_action(PaletteContribution("x" * 81, run=lambda: None))


def test_non_callable_run_is_refused():
    facade = _ContributionsRegistry().facade_for("demo")

    with pytest.raises(PluginError):
        facade.add_palette_action(PaletteContribution("Плохое", run="not callable"))  # type: ignore[arg-type]


def test_duplicates_and_the_cap_are_enforced():
    facade = _ContributionsRegistry().facade_for("demo")
    contribution = PaletteContribution("Повтор", run=lambda: None)

    assert facade.add_palette_action(contribution) is True
    assert facade.add_palette_action(contribution) is False

    for index in range(MAX_PALETTE_ACTIONS + 5):
        facade.add_palette_action(PaletteContribution(f"Действие {index}", run=lambda: None))
    assert len(facade.palette_actions()) == MAX_PALETTE_ACTIONS


def test_registry_aggregates_by_slug_and_clears():
    registry = _ContributionsRegistry()
    registry.facade_for("zeta").add_palette_action(PaletteContribution("Z", run=lambda: None))
    registry.facade_for("alpha").add_palette_action(PaletteContribution("A", run=lambda: None))

    actions = registry.palette_actions()
    assert [action.action_id for action in actions] == ["alpha:a", "zeta:z"]

    registry.clear()
    assert registry.palette_actions() == []


# --------------------------------------------------------------------------- loader
def test_host_hands_a_facade_to_the_plugin(tmp_path: Path):
    write_plugin(tmp_path / "plugins", "demo", DEMO_SOURCE)
    registry = _ContributionsRegistry()
    host = PluginHost(
        user_dir=tmp_path / "plugins",
        state_path=tmp_path / "plugins.json",
        app_version="1.2.0",
        services={"contributions": registry.facade_for},
    )
    host.discover()
    host.load_all()

    [action] = registry.palette_actions()
    assert action.title == "Сделать что-то"
    assert action.action_id == "demo:do-something"
    assert host.record("demo").active is True
