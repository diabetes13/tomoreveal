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

from .common import UserError, check_room, free_memory

ATOM_EXTS = (".pdb", ".ent", ".cif", ".mmcif")
MAP_EXTS = (".map", ".mrc", ".ccp4", ".map.gz", ".mrc.gz", ".ccp4.gz")
MESH_EXTS = (".obj", ".stl", ".ply", ".vtk", ".vtp", ".glb", ".gltf")
GLTF_EXTS = (".glb", ".gltf")  # 2026-12-15: a scene saved from ChimeraX ("save name.glb"), in Å
DIALOG_FILTER = ("Models (*.pdb *.ent *.cif *.mmcif *.map *.mrc *.ccp4 *.map.gz *.glb *.gltf *.obj *.stl *.ply *.vtk "
                 "*.vtp)")
DRAW = (("molecular surface", "surface"), ("backbone tube", "tube"), ("atoms as balls", "balls"))
COLOURS = (("one colour", "one"), ("by chain", "chain"), ("by polymer", "polymer"), ("rainbow, start to end", "rainbow"),
           ("by element", "element"), ("by B-factor", "bfactor"), ("by hydrophobicity", "hydrophobic"))
DRAWN_ONLY = ("close", "close_at", "chain_names", "legend_chains", "chain_draw", "sticks_for")  # look keys that change no surface of the model
OTHERS = (("greyed", "grey"), ("hidden", "hide"))  # 2026-12-15: chains not highlighted
OTHER_GREY = 0.85          # how far the chains not highlighted go towards grey
ELEMENT_COLOURS = {"C": "#909090", "N": "#3050f8", "O": "#ff0d0d", "S": "#e6c830", "P": "#ff8000", "SE": "#ffa100"}
ELEMENT_OTHER = "#ff69b4"
KYTE_DOOLITTLE = {"ILE": 4.5, "VAL": 4.2, "LEU": 3.8, "PHE": 2.8, "CYS": 2.5, "MET": 1.9, "ALA": 1.8, "GLY": -0.4,
                  "THR": -0.7, "SER": -0.8, "TRP": -0.9, "TYR": -1.3, "PRO": -1.6, "HIS": -3.2, "GLU": -3.5, "GLN": -3.5,
                  "ASP": -3.5, "ASN": -3.5, "LYS": -3.9, "ARG": -4.5}
RESOLUTION = 8.0           # Å: the molecular surface of an atomic model (models made before 2026-12-18)
NEW_RESOLUTION = 2.0       # Å: new models (2026-12-18, the user); from afar the surface is made only as fine as the
#                            picture can show (far_resolution), and at 2 Å only where it is seen close up (model_detail.tiles)
FAR_CELLS = 160            # the surface from afar: at most about this many grid steps along the model's longest side
MOST_CELLS = 600_000_000  # grid cells of that surface at most (2.4 GB): a larger model is made on a coarser grid
GRID_STEP = 2.0            # Å: the grid the molecular surface is made on (finer for small resolutions)
MANY_ATOMS = 200_000       # atoms as balls: a warning above this, and every n-th atom drawn
BIG_MAP = 1 << 30          # bytes: a map larger than this is read at half size (every 2nd voxel)
MARKERS = (("a box", "box"), ("the box's edges", "outline"), ("a dot", "dot"), ("nothing", "none"))
# 2026-12-15: what stands for a model in the parts it is left out of (missing = "none": older projects unchanged)
MESH_COLOURS = (("as in the file", "file"), ("one colour", "one"), ("by piece", "chain"))  # a mesh's pieces
CHIMERAX_SAVES = (  # 2026-12-15: the commands the From ChimeraX… card copies (title, command, tooltip)
    ("As it looks now (maps, regions, surfaces):", "save ~/Desktop/{name}.glb center false",
     "Saves what is shown, with its colours and names, in Å and in the file's own coordinates"),
    ("A structure as a cartoon (lighter than atoms):", "hide atoms; cartoon; save ~/Desktop/{name}.glb center false",
     "Shows the structure as ribbons, then saves it: much lighter than every atom as a ball"),
    ("A structure as a surface:", "hide atoms; surface resolution 8; save ~/Desktop/{name}.glb center false",
     "A molecular surface at 8 Å (domains show), then saves it"))
