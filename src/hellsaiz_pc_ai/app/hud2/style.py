"""HUD 3 stylesheet: one sheet generated from the token file.

Covers both the new HUD modules and the legacy object names still used by older
screens, so the whole app switches to the new language at once.
"""

from __future__ import annotations

from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T

SHEET = """
* {{ outline: 0; }}
QWidget {{
    color: {text};
    font-family: {font_family};
    font-size: {fs_body};
    selection-background-color: {accent};
    selection-color: {on_accent};
}}
QMainWindow, QWidget#appRoot, QWidget#hudShell, QStackedWidget {{
    background: {ground};
}}
QWidget#appShell, QWidget#contentFrame, QWidget#wallpaperLayer, QWidget#dashboardGridHost,
QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollArea {{ border: 0; }}
QFrame {{ border: 0; }}

/* ---------------------------------------------------------------- window chrome */
QWidget#windowTitleBar {{
    background: {ground};
    border-bottom: 1px solid {hairline};
}}
QLabel#windowTitleBarLabel {{
    color: {text_muted};
    font-size: {fs_micro};
    font-weight: 600;
    letter-spacing: 0.4px;
}}
QPushButton#windowMinButton, QPushButton#windowMaxButton, QPushButton#windowCloseButton {{
    background: transparent;
    border: 0;
    border-radius: {r_xs};
    color: {text_muted};
    font-size: 12px;
    min-width: 30px;
    min-height: 22px;
}}
QPushButton#windowMinButton:hover, QPushButton#windowMaxButton:hover {{
    background: {surface_high};
    color: {text};
}}
QPushButton#windowCloseButton:hover {{ background: {danger}; color: #1A0A0A; }}

/* ---------------------------------------------------------------- shell */
QFrame#hudRail {{
    background: {ground};
    border-right: 1px solid {hairline};
}}
QFrame#hudSidebar {{
    background: {ground};
    border-right: 1px solid {hairline};
}}
QWidget#hudHeader {{
    background: {ground};
    border-bottom: 1px solid {hairline};
}}
QWidget#hudStatusBar {{
    background: {ground};
    border-top: 1px solid {hairline};
}}
QPushButton#hudBrandMark {{
    background: {accent};
    color: {on_accent};
    border: 0;
    border-radius: {r_md};
    font-size: 17px;
    font-weight: 800;
    padding: 0;
}}
QPushButton#hudBrandMark:hover {{ background: #A9E1FF; }}
QLabel#hudPageTitle {{
    color: {text};
    font-size: {fs_title};
    font-weight: 700;
    letter-spacing: -0.2px;
}}
QLabel#hudPageSubtitle {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#hudStatusText {{ color: {text_soft}; font-size: {fs_caption}; }}
QLabel#hudStatusMuted {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#hudKeyHint {{
    color: {text_muted};
    background: {surface};
    border: 1px solid {hairline};
    border-radius: {r_xs};
    padding: 2px 6px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: {fs_micro};
    font-weight: 700;
}}
QToolButton#hudRailButton {{ background: transparent; border: 0; border-radius: {r_md}; }}
QPushButton#hudSidebarItem {{
    background: transparent;
    border: 0;
    border-radius: {r_sm};
    color: {text_soft};
    text-align: left;
    padding: 0 10px;
    font-size: {fs_body};
    font-weight: 500;
}}
QPushButton#hudSidebarItem:hover {{ color: {text}; }}
QPushButton#hudSidebarItem:checked {{ color: {text}; font-weight: 600; }}

/* ---------------------------------------------------------------- buttons */
QPushButton {{
    background: {surface};
    color: {text};
    border: 1px solid {hairline};
    border-radius: {r_sm};
    padding: 6px 12px;
    min-height: 18px;
    font-size: {fs_caption};
    font-weight: 600;
}}
QPushButton:hover {{ background: {surface_high}; border-color: {hairline_strong}; }}
QPushButton:pressed {{ background: {surface}; }}
QPushButton:disabled {{ color: {text_muted}; background: transparent; border-color: {hairline}; }}
QPushButton:focus {{ border-color: {accent_line}; }}
QPushButton#hudPrimaryButton {{
    background: {accent};
    color: {on_accent};
    border: 0;
    border-radius: {r_sm};
    font-weight: 700;
}}
QPushButton#hudPrimaryButton:hover {{ background: #A9E1FF; }}
QPushButton#hudPrimaryButton:pressed {{ background: #74C0EA; }}
QPushButton#hudGhostButton {{
    background: transparent;
    color: {text_soft};
    border: 1px solid transparent;
}}
QPushButton#hudGhostButton:hover {{ background: {surface}; color: {text}; }}
QToolButton#hudIconButton {{ background: transparent; border: 0; border-radius: {r_xs}; }}
QToolButton#hudIconButton:hover {{ background: {surface_high}; }}
QPushButton#hudActionRow {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    color: {text_soft};
    text-align: left;
    padding: 0 10px;
    min-height: 34px;
    max-height: 34px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#hudActionRow:hover {{
    background: {glass};
    border-color: {hairline};
    color: {text};
}}
QPushButton#hudChip {{
    background: {glass};
    border: 1px solid {hairline};
    border-radius: 15px;
    color: {text_soft};
    padding: 0 14px;
    min-height: 30px;
    max-height: 30px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#hudChip:hover {{
    background: {glass_strong};
    color: {text};
    border-color: {hairline_strong};
}}
QPushButton#hudChip:checked {{ background: {accent_soft}; border-color: {accent_line}; color: {accent}; }}
QPushButton#hudModePill {{
    background: transparent;
    border: 1px solid {hairline};
    border-radius: 14px;
    color: {text_soft};
    padding: 0 12px;
    min-height: 28px;
    max-height: 28px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#hudModePill:hover {{ background: {glass}; color: {text}; border-color: {hairline_strong}; }}
QPushButton#hudModePill:checked {{
    background: {accent_soft};
    border-color: {accent_line};
    color: {accent};
}}
QPushButton#hudModePill:disabled {{ color: {text_muted}; border-color: {hairline}; }}
QPushButton#navPill {{
    background: transparent;
    color: {text_soft};
    border: 0;
    border-radius: {r_sm};
    padding: 5px 10px;
    font-size: {fs_caption};
    font-weight: 600;
}}
QPushButton#navPill:hover {{ background: {surface}; color: {text}; }}
QPushButton#navPill:checked {{ background: {surface_high}; color: {text}; }}
QPushButton#modePill {{
    background: transparent;
    border: 1px solid {hairline};
    border-radius: {r_md};
    color: {text_muted};
    padding: 2px 9px;
    max-height: 22px;
    font-size: {fs_micro};
    font-weight: 600;
}}
QPushButton#modePill:checked {{ color: {accent}; border-color: {accent_line}; background: {accent_soft}; }}
QPushButton#mediaButton {{ background: {surface}; border: 1px solid {hairline}; border-radius: 999px; }}
QPushButton#mediaButton:hover {{ background: {surface_high}; }}
QPushButton#mediaPlayButton {{
    background: {accent}; border: 0; border-radius: 20px; padding: 0;
}}

/* ---------------------------------------------------------------- surfaces */
QFrame#hudCard {{
    background: transparent;
    border: 0;
}}
QFrame#dashboardCard, QFrame#card, QFrame#studioPanel, QFrame#studioFooter,
QFrame#profilePanel, QFrame#capabilitiesPanel, QFrame#errorNotice, QFrame#chatToast {{
    background: {glass};
    border: 1px solid {hairline};
    border-radius: {r_lg};
}}
QFrame#hudCommandBar {{ background: transparent; }}
QFrame#hudComposer {{
    background: {glass_strong};
    border: 1px solid {hairline};
    border-radius: {r_lg};
}}
QFrame#hudComposer:focus-within {{ border-color: {accent_line}; }}
QTextEdit#chatComposer {{ background: transparent; border: 0; padding: 6px 8px; }}

QLineEdit#hudCommandInput {{
    background: transparent;
    border: 0;
    color: {text};
    font-size: {fs_lead};
    padding: 0 4px;
}}
QLabel#hud-section {{ color: {text}; font-size: {fs_title}; font-weight: 700; }}
QLabel#hud-cardTitle {{ color: {text}; font-size: {fs_body}; font-weight: 650; }}
QLabel#hud-body {{ color: {text_soft}; font-size: {fs_body}; }}
QLabel#hud-caption {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#hud-micro {{ color: {text_muted}; font-size: {fs_micro}; }}
QLabel#hud-display {{ color: {text}; font-size: {fs_display}; font-weight: 750; letter-spacing: -0.6px; }}
QFrame#hudHairline {{ background: {hairline}; border: 0; max-height: 1px; }}

/* legacy dashboard labels keep their names, new colours */
QLabel#dashboardGreeting {{ color: {text}; font-size: {fs_display}; font-weight: 750; letter-spacing: -0.6px; }}
QLabel#dashboardCardTitle {{ color: {text_soft}; font-size: {fs_caption}; font-weight: 650; }}
QLabel#dashboardCardNote {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#sectionTitle {{ color: {text}; font-size: {fs_title}; font-weight: 700; }}
QLabel#secondaryText, QLabel#mutedText {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#lastReplyText {{ color: {text}; }}
QLabel#lastReplyTime {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#lastReplyHint {{ color: {accent}; font-size: {fs_caption}; font-weight: 650; }}
QLabel#weatherCondition {{ color: {text_soft}; font-size: {fs_body}; }}
QLabel#weatherTemperature {{ color: {text}; font-size: 32px; font-weight: 700; }}
QLabel#weatherForecastChip {{
    background: {surface_high};
    border: 1px solid {hairline};
    border-radius: {r_xs};
    color: {text_soft};
    font-size: {fs_micro};
    padding: 1px 7px;
}}
QLabel#mediaTrack {{ color: {text}; font-size: {fs_body}; font-weight: 650; }}
QLabel#mediaArtist {{ color: {text_soft}; font-size: {fs_caption}; }}
QLabel#mediaTime {{ color: {text_muted}; font-size: {fs_micro}; }}

/* ---------------------------------------------------------------- inputs */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QListWidget, QSpinBox, QAbstractSpinBox {{
    background: {surface};
    color: {text};
    border: 1px solid {hairline};
    border-radius: {r_sm};
    padding: 7px 10px;
    font-size: {fs_body};
}}
QLineEdit:hover, QTextEdit:hover, QComboBox:hover {{ border-color: {hairline_strong}; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QListWidget:focus {{
    border-color: {accent_line};
}}
QComboBox::drop-down {{ border: 0; width: 20px; }}
QComboBox QAbstractItemView {{
    background: {surface_high};
    border: 1px solid {hairline_strong};
    border-radius: {r_sm};
    selection-background-color: {surface_hover};
    padding: 4px;
}}
QCheckBox {{ color: {text_soft}; spacing: 8px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px; border-radius: 4px;
    border: 1px solid {hairline_strong}; background: {surface};
}}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QSlider::groove:horizontal {{ height: 3px; background: {surface_high}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {text}; width: 12px; height: 12px; margin: -5px 0; border-radius: 6px;
}}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {hairline_strong}; border-radius: 4px; min-height: 26px; }}
QScrollBar::handle:vertical:hover {{ background: rgba(255, 255, 255, 74); }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------------------------------------------------------------- tabs */
QTabWidget::pane {{ border: 1px solid {hairline}; border-radius: {r_md}; background: {surface}; top: -1px; }}
QTabBar::tab {{
    background: transparent; color: {text_muted}; border: 0;
    border-radius: {r_xs}; padding: 6px 11px; margin: 2px;
    font-size: {fs_caption}; font-weight: 600;
}}
QTabBar::tab:hover {{ color: {text}; background: {surface}; }}
QTabBar::tab:selected {{ color: {text}; background: {surface_high}; }}

/* ---------------------------------------------------------------- chat */
QFrame#chatBubbleUser {{ background: {accent}; border: 0; border-radius: {r_md}; }}
QFrame#chatBubbleAssistant {{ background: {surface}; border: 1px solid {hairline}; border-radius: {r_md}; }}
QFrame#chatBubbleSystem, QFrame#chatBubbleMeta {{ background: transparent; border: 0; }}
QFrame#chatBubbleError {{ background: rgba(255, 138, 128, 26); border: 1px solid rgba(255, 138, 128, 70); border-radius: {r_md}; }}
QFrame#chatEventPill {{ background: {surface}; border: 1px solid {hairline}; border-radius: 999px; }}
QLabel#chatTextUser {{ color: {on_accent}; font-size: {fs_lead}; }}
QLabel#chatTextAssistant, QLabel#chatTextSystem, QLabel#chatTextMeta {{ color: {text}; }}
QLabel#chatTextError {{ color: {danger}; }}
QLabel#chatTimestamp {{ color: {text_muted}; font-size: {fs_micro}; }}
QLabel#chatTyping {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#chatModeCaption {{ color: {text_muted}; font-size: {fs_micro}; font-weight: 600; }}
QTextEdit#chatComposer {{
    background: {surface};
    color: {text};
    border: 1px solid {hairline};
    border-radius: {r_lg};
    padding: 10px 14px;
    font-size: {fs_lead};
}}
QTextEdit#chatComposer:focus {{ border-color: {accent_line}; }}
QPushButton#chatQuickCommand {{
    background: transparent;
    border: 1px solid {hairline};
    border-radius: 999px;
    color: {text_soft};
    padding: 4px 11px;
    font-size: {fs_caption};
    font-weight: 600;
}}
QPushButton#chatQuickCommand:hover {{ background: {surface}; color: {text}; }}
QWidget#chatStatusBar {{ background: transparent; }}
QLabel#chatStatusText {{ color: {text_soft}; font-size: {fs_caption}; font-weight: 600; }}
QScrollArea#chatTranscript {{ background: transparent; border: 0; }}
QWidget#chatTranscriptBody, QWidget#chatTranscriptColumn, QWidget#chatMessageRow,
QWidget#chatColumn, QWidget#chatQuickCommands, QWidget#chatQuickCommandsBody {{ background: transparent; border: 0; }}

/* ---------------------------------------------------------------- dialogs */
QDialog#commandPalette, QDialog#chatHistoryDialog, QWidget#miniAiWindow, QDialog#agentPanel {{
    background: {chrome};
    border: 1px solid {hairline_strong};
    border-radius: {r_lg};
}}
QLineEdit#paletteInput {{
    background: {surface};
    border: 1px solid {hairline};
    border-radius: {r_md};
    padding: 9px 13px;
    font-size: {fs_lead};
}}
QLineEdit#paletteInput:focus {{ border-color: {accent_line}; }}
QListWidget#paletteList {{ background: transparent; border: 0; }}
QListWidget#paletteList::item {{ padding: 8px 10px; border-radius: {r_sm}; color: {text_soft}; }}
QListWidget#paletteList::item:selected {{ background: {surface_high}; color: {text}; }}
QLabel#paletteHint, QLabel#agentHint, QLabel#miniAiHint {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#historySection {{ color: {text_muted}; font-size: {fs_micro}; font-weight: 700; letter-spacing: 0.8px; }}
QPushButton#historyEntry {{
    background: transparent; border: 0; border-radius: {r_sm};
    color: {text_soft}; text-align: left; padding: 7px 10px; font-size: {fs_body};
}}
QPushButton#historyEntry:hover {{ background: {surface}; color: {text}; }}
QPushButton#historyEntry:checked {{ background: {surface_high}; color: {text}; border-left: 2px solid {accent}; }}
QPushButton#historyNew {{
    background: {accent}; color: {on_accent}; border: 0; border-radius: {r_sm};
    padding: 6px 12px; font-size: {fs_caption}; font-weight: 700;
}}
QLabel#miniAiBrand {{
    background: {accent}; color: {on_accent}; border-radius: {r_sm};
    font-size: 13px; font-weight: 800;
}}
QLabel#miniAiTitle, QLabel#agentTitle {{ color: {text}; font-size: {fs_lead}; font-weight: 700; }}
QLabel#miniAiStatus {{ color: {text_muted}; font-size: {fs_micro}; font-weight: 600; }}
QTextEdit#miniAiFeed, QTextEdit#agentLog {{
    background: {surface}; border: 1px solid {hairline}; border-radius: {r_md};
    font-size: {fs_body}; padding: 9px;
}}
QLineEdit#miniAiInput, QLineEdit#agentGoal {{
    background: {surface}; border: 1px solid {hairline}; border-radius: {r_md}; padding: 8px 12px;
}}
QLineEdit#miniAiInput:focus, QLineEdit#agentGoal:focus {{ border-color: {accent_line}; }}
QPushButton#agentRun, QPushButton#miniAiSend {{
    background: {accent}; color: {on_accent}; border: 0; border-radius: {r_sm};
    padding: 7px 14px; font-size: {fs_caption}; font-weight: 700;
}}

/* ---------------------------------------------------------------- settings / studio */
QListWidget#settingsSidebar {{ background: transparent; border: 0; outline: 0; font-size: {fs_body}; }}
QListWidget#settingsSidebar::item {{
    border-radius: {r_sm}; color: {text_soft}; padding: 7px 10px; margin: 1px 0;
}}
QListWidget#settingsSidebar::item:hover {{ background: {surface}; color: {text}; }}
QListWidget#settingsSidebar::item:selected {{ background: {surface_high}; color: {text}; }}
QLineEdit#settingsSearch {{ border-radius: 999px; padding: 5px 12px; font-size: {fs_caption}; }}
QListWidget#scenarioList {{ background: transparent; border: 0; outline: 0; }}
QListWidget#scenarioList::item {{
    background: transparent;
    border-radius: {r_sm};
    padding: 8px 10px;
    margin: 1px 0;
    color: {text_soft};
    font-size: {fs_body};
}}
QListWidget#scenarioList::item:hover {{ background: {glass}; color: {text}; }}
QListWidget#scenarioList::item:selected {{ background: {glass_strong}; color: {text}; }}
QListWidget#scenarioList::item:hover {{ background: {surface}; color: {text}; }}
QListWidget#scenarioList::item:selected {{ background: {surface_high}; color: {text}; }}
QGroupBox#scenarioCard {{
    background: transparent; border: 0; border-top: 1px solid {hairline};
    margin-top: 8px; padding-top: 10px;
    color: {text_muted}; font-size: {fs_caption}; font-weight: 700;
}}
QGroupBox#scenarioCard::title {{ subcontrol-origin: margin; left: 0; padding: 0 4px; color: {text_muted}; }}
QToolButton#companionCard {{
    background: {surface}; border: 1px solid {hairline}; border-radius: {r_md};
    color: {text_soft}; font-size: {fs_micro}; padding: 5px 3px;
}}
QToolButton#companionCard:hover {{ background: {surface_high}; color: {text}; }}
QToolButton#companionCard:checked {{ border-color: {accent_line}; background: {accent_soft}; color: {text}; }}
QFrame#voicesEmpty {{ background: {surface}; border: 1px dashed {hairline_strong}; border-radius: {r_md}; }}

QLabel#miniBrand {{
    background: {accent};
    color: {on_accent};
    border-radius: {r_sm};
    font-size: 15px;
    font-weight: 800;
}}
QLabel#miniTitle {{ color: {text}; font-size: {fs_lead}; font-weight: 700; }}
QLabel#miniStatus {{ color: {text_muted}; font-size: {fs_micro}; font-weight: 600; }}
QScrollArea#miniFeedScroll {{ background: transparent; border: 0; }}
QWidget#miniFeedHost {{ background: transparent; }}
QLabel#miniBubbleText {{ color: {text}; font-size: {fs_body}; }}
QLabel#miniBubbleUserText {{ color: {on_accent}; font-size: {fs_body}; }}
QFrame#miniComposer {{
    background: rgba(255, 255, 255, 16);
    border: 1px solid {hairline};
    border-radius: {r_lg};
}}
QLineEdit#miniInput {{
    background: transparent;
    border: 0;
    color: {text};
    font-size: {fs_body};
    padding: 0;
}}

QLabel#miniGreeting {{ color: {text}; font-size: 20px; font-weight: 700; }}
QLabel#miniGreetingHint {{ color: {text_muted}; font-size: {fs_caption}; }}
QPushButton#hudSuggestion {{
    background: {glass};
    border: 1px solid {hairline};
    border-radius: {r_md};
    color: {text_soft};
    text-align: left;
    padding: 0 14px;
    font-size: {fs_body};
    font-weight: 600;
}}
QPushButton#hudSuggestion:hover {{ background: {glass_strong}; color: {text}; }}

/* ---------------------------------------------------------------- legacy screens */
/* Older screens name their widgets after the pre-HUD design (primaryButton,
   secondaryText, scenarioCard…). The names stay, the tokens change: one sheet
   still decides what the whole app looks like. */
QDialog {{
    background: {chrome};
    color: {text};
}}
QLabel#pageTitle, QLabel#hud-screen-title {{
    color: {text};
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.3px;
}}
QLabel#hud-subhead {{
    color: {text_soft};
    font-size: {fs_body};
    font-weight: 600;
}}
QLabel#hud-help {{
    color: {text_muted};
    font-size: {fs_body};
}}
QLabel#sectionEyebrow {{
    color: {text_muted};
    font-size: {fs_caption};
    font-weight: 700;
    letter-spacing: 0.8px;
}}
QLabel#scenarioStatus {{ color: {text_muted}; font-size: {fs_caption}; }}
QLabel#scenarioCardTitle {{ color: {text}; font-size: {fs_body}; font-weight: 600; }}
QLabel#warningText {{ color: {warn}; font-size: {fs_caption}; }}
QLabel#errorNoticeText {{ color: {warn}; font-size: {fs_body}; }}
QPushButton#primaryButton {{
    background: {accent};
    color: {on_accent};
    border: 0;
    border-radius: {r_sm};
    padding: 7px 14px;
    font-size: {fs_caption};
    font-weight: 700;
}}
QPushButton#primaryButton:hover {{ background: #A9E1FF; }}
QPushButton#primaryButton:pressed {{ background: #74C0EA; }}
QPushButton#secondaryButton {{
    background: {surface};
    border: 1px solid {hairline_strong};
    color: {text};
}}
QPushButton#ghostButton {{
    background: transparent;
    border: 1px solid transparent;
    color: {text_soft};
}}
QPushButton#ghostButton:hover {{ background: {surface}; color: {text}; }}
QPushButton#dangerButton {{
    background: transparent;
    border: 1px solid rgba(255, 142, 134, 90);
    color: {danger};
}}
QPushButton#dangerButton:hover {{ background: rgba(255, 142, 134, 26); }}
QPushButton#toolbarButton {{
    background: transparent;
    border: 1px solid {hairline};
    border-radius: {r_xs};
    color: {text_soft};
    padding: 2px 8px;
    min-height: 22px;
    font-size: {fs_caption};
    font-weight: 600;
}}
QPushButton#toolbarButton:hover {{ background: {surface}; color: {text}; }}
QToolButton#collapsibleHeader {{
    background: {surface};
    border: 1px solid {hairline};
    border-radius: {r_sm};
    color: {text_soft};
    padding: 7px 10px;
    text-align: left;
    font-size: {fs_body};
    font-weight: 600;
}}
QToolButton#collapsibleHeader:hover {{ background: {surface_high}; color: {text}; }}
QFrame#scenarioActionCard, QFrame#scenarioBranchCard {{
    background: {glass};
    border: 1px solid {hairline};
    border-radius: {r_md};
}}
QGroupBox#scenarioBranchCard {{
    background: {surface};
    border: 1px solid {hairline};
    border-radius: {r_md};
    margin-top: 10px;
    padding: 10px 12px 12px 12px;
    color: {text_soft};
    font-size: {fs_caption};
    font-weight: 600;
}}
QGroupBox#scenarioBranchCard::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    color: {text_soft};
}}
QSplitter::handle {{ background: {hairline}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QListWidget#voiceLibraryList {{
    background: {surface};
    border: 1px solid {hairline};
    border-radius: {r_md};
    padding: 4px;
}}
QListWidget#voiceLibraryList::item {{ padding: 7px 8px; border-radius: {r_xs}; color: {text_soft}; }}
QListWidget#voiceLibraryList::item:selected {{ background: {surface_high}; color: {text}; }}

/* ---------------------------------------------------------------- plugins / skills */
QFrame#hudPluginRow {{
    background: {glass};
    border: 1px solid {hairline};
    border-radius: {r_sm};
}}
QFrame#skillCard {{
    background: {glass};
    border: 1px solid {hairline};
    border-radius: {r_lg};
}}
QLabel#skillCardTitle {{ color: {text}; font-size: {fs_lead}; font-weight: 650; }}
QLabel#skillCardNote {{ color: {text_soft}; font-size: {fs_body}; }}

/* ---------------------------------------------------------------- focus */
QToolButton#hudRailButton:focus, QToolButton#hudIconButton:focus,
QPushButton#hudSidebarItem:focus, QPushButton#toolbarButton:focus,
QToolButton#collapsibleHeader:focus {{
    border: 1px solid {accent_line};
}}
QCheckBox::indicator:focus {{ border: 2px solid {accent}; }}
QListWidget#settingsSidebar:focus {{ border: 1px solid {accent_line}; border-radius: {r_sm}; }}
QListWidget#scenarioList:focus {{ border: 1px solid {accent_line}; border-radius: {r_sm}; }}
QComboBox:focus, QPushButton#secondaryButton:focus, QPushButton#ghostButton:focus,
QPushButton#dangerButton:focus {{
    border-color: {accent_line};
}}
QPushButton#primaryButton:focus {{ border: 1px solid rgba(2, 16, 24, 140); }}

/* ---------------------------------------------------------------- misc */
QToolTip {{
    background: {surface_high}; color: {text};
    border: 1px solid {hairline_strong}; border-radius: {r_xs}; padding: 5px 7px;
}}
QProgressBar {{ background: {surface_high}; border: 0; border-radius: 2px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 2px; }}
"""


def stylesheet() -> str:
    return SHEET.format_map(T.__dict__)
