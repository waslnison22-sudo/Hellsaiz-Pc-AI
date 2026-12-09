"""Page «Что я умею?» — honest capability cards, no invented features.

Every card mirrors real commands from core/commands.py HELP_TEXT.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app.icons import load_icon
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.ui_fx import install_button_fx

# Icon names come from the vendored Lucide set: emoji glyphs render as tofu on
# machines without an emoji font.
SKILL_CARDS: tuple[tuple[str, str, str], ...] = (
    ("zap", "Программы", "Запуск разрешённых приложений по имени: блокнот, калькулятор, проводник, игры."),
    ("house", "Окна", "«Покажи открытые окна», «переключись на Блокнот», «сверни окно», «заблокируй компьютер»."),
    ("volume-2", "Звук и медиа", "Громкость шагом («громче», «громче на 20»), пауза и треки, «включи музыку дождь»."),
    ("globe", "Сеть и VPN", "«Включи впн», «выключи впн», «проверь впн» — через локальный клиент v2RayTun."),
    ("bell", "Напоминания", "«Напомни через 5 минут…», «напомни в 22:00…», «мои напоминания» — до 30 дней."),
    ("sparkles", "Погода и курсы", "«Погода в Москве», «собираюсь погулять», «курс доллара к рублю»."),
    ("calculator", "Счёт и перевод", "«Сколько будет 12,5 умножить на 3», «10 км в мили», «72 фаренгейта в цельсии», «сколько дней до 1 января»."),
    ("folder", "Файлы и буфер", "«Покажи файлы в папке Документы», «прочитай файл…», «скопируй…», «что в буфере обмена»."),
    ("eye", "Экран и окна-контролы", "«Прочитай текст на экране», «нажми Сохранить в окне Блокнот», «введи текст в поле…»."),
    ("film", "Сценарии", "Своя автоматизация: цепочки действий по расписанию, автозапуску и горячей клавише."),
    ("mic", "Голос", "Wake-слово «Хеллсайз», локальное распознавание речи и озвучка ответов."),
    ("lock", "Приватность", "Всё локально: никакие команды и разговоры не уходят в сеть. Произвольный код не запускается."),
)


def _skill_card(icon_name: str, title: str, note: str) -> QFrame:
    card = QFrame()
    card.setObjectName("skillCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(T.s4, T.s4 - 2, T.s4, T.s4 - 2)
    layout.setSpacing(6)
    header = QHBoxLayout()
    header.setSpacing(8)
    icon_label = QLabel()
    icon_label.setObjectName("skillCardIcon")
    icon_label.setFixedSize(20, 20)
    icon_label.setPixmap(load_icon(icon_name, T.accent).pixmap(18, 18))
    header.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)
    title_label = QLabel(title)
    title_label.setObjectName("skillCardTitle")
    title_label.setWordWrap(True)
    header.addWidget(title_label, 1)
    layout.addLayout(header)
    note_label = QLabel(note)
    note_label.setObjectName("skillCardNote")
    note_label.setWordWrap(True)
    layout.addWidget(note_label)
    # Cards are not buttons, but the same hover feedback makes the grid lively.
    # Colours come from the HUD tokens so hovered cards stay glass, not opaque.
    install_button_fx(card, base=T.surface, hover=T.surface_high, pressed=T.surface)
    return card


class SkillsPage(QWidget):
    """Honest capability overview built from the local command router."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 20)
        layout.setSpacing(12)

        greeting = QLabel("Что я умею")
        greeting.setObjectName("hud-display")
        layout.addWidget(greeting)
        note = QLabel("Полный список возможностей — без воды и лишних слов.")
        note.setObjectName("hud-caption")
        layout.addWidget(note)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(scroll, 1)
        inner = QWidget()
        scroll.setWidget(inner)
        grid = QGridLayout(inner)
        grid.setContentsMargins(0, T.s2, 0, 0)
        grid.setSpacing(T.s3)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for index, (glyph, title, note_text) in enumerate(SKILL_CARDS):
            grid.addWidget(_skill_card(glyph, title, note_text), index // 2, index % 2)
        grid.setRowStretch(len(SKILL_CARDS) // 2 + 1, 1)
