"""Cuts as objects (PLAN-3.7 Phase 10.1, R22): more cuts than the one clip box, each applying to some structures only.

spec["cuts"] is a list of cuts:
    {"id", "name", "shape": "box" | "plane" | "slab" | "wedge",
     "box": {"x": [a, b] | None, "y": ..., "z": ...},                 (box; None = the whole range)
     "plane": {"point": [x, y, z] | None, "normal": [x, y, z]},       (plane, slab, wedge; point None = the middle)
     "width": voxels (slab), "angle": degrees (wedge), "axis": "x" | "y" | "z" (wedge), "start": degrees (wedge),
     "applies_to": "all" | [structure keys, and "slice" for the tomogram slice],
     "keep": "inside" | "outside", "cap": "none" | "pale" | "solid", "show_frame": bool, "lock": bool}
The clip box (Data step, Keep only a part) stays where it is and acts as the first cut, "the whole tomogram", so older
projects are unchanged. A part may switch cuts on and off: part["cuts"] = {"on": [ids]} (missing = every cut).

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


def new_cut(shape, grid, name=None, applies_to="all", keep=None):
    """A new cut of this shape for a grid (nz, ny, nx), in the middle: a box over the middle half in X and Y, a plane
    across X, a slab 10 voxels thick, a quarter wedge around Z."""
    nz, ny, nx = grid
    c = dict(id=secrets.token_hex(4), name=name or f"Cut ({SHAPE_WORDS[shape].split(' (')[0]})", shape=shape,
             applies_to=applies_to if applies_to == "all" else list(applies_to),
             keep=keep or ("outside" if shape == "wedge" else "inside"), cap="none", show_frame=True)
    if shape == "box":
        c["box"] = {"x": [nx // 4, nx - 1 - nx // 4], "y": [ny // 4, ny - 1 - ny // 4], "z": None}
    else:
        c["plane"] = {"point": None, "normal": [1.0, 0.0, 0.0]}
    if shape == "slab":
        c["width"] = 10.0
    if shape == "wedge":
        c.update(angle=90.0, axis="z", start=0.0)
    return c


def cuts_of(spec):
    return [c for c in (spec.get("cuts") or []) if isinstance(c, dict) and c.get("shape") in SHAPES and c.get("id")]


def find(spec, cid):
    return next((c for c in cuts_of(spec) if c["id"] == cid), None)


def on_in(spec, part):
    """The ids of the cuts that are on in this part (all, unless the part says)."""
    ids = [c["id"] for c in cuts_of(spec)]
    own = (part or {}).get("cuts")
    if isinstance(own, dict) and isinstance(own.get("on"), list):
        return [i for i in ids if i in own["on"]]
    return ids


def applies(cut, key):
    """Whether a cut applies to a structure key (or "slice", the tomogram slice)."""
    to = cut.get("applies_to", "all")
    return to == "all" or (isinstance(to, list) and key in to)


def frame_cuts(spec, frames):
    """Frames get "cuts": the ids that are on in their part (only when the movie has cuts, so older plans stay)."""
    if not cuts_of(spec):
        return
    by_id = {p.get("id"): p for p in spec.get("shots") or []}
    for f in frames:
        f["cuts"] = on_in(spec, by_id.get(f.get("part")))


def active(spec, s):
    """The cuts drawn in frame s."""
    ids = s.get("cuts")
    cs = cuts_of(spec)
    return cs if ids is None else [c for c in cs if c["id"] in ids]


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


def on_gpu(cut):
    """A cut drawn by tightening the clip box planes: a box keeping its inside, or a plane along X, Y or Z."""
    if cut["shape"] == "box":
        return cut.get("keep", "inside") == "inside"
    return cut["shape"] == "plane" and axis_normal(normal_of(cut)) is not None


def gpu_bounds(cuts, key, grid):
    """[x0, x1, y0, y1, z0, z1] (voxels, inclusive) that the box-like cuts applying to key keep, or None when they keep
    everything."""
    big = 1e9; b = [-big, big, -big, big, -big, big]; any_ = False
    for c in cuts:
        if not on_gpu(c) or not applies(c, key):
            continue
        any_ = True
        if c["shape"] == "box":  # (a side left at the whole range cuts nothing, as the clip box)
            bx = c.get("box") or {}
            for i, a in enumerate("xyz"):
                if bx.get(a):
                    lo, hi = map(float, bx[a]); b[2 * i] = max(b[2 * i], lo); b[2 * i + 1] = min(b[2 * i + 1], hi)
        else:  # a plane keeps the side its normal points to
            i, sgn = axis_normal(normal_of(c)); v = float(point_of(c, grid)[i])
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
                    float(c.get("angle", 90.0)), c.get("axis", "z"), float(c.get("start", 0.0))))
    return tuple(out)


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


# ---- settings that move with the grid
def flip_cuts(spec, grid, axes):
    nz, ny, nx = grid; n = {"x": nx, "y": ny, "z": nz}
    for c in cuts_of(spec):
        b = c.get("box") or {}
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
        if c["shape"] == "wedge" and any(a != c.get("axis", "z") for a in axes):
            # a flip across the wedge's plane mirrors its opening: the same faces, the other way round
            flips = [a for a in axes if a != c.get("axis", "z")]
            u = [x for x in "xyz" if x != c.get("axis", "z")]
            t0, ang = float(c.get("start", 0.0)), float(c.get("angle", 90.0))
            for a in flips:
                t0 = (180.0 - t0 - ang) if a == u[0] else (-t0 - ang)
            c["start"] = t0 % 360.0


def bin_cuts(spec, r, grid=None):
    top = None if grid is None else {"x": grid[2] - 1, "y": grid[1] - 1, "z": grid[0] - 1}
    for c in cuts_of(spec):
        b = c.get("box") or {}
        for a in "xyz":
            if b.get(a):
                b[a] = [int(round(v * r)) for v in b[a]]
                if top:
                    b[a] = [max(0, min(top[a], v)) for v in b[a]]
        pl = c.get("plane")
        if isinstance(pl, dict) and pl.get("point") is not None:
            pl["point"] = [float(v) * r for v in pl["point"]]
        if c.get("width") is not None:
            c["width"] = float(c["width"]) * r


def reset_positions(spec):
    """Another grid: boxes and points belonged to the old one (the cuts, their shapes and what they apply to stay)."""
    for c in cuts_of(spec):
        if c.get("box"):
            c["box"] = {"x": None, "y": None, "z": None}
        if isinstance(c.get("plane"), dict):
            c["plane"]["point"] = None


def uses_cuts(spec):
    return bool(cuts_of(spec))
