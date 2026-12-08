"""Page fades must skip pages with drop-shadow effects."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

try:
    from PySide6.QtWidgets import (  # noqa: E402
        QApplication,
        QGraphicsOpacityEffect,
        QLabel,
        QWidget,
    )

    from hellsaiz_pc_ai.app.hud_components import has_child_effects  # noqa: E402
except Exception:  # noqa: BLE001 - Qt may be missing or unloadable (libEGL)
    pytest.skip("Qt widgets are unavailable", allow_module_level=True)


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_plain_widget_has_no_effects():
    _app()
    assert has_child_effects(QLabel("текст")) is False


def test_child_effect_is_detected():
    _app()
    host = QWidget()
    child = QLabel("карточка", host)
    child.setGraphicsEffect(QGraphicsOpacityEffect(child))

    assert has_child_effects(host) is True


def test_own_effect_is_detected():
    _app()
    label = QLabel("страница")
    label.setGraphicsEffect(QGraphicsOpacityEffect(label))

    assert has_child_effects(label) is True
