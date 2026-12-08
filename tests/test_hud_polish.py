"""Cosmetic polish: tabular digits, grain, metric easing, focus rings, reveals."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

try:
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QFocusEvent, QShowEvent
    from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QWidget

    from hellsaiz_pc_ai.app import fx_bridge
    from hellsaiz_pc_ai.app.hud2 import widgets as hud_widgets
    from hellsaiz_pc_ai.plugins.api import EffectProfile
    from hellsaiz_pc_ai.plugins.hud_fx.driver import QtDriver
    from hellsaiz_pc_ai.plugins.hud_fx.scheduler import SchedulerCore
    from hellsaiz_pc_ai.plugins.hud_fx.service import HudFxService
except Exception:  # noqa: BLE001 - Qt may be missing or unloadable (libEGL)
    pytest.skip("Qt widgets are unavailable", allow_module_level=True)


def app() -> QApplication:
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def fx():
    application = app()
    core = SchedulerCore(profile=EffectProfile.STANDARD)
    driver = QtDriver(core)
    service = HudFxService(core, driver)
    fx_bridge.set_provider(service)
    try:
        yield service, driver
    finally:
        fx_bridge.clear_provider(service)
        driver.shutdown()
        driver.deleteLater()
        application.processEvents()


# --------------------------------------------------------------------------- digits
def test_tabular_figures_are_applied_to_a_label():
    app()
    label = QLabel("12:34")

    assert hud_widgets.apply_tabular_figures(label) is True
    assert label.font().featureTags(), "tnum feature was not set"


def test_grain_tile_is_built_once_and_tiles():
    app()
    first = hud_widgets.grain_tile()
    second = hud_widgets.grain_tile()

    assert first is second
    assert first.width() == 64 and first.height() == 64
    assert first.isNull() is False


# --------------------------------------------------------------------------- metrics
def test_metric_bar_animates_towards_the_new_reading(fx):
    _, driver = fx
    bar = hud_widgets.MetricBar("CPU")
    bar.set_value(40.0)
    bar.set_value(80.0)

    key = bar._key  # noqa: SLF001 - the animation key is the contract here
    assert driver.running(key) is True

    fx_bridge.cancel(key)
    assert bar.display_value() == pytest.approx(80.0)


def test_metric_bar_snaps_when_the_profile_is_off(fx):
    service, _ = fx
    service.core.set_profile(EffectProfile.OFF)
    bar = hud_widgets.MetricBar("RAM")

    bar.set_value(55.0)

    assert bar.display_value() == pytest.approx(55.0)


def test_metric_bar_forgets_the_value_when_unavailable(fx):
    bar = hud_widgets.MetricBar("GPU")
    bar.set_value(30.0)
    bar.set_value(None)

    assert bar.display_value() is None


# --------------------------------------------------------------------------- focus
def test_command_bar_focus_ring_eases_in_and_out(fx):
    _, driver = fx
    bar = hud_widgets.CommandBar("РЎРїСЂРѕСЃРё")
    app().sendEvent(bar.input, QFocusEvent(QEvent.Type.FocusIn))

    key = bar._focus_key  # noqa: SLF001 - animation key
    assert driver.running(key) is True
    fx_bridge.cancel(key)
    assert bar._focus_level == pytest.approx(1.0)  # noqa: SLF001

    app().sendEvent(bar.input, QFocusEvent(QEvent.Type.FocusOut))
    fx_bridge.cancel(key)
    assert bar._focus_level == pytest.approx(0.0)  # noqa: SLF001


def test_focus_ring_overlay_follows_its_input(fx):
    _, driver = fx
    container = QWidget()
    container.resize(320, 60)
    field = QLineEdit(container)
    overlay = hud_widgets.FocusRingOverlay(container, field)
    app().sendEvent(field, QFocusEvent(QEvent.Type.FocusIn))

    key = overlay._key  # noqa: SLF001 - animation key
    assert driver.running(key) is True
    fx_bridge.cancel(key)
    assert overlay.level() == pytest.approx(1.0)

    app().sendEvent(field, QFocusEvent(QEvent.Type.FocusOut))
    fx_bridge.cancel(key)
    assert overlay.level() == pytest.approx(0.0)


def test_overlay_resizes_with_its_container():
    container = QWidget()
    container.resize(200, 40)
    overlay = hud_widgets.FocusRingOverlay(container, QLineEdit(container))
    container.resize(400, 80)
    app().sendEvent(container, QEvent(QEvent.Type.Resize))

    assert overlay.width() == container.width()
    assert overlay.height() == container.height()


# --------------------------------------------------------------------------- reveals
def test_chat_history_reveals_on_show(monkeypatch):
    from hellsaiz_pc_ai.app.chat_history import ChatHistoryDialog

    seen: list[tuple[object, str]] = []
    monkeypatch.setattr(
        fx_bridge, "reveal", lambda widget, key="": seen.append((widget, key)) or True
    )
    dialog = ChatHistoryDialog(
        None, conversations=[], on_select=lambda _id: None, on_new=lambda: None
    )

    dialog.showEvent(QShowEvent())

    assert seen and seen[0][0] is dialog
    assert seen[0][1] == "chat-history"


def test_agent_panel_reveals_on_show(monkeypatch):
    from hellsaiz_pc_ai.app.agent_panel import AgentPanel

    seen: list[tuple[object, str]] = []
    monkeypatch.setattr(
        fx_bridge, "reveal", lambda widget, key="": seen.append((widget, key)) or True
    )
    panel = AgentPanel()

    panel.showEvent(QShowEvent())

    assert seen and seen[0][0] is panel
    assert seen[0][1] == "agent-panel"
