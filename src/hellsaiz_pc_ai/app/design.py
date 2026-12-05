"""Hellsaiz HUD 2.1 design system: palettes, stylesheet, theme persistence.

Every screen is painted from these tokens. Three themes ship: Midnight (warm
near-black), Graphite (cool neutral) and Ivory (light). Motion, radii, spacing
and typography live here too, so a screen never hard-codes a colour.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

THEME_FILE = "design.json"


@dataclass(frozen=True)
class Palette:
    name: str
    title: str
    description: str
    # surfaces
    ground: str
    backdrop: str
    surface_1: str
    surface_2: str
    surface_3: str
    surface_hover: str
    # lines and text
    hairline: str
    hairline_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    # accent
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_soft: str
    on_accent: str
    # states
    ok: str
    warn: str
    danger: str
    # geometry
    radius_sm: str = "10px"
    radius_md: str = "14px"
    radius_lg: str = "20px"
    radius_pill: str = "999px"
    # typography
    font_caption: str = "11px"
    font_body: str = "13px"
    font_emphasis: str = "15px"
    font_title: str = "19px"
    font_screen: str = "24px"

    def as_dict(self) -> dict[str, str]:
        return {key: str(value) for key, value in asdict(self).items()}


MIDNIGHT = Palette(
    name="midnight",
    title="Midnight",
    description="Холодный графит со светлым акцентом — основной вид",
    ground="#090A0C",
    backdrop="#111316",
    surface_1="#191C20",
    surface_2="#22262B",
    surface_3="#2A2F35",
    surface_hover="#30353C",
    hairline="rgba(255, 255, 255, 20)",
    hairline_strong="rgba(255, 255, 255, 42)",
    text_primary="#F1F3F5",
    text_secondary="#A0A6AE",
    text_muted="#737B85",
    accent="#DCE3EA",
    accent_hover="#EDF2F7",
    accent_pressed="#C6CFD8",
    accent_soft="rgba(220, 227, 234, 24)",
    on_accent="#0C1013",
    ok="#7DD487",
    warn="#F0C05A",
    danger="#F07B72",
)

GRAPHITE = Palette(
    name="graphite",
    title="Graphite",
    description="Холодный графит, голубой акцент — спокойный рабочий вид",
    ground="#06080C",
    backdrop="#0D1016",
    surface_1="#141821",
    surface_2="#1B212C",
    surface_3="#232A37",
    surface_hover="#2A3242",
    hairline="rgba(255, 255, 255, 18)",
    hairline_strong="rgba(255, 255, 255, 36)",
    text_primary="#F2F6FB",
    text_secondary="#93A1B4",
    text_muted="#64748B",
    accent="#7CC7FF",
    accent_hover="#9AD6FF",
    accent_pressed="#5FB2EA",
    accent_soft="rgba(124, 199, 255, 30)",
    on_accent="#06121C",
    ok="#6EE7B7",
    warn="#FBBF5C",
    danger="#FB7185",
)

IVORY = Palette(
    name="ivory",
    title="Ivory",
    description="Светлая тема: тёплый фарфор и тёмный текст",
    ground="#F4F1EA",
    backdrop="#EAE5DB",
    surface_1="#FFFFFF",
    surface_2="#FBF8F2",
    surface_3="#F2EDE3",
    surface_hover="#EDE6D9",
    hairline="rgba(28, 25, 20, 22)",
    hairline_strong="rgba(28, 25, 20, 48)",
    text_primary="#1B1915",
    text_secondary="#5A554C",
    text_muted="#8A8378",
    accent="#B4692F",
    accent_hover="#C77C3E",
    accent_pressed="#9C5826",
    accent_soft="rgba(180, 105, 47, 26)",
    on_accent="#FFF9F0",
    ok="#2F8F59",
    warn="#B07A19",
    danger="#B23A33",
    radius_sm="10px",
    radius_md="14px",
    radius_lg="20px",
)

THEMES: dict[str, Palette] = {"midnight": MIDNIGHT, "graphite": GRAPHITE, "ivory": IVORY}

_active_name = "midnight"


def theme_names() -> list[str]:
    return list(THEMES)


def get_theme(name: str | None = None) -> Palette:
    return THEMES.get(str(name or _active_name), MIDNIGHT)


def active_theme() -> Palette:
    return get_theme(_active_name)


def set_active_theme(name: str) -> Palette:
    global _active_name
    if name in THEMES:
        _active_name = name
    return active_theme()


def theme_path(base: Path | None = None) -> Path:
    if base is not None:
        return Path(base) / THEME_FILE
    from hellsaiz_pc_ai.config import user_data_dir

    return user_data_dir() / THEME_FILE


def load_theme(base: Path | None = None) -> str:
    path = theme_path(base)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _active_name
    name = str(data.get("theme") or "").strip()
    return name if name in THEMES else _active_name


def save_theme(name: str, base: Path | None = None) -> bool:
    if name not in THEMES:
        return False
    path = theme_path(base)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"theme": name}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        return False
    set_active_theme(name)
    return True


STYLESHEET = """
* {{
    outline: 0;
}}
QWidget {{
    color: {text_primary};
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    font-size: {font_body};
    selection-background-color: {accent};
    selection-color: {on_accent};
}}
QMainWindow, QWidget#appRoot, QWidget#appShell, QWidget#contentFrame, QWidget#wallpaperLayer {{
    background: {ground};
}}
QWidget#appShell, QWidget#contentFrame, QStackedWidget, QScrollArea {{
    background: transparent;
}}
QScrollArea {{ border: 0; }}
QFrame {{ border: 0; }}

