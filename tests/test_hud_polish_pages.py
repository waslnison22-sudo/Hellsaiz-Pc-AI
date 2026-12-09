"""UI polish contracts for the legacy screens and the shared shell chrome.

Every test here drives real widgets; the module-level guard keeps the pure test
groups running on machines where Qt cannot load its native libraries.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QShowEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QComboBox, QFrame, QScrollArea, QWidget

    from hellsaiz_pc_ai.app import fx_bridge
    from hellsaiz_pc_ai.app.hud2 import style as hud_style
    from hellsaiz_pc_ai.app.hud2.shell import SIDEBAR_WIDTH, HudShell, PageSpec
    from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
    from hellsaiz_pc_ai.app.hud2.widgets import ElidedLabel
    from hellsaiz_pc_ai.app.persona import Persona
    from hellsaiz_pc_ai.app.persona_dialog import PersonaDialog
    from hellsaiz_pc_ai.app.plugins_panel import PluginsPanel, _PluginRow
    from hellsaiz_pc_ai.app.skills_page import SKILL_CARDS, SkillsPage
    from hellsaiz_pc_ai.app.workflow_studio import (
        ActionPickerDialog,
        PauseActionDialog,
        TemplateGalleryDialog,
        WorkflowStudioPage,
    )
    from hellsaiz_pc_ai.core.registry import ToolRegistry
    from hellsaiz_pc_ai.workflows.library import WorkflowLibrary
except Exception:  # noqa: BLE001 - Qt may be missing or unloadable (libEGL)
    pytest.skip("Qt widgets are unavailable", allow_module_level=True)

APP_SOURCE = (
    Path(__file__).resolve().parents[1] / "src" / "hellsaiz_pc_ai" / "app" / "desktop.py"
).read_text(encoding="utf-8")


def app() -> QApplication:
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _qt_application():
    """Every test constructs widgets: the QApplication must exist first."""
    return app()


def _show(widget: QWidget, width: int = 1024, height: int = 768) -> None:
    widget.resize(width, height)
    widget.show()
    app().processEvents()


def _shell() -> HudShell:
    shell = HudShell()
    side = QWidget()
    side.setObjectName("testSidebar")
    shell.add_page(PageSpec("home", "Главная", "home", QWidget()))
    shell.add_page(
        PageSpec("chat", "Чат", "chat", QWidget(), subtitle="Диалог с ассистентом", sidebar=side)
    )
    return shell


# --------------------------------------------------------------------------- shell
def test_shell_header_text_is_elided_never_clipped():
    shell = _shell()
    _show(shell)
    try:
        assert isinstance(shell.title_label, ElidedLabel)
        assert isinstance(shell.subtitle_label, ElidedLabel)
    finally:
        shell.hide()
        shell.deleteLater()
        app().processEvents()


def test_header_never_overlaps_the_action_buttons_at_1024():
    shell = _shell()
    shell.select("chat")  # sidebar visible: the narrowest workspace at 1024
    _show(shell)
    try:
        shell.title_label.setText("Очень длинный заголовок страницы " * 8)
        shell.subtitle_label.setText("И такой же длинный подзаголовок " * 8)
        app().processEvents()
        title_right = shell.title_label.geometry().right()
        subtitle_right = shell.subtitle_label.geometry().right()
        search_left = shell.search_button.geometry().left()
        assert title_right <= search_left, (title_right, search_left)
        assert subtitle_right <= search_left, (subtitle_right, search_left)
        assert shell.search_button.geometry().right() <= shell.header.width()
    finally:
        shell.hide()
        shell.deleteLater()
        app().processEvents()


def test_rail_buttons_carry_tooltips_and_accessible_names():
    shell = _shell()
    try:
        home = shell._rail_buttons["home"]  # noqa: SLF001 - the rail is the contract
        chat = shell._rail_buttons["chat"]  # noqa: SLF001
        assert home.toolTip() == "Главная"
        assert chat.toolTip() == "Чат"
        assert home.accessibleName() == "Главная"
        assert chat.accessibleName() == "Чат"
        shell.select("chat")
        assert chat.isChecked() is True
        assert home.isChecked() is False
    finally:
        shell.deleteLater()
        app().processEvents()


def test_sidebar_collapses_and_restores_without_clipping():
    shell = _shell()
    shell.select("chat")
    _show(shell)
    try:
        assert shell.sidebar.isVisible() is True
        assert shell.sidebar_button.isVisible() is True
        shell.sidebar_button.click()
        QTest.qWait(400)
        assert shell.sidebar_visible() is False
        assert shell.sidebar.isVisible() is False
        assert "Показать" in shell.sidebar_button.toolTip()
        shell.sidebar_button.click()
        QTest.qWait(80)
        assert shell.sidebar_visible() is True
        assert shell.sidebar.isVisible() is True
        assert shell.sidebar.width() == SIDEBAR_WIDTH
        assert "Свернуть" in shell.sidebar_button.toolTip()
    finally:
        shell.hide()
        shell.deleteLater()
        app().processEvents()


def test_sidebar_toggle_is_hidden_for_pages_without_a_sidebar():
    shell = _shell()
    try:
        shell.select("home")
        assert shell.sidebar_button.isHidden() is True
        shell.select("chat")
        assert shell.sidebar_button.isHidden() is False
    finally:
        shell.deleteLater()
        app().processEvents()


# --------------------------------------------------------------------------- style
def test_hud_sheet_covers_the_legacy_names_from_tokens():
    rendered = hud_style.stylesheet()

    assert "{{" not in rendered, "a token placeholder was left unformatted"
    assert T.chrome in rendered
    for selector in (
        "QDialog {",
        "QPushButton#primaryButton",
        "QPushButton#secondaryButton",
        "QPushButton#toolbarButton",
        "QPushButton#ghostButton",
        "QLabel#hud-help",
        "QLabel#hud-subhead",
        "QLabel#sectionEyebrow",
        "QLabel#scenarioStatus",
        "QFrame#scenarioActionCard",
        "QFrame#hudPluginRow",
        "QFrame#skillCard",
        "QLabel#skillCardTitle",
    ):
        assert selector in hud_style.SHEET, selector
    # Every dialog painted before HUD 3 was otherwise left with the light OS
    # background and white labels on it.
    assert "QDialog {\n    background: #040405;" in rendered


def test_focus_states_are_visible_for_keyboard_users():
    sheet = hud_style.stylesheet()

    assert "QCheckBox::indicator:focus" in sheet
    assert "QToolButton#hudRailButton:focus" in sheet
    assert "QListWidget#settingsSidebar:focus" in sheet
    assert "QListWidget#scenarioList:focus" in sheet
    # The idle scrollbar handle must be visible on true black, and hover must be
    # brighter than idle instead of dimming it.
    assert "QScrollBar::handle:vertical { background: rgba(255, 255, 255, 44)" in sheet
    assert "QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 74)" in sheet


# --------------------------------------------------------------------------- scenarios
def _studio(tmp_path: Path) -> WorkflowStudioPage:
    app()
    return WorkflowStudioPage(WorkflowLibrary(tmp_path / "workflows"), ToolRegistry())


def test_scenario_footer_elides_instead_of_pushing_buttons_away(tmp_path):
    studio = _studio(tmp_path)
    try:
        assert isinstance(studio.status_label, ElidedLabel)
        assert isinstance(studio.launch_status, ElidedLabel)
        studio.status_label.resize(120, 20)
        long_text = "Не удалось сохранить сценарий: " + "очень длинная причина " * 12
        studio.status_label.setText(long_text)
        assert studio.status_label.text().endswith("…")
        assert studio.status_label.toolTip() == long_text
    finally:
        studio.deleteLater()
        app().processEvents()


def test_scenario_disabled_controls_explain_themselves(tmp_path):
    studio = _studio(tmp_path)
    try:
        assert studio.delete_button.isEnabled() is False
        assert "Выбери" in studio.delete_button.toolTip()
        assert studio.save_button.isEnabled() is False
        assert studio.save_button.toolTip() == "Нет несохранённых изменений"
        assert studio.run_button.isEnabled() is False
        assert studio.run_button.toolTip() == "Сначала сохрани сценарий"

        studio.name_edit.setText("Проверка")
        studio.phrase_edit.setPlainText("проверка")
        studio._actions["main"] = [{"kind": "wait", "seconds": 1}]
        studio._render_all_branches()
        assert studio.save_current() is True
        assert studio.run_button.isEnabled() is True
        assert studio.run_button.toolTip() == "Сценарий готов к запуску"
    finally:
        studio.deleteLater()
        app().processEvents()


def test_scenario_builder_never_scrolls_sideways(tmp_path):
    studio = _studio(tmp_path)
    try:
        assert (
            studio.builder_scroll.horizontalScrollBarPolicy()
            == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
    finally:
        studio.deleteLater()
        app().processEvents()


def test_scenario_empty_library_has_an_empty_state(tmp_path):
    studio = _studio(tmp_path)
    try:
        assert studio.library_empty.isHidden() is False
        assert studio.scenario_list.isHidden() is True
    finally:
        studio.deleteLater()
        app().processEvents()


def test_scenario_dialogs_share_the_family_reveal(monkeypatch):
    seen: list[tuple[object, str]] = []
    monkeypatch.setattr(
        fx_bridge, "reveal", lambda widget, key="": seen.append((widget, key)) or True
    )
    templates = [{"title": "Тихий вечер", "description": "Тише.", "draft": {"name": "Т"}}]
    dialogs = [
        (TemplateGalleryDialog(templates), "scenario-templates"),
        (ActionPickerDialog([]), "scenario-actions"),
        (PauseActionDialog(), "scenario-pause"),
    ]
    try:
        for dialog, _expected_key in dialogs:
            run = dialog.showEvent  # noqa: SLF001 - direct event, as the family does
            run(QShowEvent())
        keys = [key for _widget, key in seen]
        assert keys == ["scenario-templates", "scenario-actions", "scenario-pause"]
    finally:
        for dialog, _key in dialogs:
            dialog.close()
            dialog.deleteLater()
        app().processEvents()


def test_template_gallery_describes_the_selected_template():
    templates = [
        {"title": "Тихий вечер", "description": "Первое описание", "draft": {"name": "А"}},
        {"title": "Рабочее утро", "description": "Второе описание", "draft": {"name": "Б"}},
    ]
    dialog = TemplateGalleryDialog(templates)
    try:
        # The signal fires while the dialog is being built: the template list has
        # to exist before the first row is selected.
        assert dialog.description.text() == "Первое описание"
        dialog.list_widget.setCurrentRow(1)
        assert dialog.description.text() == "Второе описание"
    finally:
        dialog.close()
        dialog.deleteLater()
        app().processEvents()


# --------------------------------------------------------------------------- skills
def test_skills_page_renders_cards_on_a_vertical_only_scroll():
    page = SkillsPage()
    _show(page)
    try:
        scroll = page.findChild(QScrollArea)
        assert scroll is not None
        assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        cards = [
            frame for frame in page.findChildren(QFrame) if frame.objectName() == "skillCard"
        ]
        assert len(cards) == len(SKILL_CARDS)
    finally:
        page.hide()
        page.deleteLater()
        app().processEvents()


def test_skills_page_uses_tokens_instead_of_legacy_colours():
    source = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "hellsaiz_pc_ai"
        / "app"
        / "skills_page.py"
    ).read_text(encoding="utf-8")

    assert "#161615" not in source
    assert "#1E1E1C" not in source
    assert "font-size:26px" not in source
    assert "install_button_fx(card, base=T.surface" in source
    assert 'setObjectName("hud-display")' in source


# --------------------------------------------------------------------------- persona
def test_persona_dialog_reveals_like_the_other_dialogs(monkeypatch):
    seen: list[tuple[object, str]] = []
    monkeypatch.setattr(
        fx_bridge, "reveal", lambda widget, key="": seen.append((widget, key)) or True
    )
    dialog = PersonaDialog(
        None,
        persona=Persona(),
        personas=[],
        models=[],
        voices=[],
    )
    try:
        dialog.showEvent(QShowEvent())
        assert seen and seen[0][0] is dialog
        assert seen[0][1] == "persona-dialog"
    finally:
        dialog.close()
        dialog.deleteLater()
        app().processEvents()


# --------------------------------------------------------------------------- plugins
class _PluginHost:
    def __init__(self, rows):
        self._rows = rows
        self.enabled_calls: list[tuple[str, bool]] = []

    def rows(self):
        return list(self._rows)

    def set_enabled(self, slug, enabled):
        self.enabled_calls.append((slug, enabled))
        return True


class _PluginRuntime:
    def __init__(self, rows, fx=None):
        from PySide6.QtCore import QObject, Signal

        class _Runtime(QObject):
            changed = Signal()

        self._object = _Runtime()
        self.changed = self._object.changed
        self.host = _PluginHost(rows)
        self._fx = fx
        self.profile_calls: list[str] = []

    def fx_plugin(self):
        return self._fx

    def fx_snapshot(self):
        return {
            "profile_setting": "standard",
            "effective_profile": "standard",
            "effects": {"page.enter": 200},
        }

    def set_fx_profile(self, value):
        self.profile_calls.append(value)

    def open_plugin_folder(self):
        return Path(".")


def _plugin_row(**overrides):
    row = {
        "slug": "hud_fx",
        "name": "HUD FX",
        "version": "1.0",
        "status": "enabled",
        "preferred": True,
        "source": "builtin",
        "permissions": ["draw"],
        "description": "Анимации интерфейса.",
    }
    row.update(overrides)
    return row


def test_plugin_toggle_is_keyboard_operable_and_explains_incompatibility():
    runtime = _PluginRuntime([])
    enabled_row = _PluginRow(_plugin_row(), runtime)
    disabled_row = _PluginRow(
        _plugin_row(status="incompatible", preferred=False, detail="ядро 2.0"), runtime
    )
    try:
        assert enabled_row.toggle.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert "HUD FX" in enabled_row.toggle.accessibleName()
        assert enabled_row.styleSheet() == ""
        assert disabled_row.toggle.isEnabled() is False
        tooltip = disabled_row.toggle.toolTip()
        assert "несовместим" in tooltip and "ядро 2.0" in tooltip
    finally:
        enabled_row.deleteLater()
        disabled_row.deleteLater()
        app().processEvents()


def test_plugins_panel_has_an_empty_state():
    runtime = _PluginRuntime([])
    panel = PluginsPanel(runtime)
    try:
        assert panel._status.text() == "Плагинов не найдено."  # noqa: SLF001
    finally:
        panel.deleteLater()
        app().processEvents()


def test_plugins_profile_combo_lists_profiles_and_applies_the_choice():
    runtime = _PluginRuntime([_plugin_row()], fx=object())
    panel = PluginsPanel(runtime)
    try:
        combo = panel.findChild(QComboBox)
        assert combo is not None
        assert combo.accessibleName() == "Профиль анимаций HUD FX"
        assert combo.count() == 4
        rich = combo.findData("rich")
        assert rich >= 0
        combo.setCurrentIndex(rich)
        assert runtime.profile_calls == ["rich"]
    finally:
        panel.deleteLater()
        app().processEvents()


# --------------------------------------------------------------------------- desktop source
def test_voices_empty_state_is_a_real_call_to_action():
    assert "empty_download.clicked.connect(download_selected_voice)" in APP_SOURCE
    assert "empty_download.setEnabled(False)" in APP_SOURCE
    assert "empty_download.setEnabled(True)" in APP_SOURCE
    assert "installed_voices_list.setMinimumHeight(180)" in APP_SOURCE
    assert "recommended_voice_row.addStretch(1)" in APP_SOURCE


def test_voices_and_settings_pages_never_scroll_sideways():
    source = APP_SOURCE
    assert source.count(
        "setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)"
    ) >= 3


def test_settings_search_reports_where_it_landed():
    assert "find_settings_tab(settings_tabs" in APP_SOURCE
    assert "search_result_text(settings_tabs" in APP_SOURCE
    assert 'settings_search_hint = ElidedLabel("")' in APP_SOURCE
    assert 'settings_search.setAccessibleName("Поиск по настройкам")' in APP_SOURCE


def test_settings_diagnostics_paths_elide_instead_of_clipping():
    assert "diagnostics_tab_layout.addWidget(ElidedLabel(path_hint))" in APP_SOURCE


def test_collapsible_section_stays_free_to_grow_without_motion(monkeypatch):
    from hellsaiz_pc_ai.app import ui_fx

    container = QWidget()
    container.setMaximumHeight(0)
    monkeypatch.setattr(ui_fx, "reduce_motion", lambda: True)

    ui_fx.animate_height(container, True)
    assert container.maximumHeight() == 16777215

    container.setVisible(True)
    ui_fx.animate_height(container, False)
    assert container.isVisible() is False
    container.deleteLater()
    app().processEvents()


def test_hover_effect_understands_token_rgba_colours():
    from hellsaiz_pc_ai.app import ui_fx

    colour = ui_fx._qcolor("rgba(255, 255, 255, 18)")  # noqa: SLF001 - token parser
    assert colour.isValid()
    assert (colour.red(), colour.green(), colour.blue(), colour.alpha()) == (255, 255, 255, 18)
    assert ui_fx._qcolor("#161615").isValid()  # legacy hex keeps working


def test_legacy_inline_label_colours_are_gone():
    assert 'setStyleSheet("color:#A6A29C' not in APP_SOURCE
    assert 'setStyleSheet("color:#c8cdd5' not in APP_SOURCE
    assert APP_SOURCE.count('.setObjectName("hud-help")') >= 30
