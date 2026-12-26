"""Mesh styles and colour by a measurement (PLAN-3.7 Phase 12, R6, R32). No Qt, no VTK actors: geometry and values.

A structure's style (spec["classes"][key]["style"], look.style_of) may now also be
    kind "mesh" (the surface's triangle edges, on a thinned copy), "mesh_surface" (a see-through surface with its mesh
    on top) or "square_mesh" (lines where the surface crosses planes evenly spaced along X, Y and Z),
    line_width (px at 1080 lines), line_colour ("own" / "darker" / "black" / "white"), spacing (voxels; None: from the
    size of the structure's objects), surface_opacity (mesh over surface),
    colour_by = {"by": "own" / "height" / "distance" / "curvature" / "size", "to": structure key (distance),
                 "within": nm (distance), "size": "diameter" / "volume", "ramp": viridis / cividis / magma,
                 "reverse": None (distance: near is bright) / True / False}.
A part may change them for itself: part["look"]["styles"] = {key: {...}} (frame_passes.part_look).

Lines face the viewer or not: each segment keeps the surface's normal (our surfaces are wound inwards, so the normal
from the winding points inwards); the renderer hides the segments on the far side of an object each frame.
"""
import numpy as np

MESH_KINDS = ("mesh", "mesh_surface", "square_mesh")
LINE_COLOURS = (("own colour", "own"), ("darker colour", "darker"), ("black", "black"), ("white", "white"))
BY = (("its own colour", "own"), ("height (Z)", "height"), ("distance to…", "distance"), ("curvature", "curvature"),
      ("size of each object", "size"))
RAMPS = (("viridis", "viridis"), ("cividis", "cividis"), ("magma", "magma"))  # colour-blind-safe ramps
SIZES = (("length", "diameter"), ("segmented volume", "volume"))
COLOUR_DEFAULTS = dict(by="own", to=None, within=20.0, size="diameter", ramp="viridis", reverse=None)
SURFACE_OPACITY = 0.4
LINE_PUSH = 0.3  # voxels: lines sit this far outside the surface they were made from, so the surface never covers them


def colour_of(st):
    """The style's colour-by settings with defaults; None when it keeps its own colour."""
    cb = dict(COLOUR_DEFAULTS); cb.update((st or {}).get("colour_by") or {})
    return None if cb["by"] not in ("height", "distance", "curvature", "size") else cb


def is_mesh(st):
    return (st or {}).get("kind") in MESH_KINDS


def used(spec):
    """True when some structure or part uses a Phase 12 style (project feature "surface_styles")."""
    def new(st):
        return isinstance(st, dict) and (st.get("kind") in MESH_KINDS or colour_of(st) is not None)
    if any(new((c or {}).get("style")) for c in (spec.get("classes") or {}).values() if isinstance(c, dict)):
        return True
    for p in spec.get("shots") or []:
        sty = ((p or {}).get("look") or {}).get("styles") if isinstance(p, dict) else None
        if isinstance(sty, dict) and any(new(v) for v in sty.values()):
            return True
    return False


# ---- ramps
_LUT = {}


def lut(name):
    """256 x 3 floats of a ramp."""
    if name not in _LUT:
        try:
            from matplotlib import colormaps
            _LUT[name] = np.asarray(colormaps[name](np.linspace(0, 1, 256))[:, :3], np.float32)
        except (ImportError, KeyError):  # (matplotlib comes with PyVista; a plain dark-to-yellow ramp otherwise)
            t = np.linspace(0, 1, 256, dtype=np.float32)[:, None]
            _LUT[name] = (1 - t) * np.array([0.27, 0.0, 0.33], np.float32) + t * np.array([0.99, 0.91, 0.14], np.float32)
    return _LUT[name]


def reversed_ramp(cb):
    r = cb.get("reverse")
    return (cb["by"] == "distance") if r is None else bool(r)


def to_rgb(vals, lo, hi, cb):
    """Values -> N x 3 colours (0..1) on the style's ramp."""
    t = np.clip((np.asarray(vals, np.float32) - lo) / max(1e-9, hi - lo), 0, 1)
    if reversed_ramp(cb):
        t = 1 - t
    return lut(cb.get("ramp") or "viridis")[np.rint(t * 255).astype(int)]


