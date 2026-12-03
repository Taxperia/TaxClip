"""Emoji yerine kullanılan ince çizgili, temaya göre renklenen ikonlar."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_SCALE = 3  # 24 birimlik ızgara 72 px'e çizilir, HiDPI'da keskin kalır


def theme_icon_color() -> QColor:
    try:
        from ..utils import theme_icon_color as _c

        return _c()
    except Exception:
        return QColor("#e2e8f0")


def check_box_file(fill: str, mark: str) -> str:
    """İşaretli kutu: dolu yuvarlak kare + onay işareti tek SVG'de.

    Qt, ::indicator'da hem 'background' hem 'image' verilince resmi çizmiyor;
    bu yüzden zemin de resmin içinde.
    """
    from ..utils import qss_image_file

    f, m = QColor(fill), QColor(mark)

    def draw(p):
        p.setPen(Qt.NoPen)
        p.setBrush(f)
        p.drawRoundedRect(QRectF(1, 1, 22, 22), 7, 7)
        p.setPen(QPen(m, 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline([QPointF(6.5, 12.5), QPointF(10.3, 16.3), QPointF(17.5, 8.5)])

    return qss_image_file(f"checkbox_{f.name().lstrip('#')}_{m.name().lstrip('#')}", draw)


def line_icon(name: str, color: QColor | str | None = None, fill: QColor | str | None = None) -> QIcon:
    col = QColor(color) if color is not None else theme_icon_color()
    size = 24 * _SCALE
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(_SCALE, _SCALE)
    pen = QPen(col, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    def path(*pts, close=False):
        pp = QPainterPath()
        pp.moveTo(*pts[0])
        for pt in pts[1:]:
            pp.lineTo(*pt)
        if close:
            pp.closeSubpath()
        p.drawPath(pp)

    if name == "pen":
        path((4, 20), (5, 15.5), (15.5, 5), (19, 8.5), (8.5, 19), close=True)
        p.drawLine(QPointF(13.5, 7), QPointF(17, 10.5))
    elif name == "eraser":
        path((8.5, 20), (3.5, 15), (13, 5.5), (19.5, 12), (11.5, 20), close=True)
        p.drawLine(QPointF(8, 10.5), QPointF(14.5, 17))
        p.drawLine(QPointF(11.5, 20), QPointF(20, 20))
    elif name == "scissors":
        p.drawEllipse(QPointF(6.5, 17), 2.6, 2.6)
        p.drawEllipse(QPointF(17.5, 17), 2.6, 2.6)
        p.drawLine(QPointF(8.4, 15.2), QPointF(17, 4))
        p.drawLine(QPointF(15.6, 15.2), QPointF(7, 4))
    elif name == "palette":
        pp = QPainterPath()
        pp.moveTo(12, 3.5)
        pp.cubicTo(6.8, 3.5, 3.5, 7.4, 3.5, 12)
        pp.cubicTo(3.5, 16.8, 7.2, 20.5, 11.5, 20.5)
        pp.cubicTo(13.2, 20.5, 13.6, 19.3, 12.9, 18.3)
        pp.cubicTo(12.2, 17.2, 12.9, 15.8, 14.4, 15.8)
        pp.lineTo(16.5, 15.8)
        pp.cubicTo(18.8, 15.8, 20.5, 14.1, 20.5, 11.6)
        pp.cubicTo(20.5, 7.1, 16.7, 3.5, 12, 3.5)
        p.drawPath(pp)
        p.setBrush(col)
        for x, y in ((8, 10), (11.5, 7.5), (15.5, 8.6)):
            p.drawEllipse(QPointF(x, y), 1.1, 1.1)
    elif name == "undo":
        p.drawArc(QRectF(5, 7, 15, 13), 90 * 16, -200 * 16)
        path((8.5, 4.5), (4.5, 8.5), (8.5, 12.5))
        p.drawLine(QPointF(4.5, 8.5), QPointF(12.5, 8.5))
    elif name == "redo":
        p.drawArc(QRectF(4, 7, 15, 13), 90 * 16, 200 * 16)
        path((15.5, 4.5), (19.5, 8.5), (15.5, 12.5))
        p.drawLine(QPointF(19.5, 8.5), QPointF(11.5, 8.5))
    elif name == "trash":
        p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
        path((9, 6.5), (9, 4), (15, 4), (15, 6.5))
        path((6, 6.5), (7, 20), (17, 20), (18, 6.5))
        p.drawLine(QPointF(10, 10.5), QPointF(10, 16.5))
        p.drawLine(QPointF(14, 10.5), QPointF(14, 16.5))
    elif name == "plus":
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "edit":
        path((4, 20), (5, 15.5), (15.5, 5), (19, 8.5), (8.5, 19), close=True)
        p.drawLine(QPointF(12.5, 20), QPointF(20, 20))
    elif name == "check":
        path((5, 12.5), (10, 17.5), (19, 7))
    elif name == "list":
        for y in (7, 12, 17):
            p.drawLine(QPointF(9, y), QPointF(20, y))
            path((3.5, y), (4.5, y + 1), (6.5, y - 1.2))
    elif name == "note":
        path((5, 3.5), (15, 3.5), (19, 7.5), (19, 20.5), (5, 20.5), close=True)
        p.drawLine(QPointF(8.5, 11), QPointF(15.5, 11))
        p.drawLine(QPointF(8.5, 15), QPointF(15.5, 15))
    elif name == "code":
        path((8.5, 7), (3.5, 12), (8.5, 17))
        path((15.5, 7), (20.5, 12), (15.5, 17))
        p.drawLine(QPointF(13.2, 5), QPointF(10.8, 19))
    elif name == "drawing":
        path((4, 20), (5, 15.5), (15.5, 5), (19, 8.5), (8.5, 19), close=True)
        p.drawArc(QRectF(2, 2, 9, 9), 90 * 16, 180 * 16)
    elif name == "bell":
        pp = QPainterPath()
        pp.moveTo(5, 17)
        pp.lineTo(6.5, 15)
        pp.lineTo(6.5, 10.5)
        pp.cubicTo(6.5, 7, 9, 4.5, 12, 4.5)
        pp.cubicTo(15, 4.5, 17.5, 7, 17.5, 10.5)
        pp.lineTo(17.5, 15)
        pp.lineTo(19, 17)
        pp.closeSubpath()
        p.drawPath(pp)
        p.drawArc(QRectF(10, 17, 4, 3.6), 180 * 16, 180 * 16)
    elif name == "swatch":
        # Seçili rengi gösteren dolu yuvarlak (renk butonu)
        p.setBrush(QColor(fill) if fill is not None else col)
        p.drawEllipse(QPointF(12, 12), 7, 7)
    else:
        p.drawEllipse(QPointF(12, 12), 7, 7)
    p.end()
    pm.setDevicePixelRatio(_SCALE)
    return QIcon(pm)
