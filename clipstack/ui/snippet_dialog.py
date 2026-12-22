"""
Snippet Ekleme/Düzenleme penceresi: başlık + etiketler üstte, kod düzenleyici altta.
"""
from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QToolButton, QVBoxLayout, QWidget,
)

from .card_dialog import CardDialog, _rgba
from .code_editor import CodeEditor
from .flow_layout import FlowLayout
from .line_icons import line_icon
from ..i18n import L


# Popüler programlama dilleri: (kod, görünen ad)
LANGUAGES = [
    ("python", "Python"), ("javascript", "JavaScript"), ("typescript", "TypeScript"),
    ("java", "Java"), ("c", "C"), ("cpp", "C++"), ("csharp", "C#"), ("go", "Go"),
    ("rust", "Rust"), ("php", "PHP"), ("ruby", "Ruby"), ("swift", "Swift"),
    ("kotlin", "Kotlin"), ("dart", "Dart"), ("html", "HTML"), ("css", "CSS"),
    ("scss", "SCSS"), ("sql", "SQL"), ("bash", "Bash"), ("powershell", "PowerShell"),
    ("json", "JSON"), ("xml", "XML"), ("yaml", "YAML"), ("markdown", "Markdown"),
    ("text", "Düz metin"),
]


class TagEditor(QWidget):
    """Etiketleri çip olarak gösterir; virgül veya Enter yeni etiket ekler."""

    changed = Signal()

    def __init__(self, tags: str = "", parent=None):
        super().__init__(parent)
        self._tags: list[str] = []
        self._chips: list[QToolButton] = []
        self._flow = FlowLayout(self, margin=0, hspacing=6, vspacing=6)
        self.input = QLineEdit()
        self.input.setObjectName("SnippetTagInput")
        self.input.setPlaceholderText(L("+ etiket ekle"))
        self.input.setFixedSize(130, 28)
        self.input.installEventFilter(self)
        self.input.textEdited.connect(self._on_edited)
        self.input.editingFinished.connect(self._commit)
        self._flow.addWidget(self.input)
        self._add(tags)

    def _add(self, text: str):
        for tag in (t.strip().lstrip("#").strip() for t in (text or "").split(",")):
            if not tag or tag.lower() in (t.lower() for t in self._tags):
                continue
            chip = QToolButton()
            chip.setObjectName("SnippetTagChip")
            chip.setText(f"#{tag}   ×")
            chip.setToolTip(L("Etiketi kaldır"))
            chip.setCursor(Qt.PointingHandCursor)
            chip.setFocusPolicy(Qt.NoFocus)
            chip.setFixedHeight(28)
            chip.clicked.connect(lambda _=False, c=chip: self._remove(self._chips.index(c)))
            self._flow.insertWidget(len(self._chips), chip)
            chip.show()
            self._chips.append(chip)
            self._tags.append(tag)
        self.updateGeometry()
        self.changed.emit()

    def _remove(self, index: int):
        chip = self._chips.pop(index)
        self._tags.pop(index)
        self._flow.removeWidget(chip)
        chip.hide()
        chip.deleteLater()
        self._flow.activate()
        self.updateGeometry()
        self.changed.emit()

    def _on_edited(self, text: str):
        if "," in text:
            self._commit()

    def _commit(self):
        text = self.input.text()
        if text.strip():
            self.input.clear()
            self._add(text)

    def eventFilter(self, obj, event):
        if obj is self.input and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self._commit()  # Enter pencereyi kaydetmesin
                return True
            if event.key() == Qt.Key_Backspace and not self.input.text() and self._tags:
                self._remove(len(self._tags) - 1)
                return True
        return super().eventFilter(obj, event)

    def text(self) -> str:
        self._commit()
        return ", ".join(self._tags)


