"""
Çizim tuvali: kalemler, şekiller, metin, silgi ve çizgi silme.

Her çizgi/şekil ayrı bir öğe olarak tutulur. Öğeler PNG'nin içine metin verisi
olarak gömülür; böylece kaydedilip yeniden açılan çizimde de tek tek silinebilir
ve ek bir veritabanı sütunu gerekmez (şifreleme ve yedekleme aynen geçerlidir).
"""
from __future__ import annotations

import base64
import json
import math
import random

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen,
)
from PySide6.QtWidgets import QLineEdit, QWidget

from ..i18n import L

PEN_TOOLS = ("pen", "pencil", "marker", "highlighter", "brush", "spray", "dashed")
SHAPE_TOOLS = (
    "line", "arrow", "rect", "roundrect", "ellipse", "triangle", "diamond", "star", "heart", "bubble",
)
FILLABLE = frozenset(SHAPE_TOOLS) - {"line", "arrow"}
FREEHAND = frozenset(PEN_TOOLS) | {"eraser"}
ALL_TOOLS = FREEHAND | frozenset(SHAPE_TOOLS) | {"text"}

ITEMS_KEY = "taxclip-drawing"
RENDER_SCALE = 2   # 800x600 tuval 1600x1200 kaydedilir; kart ve büyük ekranda net kalır
MAX_HISTORY = 100
HIT_RADIUS = 9


# ---------------------------------------------------------------- öğe çizimi

def _smooth_path(points) -> QPainterPath:
    pts = [QPointF(x, y) for x, y in points]
    path = QPainterPath(pts[0])
    if len(pts) == 1:
        path.lineTo(pts[0] + QPointF(0.01, 0))
        return path
    for i in range(1, len(pts) - 1):
        path.quadTo(pts[i], (pts[i] + pts[i + 1]) / 2)
    path.lineTo(pts[-1])
    return path


def _polygon(points) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for p in points[1:]:
        path.lineTo(QPointF(*p))
    path.closeSubpath()
    return path


def shape_path(tool: str, a, b) -> QPainterPath:
    """İki köşe noktasından şeklin yolunu üret."""
    x1, y1, x2, y2 = a[0], a[1], b[0], b[1]
    path = QPainterPath()
    if tool in ("line", "arrow"):
        path.moveTo(x1, y1)
        path.lineTo(x2, y2)
        return path

    r = QRectF(QPointF(x1, y1), QPointF(x2, y2)).normalized()
    l, t, w, h = r.left(), r.top(), r.width(), r.height()
    if tool == "rect":
        path.addRect(r)
    elif tool == "roundrect":
        radius = min(w, h) * 0.22
        path.addRoundedRect(r, radius, radius)
    elif tool == "ellipse":
        path.addEllipse(r)
    elif tool == "triangle":
        path = _polygon([(l + w / 2, t), (l + w, t + h), (l, t + h)])
    elif tool == "diamond":
        path = _polygon([(l + w / 2, t), (l + w, t + h / 2), (l + w / 2, t + h), (l, t + h / 2)])
    elif tool == "star":
        pts = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.pi / 5
            k = 0.5 if i % 2 == 0 else 0.2
            pts.append((l + w / 2 + math.cos(angle) * w * k, t + h / 2 + math.sin(angle) * h * k))
        path = _polygon(pts)
    elif tool == "heart":
        path.moveTo(l + w / 2, t + h)
        path.cubicTo(l - w * 0.35, t + h * 0.45, l + w * 0.12, t - h * 0.22, l + w / 2, t + h * 0.24)
        path.cubicTo(l + w * 0.88, t - h * 0.22, l + w * 1.35, t + h * 0.45, l + w / 2, t + h)
    elif tool == "bubble":
        body = h * 0.78
        radius = min(w, body) * 0.22
        path.addRoundedRect(QRectF(l, t, w, body), radius, radius)
        tail = _polygon([(l + w * 0.2, t + body - 1), (l + w * 0.42, t + body - 1), (l + w * 0.16, t + h)])
        path = path.united(tail)
    return path


def _text_font(item) -> QFont:
    font = QFont("Segoe UI")
    font.setPixelSize(int(12 + item["size"] * 3))
    return font


def _text_rect(item) -> QRectF:
    fm = QFontMetricsF(_text_font(item))
    x, y = item["points"][0]
    return QRectF(x, y, fm.horizontalAdvance(item["text"]) + 2, fm.height())


def _round_pen(color, width, style=Qt.SolidLine, cap=Qt.RoundCap) -> QPen:
    return QPen(QBrush(color), width, style, cap, Qt.RoundJoin)


