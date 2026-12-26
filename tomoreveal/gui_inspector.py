"""The inspector (3.7 phase 2): the pane right of the picture with the settings of the one thing that is selected.

Left adds, right adjusts (design guide-1-window). What it shows, in this order:
- the Slices view's settings while the stage shows slices;
- the selected part (from the timeline or the outline in the Movie step);
- the selected structure (its row in the Structures step);
- in the Data step: the selected file, or the settings of the data (3.7 phase 3.1);
- in the Look step: the settings of the look (3.7 phase 3.4);
- in the Labels step: the thing on the picture, the arrow or the text selected (3.7 phase 3.5);
- in the Make movie step, always: the check list, the estimate and Make movie (3.7 phase 3.6);
- nothing: the pane is hidden and the picture takes its room.
Of the part, the structure, the file, the data and the look, the one chosen last is shown (opening the Data step
chooses the data, opening the Look step the look).

The pages are made once. A page's body is filled by its owner (PartsPanel fills the part form, the structures grid
fills the structure box) and updated in place on a commit, as before (no rebuild on every edit)."""
from PySide6 import QtWidgets as QtW

from .gui_theme import DIM


def _scrolled(w):
    s = QtW.QScrollArea(); s.setWidgetResizable(True); s.setFrameShape(QtW.QFrame.NoFrame); s.setWidget(w); w.setAutoFillBackground(False)
    return s


class Inspector(QtW.QStackedWidget):
    PAGES = ("slices", "part", "structure", "data", "file", "look", "label", "make", "cut", "clip", "fill")

    def __init__(self, win):
        super().__init__(); self.win = win; self.setObjectName("inspector"); self.pages = {}
        self.setVisible(False)
        for key in self.PAGES:
            page = QtW.QWidget(); v = QtW.QVBoxLayout(page); v.setContentsMargins(10, 12, 6, 12); v.setSpacing(6)
            head = QtW.QLabel(""); head.setObjectName("inspector_title"); head.setWordWrap(True)
            f = head.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.25); head.setFont(f)
            sub = QtW.QLabel(""); sub.setStyleSheet(DIM); sub.setWordWrap(True)
            body = QtW.QWidget(); bl = QtW.QVBoxLayout(body); bl.setContentsMargins(0, 0, 0, 0)
            v.addWidget(head); v.addWidget(sub); v.addWidget(body); v.addWidget(win.levels.note(key)); v.addStretch(1)
            self.addWidget(_scrolled(page)); self.pages[key] = dict(page=page, head=head, sub=sub, body=body, lay=bl)
        self.pages["data"]["head"].setText("The data")
        self.pages["data"]["sub"].setText("For the tomogram and the segmentation together. Your files are never changed.")
        self.pages["look"]["head"].setText("The look")
        self.pages["look"]["sub"].setText("For the whole movie. A part can have a look of its own: select it, then "
                                          "Look and effects in this part (Advanced).")
        self.pages["make"]["head"].setText("Make movie")
        self.pages["make"]["sub"].setText("Check the list, then press Make movie. The window stays usable while it is made.")
        self.pages["clip"]["head"].setText("✂ Whole movie (clip box)")
        self.pages["clip"]["sub"].setText("Keeps only this box of the tomogram, in every part: the structures and the slice. "
                                          "To cut in some parts only, or some structures only, use + Add cut.")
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
        if w.spec is not None and w.steps.currentIndex() == w.STEP_MAKE:  # the Make movie button is always there (2026-12-23:
            key = "make"                                                  # also while the slices are shown)
        elif w.spec is not None and w.slices_shown():
            key = "slices"
        else:  # a part, a structure and a file may all be selected: the one chosen last
            data = w.steps.currentIndex() == w.STEP_DATA
            have = [k for k, on in (("file", data and getattr(w, "selected_file", None) is not None),
                                    ("part", w.parts_panel.open_id is not None),
                                    ("structure", getattr(w, "selected_structure", None) is not None),
                                    ("cut", w.steps.currentIndex() == w.STEP_MOVIE and getattr(w, "selected_cut", None) not in (None, "clip")),
                                    ("clip", w.steps.currentIndex() == w.STEP_MOVIE and getattr(w, "selected_cut", None) == "clip"),
                                    ("fill", w.steps.currentIndex() == w.STEP_STRUCTURES and getattr(w, "selected_fill", None) is not None),
                                    ("data", data), ("look", w.steps.currentIndex() == w.STEP_LOOK),
                                    ("label", w.steps.currentIndex() == w.STEP_LABELS and getattr(w, "selected_label", None) is not None)) if on and w.spec is not None]  # something selected before the step's page
            key = getattr(w, "_insp_last", "part") if getattr(w, "_insp_last", "part") in have else (have[0] if have else None)
        was = self.current()
        if key is not None:
            w.levels.sync_note(key)  # (another part, structure or label on the same page)
        if key == was:
            return
        sizes = w.hsplit.sizes()
        if key is None:
            self.setVisible(False); w.hsplit.setSizes([sizes[0], sizes[1] + sizes[2], 0]); return
        self.setCurrentIndex(self.PAGES.index(key))
        if was is None:
            self.setVisible(True)
            want = self.minimumWidth()  # the design's panel width (Q2: 360 px), not the page's wish (3.7 phase 5: wider controls)
            w.hsplit.setSizes([sizes[0], max(200, sizes[1] - want), want])
