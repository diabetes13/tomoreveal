"""PLAN-looks Phase 10: fills, the space inside or between structures filled with a flat colour for illustration (no Qt).

A fill is an illustration, never data: it never covers a structure voxel, is never measured, has a legend row only when
the user types one, and never changes the segmentation files. It is kept in the project as an instruction
(`spec["fills"]`) and computed again on opening; results are kept under `data_dir()/fills`.

    {"id", "name", "on": True,
     "source": {"kind": "inside", "structures": [keys], "objects": [ids] | "all"}
             | {"kind": "points", "points": [[x, y, z], ...], "walls": [keys] | "membranes", "lines": [[[x, y], [x, y]], ...]}
             | {"kind": "between", "a": [key, object], "b": [key, object]}
             | {"kind": "drawn", "polygon": [[x, y], ...] | "all", "z": [z0, z1]},
     "method": "auto" | "closed" | "slices" | "bridge" | "surrounded",
     "bridge_nm": 16, "surrounded_dirs": 7, "gap": 1, "open": True (2026-12-23: "auto" and clicks also close open
     shapes where the segmentation ends; missing = they are left out, as before),
     "even": True (2026-12-24: also the slices the chosen way misses, see _evened; missing = as before),
     "colour": None | "#rrggbb", "opacity": 1.0, "texture": 0..1, "legend": None | "text", "in_3d": "cut" | "always"}

Positions are voxels on the shown grid (x, y, z for points; x, y for lines and polygons); arrays here are (z, y, x).
"""
import hashlib
import json
import os
import secrets

import numpy as np

from .common import UserError

METHODS = ("closed", "slices", "bridge", "surrounded", "ends")
METHOD_WORDS = {"closed": "closed in 3D", "slices": "closed in each slice", "bridge": "small gaps bridged",
                "surrounded": "mostly surrounded", "ends": "closed where it ends", None: "not filled"}
MIN_VOXELS = 20          # a fill must have more than this many voxels to count
PAD = 8                  # voxels round an object's box
REACH = 60               # voxels: how far "mostly surrounded" looks (or the object's size, if smaller)
DIRS8 = ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1))
LEAK_SHARE = 0.08        # a clicked fill covering more than this share of the box has leaked
WALL_NEAR = 3            # voxels: slices count where walls are this close to the fill's edge
WALL_SHARE = 0.5         # ... along this share of its edge
TOWARDS_WHITE = 0.55     # the default colour: the parent's, this far towards white
NO_PARENT = "#e0b060"    # without a parent: a warm sand that shows on dark and light (a pale grey vanished)
CACHE_VERSION = b"bg-fills-1"
OBJECT_GONE = "one of the two objects it lies between is no longer there"


class Leak(UserError):
    """A clicked fill ran out to the edge of the box. region: (y, x) bool where it ran, for the "look here" mark."""

    def __init__(self, region=None, outside=False):
        super().__init__("There are no walls round this spot, not even open ones. Click between the walls of a cell or in "
                         "a vesicle, or use Draw a region." if outside else "This space isn't closed: the fill runs out to the edge of the box. Draw a line across the "
                         "opening, or raise 'Close gaps up to' in its settings.")
        self.region = region; self.outside = outside


def new_fill(source, name=None, **kw):
    f = {"id": secrets.token_hex(4), "name": name or "Fill", "on": True, "source": source, "method": "auto",
         "bridge_nm": 16.0, "surrounded_dirs": 7, "gap": 1, "colour": None, "opacity": CLOUD_DEFAULT, "open": True, "even": True, "vesicles_out": True, "blend": "tint",
         "texture": 0.0, "legend": None, "in_3d": "cloud"}  # (2026-12-21, the user: every fill a soft cloud)
    f.update(kw)
    return f


AROUND_COLOUR = "#00d8e6"  # easymode's cyan (the user's example, 2026-12-21)
CLOUD_DEFAULT = 0.5           # a new cloud's strength (opacity)
INSIDE_WORDS = ("er", "endoplasmic", "golgi", "nucleus", "nuclear", "mitochondria", "mitochondrion", "lysosome",
                "endosome", "vacuole")


WALL_WORDS = ("om", "im", "pm", "cm", "pg", "slayer", "layer", "wall", "walls", "sheath", "envelope", "outer", "inner",
              "peptidoglycan", "capsid", "tonoplast", "plasmalemma")  # what cell walls are called in segmentations
FILAMENT_WORDS = ("mt", "mts", "fila", "fil", "fibre", "fibres", "fiber", "fibers", "pili", "pilus", "dna", "rna", "ribosome", "ribosomes", "ribo")


def wall_like(name):
    """Whether a structure is called what cell walls and membranes are called ("OM", "S-layer", "cell wall")."""
    import re
    return any(w in WALL_WORDS for w in re.findall(r"[a-z]+", str(name).lower()))


def leaves_inside(name):
    """Structures whose inside is not part of the space around: vesicles and organelles, the ER, the Golgi,
    mitochondria, nuclei."""
    import re
    from . import naming
    if naming.particle(name):  # ("mitochondrial ribosomes")
        return False
    words = re.findall(r"[a-z]+", str(name).lower())
    return naming.encloses(name) or vesicle_like(name) or any(w in INSIDE_WORDS or w.startswith(("mitoch", "endopl")) for w in words)


def new_around(spec, ds, **kw):
    """The space around the structures (as easymode shows the cytoplasm; the user wants no fill called that): a
    background label when the data has one (Dragonfly's "background"), else the free space; the insides of vesicles and
    organelles left out; a soft cloud."""
    classes = spec.get("classes") or {}
    names = {c["key"]: (classes.get(c["key"]) or {}).get("name", c.get("name", "")) for c in ds.classes.values()}
    bg = next((c["key"] for c in ds.classes.values() if c.get("background") and c.get("kind") != "model"), None)
    out = [c["key"] for k, c in ds.classes.items()
           if not c.get("background") and c.get("kind") != "model" and k not in getattr(ds, "_models", {})
           and leaves_inside(names[c["key"]])]
    f = new_fill({"kind": "around", "from": bg, "leave_out": out}, name="Space around the structures",
                 colour=AROUND_COLOUR, gap=0)
    f.update(kw)
    return f


def around_mask(base, occupied, inside):
    """The space around: base (a background label; None = everywhere) without the structures and the insides left out."""
    out = ~occupied if base is None else (base & ~occupied)
    return out & ~inside


