"""Hızlı yapıştırma: son kopyalanan içerikleri kısayolla seçip yapıştırma.

İki mod vardır:

* **Döngü (cycle)** – Ör. ``Ctrl+Alt+V``. Ctrl+Alt basılı tutulurken her ``V``
  basışı listede bir alttaki öğeye geçer. Ctrl/Alt bırakıldığında seçili öğe
  aktif pencereye yapıştırılır. ``Esc`` iptal eder. Bu modda popup odak almaz,
  bu yüzden yazdığınız uygulama odakta kalır.
* **Seçici (picker)** – Ör. ``Alt+Shift+V``. İmlecin yanında bir açılır menü
  gösterilir; yön tuşları / fare / 1-9 rakamları ile seçilir, Enter ile
  yapıştırılır. Yazarak son içerikler içinde arama yapılabilir.
"""

from __future__ import annotations

import re
import sys
from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QImage, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..storage import ClipItemType
from ..i18n import L

# ---------------------------------------------------------------------------
# Win32 yardımcıları
# ---------------------------------------------------------------------------

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_ESCAPE = 0x1B
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_MASK_KEY = 0xE8  # Atanmamış tuş: Alt bırakılınca menü çubuğunun açılmasını engeller

_IS_WIN = sys.platform.startswith("win")


def _key_down(vk: int) -> bool:
    if not _IS_WIN:
        return False
    try:
        import ctypes

        return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def _send_mask_key() -> None:
    """Alt basılıyken sahte bir tuş gönder.

    RegisterHotKey asıl tuşu (V) yuttuğu için hedef uygulama yalnızca
    "Alt bas - Alt bırak" görür ve menü çubuğunu açar. Arada atanmamış bir tuş
    göndermek bu davranışı engeller (AutoHotkey'deki "menu mask" yöntemi).
    """
    if not _IS_WIN:
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        user32.keybd_event(VK_MASK_KEY, 0, 0, 0)
        user32.keybd_event(VK_MASK_KEY, 0, 0x0002, 0)
    except Exception:
        pass


def get_foreground_window() -> int:
    if not _IS_WIN:
        return 0
    try:
        import ctypes

        return int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def restore_foreground_window(hwnd: int) -> None:
    if not _IS_WIN or not hwnd:
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        if user32.IsWindow(hwnd):
            user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def _force_foreground(widget: QWidget) -> None:
    """Popup'ı öne getir (kısayol sonrası Windows buna izin verir)."""
    widget.raise_()
    widget.activateWindow()
    if not _IS_WIN:
        return
    try:
        import ctypes

        hwnd = int(widget.winId())
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def caret_screen_pos() -> Optional[QPoint]:
    """Aktif penceredeki metin imlecinin ekran konumu (destekleyen uygulamalarda)."""
    if not _IS_WIN:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUITHREADINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("flags", wintypes.DWORD),
                ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND),
                ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND),
                ("hwndCaret", wintypes.HWND),
                ("rcCaret", wintypes.RECT),
            ]

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        tid = user32.GetWindowThreadProcessId(hwnd, None)
        info = GUITHREADINFO()
        info.cbSize = ctypes.sizeof(GUITHREADINFO)
        if not user32.GetGUIThreadInfo(tid, ctypes.byref(info)) or not info.hwndCaret:
            return None
        rc = info.rcCaret
        if rc.right == 0 and rc.bottom == 0 and rc.left == 0 and rc.top == 0:
            return None
        pt = wintypes.POINT(rc.left, rc.bottom)
        if not user32.ClientToScreen(info.hwndCaret, ctypes.byref(pt)):
            return None
        # Win32 fiziksel piksel -> Qt mantıksal piksel
        screen = QGuiApplication.screenAt(QPoint(pt.x, pt.y)) or QGuiApplication.primaryScreen()
        ratio = screen.devicePixelRatio() if screen else 1.0
        return QPoint(int(pt.x / ratio), int(pt.y / ratio))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Öğe sunumu
# ---------------------------------------------------------------------------

_TYPE_META = {
    int(ClipItemType.TEXT): ("T", "Metin"),
    int(ClipItemType.HTML): ("H", "HTML"),
    int(ClipItemType.IMAGE): ("▣", "Görsel"),
    int(ClipItemType.FILE): ("F", "Dosya"),
}


def _row(item: dict, key: str, default=None):
    try:
        value = item[key]
    except Exception:
        return default
    return default if value is None else value