HEAVY_ATOMS = 2_000_000     # a .glb with more triangles of atom balls gets a note: save a cartoon or a surface
FAR_TRIANGLES = 1_500_000   # a mesh with more is drawn from a lighter copy away from its close-up
FIELD_TRIANGLES = 150_000   # ... and its voxel mask is made from an even lighter one
SAME_SIZE = 0.05            # two models whose lengths differ by less than this share are the same size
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
    colour = "file" if str(path).lower().endswith(GLTF_EXTS) else "one"
    return dict(id=new_id(), name=name or os.path.splitext(os.path.basename(str(path)).replace(".gz", ""))[0], path=os.path.abspath(path),
                kind=k, look=dict(draw="surface", resolution=NEW_RESOLUTION, colour=colour, contour=None), place=None,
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


def grid_limits(shape):
    """(lo, hi) of the volume in grid voxels (x y z): where a model's box must stay (2026-12-16, the user). To the outer
    voxels' own edges (2026-12-24: from middle to middle, a structure that fills the volume did not fit into it)."""
    return np.full(3, -0.5), np.array(shape[::-1], float) - 0.5


def local_box(points, place):
    """(lo, hi) of the model's box in its own axes at its real size (place["rot"], no scale), from its placed surface."""
    P = np.asarray(points, float); R = rot_of(place); c0 = np.asarray((place or {}).get("centre") or P.mean(0), float)
    local = (P - c0) @ R / scale_of(place)
    return local.min(0), local.max(0)


def corners_at(place, lo, hi):
    """The 8 corners (grid, x y z) of a local box (local_box) for a place."""
    R = rot_of(place); c = np.asarray((place or {}).get("centre") or (0, 0, 0), float)
    signs = np.array([[x, y, z] for z in (0, 1) for y in (0, 1) for x in (0, 1)], float)
    return (lo + signs * (hi - lo)) * scale_of(place) @ R.T + c


def shift_inside(corners, shape):
    """The shift (x y z) that brings a box inside the volume, as little as it can; a box larger than the volume along
    an axis is centred on it there (kept_inside makes it smaller first)."""
    C = np.asarray(corners, float); glo, ghi = grid_limits(shape); lo, hi = C.min(0), C.max(0)
    d = np.zeros(3)
    for i in range(3):
        if hi[i] - lo[i] > ghi[i] - glo[i]:
            d[i] = (glo[i] + ghi[i]) / 2 - (lo[i] + hi[i]) / 2
        elif lo[i] < glo[i]:
            d[i] = glo[i] - lo[i]
        elif hi[i] > ghi[i]:
            d[i] = ghi[i] - hi[i]
    return d


def kept_inside(place, lo, hi, shape):
    """place moved (and, when bigger than the volume, made smaller) so that the model's box lies inside the volume.
    The same dict when it already does."""
    C = corners_at(place, lo, hi); size = C.max(0) - C.min(0); glo, ghi = grid_limits(shape)
    out = dict(place); k = float(np.min(np.where(size > 1e-9, (ghi - glo) / np.maximum(size, 1e-9), np.inf)))
    if k < 0.9999:
        out["scale"] = round(max(SCALE_MIN, scale_of(place) * k * 0.999), 4); C = corners_at(out, lo, hi)
    d = shift_inside(C, shape)
    if not np.any(np.abs(d) > 2e-3) and k >= 0.9999:  # (the centre is kept to 0.001: else it was a hair outside for ever)
        return place
    out["centre"] = [round(float(v), 3) for v in np.asarray(out.get("centre") or (0, 0, 0), float) + d]
    return out


def leader_of(models, m):
    """The model whose place m takes (m["follow"] = its id), or None: missing, itself, or one that follows another."""
    f = (m or {}).get("follow")
    lead = next((x for x in models or [] if isinstance(x, dict) and x.get("id") == f), None) if f else None
    return lead if lead is not None and lead is not m and lead.get("id") != m.get("id") and not lead.get("follow") else None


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
        self.element = self.bfac = self.resname = self.resfrac = self.resnum = None; self.entity = []  # 2026-12-15: per atom; per chain
        self._tree = None
        self.pieces = []  # 2026-12-15: a .glb's pieces: [{"colour": "#rrggbb", "points": n, "block": i}] (mf.chains = "1".."n")
        self._far = self._light = None; self.drawings = set()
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
        n = len(self.pieces)
        return f"mesh · {self.mesh.n_cells:,} triangles" + (f" · {n} piece{'s' if n != 1 else ''}" if n else "")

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
    els, bfs, rns, fracs, seqs, rnum = [], [], [], [], [], []
    for i, chain in enumerate(model):
        pts, cas, oxs, nums = [], [], [], []
        nres = max(1, len(chain) - 1)
        for r, res in enumerate(chain):
            o = None; here = None
            for at in res:
                pts.append((at.pos.x, at.pos.y, at.pos.z))
                els.append(at.element.name.upper()); bfs.append(at.b_iso); rns.append(res.name); fracs.append(r / nres)
                rnum.append(res.seqid.num)
                if at.name == "CA" or (at.name == "P" and len(res.name) <= 2):  # proteins: Cα; nucleic acids: P
                    here = (at.pos.x, at.pos.y, at.pos.z)
                elif at.name in ("O", "OP1"):  # (2026-12-13: the carbonyl O turns a cartoon's ribbon)
                    o = (at.pos.x, at.pos.y, at.pos.z)
            if here is not None:
                cas.append(here); oxs.append(o if o is not None else (np.nan,) * 3); nums.append(res.seqid.num)
        if pts:
            seqs.append(tuple((res.seqid.num, res.seqid.icode, res.name) for res in chain))
            xyz += pts; ch += [len(names)] * len(pts); ca.append(np.array(cas, float).reshape(-1, 3)); names.append(chain.name)
            backbone.append(dict(ox=np.array(oxs, float).reshape(-1, 3), num=np.array(nums, int), ss=None))
    if not xyz:
        raise UserError(f"{os.path.basename(mf.path)} has no atoms (after leaving out water and ligands)")
    mf.atoms = np.array(xyz, float); mf.chain = np.array(ch, np.int32); mf.ca = ca; mf.chains = names
    mf.backbone = backbone; mf.file_ss = _file_ss(s, names)
    n = len(xyz); keep = len(els) == n  # (atoms of chains with no atoms left are none)
    mf.element = np.array(els if keep else ["C"] * n); mf.bfac = np.array(bfs if keep else [0.0] * n, np.float32)
    mf.resname = np.array(rns if keep else ["UNK"] * n); mf.resfrac = np.array(fracs if keep else [0.0] * n, np.float32)
    mf.resnum = np.array(rnum if keep else [0] * n, np.int32)  # (2026-12-16: side chains and residue labels)
    mf.entity = same_proteins(seqs)


SAME_PROTEIN = 0.95  # chains are the same protein when this share of the residues they both have is the same ...
SAME_LEAST = 0.5     # ... and they have at least this share of the shorter one in common


def same_proteins(seqs):
    """The number of the polymer of each chain, from its residues [(number, insertion code, name)]. Copies of one
    protein count as one also when some residues could not be built in a copy (25 Dec 2026: FlaA in the user's flagellum
    had four colours "by polymer", because its ends differ from place to place)."""
    kinds, seen, out = [], {}, []
    for q in seqs:
        if q not in seen:
            mine = {(n, i): name for n, i, name in q}; at = None
            for j, k in enumerate(kinds):
                both = [r for r in mine if r in k]
                if len(both) >= max(1.0, SAME_LEAST * min(len(mine), len(k))) and sum(mine[r] == k[r] for r in both) >= SAME_PROTEIN * len(both):
                    at = j; k.update({r: v for r, v in mine.items() if r not in k}); break
            if at is None:
                at = len(kinds); kinds.append(dict(mine))
            seen[q] = at
        out.append(seen[q])
    return out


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


def _unpacked(path):
    """Bytes of the volume in a compressed .mrc, from its header; None when that can't be read."""
    import gzip
    try:
        with gzip.open(path, "rb") as f:
            h = f.read(1024)
        n = np.frombuffer(h[:16], "<i4"); n = n if 0 <= n[3] <= 200 else np.frombuffer(h[:16], ">i4")
        each = {0: 1, 1: 2, 2: 4, 3: 4, 4: 8, 6: 2, 12: 2, 101: 1}.get(int(n[3]), 4)
        return int(n[0]) * int(n[1]) * int(n[2]) * each if (n[:3] > 0).all() else None
    except (OSError, EOFError, ValueError, IndexError):
        return None


def _read_map(mf):
    import mrcfile
    from .volumes import mrc_order, mrc_sizes, mrc_voxels
    size = os.path.getsize(mf.path)
    if mf.path.lower().endswith(".gz"):  # (25 Dec 2026: 39 MB can unpack to 9 GB)
        size = _unpacked(mf.path) or size
    check_room(os.path.basename(mf.path), size, free=free_memory()); half = size > BIG_MAP and not mf.path.lower().endswith(".gz")
    with mrcfile.open(mf.path, permissive=True) as f:  # (mrcfile opens .gz files too)
        a = mrc_voxels(f)  # (z, y, x) in any axis order: read as stored, a map could come out as its mirror image
        if a is None or a.ndim != 3:
            raise UserError(f"{os.path.basename(mf.path)} is not a 3D map")
        st = np.array(mrc_sizes(f))
        if not np.all(st > 0):
            st = np.ones(3)
        h = f.header; o = np.array([float(h.origin.x), float(h.origin.y), float(h.origin.z)])
        if not np.any(o):  # older maps: the start index times the voxel size
            first = dict(zip(mrc_order(f), (h.nxstart, h.nystart, h.nzstart)))  # (of the columns, rows and sections)
            o = np.array([float(first[ax]) for ax in (1, 2, 3)]) * st
        if half:
            a = a[::2, ::2, ::2]; st = st * 2; mf.note = "read at half size (a large map)"
        mf.map = (np.asarray(a, np.float32), o, st)


GLTF_TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
GLTF_SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def srgb(lin):
    """glTF colours are linear light: to the sRGB values a screen shows (0..1), as ChimeraX does when it reads them."""
    lin = np.clip(np.asarray(lin, np.float64), 0.0, 1.0)
    return np.where(lin > 0.0031308, 1.055 * lin ** (1 / 2.4) - 0.055, lin * 12.92)


def _gltf_parts(path):
    """(json, binary buffers) of a .glb or .gltf file (its .bin files next to it, or data: URIs)."""
    import base64
    import json
    import struct
    raw = open(path, "rb").read()
    if raw[:4] == b"glTF":
        js, bufs, at = None, [], 12
        while at + 8 <= len(raw):
            n, kind = struct.unpack_from("<II", raw, at); chunk = raw[at + 8:at + 8 + n]; at += 8 + n
            if kind == 0x4E4F534A:
                js = json.loads(chunk.decode("utf-8"))
            elif kind == 0x004E4942:
                bufs.append(chunk)
        if js is None:
            raise ValueError("no JSON chunk")
    else:
        js = json.loads(raw.decode("utf-8")); bufs = []
    out = []
    for i, b in enumerate(js.get("buffers", [])):
        uri = b.get("uri")
        if uri is None:
            out.append(bufs[i] if i < len(bufs) else bufs[0])
        elif uri.startswith("data:"):
            out.append(base64.b64decode(uri.split(",", 1)[1]))
        else:  # (next to the .gltf file; only a plain file name or a path below its folder)
            q = os.path.normpath(os.path.join(os.path.dirname(path), uri))
            if not q.startswith(os.path.dirname(os.path.abspath(path))):
                raise ValueError("a buffer outside the file's folder")
            out.append(open(q, "rb").read())
    return js, out


def _accessor(js, bufs, i):
    a = js["accessors"][i]; v = js["bufferViews"][a["bufferView"]]
    t = GLTF_TYPES[a["componentType"]]; k = GLTF_SIZES[a["type"]]; n = a["count"]
    off = v.get("byteOffset", 0) + a.get("byteOffset", 0); stride = v.get("byteStride")
    item = np.dtype(t).itemsize * k
    data = bufs[v["buffer"]]
    if stride and stride != item:
        arr = np.ndarray((n, k), t, data, off, (stride, np.dtype(t).itemsize))
    else:
        arr = np.frombuffer(data, t, n * k, off).reshape(n, k)
    arr = np.array(arr, copy=True)
    if a.get("normalized") and np.issubdtype(t, np.integer):
        arr = arr.astype(np.float64) / float(np.iinfo(t).max)
    return arr


def _node_matrix(nd):
    if "matrix" in nd:
        return np.array(nd["matrix"], float).reshape(4, 4).T  # (column-major in the file)
    M4 = np.eye(4)
    if "scale" in nd:
        M4 = np.diag(list(nd["scale"]) + [1.0]) @ M4
    if "rotation" in nd:
        from . import orient
        x, y, z, w = nd["rotation"]; R = np.eye(4); R[:3, :3] = orient.matrix([w, x, y, z]); M4 = R @ M4
    if "translation" in nd:
        T = np.eye(4); T[:3, 3] = nd["translation"]; M4 = T @ M4
    return M4


def piece_names(names):
    """Short names for ChimeraX models: without the file extension, a "_resampled12" ending and the start all of
    them share ("lowpass_25_..._open_region_upper_arch_resampled13.mrc" -> "upper arch")."""
    import re
    out = []
    for nm in names:
        for ext in (".gz", ".mrc", ".map", ".ccp4", ".pdb", ".cif", ".ent"):
            nm = nm[:-len(ext)] if nm.lower().endswith(ext) else nm
        out.append(re.sub(r"[_ -]?resampled\d*$", "", nm))
    if len(out) > 1:
        pre = os.path.commonprefix(out)
        if all(len(n) > len(pre) for n in out):
            out = [n[len(pre):] for n in out]
    out = [n.strip("_- ").replace("_", " ") or names[i] for i, n in enumerate(out)]
    return out


def _read_gltf(mf):
    """A glTF scene (ChimeraX "save name.glb"), in Å as saved, every mesh placed by its nodes. Split into pieces by
    ChimeraX model (the scene's top nodes: a map, a Segger region, a structure) and colour (a chain coloured in a
    colour of its own keeps it). Colours from the vertices or the material, turned from linear light into sRGB.
    Point data "chain" = piece index, "file_rgb" = its colour (uint8); mf.pieces[i]["name"] = the ChimeraX model's name."""
    import pyvista as pv
    js, bufs = _gltf_parts(mf.path)
    nodes = js.get("nodes", []); meshes = js.get("meshes", []); mats = js.get("materials", [])
    scene = js.get("scenes", [{}])[js.get("scene", 0)] if js.get("scenes") else {"nodes": list(range(len(nodes)))}
    pieces, P, F, CH, RGB, base = {}, [], [], [], [], 0
    drawings = set()  # (names of the nodes that hold meshes: ChimeraX calls atoms drawn as balls "atoms")

    def mat_colour(i):
        f = ((mats[i] if i is not None and i < len(mats) else {}).get("pbrMetallicRoughness") or {}).get("baseColorFactor")
        return np.array(f[:3] if f else (1.0, 1.0, 1.0), float)

    def walk(ni, M4, top):
        nonlocal base
        nd = nodes[ni]; M4 = M4 @ _node_matrix(nd)
        if "mesh" in nd:
            drawings.add(str(nd.get("name") or ""))
        for pr in (meshes[nd["mesh"]]["primitives"] if "mesh" in nd else []):
            if pr.get("mode", 4) != 4 or "POSITION" not in pr.get("attributes", {}):
                continue  # (triangles only: lines and points are left out)
            pts = _accessor(js, bufs, pr["attributes"]["POSITION"]).astype(np.float64)
            pts = pts @ M4[:3, :3].T + M4[:3, 3]
            tri = (_accessor(js, bufs, pr["indices"]).ravel() if "indices" in pr else np.arange(len(pts))).astype(np.int64).reshape(-1, 3)
            mc = mat_colour(pr.get("material"))
            if "COLOR_0" in pr["attributes"]:
                c = _accessor(js, bufs, pr["attributes"]["COLOR_0"]).astype(np.float64)[:, :3]
                c = c if c.max() <= 1.0 + 1e-6 else c / 255.0
                c = c * mc[None, :]
            else:
                c = np.repeat(mc[None, :], len(pts), 0)
            c8 = np.clip(np.rint(srgb(c) * 255), 0, 255).astype(np.uint8)
            code = (c8[:, 0].astype(np.int64) << 16) | (c8[:, 1].astype(np.int64) << 8) | c8[:, 2]
            ids = np.empty(len(pts), np.int32); us, first = np.unique(code, return_index=True)
            for u in us[np.argsort(first)]:  # (numbered in the order they come in the file)
                j = pieces.setdefault((top, int(u)), len(pieces)); ids[code == u] = j
            P.append(pts.astype(np.float32)); F.append(tri + base); CH.append(ids); RGB.append(c8); base += len(pts)
        for ch in nd.get("children", []):
            walk(ch, M4, top)
    for ni in scene.get("nodes", []):
        walk(ni, np.eye(4), ni)
    if not P:
        raise UserError(f"{os.path.basename(mf.path)} has no surface")
    F = np.concatenate(F)
    mf.mesh = pv.PolyData(np.concatenate(P), faces=np.c_[np.full(len(F), 3), F].ravel())
    mf.mesh.point_data["chain"] = np.concatenate(CH); mf.mesh.point_data["file_rgb"] = np.concatenate(RGB)
    counts = np.bincount(mf.mesh.point_data["chain"], minlength=len(pieces))
    per_top = {}
    for (top, _u), j in pieces.items():
        per_top.setdefault(top, []).append(j)
    mf.pieces = [None] * len(pieces)
    full = {t: str(nodes[t].get("name") or f"part {t + 1}") for t in per_top}
    short = piece_names(list(full.values()))
    for (top, u), j in pieces.items():
        nm = short[list(full).index(top)]
        if len(per_top[top]) > 1:
            nm += f" ({per_top[top].index(j) + 1})"
        mf.pieces[j] = {"colour": "#%06x" % u, "points": int(counts[j]), "block": int(top), "name": nm, "file_name": full[top]}
    mf.chains = [str(j + 1) for j in range(len(pieces))]; mf.drawings = drawings


PLY_TYPES = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
             "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4", "float": "f4", "float32": "f4", "double": "f8", "float64": "f8"}


