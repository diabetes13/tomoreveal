"""The inspector (3.7 phase 2): the pane right of the picture with the settings of the one thing that is selected.

Left adds, right adjusts (design guide-1-window). What it shows, in this order:
- the Slices view's settings while the stage shows slices;
- the selected part (from the timeline or the outline in the Movie step);
- the selected structure (its row in the Structures step);
- nothing: the pane is hidden and the picture takes its room.

The pages are made once. A page's body is filled by its owner (PartsPanel fills the part form, the structures grid
fills the structure box) and updated in place on a commit, as before (no rebuild on every edit)."""
from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW

from .gui_theme import DIM


def _scrolled(w):
    s = QtW.QScrollArea(); s.setWidgetResizable(True); s.setFrameShape(QtW.QFrame.NoFrame); s.setWidget(w)
    return s


class Inspector(QtW.QStackedWidget):
    PAGES = ("slices", "part", "structure")

    def __init__(self, win):
        super().__init__(); self.win = win; self.setObjectName("inspector"); self.pages = {}
        self.setVisible(False)
        for key in self.PAGES:
            page = QtW.QWidget(); v = QtW.QVBoxLayout(page); v.setContentsMargins(6, 6, 6, 6); v.setSpacing(6)
            head = QtW.QLabel(""); head.setObjectName("inspector_title"); head.setWordWrap(True)
            f = head.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.1); head.setFont(f)
            sub = QtW.QLabel(""); sub.setStyleSheet(DIM); sub.setWordWrap(True)
            body = QtW.QWidget(); bl = QtW.QVBoxLayout(body); bl.setContentsMargins(0, 0, 0, 0)
            v.addWidget(head); v.addWidget(sub); v.addWidget(body); v.addStretch(1)
            self.addWidget(_scrolled(page)); self.pages[key] = dict(page=page, head=head, sub=sub, body=body, lay=bl)
        self.pages["slices"]["head"].setText("Slices")
        self.pages["slices"]["sub"].setText("Go through the tomogram slice by slice. These settings never change the movie, "
                                            "except through the buttons under Use in the movie.")

    def put(self, key, widget):
        """Give a page its body (once)."""
        self.pages[key]["lay"].addWidget(widget)

    def title(self, key, text, sub="", colour=None):
        p = self.pages[key]
        p["head"].setText(f"<span style='color:{colour}'>■</span> {text}" if colour else text)
        p["sub"].setText(sub); p["sub"].setVisible(bool(sub))

    def current(self):
        if self.isHidden():
            return None
        return self.PAGES[self.currentIndex()]

    def sync(self):
        """Show the page of what is selected now, or hide the pane. The inspector takes its width from the picture,
        never from the left panel."""
        w = self.win
        if w.spec is not None and w.slices_shown():
            key = "slices"
        else:  # a part and a structure may both be selected: the one chosen last
            have = [k for k, on in (("part", w.parts_panel.open_id is not None),
                                    ("structure", getattr(w, "selected_structure", None) is not None)) if on and w.spec is not None]
            key = getattr(w, "_insp_last", "part") if getattr(w, "_insp_last", "part") in have else (have[0] if have else None)
        was = self.current()
        if key == was:
            return
        sizes = w.hsplit.sizes()
        if key is None:
            self.setVisible(False); w.hsplit.setSizes([sizes[0], sizes[1] + sizes[2], 0]); return
        self.setCurrentIndex(self.PAGES.index(key))
        if was is None:
            self.setVisible(True)
            want = max(self.minimumWidth(), min(self.sizeHint().width(), 520))
            w.hsplit.setSizes([sizes[0], max(200, sizes[1] - want), want])