def fills_of(spec):
    return [f for f in (spec.get("fills") or []) if isinstance(f, dict) and f.get("id") and isinstance(f.get("source"), dict)]


def find(spec, fid):
    return next((f for f in fills_of(spec) if f["id"] == fid), None)


def parents(f):
    """The structure keys a fill belongs to (its colour comes from the first)."""
    s = f.get("source") or {}
    if s.get("kind") == "inside":
        return list(s.get("structures") or [])
    if s.get("kind") == "between":
        return [x[0] for x in (s.get("a"), s.get("b")) if isinstance(x, (list, tuple)) and x]
    if s.get("kind") == "points" and isinstance(s.get("walls"), list):
        return list(s["walls"])
    return []


def usable(spec, f):
    """False when the structures it is made from were removed (the fill is kept, and skipped)."""
    classes = spec.get("classes") or {}; removed = set(spec.get("removed") or [])
    ps = parents(f)
    if (f.get("source") or {}).get("kind") in ("inside", "between"):
        return bool(ps) and all(k in classes and k not in removed for k in ps)
    return True


def legend_text(f):
    """The fill's legend name, always marked as an illustration ("" when none was typed)."""
    t = str(f.get("legend") or "").strip()
    if not t:
        return ""
    return t if t.lower().endswith("(illustration)") else t + " (illustration)"


def tint_colour(spec, f):
    """The colour a tint takes: the fill's own, else its structure's at full strength (a tint is see-through, so the
    paler colour of a flat fill is not needed), else NO_PARENT."""
    if f.get("colour"):
        return f["colour"]
    ps = [k for k in parents(f) if k in (spec.get("classes") or {})]
    return (spec["classes"][ps[0]].get("color") or "#888888") if ps else NO_PARENT


def colour_of(spec, f):
    """The fill's own colour, or its parent's 55 % towards white (NO_PARENT without one)."""
    if f.get("colour"):
        return f["colour"]
    from .common import hex2rgb
    ps = [k for k in parents(f) if k in (spec.get("classes") or {})]
    if not ps:
        return NO_PARENT
    base = np.asarray(hex2rgb(spec["classes"][ps[0]].get("color") or "#888888"), float)
    c = base + (1.0 - base) * TOWARDS_WHITE
    return "#" + "".join(f"{int(round(v * 255)):02x}" for v in np.clip(c, 0, 1))


# ---- the inside of one object
def _disc(r):
    r = max(0, int(round(r)))
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return (x * x + y * y) <= r * r + 0.25


def _per_slice(fn, a):
    return np.stack([fn(a[z]) for z in range(a.shape[0])]) if a.shape[0] else a.copy()


def _closed(obj):
    from scipy import ndimage as nd
    return nd.binary_fill_holes(obj) & ~obj


def _slices(obj):
    from scipy import ndimage as nd
    return _per_slice(nd.binary_fill_holes, obj) & ~obj


def _bridge(obj, vox_nm, bridge_nm):
    from scipy import ndimage as nd
    r = max(1, int(round(float(bridge_nm) / max(1e-6, float(vox_nm)) / 2.0)))
    se = _disc(r)

    def one(s):  # grown by r (gaps closed), holes filled, shrunk back; minus the plain closing (corners, dents)
        p = np.pad(s, r + 1)
        inner = nd.binary_erosion(nd.binary_fill_holes(nd.binary_dilation(p, se)), se)
        return (inner & ~nd.binary_closing(p, se))[r + 1:-r - 1, r + 1:-r - 1] & ~s
    return _per_slice(one, obj)


def _surrounded(obj, dirs):
    """Free voxels with the object within reach in at least `dirs` of 8 directions in their slice."""
    size = int(max(obj.shape[1], obj.shape[2]))
    reach = max(2, min(REACH, size))
    out = np.zeros_like(obj)
    for z in range(obj.shape[0]):
        s = obj[z]
        if not s.any():
            continue
        count = np.zeros(s.shape, np.int8)
        for dy, dx in DIRS8:
            seen = np.zeros_like(s)
            for k in range(1, reach + 1):
                sy, sx = dy * k, dx * k
                if abs(sy) >= s.shape[0] or abs(sx) >= s.shape[1]:
                    break
                src = s[max(0, sy):s.shape[0] + min(0, sy), max(0, sx):s.shape[1] + min(0, sx)]
                seen[max(0, -sy):s.shape[0] + min(0, -sy), max(0, -sx):s.shape[1] + min(0, -sx)] |= src
            count += seen
        out[z] = (count >= dirs) & ~s
    return out


EVEN_IN = 0.6      # a space found another way counts when this share of it lies where the object is filled in other slices
EVEN_GAP = 4       # slices: an empty stretch up to twice this long between two filled ones is filled too


def _evened(f, obj, free, vox_nm, bridge_nm, surrounded, dirs):
    """The fill f of an object with the slices it misses (2026-12-24): a ring is often closed in some slices only, and the
    fill then flashed on and off from slice to slice. Other ways count only where the object is filled in other slices,
    so the space between two touching vesicles stays free."""
    from scipy import ndimage as nd

    def add(f, g):
        foot = f.any(0); out = f.copy()
        for z in np.nonzero(g.any((1, 2)))[0]:
            lab, n = nd.label(g[z])
            if n:
                share = nd.mean(foot, lab, np.arange(1, n + 1)); out[z] |= np.isin(lab, 1 + np.nonzero(share >= EVEN_IN)[0])
        return out
    f = add(f, _bridge(obj, vox_nm, bridge_nm) & free)
    if surrounded:
        f = add(f, _surrounded(obj, dirs) & free & f.any(0))
    p = np.pad(f, ((EVEN_GAP, EVEN_GAP), (0, 0), (0, 0)))
    return f | (nd.binary_closing(p, np.ones((2 * EVEN_GAP + 1, 1, 1), bool))[EVEN_GAP:-EVEN_GAP] & free)


def _in_part(m, obj):
    """Whether a fill reaches fewer than half of the slices its object is in (specks of it do not count)."""
    n = m.sum((1, 2)); return int((n > 0.25 * n.max()).sum()) * 2 < int(obj.any((1, 2)).sum())


