"""A model seen from close up (2026-12-13, the user's wish: "import it, zoom into the segmentation and have the high
resolution structure show up, as in ChimeraX"). No Qt.

An atomic model is drawn as its 8 Å surface (models.drawn) from afar. Once it fills enough of the picture
(look["close_at"], a share of the picture height) it is drawn as look["close"]:
- "surface": the molecular surface at FINE_RESOLUTION;
- "cartoon": ribbons: helices and strands as flat ribbons (strands end in an arrow), the rest as a thin tube, from the
  file's HELIX / SHEET records or, without them, from the Cα geometry;
- "sticks": every bond as a stick; "balls": every atom as a ball (as models.drawn).
Missing "close" (projects from before) or "same": as from afar. These meshes are made only when first needed, kept
(`detail`, by file, look and place) and placed in the grid like the model's own surface (models.placed).
"""
import threading

import numpy as np

from . import models as M

CLOSE = (("as from afar", "same"), ("fine surface", "surface"), ("cartoon (ribbons)", "cartoon"),
         ("atoms as sticks", "sticks"), ("atoms as balls", "balls"))
CLOSE_MESH = (("as from afar", "same"), ("full detail", "full"))  # 2026-12-15: a heavy mesh (.glb)
CLOSE_AT = 0.3           # the model fills 30 % of the picture height
FINE_RESOLUTION = 2.0    # Å (2026-12-18: 2 Å, the user)
SAMPLES = 6              # spline points per residue (cartoon)
SIDES = 10               # points round a ribbon's cross-section
WIDTH = {"H": (1.6, 0.3), "E": (1.6, 0.3), "C": (0.35, 0.35)}  # half width, half thickness (Å)
ARROW = 2.4              # half width where a strand's arrow head starts (Å)
BOND = 1.9               # Å: atoms closer than this are bonded (sticks)
STICK, KNOB = 0.2, 0.3   # Å: stick and atom radius
MANY_BONDS = 600_000
FINE_UP_TO, MID_UP_TO = 50_000, 200_000  # 2026-12-17 (the user: "the zoomed in version looks jagged"): round shapes get


def facets(n, fine, mid, coarse):        # more sides when there are few of them (atoms, bonds, residues)
    """fine for up to FINE_UP_TO pieces, mid up to MID_UP_TO, else coarse (the picture stays quick to draw)."""
    return fine if n <= FINE_UP_TO else mid if n <= MID_UP_TO else coarse


def sphere_res(n):
    """(theta, phi) of a ball drawn n times: about 4 M triangles at most before the coarsest."""
    return (14, 10) if n <= 15_000 else (10, 7) if n <= 60_000 else (8, 6) if n <= MANY_ATOMS_BALLS else (6, 4)


MANY_ATOMS_BALLS = 200_000
KEEP = 6


def close_of(look, kind="atoms"):
    """(what is drawn close up, at what share of the picture height); ("same", 1) when nothing changes."""
    look = look or {}
    how = look.get("close") or "same"
    offered = CLOSE if kind == "atoms" else CLOSE_MESH if kind == "mesh" else ()
    if how not in {v for _t, v in offered}:
        how = "same"
    if how == "same" and kind == "atoms" and (look.get("chain_draw") or look.get("sticks_for")):
        how = "mix"  # (2026-12-16: chains drawn their own way close up, the rest as from afar)
    try:
        at = float(look.get("close_at") or CLOSE_AT)
    except (TypeError, ValueError):
        at = CLOSE_AT
    return how, min(1.0, max(0.02, at))


# ---- secondary structure
def secondary(mf, i):
    """"H" / "E" / "C" per residue (with a Cα) of chain i: the file's records, else from the Cα geometry."""
    ca = mf.ca[i]; n = len(ca); ss = np.array(["C"] * n)
    bb = mf.backbone[i] if i < len(mf.backbone) else None
    recs = (mf.file_ss or {}).get(mf.chains[i]) or []
    if recs and bb is not None:
        for a, b, kind in recs:
            ss[(bb["num"] >= a) & (bb["num"] <= b)] = kind
        return ss
    if n < 5:
        return ss
    d = lambda k: np.r_[np.linalg.norm(ca[k:] - ca[:-k], axis=1), np.full(k, np.nan)]  # noqa: E731
    d2, d3, d4 = d(2), d(3), d(4)
    helix = (d3 > 4.5) & (d3 < 5.7) & (d4 > 5.4) & (d4 < 6.9)
    for j in np.nonzero(helix)[0]:
        ss[j:j + 5] = "H"
    ext = (d2 > 6.2)
    for j in range(1, n - 2):
        if ss[j] == "C" and ext[j - 1] and ext[j] and ext[j + 1]:
            ss[j:j + 2] = "E"
    for kind, shortest in (("H", 4), ("E", 3)):  # short runs are coil
        j = 0
        while j < n:
            if ss[j] == kind:
                k = j
                while k < n and ss[k] == kind:
                    k += 1
                if k - j < shortest:
                    ss[j:k] = "C"
                j = k
            else:
                j += 1
    return ss


