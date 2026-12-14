"""Models (PLAN-3.7 Phase 14, R7; design note docs/dev/models.md). No Qt.

A model is a file the user already has: an atomic model (.pdb, .cif / .mmcif, read with gemmi), a density map (.mrc,
.map, .ccp4, .map.gz, read with mrcfile) or a mesh (.obj, .stl, .ply, .vtk, read with PyVista). Its coordinates are in
Å. It is shown as one more structure (source "model:<id>", structure "model:<id>#1"):

- what is drawn is its own surface (`drawn`), made in Å in the model's frame and then placed in the grid
  (`placed`: Å -> voxels, a rotation, a centre in voxels of the grid as shown); never made from the tomogram's voxels;
- what the rest of the code reads is a voxel mask of it on the grid, cropped, with its offset (`voxel_mask`).

Every model has a `field`: a density on a grid in Å whose level set is its surface (atoms: the sum of Gaussians at a
resolution; maps: the map at its contour; meshes: minus the distance to the mesh). The mask samples the field.

A place: {"centre": [x, y, z] voxels of the grid as shown, "rot": quaternion [w, x, y, z] (model axes -> grid axes),
"on": {"structure", "point", "axis"} when it stands on a surface}. A flip mirrors the place and the orientation but
never the model itself (the rotation stays a rotation: M R M), so a protein keeps its hand.
"""
import os
import uuid

import numpy as np

from .common import UserError

ATOM_EXTS = (".pdb", ".ent", ".cif", ".mmcif")
MAP_EXTS = (".map", ".mrc", ".ccp4", ".map.gz", ".mrc.gz", ".ccp4.gz")
MESH_EXTS = (".obj", ".stl", ".ply", ".vtk", ".vtp")
DIALOG_FILTER = "Models (*.pdb *.ent *.cif *.mmcif *.map *.mrc *.ccp4 *.map.gz *.obj *.stl *.ply *.vtk *.vtp)"
DRAW = (("molecular surface", "surface"), ("backbone tube", "tube"), ("atoms as balls", "balls"))
COLOURS = (("one colour", "one"), ("by chain", "chain"))
AXES = ("z", "x", "y")
RESOLUTION = 8.0           # Å: the molecular surface of an atomic model
GRID_STEP = 2.0            # Å: the grid the molecular surface is made on (finer for small resolutions)
MANY_ATOMS = 200_000       # atoms as balls: a warning above this, and every n-th atom drawn
BIG_MAP = 1 << 30          # bytes: a map larger than this is read at half size (every 2nd voxel)
MARKERS = (("a box", "box"), ("the box's edges", "outline"), ("a dot", "dot"), ("nothing", "none"))
# 2026-12-15: what stands for a model in the parts it is left out of (missing = "none": older projects unchanged)
CHAIN_COLOURS = ("#e8893f", "#7fbf5a", "#9b85d8", "#e0c040", "#4fb0c6", "#d8607e", "#a8a8a8", "#5a8fd8")


def kind_of(path):
    p = str(path).lower()
    if p.endswith(ATOM_EXTS):
        return "atoms"
    if p.endswith(MAP_EXTS):
        return "map"
    if p.endswith(MESH_EXTS):
        return "mesh"
    return None


def new_id():
    return uuid.uuid4().hex[:8]


def new_model(path, name=None):
    """A model's settings for spec["models"] (the place is set when it is placed)."""
    k = kind_of(path)
    if k is None:
        raise UserError(f"{os.path.basename(path)} is not a model file TomoReveal can open (PDB, mmCIF, a map or a mesh)")
    return dict(id=new_id(), name=name or os.path.splitext(os.path.basename(str(path)).replace(".gz", ""))[0], path=os.path.abspath(path),
                kind=k, look=dict(draw="surface", resolution=RESOLUTION, colour="one", contour=None), place=None,
                marker="box")


def marker_of(m):
    """What stands for model m where it is left out: one of MARKERS' values ("none" when missing or unknown)."""
    k = (m or {}).get("marker")
    return k if k in {v for _t, v in MARKERS} else "none"