def ramp_colour(cb, t):
    """The colour t (0..1) of the way along the ramp, as the key shows it (reversed with the ramp)."""
    t = 1 - t if reversed_ramp(cb) else t
    return tuple(float(v) for v in lut(cb.get("ramp") or "viridis")[int(round(min(1, max(0, t)) * 255))])


# ---- geometry
def faces_of(mesh):
    f = np.asarray(mesh.faces)
    if f.size == 0:
        return np.zeros((0, 3), int)
    if mesh.is_all_triangles:
        return f.reshape(-1, 4)[:, 1:]
    return np.asarray(mesh.triangulate().faces).reshape(-1, 4)[:, 1:]


def point_normals(pts, tri):
    """Normals from the winding (inwards for our surfaces), averaged at each point; unit length."""
    fn = np.cross(pts[tri[:, 1]] - pts[tri[:, 0]], pts[tri[:, 2]] - pts[tri[:, 0]])
    n = np.zeros_like(pts)
    for j in range(3):
        np.add.at(n, tri[:, j], fn)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.maximum(ln, 1e-12)


def typical_size(ds, k):
    """The median extent (voxels) of a structure's objects; spacing defaults from it."""
    try:
        _, objs, _ = ds.components(k)
        ext = [max(o.stop - o.start for o in sl) for sl in objs if sl is not None]
    except (KeyError, ValueError, TypeError, AttributeError):
        ext = []
    return float(np.median(ext)) if ext else 40.0


def auto_spacing(ds, k):
    """Lines about a twelfth of a typical object apart (the user's answer), 2 to 16 voxels."""
    return float(min(16.0, max(2.0, typical_size(ds, k) / 12.0)))


class Lines:
    """Line segments for a mesh style: points (2n x 3), normals (2n x 3), and `src` (2n,) the nearest point of the
    surface each comes from (for colours)."""

    def __init__(self, pts, nrm, src):
        self.pts, self.nrm, self.src = pts.astype(np.float32), nrm.astype(np.float32), src
        self.inner = np.zeros(len(self.pts) // 2, bool)  # segments on the inner wall of a hollow object (left out)
        mid = (self.nrm[0::2] + self.nrm[1::2]); self.seg_n = mid / np.maximum(np.linalg.norm(mid, axis=1, keepdims=True), 1e-12)
        self.seg_c = (self.pts[0::2] + self.pts[1::2]) / 2

    def facing(self, cam, ortho_dir=None):
        """Which segments face the camera at cam (in the lines' own frame): inward normal pointing away from it."""
        if len(self.seg_c) == 0:
            return np.zeros(0, bool)
        v = (self.seg_c - np.asarray(cam, np.float32)[None, :]) if ortho_dir is None else np.asarray(ortho_dir, np.float32)[None, :]
        return ((self.seg_n * v).sum(1) > 0) & ~self.inner

    def drop_inner(self, inner_pt):
        """inner_pt: per point of the source surface, True on an inner wall (inner_walls)."""
        if len(self.src):
            self.inner = np.asarray(inner_pt)[self.src[0::2]] & np.asarray(inner_pt)[self.src[1::2]]
        return self


def inner_walls(mesh, objects):
    """Per point: True on the inner wall of a hollow object. A hollow vesicle's surface has two pieces (outer and inner
    wall) that belong to one object (objects: its id per point); every piece but the widest of an object is an inner
    wall. Its lines are left out, so the mesh reads as a solid shape (the user's answer)."""
    import vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
    n = mesh.n_points; out = np.zeros(n, bool)
    if n == 0:
        return out
    m = mesh.copy(deep=False); m.point_data.clear(); m.cell_data.clear()
    ids = numpy_to_vtk(np.arange(n, dtype=np.int64), deep=True); ids.SetName("pid"); m.GetPointData().AddArray(ids)
    f = vtk.vtkPolyDataConnectivityFilter(); f.SetInputData(m); f.SetExtractionModeToAllRegions(); f.ColorRegionsOn(); f.Update()
    o = f.GetOutput(); pid = vtk_to_numpy(o.GetPointData().GetArray("pid")); reg = vtk_to_numpy(o.GetPointData().GetArray("RegionId"))
    region = np.full(n, -1, np.int64); region[pid] = reg
    pts = np.asarray(mesh.points); objects = np.asarray(objects)
    best = {}
    for r in np.unique(region[region >= 0]):
        sel = region == r; obj = np.bincount(objects[sel]).argmax() if objects[sel].size else 0
        if obj == 0:
            continue
        size = float(np.linalg.norm(pts[sel].max(0) - pts[sel].min(0)))
        best.setdefault(int(obj), []).append((size, int(r)))
    for obj, rs in best.items():
        rs.sort(reverse=True)
        for _, r in rs[1:]:
            out[region == r] = True
    return out


def triangle_lines(mesh, spacing):
    """The edges of the surface thinned to triangles about `spacing` voxels across (quadric clustering: quick also for
    millions of triangles)."""
    import pyvista as pv
    import vtk
    pts0 = np.asarray(mesh.points, np.float64); tri0 = faces_of(mesh)
    if len(tri0) == 0:
        return Lines(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, int))
    lo, hi = pts0.min(0), pts0.max(0); div = np.maximum(1, np.ceil((hi - lo) / max(0.5, spacing))).astype(int)
    qc = vtk.vtkQuadricClustering(); qc.SetInputData(mesh); qc.SetNumberOfXDivisions(int(div[0]))
    qc.SetNumberOfYDivisions(int(div[1])); qc.SetNumberOfZDivisions(int(div[2])); qc.SetAutoAdjustNumberOfDivisions(False)
    qc.Update(); thin = pv.wrap(qc.GetOutput())
    if thin.n_cells == 0 or len(tri0) < 200:
        thin = mesh
    pts = np.asarray(thin.points, np.float64); tri = faces_of(thin)
    if len(tri) == 0:
        return Lines(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, int))
    # normals from the original surface (clustering may turn some faces): nearest original point
    from scipy.spatial import cKDTree
    n0 = point_normals(pts0, tri0); src = cKDTree(pts0).query(pts)[1]; nrm = n0[src]
    e = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    e = np.unique(e, axis=0)
    idx = e.ravel()
    return Lines(pts[idx] - LINE_PUSH * nrm[idx], nrm[idx], src[idx])


