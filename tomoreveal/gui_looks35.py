"""PLAN-looks: inspector rows of the new look settings (Look step, inspector page "look"). Phase 3: the light in flat
steps (Cel shading) and where the look's light comes from. Every change goes through Look35Controls.set, so the look
becomes your own ("Custom") unless the values still match a look."""
from PySide6 import QtGui as QtG
from PySide6 import QtWidgets as QtW

from . import look as lk
from .gui_look import _quiet, _setv, _slider

KINDS = (("smooth", "smooth"), ("in flat steps", "bands"), ("flat colour", "flat"), ("shiny material", "matcap"),
         ("warm and cool", "warmcool"), ("soft, like wax", "wrap"))
PICTURE_COLOUR = (0.36, 0.56, 0.80)  # the spheres in the Shiny material choices


def material_icon(kind, size=24):
    """A small sphere in shiny material `kind` (shading.matcap_picture)."""
    from PySide6 import QtCore as QtC
    from . import shading
    a = shading.matcap_picture(kind, PICTURE_COLOUR, size * 2)
    img = QtG.QImage(a.tobytes(), a.shape[1], a.shape[0], 4 * a.shape[1], QtG.QImage.Format_RGBA8888).copy()
    return QtG.QIcon(QtG.QPixmap.fromImage(img).scaled(size, size, QtC.Qt.KeepAspectRatio, QtC.Qt.SmoothTransformation))


def material_combo(fn):
    """The choice plastic / jelly / pearl / metal, each with its picture; fn(kind) on a choice."""
    from PySide6 import QtCore as QtC
    cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    cb.setMinimumContentsLength(7); cb.setIconSize(QtC.QSize(20, 20))
    for t, d in lk.SHINY:
        cb.addItem(material_icon(d), t, d)
    cb.setToolTip("Shiny material: plastic (glossy, solid), jelly (glossy and see-through), pearl (soft sheen with a "
                  "faint tint) or metal (strong reflection)")
    cb.activated.connect(lambda j: fn(cb.itemData(j)))
    return cb