class SnippetDialog(CardDialog):
    """Snippet ekleme/düzenleme penceresi"""

    def __init__(self, parent=None, snippet=None):
        self.snippet = snippet
        super().__init__(
            parent,
            title=L("Snippet Düzenle") if snippet else L("Yeni Snippet"),
            icon="code",
            size=(860, 640),
            min_size=(560, 440),
        )
        snippet = snippet or {}
        fg = self._theme["fg"]
        layout = self.body_layout()
        layout.setContentsMargins(22, 16, 22, 14)
        layout.setSpacing(10)

        # ---- başlık + etiketler
        self.txt_title = QLineEdit(snippet.get("title") or "")
        self.txt_title.setObjectName("SnippetTitleInput")
        self.txt_title.setPlaceholderText(L("Snippet başlığı"))
        layout.addWidget(self.txt_title)

        self.tag_editor = TagEditor(snippet.get("tags") or "")
        layout.addWidget(self.tag_editor)

        # ---- kod paneli
        panel = QFrame()
        panel.setObjectName("CodePanel")
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(1, 1, 1, 1)
        pv.setSpacing(0)

        bar = QWidget()
        bar.setObjectName("CodeBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setFixedHeight(44)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 0, 8, 0)
        bl.setSpacing(6)
        self.cmb_language = QComboBox()
        for key, name in LANGUAGES:
            self.cmb_language.addItem(L(name) if key == "text" else name, key)
        language = snippet.get("language") or "python"
        idx = self.cmb_language.findData(language)
        if idx < 0:
            # Listede olmayan dil (içe aktarılan kayıt) kaydedince değişmesin
            self.cmb_language.addItem(language, language)
            idx = self.cmb_language.count() - 1
        self.cmb_language.setCurrentIndex(idx)
        self.cmb_language.setFixedSize(150, 30)
        bl.addWidget(self.cmb_language)
        bl.addStretch(1)
        self.btn_wrap = self._bar_button("wrap", L("Uzun satırları kaydır"), checkable=True)
        self.btn_wrap.toggled.connect(self._set_wrap)
        self.btn_copy = self._bar_button("copy", L("Kodu kopyala"))
        self.btn_copy.clicked.connect(self._copy_code)
        bl.addWidget(self.btn_wrap)
        bl.addWidget(self.btn_copy)
        pv.addWidget(bar)

        self.txt_code = CodeEditor(fg, bool(self._theme["is_light"]))
        self.txt_code.setPlaceholderText(L("Kodunu buraya yaz veya yapıştır…"))
        self.txt_code.setPlainText(snippet.get("code") or "")
        self.txt_code.highlighter.set_language(self.cmb_language.currentData())
        pv.addWidget(self.txt_code, 1)

        self.lbl_status = QLabel()
        self.lbl_status.setObjectName("CodeStatus")
        self.lbl_status.setFixedHeight(28)
        pv.addWidget(self.lbl_status)
        layout.addWidget(panel, 1)

        hint = QLabel(L("Ctrl+S ile kaydet"))
        hint.setObjectName("SnippetHint")
        self.add_footer_buttons(cancel_text=L("İptal"), ok_text=L("Kaydet"),
                                ok_slot=self._save, extra_left=[hint])
        # Eski kodla uyum için isimler
        self.btn_save = self.btn_ok

        self.cmb_language.currentIndexChanged.connect(
            lambda _i: self.txt_code.highlighter.set_language(self.cmb_language.currentData())
        )
        self.txt_code.save_requested.connect(self._save)
        self.txt_code.textChanged.connect(self._update_status)
        self.txt_code.cursorPositionChanged.connect(self._update_status)
        self._update_status()
        (self.txt_code if snippet else self.txt_title).setFocus()

    def _bar_button(self, icon: str, tip: str, checkable: bool = False) -> QToolButton:
        btn = QToolButton()
        btn.setObjectName("CodeBarButton")
        btn.setIcon(line_icon(icon, self._theme["fg"]))
        btn.setIconSize(QSize(17, 17))
        btn.setFixedSize(30, 30)
        btn.setToolTip(tip)
        btn.setCheckable(checkable)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
        return btn

    def extra_style(self) -> str:
        fg, accent = self._theme["fg"], self._theme["accent"]
        return f"""
            QFrame#CardSurface QLineEdit#SnippetTitleInput {{
                background: transparent; border: none; padding: 2px 0;
                color: {_rgba(fg, 1.0)}; font-size: 21px; font-weight: 700;
            }}
            QFrame#CardSurface QLineEdit#SnippetTagInput {{
                background: transparent; border: 1px dashed {_rgba(fg, 0.28)}; border-radius: 14px;
                padding: 0 11px; color: {_rgba(fg, 0.95)}; font-size: 12px;
            }}
            QFrame#CardSurface QLineEdit#SnippetTagInput:focus {{ border: 1px solid {_rgba(fg, 0.55)}; }}
            QFrame#CardSurface QToolButton#SnippetTagChip {{
                background: {_rgba(fg, 0.09)}; border: none; border-radius: 14px;
                padding: 0 12px; color: {_rgba(fg, 0.92)}; font-size: 12px; font-weight: 600;
            }}
            QFrame#CardSurface QToolButton#SnippetTagChip:hover {{ background: rgba(239,68,68,0.20); }}
            QFrame#CardSurface QFrame#CodePanel {{
                background: {_rgba(fg, 0.035)}; border: 1px solid {_rgba(fg, 0.13)}; border-radius: 12px;
            }}
            QFrame#CardSurface QWidget#CodeBar {{
                background: {_rgba(fg, 0.045)}; border: none; border-bottom: 1px solid {_rgba(fg, 0.09)};
                border-top-left-radius: 11px; border-top-right-radius: 11px;
            }}
            QFrame#CardSurface QToolButton#CodeBarButton {{ background: transparent; border: none; border-radius: 8px; }}
            QFrame#CardSurface QToolButton#CodeBarButton:hover {{ background: {_rgba(fg, 0.10)}; }}
            QFrame#CardSurface QToolButton#CodeBarButton:checked {{ background: {_rgba(fg, 0.18)}; }}
            QFrame#CardSurface QPlainTextEdit#SnippetCodeEdit,
            QFrame#CardSurface QPlainTextEdit#SnippetCodeEdit:focus {{
                background: transparent; border: none; border-radius: 0; padding: 8px 4px 0 0;
                color: {_rgba(fg, 0.95)}; selection-background-color: {_rgba(accent, 0.40)};
            }}
            QFrame#CardSurface QLabel#CodeStatus {{
                color: {_rgba(fg, 0.62)}; font-size: 11px; padding: 0 14px;
                border-top: 1px solid {_rgba(fg, 0.09)};
            }}
            QFrame#CardSurface QLabel#SnippetHint {{ color: {_rgba(fg, 0.55)}; font-size: 11px; }}
        """

    def _set_wrap(self, on: bool):
        self.txt_code.setLineWrapMode(QPlainTextEdit.WidgetWidth if on else QPlainTextEdit.NoWrap)

    def _copy_code(self):
        QApplication.clipboard().setText(self.txt_code.toPlainText())
        self.btn_copy.setIcon(line_icon("check", self._theme["fg"]))

    def _update_status(self):
        cursor = self.txt_code.textCursor()
        self.lbl_status.setText(
            L("{0} satır  ·  {1} karakter  ·  Satır {2}, Sütun {3}").format(
                self.txt_code.blockCount(),
                max(0, self.txt_code.document().characterCount() - 1),
                cursor.blockNumber() + 1,
                cursor.positionInBlock() + 1,
            )
        )
        self.btn_ok.setEnabled(not self.txt_code.document().isEmpty())
        self.btn_copy.setIcon(line_icon("copy", self._theme["fg"]))

    def _save(self):
        if self.btn_ok.isEnabled():
            self.accept()

    def get_data(self) -> dict:
        """Pencere verilerini al"""
        code = self.txt_code.toPlainText()
        title = self.txt_title.text().strip()
        if not title:
            # Başlık boşsa ilk dolu satır kart adı olur
            title = next((line.strip()[:40] for line in code.splitlines() if line.strip()), L("Snippet"))
        return {
            "title": title,
            "code": code,
            "language": self.cmb_language.currentData(),
            "tags": self.tag_editor.text(),
        }
