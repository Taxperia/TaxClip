"""Ek temalar ("Daha fazla tema") ve tema kartı önizleme renkleri.

Ek temalar ayrı .qss dosyası gerektirmez: Koyu (theme_dark.qss) veya Açık
(theme_light.qss) şablonunun renkleri tanıma göre değiştirilerek üretilir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from PySide6.QtGui import QColor

from .utils import resource_path


@dataclass(frozen=True)
class ThemePreset:
    key: str
    name: str
    dark: bool
    bg: str          # ana pencere zemini
    menu: str        # menü / kart yüzeyi
    input: str       # giriş kutuları
    hover: str       # üzerine gelme
    border: str      # kenarlıklar
    text: str
    muted: str
    accent: str
    accent_text: str
    accent_hover: str = ""
    accent_pressed: str = ""


def _shade(hex_color: str, factor: float) -> str:
    c = QColor(hex_color)
    return (c.darker(int(100 / factor)) if factor < 1 else c.lighter(int(100 * factor))).name()


EXTRA_THEMES: list[ThemePreset] = [
    # ---- koyu
    ThemePreset("midnight", "Gece Mavisi", True, "#0f1420", "#151b29", "#1a2130", "#222a3b", "#283246",
                "#e3e8f2", "#8a94a8", "#5b8cff", "#ffffff"),
    ThemePreset("forest", "Orman", True, "#0e1512", "#131c17", "#18231d", "#1f2c25", "#26362d",
                "#e2ede6", "#8aa196", "#34c77b", "#06130c"),
    ThemePreset("espresso", "Kahve", True, "#16120f", "#1d1814", "#231d18", "#2b241e", "#362d25",
                "#efe6dd", "#a8998a", "#d29a5c", "#1a1208"),
    ThemePreset("wine", "Bordo", True, "#170d11", "#1e1217", "#25161c", "#2e1c24", "#3a232d",
                "#f2e4ea", "#b0909d", "#e0537a", "#ffffff"),
    ThemePreset("lavender", "Lavanta Gecesi", True, "#13111c", "#1a1726", "#201c2f", "#282338", "#322c46",
                "#ebe6f7", "#a29bb8", "#a78bfa", "#140f24"),
    ThemePreset("amber", "Kehribar", True, "#141210", "#1b1915", "#211e19", "#29251f", "#343028",
                "#f1ece2", "#a69f90", "#f5b53d", "#1a1406"),
    ThemePreset("glacier", "Buzul", True, "#0c1517", "#111c1f", "#152226", "#1b2b30", "#22363c",
                "#e0eff2", "#87a5ab", "#2dd4bf", "#04201c"),
    ThemePreset("coral", "Mercan", True, "#161112", "#1d1718", "#241c1d", "#2d2324", "#392c2e",
                "#f3e7e7", "#ab9596", "#ff7a6b", "#1f0b08"),
    ThemePreset("olive", "Zeytin", True, "#12140e", "#181b13", "#1e2218", "#252a1e", "#2f3526",
                "#e9ecdf", "#9ba08a", "#a3c95b", "#121807"),
    # ---- açık
    ThemePreset("sand", "Kum", False, "#faf7f2", "#ffffff", "#ffffff", "#f6ece1", "#e8e1d6",
                "#2b2620", "#8c8274", "#c2793a", "#ffffff", "#a9652d", "#8a5124"),
    ThemePreset("mint", "Nane", False, "#f4faf7", "#ffffff", "#ffffff", "#e3f5ec", "#d9ebe2",
                "#10241b", "#6b8a7c", "#16a36b", "#ffffff", "#12875a", "#0e6a47"),
    ThemePreset("rose", "Gül Kurusu", False, "#fbf6f7", "#ffffff", "#ffffff", "#fbe9ee", "#efdfe3",
                "#2a1a1f", "#957a82", "#d0567a", "#ffffff", "#b64566", "#963652"),
]

EXTRA_BY_KEY = {t.key: t for t in EXTRA_THEMES}


def is_extra(key: str) -> bool:
    return key in EXTRA_BY_KEY


# ---------------------------------------------------------------------------
# QSS üretimi
# ---------------------------------------------------------------------------
_ACCENT_BLOCK = re.compile(r'QPushButton\[class~="accent"\][^{]*\{[^}]*\}', re.S)


def _sub_hex(text: str, mapping: dict) -> str:
    mapping = {k.lower(): v for k, v in mapping.items()}
    return re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: mapping.get(m.group(0).lower(), m.group(0)), text)


def _rgb_tuple(hex_color: str) -> str:
    c = QColor(hex_color)
    return f"{c.red()}, {c.green()}, {c.blue()}"


def qss_for(key: str) -> str:
    t = EXTRA_BY_KEY[key]
    acc_h = t.accent_hover or _shade(t.accent, 0.88)
    acc_p = t.accent_pressed or _shade(t.accent, 0.76)
    if t.dark:
        tpl = resource_path("styles/theme_dark.qss").read_text("utf-8")
        # Önce vurgu butonu blokları (şablonda beyaz vurgu)
        tpl = _ACCENT_BLOCK.sub(
            lambda m: _sub_hex(m.group(0), {"#fafafa": t.accent, "#e5e5e5": acc_h,
                                            "#d4d4d8": acc_p, "#0a0a0a": t.accent_text}),
            tpl,
        )
        out = _sub_hex(tpl, {
            "#0a0a0a": t.bg, "#151515": t.menu, "#1a1a1a": t.input, "#1f1f1f": t.hover,
            "#252525": t.hover, "#2a2a2a": t.border, "#353535": t.border, "#404040": _shade(t.border, 1.25),
            "#e8e8e8": t.text, "#e5e5e5": t.text, "#f5f5f5": t.text, "#ffffff": t.text,
            "#fafafa": t.accent, "#888888": t.muted, "#d4d4d8": acc_p,
        })
    else:
        tpl = resource_path("styles/theme_light.qss").read_text("utf-8")
        out = _sub_hex(tpl, {
            "#f8fafc": t.bg, "#f1f5f9": t.hover, "#ffffff": t.menu, "#e2e8f0": t.border,
            "#cbd5e1": _shade(t.border, 0.9), "#94a3b8": t.muted, "#475569": t.muted, "#334155": t.text,
            "#0f172a": t.text, "#2563eb": t.accent, "#1d4ed8": acc_h, "#1e3a8a": acc_p,
            "#eaf1ff": t.hover, "#93c5fd": _shade(t.accent, 1.35),
        })
        out = out.replace("37, 99, 235", _rgb_tuple(t.accent))
    return f"/* Ek tema: {t.name} (otomatik üretildi) */\n{out}"


def settings_palette_for(key: str, base: dict) -> dict:
    """Ayarlar penceresi paleti (koyu/açık temel paletin üzerine)."""
    t = EXTRA_BY_KEY[key]
    p = dict(base)
    acc = QColor(t.accent)
    p.update({
        "bg": t.bg, "border": t.border, "text": t.text, "strong": t.text,
        "muted": t.muted, "subtle": t.muted, "divider": t.border,
        "control_bg": t.input, "control_text": t.text, "control_border": t.border,
        "focus": t.accent, "hover_bg": t.hover, "hover_border": _shade(t.border, 1.3 if t.dark else 0.85),
        "nav_active": t.text, "accent": t.accent, "accent_text": t.accent_text,
        "accent_hover": t.accent_hover or _shade(t.accent, 0.88),
        "accent_pressed": t.accent_pressed or _shade(t.accent, 0.76),
        "scrollbar": t.border, "toggle_on": t.accent if acc.lightness() < 200 else "#3B82F6",
        "toggle_off": _shade(t.border, 1.2 if t.dark else 0.9),
    })
    return p


# ---------------------------------------------------------------------------
# Kart önizlemesi için renkler
# ---------------------------------------------------------------------------
def swatch_colors(key: str) -> dict:
    """{bg, side, card, fg, accent}: tema kartındaki küçük önizleme için."""
    if is_extra(key):
        t = EXTRA_BY_KEY[key]
        side = _shade(t.bg, 1.25) if t.dark else _shade(t.bg, 0.96)
        return {"bg": t.bg, "side": side, "card": t.menu if t.dark else t.hover,
                "fg": t.text, "accent": t.accent}
    try:
        from .theme_manager import THEME_FILES
        from .ui.quick_paste_popup import _parse_color, _qss_rules

        qss = resource_path(THEME_FILES.get(key, THEME_FILES["default"])).read_text("utf-8")
        bg = None
        for sel in ("#HistoryWindow", "QDialog", "QWidget"):
            r = _qss_rules(qss, sel)
            v = r.get("background") or r.get("background-color")
            if v and "transparent" not in v:
                bg = _parse_color(v)
                break
        menu = _qss_rules(qss, "QMenu")
        card = _parse_color(menu.get("background") or menu.get("background-color")) or bg
        fg = _parse_color(menu.get("color")) or _parse_color(_qss_rules(qss, "QLineEdit").get("color"))
        acc_rule = _qss_rules(qss, 'QPushButton[class~="accent"]')
        accent = (_parse_color(acc_rule.get("background") or acc_rule.get("background-color"))
                  or _parse_color(_qss_rules(qss, "QLineEdit:focus").get("border")))
        bg = bg or QColor("#0f172a")
        bg.setAlpha(255)
        card = QColor(card or bg)
        card.setAlpha(255)
        if abs(card.lightness() - bg.lightness()) < 6:
            card = bg.lighter(135) if bg.lightness() < 128 else bg.darker(106)
        side = bg.lighter(125) if bg.lightness() < 128 else bg.darker(104)
        return {"bg": bg.name(), "side": side.name(), "card": card.name(),
                "fg": (fg or QColor("#e5e5e5")).name(), "accent": (accent or QColor("#3b82f6")).name()}
    except Exception:
        return {"bg": "#0f172a", "side": "#1e293b", "card": "#111827", "fg": "#e5e5e5", "accent": "#3b82f6"}
