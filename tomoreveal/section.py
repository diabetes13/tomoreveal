"""PLAN-looks 8.4 / 8.5: the painted cross-section (no Qt), a part setting for any look.

`part["section"] = {"on": True, "cut": cut id, "depth": voxels}`. The cut is a slab `depth` voxels thick (cuts.py),
switched on only in its part, with cut faces `cap` "painted" (the structure's colour a little lighter, flat; the
renderer). The part looks straight down at it (`view` tilt 0) with a narrow field of view, so the picture is nearly
flat, and the depth fade runs over the slab (frames "dr"): what lies behind the cut fades into the background over
`depth` voxels and nothing further shows. Membranes are drawn solid in it (part look `membranes` "own"), so their cut
is a band. The slice is hidden. The cut can move with the usual moving cuts (`part["cuts"]["move"]`).
"""
import math

import numpy as np

DEPTH = 30.0  # voxels behind the cut that show
FOV = 6.0     # degrees: nearly flat (the movie's own projection stays; the camera moves back to keep the size)


def section_of(part):
    s = (part or {}).get("section")
    return s if isinstance(s, dict) and s.get("on") else None


def depth_of(part):
    s = section_of(part) or {}
    try:
        return max(1.0, float(s.get("depth", DEPTH)))
    except (TypeError, ValueError):
        return DEPTH


def new_section(spec, grid, at=None, name=None):
    """A new cross-section part and its cut (added to spec["cuts"]; the part is returned, not inserted). at: the depth
    (z, voxels) of the cut; default the middle of the volume."""
    from . import cuts as cm
    from .parts import new_part, tomogram_setting
    nz = grid[0]; z = float((nz - 1) / 2.0 if at is None else at)
    part = new_part("hold", seconds=4.0)
    n = len(cm.cuts_of(spec)) + 1
    cut = cm.new_cut("slab", grid, name=name or f"Cut {n} (cross-section)")
    mid = cm.middle(grid)
    cut["plane"] = {"point": [float(mid[0]), float(mid[1]), z - DEPTH / 2.0], "normal": [0.0, 0.0, 1.0]}
    cut.update(width=DEPTH, cap="painted", only_in=[part["id"]], show_frame=False)
    spec.setdefault("cuts", []).append(cut)
    part.update(section={"on": True, "cut": cut["id"], "depth": DEPTH}, view={"tilt": 0.0, "az": 0.0, "zoom": 1.0},
                tomogram=tomogram_setting("hidden"), look={"style": "painted", "membranes": "own"})
    return part, cut


def sharing(spec, part):
    """The parts that show the same cut as this cross-section (itself, and the other pieces of a split one)."""
    cid = (section_of(part) or {}).get("cut")
    return [p for p in spec.get("shots") or [] if cid is not None and (section_of(p) or {}).get("cut") == cid]


def set_depth(spec, part, depth):
    """How far behind the cut things show (the slab keeps its front face where it is); in every part that shares it."""
    from . import cuts as cm
    s = section_of(part)
    if s is None:
        return
    depth = max(1.0, float(depth)); c = cm.find(spec, s.get("cut"))
    if c is not None and c.get("shape") == "slab":
        w0 = float(c.get("width", depth)); n = cm.normal_of(c); p = cm.point_of(c, (0, 0, 0)) if (c.get("plane") or {}).get("point") else None
        if p is not None:  # (the face nearer the camera, the top one, stays)
            c["plane"]["point"] = [float(v) for v in p + n * (w0 - depth) / 2.0]
        c["width"] = depth
    for p in (part, *sharing(spec, part)):
        section_of(p)["depth"] = depth


def section_frames(spec, ds, frames, fr):
    """The frames of section parts: a narrow field of view (the camera moved back to keep the size) and the depth fade
    over the slab, wherever the (maybe moving) cut is in that frame."""
    from . import cuts as cm
    from .camera import frame_axes
    parts = {p.get("id"): p for p in spec.get("shots") or [] if section_of(p)}
    if not parts:
        return
    t0 = math.tan(math.radians(fr.fov) / 2.0); t1 = math.tan(math.radians(FOV) / 2.0)
    for f in frames:
        p = parts.get(f.get("part"))
        if p is None or f.get("card") is not None:
            continue
        pose = dict(f["pose"]); k = t0 / t1
        if not fr.ortho:
            pose["dist"] = float(pose["dist"]) * k; pose["fov"] = FOV
            if pose.get("pos") is not None:
                c = np.asarray(pose["c"], float); pose["pos"] = c + (np.asarray(pose["pos"], float) - c) * k
        f["pose"] = pose
        cut = next((c for c in cm.active(spec, f, ds.shape, cm.reach_of(spec, ds, f)) if c["id"] == section_of(p).get("cut")), None)
        if cut is None:
            continue
        cam, d, _, _ = frame_axes(fr, pose)
        n = cm.normal_of(cut); m = cm.point_of(cut, ds.shape); w = float(cut.get("width", DEPTH))
        dn = float(d @ n)
        if abs(dn) < 0.2:
            continue
        t = sorted(float(((m + s * n * w / 2.0) - cam) @ n) / dn for s in (-1.0, 1.0))
        f["dr"] = (max(0.0, t[0]), max(0.0, t[1]))
