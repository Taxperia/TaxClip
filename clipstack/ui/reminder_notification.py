"""Hatırlatma bildirimi (uygulama içi popup).

* Köşeleri yuvarlatılmış, temaya uyan kart; sağ üstte X.
* Konum ayarı (``reminder_popup_position``): 7 hazır konum veya ``custom``
  (popup sürüklenip bırakıldığı yer hatırlanır).
* Giriş animasyonu (``reminder_popup_animation``): slide, fade, pop, bounce, none.
* Aynı anda birden çok hatırlatma gelirse üst üste binmez, sıralanır.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ..i18n import i18n, L
from ..settings import Settings

POSITIONS = [
    ("top_left", "Sol üst"),
    ("top_center", "Üst orta"),
    ("top_right", "Sağ üst"),
    ("center", "Ekranın ortası"),
    ("bottom_left", "Sol alt"),
    ("bottom_center", "Alt orta"),
    ("bottom_right", "Sağ alt"),
    ("custom", "Özel (sürükleyip bıraktığın yer)"),
]

ANIMATIONS = [
    ("slide", "Kayarak gelsin"),
    ("fade", "Belirerek gelsin"),
    ("pop", "Yaylanarak gelsin"),
    ("bounce", "Sekerek gelsin"),
    ("none", "Animasyon yok"),
]

DEFAULT_POSITION = "center"
DEFAULT_ANIMATION = "slide"

_SCREEN_MARGIN = 18
_SHADOW_PAD = 16  # gölge için pencere kenarında bırakılan boşluk


def _tr(key: str, fallback: str) -> str:
    try:
        v = i18n.t(key)
    except Exception:
        v = ""
    return v if v and v != key else L(fallback)


class _CloseX(QAbstractButton):
    """Sağ üstteki yuvarlak hover'lı X butonu."""

    def __init__(self, color: QColor, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip(_tr("reminder.dismiss", "Kapat"))

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        hovered = self.underMouse()
        if hovered or self.isDown():
            bg = QColor(self._color)
            bg.setAlphaF(0.16 if self.isDown() else 0.10)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        col = QColor(self._color)
        col.setAlphaF(1.0 if hovered else 0.6)
        pen = QPen(col, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        c = QPointF(self.width() / 2, self.height() / 2)
        d = 4.5
        p.drawLine(c + QPointF(-d, -d), c + QPointF(d, d))
        p.drawLine(c + QPointF(d, -d), c + QPointF(-d, d))
        p.end()


class ReminderNotificationDialog(QDialog):
    """Hatırlatma popup bildirimi."""

    snooze_requested = Signal(int, int)  # reminder_id, minutes

    _active: list = []

    def __init__(
        self,
        reminder: dict,
        settings: Settings,
        parent=None,
        position: Optional[str] = None,
        animation: Optional[str] = None,
    ):
        super().__init__(parent)
        self.reminder = reminder
        self.settings = settings
        self.reminder_id = reminder.get("id", 0)
        self._position = position or str(settings.get("reminder_popup_position", DEFAULT_POSITION) or DEFAULT_POSITION)
        self._animation = animation or str(settings.get("reminder_popup_animation", DEFAULT_ANIMATION) or DEFAULT_ANIMATION)
        self._anim: Optional[QParallelAnimationGroup] = None
        self._closing = False
        self._drag_offset: Optional[QPoint] = None
        self._dragged = False

        self.setWindowTitle(_tr("reminder.popup.title", "Hatırlatma"))
        self.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setModal(False)

        self._build_ui()
        self._load_content()
        i18n.languageChanged.connect(self._update_texts)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        from .quick_paste_popup import popup_theme

        t = popup_theme()
        fg, bg, accent = t["fg"], t["bg"], t["accent"]

        outer = QVBoxLayout(self)
        outer.setContentsMargins(_SHADOW_PAD, _SHADOW_PAD, _SHADOW_PAD, _SHADOW_PAD)

        self.card = QFrame(self)
        self.card.setObjectName("RemCard")
        self.card.setFixedWidth(380)
        outer.addWidget(self.card)

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 60 if t["is_light"] else 140))
        self.card.setGraphicsEffect(shadow)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(18, 16, 12, 16)
        lay.setSpacing(12)

        # --- üst: ikon | metin | X
        top = QHBoxLayout()
        top.setSpacing(14)

        self.icon = QLabel()
        self.icon.setObjectName("RemIcon")
        self.icon.setFixedSize(44, 44)
        self.icon.setAlignment(Qt.AlignCenter)
        try:
            from .card_common import solid_pixmap

            pm = solid_pixmap("assets/icons/nav_reminder.svg", accent, 22)
            if pm.isNull():
                raise ValueError("icon")
            self.icon.setPixmap(pm)
        except Exception:
            self.icon.setText("⏰")
        top.addWidget(self.icon, 0, Qt.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        self.lbl_kicker = QLabel()
        self.lbl_kicker.setObjectName("RemKicker")
        self.lbl_title = QLabel()
        self.lbl_title.setObjectName("RemTitle")
        self.lbl_title.setWordWrap(True)
        self.lbl_description = QLabel()
        self.lbl_description.setObjectName("RemDesc")
        self.lbl_description.setWordWrap(True)
        self.lbl_description.setMaximumHeight(96)
        text_col.addWidget(self.lbl_kicker)
        text_col.addWidget(self.lbl_title)
        text_col.addWidget(self.lbl_description)
        top.addLayout(text_col, 1)

        self.btn_close = _CloseX(fg)
        self.btn_close.clicked.connect(self.accept)
        top.addWidget(self.btn_close, 0, Qt.AlignTop)
        lay.addLayout(top)

        # --- alt: ertele çipleri
        bottom = QHBoxLayout()
        bottom.setContentsMargins(58, 0, 6, 0)
        bottom.setSpacing(6)
        self.lbl_snooze = QLabel()
        self.lbl_snooze.setObjectName("RemSnoozeLabel")
        bottom.addWidget(self.lbl_snooze)
        bottom.addSpacing(4)
        self.btn_snooze_5 = QPushButton()
        self.btn_snooze_10 = QPushButton()
        self.btn_snooze_30 = QPushButton()
        for btn, minutes in ((self.btn_snooze_5, 5), (self.btn_snooze_10, 10), (self.btn_snooze_30, 30)):
            btn.setObjectName("RemChip")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _=False, m=minutes: self._on_snooze(m))
            bottom.addWidget(btn)
        bottom.addStretch(1)
        lay.addLayout(bottom)

        def rgba(c: QColor, a: float) -> str:
            return f"rgba({c.red()},{c.green()},{c.blue()},{a:.3f})"

        menu = t["menu"]
        border = next((menu[k] for k in ("border", "border-top") if k in menu), f"1px solid {rgba(fg, 0.12)}")
        radius = "16px"
        font = f"font-family: {t['font_family']};" if t["font_family"] else ""
        card_bg = t.get("surface") or menu.get("background") or bg.name()

        self.setStyleSheet(
            f"""
            QFrame#RemCard {{
                background: {card_bg};
                border: {border};
                border-radius: {radius};
            }}
            QFrame#RemCard QLabel {{ background: transparent; border: none; {font} }}
            QFrame#RemCard QLabel#RemIcon {{
                background: {rgba(accent, 0.16)};
                border-radius: 22px;
                font-size: 20px;
            }}
            QLabel#RemKicker {{ color: {rgba(accent, 1.0)}; font-size: 11px; font-weight: 600; }}
            QLabel#RemTitle {{ color: {rgba(fg, 1.0)}; font-size: 15px; font-weight: 700; }}
            QLabel#RemDesc {{ color: {rgba(fg, 0.68)}; font-size: 12px; }}
            QLabel#RemSnoozeLabel {{ color: {rgba(fg, 0.55)}; font-size: 11px; }}
            QPushButton#RemChip {{
                background: {rgba(fg, 0.07)};
                color: {rgba(fg, 0.9)};
                border: 1px solid {rgba(fg, 0.10)};
                border-radius: 13px;
                padding: 4px 12px;
                min-height: 18px;
                font-size: 11px;
                font-weight: 600;
                {font}
            }}
            QPushButton#RemChip:hover {{
                background: {rgba(accent, 0.18)};
                border: 1px solid {rgba(accent, 0.55)};
                color: {rgba(fg, 1.0)};
            }}
            QPushButton#RemChip:pressed {{ background: {rgba(accent, 0.28)}; }}
            """
        )

    def _load_content(self):
        title = self.reminder.get("title", "") or _tr("reminder.no_title", "Hatırlatma")
        description = self.reminder.get("description", "") or ""
        self.lbl_title.setText(title)
        self.lbl_description.setText(description)
        self.lbl_description.setVisible(bool(description))
        self._update_texts()

    def _update_texts(self):
        self.setWindowTitle(_tr("reminder.popup.title", "Hatırlatma"))
        now = datetime.now().strftime("%H:%M")
        self.lbl_kicker.setText(f"{_tr('reminder.popup.title', 'Hatırlatma').upper()}  ·  {now}")
        self.lbl_snooze.setText(_tr("reminder.snooze.label", "Ertele"))
        self.btn_snooze_5.setText(_tr("reminder.snooze.5min", "5 dk"))
        self.btn_snooze_10.setText(_tr("reminder.snooze.10min", "10 dk"))
        self.btn_snooze_30.setText(_tr("reminder.snooze.30min", "30 dk"))
        self.btn_close.setToolTip(_tr("reminder.dismiss", "Kapat"))

    # ------------------------------------------------------------ konum
    def _screen_rect(self) -> QRect:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def _custom_pos(self) -> Optional[QPoint]:
        raw = self.settings.get("reminder_popup_custom_pos", None)
        try:
            pt = QPoint(int(raw[0]), int(raw[1]))
        except Exception:
            return None
        # Kaydedilen yer artık hiçbir ekranda değilse (ör. monitör çıkarıldı) kullanma
        probe = pt + QPoint(self.width() // 2, _SHADOW_PAD + 20)
        for screen in QGuiApplication.screens():
            if screen.availableGeometry().contains(probe):
                return pt
        return None

    def _stack_offset(self) -> int:
        offset = 0
        for other in ReminderNotificationDialog._active:
            if other is self or other._closing or not other.isVisible():
                continue
            if other._position == self._position:
                offset += other.height() - _SHADOW_PAD + 6
        return offset

    def _target_pos(self) -> QPoint:
        self.adjustSize()
        area = self._screen_rect()
        w, h = self.width(), self.height()
        m = _SCREEN_MARGIN - _SHADOW_PAD
        pos = self._position

        if pos == "custom":
            custom = self._custom_pos()
            if custom is not None:
                return custom + QPoint(0, self._stack_offset())
            pos = "bottom_right"

        if pos.endswith("left"):
            x = area.left() + m
        elif pos.endswith("right"):
            x = area.right() - w - m
        else:
            x = area.center().x() - w // 2

        offset = self._stack_offset()
        if pos.startswith("top"):
            y = area.top() + m + offset
        elif pos.startswith("bottom"):
            y = area.bottom() - h - m - offset
        else:
            y = area.center().y() - h // 2 + offset
        return QPoint(x, y)

    def _entry_vector(self) -> QPoint:
        """Animasyonun geldiği yön (en yakın ekran kenarından)."""
        pos = self._position
        if pos.startswith("top"):
            return QPoint(0, -48)
        if pos.startswith("bottom"):
            return QPoint(0, 48)
        if pos.endswith("left"):
            return QPoint(-48, 0)
        if pos.endswith("right"):
            return QPoint(48, 0)
        return QPoint(0, 36)

    # ----------------------------------------------------------- animasyon
    def _animations_enabled(self) -> bool:
        return self._animation != "none" and bool(self.settings.get("animations", True))

    def _run(self, start_pos: QPoint, end_pos: QPoint, start_op: float, end_op: float,
             duration: int, easing, on_done=None):
        if self._anim is not None:
            self._anim.stop()
        group = QParallelAnimationGroup(self)
        if start_pos != end_pos:
            a = QPropertyAnimation(self, b"pos", self)
            a.setStartValue(start_pos)
            a.setEndValue(end_pos)
            a.setDuration(duration)
            a.setEasingCurve(easing)
            group.addAnimation(a)
        if start_op != end_op:
            o = QPropertyAnimation(self, b"windowOpacity", self)
            o.setStartValue(start_op)
            o.setEndValue(end_op)
            o.setDuration(min(duration, 260))
            o.setEasingCurve(QEasingCurve.OutCubic)
            group.addAnimation(o)
        if on_done is not None:
            group.finished.connect(on_done)
        self._anim = group
        group.start()

    def _animate_in(self):
        target = self._target_pos()
        if not self._animations_enabled():
            self.move(target)
            self.setWindowOpacity(1.0)
            return
        vec = self._entry_vector()
        kind = self._animation
        if kind == "fade":
            self.move(target)
            self._run(target, target, 0.0, 1.0, 260, QEasingCurve.OutCubic)
        elif kind == "pop":
            self._run(target + vec / 3, target, 0.0, 1.0, 420, QEasingCurve.OutBack)
        elif kind == "bounce":
            self._run(target + vec * 2, target, 0.0, 1.0, 760, QEasingCurve.OutBounce)
        else:  # slide
            self._run(target + vec, target, 0.0, 1.0, 340, QEasingCurve.OutCubic)

    def done(self, result: int):
        if self._closing:
            return
        self._closing = True
        if not self._animations_enabled() or not self.isVisible():
            self._finish(result)
            return
        end = self.pos() + self._entry_vector() / 3
        self._run(self.pos(), end, self.windowOpacity(), 0.0, 180, QEasingCurve.InCubic,
                  on_done=lambda: self._finish(result))

    def _finish(self, result: int):
        try:
            ReminderNotificationDialog._active.remove(self)
        except ValueError:
            pass
        try:
            i18n.languageChanged.disconnect(self._update_texts)
        except Exception:
            pass
        super().done(result)

    # ------------------------------------------------------------ olaylar
    def showEvent(self, event):
        super().showEvent(event)
        if self not in ReminderNotificationDialog._active:
            ReminderNotificationDialog._active.append(self)
        self.setWindowOpacity(0.0 if self._animations_enabled() else 1.0)
        self._animate_in()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.accept()
            return
        super().keyPressEvent(event)

    # Kartı tutup sürükleyerek taşı; "Özel" konumda bırakılan yer kaydedilir
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self._anim is not None and not self._closing:
                self._anim.stop()
                self.setWindowOpacity(1.0)
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            self._dragged = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self._dragged = True
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_offset is not None and event.button() == Qt.LeftButton:
            self._drag_offset = None
            if self._dragged and self._position == "custom":
                p = self.pos()
                self.settings.set("reminder_popup_custom_pos", [p.x(), p.y()])
                try:
                    self.settings.save()
                except Exception:
                    pass
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _on_snooze(self, minutes: int):
        self.snooze_requested.emit(self.reminder_id, minutes)
        self.accept()
