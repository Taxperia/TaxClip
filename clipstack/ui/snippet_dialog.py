"""
Snippet Ekleme/Düzenleme penceresi (ortak kart tasarımı)
"""
from PySide6.QtWidgets import (
    QGridLayout, QLineEdit, QTextEdit, QComboBox,
)
from PySide6.QtGui import QFont

from .card_dialog import CardDialog


# Popüler programlama dilleri
LANGUAGES = [
    "python", "javascript", "typescript", "java", "c", "cpp", "csharp",
    "go", "rust", "php", "ruby", "swift", "kotlin", "dart",
    "html", "css", "scss", "sql", "bash", "powershell",
    "json", "xml", "yaml", "markdown", "text"
]


class SnippetDialog(CardDialog):
    """Snippet ekleme/düzenleme penceresi"""

    def __init__(self, parent=None, snippet=None):
        self.snippet = snippet
        super().__init__(
            parent,
            title="Snippet Düzenle" if snippet else "Yeni Snippet",
            subtitle="Başlık, dil ve kodu düzenle" if snippet else "Tekrar kullanacağın kod parçasını kaydet",
            icon="code",
            size=(720, 540),
            min_size=(480, 380),
        )
        layout = self.body_layout()

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)

        self.txt_title = QLineEdit()
        self.txt_title.setPlaceholderText("Snippet başlığı")
        if snippet:
            self.txt_title.setText(snippet.get("title", ""))

        self.cmb_language = QComboBox()
        for lang in LANGUAGES:
            self.cmb_language.addItem(lang.upper(), lang)
        if snippet:
            idx = self.cmb_language.findData(snippet.get("language", "python"))
            if idx >= 0:
                self.cmb_language.setCurrentIndex(idx)
        self.cmb_language.setMinimumWidth(150)

        self.txt_tags = QLineEdit()
        self.txt_tags.setPlaceholderText("Virgülle ayır: api, test, sql")
        if snippet:
            self.txt_tags.setText(snippet.get("tags", ""))

        grid.addWidget(self.field_label("BAŞLIK"), 0, 0)
        grid.addWidget(self.field_label("DİL"), 0, 1)
        grid.addWidget(self.txt_title, 1, 0)
        grid.addWidget(self.cmb_language, 1, 1)
        grid.addWidget(self.field_label("ETİKETLER"), 2, 0, 1, 2)
        grid.addWidget(self.txt_tags, 3, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        layout.addLayout(grid)

        layout.addWidget(self.field_label("KOD"))
        self.txt_code = QTextEdit()
        self.txt_code.setObjectName("SnippetCodeEdit")
        self.txt_code.setAcceptRichText(False)
        self.txt_code.setFont(QFont("Consolas", 11))
        self.txt_code.setPlaceholderText("Kodunu buraya yaz…")
        if snippet:
            self.txt_code.setPlainText(snippet.get("code", ""))
        layout.addWidget(self.txt_code, 1)

        self.add_footer_buttons(cancel_text="İptal", ok_text="Kaydet")
        # Eski kodla uyum için isimler
        self.btn_save = self.btn_ok
        self.txt_title.setFocus()

    def get_data(self) -> dict:
        """Pencere verilerini al"""
        return {
            "title": self.txt_title.text().strip(),
            "code": self.txt_code.toPlainText(),
            "language": self.cmb_language.currentData(),
            "tags": self.txt_tags.text().strip()
        }
