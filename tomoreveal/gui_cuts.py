"""Cuts in the window (PLAN-3.7 Phase 10.1): the list in the Movie step (Structures step before 2026-12-13), a cut's settings in the inspector, and
"Cuts in this part" in a part's settings. The model is cuts.py; every change is one Undo step."""
import json

from PySide6 import QtCore as QtC, QtWidgets as QtW

from . import cuts as cm
from .gui_data import clear_layout
from .parts import part_name
from .gui_theme import DIM
from .gui_widgets import flow_row

KEEP_WORDS = {
    "box": (("inside", "what is inside the box"), ("outside", "what is outside it (a hole)")),
    "plane": (("inside", "the side the plane faces"), ("outside", "the other side")),
    "slab": (("inside", "what is inside the slab"), ("outside", "what is outside it")),
    "wedge": (("outside", "everything but the wedge (cut away)"), ("inside", "only the wedge")),
}
DIRECTIONS = (("x", "across X", [1.0, 0.0, 0.0]), ("y", "across Y", [0.0, 1.0, 0.0]), ("z", "across Z", [0.0, 0.0, 1.0]))


def cut_of(win, cid):
    return cm.find(win.spec or {}, cid) if cid else None


def applies_words(win, c):
    to = c.get("applies_to", "all")
    if to == "all":
        return "everything"
    names = [("the slice" if k == "slice" else (win.spec["classes"].get(k) or {}).get("name", k)) for k in to]
    return ", ".join(names) if names else "nothing"


CLIP = "clip"  # selected_cut of the clip box (Whole movie): cut ids are 8 hex characters


def where_words(win, c):
    """Where in the movie a cut is on, in a few words."""
    ids = cm.parts_of(c)
    if ids is None:
        return "every part"
    nums = [i + 1 for i, p in enumerate(win.spec.get("shots") or []) if p.get("id") in ids]
    if not nums:
        return "no part"
    return ("part " if len(nums) == 1 else "parts ") + ", ".join(str(n) for n in nums)


def select_cut(win, cid):
    """Show a cut's settings on the right (Movie step); CLIP: the clip box."""
    win.selected_cut = cid; win._insp_last = "clip" if cid == CLIP else "cut"
    win.inspector.sync(); win.cuts_panel.sync()
    if cid != CLIP:
        win.cut_settings.fill(cid, force=True)  # (filled once shown: rows that wrap)


