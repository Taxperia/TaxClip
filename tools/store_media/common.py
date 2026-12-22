"""Mağaza görselleri için ortak çizim yardımcıları (Qt offscreen)."""
import math, os, random, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient)

app = QGuiApplication.instance() or QGuiApplication([])
for f in ("segoeui", "segoeuib", "seguisb", "seguibl", "consola"):
    QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")
SHOTS, PROJ, OUT = (Path(a).resolve() for a in sys.argv[1:4])
LANG = sys.argv[4] if len(sys.argv) > 4 else "tr"
FMT = QImage.Format_ARGB32_Premultiplied


def font(px, weight=QFont.DemiBold, family="Segoe UI"):
    f = QFont(family); f.setPixelSize(int(px)); f.setWeight(weight); f.setHintingPreference(QFont.PreferNoHinting); return f


def canvas(w, h, fill=Qt.transparent):
    i = QImage(int(w), int(h), FMT); i.fill(fill); return i


def painter(img):
    p = QPainter(img); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing); return p


def to_pil(q):
    q = q.convertToFormat(QImage.Format_RGBA8888)
    return Image.frombuffer("RGBA", (q.width(), q.height()), bytes(q.constBits()), "raw", "RGBA", q.bytesPerLine(), 1)


def to_q(im):
    im = im.convert("RGBA"); d = im.tobytes()
    return QImage(d, im.width, im.height, im.width * 4, QImage.Format_RGBA8888).copy().convertToFormat(FMT)


def rpath(r, rad):
    p = QPainterPath(); p.addRoundedRect(r, rad, rad); return p


def shot(name, width, radius=None, border=True):
    """Yakalamayı genişliğe ölçekler, köşeleri yuvarlar."""
    im = Image.open(SHOTS / name).convert("RGBA")
    im = im.resize((int(width), round(im.height * width / im.width)), Image.LANCZOS)
    q = to_q(im)
    if radius is None:
        return q
    o = canvas(q.width(), q.height()); p = painter(o); r = QRectF(0, 0, q.width(), q.height())
    p.setClipPath(rpath(r, radius)); p.drawImage(0, 0, q); p.setClipping(False)
    if border:
        p.setPen(QPen(QColor(255, 255, 255, 46), 2)); p.drawPath(rpath(r.adjusted(1, 1, -1, -1), radius))
    p.end(); return o


_sh = {}


def shadow(w, h, rad, blur, alpha):
    k = (int(w), int(h), int(rad), int(blur), alpha)
    if k not in _sh:
        o = canvas(w + blur * 4, h + blur * 4); p = painter(o)
        p.fillPath(rpath(QRectF(blur * 2, blur * 2, w, h), rad), QColor(0, 18, 12, alpha)); p.end()
        _sh[k] = to_q(to_pil(o).filter(ImageFilter.GaussianBlur(blur)))
    return _sh[k]


def put(p, img, x, y, rad=16, blur=36, alpha=170, dy=22):
    p.drawImage(QPointF(x - blur * 2, y - blur * 2 + dy), shadow(img.width(), img.height(), rad, blur, alpha))
    p.drawImage(QPointF(x, y), img)


def put_raw(p, img, x, y):
    p.drawImage(QPointF(x, y), img)


def ribbon(p, cx, cy, w, h, ang, c1, c2, op):
    p.save(); p.translate(cx, cy); p.rotate(ang); p.setOpacity(op)
    g = QLinearGradient(-w / 2, -h / 2, w / 2, h / 2); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2))
    p.fillPath(rpath(QRectF(-w / 2, -h / 2, w, h), h * .36), g); p.restore()


