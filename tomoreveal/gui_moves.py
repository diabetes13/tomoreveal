"""PLAN-3.7 Phase 9: the Camera movement rows of overviews and close-ups (kind, Axis, Centre, How far, How many) and
the clicks that set a turning centre or a direction of one's own. Each change is one Undo step (`PartsPanel.set_many`)."""
import numpy as np
from PySide6 import QtWidgets as QtW

from . import moves
from .gui_clicks import Mode

KINDS_OVERVIEW = (("still", "none"), ("turn by an angle, then stop", "turn"), ("spin (whole turns)", "spin"),
                  ("rock (back and forth)", "rock"), ("wobble (the axis circles)", "wobble"),
                  ("bank (tilt the picture and back)", "bank"))
KINDS_CLOSEUP = (("hold still", "none"), ("turn by an angle, then stop", "turn"), ("spin (orbit around it)", "spin"),
                 ("rock (back and forth)", "rock"), ("wobble (the axis circles)", "wobble"),
                 ("bank (tilt the picture and back)", "bank"), ("wiggle", "wiggle"))
AXIS_CHOICES = (("Z (up through the slices)", "z"), ("X", "x"), ("Y", "y"), ("the screen's up-down line", "screen"),
                ("the screen's side-to-side line", "screen_side"), ("the viewing direction", "view"))
OBJECT_AXIS = ("the object's own long axis", "object")
OWN_AXIS = ("my own direction…", "own")
CENTRES_OVERVIEW = (("middle of what is shown", "shown"), ("middle of the whole tomogram", "volume"), ("a point I click…", "point"))
CENTRES_CLOSEUP = (("middle of the objects", "object"), ("a point I click…", "point"))

KIND_TIPS = {
    "none": "The camera stays still.",
    "turn": "The camera turns by the angle below and stops there; the next part starts from the turned view.",
    "spin": "The camera keeps turning around the axis: one or more whole turns, ending where it began.",
    "rock": "The camera swings back and forth around the axis by the angle below and ends where it began.",
    "wobble": "The axis itself circles slowly, leaning by the angle below, like a coin settling; it starts and ends calmly.",
    "bank": "The picture tilts around the viewing direction by the angle below and comes back.",
    "wiggle": "Small calm circles of the viewing direction around the object (as before).",
}


def _combo(items, cur, fn, tip):
    from .gui_movie import _combo as combo
    cb = combo(items, cur, fn); cb.setToolTip(tip)
    return cb


def _num(lo, hi, value, fn, step, suffix, decimals, tip):
    sp = QtW.QDoubleSpinBox(); sp.setRange(lo, hi); sp.setSingleStep(step); sp.setDecimals(decimals); sp.setSuffix(suffix)
    sp.setValue(value); sp.setToolTip(tip); sp.setKeyboardTracking(False); sp.valueChanged.connect(fn)
    return sp


def set_move(panel, pid, extra=None, **change):
    """Change the part's move (kind, axis, turns, cycles): written with the older keys where they say the same, one
    Undo step. A new kind brings its own angle (Turn 90°, Rock 25° / 30°, Bank 15°, Wobble 10°); Turn starts and ends
    gently."""
    p = panel.part(pid)
    if p is None:
        return
    mv = dict(moves.move_of(p)); old_kind = mv["kind"]; mv.update(change)
    if mv["kind"] == "bank":
        mv["axis"] = "view"
    elif old_kind == "bank" and "axis" not in change:
        mv["axis"] = "z"
    if mv["kind"] in ("none", "wiggle"):
        mv["axis"] = "z"
    if mv["axis"] == "object" and p.get("type") != "focus":
        mv["axis"] = "z"
    if p.get("step_camera") and moves.step_move(p) is None:
        old_kind = "none"
        if "axis" not in change and mv["kind"] != "bank":  # (a step's first move turns around the screen's up-down
            mv["axis"] = "screen"                             # line, like ChimeraX's "turn y")
    up = moves.stored_step(mv) if p.get("step_camera") else moves.stored(p, mv)  # (2026-12-18: a step's own move)
    if mv["kind"] != old_kind and mv["kind"] in ("turn", "rock", "bank", "wobble"):
        up["angle"] = moves.default_angle(p, mv["kind"])
    if mv["kind"] == "turn" and old_kind != "turn":
        up["ease_start"] = "gentle"; up["ease_end"] = "gentle"
    if mv["kind"] in ("spin", "rock") and old_kind != mv["kind"]:  # one speed to the end (the user's choice); the
        up["ease_start"] = "sudden"; up["ease_end"] = "sudden"     # part's Slow down rows can still change it
    up.update(extra or {})
    panel.set_many(pid, up, rebuild=True)