/* ---------- window chrome ---------- */
QWidget#windowTitleBar {{
    background: transparent;
    border: 0;
}}
QLabel#windowTitleBarLabel {{
    color: {text_muted};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.4px;
}}
QPushButton#windowMinButton, QPushButton#windowMaxButton, QPushButton#windowCloseButton {{
    background: transparent;
    border: 0;
    border-radius: 8px;
    color: {text_secondary};
    font-size: 13px;
    padding: 0;
    min-width: 30px;
    min-height: 24px;
}}
QPushButton#windowMinButton:hover, QPushButton#windowMaxButton:hover {{
    background: {surface_2};
    color: {text_primary};
}}
QPushButton#windowCloseButton:hover {{
    background: rgba(255, 92, 92, 190);
    color: #FFFFFF;
}}

/* ---------- top bar and navigation ---------- */
QWidget#topBar {{
    background: transparent;
}}
QLabel#brandMark {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {accent}, stop:1 {accent_pressed});
    color: {on_accent};
    border-radius: {radius_md};
    font-size: 20px;
    font-weight: 800;
}}
QLabel#assistantState {{
    color: {ok};
    font-size: 9px;
}}
QLabel#topBarMeta {{
    color: {text_muted};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.3px;
}}
QWidget#navPills {{
    background: transparent;
    border: 0;
    padding: 0;
}}
QPushButton#navPill {{
    background: transparent;
    color: {text_secondary};
    border: 0;
    border-radius: {radius_pill};
    padding: 6px 13px;
    min-height: 28px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#navPill:hover {{
    background: {surface_3};
    color: {text_primary};
}}
QPushButton#navPill:checked {{
    background: {accent};
    color: {on_accent};
}}
QPushButton#shortcutChip {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_sm};
    color: {text_secondary};
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 10px;
    font-weight: 700;
    padding: 0 8px;
}}
QPushButton#shortcutChip:hover {{
    background: {surface_3};
    color: {text_primary};
}}

/* ---------- buttons ---------- */
QPushButton {{
    background: {surface_2};
    color: {text_primary};
    border: 1px solid {hairline};
    border-radius: 9px;
    padding: 6px 12px;
    min-height: 20px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: {surface_hover};
    border-color: {hairline_strong};
}}
QPushButton:pressed {{
    background: {surface_1};
}}
QPushButton:disabled {{
    color: {text_muted};
    background: {surface_1};
    border-color: {hairline};
}}
QPushButton:focus {{
    border-color: {accent};
}}
QPushButton#primaryButton, QPushButton#agentRun, QPushButton#miniAiSend,
QPushButton#historyNew {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {accent_hover}, stop:1 {accent});
    color: {on_accent};
    border: 0;
    border-radius: {radius_sm};
    font-weight: 700;
    padding: 8px 16px;
}}
QPushButton#primaryButton:hover, QPushButton#agentRun:hover,
QPushButton#miniAiSend:hover, QPushButton#historyNew:hover {{
    background: {accent_hover};
}}
QPushButton#primaryButton:pressed, QPushButton#agentRun:pressed,
QPushButton#miniAiSend:pressed, QPushButton#historyNew:pressed {{
    background: {accent_pressed};
}}
QPushButton#secondaryButton {{
    background: {surface_2};
    border: 1px solid {hairline_strong};
    border-radius: {radius_sm};
    color: {text_primary};
}}
QPushButton#ghostButton, QPushButton#miniAiGhost, QPushButton#chatClearButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {radius_sm};
    color: {text_secondary};
}}
QPushButton#ghostButton:hover, QPushButton#miniAiGhost:hover,
QPushButton#chatClearButton:hover {{
    background: {surface_2};
    border-color: {hairline};
    color: {text_primary};
}}
QPushButton#dangerButton {{
    background: transparent;
    border: 1px solid rgba(255, 123, 114, 90);
    color: {danger};
}}
QPushButton#dangerButton:hover {{
    background: rgba(255, 123, 114, 30);
}}
QPushButton#modePill {{
    background: transparent;
    border: 1px solid {hairline};
    border-radius: {radius_pill};
    color: {text_secondary};
    padding: 3px 10px;
    min-height: 0;
    max-height: 24px;
    font-size: 11px;
}}
QPushButton#modePill:checked {{
    background: {accent_soft};
    border-color: {accent};
    color: {accent};
}}
QPushButton#mediaButton {{
    background: {surface_2};
    border: 1px solid {hairline};
    border-radius: {radius_pill};
}}
QPushButton#mediaButton:hover {{
    background: {surface_3};
}}
QPushButton#mediaPlayButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {accent_hover}, stop:1 {accent});
    border: 0;
    border-radius: 24px;
    padding: 0;
}}
QPushButton#mediaPlayButton:hover {{
    background: {accent_hover};
}}