def square_lines(mesh, spacing):
    """Lines where the surface crosses the planes x, y, z = j * spacing (each triangle cut by each plane it spans)."""
    pts = np.asarray(mesh.points, np.float64); tri = faces_of(mesh)
    if len(tri) == 0:
        return Lines(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, int))
    nrm = point_normals(pts, tri); sp = max(0.5, float(spacing))
    P, N, S = [], [], []
    for a in range(3):
        v = pts[:, a] / sp + 1e-4  # (shifted a little so no point lies exactly on a plane)
        tv = v[tri]; lo = np.floor(tv.min(1)).astype(np.int64) + 1; hi = np.floor(tv.max(1)).astype(np.int64)
        span = hi - lo + 1; has = span > 0
        if not has.any():
            continue
        for off in range(int(span[has].max())):
            sel = np.flatnonzero(has & (span > off)); j = (lo[sel] + off).astype(np.float64)
            t3 = tri[sel]; vv = tv[sel] - j[:, None]  # sign changes along the edges
            ends = []
            for (i0, i1) in ((0, 1), (1, 2), (2, 0)):
                a0, a1 = vv[:, i0], vv[:, i1]; cross = (a0 * a1) < 0
                w = np.where(cross, a0 / np.where(cross, a0 - a1, 1.0), 0.0)
                p = pts[t3[:, i0]] * (1 - w)[:, None] + pts[t3[:, i1]] * w[:, None]
                n = nrm[t3[:, i0]] * (1 - w)[:, None] + nrm[t3[:, i1]] * w[:, None]
                s = np.where(w < 0.5, t3[:, i0], t3[:, i1])
                ends.append((cross, p, n, s))
            # each cut triangle crosses exactly two edges: take them in order
            c = np.stack([e[0] for e in ends], 1); ok = c.sum(1) == 2
            if not ok.any():
                continue
            first = np.argmax(c, 1); second = 2 - np.argmax(c[:, ::-1], 1)
            r = np.flatnonzero(ok)
            pa = np.stack([e[1] for e in ends], 1); na = np.stack([e[2] for e in ends], 1); sa = np.stack([e[3] for e in ends], 1)
            p0, p1 = pa[r, first[r]], pa[r, second[r]]; n0, n1 = na[r, first[r]], na[r, second[r]]
            s0, s1 = sa[r, first[r]], sa[r, second[r]]
            pp = np.empty((2 * len(r), 3)); pp[0::2], pp[1::2] = p0, p1
            nn = np.empty((2 * len(r), 3)); nn[0::2], nn[1::2] = n0, n1
            ss = np.empty(2 * len(r), int); ss[0::2], ss[1::2] = s0, s1
            P.append(pp); N.append(nn); S.append(ss)
    if not P:
        return Lines(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, int))
    p, n = np.concatenate(P), np.concatenate(N)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return Lines(p - LINE_PUSH * n, n, np.concatenate(S))


