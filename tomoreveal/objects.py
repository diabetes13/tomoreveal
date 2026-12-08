"""Moving single objects (PLAN-3.7 Phase 11, R1, R2, R20): an object turns in place while everything else stays,
optionally cut by a plane fixed to it; structures come and go by fading, shrinking, sinking into the slice or popping.

part["object_move"] = {"items": [{"structure": key, "component": int or None}],
                       "move": {"kind": turn / spin / rock / wobble, "axis": "z" / "x" / "y" / [x, y, z], "turns", "cycles"},
                       "angle": degrees (turn, rock, wobble), "centre": None (the objects' middle) or [x, y, z],
                       "cut": None or {"normal": [x, y, z]} (a plane through the centre, fixed to the objects; what lies
                              on the side the normal points to stays), "ease": "gentle" / "steady"}
Frames of that part (and, after a Turn, the frames that follow until another part moves the same objects) get
"om" = {"items": [[key, component]], "R": 3x3 rotation, "c": centre, "cut": normal or None}.

part["go"] = "fade" (missing: as always) / "shrink" / "sink" / "pop": how the structures the part hides go (and come
back); frames get "vgo" = {key: style} where a structure is on its way, only when some part chooses other than fade.
"""
import math

import numpy as np

KINDS = ("turn", "spin", "rock", "wobble")
KIND_WORDS = {"turn": "turn (and stay turned)", "spin": "spin (whole turns)", "rock": "rock (back and forth)",
              "wobble": "wobble"}
DEFAULT_ANGLE = {"turn": 90.0, "rock": 30.0, "wobble": 15.0, "spin": 360.0}
GO_STYLES = (("fade", "fade"), ("shrink", "shrink"), ("sink into the slice", "sink"), ("pop", "pop"))


def move_of(part):
    """A part's object move with its defaults, or None (no objects, or none chosen)."""
    om = (part or {}).get("object_move")
    if not isinstance(om, dict):
        return None
    items = [(it.get("structure"), it.get("component")) for it in om.get("items") or [] if isinstance(it, dict) and it.get("structure")]
    if not items:
        return None
    mv = dict(om.get("move") or {}); mv.setdefault("kind", "spin")
    if mv["kind"] not in KINDS:
        mv["kind"] = "spin"
    mv.setdefault("axis", "z"); mv.setdefault("turns", 1.0); mv.setdefault("cycles", 1.0)
    ang = om.get("angle"); ang = DEFAULT_ANGLE[mv["kind"]] if ang is None else float(ang)
    return dict(items=items, move=mv, angle=ang, centre=om.get("centre"), cut=om.get("cut"), ease=om.get("ease", "gentle"))


def new_move(items, kind="spin", axis="z"):
    return {"items": [{"structure": k, "component": None if c is None else int(c)} for k, c in items],
            "move": {"kind": kind, "axis": axis, "turns": 1.0, "cycles": 1.0}, "angle": None, "centre": None,
            "cut": None, "ease": "gentle"}


def axis_of(axis):
    from .moves import custom_axis
    v = custom_axis(axis)
    if v is not None:
        return v
    return {"x": np.array([1.0, 0, 0]), "y": np.array([0, 1.0, 0])}.get(axis, np.array([0, 0, 1.0]))


def centre_of(om, ds):
    from .moves import centre_point
    c = centre_point(om.get("centre"))
    if c is not None:
        return c
    lo, hi = ds.targets_box({"items": [{"structure": k, "component": c} for k, c in om["items"]]}, pad=False)
    return (np.asarray(lo, float) + np.asarray(hi, float)) / 2.0


def rotation(om):
    """u (0..1 over the part's main frames) -> 3x3 rotation of the objects."""
    from .moves import rotation_fn
    from .transitions import smooth01
    rot = rotation_fn(om["move"], om["angle"], axis_of(om["move"]["axis"]))
    if om["ease"] == "gentle" and om["move"]["kind"] in ("turn", "spin"):
        return lambda u: rot(smooth01(min(1.0, max(0.0, u))))
    return lambda u: rot(min(1.0, max(0.0, u)))