# ---- cartoon
def _spline(p, k):
    """Catmull-Rom through points p (n, d), k samples per segment; the last point included."""
    p = np.asarray(p, float)
    if len(p) < 2:
        return p.copy()
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]]); t = np.linspace(0, 1, k, endpoint=False)[:, None]
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1], q[i], q[i + 1], q[i + 2]
        out.append(0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (-a + 3 * b - 3 * c + d) * t ** 3))
    out.append(p[-1:])
    return np.vstack(out)


def _guides(ca, ox):
    """A unit vector per residue across the ribbon (from the carbonyl O, else from the bend), kept from flipping."""
    n = len(ca); g = np.zeros((n, 3))
    for j in range(n):
        v = ox[j] - ca[j] if np.all(np.isfinite(ox[j])) else np.zeros(3)
        if np.linalg.norm(v) < 1e-6 and 0 < j < n - 1:  # no O: across the bend (a helix's ribbon then faces outwards,
            v = np.cross(ca[j + 1] - ca[j - 1], ca[j - 1] + ca[j + 1] - 2 * ca[j])  # a strand's lies in its sheet)
        g[j] = v
    if not np.any(np.linalg.norm(g, axis=1) > 1e-6):
        g[:] = [0.0, 0.0, 1.0]
    for j in range(n):  # missing ones: the one before
        if np.linalg.norm(g[j]) < 1e-6:
            g[j] = g[j - 1] if j else next(v for v in g if np.linalg.norm(v) > 1e-6)
    g /= np.linalg.norm(g, axis=1)[:, None]
    for j in range(1, n):
        if g[j] @ g[j - 1] < 0:
            g[j] = -g[j]
    return g


def _stretches(mf):
    """(chain, Cα, O, secondary structure) of every unbroken stretch long enough to draw (P-12: no ribbon runs across
    missing residues); helices and strands are worked out over the whole chain."""
    from .model_backbone import runs
    for i, ca in enumerate(mf.ca):
        if len(ca) < 3:
            continue
        ox = mf.backbone[i]["ox"] if i < len(mf.backbone) else np.full_like(ca, np.nan)
        ss = secondary(mf, i)
        for a, b in runs(mf, i):
            if b - a >= 3:
                yield i, ca[a:b], ox[a:b], ss[a:b]


