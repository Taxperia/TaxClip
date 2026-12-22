from __future__ import annotations
import json
import os
import time
from pathlib import Path
from .windows_package import is_packaged

# Bellekte tutulan, asla diske yazılmayan anahtarlar
_EPHEMERAL_KEYS = frozenset({
    "encryption_key",
})

# Diskte kalmaması gereken hassas ayar anahtarları (yüklemede temizlenir)
_SENSITIVE_PERSIST_KEYS = frozenset({
    "encryption_key",
    "google_client_secret",
    "share_api_key",
})

_PROTECTED_KEYS = frozenset({"share_api_key"})
_SETTINGS_SECRET_ENTROPY = b"taxclip-settings-v1"


def initial_language() -> str:
    """Ayar dosyası yokken (ilk açılış) kullanılacak arayüz dili.

    Önce kurulum sihirbazında seçilen dile (HKCU, Software/TaxClip anahtarındaki
    InstallLanguage değeri), yoksa Windows arayüz diline bakar: Türkçe ise "tr",
    diğer her durumda "en".
    """
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\TaxClip") as key:
            value, _ = winreg.QueryValueEx(key, "InstallLanguage")
        value = str(value).strip().lower()
        if value in ("tr", "turkish"):
            return "tr"
        if value in ("en", "english"):
            return "en"
    except Exception:
        pass
    try:
        import ctypes
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "tr" if (lang_id & 0x3FF) == 0x1F else "en"  # LANG_TURKISH
    except Exception:
        return "tr"


