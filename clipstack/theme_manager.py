from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import QObject, QEvent
from PySide6.QtWidgets import QApplication, QToolTip, QWidget
from PySide6.QtGui import QPalette, QColor, QFont
from .utils import resource_path


_TOOLTIP_STYLE_MARKER_BEGIN = "/*__taxclip_tooltip_theme_begin__*/"
_TOOLTIP_STYLE_MARKER_END = "/*__taxclip_tooltip_theme_end__*/"
_BUTTON_FOCUS_QSS = """
QPushButton:focus, QToolButton:focus {
    outline: none;
}
"""


class _TooltipStyleEnforcer(QObject):
    """Kendi stylesheet'i olan widget'larda araç ipucunun siyah çıkmasını önler.

    "background: transparent" gibi seçicisiz kurallar ipucu etiketine de
    uygulanıp onu siyah yapıyordu. Eskiden her tema değişiminde TÜM widget'lar
    yeniden stillendiriliyor ve uygulamadaki her olay (Polish/Show/...) burada
    işleniyordu; bu, tema değişiminde ~0,3 sn ve sürekli ek yük demekti.
    Artık yalnızca bir ipucu gösterilmek üzereyken (QEvent.ToolTip) o widget ve
    üst widget'ları güncellenir.
    """

    _TOOLTIP_EVENT = QEvent.Type.ToolTip

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tooltip_qss = ""

    def set_tooltip_qss(self, tooltip_qss: str):
        self._tooltip_qss = tooltip_qss.strip()

    def eventFilter(self, obj, event):  # pragma: no cover - Qt callback
        if event.type() != self._TOOLTIP_EVENT or not self._tooltip_qss:
            return False
        node = obj if isinstance(obj, QWidget) else None
        while node is not None:
            self._apply(node)
            node = node.parentWidget()
        return False

    def _strip_tooltip_block(self, stylesheet: str) -> str:
        style = stylesheet or ""
        start = style.find(_TOOLTIP_STYLE_MARKER_BEGIN)
        end = style.find(_TOOLTIP_STYLE_MARKER_END)
        if start == -1 or end == -1 or end < start:
            return style
        end += len(_TOOLTIP_STYLE_MARKER_END)
        combined = (style[:start] + style[end:]).strip()
        return combined

    def _apply(self, widget: QWidget):
        if widget is None:
            return

        current = widget.styleSheet() or ""
        cleaned = self._strip_tooltip_block(current).strip()
        if not cleaned:
            return

        tooltip_block = (
            f"\n{_TOOLTIP_STYLE_MARKER_BEGIN}\n"
            f"{self._tooltip_qss}\n"
            f"{_TOOLTIP_STYLE_MARKER_END}\n"
        )
        expected = f"{cleaned}\n{tooltip_block}".strip()
        if current.strip() == expected:
            return
        widget.setStyleSheet(expected)


THEME_FILES = {
    "default": "styles/theme_default.qss",
    "dark": "styles/theme_dark.qss",
    "graphite": "styles/theme_graphite.qss",
    "black": "styles/theme_black.qss",
    "light": "styles/theme_light.qss",
    "purple": "styles/theme_purple.qss",
    "cyberpunk": "styles/theme_cyberpunk.qss",
    "sunset": "styles/theme_sunset.qss",
    "matrix": "styles/theme_matrix.qss",
}


def normalize_theme_key(theme_key) -> str:
    """Kaldırılmış (ocean, retro) veya bilinmeyen temaları varsayılana çevir."""
    key = str(theme_key or "default")
    if key in THEME_FILES:
        return key
    try:
        from .theme_presets import is_extra

        if is_extra(key):
            return key
    except Exception:
        pass
    return "default"


