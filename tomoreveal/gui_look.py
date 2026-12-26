"""Look step: lighting (preset, direction, amounts), shadows, anti-aliasing; and the surface style of a structure."""
import math

from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from .gui_widgets import swatch_css

from .gui_numbers import NumberEdit
from . import look as lk
from .colour_families import group_families
from .gui_fold import Section
from .gui_theme import DIM
from .gui_models import PartsChecks


def _quiet(w, fn):
    w.blockSignals(True)
    try:
        fn()
    finally:
        w.blockSignals(False)


class LightBall(QtW.QWidget):
    """A small shaded ball lit from the chosen direction; dragging on it sets the direction."""
    moved = QtC.Signal(float, float)  # azimuth, elevation

    def __init__(self):
        super().__init__(); self.setFixedSize(84, 84); self.az, self.el = -45.0, 50.0
        self.setToolTip("Drag to choose where the light comes from")

    def set_dir(self, az, el):
        self.az, self.el = float(az), float(el); self.update()

    def paintEvent(self, e):
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        c = QtC.QPointF(self.width() / 2, self.height() / 2); r = min(self.width(), self.height()) / 2 - 4
        a, el = math.radians(self.az), math.radians(self.el)
        hx, hy = c.x() + r * 0.8 * math.cos(el) * math.cos(a), c.y() - r * 0.8 * math.cos(el) * math.sin(a)
        g = QtG.QRadialGradient(QtC.QPointF(hx, hy), r * 1.6)
        g.setColorAt(0, QtG.QColor(250, 250, 250)); g.setColorAt(0.5, QtG.QColor(140, 140, 150)); g.setColorAt(1, QtG.QColor(25, 25, 30))
        p.setBrush(g); p.setPen(QtG.QPen(self.palette().mid().color(), 1)); p.drawEllipse(c, r, r)
        p.setBrush(QtG.QColor(255, 210, 60)); p.setPen(QtC.Qt.NoPen); p.drawEllipse(QtC.QPointF(hx, hy), 3.5, 3.5)

    def _set_from(self, pos):
        c = QtC.QPointF(self.width() / 2, self.height() / 2); r = min(self.width(), self.height()) / 2 - 4
        dx, dy = (pos.x() - c.x()) / (r * 0.8), -(pos.y() - c.y()) / (r * 0.8)
        d = min(1.0, math.hypot(dx, dy))
        self.az = math.degrees(math.atan2(dy, dx)); self.el = math.degrees(math.acos(d)); self.update()
        self.moved.emit(round(self.az), round(self.el))

    def mousePressEvent(self, e):
        self._set_from(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & QtC.Qt.LeftButton:
            self._set_from(e.position())


def _slider(lo, hi, fmt, fn):
    w = QtW.QWidget(); h = QtW.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
    s = QtW.QSlider(QtC.Qt.Horizontal); s.setRange(lo, hi); lab = NumberEdit(s, fmt, 52)  # type a value (3.6)
    s.valueChanged.connect(lambda v: (lab.show_value(v), fn(v))); h.addWidget(s, 1); h.addWidget(lab)
    w.s, w.lab, w.fmt = s, lab, fmt
    return w


def _setv(w, v):
    _quiet(w.s, lambda: w.s.setValue(int(round(v)))); w.lab.show_value(v)


# the inspector's sections of the Look step (3.7 phase 3.4): (key, title, fold key, open at first, tooltip)
SECTIONS = (("membranes", "Membranes", "look_membranes", True, "Structures ticked 'Treat as membrane' in the Structures step"),
            ("shadows", "Shadows", "shadows", True, "Soft shadows in creases, shadows on the tomogram slice, and between structures"),
            ("outlines", "Outlines", "look_outlines", False, "Lines around the structures"),
            ("lighting", "Lighting", "lighting", False, "Where the light comes from and how strong it is"),
            ("depth", "Depth and colour", "look_depth", False, "Depth fade, the surface and the colours"),
            ("vignette", "Vignette", "vignette", False, "Darker edges and a blurred background, in close-ups or the whole movie"),
            ("tomogram", "Tomogram slice", "tomogram_slice", False, "The default for the whole movie and the preview. Each part "
             "in the Movie step can show, fade or hide the tomogram on its own."),
            ("preview", "Preview quality", "smooth_edges", False, "How the preview is drawn. The movie has its own choice in Make movie."))


def look_sections(layout):
    """The sections of the Look page in the inspector: {key: (Section, QFormLayout)}."""
    out = {}
    for key, title, fold, open_, tip in SECTIONS:
        g = Section(title, fold, open_, tip); layout.addWidget(g); f = QtW.QFormLayout(g.body)
        f.setFieldGrowthPolicy(QtW.QFormLayout.AllNonFixedFieldsGrow); out[key] = (g, f)
    return out


def subhead(form, text):
    """A named group inside a section (Shadows: Soft shadows, On the tomogram slice, Between structures)."""
    lab = QtW.QLabel(f"<b>{text}</b>"); lab.setContentsMargins(0, 6, 0, 0); form.addRow(lab)
    return lab


class LookControls(QtC.QObject):
    """Lighting, the shadows on the slice and between structures, vignette and the preview's smooth edges (3.7: in the
    Look page of the inspector; Look35Controls fills the same sections first)."""

    def __init__(self, win, secs):
        super().__init__(win); self.win = win
        self.light_group, f = secs["lighting"]
        self.preset = QtW.QComboBox()
        for t, d in lk.PRESETS:
            self.preset.addItem(t, d)
        self.preset_tip = ("Default: fixed lights that can't be adjusted. Simple: one light. Soft: soft shadows in creases (ambient "
                           "occlusion, for the whole picture). Full: soft plus slice shadows. Flat: colours only, no shading.")
        self.preset.setToolTip(self.preset_tip)
        self.preset.activated.connect(lambda j: self.set_preset(self.preset.itemData(j)))
        f.addRow("Lighting", self.preset)
        row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
        col = QtW.QVBoxLayout(); h.addLayout(col, 1)
        self.az = _slider(-180, 180, lambda v: f"{v}°", lambda v: self.set_light(azimuth=float(v)))
        self.el = _slider(0, 90, lambda v: f"{v}°", lambda v: self.set_light(elevation=float(v)))
        for text, w in (("Side", self.az), ("Height", self.el)):
            r = QtW.QHBoxLayout(); lab = QtW.QLabel(text); lab.setFixedWidth(44); r.addWidget(lab); r.addWidget(w, 1); col.addLayout(r)
        for w, tip in ((self.az, "Where the light comes from, around the picture"), (self.el, "How high the light is")):
            for x in (w, w.s, w.lab):  # (the slider itself too: it showed a generic text)
                x.setToolTip(tip)
        self.follow = QtW.QCheckBox("Light moves with the camera")
        self.follow.setToolTip("On: the light keeps its direction as seen from the viewer. Off: the light is fixed in the "
                               "scene, so highlights and shadows move when the camera turns.")
        self.follow.toggled.connect(lambda v: self.set_light(follow_camera=bool(v)))
        self.ball = LightBall(); self.ball.setFixedSize(64, 64); self.ball.moved.connect(self._ball); h.addWidget(self.ball)
        f.addRow("Direction", row); f.addRow("", self.follow)
        self.amounts = {}
        for key, text, tip in (("intensity", "Brightness", "Strength of the main light"),
                               ("fill", "Fill light", "A second, weaker light from the other side"),
                               ("ambient", "Ambient", "Light from everywhere: lifts the dark sides"),
                               ("specular", "Shininess", "Bright highlights on the surfaces")):
            w = _slider(0, 200 if key == "intensity" else 100, lambda v: f"{v} %", lambda v, key=key: self.set_light(**{key: v / 100}))
            w.setToolTip(tip); f.addRow(text, w); self.amounts[key] = w
        self.light_note = QtW.QLabel(""); self.light_note.setStyleSheet(DIM); self.light_note.setWordWrap(True); f.addRow(self.light_note)
        # shadows (the soft shadows' amount and reach come first, from Look35Controls)
        self.shadow_group, f = secs["shadows"]
        self.ssao = _slider(1, 20, lambda v: f"{v}", lambda v: self.set_light(ssao_radius=v / 100))
        self.ssao.setToolTip("How far the soft shadows of the Soft and Full lighting reach"); f.addRow("Soft shadow size", self.ssao)
        subhead(f, "On the tomogram slice")
        self.slice_sh = QtW.QCheckBox("Structures cast shadows on the tomogram slice")
        self.slice_sh.setToolTip("Soft shadows on the slice, as if lit from the direction set under Lighting")
        self.slice_sh.toggled.connect(lambda v: self.set_shadow("slice", on=bool(v))); f.addRow(self.slice_sh)
        self.sh_strength = _slider(0, 100, lambda v: f"{v} %", lambda v: self.set_shadow("slice", strength=v / 100))
        self.sh_soft = _slider(0, 20, lambda v: f"{v}", lambda v: self.set_shadow("slice", softness=float(v)))
        f.addRow("Strength", self.sh_strength); f.addRow("Softness", self.sh_soft)
        subhead(f, "Between structures")
        self.real_sh = QtW.QCheckBox("Structures shadow each other (experimental)")
        self.real_sh.toggled.connect(lambda v: self.set_shadow("real", on=bool(v))); f.addRow(self.real_sh)
        self.real_strength = _slider(0, 100, lambda v: f"{v} %", lambda v: self.set_shadow("real", strength=v / 100))
        f.addRow("Strength", self.real_strength)
        # vignette
        self.vig_group, f = secs["vignette"]
        self.vig_when = QtW.QComboBox()
        for t, d in lk.VIGNETTE_WHEN:
            self.vig_when.addItem(t, d)
        self.vig_when.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); self.vig_when.setMinimumContentsLength(10)
        self.vig_when.setToolTip("Default for every close-up (each close-up can choose on its own), or for the whole movie")
        self.vig_when.activated.connect(lambda j: self.set_vig(when=self.vig_when.itemData(j))); f.addRow("Use", self.vig_when)
        self.vig_strength = _slider(0, 100, lambda v: f"{v} %", lambda v: self.set_vig(strength=v / 100))
        self.vig_size = _slider(20, 90, lambda v: f"{v} %", lambda v: self.set_vig(size=v / 100))
        self.vig_size.setToolTip("Size of the clear centre")
        self.vig_soft = _slider(5, 100, lambda v: f"{v} %", lambda v: self.set_vig(softness=v / 100))
        f.addRow("Strength", self.vig_strength); f.addRow("Clear centre", self.vig_size); f.addRow("Softness", self.vig_soft)
        self.vig_col = QtW.QComboBox(); self.vig_col.addItem("black", "black"); self.vig_col.addItem("background colour", "background")
        self.vig_col.setToolTip("Colour of the vignette: black, or the colour of the background")
        self.vig_col.activated.connect(lambda j: self.set_vig(colour=self.vig_col.itemData(j)))
        self.vig_shape = QtW.QComboBox(); self.vig_shape.addItem("round", "round"); self.vig_shape.addItem("frame shaped", "frame")
        self.vig_shape.setToolTip("Round, or shaped like the frame of the picture")
        self.vig_shape.activated.connect(lambda j: self.set_vig(shape=self.vig_shape.itemData(j)))
        f.addRow("Colour", self.vig_col); f.addRow("Shape", self.vig_shape)
        self.vig_blur = QtW.QCheckBox("Blur the background in close-ups")
        self.vig_blur.setToolTip("The objects in focus stay sharp; things in front of them and behind them (the tomogram, other "
                                 "structures) are blurred, more the further away they are")
        self.vig_blur.toggled.connect(lambda v: self.set_vig(blur=dict(lk.look_settings(self.win.spec)["vignette"]["blur"], on=bool(v))))
        f.addRow(self.vig_blur)
        self.blur_amount = _slider(0, 100, lambda v: f"{v} %",
                                   lambda v: self.set_vig(blur=dict(lk.look_settings(self.win.spec)["vignette"]["blur"], strength=v / 100)))
        self.blur_amount.s.setToolTip("How strongly the background is blurred in close-ups"); f.addRow("Blur amount", self.blur_amount)
        # anti-aliasing in the preview
        g, f = secs["preview"]
        self.aa_prev = QtW.QComboBox()
        for t, d in lk.AA_PREVIEW:
            self.aa_prev.addItem(t, d)
        self.aa_prev.setToolTip("Smooth edges in the preview. Off is fastest, Fast smooths the edges a little. "
                                "The movie has its own choice in Make movie.")
        self.aa_prev.activated.connect(lambda j: self.set_aa("preview", self.aa_prev.itemData(j))); f.addRow("Smooth edges", self.aa_prev)

    # ---- changes ----
    def _look(self):
        return lk.ensure(self.win.spec) if self.win.spec is not None else None

    def set_preset(self, v):
        L = self._look()
        if L is not None:
            L["lighting"]["preset"] = v
            if v == "full":
                L["shadows"]["slice"]["on"] = True
            self.sync(); self.win.schedule()

    def set_light(self, **kw):
        L = self._look()
        if L is not None:
            L["lighting"].update(kw)
            if "azimuth" in kw or "elevation" in kw:
                self.ball.set_dir(L["lighting"]["azimuth"], L["lighting"]["elevation"])
            self.win.schedule()

    def _ball(self, az, el):
        L = self._look()
        if L is not None:
            L["lighting"].update(azimuth=float(az), elevation=float(el)); _setv(self.az, az); _setv(self.el, el); self.win.schedule()

    def set_shadow(self, which, **kw):
        L = self._look()
        if L is not None:
            L["shadows"][which].update(kw); self.win.schedule()

    def set_vig(self, **kw):
        L = self._look()
        if L is not None:
            L["vignette"].update(kw); self.win.schedule()

    def set_aa(self, which, v):
        L = self._look()
        if L is not None:
            L["aa"][which] = v; self.win.schedule()

    # ---- showing ----
    def sync(self):
        if self.win.spec is None:
            return
        L = lk.look_settings(self.win.spec); li = L["lighting"]
        self.preset.setCurrentIndex(max(0, self.preset.findData(li["preset"])))
        _setv(self.az, li["azimuth"]); _setv(self.el, li["elevation"]); self.ball.set_dir(li["azimuth"], li["elevation"])
        _quiet(self.follow, lambda: self.follow.setChecked(bool(li["follow_camera"])))
        for k, w in self.amounts.items():
            _setv(w, 100 * float(li[k]))
        _setv(self.ssao, 100 * float(li["ssao_radius"]))
        default = li["preset"] == "default"
        for w in (self.az, self.el, self.follow, self.ball, *self.amounts.values()):
            w.setEnabled(not default and li["preset"] != "flat")
        self.ssao.setEnabled(li["preset"] in ("soft", "full"))
        self.light_note.setVisible(False)  # (3.5: shown as the preset's tooltip)
        self.preset.setToolTip((self.preset_tip + "\n\n" + ("To change the direction and amounts, choose another lighting than Default. "
                                "The direction also sets where slice shadows fall." if default else
                                "Soft shadows in creases (ambient occlusion) work on the whole picture, not per structure."
                                if li["preset"] in ("soft", "full") else "")).strip())
        sh = L["shadows"]
        _quiet(self.slice_sh, lambda: self.slice_sh.setChecked(bool(sh["slice"]["on"])))
        _setv(self.sh_strength, 100 * float(sh["slice"]["strength"])); _setv(self.sh_soft, float(sh["slice"]["softness"]))
        has_t = bool((self.win.info or {}).get("has_tomogram"))
        for w in (self.slice_sh, self.sh_strength, self.sh_soft):
            w.setEnabled(has_t)
        self.slice_sh.setToolTip("Soft shadows on the slice, as if lit from the direction set under Lighting" if has_t else "Needs a tomogram")
        ok, why = self.win.st.real_shadows_ok, self.win.st.real_shadows_note
        _quiet(self.real_sh, lambda: self.real_sh.setChecked(bool(sh["real"]["on"]) and ok))
        self.real_sh.setEnabled(ok and not default); self.real_strength.setEnabled(ok and not default)
        self.real_sh.setToolTip("Structures shadow each other. Needs a Lighting other than Default (Lighting section)." if ok else why)
        _setv(self.real_strength, 100 * float(sh["real"]["strength"]))
        self.aa_prev.setCurrentIndex(max(0, self.aa_prev.findData(L["aa"]["preview"])))
        v = L["vignette"]
        self.vig_when.setCurrentIndex(max(0, self.vig_when.findData(v["when"])))
        _setv(self.vig_strength, 100 * float(v["strength"])); _setv(self.vig_size, 100 * float(v["size"])); _setv(self.vig_soft, 100 * float(v["softness"]))
        self.vig_col.setCurrentIndex(1 if v.get("colour") == "background" else 0); self.vig_shape.setCurrentIndex(1 if v.get("shape") == "frame" else 0)
        _quiet(self.vig_blur, lambda: self.vig_blur.setChecked(bool(v["blur"].get("on"))))
        _setv(self.blur_amount, 100 * float(v["blur"].get("strength", 0.5)))