def _check_ply(path):
    """A binary .ply is as long as its header says and names only corners it has: VTK's reader does not look, and a file cut
    off half-way closed the whole program (25 Dec 2026)."""
    bad = UserError(f"{os.path.basename(path)} is damaged or was not copied to the end. Copy or save it again.")
    with open(path, "rb") as f:
        lines, order, elements = [], None, []
        while not lines or lines[-1] != "end_header":
            line = f.readline(4096)
            if not line or len(lines) > 10_000 or (not lines and line.strip() != b"ply"):
                raise bad
            lines.append(line.decode("ascii", "replace").strip())
        at = f.tell()
    try:
        for w in (x.split() for x in lines):
            if w[:1] == ["format"]:
                order = {"binary_little_endian": "<", "binary_big_endian": ">"}.get(w[1])
            elif w[:1] == ["element"]:
                elements.append((w[1], int(w[2]), []))
            elif w[:1] == ["property"]:
                elements[-1][2].append((w[-1], *[PLY_TYPES[t] for t in (w[2:4] if w[1] == "list" else w[1:2])]))
    except (KeyError, IndexError, ValueError):
        raise bad from None
    if order is None:
        return  # (text: VTK's reader says so itself)
    size = os.path.getsize(path); data = np.memmap(path, np.uint8, "r") if size else None
    points = next((n for name, n, _p in elements if name == "vertex"), 0)
    for name, n, props in elements:
        if n < 0:
            raise bad
        if all(len(p) == 2 for p in props):
            at += n * sum(np.dtype(p[1]).itemsize for p in props)
            if at > size:
                raise bad
        elif n:
            at = _check_ply_lists(data, at, n, props, order, points if name == "face" else None)
            if at is None:
                raise bad


