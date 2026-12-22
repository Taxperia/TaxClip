"""Ekran görüntüleri, hero, poster, kutu görseli ve simgeler.  python images.py <shots> <proje> <çıktı> [tr|en]"""
from common import *

W, H = 2560, 1440
SS, LG, TR = ("screenshots", "logos", "trailer") if LANG == "en" else ("ekran-goruntuleri", "logolar", "fragman")
for d in (SS, LG, TR): (OUT / d).mkdir(parents=True, exist_ok=True)
BG = background(W, H)
NAMES = {'01-pano-gecmisi': '01-clipboard-history',
         '02-hizli-yapistir': '02-quick-paste',
         '03-acik-tema': '03-light-theme',
         '04-notlar': '04-notes',
         '05-hatirlatmalar': '05-reminders',
         '06-temalar': '06-themes',
         '07-gorsel-onizleme': '07-image-preview',
         '08-mor-tema': '08-purple-theme'}


def save(img, rel):
    to_pil(img).convert("RGB").save(OUT / rel, optimize=True); print(rel, img.width(), img.height(), flush=True)


def scr(name, fn):
    o = BG.copy(); p = painter(o); fn(p); p.end(); save(o, f"{SS}/{NAMES[name] if LANG == 'en' else name}.png")


def win(p, name, width=1900, x=None, y=None):
    q = shot(name, width, 20); put(p, q, (W - q.width()) / 2 if x is None else x, (H - q.height()) / 2 if y is None else y, 20, 50); return q


def reminder(p):
    win(p, "reminders.png", 1760, 150, 190)
    q = shot("reminder_popup.png", 1050); put_raw(p, q, W - q.width() - 60, 40)


def dialog(name, width, rad=0):
    def f(p):
        q = shot(name, width, rad or None); (put if rad else put_raw)(p, q, (W - q.width()) / 2, (H - q.height()) / 2)
    return f


def picker(p):
    e, cx, cy = editor(1900, 1230, DOC, k=1.45); x, y = (W - 1900) / 2, (H - 1230) / 2; put(p, e, x, y, 23, 50)
    q = shot("picker_3.png", 900); put_raw(p, q, x + cx + 8, y + cy + 40)


scr("01-pano-gecmisi", lambda p: win(p, "all.png"))
scr("02-hizli-yapistir", picker)
scr("03-acik-tema", lambda p: win(p, "themes/mint.png"))
scr("04-notlar", lambda p: win(p, "notes.png"))
scr("05-hatirlatmalar", reminder)
scr("06-temalar", dialog("settings.png", 1840, 24))
scr("07-gorsel-onizleme", dialog("preview.png", 1850))
scr("08-mor-tema", lambda p: win(p, "themes/purple.png"))


def art(w, h, cx, cy, u, lg, spread=1.0, title=None):
    o = background(w, h); p = painter(o)
    glow = QRadialGradient(cx, cy, u * .75); glow.setColorAt(0, QColor(110, 255, 190, 120)); glow.setColorAt(1, QColor(110, 255, 190, 0)); p.fillRect(o.rect(), glow)
    s = (int(u * .62), int(u * .44))
    for kind, dx, dy, a in (("code", -.64, -.16, -17), ("color", .64, -.2, 16), ("dusk", -.42, .13, -8), ("text", .42, .11, 8)):
        put_rot(p, sheet(kind, *s), cx + dx * u * spread, cy + dy * u, a, blur=int(u * .035))
    L = logo(lg); p.drawImage(QPointF(cx - L.width() / 2 - lg * .25, cy - L.height() / 2 - lg * .25 + lg * .05), logo_shadow(L, lg))
    p.drawImage(QPointF(cx - L.width() / 2, cy - L.height() / 2), L)
    if title: text(p, "TaxClip", cx, title[0], font(title[1], QFont.Bold))
    p.end(); return o


save(art(3840, 2160, 1920, 960, 1750, 880, 1.06), f"{TR}/hero-16x9-3840x2160.png")
save(art(1440, 2160, 720, 640, 900, 560, .78, (1060, 250)), f"{LG}/poster-1440x2160.png")
save(art(2160, 2160, 1080, 700, 1180, 700, .86, (1120, 270)), f"{LG}/{'box' if LANG == 'en' else 'kutu'}-2160x2160.png")
for n in (300, 150, 71):
    L = logo(n * .88); o = canvas(n, n); p = painter(o); p.drawImage(QPointF(round((n - L.width()) / 2), round((n - L.height()) / 2)), L); p.end()
    to_pil(o).save(OUT / f"{LG}/{'icon' if LANG == 'en' else 'simge'}-{n}x{n}.png"); print("simge", n)