def style_rows(win, form, key):
    """Style settings of one structure in its settings in the Structures step (PLAN-3.7 12: mesh kinds and a Colour by
    row). Every row is a flow row: it goes on in a second line in the 360 px inspector."""
    from . import surface_styles as ss
    st = lk.style_of(win.spec, key)
    kind = QtW.QComboBox(); kind.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); kind.setMinimumContentsLength(10)
    for t, d in lk.STYLES:
        kind.addItem(t, d)
    kind.setCurrentIndex(max(0, kind.findData(st["kind"])))
    kind.setToolTip("Normal: smooth and lit. Outlined: flat colour, dark outlines. Dots: the surface as dots. Glossy: plastic, "
                    "metal or glass. Mesh: lines only, so you see inside. Mesh over surface: lines on a see-through surface. "
                    "Square mesh: evenly spaced lines along X, Y and Z. Shiny material: plastic, jelly, pearl or metal (needs "
                    "the Shiny look). Mesh styles have no soft shadows and no outline.")
    opts = QtW.QWidget(); h = FlowLayoutOf(opts)  # one flow per row (a flow inside a flow does not wrap): its first
    cbw = QtW.QWidget(); ch = FlowLayoutOf(cbw)   # item is the row's own combo, the rest are its options

    def put(**kw):
        sc = win.spec["classes"].setdefault(key, {}); cur = dict(sc.get("style") or {}); cur.update(kw); sc["style"] = cur
        win.schedule()

    def put_cb(**kw):
        cur = dict(ss.COLOUR_DEFAULTS); cur.update(lk.style_of(win.spec, key).get("colour_by") or {}); cur.update(kw)
        put(colour_by=cur)

    def nm():
        return ss.nm_per_voxel(win.spec, win.st.ds) if getattr(win.st, "ds", None) is not None else None

    def combo(items, cur, fn, tip, n=8):
        cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(n)
        for t, d in items:
            cb.addItem(t, d)
        cb.setCurrentIndex(max(0, cb.findData(cur))); cb.setToolTip(tip); cb.activated.connect(lambda j: fn(cb.itemData(j)))
        return cb

    def clear(lay):
        while lay.count() > 1:
            w = lay.takeAt(1).widget()
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()

    def fill():
        clear(h)
        s2 = lk.style_of(win.spec, key)
        if s2["kind"] == "cartoon":
            ow = QtW.QSpinBox(); ow.setRange(1, 6); ow.setValue(int(s2["outline_width"])); ow.setPrefix("outline "); ow.setSuffix(" px")
            ow.setToolTip("Width of the outline"); ow.valueChanged.connect(lambda v: put(outline_width=int(v)))
            oc = QtW.QComboBox(); oc.addItem("black", "black"); oc.addItem("darker colour", "darker"); oc.setToolTip("Colour of the outline")
            oc.setCurrentIndex(1 if s2.get("outline_color") == "darker" else 0); oc.activated.connect(lambda j: put(outline_color=oc.itemData(j)))
            h.addWidget(ow); h.addWidget(oc)
        elif s2["kind"] == "dots":
            ps = QtW.QSpinBox(); ps.setRange(1, 8); ps.setValue(int(s2["point_size"])); ps.setPrefix("dot size "); ps.setSuffix(" px")
            ps.setToolTip("Size of the dots"); ps.valueChanged.connect(lambda v: put(point_size=int(v))); h.addWidget(ps)
        elif s2["kind"] == "matcap":  # PLAN-looks 7: its own shiny material (used with the look's shiny light)
            from .gui_looks35 import material_combo
            mc = material_combo(lambda d: put(matcap=d))
            mc.setCurrentIndex(max(0, mc.findData(s2.get("matcap") or lk.style35(win.spec).get("matcap", "plastic"))))
            h.addWidget(mc)
            if lk.style35(win.spec).get("shading") != "matcap":
                note = QtW.QLabel("with the Shiny look"); note.setStyleSheet(DIM)
                note.setToolTip("Its shiny material shows when the look's Light is 'shiny material' (the Shiny look)")
                h.addWidget(note)
        elif s2["kind"] == "glossy":
            gk = combo((("shiny", "shiny"), ("metallic", "metallic"), ("glass", "glass")), s2.get("gloss", "shiny"),
                       lambda d: put(gloss=d), "Shiny plastic, metal or glass", 6)
            h.addWidget(gk)
        elif ss.is_mesh(s2):
            lw = QtW.QSpinBox(); lw.setRange(1, 6); lw.setValue(int(round(float(s2.get("line_width") or 1)))); lw.setPrefix("lines ")
            lw.setSuffix(" px"); lw.setToolTip("Width of the lines in a full HD movie (thinner in smaller pictures, in proportion)")
            lw.valueChanged.connect(lambda v: put(line_width=int(v))); h.addWidget(lw)
            h.addWidget(combo(ss.LINE_COLOURS, s2.get("line_colour") or "own", lambda d: put(line_colour=d),
                              "Colour of the lines: the structure's own (or its colours from a measurement), a darker one, "
                              "black or white", 7))
            n = nm(); unit = " nm" if n else " voxels"; auto = ss.auto_spacing(win.st.ds, win.st.ds.id_of(key)) \
                if getattr(win.st, "ds", None) is not None and win.st.ds.id_of(key) is not None else 4.0
            sp = QtW.QDoubleSpinBox(); sp.setDecimals(1); sp.setRange(0.0, 999.0); sp.setSingleStep(1.0)
            sp.setSpecialValueText(f"auto ({auto * (n or 1):.0f}{unit})"); sp.setPrefix("every "); sp.setSuffix(unit)
            cur = s2.get("spacing"); sp.setValue(0.0 if not cur else float(cur) * (n or 1))
            sp.setToolTip("How far apart the lines are. 'auto': about a twelfth of a typical object of this structure. "
                          "Lines closer than a few pixels on the screen run together.")
            sp.valueChanged.connect(lambda v: put(spacing=(None if v <= 0 else float(v) / (nm() or 1))))
            h.addWidget(sp)
            if s2["kind"] == "mesh_surface":
                so = QtW.QSpinBox(); so.setRange(5, 100); so.setSingleStep(5); so.setPrefix("surface "); so.setSuffix(" %")
                so.setValue(int(round(100 * float(s2.get("surface_opacity") if s2.get("surface_opacity") is not None else ss.SURFACE_OPACITY))))
                so.setToolTip("How solid the surface under the mesh is (100 %: solid)")
                so.valueChanged.connect(lambda v: put(surface_opacity=v / 100.0)); h.addWidget(so)
        allb = QtW.QPushButton("Apply to all"); allb.setToolTip("Give every structure this style (and its colours)")
        allb.clicked.connect(lambda: apply_all()); h.addWidget(allb)

    pbox = QtW.QWidget(); pl = QtW.QVBoxLayout(pbox); pl.setContentsMargins(0, 0, 0, 0)

    def fill_parts():  # 2026-12-16: the colours of a measurement in some parts of the movie only
        while pl.count():
            w = pl.takeAt(0).widget()
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()
        on = ss.colour_of(lk.style_of(win.spec, key)) is not None and bool(win.spec.get("shots"))
        if on:
            pl.addWidget(ColourParts(win, key))
        pbox.setVisible(on)

    def fill_cb():
        clear(ch); fill_parts()
        cb = ss.colour_of(lk.style_of(win.spec, key))
        if cb is None:
            return
        if cb["by"] == "distance":
            others = [c for c in win.listed_structures() if c["key"] != key]
            to = QtW.QComboBox(); to.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); to.setMinimumContentsLength(8)
            to.addItem("choose a structure", None)
            for c in others:
                to.addItem(c.get("name", c["key"]), c["key"])
            to.setCurrentIndex(max(0, to.findData(cb.get("to")))); to.setToolTip("Measure the distance to this structure's surface")
            to.activated.connect(lambda j: put_cb(to=to.itemData(j))); ch.addWidget(QtW.QLabel("to")); ch.addWidget(to)
            wi = QtW.QDoubleSpinBox(); wi.setRange(1.0, 500.0); wi.setDecimals(0); wi.setPrefix("within "); wi.setSuffix(" nm" if nm() else " voxels")
            wi.setValue(float(cb.get("within") or 20.0)); wi.setToolTip("Farther than this counts as far (the end of the ramp)")
            wi.valueChanged.connect(lambda v: put_cb(within=float(v))); ch.addWidget(wi)
        elif cb["by"] == "size":
            ch.addWidget(combo(ss.SIZES, cb.get("size", "diameter"), lambda d: put_cb(size=d),
                               "Length: how long each object is along its own long axis (a round object: its diameter; a filament: its "
                               "length, end to end). Segmented volume: its voxels (a hollow vesicle: only its "
                               "wall). Each object gets one colour; the biggest the top colour of the ramp.", 7))
        ch.addWidget(combo(ss.RAMPS, cb.get("ramp", "viridis"), lambda d: put_cb(ramp=d),
                           "The colours from low to high values; all three read well for colour-blind viewers and in grey. To read values off the "
                           "picture use the look Ceramic, or switch shadows and depth fade off: they change the colours", 6))
        rv = QtW.QCheckBox("reversed"); rv.setChecked(ss.reversed_ramp(cb))
        rv.setToolTip("Run the colours the other way (distance: near is bright unless this is unticked)")
        rv.toggled.connect(lambda v: put_cb(reverse=bool(v))); ch.addWidget(rv)

    def apply_all():
        s2 = lk.style_of(win.spec, key)
        for c in win.listed_structures():
            win.spec["classes"].setdefault(c["key"], {})["style"] = dict(s2)
        win.build_controls(); win.schedule()

    by = combo(ss.BY, (ss.colour_of(st) or {}).get("by", "own"), lambda d: (put_cb(by=d), fill_cb()),
               "Colour the surface by a measurement, with a colour key in the picture (Labels step): height, distance to "
               "another structure (for example where proteins touch a membrane), curvature, or the size of each object", 9)
    kind.activated.connect(lambda j: (put(kind=kind.itemData(j)), fill()))
    h.addWidget(kind); ch.addWidget(by)
    fill(); fill_cb()
    form.addRow("Style", opts)
    form.addRow("Colour by", cbw)
    form.addRow(pbox)
    if not isinstance(getattr(win, "_style_rows", None), dict):
        win._style_rows = {}
    win._style_rows[key] = dict(kind=kind, by=by, opts=opts, colour=cbw, parts=pbox)  # (tests: the rows of each structure)


