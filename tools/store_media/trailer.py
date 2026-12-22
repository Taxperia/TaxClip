"""Mağaza fragmanı: 1920x1080, 30 fps, H.264 High ~50 Mbps, GOP 15, AAC 384 kbps 48 kHz.

python trailer.py <shots> <proje> <çıktı> [tr|en] [--still sn,sn,...]
Müzik ve efektler burada sentezlenir (telifsiz).
"""
import subprocess, wave
from common import *

W, H, FPS = 1920, 1080, 30
T = {
    "tr": dict(tag="Kopyaladığın her şey elinin altında", hist="Her kopya kendiliğinden kaydedilir", pick="İmlecin yanında seç, yapıştır",
               cyc="V'ye bastıkça bir önceki kopya", notes="Notlar", rem="Hatırlatmalar", lists="Listeler", same="aynı pencerede",
               pop="Hatırlatmalar tam zamanında", theme="Sana uyan temayı seç", end="Windows için pano geçmişi"),
    "en": dict(tag="Everything you copy, within reach", hist="Every copy is saved for you", pick="Pick it next to your cursor",
               cyc="Tap V to step back through copies", notes="Notes", rem="Reminders", lists="Lists", same="in the same window",
               pop="Reminders right on time", theme="Pick a theme that suits you", end="Clipboard history for Windows"),
}[LANG]
cl = lambda t: max(0.0, min(1.0, t))
eo = lambda t: 1 - (1 - cl(t)) ** 4
io = lambda t: cl(t) ** 2 * (3 - 2 * cl(t))


def back(t, s=1.4):
    t = cl(t) - 1; return t * t * ((s + 1) * t + s) + 1


BG = background(W + 120, H + 70); LOGO = logo(330); LSH = logo_shadow(LOGO, 330)
CAP = font(66, QFont.DemiBold); events = []   # (sn, ses)


def cap(p, s, t, dur, y=92):
    a = eo(t / .5) * (1 - io((t - dur + .3) / .3)); text(p, s, W / 2, y + (1 - eo(t / .6)) * 26, CAP, op=a)


def key(label, w=None, h=92):
    f = font(36, QFont.DemiBold); w = w or max(h, QFontMetricsF(f).horizontalAdvance(label) + 56); o = canvas(w, h + 10); p = painter(o)
    p.fillPath(rpath(QRectF(0, 8, w, h), 20), QColor("#9fc4b7")); p.fillPath(rpath(QRectF(0, 0, w, h), 20), QColor("#f7fcfa"))
    text(p, label, w / 2, (h - QFontMetricsF(f).height()) / 2, f, "#0b3b2f"); p.end()
    q = canvas(w, h + 10); p = painter(q); p.fillPath(rpath(QRectF(0, 8, w, h), 20), QColor("#34e39a")); text(p, label, w / 2, 8 + (h - QFontMetricsF(f).height()) / 2, f, "#04291f"); p.end()
    return o, q


def keys(p, names, down, op, y=944, cx=1290):
    ks = [KEYS[n] for n in names]; tot = sum(k[0].width() for k in ks) + 22 * (len(ks) - 1); x = cx - tot / 2
    p.save(); p.setOpacity(op)
    for n, k in zip(names, ks):
        p.drawImage(QPointF(x, y + (1 - op) * 20), k[1 if n in down else 0]); x += k[0].width() + 22
    p.restore()


KEYS = {n: key(n) for n in ("Ctrl", "Alt", "Shift", "V", "Enter")}
WW = 1400; K = WW / 1100   # ana pencere genişliği ve mantıksal ölçek
WX, WY = (W - WW) / 2, 222
M = {n: shot(n + ".png", WW, 16) for n in ("all", "notes", "reminders", "todos")}
TH = [shot(f"themes/{n}.png", WW, 16) for n in ("mint", "purple", "sunset", "forest", "cyberpunk", "rose")]
PICK = [shot(f"picker_{i}.png", 580) for i in range(4)]; CYC = [shot(f"cycle_{i}.png", 580) for i in range(3)]
POP = shot("reminder_popup.png", 960)
SH = {k: sheet(k, 470, 334) for k in ("code", "color", "dusk", "text", "dawn")}