def background(w, h, ribbons=True, seed=3):
    """Logonun yeşillerinden koyu zümrüt zemin; bantlaşmayı önleyen ince gürültü."""
    o = canvas(w, h); p = painter(o); u = max(w, h)
    g = QLinearGradient(0, 0, w, h)
    for s, c in ((0, "#0c5a49"), (.5, "#073f36"), (1, "#05302c")): g.setColorAt(s, QColor(c))
    p.fillRect(0, 0, w, h, g)
    for x, y, r, c, a in ((.82, .05, .55, "#34e39a", 120), (.08, .95, .5, "#0fb5a0", 105), (.45, .4, .5, "#14a06e", 60)):
        rg = QRadialGradient(w * x, h * y, u * r); q = QColor(c); q.setAlpha(a); rg.setColorAt(0, q); q.setAlpha(0); rg.setColorAt(1, q)
        p.fillRect(0, 0, w, h, rg)
    if ribbons:
        ribbon(p, w * .97, h * .16, u * .62, u * .17, -38, "#6ff7b4", "#0a8a5c", .20)
        ribbon(p, w * 1.0, h * .52, u * .62, u * .17, -38, "#1fd58a", "#065f46", .22)
        ribbon(p, w * .02, h * .86, u * .55, u * .15, -38, "#5eead4", "#0f766e", .16)
    p.end()
    a = np.asarray(to_pil(o).convert("RGB")).astype(np.float32)
    n = np.random.default_rng(seed).normal(0, 1.1, a.shape[:2])[..., None]
    return to_q(Image.fromarray(np.clip(a + n, 0, 255).astype(np.uint8)))


def logo(size):
    ic = Image.open(PROJ / "assets/icons/logo.png").convert("RGBA")
    im = ic.crop(ic.getchannel("A").getbbox()); k = size / max(im.size)
    return to_q(im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS))