def move_rows(panel, pid, p, form):
    """Camera movement, Axis (with a direction of one's own), Centre, How far and How many of an overview or a
    close-up. The rows shown follow the kind."""
    win = panel.win; focus = p.get("type") == "focus"; step = bool(p.get("step_camera"))
    mv = moves.move_of(p) if not step else (moves.step_move(p) or dict(moves.move_of({}), kind="none"))
    kind = mv["kind"]
    kinds = [k for k in (KINDS_CLOSEUP if focus else KINDS_OVERVIEW) if k[1] != "bank" or kind == "bank"]  # Bank:
    form.addRow("Camera movement", _combo(kinds, kind,  # rock around the viewing direction does the same (kept for old parts)
                                          lambda v: set_move(panel, pid, kind=v),
                                          "How the camera moves during this part. " + KIND_TIPS.get(kind, "")))
    if kind in ("none", "wiggle"):
        return
    if kind != "bank":
        items = AXIS_CHOICES + ((OBJECT_AXIS,) if focus else ()) + (OWN_AXIS,)
        cur = "own" if moves.custom_axis(mv["axis"]) is not None else mv["axis"]

        def pick_axis(v):
            if v == "own":
                q = panel.part(pid); m0 = moves.move_of(q)
                if moves.custom_axis(m0["axis"]) is None:  # start from the axis it had, as a direction
                    set_move(panel, pid, axis=[float(x) for x in np.round(_axis_now(win, q, m0["axis"]), 4)])
                return
            set_move(panel, pid, axis=v)
        form.addRow("Axis", _combo(items, cur, pick_axis,
                                   "The line the camera turns around: the tomogram's Z, X or Y; the screen's up-down or "
                                   "side-to-side line through the centre; the viewing direction; the object's longest "
                                   "direction (close-ups); or a direction of your own (typed, or two clicks)."))
        own = moves.custom_axis(mv["axis"])
        if own is not None:
            raw = [float(x) for x in mv["axis"]]

            def set_xyz(i, v):
                q = panel.part(pid); a = [float(x) for x in moves.move_of(q)["axis"]]; a[i] = float(v)
                if np.linalg.norm(a) > 1e-9:
                    set_move(panel, pid, axis=a)
            boxes = [_num(-1, 1, raw[i], lambda v, i=i: set_xyz(i, v), 0.1, "", 2, f"The {n} part of the direction "
                          "(only the direction counts, not the length)") for i, n in enumerate("xyz")]
            for b, n in zip(boxes, "xyz"):
                b.setPrefix(f"{n} ")
            two = QtW.QPushButton("Click two points"); two.setCheckable(True)
            two.setToolTip("Click two points in the preview (on structures or the slice): the second is put at the first one's height, and the camera turns around the "
                           "line through them. Esc cancels.")
            win.clicks.follow(two, lambda m: isinstance(m, AxisPoints) and m.part == pid)
            two.toggled.connect(lambda on: win.clicks.start(AxisPoints(pid)) if on else win.clicks.end())
            from .gui_movie import _hrow
            form.addRow("", _hrow(*boxes, two))
    if not step:  # (a step turns around what its own camera looks at)
        centres = CENTRES_CLOSEUP if focus else CENTRES_OVERVIEW
        c = p.get("centre")
        cur = "point" if moves.centre_point(c) is not None else (c if c in ("shown",) and not focus else ("object" if focus else "volume"))

        def pick_centre(v):
            if v == "point":
                win.clicks.start(TurnCentre(pid)); return
            panel.set_many(pid, {"centre": None if v in ("volume", "object") else v})
        form.addRow("Centre", _combo(centres, cur, pick_centre,
                                     "The point the camera turns around. If it is far from what is shown, things seem to circle "
                                     "around an empty point. 'A point I click' asks for a click on a structure or the slice."))
        pt = moves.centre_point(c)
        if pt is not None:
            lbl = QtW.QLabel(f"x {pt[0]:.0f}, y {pt[1]:.0f}, z {pt[2]:.0f}")
            again = QtW.QPushButton("Click a point"); again.setCheckable(True)
            again.setToolTip("Click a structure or the slice in the preview: the camera turns around that point. Esc cancels.")
            win.clicks.follow(again, lambda m: isinstance(m, TurnCentre) and m.part == pid)
            again.toggled.connect(lambda on: win.clicks.start(TurnCentre(pid)) if on else win.clicks.end())
            from .gui_movie import _hrow
            form.addRow("", _hrow(lbl, again))
    if kind in ("turn", "rock", "bank", "wobble"):
        hi = {"turn": 360, "rock": 180, "bank": 90, "wobble": 45}[kind]
        tips = {"turn": "How far the camera turns before it stops.", "rock": "How far the camera swings to each side.",
                "bank": "How far the picture tilts to each side.", "wobble": "How far the axis leans while it circles."}
        ang = _num(-hi if kind == "turn" else 1, hi, moves.angle_of(p, kind), lambda v: panel.set_many(pid, {"angle": float(v)}),
                   5, "°", 0, tips[kind] + (" A negative angle turns the other way." if kind == "turn" else ""))
        form.addRow("How far", ang)
    if kind == "spin":
        t = mv["turns"]
        n = QtW.QSpinBox(); n.setRange(1, 20); n.setValue(max(1, int(round(abs(t))))); n.setSuffix(" full turns")
        n.setKeyboardTracking(False); n.setToolTip("How many whole turns the camera makes during this part.")
        back = QtW.QCheckBox("the other way round"); back.setChecked(t < 0)
        back.setToolTip("Spin clockwise instead of anticlockwise (as seen along the axis).")
        n.valueChanged.connect(lambda v: set_move(panel, pid, turns=float(v) * (-1 if back.isChecked() else 1)))
        back.toggled.connect(lambda on: set_move(panel, pid, turns=float(n.value()) * (-1 if on else 1)))
        from .gui_movie import _hrow
        form.addRow("How many", _hrow(n, back))
    elif kind in ("rock", "wobble", "bank"):
        n = QtW.QSpinBox(); n.setRange(1, 10); n.setValue(max(1, int(round(mv["cycles"])))); n.setSuffix(" times")
        n.setKeyboardTracking(False)
        n.setToolTip("How many times it goes back and forth (rock, bank) or round (wobble) during this part.")
        n.valueChanged.connect(lambda v: set_move(panel, pid, cycles=float(v)))
        form.addRow("How many", n)