def lines_for(kind, mesh, spacing):
    return square_lines(mesh, spacing) if kind == "square_mesh" else triangle_lines(mesh, spacing)


# ---- colour by a measurement
def nm_per_voxel(spec, ds):
    from .overlays import voxel_size
    v = voxel_size(spec, ds)
    return (v / 10.0) if v else None


def measure_name(cb, names=None):
    """(name, units words) of a measurement, for the key and the methods text; units in nm when the voxel size is
    known (the caller adds "voxels" otherwise)."""
    by = cb["by"]
    if by == "height":
        return "height (Z)", "nm"
    if by == "distance":
        other = (names or {}).get(cb.get("to"), "another structure")
        return f"distance to {other}", "nm"
    if by == "curvature":
        return "mean curvature", "1/nm"
    # 2026-12-24: "diameter" was wrong for long objects (a 3.6 nm thick filament got 138 nm), "volume" for hollow ones
    return ("segmented volume", "nm³") if cb.get("size") == "volume" else ("size", "nm")


def _unit_scale(units, nm):
    if nm is None:
        return 1.0
    return {"nm": nm, "1/nm": 1.0 / nm, "nm³": nm ** 3}.get(units, 1.0)


def values(ds, k, mesh, cb, nm, other_mesh=None):
    """(per-point values of `mesh` in the measurement's units (voxels when nm is None), lo, hi) for structure k."""
    pts = np.asarray(mesh.points, np.float64); by = cb["by"]
    if len(pts) == 0:
        return np.zeros(0, np.float32), 0.0, 1.0
    name, units = measure_name(cb); sc = _unit_scale(units, nm)
    if by == "height":
        v = pts[:, 2] * sc; lo, hi = 0.0, float(ds.shape[0] - 1) * sc
    elif by == "distance":
        within = float(cb.get("within") or 20.0)
        if other_mesh is None or other_mesh.n_points == 0:
            v = np.full(len(pts), within)
        else:
            from scipy.spatial import cKDTree
            d = cKDTree(np.asarray(other_mesh.points)).query(pts, distance_upper_bound=within / sc + 1)[0]
            v = np.minimum(np.where(np.isfinite(d), d * sc, within), within)
        lo, hi = 0.0, within
    elif by == "curvature":
        v = _curvature(mesh) * sc
        lo, hi = (float(x) for x in np.percentile(v, [5, 95])) if len(v) > 10 else (float(v.min()), float(v.max()) + 1e-9)
        if hi - lo < 1e-9:
            hi = lo + 1e-3
    else:
        v, lo, hi = _sizes(ds, k, pts, cb.get("size") == "volume", sc, nm)
    return np.asarray(v, np.float32), float(lo), float(hi)


def _curvature(mesh):
    """Mean curvature of a smoothed copy, averaged over the neighbouring points (the voxel steps are bumpy), each point
    counted by the area around it: small triangles gather where the curvature is high (balls read 13 to 18 % too high)."""
    import scipy.sparse as sp
    sm = mesh.smooth_taubin(n_iter=30, pass_band=0.05) if mesh.n_points > 20 else mesh
    c = np.nan_to_num(np.asarray(sm.curvature("mean"), np.float64))
    tri = faces_of(mesh); n = mesh.n_points
    if len(tri):
        r = np.concatenate([tri[:, 0], tri[:, 1], tri[:, 2], tri[:, 1], tri[:, 2], tri[:, 0]])
        cc = np.concatenate([tri[:, 1], tri[:, 2], tri[:, 0], tri[:, 0], tri[:, 1], tri[:, 2]])
        A = sp.csr_matrix((np.ones(len(r)), (r, cc)), shape=(n, n)); A.data[:] = 1.0
        p = np.asarray(mesh.points, np.float64); area = np.linalg.norm(np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]]), axis=1)
        w = sum(np.bincount(tri[:, j], area, n) for j in range(3)) + 1e-9 * (area.mean() + 1e-12)
        total = A @ w + w
        for _ in range(8):
            c = (A @ (c * w) + c * w) / total
    # our surfaces are wound inwards: VTK's sign says a ball curves the other way; turn it so a ball is positive
    return -c


