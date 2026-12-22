from __future__ import annotations
from datetime import datetime, timedelta
from PySide6.QtCore import Qt, Signal, QSize, QTimer, QLocale
from PySide6.QtGui import QColor, QIcon, QPainter
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QToolButton, QFrame, QSizePolicy
)
from ..ui.widgets.toggle_switch import ToggleSwitch
from ..i18n import i18n, L
from .card_common import readable_on_window, solid_pixmap, theme_text_color

ACCENT = "#fafafa"
DUE = "#f59e0b"
DANGER = "#ef4444"


def _tr(key: str, fallback: str) -> str:
    try:
        v = i18n.t(key)
    except Exception:
        v = ""
    return v if v and v != key else L(fallback)


def reminder_locale() -> QLocale:
    code = getattr(i18n, "_lang_code", "") or "tr"
    loc = QLocale(code)
    return loc if loc.language() != QLocale.C else QLocale(QLocale.Turkish)


def format_day(dt: datetime, now: datetime | None = None) -> str:
    """Bugün / Yarın / Dün, değilse yerel kısa tarih (21 Eki 2026)."""
    now = now or datetime.now()
    delta = (dt.date() - now.date()).days
    if delta == 0:
        return _tr("reminder.today", "Bugün")
    if delta == 1:
        return _tr("reminder.tomorrow", "Yarın")
    if delta == -1:
        return _tr("reminder.yesterday", "Dün")
    fmt = "d MMM" if dt.year == now.year else "d MMM yyyy"
    return reminder_locale().toString(dt.date(), fmt)


