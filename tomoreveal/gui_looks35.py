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
        steps = kind == "bands"
        for w in (self.steps, self.softness, self.darkest):
            self.form.setRowVisible(w, steps)
        self.light_from.setEnabled(bool(L.get("lighting")))
        _quiet(self.highlight, lambda: self.highlight.setCurrentIndex(max(0, self.highlight.findData(L.get("highlight", "none")))))
        self.highlight.setEnabled(bool(L.get("lighting")))
        w = self.look35.win; keys = self._keys()
        _quiet(self.round_off, lambda: self.round_off.setChecked(bool(keys) and all(
            (w.spec["classes"].get(k) or {}).get("soften") == 3 for k in keys)))
        self.round_off.setEnabled(bool(keys))