# Kart alanları (mantıksal piksel): kartlar tek tek belirsin diye boş pencere hazırlanır
CARDS = [QRectF((234 + c * 272) * K, (133 + r * 180) * K, 264 * K, 172 * K) for r in range(3) for c in range(3)]
EMPTY = M["all"].copy(); _p = painter(EMPTY); _c = M["all"].pixelColor(int(1070 * K), int(400 * K))
for r in CARDS: _p.fillRect(r, _c)
_p.end()
CROP = [M["all"].copy(r.toAlignedRect()) for r in CARDS]


def s_intro(p, t, d):
    e = [("code", -620, -190, -17), ("color", 620, -200, 16), ("dusk", -420, 130, -8), ("text", 420, 120, 8), ("dawn", 0, -235, 3)]
    for i, (k, x, y, a) in enumerate(e):
        inn = eo((t - i * .09) / .75); out = io((t - 1.25 - i * .05) / .6); r = inn * (1 - out); far = 1 + (1 - inn) * .9
        if inn > 0 and out < 1: put_rot(p, SH[k], W / 2 + x * far * (1 - out), 430 + y * far * (1 - out), a * (1 + out * 2), (.7 + .3 * inn) * (1 - out * .85), cl(inn * 1.6) * (1 - io((out - .7) / .3)), 24)
    k = back((t - 1.7) / .55, 2.2)
    if t > 1.7:
        p.save(); p.translate(W / 2, 430); p.scale(k, k); p.drawImage(QPointF(-LOGO.width() / 2 - 82, -LOGO.height() / 2 - 66), LSH); p.drawImage(QPointF(-LOGO.width() / 2, -LOGO.height() / 2), LOGO); p.restore()
        text(p, "TaxClip", W / 2, 620 + (1 - eo((t - 2.0) / .6)) * 30, font(132, QFont.Bold), op=eo((t - 2.0) / .5))
        text(p, T["tag"], W / 2, 800 + (1 - eo((t - 2.3) / .6)) * 24, font(48, QFont.Normal), "#d7f7e9", eo((t - 2.3) / .5))


def s_hist(p, t, d):
    cap(p, T["hist"], t, d); y = WY + (1 - eo(t / .7)) * 900; put(p, EMPTY, WX, y, 16, 40)
    for i in range(9):
        j = 8 - i; k = (t - .75 - i * .21) / .42   # en eskiden en yeniye
        if k > 0:
            s = .72 + .28 * back(k, 2); r = CARDS[j]; p.save(); p.setOpacity(cl(k * 2.4)); p.translate(WX + r.center().x(), y + r.center().y()); p.scale(s, s)
            p.drawImage(QPointF(-r.width() / 2, -r.height() / 2), CROP[j]); p.restore()


PASTE = (["The meeting moved to Thursday at 2 PM. Please share the final", "slides by Wednesday evening."] if LANG == "en" else
         ["Toplantı perşembe 14:00'e alındı. Sunumun son halini çarşamba", "akşamına kadar paylaşalım."])
EX, EY, EW, EH = 260, 222, 1400, 680
ED = {}; DOC2 = [DOC[0], ("t", "We finished the first draft of the new design. Next step: share it." if LANG == "en" else
                                "Yeni tasarımın ilk taslağını bitirdik. Sıradaki adım ekiple paylaşmak.")]


def doc(extra, caret):
    k = (tuple(extra), caret)
    if k not in ED: ED[k] = editor(EW, EH, DOC2 + (list(extra) or [("t", "")]), caret, 1.0)
    return ED[k]


def popup(p, img, x, y, a):
    if a > 0: p.save(); p.setOpacity(cl(a)); s = .94 + .06 * a; p.translate(x, y); p.scale(s, s); p.drawImage(0, 0, img); p.restore()


