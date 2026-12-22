"""Çizim kartı — resim kartın üst kısmını kaplar, başlık altta."""
from __future__ import annotations

import base64

from PySide6.QtCore import QRect, QRectF, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QHBoxLayout, QLabel, QMenu, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from .card_common import CARD_W, CARD_H, LIST_H, apply_card_view_mode, format_card_date, make_tool_button
from .drawing_widget import ink_bounds
from ..i18n import L

CROP_PADDING = 0.06  # çizimin çevresinde bırakılan boşluk (resim genişliğine oranla)


class _DrawingThumb(QWidget):
    """Boş kenarları kırpılmış çizimi, alanı dolduracak büyüklükte gösterir."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DrawingThumb")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._image: QImage | None = None
        self._source = QRect()
        self._message = ""

    def set_image(self, image: QImage | None, message: str = ""):
        self._image, self._message = image, message
        if image is not None:
            full = image.rect()
            bounds = ink_bounds(image)
            if bounds:
                pad = int(image.width() * CROP_PADDING)
                area = QRect(*bounds).adjusted(-pad, -pad, pad, pad)
                # Tek nokta gibi çok küçük çizimler devasa büyümesin
                min_w, min_h = full.width() // 3, full.height() // 3
                if area.width() < min_w:
                    area = QRect(area.center().x() - min_w // 2, area.y(), min_w, area.height())
                if area.height() < min_h:
                    area = QRect(area.x(), area.center().y() - min_h // 2, area.width(), min_h)
                full = area.intersected(full)
            self._source = full
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect, 9, 9)
        p.setClipPath(clip)
        if self._image is None:
            p.drawText(rect, Qt.AlignCenter, self._message)
            return
        p.fillRect(rect, Qt.white)
        ratio = self.devicePixelRatioF()
        source = self._source
        scale = min(rect.width() / source.width(), rect.height() / source.height())
        width, height = source.width() * scale, source.height() * scale
        target = QRectF((rect.width() - width) / 2, (rect.height() - height) / 2, width, height)
        # Büyük resmi doğrudan küçültmek ince çizgileri kırar; önce yumuşak ölçekle
        scaled = self._image.copy(source).scaled(
            max(1, round(width * ratio)), max(1, round(height * ratio)),
            Qt.IgnoreAspectRatio, Qt.SmoothTransformation,
        )
        p.drawImage(target, scaled)


class DrawingCardWidget(QWidget):
    edit_requested = Signal(int)
    delete_requested = Signal(int)
    LIST_H = LIST_H

    def __init__(self, drawing: dict, parent=None):
        super().__init__(parent)
        self.drawing = drawing
        self.drawing_id = drawing["id"]
        self._view_mode = "grid"

        self.setObjectName("ItemCard")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedSize(CARD_W, CARD_H)
        self.setCursor(Qt.PointingHandCursor)

        self._layout = QBoxLayout(QBoxLayout.TopToBottom, self)
        self._layout.setContentsMargins(8, 8, 8, 7)
        self._layout.setSpacing(6)

        self.preview = _DrawingThumb()
        self._layout.addWidget(self.preview, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(4, 0, 0, 0)
        bottom.setSpacing(4)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        title = drawing.get("title") or L("Çizim")
        self.lbl_title = QLabel(str(title)[:36])
        self.lbl_title.setObjectName("ItemTitle")
        self.lbl_title.setStyleSheet("font-weight: 600; font-size: 11px; background: transparent; border: none;")
        texts.addWidget(self.lbl_title)
        self.lbl_meta = QLabel(format_card_date(str(drawing.get("created_at", "") or "")))
        self.lbl_meta.setObjectName("MetaLabel")
        self.lbl_meta.setStyleSheet("font-size: 10px; color: #94a3b8; background: transparent; border: none;")
        texts.addWidget(self.lbl_meta)
        bottom.addLayout(texts, 1)

        self.btn_copy = make_tool_button("CopyButton", "assets/icons/expand.svg", L("Aç"))
        self.btn_copy.clicked.connect(lambda: self.edit_requested.emit(self.drawing_id))
        bottom.addWidget(self.btn_copy)
        self.btn_more = make_tool_button("MoreButton", "assets/icons/more_vert.svg", L("Diğer"), "⋮")
        # Açılır menü (önceden kart tıklamasıyla aynı şekilde düzenleyiciyi açıyordu)
        self.btn_more.clicked.connect(
            lambda: self._show_context_menu(self.btn_more.mapToGlobal(self.btn_more.rect().bottomLeft()))
        )
        bottom.addWidget(self.btn_more)
        self._layout.addLayout(bottom)

        self._load_thumbnail()
        mode = getattr(getattr(self.window(), "chip_bar", None), "view_mode", "grid")
        self.set_view_mode(mode)

    def set_view_mode(self, mode: str):
        apply_card_view_mode(self, mode)
        # Liste satırında resim solda, metin yanında
        is_list = mode == "list"
        self._layout.setDirection(QBoxLayout.LeftToRight if is_list else QBoxLayout.TopToBottom)
        self._layout.setStretch(0, 0 if is_list else 1)
        self._layout.setStretch(1, 1 if is_list else 0)
        if is_list:
            self._layout.setSpacing(12)
            self.preview.setFixedWidth(120)
        else:
            self.preview.setMinimumWidth(0)
            self.preview.setMaximumWidth(16777215)
        self.updateGeometry()

    def _load_thumbnail(self):
        self._full_pixmap = None
        data = self.drawing.get("image_data") or self.drawing.get("image")
        if not data:
            self.preview.set_image(None, L("Çizim yok"))
            return
        try:
            if isinstance(data, str):
                data = base64.b64decode(data + "=" * (-len(data) % 4))
            image = QImage()
            if not image.loadFromData(bytes(data)):
                self.preview.set_image(None, L("Önizleme yok"))
                return
            self._full_pixmap = QPixmap.fromImage(image)
            self.preview.set_image(image)
        except Exception:
            self.preview.set_image(None, L("Önizleme hatası"))

    def _copy_image(self):
        pm = self._full_pixmap
        if pm is not None and not pm.isNull():
            QApplication.clipboard().setPixmap(pm)

    def _show_context_menu(self, global_pos):
        menu = QMenu(self)
        menu.addAction(L("Düzenle…"), lambda: self.edit_requested.emit(self.drawing_id))
        act_copy = menu.addAction(L("Görsel olarak kopyala"), self._copy_image)
        act_copy.setEnabled(self._full_pixmap is not None)
        menu.addSeparator()
        menu.addAction(L("Sil"), lambda: self.delete_requested.emit(self.drawing_id))
        menu.exec(global_pos)

    def contextMenuEvent(self, event):
        self._show_context_menu(event.globalPos())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            child = self.childAt(event.pos())
            if not isinstance(child, QToolButton):
                self.edit_requested.emit(self.drawing_id)
        super().mousePressEvent(event)
