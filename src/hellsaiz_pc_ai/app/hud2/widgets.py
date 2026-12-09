"""HUD 3 building blocks.

Small, composable widgets that every screen is assembled from: cards, rail and
sidebar buttons, the command bar, chips, status pills and section headers. They
share one look and one set of hover/press/focus transitions.
"""

from __future__ import annotations

import random

from PySide6.QtCore import (
    Property,
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app import fx_bridge
from hellsaiz_pc_ai.app.hud2 import icons as hud_icons
from hellsaiz_pc_ai.app.hud2 import motion
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T


# --------------------------------------------------------------------------- typography
def apply_tabular_figures(widget: QWidget) -> bool:
    """Give a widget equal-width digits.

    Counters (clock, elapsed time, percentages) visibly twitch with proportional
    figures, because "1" is narrower than "8". Tabular figures are what separates
    a number that changes from text that does not.
    """
    try:
        font = widget.font()
        font.setFeature(QFont.Tag("tnum"), 1)
        widget.setFont(font)
        return True
    except (AttributeError, RuntimeError, TypeError):
        return False


def _tabular(font: QFont) -> QFont:
    try:
        font.setFeature(QFont.Tag("tnum"), 1)
    except (AttributeError, RuntimeError, TypeError):
        pass
    return font


class ElidedLabel(QLabel):
    """QLabel that elides with an ellipsis instead of clipping its text.

    A wrapped label inside a card whose height is fixed by a neighbour simply
    gets cut off; eliding keeps one readable line and the full text in the
    tooltip.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__("", parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def full_text(self) -> str:
        return self._full

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        self._full = str(text)
        self.setToolTip(self._full)
        self._apply()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        available = max(0, self.width() - 2)
        if available <= 0:
            super().setText(self._full)
            return
        super().setText(
            self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, available)
        )


_GRAIN: QPixmap | None = None


def grain_tile() -> QPixmap:
    """A tiny deterministic noise tile: the quality tell of real glass.

    Built once and tiled by the painter; the speckles are 4–10/255 alpha, so the
    surface gains texture without visible pattern or contrast loss.
    """
    global _GRAIN
    if _GRAIN is not None:
        return _GRAIN
    size = 64
    tile = QPixmap(size, size)
    tile.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tile)
    randomiser = random.Random(20261208)
    for y in range(size):
        for x in range(size):
            if randomiser.random() < 0.07:
                painter.setPen(QColor(255, 255, 255, randomiser.randint(4, 10)))
                painter.drawPoint(x, y)
    painter.end()
    _GRAIN = tile
    return tile


# --------------------------------------------------------------------------- labels
def label(text: str, role: str = "body", parent: QWidget | None = None) -> QLabel:
    widget = QLabel(text, parent)
    widget.setObjectName(f"hud-{role}")
    return widget


class SectionHeader(QWidget):
    """Title + optional one-line description, used at the top of a section."""

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(label(title, "section"))
        if subtitle:
            layout.addWidget(label(subtitle, "caption"))


# --------------------------------------------------------------------------- surfaces
class Card(QFrame):
    """A quiet surface: one fill, one hairline, one radius, optional hover lift."""

    clicked = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        padding: int = 16,
        spacing: int = 10,
        interactive: bool = False,
        hoverable: bool = False,
        radius: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hudCard")
        self._radius = radius if radius is not None else T.r_lg
        self._interactive = interactive
        self._hoverable = hoverable or interactive
        self._hover = 0.0
        self._hover_anim = None
        self._fx_key = f"{id(self):x}"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(spacing)
        if interactive:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        if self._hoverable:
            self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    # hover fades the surface toward surface_high instead of jumping
    def _animate_hover(self, target: float) -> None:
        if motion.reduce_motion():
            self.set_hover(target)
            return
        effect = "hover.in" if target > self._hover else "hover.out"
        if fx_bridge.animate_property(
            f"fx.hover:{self._fx_key}",
            effect,
            self,
            b"hoverLevel",
            self._hover,
            target,
            context="hover",
        ):
            return
        self.set_hover(target)

    def get_hover(self) -> float:  # for the animation property
        return self._hover

    def set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hoverLevel = Property(float, get_hover, set_hover)  # noqa: N815 - Qt property

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        if self._hoverable:
            self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        if self._hoverable:
            self._animate_hover(0.0)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._interactive and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = float(self._radius)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        # glass: translucent vertical gradient + a brighter rim on hover
        top = 16.0 + 10.0 * self._hover
        bottom = 7.0 + 6.0 * self._hover
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0.0, QColor(255, 255, 255, int(top)))
        gradient.setColorAt(1.0, QColor(255, 255, 255, int(bottom)))
        painter.fillPath(path, gradient)

        rim = QColor(255, 255, 255, int(28 + 26 * self._hover))
        painter.setPen(QPen(rim, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # inner top highlight: the glass edge catching light
        highlight = QPainterPath()
        highlight.addRoundedRect(
            QRectF(rect.left() + 1, rect.top() + 1, rect.width() - 2, rect.height() - 2),
            radius - 1,
            radius - 1,
        )
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.drawLine(
            QPointF(rect.left() + radius, rect.top() + 1.5),
            QPointF(rect.right() - radius, rect.top() + 1.5),
        )

        # a hint of the accent in the top-left corner, like light through glass
        if self._interactive:
            glow = QRadialGradient(
                QPointF(rect.left() + rect.width() * 0.2, rect.top()),
                rect.width() * 0.6,
            )
            accent = QColor(T.accent)
            accent.setAlpha(int(10 + 16 * self._hover))
            glow.setColorAt(0.0, accent)
            glow.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.fillPath(path, glow)

        # grain: static 64 px noise, clipped to the card shape
        painter.save()
        painter.setClipPath(path)
        painter.drawTiledPixmap(self.rect(), grain_tile())
        painter.restore()
        painter.end()


class CardTitle(QWidget):
    """Card header: optional icon, title, right-side accessory slot."""

    def __init__(
        self,
        title: str,
        icon_name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(8)
        if icon_name:
            glyph = QLabel()
            glyph.setPixmap(hud_icons.pixmap(icon_name, T.text_soft, 16))
            glyph.setFixedSize(16, 16)
            self.row.addWidget(glyph, 0, Qt.AlignmentFlag.AlignVCenter)
        self.row.addWidget(label(title, "cardTitle"))
        self.row.addStretch(1)

    def add(self, widget: QWidget) -> None:
        self.row.addWidget(widget, 0, Qt.AlignmentFlag.AlignRight)


# --------------------------------------------------------------------------- navigation
class RailButton(QToolButton):
    """Icon-only rail button with a rounded active plate and an accent bar."""

    def __init__(self, icon_name: str, tooltip: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudRailButton")
        self.icon_name = icon_name
        self.setToolTip(tooltip)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 44)
        self.setIconSize(QSize(20, 20))
        self._refresh_icon()

    def set_active(self, active: bool) -> None:
        self.setChecked(active)
        self._refresh_icon()

    def _refresh_icon(self) -> None:
        colour = T.accent if self.isChecked() else T.text_soft
        self.setIcon(hud_icons.icon(self.icon_name, colour, 20))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        if self.isChecked():
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            gradient.setColorAt(0.0, QColor(255, 255, 255, 30))
            gradient.setColorAt(1.0, QColor(255, 255, 255, 12))
            painter.fillPath(path, gradient)
            painter.setPen(QPen(QColor(T.accent_line), 1.0))
            painter.drawPath(path)
            painter.fillRect(QRectF(0, rect.top() + 8, 3, rect.height() - 16), QColor(T.accent))
        elif self.underMouse():
            painter.fillPath(path, QColor(255, 255, 255, 14))
        super().paintEvent(event)


class SidebarItem(QPushButton):
    """Left-aligned row with icon, text and optional badge."""

    def __init__(
        self,
        text: str,
        icon_name: str = "",
        parent: QWidget | None = None,
        badge: str = "",
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hudSidebarItem")
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)
        if icon_name:
            self.setIcon(hud_icons.icon(icon_name, T.text_soft, 16))
            self.setIconSize(QSize(16, 16))
        self._badge = badge

    def set_badge(self, badge: str) -> None:
        self._badge = badge
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, T.r_sm, T.r_sm)
        if self.isChecked():
            painter.fillPath(path, QColor(T.surface_high))
            painter.fillRect(QRectF(0, 9, 3, 16), QColor(T.accent))
        elif self.underMouse():
            painter.fillPath(path, QColor(T.surface))
        painter.end()
        super().paintEvent(event)
        if self._badge:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            badge_rect = QRectF(self.width() - 34, 9, 22, 16)
            path = QPainterPath()
            path.addRoundedRect(badge_rect, 8, 8)
            painter.fillPath(path, QColor(T.surface_hover))
            painter.setPen(QColor(T.text_soft))
            font = painter.font()
            font.setPixelSize(9)
            painter.setFont(font)
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, self._badge)
            painter.end()


class IconButton(QToolButton):
    """Small square icon button used in headers and rows."""

    def __init__(
        self,
        icon_name: str,
        tooltip: str = "",
        colour: str = T.text_soft,
        size: int = 30,
        icon_size: int = 16,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hudIconButton")
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(size, size)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setIcon(hud_icons.icon(icon_name, colour, icon_size))


class PrimaryButton(QPushButton):
    def __init__(self, text: str, icon_name: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("hudPrimaryButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        if icon_name:
            self.setIcon(hud_icons.icon(icon_name, T.on_accent, 16))
            self.setIconSize(QSize(16, 16))


class GhostButton(QPushButton):
    def __init__(self, text: str, icon_name: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("hudGhostButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(30)
        if icon_name:
            self.setIcon(hud_icons.icon(icon_name, T.text_soft, 15))
            self.setIconSize(QSize(15, 15))


# --------------------------------------------------------------------------- command bar
class CommandBar(QFrame):
    """The one place to type: rounded field, hint, send and voice actions."""

    submitted = Signal(str)
    voice_clicked = Signal()

    def __init__(self, placeholder: str = "Спроси Hellsaiz…", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudCommandBar")
        self.setFixedHeight(56)
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)

        self.input = QLineEdit()
        self.input.setObjectName("hudCommandInput")
        self.input.setPlaceholderText(placeholder)
        self.input.returnPressed.connect(self._submit)
        self.input.installEventFilter(self)
        row.addWidget(self.input, 1)
        self.hint = QLabel("Ctrl K")
        self.hint.setObjectName("hudKeyHint")
        row.addWidget(self.hint, 0, Qt.AlignmentFlag.AlignVCenter)

        self.voice = IconButton("mic", "Голосовой ввод", T.text_soft, 34, 17)
        self.voice.clicked.connect(self.voice_clicked.emit)
        row.addWidget(self.voice)

        self.send = IconButton("send", "Отправить", T.on_accent, 34, 16)
        self.send.setStyleSheet(
            f"QToolButton#hudIconButton {{ background: {T.accent}; border-radius: 9px; }}"
            f"QToolButton#hudIconButton:hover {{ background: #A9E1FF; }}"
        )
        self.send.clicked.connect(self._submit)
        row.addWidget(self.send)
        # Every hover affordance has a focus equivalent: the bar grows an accent
        # ring through the effect layer instead of snapping its border.
        self._focus_level = 0.0
        self._focus_key = f"focus:{id(self):x}"

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self.input:
            if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self.input.clear()
                return True
            if event.type() == QEvent.Type.FocusIn:
                self._animate_focus(1.0)
            elif event.type() == QEvent.Type.FocusOut:
                self._animate_focus(0.0)
        return super().eventFilter(watched, event)

    def _submit(self) -> None:
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.submitted.emit(text)

    def _animate_focus(self, target: float) -> None:
        if not fx_bridge.animate_value(
            self._focus_key,
            "focus.ring",
            self._focus_level,
            float(target),
            self._set_focus_level,
            context="focus",
        ):
            self._set_focus_level(float(target))

    def _set_focus_level(self, value: float) -> None:
        self._focus_level = max(0.0, min(1.0, float(value)))
        self.update(self.rect())

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        # The field may already hold focus when the page is built (autofocus),
        # and then no FocusIn event ever arrives.
        if self.input.hasFocus() and self._focus_level <= 0.01:
            self._focus_level = 1.0
            self.update(self.rect())

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, T.r_xl, T.r_xl)
        painter.fillPath(path, QColor(T.surface))

        level = self._focus_level
        idle = QColor(255, 255, 255, 26)
        hot = QColor(T.accent_line)
        border = QColor(
            int(idle.red() + (hot.red() - idle.red()) * level),
            int(idle.green() + (hot.green() - idle.green()) * level),
            int(idle.blue() + (hot.blue() - idle.blue()) * level),
            int(idle.alpha() + (hot.alpha() - idle.alpha()) * level),
        )
        painter.setPen(QPen(border, 1.0))
        painter.drawPath(path)

        if level > 0.01:
            # A soft bloom outside the border, not a second border.
            bloom = QColor(T.accent)
            bloom.setAlpha(int(46 * level))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(bloom, 3.0))
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), T.r_xl, T.r_xl
            )
        painter.end()


# --------------------------------------------------------------------------- small bits
def chip(text: str, parent: QWidget | None = None) -> QPushButton:
    button = QPushButton(text, parent)
    button.setObjectName("hudChip")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFixedHeight(26)
    return button


class PulseArt(QWidget):
    """Album artwork with a soft beat halo in the cover's dominant colour.

    The beat phase comes from the effect layer's shared heartbeat: with HUD FX
    off the cover simply stays still, and the widget never owns a timer.
    """

    def __init__(self, size: int = 64, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudPulseArt")
        self._size = int(size)
        self.setFixedSize(self._size, self._size)
        self._art = QPixmap()
        self._colour = QColor(T.accent)
        self._phase = 0.0
        self._playing = False
        self._tick_key = f"pulse:{id(self):x}"
        self._running = False

    # -- data ---------------------------------------------------------------
    def set_artwork(self, artwork: bytes | None) -> None:
        pixmap = QPixmap()
        if artwork and pixmap.loadFromData(bytes(artwork)):
            inner = max(16, self._size - 8)
            scaled = pixmap.scaled(
                inner,
                inner,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            canvas = QPixmap(inner, inner)
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            path = QPainterPath()
            path.addRoundedRect(0, 0, inner, inner, 10, 10)
            painter.setClipPath(path)
            painter.drawPixmap(
                (inner - scaled.width()) // 2, (inner - scaled.height()) // 2, scaled
            )
            painter.end()
            self._art = canvas
            self._colour = self._dominant_colour(pixmap)
        else:
            self._art = QPixmap()
            self._colour = QColor(T.accent)
        self.update()

    @staticmethod
    def _dominant_colour(pixmap: QPixmap) -> QColor:
        image = pixmap.toImage().scaled(
            1, 1, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        return QColor(image.pixel(0, 0))

    def set_playing(self, playing: bool) -> None:
        playing = bool(playing)
        if playing == self._playing:
            self.update()
            return
        self._playing = playing
        if playing:
            self._start()
        else:
            self._stop()
            self._phase = 0.0
        self.update()

    def is_playing(self) -> bool:
        return self._playing

    # -- heartbeat ----------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        if self._playing:
            self._start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().hideEvent(event)
        self._stop()

    def _start(self) -> None:
        if self._running or not self._playing or motion.reduce_motion():
            return
        if fx_bridge.tick_subscribe(self._tick_key, self._advance, interval_ms=60):
            self._running = True

    def _stop(self) -> None:
        self._running = False
        fx_bridge.tick_unsubscribe(self._tick_key)

    def _advance(self) -> None:
        self._phase = (self._phase + 0.16) % 6.28318
        self.update(self.rect())

    # -- painting -----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        import math

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        if self._playing:
            pulse = (math.sin(self._phase) + 1.0) / 2.0
            for index, alpha in ((0, 64), (1, 38), (2, 20)):
                inset = 0.5 + index * 2.0 + (1.0 - pulse) * 1.5
                halo = QColor(self._colour)
                halo.setAlpha(int(alpha * (0.5 + 0.5 * pulse)))
                painter.setBrush(halo)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(rect.adjusted(inset, inset, -inset, -inset), 12, 12)
        inner = rect.adjusted(4, 4, -4, -4)
        if not self._art.isNull():
            painter.drawPixmap(inner.toRect(), self._art)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(T.surface_high))
            painter.drawRoundedRect(inner, 10, 10)
            painter.setPen(QColor(T.text_muted))
            font = painter.font()
            font.setPixelSize(18)
            painter.setFont(font)
            painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, "♪")
        if self._playing:
            ring = QColor(self._colour)
            ring.setAlpha(150)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring, 1.0))
            painter.drawRoundedRect(inner, 10, 10)
        painter.end()


class StatusDot(QWidget):
    """Tiny state dot with a soft halo."""

    def __init__(self, colour: str = T.ok, size: int = 8, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colour = QColor(colour)
        self.setFixedSize(size + 6, size + 6)

    def set_colour(self, colour: str) -> None:
        self._colour = QColor(colour)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        halo = QColor(self._colour)
        halo.setAlpha(50)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QRectF(self.rect()))
        painter.setBrush(self._colour)
        inner = QRectF(self.rect()).adjusted(5, 5, -5, -5)
        painter.drawEllipse(inner)
        painter.end()


class MetricBar(QWidget):
    """Thin progress line with a label and value, used by the system card.

    The fill eases to a new reading through the effect layer (and jumps there when
    the profile is ``off``), so a 40 % -> 41 % refresh reads as a movement rather
    than a twitch. Digits are tabular: percentages stop shuffling sideways.
    """

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._name = name
        self._value: float | None = None
        self._display: float | None = None
        self._colour = QColor(T.accent)
        self._key = f"metric:{id(self):x}"
        self.setFixedHeight(22)

    def set_value(self, value: float | None) -> None:
        self._value = value
        if value is None:
            self._colour = QColor(T.text_muted)
            self._display = None
            self.update(self.rect())
            return
        if value >= 90:
            self._colour = QColor(T.danger)
        elif value >= 75:
            self._colour = QColor(T.warn)
        else:
            self._colour = QColor(T.accent)
        target = max(0.0, min(100.0, float(value)))
        start = self._display if self._display is not None else target
        if not fx_bridge.animate_value(
            self._key, "value.flash", start, target, self._set_display, context="value"
        ):
            self._set_display(target)
        self.update(self.rect())

    def _set_display(self, value) -> None:
        self._display = max(0.0, min(100.0, float(value)))
        self.update(self.rect())

    def display_value(self) -> float | None:
        return self._display

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        font = _tabular(painter.font())
        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(QColor(T.text_muted))
        painter.drawText(QRectF(0, 0, 42, self.height()), Qt.AlignmentFlag.AlignVCenter, self._name)
        track = QRectF(46, self.height() / 2 - 1.5, self.width() - 100, 3)
        track_path = QPainterPath()
        track_path.addRoundedRect(track, 1.5, 1.5)
        painter.fillPath(track_path, QColor(T.surface_high))
        if self._value is not None:
            shown = self._display if self._display is not None else self._value
            width = max(3.0, track.width() * shown / 100.0)
            filled = QRectF(track.left(), track.top(), width, track.height())
            gradient = QLinearGradient(filled.topLeft(), filled.topRight())
            head = QColor(self._colour)
            tail = QColor(self._colour)
            tail.setAlpha(150)
            gradient.setColorAt(0.0, tail)
            gradient.setColorAt(1.0, head)
            fill_path = QPainterPath()
            fill_path.addRoundedRect(filled, 1.5, 1.5)
            painter.fillPath(fill_path, gradient)
            # A round cap makes the end of the bar read as a measured value.
            if width > 5:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(head)
                painter.drawEllipse(QPointF(track.left() + width, track.center().y()), 2.4, 2.4)
            painter.setPen(QColor(T.text_soft))
            painter.drawText(
                QRectF(self.width() - 52, 0, 52, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                f"{int(round(self._value))}%",
            )
        else:
            painter.setPen(QColor(T.text_muted))
            painter.drawText(
                QRectF(self.width() - 76, 0, 76, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                "Недоступно",
            )
        painter.end()


class FocusRingOverlay(QWidget):
    """A ring that fades in around a focused input, drawn over any QSS surface.

    Used where the container is styled by the global stylesheet (the chat
    composer) and a custom ``paintEvent`` would fight it.
    """

    def __init__(
        self,
        parent: QWidget,
        target: QWidget,
        *,
        key: str = "composer",
        radius: int = T.r_lg,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hudFocusRing")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("background: transparent;")
        self._target = target
        self._radius = int(radius)
        self._level = 0.0
        self._key = f"focus:{key}:{id(self):x}"
        target.installEventFilter(self)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.raise_()

    # -- api ---------------------------------------------------------------
    def level(self) -> float:
        return self._level

    def set_level(self, value: float) -> None:
        self._level = max(0.0, min(1.0, float(value)))
        self.update(self.rect())

    def _animate(self, target: float) -> None:
        if not fx_bridge.animate_value(
            self._key, "focus.ring", self._level, float(target), self.set_level, context="focus"
        ):
            self.set_level(float(target))

    # -- events ------------------------------------------------------------
    def eventFilter(self, watched, event):  # noqa: N802 - Qt naming
        if watched is self._target:
            if event.type() == QEvent.Type.FocusIn:
                self._animate(1.0)
            elif event.type() == QEvent.Type.FocusOut:
                self._animate(0.0)
        elif watched is self.parentWidget() and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
        ):
            try:
                self.setGeometry(watched.rect())
                self.raise_()
            except RuntimeError:
                return False
            if event.type() == QEvent.Type.Show and self._level <= 0.01 and self._target.hasFocus():
                self.set_level(1.0)
        return False

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._level <= 0.01:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        line = QColor(T.accent_line)
        line.setAlpha(int(line.alpha() * self._level))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(line, 1.0))
        painter.drawRoundedRect(rect, self._radius, self._radius)

        bloom = QColor(T.accent)
        bloom.setAlpha(int(40 * self._level))
        painter.setPen(QPen(bloom, 3.0))
        painter.drawRoundedRect(
            rect.adjusted(1.0, 1.0, -1.0, -1.0), self._radius - 1, self._radius - 1
        )
        painter.end()


def spacer(height: int = 0) -> QWidget:
    widget = QWidget()
    widget.setFixedHeight(height) if height else widget.setSizePolicy(
        QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding
    )
    return widget


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("hudHairline")
    line.setFixedHeight(1)
    return line
