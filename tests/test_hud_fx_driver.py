"""HUD FX on real widgets: transitions, cancellation, ticking, painter safety."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

# Qt may be installed but unloadable (headless Linux: libEGL). Importing it at
# module scope would abort collection, so a non-ImportError must skip too.
try:
    from PySide6.QtCore import Property, qInstallMessageHandler  # noqa: E402
    from PySide6.QtWidgets import (  # noqa: E402
        QApplication,
        QGraphicsDropShadowEffect,
        QGraphicsOpacityEffect,
        QLabel,
        QWidget,
    )

    from hellsaiz_pc_ai.app import fx_bridge  # noqa: E402
    from hellsaiz_pc_ai.plugins.api import EffectProfile  # noqa: E402
    from hellsaiz_pc_ai.plugins.hud_fx.driver import QtDriver  # noqa: E402
    from hellsaiz_pc_ai.plugins.hud_fx.scheduler import SchedulerCore  # noqa: E402
    from hellsaiz_pc_ai.plugins.hud_fx.service import HudFxService  # noqa: E402
except Exception:  # noqa: BLE001 - missing or unloadable Qt libraries
    pytest.skip("Qt widgets are unavailable", allow_module_level=True)


class _HoverTarget(QWidget):
    """Widget with a real Qt property, like hud2.widgets.Card.hoverLevel."""

    def __init__(self) -> None:
        super().__init__()
        self._level = 0.0

    def get_level(self) -> float:
        return self._level

    def set_level(self, value: float) -> None:
        self._level = float(value)

    hoverLevel = Property(float, get_level, set_level)  # noqa: N815 - Qt property


@pytest.fixture()
def app() -> QApplication:
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def fx(app: QApplication):
    core = SchedulerCore(profile=EffectProfile.STANDARD)
    driver = QtDriver(core)
    service = HudFxService(core, driver, theme=lambda: {"accent": "#9BE1FF"})
    fx_bridge.set_provider(service)
    try:
        yield service
    finally:
        fx_bridge.clear_provider(service)
        driver.shutdown()
        driver.deleteLater()


def _page(app: QApplication, key: str, *, with_shadow: bool = False) -> QWidget:
    page = QWidget()
    page.resize(320, 200)
    if with_shadow:
        child = QLabel("bubble", page)
        shadow = QGraphicsDropShadowEffect(child)
        shadow.setBlurRadius(18)
        child.setGraphicsEffect(shadow)
        child.show()
    fx_bridge.register_page(key, page)
    page.show()
    app.processEvents()
    return page


def _settle(app: QApplication) -> None:
    app.processEvents()
    app.processEvents()


def test_page_enter_fades_a_plain_page(app: QApplication, fx: HudFxService):
    page = _page(app, "home")

    assert fx.page_enter(page, "home") is True

    effect = page.graphicsEffect()
    assert isinstance(effect, QGraphicsOpacityEffect)
    assert fx.driver.running("fx.page:home") is True


def test_page_with_child_shadow_switches_instantly(app: QApplication, fx: HudFxService):
    page = _page(app, "chat", with_shadow=True)

    assert fx.page_enter(page, "chat") is False
    assert page.graphicsEffect() is None


def test_page_transition_is_cancelled_and_settles_before_switch(app: QApplication, fx: HudFxService):
    first = _page(app, "home")
    fx.page_enter(first, "home")
    assert first.graphicsEffect() is not None

    fx.on_page_changed("chat")
    _settle(app)

    assert fx.driver.running("fx.page:home") is False
    # the page must be fully opaque again: no lingering half-faded widget
    assert first.graphicsEffect() is None


def test_off_profile_disables_every_effect(app: QApplication, fx: HudFxService):
    fx.core.set_profile(EffectProfile.OFF)
    page = _page(app, "home")

    assert fx.is_enabled() is False
    assert fx.duration("page.enter") == 0
    assert fx.page_enter(page, "home") is False
    assert page.graphicsEffect() is None


def test_switching_profile_mid_flight_settles_the_widget(app: QApplication, fx: HudFxService):
    page = _page(app, "home")
    fx.page_enter(page, "home")
    assert page.graphicsEffect() is not None

    fx.core.set_profile(EffectProfile.OFF)
    _settle(app)

    assert page.graphicsEffect() is None
    assert fx.driver.active_keys() == ()


def test_hover_animates_a_qt_property(app: QApplication, fx: HudFxService):
    target = _HoverTarget()
    target.show()
    app.processEvents()

    assert fx.hover(target, 1.0, key="card") is True
    assert fx.driver.running("fx.hover:card") is True

    fx.cancel("fx.hover:card")

    assert target.get_level() == 1.0


def test_one_ticker_for_all_tick_effects(app: QApplication, fx: HudFxService):
    calls: list[str] = []
    fx.tick_subscribe("shimmer", lambda: calls.append("shimmer"), interval_ms=16)
    fx.tick_subscribe("pulse", lambda: calls.append("pulse"), interval_ms=16)

    assert fx.driver.ticker_active() is True
    assert fx.driver.tick_count() == 2

    fx.tick_unsubscribe("shimmer")
    fx.tick_unsubscribe("pulse")

    assert fx.driver.ticker_active() is False


def test_tick_callback_respects_its_interval(app: QApplication, fx: HudFxService):
    calls: list[int] = []
    fx.tick_subscribe("skeleton", lambda: calls.append(1), interval_ms=32)

    fx.driver._on_tick()  # noqa: SLF001 - driving the clock deterministically
    assert calls == []
    fx.driver._on_tick()  # noqa: SLF001
    assert calls == [1]


def test_failing_tick_callback_is_dropped(app: QApplication, fx: HudFxService):
    def _boom() -> None:
        raise RuntimeError("widget went away")

    fx.tick_subscribe("dead", _boom, interval_ms=16)
    fx.driver._on_tick()  # noqa: SLF001

    assert fx.driver.tick_count() == 0
    assert fx.driver.ticker_active() is False


def test_shutdown_stops_everything(app: QApplication, fx: HudFxService):
    page = _page(app, "home")
    fx.page_enter(page, "home")
    fx.tick_subscribe("shimmer", lambda: None, interval_ms=16)

    fx.shutdown()

    assert fx.driver.ticker_active() is False
    assert fx.driver.active_keys() == ()


def test_reveal_uses_window_opacity(app: QApplication, fx: HudFxService):
    window = QWidget()
    window.setWindowFlags(window.windowFlags())
    window.show()
    app.processEvents()

    assert fx.reveal(window, key="palette") is True
    assert fx.driver.running("fx.reveal:palette") is True

    fx.cancel("fx.reveal:palette")
    assert window.windowOpacity() == pytest.approx(1.0, abs=0.01)


def test_notify_creates_a_toast_layer(app: QApplication, fx: HudFxService):
    window = QWidget()
    window.resize(640, 480)
    window.show()
    app.processEvents()
    fx.attach_window(window)

    assert fx.notify("Скопировано") is True
    assert fx._toasts is not None  # noqa: SLF001 - verifying the layer exists
    assert fx._toasts.layer.isVisible() is True  # noqa: SLF001


def test_no_painter_errors_when_a_page_hosts_a_shadow(app: QApplication, fx: HudFxService):
    messages: list[str] = []

    def _handler(_mode, _context, message):  # noqa: ANN001 - Qt callback signature
        messages.append(str(message))

    qInstallMessageHandler(_handler)
    try:
        page = _page(app, "chat", with_shadow=True)
        fx_bridge.register_page("chat", page)
        fx.on_page_changed("chat")
        _settle(app)
        page.repaint()
        _settle(app)
    finally:
        qInstallMessageHandler(None)

    assert [message for message in messages if "Painter not active" in message] == []


def test_cancel_context_only_touches_one_page(app: QApplication, fx: HudFxService):
    first = _page(app, "home")
    second = _page(app, "settings")
    fx.page_enter(first, "home")
    fx.page_enter(second, "settings")

    fx.cancel_context("page:home")
    _settle(app)

    assert first.graphicsEffect() is None
    assert second.graphicsEffect() is not None
