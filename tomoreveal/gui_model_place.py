"""The boxes with a model's position and rotation in its settings, and boxes that count only when their number was
changed (W-10: a click in and out of one rounded the others and marked a fitted model as moved by hand)."""
import numpy as np
from PySide6 import QtWidgets as QtW

from . import models as M


def on_change(box, fn):
    """Call fn(value) when an edit of this number box ends with another number than it had before."""
    had = [box.value()]

    def ended():
        v = box.value()
        if v != had[0]:
            had[0] = v; fn(v)
    box.editingFinished.connect(ended)


def _angles(place):
    """(X, Y, Z) degrees of a place's rotation (R = Rz Ry Rx)."""
    R = M.rot_of(place)
    y = float(np.degrees(np.arcsin(-np.clip(R[2, 0], -1, 1))))
    if abs(R[2, 0]) < 0.9999:
        x = float(np.degrees(np.arctan2(R[2, 1], R[2, 2]))); z = float(np.degrees(np.arctan2(R[1, 0], R[0, 0])))
    else:
        x = float(np.degrees(np.arctan2(-R[1, 2], R[1, 1]))); z = 0.0
    return x, y, z


def _from_angles(x, y, z):
    from . import orient
    R = orient.rotation("z", z) @ orient.rotation("y", y) @ orient.rotation("x", x)
    return [round(float(v), 6) for v in orient.from_matrix(R)]


def _by_hand(place, **kw):
    """The place with these changes made by hand: it no longer stands on anything, and a fit is marked as moved."""
    p = {**place, **kw}; p.pop("on", None)
    if p.get("fit"):
        p["fit"] = {**p["fit"], "moved": True}
    return p


def position_row(win, form, mid, place, put_place):
    """x, y, z of the model's middle: the one typed is set, the other two keep their exact numbers."""
    from .gui_widgets import flow_row
    c = place.get("centre") or [0.0, 0.0, 0.0]; pos = win._model_pos = []

    def moved(i, v):
        mm = M.find(win.spec, mid)
        if mm is not None:
            old = mm.get("place") or {}; at = list(old.get("centre") or [s.value() for s in pos]); at[i] = float(v)
            p = _by_hand(old, centre=at); p.pop("along", None); p.setdefault("rot", [1.0, 0.0, 0.0, 0.0]); put_place(p)
    for i, n in enumerate("xyz"):
        s = QtW.QDoubleSpinBox(); s.setRange(-100000, 100000); s.setDecimals(1); s.setPrefix(f"{n} "); s.setValue(float(c[i]))
        s.setToolTip(f"Where the model's middle is, along {n.upper()} (voxels of the volume as shown)"); pos.append(s)
        on_change(s, lambda v, i=i: moved(i, v))
    form.addRow("Position", flow_row(*pos))
    return pos


def rotation_row(win, form, mid, place, put_place, pos):
    """The angles about X, Y, Z: the one typed is set, the other two keep their exact numbers."""
    from .gui_widgets import flow_row
    ang = _angles(place); rot = win._model_rot = []

    def turned(i, v):
        mm = M.find(win.spec, mid)
        if mm is not None:
            old = mm.get("place") or {}; now = list(_angles(old)); now[i] = float(v)
            put_place(_by_hand(old, rot=_from_angles(*now), centre=old.get("centre") or [s.value() for s in pos]))
    for i, n in enumerate("XYZ"):
        s = QtW.QDoubleSpinBox(); s.setRange(-180, 180); s.setDecimals(0); s.setSingleStep(15); s.setPrefix(f"{n} "); s.setSuffix(" °")
        s.setValue(round(ang[i])); s.setToolTip(f"The model's rotation about the volume's {n} axis"); rot.append(s)
        on_change(s, lambda v, i=i: turned(i, v))
    form.addRow("Rotation", flow_row(*rot))