def cartoon(mf):
    """Ribbons of every chain (Å, the model's frame) with point data "chain"."""
    import pyvista as pv
    pts_all, faces_all, chain_all, base = [], [], [], 0
    n_res = sum(len(ca) for ca in mf.ca)
    SIDES, SAMPLES = facets(n_res * 8, 16, 12, 10), facets(n_res * 8, 8, 7, 6)  # (rounder, smoother ribbons when small)
    th = np.linspace(0, 2 * np.pi, SIDES, endpoint=False)
    for i, ca, ox, ss in _stretches(mf):
        guide = _guides(ca, ox); calm = ca.copy()  # strands: smoothed over their zigzag (as ChimeraX draws them)
        for j in range(1, len(ca) - 1):
            if ss[j] == "E":
                calm[j] = (ca[j - 1] + 2 * ca[j] + ca[j + 1]) / 4
        P = _spline(calm, SAMPLES); G = _spline(guide, SAMPLES); m = len(P)
        res = np.minimum(np.arange(m) / SAMPLES, len(ca) - 1)  # residue position of each sample
        T = np.gradient(P, axis=0); T /= np.maximum(np.linalg.norm(T, axis=1), 1e-9)[:, None]
        N = G - (G * T).sum(1)[:, None] * T
        bad = np.linalg.norm(N, axis=1) < 1e-6
        N[bad] = np.cross(T[bad], [0.0, 0.0, 1.0]) + 1e-3
        N /= np.linalg.norm(N, axis=1)[:, None]; B = np.cross(T, N)
        a = np.empty(m); b = np.empty(m)
        for j in range(m):
            r = int(round(res[j])); kind = ss[min(r, len(ss) - 1)]
            a[j], b[j] = WIDTH[kind]
            if kind == "E" and (r + 1 >= len(ss) or ss[r + 1] != "E"):  # the arrow head over the strand's last residue
                f = res[j] - (r - 0.5)
                if 0 <= f <= 1:
                    a[j] = ARROW * (1 - f) + 0.2 * f
        a = np.convolve(np.pad(a, 2, mode="edge"), np.ones(5) / 5, mode="valid") if m > 5 else a  # (soft changes)
        b = np.convolve(np.pad(b, 2, mode="edge"), np.ones(5) / 5, mode="valid") if m > 5 else b
        ring = (P[:, None, :] + a[:, None, None] * np.cos(th)[None, :, None] * N[:, None, :]
                + b[:, None, None] * np.sin(th)[None, :, None] * B[:, None, :])
        pts = ring.reshape(-1, 3); fs = []
        for j in range(m - 1):
            for s_ in range(SIDES):
                p0 = j * SIDES + s_; p1 = j * SIDES + (s_ + 1) % SIDES; q0 = p0 + SIDES; q1 = p1 + SIDES
                fs.append((3, base + p0, base + p1, base + q1)); fs.append((3, base + p0, base + q1, base + q0))
        for end, sgn in ((0, -1), (m - 1, 1)):  # closed ends
            pts = np.vstack([pts, P[end][None]]); c = base + len(pts) - 1  # (the cap's middle)
            for s_ in range(SIDES):
                u, v = end * SIDES + s_, end * SIDES + (s_ + 1) % SIDES
                fs.append((3, c, base + v, base + u) if sgn < 0 else (3, c, base + u, base + v))
        pts_all.append(pts); faces_all += fs; chain_all.append(np.full(len(pts), i, np.int32)); base += len(pts)
    if not pts_all:
        raise M.UserError("this model has no backbone (Cα atoms) to draw as a cartoon; try the fine surface")
    mesh = pv.PolyData(np.vstack(pts_all), np.array(faces_all, np.int64).ravel())
    mesh.point_data["chain"] = np.concatenate(chain_all)
    return mesh


def sticks(mf, only=None):
    """Every bond as a stick, every atom as a small ball (Å), with point data "chain"; only: atoms to draw (bool)."""
    import pyvista as pv
    from scipy.spatial import cKDTree
    if only is not None:  # (2026-12-16: side chains of chosen residues)
        class _Sub:
            pass
        sub = _Sub(); sub.atoms = mf.atoms[only]; sub.chain = mf.chain[only]
        return sticks(sub)
    xyz = mf.atoms; pairs = cKDTree(xyz).query_pairs(BOND, output_type="ndarray")
    if len(pairs) > MANY_BONDS:
        pairs = pairs[:: int(np.ceil(len(pairs) / MANY_BONDS))]
    mid = (xyz[pairs[:, 0]] + xyz[pairs[:, 1]]) / 2  # two half sticks, each in its atom's chain colour
    pts = np.vstack([xyz, mid]); n = len(xyz)
    halves = np.c_[pairs[:, 0], n + np.arange(len(pairs)), n + np.arange(len(pairs)), pairs[:, 1]].reshape(-1, 2)
    lines = pv.PolyData(pts, lines=np.c_[np.full(len(halves), 2), halves].ravel())
    lines.point_data["chain"] = np.r_[mf.chain, mf.chain[pairs[:, 0]]].astype(np.int32)
    tubes = lines.tube(radius=STICK, n_sides=facets(len(pairs), 14, 10, 6))
    if "chain" not in tubes.point_data:
        tubes.point_data["chain"] = np.zeros(tubes.n_points, np.int32)
    th_, ph_ = sphere_res(len(xyz)); ball = pv.Sphere(radius=KNOB, theta_resolution=th_, phi_resolution=ph_)
    g = pv.PolyData(xyz).glyph(geom=ball, scale=False, orient=False)
    g.point_data["chain"] = np.repeat(mf.chain, ball.n_points).astype(np.int32)
    out = pv.merge([tubes.triangulate(), g.triangulate()])
    out.point_data["chain"] = np.asarray(out.point_data["chain"]).astype(np.int32)
    return out