class CutsPanel(QtW.QWidget):
    """The Cuts list under the structures: the clip box first, then the cuts; + Add cut."""

    def __init__(self, win):
        super().__init__(); self.win = win; self._sig = None
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 8, 0, 0); v.setSpacing(2)
        head = QtW.QHBoxLayout(); head.addWidget(QtW.QLabel("<b>Cuts</b>")); head.addStretch(1)
        self.add_btn = QtW.QToolButton(); self.add_btn.setText("+ Add cut"); self.add_btn.setPopupMode(QtW.QToolButton.InstantPopup)
        self.add_btn.setToolTip("Cut some structures (or all of them) in the selected part: a box, half (one side of a "
                                "plane), a thin slab or a wedge. A box can be tilted to any angle. What is cut away is "
                                "hidden in the preview and in the movie.")
        menu = QtW.QMenu(self.add_btn); self.actions = {}
        for kind, text in cm.OFFERED:  # 2026-12-13: boxes (also as a plane or a slab, at any angle) and wedges
            self.actions[kind] = menu.addAction(text, lambda s=kind: self.add(s))
        menu.addSeparator()
        self.actions["draw"] = menu.addAction("Draw a box on the picture...", self.draw)
        self.add_btn.setMenu(menu); head.addWidget(self.add_btn); v.addLayout(head)
        self.clip_btn = self._row("✂ Whole movie (clip box)",
                                  "Keep only a box of the tomogram in every part of the movie: it cuts everything, the "
                                  "slice too, and the camera can fit it. Click to see its settings on the right.")
        self.clip_btn.clicked.connect(self.open_clip); v.addWidget(self.clip_btn)
        self.box = QtW.QWidget(); self.lay = QtW.QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 0, 0); self.lay.setSpacing(2)
        v.addWidget(self.box); self.rows = {}

    def _row(self, text, tip):
        b = ShortButton(text, tip); b.setFlat(True); b.setCheckable(True)
        b.setStyleSheet("text-align: left; padding: 3px 6px;"); return b

    def open_clip(self):
        w = self.win
        if w.steps.currentIndex() != w.STEP_MOVIE:
            w.show_step(w.STEP_MOVIE)
        select_cut(w, CLIP)

    def add(self, shape):
        w = self.win
        if w.spec is None or w.st.ds is None:
            return
        n = len(cm.cuts_of(w.spec)) + 1
        c = cm.new_cut(shape, w.st.ds.shape, name=f"Cut {n} ({dict(cm.OFFERED).get(shape, shape).split(':')[0].lower()})")
        pid = w.selected_part if w.parts_panel.part(w.selected_part) is not None else None
        if pid is not None:  # 2026-12-13: a cut is for a moment of the movie; the clip box is for all of it
            c["only_in"] = [pid]
        w.spec.setdefault("cuts", []).append(c)
        if pid is None:
            cm.on_everywhere(w.spec, c["id"])
        w.editor.commit(); select_cut(w, c["id"])
        where = f"on in {where_words(w, c)} only" if pid is not None else "on in every part (no part was selected)"
        w.say(f"Added {c['name']}, {where}. Choose what it cuts and where on the right.", "ok")

    def draw(self):
        """2026-12-13: a frame drawn on the picture becomes a box cut around what is seen inside it."""
        w = self.win
        if w.spec is None or w.st.ds is None or w.st.ren is None:
            return
        from .gui_clicks import CutRegion
        w.clicks.start(CutRegion())

    def add_box(self, box, keep="outside"):
        """A box cut over box = {x, y, z: [a, b] | None}, on in the selected part only (as add)."""
        w = self.win; n = len(cm.cuts_of(w.spec)) + 1
        c = cm.new_cut("box", w.st.ds.shape, name=f"Cut {n} (drawn)", keep=keep); c["box"] = box
        pid = w.selected_part if w.parts_panel.part(w.selected_part) is not None else None
        if pid is not None:
            c["only_in"] = [pid]
        w.spec.setdefault("cuts", []).append(c)
        if pid is None:
            cm.on_everywhere(w.spec, c["id"])
        w.editor.commit(); w.show_step(w.STEP_MOVIE); select_cut(w, c["id"])
        return c

    def sync(self):
        """Fill the list (in place: rows are made again only when the cuts themselves change)."""
        w = self.win; cs = cm.cuts_of(w.spec or {})
        sig = json.dumps([[c["id"], c.get("name"), c["shape"], c.get("applies_to"), c.get("keep"), where_words(w, c)] for c in cs]
                         + [sorted((w.spec or {}).get("classes", {}))], default=str)
        if sig != self._sig:
            self._sig = sig; clear_layout(self.lay); self.rows = {}
            for c in cs:
                b = self._row(f"✂ {c.get('name') or 'Cut'}  ·  {applies_words(w, c)}  ·  {where_words(w, c)}",
                              "Click to see this cut's settings on the right of the picture")
                b.clicked.connect(lambda _=False, cid=c["id"]: select_cut(self.win, cid))
                self.lay.addWidget(b); self.rows[c["id"]] = b
        sel = getattr(w, "selected_cut", None)
        for cid, b in self.rows.items():
            b.setChecked(cid == sel and w._insp_last == "cut")
        self.clip_btn.setChecked(sel == CLIP and w._insp_last == "clip")
        self.add_btn.setEnabled(w.spec is not None and w.st.ds is not None)