def _axis_now(win, part, axis):
    """The axis as a direction in the volume, from the camera of the part's first frame (for 'my own direction')."""
    from . import orient, storyboard as sb
    try:
        plan = getattr(getattr(getattr(win, "timeline", None), "canvas", None), "plan", None) or sb.build_plan(win.spec, win.st.ds)
        a, _ = sb.main_range(plan, part["id"])
        pose = plan.frames[a]["pose"]
        out = win.spec.get("output", {}); w, h = out.get("size", [1920, 1080])
        fr = sb.Framer(win.st.ds.shape, w / h, float(win.spec.get("style", {}).get("fov", 30)))
        b, u = orient.pose_axes(fr, pose)
    except Exception:
        b, u = np.array([0.0, -1.0, 1.0]) / np.sqrt(2), np.array([0.0, 0.0, 1.0])
    return moves.axis_vector(axis, b, u)


class TurnCentre(Mode):
    """'a point I click…' of a camera movement: the next click on a structure or the slice is the turning centre."""
    main = False
    message = "Click the point the camera should turn around (a structure or the slice). Esc cancels."

    def __init__(self, part):
        self.part = part

    def click(self, win, fx, fy):
        pt = win.st.ren.pick_point(fx, fy) if win.st.ren is not None else None
        if pt is None or win.parts_panel.part(self.part) is None:
            win.say("Nothing there. Click on a structure or on the slice.", "err"); return True
        win.clicks.end()
        win.parts_panel.set_many(self.part, {"centre": [round(float(v), 2) for v in pt]}, rebuild=True)
        win.say("The camera now turns around the point you clicked.", "ok")

    def ended(self, win):
        _refill(win, self.part)


def _refill(win, pid):
    """The open part's rows again (a drop-down showing 'a point I click…' goes back when no point was clicked)."""
    pp = win.parts_panel
    if pp.part(pid) is not None and pp._filled is not None and pp._filled[0] == pid:
        pp.fill_details(pid)


def level_point(ren, fx, fy, first, ds):
    """The point under the mouse on the level (height) of the first point, or None when that level is seen edge on: no
    crossing, or one outside the volume (more than half its size away), as when looking from the side."""
    pt = ren.to_plane(fx, fy, float(first[2]))
    if pt is None:
        return None
    shape = np.asarray(getattr(ds, "shape", (0, 0, 0)), float)[::-1] if ds is not None else None  # (x, y, z)
    if shape is not None and shape.size == 3 and shape.max() > 0:
        lo, hi = -0.5 * shape, 1.5 * shape
        if np.any(np.asarray(pt, float) < lo) or np.any(np.asarray(pt, float) > hi):
            return None
    return pt


class AxisPoints(Mode):
    """'Click two points': the camera turns around the line through two clicked points."""
    main = False; stays = True
    message = "Click the first point of the axis (a structure or the slice). Esc cancels."

    def __init__(self, part):
        self.part = part; self.first = None

    def click(self, win, fx, fy):
        ren = win.st.ren
        pt = None
        if ren is not None and self.first is not None:  # the second point at the first one's height: a level axis
            pt = level_point(ren, fx, fy, self.first, win.st.ds)  # (a structure behind would put it at another depth)
        if pt is None:  # the first click, or the level seen edge on (from the side): the point clicked
            pt = ren.pick_point(fx, fy) if ren is not None else None
        if pt is None or win.parts_panel.part(self.part) is None:
            win.say("Nothing there. Click on a structure or on the slice.", "err"); return True
        if self.first is None:
            self.first = np.asarray(pt, float)
            win.banner.show_text("Now click the second point of the axis (at the same height as the first).") if hasattr(win, "banner") else win.say("Now click the second point.")
            return True
        d = np.asarray(pt, float) - self.first
        if np.linalg.norm(d) < 1.0:
            win.say("The two points are the same. Click a point further away.", "err"); return True
        d = d / np.linalg.norm(d)
        mid = (self.first + np.asarray(pt, float)) / 2
        win.clicks.end()
        set_move(win.parts_panel, self.part, axis=[round(float(v), 4) for v in d], extra={"centre": [round(float(v), 2) for v in mid]})
        win.say("The camera now turns around the line through the two points.", "ok")

    def ended(self, win):
        _refill(win, self.part)