def draw_item(p: QPainter, item: dict) -> None:
    tool, pts, size = item["tool"], item["points"], item["size"]
    color = QColor(item["color"])
    p.save()
    p.setBrush(Qt.NoBrush)
    if tool == "eraser":
        p.setPen(_round_pen(QColor(Qt.white), size * 3 + 6))
        p.drawPath(_smooth_path(pts))
    elif tool == "pen":
        p.setPen(_round_pen(color, size))
        p.drawPath(_smooth_path(pts))
    elif tool == "dashed":
        p.setPen(_round_pen(color, size, Qt.DashLine))
        p.drawPath(_smooth_path(pts))
    elif tool == "marker":
        p.setPen(_round_pen(color, size * 2.4 + 2, cap=Qt.SquareCap))
        p.drawPath(_smooth_path(pts))
    elif tool == "pencil":
        # Zayıf düz çizgi + noktalı doku: kurşun kalem izi
        path = _smooth_path(pts)
        soft = QColor(color)
        soft.setAlpha(95)
        p.setPen(_round_pen(soft, size))
        p.drawPath(path)
        color.setAlpha(190)
        p.setPen(QPen(QBrush(color, Qt.Dense4Pattern), size, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    elif tool == "highlighter":
        # Tek yol olarak çizilir: çizgi kendi üstünden geçince koyulaşmaz
        color.setAlpha(110)
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.setPen(_round_pen(color, size * 4 + 10, cap=Qt.FlatCap))
        p.drawPath(_smooth_path(pts))
    elif tool == "brush":
        # Yavaş çizilen yerler kalın, hızlı geçilen yerler ince
        width = size * 1.6
        p.setPen(_round_pen(color, width))
        if len(pts) == 1:
            p.drawPoint(QPointF(*pts[0]))
        for a, b in zip(pts, pts[1:]):
            speed = math.hypot(b[0] - a[0], b[1] - a[1])
            target = size * max(0.45, 2.2 - speed / 14)
            width += (target - width) * 0.3
            p.setPen(_round_pen(color, width))
            p.drawLine(QPointF(*a), QPointF(*b))
    elif tool == "spray":
        rng = random.Random(item.get("seed", 1))
        radius = size * 2.5 + 6
        p.setPen(_round_pen(color, max(1.4, size * 0.3)))
        for x, y in pts:
            for _ in range(int(14 + size * 1.5)):
                angle, dist = rng.uniform(0, 2 * math.pi), radius * math.sqrt(rng.random())
                p.drawPoint(QPointF(x + math.cos(angle) * dist, y + math.sin(angle) * dist))
    elif tool == "text":
        p.setPen(color)
        p.setFont(_text_font(item))
        p.drawText(_text_rect(item), Qt.AlignLeft | Qt.AlignTop | Qt.TextDontClip, item["text"])
    elif tool in SHAPE_TOOLS:
        p.setPen(_round_pen(color, size))
        if item.get("fill") and tool in FILLABLE:
            p.setBrush(color)
        p.drawPath(shape_path(tool, pts[0], pts[-1]))
        if tool == "arrow":
            (x1, y1), (x2, y2) = pts[0], pts[-1]
            angle, head = math.atan2(y2 - y1, x2 - x1), 10 + size * 2.5
            for side in (-0.5, 0.5):
                p.drawLine(QPointF(x2, y2), QPointF(
                    x2 - head * math.cos(angle + side), y2 - head * math.sin(angle + side)))
    p.restore()


def item_outline(item: dict) -> QPainterPath:
    """Öğenin kapladığı alan (tıklama testi ve vurgulama için)."""
    tool, size = item["tool"], item["size"]
    if tool == "text":
        path = QPainterPath()
        path.addRect(_text_rect(item))
        return path
    widths = {"marker": size * 2.4 + 2, "highlighter": size * 4 + 10, "brush": size * 2, "spray": size * 5 + 12}
    path = shape_path(tool, item["points"][0], item["points"][-1]) if tool in SHAPE_TOOLS \
        else _smooth_path(item["points"])
    stroker = QPainterPathStroker()
    stroker.setWidth(widths.get(tool, size))
    stroker.setCapStyle(Qt.RoundCap)
    outline = stroker.createStroke(path)
    if item.get("fill") and tool in FILLABLE:
        outline = outline.united(path)
    return outline


# ---------------------------------------------------------------- PNG

def _png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def _is_blank(image: QImage) -> bool:
    return not ink_mask(image)[0].count(1)


# Beyaza çok yakın pikseller zemin sayılır
_INK_TABLE = bytes(1 if v < 250 else 0 for v in range(256))


def ink_mask(image: QImage) -> tuple[bytearray, int]:
    """Beyaz olmayan pikseller 1; (maske, satır genişliği)."""
    gray = image.convertToFormat(QImage.Format_Grayscale8)
    stride = gray.bytesPerLine()
    return bytearray(bytes(gray.constBits())[: stride * gray.height()].translate(_INK_TABLE)), stride


def ink_bounds(image: QImage):
    """Çizilmiş alanın sınırları (x, y, w, h) ya da boşsa None."""
    mask, stride = ink_mask(image)
    width, height = image.width(), image.height()
    rows = [y for y in range(height) if 1 in mask[y * stride:y * stride + width]]
    if not rows:
        return None
    left, right = width, 0
    for y in rows:
        row = mask[y * stride:y * stride + width]
        left, right = min(left, row.find(1)), max(right, row.rfind(1))
    return left, rows[0], right - left + 1, rows[-1] - rows[0] + 1


def _erase_connected(image: QImage, x: int, y: int) -> QImage | None:
    """(x, y) yakınındaki bitişik çizgiyi beyaza boya; yakında çizgi yoksa None.

    Eski çizimler yalnızca resim olarak saklandığından çizgi bilgisi yoktur.
    """
    mask, stride = ink_mask(image)
    width, height = image.width(), image.height()
    seed = None
    for radius in range(0, HIT_RADIUS * image.width() // 800 + 2):
        for dy in range(-radius, radius + 1):
            for dx in ((-radius, radius) if abs(dy) != radius else range(-radius, radius + 1)):
                px, py = x + dx, y + dy
                if 0 <= px < width and 0 <= py < height and mask[py * stride + px]:
                    seed = (px, py)
                    break
            if seed:
                break
        if seed:
            break
    if seed is None:
        return None

    result = image.convertToFormat(QImage.Format_RGB32)
    painter = QPainter(result)
    stack = [seed]
    while stack:
        px, py = stack.pop()
        base = py * stride
        if not mask[base + px]:
            continue
        # Satır boyunca bitişik parçayı bul, temizle, komşu satırları sıraya al
        start = mask.rfind(0, base, base + px) + 1 or base
        end = mask.find(0, base + px, base + width)
        end = base + width if end < 0 else end
        mask[start:end] = bytes(end - start)
        painter.fillRect(start - base, py, end - start, 1, Qt.white)
        for ny in (py - 1, py + 1):
            if not 0 <= ny < height:
                continue
            nbase = ny * stride
            pos, stop = nbase + max(0, start - base - 1), nbase + min(width, end - base + 1)
            while (pos := mask.find(1, pos, stop)) >= 0:
                stack.append((pos - nbase, ny))
                nxt = mask.find(0, pos, stop)
                if nxt < 0:
                    break
                pos = nxt
    painter.end()
    return result


# ---------------------------------------------------------------- tuval

class DrawingCanvas(QWidget):
    """Çizim tuvali. Koordinatlar mantıksal tuval boyutundadır; görünüm pencereye sığar."""

    changed = Signal()

    def __init__(self, parent=None, width=800, height=600):
        super().__init__(parent)
        self._w, self._h = width, height
        self.setMinimumSize(width // 2, height // 2)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)

        self.brush_color = QColor("#111827")
        self.brush_size = 4
        self.fill_shapes = False
        self.current_tool = "pen"

        self._base: QImage | None = None      # öğe bilgisi olmayan eski resim
        self._items: tuple[dict, ...] = ()
        self._current: dict | None = None
        self._hover: dict | None = None
        self._history = [(None, ())]
        self._history_index = 0
        self._text_edit: QLineEdit | None = None
        self._image = self._render()
        self.set_tool("pen")

    # ---- görünüm
    def _view(self) -> tuple[float, float, float]:
        """(ölçek, x, y): tuvalin widget içindeki yeri."""
        scale = min(self.width() / self._w, self.height() / self._h)
        return scale, (self.width() - self._w * scale) / 2, (self.height() - self._h * scale) / 2

    def _to_canvas(self, pos: QPointF) -> tuple[float, float]:
        scale, ox, oy = self._view()
        return round((pos.x() - ox) / scale, 1), round((pos.y() - oy) / scale, 1)

    def _render(self) -> QImage:
        image = QImage(self._w * RENDER_SCALE, self._h * RENDER_SCALE, QImage.Format_RGB32)
        image.fill(Qt.white)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        p.scale(RENDER_SCALE, RENDER_SCALE)
        if self._base is not None:
            p.drawImage(QRectF(0, 0, self._w, self._h), self._base)
        for item in self._items:
            draw_item(p, item)
        p.end()
        return image

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        scale, ox, oy = self._view()
        p.translate(ox, oy)
        p.scale(scale, scale)
        rect = QRectF(0, 0, self._w, self._h)
        p.setClipRect(rect)
        p.drawImage(rect, self._image)
        if self._current:
            draw_item(p, self._current)
        if self._hover:
            # Çizgi sil: tıklanınca silinecek öğe kırmızıyla belirir
            p.fillPath(item_outline(self._hover), QColor(239, 68, 68, 150))

    # ---- fare
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        self._commit_text()
        pos = self._to_canvas(event.position())
        if self.current_tool == "stroke_eraser":
            self._erase_stroke_at(pos)
        elif self.current_tool == "text":
            self._start_text(pos)
        else:
            self._current = {
                "tool": self.current_tool, "points": [pos],
                "color": self.brush_color.name(), "size": self.brush_size,
            }
            if self.current_tool in FILLABLE and self.fill_shapes:
                self._current["fill"] = True
            if self.current_tool == "spray":
                self._current["seed"] = random.randrange(1, 1 << 30)
            self.update()

    def mouseMoveEvent(self, event):
        pos = self._to_canvas(event.position())
        if self.current_tool == "stroke_eraser":
            if event.buttons() & Qt.LeftButton:
                self._erase_stroke_at(pos, include_base=False)
            hover = self._item_at(pos)
            if hover is not self._hover:
                self._hover = hover
                self.update()
            return
        if self._current is None or not event.buttons() & Qt.LeftButton:
            return
        points = self._current["points"]
        if self._current["tool"] in SHAPE_TOOLS:
            if event.modifiers() & Qt.ShiftModifier:
                pos = self._constrain(points[0], pos)
            self._current["points"] = [points[0], pos]
        elif math.hypot(pos[0] - points[-1][0], pos[1] - points[-1][1]) >= 1.5:
            points.append(pos)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self._current is None:
            return
        item, self._current = self._current, None
        if item["tool"] in SHAPE_TOOLS:
            a, b = item["points"][0], item["points"][-1]
            if math.hypot(a[0] - b[0], a[1] - b[1]) < 3:
                self.update()
                return  # yalnızca tıklama: görünmez şekil ekleme
        self._commit(self._base, self._items + (item,))

    def leaveEvent(self, event):
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(event)

    def _constrain(self, a, b):
        """Shift: kare/daire oranı, çizgide 45 derece adımları."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        if self._current["tool"] in ("line", "arrow"):
            step = math.pi / 4
            angle, length = round(math.atan2(dy, dx) / step) * step, math.hypot(dx, dy)
            return round(a[0] + math.cos(angle) * length, 1), round(a[1] + math.sin(angle) * length, 1)
        side = max(abs(dx), abs(dy))
        return a[0] + math.copysign(side, dx), a[1] + math.copysign(side, dy)

    # ---- çizgi silme
    def _item_at(self, pos) -> dict | None:
        area = QPainterPath()
        area.addEllipse(QPointF(*pos), HIT_RADIUS, HIT_RADIUS)
        for item in reversed(self._items):
            # Silgi izi görünmez; tıklamayı altındaki çizgiye bırak
            if item["tool"] != "eraser" and item_outline(item).intersects(area):
                return item
        return None

    def _erase_stroke_at(self, pos, include_base: bool = True) -> bool:
        """Noktaya en yakın çizgi/şekli tamamen sil."""
        item = self._item_at(pos)
        if item is not None:
            self._hover = None
            self._commit(self._base, tuple(i for i in self._items if i is not item))
            return True
        if include_base and self._base is not None:
            kx, ky = self._base.width() / self._w, self._base.height() / self._h
            base = _erase_connected(self._base, int(pos[0] * kx), int(pos[1] * ky))
            if base is not None:
                self._commit(base, self._items)
                return True
        return False

    # ---- metin
    def _start_text(self, pos):
        scale, ox, oy = self._view()
        item = {"tool": "text", "points": [pos], "color": self.brush_color.name(),
                "size": self.brush_size, "text": ""}
        edit = QLineEdit(self)
        font = _text_font(item)
        font.setPixelSize(max(9, int(font.pixelSize() * scale)))
        edit.setFont(font)
        edit.setPlaceholderText(L("Metin yaz…"))
        edit.setStyleSheet(
            f"QLineEdit {{ background: rgba(255,255,255,0.9); color: {item['color']};"
            f" border: 1px dashed #64748b; border-radius: 0; padding: 0;"
            f" font-family: 'Segoe UI'; font-size: {font.pixelSize()}px; }}"
        )
        x, y = int(pos[0] * scale + ox), int(pos[1] * scale + oy)
        edit.setGeometry(x, y, max(80, min(320, self.width() - x)), int(QFontMetricsF(font).height()) + 4)
        edit.installEventFilter(self)
        self._text_edit = edit
        self._text_item = item
        edit.show()
        edit.setFocus()

    def _commit_text(self, keep: bool = True):
        edit, self._text_edit = self._text_edit, None
        if edit is None:
            return
        text = edit.text().strip()
        edit.removeEventFilter(self)
        edit.hide()
        edit.deleteLater()
        if keep and text:
            self._commit(self._base, self._items + ({**self._text_item, "text": text},))

    def eventFilter(self, obj, event):
        if obj is self._text_edit:
            if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
                self._commit_text(keep=event.key() != Qt.Key_Escape)
                return True  # Enter/Esc pencereye ulaşıp çizimi kapatmasın
            if event.type() == QEvent.FocusOut:
                self._commit_text()
        return super().eventFilter(obj, event)

    # ---- ayarlar
    def set_pen_color(self, color: QColor):
        self.brush_color = QColor(color)

    def set_pen_size(self, size: int):
        self.brush_size = max(1, int(size))

    def set_fill(self, on: bool):
        self.fill_shapes = bool(on)

    def set_tool(self, tool: str):
        self._commit_text()
        self.current_tool = tool
        self._hover = None
        self.setCursor({"stroke_eraser": Qt.PointingHandCursor, "text": Qt.IBeamCursor}.get(tool, Qt.CrossCursor))
        self.update()

    # ---- geçmiş
    def _commit(self, base, items):
        self._history = self._history[: self._history_index + 1] + [(base, items)]
        self._history = self._history[-MAX_HISTORY:]
        self._history_index = len(self._history) - 1
        self._restore()

    def _restore(self):
        self._base, self._items = self._history[self._history_index]
        self._image = self._render()
        self.update()
        self.changed.emit()

    def can_undo(self) -> bool:
        return self._history_index > 0

    def can_redo(self) -> bool:
        return self._history_index < len(self._history) - 1

    def undo(self):
        self._commit_text()
        if self.can_undo():
            self._history_index -= 1
            self._restore()

    def redo(self):
        self._commit_text()
        if self.can_redo():
            self._history_index += 1
            self._restore()

    def clear_canvas(self):
        self._commit_text(keep=False)
        if self._base is not None or self._items:
            self._commit(None, ())

    # ---- kaydet / yükle
    def get_image_bytes(self) -> bytes:
        """Çizimi, öğe bilgisi gömülü PNG olarak döndür."""
        self._commit_text()
        data = {"v": 1, "size": [self._w, self._h], "items": self._items}
        if self._base is not None:
            data["base"] = base64.b64encode(_png_bytes(self._base)).decode("ascii")
        image = QImage(self._image)
        image.setText(ITEMS_KEY, json.dumps(data, ensure_ascii=True, separators=(",", ":")))
        return _png_bytes(image)

    def load_from_bytes(self, image_bytes: bytes) -> bool:
        image = QImage()
        if not image.loadFromData(image_bytes):
            return False
        try:
            self._load_items(json.loads(image.text(ITEMS_KEY)))
        except Exception:
            # Eski çizim: yalnızca resim var
            self._w, self._h = image.width(), image.height()
            flat = QImage(image.size(), QImage.Format_RGB32)
            flat.fill(Qt.white)
            p = QPainter(flat)
            p.drawImage(0, 0, image)
            p.end()
            self._base, self._items = (None if _is_blank(flat) else flat), ()
        self._history = [(self._base, self._items)]
        self._history_index = 0
        self._restore()
        return True

    def _load_items(self, data: dict):
        width, height = (int(v) for v in data["size"])
        if not (100 <= width <= 8000 and 100 <= height <= 8000):
            raise ValueError("size")
        items = []
        for raw in data["items"]:
            item = {
                "tool": str(raw["tool"]),
                "points": [(float(x), float(y)) for x, y in raw["points"]],
                "color": QColor(raw["color"]).name(),
                "size": max(1, min(60, int(raw["size"]))),
            }
            if item["tool"] not in ALL_TOOLS or not item["points"]:
                raise ValueError("item")
            for key, cast in (("fill", bool), ("seed", int), ("text", str)):
                if key in raw:
                    item[key] = cast(raw[key])
            if item["tool"] == "text":
                item.setdefault("text", "")
            items.append(item)
        base = None
        if data.get("base"):
            base = QImage()
            if not base.loadFromData(base64.b64decode(data["base"])):
                raise ValueError("base")
        self._w, self._h, self._base, self._items = width, height, base, tuple(items)
