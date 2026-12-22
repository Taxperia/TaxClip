from __future__ import annotations
import json
import re
from pathlib import Path
from PySide6.QtCore import QObject, Signal

class I18n(QObject):
    languageChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self._lang_code = "en"
        self._catalog = {}
        self._fallback = {}
        self._text = {}      # kaynak (Türkçe) metin -> İngilizce
        self._text_rev = {}
        self._loaded = False  # diller ilk kullanımda yüklenir (modül yükleme döngüsü olmasın)

    def load_language(self, lang_code: str):
        from .utils import resource_path  # utils -> storage -> L döngüsünü önler

        lang_code = str(lang_code or "en").lower()
        if not re.fullmatch(r"[a-z]{2,5}", lang_code):
            lang_code = "en"
        self._lang_code = lang_code
        self._loaded = True
        # Fallback (en)
        en_path = resource_path("assets/i18n/en.json")
        try:
            self._fallback = json.loads(en_path.read_text("utf-8"))
        except Exception:
            self._fallback = {}
        if not self._text:
            try:
                self._text = json.loads(resource_path("assets/i18n/en_text.json").read_text("utf-8"))
            except Exception:
                self._text = {}
            for source, english in self._text.items():
                self._text_rev.setdefault(english, source)
        # Desired
        path = resource_path(f"assets/i18n/{lang_code}.json")
        try:
            self._catalog = json.loads(path.read_text("utf-8"))
        except Exception:
            self._catalog = {}
        self.languageChanged.emit(lang_code)

    def _ensure_loaded(self):
        if not self._loaded:
            self.load_language(self._lang_code)

    def t(self, key: str) -> str:
        self._ensure_loaded()
        if key in self._catalog:
            return self._catalog[key]
        return self._fallback.get(key, key)

    def text(self, source: str) -> str:
        """Koddaki Türkçe metnin geçerli dildeki karşılığı (Türkçe dışı dillerde İngilizce)."""
        self._ensure_loaded()
        if self._lang_code == "tr":
            return source
        return self._text.get(source, source)

    def _swap(self, shown: str) -> str:
        source = shown if shown in self._text else self._text_rev.get(shown, shown)
        return self.text(source)

    def retranslate(self, root):
        """Açık duran sabit arayüz parçalarını dil değişince günceller.

        Yalnızca menü, araç çubuğu, ayarlar gibi sabit metinli parçalara verilmeli;
        kullanıcı içeriği gösteren kartlar yeniden yüklenerek güncellenir.
        """
        from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QMenu, QWidget

        if isinstance(root, QMenu):
            for action in root.actions():
                action.setText(self._swap(action.text()))
                if action.menu() is not None:
                    self.retranslate(action.menu())
            return
        for w in [root, *root.findChildren(QWidget)]:
            if w.toolTip():
                w.setToolTip(self._swap(w.toolTip()))
            if isinstance(w, (QLabel, QAbstractButton)) and w.text():
                new = self._swap(w.text())
                if new != w.text():
                    w.setText(new)
            elif isinstance(w, QLineEdit) and w.placeholderText():
                w.setPlaceholderText(self._swap(w.placeholderText()))
            elif isinstance(w, QComboBox) and not w.isEditable():
                for i in range(w.count()):
                    new = self._swap(w.itemText(i))
                    if new != w.itemText(i):
                        w.setItemText(i, new)


def L(source: str) -> str:
    return i18n.text(source)


i18n = I18n()