def _check_ply_lists(data, at, n, props, order, points):
    """The end of n records with lists that begin at `at`, or None when they are not all there or name a corner >= points."""
    def record(at):  # the fields of the record there: [(offset, type, how many, is a corner list)], its end; None: cut off
        out = []; o = at
        for p in props:
            t = np.dtype(order + p[-1]); many = 1
            if len(p) == 3:
                c = np.dtype(order + p[1])
                if o + c.itemsize > len(data):
                    return None, o
                many = int(data[o:o + c.itemsize].view(c)[0]); out.append((o - at, c, 1, False)); o += c.itemsize
            if many < 0 or o + many * t.itemsize > len(data):
                return None, o
            out.append((o - at, t, many, len(p) == 3 and p[0] in ("vertex_indices", "vertex_index"))); o += many * t.itemsize
        return out, o

    def fits(v):
        return points is None or not v.size or (int(v.min()) >= 0 and int(v.max()) < points)
    first, end = record(at)
    if first is None:
        return None
    step = end - at
    if at + n * step <= len(data):  # (nearly always: every face has as many corners)
        rows = np.ndarray((n,), np.dtype({"names": [str(i) for i in range(len(first))], "formats": [(t, (m,)) for _o, t, m, _c in first],
                                          "offsets": [o for o, *_ in first], "itemsize": step}), data, at)
        same = all((rows[str(i)] == rows[str(i)][0]).all() for i, p in enumerate(first) if i + 1 < len(first) and _is_count(props, i))
        if same:
            return at + n * step if all(fits(rows[str(i)]) for i, p in enumerate(first) if p[3]) else None
    for _ in range(n):
        rec, end = record(at)
        if rec is None or not all(fits(data[at + o:at + o + m * t.itemsize].view(t)) for o, t, m, c in rec if c):
            return None
        at = end
    return at


def _is_count(props, i):
    """Whether field i of a record (_check_ply_lists) is the length of a list."""
    kinds = [k for p in props for k in ((True, False) if len(p) == 3 else (False,))]
    return kinds[i]


def _read_mesh(mf):
    import pyvista as pv
    if mf.path.lower().endswith(GLTF_EXTS):
        _read_gltf(mf); return
    if mf.path.lower().endswith(".ply"):
        _check_ply(mf.path)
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


def wanted_resolution(look):
    """The resolution set for a model's molecular surface (Å)."""
    try:
        return max(0.5, float((look or {}).get("resolution") or RESOLUTION))
    except (TypeError, ValueError):
        return RESOLUTION


def far_resolution(mf, look):
    """The resolution the whole surface is made at (2026-12-18): the one set, or coarser for a long model (at most
    FAR_CELLS grid steps along it, never coarser than RESOLUTION); the finer detail is made where it is seen."""
    return _atom_grid(mf, look)[0] if mf.kind == "atoms" and len(mf.atoms) else wanted_resolution(look)


def _atom_grid(mf, look):
    """(resolution, grid step), Å, of an atomic model's whole surface."""
    size = np.ptp(mf.atoms, 0).astype(float)
    res = max(wanted_resolution(look), min(RESOLUTION, 3.0 * float(size.max()) / FAR_CELLS)); step = min(GRID_STEP, res / 3.0)
    while float(np.prod((size + 6 * res) / step + 2)) > MOST_CELLS:  # 2026-12-24: molecules far apart (a scene saved in
        step *= 1.05; res = max(res, 3 * step)  # the tomogram's coordinates) asked for 15 to 350 GB
    return res, step