def object_of_points(ds, k, pts):
    """The object (component id, 0 none) of each surface point: the largest label of the 8 voxels around it."""
    lbl, _, _ = ds.components(k); sl = ds.bbox[k]
    off = np.array([sl[2].start, sl[1].start, sl[0].start], np.float64)
    q = pts - off; base = np.floor(q).astype(int); out = np.zeros(len(pts), np.int64)
    sh = np.array(lbl.shape)[::-1]  # x, y, z sizes
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                c = base + (dx, dy, dz); ok = np.all((c >= 0) & (c < sh), axis=1)
                v = np.zeros(len(pts), np.int64); v[ok] = lbl[c[ok, 2], c[ok, 1], c[ok, 0]]
                out = np.maximum(out, v)
    return out


def object_sizes(ds, k, volume, sc):
    """{object id: size}: its length along its own long axis (diameter: of a round object that is its width), or its voxels
    (volume), in units. (25 Dec 2026: the mean of the two longest sides of its box along X, Y and Z made a filament along X
    half as long as it is, and one of the same length across the corner another size.)"""
    lbl, objs, counts = ds.components(k); out = {}
    for i, o in enumerate(objs, start=1):
        if o is None:
            continue
        if volume:
            out[i] = float(counts[i]) * sc
        else:
            out[i] = _own_length(lbl[o] == i) * sc
    return out


def _own_length(mask, most=200_000):
    """The length (voxels) of an object along its own long axis (the main axis of its voxels)."""
    p = np.argwhere(mask)
    if len(p) < 2:
        return 1.0
    p = (p[::len(p) // most + 1] - p.mean(0)).astype(np.float32)
    t = p @ np.linalg.eigh(np.cov(p.T))[1][:, -1]
    return float(np.ptp(t)) + 1.0


def _sizes(ds, k, pts, volume, sc, nm):
    sizes = object_sizes(ds, k, volume, sc)
    ids = object_of_points(ds, k, pts)
    if not sizes:
        return np.zeros(len(pts)), 0.0, 1.0
    arr = np.zeros(int(max(max(sizes), ids.max() if len(ids) else 0)) + 1)
    for i, v in sizes.items():
        arr[i] = v
    vals = arr[ids]; known = ids > 0
    if known.any() and not known.all():  # (points just outside every object: the nearest known point's value)
        from scipy.spatial import cKDTree
        j = cKDTree(pts[known]).query(pts[~known])[1]; vals[~known] = vals[known][j]
    return vals, float(min(sizes.values())), float(max(sizes.values()))


def transfer(src_pts, vals, dst_pts):
    """Values of the nearest source point (a thinned, cut or object copy of the surface)."""
    from scipy.spatial import cKDTree
    if len(dst_pts) == 0 or len(src_pts) == 0:
        return np.zeros(len(dst_pts), np.float32)
    return np.asarray(vals)[cKDTree(src_pts).query(dst_pts)[1]]


def key_title(cb, struct_name, names, nm):
    name, u = measure_name(cb, names)
    u = u if nm is not None else ("voxels" if u in ("nm",) else "1/voxel" if u == "1/nm" else "voxels³")
    return f"{struct_name}: {name} ({u})"


def methods_words(cb, struct_name, lo, hi, names, nm):
    name, u = measure_name(cb, names)
    if nm is None:
        u = {"nm": "voxels", "1/nm": "1/voxel", "nm³": "voxels³"}[u]
    size = ("the segmented volume of each object (a hollow object: its wall)" if cb.get("size") == "volume" else
            "the size of each object (its length along its own long axis)")
    what = {"size": size, "height": "height", "distance": f"the {name}",
            "curvature": "mean curvature"}[cb["by"]]
    return f"Colours of {struct_name} show {what} ({_num(lo)}–{_num(hi)} {u}, {cb.get('ramp') or 'viridis'} colour ramp)"


def _num(v):
    a = abs(v)
    return f"{v:.0f}" if a >= 10 else f"{v:.1f}" if a >= 1 else f"{v:.2g}"