def inside_object(obj, free, vox_nm, bridge_nm=16.0, surrounded=False, method="auto", dirs=7, ends=False, even=False):
    """(fill, method) of one object (bool, its box): the first way that fills more than MIN_VOXELS free voxels,
    in the order closed in 3D, closed in each slice, small gaps bridged, mostly surrounded (only when `surrounded`, or
    chosen by name); (empty, None) when none does. free: voxels no structure occupies, same box. even: with "auto", also
    the slices that way misses (_evened)."""
    tries = [method] if method in METHODS else [m for m in METHODS if surrounded or m not in ("surrounded", "ends")]
    if method not in METHODS and not ends:
        tries = [m for m in tries if m != "ends"]
    for m in tries:
        if m == "closed":
            f = _closed(obj)
        elif m == "slices":
            f = _slices(obj)
        elif m == "bridge":
            f = _bridge(obj, vox_nm, bridge_nm)
        elif m == "surrounded":
            f = _surrounded(obj, int(dirs))
        else:
            f = open_ends(obj, vox_nm, bridge_nm)
        f &= free
        if int(f.sum()) > MIN_VOXELS:
            if even and method not in METHODS and m in ("closed", "slices", "bridge"):
                f = _evened(f, obj, free, vox_nm, bridge_nm, surrounded, int(dirs))
            return f, m
    return np.zeros_like(obj), None


# ---- 2026-12-23 (the user: "if it's not a closed segmentation, assume the ends of the entire model is where you would
# finish it"): open shapes closed where the segmentation itself ends
ENDS_GAP_NM = 40.0   # gaps in a wall up to this size are closed first (a membrane in many pieces)
ENDS_WINDOW = 0.04   # share of the slices above and below that a slice takes its walls from (pieces missing in one slice)
ENDS_DEEP = 0.06     # the space must be this deep (its largest circle's radius) as a share of the shape's length:
ENDS_SLIVER = 0.35   # spaces that score less than this beside the best one (depth, and how much of their edge is wall)
                     # are left out: the slivers outside a bent wall are not its inside
ENDS_LOOKS = 15      # so many slices are looked at for the one with the best closed inside; the others follow it
ENDS_ALONG = 0.15    # the inside ends in the last slice where this share of its edge still lies along a wall
ENDS_STEP = 3        # voxels the edge may follow a wall from one slice to the next
ENDS_PIECE = 0.02    # pieces smaller than this share of the largest one are specks, not ends of the shape
ENDS_REACH = 0.3     # ... and the largest reaches along this share of it (else it is many objects: ribosomes)
ENDS_ENOUGH = 0.5    # a structure is filled as a whole when its objects' own insides are less than this share of its size


def _hull(s):
    """The convex outline of a slice's walls, filled (y, x bool): straight lines from end to end; None for a line."""
    from PIL import Image, ImageDraw
    from scipy.spatial import ConvexHull, QhullError
    rows = np.flatnonzero(s.any(1))
    if len(rows) < 3:
        return None
    a = s[rows].argmax(1); b = s.shape[1] - 1 - s[rows][:, ::-1].argmax(1)
    P = np.r_[np.c_[a, rows], np.c_[b, rows]].astype(float)
    try:
        v = P[ConvexHull(P).vertices]
    except (QhullError, ValueError):
        return None
    img = Image.new("1", (s.shape[1], s.shape[0]), 0); ImageDraw.Draw(img).polygon([tuple(p) for p in v], fill=1, outline=1)
    return np.array(img, bool)


def _spaces(wall, r):
    """(labels (y, x), number of spaces, hull) of the spaces between walls, closed by the hull and by gaps up to 2 r."""
    from scipy import ndimage as nd
    hull = _hull(wall)
    if hull is None:
        return None, 0, None
    thick = nd.distance_transform_edt(~wall) <= r if r > 0 else wall
    lab, n = nd.label(hull & ~thick)
    return lab, n, hull


def _best_spaces(wall, r):
    """(the spaces that are the inside (y, x bool), how much of their edge lies along a wall, 0..1) of one slice; or
    None when no space is deep enough."""
    from scipy import ndimage as nd
    lab, n, hull = _spaces(wall, r)
    if not n:
        return None
    ids = np.arange(1, n + 1); near = nd.distance_transform_edt(~wall)
    deep = nd.maximum(nd.distance_transform_edt(np.pad(lab > 0, 1))[1:-1, 1:-1], lab, ids) + r
    edge = (lab > 0) & ~nd.binary_erosion(lab > 0)
    walled = nd.sum(edge & (near <= 2 * r + 2), lab, ids) / np.maximum(1, nd.sum(edge, lab, ids))
    ys, xs = np.nonzero(hull); length = float(np.hypot(np.ptp(ys) + 1, np.ptp(xs) + 1))
    score = np.where(deep >= ENDS_DEEP * length + r, deep * walled ** 2, 0.0); best = int(np.argmax(score))
    if score[best] <= 0:
        return None
    region = np.isin(lab, ids[score >= ENDS_SLIVER * score[best]])
    return nd.binary_dilation(region, iterations=r + 1, mask=hull & ~wall & ~((lab > 0) & ~region)), float(walled[best])


def _followed(region, wall, r):
    """The inside in the next slice: the same shape, cut and stretched to that slice's walls; where it has none (a
    membrane that was not segmented there) the edge stays where it was."""
    from scipy import ndimage as nd
    near = nd.distance_transform_edt(~wall) if wall.any() else np.full(wall.shape, 1e9)
    lab, n = nd.label(region & (near > r))
    if n == 0:
        return region & ~wall
    size = np.bincount(lab.ravel(), minlength=n + 1); size[0] = 0
    core = np.isin(lab, np.flatnonzero(size >= 0.2 * size.max()))
    out = nd.binary_dilation(core, iterations=r + 1, mask=region & ~wall)  # (the walls' own thickening taken back)
    out |= nd.binary_dilation(out, iterations=ENDS_STEP, mask=~wall & (near <= r + ENDS_STEP))
    q = 2.0 * r + ENDS_STEP  # rounded off: nothing narrower than the thickened walls (it would creep round their ends)
    inner = nd.distance_transform_edt(np.pad(out, 1))[1:-1, 1:-1] > q
    return out & (nd.distance_transform_edt(~inner) <= q) if inner.any() else out


def _along(region, wall, r):
    """The share of a space's edge that lies along a wall."""
    from scipy import ndimage as nd
    edge = region & ~nd.binary_erosion(region); n = int(edge.sum())
    return float((edge & nd.binary_dilation(wall, iterations=r + 2)).sum()) / n if n else 0.0