def field(mf, look=None):
    """(grid z, y, x float32, origin xyz Å, step Å, level): the model is where grid >= level."""
    look = look or {}
    if mf.kind == "atoms":
        res = far_resolution(mf, look); key = (id(mf), "atoms", res)
    elif mf.kind == "map":
        key = (id(mf), "map", look.get("contour"))
    else:
        key = (id(mf), "mesh")
    if key in _FIELDS and _FIELDS[key][0] is mf:
        return _FIELDS[key][1]
    from scipy import ndimage
    if mf.kind == "atoms":
        step = _atom_grid(mf, look)[1]; pad = 3 * res
        lo = mf.atoms.min(0) - pad; n = np.ceil((mf.atoms.max(0) + pad - lo) / step).astype(int) + 1
        check_room(os.path.basename(mf.path), 12.0 * float(np.prod(n.astype(float))), "Close other programs, or use a smaller model.",
                   free_memory())  # (the grid, and two more while it is blurred)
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
        src = lighter(mf, FIELD_TRIANGLES)
        b = np.array(src.bounds).reshape(3, 2); ext = b[:, 1] - b[:, 0]; step = max(ext.max() / 96.0, 1e-6)
        lo = b[:, 0] - 2 * step; n = np.ceil((ext + 4 * step) / step).astype(int) + 1
        img = pv.ImageData(dimensions=tuple(n), spacing=(step,) * 3, origin=tuple(lo))
        d = img.compute_implicit_distance(src)["implicit_distance"]
        out = (-np.asarray(d, np.float32).reshape(n[::-1]), lo, np.full(3, step), 0.0)
    if len(_FIELDS) > 12:
        _FIELDS.clear()
    _FIELDS[key] = (mf, out)
    return out


def _contour(g, lo, step, level, edges_fixed=False):
    """The surface at level; edges_fixed: its open edges are not smoothed (pieces that must meet their neighbours)."""
    import pyvista as pv
    from .diagnose import use_threads
    use_threads()  # (and VTK's own contour filter: see diagnose.plain_filters)
    img = pv.ImageData(dimensions=g.shape[::-1], spacing=tuple(float(s) for s in step), origin=tuple(float(v) for v in lo))
    img.point_data["d"] = np.ascontiguousarray(g, np.float32).ravel(order="C")
    m = img.contour([float(level)], scalars="d")
    if m.n_points == 0:
        return None
    return m.smooth_taubin(n_iter=15, pass_band=0.1, boundary_smoothing=not edges_fixed)


def lighter(mf, most):
    """A mesh model's surface with at most about `most` triangles (each piece thinned on its own, so its colour and
    number stay); the mesh itself when it is small enough. Kept on the ModelFile."""
    import pyvista as pv
    m = mf.mesh
    if m.n_cells <= most:
        return m
    kept = mf.__dict__.setdefault("_lighter", {})
    if most in kept:
        return kept[most]
    if most < FAR_TRIANGLES and m.n_cells > FAR_TRIANGLES:  # (from the far copy: much quicker than from the whole)
        m = lighter(mf, FAR_TRIANGLES)
        if m.n_cells <= most:
            return m
    keep = most / m.n_cells; parts = []
    ch = np.asarray(m.point_data["chain"]) if "chain" in m.point_data else np.zeros(m.n_points, np.int32)
    rgb = np.asarray(m.point_data["file_rgb"]) if "file_rgb" in m.point_data else None
    faces = m.faces.reshape(-1, 4)[:, 1:]
    for j in np.unique(ch):
        f = faces[ch[faces[:, 0]] == j]  # (a triangle belongs to the piece of its first corner)
        used, inv = np.unique(f, return_inverse=True)
        piece = pv.PolyData(np.asarray(m.points)[used], faces=np.c_[np.full(len(f), 3), inv.reshape(-1, 3)].ravel())
        if piece.n_cells > 50:  # (tiny pieces stay as they are)
            piece = piece.decimate(1.0 - keep)
        piece.point_data["chain"] = np.full(piece.n_points, j, np.int32)
        if rgb is not None:
            piece.point_data["file_rgb"] = np.repeat(rgb[used[0]][None, :], piece.n_points, 0)
        parts.append(piece)
    out = pv.merge(parts) if len(parts) > 1 else parts[0]
    kept[most] = out
    return out


def drawn(mf, look=None):
    """What is drawn, in Å in the model's frame (a PolyData with point data "chain" for atomic models)."""
    import pyvista as pv
    look = look or {}; how = look.get("draw", "surface") if mf.kind == "atoms" else "surface"
    if mf.kind == "mesh":
        return lighter(mf, FAR_TRIANGLES).copy()  # (a heavy .glb: its full detail only close up, model_detail "full")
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
        from .model_detail import sphere_res  # (2026-12-17: rounder balls when there are few)
        th_, ph_ = sphere_res(len(pts.points)); ball = pv.Sphere(radius=1.6, theta_resolution=max(8, th_), phi_resolution=max(6, ph_))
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


def chain_names(look, mf=None):
    """{chain id: the name the user gave it} (look["chain_names"]); only chains of mf when given."""
    got = {str(k): str(v).strip() for k, v in ((look or {}).get("chain_names") or {}).items() if str(v).strip()}
    return {k: v for k, v in got.items() if mf is None or k in mf.chains}


def highlight_of(look, mf):
    """(chain numbers highlighted, what the others do: "grey" / "hide"), or (None, None) when no chain is chosen."""
    want = [c for c in ((look or {}).get("chains") or []) if isinstance(c, str)]
    idx = {i for i, c in enumerate(mf.chains or []) if c in want}
    if not idx or len(idx) == len(mf.chains):
        return None, None
    o = (look or {}).get("others", "grey")
    return idx, o if o in {v for _t, v in OTHERS} else "grey"


def atom_of(mf, points):
    """The nearest atom of each point (Å, the model's frame)."""
    from scipy.spatial import cKDTree
    if mf._tree is None:
        mf._tree = cKDTree(mf.atoms)
    return mf._tree.query(np.asarray(points, float))[1]


def _hex(c):
    from .common import hex2rgb
    return np.array(hex2rgb(c), float)


def _ramp(t, stops):
    """Colours (n, 3; 0..1) along a ramp of hex stops for t in 0..1."""
    t = np.clip(np.asarray(t, float), 0.0, 1.0); cs = np.array([_hex(c) for c in stops]); x = np.linspace(0, 1, len(cs))
    return np.stack([np.interp(t, x, cs[:, j]) for j in range(3)], 1)


RAINBOW = ("#3050f8", "#30c8f0", "#40d060", "#f0e040", "#f08020", "#e02020")
BFACTOR = ("#3050f8", "#f5f5f5", "#e02020")
HYDRO = ("#1f9fa8", "#f5f5f5", "#c8901a")  # hydrophilic (cyan) - white - hydrophobic (goldenrod), as ChimeraX


def atom_colours(mf, how):
    """RGB per atom (n, 3; 0..1) for colour scheme `how` (COLOURS), or None for one colour."""
    if mf.kind != "atoms" or how in (None, "one"):
        return None
    n = len(mf.atoms)
    if how == "chain":
        pal = np.array([_hex(c) for c in CHAIN_COLOURS]); return pal[mf.chain % len(pal)]
    if how == "polymer":
        pal = np.array([_hex(c) for c in CHAIN_COLOURS]); ent = np.asarray(mf.entity or [0] * len(mf.chains), int)
        return pal[ent[mf.chain] % len(pal)]
    if how == "rainbow" and mf.resfrac is not None:
        return _ramp(mf.resfrac, RAINBOW)
    if how == "element" and mf.element is not None:
        table = {k: _hex(v) for k, v in ELEMENT_COLOURS.items()}; other = _hex(ELEMENT_OTHER)
        return np.array([table.get(e, other) for e in mf.element])
    if how == "bfactor" and mf.bfac is not None:
        lo, hi = np.percentile(mf.bfac, [5, 95])
        return _ramp((mf.bfac - lo) / (hi - lo) if hi > lo else np.full(n, 0.5), BFACTOR)
    if how == "hydrophobic" and mf.resname is not None:
        v = np.array([KYTE_DOOLITTLE.get(r, 0.0) for r in mf.resname])
        return _ramp((v + 4.5) / 9.0, HYDRO)
    return None


