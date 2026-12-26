"""Cuts as objects (PLAN-3.7 Phase 10.1, R22): more cuts than the one clip box, each applying to some structures only.

spec["cuts"] is a list of cuts:
    {"id", "name", "shape": "box" | "plane" | "slab" | "wedge",
     "box": {"x": [a, b] | None, "y": ..., "z": ...},                 (box; None = the whole range)
     "plane": {"point": [x, y, z] | None, "normal": [x, y, z]},       (plane, slab, wedge; point None = the middle)
     "width": voxels (slab), "angle": degrees (wedge), "axis": "x" | "y" | "z" (wedge), "start": degrees (wedge),
     "applies_to": "all" | [structure keys, and "slice" for the tomogram slice],
     "keep": "inside" | "outside", "cap": "none" | "pale" | "solid" | "painted" (PLAN-looks 8.4), "show_frame": bool, "lock": bool,
     "soft": True (2026-12-24: dissolves in and out at the parts it is on in; missing = in one frame, as before)}
The clip box (Data step, Keep only a part) stays where it is and acts as the first cut, "the whole tomogram", so older
projects are unchanged. A part may switch cuts on and off: part["cuts"] = {"on": [ids]} (missing = every cut). A cut may be limited to some
parts: cut["only_in"] = [part ids] (missing = every part; since 2026-12-13 a cut added while a part is selected starts in
that part only, and the clip box is the cut of the whole movie).

How they are drawn (Renderer): a box that keeps its inside, and a plane at right angles to X, Y or Z, tighten the clip box
planes of the structures they apply to (OpenGL allows 6 planes and all are in use, but boxes merge with the clip box, so
they cost nothing and stay quick while they move). Everything else (keep outside, planes at an angle, slabs, wedges)
is cut on the processor, once, and kept (`cpu_cuts`).
"""
import secrets

import numpy as np

SHAPES = ("box", "plane", "slab", "wedge")
SHAPE_WORDS = {"box": "box", "plane": "plane", "slab": "slab (a thick plane)", "wedge": "wedge"}
AXES = {"x": 0, "y": 1, "z": 2}
# 2026-12-13: + Add cut offers boxes and wedges. A box limited on one side cuts like a plane, a thin box like a slab, and a
# box can be tilted, so planes and slabs at any angle are boxes too; older plane and slab cuts still work.
OFFERED = (("box", "Box"), ("half", "Half: cut away one side"), ("thin", "Thin slab"), ("wedge", "Wedge: cut open a corner"))
OFFERED_SHAPES = ("box", "wedge")
BIG = 1e6  # a tilted box's open side (voxels)


