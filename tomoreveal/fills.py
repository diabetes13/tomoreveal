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
     "bridge_nm": 16, "surrounded_dirs": 7, "gap": 1,
     "colour": None | "#rrggbb", "opacity": 1.0, "texture": 0..1, "legend": None | "text", "in_3d": "cut" | "always"}

Positions are voxels on the shown grid (x, y, z for points; x, y for lines and polygons); arrays here are (z, y, x).
"""
import hashlib
import json
import os
import secrets

import numpy as np

from .common import UserError

METHODS = ("closed", "slices", "bridge", "surrounded")
METHOD_WORDS = {"closed": "closed in 3D", "slices": "closed in each slice", "bridge": "small gaps bridged",
                "surrounded": "mostly surrounded", None: "not filled"}
MIN_VOXELS = 20          # a fill must have more than this many voxels to count
PAD = 8                  # voxels round an object's box
REACH = 60               # voxels: how far "mostly surrounded" looks (or the object's size, if smaller)
DIRS8 = ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1))
LEAK_SHARE = 0.08        # a clicked fill covering more than this share of the box has leaked
WALL_NEAR = 3            # voxels: slices count where walls are this close to the fill's edge
WALL_SHARE = 0.5         # ... along this share of its edge
TOWARDS_WHITE = 0.55     # the default colour: the parent's, this far towards white
NO_PARENT = "#e0b060"    # without a parent: a warm sand that shows on dark and light (a pale grey vanished)
CACHE_VERSION = b"bg-fills-2"
NOT_MADE = "Not made: cancelled."  # (a reason: the user pressed Cancel while the fills were made)
OBJECT_GONE = "one of the two objects it lies between is no longer there"
NONE_THERE = "none of its objects is there now"


class Leak(UserError):
    """A clicked fill ran out to the edge of the box. region: (y, x) bool where it ran, for the "look here" mark."""

    def __init__(self, region=None):
        super().__init__("This space isn't closed: the fill runs out to the edge of the box. Draw a line across the "
                         "opening, or close bigger gaps.")
        self.region = region


def new_fill(source, name=None, **kw):
    f = {"id": secrets.token_hex(4), "name": name or "Fill", "on": True, "source": source, "method": "auto",
         "bridge_nm": 16.0, "surrounded_dirs": 7, "gap": 1, "colour": None, "opacity": CLOUD_DEFAULT, "blend": "tint",
         "texture": 0.0, "legend": None, "in_3d": "cloud"}  # (2026-12-21, the user: every fill a soft cloud)
    f.update(kw)
    return f


AROUND_COLOUR = "#00d8e6"  # easymode's cyan (the user's example, 2026-12-21)
CLOUD_DEFAULT = 0.5           # a new cloud's strength (opacity)
INSIDE_WORDS = ("er", "endoplasmic", "golgi", "nucleus", "nuclear", "mitochondria", "mitochondrion", "lysosome",
                "endosome", "vacuole")


def leaves_inside(name):
    """Structures whose inside is not part of the space around: vesicles and organelles, the ER, the Golgi,
    mitochondria, nuclei."""
    import re
    words = re.findall(r"[a-z]+", str(name).lower())
    return vesicle_like(name) or any(w in INSIDE_WORDS or w.startswith(("mito", "endopl")) for w in words)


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


def inside_object(obj, free, vox_nm, bridge_nm=16.0, surrounded=False, method="auto", dirs=7):
    """(fill, method) of one object (bool, its box): the first way that fills more than MIN_VOXELS free voxels,
    in the order closed in 3D, closed in each slice, small gaps bridged, mostly surrounded (only when `surrounded`, or
    chosen by name); (empty, None) when none does. free: voxels no structure occupies, same box."""
    tries = [method] if method in METHODS else [m for m in METHODS if m != "surrounded" or surrounded]
    for m in tries:
        if m == "closed":
            f = _closed(obj)
        elif m == "slices":
            f = _slices(obj)
        elif m == "bridge":
            f = _bridge(obj, vox_nm, bridge_nm)
        else:
            f = _surrounded(obj, int(dirs))
        f &= free
        if int(f.sum()) > MIN_VOXELS:
            return f, m
    return np.zeros_like(obj), None


def vesicle_like(name):
    """Vesicles, granules and organelles (by name): "mostly surrounded" is tried for these by default."""
    import re
    from .look import ORGANELLE_WORDS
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
COMPUTE_KEYS = ("source", "method", "bridge_nm", "surrounded_dirs", "gap")


def compute_key(f, data_fp):
    h = hashlib.blake2b(CACHE_VERSION, digest_size=16)
    h.update(json.dumps([data_fp, {k: f.get(k) for k in COMPUTE_KEYS}], sort_keys=True, default=str).encode())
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
    p = cache_path(key)
    try:
        with np.load(p) as z:
            if tuple(z["shape"]) != tuple(shape):
                return None
            m = np.unpackbits(z["bits"])[:int(np.prod(shape))].reshape(shape).astype(bool)
            return m, json.loads(str(z["report"]))
    except (OSError, KeyError, ValueError):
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


def rescale(spec, to_point, to_length, to_index, to_range=None):
    """Positions of every fill moved (parts.rescale_spec and flips): points, lines, polygons and slice ranges (kept in
    order). The objects chosen by hand stay: an object keeps its number (object_numbers)."""
    for f in fills_of(spec):
        s = f["source"]
        if s.get("points"):
            s["points"] = [to_point(p) for p in s["points"]]
        if s.get("lines"):
            s["lines"] = [[_xy(to_point, q) for q in ln] for ln in s["lines"]]
        if isinstance(s.get("polygon"), list):
            s["polygon"] = [_xy(to_point, q) for q in s["polygon"]]
        if isinstance(s.get("z"), list) and len(s["z"]) == 2:
            s["z"] = sorted(to_range(s["z"][0], s["z"][1], "z") if to_range is not None else [to_index(v, "z") for v in s["z"]])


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
            ok = is_membrane(spec, c["key"], name) or vesicle_like(name)
        else:
            ok = c["key"] in (walls or [])
        if ok:
            out.append(k)
    return out


def objects_gone(ds, f):
    """A "between" fill that lost one of its two objects: nothing to fill (it is kept, and skipped)."""
    s = f.get("source") or {}
    return s.get("kind") == "between" and _between_ends(ds, s) is None


def none_there(ds, f):
    """A fill of chosen objects of which none is there now (too small at this size): empty, and it says so."""
    from .object_numbers import there
    s = f.get("source") or {}; nums, keys = s.get("objects"), s.get("structures") or []
    return s.get("kind") == "inside" and isinstance(nums, list) and bool(nums) and not there(ds, [(k, n) for k in keys for n in nums])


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


def compute(spec, ds, f, cancelled=None):
    """(mask (z, y, x) bool, report) of fill f on the shown data, or (None, report) when it can't be made now (its
    structures removed). From the disk cache when the same fill was made before on the same data. Raises Leak for a
    clicked fill that runs out."""
    if not usable(spec, f):
        return None, {"skipped": "its structure was removed"}
    ends = _between_ends(ds, f["source"]) if f["source"].get("kind") == "between" else None
    if objects_gone(ds, f):
        return None, {"skipped": OBJECT_GONE}
    if none_there(ds, f):
        return None, {"skipped": NONE_THERE}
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
            _, objs, _ = ds.components(k)
            surr = vesicle_like(_name_of(spec, ds, skey))
            for cid in range(1, len(objs) + 1):
                if cancelled is not None and cancelled():
                    raise UserError("Cancelled.")
                if objs[cid - 1] is None or (s.get("objects", "all") != "all" and cid not in s["objects"]):
                    continue
                obj, box = object_mask(ds, k, cid, PAD)
                m, how = inside_object(obj, ~occ[box], vox, float(f.get("bridge_nm", 16.0)), surr,
                                       f.get("method", "auto"), int(f.get("surrounded_dirs", 7)))
                if how is not None:
                    out[box] |= m
                report[how or "none"] = report.get(how or "none", 0) + 1
                each.append([skey, cid, how])
        report["each"] = each
    elif kind == "between":
        ma, bxa = object_mask(ds, *ends[0]); mb, bxb = object_mask(ds, *ends[1])
        A = np.zeros(ds.shape, bool); B = np.zeros(ds.shape, bool); A[bxa] = ma; B[bxb] = mb
        out = between(A, B, ~occ); report = {"filled": int(out.sum())}
    elif kind == "points":
        walls = wall_mask(spec, ds, s.get("walls", "membranes")); out = np.zeros(ds.shape, bool)
        for p in s.get("points") or []:
            out |= flood(walls, occ, p, vox, float(f.get("bridge_nm", 16.0)), s.get("lines"))
        report = {"filled": int(out.sum())}
    elif kind == "around":
        base = None; bk = ds.id_of(s["from"]) if s.get("from") else None
        if bk is not None and ds.bbox.get(bk) is not None:
            base = np.zeros(ds.shape, bool); base[ds.bbox[bk]] = ds.mask(bk, ds.bbox[bk])
        keep = [k for k in s.get("leave_out") or [] if ds.id_of(k) is not None]
        lum = np.zeros(ds.shape, bool)
        if keep:
            lum, _ = compute(spec, ds, new_fill({"kind": "inside", "structures": keep, "objects": "all"},
                                                bridge_nm=f.get("bridge_nm", 16.0), gap=0), cancelled)  # (no ring left)
            lum = np.zeros(ds.shape, bool) if lum is None else lum
        out = around_mask(base, occ, lum)
        report = {"filled": int(out.sum()), "from": "label" if base is not None else "free"}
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
                else "The space no structure takes") + ", without the insides of vesicles and organelles"
    n = sum(v for k, v in report.items() if k in METHODS); none = int(report.get("none", 0))
    if not n and not none:
        return ""
    return f"{n} object{'s' if n != 1 else ''} filled, {none} not"