def logo_shadow(L, size, alpha=150):
    m = int(size * .25); a = to_pil(L).getchannel("A").point(lambda v: v * alpha // 255)
    im = Image.new("RGBA", (L.width() + 2 * m, L.height() + 2 * m), (0, 30, 22, 0)); im.paste(Image.merge("RGBA", [Image.new("L", a.size, v) for v in (0, 30, 22)] + [a]), (m, m))
    return to_q(im.filter(ImageFilter.GaussianBlur(size * .05)))


def scenery(w, h, sky1, sky2, sun, hills, seed):
    rnd = random.Random(seed); o = canvas(w, h); p = painter(o)
    g = QLinearGradient(0, 0, 0, h); g.setColorAt(0, QColor(sky1)); g.setColorAt(.75, QColor(sky2)); p.fillRect(o.rect(), g)
    p.setPen(Qt.NoPen); p.setBrush(QColor(sun)); p.drawEllipse(QPointF(w * .6, h * .34), h * .11, h * .11)
    for k, c in enumerate(hills):
        a = [rnd.uniform(0, 6.28) for _ in range(2)]; pts = [QPointF(0, h)]
        for x in range(0, int(w) + 5, 4):
            t = x / w * 6.28; pts.append(QPointF(x, h * (.55 + .14 * k) - h * (.08 * math.sin(t + a[0]) + .035 * math.sin(2.6 * t + a[1]))))
        pts.append(QPointF(w, h)); p.setBrush(QColor(c)); p.drawPolygon(QPolygonF(pts))
    p.end(); return o


def sheet(kind, w=620, h=440):
    """Kopyalanan içeriği simgeleyen soyut kart (yazısız): resim, metin, renk, kod."""
    o = canvas(w, h); p = painter(o); r = QRectF(0, 0, w, h); rad = h * .11
    p.setClipPath(rpath(r, rad))
    bars = lambda rows, x0, y0, hh, gap: [p.fillPath(rpath(QRectF(x0 + a * w, y0 + i * gap, b * w, hh), hh / 2), QColor(c)) for i, row in enumerate(rows) for a, b, c in row]
    if kind == "dusk": p.drawImage(0, 0, scenery(w, h, "#312e81", "#fb7185", "#fde68a", ["#7c3aed", "#4c1d95", "#1e1b4b"], 4))
    elif kind == "dawn": p.drawImage(0, 0, scenery(w, h, "#f97316", "#fef3c7", "#fffbeb", ["#fb923c", "#c2410c", "#7c2d12"], 15))
    elif kind == "text":
        p.fillRect(r, QColor("#f4fbf8"))
        bars([[(0, .42, "#0f5c47")], [(0, .78, "#a9cfc1")], [(0, .7, "#a9cfc1")], [(0, .8, "#a9cfc1")], [(0, .36, "#a9cfc1")]], w * .1, h * .16, h * .065, h * .15)
    elif kind == "code":
        p.fillRect(r, QColor("#101a1c"))
        bars([[(0, .16, "#f472b6"), (.19, .3, "#e2e8f0")], [(.08, .2, "#34d399"), (.31, .34, "#fbbf24")], [(.08, .34, "#93c5fd")], [(.16, .24, "#e2e8f0"), (.43, .2, "#34d399")], [(0, .1, "#f472b6")]], w * .1, h * .16, h * .065, h * .15)
    elif kind == "color":
        for i, c in enumerate(("#10b981", "#22d3ee", "#facc15", "#fb7185")): p.fillRect(QRectF(i * w / 4, 0, w / 4 + 1, h), QColor(c))
    p.setClipping(False); p.setPen(QPen(QColor(255, 255, 255, 70), max(2, h * .006))); p.drawPath(rpath(r.adjusted(1.5, 1.5, -1.5, -1.5), rad)); p.end(); return o


def put_rot(p, img, cx, cy, ang, scale=1.0, op=1.0, blur=34):
    p.save(); p.translate(cx, cy); p.rotate(ang); p.scale(scale, scale); p.setOpacity(op)
    put(p, img, -img.width() / 2, -img.height() / 2, img.height() * .11, blur, 150, 26); p.restore()


def text(p, s, cx, y, f, color="#ffffff", op=1.0):
    """Yatay ortalı, y = üst kenar."""
    m = QFontMetricsF(f); p.save(); p.setOpacity(p.opacity() * max(0, min(1, op))); path = QPainterPath()
    path.addText(cx - m.horizontalAdvance(s) / 2, y + m.ascent(), f, s); p.fillPath(path, QColor(color)); p.restore()


DOC = [("h", "Proje günlüğü"), ("t", "Bugün yeni tasarımın ilk taslağını bitirdik. Renkleri sadeleştirdik"), ("t", "ve boşlukları artırdık. Sıradaki adım ekiple paylaşmak."), ("t", "")]

if LANG == "en":
    DOC = [("h", "Project journal"), ("t", "We finished the first draft of the new design today. Simpler colors,"), ("t", "more white space. Next step: share it with the team."), ("t", "")]


def editor(w, h, lines, caret=True, k=1.0):
    """Yapıştırmanın hedefi olan sade, markasız metin düzenleyici. Dönüş: (görsel, imleç x, imleç y)."""
    o = canvas(w, h); p = painter(o); r = QRectF(0, 0, w, h); p.setClipPath(rpath(r, 16 * k))
    p.fillRect(r, QColor("#fbfdfc")); p.fillRect(QRectF(0, 0, w, 52 * k), QColor("#e8f1ed"))
    p.setPen(QPen(QColor("#5b7168"), 1.8 * k))
    for i in range(3):
        x = w - (34 + i * 48) * k; y = 26 * k; s = 6 * k
        if i == 0: p.drawLine(QPointF(x - s, y - s), QPointF(x + s, y + s)); p.drawLine(QPointF(x - s, y + s), QPointF(x + s, y - s))
        elif i == 1: p.drawRect(QRectF(x - s, y - s, 2 * s, 2 * s))
        else: p.drawLine(QPointF(x - s, y), QPointF(x + s, y))
    x0, y = 84 * k, 104 * k; cx = cy = 0
    for kind, s in lines:
        f = font((44 if kind == "h" else 29) * k, QFont.DemiBold if kind == "h" else QFont.Normal); m = QFontMetricsF(f)
        if kind == "c":
            p.fillPath(rpath(QRectF(x0, y + 4 * k, 34 * k, 34 * k), 8 * k), QColor(s)); off = 48 * k
        else: off = 0
        path = QPainterPath(); path.addText(x0 + off, y + m.ascent(), f, s); p.fillPath(path, QColor("#10231c" if kind == "h" else "#2d4139"))
        cx, cy = x0 + off + m.horizontalAdvance(s) + 3 * k, y; y += (76 if kind == "h" else 52) * k
    if caret: p.fillRect(QRectF(cx, cy + 4 * k, 2.6 * k, 34 * k), QColor("#059669"))
    p.end(); return o, cx, cy
