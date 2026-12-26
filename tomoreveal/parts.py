"""The parts of a movie: what a close-up shows, making parts, bringing old settings up to date, and naming them."""
import copy
import os
import uuid

import numpy as np

from .common import UserError
from .paths import PATH_CAMERA


def class_spec(spec, ds, k):
    """Settings of structure k: keyed by its stable key (3.2), or by its number in older settings. A structure removed
    from the project (PLAN-3.7 5.3) reads as switched off everywhere; its own settings are kept for Bring back."""
    cls = spec.get("classes", {}); c = ds.classes.get(k, {})
    out = cls.get(c.get("key")) or cls.get(str(k)) or {}
    if spec.get("removed") and c.get("key") in spec["removed"]:
        return {**out, "show": False}
    return out


def removed_keys(spec):
    """Keys of the structures removed from the project (5.3); the files are never changed."""
    return [k for k in (spec.get("removed") or []) if isinstance(k, str)]


def structure_order(spec, ds, ids=None, removed=False):
    """Structure ids in the order the window lists them (5.1, R17): spec["order"] (structure keys) first, then the rest
    by number (new structures at the end). Drawing order and ids never change. ids: only these; removed: keep removed
    structures (else they are left out)."""
    ids = list(ds.classes) if ids is None else list(ids)
    gone = set() if removed else set(removed_keys(spec))
    key = {k: ds.classes[k]["key"] for k in ids if k in ds.classes}
    rank = {kk: i for i, kk in enumerate(spec.get("order") or [])}
    ids = [k for k in ids if k in key and key[k] not in gone]
    return sorted(ids, key=lambda k: (rank.get(key[k], len(rank)), k))


TOMOGRAM_MODES = ("default", "shown", "faded", "hidden")


# ---- close-up targets and the other structures ----
def object_structures(spec):
    """Keys of the structures of which the settings name single objects (close-ups, arrows, moves, fills): what has to be
    taken apart into objects before the movie can be planned."""
    out = set()

    def walk(v):
        if isinstance(v, dict):
            if v.get("component") is not None:
                out.update(v[k] for k in ("structure", "class") if isinstance(v.get(k), str))
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
            if len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], int) and "#" in v[0]:  # (a fill's [key, object])
                out.add(v[0])
    walk([(spec or {}).get(k) for k in ("shots", "annotations", "fills")])
    return out


def target_items(tgt):
    """[(structure key, component or None)] of a close-up target: {"items": [{"structure", "component"}, ...]} (3.4),
    or the older single {"class", "component"}."""
    if not tgt:
        return []
    if isinstance(tgt.get("items"), list):
        return [(it.get("structure"), it.get("component")) for it in tgt["items"] if it.get("structure") is not None]
    if tgt.get("class") is not None:
        return [(tgt["class"], tgt.get("component"))]
    return []


def part_region(part):
    """The box (lo, hi) in voxels (x, y, z) of a close-up framed on a region drawn in the preview (3.5), or None."""
    r = part.get("region") if isinstance(part, dict) else None
    if not isinstance(r, dict) or r.get("lo") is None or r.get("hi") is None:
        return None
    lo, hi = np.asarray(r["lo"], float), np.asarray(r["hi"], float)
    return np.minimum(lo, hi), np.maximum(np.maximum(lo, hi), np.minimum(lo, hi) + 1.0)


def span_u(part, j, n):
    """Where the j-th of a part's n main frames is in its whole motion (0..1). A piece of a split part plays its stretch of
    the original's frames (part["span"], docs/dev/split.md), resampled to its own n; a whole part goes from 0 to 1."""
    sp = part.get("span") if isinstance(part, dict) and isinstance(part.get("span"), dict) else None
    if sp is None:
        return j / max(1, n - 1)
    of = max(1, int(sp.get("of", n))); a = int(sp.get("from", 0)); b = int(sp.get("to", of - 1))
    return (a + (b - a) * j / max(1, n - 1)) / max(1, of - 1)


def span_of(part, m):
    """(of, from, to) of a split part's stretch (docs/dev/split.md); a whole part of m frames: (m, 0, m - 1)."""
    sp = part.get("span") if isinstance(part.get("span"), dict) else None
    if sp is None:
        return m, 0, m - 1
    return int(sp.get("of", m)), int(sp.get("from", 0)), int(sp.get("to", int(sp.get("of", m)) - 1))


def part_frames(part, fps):
    """Frames of a part's main phase from its length (at least one; 0.1 s at the least, as the plan does)."""
    return max(1, round(fps * max(0.1, float(part.get("seconds", 5)))))


def carried_frames(shots, i, own, fps):
    """A piece of a split part (shots[i], `own` frames) and the pieces right after it that carry its motion on: their
    frames together (a whole-part fade runs over all of them, review 2026-12-09). The later pieces follow on without a
    gap in the original's frames and are switched on."""
    first = shots[i]; owner = first.get("split_from") or first.get("id"); total, prev = own, first
    for q in shots[i + 1:]:
        if not q.get("on", True):
            continue
        sq, sp = q.get("span"), prev.get("span")
        if not (isinstance(sq, dict) and isinstance(sp, dict) and q.get("split_from") == owner
                and int(sq.get("from", -1)) == int(sp.get("to", -2)) + 1):
            break
        total += part_frames(q, fps); prev = q
    return total


def slice_axis(p):
    """The axis a slide moves along (PLAN-3.7 10.2): "z" (as always), or "x" / "y" (a side section of the tomogram)."""
    a = (p or {}).get("slice_axis")
    return a if a in ("x", "y") else "z"


def slice_angle(p):
    """After PLAN-3.7 (10.2.5): the unit normal of a slide along any angle (part["slice_axis"] "any" with
    part["slice_angle"] = {"tilt": degrees from Z, "turn": degrees around Z from X}), or None."""
    if (p or {}).get("slice_axis") != "any":
        return None
    a = p.get("slice_angle") if isinstance(p.get("slice_angle"), dict) else {}
    t, f = np.radians(float(a.get("tilt", 30.0))), np.radians(float(a.get("turn", 0.0)))
    return np.array([np.sin(t) * np.cos(f), np.sin(t) * np.sin(f), np.cos(t)])


def angle_of(n):
    """{"tilt", "turn"} (degrees, rounded) of a direction (the camera's, for example)."""
    n = np.asarray(n, float); n = n / (np.linalg.norm(n) or 1.0)
    if n[2] < 0:
        n = -n  # (a plane facing down is the same plane: structures above it show)
    return {"tilt": round(float(np.degrees(np.arccos(min(1.0, n[2])))), 1),
            "turn": round(float(np.degrees(np.arctan2(n[1], n[0]))) % 360.0, 1)}


