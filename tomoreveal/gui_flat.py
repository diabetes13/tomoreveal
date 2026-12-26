"""The settings of a flat membrane surface (3.6, R21) under a structure's "Smoother surface": fill gaps, flatness,
thickness (measured, or typed), shown when "flat sheet, even thickness" is chosen."""
from PySide6 import QtWidgets as QtW

from . import flat_membrane as fm
from .gui_theme import DIM
from .gui_widgets import when_set


def measured(win, key):
    """(thickness used, measured) in voxels from the structure's current flat surface, or (None, None)."""
    ds = win.st.ds; k = ds.id_of(key) if ds is not None else None
    m = ds.meshes.get(k) if k is not None else None
    if m is None:
        return None, None
    fd = m.field_data
    t = float(fd["thickness"][0]) if "thickness" in fd else None
    me = float(fd["measured"][0]) if "measured" in fd else None
    return t, me


def nm(win, vox):
    from .overlays import voxel_size
    a = voxel_size(win.spec, win.st.ds) if win.spec is not None else None
    return f" ({vox * a / 10.0:.1f} nm)" if a else ""


class FlatProgress(QtW.QFrame):
    """3.7 3.1.5: "Making the flat sheet: piece 37 of 140", a bar, the time, and Cancel (mock-up A)."""

    def __init__(self, cancel):
        super().__init__(); self.setObjectName("flatProgress"); self.t0 = None
        from PySide6 import QtCore as QtC
        v = QtW.QVBoxLayout(self); v.setContentsMargins(6, 4, 6, 4); v.setSpacing(3)
        self.text = QtW.QLabel(""); self.text.setWordWrap(True); v.addWidget(self.text)
        h = QtW.QHBoxLayout(); h.setContentsMargins(0, 0, 0, 0)
        self.bar = QtW.QProgressBar(); self.bar.setTextVisible(False); self.bar.setMaximumHeight(8)
        self.bar.setToolTip("How far the flat sheet is")
        self.clock = QtW.QLabel(""); self.clock.setStyleSheet(DIM)
        self.cancel = QtW.QPushButton("Cancel"); self.cancel.setToolTip("Stop making the flat sheet; Surface goes back to what it was")
        self.cancel.clicked.connect(cancel)
        h.addWidget(self.bar, 1); h.addWidget(self.clock); h.addWidget(self.cancel); v.addLayout(h)
        self.hint = QtW.QLabel("You can keep working: the old surface shows until the flat sheet is ready.")
        self.hint.setWordWrap(True); self.hint.setStyleSheet(DIM); v.addWidget(self.hint)
        self.timer = QtC.QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self._tick)

    def _tick(self):
        import time
        if self.t0 is not None:
            s = int(time.monotonic() - self.t0); self.clock.setText(f"{s // 60}:{s % 60:02d}")

    def show_text(self, text):
        """text None: finished (hidden)."""
        import re
        import time
        if text is None:
            self.t0 = None; self.timer.stop(); self.text.setText(""); return
        if self.t0 is None:
            self.t0 = time.monotonic(); self.timer.start(); self._tick()
        self.text.setText(text)
        m = re.search(r"piece (\d+) of (\d+)", text)
        if m:  # measuring fills the first half of the bar, drawing the second (it used to run twice)
            i, n = int(m.group(1)), int(m.group(2))
            self.bar.setRange(0, 2 * n); self.bar.setValue(i - 1 + (n if "drawing" in text else 0))
        elif "piece" not in text:
            self.bar.setRange(0, 0)  # busy

    @property
    def active(self):
        return self.t0 is not None


class FlatRows:
    """The rows added to a structure's settings form; shown only while "flat sheet" is chosen."""

    def __init__(self, form, widgets, refresh, progress=None):
        self.form, self.widgets, self.refresh, self.progress = form, widgets, refresh, progress
        self.on = False

    def setVisible(self, on):
        self.on = bool(on)
        for w in self.widgets:
            self.form.setRowVisible(w, bool(on))
        if self.progress is not None:
            self.form.setRowVisible(self.progress, bool(on) and self.progress.active)

    def show_progress(self, text):
        if self.progress is None:
            return
        self.progress.show_text(text)
        self.form.setRowVisible(self.progress, self.on and self.progress.active)

    def isHidden(self):
        return all(w.isHidden() for w in self.widgets)


def flat_rows(win, key, sc, f):
    """Fill gaps up to / Flatness / Thickness / a note, as rows of the form f. Returns a FlatRows."""
    st = fm.settings(sc.get("flat"))

    def set_(**kw):
        cur = fm.settings((win.spec["classes"].get(key) or {}).get("flat")); cur.update(kw)
        win._param_changed(key, "flat", cur)
    gaps = QtW.QComboBox(); gaps.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    for t, v in fm.GAPS:
        gaps.addItem(t, v)
    gaps.setCurrentIndex(max(0, gaps.findData(st["gaps"])))
    gaps.setToolTip("Holes and breaks in the segmentation up to this size are bridged, so a broken membrane becomes one sheet. "
                    "Two membranes closer than this stay two sheets only where each is segmented as its own sheet.")
    gaps.activated.connect(lambda j: set_(gaps=gaps.itemData(j)))
    f.addRow("Fill gaps up to", gaps)
    fl = QtW.QComboBox()
    for t, v in fm.FLATNESS:
        fl.addItem(t, v)
    fl.setCurrentIndex(max(0, fl.findData(st["flatness"])))
    fl.setToolTip("How strongly the middle of the membrane is smoothed: more gives a flatter sheet with fewer small bends; "
                  "less keeps membranes that run close together (2 to 4 voxels apart) as two sheets")
    fl.activated.connect(lambda j: set_(flatness=fl.itemData(j)))
    f.addRow("Flatness", fl)
    th = QtW.QDoubleSpinBox(); th.setRange(0, 20); th.setSingleStep(0.25); th.setDecimals(2); th.setSuffix(" voxels")
    th.setSpecialValueText("as measured"); th.setValue(float(st["thickness"] or 0))
    th.setToolTip("The thickness of the sheet: 'as measured' uses the median thickness of the segmented membrane; type a "
                  "number to choose it yourself")
    when_set(th, lambda: set_(thickness=float(th.value()) or None))
    f.addRow("Thickness", th)
    note = QtW.QLabel(""); note.setWordWrap(True); note.setStyleSheet(DIM)
    note.setToolTip("Flat sheet: a model, not the segmentation as it is")
    f.addRow(note)

    def refresh():
        """The note under the settings: the measured thickness of the surface shown now."""
        cur = fm.settings((win.spec["classes"].get(key) or {}).get("flat")) if win.spec is not None else st
        used, me = measured(win, key)
        half = " Made at half size (from every second voxel)." if cur.get("half") else ""
        note.setText(("Measured thickness: " + f"{me:.2f} voxels" + nm(win, me) + ". " if me else "")
                     + f"A smooth model of the membrane with even thickness; gaps up to {cur['gaps']} voxels are filled. "
                     "Use the other levels to show the segmentation as it is." + half)
    prog = FlatProgress(lambda: win.cancel_flat(key))
    f.addRow(prog)
    refresh()
    rows = FlatRows(f, [gaps, fl, th, note], refresh, prog)
    rows.setVisible(False)
    return rows
