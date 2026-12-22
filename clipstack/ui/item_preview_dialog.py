from __future__ import annotations

from urllib.parse import urlparse

from PySide6.QtCore import (
    Qt, QByteArray, QSize, QPropertyAnimation, QEasingCurve, QParallelAnimationGroup,
    QPoint, QPointF, QTimer, QEvent,
)
from PySide6.QtGui import QCloseEvent, QPixmap, QColor, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit, QPushButton, QToolButton, QFrame, QWidget,
    QFileDialog, QScrollArea, QMessageBox, QInputDialog, QLineEdit, QSizeGrip, QSizePolicy,
    QGraphicsDropShadowEffect,
)
import requests

from ..sensitive_detector import ensure_sensitive_access, requires_sensitive_access
from ..utils import resource_path, copy_to_clipboard_safely, svg_icon
from ..storage import ClipItemType
from ..i18n import i18n, L

# Paylaşım için izin verilen sunucu host'ları
_ALLOWED_SHARE_HOSTS = frozenset({
    "taxclip.com",
    "www.taxclip.com",
    "localhost",
    "127.0.0.1",
})


def validate_share_server_url(url: str) -> tuple[bool, str]:
    """Paylaşım sunucu URL'sini whitelist ile doğrula."""
    raw = (url or "").strip()
    if not raw:
        return False, L("Paylaşım sunucu adresi boş.")
    try:
        parsed = urlparse(raw)
    except Exception:
        return False, L("Geçersiz paylaşım sunucu adresi.")

    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError:
        return False, L("Paylaşım sunucusunun portu geçersiz.")

    if scheme not in ("https", "http"):
        return False, L("Paylaşım sunucusu yalnızca http/https olabilir.")

    if parsed.username is not None or parsed.password is not None:
        return False, L("Paylaşım sunucusu adresinde kullanıcı bilgisi bulunamaz.")

    # localhost dışında HTTPS zorunlu
    if host not in ("localhost", "127.0.0.1") and scheme != "https":
        return False, L("Uzak paylaşım sunucusu HTTPS olmalıdır.")

    if host not in _ALLOWED_SHARE_HOSTS:
        return False, (
            L('İzin verilmeyen paylaşım sunucusu: {0}\nİzin verilenler: {1}').format(host, ', '.join(sorted(_ALLOWED_SHARE_HOSTS)))
        )

    if host not in ("localhost", "127.0.0.1") and port not in (None, 443):
        return False, L("Uzak paylaşım sunucusu yalnızca standart HTTPS portunu kullanabilir.")

    # Path traversal / beklenmeyen path kontrolü
    base = f"{scheme}://{parsed.netloc}".rstrip("/")
    return True, base


def row_val(row, key, default=None):
    try:
        return row[key]
    except Exception:
        try:
            return row.get(key, default)  # dict ise
        except Exception:
            return default