class ShadingRows:
    """Rows Light, Steps, Softness, Darkest step and Light from, in the section Depth and colour."""

    def __init__(self, look35, form, slice_form=None):
        self.look35 = look35; self.form = form
        self.kind = QtW.QComboBox(); self.kind.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.kind.setMinimumContentsLength(10)
        for t, d in KINDS:
            self.kind.addItem(t, d)
        self.kind.setToolTip("How the light falls on the structures: a smooth fade from light to dark, a few flat shades "
                             "like an animated film, each structure in its own colour with no light and shade, a "
                             "shiny material with a fixed studio reflection, warm towards the light and cool away "
                             "(never dark), or soft light that reaches round the sides, like wax")
        self.kind.activated.connect(lambda j: look35.set(shading=self.kind.itemData(j)))
        form.addRow("Light", self.kind)
        self.material = material_combo(lambda d: look35.set(matcap=d))  # PLAN-looks 7
        form.addRow("Shiny material", self.material)
        self.glow = _slider(0, 150, lambda v: f"{v} %", lambda v: look35.set(glow=v / 100))  # PLAN-looks 9.5
        for w in (self.glow, self.glow.s):
            w.setToolTip("Glow: thin parts, such as membranes, are drawn lighter, as if light shone through them from "
                         "behind (0 % = no glow). Thick parts stay as they are.")
        form.addRow("Glow", self.glow)
        self.palette = QtW.QComboBox(); self.palette.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.palette.setMinimumContentsLength(10)
        for t, d in lk.PALETTES:
            self.palette.addItem(t, d)
        self.palette.setToolTip("The structures' colours in this look: their own, paler, brighter, or grey clay with the "
                                "structures you choose kept in colour")
        self.palette.activated.connect(lambda j: look35.set(palette=self.palette.itemData(j)))
        form.addRow("Colours", self.palette)
        self.grey = QtW.QCheckBox("Give grey structures a colour")  # (after stage A)
        self.grey.setToolTip("Structures that are grey, white or black (as Dragonfly often leaves them) get a colour "
                             "of their own in this look, each a different one. Structures with a colour keep theirs.")
        self.grey.toggled.connect(lambda v: look35.set(grey_colours=bool(v)))
        form.addRow(self.grey)
        self.slice_tone = QtW.QComboBox(); self.slice_tone.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.slice_tone.setMinimumContentsLength(10)
        for t, d in lk.SLICE_TONES:
            self.slice_tone.addItem(t, d)
        self.slice_tone.setToolTip("Tomogram slice in this look: grey as it is, drawn faintly in the background's colour, "
                                   "in warm clay, darker, or hidden (the slice's own settings stay as they are)")
        self.slice_tone.activated.connect(lambda j: look35.set(slice_tone=self.slice_tone.itemData(j)))
        (slice_form or form).addRow("In this look", self.slice_tone)  # (the Tomogram slice section)
        self.keep = QtW.QPushButton("Keep in colour"); self.keep.setMenu(QtW.QMenu(self.keep))  # PLAN-looks 5 (Clay)
        self.keep.setToolTip("Keep in colour: the structures that keep their own colour while the rest are grey clay, "
                             "and whether what a close-up is about comes into colour")
        form.addRow("In colour", self.keep)
        self.paleness = _slider(10, 90, lambda v: f"{v} %", lambda v: look35.set(paleness=v / 100))  # PLAN-looks 6
        for w in (self.paleness, self.paleness.s):
            w.setToolTip("Paleness: how far the pastel colours are mixed towards white (0 % = their own colour)")
        form.addRow("Paleness", self.paleness)
        self.paper = QtW.QPushButton(); self.paper.setFixedSize(32, 22)
        self.paper.setToolTip("Paper colour: choose the colour of the paper behind the structures from a colour wheel "
                              "(with the cream paper background)")
        self.paper.clicked.connect(self.pick_paper)
        form.addRow("Paper colour", self.paper)
        self.steps = QtW.QSpinBox(); self.steps.setRange(2, 4); self.steps.setSuffix(" shades")
        self.steps.setToolTip("How many flat shades each colour has, from the darkest to the full colour")
        self.steps.valueChanged.connect(lambda v: look35.set(bands=int(v)))
        form.addRow("Steps", self.steps)
        self.softness = _slider(0, 20, lambda v: f"{v} %", lambda v: look35.set(band_edge=v / 100))
        for w in (self.softness, self.softness.s):
            w.setToolTip("Softness of the steps: 0 % gives hard edges between the shades, more blurs them a little")
        form.addRow("Softness", self.softness)
        self.darkest = _slider(20, 95, lambda v: f"{v} %", lambda v: look35.set(band_dark=v / 100))
        for w in (self.darkest, self.darkest.s):
            w.setToolTip("Darkest step: how bright the darkest shade is, as a share of the full colour")
        form.addRow("Darkest step", self.darkest)
        self.light_from = QtW.QComboBox(); self.light_from.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.light_from.setMinimumContentsLength(10)
        for t, d in lk.LIGHT_FROM:
            self.light_from.addItem(t, d)
        self.light_from.setToolTip("Where the light comes from, as seen in the picture. It turns with the camera, so the "
                                   "light and shade keep their place on the screen while the structures turn (with "
                                   "'Matte lighting' and the Default lighting)")
        self.light_from.activated.connect(lambda j: look35.set(light_from=self.light_from.itemData(j)))
        form.addRow("Light from", self.light_from)
        self.highlight = QtW.QComboBox(); self.highlight.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.highlight.setMinimumContentsLength(10)
        for t, d in lk.HIGHLIGHTS:
            self.highlight.addItem(t, d)
        self.highlight.setToolTip("Shiny spot: a small hard white spot where a surface faces the light, or a light rim "
                                  "round the edges (with 'Matte lighting')")
        self.highlight.activated.connect(lambda j: look35.set(highlight=self.highlight.itemData(j)))
        form.addRow("Shiny spot", self.highlight)
        self.round_off = QtW.QCheckBox("Round off every structure")  # PLAN-looks 4 (Cartoon): the smoothest surfaces
        self.round_off.setToolTip("Makes every structure's surface as smooth and round as it can be (each structure's own "
                                  "setting is 'Smoother surface' in the Structures step). The surfaces are made again.")
        self.round_off.toggled.connect(self.set_round_off)
        form.addRow(self.round_off)

    def _toggle_keep(self, what, on):
        w = self.look35.win
        if w.spec is None:
            return
        cur = set(lk.style35(w.spec).get("in_colour") or [])
        cur = cur | {what} if on else cur - {what}
        order = [k for k in self._keys() if k in cur] + [k for k in sorted(cur) if k not in self._keys() and k not in ("focus", "auto")]
        self.look35.set(in_colour=order + [x for x in ("focus", "auto") if x in cur])

    def _fill_keep(self, L):
        """The menu of the In colour button: what a close-up is about, then each structure; ticked = kept in colour."""
        w = self.look35.win; cur = set(L.get("in_colour") or []); menu = self.keep.menu(); keys = self._keys()
        n = len(cur - {"auto"})
        self.keep.setText(f"Keep in colour ({n} chosen)" if n else "Keep in colour")
        names = {c["key"]: (w.spec["classes"].get(c["key"]) or {}).get("name", c.get("name", c["key"]))
                 for c in (w.info or {}).get("structures", [])}
        sig = [(k, names.get(k, k)) for k in keys]
        if getattr(self, "_keep_for", None) == sig:  # the same structures: only the ticks (the menu may be open)
            for a in menu.actions():
                if a.isCheckable():
                    _quiet(a, lambda a=a: a.setChecked(a.data() in cur))
            return
        self._keep_for = sig; menu.clear()
        a = menu.addAction("What a close-up is about"); a.setData("focus"); a.setCheckable(True); a.setChecked("focus" in cur)
        a.setToolTip("In a close-up, the structures it is about come into colour as the camera moves in")
        a.toggled.connect(lambda on: self._toggle_keep("focus", on))
        a = menu.addAction("Small structures, while none are ticked"); a.setData("auto"); a.setCheckable(True)
        a.setChecked("auto" in cur)
        a.setToolTip("While no structure is ticked below, the small ones stay in colour: everything but membranes and "
                     "the biggest structures")
        a.toggled.connect(lambda on: self._toggle_keep("auto", on))
        menu.addSeparator()
        for k in keys:
            a = menu.addAction(names.get(k, k)); a.setData(k); a.setCheckable(True); a.setChecked(k in cur)
            a.toggled.connect(lambda on, k=k: self._toggle_keep(k, on))

    def pick_paper(self):
        w = self.look35.win
        if w.spec is None:
            return
        c = ask_paper(w, lk.background_colour(w.spec, self._paper_kind()))
        if c:
            self.set_paper(c)

    def set_paper(self, colour):
        """The paper's own colour (the background becomes the paper if it was not)."""
        w = self.look35.win
        self.look35.set(paper_colour=colour, background=self._paper_kind())
        if hasattr(w, "presets"):
            w.presets.sync()

    def _paper_kind(self):
        """The paper behind the structures now (cream if the background is not paper)."""
        bg = lk.style35(self.look35.win.spec).get("background")
        return bg if bg in lk.PAPERS else "paper"

    def _keys(self):
        w = self.look35.win
        return [c["key"] for c in (w.info or {}).get("structures", [])]

    def set_round_off(self, on):
        """Smoothest surfaces (soften 3) for every structure, or back to none; the surfaces are made again a moment later."""
        w = self.look35.win
        if w.spec is None:
            return
        for key in self._keys():
            sc = w.spec["classes"].setdefault(key, {})
            if (sc.get("soften") or 0) != (3 if on else 0):
                w._param_changed(key, "soften", 3 if on else 0)

    def sync(self, L):
        kind = L.get("shading", "smooth")
        if self.kind.findData(kind) < 0:  # (a kind offered in a later phase: shown as it is, not chosen here)
            self.kind.addItem(kind, kind)
        _quiet(self.kind, lambda: self.kind.setCurrentIndex(self.kind.findData(kind)))
        _quiet(self.steps, lambda: self.steps.setValue(int(L.get("bands", 3))))
        _setv(self.softness, 100 * float(L.get("band_edge", 0.03))); _setv(self.darkest, 100 * float(L.get("band_dark", 0.6)))
        _quiet(self.light_from, lambda: self.light_from.setCurrentIndex(max(0, self.light_from.findData(L.get("light_from", "front")))))
        _quiet(self.palette, lambda: self.palette.setCurrentIndex(max(0, self.palette.findData(L.get("palette", "own")))))
        _quiet(self.grey, lambda: self.grey.setChecked(bool(L.get("grey_colours"))))
        _quiet(self.slice_tone, lambda: self.slice_tone.setCurrentIndex(max(0, self.slice_tone.findData(L.get("slice_tone", "none")))))
        self._fill_keep(L); self.form.setRowVisible(self.keep, L.get("palette") == "clay")
        _setv(self.paleness, 100 * float(L.get("paleness", lk.PASTEL_POSTER)))
        self.form.setRowVisible(self.paleness, L.get("palette") == "pastel")
        paper = L.get("background") in lk.PAPERS; self.form.setRowVisible(self.paper, paper)
        col = lk.background_colour(self.look35.win.spec, self._paper_kind())
        self.paper.setStyleSheet(f"background:{col}; border:1px solid palette(mid); border-radius:3px; "
                                 "min-height: 0px; min-width: 0px; padding: 0px")
        steps = kind == "bands"
        _quiet(self.material, lambda: self.material.setCurrentIndex(max(0, self.material.findData(L.get("matcap", "plastic")))))
        self.form.setRowVisible(self.material, kind == "matcap")
        _setv(self.glow, 100 * float(L.get("glow", 0.0) or 0.0))
        self.form.setRowVisible(self.glow, kind == "wrap" or float(L.get("glow", 0.0) or 0.0) > 0)
        for w in (self.steps, self.softness, self.darkest):
            self.form.setRowVisible(w, steps)
        self.light_from.setEnabled(bool(L.get("lighting")))
        _quiet(self.highlight, lambda: self.highlight.setCurrentIndex(max(0, self.highlight.findData(L.get("highlight", "none")))))
        self.highlight.setEnabled(bool(L.get("lighting")))
        w = self.look35.win; keys = self._keys()
        _quiet(self.round_off, lambda: self.round_off.setChecked(bool(keys) and all(
            (w.spec["classes"].get(k) or {}).get("soften") == 3 for k in keys)))
        self.round_off.setEnabled(bool(keys))


def ask_paper(win, current):
    """The colour wheel for the paper; tests replace it. Returns '#rrggbb' or None."""
    c = QtW.QColorDialog.getColor(QtG.QColor(current), win, "Colour of the paper")
    return c.name() if c.isValid() else None
