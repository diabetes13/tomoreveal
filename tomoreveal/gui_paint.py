"""PLAN-looks Phase 8: the window's rows of the Painted look's settings (Look step, section Depth and colour) and the
colour family of one structure (Structures step, section In the look). Every change goes through Look35Controls.set,
so the look becomes your own ("Custom") unless the values still match a look; a structure's family is not part of the
look (look.set_family)."""
from PySide6 import QtGui as QtG
from PySide6 import QtWidgets as QtW

from . import look as lk
from .gui_look import _quiet, _setv, _slider

PAINT_KEYS = ("granulation", "edge_pool", "outline_wobble", "paper")
PAINTED_RESOLUTION = 12.0  # Å: models' molecular surface in the Painted look (PLAN-looks 8.6: 10-15 Å)
MOLECULES_HINT = "To fill the scene with molecules, add models (Data ▸ Models), for example from a particle list."


def painted_anywhere(spec):
    """Does the movie, or one of its parts, use a painted look?"""
    if spec is None:
        return False
    from .frame_passes import part_look
    from .look import part_style35
    return any(painted(part_style35(spec, part_look(p))) for p in (spec.get("shots") or []) + [{}])


def painted(L):
    """Does the look use paint (so its rows are shown)?"""
    return L.get("palette") == "watercolour" or float(L.get("family_pull") or 0) > 0 or \
        any(float(L.get(k) or 0) > 0 for k in PAINT_KEYS)


class PaintRows:
    """Paint texture, Darker at the edges, Ink wobble, Shadow colour, Paper texture, Texture and Colour families."""

    def __init__(self, look35, form):
        self.look35 = look35; self.form = form

        def pct(key, label, tip):
            w = _slider(0, 100, lambda v: f"{v} %", lambda v: look35.set(**{key: v / 100}))
            for x in (w, w.s):
                x.setToolTip(tip)
            form.addRow(label, w)
            return w
        self.texture = pct("granulation", "Paint texture", "Paint texture: uneven paint on the structures, like pigment "
                           "settling in watercolour. It stays on the structures while the camera moves (0 % = none)")
        self.wet = pct("edge_pool", "Darker at the edges", "Darker paint along the inside of each shape's edge, where "
                       "watercolour pools as it dries (0 % = none)")
        self.wobble = pct("outline_wobble", "Ink wobble", "Ink outlines of uneven width, thicker in some stretches and "
                          "thinner in others, as drawn with a pen (0 % = even lines)")
        self.cool = pct("band_hue", "Cool shadows", "Shadow colour: the darker steps of each colour turn bluer and the "
                        "light steps a little warmer, as painters do (0 % = just darker)")
        self.grain = pct("paper", "Paper texture", "A faint grain over the whole picture, like the paper the picture is "
                         "painted on. Left out of transparent movies (0 % = none)")
        self.motion = QtW.QComboBox(); self.motion.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.motion.setMinimumContentsLength(10)
        for t, d in lk.TEXTURE_MOTIONS:
            self.motion.addItem(t, d)
        self.motion.setToolTip("The paint texture in a movie: it stays on the structures, or is painted afresh 8 times a "
                               "second, which flickers like hand-drawn animation")
        self.motion.activated.connect(lambda j: look35.set(texture_motion=self.motion.itemData(j)))
        form.addRow("Texture in movies", self.motion)
        self.group = QtW.QPushButton("Group automatically")
        self.group.setToolTip("Colour families: puts every structure into a family by its name (membranes; filaments; "
                              "vesicles and organelles; models), and each family's colours are drawn towards one hue. "
                              "A structure's own family is in its settings (Structures step, In the look)")
        self.group.clicked.connect(self.group_now)
        form.addRow("Colour families", self.group)
        from .gui_theme import DIM
        self.hint = QtW.QLabel(MOLECULES_HINT); self.hint.setWordWrap(True); self.hint.setStyleSheet(DIM)
        form.addRow(self.hint)  # PLAN-looks 8.6 (no molecules are made up: only models the user adds)
        self.rows = (self.texture, self.wet, self.wobble, self.cool, self.grain, self.motion, self.group, self.hint)

    def group_now(self):
        w = self.look35.win
        if w.spec is None or getattr(w.st, "ds", None) is None:
            return
        lk.group_families(w.spec, w.st.ds); sync_families(w); w.schedule()

    def sync(self, L):
        on = painted(L)
        for r in self.rows:
            self.form.setRowVisible(r, on)
        self.form.setRowVisible(self.cool, on and L.get("shading") == "bands")
        self.form.setRowVisible(self.group, on and float(L.get("family_pull") or 0) > 0)
        for w, k in ((self.texture, "granulation"), (self.wet, "edge_pool"), (self.wobble, "outline_wobble"),
                     (self.cool, "band_hue"), (self.grain, "paper")):
            _setv(w, 100 * float(L.get(k) or 0))
        _quiet(self.motion, lambda: self.motion.setCurrentIndex(max(0, self.motion.findData(L.get("texture_motion", "stuck")))))
        sync_families(self.look35.win)


