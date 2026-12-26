"""PLAN-3.7 Phase 11 in the window: a part's "Move an object" rows and "How hidden structures go"."""
import copy

import numpy as np
from PySide6 import QtWidgets as QtW

from . import gui_clicks as clk
from . import objects as ob
from .gui_widgets import flow_row
from .objects import move_of


def _combo(items, current, tip):
    cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    cb.setMinimumContentsLength(10)  # (without it the boxes shrank to an unreadable 30 px in the inspector)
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
        part = panel.part(pid)
        if part is None:  # (the part is gone meanwhile, for example by Undo)
            return
        cur = copy.deepcopy(part.get("object_move") or ob.new_move([])); fn(cur)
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
                  "Turn: by the angle, and they stay turned in the parts after it. Spin: whole turns. Rock: back and forth. "
                  "Lift out: they rise out of the tomogram, turn, and come back. Explode: each object moves away from "
                  "the middle of them all, and back. Fade away: they peel away, showing what is behind them.")
    kind.activated.connect(lambda i: change(lambda o: o.setdefault("move", {}).__setitem__("kind", kind.itemData(i)), True))
    axis = _combo([("around Z", "z"), ("around X", "x"), ("around Y", "y"), ("around its own long axis", "own")],
                  m["move"]["axis"] if m["move"]["axis"] in ("x", "y", "z", "own") else "z",
                  "The axis they turn around, through their middle. Its own long axis: a model's long axis as it is "
                  "placed, else the longest direction of the first object")
    axis.activated.connect(lambda i: change(lambda o: o.setdefault("move", {}).__setitem__("axis", axis.itemData(i))))
    k0 = m["move"]["kind"]
    if k0 == "fade":  # 2026-12-17: peel away the objects clicked
        form.addRow("Move", kind)
        back = QtW.QCheckBox("Come back at the end"); back.setChecked(m["back"])
        back.setToolTip("Off: they fade away over the whole part and stay gone in the parts after it, until another part "
                        "moves them. On: they fade out, then come back before the part ends.")
        back.toggled.connect(lambda on: change(lambda o: o.__setitem__("back", bool(on))))
        form.addRow("", back); return
    if k0 in ("lift", "explode"):  # after PLAN-3.7 (11.5)
        _lift_rows(m, kind, change, form); _note(form); return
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
    form.addRow("Move", kind); form.addRow("Axis", axis)  # one setting per row: side by side they were cut off
    form.addRow("Turns" if m["move"]["kind"] == "spin" else "How far", ws[2])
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
    form.addRow("Cut", cut); form.addRow("Speed", speed)
    _note(form)


def spin_model(win, key):
    """Spin it in this part (a model's settings): the selected part turns the model once about its own long axis
    (2026-12-19). W-15: where that can't be seen, or the part is locked, it says so and changes nothing."""
    from .parts import class_spec, hidden_in
    pid = win.selected_part; part = win.parts_panel.part(pid) if pid else None
    if part is None or part.get("type") in ("card", "clip"):
        win.say("Select the part that should spin the model first (on the timeline).", "err"); return
    if win.editor.is_locked(pid):
        return
    n = [p["id"] for p in win.spec["shots"]].index(pid) + 1; k = win.st.ds.id_of(key)
    if key in hidden_in(part):
        win.say(f"The model is hidden in part {n}, so it can't spin there. Tick part {n} under In which parts of the movie "
                "first, or choose another part.", "err"); return
    if not ((win.spec["classes"].get(key) if k is None else class_spec(win.spec, win.st.ds, k)) or {}).get("show", True):
        win.say("The model is hidden in the whole movie, so it can't spin. Open its eye in the Structures step first.", "err"); return
    win.parts_panel.set(pid, "object_move", ob.new_move([(key, None)], kind="spin", axis="own"), rebuild=True)
    m = move_of(win.parts_panel.part(pid))
    if m is not None and m["items"] == [(key, None)]:  # (else: Cancel in the question about a split part)
        win.say("This part now spins the model about its own axis. Its settings say how.", "ok")


def _note(form):
    note = QtW.QLabel("They are drawn without soft shadows while they move; arrows pinned to them follow.")
    note.setWordWrap(True)
    from .gui_theme import DIM
    note.setStyleSheet(DIM); form.addRow(note)


def _lift_rows(m, kind, change, form):
    """11.5: Lift out (how high, the turn while up, a shadow) and Explode (how far); both: come back at the end."""
    lift = m["move"]["kind"] == "lift"
    far = QtW.QDoubleSpinBox(); far.setRange(0.2, 10.0); far.setSingleStep(0.1); far.setDecimals(1)
    far.setSuffix(" × its height" if lift else " × its distance")
    far.setValue(m["height"] if lift else m["far"])
    far.setToolTip("How high they rise, in their own heights" if lift else
                   "How far each object moves, in its distance from the middle of them all (1: twice as far out as it is)")
    far.editingFinished.connect(lambda: change(lambda o: o.__setitem__("height" if lift else "far", float(far.value()))))
    ws = [kind, far]
    if lift:
        ang = QtW.QSpinBox(); ang.setRange(0, 720); ang.setSuffix("° turn"); ang.setValue(int(round(m["angle"])))
        ang.setToolTip("How far they turn around Z while they are up (0: no turn)")
        ang.editingFinished.connect(lambda: change(lambda o: o.__setitem__("angle", float(ang.value()))))
        ws.append(ang)
    form.addRow("Move", kind); form.addRow("How high" if lift else "How far", far)  # one per row (side by side: cut off)
    if lift:
        form.addRow("Turn", ang)
    back = QtW.QCheckBox("Go back at the end"); back.setChecked(m["back"])
    back.setToolTip("Back in their place at the end of the part; off: they stay " + ("up" if lift else "apart")
                    + " in the parts after it, until another part moves them")
    back.toggled.connect(lambda on: change(lambda o: o.__setitem__("back", bool(on))))
    ws = [back]
    if lift:
        sh = QtW.QCheckBox("Shadow on the slice"); sh.setChecked(m["shadow"])
        sh.setToolTip("A soft shadow on the slice below them while they are up (the Look step's slice shadows, when on, "
                      "already show one)")
        sh.toggled.connect(lambda on: change(lambda o: o.__setitem__("shadow", bool(on))))
        ws.append(sh)
    for w in ws:
        form.addRow("", w)


def go_row(panel, pid, p, form):
    """11.4: how the structures this part hides go (and come back)."""
    from .storyboard import hidden_in
    if p.get("type") == "focus" or not hidden_in(p):
        return
    cb = _combo(ob.GO_STYLES, ob.go_of(p), "How the structures this part hides go, and come back after it: fade (as "
                "always), shrink towards their middle, sink into the slice, or pop (at once)")
    cb.activated.connect(lambda i: panel.set(pid, "go", None if cb.itemData(i) == "fade" else cb.itemData(i)))
    form.addRow("Hidden ones go by", cb)
