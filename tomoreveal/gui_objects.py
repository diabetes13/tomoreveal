"""PLAN-3.7 Phase 11 in the window: a part's "Move an object" rows and "How hidden structures go"."""
import copy

import numpy as np
from PySide6 import QtWidgets as QtW

from . import gui_clicks as clk
from . import objects as ob
from .gui_widgets import flow_row


def _combo(items, current, tip):
    cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    for t, d in items:
        cb.addItem(t, d)
    cb.setCurrentIndex(max(0, cb.findData(current))); cb.setToolTip(tip)
    return cb


def object_rows(panel, pid, p, form):
    """Move an object (close-ups, overviews, holds): which objects, how they turn, a cut fixed to them, the speed."""
    win = panel.win
    om = p.get("object_move") if isinstance(p.get("object_move"), dict) else None
    m = ob.move_of(p)

    def change(fn, rebuild=False):
        cur = copy.deepcopy(panel.part(pid).get("object_move") or ob.new_move([])); fn(cur)
        panel.set(pid, "object_move", cur, rebuild=rebuild)
    pick = QtW.QPushButton("Pick objects..." if not m else f"{len(m['items'])} picked: change...")
    pick.setToolTip("Click the objects that should move while everything else stays still (Shift-click: the whole structure)")
    pick.clicked.connect(lambda: win.clicks.start(clk.MoveObjects(pid)))
    if not m:
        form.addRow("Move an object", pick); return
    stop = QtW.QPushButton("Stop moving"); stop.setToolTip("The objects stay still in this part")
    stop.clicked.connect(lambda: panel.set(pid, "object_move", None, rebuild=True))
    form.addRow("Move an object", flow_row(pick, stop))
    kind = _combo([(ob.KIND_WORDS[k], k) for k in ob.KINDS], m["move"]["kind"], "How the objects move during this part. "
                  "Turn: by the angle, and they stay turned in the parts after it. Spin: whole turns. Rock: back and forth.")
    kind.activated.connect(lambda i: change(lambda o: o.setdefault("move", {}).__setitem__("kind", kind.itemData(i)), True))
    axis = _combo([("around Z", "z"), ("around X", "x"), ("around Y", "y")], m["move"]["axis"] if m["move"]["axis"] in ("x", "y", "z") else "z",
                  "The axis they turn around, through their middle")
    axis.activated.connect(lambda i: change(lambda o: o.setdefault("move", {}).__setitem__("axis", axis.itemData(i))))
    ws = [kind, axis]
    if m["move"]["kind"] == "spin":
        turns = QtW.QDoubleSpinBox(); turns.setRange(0.5, 10); turns.setSingleStep(0.5); turns.setSuffix(" turns")
        turns.setValue(float(m["move"].get("turns", 1.0))); turns.setToolTip("How many whole turns")
        turns.editingFinished.connect(lambda: change(lambda o: o.setdefault("move", {}).__setitem__("turns", float(turns.value()))))
        ws.append(turns)
    else:
        ang = QtW.QSpinBox(); ang.setRange(1, 360); ang.setSuffix("°"); ang.setValue(int(round(m["angle"])))
        ang.setToolTip("How far they turn (rock and wobble: how far to each side)")
        ang.editingFinished.connect(lambda: change(lambda o: o.__setitem__("angle", float(ang.value()))))
        ws.append(ang)
    form.addRow("Move", flow_row(*ws))
    cut = _combo([("no cut", "none"), ("cut in half, facing the camera", "plane")], "plane" if m.get("cut") else "none",
                 "Cut the objects in half with a plane fixed to them, so the cut piece turns with its inside showing "
                 "(the cut face is pale)")

    def set_cut(i):
        if cut.itemData(i) == "none":
            change(lambda o: o.__setitem__("cut", None)); return
        cam = win.st.ren.pl.camera if win.st.ren is not None else None
        t = np.asarray(cam.position, float) - np.asarray(cam.focal_point, float) if cam is not None else np.array([0, -1.0, 1.0])
        t = t / (np.linalg.norm(t) or 1.0)
        change(lambda o: o.__setitem__("cut", {"normal": [round(float(v), 4) for v in -t]}))  # keeps the far half
    cut.activated.connect(set_cut)
    speed = _combo([("gently", "gentle"), ("steadily", "steady")], m["ease"], "Gently: starts and stops slowly (turn and spin)")
    speed.activated.connect(lambda i: change(lambda o: o.__setitem__("ease", speed.itemData(i))))
    form.addRow("", flow_row(cut, speed))
    note = QtW.QLabel("They are drawn without soft shadows while they move; arrows pinned to them follow.")
    note.setWordWrap(True)
    from .gui_theme import DIM
    note.setStyleSheet(DIM); form.addRow(note)


def go_row(panel, pid, p, form):
    """11.4: how the structures this part hides go (and come back)."""
    from .storyboard import hidden_in
    if p.get("type") == "focus" or not hidden_in(p):
        return
    cb = _combo(ob.GO_STYLES, ob.go_of(p), "How the structures this part hides go, and come back after it: fade (as "
                "always), shrink towards their middle, sink into the slice, or pop (at once)")
    cb.activated.connect(lambda i: panel.set(pid, "go", None if cb.itemData(i) == "fade" else cb.itemData(i)))
    form.addRow("Hidden ones go by", cb)
