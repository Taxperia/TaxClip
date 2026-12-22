"""Snippet penceresi için kod düzenleyici: satır numarası, renklendirme, girinti."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QPainter, QSyntaxHighlighter, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import QPlainTextEdit, QWidget

INDENT = "    "
MAX_HIGHLIGHT_CHARS = 200_000

_DARK = {
    "keyword": "#c792ea", "string": "#a5d6a7", "number": "#f78c6c", "comment": "#7f8c9f",
    "function": "#82aaff", "class": "#ffcb6b", "operator": "#89ddff", "tag": "#f07178",
}
_LIGHT = {
    "keyword": "#8250df", "string": "#0a7a3d", "number": "#b35900", "comment": "#6b7280",
    "function": "#0550ae", "class": "#953800", "operator": "#0b6e8a", "tag": "#b3261e",
}


def mono_font(point_size: int = 11) -> QFont:
    families = set(QFontDatabase.families())
    for name in ("Cascadia Mono", "Consolas"):
        if name in families:
            font = QFont(name, point_size)
            break
    else:
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSize(point_size)
    font.setStyleHint(QFont.Monospace)
    return font


class CodeHighlighter(QSyntaxHighlighter):
    """Pygments ile bütün metni çözümler, biçimleri satır satır uygular."""

    def __init__(self, document, light: bool):
        super().__init__(document)
        self._formats = {}
        for name, color in (_LIGHT if light else _DARK).items():
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            if name == "comment":
                fmt.setFontItalic(True)
            self._formats[name] = fmt
        self._language = "text"
        self._source: str | None = None
        self._lines: list[list[tuple[int, int, QTextCharFormat]]] = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self.refresh)
        # Biçim uygulamak da contentsChanged yayar; refresh aynı metinde hemen döner
        document.contentsChanged.connect(self._timer.start)

    def set_language(self, language: str):
        self._language = language or "text"
        self._source = None
        self.refresh()

    def _format_for(self, token):
        from pygments.token import Comment, Keyword, Name, Number, Operator, String

        if token in Comment:
            return self._formats["comment"]
        if token in Keyword or token in Operator.Word:
            return self._formats["keyword"]
        if token in String:
            return self._formats["string"]
        if token in Number or token in Name.Constant:
            return self._formats["number"]
        if token in Name.Function or token in Name.Decorator or token in Name.Attribute:
            return self._formats["function"]
        if token in Name.Class or token in Name.Builtin or token in Name.Exception:
            return self._formats["class"]
        if token in Name.Tag:
            return self._formats["tag"]
        if token in Operator:
            return self._formats["operator"]
        return None

    def refresh(self):
        text = self.document().toPlainText()
        if text == self._source:
            return
        self._source = text
        lines: list[list] = [[]]
        if len(text) <= MAX_HIGHLIGHT_CHARS:
            try:
                from pygments.lexers import get_lexer_by_name

                lexer = get_lexer_by_name(self._language, stripnl=False, ensurenl=False)
                column = 0
                for token, value in lexer.get_tokens(text):
                    fmt = self._format_for(token)
                    for index, part in enumerate(value.split("\n")):
                        if index:
                            lines.append([])
                            column = 0
                        # Qt konumları UTF-16 birimiyle sayar (emoji = 2)
                        length = len(part) if part.isascii() else len(part.encode("utf-16-le", "surrogatepass")) // 2
                        if fmt is not None and length:
                            lines[-1].append((column, length, fmt))
                        column += length
            except Exception:
                lines = []
        self._lines = lines
        self.rehighlight()

    def highlightBlock(self, _text: str):
        number = self.currentBlock().blockNumber()
        if number < len(self._lines):
            for start, length, fmt in self._lines[number]:
                self.setFormat(start, length, fmt)


class _Gutter(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.gutter_width(), 0)

    def paintEvent(self, event):
        self._editor.paint_gutter(event)


class CodeEditor(QPlainTextEdit):
    save_requested = Signal()

    def __init__(self, fg: QColor, light: bool, parent=None):
        super().__init__(parent)
        self._fg = QColor(fg)
        self.setObjectName("SnippetCodeEdit")
        self.setFont(mono_font())
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * len(INDENT))
        self._gutter = _Gutter(self)
        self.highlighter = CodeHighlighter(self.document(), light)
        self.blockCountChanged.connect(self._update_margins)
        self.updateRequest.connect(self._on_update_request)
        self.cursorPositionChanged.connect(self._gutter.update)
        self._update_margins()

    # ---- satır numaraları
    def gutter_width(self) -> int:
        digits = max(2, len(str(self.blockCount())))
        return self.fontMetrics().horizontalAdvance("9") * digits + 24

    def _update_margins(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        self._place_gutter()

    def _place_gutter(self):
        rect = self.contentsRect()
        self._gutter.setGeometry(QRect(rect.left(), rect.top(), self.gutter_width(), rect.height()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_gutter()

    def _on_update_request(self, rect, dy):
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())

    def paint_gutter(self, event):
        painter = QPainter(self._gutter)
        painter.setFont(self.font())
        dim, strong = QColor(self._fg), QColor(self._fg)
        dim.setAlphaF(0.36)
        strong.setAlphaF(0.85)
        # Gutter, viewport'un üst kenarına göre hizalanır
        offset_y = self.viewport().geometry().top() - self._gutter.geometry().top()
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top() + offset_y
        current = self.textCursor().blockNumber()
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible():
                painter.setPen(strong if block.blockNumber() == current else dim)
                painter.drawText(
                    0, round(top), self._gutter.width() - 14, height,
                    Qt.AlignRight, str(block.blockNumber() + 1),
                )
            top += self.blockBoundingRect(block).height()
            block = block.next()

    # ---- klavye
    def _shift_selection(self, outdent: bool):
        cursor = self.textCursor()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        doc = self.document()
        first, last = doc.findBlock(start), doc.findBlock(end)
        if last.position() == end and last.blockNumber() > first.blockNumber():
            last = last.previous()
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for number in range(first.blockNumber(), last.blockNumber() + 1):
            block = doc.findBlockByNumber(number)
            edit.setPosition(block.position())
            if not outdent:
                edit.insertText(INDENT)
                continue
            text = block.text()
            remove = 1 if text.startswith("\t") else min(len(text) - len(text.lstrip(" ")), len(INDENT))
            for _ in range(remove):
                edit.deleteChar()
        edit.endEditBlock()

    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        if key == Qt.Key_S and mods == Qt.ControlModifier:
            self.save_requested.emit()
            return
        if key == Qt.Key_Backtab or (key == Qt.Key_Tab and self.textCursor().hasSelection()):
            self._shift_selection(outdent=key == Qt.Key_Backtab)
            return
        if key == Qt.Key_Tab and mods == Qt.NoModifier:
            self.insertPlainText(INDENT)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter) and not mods & Qt.ControlModifier:
            cursor = self.textCursor()
            before = cursor.block().text()[:cursor.positionInBlock()]
            indent = before[:len(before) - len(before.lstrip())]
            if before.rstrip().endswith((":", "{", "[", "(")):
                indent += INDENT
            self.insertPlainText("\n" + indent)
            self.ensureCursorVisible()
            return
        super().keyPressEvent(event)