/* ---------- cards and labels ---------- */
/* The card paints its own surface and shadow (_ShadowCard): keep QSS free of
   a second border so the cards never show double contours. */
QScrollArea#dashboardScroll, QWidget#dashboardGridHost {{
    background: transparent;
    border: 0;
}}
QFrame#dashboardCard {{
    background: transparent;
    border: 0;
}}
QLabel#dashboardCardTitle {{
    color: {text_secondary};
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.2px;
}}
QLabel#dashboardCardNote {{
    color: {text_muted};
    font-size: {font_caption};
}}
QLabel#dashboardGreeting {{
    color: {text_primary};
    font-size: {font_screen};
    font-weight: 750;
}}
QLabel#sectionTitle {{
    color: {text_primary};
    font-size: {font_title};
    font-weight: 700;
}}
QLabel#secondaryText {{
    color: {text_secondary};
    font-size: {font_caption};
}}
QLabel#mutedText {{
    color: {text_muted};
    font-size: {font_caption};
}}
QLabel#lastReplyText {{
    color: {text_primary};
    font-size: {font_body};
}}
QLabel#lastReplyTime {{
    color: {text_muted};
    font-size: {font_caption};
}}
QLabel#lastReplyHint {{
    color: {accent};
    font-size: {font_caption};
    font-weight: 700;
}}
QFrame#voicesEmpty {{
    background: {surface_1};
    border: 1px dashed {hairline_strong};
    border-radius: {radius_md};
}}
QFrame#studioPanel {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
}}
QFrame#studioFooter {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
}}
QGroupBox#scenarioCard {{
    background: transparent;
    border: 0;
    border-top: 1px solid {hairline};
    border-radius: 0;
    margin-top: 10px;
    padding-top: 12px;
    color: {text_secondary};
    font-size: {font_caption};
    font-weight: 700;
}}
QGroupBox#scenarioCard::title {{
    subcontrol-origin: margin;
    left: 0;
    padding: 0 4px;
    color: {text_muted};
}}
QListWidget#scenarioList::item {{
    border-radius: {radius_sm};
    padding: 8px 10px;
    color: {text_secondary};
}}
QListWidget#scenarioList::item:hover {{ background: {surface_2}; color: {text_primary}; }}
QListWidget#scenarioList::item:selected {{ background: {surface_3}; color: {text_primary}; }}
QFrame#profilePanel, QFrame#capabilitiesPanel {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
}}

