"""The Data step of the desktop window: which tomogram to show, and which segmentations.

3.7 (PLAN-3.7 phase 3.1, design guide-3-controls "Step 1: Data"): the left panel adds and chooses (one Add files
button with a menu, a radio button per tomogram, a tick per segmentation); the inspector adjusts. With no file
selected it shows the settings of the data (Scale, Orientation, Size, Keep only a part: assembled by the window from
`flip_w`, `size_w` and its own rows); a clicked file shows its own page (`file_box`: Rename, Use as ..., Remove)."""
import os

from PySide6 import QtCore as QtC, QtWidgets as QtW

from .gui_theme import DIM
VOLUMES = ("Volumes (*.mrc *.MRC *.rec *.map *.mrcs *.st *.tif *.tiff *.TIF *.TIFF);;All files (*)")
SEGMENTATIONS = ("Segmentations (*.ORSSession *.orssession *.mrc *.MRC *.rec *.map *.mrcs *.tif *.tiff *.TIF *.TIFF);;"
                 "All files (*)")
ANY = ("Tomograms and segmentations (*.ORSSession *.orssession *.mrc *.MRC *.rec *.map *.mrcs *.st *.tif *.tiff *.TIF "
       "*.TIFF);;All files (*)")
KINDS = {"file": "Tomogram file", "session": "Dragonfly session", "dragonfly": "Dragonfly session",
         "labels": "Segmentation (label volume)", "scores": "Segmentation (easymode / Ais scores)"}


def clear_layout(lay):
    """Remove every row of a layout at once. Each widget is stored before setParent(None): afterwards item.widget() is None.
    Hidden first (2026-12-23): a row added a moment ago is shown by Qt a little later, and without its page it opened as a
    window of its own, which took the focus away (+ Add text closed before anything was typed)."""
    while lay.count():
        item = lay.takeAt(0); w = item.widget(); sub = item.layout()
        if w is not None:
            w.hide(); w.setParent(None); w.deleteLater()
        elif sub is not None:
            clear_layout(sub)


def dim(text, wrap=True, indent=0):
    lab = QtW.QLabel(text); lab.setStyleSheet(DIM); lab.setWordWrap(wrap)
    if indent:
        lab.setContentsMargins(indent, 0, 0, 0)
    return lab


class FileRow(QtW.QWidget):
    """One file in the lists: a click selects it (its settings open on the right)."""
    clicked = QtC.Signal(); renamed = QtC.Signal()  # (renamed: a double-click, to type a new name)

    def __init__(self, key):
        super().__init__(); self.key = key; self._twice = False; self.setAttribute(QtC.Qt.WA_StyledBackground)  # (3.7: the selected row's colour)
        self.setAutoFillBackground(False); self.setCursor(QtC.Qt.PointingHandCursor)
        self.setToolTip("Click to see this file's settings on the right of the picture")

    def mark(self, on):
        """Selected: the design's secondary-container, with round corners (style sheet: [selected="true"])."""
        if bool(self.property("selected")) != bool(on):
            from .gui_theme import restyle
            self.setProperty("selected", bool(on)); restyle(self)
        self.setAutoFillBackground(bool(on))

    def mouseReleaseEvent(self, e):
        if e.button() == QtC.Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            (self.renamed if self._twice else self.clicked).emit()  # (its second release closed what the first click opened)
        self._twice = False; super().mouseReleaseEvent(e)

    def mousePressEvent(self, e):
        self._twice = False; super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        self._twice = e.button() == QtC.Qt.LeftButton; e.accept()


