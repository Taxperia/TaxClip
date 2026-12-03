"""README görselleri ve tanıtım videosu üretir (Pillow + ffmpeg gerekir).

Önce: python tools/readme_media/capture_all.py . <shots>
Sonra: python tools/readme_media/make_media.py <shots> .
Çıktı: <proje>/docs/images/*.png, docs/images/demo.gif, docs/media/taxclip-demo.mp4
"""
import sys, os, subprocess, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SH = Path(sys.argv[1]); PROJ = Path(sys.argv[2])
IMG = PROJ / "docs" / "images"; MED = PROJ / "docs" / "media"
IMG.mkdir(parents=True, exist_ok=True); MED.mkdir(parents=True, exist_ok=True)
LOGO = Image.open(PROJ / "assets" / "icons" / "logo.png").convert("RGBA")
FONT_B = "C:/Windows/Fonts/seguisb.ttf"; FONT_BB = "C:/Windows/Fonts/segoeuib.ttf"; FONT_R = "C:/Windows/Fonts/segoeui.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def load(name):
    return Image.open(SH / name).convert("RGBA")


def gradient(w, h, c1=(17, 24, 39), c2=(49, 46, 129), c3=(14, 116, 144)):
    """Çapraz üç renkli gradyan + yumuşak ışık lekeleri."""
    base = Image.new("RGB", (w, h))
    px = base.load()
    for y in range(h):
        for x in range(0, w):
            t = (x / w * 0.6 + y / h * 0.4)
            if t < 0.5:
                k = t / 0.5; a, b = c1, c2
            else:
                k = (t - 0.5) / 0.5; a, b = c2, c3
            px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(glow)
    d.ellipse((int(w * .62), int(-h * .25), int(w * 1.15), int(h * .55)), fill=(236, 72, 153, 70))
    d.ellipse((int(-w * .2), int(h * .55), int(w * .35), int(h * 1.3)), fill=(34, 197, 94, 55))
    glow = glow.filter(ImageFilter.GaussianBlur(min(w, h) // 6))
    out = base.convert("RGBA"); out.alpha_composite(glow)
    return out


_grad_cache = {}


def bg(w, h):
    if (w, h) not in _grad_cache:
        # Hızlı: küçük üret, büyüt
        _grad_cache[(w, h)] = gradient(w // 4, h // 4).resize((w, h), Image.BICUBIC)
    return _grad_cache[(w, h)].copy()


def rounded(im, r=14):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.size[0] - 1, im.size[1] - 1), r, fill=255)
    out = im.copy(); a = out.getchannel("A"); out.putalpha(Image.composite(a, mask, mask))
    return out


def shadow_paste(canvas, im, xy, radius=28, offset=(0, 18), alpha=150):
    sh = Image.new("RGBA", (im.size[0] + radius * 4, im.size[1] + radius * 4), (0, 0, 0, 0))
    m = im.getchannel("A").point(lambda v: alpha if v > 0 else 0)
    blk = Image.new("RGBA", im.size, (0, 0, 0, 255)); blk.putalpha(m)
    sh.paste(blk, (radius * 2, radius * 2), blk)
    sh = sh.filter(ImageFilter.GaussianBlur(radius))
    canvas.alpha_composite(sh, (int(xy[0] - radius * 2 + offset[0]), int(xy[1] - radius * 2 + offset[1])))
    canvas.alpha_composite(im, (int(xy[0]), int(xy[1])))


def fit(im, maxw, maxh):
    k = min(maxw / im.size[0], maxh / im.size[1])
    return im.resize((max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k))), Image.LANCZOS)