def close_mesh(mf, how, look=None):
    """What is drawn close up (Å, the model's frame). 2026-12-16: chains drawn their own way (look["chain_draw"],
    like ChimeraX's mixed looks) and side chains as sticks for chosen residues (look["sticks_for"])."""
    look = dict(look or {})
    own = M.chain_draw_of(look, mf) if mf.kind == "atoms" else {}
    sel = M.residue_atoms(mf, look.get("sticks_for"))
    if not own and sel is None:
        return _one(mf, how, look)
    import pyvista as pv
    hows = {i: own.get(i, how) for i in range(len(mf.chains))}
    parts = []
    for h in sorted(set(hows.values()), key=str):  # (a tuple: the fine pieces, 2026-12-23 for these models too)
        if h == "hidden":
            continue
        idx = [i for i, x in hows.items() if x == h]
        m = _one(mf, h, look)
        if len(idx) < len(mf.chains) and "chain" in m.point_data:
            keep = np.isin(np.asarray(m.point_data["chain"]), idx)
            m = M._keep_points(m, keep) if keep.any() and not keep.all() else (m if keep.all() else None)
        if m is not None and m.n_points:
            parts.append(m.triangulate())
    if sel is not None:
        parts.append(sticks(mf, sel).triangulate())
    if not parts:
        return pv.PolyData()
    out = pv.merge(parts) if len(parts) > 1 else parts[0]
    out.point_data["chain"] = np.asarray(out.point_data["chain"]).astype(np.int32)
    return out


def _one(mf, how, look):
    look = dict(look or {})
    if isinstance(how, tuple) and how and how[0] == "tiles":  # 2026-12-18: fine where seen, from afar elsewhere
        return with_tiles(mf, look, how[1], how[2])
    if how in ("same", "mix"):
        return M.drawn(mf, look)
    if how == "surface":
        return M.drawn(mf, dict(look, draw="surface", resolution=min(FINE_RESOLUTION, float(look.get("resolution") or M.RESOLUTION))))
    if how == "full":  # a mesh in all its detail
        return mf.mesh.copy()
    if how == "cartoon":
        return cartoon(mf)
    if how == "sticks":
        return sticks(mf)
    return M.drawn(mf, dict(look, draw="balls"))


# ---- 2026-12-18 (the user: "2 Å by default, only rendered where it is seen"): the molecular surface in pieces
TILE = 48.0               # Å: the side of one piece (about; a whole number of grid steps)
FINE_PX = 6.0             # the far surface looks coarse once its resolution spans this many pixels: pieces there
MAX_TILES = 240           # pieces made for one picture at the resolution set; with more in view, all of them are coarser
MOST_TILES = 1200         # (a piece costs 1 / resolution³: more pieces, the same work); beyond this: the far surface
MOSTLY = 0.4              # share of the pieces in view that need it for all of them to be fine
COARSER = (1.0, 1.25, 1.5, 2.0, 2.5, 3.0)
_TILES = {}; _TILE_KEEP = 1600


def _lattice(mf, res):
    """(origin Å, step Å, steps per piece, piece side Å) shared by every piece of this model at this resolution."""
    step = res / 3.0; k = max(8, int(round(TILE / step)))
    return mf.atoms.min(0) - 3 * res - TILE, step, k, k * step


def _bins(mf, res):
    """{piece index (i, j, k): atom indices} (kept on the ModelFile)."""
    got = mf.__dict__.setdefault("_tile_bins", {})
    if res in got:
        return got[res]
    lo0, _step, _k, side = _lattice(mf, res)
    ix = np.floor((mf.atoms - lo0) / side).astype(np.int64)
    order = np.lexsort((ix[:, 2], ix[:, 1], ix[:, 0])); ixs = ix[order]
    cut = np.flatnonzero(np.any(np.diff(ixs, axis=0) != 0, axis=1)) + 1
    out = {tuple(int(v) for v in ixs[a]): order[a:b] for a, b in zip(np.r_[0, cut], np.r_[cut, len(order)])}
    got[res] = out
    return out