class CutSettings(QtW.QWidget):
    """The inspector page of a cut."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.cid = None; self._sig = None
        self.form = QtW.QFormLayout(self); self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setFieldGrowthPolicy(QtW.QFormLayout.AllNonFixedFieldsGrow)

    # -- changes
    def cut(self):
        return cut_of(self.win, self.cid)

    def change(self, fn, refill=False):
        c = self.cut()
        if c is None:
            return
        fn(c); self.win.schedule(0)  # (one undo step once things settle)
        self._sig = self._now(c)  # (W-05: what the boxes show now, so that Undo fills them again)
        self.win.cuts_panel.sync()
        if refill:
            QtC.QTimer.singleShot(0, self, lambda: self.fill(self.cid, force=True))

    def delete(self):
        w = self.win; c = self.cut()
        if c is None:
            return
        w.spec["cuts"] = [x for x in cm.cuts_of(w.spec) if x["id"] != c["id"]]
        for p in w.spec.get("shots") or []:  # parts that listed it
            own = p.get("cuts")
            if isinstance(own, dict) and isinstance(own.get("on"), list) and c["id"] in own["on"]:
                own["on"].remove(c["id"])
        if not w.spec["cuts"]:
            w.spec.pop("cuts")
        w.selected_cut = None; w._insp_last = "structure"; w.editor.commit(); w.inspector.sync()
        w.say(f"Deleted {c.get('name') or 'the cut'}.", None)

    def set_shape(self, shape):
        w = self.win
        def go(c):
            fresh = cm.new_cut(shape, w.st.ds.shape)
            for k in ("box", "plane", "width", "angle", "axis", "start"):
                c.pop(k, None)
            c.update({k: v for k, v in fresh.items() if k not in ("id", "name", "applies_to", "show_frame", "cap")})
        self.change(go, refill=True)

    # -- the form
    def _now(self, c):
        w = self.win
        return json.dumps([c, sorted((w.spec or {}).get("classes", {})), (w.st.ds.shape if w.st.ds is not None else None),
                           [p.get("id") for p in (w.spec or {}).get("shots") or []]], default=str)

    def fill(self, cid, force=False):
        self.cid = cid; c = self.cut(); w = self.win; sig = self._now(c)
        if not force and sig == self._sig:
            return
        self._sig = sig; clear_layout(self.form)
        if c is None or w.st.ds is None:
            return
        nz, ny, nx = w.st.ds.shape; n = {"x": nx, "y": ny, "z": nz}
        w.inspector.title("cut", f"✂ {c.get('name') or 'Cut'}", "Hides what it cuts away, in the preview and the movie. "
                          "A part can switch it off (its settings: Cuts in this part).")
        name = QtW.QLineEdit(c.get("name", "")); name.setToolTip("The cut's name, as the lists show it")
        name.textEdited.connect(lambda t: self.change(lambda c: c.__setitem__("name", t)))
        self.form.addRow("Name", name)
        shape = QtW.QComboBox(); shape.setToolTip("Box: a box; limited on one side only it cuts like a plane, thin like a "
                                                  "slab, and it can be tilted. Wedge: a slice of cake around an axis, as "
                                                  "when a model is cut open.")
        for s in cm.OFFERED_SHAPES + ((c["shape"],) if c["shape"] not in cm.OFFERED_SHAPES else ()):  # (older plane, slab)
            shape.addItem(cm.SHAPE_WORDS[s] + ("" if s in cm.OFFERED_SHAPES else " (older)"), s)
        shape.setCurrentIndex(max(0, shape.findData(c["shape"]))); shape.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        shape.activated.connect(lambda i: self.set_shape(shape.itemData(i)))
        self.form.addRow("Shape", shape)
        self._applies_rows(c)
        self._where_rows(c)
        keep = QtW.QComboBox(); keep.setToolTip("Which part stays")
        for val, text in KEEP_WORDS[c["shape"]]:
            keep.addItem(text, val)
        keep.setCurrentIndex(max(0, keep.findData(c.get("keep", "inside")))); keep.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        keep.activated.connect(lambda i: self.change(lambda c: c.__setitem__("keep", keep.itemData(i))))
        self.form.addRow("Keep", keep)
        if c["shape"] == "box":
            for a in "xyz":
                self._box_row(c, a, n[a])
            self._tilt_row(c)
        else:
            self._point_rows(c, n)
        if c["shape"] == "slab":
            wd = QtW.QDoubleSpinBox(); wd.setRange(1, 10000); wd.setDecimals(1); wd.setSuffix(" voxels"); wd.setValue(float(c.get("width", 10)))
            wd.setToolTip("How thick the slab is"); wd.valueChanged.connect(lambda v: self.change(lambda c: c.__setitem__("width", float(v))))
            self.form.addRow("Thickness", wd)
        if c["shape"] == "wedge":
            ang = QtW.QSpinBox(); ang.setRange(1, 359); ang.setSuffix("°"); ang.setValue(int(round(float(c.get("angle", 90)))))
            ang.setToolTip("How wide the wedge opens: 90° is a quarter, 45° an eighth")
            ang.valueChanged.connect(lambda v: self.change(lambda c: c.__setitem__("angle", float(v))))
            ax = QtW.QComboBox(); ax.setToolTip("The axis the wedge opens around (through its point)")
            for a in "zxy":
                ax.addItem(a.upper(), a)
            ax.setCurrentIndex(ax.findData(c.get("axis", "z"))); ax.activated.connect(lambda i: self.change(lambda c: c.__setitem__("axis", ax.itemData(i))))
            st = QtW.QSpinBox(); st.setRange(0, 359); st.setSuffix("°"); st.setValue(int(round(float(c.get("start", 0)))) % 360)
            st.setToolTip("Turns the wedge around its axis: where its first face is")
            st.valueChanged.connect(lambda v: self.change(lambda c: c.__setitem__("start", float(v))))
            self.form.addRow("Angle", flow_row(ang, QtW.QLabel("around"), ax, QtW.QLabel("turned"), st))
        faces = QtW.QComboBox()  # PLAN-3.7 10.4: the inside of what the cut opens
        faces.addItem("open (as cut)", "none"); faces.addItem("pale inside", "pale"); faces.addItem("solid", "solid")
        faces.addItem("painted, a little lighter", "painted")  # PLAN-looks 8.4 (cross-sections)
        faces.setCurrentIndex(max(0, faces.findData(c.get("cap", "none"))))
        faces.setToolTip("Open: you look into the structure and see its far wall from inside, in its own colour. Pale inside: "
                         "the inside of the opened structure is drawn in a pale tint of its colour, so the cut is easy to see. "
                         "Solid: the cut is closed with a flat face, a little darker than the structure (a hollow one "
                         "shows a ring). Painted: a flat face a little lighter than the structure, as in a painted "
                         "cross-section. Fills show on solid, pale and painted faces.")
        faces.activated.connect(lambda i: self.change(lambda c: c.__setitem__("cap", faces.itemData(i))))
        self.form.addRow("Cut faces", faces)
        frame = QtW.QCheckBox("Show its frame in the preview"); frame.setChecked(bool(c.get("show_frame", True)))
        frame.setToolTip("A thin dashed outline of the cut in the preview while you work (never in the movie)")
        frame.toggled.connect(lambda on: self.change(lambda c: c.__setitem__("show_frame", bool(on))))
        self.form.addRow("", frame)
        note = QtW.QLabel("Straight boxes that keep their inside are quick, also while they move. Tilted boxes and other "
                          "cuts are worked out once on the processor; the slice is cut by straight boxes only.")
        note.setWordWrap(True); note.setStyleSheet(DIM); self.form.addRow(note)
        rm = QtW.QPushButton("Delete this cut"); rm.setToolTip("Delete the cut (Edit ▸ Undo brings it back)")
        rm.clicked.connect(self.delete); self.form.addRow("", rm)
        QtC.QTimer.singleShot(0, self, self._relayout)

    def _relayout(self):  # rows that wrap (FlowLayout) take their height once the page has its width
        self.form.invalidate(); self.updateGeometry()
        page = self.win.inspector.pages["cut"]["page"]; page.layout().invalidate(); page.updateGeometry()

    def _applies_rows(self, c):
        w = self.win; to = c.get("applies_to", "all")
        allb = QtW.QCheckBox("Everything (all structures and the slice)"); allb.setChecked(to == "all")
        allb.setToolTip("Untick to choose the structures it cuts; the others stay whole")
        boxes = []
        for s in w.listed_structures(mesh_only=True):
            nm = (w.spec["classes"].get(s["key"]) or {}).get("name", s["name"])
            b = QtW.QCheckBox(nm); b.setProperty("key", s["key"]); b.setChecked(to != "all" and s["key"] in to)
            b.setToolTip(f"Cut {nm}"); boxes.append(b)
        sb = QtW.QCheckBox("the slice"); sb.setProperty("key", "slice"); sb.setChecked(to != "all" and "slice" in to)
        sb.setToolTip("Cut the tomogram slice too (by boxes only)"); boxes.append(sb)
        for b in boxes:
            b.setEnabled(to != "all")

        def chosen():
            if allb.isChecked():
                return "all"
            return [b.property("key") for b in boxes if b.isChecked()]
        allb.toggled.connect(lambda on: ([b.setEnabled(not on) for b in boxes], self.change(lambda c: c.__setitem__("applies_to", chosen()))))
        for b in boxes:
            b.toggled.connect(lambda _on: self.change(lambda c: c.__setitem__("applies_to", chosen())))
        self.form.addRow("Cuts", allb)
        self.form.addRow("", flow_row(*boxes))

    def _where_rows(self, c):
        """In the movie: every part, or some parts only (2026-12-13; `only_in`)."""
        w = self.win; ids = cm.parts_of(c); shots = w.spec.get("shots") or []
        every = QtW.QCheckBox("Every part (the whole movie)"); every.setChecked(ids is None)
        every.setToolTip("Untick to choose the parts it is on in; in the other parts the structures stay whole. "
                         "For the whole movie, the clip box (Whole movie) does the same for everything.")
        boxes = []
        for i, p in enumerate(shots):
            b = QtW.QCheckBox(str(i + 1)); b.setProperty("pid", p["id"]); b.setChecked(ids is not None and p["id"] in ids)
            b.setToolTip(f"Part {i + 1}: {part_name(p, w.spec, w.st.ds)}"); b.setEnabled(ids is not None); boxes.append(b)

        def chosen(c):
            if every.isChecked():
                c.pop("only_in", None); cm.on_everywhere(w.spec, c["id"])
            else:
                c["only_in"] = [b.property("pid") for b in boxes if b.isChecked()]
        every.toggled.connect(lambda on: ([b.setEnabled(not on) for b in boxes], self.change(chosen)))
        for b in boxes:
            b.toggled.connect(lambda _on: self.change(chosen))
        self.form.addRow("In the movie", every)
        if boxes:
            self.form.addRow("", flow_row(QtW.QLabel("parts"), *boxes))

    def _tilt_row(self, c):
        """A box tilted to any angle (2026-12-13): planes and slabs at an angle are boxes limited on one side or thin."""
        tt = cm.box_turn(c) or (0.0, 0.0)
        tilt = QtW.QSpinBox(); tilt.setRange(-90, 90); tilt.setSuffix("°"); tilt.setValue(int(round(tt[0])))
        tilt.setToolTip("Tilts the box around X (through its middle)")
        turn = QtW.QSpinBox(); turn.setRange(-180, 180); turn.setSuffix("°"); turn.setValue(int(round(tt[1])))
        turn.setToolTip("Then turns it around Z (through its middle)")

        def put(c):
            if tilt.value() == 0 and turn.value() == 0:
                c.pop("tilted", None)
            else:
                c["tilted"] = {"tilt": float(tilt.value()), "turn": float(turn.value())}
        tilt.valueChanged.connect(lambda _v: self.change(put)); turn.valueChanged.connect(lambda _v: self.change(put))
        self.form.addRow("Tilted", flow_row(tilt, QtW.QLabel("around X, then"), turn, QtW.QLabel("around Z")))
        hint = QtW.QLabel("Leave sides at whole to cut like a plane; make it thin to cut like a slab.")
        hint.setWordWrap(True); hint.setStyleSheet(DIM); self.form.addRow(hint)

    def _box_row(self, c, a, n):
        rng = (c.get("box") or {}).get(a)
        whole = QtW.QCheckBox("whole"); whole.setChecked(not rng); whole.setToolTip(f"Keep the whole range along {a.upper()}")
        lo = QtW.QSpinBox(); hi = QtW.QSpinBox()
        for s, v in ((lo, rng[0] if rng else 0), (hi, rng[1] if rng else n - 1)):
            s.setRange(0, n - 1); s.setValue(int(v)); s.setEnabled(bool(rng))
        lo.setToolTip(f"First voxel along {a.upper()} inside the box"); hi.setToolTip(f"Last voxel along {a.upper()} inside the box")

        def put(c):
            b = c.setdefault("box", {})
            b[a] = None if whole.isChecked() else sorted([int(lo.value()), int(hi.value())])
        whole.toggled.connect(lambda on: (lo.setEnabled(not on), hi.setEnabled(not on), self.change(put)))
        lo.valueChanged.connect(lambda _v: self.change(put)); hi.valueChanged.connect(lambda _v: self.change(put))
        self.form.addRow(a.upper(), flow_row(whole, QtW.QLabel("from"), lo, QtW.QLabel("to"), hi))

    def _point_rows(self, c, n):
        pl = c.get("plane") or {}; pt = pl.get("point")
        mid = QtW.QCheckBox("the middle"); mid.setChecked(pt is None)
        mid.setToolTip("Through the middle of the tomogram; untick to type a point")
        spins = []
        for i, a in enumerate("xyz"):
            s = QtW.QDoubleSpinBox(); s.setRange(-n[a], 2 * n[a]); s.setDecimals(1); s.setPrefix(f"{a} ")
            s.setValue(float(pt[i]) if pt is not None else (n[a] - 1) / 2.0); s.setEnabled(pt is not None)
            s.setToolTip(f"{a.upper()} of the point the cut goes through (voxels)"); spins.append(s)

        def put(c):
            c.setdefault("plane", {})["point"] = None if mid.isChecked() else [float(s.value()) for s in spins]
        mid.toggled.connect(lambda on: ([s.setEnabled(not on) for s in spins], self.change(put)))
        for s in spins:
            s.valueChanged.connect(lambda _v: self.change(put))
        self.form.addRow("Through", flow_row(mid, *spins))
        if c["shape"] in ("plane", "slab"):
            nrm = list(cm.normal_of(c)); d = QtW.QComboBox(); d.setToolTip("Which way the plane faces")
            for key, text, vec in DIRECTIONS:
                d.addItem(text, key)
            d.addItem("my own direction…", "own")
            match = next((key for key, _, vec in DIRECTIONS if cm.axis_normal(cm.normal_of({"plane": {"normal": vec}})) ==
                          cm.axis_normal(cm.normal_of(c))), None)
            own = bool(cm.axis_normal(cm.normal_of(c)) is None or (match is not None and cm.normal_of(c)[cm.AXES[match]] < 0))
            d.setCurrentIndex(d.findData("own" if own else match))
            vs = []
            for i, a in enumerate("xyz"):
                s = QtW.QDoubleSpinBox(); s.setRange(-1, 1); s.setDecimals(2); s.setSingleStep(0.1); s.setPrefix(f"{a} ")
                s.setValue(float(nrm[i])); s.setVisible(own); s.setToolTip(f"{a.upper()} part of the direction the plane faces"); vs.append(s)

            def put_dir(c):
                key = d.currentData()
                if key == "own":
                    v = [float(s.value()) for s in vs]
                    if abs(v[0]) + abs(v[1]) + abs(v[2]) < 1e-6:
                        return
                else:
                    v = next(vec for k, _, vec in DIRECTIONS if k == key)
                c.setdefault("plane", {})["normal"] = list(v)
            d.activated.connect(lambda _i: ([s.setVisible(d.currentData() == "own") for s in vs], self.change(put_dir)))
            for s in vs:
                s.valueChanged.connect(lambda _v: self.change(put_dir))
            self.form.addRow("Faces", d); self.form.addRow("", flow_row(*vs))


class ShortButton(QtW.QPushButton):
    """A row's button that shortens a long name with "..." and never makes the panel wider (2026-12-24: a cut named after a
    long structure pushed the switches of the parts out of the panel). `text()` is the whole text."""

    def __init__(self, text, tip):
        super().__init__(); self._full, self._tip = text, tip
        self.setSizePolicy(QtW.QSizePolicy.Ignored, QtW.QSizePolicy.Fixed); self._fit()

    def text(self):
        return self._full

    def setText(self, text):  # noqa: N802
        self._full = text; self._fit()

    def minimumSizeHint(self):  # noqa: N802
        return QtC.QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e); self._fit()

    def _fit(self):
        short = self.fontMetrics().elidedText(self._full, QtC.Qt.ElideRight, max(0, self.width() - 16))
        super().setText(short); self.setToolTip(self._tip if short == self._full else f"{self._full}\n{self._tip}")


def part_rows(panel, pid, p, form):
    """'Cuts in this part' in a part's settings (only when the movie has cuts), and how each moves over the part
    (10.2.2): stays still, grows from nothing, closes in, sweeps in, or from a start set by hand; gently or steadily."""
    import copy
    spec = panel.win.spec; cs = cm.cuts_of(spec)
    if not cs:
        return
    on = cm.on_in(spec, p); boxes = []
    for c in cs:
        b = QtW.QCheckBox(c.get("name") or "Cut"); b.setChecked(c["id"] in on); b.setProperty("cid", c["id"])
        b.setToolTip(f"Use {c.get('name') or 'this cut'} in this part"); boxes.append(b)

    def own():
        cur = (panel.part(pid) if hasattr(panel, "part") else p) or p
        return copy.deepcopy(cur.get("cuts")) if isinstance(cur.get("cuts"), dict) else {}

    def store(d):
        d = {k: v for k, v in d.items() if v or k == "on"}  # ("on": [] = no cut here; left out it means every cut)
        panel.set(pid, "cuts", d or None)

    def put(on, b):  # 2026-12-13: a cut limited to some parts gains or loses this part there
        spec = panel.win.spec; c = cm.find(spec, b.property("cid"))
        if c is None:
            return
        d = own(); new = cm.switched(spec, c, pid, bool(on))
        if new is None:
            d.pop("on", None)
        else:
            d["on"] = new
        store(d); panel.win.cuts_panel.sync()
    for b in boxes:
        b.toggled.connect(lambda on, b=b: put(on, b))
    form.addRow("Cuts in this part", flow_row(*boxes))
    mv = cm.moves_of(p); first = next((c for c in cs if c["id"] in on), None)
    for c in cs:
        if c["id"] not in on:
            continue
        name = c.get("name") or "Cut"; m = mv.get(c["id"], {"kind": "none"})
        kinds = ("none",) + tuple(k for k in cm.MOVES[c["shape"]] if k != "custom" or m["kind"] == "custom")
        # (2026-12-18, the user: "from a start you set" was not clear; kept only for parts that already use it)
        combo = QtW.QComboBox(); combo.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(24)
        for k in kinds:
            combo.addItem(cm.MOVE_WORDS[k], k)
        combo.setCurrentIndex(max(0, combo.findData(m["kind"])))
        combo.setToolTip(f"How {name} moves during this part. It ends where its own settings put it; before this part it "
                         "waits at its start, and afterwards it stays where it ended.")
        ease = QtW.QComboBox(); ease.addItem("Gently", "gentle"); ease.addItem("Steadily", "steady")
        ease.setCurrentIndex(1 if m.get("ease") == "steady" else 0)
        if m["kind"] == "none":  # (never setVisible(True) here: without a parent yet it would open as a window)
            ease.hide()
        ease.setToolTip("Gently: the cut starts and stops slowly. Steadily: the same speed from start to end.")
        here = QtW.QPushButton("Start = as it is now")
        if m["kind"] != "custom":
            here.hide()
        here.setToolTip(f"Remember where {name} is now as the start of the move. Then change the cut itself: that is "
                        "where the move ends.")

        def changed(_i=0, cid=c["id"], combo=combo, ease=ease):
            d = own(); mm = dict((d.get("move") or {}).get(cid) or {}); k = combo.currentData()
            moves = dict(d.get("move") or {})
            if k == "none":
                moves.pop(cid, None)
            else:
                mm.update(kind=k, ease=ease.currentData())
                if k == "custom" and not isinstance(mm.get("from"), dict):
                    mm["from"] = cm.geometry(cm.find(panel.win.spec, cid))
                moves[cid] = mm
            d["move"] = moves; store(d)

        def set_here(_=False, cid=c["id"]):
            d = own(); moves = dict(d.get("move") or {}); mm = dict(moves.get(cid) or {"kind": "custom", "ease": "gentle"})
            mm["from"] = cm.geometry(cm.find(panel.win.spec, cid)); moves[cid] = mm; d["move"] = moves; store(d)
            panel.win.say("Start remembered. Now change the cut (select it in the Movie step's Cuts list): that is where it ends.", "ok")
        combo.currentIndexChanged.connect(changed); ease.currentIndexChanged.connect(changed); here.clicked.connect(set_here)
        lab = QtW.QLabel(name); lab.setToolTip(f"How {name} moves during this part")
        form.addRow("Cut moves" if c is first else "", flow_row(lab, combo, ease, here))


def frame_edges(c, grid):
    """3D line pieces [(a, b)] outlining a cut for the preview."""
    import numpy as np
    nz, ny, nx = grid
    if c["shape"] == "box" and cm.box_turn(c) is not None:  # 2026-12-13: tilted (open sides drawn across the tomogram)
        m, R, bd = cm.box_frame(c, grid); size = 0.6 * float(np.linalg.norm([nx, ny, nz]))
        lo = np.array([max(a, -size) for a, _ in bd]); hi = np.array([min(b, size) for _, b in bd])
        corners = [m + R @ np.array([(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]]) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
        return [(corners[a], corners[b]) for a in range(8) for b in range(a + 1, 8) if bin(a ^ b).count("1") == 1]
    if c["shape"] == "box":
        (x0, x1), (y0, y1), (z0, z1) = cm.box_range(c, grid)
        lo = np.array([x0 - 0.5, y0 - 0.5, z0 - 0.5]); hi = np.array([x1 + 0.5, y1 + 0.5, z1 + 0.5])
        corners = [np.array([(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]]) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
        return [(corners[a], corners[b]) for a in range(8) for b in range(a + 1, 8) if bin(a ^ b).count("1") == 1]
    p = cm.point_of(c, grid); size = 0.5 * float(np.linalg.norm([nx, ny, nz]))
    if c["shape"] == "wedge":
        p, n1, n2 = cm.wedge_planes(c, grid); ax = np.zeros(3); ax[cm.AXES[c.get("axis", "z")]] = 1.0
        out = []
        for n in (n1, n2):  # each face: from the axis outwards
            d = np.cross(ax, n) * (1 if n is n2 else -1); d /= np.linalg.norm(d) or 1.0
            for h in (-size, size):
                out.append((p + h * ax, p + h * ax + size * d))
            out.append((p + size * d - size * ax, p + size * d + size * ax))
        out.append((p - size * ax, p + size * ax))
        return out
    n = cm.normal_of(c); u = np.cross(n, [0, 0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0, 0]); u /= np.linalg.norm(u); v = np.cross(n, u)
    out = []
    for off in ([0.0] if c["shape"] == "plane" else [-float(c.get("width", 10)) / 2, float(c.get("width", 10)) / 2]):
        q = p + off * n; sq = [q + size * (a * u + b * v) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        out += [(sq[i], sq[(i + 1) % 4]) for i in range(4)]
    return out


def paint_frames(p, prev, win):
    """Dashed outlines of the cuts that ask for one (preview only, never in a movie): the selected cut brighter."""
    from PySide6 import QtGui as QtG
    if win.spec is None or win.st.ren is None or win.st.ds is None or not prev.image_px() or win.slices_shown():
        return
    if getattr(getattr(win, "photo", None), "on", False):
        return  # (photo mode: only what goes into the picture)
    sel = getattr(win, "selected_cut", None) if getattr(win, "_insp_last", None) == "cut" else None
    # 2026-12-13 review: only the cuts on in the frame shown (do_preview keeps them; a moving cut where it is now),
    # and the selected one, so a cut of one part does not clutter the others
    now = {c["id"]: c for c in getattr(win, "_shown_cuts", None) or []}
    p.save(); p.setClipRect(QtC.QRectF(prev.to_widget(0, 0), prev.to_widget(1, 1)))  # never over the stage round it
    for c in cm.cuts_of(win.spec):
        if c["id"] != sel and (c["id"] not in now or not c.get("show_frame", True)):
            continue
        if c["id"] != sel:
            c = now[c["id"]]
        col = QtG.QColor(255, 140, 60, 235) if c["id"] == sel else QtG.QColor(255, 140, 60, 120)
        for a, b in frame_edges(c, win.st.ds.shape):
            (fa, oka), (fb, okb) = win.st.ren.project(a), win.st.ren.project(b)
            if not (oka and okb):
                continue
            A, B = prev.to_widget(*fa), prev.to_widget(*fb)
            for pc, wd, style in ((QtG.QColor(0, 0, 0, 110), 3.0, QtC.Qt.SolidLine), (col, 1.4, QtC.Qt.DashLine)):
                p.setPen(QtG.QPen(pc, wd, style)); p.drawLine(A, B)
    p.restore()
