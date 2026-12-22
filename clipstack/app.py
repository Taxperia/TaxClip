from __future__ import annotations

import sys
import hmac
import traceback
from pathlib import Path

from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QMessageBox, QInputDialog, QLineEdit, QWidget
from PySide6.QtGui import QIcon, QAction, QScreen, QPixmap, QGuiApplication
from PySide6.QtCore import Qt, QTimer, QObject, Signal, QElapsedTimer, QDateTime, QByteArray, QBuffer, QIODevice, QEvent

from .clipboard_watcher import ClipboardWatcher
from .ui.main_window import HistoryWindow
from .ui.settings_dialog import SettingsDialog
from .storage import Storage
from .settings import Settings
from .startup import set_launch_at_startup, is_launch_at_startup
from .windows_package import is_packaged
from .utils import resource_path, notify_tray, svg_icon, copy_to_clipboard_safely
from .hotkey import HotkeyManager
from .i18n import i18n, L
from .sensitive_detector import ensure_sensitive_access
from .theme_manager import theme_manager

from .reminder_manager import ReminderManager
from .sound_player import SoundPlayer, is_sound_backend_available, get_sound_backend_error
from .ui.reminder_notification import ReminderNotificationDialog

def _set_windows_app_user_model_id(appid: str):
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(appid)
        except Exception:
            pass


def _is_fullscreen_foreground_app(*, ignored_pid: int | None = None) -> bool:
    if not sys.platform.startswith("win"):
        return False

    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", wintypes.LONG),
                ("top", wintypes.LONG),
                ("right", wintypes.LONG),
                ("bottom", wintypes.LONG),
            ]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", RECT),
                ("rcWork", RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False

        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return False

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if ignored_pid and pid.value == ignored_pid:
            return False

        rect = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False

        monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if not monitor:
            return False

        monitor_info = MONITORINFO()
        monitor_info.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(monitor_info)):
            return False

        tolerance = 8
        return (
            abs(rect.left - monitor_info.rcMonitor.left) <= tolerance
            and abs(rect.top - monitor_info.rcMonitor.top) <= tolerance
            and abs(rect.right - monitor_info.rcMonitor.right) <= tolerance
            and abs(rect.bottom - monitor_info.rcMonitor.bottom) <= tolerance
        )
    except Exception:
        return False


class HotkeyBridge(QObject):
    trigger = Signal()
    paste_last = Signal()
    paste_cycle = Signal()
    paste_picker = Signal()
    quick_note = Signal()
    screenshot = Signal()
    ocr = Signal()
    snip = Signal()
    video_record = Signal()
    instant_replay = Signal()