def box_of(points, place):
    """The model's box on the grid, turned with the model: (8 corners (x y z), centre, half sizes along its own axes).
    points = its placed surface (grid voxels); the box's axes are the model's own (place["rot"])."""
    P = np.asarray(points, float); R = rot_of(place)
    c0 = np.asarray((place or {}).get("centre") or P.mean(0), float)
    local = (P - c0) @ R  # (to_grid: grid = local @ R.T + c)
    lo, hi = local.min(0), local.max(0); mid = (lo + hi) / 2; half = (hi - lo) / 2
    signs = np.array([[x, y, z] for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)], float)
    corners = (mid + signs * half) @ R.T + c0
    return corners, mid @ R.T + c0, half


def key_of(m):
    return f"model:{m['id']}#1"


def models_of(spec):
    return [m for m in (spec.get("models") or []) if isinstance(m, dict) and m.get("id")]


def find(spec, mid):
    return next((m for m in models_of(spec) if m["id"] == mid), None)


# ---- reading

class ModelFile:
    """What a model file holds, in Å: atoms (n, 3) with chain numbers, Cα of each chain; or a map; or a mesh."""

    def __init__(self, path, kind):
        self.path, self.kind = path, kind
        self.atoms = self.chain = self.ca = None; self.chains = []; self.backbone = []; self.file_ss = {}
        self.map = None  # (array z, y, x, origin xyz Å, step Å per voxel xyz)
        self.mesh = None
        self.note = ""

    def summary(self):
        if self.kind == "atoms":
            n = len(self.chains)
            return f"atomic model · {n} chain{'s' if n != 1 else ''} · {len(self.atoms):,} atoms"
        if self.kind == "map":
            a, _o, st = self.map
            return f"density map · {a.shape[2]} × {a.shape[1]} × {a.shape[0]} · {st[0]:.3g} Å" + (f" · {self.note}" if self.note else "")
        return f"mesh · {self.mesh.n_cells:,} triangles"

    def centre(self):
        """The middle of the model (Å): of its atoms, of the map's box, of the mesh."""
        if self.kind == "atoms":
            return (self.atoms.min(0) + self.atoms.max(0)) / 2
        if self.kind == "map":
            a, o, st = self.map
            return np.asarray(o) + (np.array(a.shape[::-1]) - 1) * np.asarray(st) / 2
        b = self.mesh.bounds
        return np.array([(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2])


_FILES = {}


def read(path):
    """The model file (cached by path, size and time)."""
    try:
        st = os.stat(path)
    except OSError:
        raise UserError(f"the model file {path} can't be found") from None
    key = (os.path.abspath(path), st.st_size, st.st_mtime)
    if key in _FILES:
        return _FILES[key]
    kind = kind_of(path)
    mf = ModelFile(path, kind)
    try:
        if kind == "atoms":
            _read_atoms(mf)
        elif kind == "map":
            _read_map(mf)
        elif kind == "mesh":
            _read_mesh(mf)
        else:
            raise UserError(f"{os.path.basename(path)} is not a model file TomoReveal can open")
    except UserError:
        raise
    except Exception as e:  # noqa: BLE001 (any reader error is the file's)
        print(f"  note: {os.path.basename(path)}: {type(e).__name__}: {e}")  # (the details, for a bug report)
        raise UserError(f"{os.path.basename(path)} could not be read as a model: it may be damaged, or in a form "
                        "TomoReveal doesn't know.") from None
    if len(_FILES) > 8:
        _FILES.clear()
    _FILES[key] = mf
    return mf


def _read_atoms(mf):
    try:
        import gemmi
    except ImportError:
        raise UserError("reading PDB and mmCIF files needs the package gemmi: run "
                        "'conda install -n tomoreveal -c conda-forge gemmi'") from None
    s = gemmi.read_structure(mf.path); s.setup_entities(); s.remove_hydrogens(); s.remove_ligands_and_waters()
    if len(s) == 0:
        raise UserError(f"{os.path.basename(mf.path)} has no atoms")
    model = s[0]; xyz, ch, ca, names, backbone = [], [], [], [], []
    for i, chain in enumerate(model):
        pts, cas, oxs, nums = [], [], [], []
        for res in chain:
            o = None; here = None
            for at in res:
                pts.append((at.pos.x, at.pos.y, at.pos.z))
                if at.name == "CA" or (at.name == "P" and len(res.name) <= 2):  # proteins: Cα; nucleic acids: P
                    here = (at.pos.x, at.pos.y, at.pos.z)
                elif at.name in ("O", "OP1"):  # (2026-12-13: the carbonyl O turns a cartoon's ribbon)
                    o = (at.pos.x, at.pos.y, at.pos.z)
            if here is not None:
                cas.append(here); oxs.append(o if o is not None else (np.nan,) * 3); nums.append(res.seqid.num)
        if pts:
            xyz += pts; ch += [len(names)] * len(pts); ca.append(np.array(cas, float).reshape(-1, 3)); names.append(chain.name)
            backbone.append(dict(ox=np.array(oxs, float).reshape(-1, 3), num=np.array(nums, int), ss=None))
    if not xyz:
        raise UserError(f"{os.path.basename(mf.path)} has no atoms (after leaving out water and ligands)")
    mf.atoms = np.array(xyz, float); mf.chain = np.array(ch, np.int32); mf.ca = ca; mf.chains = names
    mf.backbone = backbone; mf.file_ss = _file_ss(s, names)


def _file_ss(s, names):
    """{chain name: [(first, last, "H" | "E")]} from the file's HELIX / SHEET records (2026-12-13; may be empty)."""
    out = {n: [] for n in names}
    try:
        for h in s.helices:
            c = h.start.chain_name
            if c in out:
                out[c].append((h.start.res_id.seqid.num, h.end.res_id.seqid.num, "H"))
        for sh in s.sheets:
            for st in sh.strands:
                c = st.start.chain_name
                if c in out:
                    out[c].append((st.start.res_id.seqid.num, st.end.res_id.seqid.num, "E"))
    except Exception:  # noqa: BLE001 (records gemmi could not read: worked out from the backbone instead)
        return {n: [] for n in names}
    return out


def _read_map(mf):
    import mrcfile
    size = os.path.getsize(mf.path); half = size > BIG_MAP and not mf.path.lower().endswith(".gz")
    with mrcfile.open(mf.path, permissive=True) as f:  # (mrcfile opens .gz files too)
        a = f.data
        if a is None or a.ndim != 3:
            raise UserError(f"{os.path.basename(mf.path)} is not a 3D map")
        vs = f.voxel_size; st = np.array([float(vs.x), float(vs.y), float(vs.z)])
        if not np.all(st > 0):
            st = np.ones(3)
        h = f.header; o = np.array([float(h.origin.x), float(h.origin.y), float(h.origin.z)])
        if not np.any(o):  # older maps: the start index times the voxel size
            o = np.array([float(h.nxstart), float(h.nystart), float(h.nzstart)]) * st
        if half:
            a = a[::2, ::2, ::2]; st = st * 2; mf.note = "read at half size (a large map)"
        mf.map = (np.asarray(a, np.float32), o, st)


def _read_mesh(mf):
    import pyvista as pv
    m = pv.read(mf.path)
    if not isinstance(m, pv.PolyData):
        m = m.extract_surface()
    m = m.triangulate().clean()
    if m.n_cells == 0:
        raise UserError(f"{os.path.basename(mf.path)} has no surface")
    mf.mesh = m


# ---- the field and what is drawn (in Å, the model's frame)

def default_contour(mf):
    """A map's starting contour: the level above which about 4 % of the box lies (most maps' molecules)."""
    a = mf.map[0]; sub = a[::max(1, a.shape[0] // 64), ::max(1, a.shape[1] // 64), ::max(1, a.shape[2] // 64)]
    return float(np.percentile(sub, 96))


_FIELDS = {}


def field(mf, look=None):
    """(grid z, y, x float32, origin xyz Å, step Å, level): the model is where grid >= level."""
    look = look or {}
    if mf.kind == "atoms":
        res = float(look.get("resolution") or RESOLUTION); key = (id(mf), "atoms", res)
    elif mf.kind == "map":
        key = (id(mf), "map", look.get("contour"))
    else:
        key = (id(mf), "mesh")
    if key in _FIELDS and _FIELDS[key][0] is mf:
        return _FIELDS[key][1]
    from scipy import ndimage
    if mf.kind == "atoms":
        step = min(GRID_STEP, res / 3.0); pad = 3 * res
        lo = mf.atoms.min(0) - pad; n = np.ceil((mf.atoms.max(0) + pad - lo) / step).astype(int) + 1
        g = np.zeros(n[::-1], np.float32); ij = np.rint((mf.atoms - lo) / step).astype(int)
        np.add.at(g, (ij[:, 2], ij[:, 1], ij[:, 0]), 1.0)
        g = ndimage.gaussian_filter(g, res / 2.6 / step)  # (a Gaussian whose width matches the resolution)
        level = 0.3 * float(np.median(g[ij[:, 2], ij[:, 1], ij[:, 0]]))  # (also the inside of sparse parts)
        out = (g, lo, np.full(3, step), level)
    elif mf.kind == "map":
        a, o, st = mf.map
        lvl = look.get("contour"); lvl = default_contour(mf) if lvl is None else float(lvl)
        out = (a, np.asarray(o, float), np.asarray(st, float), lvl)
    else:
        import pyvista as pv
        b = np.array(mf.mesh.bounds).reshape(3, 2); ext = b[:, 1] - b[:, 0]; step = max(ext.max() / 96.0, 1e-6)
        lo = b[:, 0] - 2 * step; n = np.ceil((ext + 4 * step) / step).astype(int) + 1
        img = pv.ImageData(dimensions=tuple(n), spacing=(step,) * 3, origin=tuple(lo))
        d = img.compute_implicit_distance(mf.mesh)["implicit_distance"]
        out = (-np.asarray(d, np.float32).reshape(n[::-1]), lo, np.full(3, step), 0.0)
    if len(_FIELDS) > 12:
        _FIELDS.clear()
    _FIELDS[key] = (mf, out)
    return out


def _contour(g, lo, step, level):
    import pyvista as pv
    img = pv.ImageData(dimensions=g.shape[::-1], spacing=tuple(float(s) for s in step), origin=tuple(float(v) for v in lo))
    img.point_data["d"] = np.ascontiguousarray(g, np.float32).ravel(order="C")
    m = img.contour([float(level)], scalars="d")
    if m.n_points == 0:
        return None
    return m.smooth_taubin(n_iter=15, pass_band=0.1)


def drawn(mf, look=None):
    """What is drawn, in Å in the model's frame (a PolyData with point data "chain" for atomic models)."""
    import pyvista as pv
    look = look or {}; how = look.get("draw", "surface") if mf.kind == "atoms" else "surface"
    if mf.kind == "mesh":
        return mf.mesh.copy()
    if how == "tube":
        parts = []
        for i, ca in enumerate(mf.ca):
            if len(ca) < 2:
                continue
            t = pv.Spline(ca, max(4, 3 * len(ca))).tube(radius=2.0, n_sides=10)
            t.point_data["chain"] = np.full(t.n_points, i, np.int32); parts.append(t)
        if not parts:
            raise UserError("this model has no backbone (Cα atoms) to draw as a tube; try the molecular surface")
        return pv.merge(parts).triangulate()
    if how == "balls":
        every = max(1, int(np.ceil(len(mf.atoms) / MANY_ATOMS)))
        pts = pv.PolyData(mf.atoms[::every]); pts.point_data["chain"] = mf.chain[::every]
        ball = pv.Sphere(radius=1.6, theta_resolution=8, phi_resolution=6)
        g = pts.glyph(geom=ball, scale=False, orient=False)
        g.point_data["chain"] = np.repeat(mf.chain[::every], ball.n_points).astype(np.int32)
        return g.triangulate()
    g, lo, step, level = field(mf, look)
    m = _contour(g, lo, step, level)
    if m is None:
        raise UserError("nothing is left at this contour level; choose a lower one")
    if mf.kind == "atoms":
        from scipy.spatial import cKDTree
        _, j = cKDTree(mf.atoms).query(np.asarray(m.points))
        m.point_data["chain"] = mf.chain[j].astype(np.int32)
    return m


def chain_colours(mesh, n_chains):
    """Per-point RGB (uint8) of a drawn model coloured by chain."""
    from .common import hex2rgb
    pal = np.array([hex2rgb(c) for c in CHAIN_COLOURS]) * 255
    ch = np.asarray(mesh.point_data["chain"]) if "chain" in mesh.point_data else np.zeros(mesh.n_points, int)
    return pal[ch % len(pal)].astype(np.uint8)


# ---- placing (grid voxels, x y z)

def rot_of(place):
    from . import orient
    q = (place or {}).get("rot")
    return orient.matrix(q) if q is not None else np.eye(3)


def to_grid(points, mf, place, vox):
    """Model points (Å) -> grid (voxels, x y z)."""
    R = rot_of(place); c = np.asarray((place or {}).get("centre") or (0, 0, 0), float)
    return (np.asarray(points, float) - mf.centre()) @ R.T / float(vox) + c


def from_grid(points, mf, place, vox):
    R = rot_of(place); c = np.asarray((place or {}).get("centre") or (0, 0, 0), float)
    return (np.asarray(points, float) - c) * float(vox) @ R + mf.centre()


_REF_SIGN = []


def _winding(m):
    """The sign of a closed mesh's signed volume (how its faces are wound)."""
    f = m.faces.reshape(-1, 4)[:, 1:]; p = np.asarray(m.points, float)
    return float(np.sign(np.einsum("ij,ij->i", p[f[:, 0]], np.cross(p[f[:, 1]], p[f[:, 2]])).sum()))


def ref_winding():
    """How TomoReveal's structure surfaces are wound (made once from a small sphere)."""
    if not _REF_SIGN:
        from .volumes import surface
        z, y, x = np.mgrid[:12, :12, :12]; ball = ((x - 5.5) ** 2 + (y - 5.5) ** 2 + (z - 5.5) ** 2) < 16
        _REF_SIGN.append(_winding(surface(ball, (0, 0, 0), 0, 1, 0, (12, 12, 12))))
    return _REF_SIGN[0]


def placed(mesh, mf, place, vox, colour=None):
    """The drawn mesh in the grid: wound and with normals as TomoReveal's surfaces; "model_rgb" when coloured by chain."""
    m = mesh.copy(); m.points = to_grid(m.points, mf, place, vox).astype(np.float32)
    m = m.triangulate()
    if m.n_cells and _winding(m) != ref_winding():
        m = m.flip_faces() if hasattr(m, "flip_faces") else m.flip_normals()
    if colour == "chain":
        m.point_data["model_rgb"] = chain_colours(m, 0)
    return m.compute_normals(auto_orient_normals=False, consistent_normals=False, split_vertices=False)


def voxel_mask(mf, look, place, vox, shape):
    """(cropped bool mask z, y, x; offset z, y, x) of the model on the grid; (None, None) when it is outside."""
    from scipy import ndimage
    g, lo, step, level = field(mf, look)
    corners = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], float)
    ext = lo + corners * (np.array(g.shape[::-1]) - 1) * step
    gp = to_grid(ext, mf, place, vox)
    a = np.maximum(np.floor(gp.min(0)).astype(int), 0); b = np.minimum(np.ceil(gp.max(0)).astype(int) + 1, np.array(shape[::-1]))
    if np.any(b <= a):
        return None, None
    need = float(np.prod((b - a).astype(float))) * 8 * 8  # (points as float64 x y z, the field value, the mask: about 8 x 8 bytes)
    from .dragonfly import free_memory
    free = free_memory()
    if free is not None and need > 0.6 * free:  # review 2026-12-09: no check, many GB for a big model on a fine grid
        raise UserError(f"The model covers {int(np.prod(b - a)):,} voxels of the tomogram, too many to place with the "
                        f"memory free now ({free / 1e9:.1f} GB). Use the Data step's Size: half, or a smaller model.")
    xs, ys, zs = (np.arange(a[i], b[i]) for i in range(3))
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    pts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1).astype(float)
    mp = (from_grid(pts, mf, place, vox) - lo) / step  # (fractional grid index, x y z)
    val = ndimage.map_coordinates(g, [mp[:, 2], mp[:, 1], mp[:, 0]], order=1, mode="constant", cval=float(np.min(g)))
    m = (val >= level).reshape(Z.shape)
    if not m.any():
        return None, None
    sl = ndimage.find_objects(m.astype(np.uint8))[0]
    return np.ascontiguousarray(m[sl]), (int(a[2] + sl[0].start), int(a[1] + sl[1].start), int(a[0] + sl[2].start))