def s_pick(p, t, d):
    cap(p, T["pick"], t, d); done = t > 4.0; blink = int(t * 2) % 2 == 0
    e, cx, cy = doc([("t", x) for x in PASTE] if done else [], blink or 1 < t < 4)
    y = EY + (1 - eo(t / .6)) * 900; put(p, e, EX, y, 16, 40)
    _, cx, cy = doc([], True); i = 0 if t < 2.2 else 1 if t < 2.65 else 2 if t < 3.1 else 3
    if 1.45 < t < 4.15: popup(p, PICK[i], EX + cx + 6, y + cy + 24, eo((t - 1.45) / .25) * (1 - io((t - 4.0) / .13)))
    hold = 1.2 < t < 1.6; a = io((t - .7) / .3) * (1 - io((t - 1.9) / .25))
    if a > 0: keys(p, ["Alt", "Shift", "V"], ["Alt", "Shift", "V"] if hold else [], a)
    b = io((t - 3.45) / .25) * (1 - io((t - d + .3) / .3))
    if b > 0: keys(p, ["Enter"], ["Enter"] if 3.85 < t < 4.15 else [], b)


def s_cyc(p, t, d):
    cap(p, T["cyc"], t, d); base = [("t", x) for x in PASTE]; done = t > 3.35
    e, cx, cy = doc(base + [("c", "#10B981")] if done else base + [("t", "")], int(t * 2) % 2 == 0)
    put(p, e, EX, EY, 16, 40); _, cx, cy = doc(base + [("t", "")], True); taps = (.9, 1.6, 2.3); i = sum(t > x for x in taps) - 1
    if i >= 0 and t < 3.5: popup(p, CYC[i], EX + cx + 6, EY + cy + 24, eo((t - .9) / .25) * (1 - io((t - 3.35) / .13)))
    down = (["Ctrl", "Alt"] if .6 < t < 3.35 else []) + (["V"] if any(x - .02 < t < x + .24 for x in taps) else [])
    keys(p, ["Ctrl", "Alt", "V"], down, io((t - .15) / .3) * (1 - io((t - d + .3) / .3)))


def s_pages(p, t, d):
    pos = io((t - 1.5) / .6) + io((t - 3.1) / .6); names = [T["notes"], T["rem"], T["lists"]]; step = 1620
    y = WY + (1 - eo(t / .7)) * 900; f = font(66, QFont.DemiBold); out = 1 - io((t - d + .3) / .3)
    for i, n in enumerate(("notes", "reminders", "todos")):
        o = abs(i - pos)
        if o < 1.4: put(p, M[n], WX + (i - pos) * step, y, 16, 40)
        text(p, names[i], W / 2 + (i - pos) * 420, 92, f, op=(1 - cl(o * 1.8)) * eo(t / .5) * out)
    text(p, T["same"], W / 2, 172, font(30, QFont.Normal), "#c8f2e1", eo((t - .2) / .5) * out)


def s_pop(p, t, d):
    cap(p, T["pop"], t, d); e, _, _ = doc([("t", x) for x in PASTE] + [("c", "#10B981")], False); put(p, e, EX, EY, 16, 40)
    k = back((t - .7) / .6, 1.6)
    if t > .7: p.save(); p.setOpacity(cl((t - .7) / .2)); p.drawImage(QPointF((W - POP.width()) / 2, 520 - (1 - k) * -420), POP); p.restore()


def s_theme(p, t, d):
    cap(p, T["theme"], t, d); y = WY + (1 - eo(t / .7)) * 900; put(p, M["all"], WX, y, 16, 40)
    for i, q in enumerate(TH):
        k = (t - 1.0 - i * .72) / .62
        if k <= 0: continue
        p.save()
        if k < 1:
            c = QPainterPath(); r = io(k) * 1750; c.addEllipse(QPointF(WX + 60, y + 60), r, r); p.setClipPath(c)
        p.drawImage(QPointF(WX, y), q); p.restore()


def s_end(p, t, d):
    k = back(t / .6, 2); p.save(); p.translate(W / 2, 400); p.scale(k, k); p.drawImage(QPointF(-LOGO.width() / 2 - 82, -LOGO.height() / 2 - 66), LSH); p.drawImage(QPointF(-LOGO.width() / 2, -LOGO.height() / 2), LOGO); p.restore()
    text(p, "TaxClip", W / 2, 590 + (1 - eo((t - .3) / .6)) * 30, font(132, QFont.Bold), op=eo((t - .3) / .5))
    text(p, T["end"], W / 2, 770 + (1 - eo((t - .6) / .6)) * 24, font(48, QFont.Normal), "#d7f7e9", eo((t - .6) / .5))