class _SettingsConstructionGuard(QObject):
    """Prevent child controls from flashing as native windows during setup."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active = False
        self._owner = None
        self._blocked = []

    def begin(self, owner: QWidget):
        self._owner = owner
        self._blocked.clear()
        self._active = True

    def finish(self, dialog=None):
        self._active = False
        blocked = list(self._blocked)
        self._blocked.clear()
        self._owner = None

        for widget in blocked:
            try:
                widget.hide()
                parent = widget.parentWidget()
                if parent is not None and widget is not dialog:
                    # QWidget.setParent(parent) preserves Qt.Window. Reset the
                    # type explicitly before the dialog is made visible.
                    if widget.isWindow():
                        widget.setParent(parent, Qt.WindowType.Widget)
                    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
                    widget.show()
                else:
                    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
            except RuntimeError:
                # The temporary control may already have been deleted.
                pass

    def eventFilter(self, watched, event):
        if not self._active or event.type() != QEvent.Type.Show:
            return False
        if not isinstance(watched, QWidget) or not watched.isWindow():
            return False
        if watched is self._owner or watched.objectName() == "SettingsDialog":
            return False

        try:
            print(
                "[WINDOW GUARD] Beklenmeyen üst-seviye widget engellendi: "
                f"{type(watched).__name__} object={watched.objectName()!r} "
                f"title={watched.windowTitle()!r}"
            )
            watched.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            watched.hide()
            if watched not in self._blocked:
                self._blocked.append(watched)
        except RuntimeError:
            pass
        return True


def _system_idle_seconds() -> float:
    """Son klavye/fare girişinden bu yana geçen süre."""
    if not sys.platform.startswith("win"):
        return 0.0
    try:
        import ctypes
        from ctypes import wintypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return 0.0


class TrayApp:
    def __init__(self):

        if not is_packaged():
            _set_windows_app_user_model_id("TaxClip.Taxperia")

        self.app = QApplication(sys.argv)
        self.app.setApplicationName("TaxClip")
        self.app.setApplicationDisplayName("TaxClip")
        self.app.setOrganizationName("Miyotu")
        self.app.setQuitOnLastWindowClosed(False)
        self._settings_construction_guard = _SettingsConstructionGuard(self.app)
        self.app.installEventFilter(self._settings_construction_guard)

        data_dir = Path.home() / "AppData" / "Roaming" / "TaxClip"
        data_dir.mkdir(parents=True, exist_ok=True)

        self.settings = Settings(data_dir / "settings.json")
        self.settings.load()

        # Eski sürümlerdeki Windows Hello seçeneği gerçek kimlik doğrulaması
        # yapmıyordu. Sahte güvenlik sunmak yerine eski ayarı güvenli biçimde
        # kapat; kullanıcı TOTP veya şifreleme parolasını kullanabilir.
        self._unsafe_hello_setting_removed = bool(self.settings.get("windows_hello_enabled", False))
        if self._unsafe_hello_setting_removed:
            self.settings.set("windows_hello_enabled", False)
            self.settings.set("biometric_lock_on_startup", False)
            self.settings.set("biometric_lock_timeout", 0)
            self.settings.save()

        self.storage = Storage(data_dir / "taxclip.db", self.settings)
        if self.settings.load_failed:
            self._restore_protection_after_settings_loss()

        try:
            i18n.load_language(self.settings.get("language", "tr"))
        except Exception:
            pass
        try:
            theme_manager.apply(
                self.settings.get("theme", "default"),
                font_family=self.settings.get("ui_font_family", "") or "",
            )
        except Exception:
            pass

        self.app_icon = self._resolve_app_icon()
        tray_icon = self._resolve_tray_icon()
        self.app.setWindowIcon(self.app_icon)

        self.window = HistoryWindow(self.storage, self.settings)
        self.window.setWindowIcon(self.app_icon)
        self.window.set_open_settings_handler(self.open_settings)
        
        self.is_locked = False
        
        # TOTP (Google Authenticator) kontrolü
        if self.settings.get("totp_on_startup", False):
            from .totp_manager import TOTPManager
            totp = TOTPManager(self.settings)
            if not totp.is_enabled():
                QMessageBox.warning(None, L("Erişim Reddedildi"), L("2FA ayarı açık ancak güvenli anahtar bulunamadı."))
                sys.exit(1)
            from .ui.totp_dialog import TOTPVerifyDialog
            totp_dlg = TOTPVerifyDialog(self.settings, None, L("Uygulama Girişi"))
            if not (totp_dlg.exec() and totp_dlg.is_verified()):
                QMessageBox.warning(None, L("Erişim Reddedildi"), L("2FA doğrulaması başarısız."))
                sys.exit(1)

        if self.settings.get("encrypt_data", False):
            password, ok = QInputDialog.getText(None, L("Şifre"), L("Veri şifrenizi girin:"), QLineEdit.Password)
            if ok and password:
                from .utils_crypto import hash_password, verify_password
                stored_hash = str(self.settings.get("encryption_password_hash", "") or "")
                password_ok = verify_password(password, stored_hash) if stored_hash else self.storage.verify_encryption_password(password)
                if not password_ok:
                    QMessageBox.warning(None, L("Erişim Reddedildi"), L("Veri şifresi yanlış."))
                    sys.exit(1)
                self.settings.set("encryption_key", password)
                if not stored_hash:
                    self.settings.set("encryption_password_hash", hash_password(password))
                    self.settings.save()
                try:
                    self.storage.encrypt_plain_metadata()
                except Exception as exc:
                    print(f"[STORAGE] Kart bilgileri şifrelenemedi: {exc}")
            else:
                QMessageBox.warning(None, L("Hata"), L("Şifre girilmedi, uygulama kapatılıyor."))
                sys.exit(1)

        self.tray = QSystemTrayIcon(tray_icon, self.app)
        self.menu = QMenu()

        self.action_show = QAction(self.menu)
        self.action_show.triggered.connect(self.toggle_window)
        self.menu.addAction(self.action_show)

        self.action_settings = QAction(self.menu)
        self.action_settings.triggered.connect(self.open_settings)
        self.menu.addAction(self.action_settings)

        self.action_pause = QAction(self.menu, checkable=True)
        self.action_pause.setChecked(self.settings.get("pause_recording", False))
        self.action_pause.triggered.connect(self.toggle_pause)
        self.menu.addAction(self.action_pause)

        # Gizli pano / geçici duraklatma
        self.menu_secret = self.menu.addMenu(L("Gizli Pano"))
        for label, minutes in ((L("5 dakika"), 5), (L("15 dakika"), 15), (L("30 dakika"), 30)):
            act = QAction(L('Kaydı {0} duraklat').format(label), self.menu_secret)
            act.triggered.connect(lambda checked=False, m=minutes: self.pause_for_minutes(m))
            self.menu_secret.addAction(act)
        act_reboot = QAction(L("Yeniden başlatılana kadar duraklat"), self.menu_secret)
        act_reboot.triggered.connect(self.pause_until_reboot)
        self.menu_secret.addAction(act_reboot)
        act_resume = QAction(L("Kayda devam et"), self.menu_secret)
        act_resume.triggered.connect(lambda: self.toggle_pause(False))
        self.menu_secret.addAction(act_resume)

        self.action_compact = QAction(L("Kompakt panel"), self.menu)
        self.action_compact.triggered.connect(self.show_compact_panel)
        self.menu.addAction(self.action_compact)

        self.action_startup = QAction(self.menu, checkable=True)
        self.action_startup.setChecked(self.settings.get("launch_at_startup", True))
        self.action_startup.triggered.connect(self.toggle_startup)
        self.menu.addAction(self.action_startup)

        self.menu.addSeparator()
        
        self.action_screenshot = QAction(self.menu)
        self.action_screenshot.triggered.connect(self.open_snip_tool)
        self.menu.addAction(self.action_screenshot)

        self.menu.addSeparator()
        self.action_exit = QAction(self.menu)
        self.action_exit.triggered.connect(self.exit_app)
        self.menu.addAction(self.action_exit)

        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

        self._refresh_texts()
        i18n.languageChanged.connect(self._refresh_texts)

        self.clipboard_watcher = ClipboardWatcher(self.app.clipboard(), self.storage, self.settings)
        try:
            self.clipboard_watcher.item_added.connect(self.window.on_item_added)
        except Exception:
            pass

        self._hotkey_bridge = HotkeyBridge()
        self._hotkey_bridge.trigger.connect(self.toggle_window)
        self._hotkey_bridge.paste_last.connect(self.paste_last_item)
        self._hotkey_bridge.paste_cycle.connect(self._on_paste_cycle)
        self._hotkey_bridge.paste_picker.connect(self._on_paste_picker)
        self._hotkey_bridge.quick_note.connect(self.quick_note_dialog)
        self._hotkey_bridge.screenshot.connect(self.capture_screenshot)
        self._hotkey_bridge.ocr.connect(self.on_ocr_hotkey)
        self._hotkey_bridge.snip.connect(self.open_snip_tool)
        self._hotkey_bridge.video_record.connect(self._toggle_video_recording)
        self._hotkey_bridge.instant_replay.connect(self._save_instant_replay)

        self._toggle_lock = False
        self._toggle_timer = QElapsedTimer()
        self._toggle_timer.start()
        self._settings_dialog = None
        self._settings_opening = False
        self._retired_settings_dialogs = set()

        self.hotkey = HotkeyManager()
        self.hotkey_paste = HotkeyManager()
        self.hotkey_quick_note = HotkeyManager()
        self.hotkey_screenshot = HotkeyManager()
        self.hotkey_ocr = HotkeyManager()
        self.hotkey_snip = HotkeyManager()
        self.hotkey_video_record = HotkeyManager()
        self.hotkey_instant_replay = HotkeyManager()
        self.hotkey_paste_cycle = HotkeyManager()
        self.hotkey_paste_picker = HotkeyManager()

        from .ui.quick_paste_popup import QuickPasteController
        self.quick_paste = QuickPasteController(
            self.settings,
            fetch_items=self._quick_paste_items,
            paste_item=lambda item: self._paste_clip_item(item, notify=False),
            is_masked=self._quick_paste_is_masked,
            can_open=lambda: self._ensure_unlocked(L("Hızlı Yapıştır")),
            parent=self.app,
        )

        self._sound_player: SoundPlayer | None = None
        if is_sound_backend_available():
            try:
                self._sound_player = SoundPlayer(self.app)
                self._sound_player.playbackFailed.connect(self._on_sound_playback_failed)
            except Exception as exc:
                print(f"[SOUND] Multimedia backend init failed: {exc}")
        else:
            print(f"[SOUND] QtMultimedia backend unavailable: {get_sound_backend_error()}; WAV-only fallback will be used.")

        self._rebind_all_hotkeys(initial=True)
        try:
            self._sync_launch_at_startup()
        except Exception:
            pass

        if self.settings.get("first_run", True):
            self.settings.set("first_run", False)
            self.settings.save()
            notify_tray(
                self.tray,
                self._tr("notify.running.title", "TaxClip is running"),
                self._tr("notify.running.body", "You can open the history with the hotkey.")
            )
        
        # ReminderManager'ı if bloğunun DIŞINA taşıyın
        self.reminder_manager = ReminderManager(self.storage, self.settings)
        self.reminder_manager.reminder_triggered.connect(self._on_reminder_triggered)
        self.reminder_manager.reminder_triggered.connect(self.window.on_reminder_time_updated)

        self._apply_stay_on_top()
        
        # Saatlik TOTP kilitleme sistemi
        self._totp_last_verified = QDateTime.currentDateTime()
        self._totp_lock_timer = QTimer()
        self._totp_lock_timer.timeout.connect(self._check_totp_hourly_lock)
        self._totp_prompt_open = False
        self._totp_lock_timer.start(60_000)  # Ayar açık mı, her turda bakılır

        # Geçici duraklatma / biyometrik kilit zamanlayıcıları
        self._pause_resume_timer = QTimer()
        self._pause_resume_timer.setSingleShot(True)
        self._pause_resume_timer.timeout.connect(lambda: self.toggle_pause(False))
        self._idle_lock_timer = QTimer()
        self._idle_lock_timer.timeout.connect(self._check_idle_lock)
        self._idle_lock_timer.start(30_000)
        self._last_activity = QDateTime.currentDateTime()
        self._compact_panel = None

        # Windows Hello başlangıç kilidi
        if self.settings.get("windows_hello_enabled", False) and self.settings.get("biometric_lock_on_startup", False):
            if not self._request_unlock(L("Uygulama Başlangıcı")):
                QMessageBox.warning(None, L("Erişim Reddedildi"), L("Biyometrik doğrulama başarısız."))
                sys.exit(1)

        # Kompakt panel paste bağlantısı
        try:
            self.window._paste_and_hide_callback = self._simulate_paste
        except Exception:
            pass
        
        # Başlangıçta güncelleme kontrolü (sessiz)
        self._check_updates_on_startup()

        # Süreli/reboot duraklatmayı yeniden başlatmada doğru şekilde devam ettir.
        pause_until = str(self.settings.get("pause_until", "") or "")
        if pause_until == "reboot":
            self.settings.set("pause_until", "")
            self.settings.set("pause_recording", False)
            self.settings.save()
            try:
                self.action_pause.setChecked(False)
                self.clipboard_watcher.set_paused(False)
            except Exception:
                pass
        elif pause_until:
            resume_at = QDateTime.fromString(pause_until, Qt.ISODate)
            remaining_ms = QDateTime.currentDateTime().msecsTo(resume_at) if resume_at.isValid() else 0
            if remaining_ms > 0:
                self.settings.set("pause_recording", True)
                self.settings.save()
                self.action_pause.setChecked(True)
                self.clipboard_watcher.set_paused(True)
                self._pause_resume_timer.start(remaining_ms)
            else:
                self.settings.set("pause_until", "")
                self.settings.set("pause_recording", False)
                self.settings.save()
                self.action_pause.setChecked(False)
                self.clipboard_watcher.set_paused(False)

    def _tr(self, key: str, fallback: str, **fmt) -> str:
        try:
            s = i18n.t(key)
        except Exception:
            s = ""
        s = s if s and s != key else L(fallback)
        try:
            return s.format(**fmt) if fmt else s
        except Exception:
            return s

    def _resolve_app_icon(self) -> QIcon:
        for rel in (
            "assets/icons/logo.ico",
            "assets/icons/logo.png",
            "assets/icons/clipboard.ico",
            "assets/icons/clipboard.svg",
        ):
            path = resource_path(rel)
            if not path.exists():
                continue
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
            icon = svg_icon(rel, 256)
            if not icon.isNull():
                return icon
        return self._resolve_tray_icon()

    def _resolve_tray_icon(self) -> QIcon:
        from PySide6.QtGui import QPixmap, QPainter, QColor
        from PySide6.QtCore import Qt as QtCore_Qt

        for rel in [self.settings.get("tray_icon", "assets/icons/tray/tray1.svg"),
                    "assets/icons/tray/tray1.svg",
                    "assets/icons/clipboard.svg"]:
            ico = svg_icon(rel, 64)
            if not ico.isNull():
                return ico
        
        # Fallback: Basit clipboard ikonu
        base_color = QColor("#2c3e50")
        accent_color = QColor("#1a252f")

        pixmap = QPixmap(64, 64)
        pixmap.fill(QtCore_Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(base_color)
        painter.setPen(accent_color)
        painter.drawRoundedRect(8, 4, 48, 56, 6, 6)
        painter.setBrush(accent_color)
        painter.drawRoundedRect(18, 4, 28, 10, 4, 4)
        painter.setBrush(QColor("#ffffff"))
        painter.drawRect(16, 12, 32, 4)
        painter.drawRect(16, 22, 32, 4)
        painter.drawRect(16, 32, 32, 4)
        painter.drawRect(16, 42, 24, 4)
        painter.end()
        return QIcon(pixmap)

    def _sync_launch_at_startup(self, desired_state: bool | None = None, save: bool = True) -> bool:
        desired = bool(self.settings.get("launch_at_startup", True)) if desired_state is None else bool(desired_state)
        if desired_state is not None or not is_packaged():
            set_launch_at_startup(desired)
        actual_state = is_launch_at_startup()
        if actual_state != bool(self.settings.get("launch_at_startup", True)):
            self.settings.set("launch_at_startup", actual_state)
            if save:
                self.settings.save()
        try:
            self.action_startup.setChecked(actual_state)
        except Exception:
            pass
        return actual_state

    def _apply_stay_on_top(self):
        try:
            self.window.setWindowFlag(Qt.WindowStaysOnTopHint, bool(self.settings.get("stay_on_top", False)))
            if self.window.isVisible():
                self.window.show()
        except Exception:
            pass

    def _refresh_texts(self):
        self.tray.setToolTip(self._tr("tray.tooltip", "TaxClip - Clipboard History"))
        self.action_show.setText(self._tr("tray.show_history", "Show History"))
        self.action_settings.setText(self._tr("tray.settings", "Settings"))
        self.action_pause.setText(self._tr("tray.pause_recording", "Pause Recording"))
        self.action_startup.setText(self._tr("tray.launch_at_startup", "Launch at Startup"))
        self.action_screenshot.setText(self._tr("tray.screenshot", "Ekran Alıntısı"))
        self.action_exit.setText(self._tr("tray.exit", "Exit"))
        i18n.retranslate(self.menu_secret)
        self.menu_secret.setTitle(L("Gizli Pano"))

    def _rebind_all_hotkeys(self, initial: bool = False):
        self._rebind_hotkey(initial)
        self._rebind_paste_hotkey(initial)
        self._rebind_quick_note_hotkey(initial)
        self._rebind_screenshot_hotkey(initial)
        self._rebind_ocr_hotkey(initial)
        self._rebind_snip_hotkey(initial)
        self._rebind_simple_hotkey(
            self.hotkey_video_record, "hotkey_video_record",
            lambda: self._hotkey_bridge.video_record.emit(),
        )
        self._rebind_simple_hotkey(
            self.hotkey_instant_replay, "hotkey_instant_replay",
            lambda: self._hotkey_bridge.instant_replay.emit(),
        )
        self._rebind_simple_hotkey(
            self.hotkey_paste_cycle, "hotkey_paste_cycle",
            lambda: self._hotkey_bridge.paste_cycle.emit(),
        )
        self._rebind_simple_hotkey(
            self.hotkey_paste_picker, "hotkey_paste_picker",
            lambda: self._hotkey_bridge.paste_picker.emit(),
        )

    def _rebind_simple_hotkey(self, manager: HotkeyManager, setting_key: str, callback):
        try:
            manager.unregister()
        except Exception:
            pass
        desired = (self.settings.get(setting_key, "") or "").strip()
        if not desired:
            return
        try:
            if not manager.register(desired, callback):
                print(f"[HOTKEY] {setting_key} kaydedilemedi: {desired}")
        except Exception as exc:
            print(f"[HOTKEY] {setting_key} hatası: {exc}")

    def _video_widget(self):
        return getattr(self.window, "video_control_widget", None)

    def _toggle_video_recording(self):
        widget = self._video_widget()
        if widget is not None:
            widget.toggle_recording()

    def _save_instant_replay(self):
        widget = self._video_widget()
        if widget is None:
            return
        if not getattr(widget.video_recorder, "instant_replay_active", False):
            notify_tray(
                self.tray,
                L("Instant Replay kapalı"),
                L("Video Kayıt sekmesinden Instant Replay'i açın; sonra kısayolla son kısmı kaydedebilirsiniz."),
            )
            return
        path = widget.save_instant_replay()
        if path:
            notify_tray(self.tray, L("Instant Replay kaydedildi"), f"📁 {path}")

    def _rebind_hotkey(self, initial: bool = False):
        try:
            self.hotkey.unregister()
        except Exception:
            pass

        desired = (self.settings.get("hotkey", "windows+v") or "windows+v").strip()
        ok = False
        try:
            ok = self.hotkey.register(desired, self.on_hotkey)
        except Exception:
            ok = False

        if ok:
            if not initial:
                notify_tray(
                    self.tray,
                    self._tr("hotkey.updated.title", "Hotkey updated"),
                    self._tr("hotkey.updated.body", "{hotkey} is assigned.", hotkey=desired),
                )
            return

        fallback = "ctrl+shift+v"
        try:
            if self.hotkey.register(fallback, self.on_hotkey):
                self.settings.set("hotkey", fallback)
                self.settings.save()
                notify_tray(
                    self.tray,
                    self._tr("hotkey.changed.title", "Hotkey changed"),
                    self._tr("hotkey.changed.body", "Win+V couldn't be captured, {fallback} will be used.", fallback=fallback),
                )
                return
        except Exception:
            pass

        notify_tray(
            self.tray,
            self._tr("hotkey.failed.title", "Hotkey couldn't be set"),
            self._tr("hotkey.failed.body", "Please try a different hotkey in Settings."),
        )

    def _rebind_paste_hotkey(self, initial: bool = False):
        try:
            self.hotkey_paste.unregister()
        except Exception:
            pass

        desired = (self.settings.get("hotkey_paste_last", "") or "").strip()
        if not desired:
            return

        ok = False
        try:
            ok = self.hotkey_paste.register(desired, self.on_paste_last_hotkey)
        except Exception:
            ok = False

        if ok and not initial:
            notify_tray(
                self.tray,
                self._tr("hotkey.paste.updated.title", "Paste hotkey updated"),
                self._tr("hotkey.paste.updated.body", "{hotkey} is assigned.", hotkey=desired),
            )

    def _rebind_quick_note_hotkey(self, initial: bool = False):
        try:
            self.hotkey_quick_note.unregister()
        except Exception:
            pass

        desired = (self.settings.get("hotkey_quick_note", "") or "").strip()
        if not desired:
            return

        ok = False
        try:
            ok = self.hotkey_quick_note.register(desired, self.on_quick_note_hotkey)
        except Exception:
            ok = False

        if ok and not initial:
            notify_tray(
                self.tray,
                self._tr("hotkey.quicknote.updated.title", "Quick note hotkey updated"),
                self._tr("hotkey.quicknote.updated.body", "{hotkey} is assigned.", hotkey=desired),
            )

    def _rebind_screenshot_hotkey(self, initial: bool = False):
        try:
            self.hotkey_screenshot.unregister()
        except Exception:
            pass

        desired = (self.settings.get("hotkey_screenshot", "") or "").strip()
        if not desired:
            return

        ok = False
        try:
            ok = self.hotkey_screenshot.register(desired, self.on_screenshot_hotkey)
        except Exception:
            ok = False

        if ok and not initial:
            notify_tray(
                self.tray,
                self._tr("hotkey.screenshot.updated.title", "Ekran görüntüsü kısayolu güncellendi"),
                self._tr("hotkey.screenshot.updated.body", "{hotkey} atandı.", hotkey=desired),
            )
    
    def _rebind_ocr_hotkey(self, initial: bool = False):
        try:
            self.hotkey_ocr.unregister()
        except Exception:
            pass

        desired = (self.settings.get("hotkey_ocr", "") or "").strip()
        if not desired:
            return

        ok = False
        try:
            ok = self.hotkey_ocr.register(desired, self.on_ocr_hotkey)
        except Exception:
            ok = False

        if ok and not initial:
            notify_tray(
                self.tray,
                self._tr("hotkey.ocr.updated.title", "OCR kısayolu güncellendi"),
                self._tr("hotkey.ocr.updated.body", "{hotkey} atandı.", hotkey=desired),
            )

    def _rebind_snip_hotkey(self, initial: bool = False):
        try:
            self.hotkey_snip.unregister()
        except Exception:
            pass

        desired = (self.settings.get("hotkey_snip", "") or "").strip()
        if not desired:
            return

        ok = False
        try:
            ok = self.hotkey_snip.register(desired, self.on_snip_hotkey)
        except Exception:
            ok = False

        if ok and not initial:
            notify_tray(
                self.tray,
                self._tr("hotkey.snip.updated.title", "Ekran alıntısı kısayolu güncellendi"),
                self._tr("hotkey.snip.updated.body", "{hotkey} atandı.", hotkey=desired),
            )

    def _apply_theme_when_idle(self):
        """Temayı uygula; ayarlar penceresi hâlâ varsa onun silinmesini bekle.

        app.setStyleSheet her widget'ı yeniden stillendirir. Ayarlar penceresi
        (~700 widget) yaşarken bu 1-3 sn donmaya yol açıyordu.
        """
        if self._settings_dialog is not None or self._retired_settings_dialogs:
            return
        try:
            theme_manager.apply(
                self.settings.get("theme", "default"),
                font_family=self.settings.get("ui_font_family", "") or "",
            )
        except Exception:
            pass

    def _apply_runtime_settings(self):
        try:
            i18n.load_language(self.settings.get("language", "tr"))
        except Exception:
            pass
        self._apply_theme_when_idle()
        self._apply_stay_on_top()
        try:
            tray_icon = self._resolve_tray_icon()
            self.tray.setIcon(tray_icon)
            self.app.setWindowIcon(self.app_icon)
            self.window.setWindowIcon(self.app_icon)
        except Exception:
            pass
        try:
            desired = bool(self.settings.get("launch_at_startup", True))
            if is_packaged() and desired != self.action_startup.isChecked():
                self._sync_launch_at_startup(desired)
            else:
                self._sync_launch_at_startup()
        except Exception:
            pass
        self._rebind_all_hotkeys()
        
        # Video recorder ayarlarını yeniden yükle
        try:
            if hasattr(self.window, 'video_control_widget') and self.window.video_control_widget:
                self.window.video_control_widget.reload_settings()
        except Exception:
            pass

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick, QSystemTrayIcon.MiddleClick):
            self.toggle_window()

    def on_hotkey(self):
        try:
            self._hotkey_bridge.trigger.emit()
        except Exception:
            pass

    def on_paste_last_hotkey(self):
        try:
            self._hotkey_bridge.paste_last.emit()
        except Exception:
            pass

    def on_quick_note_hotkey(self):
        try:
            self._hotkey_bridge.quick_note.emit()
        except Exception:
            pass

    def on_screenshot_hotkey(self):
        try:
            self._hotkey_bridge.screenshot.emit()
        except Exception:
            pass

    def on_snip_hotkey(self):
        try:
            self._hotkey_bridge.snip.emit()
        except Exception:
            pass

    def capture_screenshot(self):
        """Tam ekran görüntüsü al (klasik)"""        
        try:
            from .storage import ClipItemType
            screen = QGuiApplication.primaryScreen()
            if screen:
                pixmap = screen.grabWindow(0)
                ba = QByteArray()
                buf = QBuffer(ba)
                buf.open(QBuffer.WriteOnly)
                pixmap.save(buf, "PNG")
                buf.close()
                png_bytes = bytes(ba)
                
                copy_to_clipboard_safely(None, ClipItemType.IMAGE, png_bytes)
                
                # Storage'a kaydet
                self._on_screenshot_taken(png_bytes)
        except Exception as e:
            print(f"Full screenshot error: {e}")

    def open_snip_tool(self):
        """Lightshot benzeri ekran alıntısı aracını aç"""
        try:
            from .ui.screenshot_tool import ScreenshotOverlay
            
            # Önceki overlay varsa kapat
            if hasattr(self, '_screenshot_overlay') and self._screenshot_overlay:
                try:
                    self._screenshot_overlay.close()
                except Exception:
                    pass
            
            self._screenshot_overlay = ScreenshotOverlay(settings=self.settings)
            self._screenshot_overlay.screenshot_taken.connect(self._on_screenshot_taken)
            self._screenshot_overlay.screenshot_saved.connect(self._on_screenshot_saved)
            self._screenshot_overlay.start()
            
        except Exception as e:
            print(f"Screenshot tool error: {e}")
            import traceback
            traceback.print_exc()
    
    def _on_screenshot_taken(self, png_bytes: bytes):
        """Ekran alıntısı alındığında - storage'a kaydet"""
        try:
            from .storage import ClipItemType
            created_at = QDateTime.currentDateTime().toString(Qt.ISODate)
            row = self.storage.add_item(
                item_type=ClipItemType.IMAGE,
                text=None,
                image_bytes=png_bytes,
                html=None,
                created_at=created_at
            )
            
            if row:
                self.window.on_item_added(row)
            else:
                print("[SCREENSHOT] Görsel hassas veri politikası nedeniyle kaydedilmedi")
            
            if self.settings.get("show_toast", True):
                notify_tray(
                    self.tray,
                    self._tr("screenshot.captured.title", "Ekran görüntüsü alındı"),
                    self._tr("screenshot.captured.body", "Ekran görüntüsü panoya kopyalandı."),
                )
        except Exception as e:
            print(f"Screenshot save error: {e}")
    
    def _on_screenshot_saved(self, file_path: str):
        """Ekran alıntısı dosyaya kaydedildiğinde"""
        try:
            if self.settings.get("show_toast", True):
                notify_tray(
                    self.tray,
                    self._tr("screenshot.saved.title", "Ekran görüntüsü kaydedildi"),
                    f"📁 {file_path}",
                )
        except Exception as e:
            print(f"Screenshot save notify error: {e}")
    
    def on_ocr_hotkey(self):
        """OCR kısayolu - ekrandan seçilen bölgedeki yazıyı tanı"""
        try:
            if not self.settings.get("ocr_enabled", False):
                notify_tray(
                    self.tray,
                    L("OCR Kapalı"),
                    L("Ayarlar > Güvenlik bölümünden OCR'yi aktifleştirin.")
                )
                return
            
            from .ocr_manager import OCRManager
            ocr = OCRManager(self.settings)
            
            if not ocr.is_available():
                notify_tray(
                    self.tray,
                    L("OCR Kullanılamıyor"),
                    ocr.get_install_message()
                )
                return
            
            # Ekran alıntısı aracını OCR modu ile aç
            from .ui.screenshot_tool import ScreenshotOverlay
            
            if hasattr(self, '_ocr_overlay') and self._ocr_overlay:
                try:
                    self._ocr_overlay.close()
                except Exception:
                    pass
            
            self._ocr_overlay = ScreenshotOverlay(settings=self.settings)
            self._ocr_overlay.screenshot_taken.connect(self._on_ocr_screenshot)
            self._ocr_overlay.start()
            
        except Exception as e:
            print(f"OCR hotkey error: {e}")
            import traceback
            traceback.print_exc()
            notify_tray(
                self.tray,
                L("OCR Hatası"),
                L('OCR işlemi başarısız: {0}').format(str(e))
            )
    
    def _on_ocr_screenshot(self, png_bytes: bytes):
        """OCR için alınan ekran görüntüsünü işle"""
        try:
            from .ocr_manager import OCRManager
            ocr = OCRManager(self.settings)
            
            ocr_lang = self.settings.get("ocr_language", "tur+eng")
            text = ocr.extract_text(png_bytes, lang=ocr_lang)
            
            if text:
                QApplication.clipboard().setText(text)
                
                from .storage import ClipItemType
                created_at = QDateTime.currentDateTime().toString(Qt.ISODate)
                row = self.storage.add_item(
                    item_type=ClipItemType.TEXT,
                    text=text,
                    image_bytes=None,
                    html=None,
                    created_at=created_at
                )
                
                if row:
                    self.window.on_item_added(row)
                else:
                    print("[OCR] Çıkarılan metin hassas veri politikası nedeniyle geçmişe eklenmedi")
                
                if self.settings.get("show_toast", True):
                    preview = text[:100] + "..." if len(text) > 100 else text
                    notify_tray(
                        self.tray,
                        L('OCR Başarılı ({0})').format(ocr.get_engine_name()),
                        L('Metin panoya kopyalandı:\n{0}').format(preview)
                    )
            else:
                notify_tray(
                    self.tray,
                    L("OCR Başarısız"),
                    L("Seçilen alanda metin bulunamadı.")
                )
        except Exception as e:
            print(f"OCR processing error: {e}")
            notify_tray(
                self.tray,
                L("OCR Hatası"),
                L('OCR işlemi başarısız: {0}').format(str(e))
            )

    def toggle_window(self):
        if self._toggle_lock:
            return
        if self._toggle_timer.elapsed() < 250:
            return
        self._toggle_lock = True
        self._toggle_timer.restart()
        try:
            if self.window.isVisible():
                self.window.hide()
            else:
                if self.is_locked or self._idle_expired():
                    self.is_locked = True
                    if not self._request_unlock(L("Pano Geçmişi")):
                        return
                self._last_activity = QDateTime.currentDateTime()
                try:
                    self.window.prepare_for_show()
                except Exception as exc:
                    print(f"[WARN] window pre-show refresh: {exc}")
                try:
                    self.window.showCentered()
                except Exception:
                    self.window.show()
                self.window.activateWindow()
                self.window.raise_()
        finally:
            QTimer.singleShot(200, lambda: setattr(self, "_toggle_lock", False))

    def paste_last_item(self):
        if not self._ensure_unlocked(L("Son İçeriği Yapıştır")):
            return
        try:
            last = self.storage.get_last_item()
        except Exception:
            last = None
        if last:
            self._paste_clip_item(dict(last), notify=True)

    # ---- Hızlı yapıştırma (son N içerik) ----
    def _on_paste_cycle(self):
        try:
            self.quick_paste.on_cycle_hotkey()
        except Exception:
            traceback.print_exc()

    def _on_paste_picker(self):
        try:
            self.quick_paste.on_picker_hotkey()
        except Exception:
            traceback.print_exc()

    def _quick_paste_items(self, limit: int) -> list:
        from .storage import ClipItemType
        allowed = {int(ClipItemType.TEXT), int(ClipItemType.HTML), int(ClipItemType.IMAGE), int(ClipItemType.FILE)}
        try:
            rows = self.storage.list_items(limit=max(1, int(limit)), sort="newest")
        except Exception:
            traceback.print_exc()
            return []
        return [dict(r) for r in rows if int(dict(r).get("item_type", -1)) in allowed]

    def _quick_paste_is_masked(self, item: dict) -> bool:
        if item.get("is_sensitive"):
            return True
        try:
            from .sensitive_detector import requires_sensitive_access
            probe = item.get("text_content") or item.get("html_content") or item.get("ocr_text") or ""
            return bool(probe) and requires_sensitive_access(self.settings, str(probe))
        except Exception:
            return False

    def _paste_clip_item(self, item: dict, notify: bool = False) -> bool:
        """Bir geçmiş öğesini panoya koyup aktif pencereye Ctrl+V gönder."""
        try:
            from .storage import ClipItemType

            item_type = ClipItemType(int(item["item_type"]))

            if item_type == ClipItemType.TEXT:
                payload = item.get("text_content")
                probe_text = payload or ""
            elif item_type == ClipItemType.HTML:
                payload = item.get("html_content")
                probe_text = payload or ""
            elif item_type == ClipItemType.IMAGE:
                payload = item.get("image_blob")
                probe_text = item.get("ocr_text") or ""
            elif item_type == ClipItemType.FILE:
                payload = item.get("text_content")
                probe_text = ""
            else:
                return False

            force = bool(item.get("is_sensitive"))
            if (probe_text or force) and not ensure_sensitive_access(
                self.settings, probe_text, self.window, force=force
            ):
                if self.settings.get("show_toast", True):
                    notify_tray(
                        self.tray,
                        L("Erişim Engellendi"),
                        L("Bu öğe hassas veri içeriyor. Yapıştırma için doğrulama gerekli.")
                    )
                return False

            if not copy_to_clipboard_safely(None, item_type, payload):
                return False
            try:
                plain = payload if item_type in (ClipItemType.TEXT, ClipItemType.FILE) else None
                self.clipboard_watcher.ignore_own_change(plain if isinstance(plain, str) else None)
            except Exception:
                pass
            try:
                if item.get("id") is not None:
                    self.storage.record_item_use(int(item["id"]))
            except Exception:
                pass

            # Aktif pencereye gerçekten yapıştır
            QTimer.singleShot(60, self._do_ctrl_v)

            if notify and self.settings.get("show_toast", True):
                notify_tray(
                    self.tray,
                    self._tr("paste.last.title", "Pasted"),
                    self._tr("paste.last.body", "Last item pasted to clipboard."),
                )
            return True
        except Exception:
            traceback.print_exc()
            return False

    def quick_note_dialog(self):
        try:
            text, ok = QInputDialog.getMultiLineText(
                None,
                self._tr("notes.quick.title", "Quick Note"),
                self._tr("notes.quick.prompt", "Enter note:"),
                "",
            )
            if not ok:
                return

            content = (text or "").strip()
            if not content:
                return

            created_at = QDateTime.currentDateTime().toString(Qt.ISODate)
            self.storage.add_note(content, created_at)

            if self.settings.get("show_toast", True):
                notify_tray(
                    self.tray,
                    self._tr("notes.quick.saved.title", "Note Saved"),
                    self._tr("notes.quick.saved.body", "Quick note has been saved."),
                )
        except Exception:
            pass

    def open_settings(self):
        if not self._ensure_unlocked(L("Ayarlar")):
            return
        if self._settings_opening:
            return
        current = self._settings_dialog
        if current is not None and current.isVisible():
            current.raise_()
            current.activateWindow()
            return

        self._settings_opening = True
        # Keep the frameless modal owned by the main window. A parentless
        # translucent dialog can briefly create separate native windows while
        # Qt polishes its child controls on Windows.
        dlg = None
        try:
            self._settings_construction_guard.begin(self.window)
            try:
                dlg = SettingsDialog(
                    self.settings,
                    parent=self.window,
                    storage=self.storage,
                )
            except Exception:
                self._settings_construction_guard.finish(None)
                raise
            self._settings_dialog = dlg
            # Keep the guard active through QDialog.exec()'s synchronous show
            # phase. Child widgets receive Show events there, before the nested
            # event loop begins. The zero timer releases them after that phase.
            QTimer.singleShot(
                0,
                lambda dialog=dlg: self._settings_construction_guard.finish(dialog),
            )
            if hasattr(dlg, "applied"):
                try:
                    dlg.applied.connect(self._apply_runtime_settings)
                except Exception:
                    pass
            if dlg.exec():
                self._apply_runtime_settings()
                try:
                    self.action_startup.setChecked(bool(self.settings.get("launch_at_startup", True)))
                except Exception:
                    pass
                try:
                    if hasattr(self.window, "refresh_sidebar_from_settings"):
                        self.window.refresh_sidebar_from_settings()
                    if hasattr(self.window, "_refresh_sidebar_counts"):
                        self.window._refresh_sidebar_counts()
                    if dlg._bulk_deleted:
                        self.window.reload_items()
                        try:
                            self.window._load_snippets()
                        except Exception:
                            pass
                        try:
                            self.window._reload_todo_cards()
                        except Exception:
                            pass
                        try:
                            self.window._load_drawings()
                        except Exception:
                            pass
                except Exception as e:
                    print(f"[WARN] settings post-apply UI: {e}")
                notify_tray(
                    self.tray,
                    self._tr("notify.settings_updated.title", "Settings updated"),
                    self._tr("notify.settings_updated.body", "Changes have been applied."),
                )
        finally:
            self._settings_construction_guard.finish(dlg)
            self._settings_dialog = None
            self._settings_opening = False
            if dlg is not None:
                # Settings owns background QThreads (FFmpeg/GDrive probes).
                # Deleting it here aborts the whole Qt process while they run.
                self._retired_settings_dialogs.add(dlg)
                dlg.destroyed.connect(
                    lambda _obj=None, dialog=dlg: self._retired_settings_dialogs.discard(dialog)
                )
                # Bekleyen tema değişikliği, ayarlar penceresi silinince uygulanır
                dlg.destroyed.connect(lambda _obj=None: QTimer.singleShot(0, self._apply_theme_when_idle))
                dlg.request_dispose_when_idle()

    def toggle_pause(self, checked: bool):
        self.settings.set("pause_recording", checked)
        if not checked:
            self.settings.set("pause_until", "")
            try:
                self._pause_resume_timer.stop()
            except Exception:
                pass
        self.settings.save()
        try:
            self.action_pause.setChecked(checked)
        except Exception:
            pass
        try:
            self.clipboard_watcher.set_paused(checked)
        except Exception:
            pass
        notify_tray(
            self.tray,
            self._tr("pause.status.title", "Recording status"),
            self._tr("pause.status.paused", "Clipboard recording paused.") if checked
            else self._tr("pause.status.resumed", "Clipboard recording resumed."),
        )

    def pause_for_minutes(self, minutes: int):
        self.toggle_pause(True)
        duration_minutes = max(1, minutes)
        resume_at = QDateTime.currentDateTime().addSecs(duration_minutes * 60)
        self.settings.set("pause_until", resume_at.toString(Qt.ISODate))
        self.settings.save()
        try:
            self._pause_resume_timer.stop()
            self._pause_resume_timer.start(duration_minutes * 60_000)
        except Exception:
            pass
        notify_tray(self.tray, L("Gizli Pano"), L('Pano kaydı {0} dakika duraklatıldı.').format(minutes))

    def pause_until_reboot(self):
        self.toggle_pause(True)
        self.settings.set("pause_until", "reboot")
        self.settings.save()
        notify_tray(self.tray, L("Gizli Pano"), L("Pano kaydı yeniden başlatılana kadar duraklatıldı."))

    def show_compact_panel(self):
        if not self._ensure_unlocked(L("Kompakt Panel")):
            return
        from .ui.compact_panel import CompactPanel
        if self._compact_panel is None:
            self._compact_panel = CompactPanel(self.storage, self.settings)
            self._compact_panel.open_full_requested.connect(self._open_full_from_compact)
            self._compact_panel.paste_requested.connect(lambda _id: self._simulate_paste())
        # Önce göster (geometry doğru hesaplansın), sonra görev çubuğunun üstüne yerleştir
        self._compact_panel.show()
        self._compact_panel.adjustSize()
        self._compact_panel.resize(360, min(420, self._compact_panel.height() or 420))
        self._compact_panel.position_above_taskbar()
        self._compact_panel.raise_()
        self._compact_panel.activateWindow()

    def _open_full_from_compact(self):
        if not self._ensure_unlocked(L("Pano Geçmişi")):
            return
        if self._compact_panel:
            self._compact_panel.hide()
        try:
            self.window.prepare_for_show()
        except Exception as exc:
            print(f"[WARN] window pre-show refresh: {exc}")
        try:
            self.window.showCentered()
        except Exception:
            self.window.show()

    def _request_unlock(self, reason: str = "TaxClip") -> bool:
        """Windows Hello / TOTP / parola ile kilidi aç."""
        # Önce TOTP (kuruluysa)
        try:
            from .totp_manager import TOTPManager
            totp = TOTPManager(self.settings)
            totp_required = totp.is_enabled() or bool(
                self.settings.get("totp_on_startup", False)
                or self.settings.get("totp_hourly_lock", False)
            )
            if totp_required:
                if not totp.is_enabled():
                    return False
                from .ui.totp_dialog import TOTPVerifyDialog
                dlg = TOTPVerifyDialog(self.settings, None, reason)
                if dlg.exec() and dlg.is_verified():
                    self.is_locked = False
                    self._last_activity = QDateTime.currentDateTime()
                    self._totp_last_verified = QDateTime.currentDateTime()
                    return True
                return False
        except Exception:
            return False

        if self.settings.get("windows_hello_enabled", False):
            try:
                from .biometric_auth import BiometricAuth
                auth = BiometricAuth()
                if auth.is_available():
                    ok, msg = auth.authenticate(reason)
                    if ok is True:
                        self.is_locked = False
                        self._last_activity = QDateTime.currentDateTime()
                        return True
            except Exception as e:
                print(f"[BIOMETRIC] {e}")

        # Şifreleme parolası yalnızca bellekteki doğru oturum anahtarıyla
        # karşılaştırılır. Şifreleme kapalıyken herhangi bir metni kabul etme.
        if not self.settings.get("encrypt_data", False):
            return False
        current_key = self.settings.get("encryption_key")
        if not current_key:
            return False
        password, ok = QInputDialog.getText(None, L("Kilit"), L("Parola:"), QLineEdit.Password)
        if ok and password:
            if hmac.compare_digest(password, str(current_key)):
                self.is_locked = False
                self._last_activity = QDateTime.currentDateTime()
                return True
        return False

    def _ensure_unlocked(self, reason: str) -> bool:
        """Kilitli durumdaki bütün veri/ayar giriş noktalarını tek yerde koru."""
        if not self.is_locked:
            return True
        return self._request_unlock(reason)

    def _restore_protection_after_settings_loss(self):
        """Ayar dosyası okunamadıysa korumaları kapalı varsayılana bırakma."""
        try:
            encrypted = self.storage.has_encrypted_data()
        except Exception:
            encrypted = True
        if encrypted:
            self.settings.set("encrypt_data", True)
        from .totp_manager import TOTPManager
        if TOTPManager(self.settings).secret_path.exists():
            self.settings.set("totp_enabled", True)
            self.settings.set("totp_on_startup", True)
            self.settings.set("totp_for_sensitive", True)
        self.settings.save()
        QMessageBox.warning(
            None, "TaxClip",
            L("Ayar dosyası okunamadı ve varsayılan ayarlar yüklendi. Şifreleme ve 2FA korumaları açık tutuldu; diğer ayarlarınızı kontrol edin."),
        )

    def _can_unlock(self) -> bool:
        """Kilidi açacak bir yöntem (2FA ya da veri şifresi) var mı?"""
        from .totp_manager import TOTPManager
        return bool(
            TOTPManager(self.settings).is_enabled()
            or (self.settings.get("encrypt_data", False) and self.settings.get("encryption_key"))
        )

    def _idle_expired(self) -> bool:
        timeout_min = int(self.settings.get("biometric_lock_timeout", 0) or 0)
        return (
            timeout_min > 0
            and self._last_activity.secsTo(QDateTime.currentDateTime()) >= timeout_min * 60
            and self._can_unlock()
        )

    def _hide_locked_windows(self):
        # Açık bir düzenleme penceresi varsa kaydedilmemiş işi silmemek için
        # kapanmasını bekle; sonraki turda ana pencere gizlenir.
        if self.app.activeModalWidget() is not None:
            return
        for w in (self.window, self._compact_panel, self._settings_dialog):
            if w is not None and w.isVisible():
                w.hide()

    def _check_idle_lock(self):
        if self.is_locked:
            if not self._totp_prompt_open:
                self._hide_locked_windows()
            return
        # Uygulama öndeyken klavye/fare kullanılıyorsa etkin say
        if self.app.activeWindow() is not None and _system_idle_seconds() < 45:
            self._last_activity = QDateTime.currentDateTime()
        if self._idle_expired():
            self.is_locked = True
            self._hide_locked_windows()
            notify_tray(self.tray, L("🔒 Kilitlendi"), L("Hareketsizlik nedeniyle uygulama kilitlendi."))

    def _simulate_paste(self):
        """Ctrl+V simülasyonu (kısa gecikme ile)."""
        QTimer.singleShot(120, self._do_ctrl_v)

    def _do_ctrl_v(self):
        """Aktif pencereye Ctrl+V gönder.

        Not: INPUT yapısı MOUSEINPUT'u da içermeli; aksi halde 64-bit'te
        sizeof(INPUT) yanlış olur ve SendInput hiçbir şey göndermez.
        """
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            from ctypes import wintypes

            INPUT_KEYBOARD = 1
            KEYEVENTF_KEYUP = 0x0002
            VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
            VK_LWIN, VK_RWIN, VK_V, VK_MASK = 0x5B, 0x5C, 0x56, 0xE8
            ULONG_PTR = ctypes.c_size_t

            class MOUSEINPUT(ctypes.Structure):
                _fields_ = [
                    ("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR),
                ]

            class KEYBDINPUT(ctypes.Structure):
                _fields_ = [
                    ("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR),
                ]

            class HARDWAREINPUT(ctypes.Structure):
                _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

            class _U(ctypes.Union):
                _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

            class INPUT(ctypes.Structure):
                _anonymous_ = ("u",)
                _fields_ = [("type", wintypes.DWORD), ("u", _U)]

            user32 = ctypes.windll.user32

            def key(vk, up=False):
                x = INPUT(type=INPUT_KEYBOARD)
                x.ki = KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, 0)
                return x

            seq = []
            # Kısayoldan kalan basılı değiştiricileri bırak (aksi halde Ctrl+Shift+V vb. gider)
            if user32.GetAsyncKeyState(VK_MENU) & 0x8000:
                seq += [key(VK_MASK), key(VK_MASK, True), key(VK_MENU, True)]
            for vk in (VK_SHIFT, VK_LWIN, VK_RWIN):
                if user32.GetAsyncKeyState(vk) & 0x8000:
                    seq.append(key(vk, True))
            seq += [key(VK_CONTROL), key(VK_V), key(VK_V, True), key(VK_CONTROL, True)]
            arr = (INPUT * len(seq))(*seq)
            sent = user32.SendInput(len(seq), arr, ctypes.sizeof(INPUT))
            if sent != len(seq):
                print(f"[PASTE] SendInput {sent}/{len(seq)} (hata {ctypes.GetLastError()})")
        except Exception as e:
            print(f"[PASTE] {e}")

    def toggle_startup(self, checked: bool):
        try:
            self._sync_launch_at_startup(checked)
        except Exception as e:
            traceback.print_exc()
            QMessageBox.warning(
                None,
                self._tr("startup.error.title", "Error"),
                self._tr("startup.error.body", "Couldn't apply startup setting:\n{error}", error=e),
            )
            try:
                self.action_startup.setChecked(is_launch_at_startup())
            except Exception:
                pass

    def _check_totp_hourly_lock(self):
        """Saatlik TOTP kilitleme kontrolü"""
        if not self.settings.get("totp_hourly_lock", False) or self._totp_prompt_open:
            return
        
        from .totp_manager import TOTPManager
        totp = TOTPManager(self.settings)
        
        if not totp.is_enabled():
            self.is_locked = True
            self.window.hide()
            notify_tray(self.tray, L("🔒 Uygulama Kilitlendi"), L("2FA anahtarı bulunamadığı için erişim durduruldu."))
            return
        
        # Son doğrulamadan bu yana 1 saat geçti mi?
        now = QDateTime.currentDateTime()
        elapsed_secs = self._totp_last_verified.secsTo(now)
        
        if elapsed_secs >= 3600 and not self.is_locked:  # 1 saat = 3600 saniye
            # Doğrulama penceresi açıkken de uygulama kilitli sayılır
            self.is_locked = True
            was_visible = self.window.isVisible()
            self._hide_locked_windows()
            from .ui.totp_dialog import TOTPVerifyDialog
            dlg = TOTPVerifyDialog(self.settings, None, L("Saatlik Güvenlik Doğrulaması"))
            self._totp_prompt_open = True
            try:
                verified = bool(dlg.exec() and dlg.is_verified())
            finally:
                self._totp_prompt_open = False
            
            if verified:
                self.is_locked = False
                self._totp_last_verified = QDateTime.currentDateTime()
                self._last_activity = QDateTime.currentDateTime()
                if was_visible:
                    self.window.show()
            else:
                self._hide_locked_windows()
                notify_tray(
                    self.tray,
                    L("🔒 Uygulama Kilitlendi"),
                    L("Saatlik güvenlik doğrulaması gerekiyor.")
                )
    
    def _check_updates_on_startup(self):
        """Başlangıçta sessiz güncelleme kontrolü"""
        if is_packaged():
            return
        try:
            from .updater import Updater
            
            self._startup_updater = Updater(self.settings, None)
            
            def on_update_available(update_info):
                # Kullanıcıya bildir
                notify_tray(
                    self.tray,
                    L('🔄 Güncelleme Mevcut: v{0}').format(update_info['version']),
                    L("Ayarlar > Hakkında bölümünden güncelleyebilirsiniz.")
                )
            
            self._startup_updater.update_available.connect(on_update_available)
            self._startup_updater.check_for_updates(silent=True)
        except Exception as e:
            print(f"[UPDATE] Başlangıç güncelleme kontrolü hatası: {e}")

    def exit_app(self):
        try:
            self.settings.clear_ephemeral()
        except Exception:
            pass
        try:
            self.hotkey.unregister()
        except Exception:
            pass
        try:
            self.hotkey_paste.unregister()
        except Exception:
            pass
        try:
            self.hotkey_quick_note.unregister()
        except Exception:
            pass
        try:
            self.hotkey_screenshot.unregister()
        except Exception:
            pass
        try:
            self.hotkey_ocr.unregister()
        except Exception:
            pass
        try:
            self.quick_paste.shutdown()
        except Exception:
            pass
        for manager in (
            self.hotkey_snip, self.hotkey_video_record, self.hotkey_instant_replay,
            self.hotkey_paste_cycle, self.hotkey_paste_picker,
        ):
            try:
                manager.unregister()
            except Exception:
                pass
        try:
            widget = self._video_widget()
            if widget is not None:
                widget.shutdown()
        except Exception:
            pass
        try:
            self.tray.hide()
        except Exception:
            pass
        try:
            self.window.close()
        except Exception:
            pass
        self.app.quit()

    def _on_reminder_triggered(self, reminder: dict):
        """Hatırlatma zamanı geldiğinde çağrılır"""
        try:
            notification_type = self.settings.get("reminder_notification_type", "system")
            title = reminder.get("title", "")
            description = reminder.get("description", "")
            sound_enabled = self.settings.get("reminder_sound_enabled", True)
            suppress_popup_for_fullscreen = _is_fullscreen_foreground_app(ignored_pid=self.app.applicationPid())

            if notification_type == "system":
                if sound_enabled:
                    self._play_reminder_sound()
                notify_tray(
                    self.tray,
                    f"⏰ {title}",
                    description if description else self._tr("reminder.time", "Hatırlatma zamanı!")
                )
                return

            if notification_type == "app":
                if sound_enabled:
                    self._play_reminder_sound()
                if suppress_popup_for_fullscreen:
                    print(f"[REMINDER] Full-screen uygulama algılandı, popup gösterilmedi: ID={reminder.get('id')}")
                    return
                if self.settings.get("reminder_show_popup", True):
                    dlg = ReminderNotificationDialog(reminder, self.settings)
                    dlg.snooze_requested.connect(self._on_reminder_snooze)
                    # Modal değil: birden çok hatırlatma sıralanabilsin, uygulama kilitlenmesin
                    popups = getattr(self, "_reminder_popups", None)
                    if popups is None:
                        popups = self._reminder_popups = []
                    popups.append(dlg)
                    dlg.finished.connect(lambda _r, d=dlg: popups.remove(d) if d in popups else None)
                    dlg.show()
                return

            # Bilinmeyen tipler için her ikisini de dene
            if sound_enabled:
                self._play_reminder_sound()
            notify_tray(
                self.tray,
                f"⏰ {title}",
                description if description else self._tr("reminder.time", "Hatırlatma zamanı!")
            )
        except Exception:
            pass
    
    def _on_reminder_snooze(self, reminder_id: int, minutes: int):
        """Hatırlatmayı ertele"""
        try:
            from datetime import datetime, timedelta
            now = datetime.now()
            new_time = now + timedelta(minutes=minutes)
            
            # Zamanı güncelle ve last_triggered'ı sıfırla
            self.storage.update_reminder_time(reminder_id, new_time.isoformat())
            # Aktif yap ki tekrar tetiklenebilsin
            self.storage.set_reminder_active(reminder_id, True)
            
            print(f"[SNOOZE] Hatırlatma #{reminder_id} ertelendi: {new_time.isoformat()}")
            
            notify_tray(
                self.tray,
                self._tr("reminder.snoozed.title", "Hatırlatma ertelendi"),
                self._tr("reminder.snoozed.body", "{minutes} dakika sonra tekrar hatırlatılacak.", minutes=minutes)
            )
        except Exception as e:
            print(f"[SNOOZE] Erteleme hatası: {e}")
            import traceback
            traceback.print_exc()
    
    def _play_reminder_sound(self):
        """Hatırlatma sesi çal"""
        try:
            sound_file = self.settings.get("reminder_sound_file", "default")
            
            print(f"[SOUND] Ses ayarı okundu: {sound_file}")
            
            if sound_file == "default" or not sound_file or sound_file == "":
                # Windows sistem sesi çal
                import winsound
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
                print("[SOUND] Windows default ses çalındı")
            else:
                # Özel ses dosyası çal
                from pathlib import Path
                sound_path = Path(sound_file)
                
                print(f"[SOUND] Ses dosyası kontrol ediliyor:")
                print(f"  - Path: {sound_path}")
                print(f"  - Absolute: {sound_path.absolute()}")
                print(f"  - Exists: {sound_path.exists()}")
                
                if not sound_path.exists():
                    print(f"[SOUND] HATA: Ses dosyası bulunamadı!")
                    return
                
                # QtMultimedia ile çalmayı dene
                if self._sound_player is not None:
                    try:
                        print("[SOUND] QtMultimedia ile ses çalınıyor...")
                        self._sound_player.stop()
                        self._sound_player.play(sound_path)
                        return
                    except Exception as exc:
                        print(f"[SOUND] QtMultimedia hata verdi: {exc}")

                # QtMultimedia yoksa yalnızca WAV dosyalarını winsound ile çal
                if sound_path.suffix.lower() == ".wav":
                    try:
                        import winsound
                        print("[SOUND] winsound fallback devreye girdi...")
                        winsound.PlaySound(str(sound_path), winsound.SND_FILENAME | winsound.SND_ASYNC)
                        return
                    except Exception as exc:
                        print(f"[SOUND] winsound fallback başarısız: {exc}")
                else:
                    print("[SOUND] QtMultimedia kullanılamıyor ve dosya WAV değil, ses çalınamadı.")
        except Exception as e:
            print(f"[SOUND] Genel ses hatası: {e}")
            import traceback
            traceback.print_exc()

    def _on_sound_playback_failed(self, message: str) -> None:
        print(f"[SOUND] Playback error signalled: {message}")


def run_app():
    app = TrayApp()
    sys.exit(app.app.exec())
