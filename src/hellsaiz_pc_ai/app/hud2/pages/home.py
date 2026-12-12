"""HUD 3 home: a calm command centre.

One greeting, one input, then a small number of useful cards. No widgets for the
sake of widgets: weather, music, system, last answer and quick actions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from hellsaiz_pc_ai.app.hud2 import icons as hud_icons
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.hud2.widgets import (
    Card,
    CardTitle,
    CommandBar,
    ElidedLabel,
    GhostButton,
    MetricBar,
    PulseArt,
    apply_tabular_figures,
    label,
)
from hellsaiz_pc_ai.app.skeleton import SkeletonBlock

GREETINGS = ((5, "Доброй ночи"), (11, "Доброе утро"), (17, "Добрый день"), (23, "Добрый вечер"))


class MetricsPollThread(QThread):
    """Samples CPU/RAM/GPU/disk off the GUI thread.

    ``extended_snapshot()`` may call ``nvidia-smi`` with a 3 s timeout; running it
    from a QTimer on the GUI thread freezes the window on NVIDIA machines.
    """

    snapshot_ready = Signal(object)
    INTERVAL_MS = 3000

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def run(self) -> None:  # noqa: D102 - QThread entry point
        while not self._stopped:
            try:
                from hellsaiz_pc_ai.app.system_metrics import extended_snapshot

                snapshot = extended_snapshot()
            except Exception:  # noqa: BLE001 - metrics are decorative
                snapshot = None
            if self._stopped:
                break
            if snapshot is not None:
                self.snapshot_ready.emit(snapshot)
            for _ in range(self.INTERVAL_MS // 100):
                if self._stopped:
                    break
                self.msleep(100)


def greeting_for(hour: int) -> str:
    for limit, text in GREETINGS:
        if hour < limit:
            return text
    return "Добрый вечер"


def _mmss(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 60}:{total % 60:02d}"


def _display_status(session: object) -> str:
    from hellsaiz_pc_ai.app.media_state import display_status

    raw = getattr(session, "playback_label", None)
    if isinstance(raw, str) and raw:
        return display_status(raw)
    return display_status(getattr(session, "status", ""))


class HomePage(QWidget):
    """The new home screen."""

    open_player_requested = Signal()

    #: Emitted when the user clicks the progress line (fraction 0..1).
    media_seek_requested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudHome")
        self._on_send: Callable[[str], None] | None = None
        self._on_open_page: Callable[[str], None] | None = None
        self._media_playing = False
        self._media_position = 0.0
        self._media_duration = 0.0
        self._media_artwork_id: int | None = None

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
        self.meta = label("", "caption")
        self.meta.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._update_meta()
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
        # system metrics live in a worker thread: nvidia-smi must never block paint
        self._metrics_thread = MetricsPollThread(self)
        self._metrics_thread.snapshot_ready.connect(self._apply_system_snapshot)
        self._metrics_thread.start()
        try:
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is not None:
                app.aboutToQuit.connect(self._stop_metrics_thread)
        except Exception:  # noqa: BLE001 - shutdown hook is best effort
            pass
        self._refresh_system_placeholder()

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

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._stop_metrics_thread()
        super().closeEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        # The greeting and the date were computed once at startup: after an
        # evening-long session the page still said "Доброе утро" and yesterday's
        # date. Refresh both whenever the page comes back.
        self._update_greeting()
        self._update_meta()
        if self._media_playing:
            self._start_media_timer()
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

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().hideEvent(event)
        self._media_timer.stop()

    def _request_weather_refresh(self) -> None:
        """Ask the shell to refresh the weather (the callback is set later)."""
        callback = getattr(self, "weather_refresh", None)
        if callable(callback):
            try:
                callback()
            except Exception:  # noqa: BLE001 - refreshing is best effort
                return

    def set_weather_loading(self, loading: bool) -> None:
        """Toggle the shimmer placeholder while the weather report is in flight."""
        loading = bool(loading)
        self.weather_skeleton.setVisible(loading)
        # Feedback for the refresh click: the button is not clickable while a
        # request is already running.
        button = getattr(self, "weather_refresh_button", None)
        if button is not None:
            button.setEnabled(not loading)
            button.setToolTip("Обновляю…" if loading else "Обновить погоду")
        if loading:
            self.weather_skeleton.start()
        else:
            self.weather_skeleton.stop()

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

    def _update_meta(self) -> None:
        weekdays = (
            "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье",
        )
        today = datetime.now()
        self.meta.setText(f"{weekdays[today.weekday()]}, {today.strftime('%d.%m.%Y')}")

    def _title(self, text: str, icon_name: str) -> CardTitle:
        return CardTitle(text, icon_name)

    def _weather_card(self) -> Card:
        card = Card(padding=16, spacing=8)
        head = self._title("Погода", "weather")
        refresh = GhostButton("", "refresh")
        refresh.setFixedSize(28, 28)
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.setToolTip("Обновить погоду")
        refresh.clicked.connect(self._request_weather_refresh)
        self.weather_refresh_button = refresh
        head.add(refresh)
        card.body.addWidget(head)
        row = QHBoxLayout()
        row.setSpacing(10)
        from hellsaiz_pc_ai.app.dashboard_page import WeatherIconWidget

        self.weather_icon = WeatherIconWidget(size=58)
        self.weather_icon.setFixedSize(58, 58)
        row.addWidget(self.weather_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        # Temperature and condition share one line: stacking them cost ~28 px in
        # a card whose height is set by the row above, and the details line then
        # had no room and was clipped.
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        temp_row = QHBoxLayout()
        temp_row.setSpacing(8)
        self.weather_temp = label("—", "section")
        self.weather_temp.setStyleSheet("font-size: 30px; font-weight: 700;")
        self.weather_temp.setMinimumHeight(40)
        temp_row.addWidget(self.weather_temp, 0, Qt.AlignmentFlag.AlignBottom)
        self.weather_condition = label("загружаю…", "caption")
        temp_row.addWidget(self.weather_condition, 0, Qt.AlignmentFlag.AlignBottom)
        temp_row.addStretch(1)
        text_box.addLayout(temp_row)
        # One elided line: wrapping inside a card whose height comes from the
        # row above was cut off at narrow widths.
        self.weather_details = ElidedLabel("")
        self.weather_details.setObjectName("hud-caption")
        text_box.addWidget(self.weather_details)
        text_box.addStretch(1)
        row.addLayout(text_box, 1)
        card.body.addLayout(row)
        # Shimmer placeholder while the first report is on its way: the layout
        # never jumps because the block already occupies its line.
        self.weather_skeleton = SkeletonBlock(height=10, radius=5)
        self.weather_skeleton.setFixedWidth(132)
        card.body.addWidget(self.weather_skeleton)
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
        self.cover = PulseArt(64)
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
            apply_tabular_figures(self.music_elapsed)
            apply_tabular_figures(self.music_duration)
            progress_row.addWidget(self.music_elapsed)
            progress_row.addWidget(self.music_progress, 1)
            progress_row.addWidget(self.music_duration)
            card.body.addLayout(progress_row)
            self.music_progress.seek_requested.connect(self.media_seek_requested.emit)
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
        self.open_player = GhostButton("Открыть плеер", "music")
        self.open_player.setObjectName("hudChip")
        self.open_player.setFixedHeight(30)
        self.open_player.clicked.connect(self.open_player_requested.emit)
        controls.addWidget(self.open_player)
        card.body.addLayout(controls)
        self._set_play_icon(False)
        # Progress is content, not decoration: it advances between the 2.5 s SMTC
        # polls, and only while the card is on screen and something is playing.
        self._media_timer = QTimer(self)
        self._media_timer.setInterval(500)
        self._media_timer.timeout.connect(self._advance_media_timer)
        return card

    # ------------------------------------------------------------------ media
    def set_media(self, session: object | None) -> None:
        """Apply one SMTC snapshot to the music card (``None`` = no player)."""
        has_track = bool(session is not None and getattr(session, "has_track", False))
        if not has_track:
            self._apply_media_idle()
            return
        self._media_playing = bool(getattr(session, "is_playing", False))
        self._media_duration = max(0.0, float(getattr(session, "duration_seconds", 0.0) or 0.0))
        self._media_position = max(0.0, float(getattr(session, "position_seconds", 0.0) or 0.0))
        if self._media_duration > 0:
            self._media_position = min(self._media_position, self._media_duration)
        self._set_card_text(self.music_state, _display_status(session))
        self._set_card_text(self.track_title, str(session.display_line()))  # type: ignore[attr-defined]
        artist = ""
        try:
            artist = str(session.clean_artist())  # type: ignore[attr-defined]
        except (AttributeError, TypeError):
            artist = ""
        self._set_card_text(self.track_artist, artist or str(getattr(session, "app", "") or ""))
        self._apply_artwork(getattr(session, "artwork", b""))
        self._set_play_icon(self._media_playing)
        self.cover.set_playing(self._media_playing)
        try:
            self.open_player.setVisible(False)
        except AttributeError:
            pass
        self._render_media_time()
        if self._media_playing and self.isVisible():
            self._start_media_timer()
        else:
            self._media_timer.stop()

    def flip_media_playing(self) -> None:
        """Optimistic play/pause flip; the next poll reconciles with reality."""
        self._media_playing = not self._media_playing
        self._set_play_icon(self._media_playing)
        self.cover.set_playing(self._media_playing)
        self._set_card_text(self.music_state, "играет" if self._media_playing else "пауза")
        if self._media_playing and self.isVisible():
            self._start_media_timer()
        else:
            self._media_timer.stop()

    def media_playing(self) -> bool:
        return self._media_playing

    def media_position(self) -> float:
        return self._media_position

    def media_duration_seconds(self) -> float:
        return self._media_duration

    def set_media_position(self, seconds: float) -> None:
        self._media_position = max(0.0, min(float(seconds), self._media_duration or float(seconds)))
        self._render_media_time()

    def _apply_media_idle(self) -> None:
        self._media_playing = False
        self._media_position = 0.0
        try:
            self.open_player.setVisible(True)
        except AttributeError:
            pass
        self._media_duration = 0.0
        self._media_artwork_id = None
        self._media_timer.stop()
        self._set_card_text(self.music_state, "не запущена")
        self._set_card_text(self.track_title, "Плеер не запущен")
        self._set_card_text(self.track_artist, "Открой Яндекс Музыку")
        self._set_card_text(self.music_elapsed, "0:00")
        self._set_card_text(self.music_duration, "0:00")
        if self.music_progress is not None:
            self.music_progress.set_progress(0.0)
        self._set_play_icon(False)
        self.cover.set_playing(False)
        self.cover.set_artwork(None)

    def _apply_artwork(self, artwork: bytes | None) -> None:
        """Re-decode the cover only when the bytes actually change."""
        data = bytes(artwork or b"")
        if not data:
            return
        identifier = hash(data)
        if identifier == self._media_artwork_id:
            return
        self._media_artwork_id = identifier
        self.cover.set_artwork(data)

    def _set_play_icon(self, playing: bool) -> None:
        self.play_button.setIcon(
            hud_icons.icon("pause" if playing else "play", T.text, 14)
        )

    @staticmethod
    def _set_card_text(widget, text: str) -> None:
        """Avoid needless relayouts when the poll repeats the same value."""
        try:
            if widget.text() != text:
                widget.setText(text)
        except (AttributeError, RuntimeError):
            pass

    def _render_media_time(self) -> None:
        self._set_card_text(self.music_elapsed, _mmss(self._media_position))
        self._set_card_text(self.music_duration, _mmss(self._media_duration))
        if self.music_progress is not None:
            fraction = 0.0
            if self._media_duration > 0:
                fraction = max(0.0, min(1.0, self._media_position / self._media_duration))
            self.music_progress.set_progress(fraction)

    def _start_media_timer(self) -> None:
        if not self._media_timer.isActive():
            self._media_timer.start()

    def _advance_media_timer(self) -> None:
        if not self._media_playing:
            self._media_timer.stop()
            return
        step = self._media_timer.interval() / 1000.0
        self._media_position += step
        if self._media_duration > 0:
            self._media_position = min(self._media_position, self._media_duration)
        self._render_media_time()
        if self._media_duration > 0 and self._media_position >= self._media_duration:
            # Let the next poll confirm the real state instead of guessing.
            self._media_timer.stop()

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

    def _stop_metrics_thread(self) -> None:
        try:
            self._metrics_thread.stop()
            self._metrics_thread.wait(2500)
        except RuntimeError:
            pass

    def _refresh_system_placeholder(self) -> None:
        for bar in self.metric_bars.values():
            bar.set_value(None)
        self.system_note.setText("Собираю показатели…")

    def _apply_system_snapshot(self, metrics: object) -> None:
        values = {
            "CPU": getattr(metrics, "cpu", None),
            "RAM": getattr(metrics, "ram", None),
            "GPU": getattr(metrics, "gpu", None),
            "Диск": getattr(metrics, "disk_percent", None),
        }
        for name, value in values.items():
            bar = self.metric_bars.get(name)
            if bar is not None:
                bar.set_value(value)
        temperature = getattr(metrics, "temperature", None)
        self.system_note.setText(
            "Температура: недоступна"
            if temperature is None
            else f"Температура: {temperature:.0f}°C"
        )