SC = [(s_intro, 4.0), (s_hist, 4.6), (s_pick, 5.4), (s_cyc, 4.6), (s_pages, 5.0), (s_pop, 3.4), (s_theme, 6.0), (s_end, 4.0)]
FADE = .3; ST = [sum(d for _, d in SC[:i]) for i in range(len(SC))]; TOTAL = sum(d for _, d in SC)
SMOOTH = {s_cyc, s_pop}   # aynı düzenleyici sahnesi sürer; geçişte zemine dönülmez


def frame(g):
    i = max(j for j in range(len(ST)) if ST[j] <= g + 1e-6); fn, d = SC[i]; t = g - ST[i]
    o = canvas(W, H); p = painter(o); bx, by = -60 + 50 * math.sin(g * .16), -35 + 28 * math.cos(g * .13); p.drawImage(QPointF(bx, by), BG); fn(p, t, d)
    nxt = SC[i + 1][0] if i + 1 < len(SC) else None; a = 0
    if nxt not in SMOOTH and nxt: a = io((t - d + FADE) / FADE)
    if fn is s_pop: a = max(a, 1 - io(t / FADE))
    if fn is s_end: a = 0; b = io((t - d + .5) / .5); p.fillRect(0, 0, W, H, QColor(3, 30, 25, int(255 * b)))
    if a > 0: p.setOpacity(a); p.drawImage(QPointF(bx, by), BG)
    p.end(); return o


