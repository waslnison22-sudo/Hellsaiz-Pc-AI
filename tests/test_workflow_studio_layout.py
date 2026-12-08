"""Scenario studio contracts: library elide, footer bar, flat sections.

The module is inspected as source text on purpose: importing it pulls in
``PySide6.QtWidgets``, which is unavailable on headless Linux runners.
"""

from __future__ import annotations

from pathlib import Path

SOURCE = (
    Path(__file__).resolve().parents[1] / "src" / "hellsaiz_pc_ai" / "app" / "workflow_studio.py"
).read_text(encoding="utf-8")


def test_library_list_elides_instead_of_wrapping():
    assert "setWordWrap(False)" in SOURCE
    assert "ElideRight" in SOURCE


def test_footer_is_a_panel_inside_the_layout():
    assert 'setObjectName("studioFooter")' in SOURCE
    assert "root.addWidget(footer_bar)" in SOURCE


def test_splitter_gives_the_library_a_real_width():
    assert "setMinimumWidth(264)" in SOURCE
    assert "setSizes([280, 900])" in SOURCE
