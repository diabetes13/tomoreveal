"""Edit ▸ Preferences… (PLAN-3.7 4.1 / 4.4): settings of this computer, kept in QSettings, not in the project.

The picture while you move things: While moving (rough picture, same look / rough picture, Classic look / full
picture), Full picture after (ms), Frames kept (MB of preview frames remembered, so going back over them is instant).
Picture effects (3.7 4.6): on the NVIDIA card or the processor; shown only when the window draws on an NVIDIA card and
CuPy is installed.
"""
import importlib.util

from PySide6 import QtWidgets as QtW

from .look import ROUGH

EFFECTS = (("on the graphics card (NVIDIA)", "gpu"), ("on the processor", "cpu"))

NOTE = ("While you drag the view, scrub the timeline or move a slider, a quick rough picture follows the mouse. The "
        "full picture comes once you stop. Frames you have seen are kept, so going back over them is instant. Movies "
        "are never made from rough pictures.")


class Preferences(QtW.QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Preferences")
        s = win.settings; mode, after, mb = win.preview_prefs()
        lay = QtW.QVBoxLayout(self)
        box = QtW.QGroupBox("The picture while you move things"); form = QtW.QFormLayout(box); lay.addWidget(box)
        self.moving = QtW.QComboBox()
        for text, value in ROUGH:
            self.moving.addItem(text, value)
        self.moving.setCurrentIndex(max(0, self.moving.findData(mode)))
        self.moving.setToolTip("What the picture shows while you drag the view, scrub the timeline or move a slider. "
                               "'Same look' keeps your colours and see-through membranes and leaves out outlines, depth "
                               "fade and soft screen shadows until you stop. 'Classic look' is the fastest. 'Full picture' "
                               "draws everything every time, so slow looks lag behind the mouse.")
        self.moving.activated.connect(lambda _: s.setValue("preview/while_moving", self.moving.currentData()))
        form.addRow("While moving", self.moving)
        self.after = QtW.QSpinBox(); self.after.setRange(0, 5000); self.after.setSingleStep(50); self.after.setSuffix(" ms")
        self.after.setValue(after)
        self.after.setToolTip("How long after the mouse stops the full picture is drawn. Shorter feels quicker; longer "
                              "avoids drawing the full picture in short pauses of a drag.")
        self.after.valueChanged.connect(lambda v: s.setValue("preview/full_after_ms", int(v)))
        form.addRow("Full picture after", self.after)
        self.kept = QtW.QSpinBox(); self.kept.setRange(0, 64000); self.kept.setSingleStep(100); self.kept.setSuffix(" MB")
        self.kept.setValue(mb)
        self.kept.setToolTip("Memory for preview frames you have already seen, so scrubbing back over them shows them at "
                             "once. 0 keeps none. They are forgotten when a setting they depend on changes.")
        self.kept.valueChanged.connect(lambda v: (s.setValue("preview/frames_mb", int(v)), self._kept_changed()))
        form.addRow("Frames kept", self.kept)
        self.effects = None
        if card_effects_usable(win):
            self.effects = QtW.QComboBox()
            for text, value in EFFECTS:
                self.effects.addItem(text, value)
            self.effects.setCurrentIndex(max(0, self.effects.findData(win.effects_pref())))
            self.effects.setToolTip("Where the outlines, depth fade, background blur and vignette of the preview are "
                                    "worked out. The graphics card is several times faster with large pictures. Movies "
                                    "always use the processor, so they are the same either way.")
            self.effects.activated.connect(lambda _: (s.setValue("preview/effects", self.effects.currentData()),
                                                      win.schedule(0)))
            form.addRow("Picture effects", self.effects)
        note = QtW.QLabel(NOTE); note.setWordWrap(True); lay.addWidget(note)
        self._movie_rows(lay)  # PLAN-3.7 16
        bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Close); bb.rejected.connect(self.reject); lay.addWidget(bb)
        bb.button(QtW.QDialogButtonBox.Close).setToolTip("Close Preferences (changes are kept at once)")
        for b in self.findChildren(QtW.QPushButton):  # (Enter in a number box pressed the first button: Clear now)
            b.setAutoDefault(False)
        bb.button(QtW.QDialogButtonBox.Close).setDefault(True)
        self.setMinimumWidth(500); self.adjustSize()
        need = lay.heightForWidth(500) if lay.hasHeightForWidth() else lay.sizeHint().height()
        self.resize(500, max(need, lay.sizeHint().height()))

    def _movie_rows(self, lay):
        """Making movies: reuse unchanged parts (off at first), how much to keep, where, and Clear now."""
        from . import pieces as P
        s = self.win.settings; on, folder, gb = self.win.movie_cache_prefs()
        box = QtW.QGroupBox("Making movies"); form = QtW.QFormLayout(box); lay.addWidget(box)
        self.reuse = QtW.QCheckBox("Reuse unchanged parts of a movie"); self.reuse.setChecked(on)
        self.reuse.setToolTip("Only the parts you changed are made again (and the transitions next to them); the other "
                              "parts' pieces from earlier movies are reused. Off: every movie is made from the start. "
                              "A stopped movie is continued either way.")
        self.reuse.toggled.connect(lambda v: s.setValue("movie/reuse", bool(v)))
        form.addRow(self.reuse)
        self.limit = QtW.QComboBox()
        for text, v in (("5 GB", 5), ("20 GB", 20), ("50 GB", 50), ("no limit", 0)):
            self.limit.addItem(text, v)
        self.limit.setCurrentIndex(max(0, self.limit.findData(gb or 0)))
        self.limit.setToolTip("How much disk space the kept pieces may use; the pieces used longest ago are removed first")
        self.limit.activated.connect(lambda _: s.setValue("movie/cache_gb", int(self.limit.currentData())))
        self.used = QtW.QLabel(""); self.clear_btn = QtW.QPushButton("Clear now")
        self.clear_btn.setToolTip("Remove every kept piece (your movies are not touched)")
        self.clear_btn.clicked.connect(lambda: (clear_cache(self.win), self._sync_used()))
        from .gui_widgets import flow_row
        form.addRow("Pieces kept", flow_row(self.limit, self.used, self.clear_btn))
        self.folder = QtW.QLabel(P.store_dir(folder)); self.folder.setWordWrap(True); self.folder.setToolTip("Where the pieces are kept")
        pick = QtW.QPushButton("Choose folder..."); pick.setToolTip("Keep the pieces in another folder, for example on a large data disk")
        pick.clicked.connect(self._choose)
        back = QtW.QPushButton("Default"); back.setToolTip("Keep the pieces in TomoReveal's own folder again")
        back.clicked.connect(lambda: (s.remove("movie/cache_dir"), self.folder.setText(P.store_dir(None)), self._sync_used()))
        form.addRow("Folder", self.folder); form.addRow("", flow_row(pick, back))
        self._sync_used()

    def _choose(self):
        from . import pieces as P
        f = QtW.QFileDialog.getExistingDirectory(self, "Keep movie pieces in", P.store_dir(self.win.movie_cache_prefs()[1]))
        if f:
            self.win.settings.setValue("movie/cache_dir", f); self.folder.setText(f); self._sync_used()

    def _sync_used(self):
        from . import pieces as P
        used, n = P.usage(self.win.movie_cache_prefs()[1])
        self.used.setText(f"in use: {used / 1e9:.1f} GB" if used >= 1e8 else f"in use: {used / 1e6:.0f} MB")
        self.clear_btn.setEnabled(n > 0)

    def _kept_changed(self):
        store = getattr(self.win, "frame_store", None)
        if store is not None:
            store.limit_mb(self.win.preview_prefs()[2])


