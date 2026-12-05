"""Scenario studio contracts: library elide, footer bar, flat sections."""

from __future__ import annotations

import inspect

from hellsaiz_pc_ai.app import workflow_studio


def test_library_list_elides_instead_of_wrapping():
    source = inspect.getsource(workflow_studio)
    assert "setWordWrap(False)" in source
    assert "ElideRight" in source


def test_footer_is_a_panel_inside_the_layout():
    source = inspect.getsource(workflow_studio)
    assert 'setObjectName("studioFooter")' in source
    assert "root.addWidget(footer_bar)" in source


def test_splitter_gives_the_library_a_real_width():
    source = inspect.getsource(workflow_studio)
    assert "setMinimumWidth(264)" in source
    assert "setSizes([280, 900])" in source