def plane_range(n, shape, box=None):
    """(first, last) distance along n from the middle of the tomogram that a plane facing n passes through the
    tomogram (or the clip box ((x0, y0, z0), (x1, y1, z1)))."""
    nz, ny, nx = shape; mid = np.array([(nx - 1) / 2.0, (ny - 1) / 2.0, (nz - 1) / 2.0])
    (x0, y0, z0), (x1, y1, z1) = box if box else ((0, 0, 0), (nx - 1, ny - 1, nz - 1))
    d = [float((np.array([x, y, z], float) - mid) @ n) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    return min(d), max(d)


def slice_region(p):
    """PLAN-3.7 10.5: ((x0, y0), (x1, y1)) of the region of the slice a slide shows close up, or None."""
    r = (p or {}).get("slice_region")
    if not isinstance(r, dict) or not r.get("x") or not r.get("y"):
        return None
    (x0, x1), (y0, y1) = sorted(map(float, r["x"])), sorted(map(float, r["y"]))
    return (x0, y0), (x1, y1)


def thickness_of(spec, part=None):
    """How many neighbouring slices the slice shows the mean of (10.6): the part's own choice, else the movie's (1)."""
    def ok(v):
        try:
            v = int(v)
        except (TypeError, ValueError):
            return None
        return v if v >= 1 and v % 2 == 1 else None
    own = ok((part or {}).get("slice_thickness"))
    return own if own is not None else (ok(((spec or {}).get("style") or {}).get("slice_thickness")) or 1)


def mean_slice(arr, k, n=1, axis="z"):
    """Slice k of a volume (z, y, x) across `axis`, as the mean of the n slices centred on it (fewer at the edges);
    n = 1 gives the slice itself, unchanged."""
    i = {"z": 0, "y": 1, "x": 2}[axis]; m = arr.shape[i]; k = int(min(m - 1, max(0, k)))
    if n <= 1:
        return arr[k] if i == 0 else (arr[:, k, :] if i == 1 else arr[:, :, k])
    h = n // 2; a, b = max(0, k - h), min(m, k + h + 1)
    sl = [slice(None)] * 3; sl[i] = slice(a, b)
    return np.asarray(arr[tuple(sl)], np.float32).mean(axis=i)


CROP_OUTSIDE = (("hidden", "hide"), ("dimmed", "dim"), ("blurred", "blur"))


def slice_crop(p):
    """PLAN-3.7 10.5 D2: a part's crop of the slice {x, y, outside hide / dim / blur, dim, outline}, or None."""
    c = (p or {}).get("slice_crop")
    if not isinstance(c, dict) or not c.get("x") or not c.get("y") or c.get("outside") not in ("hide", "dim", "blur"):
        return None
    return c


def flip_spec(spec, shape, axes):
    """Points, boxes and slice numbers of the settings moved along when the volume is flipped in `axes` (3.5): arrows,
    drawn frames, camera path points, view offsets, the clip box and slice numbers then still mean the same things.
    (Objects in focus are found again by the window, which can look at the new surfaces.)"""
    nz, ny, nx = shape; n = {"x": nx, "y": ny, "z": nz}; idx = {"x": 0, "y": 1, "z": 2}
    axes = [a for a in "xyz" if a in axes]
    if not axes:
        return spec

    def pt(p):
        if p is None:
            return p
        q = [float(v) for v in p]
        for a in axes:
            q[idx[a]] = n[a] - 1 - q[idx[a]]
        return q

    def offset(p):
        if p is None:
            return p
        q = [float(v) for v in p]
        for a in axes:
            q[idx[a]] = -q[idx[a]]
        return q

    def span(ab, a):
        lo, hi = int(ab[0]), int(ab[1])
        return [n[a] - 1 - hi, n[a] - 1 - lo]
    for a in spec.get("annotations") or []:
        for anc in [a.get("anchor"), a.get("pin")] + list(a.get("more") or []):
            if isinstance(anc, dict) and anc.get("xyz") is not None:
                anc["xyz"] = pt(anc["xyz"])
    for v in [spec.get("view")] + [p.get("view") for p in spec.get("shots", [])]:
        if isinstance(v, dict) and v.get("pan") is not None:
            v["pan"] = offset(v["pan"])
        if isinstance(v, dict) and v.get("pivot") is not None:  # a turning centre set by the user (free rotation): the
            v["pivot"] = pt(v["pivot"])                         # same place (the orientation, like tilt and az, stays)
    for p in spec.get("shots", []):
        r = p.get("region")
        if isinstance(r, dict) and r.get("lo") is not None and r.get("hi") is not None:
            lo, hi = pt(r["lo"]), pt(r["hi"])
            r["lo"], r["hi"] = [min(u, w) for u, w in zip(lo, hi)], [max(u, w) for u, w in zip(lo, hi)]
        for w in p.get("waypoints") or []:
            for key in ("point", "pos", "focal"):
                if isinstance(w, dict) and w.get(key) is not None:
                    w[key] = pt(w[key])
        if isinstance(p.get("track"), list):  # 2026-12-24: a camera from Blender: the same places, never mirrored
            p["track"] = [[*pt(r[:3]), *pt(r[3:6]), *offset(r[6:9]), *r[9:]] for r in p["track"]]
        if isinstance(p.get("centre"), list) and len(p["centre"]) == 3:  # Phase 9: a clicked turning centre
            p["centre"] = pt(p["centre"])
        om = p.get("object_move")  # Phase 11: a moving object's centre, own axis and cut plane go with it
        if isinstance(om, dict):
            if isinstance(om.get("centre"), list) and len(om["centre"]) == 3:
                om["centre"] = pt(om["centre"])
            if isinstance((om.get("move") or {}).get("axis"), list) and len(om["move"]["axis"]) == 3:
                om["move"]["axis"] = offset(om["move"]["axis"])
            if isinstance(om.get("cut"), dict) and isinstance(om["cut"].get("normal"), list):
                om["cut"]["normal"] = offset(om["cut"]["normal"])
        mv = p.get("move")  # Phase 9: a direction of its own turns with the volume
        if isinstance(mv, dict) and isinstance(mv.get("axis"), list) and len(mv["axis"]) == 3:
            mv["axis"] = offset(mv["axis"])
        sc = p.get("step_camera")  # 2026-12-17 Steps: the same place, seen from the mirrored side
        if isinstance(sc, dict) and sc.get("c") is not None and sc.get("pos") is not None:
            sc["c"], sc["pos"] = pt(sc["c"]), pt(sc["pos"])
            if sc.get("up") is not None:
                sc["up"] = offset(sc["up"])
        if isinstance(p.get("model_place"), dict):  # 2026-12-17 Steps stage 2: a model's place in this part
            from .models import flip_place
            p["model_place"] = {k: flip_place(v, axes, shape) if isinstance(v, dict) else v for k, v in p["model_place"].items()}
        cam = p.get("camera")  # beside a path: still beside the same thing (z does not change which side is left)
        if isinstance(cam, dict) and cam.get("side") in ("left", "right") and ("x" in axes) != ("y" in axes):
            cam["side"] = "right" if cam["side"] == "left" else "left"
        for rk in ("slice_region", "slice_crop"):  # 10.5: a region or crop of the slice stays on the same place
            reg = p.get(rk)
            if isinstance(reg, dict):
                for a in ("x", "y"):
                    if a in axes and reg.get(a):
                        lo, hi = reg[a]; reg[a] = [n[a] - 1 - hi, n[a] - 1 - lo]
        nrm = slice_angle(p) if p.get("type") == "slide" else None
        if nrm is not None:  # (10.2.5: the plane's direction flips with the volume; distances from the middle stay)
            for a in axes:
                nrm[{"x": 0, "y": 1, "z": 2}[a]] *= -1.0
            t = float(np.degrees(np.arccos(max(-1.0, min(1.0, nrm[2])))))
            f = float(np.degrees(np.arctan2(nrm[1], nrm[0]))) % 360.0
            p["slice_angle"] = {"tilt": round(t, 4), "turn": round(f, 4)}
        elif p.get("type") == "slide" and slice_axis(p) in axes:  # (10.2: numbers count along the slide's own axis)
            for key in ("from", "to"):
                v = p.get(key)
                if isinstance(v, int) and not isinstance(v, bool):  # a chosen slice stays the same slice ("first" and
                    p[key] = n[slice_axis(p)] - 1 - v                   # "last" stay the bottom and the top)
    from .cuts import flip_cuts
    flip_cuts(spec, shape, axes)  # PLAN-3.7 10.1
    from .fills import rescale as move_fills  # PLAN-looks 10.1: points, lines, polygons, slice ranges
    move_fills(spec, pt, lambda d: d, lambda v, a: (n[a] - 1 - int(v)) if a in axes else int(v))
    from .models import flip_place
    for mo in spec.get("models") or []:  # PLAN-3.7 14: the place mirrored, the model turned (never mirrored)
        if isinstance(mo, dict) and mo.get("place"):
            mo["place"] = flip_place(mo["place"], axes, shape)
    c = spec.get("clip")
    if isinstance(c, dict):
        for a in axes:
            if c.get(a):
                c[a] = span(c[a], a)
    if "z" in axes and spec.get("z_range"):
        spec["z_range"] = span(spec["z_range"], "z")
    return spec


def bin_spec(spec, r, shape=None, old=None):
    """Points, boxes, slice numbers and sizes in the settings scaled by r when the volume is shown at another size
    ("Open smaller", 3.6; r = old bin / new bin, so 0.5 going from full to half size). Like flip_spec, the settings then
    still mean the same places. shape: the new grid (nz, ny, nx), to keep numbers inside it; old: the grid before.
    A range goes to the whole voxels that hold it (grid_change.cover); points are not rounded."""
    if r == 1:
        return spec
    from .grid_change import ranger
    rescale_spec(spec, lambda p: [float(v) * r for v in p], lambda d: float(d) * r, lambda v, a: int(v) * r, shape, ranger(r, old, shape))
    for cl in (spec.get("classes") or {}).values():  # sizes in voxels: the same objects are left out
        if isinstance(cl, dict) and cl.get("min_object_voxels"):
            cl["min_object_voxels"] = max(1, int(round(float(cl["min_object_voxels"]) * r ** 3)))
    return spec


def rescale_spec(spec, to_point, to_length, to_index, shape=None, to_range=None):
    """Every position in the settings moved: to_point maps a point [x, y, z] (voxels), to_length a distance, to_index(v,
    axis) a voxel number along "x" / "y" / "z" (rounded and kept inside `shape` here), to_range(v, w, axis) both ends of a
    range (left out: each end by itself). Used by half size (bin_spec) and
    by importing parts onto another tomogram (trparts). Directions stay as they are."""
    top = None if shape is None else {"x": shape[2] - 1, "y": shape[1] - 1, "z": shape[0] - 1}

    def pt(p):
        return None if p is None else to_point(p)

    def one(v, a):
        v = int(round(to_index(v, a)))
        return max(0, min(top[a], v)) if top else max(0, v)

    def ends(v, w, a):
        return [one(v, a), one(w, a)] if to_range is None else to_range(v, w, a)
    for a in spec.get("annotations") or []:
        for anc in [a.get("anchor"), a.get("pin")] + list(a.get("more") or []):
            if isinstance(anc, dict) and anc.get("xyz") is not None:
                anc["xyz"] = pt(anc["xyz"])
    for v in [spec.get("view")] + [p.get("view") for p in spec.get("shots", [])]:
        if isinstance(v, dict) and v.get("pan") is not None:
            v["pan"] = pt(v["pan"])
        if isinstance(v, dict) and v.get("pivot") is not None:  # (free rotation)
            v["pivot"] = pt(v["pivot"])
    for p in spec.get("shots", []):
        reg = p.get("region")
        if isinstance(reg, dict) and reg.get("lo") is not None and reg.get("hi") is not None:
            reg["lo"], reg["hi"] = pt(reg["lo"]), pt(reg["hi"])
        for w in p.get("waypoints") or []:
            for key in ("point", "pos", "focal"):
                if isinstance(w, dict) and w.get(key) is not None:
                    w[key] = pt(w[key])
        if isinstance(p.get("track"), list):  # 2026-12-24: a camera from Blender
            p["track"] = [[*pt(r[:3]), *pt(r[3:6]), *r[6:10], to_length(r[10])] for r in p["track"]]
        if isinstance(p.get("centre"), list) and len(p["centre"]) == 3:  # Phase 9 (a direction of its own stays)
            p["centre"] = pt(p["centre"])
        om = p.get("object_move")  # Phase 11 (its axis and cut direction stay)
        if isinstance(om, dict) and isinstance(om.get("centre"), list) and len(om["centre"]) == 3:
            om["centre"] = pt(om["centre"])
        if isinstance(p.get("section"), dict) and p["section"].get("depth") is not None:  # PLAN-looks 8.4 (voxels)
            p["section"]["depth"] = to_length(p["section"]["depth"])
        sc = p.get("step_camera")  # 2026-12-17 Steps
        if isinstance(sc, dict) and sc.get("c") is not None and sc.get("pos") is not None:
            sc["c"], sc["pos"] = pt(sc["c"]), pt(sc["pos"])
            if isinstance(sc.get("scale"), (int, float)):
                sc["scale"] = to_length(sc["scale"])
        if isinstance(p.get("model_place"), dict):  # 2026-12-17 Steps stage 2
            from .models import rescale_place
            p["model_place"] = {k: rescale_place(v, to_point) if isinstance(v, dict) else v for k, v in p["model_place"].items()}
        cam = p.get("camera")
        if p.get("type") == "path" and isinstance(cam, dict) and cam.get("distance") is not None:
            cam["distance"] = to_length(cam["distance"])  # in units of 60 voxels: the same distance in nm
        if p.get("type") == "slide":
            nums = [k for k in ("from", "to") if isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool)]
            if slice_angle(p) is not None:
                for key in nums:
                    p[key] = to_length(p[key])  # (10.2.5: a distance from the middle along the plane's direction)
            elif len(nums) == 2 and isinstance(p["from"], int) and isinstance(p["to"], int):
                p["from"], p["to"] = ends(p["from"], p["to"], slice_axis(p))
            else:
                for key in nums:
                    if isinstance(p[key], int):  # (the other end is "first", "last" or where the slice is)
                        other = p.get("to" if key == "from" else "from")
                        p[key] = ends(0, p[key], slice_axis(p))[1] if other == "first" else ends(p[key], p[key], slice_axis(p))[0]
        for rk in ("slice_region", "slice_crop"):  # 10.5
            reg = p.get(rk)
            if isinstance(reg, dict):
                for a in ("x", "y"):
                    if reg.get(a):
                        reg[a] = ends(reg[a][0], reg[a][1], a)
    from .cuts import rescale_cuts
    rescale_cuts(spec, to_point, to_length, to_index, shape, to_range)  # PLAN-3.7 10.1
    from .fills import rescale as rescale_fills
    rescale_fills(spec, to_point, to_length, one, to_range)  # PLAN-looks 10.1
    from .models import rescale_place
    for mo in spec.get("models") or []:  # PLAN-3.7 14
        if isinstance(mo, dict) and mo.get("place"):
            mo["place"] = rescale_place(mo["place"], to_point)
    c = spec.get("clip")
    if isinstance(c, dict):
        for a in "xyz":
            if c.get(a):
                c[a] = ends(c[a][0], c[a][1], a)
    if spec.get("z_range"):
        spec["z_range"] = ends(spec["z_range"][0], spec["z_range"][1], "z")
    styles = [(cl or {}).get("style") for cl in (spec.get("classes") or {}).values() if isinstance(cl, dict)]
    styles += [v for p in spec.get("shots") or [] if isinstance(p, dict)
               for v in (((p.get("look") or {}).get("styles") or {}).values() if isinstance(p.get("look"), dict) else ())]
    from .flat_membrane import GAPS
    for cl in (spec.get("classes") or {}).values():  # 2026-12-24: a flat sheet's typed thickness, the same in nm
        flat = cl.get("flat") if isinstance(cl, dict) else None
        if isinstance(flat, dict):
            if flat.get("thickness"):
                flat["thickness"] = to_length(flat["thickness"])
            if flat.get("gaps"):  # (one of the sizes offered)
                flat["gaps"] = min((v for _t, v in GAPS), key=lambda v: abs(v - to_length(flat["gaps"])))
    for st in styles:  # PLAN-3.7 12: mesh lines the same distance apart in nm
        if isinstance(st, dict) and st.get("spacing"):
            st["spacing"] = max(0.5, to_length(st["spacing"]))
    return spec