def axis_vector(axis):
    if isinstance(axis, (list, tuple)) and len(axis) == 3:
        v = np.asarray(axis, float)
    else:
        v = {"x": [1.0, 0, 0], "y": [0, 1.0, 0]}.get(axis, [0, 0, 1.0])
    return np.asarray(v, float) / (np.linalg.norm(v) or 1.0)


def _turning(a, b):
    """The rotation matrix turning unit vector a onto b."""
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b); v = np.cross(a, b); s = np.linalg.norm(v); c = float(a @ b)
    if s < 1e-9:
        if c > 0:
            return np.eye(3)
        p = np.cross(a, [1.0, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1.0, 0]); p /= np.linalg.norm(p)
        return 2 * np.outer(p, p) - np.eye(3)  # a half turn about an axis square to a
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / s ** 2)


def stand_on(mf, look, point, normal, vox, axis="z", spin=0.0, structure=None):
    """A place where the model's axis points along normal (outwards) and its lowest part touches point (grid voxels)."""
    from . import orient
    n = np.asarray(normal, float); n = n / (np.linalg.norm(n) or 1.0); ax = axis_vector(axis)
    R = _turning(ax, n)
    if spin:
        R = orient.rotation(n, float(spin)) @ R
    g, lo, step, level = field(mf, look)
    inside = np.argwhere(g >= level)  # (z, y, x indices)
    pts = lo + inside[:, ::-1] * step - mf.centre() if len(inside) else np.zeros((1, 3))
    below = float(-(pts @ ax).min()) if len(pts) else 0.0  # Å from the middle to the lowest part along the axis
    centre = np.asarray(point, float) + n * below / float(vox)
    return dict(centre=[round(float(v), 3) for v in centre], rot=[round(float(v), 6) for v in orient.from_matrix(R)],
                on=dict(structure=structure, point=[round(float(v), 3) for v in point], axis=axis, spin=float(spin)))


