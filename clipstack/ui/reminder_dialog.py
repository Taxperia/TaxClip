from __future__ import annotations
from datetime import datetime
from PySide6.QtCore import Qt, QDate, QDateTime, QRectF, QTime, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QTextCharFormat
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QTextEdit, QTimeEdit,
    QComboBox, QPushButton, QLabel, QMenu, QWidgetAction, QCalendarWidget,
    QAbstractSpinBox, QToolButton, QWidget,
)
from ..i18n import i18n, L
from .card_common import solid_icon, solid_pixmap, theme_text_color
from .card_dialog import CardDialog
from .reminder_widget import ACCENT, DUE, format_day, format_relative, reminder_locale


class _DateButton(QPushButton):
    """Seçili tarihi gösteren, tıklanınca takvim açan alan."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ReminderDateButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(36)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.setSpacing(8)
        self.icon = QLabel()
        self.text = QLabel()
        self.chevron = QLabel()
        for w in (self.icon, self.text, self.chevron):
            w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.icon)
        lay.addWidget(self.text, 1)
        lay.addWidget(self.chevron)

    def set_colors(self, fg: QColor, muted: QColor):
        self.text.setStyleSheet(f"color: {fg.name()};")
        self.icon.setPixmap(solid_pixmap("assets/icons/calendar.svg", muted, 16))
        self.chevron.setPixmap(solid_pixmap("assets/icons/chevron_down.svg", muted, 14))

    def set_date(self, date: QDate):
        self.text.setText(reminder_locale().toString(date, "d MMMM yyyy, dddd"))


class _Calendar(QCalendarWidget):
    """Gün hücrelerini temadan bağımsız, palet renkleriyle çizer."""

    def paintCell(self, painter: QPainter, rect, date: QDate):
        selected = date == self.selectedDate()
        today = date == QDate.currentDate()
        usable = (
            date.month() == self.monthShown()
            and self.minimumDate() <= date <= self.maximumDate()
        )
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if selected:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(ACCENT))
            painter.drawRoundedRect(QRectF(rect).adjusted(4, 3, -4, -3), 8, 8)
            color = QColor("#ffffff")
        elif today:
            color = QColor(ACCENT)
        else:
            color = theme_text_color() if usable else theme_text_color(0.62)
        font = painter.font()
        font.setBold(selected or today)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(rect, Qt.AlignCenter, str(date.day()))
        painter.restore()


class ReminderDialog(CardDialog):
    """Hatırlatma ekleme/düzenleme dialog'u"""

    def __init__(self, parent=None, reminder: dict = None):
        super().__init__(parent, icon="bell", size=(470, 560), min_size=(420, 500), resizable=False)
        self.reminder = reminder
        self.is_edit = reminder is not None
        self._original_dt: datetime | None = None
        self._date = QDate.currentDate()

        # Ortak kart tasarımı: başlık ve alt başlık kartın başlık çubuğunda
        root = self.body_layout()
        root.setContentsMargins(20, 16, 20, 18)
        root.setSpacing(0)


        self.txt_title = QLineEdit()
        self.txt_title.setMinimumHeight(36)
        self.lbl_title_field = self._field(root, self.txt_title)

        self.txt_description = QTextEdit()
        self.txt_description.setObjectName("ReminderDescriptionEdit")
        self.txt_description.setAcceptRichText(False)
        self.txt_description.setTabChangesFocus(True)
        self.txt_description.setFixedHeight(76)
        self.lbl_desc_field = self._field(root, self.txt_description)

        self.btn_date = _DateButton()
        self.btn_date.set_colors(*self._input_colors())
        self.btn_date.clicked.connect(self._open_calendar)
        self.time_edit = QTimeEdit()
        self.time_edit.setObjectName("ReminderTimeEdit")
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.time_edit.setAlignment(Qt.AlignCenter)
        self.time_edit.setMinimumHeight(36)
        self.time_edit.setFixedWidth(84)
        self.time_edit.setWrapping(True)
        self.time_edit.timeChanged.connect(self._refresh_hint)
        dt_row = QHBoxLayout()
        dt_row.setSpacing(8)
        dt_row.addWidget(self.btn_date, 1)
        dt_row.addWidget(self.time_edit)
        self.lbl_dt_field = self._field(root, dt_row, bottom=8)

        quick = QHBoxLayout()
        quick.setSpacing(6)
        self._quick_buttons = []
        for key, fallback, hours, days in (
            ("reminder.quick.1h", L("1 saat"), 1, 0),
            ("reminder.quick.3h", L("3 saat"), 3, 0),
            ("reminder.quick.tomorrow", L("Yarın"), 0, 1),
            ("reminder.quick.1week", L("1 hafta"), 0, 7),
        ):
            btn = QPushButton()
            btn.setObjectName("ReminderQuickChip")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda _=False, h=hours, d=days: self._set_quick_time(hours=h, days=d))
            quick.addWidget(btn)
            self._quick_buttons.append((btn, key, fallback, hours, days))
        quick.addStretch(1)
        root.addLayout(quick)
        root.addSpacing(8)

        self.lbl_hint = QLabel()
        self.lbl_hint.setObjectName("ReminderHint")
        root.addWidget(self.lbl_hint)
        root.addSpacing(14)

        self.cmb_repeat = QComboBox()
        self.cmb_repeat.setMinimumHeight(36)
        for value in ("none", "daily", "weekly", "monthly"):
            self.cmb_repeat.addItem("", value)
        self.lbl_repeat_field = self._field(root, self.cmb_repeat, bottom=0)

        root.addSpacing(20)
        root.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self.btn_cancel = QPushButton()
        self.btn_save = QPushButton()
        self.btn_save.setProperty("class", "accent")
        self.btn_save.setDefault(True)
        for b in (self.btn_cancel, self.btn_save):
            b.setMinimumSize(96, 34)
            b.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setAutoDefault(False)
        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_save)
        root.addLayout(buttons)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save.clicked.connect(self._on_save)
        self.txt_title.textChanged.connect(self._refresh_hint)

        self._set_datetime(QDateTime.currentDateTime().addSecs(3600))
        if self.is_edit and reminder:
            self._load_reminder_data()

        self._hint_timer = QTimer(self)
        self._hint_timer.timeout.connect(self._refresh_hint)
        self._hint_timer.start(30000)

        i18n.languageChanged.connect(self._update_texts)
        self._update_texts()
        self.txt_title.setFocus()

    def _tr(self, key: str, fallback: str) -> str:
        try:
            v = i18n.t(key)
        except Exception:
            v = ""
        return v if v and v != key else L(fallback)

    def _field(self, root: QVBoxLayout, content, bottom: int = 14) -> QLabel:
        label = QLabel()
        label.setObjectName("ReminderFieldLabel")
        label.setStyleSheet(f"color: {theme_text_color(0.3).name()};")
        root.addWidget(label)
        root.addSpacing(6)
        if isinstance(content, QWidget):
            root.addWidget(content)
        else:
            root.addLayout(content)
        if bottom:
            root.addSpacing(bottom)
        return label

    def _input_colors(self) -> tuple[QColor, QColor]:
        """Temanın giriş kutusuna verdiği metin rengi ve onun soluk hali."""
        self.txt_title.ensurePolished()
        pal = self.txt_title.palette()
        fg, bg = pal.color(QPalette.Text), pal.color(QPalette.Base)
        muted = QColor(
            (fg.red() + bg.red()) // 2,
            (fg.green() + bg.green()) // 2,
            (fg.blue() + bg.blue()) // 2,
        )
        return fg, muted

    def _label(self, key: str, fallback: str) -> str:
        return self._tr(key, fallback).rstrip(": ").strip()

    def _update_texts(self):
        if self.is_edit:
            title = self._tr("reminder.dialog.edit_title", "Hatırlatmayı Düzenle")
        else:
            title = self._tr("reminder.dialog.new_title", "Yeni Hatırlatma")
        subtitle = self._tr(
            "reminder.dialog.subtitle",
            "Zamanı geldiğinde masaüstünde bildirim gösterilir.",
        )
        self.set_title(title)
        self.set_subtitle(subtitle)
        self.lbl_title_field.setText(self._label("reminder.dialog.title", "Başlık"))
        self.txt_title.setPlaceholderText(self._tr("reminder.dialog.title_placeholder", "Hatırlatma başlığı"))
        self.lbl_desc_field.setText(self._label("reminder.dialog.description", "Açıklama"))
        self.txt_description.setPlaceholderText(self._tr("reminder.dialog.desc_placeholder", "Açıklama (opsiyonel)"))
        self.lbl_dt_field.setText(self._label("reminder.dialog.datetime", "Tarih ve Saat"))
        self.lbl_repeat_field.setText(self._label("reminder.dialog.repeat", "Tekrar"))
        for btn, key, fallback, hours, days in self._quick_buttons:
            text = self._tr(key, fallback)
            btn.setText(f"+{text}" if hours else text)
        repeat_texts = {
            "none": self._tr("reminder.repeat.none", "Tekrar yok"),
            "daily": self._tr("reminder.repeat.daily", "Her gün"),
            "weekly": self._tr("reminder.repeat.weekly", "Her hafta"),
            "monthly": self._tr("reminder.repeat.monthly", "Her ay"),
        }
        for i in range(self.cmb_repeat.count()):
            self.cmb_repeat.setItemText(i, repeat_texts.get(self.cmb_repeat.itemData(i), ""))
        self.btn_cancel.setText(self._tr("common.cancel", "İptal"))
        self.btn_save.setText(self._tr("common.save", "Kaydet"))
        self.btn_date.set_date(self._date)
        self._refresh_hint()

    # --- Tarih / saat -------------------------------------------------

    def _set_datetime(self, qdt: QDateTime):
        self._date = qdt.date()
        self.btn_date.set_date(self._date)
        self.time_edit.setTime(QTime(qdt.time().hour(), qdt.time().minute()))
        self._refresh_hint()

    def _selected_datetime(self) -> datetime:
        t = self.time_edit.time()
        return datetime(self._date.year(), self._date.month(), self._date.day(), t.hour(), t.minute())

    def _set_quick_time(self, hours: int = 0, days: int = 0):
        """Hızlı zaman ayarla"""
        dt = QDateTime.currentDateTime()
        if hours:
            dt = dt.addSecs(hours * 3600)
        if days:
            dt = dt.addDays(days)
            dt.setTime(QTime(9, 0))
        self._set_datetime(dt)

    def _open_calendar(self):
        menu = self._build_calendar_menu()
        menu.exec(self.btn_date.mapToGlobal(self.btn_date.rect().bottomLeft()))

    def _build_calendar_menu(self) -> QMenu:
        menu = QMenu(self)
        cal = _Calendar()
        cal.setObjectName("ReminderCalendar")
        cal.setLocale(reminder_locale())
        cal.setFirstDayOfWeek(Qt.Monday)
        cal.setGridVisible(False)
        cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        cal.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)
        min_date = QDate.currentDate()
        if self._original_dt is not None:
            original = QDate(self._original_dt.year, self._original_dt.month, self._original_dt.day)
            min_date = min(min_date, original)
        cal.setMinimumDate(min_date)
        cal.setSelectedDate(self._date)
        self._style_calendar(cal)

        def picked(date: QDate):
            self._date = date
            self.btn_date.set_date(date)
            self._refresh_hint()
            menu.close()

        cal.clicked.connect(picked)
        cal.activated.connect(picked)
        action = QWidgetAction(menu)
        action.setDefaultWidget(cal)
        menu.addAction(action)
        return menu

    def _style_calendar(self, cal: QCalendarWidget):
        fg = theme_text_color()
        muted = theme_text_color(0.55)
        weekend = QTextCharFormat()
        cal.setWeekdayTextFormat(Qt.Saturday, weekend)
        cal.setWeekdayTextFormat(Qt.Sunday, weekend)
        header = QTextCharFormat()
        header.setForeground(muted)
        header.setBackground(QColor(0, 0, 0, 0))
        header.setFontWeight(QFont.DemiBold)
        cal.setHeaderTextFormat(header)

        cal.setStyleSheet(f"""
            QCalendarWidget {{ background: transparent; }}
            QCalendarWidget QWidget {{ background: transparent; color: {fg.name()}; }}
            QCalendarWidget QToolButton {{
                background: transparent; border: none; border-radius: 6px;
                padding: 4px 8px; font-weight: 600; color: {fg.name()};
            }}
            QCalendarWidget QToolButton:hover {{ background: rgba(148, 163, 184, 0.16); }}
            QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
            QCalendarWidget QSpinBox {{
                background: transparent; border: none; padding: 0 4px;
                font-weight: 600; color: {fg.name()};
            }}
            QCalendarWidget QSpinBox::up-button, QCalendarWidget QSpinBox::down-button {{ width: 0; }}
            QCalendarWidget QAbstractItemView {{
                background: transparent; outline: 0; border: none;
                selection-background-color: {ACCENT}; selection-color: #ffffff;
            }}
        """)
        cal.setMinimumSize(300, 250)
        for name, icon in (("qt_calendar_prevmonth", "chevron_left"), ("qt_calendar_nextmonth", "chevron_right")):
            btn = cal.findChild(QToolButton, name)
            if btn is not None:
                btn.setIcon(solid_icon(f"assets/icons/{icon}.svg", fg, 16))

    def _is_past(self, dt: datetime) -> bool:
        if self._original_dt is not None and dt == self._original_dt.replace(second=0, microsecond=0):
            return False
        return dt <= datetime.now().replace(second=0, microsecond=0)

    def _refresh_hint(self, *_):
        if not hasattr(self, "lbl_hint"):
            return
        dt = self._selected_datetime()
        now = datetime.now()
        when = f"{format_day(dt, now)} {dt.strftime('%H:%M')}"
        if dt <= now:
            if self._is_past(dt):
                text = self._tr("reminder.dialog.past_warning", "Seçilen zaman geçmişte — ileri bir zaman seçin.")
            else:
                text = f"{when} · {self._tr('reminder.past', 'Geçmiş')}"
            self.lbl_hint.setStyleSheet(f"color: {DUE};")
        else:
            later = self._tr("reminder.later", "sonra")
            text = f"{when} · {format_relative(dt - now)} {later}"
            self.lbl_hint.setStyleSheet(f"color: {theme_text_color(0.3).name()};")
        self.lbl_hint.setText(text)
        if hasattr(self, "btn_save"):
            self.btn_save.setEnabled(bool(self.txt_title.text().strip()) and not self._is_past(dt))

    # --- Veri ---------------------------------------------------------

    def _load_reminder_data(self):
        """Mevcut hatırlatma verilerini yükle"""
        self.txt_title.setText(self.reminder.get("title", "") or "")
        self.txt_description.setPlainText(self.reminder.get("description", "") or "")
        try:
            dt = datetime.fromisoformat(self.reminder.get("reminder_time", ""))
            self._original_dt = dt
            self._set_datetime(QDateTime(QDate(dt.year, dt.month, dt.day), QTime(dt.hour, dt.minute)))
        except Exception:
            pass
        idx = self.cmb_repeat.findData(self.reminder.get("repeat_type", "none"))
        if idx >= 0:
            self.cmb_repeat.setCurrentIndex(idx)

    def _on_save(self):
        """Kaydet butonuna basıldı"""
        if not self.txt_title.text().strip():
            self.txt_title.setFocus()
            return
        if self._is_past(self._selected_datetime()):
            return
        self.accept()

    def get_data(self) -> dict:
        """Dialog'dan verileri al"""
        dt = self._selected_datetime()
        if self._original_dt is not None and dt == self._original_dt.replace(second=0, microsecond=0):
            dt = self._original_dt
        return {
            "title": self.txt_title.text().strip(),
            "description": self.txt_description.toPlainText().strip(),
            "reminder_time": dt.isoformat(),
            "repeat_type": self.cmb_repeat.currentData()
        }