def focus_box(part, ds, pad=True):
    """The box a close-up frames: the drawn region when there is one, else the box of the objects in focus."""
    r = part_region(part)
    if r is not None:
        return r
    return ds.targets_box(part.get("target") or {}, pad=pad)


def make_target(items):
    """A close-up target from [(structure key, component or None)]."""
    return {"items": [{"structure": k, "component": None if c is None else int(c)} for k, c in items]}


OTHER_COLOURS = ("keep", "grey", "darken")


def others_of(v):
    """(colour, opacity) of the other structures during a close-up. Older settings: grey = (grey, 1), hide = (keep, 0),
    keep = (keep, 1). {"colour": "hide"} (3.5) hides them; its opacity is kept for when another colour is chosen."""
    if isinstance(v, dict):
        c = v.get("colour", "grey")
        if c == "hide":
            return "keep", 0.0
        return (c if c in OTHER_COLOURS else "grey"), float(min(1.0, max(0.0, v.get("opacity", 1.0))))
    return {"grey": ("grey", 1.0), "hide": ("keep", 0.0), "keep": ("keep", 1.0)}.get(v, ("grey", 1.0))


def others_choice(v):
    """(choice shown in the window: keep / grey / darken / hide, opacity shown) of the other structures."""
    if isinstance(v, dict):
        c = v.get("colour", "grey")
        return (c if c in OTHER_COLOURS + ("hide",) else "grey"), float(min(1.0, max(0.0, v.get("opacity", 1.0))))
    c, o = others_of(v)
    return ("hide", 1.0) if o <= 0 else (c, o)