def long_axis(mf, look=None):
    """The model's longest direction (unit vector in its own frame, Å): the main axis of the points inside its surface."""
    g, lo, step, level = field(mf, look)
    inside = np.argwhere(g >= level)
    if len(inside) < 3:
        return np.array([0.0, 0.0, 1.0]), 0.0
    pts = lo + inside[:, ::-1] * step - mf.centre()
    w, v = np.linalg.eigh(np.cov(pts.T)); ax = v[:, int(np.argmax(w))]
    ext = float((pts @ ax).max() - (pts @ ax).min())
    return ax / np.linalg.norm(ax), ext


def filament_at(mesh, point, reach):
    """(middle, direction) of a filament-like structure near point (voxels): the mean and main direction of its surface
    points within `reach` voxels. None when too few points are there."""
    p = np.asarray(mesh.points, float); P = np.asarray(point, float)
    near = p[np.linalg.norm(p - P, axis=1) < reach]
    if len(near) < 8:
        return None
    c = near.mean(0); w, v = np.linalg.eigh(np.cov((near - c).T)); d = v[:, int(np.argmax(w))]
    if w.max() < 2.0 * max(1e-9, np.sort(w)[-2]):
        return None  # (no clear direction: not a filament here)
    d = d / np.linalg.norm(d)
    return c + ((P - c) @ d) * d, d  # (on the filament's middle line, level with the click)