def _plain_preview(item: dict) -> str:
    t = int(_row(item, "item_type", 0))
    if t == int(ClipItemType.HTML):
        try:
            from PySide6.QtGui import QTextDocument

            doc = QTextDocument()
            doc.setHtml(str(_row(item, "html_content", "")))
            text = doc.toPlainText()
        except Exception:
            text = str(_row(item, "text_content", ""))
    elif t == int(ClipItemType.FILE):
        import json
        from pathlib import Path

        raw = _row(item, "text_content", "")
        try:
            paths = json.loads(raw).get("paths", [])
        except Exception:
            paths = [raw] if raw else []
        names = [Path(p).name or str(p) for p in paths]
        text = ", ".join(names[:4]) + (f" (+{len(names) - 4})" if len(names) > 4 else "")
    elif t == int(ClipItemType.IMAGE):
        text = str(_row(item, "ocr_text", "") or "")
    else:
        text = str(_row(item, "text_content", ""))
    return " ".join(text.split())


def item_search_text(item: dict) -> str:
    return _plain_preview(item).lower()


def _relative_time(created_at: str) -> str:
    try:
        dt = datetime.strptime(str(created_at)[:19], "%Y-%m-%d %H:%M:%S")
    except Exception:
        return ""
    secs = int((datetime.now() - dt).total_seconds())
    if secs < 60:
        return L("şimdi")
    if secs < 3600:
        return L('{0} dk').format(secs // 60)
    if secs < 86400:
        return L('{0} sa').format(secs // 3600)
    return f"{secs // 86400} g"


_QSS_THEME_FILES = {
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

# Qt QSS'in tanımadığı, uyarı basan özellikler
_UNSUPPORTED_PROPS = {"box-shadow", "text-shadow", "transition", "transform"}

_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(\s*[\d.\s,%]+\)|\b(?:white|black)\b")
_RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")


def _current_theme_qss() -> tuple[str, str]:
    try:
        from ..theme_manager import theme_manager

        key = theme_manager.current or "default"
        qss = getattr(theme_manager, "current_qss", "") or ""
    except Exception:
        key, qss = "default", ""
    if not qss:
        try:
            from ..utils import resource_path

            qss = resource_path(_QSS_THEME_FILES.get(key, _QSS_THEME_FILES["default"])).read_text("utf-8")
        except Exception:
            qss = ""
    return key, qss


def _qss_rules(qss: str, selector: str) -> dict:
    """Bir seçicinin tüm bildirimleri (sonraki kural öncekini ezer)."""
    text = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    props: dict[str, str] = {}
    for m in _RULE_RE.finditer(text):
        selectors = [x.strip() for x in m.group(1).split(",")]
        if selector not in selectors:
            continue
        for decl in m.group(2).split(";"):
            if ":" not in decl:
                continue
            name, value = decl.split(":", 1)
            name, value = name.strip().lower(), " ".join(value.split())
            if name and value and name not in _UNSUPPORTED_PROPS:
                props[name] = value
    return props


def _decls(props: dict, skip: tuple = ()) -> str:
    return " ".join(f"{k}: {v};" for k, v in props.items() if k not in skip)


def _parse_color(value: Optional[str]) -> Optional[QColor]:
    """'1px solid #abc', 'rgba(1,2,3,0.5)', gradient vb. içindeki ilk rengi çıkar."""
    if not value:
        return None
    m = _COLOR_RE.search(value)
    if not m:
        return None
    token = m.group(0)
    if token.startswith("rgb"):
        nums = [n.strip() for n in token[token.index("(") + 1 : -1].split(",")]
        try:
            r, g, b = (int(float(n)) for n in nums[:3])
            alpha = float(nums[3]) if len(nums) > 3 else 1.0
            return QColor(r, g, b, int(alpha * 255) if alpha <= 1.0 else int(alpha))
        except Exception:
            return None
    col = QColor(token)
    return col if col.isValid() else None


def _rgba(col: QColor, alpha: Optional[float] = None) -> str:
    a = col.alphaF() if alpha is None else alpha
    return f"rgba({col.red()},{col.green()},{col.blue()},{a:.3f})"


def popup_theme() -> dict:
    """Aktif temanın menü / giriş kutusu / vurgu stillerini QSS'ten oku."""
    key, qss = _current_theme_qss()
    menu = _qss_rules(qss, "QMenu")
    item = _qss_rules(qss, "QMenu::item")
    selected = _qss_rules(qss, "QMenu::item:selected")
    edit = _qss_rules(qss, "QLineEdit")
    edit_focus = _qss_rules(qss, "QLineEdit:focus")
    accent_btn = _qss_rules(qss, 'QPushButton[class~="accent"]')

    fg = _parse_color(menu.get("color")) or _parse_color(edit.get("color")) or QColor("#e6edf3")
    bg = _parse_color(menu.get("background") or menu.get("background-color")) or QColor("#0f172a")
    accent = (
        _parse_color(accent_btn.get("background") or accent_btn.get("background-color"))
        or _parse_color(edit_focus.get("border") or edit_focus.get("border-color"))
        or _parse_color(menu.get("border"))
        or QColor("#3b82f6")
    )
    if abs(accent.lightness() - bg.lightness()) < 40:
        alt = _parse_color(edit_focus.get("border"))
        if alt is not None:
            accent = alt

    if "background" not in selected and "background-color" not in selected:
        selected["background"] = _rgba(accent, 0.18)

    # Pencerelerin (modal) zemini: uygulamanın ana pencere rengiyle aynı olsun
    surface = None
    for sel in ("#HistoryWindow", "QDialog", "QWidget"):
        rule = _qss_rules(qss, sel)
        value = rule.get("background") or rule.get("background-color")
        if value and value.strip().lower() not in ("transparent", "none"):
            surface = value
            break
    if not surface:
        surface = menu.get("background") or menu.get("background-color") or bg.name()
    surface_color = _parse_color(surface) or QColor(bg)
    surface_color.setAlpha(255)

    return {
        "key": key,
        "menu": menu,
        "item_radius": item.get("border-radius", "6px"),
        "selected": selected,
        "edit": edit,
        "edit_focus": edit_focus,
        "fg": fg,
        "bg": bg,
        "accent": accent,
        "font_family": item.get("font-family") or edit.get("font-family") or menu.get("font-family") or "",
        "is_light": bg.lightness() > 150,
        "surface": surface,              # QSS değeri (gradient olabilir)
        "surface_color": surface_color,  # düz renk karşılığı
    }


class _ElidedLabel(QLabel):
    """Genişliğe göre metni '…' ile kısaltan etiket (tema fontu ne olursa olsun)."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._full = text
        self.setMinimumWidth(10)
        self.setToolTip(text if len(text) > 40 else "")

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(10, max(hint.height(), self.fontMetrics().height()))

    def paintEvent(self, event):
        from PySide6.QtGui import QPainter

        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.setFont(self.font())
        rect = self.contentsRect()
        text = self.fontMetrics().elidedText(self._full, Qt.ElideRight, rect.width())
        painter.drawText(rect, int(Qt.AlignVCenter | Qt.AlignLeft), text)


class _ItemRow(QWidget):
    """Listedeki tek bir satır: numara rozeti, tür, önizleme, zaman."""

    def __init__(self, number: int, item: dict, masked: bool, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(10)

        badge = QLabel(str(number) if number <= 9 else "·")
        badge.setObjectName("QPBadge")
        badge.setFixedSize(22, 22)
        badge.setAlignment(Qt.AlignCenter)
        lay.addWidget(badge)

        t = int(_row(item, "item_type", 0))
        glyph, type_name = _TYPE_META.get(t, ("?", ""))
        type_name = L(type_name)

        thumb_set = False
        if t == int(ClipItemType.IMAGE) and not masked:
            blob = _row(item, "image_blob")
            if blob:
                img = QImage.fromData(bytes(blob))
                if not img.isNull():
                    thumb = QLabel()
                    thumb.setObjectName("QPThumb")
                    pm = QPixmap.fromImage(img).scaled(
                        QSize(44, 30), Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
                    thumb.setPixmap(pm)
                    thumb.setFixedSize(46, 32)
                    thumb.setAlignment(Qt.AlignCenter)
                    lay.addWidget(thumb)
                    thumb_set = True
        if not thumb_set:
            icon = QLabel(glyph)
            icon.setObjectName("QPType")
            icon.setFixedSize(22, 22)
            icon.setAlignment(Qt.AlignCenter)
            icon.setToolTip(type_name)
            lay.addWidget(icon)

        if masked:
            text = L("•••••••• (hassas içerik)")
        else:
            text = _plain_preview(item)
            if not text and t == int(ClipItemType.IMAGE):
                text = L("Görsel")
        text = text or L("(boş)")
        if len(text) > 160:
            text = text[:157] + "…"
        preview = _ElidedLabel(text)
        preview.setObjectName("QPText")
        lay.addWidget(preview, 1)

        when = QLabel(_relative_time(_row(item, "created_at", "")))
        when.setObjectName("QPTime")
        lay.addWidget(when)


class QuickPastePopup(QWidget):
    """Son kopyalananları gösteren, temaya uyumlu açılır liste."""

    chosen = Signal(object)  # dict
    cancelled = Signal()

    WIDTH = 420

    def __init__(self, parent=None):
        flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
        super().__init__(parent, flags)
        self.setObjectName("QuickPastePopup")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)

        self._mode = "cycle"
        self._all_items: list[dict] = []
        self._shown_items: list[dict] = []
        self._limit = 5
        self._is_masked: Callable[[dict], bool] = lambda _item: False
        self._closing = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)

        self._card = QFrame(self)
        self._card.setObjectName("QPCard")
        outer.addWidget(self._card)
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 110))
        self._card.setGraphicsEffect(shadow)

        lay = QVBoxLayout(self._card)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(6, 2, 6, 0)
        self._title = QLabel(L("Hızlı Yapıştır"))
        self._title.setObjectName("QPTitle")
        header.addWidget(self._title)
        header.addStretch(1)
        self._counter = QLabel("")
        self._counter.setObjectName("QPTime")
        header.addWidget(self._counter)
        lay.addLayout(header)

        self._search = QLineEdit()
        self._search.setObjectName("QPSearch")
        self._search.setPlaceholderText(L("Ara…  (↑ ↓ seç · Enter yapıştır · Esc kapat)"))
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._apply_filter)
        self._search.installEventFilter(self)
        lay.addWidget(self._search)

        self._list = QListWidget()
        self._list.setObjectName("QPList")
        self._list.setFocusPolicy(Qt.NoFocus)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._list.setMouseTracking(True)
        self._list.setUniformItemSizes(False)
        self._list.itemClicked.connect(self._on_item_clicked)
        self._list.itemEntered.connect(lambda it: self._list.setCurrentItem(it))
        self._list.currentRowChanged.connect(self._sync_selected_rows)
        lay.addWidget(self._list)

        self._empty = QLabel(L("Eşleşen içerik yok"))
        self._empty.setObjectName("QPEmpty")
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.hide()
        lay.addWidget(self._empty)

        self._hint = QLabel("")
        self._hint.setObjectName("QPHint")
        self._hint.setAlignment(Qt.AlignCenter)
        self._hint.setWordWrap(True)
        lay.addWidget(self._hint)

    # ---- stil ----------------------------------------------------------
    def _apply_style(self):
        """Görünümü aktif temanın kendi QMenu / QLineEdit kurallarından üret."""
        t = popup_theme()
        fg, accent = t["fg"], t["accent"]

        menu = dict(t["menu"])
        menu.pop("padding", None)
        if "border-radius" not in menu:
            menu["border-radius"] = "10px"
        if not any(k.startswith("border") for k in menu):
            menu["border"] = f"1px solid {_rgba(fg, 0.15)}"

        font = f"font-family: {t['font_family']};" if t["font_family"] else ""
        radius = t["item_radius"]
        selected_fg = _parse_color(t["selected"].get("color"))
        sel_label = (
            f'QWidget[qpSelected="true"] QLabel#QPText, QWidget[qpSelected="true"] QLabel#QPTime '
            f"{{ color: {_rgba(selected_fg)}; }}"
            if selected_fg else ""
        )
        muted = _rgba(fg, 0.58)
        chip = _rgba(fg, 0.10)

        self.setStyleSheet(
            f"""
            QFrame#QPCard {{ {_decls(menu)} }}
            QFrame#QPCard QLabel {{ background: transparent; border: none; color: {_rgba(fg)}; {font} }}
            QLabel#QPTitle {{ font-weight: 600; font-size: 13px; }}
            QLabel#QPTime, QLabel#QPHint, QLabel#QPEmpty {{ color: {muted}; font-size: 11px; }}
            QLabel#QPEmpty {{ padding: 14px; font-size: 12px; }}
            QLabel#QPText {{ font-size: 12px; }}
            QFrame#QPCard QLabel#QPBadge {{ background: {chip}; border-radius: 11px; font-size: 11px; font-weight: 600; }}
            QFrame#QPCard QLabel#QPType {{
                background: {_rgba(accent, 0.16)}; color: {_rgba(accent)};
                border-radius: 6px; font-size: 11px; font-weight: 700;
            }}
            QFrame#QPCard QLabel#QPThumb {{ border: 1px solid {chip}; border-radius: 4px; }}
            QLineEdit#QPSearch {{
                {_decls(t["edit"], skip=("padding",))}
                padding: 6px 10px; font-size: 12px; {font}
                selection-background-color: {_rgba(accent)};
            }}
            QLineEdit#QPSearch:focus {{ {_decls(t["edit_focus"])} }}
            QListWidget#QPList {{ background: transparent; border: none; outline: none; }}
            QListWidget#QPList::item {{
                border-radius: {radius}; margin: 1px 0px; border: none;
                border-left: 3px solid transparent; background: transparent;
            }}
            QListWidget#QPList::item:hover {{ background: {_rgba(fg, 0.06)}; }}
            QListWidget#QPList::item:selected {{
                {_decls(t["selected"], skip=("color",))}
                border-left: 3px solid {_rgba(accent)};
            }}
            {sel_label}
            QScrollBar:vertical {{ width: 6px; background: transparent; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {chip}; border-radius: 3px; min-height: 20px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            """
        )
        effect = self._card.graphicsEffect()
        if isinstance(effect, QGraphicsDropShadowEffect):
            effect.setColor(QColor(0, 0, 0, 55 if t["is_light"] else 120))

    def _sync_selected_rows(self, *_):
        """Seçili satırın etiketlerine tema 'selected' yazı rengini uygula."""
        current = self._list.currentRow()
        for i in range(self._list.count()):
            w = self._list.itemWidget(self._list.item(i))
            if w is None:
                continue
            flag = "true" if i == current else "false"
            if w.property("qpSelected") != flag:
                w.setProperty("qpSelected", flag)
                for child in w.findChildren(QLabel):
                    child.style().unpolish(child)
                    child.style().polish(child)
        self._update_counter()

    # ---- içerik --------------------------------------------------------
    def _populate(self, items: list[dict]):
        self._shown_items = list(items)
        self._list.clear()
        for idx, item in enumerate(items, start=1):
            row_widget = _ItemRow(idx, item, self._is_masked(item))
            lw_item = QListWidgetItem()
            lw_item.setSizeHint(QSize(self.WIDTH - 60, 44))
            self._list.addItem(lw_item)
            self._list.setItemWidget(lw_item, row_widget)
        visible = min(len(items), 8)
        self._list.setFixedHeight(max(1, visible) * 46 + 4)
        self._list.setVisible(bool(items))
        self._empty.setVisible(not items)
        if items:
            self._list.setCurrentRow(0)
        self._update_counter()
        self.adjustSize()

    def _update_counter(self):
        n = len(self._shown_items)
        cur = self._list.currentRow() + 1 if n else 0
        self._counter.setText(f"{cur}/{n}" if n else "")

    def _apply_filter(self, text: str):
        query = (text or "").strip().lower()
        if not query:
            items = self._all_items[: self._limit]
        else:
            terms = query.split()
            items = [
                it
                for it in self._all_items
                if not self._is_masked(it) and all(t in item_search_text(it) for t in terms)
            ][:20]
        self._populate(items)

    def current_index(self) -> int:
        return self._list.currentRow()

    def set_current_index(self, index: int):
        n = self._list.count()
        if n <= 0:
            return
        self._list.setCurrentRow(index % n)
        self._list.scrollToItem(self._list.currentItem())
        self._update_counter()

    def current_item(self) -> Optional[dict]:
        idx = self._list.currentRow()
        if 0 <= idx < len(self._shown_items):
            return self._shown_items[idx]
        return None

    def item_count(self) -> int:
        return len(self._shown_items)

    # ---- gösterme ------------------------------------------------------
    def _place_near(self, anchor: QPoint):
        self.adjustSize()
        screen = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
        area: QRect = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        w, h = self.width(), self.height()
        x = anchor.x() - 14
        y = anchor.y() + 4
        if x + w > area.right():
            x = area.right() - w
        if y + h > area.bottom():
            y = anchor.y() - h - 4
        x = max(area.left(), x)
        y = max(area.top(), y)
        self.move(x, y)

    def _prepare(self, mode: str, items: list[dict], limit: int, is_masked, anchor: QPoint):
        self._mode = mode
        self._closing = False
        self._limit = max(1, limit)
        self._all_items = list(items)
        self._is_masked = is_masked
        self._apply_style()
        self._card.setFixedWidth(self.WIDTH)
        self._search.blockSignals(True)
        self._search.clear()
        self._search.blockSignals(False)
        self._populate(self._all_items[: self._limit])
        self._place_near(anchor)

    def show_cycle(self, items: list[dict], limit: int, is_masked, anchor: QPoint, hotkey_text: str):
        """Odak almayan döngü modu."""
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowFlag(Qt.WindowDoesNotAcceptFocus, True)
        self._search.hide()
        self._title.setText(L("Hızlı Yapıştır"))
        self._hint.setText(L('{0} ile sonrakine geç · bırakınca yapıştırılır · Esc iptal').format(hotkey_text))
        self._prepare("cycle", items, limit, is_masked, anchor)
        self.show()
        self.raise_()

    def show_picker(self, items: list[dict], limit: int, is_masked, anchor: QPoint):
        """Klavye/fare ile seçilen açılır menü modu."""
        self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        self.setWindowFlag(Qt.WindowDoesNotAcceptFocus, False)
        self._search.show()
        self._title.setText(L("Yapıştırılacak içeriği seç"))
        self._hint.setText(L("↑ ↓ / fare ile seç · Enter veya tık ile yapıştır · 1-9 hızlı seçim"))
        self._prepare("picker", items, limit, is_masked, anchor)
        self.show()
        _force_foreground(self)
        self._search.setFocus(Qt.ActiveWindowFocusReason)

    def close_popup(self):
        self._closing = True
        self.hide()

    # ---- olaylar -------------------------------------------------------
    def _choose_current(self):
        item = self.current_item()
        if item is None:
            return
        self.close_popup()
        self.chosen.emit(item)

    def _cancel(self):
        if not self.isVisible():
            return
        self.close_popup()
        self.cancelled.emit()

    def _on_item_clicked(self, lw_item: QListWidgetItem):
        self._list.setCurrentItem(lw_item)
        self._choose_current()

    def _handle_key(self, key: int, text: str) -> bool:
        if key in (Qt.Key_Escape,):
            self._cancel()
            return True
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._choose_current()
            return True
        if key == Qt.Key_Down or key == Qt.Key_Tab:
            self.set_current_index(self.current_index() + 1)
            return True
        if key == Qt.Key_Up or key == Qt.Key_Backtab:
            self.set_current_index(self.current_index() - 1)
            return True
        if key == Qt.Key_PageDown or (key == Qt.Key_End and not self._search.text()):
            self.set_current_index(self.item_count() - 1)
            return True
        if key == Qt.Key_PageUp or (key == Qt.Key_Home and not self._search.text()):
            self.set_current_index(0)
            return True
        if text and text.isdigit() and text != "0" and not self._search.text():
            idx = int(text) - 1
            if idx < self.item_count():
                self.set_current_index(idx)
                self._choose_current()
            return True
        return False

    def eventFilter(self, obj, event):
        if obj is self._search and event.type() == QEvent.KeyPress:
            if self._handle_key(event.key(), event.text()):
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if self._handle_key(event.key(), event.text()):
            return
        super().keyPressEvent(event)

    def event(self, event):
        if event.type() == QEvent.WindowDeactivate and self._mode == "picker" and not self._closing:
            QTimer.singleShot(0, self._cancel)
        return super().event(event)


class QuickPasteController(QObject):
    """Kısayolları popup'a ve yapıştırma işlemine bağlar."""

    def __init__(
        self,
        settings,
        fetch_items: Callable[[int], list],
        paste_item: Callable[[dict], None],
        is_masked: Callable[[dict], bool],
        can_open: Callable[[], bool] = lambda: True,
        parent=None,
    ):
        super().__init__(parent)
        self.settings = settings
        self._fetch_items = fetch_items
        self._paste_item = paste_item
        self._is_masked = is_masked
        self._can_open = can_open
        self.popup = QuickPastePopup()
        self.popup.chosen.connect(self._on_chosen)
        self.popup.cancelled.connect(self._on_cancelled)

        self._cycle_active = False
        self._cycle_mods: list[int] = []
        self._cycle_seen_down = False
        self._prev_hwnd = 0

        self._poll = QTimer(self)
        self._poll.setInterval(25)
        self._poll.timeout.connect(self._poll_modifiers)

    # ---- yardımcılar ---------------------------------------------------
    def _limit(self) -> int:
        try:
            return max(1, min(20, int(self.settings.get("quick_paste_count", 5) or 5)))
        except Exception:
            return 5

    @staticmethod
    def _mods_for(hotkey: str) -> list[int]:
        parts = [p.strip().lower() for p in (hotkey or "").split("+")]
        mods = []
        if any(p in ("ctrl", "control") for p in parts):
            mods.append(VK_CONTROL)
        if any(p in ("alt", "menu") for p in parts):
            mods.append(VK_MENU)
        if "shift" in parts:
            mods.append(VK_SHIFT)
        if any(p in ("win", "windows", "cmd") for p in parts):
            mods.append(-1)  # LWIN veya RWIN
        return mods

    @staticmethod
    def _mod_down(vk: int) -> bool:
        if vk == -1:
            return _key_down(VK_LWIN) or _key_down(VK_RWIN)
        return _key_down(vk)

    @staticmethod
    def _pretty(hotkey: str) -> str:
        names = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "windows": "Win", "win": "Win"}
        return "+".join(names.get(p, p.upper()) for p in (hotkey or "").split("+") if p)

    def _anchor(self) -> QPoint:
        return caret_screen_pos() or QCursor.pos()

    # ---- döngü modu ----------------------------------------------------
    def on_cycle_hotkey(self):
        hotkey = str(self.settings.get("hotkey_paste_cycle", "") or "")
        mods = self._mods_for(hotkey)
        if VK_MENU in mods:
            _send_mask_key()

        if self._cycle_active and self.popup.isVisible():
            self.popup.set_current_index(self.popup.current_index() + 1)
            return

        if self.popup.isVisible():
            self.popup.close_popup()
        if not self._can_open():
            return
        items = self._fetch_items(self._limit())
        if not items:
            return
        self._cycle_active = True
        self._cycle_mods = mods
        self._cycle_seen_down = False
        key_part = hotkey.split("+")[-1].upper() if hotkey else "V"
        self.popup.show_cycle(items, self._limit(), self._is_masked, self._anchor(), key_part)
        if not mods:
            # Değiştirici tuş yoksa bırakma algılanamaz: kısa süre sonra yapıştır.
            QTimer.singleShot(900, self._commit_cycle)
        else:
            self._poll.start()

    def _poll_modifiers(self):
        if not self._cycle_active:
            self._poll.stop()
            return
        if _key_down(VK_ESCAPE):
            self._cancel_cycle()
            return
        if any(self._mod_down(vk) for vk in self._cycle_mods):
            self._cycle_seen_down = True
            return
        self._commit_cycle()

    def _commit_cycle(self):
        if not self._cycle_active:
            return
        self._poll.stop()
        self._cycle_active = False
        item = self.popup.current_item()
        self.popup.close_popup()
        if item is not None:
            QTimer.singleShot(30, lambda: self._paste_item(item))

    def _cancel_cycle(self):
        self._poll.stop()
        self._cycle_active = False
        self.popup.close_popup()

    # ---- seçici modu ---------------------------------------------------
    def on_picker_hotkey(self):
        hotkey = str(self.settings.get("hotkey_paste_picker", "") or "")
        if VK_MENU in self._mods_for(hotkey):
            _send_mask_key()
        if self._cycle_active:
            self._cancel_cycle()
        if self.popup.isVisible():
            self.popup._cancel()
            return
        if not self._can_open():
            return
        items = self._fetch_items(max(100, self._limit()))
        if not items:
            return
        self._prev_hwnd = get_foreground_window()
        self.popup.show_picker(items, self._limit(), self._is_masked, self._anchor())

    def _on_chosen(self, item: dict):
        if self.popup._mode != "picker":
            return
        hwnd = self._prev_hwnd
        self._prev_hwnd = 0

        def _go():
            restore_foreground_window(hwnd)
            QTimer.singleShot(90, lambda: self._paste_item(item))

        QTimer.singleShot(10, _go)

    def _on_cancelled(self):
        if self.popup._mode == "picker":
            restore_foreground_window(self._prev_hwnd)
            self._prev_hwnd = 0

    def shutdown(self):
        self._poll.stop()
        self._cycle_active = False
        try:
            self.popup.close_popup()
            self.popup.deleteLater()
        except Exception:
            pass
