from __future__ import annotations

from pathlib import Path
from typing import Dict

from PySide6.QtCore import Qt, Signal, QUrl, QSize, QTimer, QThread
from PySide6.QtGui import QIcon, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QStackedWidget,
    QWidget,
    QFormLayout,
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QFileDialog,
    QInputDialog,
    QLabel,
    QSpinBox,
    QLineEdit,
    QMessageBox,
    QStyle,
    QFrame,
    QScrollArea,
)

from ..settings import Settings
from ..utils import resource_path, svg_icon
from ..windows_package import PRIVACY_POLICY_URL, is_packaged
from ..i18n import i18n, L
from ..theme_manager import theme_manager
from .widgets.toggle_switch import ToggleSwitch
from .settings_chrome import (
    make_browse_button,
    _plus_icon,
    theme_preview_pixmap,
    more_themes_pixmap,
    ThemeTile,
    _folder_icon,
    build_settings_style,
    settings_palette,
    SettingsCloseButton,
    SettingsNavButton,
    SettingRow,
    modernize_form_layout,
)
from ..sound_player import SoundPlayer, is_sound_backend_available

# Sidebar: (icon name, title i18n key, title fallback, subtitle key, subtitle fallback)
_NAV_META = [
    ("general", "settings.tab.general", "Genel", "settings.page.general.sub", "Kısayollar, dil ve başlangıç tercihleri"),
    ("appearance", "settings.tab.appearance", "Görünüm", "settings.page.appearance.sub", "Tema ve görsel tercihler"),
    ("behavior", "settings.tab.behavior", "Davranış", "settings.page.behavior.sub", "Pano davranışı ve etkileşim"),
    ("security", "settings.tab.security", "Güvenlik", "settings.page.security.sub", "Şifreleme, gizlilik ve veri koruması"),
    ("video", "settings.tab.video", "Video", "settings.page.video.sub", "Ekran kayıt tercihleri"),
    ("reminders", "settings.tab.reminders", "Hatırlatmalar", "settings.page.reminders.sub", "Bildirim ve hatırlatma tercihleri"),
    ("sync", "settings.tab.sync", "Senkronizasyon", "settings.page.sync.sub", "Yedekleme, bulut ve paylaşım"),
    ("tray", "settings.tab.tray", "Sistem Tepsisi", "settings.page.tray.sub", "Tepsi ikonu ve bildirimler"),
    ("about", "settings.tab.about", "Hakkında", "settings.page.about.sub", "Uygulama bilgisi ve güncellemeler"),
]


LANG_MAP: Dict[str, str] = {
    "tr": "Türkçe",
    "en": "English",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "az": "Azərbaycanca",
    "ru": "Русский",
    "ja": "日本語",
    "zh": "中文",
}

THEMES = [
    ("default", "Varsayılan"),
    ("dark", "Koyu"),
    ("graphite", "Grafit"),
    ("black", "Mono"),
    ("light", "Açık"),
    ("purple", "Mor"),
    ("cyberpunk", "Cyberpunk"),
    ("sunset", "Gün Batımı"),
    ("matrix", "Matrix"),
]

# Tema seçimi kartlarla mı (True) yoksa eski açılır listeyle mi (False) yapılsın.
# Kart tasarımı beğenilmezse bunu False yapmak eski hale döndürür.
THEME_PICKER_CARDS = True


class GoogleDriveStatusThread(QThread):
    status_ready = Signal(bool)
    status_failed = Signal(str)

    def run(self):
        try:
            from clipstack.gdrive_sync import GoogleDriveSync

            sync = GoogleDriveSync()
            self.status_ready.emit(sync.is_connected())
        except Exception as exc:
            self.status_failed.emit(str(exc))


class VideoProbeThread(QThread):
    probe_ready = Signal(bool, str, list)
    probe_failed = Signal(str)

    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self._settings = settings

    def run(self):
        try:
            from clipstack.video_recorder import AdvancedVideoRecorder

            recorder = AdvancedVideoRecorder(self._settings)
            available = recorder.is_available()
            encoder_info = recorder.get_encoder_info()
            devices = recorder.list_audio_devices()
            self.probe_ready.emit(available, encoder_info, devices)
        except Exception as exc:
            self.probe_failed.emit(str(exc))


class KeyCaptureLineEdit(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setClearButtonEnabled(True)
        self.refresh_placeholder()
        i18n.languageChanged.connect(self.refresh_placeholder)

    def refresh_placeholder(self):
        self.setPlaceholderText(self._tr("settings.general.hotkey.placeholder", "e.g., ctrl+shift+v"))

    def _tr(self, key: str, fallback: str) -> str:
        try:
            v = i18n.t(key)
        except Exception:
            v = ""
        return v if v and v != key else L(fallback)

    @staticmethod
    def normalize_combo(combo: str) -> str:
        t = (combo or "").strip().lower()
        if not t:
            return ""
        parts = [p.strip() for p in t.split("+") if p.strip()]
        mods = set()
        key = ""
        alias = {
            "control": "ctrl",
            "cmd": "windows",
            "command": "windows",
            "super": "windows",
            "win": "windows",
            "option": "alt",
            "menu": "alt",
        }
        specials = {
            "space": "space", "tab": "tab", "insert": "insert", "delete": "delete",
            "home": "home", "end": "end", "page up": "pgup", "page down": "pgdn",
            "pgup": "pgup", "pgdn": "pgdn",
            "up": "up", "down": "down", "left": "left", "right": "right",
            "escape": "esc", "esc": "esc",
            "return": "enter", "enter": "enter", "backspace": "backspace",
        }
        for p in parts:
            p2 = alias.get(p, p)
            if p2 in ("ctrl", "shift", "alt", "windows"):
                mods.add(p2)
            else:
                if p2.startswith("f") and p2[1:].isdigit():
                    key = p2
                elif p2 in specials:
                    key = specials[p2]
                else:
                    key = p2
        ordered_mods = [m for m in ("ctrl", "shift", "alt", "windows") if m in mods]
        return "+".join(ordered_mods + ([key] if key else []))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta):
            return

        mods = []
        if e.modifiers() & Qt.ControlModifier:
            mods.append("ctrl")
        if e.modifiers() & Qt.ShiftModifier:
            mods.append("shift")
        if e.modifiers() & Qt.AltModifier:
            mods.append("alt")
        if e.modifiers() & Qt.MetaModifier:
            mods.append("windows")

        key_text = QKeySequence(e.key()).toString().strip()
        special_map = {
            "Space": "space", "Tab": "tab", "Insert": "insert", "Delete": "delete",
            "Home": "home", "End": "end", "Page Up": "pgup", "Page Down": "pgdn",
            "Up": "up", "Down": "down", "Left": "left", "Right": "right",
            "Escape": "esc", "Return": "enter", "Enter": "enter", "Backspace": "backspace",
        }
        if key_text in special_map:
            key_part = special_map[key_text]
        elif key_text.upper().startswith("F") and key_text[1:].isdigit():
            key_part = key_text.lower()
        else:
            key_part = key_text.lower() if len(key_text) else ""

        combo = "+".join(mods + ([key_part] if key_part else [])) if mods or key_part else ""
        norm = self.normalize_combo(combo)
        if norm:
            self.setText(norm)


