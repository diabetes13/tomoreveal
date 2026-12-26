"""Photo mode (2026-12-13, View ▸ Photo mode): the picture fills the window and a small bar floats over it. Turn and zoom
freely; Space or Take picture saves the picture at once (no dialog), numbered in one folder, with the photo settings
(format, size, resolution, transparent background). A chosen slice of the tomogram can be shown behind the structures
(along Z, X or Y). Esc or Done leaves; the movie's camera is put back as it was, unless "Keep this view for the movie"
is ticked. Pictures are drawn like File ▸ Save picture (gui_still): the movie's look, the best smoothing."""
import copy
import os
import re

from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW

from . import gui_still

VIEW_KEYS = ("view", "tilt", "zoom", "step_camera")  # what turning and zooming in the picture changes in a part
KEY = "photo/settings"
ABOVE_MESSAGES = 76  # px from the picture's bottom: the bar stays clear of the messages (Snackbar) shown there
DEFAULTS = dict(fmt="png", size=1, width=5000, dpi=gui_still.DPI, transparent=False, folder="")


def settings(win):
    """The photo settings (QSettings, JSON), filled with DEFAULTS."""
    import json
    try:
        got = json.loads(win.settings.value(KEY, "{}") or "{}")
    except (TypeError, ValueError):
        got = {}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (got if isinstance(got, dict) else {}).items() if k in DEFAULTS})
    if not 0 <= int(out["size"]) < len(gui_still.SIZES):
        out["size"] = DEFAULTS["size"]
    return out


def store(win, s):
    import json
    win.settings.setValue(KEY, json.dumps(s))


def ask_settings(win, cur):
    """The photo settings dialog: a changed dict, or None (Cancel). Tests replace this."""
    d = QtW.QDialog(win); d.setWindowTitle("Photo settings"); f = QtW.QFormLayout(d)
    fmt = QtW.QComboBox()
    for t, v in gui_still.FORMATS:
        fmt.addItem(t, v)
    fmt.setCurrentIndex(max(0, fmt.findData(cur["fmt"]))); fmt.setToolTip("The kind of file each picture is saved as")
    size = QtW.QComboBox()
    for t, v in gui_still.SIZES:
        size.addItem(t, v)
    size.setCurrentIndex(int(cur["size"])); size.setToolTip("The size of each picture in pixels")
    width = QtW.QSpinBox(); width.setRange(500, gui_still.MAX_PX); width.setSingleStep(500); width.setValue(int(cur["width"]))
    width.setSuffix(" px wide"); width.setEnabled(size.currentData() == "custom")
    width.setToolTip(f"The width in pixels (at most {gui_still.MAX_PX}); the height keeps the movie's shape")
    size.currentIndexChanged.connect(lambda i: width.setEnabled(size.itemData(i) == "custom"))
    dpi = QtW.QComboBox()
    for v in gui_still.DPIS:
        dpi.addItem(f"{v} dpi", v)
    dpi.setCurrentIndex(max(0, dpi.findData(int(cur["dpi"])))); dpi.setToolTip("The resolution written in the file")
    clear = QtW.QCheckBox("Transparent background"); clear.setChecked(bool(cur["transparent"]))
    clear.setToolTip("No background colour: the structures and the slice on a see-through background")
    folder = QtW.QLineEdit(cur["folder"] or default_folder(win)); folder.setToolTip("Where the pictures go")
    pick = QtW.QPushButton("Choose..."); pick.setToolTip("Choose the folder for the pictures")
    pick.clicked.connect(lambda: folder.setText(QtW.QFileDialog.getExistingDirectory(d, "Folder for the pictures", folder.text())
                                                or folder.text()))
    row = QtW.QHBoxLayout(); row.addWidget(folder, 1); row.addWidget(pick)
    f.addRow("Format", fmt); f.addRow("Size", size); f.addRow("", width); f.addRow("Resolution", dpi); f.addRow("", clear)
    f.addRow("Folder", row)
    bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
    if d.exec() != QtW.QDialog.Accepted:
        return None
    return dict(fmt=fmt.currentData(), size=size.currentIndex(), width=int(width.value()), dpi=int(dpi.currentData()),
                transparent=clear.isChecked(), folder=folder.text().strip())