class ColourParts(PartsChecks):
    """2026-12-16: the parts in which a structure is coloured by its measurement (Colour by); elsewhere it keeps its
    own colour, blending at the part's edge. Every click is one Undo step."""
    WHAT = "its colours"

    def __init__(self, win, key):
        super().__init__(win, key, title="Colours in which parts of the movie")

    def attach(self):
        self.win._colour_parts = self

    def shown_in(self, p):
        return lk.colour_by_in(self.win.spec, self.key, p)

    def apply(self, show):
        if lk.set_colour_parts(self.win.spec, self.key, show):
            self.win.editor.commit()

    def sentence(self):
        parts = self._parts(); ids = [p["id"] for p in self.win.spec.get("shots") or []]
        on = [ids.index(p["id"]) + 1 for p in parts if self.shown_in(p)]
        if len(on) == len(parts):
            return "Coloured by the measurement in every part."
        if not on:
            return "Coloured by the measurement in no part: it keeps its own colour everywhere."
        return ("Coloured by the measurement in part" + ("s " if len(on) > 1 else " ") + ", ".join(map(str, on))
                + "; its own colour in the others.")


def FlowLayoutOf(w):
    from .gui_widgets import FlowLayout
    lay = FlowLayout(w); lay.setContentsMargins(0, 0, 0, 0)
    return lay


