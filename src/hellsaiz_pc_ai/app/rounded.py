"""Rounded corners for frameless windows (dialogs, the mini-AI window)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QRegion
from PySide6.QtWidgets import QWidget


def apply_rounded_corners(widget: QWidget, radius: int = 16) -> None:
    """Clip a frameless window to a rounded rectangle.

    Frameless Qt windows paint square corners even when the stylesheet sets a
    border radius, so the window gets an explicit region mask. The widget must be
    measured after layout; callers may call this again from ``resizeEvent``.
    """
    rect = QRectF(widget.rect())
    path = QPainterPath()
    path.addRoundedRect(rect, float(radius), float(radius))
    widget.setMask(QRegion(path.toFillPolygon().toPolygon()))


def enable_translucency(widget: QWidget, radius: int = 16) -> None:
    """Make a widget's corners transparent so the mask is visually clean."""
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    apply_rounded_corners(widget, radius)


def paint_rounded_background(
    painter: QPainter, widget: QWidget, radius: int, colour: str, border: str | None = None
) -> None:
    """Helper for paintEvent implementations of rounded cards."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
    path = QPainterPath()
    path.addRoundedRect(rect, float(radius), float(radius))
    painter.fillPath(path, QColor(colour))
    if border:
        pen = painter.pen()
        pen.setColor(QColor(border))
        painter.setPen(pen)
        painter.drawPath(path)
