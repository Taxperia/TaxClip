"""
Todo Modal - Liste düzenleme (ortak kart tasarımı, emojisiz)
"""
from PySide6.QtWidgets import (
    QHBoxLayout, QPushButton, QLineEdit, QCheckBox, QFrame, QScrollArea, QWidget,
    QMessageBox, QToolButton, QVBoxLayout, QInputDialog, QLabel,
)
from PySide6.QtCore import Qt, QSize, Signal

from .card_dialog import CardDialog
from .line_icons import line_icon, check_box_file
from ..i18n import L


def _rgba(c, a: float) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{a:.3f})"


class TodoItemRow(QWidget):
    """Tek görev satırı"""

    changed = Signal()

    def __init__(self, todo: dict, storage, parent=None):
        super().__init__(parent)
        self.setObjectName("TodoRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.todo = todo
        self.todo_id = todo["id"]
        self.storage = storage

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 6, 4)
        layout.setSpacing(10)

        self.checkbox = QCheckBox()
        self.checkbox.setObjectName("TodoCheck")
        self.checkbox.setCursor(Qt.PointingHandCursor)
        self.checkbox.setChecked(bool(todo.get("completed", False)))
        self.checkbox.stateChanged.connect(self._on_toggle)
        layout.addWidget(self.checkbox)

        self.txt = QLineEdit(todo.get("content", ""))
        self.txt.setObjectName("TodoText")
        self.txt.setFrame(False)
        self.txt.editingFinished.connect(self._on_text_changed)
        layout.addWidget(self.txt, 1)

        btn_delete = QToolButton()
        btn_delete.setObjectName("TodoDelete")
        btn_delete.setIcon(line_icon("trash"))
        btn_delete.setIconSize(QSize(16, 16))
        btn_delete.setFixedSize(28, 28)
        btn_delete.setAutoRaise(True)
        btn_delete.setCursor(Qt.PointingHandCursor)
        btn_delete.setToolTip(L("Görevi sil"))
        btn_delete.clicked.connect(self._on_delete)
        layout.addWidget(btn_delete)

        self._update_style()

    def _update_style(self):
        done = self.checkbox.isChecked()
        self.setProperty("done", "true" if done else "false")
        f = self.txt.font()
        f.setStrikeOut(done)
        self.txt.setFont(f)
        for w in (self, self.txt):
            w.style().unpolish(w)
            w.style().polish(w)

    def _on_toggle(self):
        self.storage.update_todo_status(self.todo_id, self.checkbox.isChecked())
        self._update_style()
        self.changed.emit()

    def _on_text_changed(self):
        new_text = self.txt.text().strip()
        if new_text and new_text != self.todo.get("content", ""):
            self.storage.update_todo_content(self.todo_id, new_text)
            self.todo["content"] = new_text

    def _on_delete(self):
        self.storage.delete_todo(self.todo_id)
        self.hide()
        self.deleteLater()
        self.changed.emit()