def new_cut(shape, grid, name=None, applies_to="all", keep=None):
    """A new cut of this shape for a grid (nz, ny, nx), in the middle: a box over the middle half in X and Y, a plane
    across X, a slab 10 voxels thick, a quarter wedge around Z. Also the boxes of + Add cut (2026-12-13): "half" keeps
    the upper half along X (a plane that can be tilted), "thin" a box 11 voxels thick across X (a slab)."""
    nz, ny, nx = grid
    if shape in ("half", "thin"):
        c = new_cut("box", grid, name=name or f"Cut ({'half' if shape == 'half' else 'thin slab'})", applies_to=applies_to,
                    keep=keep or "inside")
        m = nx // 2
        c["box"] = {"x": [m, nx - 1] if shape == "half" else [max(0, m - 5), min(nx - 1, m + 5)], "y": None, "z": None}
        return c
    c = dict(id=secrets.token_hex(4), name=name or f"Cut ({SHAPE_WORDS[shape].split(' (')[0]})", shape=shape,
             applies_to=applies_to if applies_to == "all" else list(applies_to),
             keep=keep or ("outside" if shape == "wedge" else "inside"), cap="none", show_frame=True, soft=True)
    if shape == "box":
        c["box"] = {"x": [nx // 4, nx - 1 - nx // 4], "y": [ny // 4, ny - 1 - ny // 4], "z": None}
    else:
        c["plane"] = {"point": None, "normal": [1.0, 0.0, 0.0]}
    if shape == "slab":
        c["width"] = 10.0
    if shape == "wedge":
        c.update(angle=90.0, axis="z", start=0.0)
    return c


CUT_BLEND = 0.5  # seconds: cuts dissolve in and out over this where no flight leads into their part


def cuts_of(spec):
    return [c for c in (spec.get("cuts") or []) if isinstance(c, dict) and c.get("shape") in SHAPES and c.get("id")]


def find(spec, cid):
    return next((c for c in cuts_of(spec) if c["id"] == cid), None)


def on_in(spec, part):
    """The ids of the cuts that are on in this part. A cut limited to some parts (`only_in`) follows its own list; the
    part's list (part["cuts"]["on"], missing = all, empty = none) is only about the cuts of the whole movie. (Both had to
    allow a cut before, so one added to a part with a list of its own was never drawn there: E-20.)"""
    pid = (part or {}).get("id")  # (10.3: a cut "already open" in one close-up is on only there)
    own = (part or {}).get("cuts"); own = own.get("on") if isinstance(own, dict) else None
    return [c["id"] for c in cuts_of(spec) if (pid in c["only_in"] if isinstance(c.get("only_in"), list) else
                                               not isinstance(own, list) or c["id"] in own)]


def on_everywhere(spec, cid):
    """A cut that is on in every part now: also in the parts with a list of their own (locked ones keep theirs)."""
    for p in spec.get("shots") or []:
        own = p.get("cuts")
        if isinstance(own, dict) and isinstance(own.get("on"), list) and cid not in own["on"] and not p.get("lock"):
            own["on"].append(cid)


def parts_of(cut):
    """The ids of the parts a cut is limited to (`only_in`), or None: every part."""
    o = (cut or {}).get("only_in")
    return list(o) if isinstance(o, list) else None


def switched(spec, cut, pid, on):
    """Switch a cut on or off in one part (2026-12-13). A cut limited to some parts adds or drops the part there; a cut
    of every part uses the part's own list (`part["cuts"]["on"]`, as before). Returns the part's new own list (None:
    every cut) for the caller to store; `cut["only_in"]` is changed in place."""
    part = next((p for p in spec.get("shots") or [] if p.get("id") == pid), {})
    own = part.get("cuts") if isinstance(part.get("cuts"), dict) else {}
    ids = [c["id"] for c in cuts_of(spec)]; limited = parts_of(cut)
    if limited is not None:
        cut["only_in"] = [i for i in limited if i != pid] + ([pid] if on else [])
        if not isinstance(own.get("on"), list):
            return None
    on_list = [i for i in (own["on"] if isinstance(own.get("on"), list) else ids) if i != cut["id"]] + ([cut["id"]] if on else [])
    if limited is None and {c["id"] for c in cuts_of(spec) if parts_of(c) is None} <= set(on_list):
        return None
    return [i for i in ids if i in on_list]  # (also the limited ones: versions up to 3.15 ask this list too)


def applies(cut, key):
    """Whether a cut applies to a structure key (or "slice", the tomogram slice)."""
    to = cut.get("applies_to", "all")
    return to == "all" or (isinstance(to, list) and key in to)


def frame_cuts(spec, frames):
    """Frames get "cuts": the ids that are on in their part (only when the movie has cuts, so older plans stay), and
    "cutq" while a cut moves (10.2.2): {id: [part id, 0..1]}. A cut waits at its start until the first part that moves
    it, moves during that part's own frames, and stays where it ended (its own settings) afterwards. A piece of a split
    part plays its stretch of the move (part["span"], as turning objects do); after a piece that stops half-way, the cut
    stays there until the next part that moves it (E-02, E-14)."""
    if not cuts_of(spec):
        return
    shots = spec.get("shots") or []; by_id = {p.get("id"): p for p in shots}
    for f in frames:
        f["cuts"] = on_in(spec, by_id.get(f.get("part")))
    _soft_changes(spec, frames, by_id)
    mv = {}  # cut id -> [(part id, move, [first frame, last frame, first main frame, last main frame])] in movie order
    spans = {}
    for i, f in enumerate(frames):
        pid = f.get("part")
        if pid is None:
            continue
        sp = spans.setdefault(pid, [i, i, None, None]); sp[1] = i
        if f.get("phase") == "main":
            sp[2] = i if sp[2] is None else sp[2]; sp[3] = i
    order = sorted(spans, key=lambda p: spans[p][0])
    for pid in order:
        for cid, m in moves_of(by_id.get(pid)).items():
            if find(spec, cid) is not None and spans[pid][2] is not None:
                mv.setdefault(cid, []).append((pid, m, spans[pid]))
    if not mv:
        return
    from .parts import span_u
    from .transitions import smooth01
    rest = {}  # (frame, cut id) -> the last frame of the part after which the cut rests half-way
    for i, f in enumerate(frames):
        q = {}
        for cid, lst in mv.items():
            pid, m, (a, b, m0, m1) = next((x for x in reversed(lst) if x[2][0] <= i), lst[0])  # (the first waits at its start)
            p = by_id[pid]; L = m1 - m0 + 1; sp = p.get("span")
            end = min(1.0, int(sp.get("to", 0)) / max(1, int(sp.get("of", 1)) - 1)) if isinstance(sp, dict) else 1.0
            if i > b and end >= 1.0:
                continue  # (where its own settings put it)
            u = end if i > m1 else span_u(p, max(0, i - m0), L)
            q[cid] = [pid, round(u if m.get("ease") == "steady" else smooth01(u), 5)]
            if i > b:
                rest[i, cid] = b
        if q:
            f["cutq"] = q
    _slice_shares(spec, frames, _runs(by_id, order), rest)


def _soft_changes(spec, frames, by_id):
    """2026-12-24: over the flight into a part with other cuts, frames get "cutfrom" (the cuts of the part before) and
    "cutm" (0..1): the picture dissolves from those cuts to its own (Renderer.draw). Half the scene came back in one
    frame. Without a flight (the same view) the first half second does it. Only when one of the cuts that change is
    "soft" (cuts made since then), and never across a cut, a dissolve or a card."""
    from .transitions import smooth01, transition_of
    soft = {c["id"] for c in cuts_of(spec) if c.get("soft")}

    def owner(g):
        p = by_id.get(g.get("part")) or {}
        return p.get("split_from") or g.get("part")
    for i in range(1, len(frames) if soft else 0):
        f, before = frames[i], frames[i - 1]
        if f.get("part") == before.get("part") or f.get("blend") or f.get("card") is not None or before.get("card") is not None \
                or not soft & (set(before["cuts"]) ^ set(f["cuts"])) or transition_of(by_id.get(f.get("part")) or {})["kind"] != "flight":
            continue
        run = []
        for g in frames[i:]:
            if g.get("part") != f.get("part") or (g.get("phase") != f.get("phase") and f.get("phase") == "transition"):
                break
            run.append(g)
        if f.get("phase") != "transition":
            for g in frames[i + len(run):]:  # (25 Dec 2026: the pieces of a split part go on with it: a split made it faster)
                if owner(g) != owner(f) or g.get("phase") != f.get("phase") or set(g["cuts"]) != set(f["cuts"]):
                    break
                run.append(g)
            run = run[:min(max(1, len(run) // 2), int(round(CUT_BLEND * float((spec.get("output") or {}).get("fps") or 30))))]
        for n, g in enumerate(run, 1):
            g["cutfrom"] = list(before["cuts"]); g["cutm"] = round(smooth01(n / (len(run) + 1)), 4)


def _runs(by_id, order):
    """{part id: the first piece it carries on from} (itself for a whole part): what is worked out over a whole part runs
    over the pieces that play on where the one before stopped."""
    out, last = {}, {}
    for pid in order:
        p = by_id.get(pid) or {}; sp = p.get("span"); out[pid] = pid
        if isinstance(sp, dict):
            own = p.get("split_from") or pid; first, to = last.get(own, (pid, None))
            if to is not None and int(sp.get("from", 0)) == to + 1:
                out[pid] = first
            last[own] = (out[pid], int(sp.get("to", -1)))
    return out


def _slice_shares(spec, frames, run_of, rest):
    """A moving cut that also takes the tomogram slice away starts at the volume's edge while the slice shows, and just
    outside the structures once it is gone (reach_of). In a part in which the slice goes, its "cutq" gets a third
    number, the share of the slice still there (1..0), so the start glides from one to the other (2026-12-23: the cut
    jumped when the slice had gone). In any other part that shows the slice, the start stays at the volume's edge. The
    pieces of a split part count as one part (run_of), and a cut that rests half-way (rest) keeps its share."""
    both = {c["id"] for c in cuts_of(spec) if applies(c, "slice")}; runs = {}
    there = lambda i: 1.0 if float(frames[i].get("slice", 1.0) or 0.0) > 0 else 0.0  # (what reach_of takes without a number)

    def put(i, cid, w):
        if w != there(i):
            frames[i]["cutq"][cid] = [*frames[i]["cutq"][cid][:2], round(w, 5)]
    for i, f in enumerate(frames):
        if any(c in both and (i, c) not in rest for c in f.get("cutq") or {}):
            runs.setdefault(run_of.get(f.get("part")), []).append(i)
    for idx in runs.values():
        v = [float(frames[i].get("slice", 1.0) or 0.0) for i in idx]; top = max(v)
        for i, x in zip(idx, v):
            w = 0.0 if top <= 0 else x / top if v[-1] <= 0 else 1.0
            for cid in frames[i]["cutq"]:
                if cid in both and (i, cid) not in rest:
                    put(i, cid, w)
    for (i, cid), b in rest.items():
        if cid in both:
            q = frames[b]["cutq"][cid]; put(i, cid, q[2] if len(q) > 2 else there(b))


MOVES = {"box": ("grow", "close", "custom"), "plane": ("sweep", "custom"), "slab": ("grow", "sweep", "custom"),
         "wedge": ("grow", "custom")}
MOVE_WORDS = {"none": "Stays still", "grow": "Grows from nothing", "close": "Closes in from the edges",
              "sweep": "Sweeps in from the edge", "custom": "From a start set earlier"}


def moves_of(part):
    """{cut id: {"kind": grow / close / sweep / custom, "from": start (custom), "ease": gentle / steady}} of a part."""
    own = (part or {}).get("cuts")
    mv = own.get("move") if isinstance(own, dict) else None
    return {k: v for k, v in (mv or {}).items() if isinstance(v, dict) and v.get("kind") in MOVE_WORDS and v["kind"] != "none"}


def geometry(cut):
    """The keys of a cut that say where it is (what a move goes between)."""
    g = {"box": dict(cut["box"]) if isinstance(cut.get("box"), dict) else None}
    pl = cut.get("plane")
    g["plane"] = {"point": list(pl["point"]) if pl.get("point") is not None else None} if isinstance(pl, dict) else None
    for k in ("width", "angle", "start"):
        if cut.get(k) is not None:
            g[k] = float(cut[k])
    return g


REACH_MARGIN = 3.0  # voxels outside the structures' boxes (smoothed surfaces reach a little beyond their voxels)


def start_of(cut, move, grid, reach=None):
    """Where a moving cut starts (a cut-like dict with the geometry keys). reach (2026-12-18): (lo, hi) voxels x y z of
    the structures the cut takes away from; closing and sweeping cuts start just outside them, not at the volume's
    edge (they went through empty space for most of the part, then cut all at once)."""
    kind = move.get("kind"); shape = cut["shape"]; nz, ny, nx = grid; n = {"x": nx, "y": ny, "z": nz}
    if kind == "custom" and isinstance(move.get("from"), dict):
        return move["from"]
    edge = None
    if reach is not None:
        lo, hi = (np.asarray(v, float) for v in reach)
        top = np.array([nx - 1.0, ny - 1.0, nz - 1.0])
        lo, hi = np.maximum(lo - REACH_MARGIN, 0.0), np.minimum(hi + REACH_MARGIN, top)
        edge = (lo, hi) if np.all(hi >= lo) else None
    if shape == "box":
        r = box_range(cut, grid)
        if kind == "grow":  # a point in its middle
            return {"box": {a: [(lo + hi) / 2.0] * 2 for a, (lo, hi) in zip("xyz", r) if (cut.get("box") or {}).get(a)}}
        if edge is not None:  # close: from around the structures (never inside the box's own end)
            return {"box": {a: [min(float(edge[0][i]), r[i][0]), max(float(edge[1][i]), r[i][1])]
                            for i, a in enumerate("xyz") if (cut.get("box") or {}).get(a)}}
        return {"box": {a: [0.0, n[a] - 1.0] for a in "xyz" if (cut.get("box") or {}).get(a)}}  # close: the whole volume
    if shape == "wedge":  # opens evenly from its middle
        return {"angle": 0.0, "start": float(cut.get("start", 0.0)) + float(cut.get("angle", 90.0)) / 2.0}
    if shape == "slab" and kind == "grow":
        return {"width": 0.0}
    # sweep: from the corner of the volume where a plane keeping its normal's side keeps everything (a slab: from outside it)
    nrm = normal_of(cut); p = point_of(cut, grid); wr = within_range(cut, grid)  # (10.3: from the edge of its own box)
    rx, ry, rz = wr if wr else ([0, nx - 1], [0, ny - 1], [0, nz - 1])
    if edge is not None:  # (2026-12-18: from the edge of the structures it cuts, inside its own box)
        rx, ry, rz = ([max(float(edge[0][i]), float(r[0])), min(float(edge[1][i]), float(r[1]))] for i, r in enumerate((rx, ry, rz)))
        rx, ry, rz = ([a, max(a, b)] for a, b in (rx, ry, rz))
    corners = np.array([[x, y, z] for x in rx for y in ry for z in rz], float)
    d = float(((corners - p) @ nrm).min()) - (0.5 + (float(cut.get("width", 10.0)) / 2 if shape == "slab" else 0.0))
    return {"plane": {"point": list(map(float, p + d * nrm))}}


def moved(cut, start, q, grid):
    """A copy of cut q of the way from start to where its own settings put it."""
    if q >= 1.0:
        return cut
    c = dict(cut); nz, ny, nx = grid
    if isinstance(start.get("box"), dict):
        own = box_range(cut, grid); b = dict(cut.get("box") or {})
        for i, a in enumerate("xyz"):
            s0 = start["box"].get(a)
            if s0 is None:
                continue
            b[a] = [float(s0[j]) + (own[i][j] - float(s0[j])) * q for j in (0, 1)]
        c["box"] = b
    if isinstance(start.get("plane"), dict) and start["plane"].get("point") is not None:
        p0 = np.asarray(start["plane"]["point"], float); p1 = point_of(cut, grid)
        c["plane"] = dict(cut.get("plane") or {}, point=list(map(float, p0 + (p1 - p0) * q)))
    for k in ("width", "angle", "start"):
        if start.get(k) is not None:
            c[k] = float(start[k]) + (float(cut.get(k, {"width": 10.0, "angle": 90.0, "start": 0.0}[k])) - float(start[k])) * q
    return c


def active(spec, s, grid=None, reach=None):
    """The cuts drawn in frame s (moving ones where they are in it; grid (nz, ny, nx) is needed for those). reach: a
    function cut -> (lo, hi) of the structures it cuts, or None (start_of)."""
    ids = s.get("cuts")
    cs = cuts_of(spec)
    cs = cs if ids is None else [c for c in cs if c["id"] in ids]
    q = s.get("cutq")
    if q and grid is not None:
        by_id = {p.get("id"): p for p in spec.get("shots") or []}; out = []
        for c in cs:
            if c["id"] in q:
                pid, u = q[c["id"]][:2]; m = moves_of(by_id.get(pid)).get(c["id"])
                if m is not None:
                    c = moved(c, start_of(c, m, grid, reach(c) if reach else None), float(u), grid)
            out.append(c)
        cs = out
    return cs


# ---- geometry
def middle(grid):
    nz, ny, nx = grid
    return np.array([(nx - 1) / 2.0, (ny - 1) / 2.0, (nz - 1) / 2.0])


def point_of(cut, grid):
    p = (cut.get("plane") or {}).get("point")
    return middle(grid) if p is None else np.asarray(p, float)


def normal_of(cut):
    n = np.asarray((cut.get("plane") or {}).get("normal") or [1, 0, 0], float)
    return n / (np.linalg.norm(n) or 1.0)


def axis_normal(n):
    """(axis index, +1 / -1) when n lies along X, Y or Z, else None."""
    i = int(np.argmax(np.abs(n)))
    return (i, 1 if n[i] > 0 else -1) if abs(abs(n[i]) - 1.0) < 1e-6 else None


def box_range(cut, grid):
    """[[x0, x1], [y0, y1], [z0, z1]] of a box cut (whole ranges where None)."""
    nz, ny, nx = grid; n = {"x": nx, "y": ny, "z": nz}; b = cut.get("box") or {}
    return [list(map(float, b[a])) if b.get(a) else [0.0, n[a] - 1.0] for a in "xyz"]


def box_turn(cut):
    """(tilt, turn) in degrees of a tilted box (2026-12-13: cut["tilted"] = {tilt, turn}), or None for a straight one."""
    t = (cut or {}).get("tilted")
    if (cut or {}).get("shape") != "box" or not isinstance(t, dict):
        return None
    try:
        a, b = float(t.get("tilt") or 0.0), float(t.get("turn") or 0.0)
    except (TypeError, ValueError):
        return None
    return None if (abs(a) < 1e-6 and abs(b) < 1e-6) or not (np.isfinite(a) and np.isfinite(b)) else (a, b)


def box_rotation(cut):
    """3x3 rotation of a tilted box about its middle (its columns are the box's own x, y, z): tilted around X, then
    turned around Z. None for a straight box."""
    tt = box_turn(cut)
    if tt is None:
        return None
    a, b = np.radians(tt); ca, sa, cb, sb_ = np.cos(a), np.sin(a), np.cos(b), np.sin(b)
    rx = np.array([[1.0, 0, 0], [0, ca, -sa], [0, sa, ca]]); rz = np.array([[cb, -sb_, 0], [sb_, cb, 0], [0, 0, 1.0]])
    return rz @ rx


def box_frame(cut, grid):
    """(middle, rotation or None, local bounds [[lo, hi]] * 3) of a box cut, bounds on the voxel faces (±0.5). A tilted
    box's faces at the edge of the tomogram (or a side left whole) are open (±BIG), so a box limited on one side is a
    plane at any angle; it turns around the middle of its closed faces (a plane: around its own face)."""
    r = np.asarray(box_range(cut, grid)); m = r.mean(axis=1); R = box_rotation(cut)
    if R is None:
        return m, None, [[r[i][0] - 0.5 - m[i], r[i][1] + 0.5 - m[i]] for i in range(3)]
    top = np.array(grid[::-1], float) - 1.0; b = cut.get("box") or {}; out = []
    for i, a in enumerate("xyz"):
        lo, hi = r[i][0] - 0.5, r[i][1] + 0.5
        lo_open, hi_open = not b.get(a) or r[i][0] <= 0, not b.get(a) or r[i][1] >= top[i]
        m[i] = (lo + hi) / 2 if not (lo_open or hi_open) else lo if hi_open and not lo_open else hi if lo_open and not hi_open else top[i] / 2
        out.append([-BIG if lo_open else lo - m[i], BIG if hi_open else hi - m[i]])
    return m, R, out


def box_faces(cut, grid):
    """[[lo, hi]] * 3 of a straight box's faces (between voxels, +-0.5). A side at the edge of the tomogram is open:
    surfaces end exactly there, and a face on them left slivers of their walls."""
    top = np.array(grid[::-1], float) - 1.0
    return [[-BIG if lo <= 0 else lo - 0.5, BIG if hi >= top[i] else hi + 0.5] for i, (lo, hi) in enumerate(box_range(cut, grid))]


def on_gpu(cut):
    """A cut drawn by tightening the clip box planes: a box keeping its inside, or a plane along X, Y or Z (not one
    limited to a box of its own, "within", 10.3, or one that slice_place.frame_cuts gives to the processor)."""
    if cut.get("within") or cut.get("by_processor"):
        return False
    if cut["shape"] == "box":
        return cut.get("keep", "inside") == "inside" and box_turn(cut) is None
    return cut["shape"] == "plane" and axis_normal(normal_of(cut)) is not None


def gpu_bounds(cuts, key, grid):
    """[x0, x1, y0, y1, z0, z1] (voxels, inclusive) that the box-like cuts applying to key keep (key None: every cut
    given), or None when they keep everything."""
    big = 1e9; b = [-big, big, -big, big, -big, big]; any_ = False
    for c in cuts:
        if not on_gpu(c) or (key is not None and not applies(c, key)):
            continue
        any_ = True
        if c["shape"] == "box":  # (a side left at the whole range cuts nothing, as the clip box)
            bx = c.get("box") or {}
            for i, a in enumerate("xyz"):
                if bx.get(a):
                    lo, hi = map(float, bx[a]); b[2 * i] = max(b[2 * i], lo); b[2 * i + 1] = min(b[2 * i + 1], hi)
        else:  # a plane keeps the side its normal points to ("outside": the other side; review 2026-12-09)
            i, sgn = axis_normal(normal_of(c)); v = float(point_of(c, grid)[i])
            if c.get("keep", "inside") == "outside":
                sgn = -sgn
            if sgn > 0:
                b[2 * i] = max(b[2 * i], v + 0.5)  # (planes sit between voxels, as the clip box's do)
            else:
                b[2 * i + 1] = min(b[2 * i + 1], v - 0.5)
    return b if any_ else None


def cpu_cuts(cuts, key):
    """The cuts that apply to key and are cut on the processor (in a fixed order)."""
    return [c for c in cuts if applies(c, key) and not on_gpu(c)]


def cpu_key(cuts, grid):
    """What a processor cut depends on (for the cache)."""
    out = []
    for c in cuts:
        out.append((c["shape"], c.get("keep", "inside"), tuple(np.round(np.asarray(box_range(c, grid)).ravel(), 2)),
                    tuple(np.round(point_of(c, grid), 2)), tuple(np.round(normal_of(c), 4)), float(c.get("width", 10.0)),
                    float(c.get("angle", 90.0)), c.get("axis", "z"), float(c.get("start", 0.0)),
                    tuple(np.round(np.asarray(within_range(c, grid)).ravel(), 2)) if c.get("within") else None, box_turn(c)))
    return tuple(out)


def within_range(cut, grid):
    """[[x0, x1], [y0, y1], [z0, z1]] of the box a cut is limited to (10.3: one object cut open), or None."""
    w = cut.get("within")
    if not isinstance(w, dict):
        return None
    return box_range({"box": w}, grid)


def kept_distance(cut, x, y, z, grid):
    """How far points (arrays x, y, z in voxels that broadcast together) lie inside what the cut keeps: positive kept,
    negative taken away, 0 on the cut face. For what is not a surface (fills); the same shapes as Renderer._cpu_cut."""
    f32 = lambda v: np.asarray(v, np.float32)  # noqa: E731
    x, y, z = f32(x), f32(y), f32(z)

    def along(p, n):
        return (x - f32(p[0])) * f32(n[0]) + (y - f32(p[1])) * f32(n[1]) + (z - f32(p[2])) * f32(n[2])

    def out_of(ranges, m=(0.0, 0.0, 0.0), R=np.eye(3)):  # (distance out of a box: negative inside)
        d = None
        for i, (lo, hi) in enumerate(ranges):
            v = along(m, R[:, i]); e = np.maximum(f32(lo) - v, v - f32(hi))
            d = e if d is None else np.maximum(d, e)
        return d
    keep_in = cut.get("keep", "inside") == "inside"
    if cut["shape"] == "box":
        m, R, bounds = box_frame(cut, grid)
        d = out_of(box_faces(cut, grid)) if R is None else out_of(bounds, m, R)
    elif cut["shape"] == "plane":
        d = -along(point_of(cut, grid), normal_of(cut))
    elif cut["shape"] == "slab":
        d = np.abs(along(point_of(cut, grid), normal_of(cut))) - float(cut.get("width", 10.0)) / 2.0
    else:
        p, n1, n2 = wedge_planes(cut, grid)
        d = (np.maximum if float(cut.get("angle", 90.0)) <= 180.0 else np.minimum)(along(p, n1), along(p, n2))
    kept = -d if keep_in else d
    wr = within_range(cut, grid)
    return kept if wr is None else np.maximum(kept, out_of(wr))  # (10.3: outside its own box everything stays)


def wedge_planes(cut, grid):
    """(point, n1, n2) of a wedge: the wedge is where both (x - point)·n1 <= 0 and (x - point)·n2 <= 0 (angle <= 180),
    or either (angle > 180). Its faces start at `start` degrees around its axis and open by `angle`."""
    a = AXES[cut.get("axis", "z")]; u, v = [i for i in range(3) if i != a]
    t0 = np.radians(float(cut.get("start", 0.0))); t1 = t0 + np.radians(float(cut.get("angle", 90.0)))
    def d(t):
        w = np.zeros(3); w[u] = np.cos(t); w[v] = np.sin(t); return w
    def perp(t):  # in the plane, at right angles to direction t
        w = np.zeros(3); w[u] = -np.sin(t); w[v] = np.cos(t); return w
    # inside the wedge: on the positive side of face 0 (towards t1) and on the negative side of face 1
    return point_of(cut, grid), -perp(t0), perp(t1)


# ---- dragging a cut in the picture (after PLAN-3.7: 10.1.5)
def handles(cut, grid):
    """[(name, point, direction)] a cut can be dragged by: a box's six faces ("x0", "x1", ... along their axis) and its
    middle ("all", any way); a plane's or slab's point along its normal ("along"); a wedge's point ("all")."""
    if cut["shape"] == "box" and box_turn(cut) is not None:  # a tilted box moves as a whole (its faces: typed)
        return [("all", np.asarray(box_range(cut, grid)).mean(axis=1), None)]
    if cut["shape"] == "box":
        r = np.asarray(box_range(cut, grid)); mid = r.mean(axis=1); out = []
        for i, a in enumerate("xyz"):
            for j, side in ((0, -0.5), (1, 0.5)):
                p = mid.copy(); p[i] = r[i][j] + side; d = np.zeros(3); d[i] = 1.0
                out.append((f"{a}{j}", p, d))
        return out + [("all", mid, None)]
    p = point_of(cut, grid)
    if cut["shape"] in ("plane", "slab"):
        return [("along", p, normal_of(cut))]
    return [("all", p, None)]


def dragged(cut, name, delta, grid):
    """The cut moved by a 3D delta (voxels) on handle `name`; faces stay inside the tomogram and a box at least one
    voxel thick. Changes the cut in place and returns it."""
    nz, ny, nx = grid; n = {"x": nx, "y": ny, "z": nz}; delta = np.asarray(delta, float)
    if cut["shape"] == "box":
        r = box_range(cut, grid); b = cut.setdefault("box", {})
        axes = "xyz" if name == "all" else name[0]
        for a in axes:
            i = AXES[a]; lo, hi = r[i]; top = n[a] - 1.0
            if name == "all":
                if not b.get(a):
                    continue  # (a side at the whole range stays whole)
                step = min(max(delta[i], -lo), top - hi); lo, hi = lo + step, hi + step
            elif name[1] == "0":
                lo = min(max(0.0, lo + delta[i]), hi - 1.0)
            else:
                hi = max(min(top, hi + delta[i]), lo + 1.0)
            b[a] = [int(round(lo)), int(round(hi))]
        return cut
    pl = cut.setdefault("plane", {}); p = point_of(cut, grid)
    if name == "along":
        nrm = normal_of(cut); delta = nrm * float(delta @ nrm)
    q = p + delta
    q = np.minimum(np.maximum(q, 0.0), [nx - 1.0, ny - 1.0, nz - 1.0])
    pl["point"] = [round(float(v), 2) for v in q]
    return cut


# ---- settings that move with the grid
def _with_starts(spec):
    """Every cut, then every custom start of a moving cut (with its cut's shape, axis and angle to read)."""
    out = [(c, c) for c in cuts_of(spec)]
    for p in spec.get("shots") or []:
        for cid, m in moves_of(p).items():
            c = find(spec, cid)
            if c is not None and m["kind"] == "custom" and isinstance(m.get("from"), dict):
                out.append((m["from"], c))
    return out


def flip_cuts(spec, grid, axes):
    nz, ny, nx = grid; n = {"x": nx, "y": ny, "z": nz}
    for c, own in _with_starts(spec):
        for b in (c.get("box") or {}, c.get("within") or {}):
            for a in axes:
                if b.get(a):
                    lo, hi = b[a]; b[a] = [n[a] - 1 - hi, n[a] - 1 - lo]
        pl = c.get("plane")
        if isinstance(pl, dict):
            for a in axes:
                i = AXES[a]
                if pl.get("point") is not None:
                    pl["point"][i] = n[a] - 1 - float(pl["point"][i])
                if pl.get("normal") is not None:
                    pl["normal"][i] = -float(pl["normal"][i])
        if isinstance(c.get("tilted"), dict):  # a mirror across X / Y / Z: the same box, its angles mirrored
            t = c["tilted"]; a, b = float(t.get("tilt") or 0.0), float(t.get("turn") or 0.0)
            for ax in axes:
                a, b = {"x": (a, -b), "y": (-a, -b), "z": (-a, b)}[ax]
            c["tilted"] = {"tilt": a, "turn": b}
        if own["shape"] == "wedge" and c.get("start") is not None and any(a != own.get("axis", "z") for a in axes):
            # a flip across the wedge's plane mirrors its opening: the same faces, the other way round
            flips = [a for a in axes if a != own.get("axis", "z")]
            u = [x for x in "xyz" if x != own.get("axis", "z")]
            t0, ang = float(c.get("start", 0.0)), float(c.get("angle", own.get("angle", 90.0)))
            for a in flips:
                t0 = (180.0 - t0 - ang) if a == u[0] else (-t0 - ang)
            c["start"] = t0 % 360.0


def rescale_cuts(spec, to_point, to_length, to_index, grid=None, to_range=None):
    """Cuts moved with the rest of the settings (parts.rescale_spec)."""
    top = None if grid is None else {"x": grid[2] - 1, "y": grid[1] - 1, "z": grid[0] - 1}
    for c, _own in _with_starts(spec):
        for b in (c.get("box") or {}, c.get("within") or {}):
            for a in "xyz":
                if b.get(a):
                    b[a] = [int(round(to_index(v, a))) for v in b[a]] if to_range is None else to_range(b[a][0], b[a][1], a)
                    if top:
                        b[a] = [max(0, min(top[a], v)) for v in b[a]]
        pl = c.get("plane")
        if isinstance(pl, dict) and pl.get("point") is not None:
            pl["point"] = to_point(pl["point"])
        if c.get("width") is not None:
            c["width"] = to_length(c["width"])


def reset_positions(spec):
    """Another grid: boxes and points belonged to the old one (the cuts, their shapes and what they apply to stay)."""
    for c in cuts_of(spec):
        if c.get("box"):
            c["box"] = {"x": None, "y": None, "z": None}
        if isinstance(c.get("plane"), dict):
            c["plane"]["point"] = None
        c.pop("within", None)  # (10.3: the object it was limited to belonged to the old grid)
    for p in spec.get("shots") or []:  # a start set by hand belonged to the old grid: grow / close / sweep work it out again
        for cid, m in moves_of(p).items():
            if m["kind"] == "custom":
                m["kind"] = "grow" if (find(spec, cid) or {}).get("shape") in ("box", "slab", "wedge") else "sweep"
                m.pop("from", None)


def reach_of(spec, ds, s=None):
    """A function cut -> (lo, hi) voxels x y z around the structures that cut takes away from (shown ones; models
    too), or None (then the volume's edge): for start_of. 2026-12-18. A cut that also takes the tomogram slice away
    in frame s, while it shows, starts at the volume's edge (the slice reaches it); while the slice goes, in between
    (_slice_shares)."""
    from .storyboard import class_spec
    slice_on = s is None or float(s.get("slice", 1.0) or 0.0) > 0.0
    def reach(cut):
        to = cut.get("applies_to", "all"); los, his = [], []
        q = ((s or {}).get("cutq") or {}).get(cut.get("id")) or ()
        share = float(q[2]) if len(q) > 2 else 1.0 if slice_on else 0.0  # (of the slice still there)
        if to != "all" and "slice" not in to:
            share = 0.0
        if share >= 1.0:
            return None
        for k, sl in (ds.bbox or {}).items():
            if sl is None or (to != "all" and k not in to) or not class_spec(spec, ds, k).get("show", True):
                continue
            if to == "all" and (ds.classes.get(k) or {}).get("background"):
                continue
            los.append([sl[2].start, sl[1].start, sl[0].start]); his.append([sl[2].stop - 1, sl[1].stop - 1, sl[0].stop - 1])
        if not los:
            return None
        lo, hi = np.min(los, 0).astype(float), np.max(his, 0).astype(float)
        if share > 0.0:
            m = REACH_MARGIN; top = np.asarray(ds.shape[::-1], float) - 1.0  # (as start_of widens it)
            lo = (1 - share) * np.maximum(lo - m, 0.0) + m; hi = (1 - share) * np.minimum(hi + m, top) + share * top - m
        return lo, hi
    return reach


# ---- PLAN-3.7 10.3: cut it open
OPEN_KINDS = (("quarter", "a quarter (wedge)"), ("eighth", "the top quarter (an eighth)"), ("plane", "the near half (a plane)"))


def open_cut(kind, keys, lo, hi, towards, grid, name=None):
    """A cut that opens the structures keys inside the box lo..hi (voxels, x y z) towards the camera: a quarter wedge
    around Z facing `towards` (the direction from the middle to the camera), the top half of that wedge (an eighth),
    or a plane taking away the half nearest the camera. It cuts only inside the box (a little larger), so the same
    structure elsewhere and everything else stay whole."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float); mid = (lo + hi) / 2.0
    t = np.asarray(towards, float); t = t / (np.linalg.norm(t) or 1.0)
    within = {a: [float(lo[i]) - 1.0, float(hi[i]) + 1.0] for i, a in enumerate("xyz")}
    if kind in ("quarter", "eighth"):
        c = new_cut("wedge", grid, name=name, applies_to=list(keys), keep="outside")
        th = float(np.degrees(np.arctan2(t[1], t[0]))) if np.hypot(t[0], t[1]) > 1e-6 else 0.0
        c.update(angle=90.0, axis="z", start=round((th - 45.0) % 360.0, 3))
        c["plane"] = {"point": [float(v) for v in mid], "normal": [1.0, 0.0, 0.0]}
        if kind == "eighth":
            within["z"] = [float(mid[2]), float(hi[2]) + 1.0]
    else:  # keeps the side its normal points to: away from the camera
        c = new_cut("plane", grid, name=name, applies_to=list(keys), keep="inside")
        c["plane"] = {"point": [float(v) for v in mid], "normal": [float(v) for v in -t]}
    c["within"] = within
    return c