class ThemeManager:
    def __init__(self):
        self.current = "default"
        self.font_family = ""  # Kullanıcının seçtiği yazı tipi ("" = sistem varsayılanı)
        self._default_font = None
        self.current_qss = ""  # Aktif temanın ham QSS'i (popup'lar renkleri buradan okur)
        self.icon_color = "#e2e8f0"  # Tek renkli arayüz ikonlarının rengi (utils.svg_icon)
        self._applied_key: str | None = None
        self._listeners: list = []
        self._tooltip_enforcer: _TooltipStyleEnforcer | None = None

    @staticmethod
    def _icon_color_for(qss: str) -> str:
        """Pencere zemini açıksa koyu, koyuysa açık ikon rengi."""
        import re

        text = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
        bg = None
        for selector in (r"#HistoryWindow", r"QMenu"):
            m = re.search(selector + r"\s*\{[^}]*?background(?:-color)?\s*:\s*(#[0-9a-fA-F]{3,8})", text)
            if m:
                bg = QColor(m.group(1))
                break
        if bg is None or not bg.isValid():
            return "#e2e8f0"
        return "#334155" if bg.lightness() > 150 else "#e2e8f0"

    def apply(self, theme_key: str, force: bool = False, font_family: str | None = None):
        theme_key = normalize_theme_key(theme_key)
        if font_family is not None:
            self.font_family = str(font_family or "").strip()
        app = QApplication.instance()
        if not app:
            self.current = theme_key
            return
        # Aynı tema/yazı tipi zaten uygulanmışsa tekrar uygulama: app.setStyleSheet
        # tüm widget'ları yeniden stillendirir ve kaydederken iki kez çalışıyordu.
        if not force and self._applied_key == (theme_key, self.font_family) and self.current_qss:
            return
        self.current = theme_key

        from PySide6.QtCore import Qt

        app.setOverrideCursor(Qt.WaitCursor)
        try:
            self._apply_now(theme_key, app)
        finally:
            app.restoreOverrideCursor()
        self._notify()

    def add_listener(self, callback) -> None:
        """Tema (stil + palet) tamamen uygulandıktan sonra çağrılacak fonksiyon."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback) -> None:
        try:
            self._listeners.remove(callback)
        except ValueError:
            pass

    def _notify(self) -> None:
        for callback in list(self._listeners):
            try:
                callback()
            except RuntimeError:
                # Silinmiş Qt nesnesine bağlı dinleyici
                self.remove_listener(callback)
            except Exception:
                pass

    # ---- yazı tipi -------------------------------------------------------
    def _apply_font(self, app: QApplication) -> None:
        """Uygulama fontunu da ayarla (QSS dışında kendi çizilen metinler için)."""
        if self._default_font is None:
            self._default_font = QFont(app.font())
        font = QFont(self._default_font)
        if self.font_family:
            font.setFamily(self.font_family)
        app.setFont(font)

    def _font_qss(self) -> str:
        """Seçilen yazı tipini tüm arayüze uygula (tema kurallarından sonra gelir)."""
        if not self.font_family:
            return ""
        family = self.font_family.replace('"', "").replace("\\", "")
        return f'\n/* kullanıcı yazı tipi */\nQWidget {{ font-family: "{family}"; }}\n'

    def _apply_now(self, theme_key: str, app: QApplication):
        if self._tooltip_enforcer is None:
            self._tooltip_enforcer = _TooltipStyleEnforcer(app)
            app.installEventFilter(self._tooltip_enforcer)

        self._apply_font(app)
        qss_file = THEME_FILES.get(theme_key, THEME_FILES["default"])
        try:
            from .theme_presets import is_extra, qss_for

            if is_extra(theme_key):
                qss = qss_for(theme_key)  # ek tema: şablondan üretilir
            else:
                qss = resource_path(qss_file).read_text("utf-8")
            try:
                shared = resource_path("styles/widgets/sidebar.qss").read_text("utf-8")
                qss = f"{qss.rstrip()}\n\n{shared}\n"
            except Exception:
                pass
            self.current_qss = qss
            self.icon_color = self._icon_color_for(qss)
            tooltip_qss = self._build_tooltip_qss(theme_key)
            try:
                from .utils import spin_arrow_qss, combo_arrow_qss

                spin_qss = spin_arrow_qss(self.icon_color) + combo_arrow_qss(self.icon_color)
            except Exception:
                spin_qss = ""
            app.setStyleSheet(
                f"{qss.rstrip()}\n\n{_BUTTON_FOCUS_QSS}\n{tooltip_qss}\n{spin_qss}\n{self._font_qss()}"
            )
            self._tooltip_enforcer.set_tooltip_qss(tooltip_qss)
            self._apply_tooltip_palette(theme_key, app)
            self._applied_key = (theme_key, self.font_family)
        except Exception:
            pass
        try:
            from .utils import refresh_themed_icons

            refresh_themed_icons()
        except Exception:
            pass
        # Palette minimal tweak
        pal = app.palette()
        if theme_key == "light":
            pal.setColor(QPalette.Window, QColor("#f4f7fb"))
            pal.setColor(QPalette.Base, QColor("#ffffff"))
            pal.setColor(QPalette.Text, QColor("#111111"))
            pal.setColor(QPalette.WindowText, QColor("#111111"))
        elif theme_key == "black":
            pal.setColor(QPalette.Window, QColor("#050505"))
            pal.setColor(QPalette.Base, QColor("#0a0a0a"))
            pal.setColor(QPalette.Text, QColor("#e5e5e5"))
            pal.setColor(QPalette.WindowText, QColor("#e5e5e5"))
        elif self._extra(theme_key) is not None:
            t = self._extra(theme_key)
            pal.setColor(QPalette.Window, QColor(t.bg))
            pal.setColor(QPalette.Base, QColor(t.input))
            pal.setColor(QPalette.Text, QColor(t.text))
            pal.setColor(QPalette.WindowText, QColor(t.text))
        elif theme_key == "graphite":
            pal.setColor(QPalette.Window, QColor("#151515"))
            pal.setColor(QPalette.Base, QColor("#202020"))
            pal.setColor(QPalette.Text, QColor("#e8e8e8"))
            pal.setColor(QPalette.WindowText, QColor("#e8e8e8"))
        elif theme_key == "matrix":
            pal.setColor(QPalette.Window, QColor("#0d0d0d"))
            pal.setColor(QPalette.Base, QColor("#001a00"))
            pal.setColor(QPalette.Text, QColor("#00ff41"))
            pal.setColor(QPalette.WindowText, QColor("#00ff41"))
        elif theme_key == "cyberpunk":
            pal.setColor(QPalette.Window, QColor("#0d0221"))
            pal.setColor(QPalette.Base, QColor("#1a0933"))
            pal.setColor(QPalette.Text, QColor("#f0e7ff"))
            pal.setColor(QPalette.WindowText, QColor("#f0e7ff"))
        elif theme_key == "sunset":
            pal.setColor(QPalette.Window, QColor("#1a0a2e"))
            pal.setColor(QPalette.Base, QColor("#1a0a2e"))
            pal.setColor(QPalette.Text, QColor("#ffe5ec"))
            pal.setColor(QPalette.WindowText, QColor("#ffe5ec"))
        else:
            pal.setColor(QPalette.Window, QColor("#0f172a"))
            pal.setColor(QPalette.Base, QColor("#0f172a"))
            pal.setColor(QPalette.Text, QColor("#e2e8f0"))
            pal.setColor(QPalette.WindowText, QColor("#e2e8f0"))
        app.setPalette(pal)

    @staticmethod
    def _extra(theme_key: str):
        try:
            from .theme_presets import EXTRA_BY_KEY

            return EXTRA_BY_KEY.get(theme_key)
        except Exception:
            return None

    def _tooltip_colors(self, theme_key: str) -> dict:
        extra = self._extra(theme_key)
        if extra is not None:
            return {"bg": extra.menu, "fg": extra.text, "border": extra.border}
        return {
            "default": {"bg": "#0f172a", "fg": "#e6edf3", "border": "#1f2937"},
            "dark": {"bg": "#2a2a2a", "fg": "#ffffff", "border": "#404040"},
            "graphite": {"bg": "#2b2b2b", "fg": "#ffffff", "border": "#4a4a4a"},
            "black": {"bg": "#1c1c1c", "fg": "#fafafa", "border": "#3f3f3f"},
            "light": {"bg": "#ffffff", "fg": "#333333", "border": "#cccccc"},
            "purple": {"bg": "#2d1b69", "fg": "#f5efff", "border": "#8b5cf6"},
            "cyberpunk": {"bg": "#12031f", "fg": "#f8f5ff", "border": "#00f6ff"},
            "sunset": {"bg": "#2d1028", "fg": "#fff1f2", "border": "#ff8a5b"},
            "matrix": {"bg": "#001a00", "fg": "#00ff41", "border": "#00c853"},
        }.get(theme_key, {"bg": "#0f172a", "fg": "#e6edf3", "border": "#1f2937"})

    def _build_tooltip_qss(self, theme_key: str) -> str:
        colors = self._tooltip_colors(theme_key)
        radius = "6px"
        padding = "6px 10px"
        return (
            "QToolTip {\n"
            f"    background: {colors['bg']};\n"
            f"    color: {colors['fg']};\n"
            f"    border: 1px solid {colors['border']};\n"
            f"    border-radius: {radius};\n"
            f"    padding: {padding};\n"
            "    font-size: 12px;\n"
            "}"
        )

    def _apply_tooltip_palette(self, theme_key: str, app: QApplication):
        colors = self._tooltip_colors(theme_key)
        pal = QToolTip.palette()
        pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(colors["bg"]))
        pal.setColor(QPalette.ColorRole.ToolTipText, QColor(colors["fg"]))
        pal.setColor(QPalette.ColorRole.Base, QColor(colors["bg"]))
        pal.setColor(QPalette.ColorRole.Text, QColor(colors["fg"]))
        pal.setColor(QPalette.ColorRole.Window, QColor(colors["bg"]))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(colors["fg"]))
        pal.setColor(QPalette.ColorRole.Mid, QColor(colors["border"]))
        pal.setColor(QPalette.ColorRole.Dark, QColor(colors["border"]))
        QToolTip.setPalette(pal)

        font = QFont(app.font())
        if font.pointSize() < 10:
            font.setPointSize(10)
        QToolTip.setFont(font)

theme_manager = ThemeManager()
