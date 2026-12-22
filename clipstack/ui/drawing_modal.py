"""
Drawing Modal - Çizim düzenleme (ortak kart tasarımı, emojisiz ikonlar)
"""
import base64

from PySide6.QtWidgets import (
    QButtonGroup, QColorDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QSlider, QToolButton,
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor
from clipstack.ui.drawing_widget import DrawingCanvas
from .card_dialog import CardDialog
from .line_icons import line_icon
from ..i18n import L

PENS = (
    ("pen", "Kalem"), ("pencil", "Kurşun kalem"), ("marker", "Keçeli kalem"),
    ("highlighter", "Fosforlu kalem"), ("brush", "Fırça"), ("spray", "Sprey"), ("dashed", "Kesikli çizgi"),
)
SHAPES = (
    ("line", "Düz çizgi"), ("arrow", "Ok"), ("rect", "Dikdörtgen"), ("roundrect", "Yuvarlak köşeli dikdörtgen"),
    ("ellipse", "Daire / elips"), ("triangle", "Üçgen"), ("diamond", "Eşkenar dörtgen"),
    ("star", "Yıldız"), ("heart", "Kalp"), ("bubble", "Konuşma balonu"),
)
COLORS = ("#111827", "#ef4444", "#f97316", "#facc15", "#22c55e", "#0ea5e9", "#6366f1", "#ec4899")


def _rgba(c, a: float) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{a:.3f})"


