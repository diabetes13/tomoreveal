"""PLAN-looks: inspector rows of the new look settings (Look step, inspector page "look"). Phase 3: the light in flat
steps (Cel shading) and where the look's light comes from. Every change goes through Look35Controls.set, so the look
becomes your own ("Custom") unless the values still match a look."""
from PySide6 import QtWidgets as QtW

from . import look as lk
from .gui_look import _quiet, _setv, _slider

KINDS = (("smooth", "smooth"), ("in flat steps", "bands"), ("flat colour", "flat"))  # (shiny materials: Phase 7)


class ShadingRows:
    """Rows Light, Steps, Softness, Darkest step and Light from, in the section Depth and colour."""

    def __init__(self, look35, form):
        self.look35 = look35; self.form = form
        self.kind = QtW.QComboBox(); self.kind.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.kind.setMinimumContentsLength(10)
        for t, d in KINDS:
            self.kind.addItem(t, d)
        self.kind.setToolTip("How the light falls on the structures: a smooth fade from light to dark, a few flat shades "
                             "like an animated film, or each structure in its own colour with no light and shade")
        self.kind.activated.connect(lambda j: look35.set(shading=self.kind.itemData(j)))
        form.addRow("Light", self.kind)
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

    def sync(self, L):
        kind = L.get("shading", "smooth")
        if self.kind.findData(kind) < 0:  # (a kind offered in a later phase: shown as it is, not chosen here)
            self.kind.addItem(kind, kind)
        _quiet(self.kind, lambda: self.kind.setCurrentIndex(self.kind.findData(kind)))
        _quiet(self.steps, lambda: self.steps.setValue(int(L.get("bands", 3))))
        _setv(self.softness, 100 * float(L.get("band_edge", 0.03))); _setv(self.darkest, 100 * float(L.get("band_dark", 0.6)))
        _quiet(self.light_from, lambda: self.light_from.setCurrentIndex(max(0, self.light_from.findData(L.get("light_from", "front")))))
        steps = kind == "bands"
        for w in (self.steps, self.softness, self.darkest):
            self.form.setRowVisible(w, steps)
        self.light_from.setEnabled(bool(L.get("lighting")))
