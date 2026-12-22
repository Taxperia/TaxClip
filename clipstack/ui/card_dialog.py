"""Ortak çerçevesiz kart pencere (Önizleme tasarımı).

Yuvarlak köşeli, gölgeli, temaya uyan kart; özel başlık çubuğu (ikon, başlık,
alt başlık, eylem butonları, X), başlıktan sürükleme, köşeden boyutlandırma,
Esc ile kapanma ve açılış animasyonu.

Kullanım::

    class MyDialog(CardDialog):
        def __init__(self, parent=None):
            super().__init__(parent, title="Başlık", subtitle="…", icon="note")
            lay = self.body_layout()
            lay.addWidget(...)
            self.add_footer_buttons(cancel_text="İptal", ok_text="Kaydet")
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import (
    QEasingCurve, QEvent, QParallelAnimationGroup, QPoint, QPropertyAnimation, QSize, Qt, QTimer,
)
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QSizeGrip,
    QToolButton, QVBoxLayout, QWidget,
)
from ..i18n import L


def _rgba(c: QColor, a: float) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{a:.3f})"


class CardDialog(QDialog):
    SHADOW = 18

    def __init__(
        self,
        parent=None,
        title: str = "",
        subtitle: str = "",
        icon: Optional[str] = None,
        size: QSize | tuple = (620, 480),
        min_size: QSize | tuple = (380, 260),
        resizable: bool = True,
    ):
        super().__init__(parent)
        self.setObjectName("CardDialog")
        self.setWindowTitle(title or "TaxClip")
        self.setModal(True)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._drag_offset: Optional[QPoint] = None
        self._open_anim = None
        self._icon_name = icon

        w, h = (size.width(), size.height()) if isinstance(size, QSize) else size
        mw, mh = (min_size.width(), min_size.height()) if isinstance(min_size, QSize) else min_size
        pad = 2 * self.SHADOW
        self.resize(w + pad, h + pad)
        self.setMinimumSize(mw + pad, mh + pad)

        from .quick_paste_popup import popup_theme
        from .reminder_notification import _CloseX

        self._theme = popup_theme()
        fg, accent = self._theme["fg"], self._theme["accent"]

        outer = QVBoxLayout(self)
        outer.setContentsMargins(self.SHADOW, self.SHADOW, self.SHADOW, self.SHADOW)
        self.card = QFrame(self)
        self.card.setObjectName("CardSurface")
        outer.addWidget(self.card)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 70 if self._theme["is_light"] else 150))
        self.card.setGraphicsEffect(shadow)

        v = QVBoxLayout(self.card)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ---- başlık çubuğu
        self.header = QWidget()
        self.header.setObjectName("CardHeader")
        self.header.setFixedHeight(56)
        self.header.installEventFilter(self)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(16, 0, 10, 0)
        hl.setSpacing(10)

        self.lbl_icon = QLabel()
        self.lbl_icon.setObjectName("CardTypeIcon")
        self.lbl_icon.setFixedSize(32, 32)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setVisible(bool(icon))
        if icon:
            self.set_header_icon(icon)
        hl.addWidget(self.lbl_icon)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("CardTitle")
        self.lbl_subtitle = QLabel(subtitle)
        self.lbl_subtitle.setObjectName("CardSubtitle")
        self.lbl_subtitle.setVisible(bool(subtitle))
        titles.addWidget(self.lbl_title)
        titles.addWidget(self.lbl_subtitle)
        hl.addLayout(titles, 1)

        self._actions = QHBoxLayout()
        self._actions.setSpacing(4)
        hl.addLayout(self._actions)

        self._sep = QFrame()
        self._sep.setObjectName("CardHeaderSep")
        self._sep.setFixedSize(1, 20)
        self._sep.hide()
        hl.addWidget(self._sep)

        self.btn_close_x = _CloseX(fg)
        self.btn_close_x.setFixedSize(32, 32)
        self.btn_close_x.clicked.connect(self.reject)
        hl.addWidget(self.btn_close_x)
        v.addWidget(self.header)

        divider = QFrame()
        divider.setObjectName("CardDivider")
        divider.setFixedHeight(1)
        v.addWidget(divider)

        # ---- içerik
        self.body = QWidget()
        self.body.setObjectName("CardBody")
        self._body_layout = QVBoxLayout(self.body)
        self._body_layout.setContentsMargins(18, 16, 18, 16)
        self._body_layout.setSpacing(12)
        v.addWidget(self.body, 1)

        # ---- alt çubuk (isteğe bağlı)
        self.footer = QWidget()
        self.footer.setObjectName("CardFooter")
        self._footer_layout = QHBoxLayout(self.footer)
        self._footer_layout.setContentsMargins(18, 0, 18, 16)
        self._footer_layout.setSpacing(8)
        self.footer.hide()
        v.addWidget(self.footer)

        self._grip = None
        if resizable:
            self._grip = QSizeGrip(self.card)
            self._grip.setFixedSize(16, 16)
        self._apply_card_style()

    # ---- API ---------------------------------------------------------------
    def body_layout(self) -> QVBoxLayout:
        return self._body_layout

    def footer_layout(self) -> QHBoxLayout:
        self.footer.show()
        return self._footer_layout

    def set_title(self, text: str):
        self.lbl_title.setText(text)
        self.setWindowTitle(text)

    def set_subtitle(self, text: str):
        self.lbl_subtitle.setText(text)
        self.lbl_subtitle.setVisible(bool(text))

    def set_header_icon(self, icon: str):
        """icon: line_icons adı veya assets yolu."""
        accent = self._theme["accent"]
        try:
            if "/" in icon or icon.endswith(".svg"):
                from .card_common import solid_pixmap

                pm = solid_pixmap(icon, accent, 16)
            else:
                from .line_icons import line_icon

                pm = line_icon(icon, accent).pixmap(QSize(18, 18), self.devicePixelRatioF())
            self.lbl_icon.setPixmap(pm)
            self.lbl_icon.show()
        except Exception:
            pass

    def add_header_action(self, icon: QIcon, tooltip: str, slot) -> QToolButton:
        btn = QToolButton()
        btn.setObjectName("CardAction")
        btn.setIcon(icon)
        btn.setIconSize(QSize(18, 18))
        btn.setFixedSize(34, 34)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setAutoRaise(True)
        btn.clicked.connect(slot)
        self._actions.addWidget(btn)
        self._sep.show()
        return btn

    def add_footer_buttons(self, cancel_text: str = "İptal", ok_text: str = "Kaydet",
                           ok_slot=None, cancel_slot=None, extra_left: Optional[list] = None):
        """Sağda İptal + vurgu (accent) butonu; solda isteğe bağlı ek butonlar."""
        cancel_text, ok_text = L(cancel_text) if cancel_text else cancel_text, L(ok_text)
        lay = self.footer_layout()
        for w in extra_left or []:
            lay.addWidget(w)
        lay.addStretch(1)
        self.btn_cancel = None
        if cancel_text:
            self.btn_cancel = QPushButton(cancel_text)
            self.btn_cancel.setAutoDefault(False)
            self.btn_cancel.setMinimumSize(96, 34)
            self.btn_cancel.setCursor(Qt.PointingHandCursor)
            self.btn_cancel.clicked.connect(cancel_slot or self.reject)
            lay.addWidget(self.btn_cancel)
        self.btn_ok = QPushButton(ok_text)
        self.btn_ok.setProperty("class", "accent")
        self.btn_ok.setDefault(True)
        self.btn_ok.setMinimumSize(96, 34)
        self.btn_ok.setCursor(Qt.PointingHandCursor)
        self.btn_ok.clicked.connect(ok_slot or self.accept)
        lay.addWidget(self.btn_ok)
        return self.btn_ok

    def extra_style(self) -> str:
        """Alt sınıflar ek QSS döndürebilir."""
        return ""

    # ---- stil ----------------------------------------------------------------
    def _apply_card_style(self):
        t = self._theme
        fg, accent = t["fg"], t["accent"]
        menu = t["menu"]
        card_bg = t.get("surface") or menu.get("background") or t["bg"].name()
        border = next((menu[k] for k in ("border", "border-top") if k in menu), f"1px solid {_rgba(fg, 0.12)}")
        self.setStyleSheet(f"""
            QDialog#CardDialog {{ background: transparent; }}
            QFrame#CardSurface {{ background: {card_bg}; border: {border}; border-radius: 16px; }}
            QFrame#CardSurface .QWidget, QFrame#CardSurface .QFrame, QFrame#CardSurface .QLabel,
            QFrame#CardSurface QScrollArea, QFrame#CardSurface QCheckBox {{ background: transparent; border: none; }}
            QFrame#CardDivider {{ background: {_rgba(fg, 0.08)}; }}
            QFrame#CardHeaderSep {{ background: {_rgba(fg, 0.12)}; }}
            QFrame#CardSurface QLabel#CardTypeIcon {{ background: {_rgba(accent, 0.16)}; border-radius: 10px; }}
            QLabel#CardTitle {{ color: {_rgba(fg, 1.0)}; font-size: 14px; font-weight: 700; }}
            QLabel#CardSubtitle {{ color: {_rgba(fg, 0.55)}; font-size: 11px; }}
            QFrame#CardSurface QLabel#CardFieldLabel {{ color: {_rgba(fg, 0.62)}; font-size: 11px; font-weight: 600; }}
            QFrame#CardSurface QTextEdit, QFrame#CardSurface QPlainTextEdit {{
                background: {_rgba(fg, 0.04)};
                color: {_rgba(fg, 0.95)};
                border: 1px solid {_rgba(fg, 0.10)};
                border-radius: 10px;
                padding: 6px 8px;
                selection-background-color: {_rgba(accent, 0.45)};
            }}
            QFrame#CardSurface QTextEdit:focus, QFrame#CardSurface QPlainTextEdit:focus {{
                border: 1px solid {_rgba(accent, 0.75)};
            }}
            QToolButton#CardAction {{ background: transparent; border: none; border-radius: 8px; }}
            QToolButton#CardAction:hover {{ background: {_rgba(fg, 0.10)}; }}
            QToolButton#CardAction:pressed, QToolButton#CardAction:checked {{ background: {_rgba(accent, 0.20)}; }}
            QSizeGrip {{ background: transparent; }}
            {self.extra_style()}
        """)

    def field_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("CardFieldLabel")
        return lbl

    # ---- olaylar ---------------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._grip is not None:
            self._grip.move(self.card.width() - self._grip.width() - 4, self.card.height() - self._grip.height() - 4)
            self._grip.raise_()

    def eventFilter(self, obj, event):
        if obj is self.header:
            et = event.type()
            if et == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - self.pos()
                return True
            if et == QEvent.MouseMove and self._drag_offset is not None and event.buttons() & Qt.LeftButton:
                self.move(event.globalPosition().toPoint() - self._drag_offset)
                return True
            if et == QEvent.MouseButtonRelease:
                self._drag_offset = None
        return super().eventFilter(obj, event)

    def _animations_enabled(self) -> bool:
        parent = self.parentWidget()
        win = parent.window() if parent is not None else None
        settings = getattr(win, "settings", None) or getattr(self, "settings", None)
        try:
            return bool(settings.get("animations", True)) if settings is not None else True
        except Exception:
            return True

    def showEvent(self, event):
        super().showEvent(event)
        if self._animations_enabled() and self._open_anim is None:
            self.setWindowOpacity(0.0)
            QTimer.singleShot(0, self._start_open_animation)

    def _start_open_animation(self):
        if not self.isVisible():
            self.setWindowOpacity(1.0)
            return
        end_pos = self.pos()
        start_pos = end_pos + QPoint(0, 14)
        self.move(start_pos)
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(200)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        slide = QPropertyAnimation(self, b"pos", self)
        slide.setDuration(200)
        slide.setStartValue(start_pos)
        slide.setEndValue(end_pos)
        slide.setEasingCurve(QEasingCurve.OutCubic)
        group = QParallelAnimationGroup(self)
        group.addAnimation(fade)
        group.addAnimation(slide)
        group.start()
        self._open_anim = group

    def done(self, result: int):
        if self._open_anim is not None:
            self._open_anim.stop()
        self.setWindowOpacity(1.0)
        super().done(result)
