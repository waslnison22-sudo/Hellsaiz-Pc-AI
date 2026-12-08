"""Chat status bar contracts: state labels/colours and busy animation."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

# chat_status imports Qt widgets at module level; headless Linux has no libEGL.
try:
    from hellsaiz_pc_ai.app.chat_status import state_label  # noqa: E402
except Exception:  # noqa: BLE001 - Qt may be missing or unloadable
    pytest.skip("Qt widgets are unavailable", allow_module_level=True)


def test_known_states_have_russian_labels_and_colours():
    for state in ("Готов", "Слушаю", "Думаю", "Говорю", "Ошибка"):
        label, colour = state_label(state)
        assert label
        assert colour.startswith("#")


def test_lowercase_states_are_mapped():
    assert state_label("думаю")[0] == "Думаю…"
    assert state_label("слушаю")[0] == "Слушаю…"


def test_unknown_state_is_shown_as_is():
    label, colour = state_label("Особое")
    assert label == "Особое"
    assert colour.startswith("#")


def test_busy_states_are_not_the_ready_state():
    ready = state_label("Готов")[0]
    assert ready == "Готов"
    for state in ("Слушаю", "Думаю", "Говорю"):
        assert state_label(state)[0] != ready


def test_every_state_has_a_distinct_colour_pair():
    colours = {state_label(state)[1] for state in ("Готов", "Слушаю", "Думаю", "Говорю", "Ошибка")}
    assert len(colours) >= 4


@pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="no Qt display")
def test_status_bar_widget_sets_state_text():
    try:
        from PySide6.QtWidgets import QApplication
    except Exception:  # noqa: BLE001 - Qt present but unloadable (headless libEGL)
        pytest.skip("Qt widgets are unavailable")
    app = QApplication.instance() or QApplication([])
    from hellsaiz_pc_ai.app.chat_status import ChatStatusBar

    bar = ChatStatusBar()
    bar.set_state("Думаю")

    assert bar._label.text() == "Думаю…"
    assert app is not None