def frame_moves(spec, ds, frames):
    """Frames get "om" (see the module's notes). Plans without object moves are unchanged."""
    shots = [p for p in spec.get("shots") or [] if p.get("on", True)]
    moves = [(p["id"], move_of(p)) for p in shots if move_of(p) is not None]
    if not moves:
        return
    where = {}
    for i, f in enumerate(frames):
        where.setdefault(f.get("part"), []).append(i)
    for pid, om in moves:
        idx = where.get(pid) or []
        m = [i for i in idx if frames[i].get("phase") == "main"]
        if not m:
            continue
        try:
            c = centre_of(om, ds)
        except (KeyError, ValueError, IndexError):
            continue
        rot = rotation(om); a, b = m[0], m[-1]
        cut = (om.get("cut") or {}).get("normal") if isinstance(om.get("cut"), dict) else None
        items = [[k, comp] for k, comp in om["items"]]

        def put(i, u):
            R = rot(u)
            frames[i]["om"] = {"items": items, "R": np.round(R, 6).tolist(), "c": [round(float(v), 3) for v in c],
                               "cut": cut}
        for i in idx:
            put(i, 0.0 if i < a else 1.0 if i >= b else (i - a) / max(1, b - a))
        if om["move"]["kind"] == "turn":  # it stays turned until another part moves the same objects
            keys = {(k, comp) for k, comp in om["items"]}
            for i in range(idx[-1] + 1, len(frames)):
                o = frames[i].get("om")
                if o is not None and keys & {(k, comp) for k, comp in o["items"]}:
                    break
                if o is None:
                    put(i, 1.0)


def moved_point(s, anc, xyz):
    """11.3: where a point pinned to an object is in frame s (the object may be turning); anc: {"structure",
    "component"}."""
    om = (s or {}).get("om")
    if not om or xyz is None or not isinstance(anc, dict) or anc.get("structure") is None:
        return xyz
    for k, comp in om["items"]:
        if k == anc["structure"] and (comp is None or comp == anc.get("component")):
            R, c = np.asarray(om["R"], float), np.asarray(om["c"], float)
            return [float(v) for v in R @ (np.asarray(xyz, float) - c) + c]
    return xyz


def matrix(R, c, scale=1.0):
    """4x4 matrix turning (and scaling) about c."""
    M = np.eye(4); M[:3, :3] = np.asarray(R, float) * scale; M[:3, 3] = np.asarray(c, float) - M[:3, :3] @ np.asarray(c, float)
    return M


# ---- 11.4 how structures come and go
def go_of(part):
    g = (part or {}).get("go")
    return g if g in ("shrink", "sink", "pop") else "fade"


def frame_goes(spec, frames):
    """Frames get "vgo" = {key: style} for structures on their way out or in (their "vis" between 0 and 1), the style
    of the part that hides them (the last one before, else the next one). Only when some part chooses other than fade."""
    shots = [p for p in spec.get("shots") or [] if p.get("on", True)]
    if not any(go_of(p) != "fade" for p in shots):
        return
    from .storyboard import hidden_in
    style = {p["id"]: go_of(p) for p in shots}; hides = {p["id"]: hidden_in(p) for p in shots}
    n = len(frames); last = [dict() for _ in range(n)]; nxt = [dict() for _ in range(n)]
    cur = {}
    for i, f in enumerate(frames):
        for k in hides.get(f.get("part"), ()):
            cur[k] = style[f["part"]]
        last[i] = dict(cur)
    cur = {}
    for i in range(n - 1, -1, -1):
        f = frames[i]
        for k in hides.get(f.get("part"), ()):
            cur[k] = style[f["part"]]
        nxt[i] = dict(cur)
    for i, f in enumerate(frames):
        v = f.get("vis") or {}
        g = {k: last[i].get(k, nxt[i].get(k, "fade")) for k, q in v.items() if 0.0 < q}
        g = {k: x for k, x in g.items() if x != "fade"}
        if g:
            f["vgo"] = g


def go_amounts(style, v):
    """(opacity factor, scale, sink 0..1) of a structure v of the way gone (0 shown, 1 gone) in this style."""
    v = float(min(1.0, max(0.0, v)))
    if style == "pop":
        return (0.0 if v >= 0.5 else 1.0), 1.0, 0.0
    if style == "shrink":
        return (0.0 if v >= 0.999 else 1.0), max(0.02, 1.0 - v), 0.0
    if style == "sink":
        return (0.0 if v >= 0.999 else 1.0), 1.0, v
    return 1.0 - v, 1.0, 0.0
