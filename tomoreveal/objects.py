"""Moving single objects (PLAN-3.7 Phase 11, R1, R2, R20): an object turns in place while everything else stays,
optionally cut by a plane fixed to it; structures come and go by fading, shrinking, sinking into the slice or popping.

part["object_move"] = {"items": [{"structure": key, "component": int or None}],
                       "move": {"kind": turn / spin / rock / wobble, "axis": "z" / "x" / "y" / [x, y, z] / "own", "turns", "cycles"},
                       "angle": degrees (turn, rock, wobble), "centre": None (the objects' middle) or [x, y, z],
                       "cut": None or {"normal": [x, y, z]} (a plane through the centre, fixed to the objects; what lies
                              on the side the normal points to stays), "ease": "gentle" / "steady"}
Frames of that part (and, after a Turn, the frames that follow until another part moves the same objects) get
"om" = {"items": [[key, component]], "R": 3x3 rotation, "c": centre, "cut": normal or None}. When objects of earlier parts
are still held while others move, "om2" lists their moves (2026-12-24; `moves_in` gives them all).

After PLAN-3.7 (11.5): kind "lift" (the objects rise by "height" × their own height, turn by "angle" about Z while up,
and come down again when "back"; "shadow": a soft shadow on the slice below them) adds "t" = [0, 0, dz] and "shadow"
(0..1) to "om"; kind "explode" (each object of the chosen structures moves away from their common middle, "far" × its
distance from it, and back when "back") adds "ex" = {"a": 0..1, "far"}. Without "back" they stay up / apart, as a Turn
stays turned.

2026-12-17: kind "fade" (Peel away ▸ objects I click) adds "fade" = 0..1 gone to "om"; they stay gone after the part
unless "back" (default off for a fade).

part["go"] = "fade" (missing: as always) / "shrink" / "sink" / "pop": how the structures the part hides go (and come
back); frames get "vgo" = {key: style} where a structure is on its way, only when some part chooses other than fade.
"""

import numpy as np

KINDS = ("turn", "spin", "rock", "wobble", "lift", "explode", "fade")
KIND_WORDS = {"turn": "turn (and stay turned)", "spin": "spin (whole turns)", "rock": "rock (back and forth)",
              "wobble": "wobble", "lift": "lift out", "explode": "explode (move apart)", "fade": "fade away (peel)"}
DEFAULT_ANGLE = {"turn": 90.0, "rock": 30.0, "wobble": 15.0, "spin": 360.0, "lift": 180.0, "explode": 0.0, "fade": 0.0}
STAYS = ("turn",)  # kinds that keep their end after the part (lift / explode too when they don't go back)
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
    return dict(items=items, move=mv, angle=ang, centre=om.get("centre"), cut=om.get("cut"), ease=om.get("ease", "gentle"),
                height=float(om.get("height", 1.5)), back=bool(om.get("back", mv["kind"] != "fade")), shadow=bool(om.get("shadow", True)),
                far=float(om.get("far", 0.6)))


def stays(om):
    """Whether the objects keep the end of this move after the part."""
    return om["move"]["kind"] in STAYS or (om["move"]["kind"] in ("lift", "explode", "fade") and not om["back"])


def faded(om, u):
    """2026-12-17 "peel away the objects I click": 0..1 of the way gone, u of the way through the part. Without "back"
    they fade over the whole part (as a structure peels away) and stay gone; with it out over the first 40 %, back
    over the last 30 %."""
    from .transitions import smooth01
    u = min(1.0, max(0.0, float(u)))
    if not om["back"]:
        return smooth01(u)
    return smooth01(min(1.0, u / 0.4)) * (1.0 - smooth01(min(1.0, max(0.0, (u - 0.7) / 0.3))))


