"""Camera moves of overviews and close-ups (PLAN-3.7 Phase 9): one way to describe a turn.

A part's move is {"kind", "axis", "turns", "cycles"} (`move_of`). Older parts have no "move": their `motion` and
`spin_axis` are read as one, and `build_plan` draws them with exactly the arithmetic it always used, so older projects
play as before. The angle, centre, easing and steady size come from the part's own keys (`angle`, `centre`,
`ease_start`, `ease_end`, `steady_zoom`).

Kinds: "none", "turn" (by the angle, then stop), "spin" (whole turns), "rock" (back and forth), "wobble" (the axis
circles, leaning by the angle), "bank" (the picture tilts around the viewing direction and comes back). Close-ups also
keep "wiggle" (`motion == "wiggle"`, as before).
Axes: "z", "x", "y" (the tomogram's), "screen" (the screen's up-down line), "screen_side" (its side-to-side line),
"view" (the viewing direction; Bank always uses it), "object" (a close-up's object, its longest direction), or a
direction [x, y, z].
"""
import math

import numpy as np

KINDS = ("none", "turn", "spin", "rock", "wobble", "bank")
AXES = ("z", "x", "y", "screen", "screen_side", "view", "object")
OLD_AXES = ("z", "x", "y", "screen")  # what an overview's spin_axis could say before Phase 9
DEFAULT_ANGLE = {"turn": 90.0, "bank": 15.0, "wobble": 10.0}  # rock: 25 (overview) or 30 (close-up), as before