/* ---------- inputs ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QListWidget, QSpinBox {{
    background: {surface_1};
    color: {text_primary};
    border: 1px solid {hairline};
    border-radius: {radius_md};
    padding: 8px 12px;
    selection-background-color: {accent};
    selection-color: {on_accent};
}}
QLineEdit:hover, QTextEdit:hover, QComboBox:hover {{
    border-color: {hairline_strong};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QListWidget:focus {{
    border-color: {accent};
}}
QComboBox::drop-down {{ border: 0; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {surface_2};
    color: {text_primary};
    border: 1px solid {hairline_strong};
    border-radius: {radius_sm};
    selection-background-color: {surface_3};
    padding: 4px;
}}
QCheckBox {{ color: {text_secondary}; spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border-radius: 5px;
    border: 1px solid {hairline_strong};
    background: {surface_1};
}}
QCheckBox::indicator:checked {{
    background: {accent};
    border-color: {accent};
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: {surface_3};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {accent};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {text_primary};
    width: 14px; height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {surface_3};
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: {surface_hover}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- tabs ---------- */
QTabWidget::pane {{
    border: 1px solid {hairline};
    border-radius: {radius_md};
    background: {surface_1};
    top: -1px;
}}
QListWidget#settingsSidebar {{
    background: transparent;
    border: 0;
    outline: 0;
    font-size: 12px;
}}
QListWidget#settingsSidebar::item {{
    background: transparent;
    border-radius: {radius_sm};
    color: {text_secondary};
    padding: 8px 12px;
    margin: 2px 0;
}}
QListWidget#settingsSidebar::item:hover {{
    background: {surface_2};
    color: {text_primary};
}}
QListWidget#settingsSidebar::item:selected {{
    background: {surface_3};
    color: {text_primary};
}}
QLineEdit#settingsSearch {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_pill};
    padding: 6px 12px;
    font-size: 12px;
}}
QLineEdit#settingsSearch:focus {{
    border-color: {accent};
}}
QTabBar::tab {{
    background: transparent;
    color: {text_secondary};
    border: 0;
    border-radius: {radius_sm};
    padding: 7px 13px;
    margin: 2px;
    font-size: 12px;
    font-weight: 600;
}}
QTabBar::tab:hover {{ background: {surface_2}; color: {text_primary}; }}
QTabBar::tab:selected {{
    background: {surface_3};
    color: {text_primary};
}}

/* ---------- chat ---------- */
QScrollArea#chatTranscript {{ background: transparent; border: 0; }}
QWidget#chatTranscriptBody, QWidget#chatTranscriptColumn, QWidget#chatMessageRow,
QWidget#chatColumn, QWidget#chatQuickCommands, QWidget#chatQuickCommandsBody {{
    background: transparent;
    border: 0;
}}
QFrame#chatBubbleUser {{
    background: {accent};
    border: 0;
    border-radius: {radius_md};
}}
QFrame#chatBubbleAssistant {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
}}
QFrame#chatEventPill {{
    background: {surface_2};
    border: 1px solid {hairline};
    border-radius: {radius_pill};
}}
QLabel#chatTextSystem {{
    color: {text_muted};
    font-size: {font_caption};
}}
QLabel#chatTimestamp {{
    color: {text_muted};
    font-size: 10px;
}}
QLabel#chatModeCaption {{
    color: {text_muted};
    font-size: 10px;
    font-weight: 600;
}}
QFrame#chatBubbleSystem, QFrame#chatBubbleMeta {{
    background: transparent;
    border: 0;
}}
QFrame#chatBubbleError {{
    background: rgba(255, 123, 114, 26);
    border: 1px solid rgba(255, 123, 114, 70);
    border-radius: {radius_md};
}}
QLabel#chatTextUser {{ color: {on_accent}; font-size: {font_emphasis}; }}
QLabel#chatTextAssistant, QLabel#chatTextSystem, QLabel#chatTextMeta {{ color: {text_primary}; }}
QLabel#chatTextError {{ color: {danger}; }}
QLabel#chatTyping {{ color: {text_secondary}; font-size: {font_caption}; }}
QTextEdit#chatComposer {{
    background: {surface_1};
    color: {text_primary};
    border: 1px solid {hairline};
    border-radius: {radius_lg};
    padding: 10px 16px;
    font-size: {font_emphasis};
}}
QTextEdit#chatComposer:focus {{
    border-color: {accent};
}}
QPushButton#chatQuickCommand {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_pill};
    color: {text_secondary};
    font-size: 11px;
    font-weight: 600;
    padding: 5px 11px;
}}
QPushButton#chatQuickCommand:hover {{
    background: {surface_3};
    color: {text_primary};
}}
QLabel#chatGreetingTitle, QLabel#chatGreetingSubtitle {{ color: {text_secondary}; }}

/* ---------- HUD status ---------- */
QWidget#chatStatusBar {{ background: transparent; }}
QLabel#chatStatusText {{ color: {text_secondary}; font-size: {font_caption}; font-weight: 600; }}

/* ---------- dashboard details ---------- */
QLabel#weatherCondition {{ color: {text_primary}; font-size: {font_emphasis}; font-weight: 600; }}
QLabel#weatherTemperature {{ color: {text_primary}; font-size: 34px; font-weight: 750; }}
QLabel#weatherForecastChip {{
    background: {surface_2};
    border: 1px solid {hairline};
    border-radius: {radius_sm};
    color: {text_secondary};
    font-size: 11px;
    padding: 2px 8px;
}}
QLabel#mediaTrack {{ color: {text_primary}; font-size: {font_body}; font-weight: 650; }}
QLabel#mediaArtist {{ color: {text_secondary}; font-size: {font_caption}; }}
QLabel#mediaTime {{ color: {text_muted}; font-size: 10px; font-weight: 600; }}