def open_ends(walls, vox_nm, gap_nm=ENDS_GAP_NM, cancelled=None):
    """The inside of an open shape (z, y, x bool), in the slices from its first to its last: in the slice with the best
    closed inside, the deep spaces between its walls, closed by straight lines where the walls end; from there that
    inside is followed through the other slices."""
    from scipy import ndimage as nd
    out = np.zeros(walls.shape, bool); zs = np.flatnonzero(walls.any((1, 2)))
    if not len(zs):
        return out
    z0, z1 = int(zs[0]), int(zs[-1]) + 1; w = int(round(ENDS_WINDOW * (z1 - z0)))
    W = nd.maximum_filter1d(walls[z0:z1].astype(np.uint8), 2 * w + 1, axis=0).astype(bool) if w else walls[z0:z1]
    r = max(1, int(round(gap_nm / max(1e-6, vox_nm) / 2.0)))
    looks = {}
    for i in sorted({int(round(q)) for q in np.linspace(0, z1 - z0 - 1, ENDS_LOOKS + 2)[1 if z1 - z0 > 2 else 0:]}):
        got = _best_spaces(W[i], r)
        if got is not None:
            looks[i] = got
    if not looks:
        return out
    area = {i: int(g[0].sum()) for i, g in looks.items()}; usual = float(np.median(list(area.values())))
    start = max(looks, key=lambda i: looks[i][1] * min(1.0, area[i] / usual, usual / area[i]))
    out[z0:z1] = _follow_slices(looks[start][0], start, W, r, cancelled)
    return _calm(out, z0, z1, w)


def _follow_slices(region, start, W, r, cancelled=None):
    """The inside `region` of slice `start` followed through all the slices of the walls W, both ways, as far as some of
    its edge still lies along a wall."""
    out = np.zeros(W.shape, bool); out[start] = region
    for step, end in ((1, len(W)), (-1, -1)):
        now = region; last = start
        for i in range(start + step, end, step):
            if cancelled is not None and cancelled():
                raise UserError("Cancelled.")
            now = _followed(now, W[i], r); out[i] = now
            if _along(now, W[i], r) >= ENDS_ALONG:
                last = i
        if step > 0:
            out[last + 1:] = False
        else:
            out[:last] = False
    return out


def _calm(out, z0, z1, w):
    """The edge evened out over a few slices."""
    from scipy import ndimage as nd
    if w:
        out[z0:z1] = nd.uniform_filter1d(out[z0:z1].astype(np.float32), 2 * w + 1, axis=0) > 0.5
    return out


def whole_shape(ds, k):
    """(the pieces of structure k that make its shape, without specks (z, y, x bool), or None when it is not one shape:
    many small objects, none of them reaching along a good part of it)."""
    lbl, objs, _ = ds.components(k); n = np.bincount(lbl.ravel()); n[0] = 0
    if n.max() == 0:
        return None
    b = objs[int(n.argmax()) - 1]; most = max(b[1].stop - b[1].start, b[2].stop - b[2].start)
    keep = n >= ENDS_PIECE * n.max(); m = keep[lbl]
    ys, xs = np.nonzero(m.any(0))
    if most < ENDS_REACH * max(np.ptp(ys) + 1, np.ptp(xs) + 1):
        return None
    out = np.zeros(ds.shape, bool); out[ds.bbox[k]] = m
    return out


def _no_specks(ds, walls_of):
    """The walls of the structures in walls_of without their specks (ENDS_PIECE): a stray voxel at the edge of the
    tomogram is not where a cell ends."""
    out = np.zeros(ds.shape, bool)
    for k in walls_of:
        lbl, _objs, _ = ds.components(k); n = np.bincount(lbl.ravel()); n[0] = 0
        out[ds.bbox[k]] |= (n >= ENDS_PIECE * n.max())[lbl] & (lbl > 0)
    return out


def flood_slices(walls, occupied, seed, lines=None):
    """A clicked space that is closed in its own slice, seen from above or not (the gap between two membranes): the
    region round the click there, followed up and down while it stays closed. None when it is open in its slice."""
    from scipy import ndimage as nd
    x, y, z = (int(round(float(v))) for v in seed); nz, H, W = walls.shape; ln = _line_mask((H, W), lines)

    def spaces(k):
        lab, n = nd.label(~(walls[k] | ln)); ok = np.zeros(n + 1, bool)
        if n:
            ok[1:] = True  # (closed all round: any size)
            ok[np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])] = False
        return lab, ok
    lab, ok = spaces(z)
    if not ok[lab[y, x]]:
        return None
    out = np.zeros(walls.shape, bool); out[z] = lab == lab[y, x]
    for step in (1, -1):
        last, k = out[z], z + step
        while 0 <= k < nz and last.any():
            lab, ok = spaces(k); share = np.bincount(lab[last], minlength=len(ok)) / np.maximum(1, np.bincount(lab.ravel(), minlength=len(ok)))
            keep = np.flatnonzero(ok & (share > 0.5)); now = np.isin(lab, keep) if len(keep) else np.zeros_like(last)
            if now.sum() < 0.5 * last.sum():  # (it ends, or opens, here)
                break
            out[k] = last = now; k += step
    return out & ~occupied


def flood_open(walls, occupied, seed, vox_nm, gap_nm=ENDS_GAP_NM, lines=None, cancelled=None):
    """A clicked space that is not closed: closed by straight lines where the walls end, then followed through the
    slices. Raises Leak when the click is outside the walls altogether."""
    from scipy import ndimage as nd
    x, y, z = (int(round(float(v))) for v in seed)
    zs = np.flatnonzero(walls.any((1, 2)))
    if not len(zs):
        raise Leak(outside=True)
    z0, z1 = int(zs[0]), int(zs[-1]) + 1; w = int(round(ENDS_WINDOW * (z1 - z0))); at = min(max(z, z0), z1 - 1) - z0
    W = nd.maximum_filter1d(walls[z0:z1].astype(np.uint8), 2 * w + 1, axis=0).astype(bool) if w else walls[z0:z1].copy()
    W |= _line_mask(walls.shape[1:], lines)
    for r in range(max(1, int(round(gap_nm / max(1e-6, vox_nm) / 2.0))), 0, -1):
        lab, n, hull = _spaces(W[at], r)
        if not n or not hull[y, x]:
            raise Leak(outside=True)
        if lab[y, x]:
            region = lab == lab[y, x]
            region = nd.binary_dilation(region, iterations=r + 1, mask=hull & ~W[at] & ~((lab > 0) & ~region))
            out = np.zeros(walls.shape, bool); out[z0:z1] = _follow_slices(region, at, W, r, cancelled)
            return _calm(out, z0, z1, w) & ~occupied
    raise Leak()