def _tile_field(mf, res, idx):
    """(field, origin, step) of piece idx: the atoms near it blurred to res, on the shared lattice."""
    from scipy import ndimage
    lo0, step, k, side = _lattice(mf, res); pad = 3 * res; bins = _bins(mf, res)
    near = [bins[n] for n in ((idx[0] + a, idx[1] + b, idx[2] + c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1))
            if n in bins]
    t_lo = lo0 + np.asarray(idx, float) * side
    i0 = np.asarray(idx) * k - int(np.ceil(pad / step)); n = k + 1 + 2 * int(np.ceil(pad / step))
    if not near:
        return None
    at = mf.atoms[np.concatenate(near)]
    ij = np.rint((at - lo0) / step).astype(np.int64) - i0
    ok = np.all((ij >= 0) & (ij < n), axis=1); ij = ij[ok]
    if not len(ij):
        return None
    g = np.zeros((n, n, n), np.float32)
    np.add.at(g, (ij[:, 2], ij[:, 1], ij[:, 0]), 1.0)
    g = ndimage.gaussian_filter(g, res / 2.6 / step)
    c = int(np.ceil(pad / step)); g = g[c:c + k + 1, c:c + k + 1, c:c + k + 1]
    return g, t_lo, step


def _level(mf, res):
    """The surface level of the pieces (one for the whole model, so neighbours meet): as models.field's rule, measured
    around the atom nearest the middle."""
    got = mf.__dict__.setdefault("_tile_level", {})
    if res not in got:
        lo0, step, k, side = _lattice(mf, res)
        mid = mf.atoms[int(np.argmin(np.linalg.norm(mf.atoms - np.median(mf.atoms, 0), axis=1)))]
        idx = tuple(int(v) for v in np.floor((mid - lo0) / side))
        f = _tile_field(mf, res, idx)
        g, t_lo, _ = f
        a = mf.atoms[_bins(mf, res)[idx]]
        ij = np.clip(np.rint((a - t_lo) / step).astype(int), 0, k)
        got[res] = 0.3 * float(np.median(g[ij[:, 2], ij[:, 1], ij[:, 0]]))
    return got[res]


def tile_mesh(mf, res, idx):
    """The fine surface of one piece (Å, the model's frame; point data "chain"), or None. Kept."""
    key = (id(mf), float(res), tuple(idx))
    with _LOCK:
        hit = _TILES.get(key)
    if hit is not None and hit[0] is mf:
        return hit[1]
    f = _tile_field(mf, res, idx); out = None
    if f is not None:
        g, t_lo, step = f
        out = M._contour(g, t_lo, np.full(3, step), _level(mf, res), edges_fixed=True)
        if out is not None and out.n_points:
            from scipy.spatial import cKDTree
            near = np.concatenate([b for n, b in _bins(mf, res).items()
                                   if max(abs(n[0] - idx[0]), abs(n[1] - idx[1]), abs(n[2] - idx[2])) <= 1])
            _, j = cKDTree(mf.atoms[near]).query(np.asarray(out.points))
            out.point_data["chain"] = mf.chain[near[j]].astype(np.int32)
    with _LOCK:
        while len(_TILES) >= _TILE_KEEP:
            _TILES.pop(next(iter(_TILES)))
        _TILES[key] = (mf, out)
    return out


def seen_tiles(mf, look, pos, d, up, angle, scale, H, fine=False):
    """2026-12-18: (resolution, pieces) of the fine surface this camera needs, or None. The camera in Å in the model's
    frame (pos, unit view direction d, up); angle (perspective, degrees) or scale (orthographic, Å); H picture pixels.
    A piece is made where it is in view and near enough that the far surface would look coarse (FINE_PX), at the
    resolution set for the model (fine: at most FINE_RESOLUTION, the close-up's "fine surface")."""
    if mf.kind != "atoms" or not len(mf.atoms):
        return None
    res = M.wanted_resolution(look); far = M.far_resolution(mf, look)  # (the resolution set; fine: the close-up's
    if fine:                                                            # "fine surface", at most FINE_RESOLUTION)
        res = min(FINE_RESOLUTION, res)
    # 2026-12-24: with more than MAX_TILES in view the nearest were fine and the rest coarse, a patch in the middle of a
    # large model: the whole surface in view is now even, at the finest level that is no more work
    for f in COARSER:
        r = res * f
        if far <= r + 0.25:
            return None
        got = _pieces_seen(mf, r, far, pos, d, scale, angle, H)
        if len(got) <= min(MAX_TILES * f ** 3, MOST_TILES):
            return (r, tuple(sorted(got))) if got else None
    return None