class _FitImageLabel(QLabel):
    """Görseli alana sığacak şekilde (büyütmeden) gösterir."""

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self._source = pixmap
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(80, 60)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()

    def _rescale(self):
        if self._source.isNull():
            return
        avail = self.size()
        ratio = self.devicePixelRatioF()
        if self._source.width() <= avail.width() * ratio and self._source.height() <= avail.height() * ratio:
            pm = QPixmap(self._source)
        else:
            pm = self._source.scaled(avail * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(ratio)
        self.setPixmap(pm)


def _paint_icon(kind: str, color: QColor, size: int = 36) -> QIcon:
    """Başlık çubuğu için ince çizgili ikonlar (kaydet / onay)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(color, size / 13.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    s = size / 24.0
    if kind == "save":
        p.drawLine(QPointF(12 * s, 4 * s), QPointF(12 * s, 15 * s))
        p.drawLine(QPointF(7.5 * s, 10.5 * s), QPointF(12 * s, 15 * s))
        p.drawLine(QPointF(16.5 * s, 10.5 * s), QPointF(12 * s, 15 * s))
        path = QPainterPath()
        path.moveTo(4 * s, 15 * s)
        path.lineTo(4 * s, 19 * s)
        path.lineTo(20 * s, 19 * s)
        path.lineTo(20 * s, 15 * s)
        p.drawPath(path)
    elif kind == "check":
        p.drawLine(QPointF(5 * s, 12.5 * s), QPointF(10 * s, 17 * s))
        p.drawLine(QPointF(10 * s, 17 * s), QPointF(19 * s, 7 * s))
    p.end()
    pm.setDevicePixelRatio(1.5)
    return QIcon(pm)


class ItemPreviewDialog(QDialog):
    """Kopyalanan öğenin büyük önizlemesi (çerçevesiz, yuvarlak köşeli)."""

    _SHADOW = 18

    def __init__(self, row, parent=None, settings=None):
        super().__init__(parent)
        self.setWindowTitle(self._tr("preview.title", "Önizleme"))
        self.setModal(True)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        try:
            self.setWindowIcon(svg_icon("assets/icons/expand.svg"))
        except Exception:
            pass
        self.resize(780 + 2 * self._SHADOW, 540 + 2 * self._SHADOW)
        self.setMinimumSize(420 + 2 * self._SHADOW, 280 + 2 * self._SHADOW)
        self._drag_offset: QPoint | None = None

        self.row = row
        parent_window = parent.window() if parent is not None else None
        self.settings = settings or getattr(parent, "settings", None) or getattr(parent_window, "settings", None)
        self.item_type = ClipItemType(row["item_type"])
        self._sensitive_probe_text = self._build_sensitive_probe_text()
        self._requires_sensitive_access = requires_sensitive_access(self.settings, self._sensitive_probe_text)
        self._sensitive_access_granted = not self._requires_sensitive_access
        if self._requires_sensitive_access:
            self._sensitive_access_granted = ensure_sensitive_access(self.settings, self._sensitive_probe_text, self)

        from .quick_paste_popup import popup_theme
        from .reminder_notification import _CloseX

        t = popup_theme()
        self._fg, self._accent = t["fg"], t["accent"]
        fg, accent = self._fg, self._accent

        outer = QVBoxLayout(self)
        outer.setContentsMargins(self._SHADOW, self._SHADOW, self._SHADOW, self._SHADOW)
        self.card = QFrame(self)
        self.card.setObjectName("PreviewCard")
        outer.addWidget(self.card)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 70 if t["is_light"] else 150))
        self.card.setGraphicsEffect(shadow)

        v = QVBoxLayout(self.card)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ---- özel başlık çubuğu
        self.header = QWidget()
        self.header.setObjectName("PreviewHeader")
        self.header.setFixedHeight(54)
        self.header.installEventFilter(self)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(16, 0, 10, 0)
        hl.setSpacing(10)

        self.lbl_icon = QLabel()
        self.lbl_icon.setObjectName("PreviewTypeIcon")
        self.lbl_icon.setFixedSize(32, 32)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        icon_path = {
            ClipItemType.IMAGE: "assets/icons/nav_image.svg",
            ClipItemType.FILE: "assets/icons/nav_file.svg",
        }.get(self.item_type, "assets/icons/nav_text.svg")
        try:
            from .card_common import solid_pixmap

            self.lbl_icon.setPixmap(solid_pixmap(icon_path, accent, 16))
        except Exception:
            pass
        hl.addWidget(self.lbl_icon)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.lbl_title = QLabel(self._tr("preview.title", "Önizleme"))
        self.lbl_title.setObjectName("PreviewTitle")
        self.lbl_meta = QLabel(self._meta_text())
        self.lbl_meta.setObjectName("PreviewMeta")
        title_col.addWidget(self.lbl_title)
        title_col.addWidget(self.lbl_meta)
        hl.addLayout(title_col, 1)

        self.btn_copy = QToolButton()
        self.btn_copy.setObjectName("PreviewAction")
        self.btn_copy.setIcon(svg_icon("assets/icons/copy.svg"))
        self.btn_copy.setToolTip(self._tr("preview.copy", "Kopyala"))
        self.btn_copy.clicked.connect(self._copy)
        hl.addWidget(self.btn_copy)

        self.btn_save = QToolButton()
        self.btn_save.setObjectName("PreviewAction")
        self.btn_save.setIcon(_paint_icon("save", QColor(fg)))
        self.btn_save.setToolTip(self._tr("preview.save", "Farklı kaydet…"))
        self.btn_save.clicked.connect(self._save)
        self.btn_save.setVisible(self.item_type == ClipItemType.IMAGE)
        hl.addWidget(self.btn_save)
        for b in (self.btn_copy, self.btn_save):
            b.setFixedSize(34, 34)
            b.setIconSize(QSize(18, 18))
            b.setCursor(Qt.PointingHandCursor)
            b.setAutoRaise(True)

        sep = QFrame()
        sep.setObjectName("PreviewHeaderSep")
        sep.setFixedSize(1, 20)
        hl.addSpacing(2)
        hl.addWidget(sep)
        hl.addSpacing(2)

        self.btn_close = _CloseX(fg)
        self.btn_close.setFixedSize(32, 32)
        self.btn_close.setToolTip(self._tr("preview.close", "Kapat"))
        self.btn_close.clicked.connect(self.reject)
        hl.addWidget(self.btn_close)
        v.addWidget(self.header)

        divider = QFrame()
        divider.setObjectName("PreviewDivider")
        divider.setFixedHeight(1)
        v.addWidget(divider)

        # ---- içerik
        body = QWidget()
        body.setObjectName("PreviewBody")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(14, 14, 14, 14)
        v.addWidget(body, 1)

        if not self._sensitive_access_granted:
            msg = QLabel(L("Bu içerik hassas veri içeriyor. Görüntülemek veya kopyalamak için doğrulama gerekli."))
            msg.setObjectName("PreviewMessage")
            msg.setWordWrap(True)
            msg.setAlignment(Qt.AlignCenter)
            bl.addWidget(msg, 1)

        elif self.item_type in (ClipItemType.TEXT, ClipItemType.HTML):
            text = self._plain_text()
            edit = QTextEdit()
            edit.setObjectName("PreviewText")
            edit.setReadOnly(True)
            try:
                from ..smart_content import analyze_text, ContentKind
                from .card_common import highlight_code
                smart = analyze_text(text)
                if smart.kind in (ContentKind.CODE, ContentKind.JSON):
                    code = smart.meta.get("pretty") or smart.meta.get("code") or text
                    edit.setHtml(highlight_code(code, max_chars=12000))
                else:
                    edit.setPlainText(text)
            except Exception:
                edit.setPlainText(text)
            bl.addWidget(edit, 1)

        elif self.item_type == ClipItemType.IMAGE:
            blob = row_val(row, "image_blob")
            pm = QPixmap()
            if blob is not None:
                pm.loadFromData(QByteArray(blob))
            if not pm.isNull():
                lbl = _FitImageLabel(pm)
                lbl.setObjectName("PreviewImage")
            else:
                lbl = QLabel(self._tr("item.unsupported", "(Unsupported)"))
                lbl.setObjectName("PreviewMessage")
                lbl.setAlignment(Qt.AlignCenter)
            bl.addWidget(lbl, 1)
        else:
            lbl = QLabel(self._tr("item.unsupported", "(Unsupported)"))
            lbl.setObjectName("PreviewMessage")
            lbl.setAlignment(Qt.AlignCenter)
            bl.addWidget(lbl, 1)

        # Boyutlandırma tutamacı köşeye bindirilir (ayrı satır boşluk bırakıyordu)
        self._grip = QSizeGrip(self.card)
        self._grip.setFixedSize(16, 16)
        self._grip.raise_()

        if not self._sensitive_access_granted:
            self.btn_copy.setEnabled(False)
            self.btn_save.setEnabled(False)

        self._apply_style(t)

    # ---- görünüm -----------------------------------------------------------
    def _apply_style(self, t: dict):
        fg, accent = t["fg"], t["accent"]

        def rgba(c: QColor, a: float) -> str:
            return f"rgba({c.red()},{c.green()},{c.blue()},{a:.3f})"

        menu = t["menu"]
        card_bg = t.get("surface") or menu.get("background") or t["bg"].name()
        border = next((menu[k] for k in ("border", "border-top") if k in menu), f"1px solid {rgba(fg, 0.12)}")
        font = f"font-family: {t['font_family']};" if t["font_family"] else ""
        self.setStyleSheet(f"""
            QFrame#PreviewCard {{ background: {card_bg}; border: {border}; border-radius: 16px; }}
            QFrame#PreviewCard QLabel {{ background: transparent; border: none; {font} }}
            QWidget#PreviewHeader, QWidget#PreviewBody {{ background: transparent; }}
            QFrame#PreviewDivider {{ background: {rgba(fg, 0.08)}; border: none; }}
            QFrame#PreviewHeaderSep {{ background: {rgba(fg, 0.12)}; border: none; }}
            QFrame#PreviewCard QLabel#PreviewTypeIcon {{ background: {rgba(accent, 0.16)}; border-radius: 10px; }}
            QLabel#PreviewTitle {{ color: {rgba(fg, 1.0)}; font-size: 14px; font-weight: 700; }}
            QLabel#PreviewMeta {{ color: {rgba(fg, 0.55)}; font-size: 11px; }}
            QLabel#PreviewMessage {{ color: {rgba(fg, 0.7)}; font-size: 13px; }}
            QFrame#PreviewCard QLabel#PreviewImage {{ background: {rgba(fg, 0.04)}; border-radius: 10px; }}
            QToolButton#PreviewAction {{ background: transparent; border: none; border-radius: 8px; }}
            QToolButton#PreviewAction:hover {{ background: {rgba(fg, 0.10)}; }}
            QToolButton#PreviewAction:pressed {{ background: {rgba(fg, 0.16)}; }}
            QTextEdit#PreviewText {{
                background: {rgba(fg, 0.04)};
                color: {rgba(fg, 0.95)};
                border: none;
                border-radius: 10px;
                padding: 8px 10px;
                font-size: 13px;
                selection-background-color: {rgba(accent, 0.45)};
                {font}
            }}
            QSizeGrip {{ background: transparent; }}
        """)

    def _plain_text(self) -> str:
        text = row_val(self.row, "text_content", "") or ""
        if not text:
            html = row_val(self.row, "html_content", "") or ""
            if html:
                from PySide6.QtGui import QTextDocument
                doc = QTextDocument()
                doc.setHtml(html)
                text = doc.toPlainText()
        return text

    def _meta_text(self) -> str:
        parts = []
        if self.item_type == ClipItemType.IMAGE:
            parts.append(L("Görsel"))
            blob = row_val(self.row, "image_blob")
            if blob is not None:
                pm = QPixmap()
                if pm.loadFromData(QByteArray(blob)):
                    parts.append(f"{pm.width()}×{pm.height()}")
        elif self.item_type in (ClipItemType.TEXT, ClipItemType.HTML):
            parts.append(L("Metin"))
            if self._sensitive_access_granted if hasattr(self, "_sensitive_access_granted") else True:
                parts.append(L('{0} karakter').format(len(self._plain_text())))
        elif self.item_type == ClipItemType.FILE:
            parts.append(L("Dosya"))
        created = str(row_val(self.row, "created_at", "") or "")
        if created:
            try:
                d, tm = created.split(" ")[0], created.split(" ")[1][:5]
                y, m, dd = d.split("-")
                parts.append(f"{dd}.{m}.{y} {tm}")
            except Exception:
                pass
        source = row_val(self.row, "source_app", "") or ""
        if source:
            parts.append(str(source).replace(".exe", ""))
        return "  ·  ".join(parts)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        grip = getattr(self, "_grip", None)
        if grip is not None:
            grip.move(self.card.width() - grip.width() - 4, self.card.height() - grip.height() - 4)
            grip.raise_()

    # ---- başlıktan sürükleme ----------------------------------------------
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
            if et == QEvent.MouseButtonDblClick:
                return True
        return super().eventFilter(obj, event)

    def _flash_copied(self):
        self.btn_copy.setIcon(_paint_icon("check", QColor(self._accent)))
        self.btn_copy.setToolTip(L("Kopyalandı"))
        QTimer.singleShot(1300, lambda: (
            self.btn_copy.setIcon(svg_icon("assets/icons/copy.svg")),
            self.btn_copy.setToolTip(self._tr("preview.copy", "Kopyala")),
        ))

    def exec_animated(self) -> int:
        """Fade-in ile modal aç."""
        animations = bool(True)
        try:
            if self.settings is not None:
                animations = bool(self.settings.get("animations", True))
        except Exception:
            pass

        if not animations:
            self.setWindowOpacity(1.0)
            return self.exec()

        self.setWindowOpacity(0.0)
        QTimer.singleShot(0, self._start_open_animation)
        return self.exec()

    def _start_open_animation(self):
        if not self.isVisible():
            return
        self.raise_()
        self.activateWindow()

        end_pos = self.pos()
        start_pos = end_pos + QPoint(0, 16)
        self.move(start_pos)

        fade_win = QPropertyAnimation(self, b"windowOpacity", self)
        fade_win.setDuration(200)
        fade_win.setStartValue(0.0)
        fade_win.setEndValue(1.0)
        fade_win.setEasingCurve(QEasingCurve.OutCubic)

        slide = QPropertyAnimation(self, b"pos", self)
        slide.setDuration(200)
        slide.setStartValue(start_pos)
        slide.setEndValue(end_pos)
        slide.setEasingCurve(QEasingCurve.OutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(fade_win)
        group.addAnimation(slide)
        group.start()
        self._open_anim = group

    def closeEvent(self, event: QCloseEvent):
        """Make the native title-bar X reliably end the modal event loop."""
        animation = getattr(self, "_open_anim", None)
        if animation is not None:
            animation.stop()
        self.setWindowOpacity(1.0)
        self.reject()
        event.accept()

    def _tr(self, key: str, fallback: str) -> str:
        try:
            s = i18n.t(key)
        except Exception:
            s = ""
        return s if s and s != key else L(fallback)

    def _build_sensitive_probe_text(self) -> str:
        if self.item_type in (ClipItemType.TEXT, ClipItemType.HTML):
            text = row_val(self.row, "text_content", "") or ""
            if text:
                return text
            html = row_val(self.row, "html_content", "") or ""
            if html:
                from PySide6.QtGui import QTextDocument
                doc = QTextDocument()
                doc.setHtml(html)
                return doc.toPlainText()
            return ""
        if self.item_type == ClipItemType.IMAGE:
            return row_val(self.row, "ocr_text", "") or ""
        return ""

    def _copy(self):
        if not self._sensitive_access_granted:
            QMessageBox.warning(
                self,
                L("Erişim Engellendi"),
                L("Bu içerik hassas veri içeriyor. Önce doğrulama gerekli.")
            )
            return
        if self.item_type in (ClipItemType.TEXT, ClipItemType.HTML):
            payload = row_val(self.row, "text_content") or (row_val(self.row, "html_content") or "")
        elif self.item_type == ClipItemType.IMAGE:
            payload = row_val(self.row, "image_blob")
        else:
            payload = None
        if copy_to_clipboard_safely(self, self.item_type, payload):
            self._flash_copied()

    def _save(self):
        if self.item_type != ClipItemType.IMAGE:
            return
        file, _ = QFileDialog.getSaveFileName(self, self._tr("preview.save", "Save As…"), "", "PNG (*.png);;JPEG (*.jpg *.jpeg);;BMP (*.bmp)")
        if not file:
            return
        blob = row_val(self.row, "image_blob")
        if blob is None:
            return
        pm = QPixmap()
        pm.loadFromData(QByteArray(blob))
        pm.save(file)

    def _share(self):
        if not self._sensitive_access_granted:
            QMessageBox.warning(
                self,
                L("Erişim Engellendi"),
                L("Bu içerik hassas veri içeriyor. Önce doğrulama gerekli.")
            )
            return
        # Sunucu ve API anahtarı ayarlardan
        share_server = self.settings.get("share_server_url", "https://taxclip.com") if self.settings else "https://taxclip.com"
        api_key = self.settings.get("share_api_key", "") if self.settings else ""

        ok_url, share_base = validate_share_server_url(share_server)
        if not ok_url:
            QMessageBox.warning(self, L("Güvenlik"), share_base)
            return

        # Süre seçimi
        durations = [(L("Sınırsız"), 0), (L("3 gün"), 3), (L("7 gün"), 7), (L("14 gün"), 14), (L("30 gün"), 30)]
        duration_names = [d[0] for d in durations]
        duration_idx, ok = QInputDialog.getItem(self, L("Paylaşım Süresi"), L("Ne kadar saklansın?"), duration_names, 0, False)
        if not ok:
            return
        duration = durations[duration_names.index(duration_idx)][1]

        # Şifre iste (isteğe bağlı)
        ask_pw, ok = QInputDialog.getText(self, L("Şifreli paylaş?"), L("Paylaşım şifresi (boş bırakılırsa şifresiz olur):"), QLineEdit.Password)
        if not ok:
            return
        password = ask_pw.strip() if ask_pw else None

        content = row_val(self.row, "text_content") or row_val(self.row, "html_content") or ""
        payload = {
            "type": "note",
            "content": content,
            "duration": duration,
            "password": password if password else None,
        }

        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            resp = requests.post(f"{share_base}/api/share", json=payload, headers=headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            url = data["url"]
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(url)
            QMessageBox.information(self, L("Paylaşıldı"), L('Paylaşım linki panoya kopyalandı:\n{0}').format(url))
        except Exception as e:
            QMessageBox.warning(self, L("Hata"), L('Paylaşım başarısız:\n{0}').format(e))
