"""PLAN-3.7 13.2 (R13) in the window: a text field whose selected words can be bold, italic, superscript or subscript
(stored as styled pieces, textruns), and the font list (the common fonts on this computer, then "More fonts…")."""
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import fonts, textruns

MORE = "__more__"


class _Edit(QtW.QTextEdit):
    done = QtC.Signal()

    def __init__(self, single):
        super().__init__(); self.single = single; self.setObjectName("words")  # (its edge: gui_theme)
        self.setAcceptRichText(False); self.setTabChangesFocus(True)
        if single:
            self.setLineWrapMode(QtW.QTextEdit.NoWrap)
            self.setVerticalScrollBarPolicy(QtC.Qt.ScrollBarAlwaysOff); self.setHorizontalScrollBarPolicy(QtC.Qt.ScrollBarAlwaysOff)
            self.setFixedHeight(self.fontMetrics().height() + 12)
        else:
            self.setFixedHeight(self.fontMetrics().height() * 3 + 14)

    def keyPressEvent(self, e):  # noqa: N802
        if self.single and e.key() in (QtC.Qt.Key_Return, QtC.Qt.Key_Enter):
            self.done.emit(); return
        if e.matches(QtG.QKeySequence.Bold):
            self.parent().toggle("b"); return
        if e.matches(QtG.QKeySequence.Italic):
            self.parent().toggle("i"); return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):  # noqa: N802
        super().focusOutEvent(e); self.done.emit()

    def insertFromMimeData(self, src):  # noqa: N802  (pasted text arrives plain; 2026-12-24: on one line in a one-line
        t = src.text()  # field: a spreadsheet cell ends with a line break, which stopped every picture and the movie)
        self.insertPlainText(" ".join(t.split()) if self.single and "\n" in t else t)


class RichText(QtW.QWidget):
    """A text field with B / I / x² / x₂ buttons that style the selected words. `finished` fires when editing ends
    (Enter in a one-line field, leaving the field, or a button) with what changed."""
    finished = QtC.Signal()
    textChanged = QtC.Signal(str)  # (as QLineEdit's: while typing)

    def __init__(self, text="", runs=None, single=True, placeholder="", tip=""):
        super().__init__()
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
        bar = QtW.QHBoxLayout(); bar.setContentsMargins(0, 0, 0, 0); bar.setSpacing(2)
        self.btn = {}
        for key, label, t in (("b", "B", "Bold: the selected words (Ctrl+B)"), ("i", "I", "Italic: the selected words, "
                              "for example a species name (Ctrl+I)"), ("sup", "x²", "Superscript: the selected characters, "
                              "for example the 2 of nm²"), ("sub", "x₂", "Subscript: the selected characters, for example the 2 of CO₂")):
            b = QtW.QToolButton(); b.setText(label); b.setCheckable(True); b.setToolTip(t); b.setAutoRaise(True); b.setFixedSize(28, 26)
            fnt = b.font(); fnt.setBold(key == "b"); fnt.setItalic(key == "i"); b.setFont(fnt)
            b.clicked.connect(lambda _c=False, key=key: self.toggle(key)); bar.addWidget(b); self.btn[key] = b
        bar.addStretch(1); v.addLayout(bar)
        self.edit = _Edit(single); self.edit.setParent(self); v.addWidget(self.edit)
        self.setSizePolicy(QtW.QSizePolicy.Preferred, QtW.QSizePolicy.Fixed)  # (2026-12-15: a form stretched it tall)
        self.edit.setPlaceholderText(placeholder); self.edit.setToolTip(tip or "The text; select words and use the buttons above to style them")
        self.edit.done.connect(self._done); self.edit.cursorPositionChanged.connect(self._sync)
        self.edit.textChanged.connect(lambda: self.textChanged.emit(self.text()))
        self._last = None
        self.set_content(text, runs)

    # ---- content
    def set_content(self, text, runs=None):
        self.edit.blockSignals(True); self.edit.clear(); c = self.edit.textCursor()
        for p in textruns.pieces(text, runs):
            c.insertText(p["text"], self._fmt(p))
        self.edit.blockSignals(False); self._last = (self.text(), self.runs()); self._sync()

    def _fmt(self, p):
        f = QtG.QTextCharFormat(); f.setFontWeight(QtG.QFont.Bold if p.get("b") else QtG.QFont.Normal); f.setFontItalic(bool(p.get("i")))
        f.setVerticalAlignment(QtG.QTextCharFormat.AlignSuperScript if p.get("sup") else
                               QtG.QTextCharFormat.AlignSubScript if p.get("sub") else QtG.QTextCharFormat.AlignNormal)
        return f

    def text(self):
        return self.edit.toPlainText()

    # (the calls of a QLineEdit, so the fields it replaces keep working)
    def setText(self, t):  # noqa: N802
        last = self._last; self.set_content(t, None); self._last = last  # (so _done sees the change)
        self.textChanged.emit(self.text()); self._done()

    def setPlaceholderText(self, t):  # noqa: N802
        self.edit.setPlaceholderText(t)

    def hasFocus(self):  # noqa: N802
        return self.edit.hasFocus()

    def setToolTip(self, t):  # noqa: N802
        super().setToolTip(t); self.edit.setToolTip(t)

    def runs(self):
        """The styled pieces, or None when nothing is styled (then the text alone is stored, as before)."""
        out = []; doc = self.edit.document(); blk = doc.begin(); first = True
        while blk.isValid():
            if not first:
                out.append(dict(text="\n"))
            first = False; it = blk.begin()
            while not it.atEnd():
                fr = it.fragment()
                if fr.isValid():
                    f = fr.charFormat(); va = f.verticalAlignment()
                    out.append(dict(text=fr.text().replace(" ", "\n"), b=f.fontWeight() >= QtG.QFont.Bold, i=f.fontItalic(),
                                    sup=va == QtG.QTextCharFormat.AlignSuperScript, sub=va == QtG.QTextCharFormat.AlignSubScript))
                it += 1
            blk = blk.next()
        out = textruns.clean(out)
        return out if textruns.styled(out) and textruns.plain(out) == self.text() else None

    # ---- styling
    def toggle(self, key):
        c = self.edit.textCursor()
        on = not self._has(key)
        f = QtG.QTextCharFormat()
        if key == "b":
            f.setFontWeight(QtG.QFont.Bold if on else QtG.QFont.Normal)
        elif key == "i":
            f.setFontItalic(on)
        else:
            f.setVerticalAlignment((QtG.QTextCharFormat.AlignSuperScript if key == "sup" else QtG.QTextCharFormat.AlignSubScript)
                                   if on else QtG.QTextCharFormat.AlignNormal)
        if c.hasSelection():
            c.mergeCharFormat(f)
        self.edit.mergeCurrentCharFormat(f); self._sync()
        if c.hasSelection():
            self._done()

    def _has(self, key):
        f = self.edit.currentCharFormat()
        return {"b": f.fontWeight() >= QtG.QFont.Bold, "i": f.fontItalic(),
                "sup": f.verticalAlignment() == QtG.QTextCharFormat.AlignSuperScript,
                "sub": f.verticalAlignment() == QtG.QTextCharFormat.AlignSubScript}[key]

    def _sync(self):
        for k, b in self.btn.items():
            b.setChecked(self._has(k))

    def _done(self):
        now = (self.text(), self.runs())
        if now != self._last:
            self._last = now; self.finished.emit()