def card_effects_usable(win):
    """True when the picture effects can run on the graphics card: the window draws on an NVIDIA card, CuPy is
    installed and has not failed this session."""
    from . import gpu_effects
    if not win.card_effects_possible() or importlib.util.find_spec("cupy") is None:
        return False
    return gpu_effects.status()[0] not in ("none", "failed")


def open_preferences(win):
    dlg = Preferences(win); win._prefs = dlg  # kept, so tests can reach it
    dlg.show()
    return dlg


def clear_cache(win, ask=True):
    """File ▸ Clear the movie cache… and Preferences ▸ Clear now: remove every kept movie piece."""
    from . import pieces as P
    folder = win.movie_cache_prefs()[1]; used, n = P.usage(folder)
    if not n:
        win.say("There are no kept movie pieces.", "ok"); return False
    import tomoreveal.gui_prefs as me
    if ask and not me.ask_clear(win, used):
        return False
    P.clear(folder); win.say(f"Removed the kept movie pieces ({used / 1e9:.1f} GB). Your movies are not touched.", "ok")
    return True


def ask_clear(win, used):
    """(tests replace this)"""
    from . import gui_widgets as gw
    r = gw.question(win, "TomoReveal", f"Remove the kept pieces of movies ({used / 1e9:.1f} GB)? Your movies "
                                 "are not touched; the next movie is made from the start.", "Remove")
    return r == QtW.QMessageBox.Yes