class SettingsDialog(QDialog):
    applied = Signal()

    def __init__(self, settings: Settings, parent=None, storage=None):
        super().__init__(parent)
        # Configure the native window before doing anything that may pump the
        # Windows event queue.  In particular, probing QtMultimedia here used
        # to expose this QDialog briefly with its default title bar.
        self.setObjectName("SettingsDialog")
        self.setWindowTitle("Settings")
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.settings = settings
        self.storage = storage
        self._bulk_deleted = False
        self._dispose_requested = False

        # The multimedia backend is needed only when a custom reminder sound
        # is tested.  Probing it while opening Settings blocks the UI and may
        # create transient native windows on Windows.
        self._sound_tester: SoundPlayer | None = None
        try:
            self.setWindowIcon(svg_icon("assets/icons/gear.svg"))
        except Exception:
            pass
        self.resize(1020, 660)
        self.setMinimumSize(900, 600)
        self._settings_theme_key = str(settings.get("theme", "default") or "default")
        self._settings_palette = settings_palette(self._settings_theme_key)
        self._drag_offset = None

        self.tab_general = QWidget()
        self.tab_appearance = QWidget()
        self.tab_behavior = QWidget()
        self.tab_security = QWidget()
        self.tab_video = QWidget()
        self.tab_reminders = QWidget()
        self.tab_sync = QWidget()
        self.tab_tray = QWidget()
        self.tab_about = QWidget()
        for page in (
            self.tab_general, self.tab_appearance, self.tab_behavior,
            self.tab_security, self.tab_video, self.tab_reminders,
            self.tab_sync, self.tab_tray, self.tab_about,
        ):
            page.setObjectName("SettingsPage")

        self.stack = QStackedWidget(self)
        self.stack.addWidget(self.tab_general)
        self.stack.addWidget(self.tab_appearance)
        self.stack.addWidget(self.tab_behavior)
        self.stack.addWidget(self.tab_security)
        self.stack.addWidget(self.tab_video)
        self.stack.addWidget(self.tab_reminders)
        self.stack.addWidget(self.tab_sync)
        self.stack.addWidget(self.tab_tray)
        self.stack.addWidget(self.tab_about)

        # ---- Shell: header / sidebar / content / footer ----
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.settings_surface = QFrame()
        self.settings_surface.setObjectName("SettingsSurface")
        outer.addWidget(self.settings_surface)

        root = QVBoxLayout(self.settings_surface)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)

        header = QWidget()
        header.setObjectName("SettingsHeader")
        header.setFixedHeight(77)
        self._drag_handle = header
        header_l = QHBoxLayout(header)
        header_l.setContentsMargins(21, 14, 20, 12)
        header_l.setSpacing(8)
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.lbl_settings_title = QLabel("Settings")
        self.lbl_settings_title.setObjectName("SettingsTitle")
        self.lbl_settings_subtitle = QLabel("Clipboard preferences · applies instantly")
        self.lbl_settings_subtitle.setObjectName("SettingsSubtitle")
        title_col.addWidget(self.lbl_settings_title)
        title_col.addWidget(self.lbl_settings_subtitle)
        header_l.addLayout(title_col, 1)
        self.btn_close_x = SettingsCloseButton(self._settings_palette["close"])
        self.btn_close_x.setFixedSize(32, 32)
        self.btn_close_x.clicked.connect(self.reject)
        header_l.addWidget(self.btn_close_x, 0, Qt.AlignTop)
        root.addWidget(header)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("SettingsSidebar")
        sidebar.setFixedWidth(212)
        side_l = QVBoxLayout(sidebar)
        side_l.setContentsMargins(13, 13, 11, 0)
        side_l.setSpacing(0)
        self._nav_buttons: list[SettingsNavButton] = []
        for i, (icon_name, _tk, title_fb, _sk, _sf) in enumerate(_NAV_META):
            btn = SettingsNavButton(
                i,
                icon_name,
                title_fb,
                inactive_color=self._settings_palette["nav"],
                active_color=self._settings_palette["nav_active"],
            )
            btn.activated.connect(self._switch_page)
            side_l.addWidget(btn)
            self._nav_buttons.append(btn)
        side_l.addStretch(1)
        body.addWidget(sidebar)

        divider = QFrame()
        divider.setObjectName("SidebarDivider")
        divider.setFrameShape(QFrame.Shape.NoFrame)
        body.addWidget(divider)

        content = QWidget()
        content.setObjectName("SettingsContent")
        content_l = QVBoxLayout(content)
        content_l.setContentsMargins(28, 24, 4, 0)
        content_l.setSpacing(3)
        self.lbl_page_title = QLabel()
        self.lbl_page_title.setObjectName("PageTitle")
        self.lbl_page_subtitle = QLabel()
        self.lbl_page_subtitle.setObjectName("PageSubtitle")
        self.lbl_page_subtitle.setWordWrap(True)
        content_l.addWidget(self.lbl_page_title)
        content_l.addWidget(self.lbl_page_subtitle)
        content_l.addSpacing(6)
        content_l.addWidget(self.stack, 1)
        body.addWidget(content, 1)
        root.addLayout(body, 1)

        footer_div = QFrame()
        footer_div.setObjectName("FooterDivider")
        footer_div.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(footer_div)

        # Placeholder — footer added after all tabs are built
        self._root_layout = root

        # ---- General page (Haulbase-style rows) ----
        general_scroll = QScrollArea(self.tab_general)
        general_scroll.setWidgetResizable(True)
        general_scroll.setFrameShape(QFrame.Shape.NoFrame)
        general_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        general_inner = QWidget()
        general_inner.setObjectName("SettingsPage")
        form_g = QVBoxLayout(general_inner)
        form_g.setContentsMargins(0, 0, 31, 8)
        form_g.setSpacing(0)
        general_scroll.setWidget(general_inner)
        general_page_l = QVBoxLayout(self.tab_general)
        general_page_l.setContentsMargins(0, 0, 0, 0)
        general_page_l.addWidget(general_scroll)

        self.cmb_lang = QComboBox()
        self.cmb_lang.setMinimumHeight(36)
        self.cmb_lang.setFixedWidth(190)
        for code, label in LANG_MAP.items():
            self.cmb_lang.addItem(label, code)
        self.cmb_lang.setCurrentIndex(max(0, self.cmb_lang.findData(settings.get("language", "tr"))))

        self.tgl_startup = ToggleSwitch(checked=bool(settings.get("launch_at_startup", True)))

        self.txt_hotkey = KeyCaptureLineEdit()
        self.txt_hotkey.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey", "ctrl+shift+v"))))
        self.btn_clear_hk = QPushButton()

        def _hk_control(edit: KeyCaptureLineEdit, btn: QPushButton) -> QWidget:
            w = QWidget()
            lay = QHBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            edit.setFixedWidth(190)
            lay.addWidget(edit)
            btn.hide()
            return w

        self.txt_hotkey_paste = KeyCaptureLineEdit()
        self.txt_hotkey_paste.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_paste_last", ""))))
        self.btn_clear_hk_paste = QPushButton()

        self.txt_hotkey_paste_cycle = KeyCaptureLineEdit()
        self.txt_hotkey_paste_cycle.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_paste_cycle", "ctrl+alt+v"))))
        self.btn_clear_hk_paste_cycle = QPushButton()

        self.txt_hotkey_paste_picker = KeyCaptureLineEdit()
        self.txt_hotkey_paste_picker.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_paste_picker", "alt+shift+v"))))
        self.btn_clear_hk_paste_picker = QPushButton()

        self.spn_quick_paste_count = QSpinBox()
        self.spn_quick_paste_count.setRange(2, 20)
        self.spn_quick_paste_count.setValue(int(settings.get("quick_paste_count", 5) or 5))
        self.spn_quick_paste_count.setFixedWidth(190)

        self.txt_hotkey_quick_note = KeyCaptureLineEdit()
        self.txt_hotkey_quick_note.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_quick_note", ""))))
        self.btn_clear_hk_quick_note = QPushButton()

        self.txt_hotkey_screenshot = KeyCaptureLineEdit()
        self.txt_hotkey_screenshot.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_screenshot", ""))))
        self.btn_clear_hk_screenshot = QPushButton()

        self.txt_hotkey_ocr = KeyCaptureLineEdit()
        self.txt_hotkey_ocr.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_ocr", ""))))
        self.btn_clear_hk_ocr = QPushButton()

        self.txt_hotkey_snip = KeyCaptureLineEdit()
        self.txt_hotkey_snip.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_snip", ""))))
        self.btn_clear_hk_snip = QPushButton()

        try:
            reset_icon = self.style().standardIcon(QStyle.SP_LineEditClearButton)
            for btn in (self.btn_clear_hk, self.btn_clear_hk_paste, self.btn_clear_hk_quick_note, self.btn_clear_hk_screenshot, self.btn_clear_hk_ocr, self.btn_clear_hk_snip):
                btn.setIcon(reset_icon)
                btn.setIconSize(QSize(18, 18))
                btn.setCursor(Qt.PointingHandCursor)
        except Exception:
            pass

        self.lbl_hotkey_help = QLabel()
        self.lbl_hotkey_help.setObjectName("SettingRowDesc")
        self.lbl_hotkey_help.setWordWrap(True)
        self.lbl_hotkey_help.hide()

        self._row_startup = SettingRow(
            self._tr("settings.general.launch_at_startup", "Windows ile başlat"),
            self._tr("settings.general.launch_at_startup.desc", "Windows oturum açıldığında uygulamayı sessizce başlat."),
            self.tgl_startup,
        )
        self._row_lang = SettingRow(
            self._tr("settings.general.language", "Dil"),
            self._tr("settings.general.language.desc", "Arayüz dili. İçerik mümkün olduğunda buna uyar."),
            self.cmb_lang,
        )
        self._row_hotkey = SettingRow(
            self._tr("settings.general.hotkey.label", "Ana kısayol tuşu"),
            self._tr("settings.general.hotkey.desc", "Pencereyi göstermek / gizlemek için kısayol."),
            _hk_control(self.txt_hotkey, self.btn_clear_hk),
        )
        self._row_hotkey_paste = SettingRow(
            self._tr("settings.general.hotkey_paste.label", "Son içeriği yapıştır"),
            self._tr("settings.general.hotkey_paste.desc", "Son kopyalanan içeriği doğrudan yapıştır."),
            _hk_control(self.txt_hotkey_paste, self.btn_clear_hk_paste),
        )
        self._row_hotkey_paste_cycle = SettingRow(
            self._tr("settings.general.hotkey_paste_cycle.label", "Hızlı yapıştır (döngü)"),
            self._tr("settings.general.hotkey_paste_cycle.desc", "Değiştirici tuşları basılı tutup son tuşa tekrar basarak önceki kopyalara geçin; bırakınca yapıştırılır."),
            _hk_control(self.txt_hotkey_paste_cycle, self.btn_clear_hk_paste_cycle),
        )
        self._row_hotkey_paste_picker = SettingRow(
            self._tr("settings.general.hotkey_paste_picker.label", "Yapıştırma menüsü"),
            self._tr("settings.general.hotkey_paste_picker.desc", "İmlecin yanında son kopyaları listeler; yön tuşları, fare veya 1-9 ile seçin."),
            _hk_control(self.txt_hotkey_paste_picker, self.btn_clear_hk_paste_picker),
        )
        self._row_quick_paste_count = SettingRow(
            self._tr("settings.general.quick_paste_count.label", "Hızlı yapıştırmada öğe sayısı"),
            self._tr("settings.general.quick_paste_count.desc", "Döngüde ve menüde gösterilecek son kopya sayısı."),
            self.spn_quick_paste_count,
        )
        self._row_hotkey_quick_note = SettingRow(
            self._tr("settings.general.hotkey_quick_note.label", "Hızlı not al"),
            self._tr("settings.general.hotkey_quick_note.desc", "Hızlı not penceresini aç."),
            _hk_control(self.txt_hotkey_quick_note, self.btn_clear_hk_quick_note),
        )
        self._row_hotkey_screenshot = SettingRow(
            self._tr("settings.general.hotkey_screenshot.label", "Tam ekran görüntüsü al"),
            self._tr("settings.general.hotkey_screenshot.desc", "Ekranın tamamının ekran görüntüsünü al."),
            _hk_control(self.txt_hotkey_screenshot, self.btn_clear_hk_screenshot),
        )
        self._row_hotkey_ocr = SettingRow(
            self._tr("settings.general.hotkey_ocr.label", "Ekran OCR (Yazı tanı)"),
            self._tr("settings.general.hotkey_ocr.desc", "Seçilen bölgedeki yazıyı tanı."),
            _hk_control(self.txt_hotkey_ocr, self.btn_clear_hk_ocr),
        )
        self._row_hotkey_snip = SettingRow(
            self._tr("settings.general.hotkey_snip.label", "Ekran Alıntısı (Lightshot)"),
            self._tr("settings.general.hotkey_snip.desc", "Bölgesel ekran alıntısı aracı."),
            _hk_control(self.txt_hotkey_snip, self.btn_clear_hk_snip),
        )

        form_g.addWidget(self._row_startup)
        form_g.addWidget(self._row_lang)
        form_g.addWidget(self._row_hotkey)
        form_g.addWidget(self._row_hotkey_paste)
        form_g.addWidget(self._row_hotkey_paste_cycle)
        form_g.addWidget(self._row_hotkey_paste_picker)
        form_g.addWidget(self._row_quick_paste_count)
        form_g.addWidget(self._row_hotkey_quick_note)
        form_g.addWidget(self._row_hotkey_screenshot)
        form_g.addWidget(self._row_hotkey_ocr)
        form_g.addWidget(self._row_hotkey_snip)
        form_g.addStretch(1)

        # ---- Appearance ----
        appearance_scroll = QScrollArea(self.tab_appearance)
        appearance_scroll.setWidgetResizable(True)
        appearance_scroll.setFrameShape(QFrame.Shape.NoFrame)
        appearance_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        appearance_content = QWidget()
        appearance_content.setObjectName("SettingsPage")
        appearance_inner = QVBoxLayout(appearance_content)
        appearance_inner.setContentsMargins(0, 0, 31, 8)
        appearance_inner.setSpacing(0)
        appearance_scroll.setWidget(appearance_content)
        appearance_page_l = QVBoxLayout(self.tab_appearance)
        appearance_page_l.setContentsMargins(0, 0, 0, 0)
        appearance_page_l.addWidget(appearance_scroll)
        self.cmb_theme = QComboBox()
        self.cmb_theme.setMinimumWidth(180)
        for key, label in THEMES:
            self.cmb_theme.addItem(L(label), key)
        from ..theme_presets import EXTRA_THEMES
        for preset in EXTRA_THEMES:
            self.cmb_theme.addItem(L(preset.name), preset.key)
        self.cmb_theme.setCurrentIndex(max(0, self.cmb_theme.findData(settings.get("theme", "default"))))
        self.tgl_animations = ToggleSwitch(checked=bool(settings.get("animations", True)))
        self._row_theme = SettingRow(
            self._tr("settings.appearance.theme", "Tema"),
            self._tr("settings.appearance.theme.desc", "Uygulama renk teması."),
            self.cmb_theme,
        )
        self._row_animations = SettingRow(
            self._tr("settings.appearance.animations", "Animasyonları etkinleştir"),
            self._tr("settings.appearance.animations.desc", "Geçiş ve mikro animasyonları göster."),
            self.tgl_animations,
        )
        # Yazı tipi
        self.cmb_font = QComboBox()
        self.cmb_font.setMinimumWidth(220)
        self.cmb_font.setMaxVisibleItems(16)
        self._populate_font_combo(str(settings.get("ui_font_family", "") or ""))
        self._row_font = SettingRow(
            self._tr("settings.appearance.font", "Yazı tipi"),
            self._tr("settings.appearance.font.desc", "Arayüzde kullanılacak yazı tipi. Ayarlar kapanınca uygulanır."),
            self.cmb_font,
        )

        if THEME_PICKER_CARDS:
            # Açılır liste görünmez veri deposu olur; seçim kartlarla yapılır
            self.cmb_theme.hide()
            self.cmb_theme.setParent(self.tab_appearance)  # sahipsiz kalıp pencere olarak açılmasın
            self.cmb_theme.hide()
            self._row_theme.set_texts(
                self._tr("settings.appearance.theme", "Tema"),
                self._tr("settings.appearance.theme.desc", "Uygulama renk teması."),
            )
            self._row_theme.divider.hide()
            appearance_inner.addWidget(self._row_theme)
            appearance_inner.addWidget(self._build_theme_grid())
            theme_div = QFrame()
            theme_div.setObjectName("SettingRowDivider")
            appearance_inner.addWidget(theme_div)
        else:
            appearance_inner.addWidget(self._row_theme)
        appearance_inner.addWidget(self._row_font)
        appearance_inner.addWidget(self._row_animations)

        # Toplu silme
        self.btn_bulk_delete = QPushButton(L("Toplu silme…"))
        self.btn_bulk_delete.setObjectName("SecurityActionButton")
        self.btn_bulk_delete.setFixedHeight(30)
        self.btn_bulk_delete.setMaximumWidth(108)
        self.btn_bulk_delete.clicked.connect(self._open_bulk_delete)
        self._row_bulk_delete = SettingRow(
            L("Silme işlemleri"),
            L("Pano, not ve diğer verileri toplu olarak temizle."),
            self.btn_bulk_delete,
        )
        appearance_inner.addWidget(self._row_bulk_delete)
        appearance_inner.addStretch(1)

        # ---- Behavior ----
        behavior_inner = QVBoxLayout(self.tab_behavior)
        behavior_inner.setContentsMargins(0, 0, 31, 8)
        behavior_inner.setSpacing(0)
        self.tgl_hide_after_copy = ToggleSwitch(checked=bool(settings.get("hide_after_copy", False)))
        self.tgl_stay_on_top = ToggleSwitch(checked=bool(settings.get("stay_on_top", False)))
        self.spn_max_items = QSpinBox()
        self.spn_max_items.setRange(100, 5000)
        self.spn_max_items.setValue(int(settings.get("max_items", 1000)))
        self.spn_max_items.setMinimumWidth(120)
        self.spn_dedupe_ms = QSpinBox()
        self.spn_dedupe_ms.setRange(0, 10000)
        self.spn_dedupe_ms.setValue(int(settings.get("dedupe_window_ms", 1200)))
        self.spn_dedupe_ms.setMinimumWidth(120)
        self.tgl_confirm_delete = ToggleSwitch(checked=bool(settings.get("confirm_delete", True)))
        self.tgl_toast = ToggleSwitch(checked=bool(settings.get("show_toast", True)))

        behavior_inner.addWidget(SettingRow(
            self._tr("settings.behavior.hide_after_copy", "Kopyalama sonrası gizle"),
            L("Öğe panoya kopyalandığında pencereyi gizle."),
            self.tgl_hide_after_copy,
        ))
        behavior_inner.addWidget(SettingRow(
            self._tr("settings.behavior.stay_on_top", "Pencereyi üstte tut"),
            L("Ana pencereyi diğer pencerelerin üstünde tut."),
            self.tgl_stay_on_top,
        ))
        behavior_inner.addWidget(SettingRow(
            self._tr("settings.behavior.max_items", "Maksimum öğe sayısı"),
            L("Geçmişte tutulacak maksimum kopya sayısı."),
            self.spn_max_items,
        ))
        behavior_inner.addWidget(SettingRow(
            self._tr("settings.behavior.dedupe_ms", "Tekrar engelleme süresi (ms)"),
            L("Aynı içeriğin yeniden kaydedilmesini engelleyen süre."),
            self.spn_dedupe_ms,
        ))
        behavior_inner.addWidget(SettingRow(
            self._tr("settings.behavior.confirm_delete", "Silmeden önce onayla"),
            L("Öğeleri silmeden önce onay iste."),
            self.tgl_confirm_delete,
        ))
        behavior_inner.addWidget(SettingRow(
            self._tr("settings.behavior.show_toast", "Uygulama içi bildirimleri göster"),
            L("Kısa toast bildirimlerini göster."),
            self.tgl_toast,
        ))
        behavior_inner.addStretch(1)

        # ---- Security (same descriptive row system as General) ----
        security_scroll = QScrollArea(self.tab_security)
        security_scroll.setWidgetResizable(True)
        security_scroll.setFrameShape(QFrame.Shape.NoFrame)
        security_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        security_content = QWidget()
        security_content.setObjectName("SettingsPage")
        form_s = QVBoxLayout(security_content)
        form_s.setContentsMargins(0, 0, 31, 8)
        form_s.setSpacing(0)
        security_scroll.setWidget(security_content)
        
        security_layout = QVBoxLayout(self.tab_security)
        security_layout.setContentsMargins(0, 0, 0, 0)
        security_layout.addWidget(security_scroll)

        def _security_section(text: str) -> QLabel:
            label = QLabel(text)
            label.setObjectName("SettingsSectionTitle")
            return label

        def _inline_controls(*controls: QWidget) -> QWidget:
            wrapper = QWidget()
            layout = QHBoxLayout(wrapper)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(7)
            for control in controls:
                layout.addWidget(control)
            return wrapper

        self.tgl_encrypt = ToggleSwitch(checked=bool(settings.get("encrypt_data", False)))
        form_s.addWidget(SettingRow(
            L("Panoyu ve notları şifrele"),
            L("Kaydedilen pano öğelerini ve notları AES-256 ile korur."),
            self.tgl_encrypt,
        ))

        # Google Authenticator (TOTP)
        form_s.addWidget(_security_section("Google Authenticator"))

        self.btn_totp_setup = QPushButton(L("2FA kur"))
        self.btn_totp_setup.clicked.connect(self._setup_totp)

        self.btn_totp_remove = QPushButton(L("2FA'yı kaldır"))
        self.btn_totp_remove.clicked.connect(self._remove_totp)
        self.btn_totp_remove.hide()

        self.btn_totp_test = QPushButton(L("Test et"))
        self.btn_totp_test.clicked.connect(self._test_totp)
        self.btn_totp_test.hide()

        for button in (self.btn_totp_setup, self.btn_totp_remove, self.btn_totp_test):
            button.setObjectName("SecurityActionButton")
            button.setFixedHeight(30)
            button.setMaximumWidth(108)

        form_s.addWidget(SettingRow(
            L("İki faktörlü doğrulama"),
            L("Kurulum, kaldırma ve doğrulama testini buradan yönet."),
            _inline_controls(self.btn_totp_setup, self.btn_totp_remove, self.btn_totp_test),
        ))

        # TOTP seçenekleri
        self.tgl_totp_on_startup = ToggleSwitch(checked=bool(settings.get("totp_on_startup", False)))
        self.tgl_totp_on_startup.setEnabled(False)
        form_s.addWidget(SettingRow(
            L("Uygulama açılışında kod iste"),
            L("TaxClip açılırken altı haneli doğrulama kodunu sorar."),
            self.tgl_totp_on_startup,
        ))

        self.tgl_totp_hourly_lock = ToggleSwitch(checked=bool(settings.get("totp_hourly_lock", False)))
        self.tgl_totp_hourly_lock.setEnabled(False)
        form_s.addWidget(SettingRow(
            L("Her saat başı kod iste"),
            L("Uygulama açıkken doğrulamayı saatlik olarak yeniler."),
            self.tgl_totp_hourly_lock,
        ))

        self.tgl_totp_for_sensitive = ToggleSwitch(checked=bool(settings.get("totp_for_sensitive", True)))
        self.tgl_totp_for_sensitive.setEnabled(False)
        form_s.addWidget(SettingRow(
            L("Hassas veriler için kod iste"),
            L("Maskelenmiş hassas içeriği açmadan önce doğrulama ister."),
            self.tgl_totp_for_sensitive,
        ))

        # TOTP durumunu kontrol et (defer)
        # self._check_totp_status() will be called in showEvent

        # Hassas Veri Koruması
        form_s.addWidget(_security_section(L("Hassas veri koruması")))

        self.tgl_sensitive_detection = ToggleSwitch(checked=bool(settings.get("sensitive_data_detection", True)))
        form_s.addWidget(SettingRow(
            L("Hassas veri algılama"),
            L("Parola, kart, kimlik ve benzeri içerikleri otomatik olarak tanır."),
            self.tgl_sensitive_detection,
        ))

        self.tgl_mask_credit_cards = ToggleSwitch(checked=bool(settings.get("mask_credit_cards", True)))
        form_s.addWidget(SettingRow(
            L("Kredi kartlarını maskele"),
            L("Kart numaralarının yalnızca güvenli bölümünü gösterir."),
            self.tgl_mask_credit_cards,
        ))

        self.tgl_mask_passwords = ToggleSwitch(checked=bool(settings.get("mask_passwords", True)))
        form_s.addWidget(SettingRow(
            L("Şifreleri maskele"),
            L("Parola olarak algılanan metinleri kartlarda gizler."),
            self.tgl_mask_passwords,
        ))

        self.tgl_mask_api_keys = ToggleSwitch(checked=bool(settings.get("mask_api_keys", True)))
        form_s.addWidget(SettingRow(
            L("API anahtarlarını maskele"),
            L("Erişim anahtarlarının ekranda açıkça görünmesini engeller."),
            self.tgl_mask_api_keys,
        ))

        self.tgl_mask_emails = ToggleSwitch(checked=bool(settings.get("mask_emails", False)))
        form_s.addWidget(SettingRow(
            L("E-posta adreslerini maskele"),
            L("Algılanan e-posta adreslerinin bir bölümünü gizler."),
            self.tgl_mask_emails,
        ))

        self.tgl_mask_phones = ToggleSwitch(checked=bool(settings.get("mask_phones", False)))
        form_s.addWidget(SettingRow(
            L("Telefon numaralarını maskele"),
            L("Algılanan telefon numaralarının bir bölümünü gizler."),
            self.tgl_mask_phones,
        ))

        self.tgl_mask_tc_ids = ToggleSwitch(checked=bool(settings.get("mask_tc_ids", True)))
        form_s.addWidget(SettingRow(
            L("T.C. kimlik numaralarını maskele"),
            L("On bir haneli kimlik numaralarını kartlarda gizler."),
            self.tgl_mask_tc_ids,
        ))

        self.tgl_mask_ibans = ToggleSwitch(checked=bool(settings.get("mask_ibans", True)))
        form_s.addWidget(SettingRow(
            L("IBAN numaralarını maskele"),
            L("Banka hesap numaralarının açıkça görünmesini engeller."),
            self.tgl_mask_ibans,
        ))

        self.tgl_block_sensitive = ToggleSwitch(checked=bool(settings.get("block_sensitive_data", False)))
        form_s.addWidget(SettingRow(
            L("Hassas veriyi hiç kaydetme"),
            L("Algılanan hassas içeriği pano geçmişine eklemez."),
            self.tgl_block_sensitive,
        ))

        self.cmb_auto_clear = QComboBox()
        self.cmb_auto_clear.addItem(L("Kapalı"), 0)
        self.cmb_auto_clear.addItem(L("15 saniye"), 15)
        self.cmb_auto_clear.addItem(L("30 saniye"), 30)
        self.cmb_auto_clear.addItem(L("60 saniye"), 60)
        cur_clear = int(settings.get("auto_clear_clipboard_seconds", 30) or 0)
        idx_clear = self.cmb_auto_clear.findData(cur_clear)
        self.cmb_auto_clear.setCurrentIndex(idx_clear if idx_clear >= 0 else 2)
        self.cmb_auto_clear.setFixedWidth(190)
        form_s.addWidget(SettingRow(
            L("Hassas veriyi panodan temizle"),
            L("Hassas metni seçilen süre sonunda Windows panosundan kaldırır."),
            self.cmb_auto_clear,
        ))

        self.tgl_exclude_apps = ToggleSwitch(checked=bool(settings.get("exclude_apps_enabled", True)))
        form_s.addWidget(SettingRow(
            L("Hariç tutulan uygulamaları atla"),
            L("Belirtilen uygulamalardan kopyalanan içeriği geçmişe almaz."),
            self.tgl_exclude_apps,
        ))
        self.txt_excluded_apps = QLineEdit(str(settings.get("excluded_apps", "")))
        self.txt_excluded_apps.setPlaceholderText("keepass.exe,1password.exe,...")
        self.txt_excluded_apps.setFixedWidth(260)
        form_s.addWidget(SettingRow(
            L("Hariç tutulan uygulamalar"),
            L("Uygulama dosya adlarını virgülle ayırarak yaz."),
            self.txt_excluded_apps,
        ))

        form_s.addWidget(_security_section(L("Uygulama kilidi")))
        self.tgl_windows_hello = ToggleSwitch(checked=bool(settings.get("windows_hello_enabled", False)))
        self.tgl_windows_hello.setChecked(False)
        self.tgl_windows_hello.setEnabled(False)
        form_s.addWidget(SettingRow(
            L("Windows Hello / biyometrik kilit"),
            L("Bu özellik mevcut sürümde geçici olarak kullanılamıyor."),
            self.tgl_windows_hello,
        ))
        self.tgl_bio_startup = ToggleSwitch(checked=bool(settings.get("biometric_lock_on_startup", False)))
        self.tgl_bio_startup.setChecked(False)
        self.tgl_bio_startup.setEnabled(False)
        form_s.addWidget(SettingRow(
            L("Başlangıçta kilitle"),
            L("Uygulama açılırken Windows Hello doğrulaması ister."),
            self.tgl_bio_startup,
        ))
        self.spn_bio_timeout = QSpinBox()
        self.spn_bio_timeout.setObjectName("SecurityTimeoutSpin")
        self.spn_bio_timeout.setRange(0, 240)
        self.spn_bio_timeout.setSuffix(L(" dk (0=kapalı)"))
        self.spn_bio_timeout.setValue(int(settings.get("biometric_lock_timeout", 0) or 0))
        self.spn_bio_timeout.setFixedWidth(190)
        form_s.addWidget(SettingRow(
            L("Hareketsizlikte kilitle"),
            L("Seçilen süre boyunca işlem yapılmazsa uygulamayı kilitler. 2FA veya veri şifrelemesi açık olmalı."),
            self.spn_bio_timeout,
        ))

        form_s.addWidget(_security_section(L("Saklama ve temizleme")))
        self.tgl_auto_delete = ToggleSwitch(checked=bool(settings.get("auto_delete_enabled", False)))
        self.cmb_auto_delete = QComboBox()
        for d in [7, 10, 14, 30, 60, 90, 120, 180, 365]:
            self.cmb_auto_delete.addItem(L('{0} gün').format(d), d)
        self.cmb_auto_delete.setCurrentIndex([7, 10, 14, 30, 60, 90, 120, 180, 365].index(settings.get("auto_delete_days", 7)))
        self.cmb_auto_delete.setEnabled(self.tgl_auto_delete.isChecked())
        self.cmb_auto_delete.setFixedWidth(190)
        form_s.addWidget(SettingRow(
            L("Otomatik silme"),
            L("Belirlenen süreden eski pano öğelerini otomatik temizler."),
            self.tgl_auto_delete,
        ))
        form_s.addWidget(SettingRow(
            L("Silme süresi"),
            L("Bir öğenin geçmişte en fazla ne kadar tutulacağını seç."),
            self.cmb_auto_delete,
        ))

        self.tgl_keep_fav = ToggleSwitch(checked=bool(settings.get("auto_delete_keep_fav", True)))
        form_s.addWidget(SettingRow(
            L("Favorileri koru"),
            L("Otomatik temizlik sırasında favori öğeleri saklar."),
            self.tgl_keep_fav,
        ))

        # Resimleri harici klasöre kaydetme
        self.tgl_save_images_externally = ToggleSwitch(checked=bool(settings.get("save_images_externally", False)))
        form_s.addWidget(SettingRow(
            L("Resimleri ayrı klasöre kaydet"),
            L("Pano resimlerini veritabanı yerine seçilen klasörde tutar."),
            self.tgl_save_images_externally,
        ))

        self.txt_external_images_path = QLineEdit()
        self.txt_external_images_path.setText(settings.get("external_images_path", ""))
        self.txt_external_images_path.setEnabled(self.tgl_save_images_externally.isChecked())
        self.txt_external_images_path.setFixedWidth(220)
        self.btn_browse_images_path = make_browse_button(L("Klasör seç"))
        self.btn_browse_images_path.setEnabled(self.tgl_save_images_externally.isChecked())
        self.btn_browse_images_path.clicked.connect(self._browse_images_folder)
        form_s.addWidget(SettingRow(
            L("Resim klasörü"),
            L("Harici saklama için kullanılacak klasörü seç."),
            _inline_controls(self.txt_external_images_path, self.btn_browse_images_path),
        ))

        self.lbl_images_warning = QLabel(L("⚠️ Bu ayar açıksa resimler şifrelenmeyecek ve klasöre doğrudan kaydedilecektir."))
        self.lbl_images_warning.setWordWrap(True)
        self.lbl_images_warning.setObjectName("SettingsInfoText")
        self.lbl_images_warning.setVisible(self.tgl_save_images_externally.isChecked())
        form_s.addWidget(self.lbl_images_warning)

        # OCR (Optik Karakter Tanıma) Ayarları
        form_s.addWidget(_security_section(L("OCR (Optik Karakter Tanıma)")))

        self.tgl_ocr = ToggleSwitch(checked=bool(settings.get("ocr_enabled", False)))
        form_s.addWidget(SettingRow(
            L("Resimlerdeki yazıları tanı"),
            L("Pano resimlerindeki metni arama için otomatik olarak çıkarır."),
            self.tgl_ocr,
        ))

        self.cmb_ocr_language = QComboBox()
        self.cmb_ocr_language.addItem(L("Türkçe + İngilizce"), "tur+eng")
        self.cmb_ocr_language.addItem(L("Sadece Türkçe"), "tur")
        self.cmb_ocr_language.addItem(L("Sadece İngilizce"), "eng")
        self.cmb_ocr_language.addItem(L("Tüm Diller"), "")
        ocr_lang = settings.get("ocr_language", "tur+eng")
        idx = self.cmb_ocr_language.findData(ocr_lang)
        if idx >= 0:
            self.cmb_ocr_language.setCurrentIndex(idx)
        self.cmb_ocr_language.setEnabled(self.tgl_ocr.isChecked())
        self.cmb_ocr_language.setFixedWidth(190)
        form_s.addWidget(SettingRow(
            L("OCR dili"),
            L("Metin tanımada kullanılacak dili veya dil grubunu seç."),
            self.cmb_ocr_language,
        ))

        self.txt_tesseract_path = QLineEdit()
        self.txt_tesseract_path.setText(settings.get("tesseract_path", ""))
        self.txt_tesseract_path.setPlaceholderText(L("Boş bırakılırsa otomatik bulunur"))
        self.txt_tesseract_path.setEnabled(self.tgl_ocr.isChecked())
        self.txt_tesseract_path.setFixedWidth(220)
        self.btn_browse_tesseract = make_browse_button(L("Dosya seç"))
        self.btn_browse_tesseract.setEnabled(self.tgl_ocr.isChecked())
        self.btn_browse_tesseract.clicked.connect(self._browse_tesseract_path)
        form_s.addWidget(SettingRow(
            L("Tesseract yolu"),
            L("Tesseract otomatik bulunamazsa uygulama dosyasını seç."),
            _inline_controls(self.txt_tesseract_path, self.btn_browse_tesseract),
        ))

        self.lbl_ocr_info = QLabel(L("ℹ️ Tesseract OCR kurulu değilse <a href='https://github.com/UB-Mannheim/tesseract/wiki'>buradan</a> indirebilirsiniz."))
        self.lbl_ocr_info.setWordWrap(True)
        self.lbl_ocr_info.setOpenExternalLinks(True)
        self.lbl_ocr_info.setObjectName("SettingsInfoText")
        self.lbl_ocr_info.setVisible(self.tgl_ocr.isChecked())
        form_s.addWidget(self.lbl_ocr_info)
        form_s.addStretch(1)

        def _on_auto_delete_toggle(val):
            self.cmb_auto_delete.setEnabled(val)
        self.tgl_auto_delete.onToggled(_on_auto_delete_toggle)
        
        def _on_ocr_toggle(val):
            self.cmb_ocr_language.setEnabled(val)
            self.txt_tesseract_path.setEnabled(val)
            self.btn_browse_tesseract.setEnabled(val)
            self.lbl_ocr_info.setVisible(val)
        self.tgl_ocr.onToggled(_on_ocr_toggle)

        def _on_save_images_externally_toggle(val):
            self.txt_external_images_path.setEnabled(val)
            self.btn_browse_images_path.setEnabled(val)
            self.lbl_images_warning.setVisible(val)
        self.tgl_save_images_externally.onToggled(_on_save_images_externally_toggle)

        # Video Tab with scroll
        scroll_video = QScrollArea()
        scroll_video.setWidgetResizable(True)
        scroll_video.setFrameShape(QFrame.Shape.NoFrame)
        
        video_content = QWidget()
        video_content.setObjectName("SettingsPage")
        form_v = QFormLayout(video_content)
        form_v.setContentsMargins(0, 8, 31, 8)
        form_v.setSpacing(14)
        
        # Video Kalitesi
        video_header = QLabel(L("<b>📹 Video Kayıt Ayarları</b>"))
        form_v.addRow(video_header)
        
        # FFmpeg durum bilgisi (lazy - defer to after dialog shows)
        self._ffmpeg_status_label = QLabel(L("⏳ FFmpeg kontrol ediliyor..."))
        self._ffmpeg_status_label.setStyleSheet("color: #888; padding: 6px;")
        form_v.addRow(self._ffmpeg_status_label)
        self._form_v = form_v  # keep ref for later
        
        # Kaydetme yolu
        save_path_layout = QHBoxLayout()
        self.txt_video_save_path = QLineEdit()
        default_path = str(Path.home() / "Videos" / "ClipStack")
        self.txt_video_save_path.setText(settings.get("video_save_path", default_path))
        self.txt_video_save_path.setReadOnly(True)
        save_path_layout.addWidget(self.txt_video_save_path)
        
        self.btn_browse_video_path = make_browse_button(L("Kaydetme klasörünü seç"))
        self.btn_browse_video_path.clicked.connect(self._browse_video_save_path)
        save_path_layout.addWidget(self.btn_browse_video_path)
        
        form_v.addRow(L("Kaydetme Yolu:"), save_path_layout)
        
        self.cmb_video_quality = QComboBox()
        self.cmb_video_quality.addItem("🎬 4K (3840x2160)", "4K")
        self.cmb_video_quality.addItem("📺 1440p (2K)", "1440p")
        self.cmb_video_quality.addItem("✨ 1080p (Full HD)", "1080p")
        self.cmb_video_quality.addItem("📹 720p (HD)", "720p")
        self.cmb_video_quality.addItem("📱 480p (SD)", "480p")
        video_quality = settings.get("video_quality", "1080p")
        idx = self.cmb_video_quality.findData(video_quality)
        if idx >= 0:
            self.cmb_video_quality.setCurrentIndex(idx)
        form_v.addRow(L("Çözünürlük:"), self.cmb_video_quality)
        
        # FPS - FFmpeg GPU ile 60 FPS destekleniyor
        self.cmb_video_fps = QComboBox()
        self.cmb_video_fps.addItem(L("📹 30 FPS (Standart)"), 30)
        self.cmb_video_fps.addItem(L("🎮 60 FPS (Akıcı)"), 60)
        self.cmb_video_fps.addItem(L("🐌 15 FPS (Düşük)"), 15)
        video_fps = settings.get("video_fps", 30)
        idx_fps = self.cmb_video_fps.findData(video_fps)
        if idx_fps >= 0:
            self.cmb_video_fps.setCurrentIndex(idx_fps)
        else:
            self.cmb_video_fps.setCurrentIndex(0)  # 30 FPS varsayılan
        form_v.addRow(L("Kare Hızı (FPS):"), self.cmb_video_fps)
        
        # Bitrate - GPU encoder için daha yüksek değerler
        self.spn_video_bitrate = QSpinBox()
        self.spn_video_bitrate.setRange(1000, 50000)
        self.spn_video_bitrate.setValue(int(settings.get("video_bitrate", 8000)))
        self.spn_video_bitrate.setSuffix(" kbps")
        self.spn_video_bitrate.setSingleStep(1000)
        form_v.addRow(L("Bit Hızı:"), self.spn_video_bitrate)
        
        # Mikrofon
        form_v.addRow(QLabel(""))
        mic_header = QLabel(L("<b>🎤 Mikrofon Ayarları</b>"))
        form_v.addRow(mic_header)
        
        self.tgl_record_mic = ToggleSwitch(checked=bool(settings.get("video_record_mic", False)))
        form_v.addRow(L("Mikrofon kaydet:"), self.tgl_record_mic)
        
        self.cmb_microphone = QComboBox()
        self.cmb_microphone.addItem(L("Varsayılan Mikrofon"), "default")
        mic_device = settings.get("video_microphone", "default")
        idx = self.cmb_microphone.findData(mic_device)
        if idx >= 0:
            self.cmb_microphone.setCurrentIndex(idx)
        self.cmb_microphone.setEnabled(self.tgl_record_mic.isChecked())
        form_v.addRow(L("Mikrofon:"), self.cmb_microphone)
        
        # Hotkeys
        form_v.addRow(QLabel(""))
        hotkey_header = QLabel(L("<b>⌨️ Kısayol Tuşları</b>"))
        form_v.addRow(hotkey_header)
        
        self.txt_hotkey_video_record = KeyCaptureLineEdit()
        self.txt_hotkey_video_record.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_video_record", ""))))
        self.btn_clear_hk_video_record = QPushButton()
        self.btn_clear_hk_video_record.setObjectName("ClearIconButton")
        self.btn_clear_hk_video_record.setFixedSize(30, 30)
        self.btn_clear_hk_video_record.setToolTip(L("Temizle"))
        try:
            reset_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_LineEditClearButton)
            self.btn_clear_hk_video_record.setIcon(reset_icon)
            self.btn_clear_hk_video_record.setIconSize(QSize(18, 18))
            self.btn_clear_hk_video_record.setCursor(Qt.CursorShape.PointingHandCursor)
        except Exception:
            pass
        hk_video_record_row = QHBoxLayout()
        hk_video_record_row.addWidget(self.txt_hotkey_video_record, 1)
        hk_video_record_row.addWidget(self.btn_clear_hk_video_record)
        form_v.addRow(L("Kayıt Başlat/Durdur:"), hk_video_record_row)
        
        self.txt_hotkey_instant_replay = KeyCaptureLineEdit()
        self.txt_hotkey_instant_replay.setText(KeyCaptureLineEdit.normalize_combo(str(settings.get("hotkey_instant_replay", ""))))
        self.btn_clear_hk_instant_replay = QPushButton()
        self.btn_clear_hk_instant_replay.setObjectName("ClearIconButton")
        self.btn_clear_hk_instant_replay.setFixedSize(30, 30)
        self.btn_clear_hk_instant_replay.setToolTip(L("Temizle"))
        try:
            reset_icon2 = self.style().standardIcon(QStyle.StandardPixmap.SP_LineEditClearButton)
            self.btn_clear_hk_instant_replay.setIcon(reset_icon2)
            self.btn_clear_hk_instant_replay.setIconSize(QSize(18, 18))
            self.btn_clear_hk_instant_replay.setCursor(Qt.CursorShape.PointingHandCursor)
        except Exception:
            pass
        hk_instant_replay_row = QHBoxLayout()
        hk_instant_replay_row.addWidget(self.txt_hotkey_instant_replay, 1)
        hk_instant_replay_row.addWidget(self.btn_clear_hk_instant_replay)
        form_v.addRow(L("Instant Replay Kaydet:"), hk_instant_replay_row)
        
        # Instant Replay
        form_v.addRow(QLabel(""))
        instant_header = QLabel("<b>⏪ Instant Replay</b>")
        form_v.addRow(instant_header)
        
        self.spn_replay_buffer = QSpinBox()
        self.spn_replay_buffer.setRange(15, 300)
        self.spn_replay_buffer.setValue(int(settings.get("instant_replay_buffer_seconds", 30)))
        self.spn_replay_buffer.setSuffix(L(" saniye"))
        form_v.addRow(L("Buffer Süresi:"), self.spn_replay_buffer)
        
        self.lbl_replay_info = QLabel(L("ℹ️ Instant Replay son N saniyeyi sürekli buffer'da tutar. Hotkey ile kaydettiğinizde son buffer kaydedilir."))
        self.lbl_replay_info.setWordWrap(True)
        self.lbl_replay_info.setStyleSheet("color: #666; font-size: 10px;")
        form_v.addRow("", self.lbl_replay_info)
        
        scroll_video.setWidget(video_content)
        
        video_layout = QVBoxLayout(self.tab_video)
        video_layout.setContentsMargins(0, 0, 0, 0)
        video_layout.addWidget(scroll_video)
        
        def _on_record_mic_toggle(val):
            self.cmb_microphone.setEnabled(val)
        self.tgl_record_mic.onToggled(_on_record_mic_toggle)
        self.btn_clear_hk_video_record.clicked.connect(lambda: self.txt_hotkey_video_record.clear())
        self.btn_clear_hk_instant_replay.clicked.connect(lambda: self.txt_hotkey_instant_replay.clear())

        lay_t = QVBoxLayout(self.tab_tray)
        lay_t.setContentsMargins(0, 8, 31, 8)
        lay_t.setSpacing(14)

        form_t = QFormLayout()
        self.cmb_tray = QComboBox()
        # 10 farklı tasarımlı ikon
        tray_icons = [
            (L("📋 Klasik Pano"), "assets/icons/tray/tray1.svg"),
            (L("📄 Kağıt Yığını"), "assets/icons/tray/tray2.svg"),
            (L("📝 Kopyalama Oku"), "assets/icons/tray/tray3.svg"),
            (L("💾 Bellek Çipi"), "assets/icons/tray/tray4.svg"),
            (L("📁 Klasör"), "assets/icons/tray/tray5.svg"),
            (L("📌 Raptiyeli Not"), "assets/icons/tray/tray6.svg"),
            (L("✨ Sihirli Pano"), "assets/icons/tray/tray7.svg"),
            (L("☁️ Bulut Sync"), "assets/icons/tray/tray8.svg"),
            (L("🛡️ Güvenli Pano"), "assets/icons/tray/tray9.svg"),
            (L("⚡ Şimşek Hızı"), "assets/icons/tray/tray10.svg"),
        ]
        for label, path in tray_icons:
            self.cmb_tray.addItem(label, path)
        
        # Tema varyantları
        tray_variants = [
            ("🌙 Midnight", "assets/icons/tray/tray_default.svg"),
            ("⚫ Carbon", "assets/icons/tray/tray_dark.svg"),
            ("⚪ Polar", "assets/icons/tray/tray_light.svg"),
            ("💜 Royal", "assets/icons/tray/tray_purple.svg"),
            ("🌆 Neon", "assets/icons/tray/tray_cyberpunk.svg"),
            ("🌅 Sunset", "assets/icons/tray/tray_sunset.svg"),
            ("💚 Matrix", "assets/icons/tray/tray_matrix.svg"),
            ("🌊 Ocean", "assets/icons/tray/tray_ocean.svg"),
            ("🎮 Retro", "assets/icons/tray/tray_retro.svg"),
            ("⬜ Minimal", "assets/icons/tray/tray_minimal.svg"),
        ]
        for label, rel in tray_variants:
            self.cmb_tray.addItem(label, rel)
        self.cmb_tray.addItem(self._tr("settings.tray.icon.custom", "Özel seç…"), "__custom__")
        sel = self.settings.get("tray_icon", "assets/icons/tray/tray1.svg")
        idx = self.cmb_tray.findData(sel)
        if idx < 0:
            idx = 0
        self.cmb_tray.setCurrentIndex(idx)
        # Açılır liste görünmez veri deposu olarak kalır; seçim kartlarla yapılır
        self.cmb_tray.hide()
        self.btn_preview = QPushButton()  # eski referanslar için, gösterilmez
        self.btn_preview.hide()
        self._row_tray_icon = SettingRow(
            self._tr("settings.tray.icon", "Tepsi ikonu"),
            self._tr("settings.tray.icon.desc", "Görev çubuğundaki simgeyi seç."),
        )
        self._row_tray_icon.divider.hide()
        lay_t.addWidget(self._row_tray_icon)
        lay_t.addWidget(self._build_tray_icon_grid())
        tray_div = QFrame()
        tray_div.setObjectName("SettingRowDivider")
        lay_t.addWidget(tray_div)

        self.tgl_tray_notifications = ToggleSwitch(checked=bool(settings.get("tray_notifications", True)))
        form_t.addRow(self._tr("settings.tray.notifications", "Tepsi bildirimlerini göster"), self.tgl_tray_notifications)
        lay_t.addLayout(form_t)

        form_r = QFormLayout(self.tab_reminders)
        form_r.setContentsMargins(0, 8, 31, 8)
        form_r.setSpacing(14)

        # Bildirim türü
        self.cmb_notification_type = QComboBox()
        self.cmb_notification_type.setMinimumHeight(36)
        self.cmb_notification_type.addItem(self._tr("settings.reminders.notif_system", "Sistem Bildirimi"), "system")
        self.cmb_notification_type.addItem(self._tr("settings.reminders.notif_app", "Uygulama Bildirimi"), "app")
        notif_type = settings.get("reminder_notification_type", "system")
        idx = self.cmb_notification_type.findData(notif_type)
        if idx >= 0:
            self.cmb_notification_type.setCurrentIndex(idx)
        form_r.addRow(self._tr("settings.reminders.notification_type", "Bildirim Türü:"), self.cmb_notification_type)

        # Popup göster
        self._last_app_popup_choice = bool(settings.get("reminder_show_popup", True))
        self.tgl_show_popup = ToggleSwitch(checked=self._last_app_popup_choice)
        self.tgl_show_popup.onToggled(self._on_show_popup_toggle)
        form_r.addRow(self._tr("settings.reminders.show_popup", "Popup pencere göster"), self.tgl_show_popup)

        # Popup konumu + giriş animasyonu + önizleme
        from .reminder_notification import POSITIONS, ANIMATIONS, DEFAULT_POSITION, DEFAULT_ANIMATION
        self.cmb_popup_position = QComboBox()
        self.cmb_popup_position.setMinimumHeight(36)
        for key, label in POSITIONS:
            self.cmb_popup_position.addItem(L(label), key)
        idx = self.cmb_popup_position.findData(settings.get("reminder_popup_position", DEFAULT_POSITION))
        self.cmb_popup_position.setCurrentIndex(max(0, idx))
        form_r.addRow(self._tr("settings.reminders.popup_position", "Popup konumu"), self.cmb_popup_position)

        anim_layout = QHBoxLayout()
        anim_layout.setSpacing(8)
        anim_layout.setContentsMargins(0, 0, 0, 0)
        self.cmb_popup_animation = QComboBox()
        self.cmb_popup_animation.setMinimumHeight(36)
        for key, label in ANIMATIONS:
            self.cmb_popup_animation.addItem(L(label), key)
        idx = self.cmb_popup_animation.findData(settings.get("reminder_popup_animation", DEFAULT_ANIMATION))
        self.cmb_popup_animation.setCurrentIndex(max(0, idx))
        self.btn_preview_popup = QPushButton(self._tr("settings.reminders.preview_popup", "Önizle"))
        self.btn_preview_popup.setMinimumHeight(36)
        self.btn_preview_popup.setCursor(Qt.PointingHandCursor)
        self.btn_preview_popup.setProperty("class", "accent")
        self.btn_preview_popup.clicked.connect(self._preview_reminder_popup)
        anim_layout.addWidget(self.cmb_popup_animation, 1)
        anim_layout.addWidget(self.btn_preview_popup)
        form_r.addRow(self._tr("settings.reminders.popup_animation", "Giriş animasyonu"), anim_layout)

        # Ses etkin
        self.tgl_sound = ToggleSwitch(checked=bool(settings.get("reminder_sound_enabled", True)))
        form_r.addRow(self._tr("settings.reminders.sound_enabled", "Bildirim sesi çal"), self.tgl_sound)

        # Ses dosyası seçimi
        sound_layout = QHBoxLayout()
        sound_layout.setSpacing(8)
        sound_layout.setContentsMargins(0, 0, 0, 0)
        self.cmb_sound = QComboBox()
        self.cmb_sound.setMinimumHeight(36)
        self.cmb_sound.addItem(self._tr("settings.reminders.sound_default", "Varsayılan (Sistem)"), "default")

        from ..utils import resource_path
        sounds_dir = resource_path("assets/sounds")
        audio_exts = {".mp3", ".wav", ".ogg", ".m4a"}
        if sounds_dir.exists():
            for sound_path in sorted(sounds_dir.iterdir()):
                if not sound_path.is_file():
                    continue
                if sound_path.suffix.lower() not in audio_exts:
                    continue
                display_name = self._format_sound_label(sound_path)
                self.cmb_sound.addItem(display_name, str(sound_path))
        
        # Özel ses seçimi
        self.cmb_sound.addItem(self._tr("settings.reminders.sound_custom", "➕ Özel Ses Seç..."), "__custom__")
        
        # Mevcut ayarı yükle
        current_sound = settings.get("reminder_sound_file", "default")
        if current_sound and current_sound != "default":
            # Hazır seslerden biri mi kontrol et
            found = False
            for i in range(self.cmb_sound.count()):
                if self.cmb_sound.itemData(i) == current_sound:
                    self.cmb_sound.setCurrentIndex(i)
                    found = True
                    break
            
            # Hazır ses değilse, özel ses olarak ekle
            if not found and current_sound != "__custom__":
                custom_index = self.cmb_sound.count() - 1  # "Özel Ses Seç..." öncesi
                self.cmb_sound.insertItem(custom_index, L('⭐ Özel: {0}').format(Path(current_sound).name), current_sound)
                self.cmb_sound.setCurrentIndex(custom_index)
        else:
            self.cmb_sound.setCurrentIndex(0)  # Default
        
        self.btn_test_sound = QPushButton(self._tr("settings.reminders.test_sound", "Test"))
        self.btn_test_sound.setMinimumHeight(36)
        self.btn_test_sound.clicked.connect(self._test_reminder_sound)
        self.btn_test_sound.setCursor(Qt.PointingHandCursor)
        try:
            self.btn_test_sound.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            self.btn_test_sound.setIconSize(QSize(20, 20))
        except Exception:
            pass
        self.btn_test_sound.setProperty("class", "accent")
        
        sound_layout.addWidget(self.cmb_sound, 1)
        sound_layout.addWidget(self.btn_test_sound)
        form_r.addRow(self._tr("settings.reminders.sound_file", "Ses Dosyası:"), sound_layout)

        # Ses dosyası değişimini dinle
        self.cmb_sound.currentIndexChanged.connect(self._on_sound_select)
        self.cmb_notification_type.currentIndexChanged.connect(self._on_notification_type_change)

        # Otomatik erteleme
        self.tgl_auto_snooze = ToggleSwitch(checked=bool(settings.get("reminder_auto_snooze", False)))
        form_r.addRow(self._tr("settings.reminders.auto_snooze", "Otomatik erteleme"), self.tgl_auto_snooze)

        # Erteleme süresi
        self.spn_snooze_minutes = QSpinBox()
        self.spn_snooze_minutes.setRange(1, 60)
        self.spn_snooze_minutes.setValue(int(settings.get("reminder_snooze_minutes", 5)))
        self.spn_snooze_minutes.setSuffix(" " + self._tr("common.minutes", "dakika"))
        self.spn_snooze_minutes.setEnabled(self.tgl_auto_snooze.isChecked())
        form_r.addRow(self._tr("settings.reminders.snooze_duration", "Erteleme süresi:"), self.spn_snooze_minutes)

        def _on_auto_snooze_toggle(val):
            self.spn_snooze_minutes.setEnabled(val)
        self.tgl_auto_snooze.onToggled(_on_auto_snooze_toggle)

        # Ses kontrolü
        def _on_sound_toggle(val):
            self.cmb_sound.setEnabled(val)
            self.btn_test_sound.setEnabled(val)
        self.tgl_sound.onToggled(_on_sound_toggle)

        # ==================== SENKRONİZASYON SEKMESİ ====================
        sync_scroll = QScrollArea(self.tab_sync)
        sync_scroll.setWidgetResizable(True)
        sync_scroll.setFrameShape(QFrame.Shape.NoFrame)
        sync_content = QWidget()
        sync_content.setObjectName("SettingsPage")
        form_sync = QFormLayout(sync_content)
        form_sync.setContentsMargins(0, 8, 31, 8)
        form_sync.setSpacing(14)
        sync_scroll.setWidget(sync_content)
        
        sync_layout = QVBoxLayout(self.tab_sync)
        sync_layout.setContentsMargins(0, 0, 0, 0)
        sync_layout.addWidget(sync_scroll)
        
        def _sync_action_button(text: str, slot) -> QPushButton:
            btn = QPushButton(text)
            btn.setObjectName("SettingsActionButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(30)
            btn.setMinimumWidth(96)
            btn.clicked.connect(slot)
            return btn

        # Veri aktarımı
        form_sync.addRow(QLabel(f"<b>{self._tr('settings.sync.section.transfer', 'Veri aktarımı')}</b>"))

        self.btn_export_json = _sync_action_button(self._tr("settings.sync.export.button", "Dışa aktar"), self._export_to_json)
        form_sync.addRow(SettingRow(
            self._tr("settings.sync.export.label", "Yedek dosyası oluştur"),
            self._tr(
                "settings.sync.export.desc",
                "Pano geçmişi, notlar, hatırlatmalar, snippet'ler, listeler ve çizimler tek bir JSON dosyasına kaydedilir.",
            ),
            self.btn_export_json,
        ))

        self.btn_import_json = _sync_action_button(self._tr("settings.sync.import.button", "İçe aktar"), self._import_from_json)
        form_sync.addRow(SettingRow(
            self._tr("settings.sync.import.label", "Yedekten geri yükle"),
            self._tr(
                "settings.sync.import.desc",
                "Daha önce dışa aktarılmış bir JSON yedeğindeki öğeleri bu cihaza geri yükler.",
            ),
            self.btn_import_json,
        ))

        # Google Drive yedekleme
        form_sync.addRow(QLabel(f"<b>{self._tr('settings.sync.section.cloud', 'Google Drive yedekleme')}</b>"))

        self.btn_gdrive_connect = _sync_action_button(self._tr("settings.sync.gdrive.connect", "Bağlan"), self._connect_google_drive)
        self._row_gdrive = SettingRow(
            self._tr("settings.sync.gdrive.label", "Google Drive hesabı"),
            self._tr("settings.sync.gdrive.checking", "Bağlantı durumu kontrol ediliyor…"),
            self.btn_gdrive_connect,
        )
        self.lbl_gdrive_status = self._row_gdrive.desc_label
        form_sync.addRow(self._row_gdrive)

        self.btn_sync_now = _sync_action_button(self._tr("settings.sync.backup_now.button", "Yedekle"), self._sync_now)
        self.btn_sync_now.setEnabled(False)
        self._row_sync_now = SettingRow(
            self._tr("settings.sync.backup_now.label", "Şimdi yedekle"),
            self._last_backup_description(),
            self.btn_sync_now,
        )
        self.lbl_last_sync = self._row_sync_now.desc_label
        form_sync.addRow(self._row_sync_now)

        # Paylaşım
        form_sync.addRow(QLabel(f"<b>{self._tr('settings.sync.section.share', 'Paylaşım')}</b>"))

        self.txt_share_server = QLineEdit()
        self.txt_share_server.setPlaceholderText("https://taxclip.com")
        self.txt_share_server.setText(settings.get("share_server_url", ""))
        self.txt_share_server.setFixedWidth(260)
        form_sync.addRow(SettingRow(
            self._tr("settings.sync.share.label", "Paylaşım sunucusu"),
            self._tr(
                "settings.sync.share.desc",
                "Paylaş bağlantıları bu sunucu üzerinden oluşturulur. Boş bırakırsanız varsayılan sunucu kullanılır.",
            ),
            self.txt_share_server,
        ))
        
        # Google Drive durumunu kontrol et (defer)
        # self._check_gdrive_status() will be called in showEvent

        lay_ab = QVBoxLayout(self.tab_about)
        lay_ab.setContentsMargins(0, 8, 31, 10)
        lay_ab.setSpacing(14)

        # Product hero
        about_hero = QFrame(self.tab_about)
        about_hero.setObjectName("AboutHeroCard")
        hero_layout = QHBoxLayout(about_hero)
        hero_layout.setContentsMargins(22, 20, 22, 20)
        hero_layout.setSpacing(16)

        self.lbl_about_icon = QLabel(about_hero)
        self.lbl_about_icon.setObjectName("AboutAppIcon")
        self.lbl_about_icon.setFixedSize(54, 54)
        self.lbl_about_icon.setAlignment(Qt.AlignCenter)
        try:
            from PySide6.QtGui import QPixmap

            ratio = max(1.0, self.devicePixelRatioF())
            pm = QPixmap(str(resource_path("assets/icons/logo.png"))).scaled(
                int(38 * ratio), int(38 * ratio), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            pm.setDevicePixelRatio(ratio)
            if pm.isNull():
                raise ValueError("logo")
            self.lbl_about_icon.setPixmap(pm)
        except Exception:
            self.lbl_about_icon.setText("T")
        hero_layout.addWidget(self.lbl_about_icon, 0, Qt.AlignTop)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(4)
        self.lbl_about_kicker = QLabel(self._tr("about.kicker", "PANO ÇALIŞMA ALANI"))
        self.lbl_about_kicker.setObjectName("AboutKicker")
        self.lbl_title = QLabel("TaxClip")
        self.lbl_title.setObjectName("AboutProductName")
        self.lbl_desc = QLabel()
        self.lbl_desc.setObjectName("AboutProductDesc")
        self.lbl_desc.setWordWrap(True)
        hero_text.addWidget(self.lbl_about_kicker)
        hero_text.addWidget(self.lbl_title)
        hero_text.addWidget(self.lbl_desc)
        hero_layout.addLayout(hero_text, 1)

        from ..updater import get_current_version
        self.lbl_version = QLabel(f"v{get_current_version()}")
        self.lbl_version.setObjectName("AboutVersionBadge")
        self.lbl_version.setAlignment(Qt.AlignCenter)
        hero_layout.addWidget(self.lbl_version, 0, Qt.AlignTop)
        lay_ab.addWidget(about_hero)

        # Feature summary
        feature_row = QHBoxLayout()
        feature_row.setSpacing(10)

        def _about_feature(icon_path: str, title: str, description: str):
            card = QFrame(self.tab_about)
            card.setObjectName("AboutFeatureCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(15, 14, 15, 14)
            card_layout.setSpacing(7)
            icon = QLabel(card)
            icon.setObjectName("AboutFeatureIcon")
            icon.setFixedSize(28, 28)
            icon.setAlignment(Qt.AlignCenter)
            try:
                icon.setPixmap(svg_icon(icon_path).pixmap(QSize(18, 18)))
            except Exception:
                pass
            title_label = QLabel(title, card)
            title_label.setObjectName("AboutFeatureTitle")
            desc_label = QLabel(description, card)
            desc_label.setObjectName("AboutFeatureDesc")
            desc_label.setWordWrap(True)
            card_layout.addWidget(icon)
            card_layout.addWidget(title_label)
            card_layout.addWidget(desc_label)
            card_layout.addStretch(1)
            feature_row.addWidget(card, 1)

        _about_feature(
            "assets/icons/clipboard.svg",
            self._tr("about.feature.organize", "Her şey tek yerde"),
            self._tr("about.feature.organize.desc", "Metin, görsel, dosya ve not geçmişini düzenli tut."),
        )
        _about_feature(
            "assets/icons/search.svg",
            self._tr("about.feature.access", "Hızlı erişim"),
            self._tr("about.feature.access.desc", "Arama, snippet ve listelere tek pencereden ulaş."),
        )
        _about_feature(
            "assets/icons/lock.svg",
            self._tr("about.feature.privacy", "Gizlilik odaklı"),
            self._tr("about.feature.privacy.desc", "Hassas veri koruması ve güvenlik seçenekleri."),
        )
        lay_ab.addLayout(feature_row)

        # Version and update status
        update_card = QFrame(self.tab_about)
        update_card.setObjectName("AboutUpdateCard")
        update_layout = QHBoxLayout(update_card)
        update_layout.setContentsMargins(16, 13, 16, 13)
        update_layout.setSpacing(12)
        update_text = QVBoxLayout()
        update_text.setSpacing(2)
        self.lbl_update_title = QLabel(self._tr("about.updates", "Sürüm ve güncellemeler"))
        self.lbl_update_title.setObjectName("AboutSectionTitle")
        self.lbl_update_status = QLabel(self._tr(
            "about.updates.desc",
            "TaxClip güncellemelerini buradan kontrol edebilirsin.",
        ))
        self.lbl_update_status.setObjectName("AboutSectionDesc")
        self.lbl_update_status.setWordWrap(True)
        update_text.addWidget(self.lbl_update_title)
        update_text.addWidget(self.lbl_update_status)
        update_layout.addLayout(update_text, 1)
        self.btn_check_update = QPushButton(
            self._tr("about.check_updates", "Güncellemeleri kontrol et"),
            update_card,
        )
        self.btn_check_update.setObjectName("AboutPrimaryButton")
        self.btn_check_update.setCursor(Qt.PointingHandCursor)
        self.btn_check_update.clicked.connect(self._check_for_updates)
        self.btn_check_update.setVisible(not is_packaged())
        update_layout.addWidget(self.btn_check_update)
        lay_ab.addWidget(update_card)

        # External links
        links_card = QFrame(self.tab_about)
        links_card.setObjectName("AboutLinksCard")
        links_layout = QHBoxLayout(links_card)
        links_layout.setContentsMargins(16, 12, 16, 12)
        links_layout.setSpacing(8)
        links_title = QLabel(self._tr("about.links", "Bağlantılar"), links_card)
        links_title.setObjectName("AboutSectionTitle")
        links_layout.addWidget(links_title)
        links_layout.addStretch(1)
        self.btn_site = QPushButton(links_card)
        self.btn_site.setObjectName("AboutLinkButton")
        self.btn_site.setCursor(Qt.PointingHandCursor)
        self.btn_site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://miyotu.com/")))
        self.btn_privacy = QPushButton(links_card)
        self.btn_privacy.setObjectName("AboutLinkButton")
        self.btn_privacy.setCursor(Qt.PointingHandCursor)
        self.btn_privacy.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PRIVACY_POLICY_URL)))
        self.btn_pat = QPushButton(links_card)
        self.btn_pat.setObjectName("AboutLinkButton")
        self.btn_pat.setCursor(Qt.PointingHandCursor)
        self.btn_pat.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://www.patreon.com/c/Taxperia")))
        self.btn_coffee = QPushButton(self._tr("about.support", "Destek ol"), links_card)
        self.btn_coffee.setObjectName("AboutLinkButton")
        self.btn_coffee.setCursor(Qt.PointingHandCursor)
        self.btn_coffee.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://www.buymeacoffee.com/taxperia")))
        links_layout.addWidget(self.btn_site)
        links_layout.addWidget(self.btn_privacy)
        links_layout.addWidget(self.btn_pat)
        links_layout.addWidget(self.btn_coffee)
        lay_ab.addWidget(links_card)
        lay_ab.addStretch(1)

        # Bring all legacy pages into the same row/divider/control alignment
        # used by General, Appearance and Behavior.
        for legacy_form in (form_v, form_t, form_r, form_sync):
            modernize_form_layout(legacy_form)

        # Footer: Reset defaults + Done
        footer = QWidget()
        footer.setObjectName("SettingsFooter")
        footer.setFixedHeight(60)
        btns = QHBoxLayout(footer)
        btns.setContentsMargins(21, 11, 23, 11)
        btns.setSpacing(10)
        self.lbl_sidebar_hint = QLabel("Settings are saved automatically")
        self.lbl_sidebar_hint.setObjectName("SidebarFooterHint")
        btns.addWidget(self.lbl_sidebar_hint)
        btns.addStretch(1)
        self.btn_reset = QPushButton()
        self.btn_reset.setObjectName("SettingsResetBtn")
        self.btn_reset.setCursor(Qt.PointingHandCursor)
        self.btn_reset.setFixedHeight(36)
        self.btn_reset.setMinimumWidth(104)
        self.btn_reset.clicked.connect(self._reset_defaults)
        self.btn_ok = QPushButton()
        self.btn_ok.setObjectName("SettingsDoneBtn")
        self.btn_ok.setCursor(Qt.PointingHandCursor)
        self.btn_ok.setFixedHeight(36)
        self.btn_ok.setMinimumWidth(72)
        # Keep apply/cancel aliases for any external refs; hide legacy apply/cancel
        self.btn_apply = QPushButton()
        self.btn_apply.hide()
        self.btn_cancel = QPushButton()
        self.btn_cancel.hide()
        btns.addWidget(self.btn_reset)
        btns.addWidget(self.btn_ok)
        self._root_layout.addWidget(footer)

        self.btn_apply.clicked.connect(self._apply_and_emit)
        self.btn_ok.clicked.connect(self._apply_and_close)
        self.btn_cancel.clicked.connect(self.reject)
        self.cmb_theme.currentIndexChanged.connect(self._preview_selected_theme)
        self.cmb_tray.currentIndexChanged.connect(self._on_tray_select)
        self.cmb_tray.currentIndexChanged.connect(self._sync_tray_cards)
        self.btn_clear_hk.clicked.connect(lambda: self.txt_hotkey.setText("ctrl+shift+v"))
        self.btn_clear_hk_paste.clicked.connect(lambda: self.txt_hotkey_paste.setText(""))
        self.btn_clear_hk_quick_note.clicked.connect(lambda: self.txt_hotkey_quick_note.setText(""))
        self.btn_clear_hk_screenshot.clicked.connect(lambda: self.txt_hotkey_screenshot.setText(""))
        self.btn_clear_hk_ocr.clicked.connect(lambda: self.txt_hotkey_ocr.setText(""))
        self.btn_clear_hk_snip.clicked.connect(lambda: self.txt_hotkey_snip.setText(""))
        self.btn_preview.clicked.connect(self._preview_tray_icon)

        i18n.languageChanged.connect(self.refresh_texts)
        # Apply the large dialog stylesheet once, after the widget tree is
        # complete. Applying it before creating every child caused repeated
        # polish/layout work and made the Settings click appear frozen.
        self.setStyleSheet(build_settings_style(self._settings_theme_key))
        self._update_show_popup_state()
        self.refresh_texts()
        self._apply_toggle_theme_colors()
        self._switch_page(0)

        # Defer heavy checks to after dialog is visible
        self._deferred_inited = False
        self._gdrive_status_thread: GoogleDriveStatusThread | None = None
        self._video_probe_thread: VideoProbeThread | None = None

    def _switch_page(self, index: int):
        if index < 0 or index >= self.stack.count():
            return
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.set_active(i == index)
        glyph, title_key, title_fb, sub_key, sub_fb = _NAV_META[index]
        self.lbl_page_title.setText(self._tr(title_key, title_fb))
        self.lbl_page_subtitle.setText(self._tr(sub_key, sub_fb))
        # External checks are started only when their page is actually opened.
        # Starting both probes for the default General page made dialog startup
        # heavier and left QThreads running when the user closed it quickly.
        if getattr(self, "_deferred_inited", False):
            if index == 4:  # Video
                self._check_ffmpeg_deferred()
            elif index == 6:  # Sync
                self._check_gdrive_status_async()

    def _preview_selected_theme(self):
        theme_key = str(self.cmb_theme.currentData() or "default")
        self._apply_settings_theme(theme_key)

    # ---- Yazı tipi ----
    _PREFERRED_FONTS = (
        "Segoe UI", "Segoe UI Variable Text", "Inter", "Roboto", "Open Sans", "Noto Sans",
        "Arial", "Calibri", "Verdana", "Tahoma", "Trebuchet MS", "Georgia",
        "Bahnschrift", "Cascadia Code", "Consolas", "JetBrains Mono", "Fira Code", "Courier New",
    )

    def _populate_font_combo(self, current: str):
        from PySide6.QtGui import QFontDatabase

        self.cmb_font.blockSignals(True)
        self.cmb_font.clear()
        self.cmb_font.addItem(self._tr("settings.appearance.font.default", "Sistem varsayılanı"), "")
        try:
            families = [
                f for f in QFontDatabase.families()
                if f and not f.startswith("@") and not QFontDatabase.isPrivateFamily(f)
            ]
        except Exception:
            families = []
        available = set(families)
        preferred = [f for f in self._PREFERRED_FONTS if f in available]
        # Önce yaygın fontlar, sonra diğerleri. Ayraç (insertSeparator) kullanılmıyor:
        # Qt onu temadan bağımsız mavi bir çizgi olarak çiziyordu.
        for fam in preferred:
            self.cmb_font.addItem(fam, fam)
        for fam in sorted(available - set(preferred), key=str.casefold):
            self.cmb_font.addItem(fam, fam)
        if current and self.cmb_font.findData(current) < 0:
            # Kayıtlı yazı tipi artık yüklü değil: yine de göster ki ayar kaybolmasın
            self.cmb_font.addItem(L('{0} (yüklü değil)').format(current), current)
        idx = self.cmb_font.findData(current)
        self.cmb_font.setCurrentIndex(idx if idx >= 0 else 0)
        self.cmb_font.blockSignals(False)

    def _apply_toggle_theme_colors(self):
        for toggle in self.findChildren(ToggleSwitch):
            toggle.setColors(
                # Koyu/Mono temada vurgu beyaz olduğu için switch bembeyaz görünüyordu
                self._settings_palette.get("toggle_on", self._settings_palette["accent"]),
                self._settings_palette["toggle_off"],
                self._settings_palette["knob"],
            )

    def _apply_settings_theme(self, theme_key: str):
        self._settings_theme_key = theme_key or "default"
        self._settings_palette = settings_palette(self._settings_theme_key)
        self.setStyleSheet(build_settings_style(self._settings_theme_key))
        self.btn_close_x.set_icon_color(self._settings_palette["close"])
        for button in self._nav_buttons:
            button.set_theme_colors(
                self._settings_palette["nav"],
                self._settings_palette["nav_active"],
            )
        self._apply_toggle_theme_colors()
        for browse in self.findChildren(QPushButton, "BrowseButton"):
            browse.setIcon(_folder_icon(self._settings_palette["secondary"]))
        self._refresh_theme_tile_colors()
        current_index = self.stack.currentIndex()
        if current_index >= 0:
            self._switch_page(current_index)

    def _reset_defaults(self):
        reply = QMessageBox.question(
            self,
            self._tr("settings.reset.title", "Varsayılanlara sıfırla"),
            self._tr(
                "settings.reset.confirm",
                "Tüm ayarlar varsayılan değerlere döndürülsün mü? Bu işlem geri alınamaz.",
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        defaults = Settings(self.settings.path)._data

        def _set_combo(cmb: QComboBox, value):
            idx = cmb.findData(value)
            if idx >= 0:
                cmb.setCurrentIndex(idx)

        _set_combo(self.cmb_lang, defaults.get("language", "tr"))
        self.tgl_startup.setChecked(bool(defaults.get("launch_at_startup", True)))
        self.txt_hotkey.setText(KeyCaptureLineEdit.normalize_combo(str(defaults.get("hotkey", "windows+v"))))
        self.txt_hotkey_paste.setText("")
        self.txt_hotkey_paste_cycle.setText(KeyCaptureLineEdit.normalize_combo(str(defaults.get("hotkey_paste_cycle", "ctrl+alt+v"))))
        self.txt_hotkey_paste_picker.setText(KeyCaptureLineEdit.normalize_combo(str(defaults.get("hotkey_paste_picker", "alt+shift+v"))))
        self.spn_quick_paste_count.setValue(int(defaults.get("quick_paste_count", 5)))
        self.txt_hotkey_quick_note.setText("")
        self.txt_hotkey_screenshot.setText(KeyCaptureLineEdit.normalize_combo(str(defaults.get("hotkey_screenshot", "ctrl+shift+s"))))
        self.txt_hotkey_ocr.setText(KeyCaptureLineEdit.normalize_combo(str(defaults.get("hotkey_ocr", "ctrl+shift+t"))))
        self.txt_hotkey_snip.setText("")

        _set_combo(self.cmb_theme, defaults.get("theme", "default"))
        _set_combo(self.cmb_font, defaults.get("ui_font_family", ""))
        self.tgl_animations.setChecked(bool(defaults.get("animations", True)))

        self.tgl_hide_after_copy.setChecked(bool(defaults.get("hide_after_copy", False)))
        self.tgl_stay_on_top.setChecked(bool(defaults.get("stay_on_top", False)))
        self.spn_max_items.setValue(int(defaults.get("max_items", 1000)))
        self.spn_dedupe_ms.setValue(int(defaults.get("dedupe_window_ms", 1200)))
        self.tgl_confirm_delete.setChecked(bool(defaults.get("confirm_delete", True)))
        self.tgl_toast.setChecked(bool(defaults.get("show_toast", True)))

        self.tgl_encrypt.setChecked(bool(defaults.get("encrypt_data", False)))
        self.tgl_sensitive_detection.setChecked(bool(defaults.get("sensitive_data_detection", True)))
        self.tgl_mask_credit_cards.setChecked(bool(defaults.get("mask_credit_cards", True)))
        self.tgl_mask_passwords.setChecked(bool(defaults.get("mask_passwords", True)))
        self.tgl_mask_api_keys.setChecked(bool(defaults.get("mask_api_keys", True)))
        self.tgl_mask_emails.setChecked(bool(defaults.get("mask_emails", False)))
        self.tgl_mask_phones.setChecked(bool(defaults.get("mask_phones", False)))
        self.tgl_mask_tc_ids.setChecked(bool(defaults.get("mask_tc_ids", True)))
        self.tgl_mask_ibans.setChecked(bool(defaults.get("mask_ibans", True)))
        self.tgl_block_sensitive.setChecked(bool(defaults.get("block_sensitive_data", False)))
        _set_combo(self.cmb_auto_clear, int(defaults.get("auto_clear_clipboard_seconds", 30) or 0))
        self.tgl_exclude_apps.setChecked(bool(defaults.get("exclude_apps_enabled", True)))
        self.txt_excluded_apps.setText(str(defaults.get("excluded_apps", "")))
        self.tgl_windows_hello.setChecked(bool(defaults.get("windows_hello_enabled", False)))
        self.tgl_bio_startup.setChecked(bool(defaults.get("biometric_lock_on_startup", False)))
        self.spn_bio_timeout.setValue(int(defaults.get("biometric_lock_timeout", 0) or 0))
        self.tgl_auto_delete.setChecked(bool(defaults.get("auto_delete_enabled", False)))
        _set_combo(self.cmb_auto_delete, defaults.get("auto_delete_days", 7))
        self.tgl_keep_fav.setChecked(bool(defaults.get("auto_delete_keep_fav", True)))
        self.tgl_save_images_externally.setChecked(bool(defaults.get("save_images_externally", False)))
        self.txt_external_images_path.setText(str(defaults.get("external_images_path", "")))
        self.tgl_ocr.setChecked(bool(defaults.get("ocr_enabled", False)))
        _set_combo(self.cmb_ocr_language, defaults.get("ocr_language", "tur+eng"))
        self.txt_tesseract_path.setText(str(defaults.get("tesseract_path", "")))

        _set_combo(self.cmb_video_quality, defaults.get("video_quality", "1080p"))
        _set_combo(self.cmb_video_fps, defaults.get("video_fps", 30))
        self.spn_video_bitrate.setValue(int(defaults.get("video_bitrate", 8000)))
        self.tgl_record_mic.setChecked(bool(defaults.get("video_record_mic", False)))
        self.spn_replay_buffer.setValue(int(defaults.get("instant_replay_buffer_seconds", 30)))

        _set_combo(self.cmb_tray, defaults.get("tray_icon", "assets/icons/tray/tray1.svg"))
        self.tgl_tray_notifications.setChecked(bool(defaults.get("tray_notifications", True)))

        _set_combo(self.cmb_notification_type, defaults.get("reminder_notification_type", "system"))
        self.tgl_show_popup.setChecked(bool(defaults.get("reminder_show_popup", True)))
        _set_combo(self.cmb_popup_position, defaults.get("reminder_popup_position", "center"))
        _set_combo(self.cmb_popup_animation, defaults.get("reminder_popup_animation", "slide"))
        self.tgl_sound.setChecked(bool(defaults.get("reminder_sound_enabled", True)))
        _set_combo(self.cmb_sound, "default")
        self.tgl_auto_snooze.setChecked(bool(defaults.get("reminder_auto_snooze", False)))
        self.spn_snooze_minutes.setValue(int(defaults.get("reminder_snooze_minutes", 5)))

        self.txt_share_server.setText(str(defaults.get("share_server_url", "https://taxclip.com")))

        self._apply_and_emit()
        QMessageBox.information(
            self,
            self._tr("settings.reset.title", "Varsayılanlara sıfırla"),
            self._tr("settings.reset.done", "Ayarlar varsayılan değerlere döndürüldü."),
        )

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.position().y() <= 78
        ):
            self._drag_offset = (
                event.globalPosition().toPoint()
                - self.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._deferred_inited:
            self._deferred_inited = True
            QTimer.singleShot(50, self._run_deferred_init)

    def _run_deferred_init(self):
        """Heavy checks deferred to after dialog is visible."""
        if not self.isVisible():
            return
        self._check_totp_status()
        self._switch_page(self.stack.currentIndex())

    def request_dispose_when_idle(self):
        """Delete the dialog only after every child QThread has finished."""
        self._dispose_requested = True
        QTimer.singleShot(100, self._dispose_when_idle)

    def _dispose_when_idle(self):
        if not self._dispose_requested or self.isVisible():
            return
        if any(thread.isRunning() for thread in self.findChildren(QThread)):
            QTimer.singleShot(100, self._dispose_when_idle)
            return
        self.deleteLater()

    def _check_ffmpeg_deferred(self):
        """FFmpeg check deferred to after dialog is shown."""
        if self._video_probe_thread and self._video_probe_thread.isRunning():
            return

        self._ffmpeg_status_label.setText(L("⏳ FFmpeg ve mikrofonlar kontrol ediliyor..."))
        self._ffmpeg_status_label.setStyleSheet("color: #888; padding: 6px;")

        thread = VideoProbeThread(self.settings, self)
        thread.probe_ready.connect(self._apply_video_probe_result)
        thread.probe_failed.connect(self._apply_video_probe_failure)
        thread.finished.connect(thread.deleteLater)
        self._video_probe_thread = thread
        thread.start()

    def _reload_microphone_devices(self, device_names=None):
        """FFmpeg ile görülen mikrofonları ayarlar ekranına doldur."""
        current_value = self.cmb_microphone.currentData() or self.settings.get("video_microphone", "default")
        self.cmb_microphone.clear()
        self.cmb_microphone.addItem(L("Varsayılan Mikrofon"), "default")

        seen = set()
        for device_name in device_names or []:
            if not device_name or device_name in seen:
                continue
            seen.add(device_name)
            self.cmb_microphone.addItem(device_name, device_name)

        idx = self.cmb_microphone.findData(current_value)
        if idx < 0 and current_value and current_value != "default":
            self.cmb_microphone.addItem(L('Özel cihaz: {0}').format(current_value), current_value)
            idx = self.cmb_microphone.findData(current_value)
        self.cmb_microphone.setCurrentIndex(max(idx, 0))
        self.cmb_microphone.setEnabled(self.tgl_record_mic.isChecked())

    def _apply_video_probe_result(self, available: bool, encoder_info: str, device_names: list):
        if available:
            self._ffmpeg_status_label.setText(L('✅ FFmpeg: Hazır  |  Encoder: {0}').format(encoder_info))
            self._ffmpeg_status_label.setStyleSheet("color: #27ae60; font-weight: bold; padding: 6px; background: rgba(39,174,96,0.1); border-radius: 4px;")
        else:
            self._ffmpeg_status_label.setText(L("⚠️ FFmpeg bulunamadı! Video kayıt çalışmayacak.\nİndirin: https://www.gyan.dev/ffmpeg/builds/"))
            self._ffmpeg_status_label.setStyleSheet("color: #e74c3c; font-weight: bold; padding: 6px; background: rgba(231,76,60,0.1); border-radius: 4px;")
            self._ffmpeg_status_label.setWordWrap(True)
            self._ffmpeg_status_label.setOpenExternalLinks(True)

        self._reload_microphone_devices(device_names)
        self._video_probe_thread = None

    def _apply_video_probe_failure(self, error: str):
        print(f"[VIDEO] FFmpeg probe hatası: {error}")
        self._ffmpeg_status_label.setText(L("⚠️ FFmpeg durumu kontrol edilemedi"))
        self._ffmpeg_status_label.setStyleSheet("color: #888; padding: 6px;")
        self._reload_microphone_devices([])
        self._video_probe_thread = None

    def _browse_images_folder(self):
        """Resim klasörü seç"""
        folder = QFileDialog.getExistingDirectory(
            self,
            self._tr("settings.security.choose_images_folder", "Resim klasörü seç"),
            self.txt_external_images_path.text() or str(Path.home())
        )
        if folder:
            self.txt_external_images_path.setText(folder)
        """Resim klasörü seç"""
        folder = QFileDialog.getExistingDirectory(
            self,
            self._tr("settings.security.choose_images_folder", "Resim klasörü seç"),
            self.txt_external_images_path.text() or str(Path.home())
        )
        if folder:
            self.txt_external_images_path.setText(folder)
    
    def _browse_tesseract_path(self):
        """Tesseract.exe dosyasını seç"""
        file, _ = QFileDialog.getOpenFileName(
            self,
            L("Tesseract.exe dosyasını seç"),
            self.txt_tesseract_path.text() or "C:/Program Files/Tesseract-OCR",
            "Executable Files (*.exe)"
        )
        if file:
            self.txt_tesseract_path.setText(file)
    
    def _browse_video_save_path(self):
        """Video kaydetme yolunu seç"""
        current_path = self.txt_video_save_path.text() or str(Path.home() / "Videos" / "ClipStack")
        path = QFileDialog.getExistingDirectory(
            self,
            L("Video Kaydetme Klasörünü Seç"),
            current_path
        )
        if path:
            self.txt_video_save_path.setText(path)
    
    def _check_totp_status(self):
        """TOTP durumunu kontrol et"""
        from ..totp_manager import TOTPManager
        
        totp = TOTPManager(self.settings)
        
        if not totp.is_available():
            self.btn_totp_setup.setEnabled(False)
            self.btn_totp_setup.setText(L("Kullanılamıyor"))
            self.btn_totp_setup.setToolTip(L("2FA bileşenleri bu kurulumda bulunamadı."))
            return
        
        if totp.is_enabled():
            self.btn_totp_setup.hide()
            self.btn_totp_remove.show()
            self.btn_totp_test.show()
            self.tgl_totp_on_startup.setEnabled(True)
            self.tgl_totp_hourly_lock.setEnabled(True)
            self.tgl_totp_for_sensitive.setEnabled(True)
        else:
            self.btn_totp_setup.setEnabled(True)
            self.btn_totp_setup.setText(L("2FA kur"))
            self.btn_totp_setup.setToolTip("")
            self.btn_totp_setup.show()
            self.btn_totp_remove.hide()
            self.btn_totp_test.hide()
            self.tgl_totp_on_startup.setEnabled(False)
            self.tgl_totp_hourly_lock.setEnabled(False)
            self.tgl_totp_for_sensitive.setEnabled(False)
    
    def _setup_totp(self):
        """TOTP kurulumu başlat"""
        from .totp_dialog import TOTPSetupDialog
        
        dialog = TOTPSetupDialog(self.settings, self)
        dialog.setup_complete.connect(self._check_totp_status)
        dialog.exec()
    
    def _remove_totp(self):
        """TOTP'yi kaldır"""
        from ..totp_manager import TOTPManager
        from .totp_dialog import TOTPVerifyDialog
        
        # Önce doğrulama iste
        verify_dialog = TOTPVerifyDialog(self.settings, self, L("2FA Kaldırma Onayı"))
        if verify_dialog.exec() and verify_dialog.is_verified():
            totp = TOTPManager(self.settings)
            if totp.disable():
                QMessageBox.information(
                    self,
                    L("Başarılı"),
                    L("✅ İki faktörlü doğrulama kaldırıldı.")
                )
                self._check_totp_status()
            else:
                QMessageBox.warning(
                    self,
                    L("Hata"),
                    L("❌ 2FA kaldırılamadı.")
                )
    
    def _test_totp(self):
        """TOTP doğrulamasını test et"""
        from .totp_dialog import TOTPVerifyDialog
        
        dialog = TOTPVerifyDialog(self.settings, self, "2FA Test")
        if dialog.exec() and dialog.is_verified():
            QMessageBox.information(
                self,
                L("Başarılı"),
                L("✅ Doğrulama başarılı!")
            )

    def _on_sound_select(self, idx: int):
        """Ses dosyası seçimi değişti"""
        data = self.cmb_sound.currentData()
        print(f"[SETTINGS] Ses seçimi değişti: idx={idx}, data={data}")
        
        if data == "__custom__":
            file, _ = QFileDialog.getOpenFileName(
                self, 
                self._tr("settings.reminders.choose_sound", "Ses dosyası seç"), 
                "", 
                "Audio Files (*.mp3 *.wav *.ogg)"
            )
            if file:
                print(f"[SETTINGS] Özel ses seçildi: {file}")
                # Sonsuz döngüyü önlemek için signal'i geçici olarak kes
                self.cmb_sound.blockSignals(True)
                
                # "__custom__" itemını kaldır ve yeni özel ses olarak ekle
                custom_idx = self.cmb_sound.count() - 1
                self.cmb_sound.removeItem(custom_idx)
                
                # Özel sesi ekle
                self.cmb_sound.addItem(L('⭐ Özel: {0}').format(Path(file).name), file)
                # "__custom__" seçeneğini tekrar ekle
                self.cmb_sound.addItem(self._tr("settings.reminders.sound_custom", "➕ Özel Ses Seç..."), "__custom__")
                
                # Yeni eklenen özel sesi seç (sondan 2. item)
                self.cmb_sound.setCurrentIndex(self.cmb_sound.count() - 2)
                
                # Signal'i tekrar aç
                self.cmb_sound.blockSignals(False)
                
                # Ayarlara kaydet VE HEMEN DISKE YAZ
                self.settings.set("reminder_sound_file", file)
                self.settings.save()  # ← HEMEN KAYDET!
                print(f"[SETTINGS] Ses kaydedildi ve diske yazıldı: {file}")
            else:
                print("[SETTINGS] Özel ses seçimi iptal edildi, default'a dönüyoruz")
                self.cmb_sound.blockSignals(True)
                self.cmb_sound.setCurrentIndex(0)
                self.cmb_sound.blockSignals(False)

    def _on_notification_type_change(self, idx: int):
        self._update_show_popup_state()

    def _on_show_popup_toggle(self, state: bool):
        if self.cmb_notification_type.currentData() == "app":
            self._last_app_popup_choice = state

    def _preview_reminder_popup(self):
        """Seçili konum ve animasyonla örnek bir hatırlatma göster (kaydetmeden)."""
        from .reminder_notification import ReminderNotificationDialog

        dlg = ReminderNotificationDialog(
            {"id": 0, "title": L("Örnek hatırlatma"), "description": L("Konum ve animasyon böyle görünecek.")},
            self.settings,
            position=self.cmb_popup_position.currentData(),
            animation=self.cmb_popup_animation.currentData(),
        )
        self._preview_popups = [d for d in getattr(self, "_preview_popups", []) if d is not None]
        self._preview_popups.append(dlg)
        dlg.finished.connect(lambda _r, d=dlg: self._preview_popups.remove(d) if d in self._preview_popups else None)
        dlg.show()

    def _update_show_popup_state(self):
        notif_type = self.cmb_notification_type.currentData()
        is_app = notif_type == "app"
        self.tgl_show_popup.setEnabled(is_app)
        for w in (getattr(self, "cmb_popup_position", None), getattr(self, "cmb_popup_animation", None),
                  getattr(self, "btn_preview_popup", None)):
            if w is not None:
                w.setEnabled(is_app)
        if not is_app:
            self.tgl_show_popup.setChecked(False)
        else:
            self.tgl_show_popup.setChecked(self._last_app_popup_choice)

    @staticmethod
    def _format_sound_label(sound_path: Path) -> str:
        name = sound_path.stem.replace("_", " ").replace("-", " ").strip()
        if name:
            name = " ".join(part.capitalize() for part in name.split())
        else:
            name = sound_path.name
        return f"🔔 {name}"

    def _test_reminder_sound(self):
        """Bildirim sesini test et"""
        try:
            sound_file = self.cmb_sound.currentData()
            current_text = self.cmb_sound.currentText()
            current_index = self.cmb_sound.currentIndex()
            
            print(f"[SETTINGS TEST] Test ediliyor:")
            print(f"  - Index: {current_index}")
            print(f"  - Text: {current_text}")
            print(f"  - Data: {sound_file}")
            
            if sound_file == "default" or not sound_file or sound_file == "":
                # Windows sistem sesi
                import winsound
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
                print("[SETTINGS TEST] Windows default ses çalındı")
            elif sound_file == "__custom__":
                # Özel dosya seçilmemiş
                print("[SETTINGS TEST] UYARI: Özel ses seçilmemiş!")
                QMessageBox.information(
                    self,
                    L("Bilgi"),
                    L("Lütfen önce bir ses dosyası seçin.")
                )
            else:
                # Özel ses dosyası
                from pathlib import Path
                sound_path = Path(sound_file)
                
                print(f"[SETTINGS TEST] Ses dosyası kontrol ediliyor:")
                print(f"  - Path: {sound_path}")
                print(f"  - Absolute: {sound_path.absolute()}")
                print(f"  - Exists: {sound_path.exists()}")
                
                if not sound_path.exists():
                    print(f"[SETTINGS TEST] HATA: Ses dosyası bulunamadı!")
                    QMessageBox.warning(
                        self,
                        self._tr("error.title", "Hata"),
                        self._tr("error.sound_not_found", "Ses dosyası bulunamadı:\n{file}", file=sound_file)
                    )
                    return

                if self._sound_tester is None and is_sound_backend_available():
                    try:
                        self._sound_tester = SoundPlayer(self)
                        self._sound_tester.playbackFailed.connect(self._on_sound_test_failed)
                    except Exception as init_error:
                        print(f"[SETTINGS TEST] QtMultimedia başlatılamadı: {init_error}")
                        self._sound_tester = None
                
                if self._sound_tester is not None:
                    try:
                        print("[SETTINGS TEST] QtMultimedia ile ses çalınıyor...")
                        self._sound_tester.stop()
                        self._sound_tester.play(sound_path)
                        return
                    except Exception as play_error:
                        print(f"[SETTINGS TEST] QtMultimedia hata verdi: {play_error}")
                        QMessageBox.warning(
                            self,
                            self._tr("error.sound_play", "Ses çalınamadı"),
                            str(play_error),
                        )
                        return

                if sound_path.suffix.lower() != ".wav":
                    print("[SETTINGS TEST] WAV olmayan dosya winsound ile çalınamaz.")
                    QMessageBox.information(
                        self,
                        self._tr("error.sound_unsupported", "Desteklenmeyen format"),
                        self._tr(
                            "error.sound_unsupported.detail",
                            "Bu sistemde yalnızca WAV dosyaları test edilebilir. QtMultimedia backend'i kullanılamıyor.",
                        ),
                    )
                    return

                import winsound
                print("[SETTINGS TEST] winsound ile WAV çalınıyor...")
                winsound.PlaySound(str(sound_path), winsound.SND_FILENAME)
                print("[SETTINGS TEST] ✓ Özel ses çalındı (winsound)")
        except Exception as e:
            print(f"[SETTINGS TEST] HATA: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.warning(
                self,
                self._tr("error.title", "Hata"),
                self._tr("error.sound_play", "Ses çalınamadı:\n{error}", error=str(e))
            )

    def _on_sound_test_failed(self, message: str) -> None:
        QMessageBox.warning(
            self,
            self._tr("settings.reminders.sound_error_title", "Ses çalınamadı"),
            self._tr(
                "settings.reminders.sound_error_body",
                "Seçilen ses dosyası çalınamadı:\n{error}",
                error=message,
            ),
        )

    def _tr(self, key: str, fallback: str) -> str:
        try:
            v = i18n.t(key)
        except Exception:
            v = ""
        return v if v and v != key else L(fallback)

    def refresh_texts(self):
        i18n.retranslate(self)
        self.setWindowTitle(self._tr("settings.title", "Ayarlar"))
        self.lbl_settings_title.setText(self._tr("settings.title", "Ayarlar"))
        self.lbl_settings_subtitle.setText(
            self._tr("settings.subtitle", "Pano tercihleri · anında uygulanır")
        )
        self.lbl_sidebar_hint.setText(
            self._tr("settings.autosave_hint", "Ayarlar otomatik kaydedilir")
        )
        self.btn_reset.setText(self._tr("settings.buttons.reset", "Varsayılana dön"))
        self.btn_ok.setText(self._tr("settings.buttons.done", "Tamam"))
        self.btn_apply.setText(self._tr("settings.buttons.apply", "Uygula"))
        self.btn_cancel.setText(self._tr("settings.buttons.cancel", "İptal"))

        for i, (glyph, title_key, title_fb, _sk, _sf) in enumerate(_NAV_META):
            if i < len(self._nav_buttons):
                self._nav_buttons[i].set_label(self._tr(title_key, title_fb))

        # Refresh current page header
        cur = self.stack.currentIndex()
        if 0 <= cur < len(_NAV_META):
            _g, tk, tf, sk, sf = _NAV_META[cur]
            self.lbl_page_title.setText(self._tr(tk, tf))
            self.lbl_page_subtitle.setText(self._tr(sk, sf))

        self.lbl_hotkey_help.setText(self._tr("settings.general.hotkey.help", "Genel kısayol tuşu (örn: windows+v, ctrl+shift+v, alt+space)"))
        self.btn_clear_hk.setText(self._tr("settings.general.hotkey.reset", "Sıfırla"))
        self.btn_clear_hk_paste.setText(self._tr("settings.general.hotkey.reset", "Sıfırla"))
        self.btn_clear_hk_quick_note.setText(self._tr("settings.general.hotkey.reset", "Sıfırla"))
        self.btn_clear_hk_screenshot.setText(self._tr("settings.general.hotkey.reset", "Sıfırla"))
        self.btn_clear_hk_ocr.setText(self._tr("settings.general.hotkey.reset", "Sıfırla"))
        self.btn_clear_hk_snip.setText(self._tr("settings.general.hotkey.reset", "Sıfırla"))

        if hasattr(self, "_row_startup"):
            self._row_startup.set_texts(
                self._tr("settings.general.launch_at_startup", "Windows ile başlat"),
                self._tr("settings.general.launch_at_startup.desc", "Windows oturum açıldığında uygulamayı sessizce başlat."),
            )
            self._row_lang.set_texts(
                self._tr("settings.general.language", "Dil"),
                self._tr("settings.general.language.desc", "Arayüz dili. İçerik mümkün olduğunda buna uyar."),
            )
            self._row_hotkey.set_texts(
                self._tr("settings.general.hotkey.label", "Ana kısayol tuşu"),
                self._tr("settings.general.hotkey.desc", "Pencereyi göstermek / gizlemek için kısayol."),
            )
            self._row_hotkey_paste.set_texts(
                self._tr("settings.general.hotkey_paste.label", "Son içeriği yapıştır"),
                self._tr("settings.general.hotkey_paste.desc", "Son kopyalanan içeriği doğrudan yapıştır."),
            )
            self._row_hotkey_paste_cycle.set_texts(
                self._tr("settings.general.hotkey_paste_cycle.label", "Hızlı yapıştır (döngü)"),
                self._tr("settings.general.hotkey_paste_cycle.desc", "Değiştirici tuşları basılı tutup son tuşa tekrar basarak önceki kopyalara geçin; bırakınca yapıştırılır."),
            )
            self._row_hotkey_paste_picker.set_texts(
                self._tr("settings.general.hotkey_paste_picker.label", "Yapıştırma menüsü"),
                self._tr("settings.general.hotkey_paste_picker.desc", "İmlecin yanında son kopyaları listeler; yön tuşları, fare veya 1-9 ile seçin."),
            )
            self._row_quick_paste_count.set_texts(
                self._tr("settings.general.quick_paste_count.label", "Hızlı yapıştırmada öğe sayısı"),
                self._tr("settings.general.quick_paste_count.desc", "Döngüde ve menüde gösterilecek son kopya sayısı."),
            )
            self._row_hotkey_quick_note.set_texts(
                self._tr("settings.general.hotkey_quick_note.label", "Hızlı not al"),
                self._tr("settings.general.hotkey_quick_note.desc", "Hızlı not penceresini aç."),
            )
            self._row_hotkey_screenshot.set_texts(
                self._tr("settings.general.hotkey_screenshot.label", "Tam ekran görüntüsü al"),
                self._tr("settings.general.hotkey_screenshot.desc", "Ekranın tamamının ekran görüntüsünü al."),
            )
            self._row_hotkey_ocr.set_texts(
                self._tr("settings.general.hotkey_ocr.label", "Ekran OCR (Yazı tanı)"),
                self._tr("settings.general.hotkey_ocr.desc", "Seçilen bölgedeki yazıyı tanı."),
            )
            self._row_hotkey_snip.set_texts(
                self._tr("settings.general.hotkey_snip.label", "Ekran Alıntısı (Lightshot)"),
                self._tr("settings.general.hotkey_snip.desc", "Bölgesel ekran alıntısı aracı."),
            )
        if hasattr(self, "_row_font"):
            self._row_font.set_texts(
                self._tr("settings.appearance.font", "Yazı tipi"),
                self._tr("settings.appearance.font.desc", "Arayüzde kullanılacak yazı tipi. Ayarlar kapanınca uygulanır."),
            )
        if hasattr(self, "_row_theme"):
            self._row_theme.set_texts(
                self._tr("settings.appearance.theme", "Tema"),
                self._tr("settings.appearance.theme.desc", "Uygulama renk teması."),
            )
            self._row_animations.set_texts(
                self._tr("settings.appearance.animations", "Animasyonları etkinleştir"),
                self._tr("settings.appearance.animations.desc", "Geçiş ve mikro animasyonları göster."),
            )

        self.btn_preview.setText(self._tr("settings.tray.preview", "Önizle"))
        self.btn_test_sound.setText(self._tr("settings.reminders.test_sound", "Test"))
        self.btn_test_sound.setToolTip(self._tr("settings.reminders.test_sound_hint", "Seçili hatırlatma sesini çal"))
        self.lbl_about_kicker.setText(self._tr("about.kicker", "PANO ÇALIŞMA ALANI"))
        self.lbl_title.setText("TaxClip")
        self.lbl_desc.setText(self._tr("about.desc",
            "A powerful clipboard manager for text, images, files, snippets, reminders, lists, and drawings. "
            "Includes OCR, screen tools, sensitive-data protection, encryption, and Windows Hello support."))
        self.lbl_update_title.setText(self._tr("about.updates", "Sürüm ve güncellemeler"))
        if is_packaged():
            self.lbl_update_status.setText(self._tr("store.updates", "Updates are managed by Microsoft Store."))
        self.btn_check_update.setText(self._tr("about.check_updates", "Güncellemeleri kontrol et"))
        self.btn_site.setText(self._tr("about.website", "Website"))
        self.btn_privacy.setText(self._tr("about.privacy", "Privacy policy"))
        self.btn_pat.setText(self._tr("about.patreon", "Patreon"))
        self.btn_coffee.setText(self._tr("about.support", "Destek ol"))

    # ---- Tema kartları ----
    def _theme_tile_colors(self) -> tuple:
        from PySide6.QtGui import QColor

        pal = self._settings_palette
        accent = QColor(pal.get("accent", "#3B82F6"))
        if accent.lightness() > 200:  # Koyu/Mono: beyaz vurgu yerine görünür halka
            accent = QColor(pal.get("toggle_on", "#3B82F6"))
        return pal.get("strong", "#F5F5F5"), pal.get("muted", "#9A9A9A"), accent.name(), pal.get("hover_border", "#4A4A4A")

    def _make_theme_card(self, key: str, label: str):
        tile = ThemeTile(label, theme_preview_pixmap(key, ThemeTile.PREVIEW_W, ThemeTile.PREVIEW_H))
        tile.set_colors(*self._theme_tile_colors())
        return tile

    def _refresh_theme_tile_colors(self):
        colors = self._theme_tile_colors()
        for tile in self.findChildren(ThemeTile):
            tile.set_colors(*colors)
        if getattr(self, "_theme_cards", None):
            self._sync_theme_cards()

    def _build_theme_grid(self) -> QWidget:
        from PySide6.QtWidgets import QGridLayout

        box = QWidget()
        box.setObjectName("ThemeGrid")
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 4, 0, 14)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(10)
        self._theme_cards = {}
        columns = 4
        items = list(THEMES)
        for i, (key, label) in enumerate(items):
            tile = self._make_theme_card(key, L(label))
            tile.clicked.connect(lambda _=False, k=key: self._select_theme_key(k))
            self._theme_cards[key] = tile
            grid.addWidget(tile, i // columns, i % columns)
        more = ThemeTile(L("Daha fazla tema"), more_themes_pixmap("#9A9A9A", ThemeTile.PREVIEW_W, ThemeTile.PREVIEW_H))
        more.set_colors(*self._theme_tile_colors())
        more.clicked.connect(self._open_more_themes)
        self._theme_more_card = more
        n = len(items)
        grid.addWidget(more, n // columns, n % columns)
        grid.setColumnStretch(columns, 1)
        self.cmb_theme.currentIndexChanged.connect(self._sync_theme_cards)
        self._sync_theme_cards()
        return box

    def _select_theme_key(self, key: str):
        idx = self.cmb_theme.findData(key)
        if idx >= 0:
            self.cmb_theme.setCurrentIndex(idx)
        self._sync_theme_cards()

    def _sync_theme_cards(self, *_):
        cards = getattr(self, "_theme_cards", None)
        if not cards:
            return
        from ..theme_presets import EXTRA_BY_KEY

        current = str(self.cmb_theme.currentData() or "default")
        for key, tile in cards.items():
            tile.setChecked(key == current)
        more = self._theme_more_card
        extra = EXTRA_BY_KEY.get(current)
        more.setChecked(extra is not None)
        size = (ThemeTile.PREVIEW_W, ThemeTile.PREVIEW_H)
        if extra is not None:
            more.set_preview(theme_preview_pixmap(current, *size), L(extra.name))
            more.setToolTip(L('{0} · daha fazla tema için tıkla').format(L(extra.name)))
        else:
            more.set_preview(more_themes_pixmap(self._settings_palette.get("secondary", "#C7C8CF"), *size),
                             L("Daha fazla tema"))

    def _open_more_themes(self):
        from PySide6.QtWidgets import QGridLayout, QScrollArea, QFrame
        from ..theme_presets import EXTRA_THEMES
        from .card_dialog import CardDialog

        self._sync_theme_cards()  # tıklama kartı geçici olarak işaretlemesin
        dlg = CardDialog(
            self,
            title=L("Daha Fazla Tema"),
            subtitle=L('{0} tema · seçince ayarlar penceresinde önizlenir').format(len(EXTRA_THEMES)),
            icon="palette",
            size=(780, 600),
            min_size=(600, 420),
        )
        lay = dlg.body_layout()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("ThemeMoreGrid")
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 8, 0)
        col.setSpacing(8)
        current = str(self.cmb_theme.currentData() or "")
        for title, dark in ((L("Koyu temalar"), True), (L("Açık temalar"), False)):
            col.addWidget(dlg.field_label(title.upper()))
            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(8)
            presets = [p for p in EXTRA_THEMES if p.dark == dark]
            for i, preset in enumerate(presets):
                card = self._make_theme_card(preset.key, L(preset.name))
                card.setChecked(preset.key == current)
                card.clicked.connect(lambda _=False, k=preset.key: (self._select_theme_key(k), dlg.accept()))
                grid.addWidget(card, i // 4, i % 4)
            grid.setColumnStretch(4, 1)
            col.addLayout(grid)
            col.addSpacing(6)
        col.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        dlg.exec()
        self._sync_theme_cards()

    def _build_tray_icon_grid(self) -> QWidget:
        """Tüm tepsi ikonlarını görülebilir kartlar halinde göster."""
        from PySide6.QtWidgets import QButtonGroup, QGridLayout, QToolButton

        box = QWidget()
        box.setObjectName("TrayIconGrid")
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 4, 0, 8)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self._tray_card_group = QButtonGroup(self)
        self._tray_card_group.setExclusive(True)
        self._tray_cards = []
        columns = 7
        card_w, card_h, gap = 94, 78, 8
        for i in range(self.cmb_tray.count()):
            data = self.cmb_tray.itemData(i)
            label = self.cmb_tray.itemText(i)
            # Emoji önekini at: kartta ikonun kendisi görünüyor
            parts = label.split(" ", 1)
            if len(parts) == 2 and not parts[0][:1].isalnum():
                label = parts[1]
            card = QToolButton()
            card.setObjectName("TrayIconCard")
            card.setCheckable(True)
            card.setCursor(Qt.PointingHandCursor)
            card.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            card.setFixedSize(card_w, card_h)
            card.setIconSize(QSize(30, 30))
            card.setText(label)
            card.setToolTip(label)
            if data == "__custom__":
                card.setText(self._tr("settings.tray.icon.custom_card", "Özel ikon"))
                card.setIcon(_plus_icon(self._settings_palette.get("secondary", "#C7C8CF")))
            else:
                card.setIcon(svg_icon(str(data), 64))
            card.clicked.connect(lambda _=False, idx=i: self._on_tray_card_clicked(idx))
            self._tray_card_group.addButton(card, i)
            self._tray_cards.append(card)
            grid.addWidget(card, i // columns, i % columns)
        grid.setColumnStretch(columns, 1)
        rows = (len(self._tray_cards) + columns - 1) // columns
        # Sayfa alçak olduğunda satırlar üst üste binmesin
        box.setFixedHeight(rows * card_h + (rows - 1) * gap + 12)
        self._sync_tray_cards()
        return box

    def _on_tray_card_clicked(self, idx: int):
        if self.cmb_tray.currentIndex() == idx and self.cmb_tray.itemData(idx) == "__custom__":
            self._on_tray_select(idx)  # Özel'e tekrar tıklayınca yeniden dosya seç
        self.cmb_tray.setCurrentIndex(idx)
        self._sync_tray_cards()

    def _sync_tray_cards(self, *_):
        cards = getattr(self, "_tray_cards", None)
        if not cards:
            return
        idx = self.cmb_tray.currentIndex()
        for i, card in enumerate(cards):
            card.setChecked(i == idx)
        if 0 <= idx < len(cards) and self.cmb_tray.itemData(idx) == "__custom__":
            path = str(self.settings.get("tray_icon", "") or "")
            if path and not path.startswith("assets/"):
                cards[idx].setIcon(svg_icon(path, 64))
                cards[idx].setText(Path(path).name[:16])

    def _on_tray_select(self, idx: int):
        data = self.cmb_tray.currentData()
        if data == "__custom__":
            file, _ = QFileDialog.getOpenFileName(
                self, self._tr("settings.tray.choose_icon", "İkon seç (.ico önerilir)"), "", "Icon (*.ico *.png *.svg)"
            )
            if file:
                self.settings.set("tray_icon", file)
                self.cmb_tray.setItemText(idx, f"{self._tr('settings.tray.custom_prefix', 'Özel')}: {Path(file).name}")
                self.cmb_tray.setCurrentIndex(idx)
            else:
                self.cmb_tray.setCurrentIndex(0)

    def _current_tray_icon_path(self) -> str:
        data = self.cmb_tray.currentData()
        if data == "__custom__":
            return str(self.settings.get("tray_icon", "") or "")
        return str(data or self.settings.get("tray_icon", "") or "")

    def _preview_tray_icon(self):
        path = self._current_tray_icon_path()
        if not path:
            return
        icon = svg_icon(path, 64)
        pix = icon.pixmap(64, 64)

        dlg = QDialog(self)
        dlg.setWindowTitle(self._tr("settings.tray.preview_title", "İkon önizleme"))
        v = QVBoxLayout(dlg)
        lbl = QLabel()
        if not pix.isNull():
            lbl.setPixmap(pix)
        else:
            lbl.setText(self._tr("settings.tray.preview_failed", "İkon yüklenemedi."))
        lbl.setAlignment(Qt.AlignCenter)
        v.addWidget(lbl)
        btn = QPushButton(self._tr("common.close", "Kapat"))
        btn.clicked.connect(dlg.accept)
        v.addWidget(btn, alignment=Qt.AlignCenter)
        dlg.exec()

    def _open_bulk_delete(self):
        from .bulk_delete_dialog import BulkDeleteDialog

        if self.storage is None:
            QMessageBox.warning(self, L("Toplu silme"), L("Depolama bağlantısı yok."))
            return

        def do_delete(targets: list):
            try:
                if "clips" in targets:
                    self.storage.clear_all()
                if "notes" in targets and hasattr(self.storage, "clear_notes"):
                    self.storage.clear_notes()
                if "reminders" in targets and hasattr(self.storage, "clear_reminders"):
                    self.storage.clear_reminders()
                if "snippets" in targets:
                    for sn in list(self.storage.list_snippets(limit=10000) or []):
                        try:
                            self.storage.delete_snippet(sn["id"])
                        except Exception:
                            pass
                if "todos" in targets:
                    for lst in list(self.storage.list_todo_lists(limit=10000) or []):
                        try:
                            self.storage.delete_todo_list(lst["id"])
                        except Exception:
                            pass
                if "drawings" in targets:
                    if hasattr(self.storage, "clear_all_drawings"):
                        self.storage.clear_all_drawings()
                    else:
                        for d in list(self.storage.list_drawings(limit=10000) or []):
                            try:
                                self.storage.delete_drawing(d["id"])
                            except Exception:
                                pass
                self._bulk_deleted = True
                QMessageBox.information(self, L("Toplu silme"), L("Seçilen içerikler silindi."))
            except Exception as e:
                QMessageBox.critical(self, L("Hata"), L('Silme sırasında hata: {0}').format(e))

        dlg = BulkDeleteDialog(self, on_delete=do_delete)
        dlg.exec()

    def _apply_common(self):
        previous_encryption = bool(self.settings.get("encrypt_data", False))
        requested_encryption = bool(self.tgl_encrypt.isChecked())
        if requested_encryption != previous_encryption:
            from ..utils_crypto import hash_password, verify_password

            prompt = L("Yeni veri şifresi:") if requested_encryption else L("Mevcut veri şifresi:")
            password, ok = QInputDialog.getText(self, L("Veri Şifreleme"), prompt, QLineEdit.Password)
            if not ok or not password:
                self.tgl_encrypt.setChecked(previous_encryption)
                return False

            if requested_encryption:
                confirm, confirmed = QInputDialog.getText(
                    self, L("Veri Şifreleme"), L("Yeni veri şifresini tekrar girin:"), QLineEdit.Password
                )
                if not confirmed or password != confirm:
                    QMessageBox.warning(self, L("Şifreleme"), L("Parolalar eşleşmedi."))
                    self.tgl_encrypt.setChecked(False)
                    return False
            else:
                stored_hash = str(self.settings.get("encryption_password_hash", "") or "")
                valid = verify_password(password, stored_hash) if stored_hash else self.storage.verify_encryption_password(password)
                if not valid:
                    QMessageBox.warning(self, L("Şifreleme"), L("Veri şifresi yanlış."))
                    self.tgl_encrypt.setChecked(True)
                    return False

            try:
                if self.storage is None:
                    raise RuntimeError(L("Depolama bağlantısı bulunamadı."))
                self.storage.migrate_encryption(password, requested_encryption)
            except Exception as exc:
                QMessageBox.critical(self, L("Şifreleme"), L('Mevcut veriler dönüştürülemedi:\n{0}').format(exc))
                self.tgl_encrypt.setChecked(previous_encryption)
                return False

            self.settings.set("encryption_key", password if requested_encryption else None)
            self.settings.set("encryption_password_hash", hash_password(password) if requested_encryption else "")

        self.settings.set("language", self.cmb_lang.currentData())
        self.settings.set("launch_at_startup", self.tgl_startup.isChecked())
        hk = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey.text() or "ctrl+shift+v")
        self.settings.set("hotkey", hk or "ctrl+shift+v")

        hk_paste = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_paste.text() or "")
        self.settings.set("hotkey_paste_last", hk_paste)
        self.settings.set("hotkey_paste_cycle", KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_paste_cycle.text() or ""))
        self.settings.set("hotkey_paste_picker", KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_paste_picker.text() or ""))
        self.settings.set("quick_paste_count", int(self.spn_quick_paste_count.value()))

        hk_quick = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_quick_note.text() or "")
        self.settings.set("hotkey_quick_note", hk_quick)

        hk_screenshot = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_screenshot.text() or "")
        self.settings.set("hotkey_screenshot", hk_screenshot)
        
        hk_ocr = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_ocr.text() or "")
        self.settings.set("hotkey_ocr", hk_ocr)

        hk_snip = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_snip.text() or "")
        self.settings.set("hotkey_snip", hk_snip)

        theme_key = self.cmb_theme.currentData()
        self.settings.set("theme", theme_key)
        self.settings.set("ui_font_family", str(self.cmb_font.currentData() or ""))
        self.settings.set("animations", self.tgl_animations.isChecked())

        self.settings.set("hide_after_copy", self.tgl_hide_after_copy.isChecked())
        self.settings.set("stay_on_top", self.tgl_stay_on_top.isChecked())
        self.settings.set("max_items", self.spn_max_items.value())
        self.settings.set("dedupe_window_ms", self.spn_dedupe_ms.value())
        self.settings.set("confirm_delete", self.tgl_confirm_delete.isChecked())
        self.settings.set("show_toast", self.tgl_toast.isChecked())

        self.settings.set("encrypt_data", requested_encryption)
        
        # TOTP ayarları
        self.settings.set("totp_on_startup", self.tgl_totp_on_startup.isChecked())
        self.settings.set("totp_hourly_lock", self.tgl_totp_hourly_lock.isChecked())
        self.settings.set("totp_for_sensitive", self.tgl_totp_for_sensitive.isChecked())
        
        # Hassas veri ayarları
        self.settings.set("sensitive_data_detection", self.tgl_sensitive_detection.isChecked())
        self.settings.set("mask_credit_cards", self.tgl_mask_credit_cards.isChecked())
        self.settings.set("mask_passwords", self.tgl_mask_passwords.isChecked())
        self.settings.set("mask_api_keys", self.tgl_mask_api_keys.isChecked())
        self.settings.set("mask_emails", self.tgl_mask_emails.isChecked())
        self.settings.set("mask_phones", self.tgl_mask_phones.isChecked())
        self.settings.set("mask_tc_ids", self.tgl_mask_tc_ids.isChecked())
        self.settings.set("mask_ibans", self.tgl_mask_ibans.isChecked())
        self.settings.set("block_sensitive_data", self.tgl_block_sensitive.isChecked())

        try:
            self.settings.set("auto_clear_clipboard_seconds", int(self.cmb_auto_clear.currentData() or 0))
            self.settings.set("exclude_apps_enabled", self.tgl_exclude_apps.isChecked())
            self.settings.set("excluded_apps", self.txt_excluded_apps.text().strip())
            self.settings.set("windows_hello_enabled", False)
            self.settings.set("biometric_lock_on_startup", False)
            self.settings.set("biometric_lock_timeout", int(self.spn_bio_timeout.value()))
        except Exception:
            pass
        
        self.settings.set("save_images_externally", self.tgl_save_images_externally.isChecked())
        self.settings.set("external_images_path", self.txt_external_images_path.text())
        self.settings.set("auto_delete_enabled", self.tgl_auto_delete.isChecked())
        self.settings.set("auto_delete_days", self.cmb_auto_delete.currentData())
        self.settings.set("auto_delete_keep_fav", self.tgl_keep_fav.isChecked())
        
        # OCR ayarları
        self.settings.set("ocr_enabled", self.tgl_ocr.isChecked())
        self.settings.set("ocr_language", self.cmb_ocr_language.currentData())
        self.settings.set("tesseract_path", self.txt_tesseract_path.text())
        
        # Video ayarları
        self.settings.set("video_save_path", self.txt_video_save_path.text())
        self.settings.set("video_quality", self.cmb_video_quality.currentData())
        self.settings.set("video_fps", self.cmb_video_fps.currentData())
        self.settings.set("video_bitrate", self.spn_video_bitrate.value())
        self.settings.set("video_record_mic", self.tgl_record_mic.isChecked())
        self.settings.set("video_microphone", self.cmb_microphone.currentData())
        
        hk_video_record = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_video_record.text() or "")
        self.settings.set("hotkey_video_record", hk_video_record)
        
        hk_instant_replay = KeyCaptureLineEdit.normalize_combo(self.txt_hotkey_instant_replay.text() or "")
        self.settings.set("hotkey_instant_replay", hk_instant_replay)
        
        self.settings.set("instant_replay_buffer_seconds", self.spn_replay_buffer.value())

        data = self.cmb_tray.currentData()
        if data and data != "__custom__":
            self.settings.set("tray_icon", data)
        self.settings.set("tray_notifications", self.tgl_tray_notifications.isChecked())

        # Hatırlatma ayarları
        self.settings.set("reminder_notification_type", self.cmb_notification_type.currentData())
        self.settings.set("reminder_show_popup", self.tgl_show_popup.isChecked())
        self.settings.set("reminder_popup_position", self.cmb_popup_position.currentData())
        self.settings.set("reminder_popup_animation", self.cmb_popup_animation.currentData())
        self.settings.set("reminder_sound_enabled", self.tgl_sound.isChecked())
        
        sound_data = self.cmb_sound.currentData()
        if sound_data and sound_data != "__custom__":
            self.settings.set("reminder_sound_file", sound_data)
        
        self.settings.set("reminder_auto_snooze", self.tgl_auto_snooze.isChecked())
        self.settings.set("reminder_snooze_minutes", self.spn_snooze_minutes.value())

        # Paylaşım sunucusu (whitelist doğrulaması)
        share_url = (self.txt_share_server.text() or "").strip() or "https://taxclip.com"
        try:
            from .item_preview_dialog import validate_share_server_url
            ok_url, share_base = validate_share_server_url(share_url)
            if ok_url:
                self.settings.set("share_server_url", share_base)
            else:
                # Geçersiz URL kaydedilmez; varsayılana düş
                self.settings.set("share_server_url", "https://taxclip.com")
                self.txt_share_server.setText("https://taxclip.com")
        except Exception:
            self.settings.set("share_server_url", "https://taxclip.com")

        if hasattr(self, "txt_share_api_key"):
            self.settings.set("share_api_key", self.txt_share_api_key.text().strip())

        self.settings.save()
        # Ayarlar penceresi temayı kendi üzerinde hemen gösterir. Uygulama
        # genelindeki tema, bu pencere kapanıp silindikten sonra uygulanır
        # (app.py). Pencere açıkken uygulamak ~700 ek widget'ı yeniden
        # stillendirdiği için arayüzü 1-3 sn donduruyordu.
        self._apply_settings_theme(str(theme_key or "default"))
        return True

    def _apply_and_emit(self):
        if self._apply_common():
            self.applied.emit()

    def _apply_and_close(self):
        if self._apply_common():
            self.applied.emit()
            self.accept()

    # ==================== SENKRONİZASYON METODLARI ====================
    
    def _export_to_json(self):
        """Tüm verileri JSON dosyasına aktar"""
        import json
        from datetime import datetime

        if not self._confirm_plain_backup(L("Şifresiz kaydet")):
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            self._tr("settings.sync.export_title", "Verileri Dışa Aktar"),
            f"taxclip_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            "JSON Files (*.json)"
        )
        
        if not file_path:
            return
            
        try:
            # Storage'dan verileri al
            from pathlib import Path
            from clipstack.storage import Storage
            data_dir = Path.home() / "AppData" / "Roaming" / "TaxClip"
            storage = Storage(data_dir / "taxclip.db", self.settings)
            
            export_data = {
                "version": "1.0",
                "exported_at": datetime.now().isoformat(),
                "clips": [],
                "notes": [],
                "reminders": [],
                "snippets": [],
                "todos": [],
                "drawings": [],
                "settings": {}
            }
            
            # Klipleri al
            clips = storage.list_items(limit=10000)
            for clip in clips:
                clip_entry = {
                    "id": clip.get("id"),
                    "item_type": clip.get("item_type"),
                    "text_content": clip.get("text_content"),
                    "html_content": clip.get("html_content"),
                    "favorite": clip.get("favorite"),
                    "created_at": clip.get("created_at"),
                    "ocr_text": clip.get("ocr_text")
                }
                # Resimleri base64 olarak ekle
                if clip.get("image_blob"):
                    import base64
                    clip_entry["image_base64"] = base64.b64encode(clip["image_blob"]).decode("utf-8")
                export_data["clips"].append(clip_entry)
            
            # Notları al
            notes = storage.list_notes(limit=10000)
            for note in notes:
                export_data["notes"].append({
                    "id": note.get("id"),
                    "title": note.get("title", ""),
                    "content": note.get("content"),
                    "created_at": note.get("created_at"),
                    "updated_at": note.get("updated_at")
                })
            
            # Hatırlatıcıları al
            reminders = storage.list_reminders(limit=10000)
            for rem in reminders:
                export_data["reminders"].append({
                    "id": rem.get("id"),
                    "title": rem.get("title"),
                    "description": rem.get("description"),
                    "reminder_time": rem.get("reminder_time"),
                    "repeat": rem.get("repeat_type"),
                    "completed": rem.get("completed")
                })
            
            # Snippetları al
            snippets = storage.list_snippets(limit=10000)
            for snip in snippets:
                export_data["snippets"].append({
                    "id": snip.get("id"),
                    "title": snip.get("title"),
                    "content": snip.get("code"),
                    "language": snip.get("language"),
                    "tags": snip.get("tags"),
                    "created_at": snip.get("created_at")
                })
            
            # Todoları al
            todos = storage.list_todos()
            for todo in todos:
                export_data["todos"].append({
                    "id": todo.get("id"),
                    "title": todo.get("content"),  # todos tablosunda 'content' kullanılıyor
                    "completed": todo.get("completed"),
                    "list_id": todo.get("list_id"),
                    "created_at": todo.get("created_at")
                })
            
            # Çizimleri al
            drawings = storage.list_drawings(limit=10000)
            for drawing in drawings:
                export_data["drawings"].append({
                    "id": drawing.get("id"),
                    "title": drawing.get("title"),
                    "image_data": drawing.get("image"),  # list_drawings 'image' olarak dönüyor
                    "created_at": drawing.get("created_at")
                })
            
            # Ayarları al
            all_settings = self.settings._data.copy() if hasattr(self.settings, '_data') else {}
            # Hassas verileri çıkar
            safe_settings = {k: v for k, v in all_settings.items() 
                           if not any(x in k.lower() for x in ['password', 'secret', 'key', 'token'])}
            export_data["settings"] = safe_settings
            
            # JSON'a yaz
            from ..backup_crypto import serialize_backup
            backup_password = self.settings.get("encryption_key") if self.settings.get("encrypt_data", False) else None
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(serialize_backup(export_data, backup_password))
            
            total_items = (len(export_data["clips"]) + len(export_data["notes"]) + 
                          len(export_data["reminders"]) + len(export_data["snippets"]) + 
                          len(export_data["todos"]) + len(export_data["drawings"]))
            
            QMessageBox.information(
                self,
                self._tr("settings.sync.export_success", "Dışa Aktarma Başarılı"),
                L('✅ {0} öğe başarıyla dışa aktarıldı!\n\n📁 {1}').format(total_items, file_path)
            )
            
        except Exception as e:
            QMessageBox.critical(
                self,
                self._tr("settings.sync.export_error", "Dışa Aktarma Hatası"),
                L('❌ Dışa aktarma başarısız:\n{0}').format(str(e))
            )
    
    def _confirm_plain_backup(self, action_text: str) -> bool:
        """Veri şifrelemesi kapalıyken yedek düz metindir; önce açıkça sor."""
        if self.settings.get("encrypt_data", False) and self.settings.get("encryption_key"):
            return True
        mb = QMessageBox(self)
        mb.setIcon(QMessageBox.Warning)
        mb.setWindowTitle(L("Yedek şifrelenmeyecek"))
        mb.setText(L("Veri şifrelemesi kapalı olduğu için yedek düz metin olarak kaydedilir. Dosyayı açan herkes pano geçmişinizi ve notlarınızı okuyabilir."))
        mb.setInformativeText(L("Şifreli yedek için önce Güvenlik bölümünden veri şifrelemesini açın."))
        btn_go = mb.addButton(action_text, QMessageBox.AcceptRole)
        btn_cancel = mb.addButton(L("İptal"), QMessageBox.RejectRole)
        mb.setDefaultButton(btn_cancel)
        mb.exec()
        return mb.clickedButton() is btn_go

    def _import_from_json(self):
        """JSON dosyasından verileri içe aktar"""
        import json
        
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self._tr("settings.sync.import_title", "Verileri İçe Aktar"),
            "",
            "JSON Files (*.json)"
        )
        
        if not file_path:
            return
        
        # Onay iste
        reply = QMessageBox.question(
            self,
            self._tr("settings.sync.import_confirm_title", "İçe Aktarma Onayı"),
            self._tr("settings.sync.import_confirm_msg", 
                    "⚠️ Mevcut verileriniz korunacak, yeni veriler eklenecek.\n\nDevam etmek istiyor musunuz?"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply != QMessageBox.Yes:
            return
            
        try:
            from ..backup_crypto import MAX_BACKUP_BYTES, deserialize_backup
            if Path(file_path).stat().st_size > MAX_BACKUP_BYTES:
                raise ValueError(L("Yedek dosyası izin verilen boyutu aşıyor."))
            with open(file_path, 'r', encoding='utf-8') as f:
                raw_backup = f.read(MAX_BACKUP_BYTES + 1)
            backup_password = self.settings.get("encryption_key") if self.settings.get("encrypt_data", False) else None
            import_data = deserialize_backup(raw_backup, backup_password)
            
            from pathlib import Path
            from clipstack.storage import Storage
            data_dir = Path.home() / "AppData" / "Roaming" / "TaxClip"
            storage = Storage(data_dir / "taxclip.db", self.settings)
            
            imported_counts = {
                "clips": 0,
                "notes": 0,
                "reminders": 0,
                "snippets": 0,
                "todos": 0,
                "drawings": 0
            }
            
            # Klipleri içe aktar
            from clipstack.storage import ClipItemType
            for clip in import_data.get("clips", []):
                try:
                    item_type_val = clip.get("item_type", 1)
                    item_type = ClipItemType(item_type_val) if isinstance(item_type_val, int) else ClipItemType.TEXT
                    text_content = clip.get("text_content") or clip.get("content", "")
                    html_content = clip.get("html_content")
                    image_bytes = None
                    if clip.get("image_base64"):
                        import base64
                        image_bytes = base64.b64decode(clip["image_base64"])
                    created_at = clip.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    storage.add_item(
                        item_type=item_type,
                        text=text_content,
                        image_bytes=image_bytes,
                        html=html_content,
                        created_at=created_at,
                        ocr_text=clip.get("ocr_text")
                    )
                    imported_counts["clips"] += 1
                except Exception:
                    pass
            
            # Notları içe aktar
            for note in import_data.get("notes", []):
                try:
                    from datetime import datetime
                    storage.add_note(
                        content=note.get("content", ""),
                        created_at=note.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    )
                    imported_counts["notes"] += 1
                except:
                    pass
            
            # Hatırlatıcıları içe aktar
            for rem in import_data.get("reminders", []):
                try:
                    storage.add_reminder(
                        title=rem.get("title", L("İçe Aktarılan Hatırlatıcı")),
                        description=rem.get("description", ""),
                        reminder_time=rem.get("reminder_time"),
                        repeat_type=rem.get("repeat", "none")
                    )
                    imported_counts["reminders"] += 1
                except:
                    pass
            
            # Snippetları içe aktar
            for snip in import_data.get("snippets", []):
                try:
                    storage.add_snippet(
                        title=snip.get("title", L("İçe Aktarılan Snippet")),
                        code=snip.get("content", ""),
                        language=snip.get("language", "text"),
                        tags=snip.get("tags", "")
                    )
                    imported_counts["snippets"] += 1
                except:
                    pass
            
            # Todoları içe aktar (varsayılan liste id=1)
            for todo in import_data.get("todos", []):
                try:
                    storage.add_todo(
                        list_id=1,  # Varsayılan liste
                        content=todo.get("title", "") or todo.get("content", L("İçe Aktarılan Görev"))
                    )
                    imported_counts["todos"] += 1
                except:
                    pass
            
            # Çizimleri içe aktar
            for drawing in import_data.get("drawings", []):
                try:
                    storage.add_drawing(
                        image_data=drawing.get("image_data", ""),
                        title=drawing.get("title", L("İçe Aktarılan Çizim"))
                    )
                    imported_counts["drawings"] += 1
                except:
                    pass
            
            total = sum(imported_counts.values())
            
            QMessageBox.information(
                self,
                self._tr("settings.sync.import_success", "İçe Aktarma Başarılı"),
                L('✅ Toplam {0} öğe başarıyla içe aktarıldı!\n\n📋 Klipler: {1}\n📝 Notlar: {2}\n⏰ Hatırlatıcılar: {3}\n💻 Snippetlar: {4}\n✅ Görevler: {5}\n🎨 Çizimler: {6}').format(total, imported_counts['clips'], imported_counts['notes'], imported_counts['reminders'], imported_counts['snippets'], imported_counts['todos'], imported_counts['drawings'])
            )
            
        except json.JSONDecodeError:
            QMessageBox.critical(
                self,
                self._tr("settings.sync.import_error", "İçe Aktarma Hatası"),
                L("❌ Geçersiz JSON dosyası!")
            )
        except Exception as e:
            QMessageBox.critical(
                self,
                self._tr("settings.sync.import_error", "İçe Aktarma Hatası"),
                L('❌ İçe aktarma başarısız:\n{0}').format(str(e))
            )
    
    def _connect_google_drive(self):
        """Google Drive'a bağlan/bağlantıyı kes"""
        from clipstack.gdrive_sync import GoogleDriveSync
        
        sync = GoogleDriveSync(self.settings)
        
        if sync.is_connected():
            # Bağlantıyı kes
            reply = QMessageBox.question(
                self,
                self._tr("settings.sync.gdrive_disconnect_title", "Bağlantıyı Kes"),
                self._tr("settings.sync.gdrive_disconnect_msg", "Google Drive bağlantısını kesmek istediğinize emin misiniz?"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                success, msg = sync.disconnect()
                if success:
                    QMessageBox.information(self, L("Başarılı"), L("✅ Bağlantı kesildi"))
                else:
                    QMessageBox.warning(self, L("Hata"), f"❌ {msg}")
        else:
            # Bağlan
            if not sync.is_available():
                QMessageBox.warning(
                    self,
                    self._tr("settings.sync.gdrive_not_available", "Eksik Kütüphane"),
                    L("Google Drive entegrasyonu için aşağıdaki kütüphaneler gerekli:\n\n"
                    "pip install google-auth-oauthlib google-api-python-client\n\n"
                    "Şimdilik JSON dışa/içe aktarma özelliklerini kullanabilirsiniz.")
                )
                return
            
            # OAuth akışını başlat
            success, msg = sync.connect()
            
            if success:
                QMessageBox.information(
                    self,
                    self._tr("settings.sync.gdrive_connected", "Bağlandı"),
                    f"✅ {msg}"
                )
            else:
                QMessageBox.warning(
                    self,
                    self._tr("settings.sync.gdrive_error", "Bağlantı Hatası"),
                    f"❌ {msg}"
                )
        
        self._check_gdrive_status()
    
    def _check_gdrive_status(self):
        """Google Drive bağlantı durumunu kontrol et"""
        from clipstack.gdrive_sync import GoogleDriveSync
        
        sync = GoogleDriveSync(self.settings)
        self._set_gdrive_state(sync.is_connected())

    def _set_gdrive_state(self, connected: bool | None):
        """None: kontrol ediliyor, True/False: bağlı/bağlı değil."""
        if connected is None:
            text = self._tr("settings.sync.gdrive.checking", "Bağlantı durumu kontrol ediliyor…")
        elif connected:
            text = self._tr("settings.sync.gdrive.connected", "Bağlı · Yedekler Drive'daki TaxClip klasörüne yüklenir.")
        else:
            text = self._tr("settings.sync.gdrive.disconnected", "Bağlı değil · Yedekleri Drive'a yüklemek için hesabınızı bağlayın.")
        self.lbl_gdrive_status.setText(text)
        self.lbl_gdrive_status.setVisible(True)
        self.btn_gdrive_connect.setText(
            self._tr("settings.sync.gdrive.disconnect", "Bağlantıyı kes") if connected
            else self._tr("settings.sync.gdrive.connect", "Bağlan")
        )
        self.btn_gdrive_connect.setEnabled(connected is not None)
        self.btn_sync_now.setEnabled(bool(connected))

    def _last_backup_description(self) -> str:
        base = self._tr("settings.sync.backup_now.desc", "Tüm verilerin güncel bir yedeğini Google Drive'a yükler.")
        raw = str(self.settings.get("last_gdrive_backup_at", "") or "")
        try:
            from datetime import datetime
            when = datetime.fromisoformat(raw).strftime("%d.%m.%Y %H:%M") if raw else ""
        except ValueError:
            when = ""
        last = when or self._tr("settings.sync.backup_now.never", "hiç")
        return f"{base} {self._tr('settings.sync.backup_now.last', 'Son yedekleme')}: {last}"

    def _check_gdrive_status_async(self):
        if self._gdrive_status_thread and self._gdrive_status_thread.isRunning():
            return

        self._set_gdrive_state(None)

        thread = GoogleDriveStatusThread(self)
        thread.status_ready.connect(self._apply_gdrive_status)
        thread.status_failed.connect(self._apply_gdrive_status_failure)
        thread.finished.connect(thread.deleteLater)
        self._gdrive_status_thread = thread
        thread.start()

    def _apply_gdrive_status(self, connected: bool):
        self._set_gdrive_state(bool(connected))
        self._gdrive_status_thread = None

    def _apply_gdrive_status_failure(self, error: str):
        print(f"[GDRIVE] Durum kontrol hatası: {error}")
        self._set_gdrive_state(False)
        self._gdrive_status_thread = None
    
    def _sync_now(self):
        """Manuel senkronizasyon başlat - Google Drive'a yedekle"""
        from clipstack.gdrive_sync import GoogleDriveSync
        
        sync = GoogleDriveSync(self.settings)
        
        if not sync.is_connected():
            QMessageBox.warning(
                self,
                self._tr("settings.sync.not_connected", "Bağlı Değil"),
                L("Önce Google Drive'a bağlanmalısınız.")
            )
            return

        if not self._confirm_plain_backup(L("Google Drive'a yükle")):
            return
        
        try:
            # Export verilerini hazırla
            import json
            from datetime import datetime
            from pathlib import Path
            from clipstack.storage import Storage
            
            data_dir = Path.home() / "AppData" / "Roaming" / "TaxClip"
            storage = Storage(data_dir / "taxclip.db", self.settings)
            
            export_data = {
                "version": "1.0",
                "exported_at": datetime.now().isoformat(),
                "clips": [],
                "notes": [],
                "reminders": [],
                "snippets": [],
                "todos": [],
                "drawings": []
            }
            
            # Verileri topla
            clips = storage.list_items(limit=10000)
            for clip in clips:
                clip_entry = {
                    "id": clip.get("id"),
                    "item_type": clip.get("item_type"),
                    "text_content": clip.get("text_content"),
                    "html_content": clip.get("html_content"),
                    "favorite": clip.get("favorite"),
                    "created_at": clip.get("created_at"),
                    "ocr_text": clip.get("ocr_text")
                }
                if clip.get("image_blob"):
                    import base64
                    clip_entry["image_base64"] = base64.b64encode(clip["image_blob"]).decode("utf-8")
                export_data["clips"].append(clip_entry)
            
            export_data["notes"] = storage.list_notes(limit=10000)
            export_data["reminders"] = storage.list_reminders(limit=10000)
            export_data["snippets"] = storage.list_snippets(limit=10000)
            export_data["todos"] = storage.list_todos()
            export_data["drawings"] = storage.list_drawings(limit=10000)
            
            from ..backup_crypto import serialize_backup
            backup_password = self.settings.get("encryption_key") if self.settings.get("encrypt_data", False) else None
            json_data = serialize_backup(export_data, backup_password)
            
            # Google Drive'a yükle
            success, result = sync.upload_backup(json_data)
            
            if success:
                self.settings.set("last_gdrive_backup_at", datetime.now().isoformat(timespec="seconds"))
                try:
                    self.settings.save()
                except Exception:
                    pass
                self.lbl_last_sync.setText(self._last_backup_description())
                QMessageBox.information(
                    self,
                    self._tr("settings.sync.sync_success", "Senkronizasyon Başarılı"),
                    L("✅ Veriler Google Drive'a yedeklendi!\n\nDosya ID: {0}").format(result)
                )
            else:
                QMessageBox.warning(
                    self,
                    self._tr("settings.sync.sync_error", "Senkronizasyon Hatası"),
                    f"❌ {result}"
                )
        
        except Exception as e:
            QMessageBox.critical(
                self,
                self._tr("settings.sync.sync_error", "Senkronizasyon Hatası"),
                L('❌ Senkronizasyon başarısız:\n{0}').format(str(e))
            )

    def _check_for_updates(self):
        """GitHub'dan güncelleme kontrolü yap"""
        if is_packaged():
            return
        from ..updater import Updater, show_update_dialog
        
        self.btn_check_update.setEnabled(False)
        self.lbl_update_status.setText(L("⏳ Kontrol ediliyor..."))
        
        self._updater = Updater(self.settings, self)
        
        def on_update_available(update_info):
            self.btn_check_update.setEnabled(True)
            self.lbl_update_status.setText(L('✅ v{0} mevcut!').format(update_info['version']))
            self.lbl_update_status.setStyleSheet("color: #4CAF50; font-weight: bold;")
            show_update_dialog(self, update_info, self._updater)
        
        def on_no_update():
            self.btn_check_update.setEnabled(True)
            self.lbl_update_status.setText(L("✓ Güncel"))
            self.lbl_update_status.setStyleSheet("color: #4CAF50;")
        
        def on_check_failed(error):
            self.btn_check_update.setEnabled(True)
            self.lbl_update_status.setText(L("❌ Kontrol başarısız"))
            self.lbl_update_status.setStyleSheet("color: #f44336;")
            print(f"[UPDATE] Kontrol hatası: {error}")
        
        # Sinyalleri Updater üzerinden bağla (thread check_for_updates'te oluşturulur)
        self._updater.update_available.connect(on_update_available)
        self._updater.update_failed.connect(on_check_failed)
        
        # Önce check başlat (thread oluşturulur)
        self._updater.check_for_updates(silent=False)
        
        # Şimdi thread oluşturuldu, no_update sinyalini bağla
        if self._updater._checker_thread:
            self._updater._checker_thread.no_update.connect(on_no_update)
            self._updater._checker_thread.check_failed.connect(on_check_failed)