def vesicle_like(name):
    """Vesicles, granules and organelles (by name): "mostly surrounded" is tried for these by default."""
    import re
    from .colour_families import ORGANELLE_WORDS
    words = re.findall(r"[a-z]+", str(name).lower())
    return any(w in ORGANELLE_WORDS or w.startswith(("vesc", "vesic", "granul")) for w in words)


def fill_inside_labels(lab, names, ids, vox_nm, objects="all", method="auto", bridge_nm=16.0, dirs=7,
                       occupied=None, cancelled=None):
    """Fill the inside of every object of the label ids in `ids` (lab: whole-grid labels; names: id -> name).
    Returns (mask, report {method or "none": objects}, [(id, object number, method), ...])."""
    from scipy import ndimage as nd
    occ = (lab > 0) if occupied is None else occupied
    out = np.zeros(lab.shape, bool); report = {}; each = []
    for k in ids:
        comp, n = nd.label(lab == k, structure=np.ones((3, 3, 3), bool))
        boxes = nd.find_objects(comp)
        for cid in range(1, n + 1):
            if cancelled is not None and cancelled():
                raise UserError("Cancelled.")
            if objects != "all" and cid not in objects:
                continue
            m, how = _one(comp, cid, boxes[cid - 1], occ, vox_nm, bridge_nm, vesicle_like(names.get(k, "")), method, dirs, out)
            report[how or "none"] = report.get(how or "none", 0) + 1
            each.append((k, cid, how))
    return out, report, each


def _one(comp, cid, box, occ, vox_nm, bridge_nm, surr, method, dirs, out):
    sl = tuple(slice(max(0, s.start - PAD), min(n, s.stop + PAD)) for s, n in zip(box, comp.shape))
    obj = comp[sl] == cid
    m, how = inside_object(obj, ~occ[sl], vox_nm, bridge_nm, surr, method, dirs)
    if how is not None:
        out[sl] |= m
    return m, how


def enclosed_within(m, obj, occ):
    """The part of the filled inside m that lies inside other closed things in it (the vesicles in a multivesicular body, in
    a cell): their inside is not the space around them. obj: the object that was filled; occ: every structure."""
    from scipy import ndimage as nd
    within = nd.binary_fill_holes(m | obj) & occ & ~obj
    return nd.binary_fill_holes(within) & m if within.any() else np.zeros_like(m)


def with_gap(mask, occupied, gap):
    """The fill shrunk `gap` voxels away from every structure (a surface touching a wall would flicker)."""
    from scipy import ndimage as nd
    g = int(gap or 0)
    if g <= 0:
        return mask & ~occupied
    return mask & ~nd.binary_dilation(occupied, iterations=g)


# ---- between two objects
def between(a, b, free):
    """The free space between objects a and b as seen from above: rows along their main direction (PCA of both),
    filled between the two objects' centre lines, in the slices where both exist; the edge smoothed (Gaussian 2 px)."""
    from scipy import ndimage as nd
    ring = _ring(a, b)
    if ring is not None:
        return ring & free
    out = np.zeros(a.shape, bool)
    pa, pb = np.argwhere(a.any(0)), np.argwhere(b.any(0))
    if not len(pa) or not len(pb):
        return out
    P = np.concatenate([pa, pb]).astype(float); mid = P.mean(0)
    u = np.zeros(2)
    for q in (pa, pb):  # (each object's own long direction: of both together, two parallel sheets point across)
        q = q.astype(float); _, _, vt = np.linalg.svd(q - q.mean(0), full_matrices=False); d = vt[0]
        u += d if d @ u >= 0 else -d
    u /= np.linalg.norm(u) or 1.0; v = np.array([-u[1], u[0]])
    H, W = a.shape[1:]; yy, xx = np.mgrid[:H, :W]
    tt = (yy - mid[0]) * u[0] + (xx - mid[1]) * u[1]; vv = (yy - mid[0]) * v[0] + (xx - mid[1]) * v[1]
    rows = np.rint(tt).astype(int)
    for z in range(a.shape[0]):
        if not a[z].any() or not b[z].any():
            continue
        lo_, hi_ = len(rows), -len(rows)
        ca = _row_means(rows, vv, a[z]); cb = _row_means(rows, vv, b[z])
        s = np.zeros((H, W), float)
        for r in set(ca) & set(cb):
            lo_, hi_ = sorted((ca[r], cb[r]))
            s[(rows == r) & (vv > lo_) & (vv < hi_)] = 1.0
        out[z] = nd.gaussian_filter(s, 2.0) > 0.5
    return out & free


def _ring(a, b):
    """One object inside the other (the two membranes of an autophagosome or a nucleus): the space between them, slice by
    slice; None when neither lies in the other. (25 Dec 2026: rows between their centre lines mean nothing for rings.)"""
    from scipy import ndimage as nd
    fa, fb = (np.stack([nd.binary_fill_holes(q) if q.any() else q for q in x]) for x in (a, b))
    for outer, whole, inner, full in ((a, fa, b, fb), (b, fb, a, fa)):
        both = inner.any((1, 2)) & outer.any((1, 2)); n = int(inner[both].sum())
        if n and int((inner & whole & ~outer)[both].sum()) > RING_IN * n and int(whole.sum()) > int(outer.sum()):
            return whole & ~full
    return None


def _row_means(rows, vv, m):
    r = rows[m]; v = vv[m]; out = {}
    for k in np.unique(r):
        out[int(k)] = float(v[r == k].mean())
    return out


# ---- a clicked fill
def _line_mask(shape2, lines):
    """Closing lines (x, y pairs) drawn into a (y, x) picture, one voxel wide plus its neighbours."""
    from PIL import Image, ImageDraw
    if not lines:
        return np.zeros(shape2, bool)
    img = Image.new("1", (shape2[1], shape2[0]), 0); d = ImageDraw.Draw(img)
    for ln in lines:
        (x0, y0), (x1, y1) = ln[0], ln[1]
        d.line([(float(x0), float(y0)), (float(x1), float(y1))], fill=1, width=2)
    return np.array(img, bool)


