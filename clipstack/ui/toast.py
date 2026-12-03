"""Ana pencerenin altında kısa süre görünen bildirim balonu (toast).

Temanın menü renklerini kullanır, yuvarlak köşeli ve gölgelidir; solda durum
ikonu (onay / çöp kutusu / hata) bulunur. Aşağıdan kayarak gelir, solarak gider.
"""
from __future__ import annotations

import re

from PySide6.QtCore import (
    QEasingCurve, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

# Mesaj başındaki emoji / simgeler (✅ ✓ 🗑️ ❌ ⚠️ …) — yerine çizilmiş ikon kullanılır
_LEADING_SYMBOLS = re.compile(r"^[\s☀-➿\U0001F000-\U0001FAFF️‍✓✔]+")


def _kind_for(text: str, original: str) -> str:
    low = (original or "").lower()
    if any(k in low for k in ("❌", "hata", "başarısız", "error", "failed", "engellendi")):
        return "error"
    if any(k in low for k in ("🗑", "silindi", "deleted", "temizlendi")):
        return "delete"
    return "success"


class Toast(QWidget):
    _PAD = 10       # gölge payı
    _H = 44

    def __init__(self, parent=None):
        # Child widget — ana pencere içinde alt ortada gösterilir.
        super().__init__(parent)
        self.setObjectName("ToastBubble")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._text = ""
        self._kind = "success"
        self._colors = None

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)
        self._anim: QParallelAnimationGroup | None = None

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

        self.resize(300, self._H + 2 * self._PAD)
        self.hide()

    # ---- genel API (eskisiyle aynı) -------------------------------------
    def show_message(self, text: str, ms: int = 1600):
        if self._timer.isActive():
            self._timer.stop()
        original = str(text or "")
        clean = _LEADING_SYMBOLS.sub("", original).strip() or original
        self._text = clean
        self._kind = _kind_for(clean, original)
        self._colors = self._theme_colors()

        fm = QFontMetrics(self._font())
        text_w = min(fm.horizontalAdvance(clean), 380)
        w = text_w + 18 + 26 + 12 + 20 + 2 * self._PAD  # sol boşluk + ikon + aralık + sağ boşluk
        self.resize(max(200, w), self._H + 2 * self._PAD)

        target = self._target_pos()
        if self._anim is not None:
            self._anim.stop()
        animate = self._animations_enabled() and not self.isVisible()
        self.show()
        self.raise_()
        if animate:
            self._run(target + QPoint(0, 14), target, 0.0, 1.0, 220, QEasingCurve.OutCubic)
        else:
            self.move(target)
            self._opacity.setOpacity(1.0)
        self.update()
        self._timer.start(ms)

    def dismiss(self):
        if self._timer.isActive():
            self._timer.stop()
        if self._anim is not None:
            self._anim.stop()
        self.hide()

    # ---- iç ----------------------------------------------------------------
    def _animations_enabled(self) -> bool:
        win = self.window()
        settings = getattr(win, "settings", None)
        try:
            return bool(settings.get("animations", True)) if settings is not None else True
        except Exception:
            return True

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSizeF(max(9.0, f.pointSizeF()))
        f.setWeight(QFont.DemiBold)
        return f

    def _theme_colors(self) -> dict:
        try:
            from .quick_paste_popup import popup_theme, _parse_color

            t = popup_theme()
            menu = t["menu"]
            bg = QColor(t.get("surface_color") or _parse_color(menu.get("background")) or t["bg"])
            bg.setAlpha(255)
            border = _parse_color(menu.get("border") or menu.get("border-top")) or QColor(t["fg"])
            if border.alpha() == 255 and border == t["fg"]:
                border.setAlphaF(0.14)
            return {"bg": bg, "fg": QColor(t["fg"]), "accent": QColor(t["accent"]),
                    "border": border, "light": t["is_light"]}
        except Exception:
            return {"bg": QColor("#111827"), "fg": QColor("#e6edf3"), "accent": QColor("#3b82f6"),
                    "border": QColor(255, 255, 255, 30), "light": False}

    def _target_pos(self) -> QPoint:
        parent = self.parentWidget()
        if parent is None:
            return self.pos()
        x = max(8, (parent.width() - self.width()) // 2)
        y = max(8, parent.height() - self.height() - 56)  # sayfalama çubuğunun üstünde
        return QPoint(x, y)

    def _run(self, start: QPoint, end: QPoint, op_from: float, op_to: float, ms: int, easing, on_done=None):
        group = QParallelAnimationGroup(self)
        if start != end:
            a = QPropertyAnimation(self, b"pos", self)
            a.setStartValue(start)
            a.setEndValue(end)
            a.setDuration(ms)
            a.setEasingCurve(easing)
            group.addAnimation(a)
        o = QPropertyAnimation(self._opacity, b"opacity", self)
        o.setStartValue(op_from)
        o.setEndValue(op_to)
        o.setDuration(ms)
        o.setEasingCurve(easing)
        group.addAnimation(o)
        if on_done:
            group.finished.connect(on_done)
        self._anim = group
        group.start()

    def _fade_out(self):
        if not self.isVisible():
            return
        if not self._animations_enabled():
            self.hide()
            return
        self._run(self.pos(), self.pos() + QPoint(0, 8), self._opacity.opacity(), 0.0, 200,
                  QEasingCurve.InCubic, on_done=self.hide)

    # ---- çizim ----------------------------------------------------------------
    def paintEvent(self, _event):
        c = self._colors or self._theme_colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        card = QRectF(self.rect()).adjusted(self._PAD, self._PAD - 2, -self._PAD, -self._PAD - 2)
        radius = card.height() / 2

        # Yumuşak gölge
        for i, alpha in enumerate((26, 18, 10, 5)):
            shadow = QColor(0, 0, 0, alpha if not c["light"] else alpha // 2)
            r = card.adjusted(-i - 1, -i + 1, i + 1, i + 3)
            p.setPen(Qt.NoPen)
            p.setBrush(shadow)
            p.drawRoundedRect(r, radius + i, radius + i)

        p.setBrush(c["bg"])
        border = QColor(c["border"])
        p.setPen(QPen(border, 1))
        p.drawRoundedRect(card, radius, radius)

        # Durum ikonu
        kind_color = {
            "success": c["accent"],
            "delete": QColor(c["fg"]),
            "error": QColor("#ef4444"),
        }[self._kind]
        cx, cy = card.left() + 18 + 13, card.center().y()
        badge = QColor(kind_color)
        badge.setAlphaF(0.18)
        p.setPen(Qt.NoPen)
        p.setBrush(badge)
        p.drawEllipse(QPointF(cx, cy), 13, 13)
        pen = QPen(kind_color, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if self._kind == "success":
            p.drawLine(QPointF(cx - 5, cy + 0.5), QPointF(cx - 1.5, cy + 4))
            p.drawLine(QPointF(cx - 1.5, cy + 4), QPointF(cx + 5.5, cy - 3.5))
        elif self._kind == "delete":
            path = QPainterPath()
            path.moveTo(cx - 4, cy - 2.5)
            path.lineTo(cx - 3.2, cy + 5)
            path.lineTo(cx + 3.2, cy + 5)
            path.lineTo(cx + 4, cy - 2.5)
            p.drawPath(path)
            p.drawLine(QPointF(cx - 5.5, cy - 4), QPointF(cx + 5.5, cy - 4))
            p.drawLine(QPointF(cx - 1.5, cy - 6), QPointF(cx + 1.5, cy - 6))
        else:
            p.drawLine(QPointF(cx, cy - 5), QPointF(cx, cy + 1))
            p.drawPoint(QPointF(cx, cy + 4.5))

        # Metin
        p.setFont(self._font())
        fg = QColor(c["fg"])
        p.setPen(fg)
        text_rect = QRectF(cx + 13 + 12, card.top(), card.right() - (cx + 13 + 12) - 18, card.height())
        fm = QFontMetrics(self._font())
        text = fm.elidedText(self._text, Qt.ElideRight, int(text_rect.width()))
        p.drawText(text_rect, int(Qt.AlignVCenter | Qt.AlignLeft), text)
        p.end()