def chain_ids_of(mesh, mf):
    """The chain (or mesh piece) number of every point of a drawn mesh."""
    if "chain" in mesh.point_data:
        return np.asarray(mesh.point_data["chain"])
    if mf.kind == "atoms" and mf.chain is not None and mesh.n_points:
        return np.asarray(mf.chain)[atom_of(mf, mesh.points)]
    return None


def _keep_points(mesh, keep):
    mesh = mesh.copy(deep=False); mesh.point_data["_keep"] = keep.astype(np.uint8)
    th = mesh.threshold(0.5, scalars="_keep", all_scalars=True)
    try:
        out = th.extract_surface(algorithm="dataset_surface")
    except TypeError:  # (older PyVista)
        out = th.extract_surface()
    out.point_data.pop("_keep", None); out.cell_data.pop("_keep", None)
    return out


def without_chains(mesh, mf, ids):
    """2026-12-16: a drawn mesh without the chains (or pieces) whose ids are given (a part hides them). A placed mesh
    carries its chains as point data ("chain", added by placed)."""
    want = {str(c) for c in ids}; idx = [i for i, c in enumerate(mf.chains or []) if str(c) in want]
    if not idx or mesh is None or not mesh.n_points:
        return mesh
    ch = np.asarray(mesh.point_data["chain"]) if "chain" in mesh.point_data else None
    if ch is None:
        return mesh
    keep = ~np.isin(ch, idx)
    if keep.all():
        return mesh
    if not keep.any():
        return pv_empty()
    return _keep_points(mesh, keep)


def only_chains(mesh, mf, ids):
    """2026-12-16: the part of a drawn mesh made of the chains (or pieces) whose ids are given."""
    want = {str(c) for c in ids}; idx = [i for i, c in enumerate(mf.chains or []) if str(c) in want]
    if mesh is None or not mesh.n_points or "chain" not in mesh.point_data or not idx:
        return pv_empty()
    keep = np.isin(np.asarray(mesh.point_data["chain"]), idx)
    if keep.all():
        return mesh
    return _keep_points(mesh, keep) if keep.any() else pv_empty()


def pv_empty():
    import pyvista as pv
    return pv.PolyData()


def recolour(mesh, mf, place, vox, look):
    """A placed mesh (grid) coloured another way (2026-12-17: a part's own colours): look {colour, chains}; chains not
    highlighted are greyed (never hidden: the surface stays the same). A new mesh; the original is left alone."""
    import pyvista as pv
    tmp = pv.PolyData(from_grid(np.asarray(mesh.points), mf, place, vox))
    if "chain" in mesh.point_data:
        tmp.point_data["chain"] = np.asarray(mesh.point_data["chain"])
    lk = {"colour": look.get("colour") or ("file" if mf.kind == "mesh" else "one"), "chains": look.get("chains") or [],
          "others": "grey"}
    tmp = colour_mesh(tmp, mf, lk)
    out = mesh.copy()
    for name in ("model_rgb", "model_dim"):
        out.point_data.pop(name, None)
        if name in tmp.point_data:
            out.point_data[name] = np.asarray(tmp.point_data[name])
    return out


def colour_mesh(mesh, mf, look):
    """2026-12-15: point data for the renderer on a drawn mesh (Å frame): "model_rgb" (uint8) from look["colour"] and
    "model_dim" (0..1 towards grey) for chains not highlighted; chains "hide" removes them. Returns the mesh."""
    look = look or {}; how = look.get("colour", "one")
    if mf.kind == "mesh" and mf.pieces and "chain" in mesh.point_data:
        return _colour_pieces(mesh, mf, look)
    idx, others = highlight_of(look, mf) if mf.kind == "atoms" else (None, None)
    if mf.kind != "atoms" or (how in (None, "one") and idx is None) or not mesh.n_points:
        return mesh
    if how == "chain" and idx is None and "chain" in mesh.point_data:  # (as before: the colours from the chains)
        mesh.point_data["model_rgb"] = chain_colours(mesh, 0); return mesh
    a = atom_of(mf, mesh.points)
    ch = np.asarray(mesh.point_data["chain"]) if "chain" in mesh.point_data else mf.chain[a]
    if idx is not None and others == "hide":
        keep = np.isin(ch, list(idx))
        if keep.any() and not keep.all():
            mesh.point_data["_keep"] = keep.astype(np.uint8)
            th = mesh.threshold(0.5, scalars="_keep", all_scalars=True)
            try:
                mesh = th.extract_surface(algorithm="dataset_surface")
            except TypeError:  # (older PyVista)
                mesh = th.extract_surface()
            mesh.point_data.pop("_keep", None); mesh.cell_data.pop("_keep", None)
            a = atom_of(mf, mesh.points); ch = np.asarray(mesh.point_data["chain"]) if "chain" in mesh.point_data else mf.chain[a]
        idx = None
    rgb = atom_colours(mf, how)
    if rgb is not None:
        mesh.point_data["model_rgb"] = np.clip(rgb[a] * 255, 0, 255).astype(np.uint8)
    if idx is not None:
        mesh.point_data["model_dim"] = np.where(np.isin(ch, list(idx)), 0.0, OTHER_GREY).astype(np.float32)
    return mesh


def _colour_pieces(mesh, mf, look):
    """colour_mesh for a mesh with pieces (.glb): the file's colours, one colour or a colour per piece; pieces
    highlighted (others greyed or hidden)."""
    how = look.get("colour", "file"); idx, others = highlight_of(look, mf)
    ch = np.asarray(mesh.point_data["chain"])
    if idx is not None and others == "hide":
        keep = np.isin(ch, list(idx))
        if keep.any() and not keep.all():
            mesh.point_data["_keep"] = keep.astype(np.uint8)
            th = mesh.threshold(0.5, scalars="_keep", all_scalars=True)
            try:
                mesh = th.extract_surface(algorithm="dataset_surface")
            except TypeError:  # (older PyVista)
                mesh = th.extract_surface()
            mesh.point_data.pop("_keep", None); mesh.cell_data.pop("_keep", None); ch = np.asarray(mesh.point_data["chain"])
        idx = None
    if how == "file" and "file_rgb" in mesh.point_data:
        mesh.point_data["model_rgb"] = np.asarray(mesh.point_data["file_rgb"], np.uint8)
    elif how == "chain":
        mesh.point_data["model_rgb"] = chain_colours(mesh, 0)
    if idx is not None:
        mesh.point_data["model_dim"] = np.where(np.isin(ch, list(idx)), 0.0, OTHER_GREY).astype(np.float32)
    return mesh


def chimerax_name(m):
    """The file name (no extension) a model was saved as, for the commands in notes."""
    return os.path.splitext(os.path.basename(str((m or {}).get("path") or "my_model")))[0] or "my_model"


