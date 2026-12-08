from __future__ import annotations
import logging
import math
import re
import threading
import time

from datetime import datetime
from typing import Any, Callable

from PySide6.QtCore import (
    QObject,
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QRectF,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QSizePolicy,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSlider,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.tools.public_info import (
    WeatherCityNotFound,
    WeatherReport,
    get_weather_report,
)

from hellsaiz_pc_ai.app.theme import (
    ACCENT_SOLID,
    TEXT_ON_ACCENT,
    GLASS_BORDER,
    DASHBOARD_SURFACE,
    CARD_PADDING,
    DASHBOARD_MARGIN_BOTTOM,
    DASHBOARD_MARGIN_SIDE,
    DASHBOARD_MARGIN_TOP,
    GRID_BREAKPOINTS,
    GRID_GAP,
    TEXT_MUTED,
)
from hellsaiz_pc_ai.app.icons import load_icon
from hellsaiz_pc_ai.app.ui_icons import (
    media_back_icon,
    media_next_icon,
    media_pause_icon,
    media_play_icon,
    refresh_icon,
    send_light_icon,
)
from hellsaiz_pc_ai.app import design
from hellsaiz_pc_ai.app.recent_commands import add_recent, load_recent
from hellsaiz_pc_ai.app.system_metrics import extended_snapshot
from hellsaiz_pc_ai.app.weather_cache import (
    load_weather_cache,
    save_weather_cache,
    updated_label,
)
from hellsaiz_pc_ai.app.ui_fx import reduce_motion as _reduce_motion
from hellsaiz_pc_ai.app.yandex_music import (
    control_playback,
    media_session_result,
    now_playing,
    open_or_focus_player,
)
from hellsaiz_pc_ai.app.media_state import MediaPollResult, SessionKeeper
from hellsaiz_pc_ai.app.weather_icon import WeatherIconWidget, map_weather_icon
from hellsaiz_pc_ai.app.dashboard_texts import (
    greeting_for_hour,
    greeting_note,
    last_reply_empty_note,
    system_comment,
)


def columns_for_width(width: int) -> int:
    """Adaptive grid: 1 column on narrow windows, 2 standard, 3 on wide ones."""
    for threshold, columns in GRID_BREAKPOINTS:
        if width <= threshold:
            return columns
    return GRID_BREAKPOINTS[-1][1]


class WeatherWorker(QThread):
    """Fetches the Open-Meteo report (current, hourly slice, five days)."""

    completed = Signal(object)
    failed = Signal(str)
    city_missing = Signal(str)

    def __init__(self, city: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.city = city

    def run(self) -> None:
        try:
            self.completed.emit(get_weather_report(self.city))
        except WeatherCityNotFound as exc:
            self.city_missing.emit(exc.city)
        except Exception as exc:
            self.failed.emit(str(exc))


def _temperature_text(value: float | None) -> str:
    if value is None:
        return "—"
    rounded = round(value)
    return f"{'+' if rounded > 0 else ''}{rounded}°"


def _forecast_chip(day: str, temperature: str) -> QLabel:
    """One compact forecast chip: «Пт +5°» in a pill."""
    chip = QLabel(f"{day}  {temperature}")
    chip.setObjectName("weatherForecastChip")
    chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return chip


class _ShadowCard(QFrame):
    """Card that paints its own soft shadow inside the widget.

    A QGraphicsDropShadowEffect is clipped by the parent and disappears when an
    ancestor (the page fader) also uses a graphics effect, so the knice shadow is
    drawn in paintEvent with an internal shadow margin instead.
    """

    RADIUS = 20
    SHADOW_MARGIN = 10

    def paintEvent(self, event: Any) -> None:  # noqa: N802 (Qt naming)
        from hellsaiz_pc_ai.app import design

        theme = design.active_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        inner = QRectF(self.rect()).adjusted(
            self.SHADOW_MARGIN,
            self.SHADOW_MARGIN / 2,
            -self.SHADOW_MARGIN,
            -self.SHADOW_MARGIN,
        )
        # Flat HUD: cards keep a hairline outline (no fill, no shadow).
        border = QColor(theme.text_primary)
        border.setAlpha(34 if theme.name != "ivory" else 30)
        pen = QPen(border, 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(inner, self.RADIUS, self.RADIUS)
        painter.end()


class _ClickableLabel(QLabel):
    """A label acting like a button without losing plain-text rendering."""

    clicked = Signal()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 (Qt naming)
        self.clicked.emit()
        super().mousePressEvent(event)


class MediaPollThread(QThread):
    """Polls the Windows media session off the GUI thread.

    ``SessionKeeper`` bridges short SMTC read failures: the card keeps the last
    track instead of blinking back to "Плеер не запущен". ``nudge()`` requests an
    immediate poll so a play/pause click reconciles in ~0.2 s instead of 2.5 s.
    """

    session_ready = Signal(object)
    INTERVAL_MS = 2500

    def __init__(self, parent: QObject | None = None, *, misses_before_reset: int = 3) -> None:
        super().__init__(parent)
        self._stopped = False
        self._wake = threading.Event()
        self._keeper = SessionKeeper(misses_before_reset)

    def stop(self) -> None:
        self._stopped = True
        self._wake.set()

    def nudge(self) -> None:
        """Poll again right now (used after a play/pause/seek command)."""
        self._wake.set()

    def run(self) -> None:  # noqa: D102 - QThread entry point
        while not self._stopped:
            try:
                result = media_session_result()
            except Exception:  # noqa: BLE001 - polling must never kill the thread
                logging.debug("Media poll failed", exc_info=True)
                result = MediaPollResult(None, False)
            if self._stopped:
                break
            self.session_ready.emit(self._keeper.update(result))
            self._wake.wait(self.INTERVAL_MS / 1000.0)
            self._wake.clear()


class MediaProgressBar(QWidget):
    """Thin rounded progress line; a click seeks the player."""

    seek_requested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mediaProgress")
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._progress = 0.0

    def set_progress(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton and self.width() > 0:
            fraction = max(0.0, min(1.0, event.position().x() / self.width()))
            self.seek_requested.emit(fraction)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        radius = self.height() / 2
        painter.setBrush(QColor(GLASS_BORDER))
        painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), radius, radius)
        filled = self.width() * self._progress
        if filled > 0:
            painter.setBrush(QColor(ACCENT_SOLID))
            painter.drawRoundedRect(QRectF(0, 0, filled, self.height()), radius, radius)
        painter.end()


class PulseCover(QWidget):
    """Album art with a soft beat pulse in the cover's dominant colour.

    The halo is painted inside the widget margins, so the card background never
    changes: only the plate around the artwork pulses.
    """

    SIZE = 80
    ART = 58

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mediaCoverPulse")
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Открыть Яндекс Музыку")
        self._art = QPixmap()
        self._color = QColor(ACCENT_SOLID)
        self._phase = 0.0
        self._playing = False

    # -- data ---------------------------------------------------------------
    def set_artwork(self, artwork: bytes) -> None:
        pixmap = QPixmap()
        if not artwork or not pixmap.loadFromData(artwork):
            self._art = QPixmap()
            self._color = QColor(ACCENT_SOLID)
            self.update()
            return
        scaled = pixmap.scaled(
            self.ART,
            self.ART,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        canvas = QPixmap(self.ART, self.ART)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.ART, self.ART, 18, 18)
        painter.setClipPath(path)
        painter.drawPixmap(
            (self.ART - scaled.width()) // 2,
            (self.ART - scaled.height()) // 2,
            scaled,
        )
        painter.end()
        self._art = canvas
        self._color = self._dominant_colour(pixmap)
        self.update()

    @staticmethod
    def _dominant_colour(pixmap: QPixmap) -> QColor:
        image = pixmap.toImage().scaled(
            1, 1, Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        return QColor(image.pixel(0, 0))

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        if not playing:
            self._phase = 0.0
        self.update()

    def advance(self) -> None:
        if not self._playing:
            return
        self._phase = (self._phase + 0.16) % 6.28318
        self.update()

    # -- painting -----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        offset = (self.SIZE - self.ART) // 2
        if self._playing:
            pulse = (math.sin(self._phase) + 1.0) / 2.0
            for index, alpha in ((0, 70), (1, 40), (2, 22)):
                inset = offset - 6 - index * 5 - pulse * 4
                halo = QColor(self._color)
                halo.setAlpha(int(alpha * (0.55 + 0.45 * pulse)))
                painter.setBrush(halo)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(
                    int(inset), int(inset),
                    int(self.SIZE - inset * 2), int(self.SIZE - inset * 2),
                    22, 22,
                )
        if not self._art.isNull():
            painter.drawPixmap(offset, offset, self._art)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(DASHBOARD_SURFACE))
            painter.drawRoundedRect(offset, offset, self.ART, self.ART, 18, 18)
            icon = media_play_icon().pixmap(30, 30)
            painter.drawPixmap(
                offset + (self.ART - 30) // 2, offset + (self.ART - 30) // 2, icon
            )
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class DashboardPage(QWidget):
    """Astra-style home hub: weather, media, reminders, quick commands, system."""

    QUICK_COMMANDS = (
        ("Что я умею", "что я умею", "sparkles"),
        ("Погода", "погода", "globe"),
        ("Открой блокнот", "открой блокнот", "house"),
        ("Напомни", "напомни в ", "bell"),
    )
    LAST_REPLY_LIMIT = 220

    def __init__(
        self,
        *,
        reminder_store: Any,
        assistant_persona: str = "хеллсайз",
        version: str = "",
        city: str = "Ставрополь",
        on_send: Callable[[str], None] | None = None,
        on_open_diagnostics: Callable[[], None] | None = None,
        on_city_change: Callable[[str], str] | None = None,
        on_open_chat: Callable[[], None] | None = None,
        chat_store: Any = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._reminder_store = reminder_store
        self._city = city
        self._on_send = on_send or (lambda command: None)
        self._on_open_diagnostics = on_open_diagnostics or (lambda: None)
        self._on_city_change = on_city_change
        self._on_open_chat = on_open_chat or (lambda: None)
        self._chat_store = chat_store
        self._assistant_persona = assistant_persona
        self._media_playing = False
        self._weather_fetch_started = False
        self._weather_finished = False
        self._weather_worker: WeatherWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            DASHBOARD_MARGIN_SIDE,
            DASHBOARD_MARGIN_TOP,
            DASHBOARD_MARGIN_SIDE,
            DASHBOARD_MARGIN_BOTTOM,
        )
        layout.setSpacing(GRID_GAP)
        logging.info("DashboardPage ctor: entered.")

        self._cards: list[QFrame] = []
        # 12-column spec written as spans on a 3-column grid:
        # weather 4 | music 4 | quick 4  ·  system 4 | last answer 8
        self._card_spans: list[int] = [1, 1, 1, 1, 2]
        self._columns = 0

        self._build_header(layout)

        # Flat HUD: cards sit directly on the page. A scroll area exists only for
        # narrow windows; at normal widths its scrollbar is always off.
        self._grid_host = QWidget()
        self._grid_host.setObjectName("dashboardGridHost")
        self._grid = QGridLayout(self._grid_host)
        self._grid.setSpacing(GRID_GAP)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid_scroll = QScrollArea()
        self._grid_scroll.setObjectName("dashboardScroll")
        self._grid_scroll.setWidgetResizable(True)
        self._grid_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._grid_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._grid_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._grid_scroll.setWidget(self._grid_host)
        self._grid_scroll.viewport().setAutoFillBackground(False)
        layout.addWidget(self._grid_scroll, 1)
        logging.info("DashboardPage ctor: header built.")

        self._build_weather_card()
        self._build_media_card()
        self._build_quick_commands_card()
        self._build_system_card()
        self._build_last_reply_card()
        self._relayout_grid(self._grid_scroll.viewport().width(), force=True)
        logging.info("DashboardPage ctor: done.")

        self._metrics_timer = QTimer(self)
        self._metrics_timer.setInterval(3000)
        self._metrics_timer.timeout.connect(self._refresh_metrics)

    # ------------------------------------------------------------------ header

    def _build_header(self, layout: QVBoxLayout) -> None:
        now = datetime.now()
        from hellsaiz_pc_ai.app.chat_page import GradientBrandLabel

        greeting_label = GradientBrandLabel(
            f"{greeting_for_hour(now.hour)}, Хеллсайз",
            40,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        )
        greeting_label.setMinimumHeight(58)
        greeting_label.setObjectName("dashboardGreeting")
        layout.addWidget(greeting_label)
        note_label = QLabel(greeting_note(now.hour, self._assistant_persona))
        note_label.setObjectName("dashboardCardNote")
        layout.addWidget(note_label)
        weekdays_ru = (
            "Понедельник", "Вторник", "Среда", "Четверг",
            "Пятница", "Суббота", "Воскресенье",
        )
        meta_label = QLabel(f"{weekdays_ru[now.weekday()]}, {now:%d.%m.%Y}")
        meta_label.setStyleSheet(f"color:{TEXT_MUTED}; font-size:12px;")
        layout.addWidget(meta_label)

    # ------------------------------------------------------------------ shared

    def _make_card_frame(self) -> QFrame:
        card = _ShadowCard()
        card.setObjectName("dashboardCard")
        margin = _ShadowCard.SHADOW_MARGIN
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(
            CARD_PADDING + margin,
            CARD_PADDING + margin // 2,
            CARD_PADDING + margin,
            CARD_PADDING + margin,
        )
        card_layout.setSpacing(8)
        self._cards.append(card)
        return card

    def _relayout_grid(self, width: int, *, force: bool = False) -> None:
        """Re-flow the cards into 1/2/3 columns; shadows keep their margins.

        Rows are sized by the cards themselves: stretching every row made tall
        cards overlap their own children (the big temperature sat on top of the
        condition line), so the spare vertical space goes to a trailing spacer
        row instead.
        """
        columns = columns_for_width(int(width))
        if not force and columns == self._columns:
            return
        self._columns = columns
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(self)
        for index, card in enumerate(self._cards):
            self._grid.addWidget(card, index // columns, index % columns)
        for column in range(3):
            # Equal columns: a wide chip row must not stretch its column.
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
            self._grid.setColumnMinimumWidth(column, 0)
        # Place every card exactly once; spans follow the 12-column spec.
        placements: list[tuple[Any, int, int, int, int]] = []
        row = 0
        column = 0
        for index, card in enumerate(self._cards):
            span = self._card_spans[index] if index < len(self._card_spans) else 1
            span = max(1, min(span, columns))
            if column + span > columns:
                row += 1
                column = 0
            card.setMinimumWidth(0)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            placements.append((card, row, column, 1, span))
            column += span
            if column >= columns:
                row += 1
                column = 0
        card_rows = max(1, row + (1 if column else 0))
        for card, row, column, row_span, column_span in placements:
            self._grid.addWidget(card, row, column, row_span, column_span)
        for row in range(12):
            self._grid.setRowStretch(row, 0)
            self._grid.setRowMinimumHeight(row, 0)
        for row in range(card_rows):
            row_cards = self._cards[row * columns : (row + 1) * columns]
            needed = 0
            for card in row_cards:
                needed = max(
                    needed, card.minimumHeight(), card.minimumSizeHint().height()
                )
            self._grid.setRowMinimumHeight(row, needed)
        # Spare vertical space belongs to the page bottom, not to the cards.
        self._grid.setRowStretch(card_rows, 1)
        QTimer.singleShot(30, self._sync_card_minimums)

    def _sync_card_minimums(self) -> None:
        """Recompute card minimums with the widths the grid actually applied."""
        rows_needed: dict[int, int] = {}
        for index, card in enumerate(self._cards):
            layout = card.layout()
            if layout is None:
                continue
            card.setMinimumHeight(0)
            layout.activate()
            height = max(
                layout.heightForWidth(card.width()) if card.width() > 0 else 0,
                layout.sizeHint().height(),
                layout.minimumSize().height(),
            )
            if getattr(self, "_compact_mode", False):
                height = min(height, 220)
            card.setMinimumHeight(max(1, height))
            row = index // max(1, self._columns)
            rows_needed[row] = max(rows_needed.get(row, 0), height)
        for row, height in rows_needed.items():
            self._grid.setRowMinimumHeight(row, height)
        self._grid.invalidate()

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        # A scrollbar appears only when the cards genuinely do not fit; at
        # 1366+ the layout fits and the bar stays hidden.
        self._grid_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        compact = self.height() < 800
        if compact != getattr(self, "_compact_mode", False):
            self._compact_mode = compact
            self._apply_compact_mode(compact)
        self._relayout_grid(self._grid_scroll.viewport().width())

    def _apply_compact_mode(self, compact: bool) -> None:
        """Short windows drop secondary decoration instead of scrolling."""
        layout = getattr(self, "_weather_forecast_layout", None)
        if layout is not None:
            for index in range(layout.count()):
                item = layout.itemAt(index)
                widget = item.widget() if item is not None else None
                if widget is not None:
                    widget.setVisible(not compact)
        for name in ("_quick_hint", "_weather_note", "_media_source", "_weather_skeleton"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(not compact)
        for name in ("_media_volume", "_media_volume_icon"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(not compact)
        self._lock_card_minimums()
        if compact:
            for card in self._cards:
                card.setMinimumHeight(min(card.minimumHeight(), 220))

    def _title_label(self, title: str) -> QLabel:
        label = QLabel(title)
        label.setObjectName("dashboardCardTitle")
        return label

    def _icon_button(
        self, name: str, icon: Any, tooltip: str, size: int = 36
    ) -> QPushButton:
        button = QPushButton()
        button.setIcon(icon)
        button.setObjectName(name)
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(size, size)
        return button

    # ------------------------------------------------------------------ weather

    def _build_weather_card(self) -> None:
        from hellsaiz_pc_ai.app.skeleton import SkeletonBlock

        weather_card = self._make_card_frame()

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(self._title_label("Погода"))
        title_row.addStretch(1)
        refresh_weather_button = self._icon_button(
            "cardIconButton", refresh_icon(), "Запросить погоду ещё раз", 24
        )
        refresh_weather_button.clicked.connect(self._start_weather_fetch)
        title_row.addWidget(refresh_weather_button)
        weather_card.layout().addLayout(title_row)

        # city (inline editable) and the last update time share one line
        city_stack = QStackedWidget()
        city_stack.setObjectName("cityStack")
        self._city_button = QPushButton(self._city)
        self._city_button.setObjectName("cityButton")
        self._city_button.setToolTip("Кликни, чтобы поменять город")
        self._city_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._city_button.clicked.connect(self._show_city_editor)
        self._city_button.setStyleSheet("background: transparent; border: 0; padding: 0;")
        self._city_button.setMinimumHeight(0)
        self._city_edit = QLineEdit(self._city)
        self._city_edit.setObjectName("weatherCityEdit")
        self._city_edit.setToolTip("Город для прогноза")
        self._city_edit.returnPressed.connect(self._apply_city_from_editor)
        self._city_edit.installEventFilter(self)
        city_stack.setStyleSheet("background: transparent;")
        city_stack.addWidget(self._city_button)
        city_stack.addWidget(self._city_edit)
        city_stack.setCurrentWidget(self._city_button)

        self._weather_updated = QLabel("")
        self._weather_updated.setObjectName("dashboardCardNote")
        city_row = QHBoxLayout()
        city_row.setSpacing(8)
        city_row.addWidget(city_stack, 0, Qt.AlignmentFlag.AlignLeft)
        city_row.addStretch(1)
        city_row.addWidget(self._weather_updated, 0, Qt.AlignmentFlag.AlignRight)
        weather_card.layout().addLayout(city_row)

        # hero: glyph, big temperature, condition + details beside them
        hero_row = QHBoxLayout()
        hero_row.setSpacing(14)
        weather_icon = WeatherIconWidget(size=64)
        weather_icon.setFixedSize(64, 64)
        weather_icon.setObjectName("weatherIcon")
        hero_row.addWidget(weather_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        weather_value = QLabel("—")
        weather_value.setObjectName("weatherTemperature")
        weather_value.setMinimumWidth(96)
        weather_value.setMinimumHeight(44)
        weather_value.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        hero_row.addWidget(weather_value, 0, Qt.AlignmentFlag.AlignVCenter)

        hero_right = QVBoxLayout()
        hero_right.setSpacing(2)
        self._weather_condition = QLabel("—")
        self._weather_condition.setObjectName("weatherCondition")
        self._weather_condition.setWordWrap(True)
        self._weather_condition.setMinimumWidth(120)
        hero_right.addWidget(self._weather_condition)
        weather_note = QLabel("")
        weather_note.setObjectName("dashboardCardNote")
        weather_note.setWordWrap(False)
        hero_right.addWidget(weather_note)
        hero_row.addLayout(hero_right, 1)
        weather_card.layout().addLayout(hero_row)

        self._weather_skeleton = SkeletonBlock(height=44, radius=12)
        self._weather_skeleton.setVisible(False)
        weather_card.layout().addWidget(self._weather_skeleton)

        self._weather_forecast_layout = QHBoxLayout()
        self._weather_forecast_layout.setSpacing(6)
        weather_card.layout().addLayout(self._weather_forecast_layout)
        weather_card.layout().addStretch(1)

        self._weather_note = weather_note
        self._weather_card = weather_card
        self._weather_icon = weather_icon
        self._weather_temperature = weather_value
        logging.info("DashboardPage ctor: weather card done.")

    def eventFilter(self, watched: Any, event: Any) -> bool:  # noqa: N802
        """Hide the inline city editor on Escape, clear the quick input on Escape."""
        if watched is getattr(self, "_quick_input", None):
            if (
                event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key_Escape
            ):
                self._quick_input.clear()
                return True
        if watched is self._city_edit:
            event_type = event.type()
            if event_type == QEvent.Type.KeyPress and event.key() == Qt.Key_Escape:
                self._hide_city_editor()
                return True
            if event_type == QEvent.Type.FocusOut:
                self._hide_city_editor()
                return True
        return super().eventFilter(watched, event)

    def _show_city_editor(self) -> None:
        self._city_edit.setText(self._city)
        stack = self._city_button.parent()
        if isinstance(stack, QStackedWidget):
            stack.setCurrentWidget(self._city_edit)
            self._city_edit.setFocus()
            self._city_edit.selectAll()

    def _hide_city_editor(self) -> None:
        stack = self._city_edit.parent()
        if isinstance(stack, QStackedWidget):
            stack.setCurrentWidget(self._city_button)

    def _apply_city_from_editor(self) -> None:
        candidate = self._city_edit.text().strip()
        if not candidate:
            self._hide_city_editor()
            return
        if self._on_city_change is not None:
            self._city = self._on_city_change(candidate)
        else:
            self._city = candidate
        self._city_button.setText(self._city)
        self._hide_city_editor()
        self._weather_fetch_started = False
        self._start_weather_fetch()

    # ------------------------------------------------------------------ media

    @staticmethod
    def _icon_tint() -> str:
        from hellsaiz_pc_ai.app import design

        return design.active_theme().text_primary

    def _build_media_card(self) -> None:
        media_card = self._make_card_frame()

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(self._title_label("Музыка"))
        title_row.addStretch(1)
        self._player_state = QLabel("")
        self._player_state.setObjectName("mediaState")
        title_row.addWidget(self._player_state)
        media_card.layout().addLayout(title_row)

        cover_row = QHBoxLayout()
        cover_row.setSpacing(12)
        self._media_cover = PulseCover()
        self._media_cover.clicked.connect(self._open_player)
        cover_row.addWidget(self._media_cover, 0, Qt.AlignmentFlag.AlignVCenter)
        cover_column = QVBoxLayout()
        cover_column.setSpacing(2)
        self._media_track = QLabel("Плеер не запущен")
        self._media_track.setObjectName("mediaTrack")
        self._media_track.setWordWrap(False)
        cover_column.addWidget(self._media_track)
        self._media_artist = QLabel("Открой Яндекс Музыку")
        self._media_artist.setObjectName("mediaArtist")
        self._media_artist.setWordWrap(False)
        cover_column.addWidget(self._media_artist)
        cover_column.addStretch(1)
        cover_row.addLayout(cover_column, 1)
        media_card.layout().addLayout(cover_row)
        media_card.layout().addStretch(1)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(8)
        self._media_elapsed = QLabel("0:00")
        self._media_elapsed.setObjectName("mediaTime")
        self._media_duration = QLabel("0:00")
        self._media_duration.setObjectName("mediaTime")
        self._media_progress = MediaProgressBar()
        self._media_progress.setToolTip("Клик по полосе — перемотка")
        self._media_progress.seek_requested.connect(self._seek_media)
        progress_row.addWidget(self._media_elapsed)
        progress_row.addWidget(self._media_progress, 1)
        progress_row.addWidget(self._media_duration)
        media_card.layout().addLayout(progress_row)

        # Real system volume (pycaw); the row hides when Windows Volume API is absent.
        from hellsaiz_pc_ai.app.yandex_music import set_system_volume, system_volume

        volume_row = QHBoxLayout()
        volume_row.setSpacing(8)
        volume_icon = QLabel("🔊")
        self._media_volume_icon = volume_icon
        volume_icon.setObjectName("mediaVolumeIcon")
        volume_row.addWidget(volume_icon)
        self._media_volume = QSlider(Qt.Orientation.Horizontal)
        self._media_volume.setObjectName("mediaVolume")
        self._media_volume.setRange(0, 100)
        current_volume = system_volume()
        self._media_volume.setEnabled(current_volume is not None)
        if current_volume is not None:
            self._media_volume.setValue(current_volume)
        self._media_volume.valueChanged.connect(lambda value: set_system_volume(int(value)))
        self._media_volume.setToolTip("Громкость Windows")
        volume_row.addWidget(self._media_volume, 1)
        media_card.layout().addLayout(volume_row)
        self._media_source = QLabel("")
        self._media_source.setObjectName("mediaSource")
        media_card.layout().addWidget(self._media_source)

        controls_row = QHBoxLayout()
        controls_row.setSpacing(12)
        controls_row.addStretch(1)
        self._media_back_button = self._icon_button(
            "mediaButton", media_back_icon(self._icon_tint()), "Предыдущий трек"
        )
        self._media_back_button.clicked.connect(lambda: self._send_media_command("back"))
        controls_row.addWidget(self._media_back_button)
        self._media_play_button = QPushButton()
        self._media_play_button.setObjectName("mediaPlayButton")
        self._media_play_button.setIcon(media_play_icon(TEXT_ON_ACCENT))
        self._media_play_button.setToolTip("Играть или пауза")
        from hellsaiz_pc_ai.app import design as _design

        _accent = _design.active_theme()
        self._media_play_button.setStyleSheet(
            f"QPushButton {{ background: {_accent.accent}; border: 0;"
            f" border-radius: 22px; padding: 0; }}"
            f"QPushButton:hover {{ background: {_accent.accent_hover}; }}"
            f"QPushButton:pressed {{ background: {_accent.accent_pressed}; }}"
        )
        self._media_play_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._media_play_button.setFixedSize(44, 44)
        self._media_play_button.clicked.connect(self._toggle_media)
        controls_row.addWidget(self._media_play_button)
        self._media_next_button = self._icon_button(
            "mediaButton", media_next_icon(self._icon_tint()), "Следующий трек"
        )
        self._media_next_button.clicked.connect(lambda: self._send_media_command("next"))
        controls_row.addWidget(self._media_next_button)
        controls_row.addStretch(1)
        for button in (self._media_back_button, self._media_next_button):
            button.setFixedSize(36, 36)
        media_card.layout().addLayout(controls_row)

        self._media_misses = 0
        self._media_sticky = False
        self._cache_restored = False
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(60)
        self._pulse_timer.timeout.connect(self._advance_pulse)

        self._media_position_seconds = 0.0
        self._media_duration_seconds = 0.0
        self._media_position_stamp = 0.0
        self._media_tick = QTimer(self)
        self._media_tick.setInterval(1000)
        self._media_tick.timeout.connect(self._advance_media_progress)

        self._player_timer = QTimer(self)
        self._player_timer.setInterval(2000)
        self._player_timer.timeout.connect(self._refresh_now_playing)
        logging.info("DashboardPage ctor: media card done.")

    @staticmethod
    def format_clock(seconds: float) -> str:
        total = max(0, int(seconds))
        return f"{total // 60}:{total % 60:02d}"

    def _set_media_timeline(self, position: float, duration: float) -> None:
        self._media_position_seconds = max(0.0, position)
        self._media_duration_seconds = max(0.0, duration)
        self._media_position_stamp = time.monotonic()
        self._render_media_progress()

    def _render_media_progress(self) -> None:
        duration = max(0.0, self._media_duration_seconds)
        position = min(self._media_position_seconds, duration if duration else self._media_position_seconds)
        self._media_elapsed.setText(self.format_clock(position))
        self._media_duration.setText(self.format_clock(duration))
        has_duration = duration > 0
        self._media_progress.setVisible(has_duration)
        self._media_duration.setVisible(has_duration)
        self._media_progress.set_progress(
            (position / duration) if has_duration else 0.0
        )

    def _advance_media_progress(self) -> None:
        if not getattr(self, "_media_playing", False) or self._media_duration_seconds <= 0:
            return
        elapsed = time.monotonic() - self._media_position_stamp
        self._media_position_seconds = min(self._media_duration_seconds, self._media_position_seconds + elapsed)
        self._media_position_stamp = time.monotonic()
        self._render_media_progress()

    def _advance_pulse(self) -> None:
        cover = getattr(self, "_media_cover", None)
        if cover is not None:
            cover.advance()

    def _sync_media_tick(self, playing: bool) -> None:
        tick = getattr(self, "_media_tick", None)
        if tick is None:
            return
        if playing and not tick.isActive():
            self._media_position_stamp = time.monotonic()
            tick.start()
        elif not playing and tick.isActive():
            tick.stop()

    def _set_pulse_playing(self, playing: bool) -> None:
        self._sync_media_tick(playing)
        cover = getattr(self, "_media_cover", None)
        if cover is not None:
            cover.set_playing(playing)
        timer = getattr(self, "_pulse_timer", None)
        if timer is None:
            return
        if playing and not timer.isActive():
            timer.start()
        elif not playing and timer.isActive():
            timer.stop()

    def _set_cover(self, artwork: bytes, has_track: bool) -> None:
        """Compatibility shim: the pulse plate owns the artwork now."""
        cover = getattr(self, "_media_cover", None)
        if cover is None:
            return
        if artwork:
            cover.set_artwork(artwork)
        elif not has_track:
            cover.set_artwork(b"")

    def _refresh_now_playing(self) -> None:
        """Cheap fallback probe; never overrides a live media session."""
        if not hasattr(self, "_media_track"):
            return
        if getattr(self, "_media_sticky", False):
            return
        try:
            playing = now_playing()
        except Exception:  # noqa: BLE001 - the player probe must never break the page
            logging.debug("Now playing probe failed", exc_info=True)
            playing = None
        if playing is not None and playing.has_track:
            lowered = playing.display_line().casefold()
            if self.SERVICE_TITLE_RE.search(lowered):
                playing = None
        if playing is None or not playing.has_track:
            self._media_track.setText("Плеер не запущен")
            self._media_artist.setText("Открой Яндекс Музыку")
            self._player_state.setText("")
            self._set_cover(b"", False)
            for widget in (self._media_progress, self._media_elapsed, self._media_duration):
                widget.setVisible(False)
            for button in (
                self._media_back_button,
                self._media_play_button,
                self._media_next_button,
            ):
                button.setEnabled(False)
            return
        for button in (
            self._media_back_button,
            self._media_play_button,
            self._media_next_button,
        ):
            button.setEnabled(True)
        self._media_track.setText(playing.display_line())
        self._media_artist.setText("Яндекс Музыка · системные медиа-клавиши")
        self._player_state.setText(
            "играет" if getattr(self, "_media_playing", False) else "пауза"
        )

    def _open_player(self) -> None:
        result = open_or_focus_player()
        if result == "focused":
            self._player_state.setText("окно открыто")
            return
        if result == "launched":
            self._player_state.setText("запускаю")
            self._media_track.setText("Открываю Яндекс Музыку…")
            self._media_artist.setText("Трек появится через секунду")
            QTimer.singleShot(4000, self._refresh_now_playing)
            return
        self._media_track.setText("Яндекс Музыка не найдена")
        self._media_artist.setText(
            "Установи приложение «Яндекс Музыка» — карточка подхватит трек"
        )

    def _ensure_media_thread(self) -> None:
        thread = getattr(self, "_media_thread", None)
        if thread is not None and thread.isRunning():
            return
        self._media_thread = MediaPollThread(self)
        self._media_thread.session_ready.connect(self._apply_media_session)
        self._media_thread.start()

    def _stop_media_thread(self) -> None:
        thread = getattr(self, "_media_thread", None)
        if thread is None:
            return
        thread.stop()
        thread.wait(3000)
        self._media_thread = None

    GENERIC_TITLES = ("яндекс музыка", "собираю музыку", "yandex music", "реклама")

    SERVICE_TITLE_RE = re.compile(r"собира\w*\s+музыку|яндекс\s*музык|yandex\s*music|реклама")

    @classmethod
    def _is_meaningful(cls, session: object) -> bool:
        """Ignore service titles (app name, radio promos) so the track never flickers."""
        title = str(getattr(session, "title", "") or "").strip().casefold()
        if not title or title in cls.GENERIC_TITLES:
            return False
        if cls.SERVICE_TITLE_RE.search(title):
            return False
        return getattr(session, "has_track", False)

    def _media_cache_file(self):
        from hellsaiz_pc_ai.config import user_data_dir

        return user_data_dir() / "media_last.json"

    def _restore_cached_track(self) -> None:
        """Show the last known track once, when the player is not running."""
        if getattr(self, "_cache_restored", False):
            return
        self._cache_restored = True
        if getattr(self, "_media_sticky", False):
            return
        from hellsaiz_pc_ai.app.media_cache import load_track

        cached = load_track(self._media_cache_file())
        if cached is None:
            return
        self._media_track.setText(cached.display_line())
        self._media_artist.setText("последний трек · плеер не запущен")
        self._set_cover(b"", True)
        self._media_sticky = False

    def _store_cached_track(self, session: object) -> None:
        from hellsaiz_pc_ai.app.media_cache import CachedTrack, save_track

        save_track(
            self._media_cache_file(),
            CachedTrack(
                title=str(getattr(session, "title", "") or ""),
                artist=str(getattr(session, "artist", "") or ""),
                status=str(getattr(session, "status", "") or ""),
                position_seconds=float(getattr(session, "position_seconds", 0.0) or 0.0),
                duration_seconds=float(getattr(session, "duration_seconds", 0.0) or 0.0),
            ),
        )

    def _apply_media_session(self, session: object) -> None:
        """Update the player card from a session snapshot (no blocking IO).

        A single empty probe (pause, app switch, COM hiccup) must not wipe the
        card: the last track stays until several consecutive misses.
        """
        if session is not None and self._is_meaningful(session):
            self._media_misses = 0
            self._media_sticky = True
            for button in (
                self._media_back_button,
                self._media_play_button,
                self._media_next_button,
            ):
                button.setEnabled(True)
            self._media_track.setText(session.display_line())
            source = "Яндекс Музыка" if "yandex" in session.app.casefold() else session.app
            self._media_artist.setText(session.clean_artist() or source)
            self._media_source.setText(f"источник: {source}")
            self._player_state.setText(session.status)
            artwork = getattr(session, "artwork", b"")
            if artwork:
                self._media_cover.set_artwork(artwork)
            self._set_media_timeline(
                float(getattr(session, "position_seconds", 0.0) or 0.0),
                float(getattr(session, "duration_seconds", 0.0) or 0.0),
            )
            self._media_playing = session.status == "играет"
            self._store_cached_track(session)
            self._set_pulse_playing(self._media_playing)
            icon = (
                media_pause_icon(TEXT_ON_ACCENT)
                if self._media_playing
                else media_play_icon(TEXT_ON_ACCENT)
            )
            self._media_play_button.setIcon(icon)
            return
        misses = getattr(self, "_media_misses", 0) + 1
        self._media_misses = misses
        if misses < 8 and getattr(self, "_media_track", None) is not None:
            # Keep the last known track on screen; only update pause/play state.
            if getattr(session, "status", "") in {"пауза", "играет"}:
                self._player_state.setText(session.status)
            return
        self._media_sticky = False
        self._media_track.setText("Плеер не запущен")
        self._media_artist.setText("Открой Яндекс Музыку")
        self._media_source.setText("")
        self._player_state.setText("")
        self._set_pulse_playing(False)
        self._set_media_timeline(0.0, 0.0)
        self._media_cover.set_artwork(b"")
        for button in (
            self._media_back_button,
            self._media_play_button,
            self._media_next_button,
        ):
            button.setEnabled(False)

    def _seek_media(self, fraction: float) -> None:
        from hellsaiz_pc_ai.app.yandex_music import seek_playback

        duration = max(0.0, float(self._media_duration_seconds))
        if duration <= 0:
            return
        target = max(0.0, min(duration, float(fraction) * duration))
        if seek_playback(target):
            self._set_media_timeline(target, duration)

    def _start_player_watch(self) -> None:
        self._restore_cached_track() if not getattr(self, "_media_sticky", False) else None
        self._refresh_now_playing()
        if not self._player_timer.isActive():
            self._player_timer.start()

    def _stop_player_watch(self) -> None:
        if getattr(self, "_player_timer", None) is not None and self._player_timer.isActive():
            self._player_timer.stop()

    def _send_media_command(self, action: str) -> None:
        """Control the player for real: SMTC first, media key as a fallback."""
        if not control_playback(action):
            self._player_state.setText("плеер не отвечает")

    def _toggle_media(self) -> None:
        # The session stays the single source of truth: no optimistic flip, the
        # next poll (<=2 s) updates icon, status and timeline together.
        self._send_media_command("toggle")

    def refresh_reminders(self) -> None:
        """Reminders now live on their own page; kept as a no-op for callers."""
        return

    # ------------------------------------------------------------------ quick commands

    def _build_quick_commands_card(self) -> None:
        card = self._make_card_frame()
        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(self._title_label("Быстрые команды"))
        title_row.addStretch(1)
        card.layout().addLayout(title_row)

        capsule_row = QHBoxLayout()
        capsule_row.setSpacing(8)
        self._quick_input = QLineEdit()
        self._quick_input.setObjectName("quickCommandInput")
        self._quick_input.setPlaceholderText("Спросить Hellsaiz…")
        self._quick_input.setMinimumHeight(38)
        self._quick_input.returnPressed.connect(self._send_quick_command)
        self._quick_input.installEventFilter(self)
        capsule_row.addWidget(self._quick_input, 1)
        send_button = self._icon_button("mediaButton", send_light_icon(), "Отправить в чат")
        send_button.clicked.connect(self._send_quick_command)
        capsule_row.addWidget(send_button)
        card.layout().addLayout(capsule_row)

        card.layout().addStretch(1)
        # 2x2 grid: four chips fit any card width without clipping.
        chips_row = QGridLayout()
        chips_row.setHorizontalSpacing(6)
        chips_row.setVerticalSpacing(6)
        for index, (label, command, icon_name) in enumerate(self.QUICK_COMMANDS):
            chip = QToolButton()
            chip.setObjectName("quickChip")
            chip.setText(label)
            chip.setIcon(load_icon(icon_name, design.active_theme().accent))
            chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _checked=False, cmd=command: self._use_quick_chip(cmd))
            chips_row.addWidget(chip, index // 2, index % 2)
        chips_row.setColumnStretch(2, 1)
        card.layout().addLayout(chips_row)
        self._recent_layout = QHBoxLayout()
        self._recent_layout.setSpacing(6)
        self._recent_chips: list[QPushButton] = []
        card.layout().addLayout(self._recent_layout)
        hint = QLabel("Enter — отправить, Esc — сбросить")
        hint.setObjectName("dashboardCardNote")
        self._quick_hint = hint
        card.layout().addWidget(hint)
        self._refresh_recent_commands()
        logging.info("DashboardPage ctor: quick commands card done.")

    def _refresh_recent_commands(self) -> None:
        while self._recent_layout.count():
            item = self._recent_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._recent_chips.clear()
        recent = load_recent()
        if not recent:
            return
        caption = QLabel("Недавние:")
        caption.setObjectName("dashboardCardNote")
        self._recent_layout.addWidget(caption)
        for command in recent:
            chip = QPushButton(command if len(command) <= 22 else command[:21] + "…")
            chip.setObjectName("chatQuickCommand")
            chip.setToolTip(f"Повторить: {command}")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _checked=False, text=command: self._repeat_command(text))
            self._recent_layout.addWidget(chip)
            self._recent_chips.append(chip)
        self._recent_layout.addStretch(1)

    def _repeat_command(self, command: str) -> None:
        self._quick_input.setText(command)
        self._send_quick_command()

    def _use_quick_chip(self, command: str) -> None:
        self._quick_input.setText(command)
        self._quick_input.setFocus()
        self._quick_input.setCursorPosition(len(command))

    def _send_quick_command(self) -> None:
        command = self._quick_input.text().strip()
        if not command:
            return
        self._quick_input.clear()
        add_recent(command)
        self._refresh_recent_commands()
        self._on_send(command)
        self._on_open_chat()

    # ------------------------------------------------------------------ system

    def _build_system_card(self) -> None:
        card = self._make_card_frame()
        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(self._title_label("Система"))
        title_row.addStretch(1)
        card.layout().addLayout(title_row)

        self._system_rows: dict[str, dict[str, Any]] = {}
        self._system_bars_layout = QVBoxLayout()
        self._system_bars_layout.setSpacing(6)
        for name, caption in (
            ("CPU", "CPU"),
            ("RAM", "RAM"),
            ("GPU", "GPU"),
            ("VRAM", "VRAM"),
            ("DISK", "Диск"),
        ):
            row = QHBoxLayout()
            row.setSpacing(8)
            label = QLabel(caption)
            label.setObjectName("systemRowLabel")
            row.addWidget(label, 0, Qt.AlignmentFlag.AlignLeft)
            bar = QProgressBar()
            bar.setObjectName("systemBar")
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setTextVisible(False)
            bar.setFixedHeight(5)
            row.addWidget(bar, 1)
            value = QLabel("—")
            value.setObjectName("systemBarValue")
            row.addWidget(value, 0, Qt.AlignmentFlag.AlignRight)
            self._system_bars_layout.addLayout(row)
            self._system_rows[name] = {
                "widgets": (label, bar, value),
                "bar": bar,
                "value": value,
            }
        self._system_rows["TEMP"] = {
            "widgets": (),
            "bar": None,
            "value": QLabel(""),
        }
        card.layout().addLayout(self._system_bars_layout)
        card.layout().addStretch(1)
        self._system_comment = QLabel(system_comment(None))
        self._system_comment.setObjectName("dashboardCardNote")
        self._system_comment.setWordWrap(True)
        card.layout().addWidget(self._system_comment)
        logging.info("DashboardPage ctor: system card done.")

    def _refresh_metrics(self) -> None:
        metrics = extended_snapshot()
        cpu = metrics.cpu or 0.0
        values = {
            "CPU": metrics.cpu,
            "RAM": metrics.ram,
            "GPU": metrics.gpu,
            "VRAM": metrics.vram_percent,
            "DISK": metrics.disk_percent,
        }
        for name, value in values.items():
            row = self._system_rows.get(name)
            if row is None:
                continue
            bar = row["bar"]
            label = row["value"]
            if value is None:
                # Honest "not available" instead of a fake number.
                bar.setValue(0)
                bar.setVisible(False)
                label.setText("Недоступно")
                label.setProperty("metricState", "unavailable")
            else:
                bar.setVisible(True)
                bar.setValue(int(round(value)))
                label.setText(f"{int(round(value))}%")
                state = "critical" if value >= 90 else ("warn" if value >= 75 else "ok")
                label.setProperty("metricState", state)
                self._flash_widget(label)
            label.style().unpolish(label)
            label.style().polish(label)
        temp_row = self._system_rows.get("TEMP")
        if temp_row is not None:
            temperature = metrics.temperature
            temp_row["value"].setText(
                "Температура: недоступна" if temperature is None else f"Температура: {temperature:.0f}°C"
            )
        self._system_comment.setText(system_comment(cpu))

    # ------------------------------------------------------------------ last reply

    def _build_last_reply_card(self) -> None:
        card = self._make_card_frame()
        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(self._title_label("Последний ответ"))
        title_row.addStretch(1)
        card.layout().addLayout(title_row)

        self._last_reply_text = _ClickableLabel(last_reply_empty_note())
        self._last_reply_text.setObjectName("lastReplyText")
        self._last_reply_text.setWordWrap(True)
        self._last_reply_text.setCursor(Qt.CursorShape.PointingHandCursor)
        self._last_reply_text.clicked.connect(self._on_open_chat)
        card.layout().addWidget(self._last_reply_text)
        self._last_reply_time = QLabel("")
        self._last_reply_time.setObjectName("lastReplyTime")
        card.layout().addWidget(self._last_reply_time)
        self._last_reply_hint = QLabel("Продолжить чат →")
        self._last_reply_hint.setObjectName("lastReplyHint")
        self._last_reply_hint.setCursor(Qt.CursorShape.PointingHandCursor)
        self._last_reply_hint.hide()
        card.layout().addWidget(self._last_reply_hint)
        self._last_reply_status = QLabel("")
        self._last_reply_status.setObjectName("lastReplyStatus")
        card.layout().addWidget(self._last_reply_status)
        actions_row = QHBoxLayout()
        actions_row.setSpacing(6)
        open_button = QPushButton("Открыть в чате")
        open_button.setObjectName("secondaryButton")
        open_button.clicked.connect(self._on_open_chat)
        copy_button = QPushButton("Копировать")
        copy_button.setObjectName("secondaryButton")
        copy_button.clicked.connect(self._copy_last_reply)
        repeat_button = QPushButton("Повторить")
        repeat_button.setObjectName("secondaryButton")
        repeat_button.clicked.connect(self._repeat_last_reply)
        actions_row.addWidget(open_button)
        actions_row.addWidget(copy_button)
        actions_row.addWidget(repeat_button)
        actions_row.addStretch(1)
        card.layout().addLayout(actions_row)
        card.layout().addStretch(1)
        logging.info("DashboardPage ctor: last reply card done.")

    def _copy_last_reply(self) -> None:
        from PySide6.QtWidgets import QApplication

        text = self._last_reply_text.text().strip()
        if text:
            QApplication.clipboard().setText(text)

    def _repeat_last_reply(self) -> None:
        text = self._last_reply_raw.strip()
        if text and self._on_send is not None:
            self._on_send(text)

    def set_last_reply(self, text: str, when: datetime | None = None, status: str = "") -> None:
        self._last_reply_raw = str(text or "")
        status_label = getattr(self, "_last_reply_status", None)
        if status_label is not None:
            status_label.setText(status)
        hint = getattr(self, "_last_reply_hint", None)
        if hint is not None:
            hint.setVisible(bool(str(text or "").strip()))
        """Called from the desktop shell whenever the assistant answers."""
        clean = " ".join((text or "").split())
        if clean:
            if len(clean) > self.LAST_REPLY_LIMIT:
                clean = clean[: self.LAST_REPLY_LIMIT].rstrip() + "…"
            self._last_reply_text.setText(clean)
            self._last_reply_time.setText(
                (when or datetime.now()).strftime("%H:%M")
            )
            self._last_reply_text.setEnabled(True)
        else:
            self._last_reply_text.setText(last_reply_empty_note())
            self._last_reply_time.setText("")

    # ------------------------------------------------------------------ weather worker

    def _start_weather_fetch(self) -> None:
        if self._weather_worker is not None and self._weather_worker.isRunning():
            return
        self._weather_finished = False
        self._weather_condition.setText("—")
        self._weather_note.setText(f"обновляю погоду для {self._city}…")
        self._weather_skeleton.setVisible(not getattr(self, "_compact_mode", False))
        self._weather_skeleton.start()
        worker = WeatherWorker(self._city)
        worker.setObjectName("weather_worker")
        self._weather_worker = worker

        def on_completed(report: WeatherReport) -> None:
            self._weather_finished = True
            self._weather_condition.setText(report.condition.capitalize())
            self._weather_icon.set_dimmed(False)
            self._weather_icon.set_icon(
                map_weather_icon(report.condition, datetime.now().hour)
            )
            self._weather_temperature.setText(_temperature_text(report.temperature))
            self._weather_note.setText(
                " · ".join(self._weather_details(report))
            )
            self._rebuild_forecast(report)
            payload = {
                "city": self._city,
                "condition": self._weather_condition.text(),
                "temperature": self._weather_temperature.text(),
                "details": self._weather_note.text(),
            }
            save_weather_cache(payload)
            self._weather_updated.setText(updated_label(load_weather_cache() or payload))
            self._lock_card_minimum(self._weather_card)

        def on_failed(message: str) -> None:
            # The technical reason stays in the log; the card shows a human hint.
            logging.warning("Weather fetch failed: %s", message)
            self._weather_finished = True
            self._apply_cached_weather()

        def on_timeout() -> None:
            if self._weather_finished:
                return
            self._weather_finished = True
            self._apply_cached_weather()

        def on_city_missing(city: str) -> None:
            self._weather_finished = True
            self._weather_condition.setText("город не найден")
            self._weather_temperature.setText("—")
            self._weather_icon.set_dimmed(True)
            self._clear_forecast()
            self._weather_note.setText(f"Города «{city}» нет в базе — проверь название.")
            self._weather_updated.setText("")

        worker.completed.connect(on_completed)
        worker.failed.connect(on_failed)
        worker.city_missing.connect(on_city_missing)
        worker.finished.connect(
            lambda: self._weather_workers_clear(worker)
        )
        worker.start()
        QTimer.singleShot(15000, on_timeout)

    def _stop_weather_skeleton(self) -> None:
        skeleton = getattr(self, "_weather_skeleton", None)
        if skeleton is not None:
            skeleton.stop()
            skeleton.setVisible(False)

    def _apply_cached_weather(self) -> None:
        """Offline state: show the saved report, or a human empty state."""
        cached = load_weather_cache()
        self._clear_forecast()
        if not cached:
            self._weather_condition.setText("нет сети")
            self._weather_temperature.setText("—")
            self._weather_icon.set_dimmed(True)
            self._weather_note.setText("Погода появится, когда появится сеть.")
            self._weather_updated.setText("")
            self._lock_card_minimum(self._weather_card)
            return
        self._weather_condition.setText(str(cached.get("condition") or "нет сети"))
        self._weather_temperature.setText(str(cached.get("temperature") or "—"))
        self._weather_icon.set_dimmed(True)
        self._weather_note.setText("Нет соединения — показаны сохранённые данные")
        self._weather_updated.setText(updated_label(cached))
        self._lock_card_minimum(self._weather_card)

    @staticmethod
    def _weather_details(report: WeatherReport) -> list[str]:
        detail: list[str] = []
        if report.apparent is not None:
            detail.append(f"ощущается как {_temperature_text(report.apparent)}")
        if report.wind is not None:
            detail.append(f"ветер {report.wind:.0f} км/ч")
        if report.humidity is not None:
            detail.append(f"влажность {report.humidity:.0f}%")
        return detail

    def _clear_forecast(self) -> None:
        while self._weather_forecast_layout.count():
            item = self._weather_forecast_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _rebuild_forecast(self, report: WeatherReport) -> None:
        self._clear_forecast()
        # Three compact chips in a row keep the card short on small screens.
        for day, temperature in report.forecast_items()[:3]:
            self._weather_forecast_layout.addWidget(
                _forecast_chip(day, temperature)
            )
        self._weather_forecast_layout.addStretch(1)

    def _weather_workers_clear(self, worker: WeatherWorker) -> None:
        if self._weather_worker is worker:
            self._weather_worker = None

    def _flash_widget(self, widget: QWidget) -> None:
        """Soft 180 ms opacity pulse on a value change (skipped when motion is off)."""
        if _reduce_motion():
            return
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.35)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", widget)
        animation.setDuration(180)
        animation.setStartValue(0.35)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutQuad)

        def finish() -> None:
            try:
                widget.setGraphicsEffect(None)
            except RuntimeError:
                return

        animation.finished.connect(finish)
        widget._flash_animation = animation
        animation.start()

    def shutdown(self) -> None:
        """Stop every background worker; called from app.aboutToQuit."""
        for timer_name in ("_metrics_timer", "_pulse_timer"):
            timer = getattr(self, timer_name, None)
            if timer is not None and timer.isActive():
                timer.stop()
        self._stop_player_watch()
        self._stop_media_thread()
        worker = self._weather_worker
        self._weather_worker = None
        if worker is None:
            return
        try:
            if worker.isRunning():
                worker.quit()
                if not worker.wait(2000):
                    worker.terminate()
                    worker.wait(1000)
        except RuntimeError:
            pass

    @staticmethod
    def _lock_card_minimum(card: QWidget) -> None:
        """Raise a card's minimum height to its natural (size-hint) height."""
        layout = card.layout()
        if layout is None:
            return
        layout.activate()
        natural = max(
            layout.sizeHint().height(),
            layout.minimumSize().height(),
            layout.heightForWidth(card.width()) if card.width() > 0 else 0,
        )
        if natural > card.minimumHeight():
            card.setMinimumHeight(natural)

    def _lock_card_minimums(self) -> None:
        """Cards never shrink below their content, so labels cannot overlap."""
        for card in self._cards:
            self._lock_card_minimum(card)

    def showEvent(self, event: Any) -> None:  # noqa: N802 (Qt naming)
        super().showEvent(event)
        QTimer.singleShot(0, self._lock_card_minimums)
        QTimer.singleShot(20, lambda: self._relayout_grid(self._grid_scroll.viewport().width(), force=True))
        if not self._weather_fetch_started:
            self._weather_fetch_started = True
            QTimer.singleShot(300, self._start_weather_fetch)
        if not self._metrics_timer.isActive():
            self._refresh_metrics()
            self._metrics_timer.start()
        self._start_player_watch()
        QTimer.singleShot(2500, self._ensure_media_thread)

    def hideEvent(self, event: Any) -> None:  # noqa: N802 (Qt naming)
        super().hideEvent(event)
        if self._metrics_timer.isActive():
            self._metrics_timer.stop()
        self._stop_player_watch()
        self._set_pulse_playing(False)
        self._stop_media_thread()