/* ---------- companion cards ---------- */
QWidget#companionCards {{ background: transparent; }}
QToolButton#companionCard {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
    color: {text_secondary};
    font-size: 10px;
    font-weight: 600;
    padding: 6px 4px;
}}
QToolButton#companionCard:hover {{ background: {surface_2}; color: {text_primary}; }}
QToolButton#companionCard:checked {{
    border: 1px solid {accent};
    color: {text_primary};
    background: {accent_soft};
}}

/* ---------- dialogs (palette, history, mini, agent) ---------- */
QDialog#commandPalette, QDialog#chatHistoryDialog, QWidget#miniAiWindow,
QDialog#agentPanel {{
    background: {backdrop};
    border: 1px solid {hairline_strong};
    border-radius: {radius_lg};
}}
QLineEdit#paletteInput {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
    padding: 10px 14px;
    font-size: {font_emphasis};
}}
QLineEdit#paletteInput:focus {{ border-color: {accent}; }}
QListWidget#paletteList {{
    background: transparent;
    border: 0;
    font-size: {font_body};
}}
QListWidget#paletteList::item {{
    padding: 9px 10px;
    border-radius: {radius_sm};
    color: {text_secondary};
}}
QListWidget#paletteList::item:selected {{
    background: {surface_3};
    color: {text_primary};
}}
QLabel#paletteHint, QLabel#agentHint, QLabel#miniAiHint {{ color: {text_muted}; font-size: {font_caption}; }}
QLabel#historySection {{ color: {text_muted}; font-size: 10px; font-weight: 700; letter-spacing: 0.8px; }}
QPushButton#historyEntry {{
    background: transparent;
    border: 0;
    border-radius: {radius_sm};
    color: {text_secondary};
    text-align: left;
    padding: 8px 10px;
    font-size: {font_body};
}}
QPushButton#historyEntry:hover {{ background: {surface_2}; color: {text_primary}; }}
QPushButton#historyEntry:checked {{
    background: {surface_3};
    color: {text_primary};
    border-left: 3px solid {accent};
}}
QLabel#miniAiBrand {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {accent}, stop:1 {accent_pressed});
    color: {on_accent};
    border-radius: 9px;
    font-size: 13px;
    font-weight: 800;
}}
QLabel#miniAiTitle, QLabel#agentTitle {{ color: {text_primary}; font-size: {font_emphasis}; font-weight: 700; }}
QLabel#miniAiStatus {{ color: {text_muted}; font-size: 10px; font-weight: 600; }}
QTextEdit#miniAiFeed, QTextEdit#agentLog {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
    font-size: {font_body};
    padding: 10px;
}}
QLineEdit#miniAiInput, QLineEdit#agentGoal {{
    background: {surface_1};
    border: 1px solid {hairline};
    border-radius: {radius_md};
    padding: 9px 13px;
}}
QLineEdit#miniAiInput:focus, QLineEdit#agentGoal:focus {{ border-color: {accent}; }}

/* ---------- misc ---------- */
QToolTip {{
    background: {surface_2};
    color: {text_primary};
    border: 1px solid {hairline_strong};
    border-radius: {radius_sm};
    padding: 6px 8px;
}}
QLabel#chatToastText, QFrame#chatToast {{
    background: {surface_2};
    border: 1px solid {hairline};
    border-radius: {radius_md};
    color: {text_primary};
}}
"""


def build_stylesheet(palette: Palette | None = None) -> str:
    theme = palette or active_theme()
    values = theme.as_dict()
    for key in ("radius_sm", "radius_md", "radius_lg"):
        values[key] = str(values[key])
    return STYLESHEET.format_map(values)


def apply(app, palette: Palette | None = None) -> str:
    sheet = build_stylesheet(palette)
    app.setStyleSheet(sheet)
    return sheet


def reload_theme(base: Path | None = None) -> Palette:
    name = load_theme(base)
    return set_active_theme(name)


def theme_by_name(name: str) -> Palette:
    return THEMES.get(name, MIDNIGHT)


def preview_theme(name: str) -> Palette:
    """Return a theme without changing the active one."""
    return theme_by_name(name)


def with_accent(palette: Palette, accent: str) -> Palette:
    return replace(palette, accent=accent)