def default_folder(win):
    """The movie's folder (Make movie ▸ Save in); 2026-12-23: the pictures went to the home folder."""
    le = getattr(win, "folder_le", None); typed = le.text().strip() if le is not None else ""
    return os.path.abspath(os.path.expanduser(typed or win.st.outdir))


def next_path(folder, name, ext):
    """folder/name_photo_NNN.ext with the next free number (never an existing file)."""
    pat = re.compile(re.escape(name) + r"_photo_(\d+)\.", re.IGNORECASE)
    try:
        used = [int(m.group(1)) for m in map(pat.match, os.listdir(folder)) if m]
    except OSError:
        used = []
    n = max(used, default=0) + 1
    while True:
        p = os.path.join(folder, f"{name}_photo_{n:03d}.{ext}")
        if not os.path.exists(p):
            return p
        n += 1


def with_arrows(state, spec):
    """The frame with the arrows and text of its part shown in full: a picture taken at the part's first frame, where
    selecting a part goes, had them not faded in yet (2026-12-24)."""
    from .annotations import items, shown_at
    ann = dict(state.get("ann") or {})
    for a in items(spec):
        if a.get("visible", True) and shown_at(a, state):
            v = ann.get(a["id"]) or [0, 0, None]; ann[a["id"]] = [1.0, 1.0, v[2], v[3] if len(v) > 3 else None]
    return dict(state, ann=ann) if ann else state


def with_slice(s, sl, shape):
    """Frame state s with the tomogram slice sl = {"axis": "z" | "x" | "y", "k": number} shown behind every structure,
    like a background (the user's answer, 2026-12-13): every structure stays in front of it, from any angle."""
    if not sl:
        return s
    s = dict(s); a = sl.get("axis", "z"); nz, ny, nx = shape; top = {"z": nz, "x": nx, "y": ny}[a] - 1
    k = int(min(top, max(0, int(sl.get("k", 0)))))
    for key in ("an", "crop"):
        s.pop(key, None)
    s.update(slice=1.0, cut="all", reveal=True, backdrop=True)  # (drawn behind every structure: Renderer.draw)
    if a == "z":
        s.pop("ax", None); s.pop("ak", None); s["k"] = k
    else:
        s["ax"], s["ak"] = a, k
    return s


