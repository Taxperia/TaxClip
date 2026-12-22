from __future__ import annotations
import json
import re
import sys
import time
import zlib
import html as htmllib
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QObject, Signal, QMimeData, QBuffer, QByteArray, QIODevice, QTimer, QUrl
from PySide6.QtGui import QClipboard, QImage, QTextDocument
from .storage import Storage, ClipItemType
from .sensitive_detector import get_sensitive_detector, contains_sensitive_data
from .win_process import (
    CLIPBOARD_IGNORE_FORMATS,
    clipboard_has_ignore_format,
    get_clipboard_owner_process_name,
    get_clipboard_sequence_number,
    get_foreground_process_name,
)

ZERO_WIDTH = "\u200b\u200c\u200d\uFEFF"
OBJECT_REPLACEMENT = "\ufffc"

# Ekran alıntısı araçları panoyu birkaç adımda / gecikmeli render ile doldurur.
_SETTLE_DELAY_MS = 150
_RETRY_DELAYS_MS = (150, 350, 750, 1500)
_RETRY = object()

_url_like_re = re.compile(
    r"^(?:https?:\/\/)?(?:www\.)?[\w\-\.]+\.[a-zA-Z]{2,}(?:[\/\?#][^\s]*)?$",
    re.IGNORECASE,
)
_href_re = re.compile(r'href\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)

def strip_invisible(s: str) -> str:
    return (s or "").strip().translate({ord(ch): None for ch in ZERO_WIDTH})

def looks_like_url(s: str) -> bool:
    s = strip_invisible(s)
    if not s or " " in s or "\n" in s or "\t" in s:
        return False
    return bool(_url_like_re.match(s))

def canonicalize_url(s: str) -> str:
    s = strip_invisible(s)
    s = htmllib.unescape(s)
    s = s.strip(" \t\r\n.,;)")
    if s.lower().startswith("http://"):
        s = "https://" + s[7:]
    elif not s.lower().startswith("https://"):
        s = "https://" + s.lstrip("/")
    return s

def extract_href_from_html(html: str) -> str | None:
    m = _href_re.search(html or "")
    if not m:
        return None
    href = m.group(1).strip()
    if href.lower().startswith(("javascript:", "data:", "mailto:")):
        return None
    return href

def html_to_plain_text(html: str) -> str:
    doc = QTextDocument()
    doc.setHtml(html or "")
    return doc.toPlainText()

def fingerprint_bytes(b: bytes) -> str:
    """
    Kısa ömürlü pano dedupe anahtarı (kimlik doğrulama / parola saklama DEĞİL).
    Kriptografik hash kullanılmaz — CodeQL py/weak-sensitive-data-hashing
    false-positive'ini önlemek için length + Adler32 + CRC32 içerik kimliği.
    """
    data = b or b""
    a = zlib.adler32(data) & 0xFFFFFFFF
    c = zlib.crc32(data) & 0xFFFFFFFF
    return f"{len(data):x}-{a:08x}-{c:08x}"

def fingerprint_text(s: str) -> str:
    """Kısa ömürlü metin dedupe anahtarı (kimlik doğrulama / parola saklama DEĞİL)."""
    return fingerprint_bytes((s or "").encode("utf-8", errors="replace"))

def _paths_from_mime(md: QMimeData) -> list[str]:
    """CF_HDROP / hasUrls dosya listesini çıkar."""
    paths: list[str] = []
    if not md or not md.hasUrls():
        return paths
    for url in md.urls():
        try:
            if isinstance(url, QUrl):
                local = url.toLocalFile()
            else:
                local = str(url)
            if not local and str(url).startswith("file:"):
                parsed = urlparse(str(url))
                local = unquote(parsed.path)
                if local.startswith("/") and len(local) > 2 and local[2] == ":":
                    local = local[1:]
            if local:
                paths.append(str(Path(local)))
        except Exception:
            continue
    # Yalnızca gerçek dosya/klasör yolları (web URL'leri değil)
    return [p for p in paths if p and (":\\" in p or p.startswith("\\\\") or p.startswith("/"))]


class ClipboardWatcher(QObject):
    item_added = Signal(object)   # sqlite3.Row

    def __init__(self, clipboard: QClipboard, storage: Storage, settings):
        super().__init__()
        self.clipboard = clipboard
        self.storage = storage
        self.settings = settings
        self._paused = bool(settings.get("pause_recording", False))
        self._last_fp: str | None = None
        self._last_ts: float = 0.0
        # Dedupe süresini ayarlardan al (ms -> saniye)
        self._dedupe_window_sec = settings.get("dedupe_window_ms", 1200) / 1000.0
        self._clear_timer: QTimer | None = None
        self.sensitive_detector = get_sensitive_detector(settings)

        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.timeout.connect(self._on_clip_changed)
        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._on_clip_changed)
        self._retry_attempt = 0
        self._handled_seq: int | None = get_clipboard_sequence_number()
        self.clipboard.dataChanged.connect(self._on_data_changed)

        # Windows'ta dataChanged sinyali bazen tetiklenmiyor — polling fallback
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(500 if self._handled_seq is not None else 1500)
        self._poll_timer.timeout.connect(self._poll_clipboard)
        self._poll_timer.start()
        self._last_poll_text: str | None = None
        self._last_poll_img_fp: str | None = None
        self._ignore_until: float = 0.0
        print("[CLIPBOARD] Watcher başlatıldı (dataChanged + polling fallback)")

    def set_paused(self, paused: bool):
        self._paused = paused
        if paused:
            self._settle_timer.stop()
            self._retry_timer.stop()
        else:
            # Duraklatma sırasında kopyalananlar devam edince yakalanmasın.
            self._handled_seq = get_clipboard_sequence_number()

    def ignore_own_change(self, text: str | None = None, window_sec: float = 1.5):
        """Uygulamanın kendi pano yazımını (hızlı yapıştırma) geçmişe tekrar ekleme."""
        self._ignore_until = time.time() + max(0.2, window_sec)
        self._settle_timer.stop()
        self._retry_timer.stop()
        self._retry_attempt = 0
        self._handled_seq = get_clipboard_sequence_number()
        if text:
            self._last_poll_text = text.strip()

    def _on_data_changed(self):
        if self._paused:
            return
        self._retry_attempt = 0
        self._retry_timer.stop()
        self._settle_timer.start(_SETTLE_DELAY_MS)

    @staticmethod
    def _is_image_only(md: QMimeData | None) -> bool:
        """Panoda yalnızca görsel var mı (metin/dosya yok; HTML varsa sadece <img>)."""
        if md is None or not md.hasImage() or md.hasText() or _paths_from_mime(md):
            return False
        if md.hasHtml():
            plain = strip_invisible(html_to_plain_text(md.html())).replace(OBJECT_REPLACEMENT, "")
            return not plain.strip()
        return True

    def _excluded_apps(self) -> set[str]:
        raw = self.settings.get("excluded_apps", "") if self.settings else ""
        if isinstance(raw, list):
            items = raw
        else:
            items = [x.strip() for x in str(raw or "").replace(";", ",").split(",") if x.strip()]
        # Varsayılan güvenlik listesi
        defaults = {
            "keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe",
            "lastpass.exe", "enpass.exe", "dashlane.exe",
        }
        return {x.lower() for x in items} | defaults

    def _should_skip_source_app(self, process_name: str | None, image_only: bool = False) -> bool:
        if not self.settings or not self.settings.get("exclude_apps_enabled", True):
            return False
        proc = (process_name or "").lower()
        # Kaynak uygulama belirlenemiyorsa parola yöneticisi korumasını
        # sessizce baypas etmek yerine Windows'ta fail-closed davran.
        # Print Screen bölge seçimi kapanırken ön plan penceresi kısa süre boş
        # kalır; metin taşımayan saf görseller bu yüzden kaybolmamalı.
        if not proc:
            return sys.platform == "win32" and not image_only
        excluded = self._excluded_apps()
        return proc in excluded or any(proc.endswith(x) for x in excluded)

    @staticmethod
    def _marked_as_private(md: QMimeData) -> bool:
        """Kaynak uygulama içeriğin geçmişe alınmamasını istemiş mi?"""
        if clipboard_has_ignore_format():
            return True
        for fmt in md.formats():
            if any(name in fmt for name in CLIPBOARD_IGNORE_FORMATS):
                return True
            if "CanIncludeInClipboardHistory" in fmt:
                data = bytes(md.data(fmt))
                if data and not any(data):
                    return True
        return False

    def _remember_skipped_clipboard(self, md: QMimeData) -> None:
        """Polling'in hariç tutulan içeriği odak değişince yeniden yakalamasını önle."""
        try:
            if md.hasText():
                self._last_poll_text = (md.text() or "").strip()
            img = self.clipboard.image()
            if img and not img.isNull():
                ba = QByteArray()
                buf = QBuffer(ba)
                buf.open(QIODevice.WriteOnly)
                img.save(buf, "PNG")
                self._last_poll_img_fp = fingerprint_bytes(bytes(ba))
        except Exception:
            pass

    def _schedule_clipboard_clear(self, text: str, clipboard_text: str | None = None):
        """Hassas veri panodan otomatik temizlensin.

        *text* maskelenmemiş içeriktir; karşılaştırma panodaki ham metinle yapılır.
        """
        if not self.settings:
            return
        secs = int(self.settings.get("auto_clear_clipboard_seconds", 0) or 0)
        if secs <= 0:
            return
        if not contains_sensitive_data(text, self.settings):
            return
        if self._clear_timer is not None:
            self._clear_timer.stop()
            self._clear_timer.deleteLater()
        self._clear_timer = QTimer(self)
        self._clear_timer.setSingleShot(True)
        captured = text if clipboard_text is None else clipboard_text
        captured_seq = get_clipboard_sequence_number()

        def _clear():
            try:
                if captured:
                    unchanged = self.clipboard.text() == captured
                else:
                    # Yalnızca HTML taşıyan pano: metin boş olduğu için sıra numarasına bak
                    unchanged = captured_seq is not None and get_clipboard_sequence_number() == captured_seq
                if unchanged:
                    self.clipboard.clear()
                    print(f"[CLIPBOARD] Hassas içerik {secs}s sonra temizlendi")
            except Exception:
                pass

        self._clear_timer.timeout.connect(_clear)
        self._clear_timer.start(secs * 1000)

    def _should_skip_by_fingerprint(self, fp: str) -> bool:
        now = time.time()
        if self._last_fp == fp and (now - self._last_ts) < self._dedupe_window_sec:
            return True
        self._last_fp = fp
        self._last_ts = now
        return False

    def _on_clip_changed(self):
        if self._paused:
            return
        if time.time() < self._ignore_until:
            self._settle_timer.stop()
            self._retry_timer.stop()
            self._retry_attempt = 0
            self._handled_seq = get_clipboard_sequence_number()
            return
        self._settle_timer.stop()
        self._retry_timer.stop()
        seq = get_clipboard_sequence_number()
        try:
            pending = self._capture_current() is _RETRY
        except Exception as e:
            print(f"[CLIPBOARD] Yakalama hatası: {e}")
            pending = True
        if pending and self._retry_attempt < len(_RETRY_DELAYS_MS):
            self._retry_timer.start(_RETRY_DELAYS_MS[self._retry_attempt])
            self._retry_attempt += 1
            return
        self._retry_attempt = 0
        self._handled_seq = seq

    def _capture_current(self):
        md: QMimeData | None = self.clipboard.mimeData()
        if md is None or not md.formats():
            # Pano başka bir süreç tarafından kilitli ya da henüz doldurulmadı.
            return _RETRY

        if self._marked_as_private(md):
            self._remember_skipped_clipboard(md)
            print("[CLIPBOARD] Kaynak uygulama içeriği gizli işaretlemiş; kaydedilmedi")
            return

        image_only = self._is_image_only(md)
        foreground_app = get_foreground_process_name()
        owner_app = get_clipboard_owner_process_name()
        source_app = foreground_app or owner_app
        # Parola yöneticisi kopyalayıp küçülebilir: öndeki pencere başka olsa da
        # panoya gerçekten yazan uygulama ayrıca kontrol edilir.
        if self._should_skip_source_app(source_app, image_only=image_only) or (
            owner_app and self._should_skip_source_app(owner_app)
        ):
            self._remember_skipped_clipboard(md)
            print(f"[CLIPBOARD] Hariç tutulan/belirlenemeyen uygulama: {source_app or 'bilinmiyor'}")
            return

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 0) Dosya/klasör listesi (CF_HDROP)
        file_paths = _paths_from_mime(md)
        if file_paths:
            payload = json.dumps({"paths": file_paths}, ensure_ascii=False)
            fp = "F:" + fingerprint_text(payload)
            if self._should_skip_by_fingerprint(fp):
                return
            row = self.storage.add_item(
                ClipItemType.FILE, payload, None, None, created_at, source_app=source_app
            )
            if row is not None:
                self.item_added.emit(row)
            return

        # 1) Yalnızca gerçek görsel kopyası. Bazı Windows uygulamaları metinle
        # birlikte eski bir bitmap formatı da taşıyabilir; metni yutma.
        if image_only:
            img: QImage = self.clipboard.image()
            if img is None or img.isNull():
                # Gecikmeli render: görsel verisi henüz hazır değil.
                return _RETRY
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            img.save(buf, "PNG")
            img_bytes = bytes(ba)
            if not img_bytes:
                return _RETRY
            self._last_poll_img_fp = fingerprint_bytes(img_bytes)
            fp = "I:" + self._last_poll_img_fp
            if self._should_skip_by_fingerprint(fp):
                return
            row = self.storage.add_item(
                ClipItemType.IMAGE, None, img_bytes, None, created_at, source_app=source_app
            )
            if row is not None:
                self.item_added.emit(row)
            return

        html = md.html() if md.hasHtml() else ""
        raw_text = md.text() if md.hasText() else ""
        text = raw_text.strip()

        # Ayarlar yeniden başlatmadan geçerli olsun
        self.sensitive_detector = get_sensitive_detector(self.settings)
        # Kayıt engellense ya da maskelense de panodaki asıl metin temizlenmeli
        self._schedule_clipboard_clear(text or html_to_plain_text(html).strip(), raw_text)

        # 2) URL'leri tekilleştirip HTTPS TEXT olarak kaydet
        url_from_html = extract_href_from_html(html) if html else None
        candidate_url = None
        if url_from_html and looks_like_url(url_from_html):
            candidate_url = canonicalize_url(url_from_html)
        elif text and looks_like_url(text):
            candidate_url = canonicalize_url(text)

        if candidate_url:
            fp = "T:" + fingerprint_text(candidate_url)
            if self._should_skip_by_fingerprint(fp):
                return
            row = self.storage.add_item(
                ClipItemType.TEXT, candidate_url, None, None, created_at, source_app=source_app
            )
            if row is not None:
                self.item_added.emit(row)
            return

        # 3) HTML varsa: önce plain'e çevir, metinle eşleşiyorsa TEXT olarak kaydet
        if md.hasHtml():
            plain_from_html = html_to_plain_text(html).strip()
            if plain_from_html and (not text or strip_invisible(plain_from_html) == strip_invisible(text)):
                norm_text = strip_invisible(plain_from_html)
                if not norm_text:
                    return
                
                # Hassas veri kontrolü
                should_block, block_reason = self.sensitive_detector.should_block(norm_text)
                if should_block:
                    print(f"[SENSITIVE] HTML metni engellendi: {block_reason}")
                    return
                
                # Hassas veriyi maskele
                masked_text, was_masked = self.sensitive_detector.mask_text(norm_text)
                if was_masked:
                    print(f"[SENSITIVE] HTML'den çıkan metin maskelendi")
                    norm_text = masked_text
                
                fp = "T:" + fingerprint_text(norm_text)
                if self._should_skip_by_fingerprint(fp):
                    return
                is_sens = contains_sensitive_data(norm_text, self.settings) if not was_masked else True
                row = self.storage.add_item(
                    ClipItemType.TEXT, norm_text, None, None, created_at,
                    source_app=source_app, is_sensitive=is_sens,
                )
                if row is not None:
                    self.item_added.emit(row)
                return

            # Gerçek zengin HTML ise ham HTML'i kaydet (önizleme düz metin olacak)
            fp = "H:" + fingerprint_text(html)
            if self._should_skip_by_fingerprint(fp):
                return
            row = self.storage.add_item(
                ClipItemType.HTML, None, None, html, created_at, source_app=source_app
            )
            if row is not None:
                self.item_added.emit(row)
            return

        # 4) Sade metin
        if md.hasText():
            norm_text = strip_invisible(text)
            if not norm_text:
                return
            
            # Hassas veri kontrolü
            should_block, block_reason = self.sensitive_detector.should_block(norm_text)
            if should_block:
                print(f"[SENSITIVE] Metin engellendi: {block_reason}")
                return
            
            # Hassas veriyi maskele
            masked_text, was_masked = self.sensitive_detector.mask_text(norm_text)
            if was_masked:
                print(f"[SENSITIVE] Hassas veri maskelendi")
                norm_text = masked_text
            
            fp = "T:" + fingerprint_text(norm_text)
            if self._should_skip_by_fingerprint(fp):
                return
            is_sens = contains_sensitive_data(norm_text, self.settings) if not was_masked else True
            row = self.storage.add_item(
                ClipItemType.TEXT, norm_text, None, None, created_at,
                source_app=source_app, is_sensitive=is_sens,
            )
            if row is not None:
                self.item_added.emit(row)

    # ---- Polling fallback ----
    def _poll_clipboard(self):
        """dataChanged tetiklenmezse periyodik kontrol."""
        if self._paused:
            return
        if self._settle_timer.isActive() or self._retry_timer.isActive():
            return
        seq = get_clipboard_sequence_number()
        if seq is not None:
            if seq != self._handled_seq:
                self._retry_attempt = 0
                self._on_clip_changed()
            return
        try:
            md = self.clipboard.mimeData()
            if md is None:
                return

            # Metin kontrolü
            if md.hasText():
                txt = (md.text() or "").strip()
                if txt and txt != self._last_poll_text:
                    self._on_clip_changed()
                    self._last_poll_text = txt
                    return

            # Görsel kontrolü
            img = self.clipboard.image()
            if img and not img.isNull():
                ba = QByteArray()
                buf = QBuffer(ba)
                buf.open(QIODevice.WriteOnly)
                img.save(buf, "PNG")
                fp = fingerprint_bytes(bytes(ba))
                if fp != self._last_poll_img_fp:
                    self._on_clip_changed()
                    self._last_poll_img_fp = fp
                    return
        except Exception as e:
            print(f"[CLIPBOARD POLL] Hata: {e}")