class Look35Controls(QtC.QObject):
    """The look's own settings (3.5): background, soft shadows, outlines, see-through membranes and depth fade; a look
    chosen in the gallery sets them at once, and each can then be changed (the look is then your own). 3.7: in the
    Look page of the inspector, sections Membranes, Shadows (soft shadows), Outlines, Depth and colour."""

    def __init__(self, win, secs):
        super().__init__(win); self.win = win

        def combo(items, key, tip, n=8):
            cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(n)
            for t, d in items:
                cb.addItem(t, d)
            cb.setToolTip(tip); cb.activated.connect(lambda j: self.set(**{key: cb.itemData(j)}))
            return cb
        # membranes
        self.group, f = secs["membranes"]; self.mem_form = f
        self.membranes = QtW.QComboBox(); self.membranes.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.membranes.setMinimumContentsLength(10)
        for t, d in lk.MEMBRANE_LOOKS:
            self.membranes.addItem(t, d)
        self.membranes.setToolTip("Structures ticked 'Treat as membrane' (Structures step): in their own colour, pale and see-through "
                                  "so what is behind or inside them shows, or solid cream like a ceramic model")
        self.membranes.activated.connect(lambda j: self.set_membranes(self.membranes.itemData(j)))
        self.mem_col = QtW.QPushButton(); self.mem_col.setFixedSize(30, 22)
        self.mem_col.setToolTip("Choose the colour of the membranes from a colour wheel (solid or see-through)")
        self.mem_col.clicked.connect(self.pick_membrane_colour)
        f.addRow("Show as", _row(self.membranes, self.mem_col))
        self.glass_op = _slider(5, 100, lambda v: f"{v} %", lambda v: self.set(glass_opacity=v / 100))
        self.glass_op.s.setToolTip("How solid the see-through membranes look")
        f.addRow("Opacity", self.glass_op)
        self.glass_line = combo(lk.GLASS_OUTLINES, "glass_outline", "Outlines of see-through membranes: every edge, only their outer "
                                "edge (no lines across them where they fold or where something lies behind), or none")
        f.addRow("See-through edges", self.glass_line)
        self.smooth_mem = QtW.QCheckBox("Smoother membrane surfaces")
        self.smooth_mem.setToolTip("Takes away the bumps and ridges a segmentation leaves on membranes (every structure ticked "
                                   "'Treat as membrane'). Each structure's own setting is 'Smoother surface' in the Structures step")
        self.smooth_mem.toggled.connect(self.set_smooth_membranes)
        f.addRow(self.smooth_mem)
        self.mem_note = QtW.QLabel("No structure is a membrane. Tick 'Treat as membrane' for one in the Structures step.")
        self.mem_note.setStyleSheet(DIM); self.mem_note.setWordWrap(True); f.addRow(self.mem_note)
        # soft shadows (the shadows on the slice and between structures follow, from LookControls)
        g, f = secs["shadows"]; subhead(f, "Soft shadows")
        self.shadow = combo(lk.SHADOW_LEVELS, "shadow", "Soft shadows in creases and between neighbours. They do not change with "
                            "the camera, so they never flicker. Clip boxes and cuts do not change them.")
        self.reach = combo(lk.REACHES, "reach", "How far the soft shadows reach")
        f.addRow("Amount", self.shadow); f.addRow("Reach", self.reach)
        self.shadow_steps = QtW.QCheckBox("In two flat steps")  # PLAN-looks 3 (Cel shading)
        self.shadow_steps.setToolTip("The soft shadows drawn as one flat darker shade instead of a smooth fade, like an "
                                     "animated film")
        self.shadow_steps.toggled.connect(lambda v: self.set(shadow_steps=2 if v else 0)); f.addRow(self.shadow_steps)
        # outlines
        g, f = secs["outlines"]
        self.outline = combo(lk.OUTLINES, "outline", "Dark outlines around every structure (the same width in the preview and the movie)")
        self.ocol = combo(lk.OUTLINE_COLOURS, "outline_colour", "Colour of the outlines. Glowing: each structure's own colour "
                                                                  "with a soft halo (best on black). Ink line: a dark "
                                                                  "shade of each colour as drawn")
        f.addRow("Outlines", self.outline); f.addRow("Colour", self.ocol)
        self.outer = _slider(100, 300, lambda v: f"{v} %", lambda v: self.set(outline_outer=v / 100))  # PLAN-looks 4
        for w in (self.outer, self.outer.s):
            w.setToolTip("Thicker outline round the outside: the line round each structure's outer edge, as a share of "
                         "the lines inside it (100 % = the same)")
        f.addRow("Round the outside", self.outer)
        self.between = QtW.QCheckBox("Also between touching structures")
        self.between.setToolTip("Outlines where two structures touch at the same depth (draws each frame twice)")
        self.between.toggled.connect(lambda v: self.set(between=bool(v))); f.addRow(self.between)
        self.outline_small = QtW.QCheckBox("Keep small objects in colour")  # (after stage A)
        self.outline_small.setToolTip("On objects too small for the outline, such as ribosomes in an overview, the line "
                                      "goes round the outside only, so the object keeps its own colour")
        self.outline_small.toggled.connect(lambda v: self.set(outline_small=bool(v))); f.addRow(self.outline_small)
        # depth and colour
        g, f = secs["depth"]
        self.fade = combo(lk.FADES, "depth_fade", "Far things fade towards the background: gives depth")
        f.addRow("Depth fade", self.fade)
        self.material = combo(lk.MATERIALS, "material", "Ceramic: bright and matte with a broad soft sheen, like a porcelain "
                                                        "model", 10)
        f.addRow("Surface", self.material)
        from .gui_looks35 import ShadingRows  # PLAN-looks: the new look settings (light in steps, light from)
        self.depth_form = f; self.shading = ShadingRows(self, f, secs["tomogram"][1])
        from .gui_paint import PaintRows  # PLAN-looks 8 (Painted)
        self.paint = PaintRows(self, f)
        self.pastel = QtW.QCheckBox("Paler colours")
        self.pastel.setToolTip("Colours mixed a little towards white, as on a ceramic model")
        self.pastel.toggled.connect(lambda v: self.set(pastel=bool(v)))
        self.richer = QtW.QCheckBox("Richer colours on white backgrounds")
        self.richer.setToolTip("Colours from Dragonfly can look washed out on white: a little more saturated and darker")
        self.richer.toggled.connect(lambda v: self.set(richer=bool(v)))
        self.fit_bg = QtW.QCheckBox("Suit colours to the background")  # 2026-12-23
        self.fit_bg.setToolTip("Colours that would hardly show on the background are made just dark enough (on white) or "
                               "light enough (on black), and so are see-through membranes and outlines. Off: the colours "
                               "exactly as chosen.")
        self.fit_bg.toggled.connect(lambda v: self.set(fit_background=bool(v)))
        self.matte = QtW.QCheckBox("Matte lighting")
        self.matte.setToolTip("A light from the viewer and a soft fill light from the upper left, with little shine "
                              "(with the Default lighting)")
        self.matte.toggled.connect(lambda v: self.set(lighting=bool(v)))
        for cb in (self.pastel, self.richer, self.fit_bg, self.matte):
            f.addRow(cb)
        # 2026-12-13: the structures' colours lighter / darker, stronger / greyer (for the whole movie)
        self.bright = _slider(int(100 * lk.BRIGHTNESS[0]), int(100 * lk.BRIGHTNESS[1]), lambda v: f"{v} %",
                              lambda v: self.set(brightness=v / 100.0))
        self.bright.setToolTip("Makes every structure's colour lighter (above 100 %) or darker (below 100 %)")
        self.bright.s.setToolTip(self.bright.toolTip())
        self.strength = _slider(int(100 * lk.COLOUR_STRENGTH[0]), int(100 * lk.COLOUR_STRENGTH[1]), lambda v: f"{v} %",
                                lambda v: self.set(colour_strength=v / 100.0))
        self.strength.setToolTip("Makes every structure's colour stronger (above 100 %) or greyer (below 100 %; 0 % = grey)")
        self.strength.s.setToolTip(self.strength.toolTip())
        f.addRow("Colour brightness", self.bright)  # (not "Brightness": the Lighting section's light has that name)
        f.addRow("Colour strength", self.strength)

    def set_membranes(self, how):
        self.set(glass=how == "glass", membrane_colour=lk.solid_colour(self.win.spec) if how == "cream" else None)

    def pick_membrane_colour(self):
        w = self.win
        if w.spec is None:
            return
        L = lk.style35(w.spec); glass = bool(L["glass"])
        cur = L["glass_colour"] if glass else (L["membrane_colour"] or lk.solid_colour(w.spec))
        c = QtW.QColorDialog.getColor(QtG.QColor(cur), w, "Colour of the membranes")
        if not c.isValid():
            return
        if glass:
            self.set(glass_colour=c.name())
        else:
            self.set(membrane_colour=c.name(), solid_colour=c.name())

    def choose(self, name):
        w = self.win
        if w.spec is None or name not in lk.LOOK_PRESETS:
            self.sync(); return
        lk.apply_look(w.spec, name)
        L = lk.style35(w.spec); ds = getattr(w.st, "ds", None)
        if float(L.get("family_pull") or 0) > 0 and not L.get("families") and ds is not None:
            group_families(w.spec, ds)  # (PLAN-looks 8: a look that draws families together starts grouped)
        w.build_controls(); w.schedule()

    def set(self, **kw):
        w = self.win
        if w.spec is None:
            return
        lk.set_look(w.spec, **kw); self.sync(); w.schedule()
        if hasattr(w, "presets"):  # the gallery: the look is now your own
            w.presets.sync()

    def _membrane_keys(self):
        w = self.win
        out = []
        for c in (w.info or {}).get("structures", []):
            name = (w.spec["classes"].get(c["key"]) or {}).get("name", c.get("name", ""))
            if lk.is_membrane(w.spec, c["key"], name):
                out.append(c["key"])
        return out

    def set_smooth_membranes(self, on):
        """Smoother surfaces ('more') for every membrane, or back to none; the surfaces are rebuilt a moment later."""
        w = self.win
        if w.spec is None:
            return
        for key in self._membrane_keys():
            sc = w.spec["classes"].setdefault(key, {})
            if bool(on) != bool(sc.get("soften")):
                w._param_changed(key, "soften", 2 if on else 0)

    def sync(self):
        w = self.win
        if w.spec is None:
            return
        L = lk.style35(w.spec)
        mem = self._membrane_keys()
        _quiet(self.smooth_mem, lambda: self.smooth_mem.setChecked(bool(mem) and all(
            (w.spec["classes"].get(k) or {}).get("soften") for k in mem)))
        self.smooth_mem.setEnabled(bool(mem)); self.mem_note.setVisible(not mem)
        for cb, v in ((self.shadow, L["shadow"]), (self.reach, L["reach"]), (self.outline, L["outline"]),
                      (self.ocol, L["outline_colour"]), (self.fade, L["depth_fade"]),
                      (self.membranes, lk.membrane_look(L)), (self.glass_line, L["glass_outline"]), (self.material, L["material"])):
            _quiet(cb, lambda cb=cb, v=v: cb.setCurrentIndex(max(0, cb.findData(v))))
        for cb, v in ((self.outline_small, L.get("outline_small", False)), (self.between, L["between"]), (self.pastel, L["pastel"]), (self.richer, L["richer"]), (self.fit_bg, L.get("fit_background", False)), (self.matte, L["lighting"])):
            _quiet(cb, lambda cb=cb, v=v: cb.setChecked(bool(v)))
        _quiet(self.shadow_steps, lambda: self.shadow_steps.setChecked(int(L.get("shadow_steps", 0)) >= 2))
        self.shadow_steps.setEnabled(L["shadow"] != "none"); self.shading.sync(L); self.paint.sync(L)
        _setv(self.outer, 100 * float(L.get("outline_outer", 1.0))); self.outer.setEnabled(L["outline"] != "off")
        lab = self.depth_form.labelForField(self.fade)  # PLAN-looks 6: on paper, far things fade into the paper
        if lab is not None:
            lab.setText("Fade into the paper" if L["background"] in lk.PAPERS else "Depth fade")
        _setv(self.glass_op, 100 * float(L["glass_opacity"])); self.mem_form.setRowVisible(self.glass_op, bool(L["glass"]))
        _setv(self.bright, 100 * float(L.get("brightness", 1.0))); _setv(self.strength, 100 * float(L.get("colour_strength", 1.0)))
        mode = lk.membrane_look(L); self.mem_col.setVisible(mode != "own")
        col = L["glass_colour"] if mode == "glass" else (L["membrane_colour"] or lk.solid_colour(w.spec))
        self.mem_col.setStyleSheet(swatch_css(col))
        self.mem_form.setRowVisible(self.glass_line, bool(L["glass"]))
        self.reach.setEnabled(L["shadow"] != "none"); self.ocol.setEnabled(L["outline"] != "off"); self.between.setEnabled(L["outline"] != "off")
        self.outline_small.setEnabled(L["outline"] != "off")
        if getattr(w, "levels", None) is not None:
            w.levels.apply("look")  # (an advanced setting that was changed shows)