def lift_explode(om, u):
    """(rise 0..1, turn 0..1) of a lift, or (apart 0..1, 0) of an explode, u of the way through the part: out over the
    first 30 % (explode 35 %), back over the last 30 % when it goes back, gently."""
    from .transitions import smooth01
    u = min(1.0, max(0.0, float(u))); go = 0.3 if om["move"]["kind"] == "lift" else 0.35
    out = smooth01(min(1.0, u / go))
    if om["back"]:
        out *= 1.0 - smooth01(min(1.0, max(0.0, (u - (1.0 - go)) / go)))
        turn = smooth01(min(1.0, max(0.0, (u - go) / max(1e-9, 1.0 - 2 * go))))
        if abs((float(om["angle"]) + 180.0) % 360.0 - 180.0) > 0.5:  # not whole turns: it turns back on its way down
            turn *= 1.0 - smooth01(min(1.0, max(0.0, (u - (1.0 - go)) / go)))  # (25 Dec 2026: it landed turned, then
    else:                                                                      # jumped to how it stood)
        turn = smooth01(min(1.0, max(0.0, (u - go) / max(1e-9, 1.0 - go))))
    return out, turn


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


def own_axis(spec, ds, items):
    """2026-12-19: axis "own" = the first object's own long axis in the grid: a model's long axis as placed, else the
    main direction of the object's surface (or the whole structure's)."""
    from . import models as M
    key, comp = items[0]
    if str(key).startswith("model:"):
        mid = str(key)[len("model:"):].split("#")[0]; m = M.find(spec, mid)
        if m is not None:
            try:
                return M.own_axis(m, M.models_of(spec))
            except (M.UserError, OSError, ValueError, KeyError):
                pass
    k = ds.id_of(key)
    mesh = None if k is None else (ds.comp_mesh(k, int(comp)) if comp is not None else ds.meshes.get(k))
    if mesh is None or not mesh.n_points:
        return np.array([0.0, 0.0, 1.0])
    p = np.asarray(mesh.points, float); w, v = np.linalg.eigh(np.cov((p - p.mean(0)).T))
    return v[:, int(np.argmax(w))]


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
    if om["move"]["kind"] in ("explode", "fade"):
        return lambda u: np.eye(3)
    if om["move"]["kind"] == "lift":  # a turn about Z while up
        turn = rotation_fn({"kind": "turn", "axis": "z"}, om["angle"], np.array([0, 0, 1.0]))
        return lambda u: turn(lift_explode(om, u)[1])
    rot = rotation_fn(om["move"], om["angle"], axis_of(om["move"]["axis"]))
    if om["ease"] == "gentle" and om["move"]["kind"] in ("turn", "spin"):
        return lambda u: rot(smooth01(min(1.0, max(0.0, u))))
    return lambda u: rot(min(1.0, max(0.0, u)))


