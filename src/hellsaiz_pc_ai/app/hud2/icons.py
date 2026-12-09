"""HUD 3 icon set: a single coherent line pack drawn with QPainter.

The app used to pull dozens of mismatched SVGs. Every glyph here is drawn on the
same 24 px grid with a 1.6 px stroke, rounded caps and joins, so the interface
reads as one family at any size and in any theme colour.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

GRID = 24.0
STROKE = 1.6


def _pen(colour: str, width: float = STROKE) -> QPen:
    pen = QPen(QColor(colour), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _draw(name: str, painter: QPainter) -> None:
    """Draw a glyph in a 24×24 coordinate space."""
    path = QPainterPath()

    if name == "home":
        path.moveTo(4, 10.5)
        path.lineTo(12, 4)
        path.lineTo(20, 10.5)
        path.moveTo(6, 9.5)
        path.lineTo(6, 20)
        path.lineTo(18, 20)
        path.lineTo(18, 9.5)
    elif name == "chat":
        path.addRoundedRect(QRectF(3.5, 4.5, 17, 13), 4.5, 4.5)
        path.moveTo(8.5, 17.5)
        path.lineTo(8.5, 21)
        path.lineTo(13, 17.5)
    elif name == "workflow":
        path.moveTo(5, 6)
        path.lineTo(12, 6)
        path.lineTo(12, 12)
        path.lineTo(19, 12)
        path.moveTo(12, 12)
        path.lineTo(12, 18)
        path.lineTo(5, 18)
    elif name == "voices":
        path.moveTo(12, 3.5)
        path.lineTo(12, 9)
        path.moveTo(12, 15)
        path.lineTo(12, 20.5)
        path.addRoundedRect(QRectF(8, 2.5, 8, 13), 4, 4)
        path.moveTo(5.5, 11.5)
        path.quadTo(5.5, 18, 12, 18)
        path.quadTo(18.5, 18, 18.5, 11.5)
    elif name == "settings":
        path.addEllipse(QRectF(9, 9, 6, 6))
        for angle in range(0, 360, 45):
            import math

            rad = math.radians(angle)
            x1 = 12 + math.cos(rad) * 7.2
            y1 = 12 + math.sin(rad) * 7.2
            x2 = 12 + math.cos(rad) * 9.6
            y2 = 12 + math.sin(rad) * 9.6
            path.moveTo(x1, y1)
            path.lineTo(x2, y2)
    elif name == "spark":
        path.moveTo(12, 3)
        path.lineTo(13.9, 9.1)
        path.lineTo(20, 11)
        path.lineTo(13.9, 12.9)
        path.lineTo(12, 19)
        path.lineTo(10.1, 12.9)
        path.lineTo(4, 11)
        path.lineTo(10.1, 9.1)
        path.closeSubpath()
    elif name == "search":
        path.addEllipse(QRectF(4.5, 4.5, 11, 11))
        path.moveTo(14, 14)
        path.lineTo(19.5, 19.5)
    elif name == "send":
        path.moveTo(4, 12)
        path.lineTo(20, 5)
        path.lineTo(14.5, 19)
        path.lineTo(11.5, 13)
        path.closeSubpath()
    elif name == "mic":
        path.addRoundedRect(QRectF(9, 3, 6, 10), 3, 3)
        path.moveTo(6.5, 11.5)
        path.quadTo(6.5, 17, 12, 17)
        path.quadTo(17.5, 17, 17.5, 11.5)
        path.moveTo(12, 17)
        path.lineTo(12, 20.5)
    elif name == "play":
        path.moveTo(8, 5.5)
        path.lineTo(18.5, 12)
        path.lineTo(8, 18.5)
        path.closeSubpath()
    elif name == "pause":
        path.moveTo(9, 5.5)
        path.lineTo(9, 18.5)
        path.moveTo(15, 5.5)
        path.lineTo(15, 18.5)
    elif name == "next":
        path.moveTo(6, 5.5)
        path.lineTo(15, 12)
        path.lineTo(6, 18.5)
        path.closeSubpath()
        path.moveTo(18, 5.5)
        path.lineTo(18, 18.5)
    elif name == "back":
        path.moveTo(18, 5.5)
        path.lineTo(9, 12)
        path.lineTo(18, 18.5)
        path.closeSubpath()
        path.moveTo(6, 5.5)
        path.lineTo(6, 18.5)
    elif name == "plus":
        path.moveTo(12, 5)
        path.lineTo(12, 19)
        path.moveTo(5, 12)
        path.lineTo(19, 12)
    elif name == "minimize":
        path.moveTo(5.5, 12)
        path.lineTo(18.5, 12)
    elif name == "maximize":
        path.addRoundedRect(QRectF(5.5, 5.5, 13, 13), 2.5, 2.5)
    elif name == "restore":
        path.addRoundedRect(QRectF(4.5, 8.5, 11, 11), 2.0, 2.0)
        path.moveTo(8.5, 8.5)
        path.lineTo(8.5, 6.5)
        path.lineTo(17.5, 6.5)
        path.lineTo(17.5, 15.5)
        path.lineTo(15.5, 15.5)
    elif name == "close":
        path.moveTo(6, 6)
        path.lineTo(18, 18)
        path.moveTo(18, 6)
        path.lineTo(6, 18)
    elif name == "chevron-right":
        path.moveTo(9.5, 5.5)
        path.lineTo(16, 12)
        path.lineTo(9.5, 18.5)
    elif name == "chevron-down":
        path.moveTo(5.5, 9.5)
        path.lineTo(12, 16)
        path.lineTo(18.5, 9.5)
    elif name == "history":
        path.addEllipse(QRectF(3.5, 3.5, 17, 17))
        path.moveTo(12, 7.5)
        path.lineTo(12, 12.5)
        path.lineTo(15.5, 14.5)
    elif name == "trash":
        path.moveTo(4.5, 7)
        path.lineTo(19.5, 7)
        path.moveTo(9, 7)
        path.lineTo(9, 4.5)
        path.lineTo(15, 4.5)
        path.lineTo(15, 7)
        path.moveTo(6.5, 7)
        path.lineTo(7.5, 20)
        path.lineTo(16.5, 20)
        path.lineTo(17.5, 7)
    elif name == "copy":
        path.addRoundedRect(QRectF(9, 9, 11, 11), 2.5, 2.5)
        path.moveTo(15, 9)
        path.lineTo(15, 6)
        path.lineTo(4, 6)
        path.lineTo(4, 17)
        path.lineTo(9, 17)
    elif name == "refresh":
        path.arcMoveTo(QRectF(4.5, 4.5, 15, 15), 60)
        path.arcTo(QRectF(4.5, 4.5, 15, 15), 60, 280)
        path.moveTo(18, 4.5)
        path.lineTo(18, 9)
        path.lineTo(13.5, 9)
    elif name == "check":
        path.moveTo(5, 12.5)
        path.lineTo(10, 17.5)
        path.lineTo(19, 6.5)
    elif name == "alert":
        path.moveTo(12, 4)
        path.lineTo(21, 19.5)
        path.lineTo(3, 19.5)
        path.closeSubpath()
        path.moveTo(12, 10)
        path.lineTo(12, 14.5)
        path.moveTo(12, 17)
        path.lineTo(12, 17.2)
    elif name == "agent":
        path.addRoundedRect(QRectF(5, 7, 14, 12), 4, 4)
        path.moveTo(12, 7)
        path.lineTo(12, 4)
        path.moveTo(9, 13)
        path.lineTo(9, 13.2)
        path.moveTo(15, 13)
        path.lineTo(15, 13.2)
        path.moveTo(3, 12)
        path.lineTo(5, 12)
        path.moveTo(19, 12)
        path.lineTo(21, 12)
    elif name == "monitor":
        path.addRoundedRect(QRectF(3.5, 4.5, 17, 12), 2.5, 2.5)
        path.moveTo(9, 20)
        path.lineTo(15, 20)
        path.moveTo(12, 16.5)
        path.lineTo(12, 20)
    elif name == "folder":
        path.moveTo(3.5, 7)
        path.lineTo(9, 7)
        path.lineTo(11, 9.5)
        path.lineTo(20.5, 9.5)
        path.lineTo(20.5, 19)
        path.lineTo(3.5, 19)
        path.closeSubpath()
    elif name == "person":
        path.addEllipse(QRectF(8.5, 4, 7, 7))
        path.moveTo(4.5, 20)
        path.quadTo(4.5, 14.5, 12, 14.5)
        path.quadTo(19.5, 14.5, 19.5, 20)
    elif name == "clock":
        path.addEllipse(QRectF(3.5, 3.5, 17, 17))
        path.moveTo(12, 7)
        path.lineTo(12, 12.5)
        path.lineTo(16, 14.5)
    elif name == "weather":
        path.addEllipse(QRectF(4.5, 4.5, 8.5, 8.5))
        path.moveTo(13, 17)
        path.lineTo(20, 17)
        path.moveTo(9.5, 12)
        path.quadTo(9.5, 17, 14.5, 17)
        path.quadTo(19.5, 17, 19.5, 13.5)
        path.quadTo(19.5, 10.5, 16.5, 10.5)
    elif name == "music":
        path.moveTo(9, 18)
        path.lineTo(9, 6.5)
        path.lineTo(19, 4.5)
        path.lineTo(19, 16)
        path.addEllipse(QRectF(6, 16, 3.2, 3.2))
        path.addEllipse(QRectF(16, 14, 3.2, 3.2))
    elif name == "bolt":
        path.moveTo(13, 3)
        path.lineTo(6, 13.5)
        path.lineTo(11.5, 13.5)
        path.lineTo(10.5, 21)
        path.lineTo(18, 10.5)
        path.lineTo(12.5, 10.5)
        path.closeSubpath()
    elif name == "command":
        path.addEllipse(QRectF(4, 4, 16, 16))
        path.moveTo(9.5, 9.5)
        path.lineTo(14.5, 14.5)
        path.moveTo(14.5, 9.5)
        path.lineTo(9.5, 14.5)
    elif name == "theme":
        path.addEllipse(QRectF(3.5, 3.5, 17, 17))
        path.moveTo(12, 3.5)
        path.arcTo(QRectF(3.5, 3.5, 17, 17), 90, -180)
        path.closeSubpath()
    elif name == "panel":
        path.addRoundedRect(QRectF(3.5, 4.5, 17, 15), 3, 3)
        path.moveTo(9.5, 5)
        path.lineTo(9.5, 19)
    elif name == "expand":
        path.moveTo(4, 9)
        path.lineTo(4, 4)
        path.lineTo(9, 4)
        path.moveTo(15, 4)
        path.lineTo(20, 4)
        path.lineTo(20, 9)
        path.moveTo(20, 15)
        path.lineTo(20, 20)
        path.lineTo(15, 20)
        path.moveTo(9, 20)
        path.lineTo(4, 20)
        path.lineTo(4, 15)
    else:  # fallback dot
        path.addEllipse(QRectF(10, 10, 4, 4))

    painter.setPen(_pen(painter.pen().color().name()))
    painter.drawPath(path)


def icon(name: str, colour: str = "#EDEFF3", size: int = 20, scale: float = 1.0) -> QIcon:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    # QPainter on a pixmap with devicePixelRatio paints in logical pixels:
    # the 24-unit grid maps to the requested logical size, not to device pixels.
    painter.scale(size / GRID, size / GRID)
    painter.setPen(_pen(colour))
    _draw(name, painter)
    painter.end()
    return QIcon(pixmap)


def pixmap(name: str, colour: str = "#EDEFF3", size: int = 20) -> QPixmap:
    return icon(name, colour, size).pixmap(size, size)