def _pieces_seen(mf, res, far, pos, d, scale, angle, H):
    """The pieces (at resolution res) in view where the far surface, of resolution far, would look coarse."""
    lo0, _step, _k, side = _lattice(mf, res); r = side * np.sqrt(3) / 2
    idx = np.array(list(_bins(mf, res)), np.int64)
    if not len(idx):
        return []
    cen = lo0 + (idx + 0.5) * side; v = cen - np.asarray(pos, float); z = v @ np.asarray(d, float)
    lat = np.linalg.norm(v - z[:, None] * np.asarray(d, float), axis=1)
    if scale is not None:
        ppa = H / (2.0 * float(scale)); vis = (z > -r) & (lat < 2.2 * float(scale) + r)
        need = vis & (far * ppa > FINE_PX)
    else:
        t = np.tan(np.radians(float(angle)) / 2); zn = np.maximum(z - r, 1e-3)
        vis = (z > -r) & (lat < (np.maximum(z, 0) + r) * t * 2.0 + r)  # (2.0: wide pictures and a margin)
        need = vis & (far * H / (2.0 * zn * t) > FINE_PX)
    if need.sum() > MOSTLY * vis.sum():  # (most of what is in view: all of it, so the set stays the same while a model turns;
        need = vis                       # it was put together again in every frame, seconds each for a large one)
    return [tuple(int(x) for x in idx[i]) for i in np.flatnonzero(need)]


def with_tiles(mf, look, res, tiles):
    """The far surface with the pieces in `tiles` swapped for their fine surface (Å, the model's frame)."""
    import pyvista as pv
    far = M.drawn(mf, look)
    lo0, _step, _k, side = _lattice(mf, res)
    want = set(tiles)
    if far.n_cells:
        f = far.faces.reshape(-1, 4)[:, 1:]; cen = np.asarray(far.points)[f].mean(1)
        ix = np.floor((cen - lo0) / side).astype(np.int64)
        drop = np.fromiter((tuple(t) in want for t in ix), bool, len(ix))
        if drop.any():
            far = far.extract_cells(np.flatnonzero(~drop)).extract_surface(algorithm="dataset_surface")
    parts = [far] if far.n_cells else []
    for t in tiles:
        m = tile_mesh(mf, res, t)
        if m is not None and m.n_cells:
            parts.append(m)
    if not parts:
        return pv.PolyData()
    out = pv.merge(parts) if len(parts) > 1 else parts[0]
    out = out.triangulate()
    if "chain" in out.point_data:
        out.point_data["chain"] = np.asarray(out.point_data["chain"]).astype(np.int32)
    return out


# ---- made once, kept
_KEPT = {}; _LOCK = threading.Lock()


def key_of(m, vox, how):
    import os
    st = os.stat(m["path"]); look = {k: v for k, v in (m.get("look") or {}).items() if k != "close"}
    return (m["path"], st.st_size, st.st_mtime, how, look.get("draw"), look.get("contour"), look.get("colour"), look.get("resolution"), repr(m.get("place")), float(vox),
            repr(look.get("chains")), look.get("others"),  # (2026-12-15: highlighted chains)
            repr(sorted((look.get("chain_draw") or {}).items())), repr(look.get("sticks_for")))  # (2026-12-16)


def asked_key(m, vox, how):
    """key_of, also when the file is not there."""
    try:
        return key_of(m, vox, how)
    except OSError:
        return "no file", m["path"]


def ready(m, vox, how):
    """The placed close-up mesh when it has been made, else None."""
    try:
        k = key_of(m, vox, how)
    except OSError:
        return None
    with _LOCK:
        return _KEPT.get(k)


def detail(m, vox, how):
    """The close-up mesh of model settings m, placed in the grid (made once and kept)."""
    k = key_of(m, vox, how)
    with _LOCK:
        if k in _KEPT:
            return _KEPT[k]
    mf = M.read(m["path"]); look = m.get("look") or {}
    place = m.get("place") or {}
    mesh = M.placed(close_mesh(mf, how, look), mf, place, vox, look=look)
    with _LOCK:
        while len(_KEPT) >= KEEP:
            _KEPT.pop(next(iter(_KEPT)))
        _KEPT[k] = mesh
    return mesh


def share_of_picture(lo, hi, pos, angle, scale):
    """The share of the picture height a box (lo, hi in voxels) takes from a camera at pos (perspective: view angle
    in degrees; orthographic: parallel scale)."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float); size = float(np.linalg.norm(hi - lo))
    if scale is not None:
        return size / max(1e-6, 2.0 * float(scale))
    dist = float(np.linalg.norm((lo + hi) / 2 - np.asarray(pos, float)))
    return size / max(1e-6, 2.0 * max(dist - size / 2, 1e-3) * np.tan(np.radians(float(angle)) / 2))