class TodoModal(CardDialog):
    """Liste penceresi"""

    def __init__(self, list_id: int, storage, parent=None, list_name: str = None):
        self.list_id = list_id
        self.storage = storage

        if list_name is None:
            list_data = storage.get_todo_list_by_id(list_id)
            list_name = list_data.get("name", L("Liste")) if list_data else L("Liste")
        self.current_list_name = list_name

        super().__init__(parent, title=list_name, icon="list", size=(600, 520), min_size=(420, 360))

        self.add_header_action(line_icon("edit"), L("Liste adını düzenle"), self._edit_name)
        # Eski kodla uyum
        self.title_lbl = self.lbl_title

        layout = self.body_layout()

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.new_todo_input = QLineEdit()
        self.new_todo_input.setPlaceholderText(L("Yeni görev ekle ve Enter'a bas…"))
        self.new_todo_input.returnPressed.connect(self._add_todo)
        input_row.addWidget(self.new_todo_input, 1)

        btn_add = QPushButton(L("Ekle"))
        btn_add.setProperty("class", "accent")
        # Vurgu butonu açık renkliyse (Koyu/Mono tema) koyu, değilse beyaz ikon
        btn_add.setIcon(line_icon("plus", "#0a0a0a" if self._theme["accent"].lightness() > 180 else "#ffffff"))
        btn_add.setIconSize(QSize(16, 16))
        btn_add.setMinimumHeight(34)
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.setAutoDefault(False)
        btn_add.clicked.connect(self._add_todo)
        input_row.addWidget(btn_add)
        self._btn_add = btn_add
        layout.addLayout(input_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.todos_container = QWidget()
        self.todos_layout = QVBoxLayout(self.todos_container)
        self.todos_layout.setContentsMargins(0, 4, 4, 4)
        self.todos_layout.setSpacing(6)
        self.todos_layout.addStretch()
        scroll.setWidget(self.todos_container)
        layout.addWidget(scroll, 1)

        self.lbl_empty = QLabel(L("Henüz görev yok. Yukarıdan ilk görevini ekle."))
        self.lbl_empty.setObjectName("CardFieldLabel")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_empty)

        self._load_todos()
        self.new_todo_input.setFocus()

    def extra_style(self) -> str:
        t = self._theme
        fg, accent = t["fg"], t["accent"]
        # Koyu/Mono temalarda accent beyaz olabilir; işaret kutusu için görünür bir renk
        check = accent if abs(accent.lightness() - t["bg"].lightness()) > 60 else fg
        mark = check_box_file(check.name(), "#0a0a0a" if check.lightness() > 180 else "#ffffff")
        return f"""
            QWidget#TodoRow {{ background: {_rgba(fg, 0.04)}; border-radius: 10px; }}
            QWidget#TodoRow:hover {{ background: {_rgba(fg, 0.07)}; }}
            QLineEdit#TodoText {{ background: transparent; border: none; padding: 6px 2px; color: {_rgba(fg, 0.95)}; }}
            QWidget#TodoRow[done="true"] QLineEdit#TodoText {{ color: {_rgba(fg, 0.45)}; }}
            QCheckBox#TodoCheck::indicator {{
                width: 18px; height: 18px; border-radius: 6px;
                border: 2px solid {_rgba(fg, 0.40)}; background: transparent;
            }}
            QCheckBox#TodoCheck::indicator:hover {{ border-color: {_rgba(check, 0.9)}; }}
            QCheckBox#TodoCheck::indicator:checked {{
                background: transparent; border: none; image: url("{mark}");
            }}
            QToolButton#TodoDelete {{ background: transparent; border: none; border-radius: 8px; }}
            QToolButton#TodoDelete:hover {{ background: rgba(239,68,68,0.16); }}
        """

    def _refresh_summary(self):
        rows = [r for r in self.todos_container.findChildren(TodoItemRow) if not r.isHidden()]
        total = len(rows)
        done = sum(1 for r in rows if r.checkbox.isChecked())
        self.set_subtitle(L('{0} görev · {1} tamamlandı').format(total, done) if total else L("Boş liste"))
        self.lbl_empty.setVisible(total == 0)

    def _load_todos(self):
        while self.todos_layout.count() > 1:  # Sondaki boşluğu koru
            item = self.todos_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                item.widget().hide()

        for todo in self.storage.get_todos_by_list(self.list_id):
            row = TodoItemRow(todo, self.storage, self.todos_container)
            row.changed.connect(self._refresh_summary)
            self.todos_layout.insertWidget(self.todos_layout.count() - 1, row)
        self._refresh_summary()

    def _add_todo(self):
        text = self.new_todo_input.text().strip()
        if not text:
            return
        try:
            self.storage.add_todo(self.list_id, text)
            self.new_todo_input.clear()
            self._load_todos()
        except Exception as e:
            QMessageBox.critical(self, L("Hata"), L('Ekleme hatası: {0}').format(e))

    def _edit_name(self):
        new_name, ok = QInputDialog.getText(
            self, L("Liste Adını Düzenle"), L("Yeni ad:"), text=self.lbl_title.text()
        )
        if ok and new_name.strip():
            self.storage.update_todo_list_name(self.list_id, new_name.strip())
            self.current_list_name = new_name.strip()
            self.set_title(new_name.strip())
