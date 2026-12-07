"""The Hellsaiz brand mark: a hand-drawn monogram, not a letter in a box."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T


class BrandMark(QWidget):
    """A squircle tile with an engraved rounded «H» and a soft inner light.

    The glyph is drawn with the same round caps as the icon set, so the mark and
    the navigation icons read as one family.
    """

    def __init__(self, size: int = 36, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.width() * 0.34

        tile = QPainterPath()
        tile.addRoundedRect(rect, radius, radius)

        # tile: a cool gradient, brighter at the top-left
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor("#BFEEFF"))
        gradient.setColorAt(0.55, QColor("#8AD4FF"))
        gradient.setColorAt(1.0, QColor("#5FB6E6"))
        painter.fillPath(tile, gradient)

        # inner light from the top edge
        highlight = QRadialGradient(
            QPointF(rect.center().x(), rect.top() - rect.height() * 0.1),
            rect.width() * 0.95,
        )
        highlight.setColorAt(0.0, QColor(255, 255, 255, 120))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillPath(tile, highlight)

        # engraved monogram: two stems and a crossbar, round caps, dark ink
        ink = QColor(T.on_accent)
        pen = QPen(ink, max(2.0, rect.width() * 0.115))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        left_x = rect.left() + rect.width() * 0.31
        right_x = rect.right() - rect.width() * 0.31
        top_y = rect.top() + rect.height() * 0.26
        bottom_y = rect.bottom() - rect.height() * 0.26
        painter.drawLine(QPointF(left_x, top_y), QPointF(left_x, bottom_y))
        painter.drawLine(QPointF(right_x, top_y), QPointF(right_x, bottom_y))
        painter.drawLine(
            QPointF(left_x, (top_y + bottom_y) / 2),
            QPointF(right_x, (top_y + bottom_y) / 2),
        )

        # subtle bottom shadow inside the tile, so it feels pressed in glass
        shade = QLinearGradient(rect.bottomLeft(), QPointF(rect.left(), rect.center().y()))
        shade.setColorAt(0.0, QColor(3, 20, 30, 60))
        shade.setColorAt(1.0, QColor(3, 20, 30, 0))
        painter.fillPath(tile, shade)

        # one-pixel rim
        painter.setPen(QPen(QColor(255, 255, 255, 90), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tile)
        painter.end()