def filament_near(mesh, point, length):
    """filament_at with the reach a model `length` voxels long asks for, then wider ones; None when none works."""
    for reach in (max(8.0, min(60.0, 0.6 * float(length))), 15.0, 30.0):
        got = filament_at(mesh, point, reach)
        if got is not None:
            return got
    return None


def lie_along(mf, look, mesh, point, vox, structure=None):
    """2026-12-13: a place where the model lies along a filament: its middle on the filament's middle line near point,
    its longest direction along the filament. Raises UserError when the structure has no clear direction there."""
    from . import orient
    ax, ext = long_axis(mf, look); got = filament_near(mesh, point, ext / max(1e-6, float(vox)))
    if got is None:
        raise UserError("That structure has no clear direction there. Click a filament, or Shift-click to put the model "
                        "at a spot.")
    c, d = got; R = _turning(ax, d)
    out = dict(centre=[round(float(v), 3) for v in c], rot=[round(float(v), 6) for v in orient.from_matrix(R)])
    if structure is not None:
        out["along"] = structure  # (the filament it lies along: what a zoom-in turns into it)
    return out


def put_at(point, place=None):
    """The model's middle at this point (the rotation kept)."""
    out = dict(place or {}); out["centre"] = [round(float(v), 3) for v in point]; out.pop("on", None); out.pop("along", None)
    out.setdefault("rot", [1.0, 0.0, 0.0, 0.0])
    return out