def glb_notes(mf, name="my_model"):
    """2026-12-15: what TomoReveal found in a .glb, in plain words: [(kind "ok" / "warn", text, ChimeraX command or
    None)]. First a summary, then problems with a fix."""
    if mf.kind != "mesh" or not mf.pieces:
        return []
    import re

    def short(t):  # (long names do not wrap: they would widen the settings)
        return t if len(t) <= 24 else t[:23] + "…"
    tops = list(dict.fromkeys(re.sub(r" \(\d+\)$", "", p.get("name", "")) for p in mf.pieces))
    b = np.array(mf.mesh.bounds).reshape(3, 2); size = float((b[:, 1] - b[:, 0]).max()) / 10.0
    n, k = len(mf.pieces), len(tops); shown = ", ".join(short(t) for t in tops[:3]) + (f" and {k - 3} more" if k > 3 else "")
    out = [("ok", f"{n} piece{'s' if n != 1 else ''} from {k} ChimeraX model{'s' if k != 1 else ''}"
            + (f" ({shown})" if shown else "") + f" · {size:.0f} nm across.", None)]
    tri = mf.mesh.n_cells
    if "atoms" in (mf.drawings or ()) and tri > HEAVY_ATOMS:
        out.append(("warn", f"This was saved with every atom as a ball ({tri / 1e6:.1f} million triangles): slow, and "
                    "grainy from afar. In ChimeraX, show it as a cartoon or a surface and save it again.",
                    CHIMERAX_SAVES[1][1].format(name=name)))
    elif tri > FAR_TRIANGLES:
        out.append(("ok", f"{tri / 1e6:.1f} million triangles: a lighter copy is drawn away from its close-up "
                    "(Close up ▸ full detail draws all of it).", None))
    if len({p["colour"] for p in mf.pieces}) == 1 and n >= 1:
        out.append(("warn", "Everything is one colour: colour it in ChimeraX first (for example color bychain), or "
                    "choose Colours ▸ by piece here.", None))
    return out


def piece_colour(mf, i, how):
    """The colour piece / chain i is drawn in: the file's ("file"), or the palette's."""
    if how == "file" and mf.pieces:
        return mf.pieces[i]["colour"]
    return CHAIN_COLOURS[i % len(CHAIN_COLOURS)]


def size_note(mf, other):
    """2026-12-15: a sentence comparing the lengths of two models (a .glb and the PDB it was saved from)."""
    def extent(f):
        if f.kind == "atoms":
            return np.sort(f.atoms.max(0) - f.atoms.min(0))
        if f.kind == "mesh":
            b = np.array(f.mesh.bounds).reshape(3, 2); return np.sort(b[:, 1] - b[:, 0])
        a, _o, st = f.map; return np.sort(np.array(a.shape[::-1]) * np.asarray(st))
    a, b = extent(mf), extent(other)
    la, lb = float(a[-1]) / 10.0, float(b[-1]) / 10.0
    if lb <= 0:
        return ""
    r = la / lb
    if abs(r - 1.0) <= SAME_SIZE:
        return f"It is {la:.0f} nm long, the other {lb:.0f} nm: the same size."
    return (f"It is {la:.0f} nm long, the other {lb:.0f} nm ({r:.2g} times): they differ. Was it scaled when it was "
            "saved? Sizes in TomoReveal come from the file, in Å.")


def legend_rows(mf, look):
    """[(name, "#rrggbb")] of a model coloured by chain (one per chain) or polymer (one per polymer), only the
    highlighted chains when some are; [] for other colours. Names: look["chain_names"], else "chain A"."""
    look = look or {}; how = look.get("colour", "one")
    if mf.kind == "mesh" and mf.pieces and how in ("file", "chain"):
        names = chain_names(look, mf); idx, _o = highlight_of(look, mf)
        return [(names.get(mf.chains[i]) or mf.pieces[i].get("name") or f"piece {mf.chains[i]}", piece_colour(mf, i, how))
                for i in range(len(mf.chains)) if idx is None or i in idx]
    if mf.kind != "atoms" or how not in ("chain", "polymer"):
        return []
    names = chain_names(look, mf); idx, _o = highlight_of(look, mf)
    chosen = [i for i in range(len(mf.chains)) if idx is None or i in idx]
    if how == "chain":
        return [(names.get(mf.chains[i]) or f"chain {mf.chains[i]}", CHAIN_COLOURS[i % len(CHAIN_COLOURS)]) for i in chosen]
    out, seen = [], {}
    for i in chosen:
        e = mf.entity[i] if i < len(mf.entity) else 0
        seen.setdefault(e, []).append(i)
    for e, ii in seen.items():
        named = next((names[mf.chains[i]] for i in ii if mf.chains[i] in names), None)
        cs = [mf.chains[i] for i in ii]
        out.append((named or ("chain " if len(cs) == 1 else "chains ") + ", ".join(cs[:4]) + (" …" if len(cs) > 4 else ""),
                    CHAIN_COLOURS[e % len(CHAIN_COLOURS)]))
    return out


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


def scale_of(place):
    """2026-12-16: how many times its real size the model is shown (place["scale"], dragged on its box; missing = 1)."""
    try:
        v = float((place or {}).get("scale", 1.0))
    except (TypeError, ValueError):
        return 1.0
    return min(SCALE_MAX, max(SCALE_MIN, v)) if np.isfinite(v) and v > 0 else 1.0


SCALE_MIN, SCALE_MAX = 0.05, 20.0


def to_grid(points, mf, place, vox):
    """Model points (Å) -> grid (voxels, x y z)."""
    R = rot_of(place); c = np.asarray((place or {}).get("centre") or (0, 0, 0), float)
    return (np.asarray(points, float) - mf.centre()) @ R.T * (scale_of(place) / float(vox)) + c


def from_grid(points, mf, place, vox):
    R = rot_of(place); c = np.asarray((place or {}).get("centre") or (0, 0, 0), float)
    return (np.asarray(points, float) - c) * (float(vox) / scale_of(place)) @ R + mf.centre()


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


def placed(mesh, mf, place, vox, colour=None, look=None):
    """The drawn mesh in the grid: wound and with normals as TomoReveal's surfaces; "model_rgb" / "model_dim" from the
    look's colours and highlighted chains (colour_mesh; `colour` alone: by chain, as before)."""
    m = mesh.copy()
    if look is not None:
        m = colour_mesh(m, mf, look); colour = None
    if "chain" not in m.point_data and mf.kind == "atoms" and len(mf.chains or []) > 1 and m.n_points:
        m.point_data["chain"] = chain_ids_of(m, mf).astype(np.int32)  # (2026-12-16: a part may hide some chains)
    m.points = to_grid(m.points, mf, place, vox).astype(np.float32)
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
                        f"memory free now ({free / 1e9:.1f} GB). Set 'Open at' to half size in the Data step, or use a smaller model.")
    xs, ys, zs = (np.arange(a[i], b[i]) for i in range(3))
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    pts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1).astype(float)
    mp = (from_grid(pts, mf, place, vox) - lo) / step  # (fractional grid index, x y z)
    val = ndimage.map_coordinates(g, [mp[:, 2], mp[:, 1], mp[:, 0]], order=1, mode="constant", cval=float(np.min(g)))
    m = (val >= level).reshape(Z.shape)
    if float(vox) / scale_of(place) > float(np.min(step)):
        # (2026-12-16, the user's report: shown smaller, one voxel spans more of the model than the field's step and a
        # thin model fell between the sampled voxels: "outside the volume". Every voxel holding a part of it counts.)
        ii = np.argwhere(g >= level)
        if len(ii):
            q = np.rint(to_grid(lo + ii[:, ::-1] * step, mf, place, vox)).astype(int) - a
            q = q[np.all((q >= 0) & (q < (b - a)), axis=1)]
            m[q[:, 2], q[:, 1], q[:, 0]] = True
    if not m.any():
        return None, None
    sl = ndimage.find_objects(m.astype(np.uint8))[0]
    return np.ascontiguousarray(m[sl]), (int(a[2] + sl[0].start), int(a[1] + sl[1].start), int(a[0] + sl[2].start))