class Settings:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._ephemeral: dict = {}  # yalnızca bellek
        self.load_failed = False    # ayar dosyası ve yedeği okunamadı
        self._data = {
            "first_run": True,
            "language": "tr",
            "theme": "default",
            "ui_font_family": "",                 # Arayüz yazı tipi ("" = sistem varsayılanı)
            "hide_after_copy": False,
            "stay_on_top": False,
            "animations": True,
            "max_items": 1000,
            "dedupe_window_ms": 1200,
            "confirm_delete": True,
            "show_toast": True,
            "tray_icon": "assets/icons/tray/tray1.svg",  # .svg olarak güncellendi
            "tray_notifications": True,
            "launch_at_startup": not is_packaged(),
            "hotkey": "windows+v",
            "hotkey_screenshot": "ctrl+shift+s",  # Tam ekran screenshot
            "hotkey_paste_cycle": "ctrl+alt+v",   # Basılı tut + V V V: son içerikler arasında dolaş
            "hotkey_paste_picker": "alt+shift+v", # İmleç yanında seçim menüsü
            "quick_paste_count": 5,               # Hızlı yapıştırmada gösterilecek öğe sayısı
            "pause_recording": False,
            "encrypt_data": False,                # Şifreleme aktif mi?
            "encryption_password_hash": "",       # PBKDF2 doğrulayıcı; parola değildir
            "save_images_externally": False,      # Resimleri harici klasöre kaydet
            "external_images_path": "",           # Harici resim klasörü yolu
            "auto_delete_enabled": False,          # Otomatik silme switch
            "auto_delete_days": 7,                 # Gün seçimi (varsayılan 7)
            "auto_delete_keep_fav": True,          # Favoriler korunsun mu? (varsayılan açık)
            "share_server_url": "https://taxclip.com",   # veya test için https://localhost:5000
            "share_api_key": "",  # API anahtarı (kötüye kullanıma karşı)              
            "reminder_sound_enabled": True,           # Ses çalsın mı?
            "reminder_sound_file": "default",         # Ses dosyası yolu (default = sistem sesi)
            "reminder_notification_type": "system",   # "system" veya "app" (uygulama içi)
            "reminder_show_popup": True,              # Popup pencere göster
            "reminder_popup_position": "center",      # top_left/top_center/top_right/center/bottom_*/custom
            "reminder_popup_animation": "slide",      # slide/fade/pop/bounce/none
            "reminder_popup_custom_pos": None,        # "custom" konumda sürüklenip bırakılan yer [x, y]
            "reminder_auto_snooze": False,            # Otomatik erteleme
            "reminder_snooze_minutes": 5,             # Erteleme süresi (dakika)
            "ocr_enabled": False,                     # OCR (Optik Karakter Tanıma) aktif mi?
            "ocr_language": "tur+eng",                # OCR dili (tur=Türkçe, eng=İngilizce)
            "tesseract_path": "",                     # Tesseract yolu (boşsa otomatik bulur)
            "hotkey_ocr": "ctrl+shift+t",             # Ekran bölgesinden OCR kısayolu
            "windows_hello_enabled": False,           # Windows Hello ile iki faktörlü doğrulama
            "biometric_lock_on_startup": False,       # Başlangıçta kilit ekranı göster
            "biometric_lock_timeout": 0,              # Hareketsizlikte kilitle, dakika (0=kapalı)
            "sensitive_data_detection": True,         # Hassas veri algılama aktif
            "mask_credit_cards": True,                # Kredi kartlarını maskele
            "mask_passwords": True,                   # Şifreleri maskele
            "mask_api_keys": True,                    # API anahtarlarını maskele
            "mask_emails": False,                     # Email adreslerini maskele
            "mask_phones": False,                     # Telefon numaralarını maskele
            "mask_tc_ids": True,                      # TC kimlik numaralarını maskele
            "mask_ibans": True,                       # IBAN numaralarını maskele
            "block_sensitive_data": is_packaged(),    # Hassas veri içeren metinleri hiç kaydetme
            "exclude_apps_enabled": True,
            "excluded_apps": "keepass.exe,keepassxc.exe,1password.exe,bitwarden.exe,lastpass.exe",
            "auto_clear_clipboard_seconds": 30,       # 0=kapalı
            "pause_until": "",
            "compact_mode_default": False,
            "sidebar_collapsed": False,
        }

    @property
    def backup_path(self) -> Path:
        return self.path.with_suffix(".json.bak")

    def _read_file(self) -> dict | None:
        """Ayar dosyasını oku; bozuksa yedeğe dön, o da yoksa load_failed işaretle."""
        for path in (self.path, self.backup_path):
            try:
                loaded = json.loads(path.read_text("utf-8"))
                if isinstance(loaded, dict):
                    if path != self.path:
                        print("[SETTINGS] Ayar dosyası bozuk; yedekten yüklendi")
                    return loaded
            except Exception:
                continue
        try:
            # Bozuk dosyayı elle kurtarılabilsin diye sakla
            os.replace(self.path, self.path.with_suffix(".json.corrupt"))
        except OSError:
            pass
        self.load_failed = True
        return None

    @staticmethod
    def _write_atomic(path: Path, text: str) -> None:
        temp = path.with_name(f".{path.name}.tmp")
        with open(temp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(5):
            try:
                os.replace(temp, path)
                return
            except PermissionError:
                # Virüs tarayıcı vb. dosyayı kısa süre kilitleyebilir
                if attempt == 4:
                    raise
                time.sleep(0.05)

    def load(self):
        migrated_protected = {}
        has_file = self.path.exists() or self.backup_path.exists()
        if not has_file:
            self._data["language"] = initial_language()
        if has_file:
            try:
                loaded = self._read_file()
                if self.load_failed:
                    self._data["language"] = initial_language()
                if isinstance(loaded, dict):
                    if "language" not in loaded:
                        loaded["language"] = initial_language()
                    # Diskte kalmış hassas anahtarları temizle
                    dirty = False
                    for key in list(loaded.keys()):
                        if key in _SENSITIVE_PERSIST_KEYS or key in _EPHEMERAL_KEYS:
                            value = loaded.pop(key, None)
                            if key in _PROTECTED_KEYS and value:
                                migrated_protected[key] = value
                            dirty = True
                    self._data.update(loaded)
                    # Kaldırılan temalar (Ocean, Retro) -> Varsayılan
                    if self._data.get("theme") in ("ocean", "retro"):
                        self._data["theme"] = "default"
                        dirty = True
                    if dirty:
                        self.save()
            except Exception:
                pass
        try:
            from .secure_storage import read_protected_file
            protected_path = self.path.with_suffix(".secrets")
            protected_json = read_protected_file(protected_path, _SETTINGS_SECRET_ENTROPY)
            if protected_json:
                values = json.loads(protected_json)
                if isinstance(values, dict):
                    for key in _PROTECTED_KEYS:
                        if values.get(key):
                            self._ephemeral[key] = values[key]
        except Exception:
            pass
        self._ephemeral.update(migrated_protected)
        if migrated_protected:
            self.save()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Ephemeral ve hassas anahtarları diske yazma
        to_save = {
            k: v for k, v in self._data.items()
            if k not in _EPHEMERAL_KEYS and k not in _SENSITIVE_PERSIST_KEYS
        }
        payload = json.dumps(to_save, ensure_ascii=False, indent=2)
        self._write_atomic(self.path, payload)
        try:
            self._write_atomic(self.backup_path, payload)
        except OSError:
            pass
        try:
            from .secure_storage import write_protected_file
            protected_values = {
                key: self._ephemeral.get(key)
                for key in _PROTECTED_KEYS
                if self._ephemeral.get(key)
            }
            write_protected_file(
                self.path.with_suffix(".secrets"),
                json.dumps(protected_values, ensure_ascii=False),
                _SETTINGS_SECRET_ENTROPY,
            )
        except Exception:
            # Ana ayarların kaydedilmesi gizli alan depolama hatası yüzünden bozulmasın.
            pass

    def get(self, key, default=None):
        if key in _EPHEMERAL_KEYS or key in _PROTECTED_KEYS:
            return self._ephemeral.get(key, default)
        return self._data.get(key, default)

    def set(self, key, value):
        if key in _EPHEMERAL_KEYS or key in _PROTECTED_KEYS:
            self._ephemeral[key] = value
            # Eski disk kalıntısını temizle
            self._data.pop(key, None)
            return
        self._data[key] = value

    def clear_ephemeral(self):
        """Oturum sonunda bellek anahtarlarını temizle."""
        self._ephemeral.clear()
