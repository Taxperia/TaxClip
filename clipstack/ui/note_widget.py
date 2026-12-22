from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QHBoxLayout, QToolButton,
    QDialog, QTextEdit, QPushButton, QInputDialog, QMenu,
)

from .card_common import (
    CARD_W, CARD_H, LIST_H, format_card_date, make_type_badge, make_tool_button, highlight_code,
    apply_card_view_mode,
)
from ..utils import svg_icon
from ..i18n import i18n, L


class NoteWidget(QWidget):
    on_copy_requested = Signal(int, object, object)
    on_delete_requested = Signal(int)
    on_edit_requested = Signal(int, str)

    CARD_W = CARD_W
    CARD_H = CARD_H
    LIST_H = LIST_H

    def __init__(self, row, parent=None):
        super().__init__(parent)
        self.row = row
        self.note_id = int(self._row("id", -1))
        self.content: str = str(self._row("content", ""))
        self.created_at: str = str(self._row("created_at", ""))
        self._view_mode = "grid"

        self.setObjectName("ItemCard")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedSize(self.CARD_W, self.CARD_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoFillBackground(False)

        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(12, 12, 12, 10)
        self.v.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(make_type_badge("assets/icons/nav_note.svg", "N"))

        self.lbl_title = QLabel(L("Not"))
        self.lbl_title.setObjectName("ItemTitle")
        self.lbl_title.setStyleSheet("font-weight: 600; font-size: 11px; background: transparent; border: none;")
        top.addWidget(self.lbl_title, 1)

        self.btn_more = make_tool_button("MoreButton", "assets/icons/more_vert.svg", L("Diğer"), "⋮")
        # Metin kartlarındaki gibi açılır menü (önceden doğrudan düzenleyiciyi açıyordu)
        self.btn_more.clicked.connect(
            lambda: self._show_context_menu(self.btn_more.mapToGlobal(self.btn_more.rect().bottomLeft()))
        )
        top.addWidget(self.btn_more)
        self.v.addLayout(top)

        self.preview = QLabel()
        self.preview.setObjectName("ItemPreview")
        self.preview.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.preview.setWordWrap(True)
        self.preview.setTextFormat(Qt.RichText if self._looks_like_code(self.content) else Qt.PlainText)
        self.preview.setStyleSheet("background: transparent; border: none;")
        if self._looks_like_code(self.content):
            self.preview.setText(highlight_code(self.content))
        else:
            self.preview.setText(self._shorten(self.content, 280))
        self.v.addWidget(self.preview, 1)

        bottom = QHBoxLayout()
        meta = format_card_date(self.created_at)
        if self.content:
            meta = L('{0} · {1} kr').format(meta, len(self.content)) if meta else L('{0} kr').format(len(self.content))
        self.lbl_meta = QLabel(meta)
        self.lbl_meta.setObjectName("MetaLabel")
        self.lbl_meta.setStyleSheet("font-size: 10px; color: #94a3b8; background: transparent; border: none;")
        bottom.addWidget(self.lbl_meta, 1)

        self.btn_copy = make_tool_button("CopyButton", "assets/icons/copy.svg", L("Kopyala"))
        self.btn_copy.clicked.connect(self._copy)
        bottom.addWidget(self.btn_copy)
        self.v.addLayout(bottom)
        try:
            mode = getattr(getattr(self.window(), "chip_bar", None), "view_mode", "grid")
            self.set_view_mode(mode)
        except Exception:
            pass

    def set_view_mode(self, mode: str):
        apply_card_view_mode(self, mode, getattr(self, "preview", None))
        self.updateGeometry()

    def _looks_like_code(self, text: str) -> bool:
        if not text:
            return False
        hints = ("{", "}", "=>", "function", "def ", "import ", "class ", "const ", "let ")
        return sum(1 for h in hints if h in text) >= 2

    def _row(self, key, default=None):
        try:
            return self.row[key]
        except Exception:
            try:
                return self.row.get(key, default)
            except Exception:
                return default

    def _shorten(self, text: str, limit: int) -> str:
        return text if len(text) <= limit else text[: limit - 1] + "…"

    def _copy(self):
        self.on_copy_requested.emit(self.note_id, None, self.content)

    def _expand(self):
        from .card_dialog import CardDialog
        from .line_icons import line_icon

        meta = format_card_date(self.created_at)
        dlg = CardDialog(
            self.window(),
            title=L("Notu Düzenle"),
            subtitle=" · ".join(x for x in (meta, L('{0} karakter').format(len(self.content))) if x),
            icon="note",
            size=(600, 460),
        )
        lay = dlg.body_layout()
        edit = QTextEdit()
        edit.setObjectName("NoteEditText")
        edit.setAcceptRichText(False)
        edit.setPlainText(self.content)
        edit.textChanged.connect(lambda: dlg.set_subtitle(
            " · ".join(x for x in (meta, L('{0} karakter').format(len(edit.toPlainText()))) if x)
        ))
        lay.addWidget(edit, 1)
        dlg.add_header_action(line_icon("trash"), L("Notu sil"),
                              lambda: (self.on_delete_requested.emit(self.note_id), dlg.reject()))
        btn_save = dlg.add_footer_buttons(cancel_text=L("İptal"), ok_text=L("Kaydet"), ok_slot=lambda: save())
        btn_del = None
        btn_close = dlg.btn_cancel

        def save():
            self.content = edit.toPlainText()
            self.on_edit_requested.emit(self.note_id, self.content)
            if self._looks_like_code(self.content):
                self.preview.setTextFormat(Qt.RichText)
                self.preview.setText(highlight_code(self.content))
            else:
                self.preview.setTextFormat(Qt.PlainText)
                self.preview.setText(self._shorten(self.content, 280))
            dlg.accept()

        edit.setFocus()
        dlg.exec()

    def _show_context_menu(self, global_pos):
        menu = QMenu(self)
        menu.addAction(L("Kopyala"), self._copy)
        menu.addAction(L("Düzenle…"), self._expand)
        menu.addSeparator()
        menu.addAction(L("Sil"), lambda: self.on_delete_requested.emit(self.note_id))
        menu.exec(global_pos)

    def contextMenuEvent(self, event):
        self._show_context_menu(event.globalPos())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            child = self.childAt(event.pos())
            if not isinstance(child, QToolButton):
                self._expand()
        super().mousePressEvent(event)