def music(path):
    sr = 48000; n = int(TOTAL * sr); L = np.zeros((n + sr * 3, 2)); rng = np.random.default_rng(5); f = lambda m: 440 * 2 ** ((m - 69) / 12)
    def add(x, at, g=1.0, pan=0.0):
        i = int(at * sr); x = x[: max(0, len(L) - i)]; L[i:i + len(x), 0] += x * g * (1 - max(0, pan)); L[i:i + len(x), 1] += x * g * (1 + min(0, pan))
    beat = 60 / 104; bar = beat * 4; chords = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 60, 64), (55, 59, 62, 66 - 2)]
    nb = int(TOTAL / bar) + 1; mel = [0, 2, 1, 3, 2, 1, 3, 2]
    for b in range(nb):
        c = chords[b % 4]; t = np.arange(int(sr * (bar + .9))) / sr; env = np.minimum(t / .5, 1) * np.minimum((bar + .9 - t) / .9, 1)
        for j, m in enumerate(c):
            for det, pan in ((-.06, -.5), (.06, .5)):
                w = sum(np.sin(2 * np.pi * f(m + det) * h * t + j) / h ** 2.1 for h in (1, 2, 3, 4)); add(w * env, b * bar, .042, pan)
        add(np.sin(2 * np.pi * f(c[0] - 12) * t) * env, b * bar, .10)
        for s in range(8):
            at = b * bar + s * beat / 2; m = c[mel[s]] + 12 + (12 if s in (3, 6) else 0); tt = np.arange(int(sr * .9)) / sr
            w = (np.sin(2 * np.pi * f(m) * tt) + .35 * np.sin(4 * np.pi * f(m) * tt) * np.exp(-tt * 9)) * np.exp(-tt * 6) * np.minimum(tt / .004, 1)
            if at > 1.6:
                for r in range(4): add(w, at + r * beat * .75, .075 * .42 ** r, (-.4, .4)[(s + r) % 2])
        if 4 <= b * bar + .01 < TOTAL - 4.2:
            for q in range(4):
                tt = np.arange(int(sr * .3)) / sr; add(np.sin(2 * np.pi * (48 * tt + 5.5 * (1 - np.exp(-tt * 26)))) * np.exp(-tt * 13), b * bar + q * beat, .24)
                h = np.diff(rng.normal(0, 1, int(sr * .06)), prepend=0) * np.exp(-np.arange(int(sr * .06)) / sr * 80); add(h, b * bar + (q + .5) * beat, .022, .25)
    def click(at, g=.14):
        tt = np.arange(int(sr * .05)) / sr; add((rng.normal(0, 1, len(tt)) * .5 + np.sin(2 * np.pi * 1700 * tt)) * np.exp(-tt * 120), at, g)
    def whoosh(at, g=.05):
        x = rng.normal(0, 1, int(sr * .6)); x = np.convolve(x, np.ones(24) / 24, "same"); add(x * np.sin(np.pi * np.linspace(0, 1, len(x))) ** 2, at, g * 3)
    def ding(at, g=.1):
        tt = np.arange(int(sr * 1.2)) / sr
        for k, m in enumerate((84, 88)): add(np.sin(2 * np.pi * f(m) * tt) * np.exp(-tt * 4.5), at + k * .11, g)
    for i in range(9): click(ST[1] + .78 + i * .21, .06)
    for x in (1.2, 2.2, 2.65, 3.1, 3.85): click(ST[2] + x)
    for x in (.6, .9, 1.6, 2.3): click(ST[3] + x)
    for x in (ST[1], ST[2], ST[4], ST[4] + 1.5, ST[4] + 3.1, ST[6]): whoosh(x)
    ding(ST[0] + 1.75, .06); ding(ST[5] + .75); ding(ST[7] + .1, .06)
    for i in range(6): whoosh(ST[6] + 1.0 + i * .72, .03)
    x = L[:n]; x *= np.minimum(np.arange(n) / (.15 * sr), 1)[:, None] * np.clip((TOTAL - np.arange(n) / sr) / 1.6, 0, 1)[:, None]; x = np.tanh(x * 1.1); x *= .8 / np.abs(x).max()
    with wave.open(str(path), "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype("<i2").tobytes())


N = dict(dir="trailer", mp4="taxclip-trailer-en", cover="trailer-thumbnail-en", vtt="captions-en") if LANG == "en" else dict(dir="fragman", mp4="taxclip-fragman-tr", cover="fragman-kapak-tr", vtt="altyazi-tr")
out = OUT / N["dir"]; out.mkdir(parents=True, exist_ok=True)
if "--still" in sys.argv:
    for s in sys.argv[sys.argv.index("--still") + 1].split(","): to_pil(frame(float(s))).convert("RGB").save(OUT / f"still_{float(s):05.1f}.png")
    sys.exit()
wav = OUT / "_muzik.wav"; music(wav); mp4 = out / f"{N['mp4']}.mp4"
pr = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav),
    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-profile:v", "high", "-level", "4.2", "-preset", "medium",
    "-b:v", "50M", "-minrate", "50M", "-maxrate", "50M", "-bufsize", "50M", "-x264-params", "nal-hrd=cbr:force-cfr=1", "-g", "15", "-keyint_min", "15", "-sc_threshold", "0", "-bf", "2", "-flags", "+cgop", "-coder", "1",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "384k", "-ac", "2", "-shortest", "-use_editlist", "0", "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE)
for k in range(round(TOTAL * FPS)):
    img = frame(k / FPS)  # constBits okunurken görüntü yaşamalı
    pr.stdin.write(bytes(img.constBits()))
pr.stdin.close(); print(mp4.name, "rc", pr.wait(), TOTAL, "sn"); wav.unlink()
to_pil(frame(ST[1] + 3.6)).convert("RGB").save(out / f"{N['cover']}-1920x1080.png")
VTT = {0: T["tag"], 1: T["hist"], 2: T["pick"], 3: T["cyc"], 4: f'{T["notes"]}, {T["rem"].lower()}, {T["lists"].lower()}: {T["same"]}', 5: T["pop"], 6: T["theme"], 7: T["end"]}
tc = lambda s: f"00:00:{s:06.3f}"; note = {"tr": "[Hafif elektronik müzik]", "en": "[Light electronic music]"}[LANG]
(out / f"{N['vtt']}.vtt").write_text("WEBVTT\n\n" + "\n".join(f"{tc(ST[i] + .2)} --> {tc(ST[i] + SC[i][1] - .1)}\n{(note + chr(10)) if i == 0 else ''}{s}\n" for i, s in VTT.items()), encoding="utf-8")
