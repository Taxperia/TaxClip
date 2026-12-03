"""
Drawing Modal - Çizim düzenleme (ortak kart tasarımı, emojisiz ikonlar)
"""
from PySide6.QtWidgets import (
    QHBoxLayout, QPushButton, QColorDialog, QMessageBox, QToolButton, QFrame, QButtonGroup,
)
from PySide6.QtCore import Qt, Signal, QSize
from clipstack.ui.drawing_widget import DrawingCanvas
from .card_dialog import CardDialog
from .line_icons import line_icon


def _rgba(c, a: float) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{a:.3f})"


class DrawingModal(CardDialog):
    """Çizim düzenleme penceresi"""

    saved = Signal(int)  # drawing_id

    def __init__(self, drawing_id: int, storage, parent=None):
        self.drawing_id = drawing_id
        self.storage = storage
        super().__init__(
            parent,
            title="Çizim Düzenle",
            subtitle="Kalem, silgi ve renk araçlarıyla düzenle",
            icon="drawing",
            size=(920, 740),
            min_size=(700, 560),
        )
        layout = self.body_layout()
        layout.setSpacing(10)

        # ---- araç çubuğu
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        def tool_btn(icon_name: str, text: str, tip: str, checkable: bool = False) -> QToolButton:
            b = QToolButton()
            b.setObjectName("DrawTool")
            b.setIcon(line_icon(icon_name))
            b.setIconSize(QSize(18, 18))
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tip)
            b.setCheckable(checkable)
            if text:
                b.setText(text)
                b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
                b.setMinimumHeight(34)
            else:
                b.setFixedSize(34, 34)
            return b

        self.btn_pen = tool_btn("pen", "Kalem", "Kalem", True)
        self.btn_eraser = tool_btn("eraser", "Silgi", "Silgi", True)
        self.btn_stroke_eraser = tool_btn("scissors", "Çizgi sil", "Tıkladığın çizgiyi tamamen sil", True)
        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)
        for b in (self.btn_pen, self.btn_eraser, self.btn_stroke_eraser):
            self._tool_group.addButton(b)
            toolbar.addWidget(b)
        self.btn_pen.setChecked(True)
        self.btn_pen.clicked.connect(lambda: self._set_tool("pen"))
        self.btn_eraser.clicked.connect(lambda: self._set_tool("eraser"))
        self.btn_stroke_eraser.clicked.connect(lambda: self._set_tool("stroke_eraser"))

        toolbar.addWidget(self._vsep())

        self.btn_color = tool_btn("swatch", "Renk", "Kalem rengini seç")
        self.btn_color.clicked.connect(self._choose_color)
        toolbar.addWidget(self.btn_color)

        toolbar.addStretch(1)

        self.btn_undo = tool_btn("undo", "", "Geri al (Ctrl+Z)")
        self.btn_undo.setShortcut("Ctrl+Z")
        self.btn_undo.clicked.connect(self._undo)
        self.btn_redo = tool_btn("redo", "", "İleri al (Ctrl+Y)")
        self.btn_redo.setShortcut("Ctrl+Y")
        self.btn_redo.clicked.connect(self._redo)
        self.btn_clear = tool_btn("trash", "", "Çizimi temizle")
        self.btn_clear.setObjectName("DrawToolDanger")
        self.btn_clear.clicked.connect(self._clear)
        for b in (self.btn_undo, self.btn_redo):
            toolbar.addWidget(b)
        toolbar.addWidget(self._vsep())
        toolbar.addWidget(self.btn_clear)
        layout.addLayout(toolbar)

        # ---- tuval
        self.canvas = DrawingCanvas()
        self.canvas.setObjectName("DrawCanvas")
        self.canvas.setMinimumSize(850, 550)
        # Açık temada beyaz tuval beyaz kartla birleşmesin: ince kenarlıklı çerçeve
        canvas_frame = QFrame()
        canvas_frame.setObjectName("CanvasFrame")
        cf = QHBoxLayout(canvas_frame)
        cf.setContentsMargins(1, 1, 1, 1)
        cf.addWidget(self.canvas)
        layout.addWidget(canvas_frame, 1, Qt.AlignCenter)
        self._update_color_icon()

        # ---- alt butonlar: uygulamanın varsayılan + vurgu butonları
        self.add_footer_buttons(cancel_text="İptal", ok_text="Kaydet", ok_slot=self._save)

        self._load_drawing()

    def extra_style(self) -> str:
        fg, accent = self._theme["fg"], self._theme["accent"]
        sel = accent if abs(accent.lightness() - self._theme["bg"].lightness()) > 60 else fg
        return f"""
            QToolButton#DrawTool, QToolButton#DrawToolDanger {{
                background: {_rgba(fg, 0.05)};
                color: {_rgba(fg, 0.9)};
                border: 1px solid {_rgba(fg, 0.10)};
                border-radius: 9px;
                padding: 4px 10px;
                font-size: 12px;
            }}
            QToolButton#DrawTool:hover, QToolButton#DrawToolDanger:hover {{ background: {_rgba(fg, 0.10)}; }}
            QToolButton#DrawTool:checked {{
                background: {_rgba(sel, 0.18)};
                border: 1px solid {_rgba(sel, 0.70)};
                color: {_rgba(fg, 1.0)};
            }}
            QToolButton#DrawToolDanger:hover {{ background: rgba(239,68,68,0.16); border-color: rgba(239,68,68,0.5); }}
            QFrame#DrawSep {{ background: {_rgba(fg, 0.12)}; }}
            QFrame#CardSurface QFrame#CanvasFrame {{
                background: {_rgba(fg, 0.14)};
                border: 1px solid {_rgba(fg, 0.16)};
                border-radius: 4px;
            }}
        """

    def _vsep(self) -> QFrame:
        sep = QFrame()
        sep.setObjectName("DrawSep")
        sep.setFixedSize(1, 22)
        return sep

    def _update_color_icon(self):
        self.btn_color.setIcon(line_icon("swatch", fill=self.canvas.brush_color))

    def _load_drawing(self):
        """Mevcut çizimi yükle"""
        try:
            drawing = self.storage.get_drawing_by_id(self.drawing_id)
            if drawing:
                import base64
                from PySide6.QtGui import QPixmap
                
                img_key = "image_data" if "image_data" in drawing else "image"
                img_b64 = drawing[img_key]
                
                # Base64 padding düzelt
                if isinstance(img_b64, str):
                    padding = len(img_b64) % 4
                    if padding:
                        img_b64 += '=' * (4 - padding)
                
                img_bytes = base64.b64decode(img_b64)
                pixmap = QPixmap()
                pixmap.loadFromData(img_bytes)
                
                if not pixmap.isNull():
                    self.canvas.canvas = pixmap
                    self.canvas.update()
        except Exception as e:
            print(f"Çizim yükleme hatası: {e}")
    
    def _set_tool(self, tool: str):
        """Araç seç"""
        self.canvas.set_tool(tool)
        {"pen": self.btn_pen, "eraser": self.btn_eraser,
         "stroke_eraser": self.btn_stroke_eraser}[tool].setChecked(True)
    
    def _choose_color(self):
        """Renk seç"""
        color = QColorDialog.getColor(self.canvas.brush_color, self)
        if color.isValid():
            self.canvas.set_pen_color(color)
            self._update_color_icon()
    
    def _undo(self):
        """Geri al"""
        self.canvas.undo()
    
    def _redo(self):
        """İleri al"""
        self.canvas.redo()
    
    def _clear(self):
        """Temizle"""
        reply = QMessageBox.question(
            self, "Temizle",
            "Çizimi tamamen silmek istediğinize emin misiniz?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self.canvas.clear_canvas()
    
    def _save(self):
        """Kaydet"""
        try:
            import tempfile
            import base64
            import os
            
            # Tempfile ile kaydet
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp_path = tmp.name
            
            # QPixmap'i kaydet
            self.canvas.canvas.save(tmp_path, "PNG")
            
            with open(tmp_path, "rb") as f:
                img_bytes = f.read()
            
            os.remove(tmp_path)
            
            # Base64 encode
            img_b64 = base64.b64encode(img_bytes).decode("utf-8")
            
            # Veritabanına kaydet
            self.storage.update_drawing(self.drawing_id, img_b64)
            
            self.saved.emit(self.drawing_id)
            self.accept()
            
        except Exception as e:
            QMessageBox.critical(self, "Hata", f"Kaydetme hatası: {e}")