def _num(v, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default


def custom_axis(axis):
    """A direction typed or clicked, as a unit vector, or None when axis is not one."""
    if isinstance(axis, (list, tuple)) and len(axis) == 3:
        try:
            a = np.asarray([float(x) for x in axis], float)
        except (TypeError, ValueError):
            return None
        n = float(np.linalg.norm(a))
        return a / n if n > 1e-9 and np.all(np.isfinite(a)) else None
    return None


def centre_point(centre):
    """A turning centre clicked in the preview (part["centre"] = [x, y, z] voxels) as an array, else None."""
    if isinstance(centre, (list, tuple)) and len(centre) == 3:
        try:
            c = np.asarray([float(x) for x in centre], float)
        except (TypeError, ValueError):
            return None
        return c if np.all(np.isfinite(c)) else None
    return None


def move_of(part):
    """The part's camera move. A part without "move" (every part before Phase 9) is read from `motion` and
    `spin_axis`; a close-up's "wiggle" comes back as kind "wiggle"."""
    part = part or {}
    mv = part.get("move")
    if isinstance(mv, dict) and mv.get("kind") in KINDS:
        axis = mv.get("axis", "z")
        if axis not in AXES and custom_axis(axis) is None:
            axis = "z"
        if mv["kind"] == "bank":
            axis = "view"
        return dict(kind=mv["kind"], axis=axis, turns=_num(mv.get("turns", 1), 1.0) or 1.0,
                    cycles=max(0.5, _num(mv.get("cycles", 1), 1.0)))
    if part.get("type") == "focus":
        m = part.get("motion", "orbit")
        kind = {"orbit": "spin", "rock": "rock", "wiggle": "wiggle"}.get(m, "none")
        return dict(kind=kind, axis="z", turns=1.0, cycles=1.0)
    m = part.get("motion", "rock")
    kind = m if m in ("rock", "spin") else "none"
    axis = part.get("spin_axis", "z") if kind != "none" else "z"
    return dict(kind=kind, axis=axis if axis in OLD_AXES else "z", turns=1.0, cycles=1.0)


def step_move(part):
    """A step's own camera move after its change (2026-12-18, the user: rock and spin in a step), or None. Only the
    "move" key counts (a Hold's old "motion" never moved a step)."""
    if not isinstance((part or {}).get("move"), dict):
        return None
    mv = move_of(part)
    return mv if mv["kind"] in ("turn", "spin", "rock", "wobble", "bank") else None


def stored_step(move):
    """{key: value} for a step's move: always the "move" key (see step_move)."""
    kind = move.get("kind", "none")
    if kind not in ("turn", "spin", "rock", "wobble", "bank"):
        return {"move": None}
    return {"move": _plain_move(move)}


def _plain_move(move):
    kind, axis = move.get("kind"), move.get("axis", "z")
    mv = dict(kind=kind, axis="view" if kind == "bank" else (list(axis) if isinstance(axis, (list, tuple)) else axis))
    turns, cycles = _num(move.get("turns", 1), 1.0) or 1.0, max(0.5, _num(move.get("cycles", 1), 1.0))
    if kind == "spin" and turns != 1:
        mv["turns"] = turns
    if kind in ("rock", "wobble", "bank") and cycles != 1:
        mv["cycles"] = cycles
    return mv


def turned_step(fr, cam, R):
    """A step's camera pose (parts.step_camera) turned by R around what it looks at."""
    from . import orient
    c = np.asarray(cam["c"], float); pos = c + R @ (np.asarray(cam["pos"], float) - c); up = R @ np.asarray(cam["up"], float)
    back = (pos - c) / (np.linalg.norm(pos - c) or 1.0)
    t, a = orient.to_tilt_az(fr, orient.from_axes(back, up))
    return dict(cam, pos=pos, up=up, tilt=t, az=a, wdir=back)


def is_new(part):
    """True when the part has a Phase 9 move (drawn by this module); False for the older keys."""
    mv = (part or {}).get("move")
    return isinstance(mv, dict) and mv.get("kind") in KINDS


def default_angle(part, kind):
    if kind in DEFAULT_ANGLE:
        return DEFAULT_ANGLE[kind]
    return 30.0 if (part or {}).get("type") == "focus" else 25.0


def angle_of(part, kind=None):
    """The part's angle (Turn, Rock, Bank: how far; Wobble: how far the axis leans)."""
    kind = kind or move_of(part)["kind"]
    return _num((part or {}).get("angle"), default_angle(part, kind)) if (part or {}).get("angle") is not None \
        else default_angle(part, kind)


def stored(part, move):
    """{key: value} to write into the part for this move (None removes a key). A move older versions understand is
    written with the older keys only, so the project still opens there; anything else gets "move" (and the project
    requires "camera_moves")."""
    kind, axis = move.get("kind", "none"), move.get("axis", "z")
    turns, cycles = _num(move.get("turns", 1), 1.0) or 1.0, max(0.5, _num(move.get("cycles", 1), 1.0))
    focus = (part or {}).get("type") == "focus"
    plain = turns == 1 and cycles == 1
    if focus:
        if kind == "wiggle":
            return {"motion": "wiggle", "move": None}
        if kind == "none":
            return {"motion": "none", "move": None}
        if axis == "z" and plain and kind in ("spin", "rock"):
            return {"motion": "orbit" if kind == "spin" else "rock", "move": None}
        old = "orbit" if kind in ("spin", "turn") else "rock"
    else:
        if kind == "none":
            return {"motion": "none", "move": None, "spin_axis": None}
        if axis in OLD_AXES and plain and kind in ("spin", "rock"):
            return {"motion": kind, "move": None, "spin_axis": None if axis == "z" else axis}
        old = "spin" if kind in ("spin", "turn") else "rock"
    mv = dict(kind=kind, axis="view" if kind == "bank" else (list(axis) if isinstance(axis, (list, tuple)) else axis))
    if kind == "spin" and turns != 1:
        mv["turns"] = turns
    if kind in ("rock", "wobble", "bank") and cycles != 1:
        mv["cycles"] = cycles
    out = {"motion": old, "move": mv}
    if not focus:
        out["spin_axis"] = None
    return out


def ends_turned(move):
    """A Turn ends at its angle (the next part starts from there); every other move ends where it began."""
    return move.get("kind") == "turn"


def angle_fn(move, ang):
    """u (0..1) -> degrees around the axis, for every kind but Wobble (None)."""
    kind = move["kind"]
    if kind == "turn":
        return lambda u, a=ang: a * u
    if kind == "spin":
        return lambda u, t=move.get("turns", 1.0): 360.0 * t * u
    if kind in ("rock", "bank"):
        return lambda u, a=ang, c=move.get("cycles", 1.0): a * math.sin(2 * math.pi * c * u)
    if kind == "wobble":
        return None
    return lambda u: 0.0


def axis_vector(axis, back, up, object_axis=None):
    """The axis as a unit vector: back and up are the camera's at the start of the move (centre -> camera, up)."""
    back, up = np.asarray(back, float), np.asarray(up, float)
    v = custom_axis(axis)
    if v is not None:
        return v
    if axis == "x":
        return np.array([1.0, 0.0, 0.0])
    if axis == "y":
        return np.array([0.0, 1.0, 0.0])
    if axis == "screen":
        return up / (np.linalg.norm(up) or 1.0)
    if axis == "screen_side":
        r = np.cross(up, back)
        return r / (np.linalg.norm(r) or 1.0)
    if axis == "view":
        return back / (np.linalg.norm(back) or 1.0)
    if axis == "object" and object_axis is not None:
        a = np.asarray(object_axis, float)
        return a / (np.linalg.norm(a) or 1.0)
    return np.array([0.0, 0.0, 1.0])


def _rise(x):
    """Smootherstep: speed and acceleration 0 at both ends (a sin² envelope left a jump in acceleration)."""
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (6 * x - 15) + 10)