def family_row(win, form, key):
    """A structure's colour family: a choice of family and the family's hue from a colour wheel. The row shows only in a
    look that draws the families' colours together (sync_families)."""
    cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    cb.setMinimumContentsLength(10)
    cb.setToolTip("Colour family: structures in one family are drawn in colours near one hue (in the Painted look). "
                  "Group automatically (Look step) leaves a family chosen here as it is")
    hue = QtW.QPushButton(); hue.setFixedSize(30, 22)
    hue.setToolTip("Choose the family's colour from a colour wheel (every structure in the family moves towards it)")

    def put(j):
        lk.set_family(win.spec, key, cb.itemData(j)); sync_families(win); win.schedule()

    def pick():
        name = cb.currentData()
        if name is None:
            return
        fam = (lk.style35(win.spec).get("families") or {}).get(name) or {}
        h = ask_hue(win, float(fam.get("hue", dict(lk.FAMILIES).get(name, 0.0))))
        if h is None:
            return
        if lk.family_of(win.spec, key) != name:
            lk.set_family(win.spec, key, name)
        lk.set_family_hue(win.spec, name, h); sync_families(win); win.schedule()
    cb.activated.connect(put); hue.clicked.connect(pick)
    row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(cb, 1); h.addWidget(hue)
    form.addRow("Colour family", row)
    win._family_cb = getattr(win, "_family_cb", {}); win._family_cb[key] = (cb, hue, form, row)
    sync_families(win, only=key)
    return cb


def sync_families(win, only=None):
    """Every structure's Colour family row: shown only in a look that pulls colours towards their family, with the
    family it is in now and the family's hue."""
    if win.spec is None:
        return
    L = lk.style35(win.spec); on = float(L.get("family_pull") or 0) > 0; fams = L.get("families") or {}
    names = [n for n, _ in lk.FAMILIES] + [n for n in fams if n not in dict(lk.FAMILIES)]
    rows = getattr(win, "_family_cb", {})
    for key, (cb, hue, form, row) in list(rows.items()):
        if only is not None and key != only:
            continue
        try:
            form.setRowVisible(row, on)
        except RuntimeError:  # (its structure's settings were made again)
            rows.pop(key, None); continue
        if [cb.itemData(i) for i in range(cb.count())] != [None] + names:
            _quiet(cb, lambda cb=cb: (cb.clear(), cb.addItem("none", None), [cb.addItem(n, n) for n in names]))
        cur = lk.family_of(win.spec, key)
        _quiet(cb, lambda cb=cb, cur=cur: cb.setCurrentIndex(max(0, cb.findData(cur))))
        hd = (fams.get(cur) or {}).get("hue", dict(lk.FAMILIES).get(cur)) if cur else None
        hue.setEnabled(cur is not None)
        c = QtG.QColor.fromHsvF((float(hd) % 360) / 360.0, 0.55, 0.85) if hd is not None else QtG.QColor("#cccccc")
        hue.setStyleSheet(f"background:{c.name()}; border:1px solid palette(mid); border-radius:3px; "
                          "min-height: 0px; min-width: 0px; padding: 0px")


def ask_hue(win, hue):
    """The colour wheel for a family's hue (degrees); tests replace it. Returns degrees or None."""
    c = QtW.QColorDialog.getColor(QtG.QColor.fromHsvF((hue % 360) / 360.0, 0.55, 0.85), win, "Colour of the family")
    if not c.isValid():
        return None
    h = c.hsvHueF()
    return None if h < 0 else 360.0 * h