def frame_moves(spec, ds, frames):
    """Frames get "om" (see the module's notes). Plans without object moves are unchanged."""
    shots = [p for p in spec.get("shots") or [] if p.get("on", True)]
    moves = [(p["id"], move_of(p)) for p in shots if move_of(p) is not None]
    by_id = {p["id"]: p for p in shots}
    from .parts import span_u
    if not moves:
        return
    where = {}
    for i, f in enumerate(frames):
        where.setdefault(f.get("part"), []).append(i)
    own, held = {}, [(0, [])]  # frame -> the move of its own part; (from this frame on, the ended moves that stay)
    for pid, om in sorted(moves, key=lambda m: (where.get(m[0]) or [len(frames)])[0]):
        idx = where.get(pid) or []
        m = [i for i in idx if frames[i].get("phase") == "main"]
        if not m:
            continue
        try:
            c = centre_of(om, ds)
            if om["move"].get("axis") == "own":  # (2026-12-19: about the object's own long axis)
                om["move"] = dict(om["move"], axis=[float(v) for v in own_axis(spec, ds, om["items"])])
        except (KeyError, ValueError, IndexError):
            continue
        rot = rotation(om); a, b = m[0], m[-1]
        cut = (om.get("cut") or {}).get("normal") if isinstance(om.get("cut"), dict) else None
        items = [[k, comp] for k, comp in om["items"]]
        kind = om["move"]["kind"]
        if kind == "lift":
            lo, hi = ds.targets_box({"items": [{"structure": k, "component": comp} for k, comp in om["items"]]}, pad=False)
            rise = om["height"] * (float(hi[2]) - float(lo[2]) + 1.0)

        def at(u):
            f = {"items": items, "R": np.round(rot(u), 6).tolist(), "c": [round(float(v), 3) for v in c], "cut": cut}
            if kind == "lift":
                up = lift_explode(om, u)[0]
                f["t"] = [0.0, 0.0, round(rise * up, 3)]
                if om["shadow"]:
                    f["shadow"] = round(up, 4)
            elif kind == "explode":
                f["ex"] = {"a": round(lift_explode(om, u)[0], 5), "far": om["far"]}
            elif kind == "fade":
                f["fade"] = round(faded(om, u), 5)
            return f
        part, L = by_id[pid], len(m)  # (a piece of a split part plays its stretch of the move, review 2026-12-09)
        u0, u1 = span_u(part, 0, L), span_u(part, L - 1, L)
        for i in idx:
            own[i] = at(u0 if i < a else u1 if i >= b else span_u(part, i - a, L))
        rest = _still_held(held[-1][1], om["items"])
        held.append((idx[0], rest))
        held.append((idx[-1] + 1, rest + ([at(u1)] if stays(om) else [])))  # it stays turned (up, apart, gone)
    j = 0
    for i, f in enumerate(frames):
        while j + 1 < len(held) and held[j + 1][0] <= i:
            j += 1
        oms = held[j][1] + ([own[i]] if i in own else [])
        if oms:
            f["om"] = oms[-1]
            if len(oms) > 1:
                f["om2"] = oms[:-1]


def _still_held(held, items):
    """The ended moves that go on being held while a part moves `items` (2026-12-24: every other object used to jump back):
    a move without the objects that move now. One that is gone stays gone when its whole structure moves."""
    now = set(items); whole = {k for k, comp in items if comp is None}; out = []
    for om in held:
        left = [[k, comp] for k, comp in om["items"] if (k, comp) not in now and (k not in whole or float(om.get("fade") or 0) > 0)]
        if left:
            out.append(om if len(left) == len(om["items"]) else dict(om, items=left))
    return out


def moves_in(s):
    """Every object move of frame s: the ended ones that are held ("om2"), then the newest ("om")."""
    return [om for om in list((s or {}).get("om2") or []) + [(s or {}).get("om")] if om]


def moved_point(s, anc, xyz):
    """11.3: where a point pinned to an object is in frame s (the object may be turning); anc: {"structure",
    "component"}."""
    if xyz is None or not isinstance(anc, dict) or anc.get("structure") is None:
        return xyz
    for om in reversed(moves_in(s)):  # (the newest first)
        for k, comp in om["items"]:
            if k == anc["structure"] and (comp is None or comp == anc.get("component")):
                R, c = np.asarray(om["R"], float), np.asarray(om["c"], float)
                return [float(v) for v in R @ (np.asarray(xyz, float) - c) + c + np.asarray(om.get("t") or [0, 0, 0], float)]
    return xyz


def matrix(R, c, scale=1.0, t=None):
    """4x4 matrix turning (and scaling) about c, then moving by t."""
    M = np.eye(4); M[:3, :3] = np.asarray(R, float) * scale; M[:3, 3] = np.asarray(c, float) - M[:3, :3] @ np.asarray(c, float)
    if t is not None:
        M[:3, 3] += np.asarray(t, float)
    return M


def object_centres(ds, k):
    """{object id: middle [x, y, z]} of the objects of structure number k."""
    _, objs, _ = ds.components(k); sl = ds.bbox[k]
    off = np.array([sl[2].start, sl[1].start, sl[0].start], float); out = {}
    for i, o in enumerate(objs, start=1):
        if o is not None:
            out[i] = off + np.array([(o[2].start + o[2].stop - 1) / 2.0, (o[1].start + o[1].stop - 1) / 2.0,
                                     (o[0].start + o[0].stop - 1) / 2.0])
    return out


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