def format_relative(delta: timedelta) -> str:
    """Pozitif süre için '2 sa 15 dk', '3 gün 4 sa' gibi kısa metin."""
    total_min = max(0, int(delta.total_seconds() // 60))
    days, rem = divmod(total_min, 24 * 60)
    hours, minutes = divmod(rem, 60)
    d = _tr("reminder.unit.day", "gün")
    h = _tr("reminder.unit.hour", "sa")
    m = _tr("reminder.unit.minute", "dk")
    if days:
        return f"{days} {d} {hours} {h}" if hours else f"{days} {d}"
    if hours:
        return f"{hours} {h} {minutes} {m}" if minutes else f"{hours} {h}"
    return f"{max(1, minutes)} {m}"


class _Chip(QFrame):
    """İkon + metin içeren küçük bilgi rozeti."""

    def __init__(self, icon_path: str, parent=None):
        super().__init__(parent)
        self.setObjectName("ReminderChip")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._icon_path = icon_path
        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 2, 8, 2)
        lay.setSpacing(5)
        self.icon = QLabel()
        self.icon.setFixedSize(12, 12)
        self.text = QLabel()
        self.text.setObjectName("ReminderChipText")
        lay.addWidget(self.icon)
        lay.addWidget(self.text)

    def set_content(self, text: str, state: str, color):
        color = QColor(color)
        self.text.setText(text)
        self.text.setStyleSheet(f"color: {color.name()};")
        self.icon.setPixmap(solid_pixmap(self._icon_path, color, 12))
        if self.property("state") != state:
            self.setProperty("state", state)
            self.style().unpolish(self)
            self.style().polish(self)


class _ElidedLabel(QLabel):
    """Tek satır; sığmayan metin sonunda … ile kısalır, tamamı ipucunda kalır."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def set_full_text(self, text: str):
        self.setText(" ".join((text or "").split()))
        self.setToolTip(text if len(text or "") > 24 else "")

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        p.setFont(self.font())
        rect = self.contentsRect()
        p.drawText(rect, Qt.AlignVCenter | Qt.AlignLeft,
                   self.fontMetrics().elidedText(self.text(), Qt.ElideRight, rect.width()))


class ReminderWidget(QWidget):
    """Hatırlatma kartı — pano kartlarıyla aynı yumuşak yüzey dili."""

    CARD_H = 82  # 2x6 sayfa varsayılan pencereye kaydırmadan sığar

    on_edit_requested = Signal(int)
    on_delete_requested = Signal(int)
    on_toggle_requested = Signal(int, bool)

    def __init__(self, reminder: dict, parent=None):
        super().__init__(parent)
        self.reminder = dict(reminder) if not isinstance(reminder, dict) else reminder
        self.reminder_id = int(self.reminder.get("id", -1))
        self._state = ""

        self.setObjectName("ReminderCard")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(self.CARD_H)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        main = QHBoxLayout(self)
        main.setContentsMargins(12, 9, 10, 9)
        main.setSpacing(10)

        self.badge = QFrame()
        self.badge.setObjectName("ReminderBadge")
        self.badge.setAttribute(Qt.WA_StyledBackground, True)
        self.badge.setFixedSize(34, 34)
        badge_lay = QHBoxLayout(self.badge)
        badge_lay.setContentsMargins(0, 0, 0, 0)
        self.badge_icon = QLabel()
        self.badge_icon.setAlignment(Qt.AlignCenter)
        badge_lay.addWidget(self.badge_icon)
        main.addWidget(self.badge, 0, Qt.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        text_col.addStretch(1)

        self.lbl_title = _ElidedLabel()
        self.lbl_title.setObjectName("ReminderTitle")
        text_col.addWidget(self.lbl_title)

        self.lbl_description = _ElidedLabel()
        self.lbl_description.setObjectName("ReminderDescription")
        text_col.addWidget(self.lbl_description)

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 2, 0, 0)
        meta.setSpacing(6)
        self.chip_time = _Chip("assets/icons/clock.svg")
        self.chip_repeat = _Chip("assets/icons/repeat.svg")
        meta.addWidget(self.chip_time)
        meta.addWidget(self.chip_repeat)
        meta.addStretch(1)
        text_col.addLayout(meta)
        text_col.addStretch(1)

        main.addLayout(text_col, 1)

        self.btn_edit = self._action_button("ReminderEditBtn", self._tr("reminder.edit", "Düzenle"))
        self.btn_edit.clicked.connect(lambda: self.on_edit_requested.emit(self.reminder_id))
        self.btn_delete = self._action_button("ReminderDeleteBtn", self._tr("reminder.delete", "Sil"))
        self.btn_delete.clicked.connect(lambda: self.on_delete_requested.emit(self.reminder_id))

        self.switch = ToggleSwitch(checked=bool(self.reminder.get("is_active", 1)))
        self.switch.onToggled(self._on_switch_toggled)
        self.switch.setToolTip(self._tr("reminder.active", "Aktif/Pasif"))

        # Dar sütunda metne yer kalsın: anahtar üstte, düğmeler altında
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(2)
        buttons.addWidget(self.btn_edit)
        buttons.addWidget(self.btn_delete)
        actions = QVBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(6)
        actions.addWidget(self.switch, 0, Qt.AlignRight)
        actions.addLayout(buttons)
        main.addLayout(actions)
        main.setAlignment(actions, Qt.AlignVCenter)

        self._update_content()
        i18n.languageChanged.connect(self._update_content)

        self._time_update_timer = QTimer(self)
        self._time_update_timer.timeout.connect(self._update_time_only)
        self._time_update_timer.start(30000)

    def _action_button(self, name: str, tip: str) -> QToolButton:
        btn = QToolButton()
        btn.setObjectName(name)
        btn.setFixedSize(28, 28)
        btn.setIconSize(QSize(16, 16))
        btn.setToolTip(tip)
        btn.setAutoRaise(True)
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    @staticmethod
    def _action_icon(icon_path: str, hover_color) -> QIcon:
        icon = QIcon()
        icon.addPixmap(solid_pixmap(icon_path, theme_text_color(0.3), 16), QIcon.Normal)
        icon.addPixmap(solid_pixmap(icon_path, hover_color, 16), QIcon.Active)
        return icon

    def _tr(self, key: str, fallback: str) -> str:
        return _tr(key, fallback)

    def _is_active(self) -> bool:
        return bool(int(self.reminder.get("is_active", 1) or 0))

    def _update_content(self):
        title = (self.reminder.get("title") or "").strip()
        self.lbl_title.set_full_text(title or self._tr("reminder.no_title", "Başlıksız"))

        description = (self.reminder.get("description") or "").strip()
        self.lbl_description.set_full_text(description)
        self.lbl_description.setVisible(bool(description))
        self.lbl_description.setStyleSheet(f"color: {theme_text_color(0.3).name()};")

        repeat_labels = {
            "daily": self._tr("reminder.repeat.daily", "Günlük"),
            "weekly": self._tr("reminder.repeat.weekly", "Haftalık"),
            "monthly": self._tr("reminder.repeat.monthly", "Aylık"),
        }
        repeat_text = repeat_labels.get(self.reminder.get("repeat_type") or "none", "")
        self.chip_repeat.setVisible(bool(repeat_text))
        if repeat_text:
            self.chip_repeat.set_content(repeat_text, "neutral", theme_text_color(0.35))

        self.btn_edit.setIcon(self._action_icon("assets/icons/edit_reminder.svg", theme_text_color()))
        self.btn_delete.setIcon(self._action_icon("assets/icons/delete_reminder.svg", DANGER))
        self._state = ""
        self._update_time_only()

    def _update_time_only(self):
        raw = self.reminder.get("reminder_time", "") or ""
        try:
            dt = datetime.fromisoformat(raw)
        except Exception:
            self.chip_time.set_content(str(raw), "neutral", theme_text_color(0.35))
            self._apply_state("inactive" if not self._is_active() else "upcoming")
            return

        now = datetime.now()
        when = f"{format_day(dt, now)} {dt.strftime('%H:%M')}"
        self.chip_time.setToolTip(reminder_locale().toString(dt, "d MMMM yyyy dddd, HH:mm"))

        if not self._is_active():
            state, text, color = "inactive", when, theme_text_color(0.45)
        elif dt <= now:
            state, color = "due", DUE
            text = f"{self._tr('reminder.past', 'Geçmiş')} · {when}"
        else:
            state, color = "upcoming", ACCENT
            diff = dt - now
            if diff < timedelta(days=1):
                later = self._tr("reminder.later", "sonra")
                text = f"{when} · {format_relative(diff)} {later}"
            else:
                text = when
        self.chip_time.set_content(text, state, color if state != "upcoming" else theme_text_color(0.25))
        self._apply_state(state)

    def _apply_state(self, state: str):
        if state == self._state:
            return
        self._state = state
        icon_color = {"due": DUE, "upcoming": readable_on_window(ACCENT)}.get(state, theme_text_color(0.45))
        self.badge_icon.setPixmap(solid_pixmap("assets/icons/nav_reminder.svg", icon_color, 18))
        self.lbl_title.setStyleSheet(
            f"color: {theme_text_color(0.45).name()};" if state == "inactive" else ""
        )
        for w in (self, self.badge):
            w.setProperty("state", state)
            w.style().unpolish(w)
            w.style().polish(w)

    def _on_switch_toggled(self, state: bool):
        self.reminder["is_active"] = 1 if state else 0
        self._update_time_only()
        self.on_toggle_requested.emit(self.reminder_id, state)

    def set_active(self, is_active: bool):
        """Dışarıdan aktif durumu güncelle"""
        old = self.switch.blockSignals(True)
        try:
            self.switch.setChecked(is_active)
            self.reminder["is_active"] = 1 if is_active else 0
        finally:
            self.switch.blockSignals(old)
        self._update_time_only()