def nearest_voxel(mesh, shape):
    """(1x1x1 mask, offset z, y, x): the grid voxel nearest to the middle of a model lying outside the tomogram."""
    c = np.asarray(mesh.center, float) if mesh is not None and mesh.n_points else (np.array(shape[::-1], float) - 1) / 2
    x, y, z = (int(np.clip(np.rint(v), 0, n - 1)) for v, n in zip(c, shape[::-1]))
    return np.ones((1, 1, 1), bool), (z, y, x)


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


def stand_on(mf, look, point, normal, vox, axis="z", spin=0.0, structure=None, scale=1.0):
    """A place where the model's axis points along normal (outwards) and its lowest part touches point (grid voxels);
    scale = its size (scale_of), kept from its place before."""
    from . import orient
    scale = scale_of({"scale": scale})
    n = np.asarray(normal, float); n = n / (np.linalg.norm(n) or 1.0); ax = axis_vector(axis)
    R = _turning(ax, n)
    if spin:
        R = orient.rotation(n, float(spin)) @ R
    g, lo, step, level = field(mf, look)
    inside = np.argwhere(g >= level)  # (z, y, x indices)
    pts = lo + inside[:, ::-1] * step - mf.centre() if len(inside) else np.zeros((1, 3))
    below = float(-(pts @ ax).min()) if len(pts) else 0.0  # Å from the middle to the lowest part along the axis
    centre = np.asarray(point, float) + n * below * scale / float(vox)
    out = dict(centre=[round(float(v), 3) for v in centre], rot=[round(float(v), 6) for v in orient.from_matrix(R)],
                on=dict(structure=structure, point=[round(float(v), 3) for v in point], axis=axis, spin=float(spin)))
    if scale != 1.0:
        out["scale"] = scale
    return out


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


def own_axis(m, models=None):
    """2026-12-19 (the user: "rotate the model through its axis"): the model's own long axis in the grid (unit vector)
    as it is placed: its long axis (`long_axis`, its own frame) turned by its place (a follower: its leader's)."""
    lead = leader_of(models or [m], m) or m
    mf = read(m["path"]); a, _ext = long_axis(mf, m.get("look") or {})
    d = rot_of(lead.get("place") or {}) @ np.asarray(a, float)
    return d / (np.linalg.norm(d) or 1.0)


def turned_about_own_axis(m, deg, models=None):
    """The model's place turned deg degrees about its own long axis, about its middle (a new dict)."""
    from . import orient
    place = dict(m.get("place") or {})
    a, _ext = long_axis(read(m["path"]), m.get("look") or {})
    R = rot_of(place) @ orient.rotation(np.asarray(a, float), float(deg))
    place["rot"] = [round(float(v), 6) for v in orient.from_matrix(R)]
    place.pop("on", None)  # (no longer stood on a structure)
    if place.get("fit"):
        place["fit"] = {**place["fit"], "moved": True}
    return place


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


def lie_along(mf, look, mesh, point, vox, structure=None, scale=1.0):
    """2026-12-13: a place where the model lies along a filament: its middle on the filament's middle line near point,
    its longest direction along the filament. Raises UserError when the structure has no clear direction there."""
    from . import orient
    scale = scale_of({"scale": scale})
    ax, ext = long_axis(mf, look); got = filament_near(mesh, point, ext * scale / max(1e-6, float(vox)))
    if got is None:
        raise UserError("That structure has no clear direction there. Click a filament, or Shift-click to put the model "
                        "at a spot.")
    c, d = got; R = _turning(ax, d)
    out = dict(centre=[round(float(v), 3) for v in c], rot=[round(float(v), 6) for v in orient.from_matrix(R)])
    if scale != 1.0:
        out["scale"] = scale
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


# ---- 2026-12-16: ChimeraX-like close looks: each chain drawn its own way, side chains, residues
CHAIN_DRAWS = (("as the rest", None), ("surface", "surface"), ("cartoon", "cartoon"), ("sticks", "sticks"),
               ("balls", "balls"), ("hidden", "hidden"))


def chain_draw_of(look, mf):
    """{chain index: how} from look["chain_draw"] ({chain id: surface / cartoon / sticks / balls / hidden})."""
    ok = {v for _t, v in CHAIN_DRAWS if v}
    want = (look or {}).get("chain_draw") or {}
    return {i: want[c] for i, c in enumerate(mf.chains or []) if want.get(c) in ok}


def parse_residues(text):
    """"A:40-60, B:12, 7" -> [{"chain": "A", "from": 40, "to": 60}, ...] (a missing chain: every chain); bad pieces are
    left out."""
    out = []
    for piece in str(text or "").replace(";", ",").split(","):
        piece = piece.strip()
        if not piece:
            continue
        ch, _sep, rng = piece.rpartition(":")
        a, _d, b = rng.strip().partition("-")
        try:
            lo = int(a); hi = int(b) if b.strip() else lo
        except ValueError:
            continue
        out.append({"chain": ch.strip() or None, "from": min(lo, hi), "to": max(lo, hi)})
    return out


def residues_text(sel):
    return ", ".join((f"{r['chain']}:" if r.get("chain") else "") + (f"{r['from']}" if r["from"] == r["to"] else f"{r['from']}-{r['to']}")
                     for r in sel or [])


def residue_atoms(mf, sel):
    """Bool per atom: in one of the residue ranges sel (look["sticks_for"])."""
    if mf.kind != "atoms" or mf.resnum is None or not sel:
        return None
    m = np.zeros(len(mf.atoms), bool)
    for r in sel:
        here = (mf.resnum >= int(r["from"])) & (mf.resnum <= int(r["to"]))
        if r.get("chain"):
            idx = [i for i, c in enumerate(mf.chains) if c == r["chain"]]
            here &= np.isin(mf.chain, idx)
        m |= here
    return m if m.any() else None


def residue_at(mf, point):
    """(chain id, residue number, residue name, Cα or the nearest atom in Å) of the atom nearest a point (Å)."""
    if mf.kind != "atoms" or mf.resnum is None:
        return None
    i = int(atom_of(mf, [point])[0]); ch = int(mf.chain[i]); num = int(mf.resnum[i])
    same = np.flatnonzero((mf.chain == ch) & (mf.resnum == num))
    mid = mf.atoms[same].mean(0)  # (the atom of the residue nearest its middle: where a label points)
    at = mf.atoms[same[int(np.argmin(np.linalg.norm(mf.atoms[same] - mid, axis=1)))]]
    return mf.chains[ch], num, str(mf.resname[i]), np.asarray(at, float)