def normal_at(mesh, point, r=3.0):
    """The outward normal of a structure's surface near point (TomoReveal's surfaces are wound inwards: their normals
    point in, so the outward one is minus their average within r voxels)."""
    p = np.asarray(mesh.points, float); n = np.asarray(mesh.point_data["Normals"], float) if "Normals" in mesh.point_data \
        else np.asarray(mesh.compute_normals(consistent_normals=False, split_vertices=False).point_data["Normals"], float)
    d = np.linalg.norm(p - np.asarray(point, float), axis=1); near = d < r
    if not near.any():
        near = d <= d.min() + 1e-6
    v = -n[near].mean(0)
    return v / (np.linalg.norm(v) or 1.0)


def flip_place(place, axes, shape):
    """A flip of the shown grid (axes in "x", "y", "z"; shape z, y, x): the place mirrored, the model turned (M R M)."""
    if not place or not axes:
        return place
    from . import orient
    out = dict(place); out.pop("fit", None)  # (2026-12-14: the fit's other choices are in the old grid)
    dims = {"x": 0, "y": 1, "z": 2}; size = {"x": shape[2], "y": shape[1], "z": shape[0]}
    M = np.eye(3)
    for a in axes:
        M[dims[a], dims[a]] = -1.0
    def mirror(p):
        p = list(map(float, p))
        for a in axes:
            p[dims[a]] = size[a] - 1 - p[dims[a]]
        return [round(v, 3) for v in p]
    if out.get("centre") is not None:
        out["centre"] = mirror(out["centre"])
    if out.get("rot") is not None:
        out["rot"] = [round(float(v), 6) for v in orient.from_matrix(M @ orient.matrix(out["rot"]) @ M)]
    if isinstance(out.get("on"), dict) and out["on"].get("point") is not None:
        out["on"] = dict(out["on"], point=mirror(out["on"]["point"]))
    return out


def bin_place(place, r):
    """Open smaller: positions times r (r = old bin / new bin)."""
    return rescale_place(place, lambda p: [float(v) * r for v in p])


def rescale_place(place, to_point):
    """A model's place with its points moved (parts.rescale_spec)."""
    if not place:
        return place
    out = dict(place); out.pop("fit", None)  # (2026-12-14: the fit's other choices are in the old grid)
    if out.get("centre") is not None:
        out["centre"] = [round(float(v), 3) for v in to_point(out["centre"])]
    if isinstance(out.get("on"), dict) and out["on"].get("point") is not None:
        out["on"] = dict(out["on"], point=[round(float(v), 3) for v in to_point(out["on"]["point"])])
    return out
