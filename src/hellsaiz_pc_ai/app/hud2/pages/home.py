"""HUD 3 home: a calm command centre.

One greeting, one input, then a small number of useful cards. No widgets for the
sake of widgets: weather, music, system, last answer and quick actions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.hud2.widgets import (
    Card,
    CardTitle,
    CommandBar,
    GhostButton,
    MetricBar,
    label,
)

GREETINGS = ((5, "Доброй ночи"), (11, "Доброе утро"), (17, "Добрый день"), (23, "Добрый вечер"))


def greeting_for(hour: int) -> str:
    for limit, text in GREETINGS:
        if hour < limit:
            return text
    return "Добрый вечер"


class HomePage(QWidget):
    """The new home screen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudHome")
        self._on_send: Callable[[str], None] | None = None
        self._on_open_page: Callable[[str], None] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)

        # ---------------------------------------------------------------- hero
        hero = QHBoxLayout()
        hero.setSpacing(16)
        hero_text = QVBoxLayout()
        hero_text.setSpacing(4)
        self.greeting = label("", "display")
        hero_text.addWidget(self.greeting)
        self.subtitle = label("Все системы работают. Чем займёмся?", "caption")
        hero_text.addWidget(self.subtitle)
        hero.addLayout(hero_text)
        hero.addStretch(1)
        weekdays = (
            "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье",
        )
        today = datetime.now()
        self.meta = label(f"{weekdays[today.weekday()]}, {today.strftime('%d.%m.%Y')}", "caption")
        self.meta.setAlignment(Qt.AlignmentFlag.AlignRight)
        hero.addWidget(self.meta, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(hero)

        # ---------------------------------------------------------------- command bar
        self.command = CommandBar("Спроси Hellsaiz или скажи голосом…")
        self.command.setMinimumHeight(56)
        root.addWidget(self.command)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        for text, icon_name in (
            ("Что умеешь", "spark"),
            ("Погода", "weather"),
            ("Открой блокнот", "folder"),
            ("Проверь компьютер", "monitor"),
            ("Скриншот", "expand"),
        ):
            chip_button = GhostButton(text, icon_name)
            chip_button.setObjectName("hudChip")
            chip_button.setFixedHeight(30)
            chip_button.clicked.connect(
                lambda _checked=False, value=text: self._emit_command(value)
            )
            chips.addWidget(chip_button)
        chips.addStretch(1)
        root.addLayout(chips)

        # ---------------------------------------------------------------- bento
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        grid.setRowStretch(0, 0)
        grid.setRowStretch(1, 0)

        grid.addWidget(self._weather_card(), 0, 0)
        grid.addWidget(self._music_card(), 0, 1)
        grid.addWidget(self._system_card(), 0, 2)
        grid.addWidget(self._last_reply_card(), 1, 0, 1, 2)
        grid.addWidget(self._quick_actions_card(), 1, 2)
        root.addLayout(grid)

        # ------------------------------------------------ recents + tip (fills the page)
        self.recents_block = QWidget()
        recents_layout = QVBoxLayout(self.recents_block)
        recents_layout.setContentsMargins(0, 6, 0, 0)
        recents_layout.setSpacing(6)
        recents_layout.addWidget(label("Недавние запросы", "caption"))
        recents_row = QHBoxLayout()
        recents_row.setSpacing(6)
        self.recents_row = recents_row
        recents_layout.addLayout(recents_row)
        root.addWidget(self.recents_block)
        self.recents_block.setVisible(False)

        self.tip = Card(padding=14, spacing=6)
        tip_head = CardTitle("Подсказки", "spark")
        self.tip.body.addWidget(tip_head)
        tip_text = (
            "Говори или пиши — «проверь компьютер», «какая погода», «открой блокнот». "
            "Всё остальное доступно из палитры команд."
        )
        self.tip_text = label(tip_text, "body")
        self.tip_text.setWordWrap(True)
        self.tip.body.addWidget(self.tip_text)
        keys_row = QHBoxLayout()
        keys_row.setSpacing(8)
        for keys, caption in (("Ctrl K", "палитра"), ("Ctrl Shift Space", "мини-чат"), ("Esc", "закрыть")):
            hint = label(keys, "micro")
            hint.setObjectName("hudKeyHint")
            keys_row.addWidget(hint)
            keys_row.addWidget(label(caption, "micro"))
            keys_row.addSpacing(6)
        keys_row.addStretch(1)
        self.tip.body.addLayout(keys_row)
        root.addWidget(self.tip)
        root.addStretch(1)

        self._update_greeting()
        self._timer = QTimer(self)
        self._timer.setInterval(3000)
        self._timer.timeout.connect(self._refresh_system)
        self._timer.start()
        self._refresh_system()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        from PySide6.QtGui import QColor, QPainter, QRadialGradient

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(T.ground))
        glow = QRadialGradient(self.width() * 0.26, -40, self.width() * 0.7)
        bloom = QColor(T.accent)
        bloom.setAlpha(16)
        glow.setColorAt(0.0, bloom)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), glow)
        painter.end()

    # ------------------------------------------------------------------ api
    def set_callbacks(
        self,
        *,
        on_send: Callable[[str], None] | None = None,
        on_open_page: Callable[[str], None] | None = None,
    ) -> None:
        self._on_send = on_send
        self._on_open_page = on_open_page
        self.command.submitted.connect(self._emit_command)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        if getattr(self, "_recents_loaded", False):
            return
        self._recents_loaded = True
        try:
            from hellsaiz_pc_ai.app.recent_commands import load_recent

            items = load_recent()
        except Exception:  # noqa: BLE001 - optional file
            items = []
        while self.recents_row.count():
            item = self.recents_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
        for text in items[:5]:
            button = GhostButton(str(text), "history")
            button.setObjectName("hudChip")
            button.setFixedHeight(30)
            button.clicked.connect(
                lambda _checked=False, value=str(text): self._emit_command(value)
            )
            self.recents_row.addWidget(button)
        self.recents_row.addStretch(1)
        self.recents_block.setVisible(bool(items))

    def set_last_reply(self, text: str, when: str = "", status: str = "") -> None:
        raw = " ".join(str(text or "").split())
        shortened = raw if len(raw) <= 240 else raw[:237].rstrip() + "…"
        self.reply_text.setText(shortened or "Пока тишина. Спроси меня о чём угодно.")
        self.reply_meta.setText(" · ".join(part for part in (when, status) if part))
        self.reply_actions.setVisible(bool(raw))
        self.reply_empty.setVisible(not raw)
        self.reply_text.setVisible(bool(raw))

    # ------------------------------------------------------------------ internals
    def _emit_command(self, text: str) -> None:
        if self._on_send is not None and str(text).strip():
            self._on_send(str(text).strip())

    def _update_greeting(self) -> None:
        self.greeting.setText(f"{greeting_for(datetime.now().hour)}, Хеллсайз")

    def _title(self, text: str, icon_name: str) -> CardTitle:
        return CardTitle(text, icon_name)

    def _weather_card(self) -> Card:
        card = Card(padding=16, spacing=8)
        head = self._title("Погода", "weather")
        refresh = GhostButton("", "refresh")
        refresh.setFixedSize(28, 28)
        head.add(refresh)
        card.body.addWidget(head)
        row = QHBoxLayout()
        row.setSpacing(10)
        from hellsaiz_pc_ai.app.dashboard_page import WeatherIconWidget

        self.weather_icon = WeatherIconWidget(size=58)
        self.weather_icon.setFixedSize(58, 58)
        row.addWidget(self.weather_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        temp_box = QVBoxLayout()
        temp_box.setSpacing(0)
        self.weather_temp = label("—", "section")
        self.weather_temp.setStyleSheet("font-size: 30px; font-weight: 700;")
        temp_box.addWidget(self.weather_temp)
        self.weather_condition = label("загружаю…", "caption")
        temp_box.addWidget(self.weather_condition)
        row.addLayout(temp_box)
        row.addStretch(1)
        card.body.addLayout(row)
        self.weather_details = label("", "caption")
        card.body.addWidget(self.weather_details)
        self.weather_updated = label("", "micro")
        card.body.addWidget(self.weather_updated)
        self.weather_chips_row = QHBoxLayout()
        self.weather_chips_row.setSpacing(6)
        self.weather_chips_row.addStretch(1)
        card.body.addLayout(self.weather_chips_row)
        card.body.addStretch(1)
        return card

    def _music_card(self) -> Card:
        card = Card(padding=16, spacing=8)
        head = self._title("Музыка", "music")
        self.music_state = label("не запущена", "caption")
        head.add(self.music_state)
        card.body.addWidget(head)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.cover = QLabel()
        self.cover.setFixedSize(64, 64)
        self.cover.setStyleSheet(
            f"background: {T.surface_high}; border-radius: 10px; color: {T.text_muted};"
            " font-size: 18px;"
        )
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.setText("♪")
        row.addWidget(self.cover)
        text_box = QVBoxLayout()
        text_box.setSpacing(1)
        self.track_title = label("Плеер не запущен", "cardTitle")
        text_box.addWidget(self.track_title)
        self.track_artist = label("Открой Яндекс Музыку", "caption")
        text_box.addWidget(self.track_artist)
        row.addLayout(text_box, 1)
        card.body.addLayout(row)
        try:
            from hellsaiz_pc_ai.app.dashboard_page import MediaProgressBar

            progress_row = QHBoxLayout()
            progress_row.setSpacing(8)
            self.music_elapsed = label("0:00", "micro")
            self.music_progress = MediaProgressBar()
            self.music_duration = label("0:00", "micro")
            progress_row.addWidget(self.music_elapsed)
            progress_row.addWidget(self.music_progress, 1)
            progress_row.addWidget(self.music_duration)
            card.body.addLayout(progress_row)
        except Exception:  # noqa: BLE001 - progress is decorative
            self.music_progress = None
        card.body.addStretch(1)
        controls = QHBoxLayout()
        controls.setSpacing(8)
        self.back_button = GhostButton("", "back")
        self.play_button = GhostButton("", "play")
        self.next_button = GhostButton("", "next")
        for button in (self.back_button, self.play_button, self.next_button):
            button.setFixedSize(32, 32)
            controls.addWidget(button)
        controls.addStretch(1)
        card.body.addLayout(controls)
        return card

    def _system_card(self) -> Card:
        card = Card(padding=16, spacing=6)
        head = self._title("Система", "monitor")
        card.body.addWidget(head)
        self.metric_bars: dict[str, MetricBar] = {}
        for name in ("CPU", "RAM", "GPU", "Диск"):
            bar = MetricBar(name)
            card.body.addWidget(bar)
            self.metric_bars[name] = bar
        card.body.addStretch(1)
        self.system_note = label("", "micro")
        card.body.addWidget(self.system_note)
        return card

    def _last_reply_card(self) -> Card:
        card = Card(padding=16, spacing=6)
        head = self._title("Последний ответ", "chat")
        self.reply_meta = label("", "micro")
        head.add(self.reply_meta)
        card.body.addWidget(head)
        self.reply_text = label("Пока тишина. Спроси меня о чём угодно.", "body")
        self.reply_text.setWordWrap(True)
        self.reply_text.setVisible(False)
        card.body.addWidget(self.reply_text)
        card.body.addStretch(1)
        self.reply_empty = QWidget()
        empty_layout = QVBoxLayout(self.reply_empty)
        empty_layout.setContentsMargins(0, 4, 0, 0)
        empty_layout.setSpacing(8)
        invite = label("Пока здесь пусто — начни с вопроса:", "caption")
        empty_layout.addWidget(invite)
        invite_row = QHBoxLayout()
        invite_row.setSpacing(6)
        for text, command in (
            ("Какая погода?", "какая погода?"),
            ("Проверь компьютер", "проверь компьютер"),
            ("Открой блокнот", "открой блокнот"),
        ):
            chip = GhostButton(text, "spark")
            chip.setObjectName("hudChip")
            chip.setFixedHeight(30)
            chip.clicked.connect(
                lambda _checked=False, value=command: self._emit_command(value)
            )
            invite_row.addWidget(chip)
        invite_row.addStretch(1)
        empty_layout.addLayout(invite_row)
        card.body.addWidget(self.reply_empty)

        self.reply_actions = QWidget()
        actions = QHBoxLayout(self.reply_actions)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        open_button = GhostButton("Открыть в чате", "chat")
        copy_button = GhostButton("Копировать", "copy")
        repeat_button = GhostButton("Повторить", "refresh")
        open_button.clicked.connect(lambda: self._on_open_page and self._on_open_page("chat"))
        for button in (open_button, copy_button, repeat_button):
            actions.addWidget(button)
        actions.addStretch(1)
        card.body.addWidget(self.reply_actions)
        card.body.addStretch(1)
        card.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.reply_actions.setVisible(False)
        return card

    def _quick_actions_card(self) -> Card:
        card = Card(padding=16, spacing=8)
        card.body.addWidget(self._title("Быстрые действия", "bolt"))
        for text, page in (
            ("Сценарии", "scenarios"),
            ("Голоса", "voices"),
            ("Настройки", "settings"),
        ):
            button = GhostButton(text, "chevron-right")
            button.setObjectName("hudActionRow")
            button.setFixedHeight(34)
            button.clicked.connect(
                lambda _checked=False, target=page: self._on_open_page and self._on_open_page(target)
            )
            card.body.addWidget(button)
        card.body.addStretch(1)
        return card

    def _refresh_system(self) -> None:
        try:
            from hellsaiz_pc_ai.app.system_metrics import extended_snapshot

            metrics = extended_snapshot()
        except Exception:  # noqa: BLE001 - metrics are decorative
            return
        values = {
            "CPU": metrics.cpu,
            "RAM": metrics.ram,
            "GPU": metrics.gpu,
            "Диск": metrics.disk_percent,
        }
        for name, value in values.items():
            bar = self.metric_bars.get(name)
            if bar is not None:
                bar.set_value(value)
        self.system_note.setText(
            "Температура: недоступна"
            if metrics.temperature is None
            else f"Температура: {metrics.temperature:.0f}°C"
        )
