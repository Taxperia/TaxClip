"""Ana pencere için özel (custom) başlık çubuğu.

Windows'ta pencere çerçevesiz çizilir ama WS_CAPTION/WS_THICKFRAME stilleri
korunur; böylece sürükleme, kenardan boyutlandırma, Aero Snap, çift tıkla
büyütme, küçültme animasyonu ve DWM gölgesi işletim sisteminin kendisi
tarafından yapılır. Sürükleme/boyutlandırma bölgeleri WM_NCHITTEST ile
bildirilir.
"""

from __future__ import annotations

import sys
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QWidget,
)
from ..i18n import L

_IS_WIN = sys.platform.startswith("win")

TITLE_BAR_H = 34


def _fg() -> QColor:
    return QGuiApplication.palette().color(QPalette.WindowText)


class _CaptionButton(QAbstractButton):
    """Vektörle çizilen pencere butonu (keskin, temaya göre renklenir)."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind  # min | max | restore | close | pin
        self.setFixedSize(44 if kind != "pin" else 36, TITLE_BAR_H)
        self.setCursor(Qt.ArrowCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)
        if kind == "pin":
            self.setCheckable(True)

    def sizeHint(self) -> QSize:
        return self.size()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        fg = _fg()
        hovered = self.underMouse()
        pressed = self.isDown()

        if self.kind == "close" and (hovered or pressed):
            p.fillRect(self.rect(), QColor("#c42b1c") if pressed else QColor("#e81123"))
            fg = QColor("#ffffff")
        elif hovered or pressed:
            bg = QColor(fg)
            bg.setAlphaF(0.14 if pressed else 0.08)
            p.fillRect(self.rect(), bg)

        color = QColor(fg)
        if self.kind == "pin":
            if self.isChecked():
                color = QGuiApplication.palette().color(QPalette.Highlight)
                if color.lightness() < 60 or abs(color.lightness() - _fg().lightness()) < 30:
                    color = QColor("#3b82f6")
            elif not hovered:
                color.setAlphaF(0.55)
        elif not self.window().isActiveWindow() and not hovered:
            color.setAlphaF(0.5)
        else:
            color.setAlphaF(0.9 if not hovered else 1.0)

        pen = QPen(color, 1.1)
        pen.setCosmetic(True)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        cx, cy = self.width() / 2, self.height() / 2

        if self.kind == "min":
            p.drawLine(QPointF(cx - 5, cy), QPointF(cx + 5, cy))
        elif self.kind == "max":
            p.drawRoundedRect(QRectF(cx - 5, cy - 5, 10, 10), 1.5, 1.5)
        elif self.kind == "restore":
            p.drawRoundedRect(QRectF(cx - 5, cy - 3, 8, 8), 1.5, 1.5)
            path = QPainterPath()
            path.moveTo(cx - 3, cy - 3)
            path.lineTo(cx - 3, cy - 5)
            path.lineTo(cx + 5, cy - 5)
            path.lineTo(cx + 5, cy + 3)
            path.lineTo(cx + 3, cy + 3)
            p.drawPath(path)
        elif self.kind == "close":
            p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
            p.drawLine(QPointF(cx + 5, cy - 5), QPointF(cx - 5, cy + 5))
        elif self.kind == "pin":
            # Raptiye: baş + gövde + iğne
            path = QPainterPath()
            path.moveTo(cx - 3.5, cy - 6)
            path.lineTo(cx + 3.5, cy - 6)
            path.moveTo(cx - 2.5, cy - 6)
            path.lineTo(cx - 2.5, cy - 1)
            path.lineTo(cx - 5, cy + 1.5)
            path.lineTo(cx + 5, cy + 1.5)
            path.lineTo(cx + 2.5, cy - 1)
            path.lineTo(cx + 2.5, cy - 6)
            p.drawPath(path)
            p.drawLine(QPointF(cx, cy + 1.5), QPointF(cx, cy + 6.5))
            if self.isChecked():
                fill = QColor(color)
                fill.setAlphaF(0.35)
                p.fillPath(path, fill)
        p.end()


class WindowTitleBar(QWidget):
    """Sol: bölüm başlığı · Sağ: üstte tut, küçült, büyüt/geri al, kapat."""

    pin_toggled = Signal(bool)

    def __init__(self, window: QWidget, parent=None):
        super().__init__(parent)
        self._window = window
        self.setObjectName("WindowTitleBar")
        self.setFixedHeight(TITLE_BAR_H)
        self.setAttribute(Qt.WA_StyledBackground, False)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 0, 0)
        lay.setSpacing(0)

        self.lbl_app = QLabel("TaxClip")
        self.lbl_app.setObjectName("TitleBarApp")
        self.lbl_sep = QLabel("›")
        self.lbl_sep.setObjectName("TitleBarSep")
        self.lbl_section = QLabel("")
        self.lbl_section.setObjectName("TitleBarSection")
        for lbl in (self.lbl_app, self.lbl_sep, self.lbl_section):
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.lbl_app)
        lay.addSpacing(8)
        lay.addWidget(self.lbl_sep)
        lay.addSpacing(8)
        lay.addWidget(self.lbl_section)
        lay.addStretch(1)

        self.btn_pin = _CaptionButton("pin")
        self.btn_pin.setToolTip(L("Her zaman üstte tut"))
        self.btn_pin.toggled.connect(self._on_pin)
        self.btn_min = _CaptionButton("min")
        self.btn_min.setToolTip(L("Simge durumuna küçült"))
        self.btn_min.clicked.connect(self._window.showMinimized)
        self.btn_max = _CaptionButton("max")
        self.btn_max.setToolTip(L("Ekranı kapla"))
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close = _CaptionButton("close")
        self.btn_close.setToolTip(L("Kapat"))
        self.btn_close.clicked.connect(self._window.close)
        for b in (self.btn_pin, self.btn_min, self.btn_max, self.btn_close):
            lay.addWidget(b, 0, Qt.AlignTop)

        self.refresh_style()

    # ---- durum ----------------------------------------------------------
    def set_section(self, text: str):
        self.lbl_section.setText(text or "")
        visible = bool(text)
        self.lbl_sep.setVisible(visible)
        self.lbl_section.setVisible(visible)

    def set_pinned(self, pinned: bool):
        self.btn_pin.blockSignals(True)
        self.btn_pin.setChecked(bool(pinned))
        self.btn_pin.blockSignals(False)
        self.btn_pin.setToolTip(L("Üstte tutmayı kapat") if pinned else L("Her zaman üstte tut"))
        self.btn_pin.update()

    def sync_window_state(self):
        maximized = self._window.isMaximized()
        self.btn_max.kind = "restore" if maximized else "max"
        self.btn_max.setToolTip(L("Önceki boyutuna getir") if maximized else L("Ekranı kapla"))
        for b in (self.btn_pin, self.btn_min, self.btn_max, self.btn_close):
            b.update()

    def refresh_style(self):
        fg = _fg()
        muted = QColor(fg)
        muted.setAlphaF(0.55)
        faint = QColor(fg)
        faint.setAlphaF(0.35)

        def rgba(c: QColor) -> str:
            return f"rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})"

        self.setStyleSheet(
            f"""
            QWidget#WindowTitleBar {{ background: transparent; }}
            QLabel#TitleBarApp {{ color: {rgba(muted)}; font-size: 12px; font-weight: 600; background: transparent; }}
            QLabel#TitleBarSep {{ color: {rgba(faint)}; font-size: 13px; background: transparent; }}
            QLabel#TitleBarSection {{ color: {rgba(fg)}; font-size: 12px; font-weight: 600; background: transparent; }}
            """
        )
        for b in (self.btn_pin, self.btn_min, self.btn_max, self.btn_close):
            b.update()

    # ---- eylemler -------------------------------------------------------
    def _toggle_max(self):
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def _on_pin(self, checked: bool):
        self.set_pinned(checked)
        self.pin_toggled.emit(checked)

    # Windows dışı platformlarda sürükleme yedeği
    def mousePressEvent(self, e):
        if not _IS_WIN and e.button() == Qt.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemMove()
                return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if not _IS_WIN and e.button() == Qt.LeftButton:
            self._toggle_max()
            return
        super().mouseDoubleClickEvent(e)


# ---------------------------------------------------------------------------
# Windows çerçevesiz pencere desteği
# ---------------------------------------------------------------------------

_INTERACTIVE = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox)

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
HTCLIENT, HTCAPTION = 1, 2
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT = 10, 11, 12, 13, 14
HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 15, 16, 17


class FramelessWindowHelper:
    """Bir üst düzey pencereyi Windows'ta özel başlık çubuğuyla çalıştırır.

    drag_regions: (widget, maks_y) çiftleri. Widget üzerinde (maks_y verilmişse
    yalnızca o yüksekliğe kadar) etkileşimsiz bir noktaya basılırsa pencere
    sürüklenir.
    """

    BORDER = 6  # mantıksal piksel; kenardan boyutlandırma alanı

    def __init__(self, window: QWidget, drag_regions: Iterable[tuple[QWidget, Optional[int]]]):
        self.window = window
        self.drag_regions = list(drag_regions)
        self._styled_hwnd = 0
        if _IS_WIN:
            window.setWindowFlag(Qt.FramelessWindowHint, True)

    # Pencere tutamacı her yeniden oluşturulduğunda (ör. "üstte tut") çağrılmalı
    def ensure_native_style(self):
        if not _IS_WIN:
            return
        try:
            hwnd = int(self.window.winId())
        except Exception:
            return
        if not hwnd:
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            GWL_STYLE = -16
            WS_CAPTION = 0x00C00000
            WS_THICKFRAME = 0x00040000
            WS_SYSMENU = 0x00080000
            WS_MINIMIZEBOX = 0x00020000
            WS_MAXIMIZEBOX = 0x00010000
            wanted = WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            # Qt, pencere bayrakları değişince (ör. "üstte tut") stili sıfırlayabilir;
            # tutamaç aynı kalsa bile stil eksikse yeniden uygula.
            if hwnd == self._styled_hwnd and (style & wanted) == wanted:
                return
            user32.SetWindowLongW(hwnd, GWL_STYLE, style | wanted)

            class MARGINS(ctypes.Structure):
                _fields_ = [
                    ("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                    ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int),
                ]

            # Gölge için DWM çerçevesini istemci alanına 1 px uzat
            try:
                ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(1, 1, 1, 1)))
            except Exception:
                pass
            SWP = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP)
            self._styled_hwnd = hwnd
        except Exception as exc:
            print(f"[TITLEBAR] Pencere stili uygulanamadı: {exc}")

    def handle_event(self, event: QEvent) -> None:
        if event.type() in (QEvent.WinIdChange, QEvent.Show):
            self.ensure_native_style()

    # ---- nativeEvent ----------------------------------------------------
    def native_event(self, event_type, message) -> Optional[tuple[bool, int]]:
        if not _IS_WIN or event_type != b"windows_generic_MSG":
            return None
        try:
            import ctypes
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
        except Exception:
            return None

        if msg.message == WM_NCCALCSIZE and msg.wParam:
            if self.window.isMaximized():
                self._inset_maximized(msg)
            return True, 0
        if msg.message == WM_NCHITTEST:
            return True, self._hit_test()
        return None

    def _inset_maximized(self, msg) -> None:
        """Ekranı kaplarken istemci alanını monitörün çalışma alanına sığdır.

        Windows bazen pencereyi çerçeve kalınlığı kadar ekran dışına taşırır;
        bazen (Qt'nin kendi boyutlandırmasıyla) tam sığdırır. Sabit bir değer
        içeri çekmek ikinci durumda kenarlarda boşluk bırakır, bu yüzden çalışma
        alanıyla kesişim alınır.
        """
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD),
                ]

            user32 = ctypes.windll.user32
            user32.MonitorFromWindow.restype = wintypes.HMONITOR
            monitor = user32.MonitorFromWindow(wintypes.HWND(msg.hWnd), 2)  # NEAREST
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                return
            work = info.rcWork
            rect = wintypes.RECT.from_address(msg.lParam)  # NCCALCSIZE_PARAMS.rgrc[0]
            rect.left = max(rect.left, work.left)
            rect.top = max(rect.top, work.top)
            rect.right = min(rect.right, work.right)
            rect.bottom = min(rect.bottom, work.bottom)
        except Exception:
            pass

    def _hit_test(self) -> int:
        w = self.window
        pos = w.mapFromGlobal(QCursor.pos())
        x, y, width, height = pos.x(), pos.y(), w.width(), w.height()

        if not w.isMaximized() and not w.isFullScreen():
            b = self.BORDER
            left, right = x < b, x >= width - b
            top, bottom = y < b, y >= height - b
            if top and left:
                return HTTOPLEFT
            if top and right:
                return HTTOPRIGHT
            if bottom and left:
                return HTBOTTOMLEFT
            if bottom and right:
                return HTBOTTOMRIGHT
            if left:
                return HTLEFT
            if right:
                return HTRIGHT
            if top:
                return HTTOP
            if bottom:
                return HTBOTTOM

        for region, max_y in self.drag_regions:
            if region is None or not region.isVisible():
                continue
            local = region.mapFrom(w, pos)
            if not region.rect().contains(local):
                continue
            if max_y is not None and local.y() > max_y:
                continue
            child = w.childAt(pos)
            if self._is_interactive(child, region):
                return HTCLIENT
            return HTCAPTION
        return HTCLIENT

    @staticmethod
    def _is_interactive(child: Optional[QWidget], stop: QWidget) -> bool:
        node = child
        while node is not None and node is not stop:
            if isinstance(node, _INTERACTIVE):
                return True
            node = node.parentWidget()
        return False