class DrawingModal(CardDialog):
    """Çizim düzenleme penceresi"""

    saved = Signal(int)  # drawing_id

    def __init__(self, drawing_id: int, storage, parent=None):
        self.drawing_id = drawing_id
        self.storage = storage
        # Küçük ekranlarda (ör. 768 px) pencere taşmasın; tuval kendini sığdırır
        screen = (parent.screen() if parent is not None else None)
        height = min(800, screen.availableGeometry().height() - 60) if screen else 800
        super().__init__(
            parent,
            title=L("Çizim Düzenle"),
            subtitle=L("Kalem, şekil ve silgi araçlarıyla çiz"),
            icon="drawing",
            size=(900, height),
            min_size=(700, 520),
        )
        layout = self.body_layout()
        layout.setSpacing(8)
        self.canvas = DrawingCanvas()
        self.canvas.setObjectName("DrawCanvas")

        self._tool_buttons: dict[str, QToolButton] = {}
        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)

        # ---- 1. satır: kalemler, silgiler, geçmiş
        row = QHBoxLayout()
        row.setSpacing(5)
        for tool, name in PENS:
            row.addWidget(self._tool(tool, tool, L(name)))
        row.addWidget(self._vsep())
        row.addWidget(self._tool("eraser", "eraser", L("Silgi")))
        row.addWidget(self._tool("stroke_eraser", "scissors", L("Tıkladığın çizgiyi tamamen sil"), L("Çizgi sil")))
        row.addStretch(1)
        self.btn_undo = self._button("undo", L("Geri al (Ctrl+Z)"))
        self.btn_undo.setShortcut("Ctrl+Z")
        self.btn_undo.clicked.connect(self.canvas.undo)
        self.btn_redo = self._button("redo", L("İleri al (Ctrl+Y)"))
        self.btn_redo.setShortcut("Ctrl+Y")
        self.btn_redo.clicked.connect(self.canvas.redo)
        self.btn_clear = self._button("trash", L("Çizimi temizle"))
        self.btn_clear.setObjectName("DrawToolDanger")
        self.btn_clear.clicked.connect(self._clear)
        for b in (self.btn_undo, self.btn_redo, self._vsep(), self.btn_clear):
            row.addWidget(b)
        layout.addLayout(row)

        # ---- 2. satır: şekiller, dolgu, renk, kalınlık
        row = QHBoxLayout()
        row.setSpacing(5)
        for tool, name in SHAPES:
            row.addWidget(self._tool(tool, "arrow" if tool == "arrow" else f"shape_{tool}",
                                     L("{0} (Shift: oranlı)").format(L(name))))
        row.addWidget(self._tool("text", "text", L("Metin")))
        self.btn_fill = self._button("fill", L("Şekillerin içini doldur"))
        self.btn_fill.setCheckable(True)
        self.btn_fill.toggled.connect(self.canvas.set_fill)
        row.addWidget(self.btn_fill)
        row.addStretch(1)

        self._swatches: list[QToolButton] = []
        for value in COLORS:
            b = QToolButton()
            b.setObjectName("DrawSwatch")
            b.setCheckable(True)
            b.setFixedSize(24, 24)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(value)
            b.setProperty("color", value)
            b.clicked.connect(lambda _=False, c=value: self._set_color(QColor(c)))
            self._swatches.append(b)
            row.addWidget(b)
        self.btn_color = self._button("palette", L("Başka renk seç"))
        self.btn_color.clicked.connect(self._choose_color)
        row.addWidget(self.btn_color)
        layout.addLayout(row)

        # ---- tuval
        canvas_frame = QFrame()
        canvas_frame.setObjectName("CanvasFrame")
        cf = QHBoxLayout(canvas_frame)
        cf.setContentsMargins(1, 1, 1, 1)
        cf.addWidget(self.canvas)
        layout.addWidget(canvas_frame, 1)

        # ---- alt çubuk: kalınlık + butonlar
        size_icon = QLabel(L("Kalınlık"))
        size_icon.setObjectName("CardFieldLabel")
        self.sld_size = QSlider(Qt.Horizontal)
        self.sld_size.setRange(1, 30)
        self.sld_size.setValue(self.canvas.brush_size)
        self.sld_size.setFixedWidth(170)
        self.sld_size.setToolTip(L("Kalem ve çizgi kalınlığı"))
        self.lbl_size = QLabel()
        self.lbl_size.setObjectName("CardFieldLabel")
        self.lbl_size.setMinimumWidth(40)
        self.sld_size.valueChanged.connect(self._on_size)
        self.add_footer_buttons(cancel_text=L("İptal"), ok_text=L("Kaydet"), ok_slot=self._save,
                                extra_left=[size_icon, self.sld_size, self.lbl_size])

        self._on_size(self.sld_size.value())
        self._set_color(QColor(COLORS[0]))
        self._set_tool("pen")
        self.canvas.changed.connect(self._update_history_buttons)
        self._load_drawing()
        self._update_history_buttons()

    def _button(self, icon: str, tip: str, text: str = "") -> QToolButton:
        b = QToolButton()
        b.setObjectName("DrawTool")
        b.setIcon(line_icon(icon, self._theme["fg"]))
        b.setIconSize(QSize(18, 18))
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tip)
        if text:
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setMinimumHeight(34)
        else:
            b.setProperty("iconOnly", True)
            b.setFixedSize(34, 34)
        return b

    def _tool(self, tool: str, icon: str, tip: str, text: str = "") -> QToolButton:
        b = self._button(icon, tip, text)
        b.setCheckable(True)
        b.clicked.connect(lambda: self._set_tool(tool))
        self._tool_group.addButton(b)
        self._tool_buttons[tool] = b
        return b

    def extra_style(self) -> str:
        fg, accent = self._theme["fg"], self._theme["accent"]
        sel = accent if abs(accent.lightness() - self._theme["bg"].lightness()) > 60 else fg
        swatches = "".join(
            f"QToolButton#DrawSwatch[color='{c}'] {{ background: {c}; border: 1px solid {_rgba(fg, 0.30)}; border-radius: 12px; }}"
            f"QToolButton#DrawSwatch[color='{c}']:checked {{ border: 3px solid {_rgba(fg, 0.95)}; }}"
            for c in COLORS
        )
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
            QToolButton#DrawTool[iconOnly="true"], QToolButton#DrawToolDanger {{ padding: 0; }}
            QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {_rgba(fg, 0.18)}; }}
            QSlider::sub-page:horizontal {{ border-radius: 2px; background: {_rgba(sel, 0.85)}; }}
            QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: {_rgba(sel, 1.0)}; }}
            QToolButton#DrawTool:disabled {{ background: transparent; border-color: {_rgba(fg, 0.05)}; }}
            {swatches}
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

    def _load_drawing(self):
        """Mevcut çizimi yükle"""
        try:
            drawing = self.storage.get_drawing_by_id(self.drawing_id)
            if not drawing:
                return
            data = drawing.get("image_data") or drawing.get("image") or ""
            if isinstance(data, str):
                data = base64.b64decode(data + "=" * (-len(data) % 4))
            self.canvas.load_from_bytes(data)
        except Exception as e:
            print(f"Çizim yükleme hatası: {e}")

    def _set_tool(self, tool: str):
        """Araç seç"""
        self.canvas.set_tool(tool)
        self._tool_buttons[tool].setChecked(True)

    def _set_color(self, color: QColor):
        self.canvas.set_pen_color(color)
        for b in self._swatches:
            b.setChecked(QColor(b.property("color")) == color)
        custom = not any(b.isChecked() for b in self._swatches)
        self.btn_color.setIcon(
            line_icon("swatch", self._theme["fg"], fill=color) if custom else line_icon("palette", self._theme["fg"])
        )

    def _choose_color(self):
        color = QColorDialog.getColor(self.canvas.brush_color, self)
        if color.isValid():
            self._set_color(color)

    def _on_size(self, value: int):
        self.canvas.set_pen_size(value)
        self.lbl_size.setText(f"{value} px")

    def _update_history_buttons(self):
        self.btn_undo.setEnabled(self.canvas.can_undo())
        self.btn_redo.setEnabled(self.canvas.can_redo())

    def _clear(self):
        """Temizle"""
        reply = QMessageBox.question(
            self, L("Temizle"),
            L("Çizimi tamamen silmek istediğinize emin misiniz?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self.canvas.clear_canvas()

    def _save(self):
        """Kaydet"""
        try:
            image = base64.b64encode(self.canvas.get_image_bytes()).decode("ascii")
            self.storage.update_drawing(self.drawing_id, image)
            self.saved.emit(self.drawing_id)
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, L("Hata"), L('Kaydetme hatası: {0}').format(e))