def set_others_choice(v, colour=None, opacity=None):
    """New others setting from the window's colour choice and/or opacity."""
    c, o = others_choice(v)
    return dict(colour=c if colour is None else colour, opacity=o if opacity is None else float(opacity))


EACH_CHOICES = ("glass", "hide")  # per structure in one close-up (3.5): see-through, hidden


def each_of(part):
    """{structure key: "glass" | "hide"} of a close-up: structures drawn see-through or hidden in this part only."""
    return {k: v for k, v in (part.get("each") or {}).items() if v in EACH_CHOICES}


def hidden_in(part):
    """Structure keys hidden in this part (3.6: any kind of part; close-ups also through their own `each`)."""
    return {k for k, v in each_of(part).items() if v == "hide"}


def opacity_in(part):
    """{structure key: 0..1} of a part (2026-12-13; any kind of part): the structure's opacity in this part, as a
    share of its opacity in the movie (1 = as in the movie). Missing = as in the movie everywhere."""
    out = {}
    for k, v in ((part or {}).get("opacity") or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v:
            out[k] = min(1.0, max(0.0, float(v)))
    return {k: v for k, v in out.items() if v < 0.9995}


def chains_hidden_in(part):
    """{model structure key: [chain ids]} of a part (2026-12-16, the user: hide parts of a model in some parts of the
    movie): the chains (or pieces of a mesh, "1".."n") of a model left out in this part. Missing = all shown."""
    out = {}
    d = (part or {}).get("chains_hidden")
    for k, v in (d if isinstance(d, dict) else {}).items():
        if isinstance(k, str) and isinstance(v, list):
            ids = sorted({str(c) for c in v if isinstance(c, (str, int)) and not isinstance(c, bool)})
            if ids:
                out[k] = ids
    return out


def closeup_others(part):
    """The others setting a close-up's frames carry. Without per-structure choices it is the part's own setting
    (old projects draw exactly as before); with them, a dict that also holds "each"."""
    m = part.get("others", "grey"); each = each_of(part); w = part.get("swap"); stay = []
    if isinstance(w, dict) and isinstance(m, dict) and others_of(m) != ("keep", 1.0):
        # 2026-12-23: the structures that turn into the model are not among the others that fade (they go in the swap)
        stay = [k for k in w.get("out") or [] if isinstance(k, str)]
    soft = bool(part.get("soft_others")) and isinstance(m, dict)
    if not each and not stay and not soft:
        return m
    c, o = others_choice(m); out = dict(colour=c, opacity=o)
    if soft:
        out["lines"] = "fade"
    if each:
        out["each"] = each
    if stay:
        out["stay"] = stay
    return out


def closeup_caption(items, name_of):
    """Default caption: the structure's name for one item; "A and B" for two structures; "N objects" otherwise."""
    if not items:
        return ""
    keys = list(dict.fromkeys(k for k, _ in items))
    if len(items) == 1:
        return name_of(items[0][0])
    if len(keys) == 2 and all(c is None for _, c in items):
        return f"{name_of(keys[0])} and {name_of(keys[1])}"
    if len(keys) == 1:
        return f"{len(items)} {name_of(keys[0])} objects"
    return f"{len(items)} objects"


def tomogram_setting(mode="default", opacity=0.4, fade=0.5):
    """How a shot shows the tomogram slice: as the default (Look step), shown, faded to `opacity`, or hidden;
    the change happens over `fade` seconds at the start of the shot."""
    return dict(mode=mode, opacity=opacity, fade=fade)


def shot_tomogram(shot):
    """A shot's tomogram setting, also reading the older close-up option slice = "keep" / "hide"."""
    t = shot.get("tomogram")
    if isinstance(t, dict) and t.get("mode") in TOMOGRAM_MODES:
        return dict(tomogram_setting(), **t)
    return tomogram_setting("hidden" if shot.get("slice") == "hide" else "default")


def default_opacity(spec, has_tomo=True):
    """Tomogram slice opacity for the whole movie and the preview (Look step)."""
    if not has_tomo:
        return 0.0
    t = spec.get("style", {}).get("tomogram") or {}
    return float(min(1.0, max(0.0, t.get("opacity", 1.0)))) if t.get("show", True) else 0.0


def tomo_level_words(x):
    return "hidden" if x <= 0.005 else "shown" if x >= 0.995 else f"faded to {int(round(100 * x))} %"


def tomo_change(spec, plan, pid, has_tomo=True):
    """(text, acts) for a part's Tomogram row (3.13, the user's wish): what the change at its start really does. acts
    False when the fade time can't do anything: the first part, the same look as before, or right after a close-up
    (its flight back makes the change)."""
    shots = spec.get("shots") or []; ids = [p.get("id") for p in shots]
    part = next((p for p in shots if p.get("id") == pid), None)
    if part is None or plan is None or not has_tomo:
        return "", True
    idx = [i for i, f in enumerate(plan.frames) if f.get("part") == pid]
    if not idx:
        return "", True
    t = shot_tomogram(part)
    target = {"default": default_opacity(spec, has_tomo), "shown": 1.0, "hidden": 0.0}.get(t["mode"], float(min(1.0, max(0.0, t["opacity"]))))
    if idx[0] == 0:
        return "The movie starts like this.", False
    prev = plan.frames[idx[0] - 1]; qid = prev.get("part"); q = next((p for p in shots if p.get("id") == qid), None)
    n = ids.index(qid) + 1 if qid in ids else None; name = f"part {n}" if n else "the part before"
    if q is not None and q.get("type") == "focus":
        return "The flight back from the close-up already makes this change.", False
    before = float(prev.get("slice", target))
    if abs(before - target) < 0.01:
        return f"Same as {name}: nothing changes.", False
    if t.get("whole"):
        secs = float(part.get("seconds", 5)) + float(part.get("pause_before") or 0)
        how = f"slowly, across the whole part ({secs:.0f} s)"
    else:
        how = f"in the first {float(t['fade']):g} s of this part" if float(t["fade"]) > 0 else "at once, as the part starts"
    return f"From {name} ({tomo_level_words(before)}) to {tomo_level_words(target).replace('faded to ', '')}, {how}.", True


# ---------------------------------------------------------------------------------------------------------------
# Movie parts. spec["shots"] is the ordered list of parts; each has an "id" and a "type":
#   slide     the slice moves from `from` to `to` ("first", "last", "current" or a slice number), showing structures
#             "none", "above" (the slice), "all" or "keep"
#   overview  the camera shows the whole (or clipped) volume: motion rock / spin / none
#   focus     a close-up of a structure or of one object
#   hold      nothing moves
# Never address a part by its position in the list: use its id.
# ---------------------------------------------------------------------------------------------------------------
PART_TYPES = ("slide", "overview", "focus", "hold", "card", "path", "clip")
def text_block(text, role="text", size=1.2, x=0.5, y=0.5, anchor="middle-center", color="#ffffff", bold=False, align="center"):
    return dict(kind="text", text=text, role=role, size=size, x=x, y=y, anchor=anchor, color=color, bold=bold, align=align)


def image_block(path, height=0.12, x=0.97, y=0.95, anchor="bottom-right"):
    return dict(kind="image", path=path, height=height, x=x, y=y, anchor=anchor)
VIEW_TRANSITION = 1.5  # seconds of camera flight into a "View from here" part
CLOSEUP_TRANSITION = 1.3  # seconds of camera flight into and out of a close-up
OTHER_TRANSITION = 0.5
def new_id():
    return uuid.uuid4().hex[:8]


def _common(**kw):
    d = dict(id=new_id(), on=True, seconds=5, caption="", tomogram=tomogram_setting(), transition=None,
             pause_before=0.0, pause_after=0.0)
    d.update(kw)
    return d


def new_part(kind, **fields):
    """A part with defaults and a fresh id. kind: a preset (slide_up, reveal, overview, focus, hold) or a type."""
    if kind == "slide_up":
        p = _common(type="slide", seconds=7, pause_before=0.5, pause_after=0.25, structures="none", **{"from": "first", "to": "last"})
    elif kind == "reveal":
        p = _common(type="slide", seconds=7, pause_after=0.5, structures="above", **{"from": "last", "to": "first"})
    elif kind == "slide":
        p = _common(type="slide", seconds=7, structures="keep", **{"from": "current", "to": "last"})
    elif kind == "overview":
        p = _common(type="overview", seconds=6, motion="none", angle=25, view=None)  # still (3.5; was rock)
    elif kind == "view":  # "View from here": a still overview with its own camera position (pass view={tilt, az, zoom})
        p = _common(type="overview", seconds=3, motion="none", angle=25, view=dict(tilt=42.0, az=0.0, zoom=1.0),
                    transition=VIEW_TRANSITION)
    elif kind == "focus":
        p = _common(type="focus", seconds=5, target=None, others="grey", motion="orbit", zoom=1.0, angle=30, tilt=0.0,  # from the top (3.5)
                    steady_zoom=True, wiggle=dict(WIGGLE_3_5))
    elif kind == "hold":
        p = _common(type="hold", seconds=2)
    elif kind == "path":
        p = _common(type="path", seconds=10, source=dict(kind="follow", items=[]), waypoints=[], camera=dict(PATH_CAMERA),
                    speed="even", ease=True, reverse=False, others=dict(colour="keep", opacity=1.0), show_path_in_preview=True,
                    steadiness=50.0, interp=2)  # 3.5: a steady rail; points: even speed, zoom and field of view per point
        p["auto_flight"] = True  # 3.6: calm flights into and out of the path
    elif kind in ("card", "title_card", "end_card"):
        title = fields.pop("title", None)
        if kind == "title_card":
            blocks = [text_block(title or "Title", "title", 2.6, 0.5, 0.42, bold=True), text_block("", "subtitle", 1.2, 0.5, 0.55)]
        elif kind == "end_card":
            blocks = [text_block(title or "Thank you", "title", 2.6, 0.5, 0.42, bold=True),
                      text_block("", "subtitle", 1.0, 0.5, 0.56)]
        else:
            blocks = []
        p = _common(type="card", seconds=4, background=dict(kind="color", color="#000000", color2="#1c1f26", image=None),
                    blocks=blocks, fade_in=0.6, fade_out=0.6, transition_to_next="fade")
    elif kind == "clip":  # PLAN-3.7 15: a finished movie file (clips.py)
        p = _common(type="clip", seconds=fields.pop("seconds", 5), path=fields.pop("path", ""), duration=fields.pop("duration", None),
                    fit="fit", labels="hide", fade_in=0.0, fade_out=0.0, transition_to_next="cut")
        p["from"] = 0.0
    else:
        raise ValueError(f"unknown kind of part: {kind}")
    if p["type"] in ("slide", "overview", "focus"):
        p["ease_end"] = "gentle"  # 3.5: new parts slow down at their end; older parts (no key) stop as before
    if p["type"] == "overview":  # 3.6
        p.update(steady_zoom=True, centre="shown", ease_start="gentle", auto_flight=True)
    p.update(fields)
    if p["type"] in ("overview", "focus") and _keeps_going(p):  # a spin or rock keeps one speed to its end (the user:
        for k in ("ease_start", "ease_end"):                     # "slowing down at the end", "the speed is uneven")
            if k not in fields and k in p:
                p[k] = "sudden"
    return p


WINDOW_TOMOGRAM_PARTS = ("overview", "focus", "hold", "path")  # (not slides, cards, clips)


WINDOW_PATH_ZOOM = 0.5  # a new path through points made in the window: its zoom for all points


STEP_CHANGE = 1.5  # 2026-12-17 Steps: seconds the change from the part before takes (then the step holds)
STEP_HOLD = 2.5    # seconds a new step holds after its change
STEP_KEEP = ("each", "opacity", "chains_hidden", "chain_look", "overlays", "tomogram", "look", "cuts", "model_place")  # carried on


def step_of(part):
    """{"change": seconds} of a step (a Hold that moves to a camera of its own), or None."""
    if not isinstance(part, dict) or part.get("type") != "hold" or not isinstance(part.get("step"), dict):
        return None
    ch = part["step"].get("change", STEP_CHANGE)
    ch = float(ch) if isinstance(ch, (int, float)) and not isinstance(ch, bool) and ch >= 0 else STEP_CHANGE
    return {"change": min(30.0, ch)}


def camera_json(fr, pose):
    """A frame's pose as a step's own camera (plain numbers): the focus c, the camera pos and up, its distance and
    scale, and a field of view of its own when the pose has one."""
    from .camera import pose_camera
    pos, c, up, _, _ = pose_camera(fr, pose)
    out = {"c": [round(float(v), 4) for v in c], "pos": [round(float(v), 4) for v in pos],
           "up": [round(float(v), 6) for v in up], "scale": round(float(pose["scale"]), 5)}
    if pose.get("fov") is not None:
        out["fov"] = round(float(pose["fov"]), 4)
    return out


def step_camera(part, fr):
    """The frame pose of a step's own camera, or None (none, or damaged)."""
    from . import orient
    cam = (part or {}).get("step_camera")
    try:
        c, pos, up = (np.asarray(cam[k], float).reshape(3) for k in ("c", "pos", "up"))
        scale = float(cam["scale"])
    except (KeyError, TypeError, ValueError):
        return None
    back = pos - c; dist = float(np.linalg.norm(back))
    if dist < 1e-6 or not np.all(np.isfinite([*c, *pos, *up, scale])) or scale <= 0:
        return None
    back = back / dist; t, a = orient.to_tilt_az(fr, orient.from_axes(back, up))
    upn = up - back * float(up @ back); upn = upn / (np.linalg.norm(upn) or 1.0)
    out = dict(c=c, pos=pos, up=upn, tilt=t, az=a, dist=dist, scale=scale, free=True, wdir=back)
    if isinstance(cam.get("fov"), (int, float)):
        out["fov"] = float(cam["fov"])
    return out


def goes_on(part):
    """A plain Hold (no step, no view of its own): it goes on with what the part before it shows."""
    return part.get("type") == "hold" and not isinstance(part.get("step"), dict) and not part.get("view")


def carried(shots, part):
    """part with what a plain Hold carries on from the parts before it written out (a copy): a model's place, form and
    colours (model_steps.model_frames, frame_passes.part_looks), for the step made after it (2026-12-23)."""
    ids = [p.get("id") for p in shots]; i = ids.index(part.get("id")) if part.get("id") in ids else 0
    before = next((p for p in reversed(shots[:i]) if p.get("on", True)), None)
    if before is None or not goes_on(part):
        return part
    b = carried(shots, before); out = dict(part)
    if isinstance(b.get("model_place"), dict):
        own = part.get("model_place")
        out["model_place"] = {**b["model_place"], **(own if isinstance(own, dict) else {})}
    look, was = (x.get("look") if isinstance(x.get("look"), dict) else {} for x in (part, b))
    more = {k: was[k] for k in ("models", "model_colours") if was.get(k) and not look.get(k)}
    if more:
        out["look"] = {**look, **more}
    return out


def new_step(base, camera):
    """A step after the part `base`, starting at `camera` (camera_json of base's last frame): it carries on what base
    hides, its opacity, chains, labels, tomogram, look and cuts (STEP_KEEP), so only what changes is new."""
    import copy
    p = new_part("hold", seconds=STEP_HOLD)
    p["step"] = {"change": STEP_CHANGE}; p["step_camera"] = copy.deepcopy(camera)
    for k in STEP_KEEP:
        v = (base or {}).get(k)
        if k == "each" and isinstance(v, dict):
            v = {s: h for s, h in v.items() if h == "hide"}  # (a close-up's glass is its own)
        if v not in (None, {}, []):
            p[k] = copy.deepcopy(v)
    return p


WINDOW_OTHERS = 0.25  # how much of the other structures a new close-up made in the window leaves


def window_part_defaults(part, has_tomogram):
    """What a part added in the window starts with (the user's choice, 2026-12-10): a close-up, overview, hold or path
    shows only the segmentation, so its tomogram starts hidden. A part that asks for the slice itself (mode "shown",
    the close-up of a slice) keeps it; the command line and old movies are not touched."""
    if has_tomogram and part.get("type") in WINDOW_TOMOGRAM_PARTS and shot_tomogram(part).get("mode", "default") == "default":
        part["tomogram"] = tomogram_setting("hidden")
    if part.get("type") == "focus" and part.get("others") == "grey":
        part["soft_others"] = True  # (their outlines fade with them: at full strength a busy cell stayed as busy)
        part["others"] = {"colour": "grey", "opacity": WINDOW_OTHERS}  # 2026-12-24: at 100 % the dark grey outweighed the
        # structure in focus, most of all on white (the same settings with another opacity; its box is in the part's settings)
    if part.get("type") == "focus" and part.get("motion") == "orbit" and "move" not in part:
        part["motion"] = "none"  # 2026-12-17, the user: every new part holds still (no orbit or wiggle) until asked
    if part.get("type") == "path" and (part.get("source") or {}).get("kind") == "points" and not part.get("waypoints") \
            and part.get("zoom_all") is None:
        part["zoom_all"] = WINDOW_PATH_ZOOM  # 2026-12-15: the user's wish, a wider view along a new path
        part.setdefault("place_on", "plane")  # 2026-12-15: new points on a flat plane at the top (gui_topview.height_of)
    return part


def _keeps_going(p):
    """A spin or a rock: motion that should keep its speed (no slowing at the start or the end)."""
    from .moves import move_of
    try:
        return move_of(p)["kind"] in ("spin", "rock")
    except (KeyError, TypeError, ValueError):  # (a damaged part: as before)
        return False


# Settings that 3.5 gives new parts, and that parts saved before 3.5 lack (missing = the old behaviour).
NEW_IN_3_5 = {"focus": ("tilt", "ease_end", "steady_zoom", "wiggle", "each"), "slide": ("ease_end",), "overview": ("ease_end",),
              "path": ("steadiness", "interp")}
# 3.6 (PLAN-3.6 phase 1): overviews keep one size while turning, turn around the middle of what is shown, start gently,
# and fly longer into a large turn. Missing = the 3.5 behaviour.
NEW_IN_3_6 = {"overview": ("steady_zoom", "centre", "ease_start", "auto_flight"), "path": ("auto_flight",)}
WIGGLE_3_5 = dict(amplitude=5.0, frequency=0.35, shape="circle", smooth=True)  # calmer, and it starts and ends at rest


def as_legacy(part):
    """A part as a project saved before 3.5 would have it: the 3.5 settings of new parts removed (tests, golden data)."""
    p = copy.deepcopy(part)
    for k in NEW_IN_3_5.get(p.get("type"), ()) + NEW_IN_3_6.get(p.get("type"), ()):
        p.pop(k, None)
    return p


def default_parts(rock=True):
    """Slide up, slide back revealing the segmentation, overview: the default movie. The command line keeps the
    rocking overview of every earlier version; the window asks for a still one (rock=False)."""
    parts = [new_part("slide_up"), new_part("reveal"), new_part("overview", motion="rock" if rock else "none")]
    if rock:  # the command line's default movie stays as in 3.5 (PLAN-3.6: default_spec unchanged)
        for p in parts:
            for k in NEW_IN_3_6.get(p["type"], ()):
                p.pop(k, None)
    return parts


def focus_shot(target, caption, **kw):
    """A close-up part (kept under its 3.1 name)."""
    return new_part("focus", target=target, caption=caption, **kw)


def migrate_spec(spec):
    """Bring older settings up to date, in place (idempotent): ids for every part, sweep / reveal as slides,
    the 3.1 close-up option slice keep/hide as the tomogram setting. Returns spec."""
    seen = set()
    for i, p in enumerate(spec.get("shots", [])):
        t = p.get("type")
        if t == "sweep":
            base = new_part("slide_up"); base.pop("id")
            for k, v in base.items():
                if k not in ("on", "seconds", "tomogram", "caption", "ease_end"):  # an old part: no 3.5 settings
                    p[k] = v
            p["type"] = "slide"
        elif t == "reveal":
            base = new_part("reveal"); base.pop("id")
            for k, v in base.items():
                if k not in ("on", "seconds", "tomogram", "caption", "ease_end"):  # an old part: no 3.5 settings
                    p[k] = v
            p["type"] = "slide"
        if p.get("type") not in PART_TYPES:
            raise UserError(f"part {i + 1} of the movie has " + (f"an unknown type ({p['type']!r})" if p.get("type") else "no type"))
        if not p.get("id") or p["id"] in seen:
            p["id"] = new_id()
        seen.add(p["id"])
        p.setdefault("on", True); p.setdefault("caption", ""); p.setdefault("transition", None)
        p.setdefault("pause_before", 0.0); p.setdefault("pause_after", 0.0)
        if "tomogram" not in p or not isinstance(p.get("tomogram"), dict):
            p["tomogram"] = shot_tomogram(p)
        p.pop("slice", None)
        if p["type"] == "overview":
            p.setdefault("motion", "rock"); p.setdefault("angle", 25); p.setdefault("view", None)
        elif p["type"] == "focus":
            p.setdefault("others", "grey"); p.setdefault("motion", "orbit"); p.setdefault("zoom", 1.0); p.setdefault("angle", 30)
        elif p["type"] == "slide":
            p.setdefault("from", "first"); p.setdefault("to", "last"); p.setdefault("structures", "keep")
        elif p["type"] == "path":
            p.setdefault("source", dict(kind="follow", items=[])); p.setdefault("waypoints", [])
            p["camera"] = dict(PATH_CAMERA, **(p.get("camera") or {})); p.setdefault("speed", "even"); p.setdefault("reverse", False)
            p.setdefault("others", dict(colour="keep", opacity=1.0)); p.setdefault("show_path_in_preview", True)
        elif p["type"] == "card":
            p.setdefault("background", dict(kind="color", color="#000000", color2="#1c1f26", image=None)); p.setdefault("blocks", [])
            p.setdefault("fade_in", 0.6); p.setdefault("fade_out", 0.6); p.setdefault("transition_to_next", "fade")
    return spec


def default_spec(ds):
    return dict(
        classes={c["key"]: dict(name=c["name"], color=c["color"], show=not (c["background"] or c.get("hidden")),
                                **({"threshold": c["threshold"]} if c["kind"] == "score" else {})) for c in ds.classes.values()},
        view=dict(tilt=42, az=0, zoom=1.0),
        style=dict(bg="#000000", legend=True, slice_label=True, title="", contrast=[1, 99], invert=False, ortho=False, fov=30,
                   tomogram=dict(show=True, opacity=1.0)),
        shots=default_parts(),
        return_to_overview=True, z_range=None, clip=None, **({"flip": list(ds.flip)} if ds.flip else {}),
        **({"equal_voxels": list(ds.stretch)} if ds.stretch else {}),  # (z, y, x) drawn out: every place in here is on that grid
        output=dict(size=[1920, 1080], fps=30, aa=True, formats=["mp4"], codec="h264", file_size="balanced"))


def merge_settings(spec, new, same_grid=True):
    """Keep the user's settings (spec) when what is loaded changes; new is default_spec() of the new data.
    Every structure that is still there keeps its name, colour and visibility (they are keyed by its stable key);
    new structures get their defaults. Close-ups of structures that are gone stay in the movie, marked and skipped,
    until the structure is back."""
    old = spec.get("classes") or {}
    spec["classes"] = {k: old.get(k) or v for k, v in new["classes"].items()}
    for k, v in new["classes"].items():  # settings of an older version have none
        if "threshold" in v:
            spec["classes"][k].setdefault("threshold", v["threshold"])
    for k, v in old.items():  # settings of structures that are not loaded now are kept, for when they come back
        spec["classes"].setdefault(k, v)
    migrate_spec(spec)
    if new.get("equal_voxels"):
        spec["equal_voxels"] = new["equal_voxels"]
    else:
        spec.pop("equal_voxels", None)
    if not same_grid:  # the slice range and the clip box belonged to the old grid
        spec["clip"] = None; spec["z_range"] = None
        for mo in spec.get("models") or []:  # PLAN-3.7 14: so did a model's place (it starts in the middle again)
            if isinstance(mo, dict):
                mo["place"] = None
        from .cuts import reset_positions
        reset_positions(spec)  # PLAN-3.7 10.1: boxes and points of cuts too
        for v in [spec.get("view")] + [p.get("view") for p in spec["shots"]]:  # free rotation: the turning centre and
            if isinstance(v, dict):                                           # the pan are voxel places of the old grid
                v.pop("pivot", None); v.pop("pan", None)
        for p in spec["shots"]:
            for end in ("from", "to"):
                if isinstance(p.get(end), int):
                    p[end] = "first" if end == "from" else "last"
            if isinstance(p.get("centre"), list):  # Phase 9: a clicked turning centre belonged to the old grid
                p.pop("centre")
            if isinstance(p.get("object_move"), dict):  # Phase 11: a clicked centre belonged to the old grid
                p["object_move"]["centre"] = None
            p.pop("slice_region", None)  # 10.5: so did a region or a crop of the slice (the part shows the whole slice)
            p.pop("slice_crop", None)
            p.pop("model_place", None)  # (as the models' own places above)
    return spec


def part_name(p, spec=None, ds=None):
    """Plain-language name of a part, as shown in the window."""
    t = p.get("type")
    if t == "hold" and p.get("step_camera"):  # 2026-12-17 Steps
        return "Step"
    if t == "slide" and slice_region(p) is not None:  # 10.5
        (x0, y0), (x1, y1) = slice_region(p); k = p.get("from")
        return f"Close-up of the slice{f' {k + 1}' if isinstance(k, int) else ''} (x {x0 + 1:.0f}–{x1 + 1:.0f}, y {y0 + 1:.0f}–{y1 + 1:.0f})"
    if t == "slide":
        f, to, s = p.get("from"), p.get("to"), p.get("structures"); ax = slice_axis(p)
        if slice_angle(p) is not None:  # 10.2.5
            a = p.get("slice_angle") or {}
            what = {"above": "structures beyond", "none": "no structures", "all": "all structures", "keep": ""}[s or "keep"]
            return (f"Slide at an angle (tilt {float(a.get('tilt', 30)):.0f}°, turn {float(a.get('turn', 0)):.0f}°)"
                    + (f" ({what})" if what else ""))
        if (f, to, s) == ("first", "last", "none") and ax == "z":
            return "Slide up through the slices"
        if (f, to, s) == ("last", "first", "above") and ax == "z":
            return "Slide back, revealing the segmentation"
        if s == "above" and ax != "z" and f in ("first", "last") and to in ("first", "last") and f != to:
            return f"A wall sweeps along {ax.upper()}"
        word = {"first": "first", "last": "last", "current": "here"}
        what = {"none": "no structures", "above": "structures above", "all": "all structures", "keep": ""}[s or "keep"]
        if ax != "z":
            what = {"above": "structures beyond", "none": "no structures", "all": "all structures", "keep": ""}[s or "keep"]
            sw = f"{ax} "
        else:
            sw = "slice "
        txt = f"Slide{' along ' + ax.upper() if ax != 'z' else ''}: {word.get(f, f'{sw}{f + 1}' if isinstance(f, int) else f)} → {word.get(to, f'{sw}{to + 1}' if isinstance(to, int) else to)}"
        return txt + (f" ({what})" if what else "")
    if t == "overview":
        if p.get("peel") and isinstance(p.get("each"), dict):  # PLAN-3.7 10.3
            names = [((spec or {}).get("classes", {}).get(k) or {}).get("name", k.split("#")[-1]) for k, v in p["each"].items() if v == "hide"]
            if names:
                return f"Peel away {' and '.join(names)}"
        if p.get("view"):
            return "View from here"
        mv = p.get("move")  # Phase 9: a camera move of its own
        if isinstance(mv, dict) and mv.get("kind") in ("turn", "spin", "rock", "wobble", "bank"):
            return f"Overview ({ {'turn': 'turn', 'spin': 'spin', 'rock': 'rock', 'wobble': 'wobble', 'bank': 'bank'}[mv['kind']] })"
        return f"Overview ({ {'rock': 'rock', 'spin': 'full spin', 'none': 'still'}.get(p.get('motion'), p.get('motion')) })"
    if t == "focus":
        items = target_items(p.get("target"))
        if part_region(p) is not None and not items:
            return f"Close-up: {p.get('caption') or 'framed region'}"
        names = []
        if spec is not None and ds is not None:
            for key, _ in items:
                k = ds.id_of(key)
                if k is not None:
                    names.append(class_spec(spec, ds, k).get("name", ds.classes[k]["name"]))
        if not names:
            return f"Close-up: {p.get('caption') or 'structure'}"
        if len(items) > 1:
            return f"Close-up: {closeup_caption(items, lambda key: names[[k for k, _ in items].index(key)])}"
        return f"Close-up: one object of {names[0]}" if items[0][1] is not None else f"Close-up: {names[0]}"
    if t == "hold":
        return "Cross-section" if isinstance(p.get("section"), dict) and p["section"].get("on", True) else "Hold"
    if t == "path":
        src = p.get("source") or {}
        if src.get("kind") == "track":
            return "Camera from Blender"
        if src.get("kind") == "points":
            n = len(p.get("waypoints") or [])
            return f"Camera path through {n} point{'s' if n != 1 else ''}"
        names = []
        if spec is not None and ds is not None:
            for key, _ in [(it.get("structure"), it.get("component")) for it in src.get("items", [])]:
                k = ds.id_of(key)
                if k is not None:
                    names.append(class_spec(spec, ds, k).get("name", ds.classes[k]["name"]))
        return f"Camera path along {' and '.join(dict.fromkeys(names))}" if names else "Camera path"
    if t == "clip":
        return f"Clip: {os.path.basename(p.get('path') or '') or 'no file'}"
    if t == "card":
        first = next((b.get("text", "").strip().splitlines()[0] for b in p.get("blocks", []) if b.get("kind") == "text" and b.get("text", "").strip()), "")
        return f"Card: {first}" if first else "Card (empty)"
    return str(t)


def _mark_label(p):
    t = p.get("type")
    if t == "slide":
        f, to, s = p.get("from"), p.get("to"), p.get("structures")
        return "Slices" if s == "none" else "Reveal" if s in ("above", "all") and (f, to) == ("last", "first") else "Slide"
    return {"overview": "Overview", "hold": "Hold", "card": "Card", "path": "Path", "clip": "Clip"}.get(t) or p.get("caption") or "Focus"