class PhotoBar(QtW.QFrame):
    """The bar over the picture in photo mode (a child of the preview, kept at its bottom)."""

    def __init__(self, photo):
        super().__init__(photo.win.prev); self.photo = photo; w = photo.win
        self.setObjectName("photo_bar"); self.setAutoFillBackground(True); self.setFrameShape(QtW.QFrame.StyledPanel)
        from .gui_widgets import FlowLayout
        lay = FlowLayout(self)
        self.shutter = QtW.QPushButton("● Take picture"); self.shutter.setToolTip("Save the picture now (Space), with the "
                                                                                 "photo settings, into the photo folder")
        self.shutter.clicked.connect(photo.take)
        self.slice_cb = QtW.QCheckBox("Slice behind"); self.slice_cb.setToolTip("Show a slice of the tomogram behind the "
                                                                                 "structures, like a background: every "
                                                                                 "structure stays in front of it, from any angle")
        self.axis = QtW.QComboBox()
        for a in ("z", "x", "y"):
            self.axis.addItem(a.upper(), a)
        self.axis.setToolTip("The slice along Z (the tomogram's own slices), X or Y")
        self.k = QtW.QSpinBox(); self.k.setPrefix("slice "); self.k.setToolTip("Which slice is shown behind")
        self.more = QtW.QPushButton("Settings..."); self.more.setToolTip("Format, size, resolution, background and folder "
                                                                        "of the pictures")
        self.more.clicked.connect(photo.ask)
        self.keep = QtW.QCheckBox("Keep this view for the movie")
        self.keep.setToolTip("Ticked: the view you turn to stays in the movie when you leave photo mode. Unticked: the "
                             "movie's camera is put back as it was")
        self.done = QtW.QPushButton("Done"); self.done.setToolTip("Leave photo mode (Esc)"); self.done.clicked.connect(photo.leave)
        for x in (self.shutter, self.slice_cb, self.axis, self.k, self.more, self.keep, self.done):
            lay.addWidget(x)
        self.slice_cb.toggled.connect(lambda _on: self.changed()); self.axis.activated.connect(lambda _i: self.changed(axis=True))
        self.k.valueChanged.connect(lambda _v: self.changed())
        w.prev.installEventFilter(self); self.hide()

    def sync(self):
        """Slice controls from the photo's slice (ranges from the data)."""
        sl = self.photo.slice; ds = self.photo.win.st.ds
        for x in (self.slice_cb, self.axis, self.k):
            x.blockSignals(True)
        self.slice_cb.setChecked(sl is not None)
        a = (sl or {}).get("axis", self.axis.currentData() or "z"); self.axis.setCurrentIndex(max(0, self.axis.findData(a)))
        if ds is not None:
            nz, ny, nx = ds.shape; self.k.setRange(1, {"z": nz, "x": nx, "y": ny}[a])
        self.k.setValue(int((sl or {}).get("k", self.k.value() - 1)) + 1)
        for x in (self.slice_cb, self.axis, self.k):
            x.blockSignals(False)
        self.axis.setEnabled(sl is not None); self.k.setEnabled(sl is not None)

    def changed(self, axis=False):
        ds = self.photo.win.st.ds
        if not self.slice_cb.isChecked() or ds is None:
            self.photo.slice = None
        else:
            a = self.axis.currentData(); nz, ny, nx = ds.shape; n = {"z": nz, "x": nx, "y": ny}[a]
            k = n // 2 if axis or self.photo.slice is None and self.k.value() <= 1 else self.k.value() - 1
            self.photo.slice = {"axis": a, "k": int(min(n - 1, max(0, k)))}
        self.sync(); self.photo.win.schedule(0)

    def place(self):
        p = self.parentWidget(); self.adjustSize()
        w = min(p.width() - 16, max(self.sizeHint().width(), 300)); self.resize(w, self.heightForWidth(w) if self.hasHeightForWidth() else self.sizeHint().height())
        self.move((p.width() - self.width()) // 2, max(4, p.height() - self.height() - ABOVE_MESSAGES)); self.raise_()

    def eventFilter(self, obj, e):
        if e.type() == QtC.QEvent.Resize and self.isVisible():
            self.place()
        return False


class Photo:
    """Photo mode of the window (win.photo)."""

    def __init__(self, win):
        self.win = win; self.on = False; self.slice = None; self.bar = None; self._views = self._before = None; self._shown = []
        self._ds = None

    # ---- in and out
    def enter(self):
        w = self.win
        if self.on:
            return
        if gui_still.not_now(w):
            self._sync_act(); return
        if w.spec is None or w.st.ren is None or not w.st.can_show:
            w.say("Load data first: photo mode takes pictures of the preview.", "err"); self._sync_act(); return
        if w.gen is not None:
            w.say("A movie is being made: take pictures when it is finished.", "err"); self._sync_act(); return
        w.clicks.end()
        w.editor.record_pending(); h = w.editor.history
        self._before = (copy.deepcopy(w.spec), h, list(h.states), h.pos)  # (put back whole: photos leave no Undo steps)
        self._views, self._ds = self.views(), w.st.ds
        helpers = [w.prev.help_btn, *w.stage_btns.values()]  # (review: only what goes into the picture,
        # the view cube and this bar stay over it; the cut outlines are left out by gui_cuts.paint_frames)
        self._shown = [(x, x.isVisible()) for x in (w.steps.rail, w.steps.panel, w.inspector, w.timeline, w.app_bar, w.toolbar, w.drawbar, *helpers)]
        for x, _ in self._shown:
            x.setVisible(False)
        w.prev.note.setVisible(False)  # (its text may change meanwhile: Preview.set_note)
        if self.bar is None:
            self.bar = PhotoBar(self)
        self.on = True; self.bar.keep.setChecked(False); self.bar.sync(); self.bar.show(); self.bar.place()
        self._sync_act(); w.schedule(0)
        w.say("Photo mode: turn and zoom, then press Space (or Take picture). Esc leaves.", "ok")

    def leave(self):
        w = self.win
        if not self.on:
            return
        self.on = False; self.bar.hide()
        for x, vis in self._shown:
            x.setVisible(vis)
        w.prev.set_note(w.prev.note.text())
        self._shown = []; w._sync_stage_bars()
        w.inspector.sync()
        same = w.spec is not None and w.st.ds is self._ds  # (a project opened meanwhile: its own camera stays)
        if same and not self.bar.keep.isChecked() and self._views is not None and self.views() != self._views:
            self.put_back(self._views); w.say("Left photo mode. The movie's camera is as it was.", "ok")
        else:
            w.say("Left photo mode.", "ok")
        self._views = self._before = None; self._sync_act(); w.schedule(0)

    def toggle(self, on):
        if on:
            from .gui_annotations import end_label
            end_label(self.win)
        self.enter() if on else self.leave()

    def _sync_act(self):
        a = getattr(self.win, "photo_act", None)
        if a is not None:
            a.blockSignals(True); a.setChecked(self.on); a.blockSignals(False)
        b = getattr(getattr(self.win, "app_bar", None), "photo", None)
        if b is not None:
            b.blockSignals(True); b.setChecked(self.on); b.blockSignals(False)

    # ---- the movie's camera
    def views(self):
        sp = self.win.spec
        return copy.deepcopy((sp.get("view"), {p["id"]: {k: p[k] for k in VIEW_KEYS if k in p} for p in sp.get("shots") or []}))

    def put_back(self, saved):
        w = self.win; main, parts = saved; w.spec["view"] = copy.deepcopy(main)
        for p in w.spec.get("shots") or []:
            if p["id"] in parts:  # (a close-up's own angle and zoom, a step's camera too)
                for k in VIEW_KEYS:
                    if k in parts[p["id"]]:
                        p[k] = copy.deepcopy(parts[p["id"]][k])
                    else:
                        p.pop(k, None)
        w._view_hold = None; spec0, h, states, pos = self._before or (None, None, None, None)
        if h is w.editor.history and w.spec == spec0:  # 2026-12-23: nothing else changed: the Undo steps as they were
            w.editor.hist_timer.stop(); h.states, h.pos = states, pos
            w.build_controls(); w.editor.refresh_buttons(); w.project.refresh()
        else:
            w.editor.commit()

    # ---- pictures
    def state(self, s):
        """The frame state shown and saved in photo mode (the slice behind)."""
        return with_slice(s, self.slice, self.win.st.ds.shape) if self.on and self.slice and self.win.st.ds is not None else s

    def ask(self):
        got = ask_settings(self.win, settings(self.win))
        if got is not None:
            store(self.win, got)

    def take(self):
        """Save the picture shown now. Returns its path, or None (the reason is shown)."""
        from .common import UserError
        w = self.win
        if self.on and gui_still.not_now(w):
            return None
        if not self.on or w.spec is None or w.st.ren is None:
            return None
        s = settings(w); ext = s["fmt"] if s["fmt"] in [v for _, v in gui_still.FORMATS] else "png"
        want = gui_still.SIZES[int(s["size"])][1]
        want = (int(s["width"]), None) if want == "custom" else want
        folder = s["folder"] or default_folder(w)
        name = gui_still.picture_name(w)
        spec = w.spec_for(); state, dspec = w.screen_state(spec); state = with_arrows(state, dspec)
        size = gui_still.picture_size(w, spec, want); ren = w.st.ren
        try:
            os.makedirs(folder, exist_ok=True); path = next_path(folder, name, ext)
            ren.reset_frame_state(); old = ren.text_ref_h; ren.text_ref_h = None
            try:
                img = ren.draw(state, dspec, size, aa=gui_still.smoothing(size), transparent=bool(s["transparent"]))
            finally:
                ren.text_ref_h = old; ren.reset_frame_state()
            gui_still.write(img, path, ext, bool(s["transparent"]), int(s["dpi"]))
        except OSError as exc:
            w.say(f"The picture could not be saved: {exc.strerror or exc}", "err"); return None
        except UserError as exc:
            w.say(str(exc), "err"); return None
        finally:
            w.schedule()
        w.say(f"Saved {os.path.basename(path)} ({size[0]} × {size[1]}) in {folder}", "ok")
        return path

    def key(self, e):
        """Space takes a picture, Esc leaves (when no click mode is on). True when the key was used."""
        if not self.on:
            return False
        if e.key() == QtC.Qt.Key_Space:
            self.take(); return True
        if e.key() == QtC.Qt.Key_Escape and self.win.clicks.mode is None:
            self.leave(); return True
        return False