def framed(name_or_im, w, h, pad=56, r=14):
    im = load(name_or_im) if isinstance(name_or_im, str) else name_or_im
    im = rounded(fit(im, w - pad * 2, h - pad * 2), r)
    c = bg(w, h)
    shadow_paste(c, im, ((w - im.size[0]) // 2, (h - im.size[1]) // 2 - 6))
    return c


def save_png(im, name):
    im.convert("RGB").save(IMG / name, optimize=True); print("img", name)


# ------------------------------------------------------------------ README görselleri
save_png(framed("main_dark.png", 1600, 1040, pad=70), "hero.png")
save_png(framed("main_light.png", 1400, 920), "light-theme.png")
save_png(framed("list_dark.png", 1400, 920), "list-view.png")
save_png(framed("settings_appearance.png", 1400, 1000), "settings-appearance.png")
save_png(framed("preview_dark.png", 1200, 880), "preview.png")
save_png(framed("reminder_popup.png", 1000, 420, pad=40, r=18), "reminder-popup.png")

# Hızlı yapıştır: iki popup yan yana
pk, cy = rounded(load("picker_2.png"), 14), rounded(load("cycle_2.png"), 14)
W2, H2 = 1400, 640
c = bg(W2, H2)
shadow_paste(c, cy, (W2 // 2 - cy.size[0] - 30, (H2 - cy.size[1]) // 2))
shadow_paste(c, pk, (W2 // 2 + 30, (H2 - pk.size[1]) // 2))
save_png(c, "quick-paste.png")

# Bölümler kolajı 2x2
secs = ["sec_notes.png", "sec_reminders.png", "sec_snippets.png", "sec_todos.png"]
cw, ch = 760, 512
c = bg(cw * 2 + 120, ch * 2 + 120)
for i, s in enumerate(secs):
    im = rounded(fit(load(s), cw, ch), 12)
    shadow_paste(c, im, (40 + (i % 2) * (cw + 40), 40 + (i // 2) * (ch + 40)), radius=18, offset=(0, 10), alpha=120)
save_png(c, "sections.png")

# Tema ızgarası 3x3
themes = ["default", "dark", "graphite", "light", "purple", "cyberpunk", "sunset", "matrix", "midnight",
          "forest", "glacier", "rose"]
themes = [t for t in themes if (SH / "themes" / f"{t}.png").exists() or t == "dark"]
tw, thh = 520, 350; cols = 4; rows = math.ceil(len(themes) / cols)
c = bg(cols * (tw + 30) + 50, rows * (thh + 30) + 50)
for i, t in enumerate(themes):
    src = load("main_dark.png") if t == "dark" else load(f"themes/{t}.png")
    im = rounded(fit(src, tw, thh), 10)
    shadow_paste(c, im, (40 + (i % cols) * (tw + 30), 40 + (i // cols) * (thh + 30)), radius=12, offset=(0, 8), alpha=110)
save_png(c, "themes.png")

# ------------------------------------------------------------------ Video
VW, VH, FPS = 1280, 720, 30
frames_dir = None
BG = bg(VW, VH)
F_CAP = font(FONT_BB, 40); F_SUB = font(FONT_R, 22); F_TITLE = font(FONT_BB, 76); F_TAG = font(FONT_R, 28)


def ease(t):
    t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)


def ease_out(t):
    t = max(0.0, min(1.0, t)); return 1 - (1 - t) ** 3


def text_layer(txt, fnt, alpha=255, color=(255, 255, 255)):
    l, t, r, b = fnt.getbbox(txt)
    im = Image.new("RGBA", (r - l + 4, b - t + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((2 - l, 2 - t), txt, font=fnt, fill=color + (int(alpha),))
    return im


def caption(canvas, title, sub, a):
    if a <= 0:
        return
    tl = text_layer(title, F_CAP, 255 * a)
    canvas.alpha_composite(tl, ((VW - tl.size[0]) // 2, int(30 + (1 - a) * 10)))
    if sub:
        sl = text_layer(sub, F_SUB, 220 * a, (226, 232, 240))
        canvas.alpha_composite(sl, ((VW - sl.size[0]) // 2, int(84 + (1 - a) * 10)))


STAGE = (VW - 120, VH - 170)   # pencere alanı
_prep = {}


def stage_img(name):
    if name not in _prep:
        im = load(name)
        _prep[name] = rounded(fit(im, *STAGE), 12)
    return _prep[name]


def place(canvas, im, a=1.0, dy=0.0, scale=1.0, y0=140):
    if a <= 0:
        return
    if scale != 1.0:
        im = im.resize((int(im.size[0] * scale), int(im.size[1] * scale)), Image.BILINEAR)
    if a < 1:
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    x = (VW - im.size[0]) // 2
    y = y0 + (STAGE[1] - im.size[1]) // 2 + int(dy)
    sh_a = int(130 * a)
    shadow_paste(canvas, im, (x, y), radius=22, offset=(0, 14), alpha=sh_a)


scenes = []  # (süre_sn, çizim_fonksiyonu(canvas, t_sn))


def scene(dur):
    def deco(fn):
        scenes.append((dur, fn)); return fn
    return deco


@scene(3.2)
def intro(c, t):
    a = ease(t / 0.9)
    s = 0.7 + 0.3 * ease_out(t / 1.0)
    lg = LOGO.resize((int(190 * s), int(190 * s)), Image.LANCZOS)
    if a < 1:
        lg.putalpha(lg.getchannel("A").point(lambda v: int(v * a)))
    c.alpha_composite(lg, ((VW - lg.size[0]) // 2, 150 + (190 - lg.size[1]) // 2))
    ta = ease((t - 0.5) / 0.8)
    tl = text_layer("TaxClip", F_TITLE, 255 * ta)
    c.alpha_composite(tl, ((VW - tl.size[0]) // 2, int(370 + (1 - ta) * 16)))
    ga = ease((t - 1.0) / 0.8)
    gl = text_layer("A modern clipboard manager for Windows", F_TAG, 230 * ga, (226, 232, 240))
    c.alpha_composite(gl, ((VW - gl.size[0]) // 2, int(470 + (1 - ga) * 12)))
    out = 1 - ease((t - 2.8) / 0.4)
    if out < 1:
        ov = BG.copy(); ov.putalpha(int(255 * (1 - out))); c.alpha_composite(ov)


@scene(3.4)
def hero(c, t):
    a = ease(t / 0.6)
    caption(c, "Every copy, saved and searchable", "Text, images, files, code, links and colors in one place", a)
    place(c, stage_img("main_dark.png"), a, dy=(1 - ease_out(t / 0.9)) * 60)


def crossfade_seq(names, each, fade, cap, sub):
    total = each * len(names)

    def fn(c, t):
        caption(c, cap, sub, ease(t / 0.5) * (1 - ease((t - total + 0.4) / 0.4)))
        i = min(int(t // each), len(names) - 1)
        lt = t - i * each
        place(c, stage_img(names[i]), 1.0)
        if lt > each - fade and i + 1 < len(names):
            place(c, stage_img(names[i + 1]), ease((lt - (each - fade)) / fade))
    scenes.append((total, fn))


crossfade_seq(["sec_notes.png", "sec_reminders.png", "sec_snippets.png", "sec_todos.png", "list_dark.png"], 1.7, 0.35,
              "More than a clipboard", "Notes, reminders, code snippets, to-do lists and drawings")


def popup_seq(prefix, n, step, cap, sub, hold=0.8):
    total = step * n + hold

    def fn(c, t):
        a = ease(t / 0.4) * (1 - ease((t - total + 0.35) / 0.35))
        caption(c, cap, sub, a)
        dim = stage_img("main_dark.png").copy()
        dim.putalpha(dim.getchannel("A").point(lambda v: int(v * 0.45)))
        place(c, dim, 1.0)
        i = min(int(t // step), n - 1)
        im = load(f"{prefix}_{i}.png")
        im = rounded(fit(im, 620, 470), 14)
        s = 0.92 + 0.08 * ease_out(t / 0.35)
        im2 = im.resize((int(im.size[0] * s), int(im.size[1] * s)), Image.BILINEAR)
        shadow_paste(c, im2, ((VW - im2.size[0]) // 2, 150 + (STAGE[1] - im2.size[1]) // 2), radius=26, offset=(0, 16), alpha=170)
    scenes.append((total, fn))


popup_seq("picker", 6, 0.5, "Quick paste picker", "Alt+Shift+V opens your recent copies next to the cursor")
popup_seq("cycle", 5, 0.55, "Cycle through history", "Hold Ctrl+Alt and tap V to step back — release to paste")

theme_seq = ["main_dark.png", "themes/graphite.png", "themes/purple.png", "themes/cyberpunk.png", "themes/sunset.png",
             "themes/matrix.png", "themes/midnight.png", "themes/forest.png", "themes/light.png", "themes/mint.png", "themes/rose.png"]
crossfade_seq(theme_seq, 0.75, 0.3, "21 themes and any font", "Dark, light and colorful — switch instantly")


@scene(3.0)
def reminder(c, t):
    caption(c, "Reminders that find you", "Pick where they appear and how they animate", ease(t / 0.5) * (1 - ease((t - 2.6) / 0.4)))
    dim = stage_img("sec_reminders.png").copy()
    dim.putalpha(dim.getchannel("A").point(lambda v: int(v * 0.5)))
    place(c, dim, 1.0)
    rp = fit(load("reminder_popup.png"), 760, 300)
    k = ease_out((t - 0.4) / 0.7)
    if k > 0:
        im = rp.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * k)))
        x = (VW - rp.size[0]) // 2; y = 140 + (STAGE[1] - rp.size[1]) // 2 + int((1 - k) * 120)
        shadow_paste(c, im, (x, y), radius=24, offset=(0, 14), alpha=int(160 * k))


@scene(2.8)
def settings(c, t):
    caption(c, "Make it yours", "Hotkeys, privacy, encryption, sync and more", ease(t / 0.5) * (1 - ease((t - 2.4) / 0.4)))
    place(c, stage_img("settings_appearance.png"), ease(t / 0.5), dy=(1 - ease_out(t / 0.8)) * 40)


@scene(3.6)
def outro(c, t):
    a = ease(t / 0.8)
    lg = LOGO.resize((150, 150), Image.LANCZOS)
    lg.putalpha(lg.getchannel("A").point(lambda v: int(v * a)))
    c.alpha_composite(lg, ((VW - 150) // 2, 170))
    tl = text_layer("TaxClip", F_TITLE, 255 * a)
    c.alpha_composite(tl, ((VW - tl.size[0]) // 2, 345))
    ua = ease((t - 0.6) / 0.8)
    ul = text_layer("github.com/Taxperia/TaxClip", F_TAG, 235 * ua, (191, 219, 254))
    c.alpha_composite(ul, ((VW - ul.size[0]) // 2, 445))
    da = ease((t - 1.0) / 0.8)
    dl = text_layer("Free download for Windows 10 / 11", F_SUB, 210 * da, (226, 232, 240))
    c.alpha_composite(dl, ((VW - dl.size[0]) // 2, 497))


def render(path_mp4, path_gif):
    ff = "ffmpeg"
    cmd = [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(path_mp4)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = 0
    for dur, fn in scenes:
        nfr = int(round(dur * FPS))
        for k in range(nfr):
            c = BG.copy(); fn(c, k / FPS); p.stdin.write(c.convert("RGB").tobytes()); total += 1
    p.stdin.close(); p.wait()
    print("video frames", total, "sec", total / FPS, "rc", p.returncode)
    # README için GIF (GitHub satır içinde oynatır)
    pal = MED / "_pal.png"
    vf = "fps=12,scale=880:-1:flags=lanczos"
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(path_mp4), "-vf", vf + ",palettegen=max_colors=160:stats_mode=diff", str(pal)], check=True)
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(path_mp4), "-i", str(pal), "-lavfi",
                    vf + " [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", str(path_gif)], check=True)
    pal.unlink()
    # Kapak karesi (video bağlantısı için)
    subprocess.run([ff, "-y", "-loglevel", "error", "-ss", "4.6", "-i", str(path_mp4), "-frames:v", "1", str(IMG / "video-poster.png")], check=True)


render(MED / "taxclip-demo.mp4", IMG / "demo.gif")
for f in sorted(list(IMG.iterdir()) + list(MED.iterdir())):
    print(f"{f.name}: {f.stat().st_size / 1e6:.2f} MB")