WOBBLE_RAMP = 0.2  # share of the part at each end over which a wobble's lean grows and settles


def rotation_fn(move, ang, axis):
    """u -> 3x3 rotation of the camera around the centre, axis a unit vector."""
    from .storyboard import _turn
    axis = np.asarray(axis, float)
    if move["kind"] == "wobble":
        e1 = np.cross(axis, [1.0, 0.0, 0.0] if abs(axis[0]) < 0.9 else [0.0, 1.0, 0.0]); e1 /= np.linalg.norm(e1)
        e2 = np.cross(axis, e1); c = move.get("cycles", 1.0)

        def rot(u):
            env = _rise(u / WOBBLE_RAMP) * _rise((1 - u) / WOBBLE_RAMP)
            if env <= 0:
                return np.eye(3)
            ph = 2 * math.pi * c * u
            return _turn(math.cos(ph) * e1 + math.sin(ph) * e2, ang * env)
        return rot
    f = angle_fn(move, ang)
    return lambda u: _turn(axis, f(u))


class Rotator:
    """Poses of a camera turned around p0's centre by rot(u), at one distance that frames lo..hi at every turn
    reached (sampled), so nothing leaves the picture and the size stays steady. free: mark the poses as a free
    camera (close-ups: a push-in then moves along the turned direction)."""

    def __init__(self, fr, p0, rot, lo, hi, centre=None, margin=1.07, samples=49, free=False):
        from .orient import pose_axes
        self.fr, self.p0, self.rot, self.free = fr, p0, rot, free
        self.d0, self.up0 = (np.asarray(v, float) for v in pose_axes(fr, p0))
        self.c = np.asarray(p0["c"], float)
        zoom = p0["dist"] / max(1e-9, fr.fit_dir(lo, hi, self.d0, self.up0, margin, centre)[1])  # the view's own zoom
        Rs = [rot(k / (samples - 1)) for k in range(samples)]
        self.D = max(fr.fit_dir(lo, hi, R @ self.d0, R @ self.up0, margin, centre)[1] for R in Rs) * zoom

    def __call__(self, u):
        from .paths import _pose
        R = self.rot(min(1.0, max(0.0, u)))
        d = R @ self.d0; pos = self.c + self.D * d
        q = _pose(self.fr, pos, self.c, R @ self.up0, az_from_up=True)
        if self.fr.ortho:
            q["scale"] = self.p0["scale"] * self.D / self.p0["dist"]
        if self.free:
            q.update(free=True, wdir=d)
        return q


def turn_poses(fr, base_pose, move, us, lo, hi, ang, centre=None, object_axis=None, margin=1.07):
    """Poses of the move at each u of us around base_pose's centre (Turn, Spin, Rock, Wobble, Bank around any axis),
    at one distance for all of them. (Z turns of overviews and close-ups refit per angle in `build_plan`, as before.)"""
    from .orient import pose_axes
    back, up = pose_axes(fr, base_pose)
    rot = rotation_fn(move, ang, axis_vector(move["axis"], back, up, object_axis))
    r = Rotator(fr, base_pose, rot, lo, hi, centre, margin)
    return [r(u) for u in us]


def part_axis(fr, part, pose, ds=None):
    """(centre, unit axis, kind) of the turn of an overview or close-up whose first main frame has `pose`, for
    View ▸ Show rotation axis (Phase 9.5); None for still parts, wiggles and other kinds of part. The screen's
    lines and the viewing direction come from that pose's camera; a Wobble shows the axis it circles around."""
    from .orient import pose_axes
    if (part or {}).get("type") not in ("overview", "focus"):
        return None
    mv = move_of(part)
    if mv["kind"] not in ("turn", "spin", "rock", "wobble", "bank"):
        return None
    back, up = pose_axes(fr, pose)
    oax = None
    if mv["axis"] == "object" and ds is not None and part.get("type") == "focus":
        from .parts import target_items
        tgt = part.get("target") or {}
        if target_items(tgt):
            oax = ds.main_axis(tgt)
    return np.asarray(pose["c"], float), axis_vector(mv["axis"], back, up, oax), mv["kind"]