class DataPanel(QtW.QWidget):
    """Lists the tomogram choices (one can be used) and the segmentation sources (any number can be switched on).

    It changes what is loaded only through Studio.add_files, set_tomogram_source, set_segmentation_enabled and
    remove_source, each run by `run(fn, message)` in the window's worker thread (fn takes the log function).
    `on_select(key or None, chosen=True)` is called when a file is clicked (chosen=False: the list was made again) (the window shows its page in the inspector)."""

    def __init__(self, studio, run, settings, on_demo, on_start_over=None, names=None):
        super().__init__()
        self.st, self.run, self.settings = studio, run, settings
        self.names = names  # display names the user gave (get(key) / set(key, name or None)), stored in the project
        self.info = None; self.busy = False; self.selected = None; self.on_select = None
        self._files = {}; self._rows = {}
        lay = QtW.QVBoxLayout(self)
        # Add files: a split button (the design's SplitButton: two buttons 2 px apart, the second opens the menu)
        row = QtW.QHBoxLayout(); row.setSpacing(2)
        self.add_btn = QtW.QPushButton("Add files...")
        self.add_btn.setToolTip("Open tomograms and segmentations; TomoReveal sees which is which. You can also drop "
                                "files anywhere on the window.")
        self.add_btn.clicked.connect(lambda _=False: self.add_files())
        self.add_menu_btn = QtW.QPushButton(""); self.add_menu_btn.setFixedWidth(36)
        from .gui_icons import set_icon
        set_icon(self.add_menu_btn, "expand_more", 18)
        self.add_menu_btn.setToolTip("More ways to add: a file used as the tomogram, a file used as a segmentation, "
                                     "or the demo data"); self.add_menu_btn.setAccessibleName("More ways to add files")
        self.add_menu = QtW.QMenu(self)
        self.act_tomo = self.add_menu.addAction("Add tomogram...", lambda: self.add_tomogram())
        self.act_seg = self.add_menu.addAction("Add segmentation...", lambda: self.add_segmentation())
        self.add_menu.addSeparator(); self.act_demo = self.add_menu.addAction("Try demo data", on_demo)
        self.act_tomo.setToolTip("The file is always used as a tomogram, even if it looks like a segmentation")
        self.act_seg.setToolTip("A Dragonfly .ORSSession, a label volume, or easymode / Ais files (name__feature.mrc)")
        self.act_demo.setToolTip("Load a small made-up tomogram to try the program"); self.add_menu.setToolTipsVisible(True)
        self.add_menu_btn.clicked.connect(lambda _=False: self.add_menu.exec(
            self.add_btn.mapToGlobal(QtC.QPoint(0, self.add_btn.height()))))
        row.addWidget(self.add_btn); row.addWidget(self.add_menu_btn); row.addStretch(1); lay.addLayout(row)
        self.demo_btn = QtW.QPushButton("Try demo data"); self.demo_btn.setToolTip("Load a small made-up tomogram to try the program")
        self.demo_btn.clicked.connect(on_demo)
        row = QtW.QHBoxLayout(); row.addWidget(self.demo_btn); row.addStretch(1); lay.addLayout(row)
        self.progress = dim(""); self.progress.setVisible(False); lay.addWidget(self.progress)
        self.empty_lbl = dim("Nothing loaded yet. Add a tomogram, a segmentation, or both; or drop files on the window. "
                             "A Dragonfly session alone is enough: its stored image is used as the tomogram.")
        lay.addWidget(self.empty_lbl)

        self.tomo_head = QtW.QLabel("<b>Tomogram</b>"); lay.addWidget(self.tomo_head)
        self.tomo_shared = dim("", wrap=False); self.tomo_shared.setContentsMargins(8, 0, 0, 0); lay.addWidget(self.tomo_shared)
        self.tomo_w = QtW.QWidget(); self.tomo_lay = QtW.QVBoxLayout(self.tomo_w); self.tomo_lay.setContentsMargins(4, 0, 0, 0)
        self.tomo_lay.setSpacing(0); lay.addWidget(self.tomo_w)
        self.tomo_group = QtW.QButtonGroup(self); self.tomo_group.setExclusive(True)
        self.dims_lbl = dim(""); self.dims_lbl.setContentsMargins(8, 0, 0, 0); lay.addWidget(self.dims_lbl)
        self.match_lbl = dim(""); self.match_lbl.setContentsMargins(8, 0, 0, 0); lay.addWidget(self.match_lbl)

        self.seg_head = QtW.QLabel("<b>Segmentation</b>"); lay.addWidget(self.seg_head)
        self.seg_shared = dim("", wrap=False); self.seg_shared.setContentsMargins(8, 0, 0, 0); lay.addWidget(self.seg_shared)
        self.seg_w = QtW.QWidget(); self.seg_lay = QtW.QVBoxLayout(self.seg_w); self.seg_lay.setContentsMargins(4, 0, 0, 0)
        lay.addWidget(self.seg_w)
        self.models_slot = QtW.QVBoxLayout(); self.models_slot.setContentsMargins(0, 0, 0, 0); lay.addLayout(self.models_slot)  # PLAN-3.7 14
        self.hint = dim("Click a file to rename it, use it as the other kind, or remove it (on the right of the picture).")
        lay.addWidget(self.hint)
        lay.addStretch(1)

        # ---- the inspector: settings of the data (the window puts these in sections) ----
        self.flip_w = QtW.QWidget(); fl = QtW.QHBoxLayout(self.flip_w); fl.setContentsMargins(0, 0, 0, 0)
        fl.addWidget(QtW.QLabel("Flip"))
        self.flip_cb = {}
        for a, tip in (("x", "left and right"), ("y", "front and back"), ("z", "top and bottom: the slices in the other order")):
            cb = QtW.QCheckBox(a.upper()); cb.setToolTip(f"Show the tomogram and the segmentation flipped in {a.upper()} ({tip}), for "
                                                         "example when it looks mirrored compared with another program. "
                                                         "Your files are not changed. Arrows, frames and close-ups move along. "
                                                         "Models keep their hand: they no longer fit a mirrored volume.")
            cb.clicked.connect(lambda _=False: self.flip_changed()); fl.addWidget(cb); self.flip_cb[a] = cb
        fl.addStretch(1)
        self.size_w = QtW.QWidget(); sv = QtW.QVBoxLayout(self.size_w); sv.setContentsMargins(0, 0, 0, 0)
        sl = QtW.QHBoxLayout(); sl.addWidget(QtW.QLabel("Open at")); sv.addLayout(sl)
        self.bin_cb = QtW.QComboBox()
        for t, b in (("full size", 1), ("half size", 2), ("a quarter of the size", 4)):
            self.bin_cb.addItem(t, b)
        self.bin_cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.bin_cb.setToolTip("Open smaller: show the tomogram and the segmentation at half or a quarter of their size in "
                               "each direction (the tomogram is averaged). Everything is then about 8 or 64 times lighter "
                               "and faster; fine details are lost. Your files are not changed; arrows, frames, slice numbers "
                               "and close-ups move along.")
        self.bin_cb.activated.connect(lambda j: self.bin_changed(self.bin_cb.itemData(j))); sl.addWidget(self.bin_cb, 1)
        self.size_lbl = dim(""); sv.addWidget(self.size_lbl)
        self.cubes_cb = QtW.QCheckBox("Treat the voxels as cubes")  # 24 Dec 2026
        self.cubes_cb.setToolTip("For a file that gives a wrong voxel size in one direction: its voxels are drawn the same size in "
                                 "every direction. Switched off, the volume is drawn out to the shape the file describes. Your "
                                 "files are not changed; arrows, cuts, slice numbers and camera points move along.")
        self.cubes_cb.clicked.connect(self.cubes_changed)
        sv.addWidget(self.cubes_cb); self.shape_lbl = dim(""); sv.addWidget(self.shape_lbl)
        self.big_note = dim(""); sv.addWidget(self.big_note); self.big_note.setVisible(False)

        # ---- the inspector: one file ----
        self.file_box = QtW.QWidget(); fv = QtW.QVBoxLayout(self.file_box); fv.setContentsMargins(0, 0, 0, 0)
        self.file_path = dim(""); self.file_path.setTextInteractionFlags(QtC.Qt.TextSelectableByMouse); fv.addWidget(self.file_path)
        self.file_grid = dim(""); fv.addWidget(self.file_grid)
        self.rename_btn = QtW.QPushButton("Rename...")
        self.rename_btn.setToolTip("Give this file a shorter name in TomoReveal (the file on disk is not renamed)")
        self.rename_btn.clicked.connect(lambda _=False: self.selected and self.rename(self.selected))
        self.unname_btn = QtW.QPushButton("Use the file's name")
        self.unname_btn.setToolTip("Show the file's own name again instead of the one you gave it")
        self.unname_btn.clicked.connect(lambda _=False: self.selected and self.set_name(self.selected, None))
        self.swap_btn = QtW.QPushButton("")
        self.swap_btn.clicked.connect(lambda _=False: self._swap(self.selected))
        self.remove_btn = QtW.QPushButton("Remove...")
        self.remove_btn.setToolTip("Unload this file after asking (your file on disk is not touched)")
        self.remove_btn.clicked.connect(lambda _=False: self.ask_and_remove(self.selected))
        for b in (self.rename_btn, self.unname_btn, self.swap_btn, self.remove_btn):
            r = QtW.QHBoxLayout(); r.addWidget(b); r.addStretch(1); fv.addLayout(r)
        self.refresh(studio.info())

    # ---- actions ----
    def _ask(self, title, filt):
        start = self.settings.value("lastdir", "") or os.path.expanduser("~")
        paths, _ = QtW.QFileDialog.getOpenFileNames(self, title, start, filt)
        if paths:
            self.settings.setValue("lastdir", os.path.dirname(paths[0]))
        return paths

    def add_files(self, paths=None):
        """Any files: the Studio sees which is a tomogram and which a segmentation (as when they are dropped)."""
        paths = paths or self._ask("Add files", ANY)
        if paths:
            self.run(lambda log: self.st.add_files(paths, log=log, make_renderer=False))

    def add_tomogram(self, paths=None):
        paths = paths or self._ask("Add a tomogram", VOLUMES)
        if paths:
            self.run(lambda log: self.st.add_files(paths, as_tomogram=paths, log=log, make_renderer=False))

    def add_segmentation(self, paths=None):
        paths = paths or self._ask("Add a segmentation", SEGMENTATIONS)
        if paths:
            self.run(lambda log: self.st.add_files(paths, as_segmentation=paths, log=log, make_renderer=False))

    def bin_changed(self, b):
        w = self.window()
        if hasattr(w, "bin_volume"):
            w.bin_volume(int(b))
        else:
            self.run(lambda log: self.st.set_bin(int(b), log=log, make_renderer=False), "Changing the size ...")

    def cubes_changed(self, on):
        w = self.window()
        if hasattr(w, "reshape_volume"):
            w.reshape_volume(bool(on))
        else:
            self.run(lambda log: self.st.set_as_stored(on, log=log, make_renderer=False), "Changing the shape of the voxels ...")

    def flip_changed(self):
        axes = tuple(a for a, cb in self.flip_cb.items() if cb.isChecked())
        w = self.window()
        if hasattr(w, "flip_volume"):
            w.flip_volume(axes)
        else:
            self.run(lambda log: self.st.set_flip(axes, log=log, make_renderer=False), "Flipping the volume ...")

    def choose_tomogram(self, key):
        if self.info is None or key == self.info.get("tomogram"):
            return
        self.run(lambda log: self.st.set_tomogram_source(key, log=log, make_renderer=False), "Changing the tomogram ...")

    def switch(self, key, on):
        self.run(lambda log: self.st.set_segmentation_enabled(key, on, log=log, make_renderer=False),
                 "Reading the segmentation and building 3D surfaces ..." if on else "Updating ...")

    def remove(self, key):
        if key == self.selected:
            self.select(None)
        self.run(lambda log: self.st.remove_source(key, log=log, make_renderer=False), "Updating ...")

    def ask_remove(self, name):
        """Remove asks first (design guide-3: "Remove asks first"). Tests replace this."""
        box = QtW.QMessageBox(self); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Question)
        box.setText(f"Remove {name} from TomoReveal?")
        box.setInformativeText("Your file on disk is not touched. Structures, close-ups and arrows that use it lose it; "
                               "Undo does not bring the file back, but you can add it again.")
        yes = box.addButton("Remove", QtW.QMessageBox.AcceptRole); box.addButton("Cancel", QtW.QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is yes

    def ask_and_remove(self, key):
        f = self._files.get(key)
        if f and f["removable"] and self.ask_remove(f["name"]):
            self.remove(key)

    @staticmethod
    def _kind(key):
        return key.split(":", 1)[0] if key and ":" in key else ""

    def _swap(self, key):
        """Use a tomogram file as a segmentation, or a segmentation file as the tomogram."""
        f = self._files.get(key)
        if not f or not f["swap"]:
            return
        (self.add_segmentation if self._kind(key) == "file" else self.add_tomogram)([f["path"]])

    def _menu(self, widget, key, rename_key=None):
        """Right-click on a file: the same actions as its page on the right (rename, use as the other kind, remove)."""
        if ":" not in key:
            return
        widget.setContextMenuPolicy(QtC.Qt.CustomContextMenu)
        rk = rename_key or key

        def show(pos):
            f = self._files.get(key) or {}
            m = QtW.QMenu(widget)
            if self.names is not None and self.names.available():
                m.addAction("Rename...", lambda: self.rename(rk))
                if self.names.get(rk):
                    m.addAction("Use the file's name", lambda: self.set_name(rk, None))
                m.addSeparator()
            if f.get("swap"):
                m.addAction(f["swap"], lambda: self._swap(key))
            if f.get("removable"):
                m.addAction("Remove...", lambda: self.ask_and_remove(key))
            from .gui_widgets import run_menu
            run_menu(m, widget.mapToGlobal(pos))
        widget.customContextMenuRequested.connect(show)

    def rename(self, key):
        cur = self.names.get(key) or ""
        text, ok = QtW.QInputDialog.getText(self, "Rename", "Name shown in TomoReveal (the file on disk is not renamed):", text=cur)
        if ok:
            self.set_name(key, text.strip() or None)

    def set_name(self, key, name):
        self.names.set(key, name); self.refresh(self.info)

    def _shown(self, key, short):
        """The user's name for a file, or its short name."""
        own = self.names.get(key) if self.names is not None else None
        return own or short

    @staticmethod
    def _elide(widget, text, width=300):
        return widget.fontMetrics().elidedText(text, QtC.Qt.ElideMiddle, width)

    def _shared(self, label, prefix, suffix):
        txt = (prefix + "…" + suffix) if (prefix or suffix) else ""
        label.setText(self._elide(label, "all start with: " + txt, 300) if txt else ""); label.setVisible(bool(txt))
        label.setToolTip(f"The part shared by every name below: {prefix} … {suffix}" if txt else "")

    # ---- selection ----
    def select(self, key):
        """Click on a file: select it (its page opens on the right); a second click puts it away."""
        key = key if key in self._files else None
        if key == self.selected:
            return
        self.selected = key
        for k, r in self._rows.items():
            r.mark(k == key)
        self.fill_file()
        if self.on_select is not None:
            self.on_select(key)

    def _row_clicked(self, key):
        self.select(None if key == self.selected else key)

    def fill_file(self):
        f = self._files.get(self.selected)
        if not f:
            return
        self.file_path.setText(f["path"]); self.file_grid.setText(f["detail"]); self.file_grid.setVisible(bool(f["detail"]))
        named = self.names is not None and self.names.available()
        self.rename_btn.setVisible(named); self.unname_btn.setVisible(bool(named and self.names.get(self.selected)))
        self.swap_btn.setText(f["swap"] or ""); self.swap_btn.setVisible(bool(f["swap"]))
        self.swap_btn.setToolTip("Unload it as a tomogram and add it as a segmentation" if self._kind(self.selected) == "file"
                                 else "Add this file as a tomogram (for example a volume that was taken for a segmentation)")
        self.remove_btn.setVisible(f["removable"])
        self.remove_btn.setToolTip("Unload this file after asking (your file on disk is not touched)" if f["removable"] else "")

    def file_title(self):
        """(heading, line under it) of the selected file's page."""
        f = self._files.get(self.selected)
        return (f["name"], f["kind"]) if f else ("", "")

    # ---- state ----
    def set_busy(self, flag, msg=""):
        self.busy = flag
        for w in (self.add_btn, self.add_menu_btn, self.demo_btn, self.tomo_w, self.seg_w, self.file_box):
            w.setEnabled(not flag)
        self.progress.setText(msg or ""); self.progress.setVisible(bool(flag and msg))

    def log(self, msg):
        if self.busy:
            self.progress.setText(msg); self.progress.setVisible(True)

    def _file(self, key, name, path, detail="", kind=None):
        k = self._kind(key)
        removable = k not in ("dragonfly",) and not (k == "session" and path and key.count(":") > 1 and key.rsplit(":", 1)[1].isdigit())
        swap = "Use as segmentation" if k == "file" else ("Use as tomogram" if k in ("labels", "scores") else None)
        self._files[key] = dict(name=name, path=path or "", detail=detail, kind=kind or KINDS.get(k, ""),
                                removable=bool(removable), swap=swap)

    def refresh(self, info):
        self.info = info; self._files = {}; self._rows = {}
        choices = info.get("tomogram_choices", []); sources = info.get("segmentation_sources", [])
        loaded = len(choices) > 1 or bool(sources)
        self.empty_lbl.setVisible(not loaded); self.hint.setVisible(loaded); self.demo_btn.setVisible(not loaded)
        # tomogram: radio buttons, only one can be used
        clear_layout(self.tomo_lay)
        for b in self.tomo_group.buttons():
            self.tomo_group.removeButton(b)
        self.tomo_head.setVisible(loaded); self.tomo_w.setVisible(loaded)
        from .names import short_names
        real = [c for c in choices if c["key"]]
        pre, suf, shorts = short_names([c.get("name") or c["label"] for c in real])
        short = {c["key"]: sh for c, sh in zip(real, shorts)}
        self._shared(self.tomo_shared, pre, suf); self.tomo_shared.setVisible(bool(loaded and (pre or suf)))
        for c in (choices if loaded else []):
            key = c["key"]
            row = FileRow(key) if key else QtW.QWidget(); rl = QtW.QHBoxLayout(row); rl.setContentsMargins(4, 2, 4, 2)
            name = self._shown(key, short[key]) if key else "None"
            text = "None" if not key else f"{name}  ({c.get('where', '')})"
            rb = QtW.QRadioButton(self._elide(self, text)); rb.setChecked(key == info.get("tomogram"))
            tip = "Show no tomogram" if not key else f"{c.get('name', c['label'])}\n{c.get('path', '')}\nClick the name to see its settings on the right"
            grid = " × ".join(map(str, c["grid"])) + " voxels" if c.get("grid") else ""
            if grid:
                tip += "\n" + grid
            rb.setToolTip(tip)
            rb.clicked.connect(lambda _=False, key=key: self.choose_tomogram(key))
            self.tomo_group.addButton(rb); rl.addWidget(rb, 1)
            if key:
                self._file(key, name, c.get("path", ""), grid + (f" · {c['where']}" if c.get("where") else ""))
                row.clicked.connect(lambda key=key: self._row_clicked(key)); self._rows[key] = row
                rb.clicked.connect(lambda _=False, key=key: self.select(key))
                self._menu(row, key)
            self.tomo_lay.addWidget(row)
        dims = info.get("dims")
        txt = ""
        if dims and info.get("has_tomogram"):
            txt = " × ".join(map(str, dims)) + " voxels" + (f" · {info['voxel'] / 10:.2f} nm per voxel" if info.get("voxel") else "")
        elif dims:
            txt = "No tomogram shown. The segmentation is drawn on its own (" + " × ".join(map(str, dims)) + " voxels)."
        self.match_lbl.setText(info.get("match_note") or ""); self.match_lbl.setVisible(bool(info.get("match_note")))
        self.flip_w.setVisible(bool(dims) and loaded)
        for a, cb in self.flip_cb.items():
            cb.blockSignals(True); cb.setChecked(a in (info.get("flip") or ())); cb.blockSignals(False)
        b = int(info.get("bin") or 1)
        self.bin_cb.blockSignals(True); self.bin_cb.setCurrentIndex(max(0, self.bin_cb.findData(b))); self.bin_cb.blockSignals(False)
        self.cubes_cb.blockSignals(True); self.cubes_cb.setChecked(bool(info.get("as_stored"))); self.cubes_cb.blockSignals(False)
        self.cubes_cb.setVisible(bool(info.get("unequal")))
        self.shape_lbl.setText(info.get("shape_note") or ""); self.shape_lbl.setVisible(bool(info.get("shape_note")))
        if dims and b > 1:
            txt += f" (shown at 1/{b} size)"
        self.dims_lbl.setText(txt); self.dims_lbl.setVisible(bool(txt) and loaded)
        self.size_lbl.setText(("Now " + " × ".join(map(str, dims)) + " voxels.") if dims else ""); self.size_lbl.setVisible(bool(dims))
        n = (dims[0] * dims[1] * dims[2] * b ** 3) if dims else 0  # 3.6: suggest a smaller size for large volumes
        big = b == 1 and n > 300e6 and loaded
        self.big_note.setText("This volume is large. Half size makes loading, surfaces and drawing about 8 times "
                              "faster; choose full size again for the final movie if fine details matter.")
        self.big_note.setVisible(big)
        # segmentation: tick boxes grouped by file
        clear_layout(self.seg_lay)
        self.seg_head.setVisible(bool(sources)); self.seg_w.setVisible(bool(sources))
        hidden = {s["key"]: s for s in info.get("sessions", [])}
        groups = []
        for s in sources:
            gkey = s["session"] or s["key"]
            if not groups or groups[-1][0] != gkey:
                groups.append((gkey, []))
            groups[-1][1].append(s)
        gpre, gsuf, gshort = short_names([items[0]["group"] for _, items in groups])
        self._shared(self.seg_shared, gpre, gsuf); self.seg_shared.setVisible(bool(sources and (gpre or gsuf)))
        for (gkey, items), gname in zip(groups, gshort):
            head = FileRow(gkey); hl = QtW.QHBoxLayout(head); hl.setContentsMargins(4, 6, 4, 2)
            kind = " (easymode)" if items[0]["kind"] == "scores" else ""
            name = self._shown(gkey, gname)
            glab = QtW.QLabel(self._elide(self, name + kind, 300)); hl.addWidget(glab, 1)
            head.setToolTip(f"{items[0]['group']}\n{items[0].get('path', '')}\nClick to rename it, use it as a tomogram or remove it")
            n_all = sum(s["count"] for s in items)
            self._file(gkey, name, items[0].get("path", ""), f"{n_all} structure{'s' if n_all != 1 else ''}",
                       KINDS["dragonfly"] if items[0]["kind"] == "dragonfly" else None)
            head.clicked.connect(lambda key=gkey: self._row_clicked(key)); self._rows[gkey] = head
            self._menu(head, gkey); self.seg_lay.addWidget(head)
            _, _, ishort = short_names([s["label"] for s in items]) if items[0]["kind"] == "dragonfly" else ("", "", [s["label"] for s in items])
            for s, sh in zip(items, ishort):
                n = s["count"]
                text = s["label"] if s["kind"] == "scores" else f"{self._shown(s['key'], sh)} ({n} structure{'s' if n != 1 else ''})"
                if s["kind"] != "dragonfly":
                    text = ", ".join(s["names"]) if s["kind"] == "scores" else f"{n} structure{'s' if n != 1 else ''}"
                tick = QtW.QCheckBox(self._elide(self, text, 290)); tick.setChecked(bool(s["enabled"] and s["usable"])); tick.setEnabled(bool(s["usable"]))
                tick.setContentsMargins(12, 0, 0, 0)
                tick.setToolTip("\n".join(x for x in (s["label"], s["reason"] or ", ".join(s["names"]),
                                                          "Tick to show it; untick to hide it without unloading it") if x))
                tick.clicked.connect(lambda on, key=s["key"]: self.switch(key, on))
                self._menu(tick, s["key"])
                self.seg_lay.addWidget(tick)
                if not s["usable"]:
                    self.seg_lay.addWidget(dim(s["reason"], indent=34))
                elif s["kind"] != "scores" and s["names"]:
                    names = ", ".join(s["names"][:8]) + (", ..." if len(s["names"]) > 8 else "")
                    self.seg_lay.addWidget(dim(names, indent=34))
            h = hidden.get(gkey, {})
            notes = []
            if h.get("previews"):
                notes.append(f"{h['previews']} single-slice preview{'s' if h['previews'] != 1 else ''} from the Segmentation Wizard hidden")
            if h.get("undo"):
                notes.append(f"{h['undo']} undo cop{'ies' if h['undo'] != 1 else 'y'} hidden")
            if notes:
                self.seg_lay.addWidget(dim("; ".join(notes), indent=12))
        if self.selected is not None:
            if self.selected in self._files:  # still there: its row stays marked and its page up to date
                self._rows[self.selected].mark(True); self.fill_file()
                if self.on_select is not None:
                    self.on_select(self.selected, chosen=False)
            else:
                self.select(None)
        w = self.window()
        if hasattr(w, "apply_help"):
            w.apply_help()