def flood(walls, occupied, seed, vox_nm, bridge_nm=16.0, lines=None, box=None):
    """The free space round seed (x, y, z) as seen from above, closed by the walls (z, y, x bool: the chosen wall
    structures) and the closing lines: gaps of 0, 1, 2 ... voxels up to bridge_nm are closed until the fill neither
    touches the box's edge nor covers more than LEAK_SHARE of it; it then grows back by that gap, and goes through the
    slices where walls lie along its edge. Raises Leak when no gap size closes it, UserError on a wall."""
    from scipy import ndimage as nd
    x, y, z = (int(round(float(v))) for v in seed)
    nz, H, W = walls.shape
    if not (0 <= z < nz and 0 <= y < H and 0 <= x < W):
        raise UserError("That point is outside the volume. Click in the empty space you want filled.")
    if occupied[z, y, x]:
        raise UserError("That point is on a structure. Click in the empty space you want filled.")
    w2 = walls.any(0) | _line_mask((H, W), lines)
    if w2[y, x]:
        if not _line_mask((H, W), lines)[y, x]:
            raise Leak()  # (free here, under or over a wall in other slices: 2026-12-23)
        raise UserError("That point is on a structure. Click in the empty space you want filled.")
    gmax = int(np.floor(float(bridge_nm) / max(1e-6, float(vox_nm))))
    region = None
    for g in range(0, gmax + 1):
        closed = nd.binary_dilation(w2, structure=_disc((g + 1) // 2)) if g > 0 else w2
        if closed[y, x]:
            break
        lab, _ = nd.label(~closed)
        region = lab == lab[y, x]
        edge = region[0].any() or region[-1].any() or region[:, 0].any() or region[:, -1].any()
        if not edge and region.sum() <= LEAK_SHARE * H * W:
            if g > 0:
                region = nd.binary_dilation(region, structure=_disc((g + 1) // 2)) & ~w2
            break
        region = region if g == gmax else None
    if region is None or region[0].any() or region[-1].any() or region[:, 0].any() or region[:, -1].any() \
            or region.sum() > LEAK_SHARE * H * W * 1.5:
        raise Leak(region)
    ring = nd.binary_dilation(region, iterations=WALL_NEAR) & ~nd.binary_erosion(region, iterations=1)
    out = np.zeros(walls.shape, bool)
    for k in range(nz):
        near = nd.binary_dilation(walls[k], iterations=WALL_NEAR) if walls[k].any() else walls[k]
        if ring.any() and (near & ring).sum() >= WALL_SHARE * ring.sum() * 0.5:
            out[k] = region
    out[z] |= region
    return out & ~occupied


# ---- a drawn region
def drawn(occupied, polygon, zr):
    """The polygon (x, y points) through slices z0..z1, minus every structure."""
    from PIL import Image, ImageDraw
    nz, H, W = occupied.shape
    img = Image.new("1", (W, H), 0)
    ImageDraw.Draw(img).polygon([(float(x), float(y)) for x, y in polygon], fill=1, outline=1)
    m2 = np.array(img, bool)
    return _through(occupied, m2, zr)


def whole_area(occupied, zr):
    """Every column with a structure in it, through slices z0..z1, minus every structure."""
    from scipy import ndimage as nd
    m2 = nd.binary_fill_holes(occupied.any(0))
    return _through(occupied, m2, zr)


def _through(occupied, m2, zr):
    nz = occupied.shape[0]; z0, z1 = (max(0, min(nz - 1, int(v))) for v in zr)
    out = np.zeros(occupied.shape, bool); out[min(z0, z1):max(z0, z1) + 1] = m2
    return out & ~occupied


# ---- settings that need a new computation, and the disk cache
COMPUTE_KEYS = ("source", "method", "bridge_nm", "surrounded_dirs", "gap", "open", "even", "vesicles_out")
RING_IN = 0.8  # of an object lies inside the other one: the space between is a ring


def compute_key(f, data_fp):
    h = hashlib.blake2b(CACHE_VERSION, digest_size=16)
    h.update(json.dumps([data_fp, {k: f.get(k) for k in COMPUTE_KEYS if k not in ("open", "even", "vesicles_out") or f.get(k)}], sort_keys=True, default=str).encode())
    return h.hexdigest()


def key_of(spec, ds, f):
    """The key of fill f on the shown data: its own settings and everything else its mask is worked out from: the voxels,
    the thresholds of score structures (not in the data's fingerprint), the voxel size (bridged gaps are in nm), and what
    the structures' names decide (which are vesicle-like, which are walls)."""
    src = f.get("source") or {}; kind = src.get("kind")
    facts = [ds.fingerprint(), list(ds.shape), {c["key"]: c.get("threshold") for c in ds.classes.values() if c.get("kind") == "score"}]
    if kind in ("inside", "around", "points"):
        facts.append(round(_vox_nm(spec, ds), 6))
    if kind in ("inside", "around"):
        facts.append({k: vesicle_like(_name_of(spec, ds, k)) for k in src.get("structures" if kind == "inside" else "leave_out") or []})
    if kind == "between" or kind == "points" and f.get("open"):
        facts.append("rings")  # (25 Dec 2026: made in another way since then)
    if kind == "points" and src.get("walls", "membranes") == "membranes":
        facts.append(sorted(ds.classes[k]["key"] for k in _walls_of(spec, ds, "membranes")))
    return compute_key(f, facts)


def _name_of(spec, ds, key):
    k = ds.id_of(key)
    return ((spec.get("classes") or {}).get(key) or {}).get("name", ds.classes[k].get("name", "") if k is not None else "")


def cut_by(cut, f, keys):
    """Whether a cut takes away from fill f as well: a cut of everything does; a cut of some structures cuts the fills
    made from them, and a fill of no structure (the space around, a drawn region) when every structure in keys is cut."""
    from .cuts import applies
    ps = parents(f)
    if ps:
        return any(applies(cut, k) for k in ps)
    return cut.get("applies_to", "all") == "all" or (bool(keys) and all(applies(cut, k) for k in keys))


def cache_path(key):
    from .project import data_dir
    return os.path.join(data_dir(), "fills", key[:2], key + ".npz")


def load_cached(key, shape):
    from .surface_cache import DAMAGED
    p = cache_path(key)
    try:
        with np.load(p) as z:
            if tuple(z["shape"]) != tuple(shape):
                return None
            m = np.unpackbits(z["bits"])[:int(np.prod(shape))].reshape(shape).astype(bool)
            return m, json.loads(str(z["report"]))
    except DAMAGED:
        return None


def save_cached(key, mask, report):
    p = cache_path(key)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp.npz"
        np.savez_compressed(tmp, bits=np.packbits(mask.ravel()), shape=np.array(mask.shape), report=json.dumps(report))
        os.replace(tmp, p)
    except OSError:
        pass  # (a full disk: computed again next time)


def rescale(spec, to_point, to_length, to_index):
    """Positions of every fill moved (parts.rescale_spec and flips): points, lines, polygons and slice ranges (kept in
    order). Objects chosen by hand are numbered afresh on the new grid: the window finds them again (`object_refs`);
    without it every object is filled."""
    for f in fills_of(spec):
        s = f["source"]
        if s.get("points"):
            s["points"] = [to_point(p) for p in s["points"]]
        if s.get("lines"):
            s["lines"] = [[_xy(to_point, q) for q in ln] for ln in s["lines"]]
        if isinstance(s.get("polygon"), list):
            s["polygon"] = [_xy(to_point, q) for q in s["polygon"]]
        if isinstance(s.get("z"), list) and len(s["z"]) == 2:
            s["z"] = sorted(to_index(v, "z") for v in s["z"])
        if isinstance(s.get("objects"), list):
            s["objects"] = "all"


def object_refs(spec):
    """[(ref, "structure")] of every object a fill names by its number (the two of a "between" fill, the ones chosen by
    hand of an inside fill), for the window to find again after a flip or Open smaller; `put_refs` writes them back."""
    out = []
    for f in fills_of(spec):
        s = f["source"]
        for side in ("a", "b"):
            if s.get("kind") == "between" and isinstance(s.get(side), (list, tuple)) and len(s[side]) == 2:
                out.append(({"structure": s[side][0], "component": s[side][1], "fill": f, "side": side}, "structure"))
        if s.get("kind") == "inside" and isinstance(s.get("objects"), list) and len(s.get("structures") or []) == 1:
            out += [({"structure": s["structures"][0], "component": c, "fill": f, "side": "objects"}, "structure")
                    for c in s["objects"]]
    return out


def put_refs(refs):
    """Write the objects found again (`object_refs`, "lost" ones left out) into their fills."""
    lists = {}
    for r in refs:
        if r.get("fill") is None:
            continue
        s = r["fill"]["source"]
        if r["side"] == "objects":
            got = lists.setdefault(id(s), (s, []))[1]
            if not r.get("lost"):
                got.append(int(r["component"]))
        elif not r.get("lost"):
            s[r["side"]] = [r["structure"], int(r["component"])]
    for s, ids in lists.values():
        s["objects"] = sorted(set(ids)) or "all"


def _xy(to_point, q):
    p = to_point([float(q[0]), float(q[1]), 0.0])
    return [p[0], p[1]]


# ---- a fill of the shown data
def occupied_of(ds):
    """Every voxel a structure occupies (label and score structures; not models, not the background label, which
    fills the space around everything). Kept on the dataset until its structures change."""
    sig = tuple(sorted((k, c["key"], c.get("kind"), bool(c.get("background"))) for k, c in ds.classes.items()))
    got = getattr(ds, "_fill_occ", None)
    if got is not None and got[0] == sig and got[1] is ds.classes:
        return got[2]
    occ = np.zeros(ds.shape, bool)
    for k, c in ds.classes.items():
        if c.get("kind") == "model" or k in getattr(ds, "_models", {}) or c.get("background"):
            continue
        sl = ds.bbox.get(k)
        if sl is None:
            continue
        occ[sl] |= ds.mask(k, sl)
    ds._fill_occ = (sig, ds.classes, occ)
    return occ


def object_mask(ds, k, cid, pad=0):
    """(mask, box slices) of object cid of structure id k (as close-ups number them), padded by `pad` voxels."""
    lbl, objs, _ = ds.components(k); bb = ds.bbox[k]; o = objs[cid - 1]
    box = tuple(slice(max(0, s.start + b.start - pad), min(n, s.stop + b.start + pad))
                for s, b, n in zip(o, bb, ds.shape))
    m = np.zeros(tuple(s.stop - s.start for s in box), bool)
    src = tuple(slice(s.start - b.start, s.stop - b.start) for s, b in zip(box, bb))
    src = tuple(slice(max(0, a.start), min(n, a.stop)) for a, n in zip(src, lbl.shape))
    dst = tuple(slice(a.start + b.start - s.start, a.stop + b.start - s.start) for a, b, s in zip(src, bb, box))
    m[dst] = lbl[src] == cid
    return m, box


def _vox_nm(spec, ds):
    from .overlays import voxel_size
    v = voxel_size(spec, ds)
    return float(v) / 10.0 if v else 1.0


def wall_mask(spec, ds, walls):
    """The walls of a clicked fill: the structures named, or ("membranes") every membrane and vesicle-like one."""
    out = np.zeros(ds.shape, bool)
    for k in _walls_of(spec, ds, walls):
        out[ds.bbox[k]] |= ds.mask(k, ds.bbox[k])
    return out


def _walls_of(spec, ds, walls):
    from .look import is_membrane
    out = []
    for k, c in ds.classes.items():
        if c.get("kind") == "model" or k in getattr(ds, "_models", {}) or c.get("background") or ds.bbox.get(k) is None:
            continue
        name = _name_of(spec, ds, c["key"])
        if walls == "membranes":
            ok = is_membrane(spec, c["key"], name) or vesicle_like(name) or wall_like(name)
        else:
            ok = c["key"] in (walls or [])
        if ok:
            out.append(k)
    if not out and walls == "membranes":  # (2026-12-23: walls named "OM" or "S-layer" were no walls at all, and every
        out = [k for k, c in ds.classes.items() if c.get("kind") != "model" and k not in getattr(ds, "_models", {})  # click leaked)
               and not c.get("background") and ds.bbox.get(k) is not None]
    return out


def objects_gone(ds, f):
    """A "between" fill that lost one of its two objects: nothing to fill (it is kept, and skipped)."""
    s = f.get("source") or {}
    return s.get("kind") == "between" and _between_ends(ds, s) is None


def _between_ends(ds, s):
    """[(structure id, object number)] of the two objects of a "between" fill, or None when one is no longer there (its
    file is switched off, or "Open smaller" or a new threshold left fewer objects)."""
    out = []
    for q in (s.get("a"), s.get("b")):
        if not isinstance(q, (list, tuple)) or len(q) != 2:
            return None
        k = ds.id_of(q[0])
        if k is None or ds.bbox.get(k) is None:
            return None
        objs = ds.components(k)[1]; cid = int(q[1])
        if not 1 <= cid <= len(objs) or objs[cid - 1] is None:
            return None
        out.append((k, cid))
    return out


def _one_open_shape(name, filled, voxels):
    """Whether a structure is a wall that is open as a whole: filling its objects one by one gave next to nothing (less
    than ENDS_ENOUGH of the wall's own size: pinholes), and it is not a filament by name."""
    import re
    words = re.findall(r"[a-z]+", str(name).lower())
    thin = any(w in FILAMENT_WORDS or w.startswith(("actin", "filam", "microtub", "flagell")) for w in words)
    return not thin and filled < ENDS_ENOUGH * voxels


def compute(spec, ds, f, cancelled=None):
    """(mask (z, y, x) bool, report) of fill f on the shown data, or (None, report) when it can't be made now (its
    structures removed). From the disk cache when the same fill was made before on the same data. Raises Leak for a
    clicked fill that runs out."""
    if not usable(spec, f):
        return None, {"skipped": "its structure was removed"}
    ends = _between_ends(ds, f["source"]) if f["source"].get("kind") == "between" else None
    if objects_gone(ds, f):
        return None, {"skipped": OBJECT_GONE}
    key = key_of(spec, ds, f)
    hit = load_cached(key, ds.shape)
    if hit is not None:
        return hit
    s = f["source"]; occ = occupied_of(ds); vox = _vox_nm(spec, ds); kind = s.get("kind")
    if kind == "inside":
        out = np.zeros(ds.shape, bool); report = {}; each = []
        for skey in s.get("structures") or []:
            k = ds.id_of(skey)
            if k is None:
                continue
            _, objs, sizes = ds.components(k)
            surr = vesicle_like(_name_of(spec, ds, skey)); method = f.get("method", "auto"); got = 0
            whole = s.get("objects", "all") == "all" and not surr  # (one open shape: the wall of a cell)
            if method == "ends" and whole:
                objs = []
            for cid in range(1, len(objs) + 1):
                if cancelled is not None and cancelled():
                    raise UserError("Cancelled.")
                if objs[cid - 1] is None or (s.get("objects", "all") != "all" and cid not in s["objects"]):
                    continue
                obj, box = object_mask(ds, k, cid, PAD)
                m, how = inside_object(obj, ~occ[box], vox, float(f.get("bridge_nm", 16.0)), surr,
                                       method, int(f.get("surrounded_dirs", 7)), bool(f.get("open")), bool(f.get("even")))
                if how is not None:
                    if f.get("vesicles_out"):
                        m = m & ~enclosed_within(m, obj, occ[box])
                    out[box] |= m; got += int(m.sum())
                    if f.get("even") and _in_part(m, obj):
                        report["partly"] = report.get("partly", 0) + 1
                report[how or "none"] = report.get(how or "none", 0) + 1
                each.append([skey, cid, how])
            if whole and (method == "ends" or (method == "auto" and f.get("open") and _one_open_shape(_name_of(spec, ds, skey), got, int(sizes[1:].sum())))):
                shape = whole_shape(ds, k)
                m = open_ends(shape, vox, max(ENDS_GAP_NM, float(f.get("bridge_nm", 16.0))), cancelled) if shape is not None else None
                if m is not None and m.any():
                    out |= m & ~occ; report["ends"] = report.get("ends", 0) + 1; report["whole"] = report.get("whole", 0) + 1
        report["each"] = each
    elif kind == "between":
        ma, bxa = object_mask(ds, *ends[0]); mb, bxb = object_mask(ds, *ends[1])
        A = np.zeros(ds.shape, bool); B = np.zeros(ds.shape, bool); A[bxa] = ma; B[bxb] = mb
        out = between(A, B, ~occ); report = {"filled": int(out.sum())}
    elif kind == "points":
        walls = wall_mask(spec, ds, s.get("walls", "membranes")); out = np.zeros(ds.shape, bool); ends = 0
        for p in s.get("points") or []:
            try:
                out |= flood(walls, occ, p, vox, float(f.get("bridge_nm", 16.0)), s.get("lines"))
            except Leak:
                if not f.get("open"):
                    raise
                near = flood_slices(walls, occ, p, s.get("lines"))
                if near is not None:
                    out |= near; continue
                out |= flood_open(_no_specks(ds, _walls_of(spec, ds, s.get("walls", "membranes"))), occ, p, vox, max(ENDS_GAP_NM, float(f.get("bridge_nm", 16.0))), s.get("lines"), cancelled)
                ends += 1
        report = {"filled": int(out.sum()), "open": ends}
    elif kind == "around":
        base = None; bk = ds.id_of(s["from"]) if s.get("from") else None
        if bk is not None and ds.bbox.get(bk) is not None:
            base = np.zeros(ds.shape, bool); base[ds.bbox[bk]] = ds.mask(bk, ds.bbox[bk])
        keep = [k for k in s.get("leave_out") or [] if ds.id_of(k) is not None]
        lum = np.zeros(ds.shape, bool)
        if keep:
            lum, _ = compute(spec, ds, new_fill({"kind": "inside", "structures": keep, "objects": "all"},
                                                bridge_nm=f.get("bridge_nm", 16.0), gap=0, open=False, even=bool(f.get("even"))), cancelled)  # (no ring left)
            lum = np.zeros(ds.shape, bool) if lum is None else lum
        out = around_mask(base, occ, lum)
        report = {"filled": int(out.sum()), "from": "label" if base is not None else "free", "left_out": bool(keep)}
        save_cached(key, out, report)
        return out, report
    elif kind == "drawn":
        zr = s.get("z") or [0, ds.shape[0] - 1]
        out = whole_area(occ, zr) if s.get("polygon") in (None, "all") else drawn(occ, s["polygon"], zr)
        report = {"filled": int(out.sum())}
    else:
        return None, {"skipped": "unknown kind"}
    out = with_gap(out, occ, int(f.get("gap", 1)))
    save_cached(key, out, report)
    return out, report


def summary(report):
    """'206 objects filled, 48 not' for the inside of structures; '' otherwise."""
    if report.get("from") in ("label", "free"):
        return ("From the background label" if report["from"] == "label"
                else "The space no structure takes") + (", without the insides of vesicles and organelles" if report.get("left_out", True) else "")
    whole = int(report.get("whole", 0))
    n = sum(v for k, v in report.items() if k in METHODS) - whole; none = int(report.get("none", 0))
    if whole:
        return "Filled as one open shape, closed where the segmentation ends" + (
            f"; {n} closed object{'s' if n != 1 else ''} in it filled too" if n else "")
    if not n and not none:
        return ""
    part = int(report.get("partly", 0))
    return f"{n} object{'s' if n != 1 else ''} filled{f' ({part} only in part)' if part else ''}, {none} not"