def _row(*ws):
    w = QtW.QWidget(); h = QtW.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
    for x in ws:
        h.addWidget(x)
    h.addStretch(1)
    return w


def membrane_row(win, form, key, name, label="In the look"):
    """'Treat as membrane' of one structure (Structures step): see-through with the Glass looks."""
    cb = QtW.QCheckBox("Treat as membrane"); cb.setChecked(lk.is_membrane(win.spec, key, name))
    cb.setToolTip("Tick it for a membrane: the Look step's Membranes settings (see-through, cream, smoother) then apply to this structure")

    def put(on):
        win.spec["classes"].setdefault(key, {})["membrane"] = bool(on); win.schedule()
        if hasattr(win, "look35"):
            win.look35.sync()  # "smoother membrane surfaces" counts the membranes
    cb.toggled.connect(put)
    c = win.spec["classes"].get(key, {})
    sh = QtW.QCheckBox("soft shadows"); sh.setChecked(not c.get("no_shadow"))
    sh.setToolTip("Soft shadows of the Look on this structure (untick to draw it without them, in the whole movie)")
    ol = QtW.QCheckBox("outline"); ol.setChecked(not c.get("no_outline"))
    ol.setToolTip("Outlines of the Look around this structure (untick to draw it without one, in the whole movie)")

    def flag(name, on):
        sc = win.spec["classes"].setdefault(key, {})
        if on:
            sc.pop(name, None)
        else:
            sc[name] = True
        win.schedule()
    sh.toggled.connect(lambda on: flag("no_shadow", on)); ol.toggled.connect(lambda on: flag("no_outline", on))
    col = QtW.QWidget(); v = QtW.QVBoxLayout(col); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
    for w in (cb, sh, ol):  # 3.7: one under the other, so the inspector stays narrow
        v.addWidget(w)
    form.addRow(label, col) if label else form.addRow(col)