def ask_font(parent, current=None):
    """Every font on this computer, with a search box; returns a family or None (tests replace this)."""
    dlg = QtW.QDialog(parent); dlg.setWindowTitle("More fonts"); v = QtW.QVBoxLayout(dlg)
    search = QtW.QLineEdit(); search.setPlaceholderText("search"); search.setToolTip("Type part of a font's name")
    lst = QtW.QListWidget(); lst.setToolTip("Double-click a font to use it")
    for fam in fonts.families():
        it = QtW.QListWidgetItem(fam); it.setFont(QtG.QFont(fam)); lst.addItem(it)
        if fam == current:
            lst.setCurrentItem(it)
    search.textChanged.connect(lambda t: [lst.item(i).setHidden(t.lower() not in lst.item(i).text().lower()) for i in range(lst.count())])
    bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
    lst.itemDoubleClicked.connect(lambda _i: dlg.accept())
    v.addWidget(search); v.addWidget(lst); v.addWidget(bb); dlg.resize(360, 480)
    if dlg.exec() != QtW.QDialog.Accepted or lst.currentItem() is None:
        return None
    return lst.currentItem().text()


class FontBox(QtW.QComboBox):
    """TomoReveal's own font, the common fonts on this computer, and "More fonts…" (every font, with a search box).
    `chosen(family or None)` fires on a choice."""
    chosen = QtC.Signal(object)

    def __init__(self, current=None, tip="The font of this text"):
        super().__init__(); self.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); self.setMinimumContentsLength(10)
        self.setToolTip(tip + ". The common fonts of this computer; More fonts… lists every one, with a search box. "
                        "A font missing on another computer is replaced by TomoReveal's own (it says so once).")
        self.addItem("DejaVu Sans (TomoReveal's)", None)
        for fam in fonts.common()[1:]:
            self.addItem(fam, fam); self.setItemData(self.count() - 1, QtG.QFont(fam), QtC.Qt.FontRole)
        self.insertSeparator(self.count()); self.addItem("More fonts…", MORE)
        self.set_current(current); self.activated.connect(self._picked)

    def set_current(self, fam):
        if fam and self.findData(fam) < 0:
            self.insertItem(self.count() - 2, fam, fam); self.setItemData(self.count() - 3, QtG.QFont(fam), QtC.Qt.FontRole)
        self.blockSignals(True); self.setCurrentIndex(max(0, self.findData(fam) if fam else 0)); self.blockSignals(False)
        self._cur = fam or None

    def _picked(self, j):
        d = self.itemData(j)
        if d == MORE:
            import tomoreveal.gui_richtext as me
            fam = me.ask_font(self, self._cur)
            if fam is None:
                self.set_current(self._cur); return
            d = None if fam == "DejaVu Sans" else fam
            self.set_current(d)
        self._cur = d; self.chosen.emit(d)
