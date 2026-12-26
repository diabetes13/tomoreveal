"""Reading volumes, recognising what a file is, surfaces, and the loaded dataset."""
import copy
import hashlib
import itertools
import json
import os
import threading

import numpy as np

from .common import PALETTE, UserError, check_room, free_memory, label_dtype, read_json

_VERSIONS = itertools.count(1)


def new_version():
    """A number for voxels that have just been read or placed. It never comes again, also not after a failed load, so what
    was made from other voxels can always be told apart."""
    return next(_VERSIONS)


def clean_labels(a, path):
    """A label volume with label numbers 0 and up. MRC mode 0 is signed, so an 8-bit file that reads as negative numbers
    (a 0/255 mask, labels 128-255) is taken as 0-255; whole-number floats become integers; other negative labels are an error."""
    if a.dtype == np.int8 and a.size and a.min() < 0:
        a = a.view(np.uint8)
    elif not np.issubdtype(a.dtype, np.integer):
        a = np.rint(a)
    lo, hi = (int(a.min()), int(a.max())) if a.size else (0, 0)
    if lo < 0:
        raise UserError(f"{os.path.basename(path)}: label numbers must be 0 or more, but the file holds {lo}")
    return a.astype(label_dtype(hi)) if a.dtype == np.uint8 or not np.issubdtype(a.dtype, np.integer) else a


def load_volume(path):
    """(voxels (z, y, x), voxel size along x in Å or None) of a file."""
    a, vox, _sizes = read_volume(path)
    return a, vox


def read_volume(path):
    """(voxels (z, y, x), voxel size along x or None, voxel sizes (x, y, z) or None when the file does not give all three)."""
    if not os.path.isfile(path):
        raise UserError(f"file not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".tif", ".tiff", ".mrc", ".rec", ".map", ".mrcs", ".st"):
        raise UserError(f"unsupported file type: {os.path.basename(path)} (use .mrc/.rec/.map/.tif or .ORSSession)")
    try:
        a, vox, sizes = _read_volume(path, ext)
    except (UserError, MemoryError):
        raise
    except Exception as exc:  # an empty, cut-off or text file: tifffile and mrcfile raise many kinds of error
        print(f"  note: {os.path.basename(path)}: {type(exc).__name__}: {exc}")  # the details, for a bug report
        kind = "TIFF" if ext in (".tif", ".tiff") else "MRC"
        raise UserError(f"{os.path.basename(path)} is empty, cut off or not a {kind} file, so it cannot be read. "
                        "Save or copy it again and add it once more.") from exc
    if a.ndim != 3:
        raise UserError(f"{os.path.basename(path)} is not a 3D volume (its size is {' x '.join(map(str, a.shape[::-1]))}). Add the whole stack in one file.")
    if a.size == 0:
        raise UserError(f"{os.path.basename(path)} holds no voxels (its size is {' x '.join(map(str, a.shape[::-1]))}), "
                        "so it cannot be read. Save or copy it again and add it once more.")
    return a, vox, sizes


def _read_volume(path, ext):
    # 2026-12-24: more than the free memory ended the window without a word (a small compressed .tif can unpack to 13 GB)
    if ext in (".tif", ".tiff"):
        import tifffile
        with tifffile.TiffFile(path) as t:
            check_room(os.path.basename(path), t.series[0].nbytes if t.series else 0, free=free_memory())
        a = tifffile.imread(path)
        if a.ndim == 3 and a.shape[-1] in (3, 4):
            raise UserError(f"{os.path.basename(path)} is a colour (RGB) image, not a 3D volume")
        return a, None, None
    import mrcfile
    check_room(os.path.basename(path), os.path.getsize(path), free=free_memory())
    with mrcfile.open(path, permissive=True) as m:
        if m.data is None:  # permissive: a header that does not fit the file leaves no data
            raise ValueError("no data after the header")
        sizes = mrc_sizes(m); a = mrc_voxels(m)  # read into memory once (no mmap: the file is closed, not locked)
    if not a.flags["C_CONTIGUOUS"]:  # stored in another axis order: laid out slice by slice, as everything here reads it
        check_room(os.path.basename(path), a.nbytes, free=free_memory()); a = np.ascontiguousarray(a)
    if not a.dtype.isnative:  # big-endian files: one copy in the computer's own byte order (3.7 2.1)
        a = a.astype(a.dtype.newbyteorder("="))
    a.flags.writeable = False  # no copy is made (3.7 2.1, R26), so nothing may write into it: the data stay as read
    good = [np.isfinite(v) and v > 0 for v in sizes]
    return a, (sizes[0] if good[0] else None), (sizes if all(good) else None)


IMOD_STAMP, IMOD_SIGNED = 1146047817, 1  # words 39 and 40 of the header of a file written by IMOD


def mrc_sizes(m):
    """Voxel sizes (x, y, z) in Å of an open MRC file. (The header gives them along x, y and z, in any axis order.)"""
    v = m.voxel_size
    return float(v.x), float(v.y), float(v.z)


def mrc_order(m):
    """Which axis (1 = x, 2 = y, 3 = z) the columns, rows and sections of an open MRC file run along; a header that does
    not say (zeros in old files) is the usual order."""
    order = tuple(int(v) for v in (m.header.mapc, m.header.mapr, m.header.maps))
    return order if sorted(order) == [1, 2, 3] else (1, 2, 3)


def mrc_voxels(m):
    """The voxels of an open MRC file as (z, y, x), whatever the axis order of the file, and with the bytes of older IMOD
    files as 0 to 255. (24 Dec 2026: both were ignored: volumes came out turned, maps mirrored, grey values scrambled.)"""
    a = m.data
    if a is None:
        return None
    if a.dtype == np.int8:  # mode 0 is signed, except in IMOD files that do not have the flag for it
        stamp, flags = np.frombuffer(m.header.tobytes(), m.header.nx.dtype, 2, 152)  # (in the file's own byte order)
        if stamp == IMOD_STAMP and not flags & IMOD_SIGNED:
            a = a.view(np.uint8)
    order = mrc_order(m)
    if a.ndim == 3 and order != (1, 2, 3):
        stored = order[::-1]  # the axis of each direction of the array: sections, rows, columns
        a = np.transpose(a, [stored.index(ax) for ax in (3, 2, 1)])
    return a


EQUAL_WITHIN, MOST_UNEQUAL = 0.01, 10.0  # sizes closer than this are rounding; further apart than this, a wrong header


def equal_voxels(sizes):
    """How much each direction (z, y, x) has to be drawn out so that voxels of these sizes (x, y, z) become cubes; None when
    they are cubes already, or when the sizes cannot be right. (24 Dec 2026: only the size along x was read, so a volume of
    10 x 10 x 30 Å voxels was drawn at a third of its height, with a scale bar that was wrong in z.)"""
    if not sizes:
        return None
    lo, hi = min(sizes), max(sizes)
    if hi <= lo * (1 + EQUAL_WITHIN) or hi > lo * MOST_UNEQUAL:
        return None
    return tuple(round(float(v) / lo, 6) for v in sizes[::-1])


def equal_shape(shape, factors):
    """Grid (nz, ny, nx) after to_equal."""
    return tuple(max(1, int(round(n * f))) for n, f in zip(shape, factors)) if factors else tuple(shape)


def to_equal(a, factors, smooth):
    """The volume drawn out by factors (z, y, x), as a new compact array of the same type: values between two voxels are
    mixed (smooth=True: tomograms, scores), or each new voxel takes the old one it lies in (labels)."""
    new = equal_shape(a.shape, factors)
    check_room("the volume with equal voxels", int(np.prod(new, dtype=np.int64)) * a.dtype.itemsize, free=free_memory())
    for ax, n in enumerate(new):
        was = a.shape[ax]
        if n == was:
            continue
        at = (np.arange(n) + 0.5) * was / n  # the middle of each new voxel, in old voxels
        if not smooth:
            a = np.take(a, np.minimum(at.astype(int), was - 1), axis=ax); continue
        at = np.clip(at - 0.5, 0, was - 1); i = at.astype(int); j = np.minimum(i + 1, was - 1)
        kind = np.result_type(a.dtype, np.float32); w = (at - i).astype(kind)
        out = np.empty([n if d == ax else s for d, s in enumerate(a.shape)], a.dtype)
        for k in range(out.shape[0]):  # one slice at a time: no second copy as floats
            if ax == 0:
                v = a[i[k]] * (1 - w[k]) + a[j[k]] * w[k]
            else:
                ww = w[:, None] if ax == 1 else w
                v = np.take(a[k], i, axis=ax - 1) * (1 - ww) + np.take(a[k], j, axis=ax - 1) * ww
            out[k] = np.rint(v) if a.dtype.kind in "iu" else v
        a = out
    return np.ascontiguousarray(a)


def looks_like_labels(a):
    """Few distinct whole numbers, with background (0) the most common value: a label volume rather than a tomogram.
    Floats count when they are whole numbers above 1 (labels saved as float32); a 0/1 float mask stays a score map."""
    sub = a[::max(1, a.shape[0] // 16), ::7, ::7]
    if not np.issubdtype(a.dtype, np.integer) and not (np.isfinite(sub).all() and np.array_equal(sub, np.rint(sub)) and sub.max() > 1):
        return False
    vals, counts = np.unique(sub, return_counts=True)
    if not (vals[counts.argmax()] == 0 and counts.max() >= 0.3 * sub.size):
        return False
    return len(vals) <= 64 or _patches_of_one_number(a)


def _patches_of_one_number(a):
    """Many numbers (an instance segmentation): labels are patches of one number, a tomogram is noise. Measured: label
    files 0.997 to 1.0 of neighbouring non-zero voxels equal, tomograms with a zero border at most 0.19 (denoised 8-bit)."""
    s = a[::max(1, a.shape[0] // 16)]
    left, right = s[:, :, :-1], s[:, :, 1:]; both = (left != 0) & (right != 0)
    return bool(both.any()) and float((left[both] == right[both]).mean()) >= 0.8


def score_scale(a):
    """Value meaning 'certain' in a per-structure score volume (easymode: int8 x127, uint16 x255, float32 0-1)."""
    sub = a[::max(1, a.shape[0] // 16), ::5, ::5]; mx = float(sub.max()) if sub.size else 1.0
    if np.issubdtype(a.dtype, np.integer):
        return 1.0 if mx <= 1 else 127.0 if a.dtype == np.int8 else 255.0
    return 1.0 if mx <= 1.5 else mx


def guess_kind(a, stem, have_tomo, nvol):
    """What a volume given without a role probably is: "tomogram", "labels" or "scores" (an easymode / Ais score map)."""
    scores, labels = looks_like_scores(a), looks_like_labels(a)
    binary = float(a[::max(1, a.shape[0] // 16), ::7, ::7].max()) <= 1  # a 0/1 mask works as a score map too
    named = "__" in stem  # easymode / Ais: <tomogram>__<feature>.mrc
    if scores and (not labels or (binary and named)) and (named or have_tomo or nvol > 1):
        return "scores"
    return "labels" if labels else "tomogram"


def looks_like_scores(a):
    """Non-negative, bounded, and mostly near zero: a probability-like map rather than a tomogram."""
    sub = a[::max(1, a.shape[0] // 16), ::7, ::7]
    lo, hi = float(sub.min()), float(sub.max())
    if lo < 0 or hi > (255 if np.issubdtype(a.dtype, np.integer) else 1.0):
        return False
    return float((sub < 0.1 * score_scale(a)).mean()) > 0.5


def regrid(a, shape, src, log=print):
    """Bring a score volume made at another binning of the same field of view onto the tomogram grid."""
    fac = np.array(shape, float) / np.array(a.shape, float)
    if fac.max() / fac.min() > 1.03:
        raise UserError(f"{src}: its grid is {a.shape[2]} x {a.shape[1]} x {a.shape[0]} voxels but the tomogram is "
                        f"{shape[2]} x {shape[1]} x {shape[0]}, and the proportions differ, so it is not the same volume.")
    from scipy.ndimage import zoom
    log(f"{src}: resampling {a.shape[::-1]} -> {tuple(shape)[::-1]} (same field of view at a different binning)")
    # (grid_mode: voxel k of the smaller grid covers the voxels k fac .. (k + 1) fac - 1 of the larger one; without it the
    # outer voxels were lined up instead, and structures away from the middle were drawn (fac - 1) / 2 voxels off)
    out = zoom(a.astype(np.float32), fac, order=1, mode="nearest", grid_mode=True)
    res = np.zeros(shape, np.float32); sl = tuple(slice(0, min(o, t)) for o, t in zip(out.shape, shape)); res[sl] = out[sl]
    return res


def write_mrc(path, arr, vox):
    """vox: the voxel size in Å, or its sizes along x, y and z."""
    import mrcfile
    with mrcfile.new(path, overwrite=True) as m:
        m.set_data(arr)
        if vox:
            m.voxel_size = (vox, vox, vox) if np.isscalar(vox) else tuple(float(v) for v in vox)


def sidecar_classes(path):
    """Names and colours for a label volume from '<file>.json' or 'classes.json' beside it: {"1": {"name": ..., "color": ...}}."""
    for cand in (os.path.splitext(path)[0] + ".json", os.path.join(os.path.dirname(path), "classes.json")):
        if os.path.isfile(cand):
            try:
                d = read_json(cand); out = {}
                for k, v in d.items() if isinstance(d, dict) else ():  # {"1": "membrane"} is understood too; other entries are skipped
                    if str(k).strip().isdigit() and isinstance(v, (str, dict)):
                        v = {"name": v} if isinstance(v, str) else v
                        out[int(k)] = {kk: str(v[kk]) for kk in ("name", "color") if isinstance(v.get(kk), (str, int, float))}
                return out
            except Exception as exc:
                print(f"  note: could not read {cand} ({exc})")
    return {}


SOFTEN = (("off", 0), ("a little", 1), ("more", 2), ("much", 3))
FLAT = 4  # 3.6 (R21): "flat sheet, even thickness" (flat_membrane.py), with classes[key]["flat"] = its settings
SURFACES = SOFTEN + (("flat sheet, even thickness (a model)", FLAT),)
SOFTEN_SIGMA = {1: 0.7, 2: 1.0, 3: 1.4}  # voxels; with 1.4 a membrane 2 voxels thick still stays whole (1 voxel: up to 0.6)
SOFTEN_STEPS = {1: 30, 2: 60, 3: 120}    # extra smoothing steps (they do not shrink the surface)


def _keep_thin(m, g):
    """The blurred mask g, with the parts the blur would lose put back: thin sheets, thin rods and small objects. Voxels
    of the mask that end up more than one voxel away from what the blur keeps are lost parts (a bump on a surface is
    within one voxel of it, so bumps still go). Those parts get a much lighter blur instead, joined to what was kept."""
    from scipy import ndimage
    kept = g > 0.5
    lost = m & ~kept
    if not lost.any():
        return g
    near = ndimage.binary_dilation(kept, structure=np.ones((3, 3, 3), bool))
    far = lost & ~near
    if not far.any():
        return g
    back = ndimage.binary_dilation(far, structure=np.ones((3, 3, 3), bool), iterations=2, mask=lost)  # up to the kept part
    light = ndimage.gaussian_filter(back.astype(np.float32), 0.5) * KEEP_GAIN
    return np.maximum(g, light)


KEEP_GAIN = 1.8  # a single voxel blurred by 0.5 peaks at 0.32: x 1.8 keeps it above the surface level (0.5)


def surface(mask, off_zyx, smooth, step, soften=0, full_shape=None, flat=None):
    """Smoothed isosurface of a boolean (z,y,x) array, returned in (x,y,z) voxel coordinates.
    soften (1..3): the mask is blurred a little before the surface is made, which takes away the bumps and ridges a
    segmentation leaves on membranes far better than more smoothing steps (they keep the voxel layers). full_shape
    (the whole grid): where the structure is cut by the edge of the grid, the blur does not pull it back from there."""
    import pyvista as pv
    from skimage.measure import marching_cubes
    from .diagnose import use_threads
    use_threads()  # 3.7 2.3: VTK's filters (smoothing, normals) on all cores
    if int(soften or 0) == FLAT:  # 3.6: a smooth sheet of even thickness, gaps filled (flat_membrane.py)
        from .flat_membrane import flat_surface
        return flat_surface(mask, off_zyx, full_shape, flat, smooth, step)
    sig = SOFTEN_SIGMA.get(int(soften or 0), 0.0)
    if sig <= 0:
        sub = np.pad(mask.astype(np.float32), 1); pad = 1  # pad closes surfaces at the volume edge
    else:
        from scipy import ndimage
        pad = 1 + int(np.ceil(3 * sig)); off = [int(o) for o in off_zyx]
        at_edge = [((o <= 0), full_shape is not None and o + n >= full_shape[i]) for i, (o, n) in enumerate(zip(off, mask.shape))]
        # at the grid's edge the structure goes on (copied outwards) while it is blurred; elsewhere there is nothing
        sub = np.pad(mask.astype(np.float32), [(pad if lo else 0, pad if hi else 0) for lo, hi in at_edge], mode="edge")
        sub = np.pad(sub, [(0 if lo else pad, 0 if hi else pad) for lo, hi in at_edge])
        sub = _keep_thin(sub > 0.5, ndimage.gaussian_filter(sub, sig))
        sub[[0, -1], :, :] = 0; sub[:, [0, -1], :] = 0; sub[:, :, [0, -1]] = 0  # closed surfaces
    try:
        v, f, _, _ = marching_cubes(sub, 0.5, step_size=step)
    except (ValueError, RuntimeError):
        return None
    v = v + np.asarray(off_zyx, np.float32) - float(pad)
    if sig > 0:  # what went on past the grid's edge is laid flat onto it, as without the blur
        hi = np.asarray(full_shape if full_shape is not None else np.asarray(off_zyx) + mask.shape, np.float32) - 0.5
        v = np.clip(v, -0.5, hi)
    v = v[:, ::-1].astype(np.float32)
    pd = pv.PolyData(v, np.hstack([np.full((len(f), 1), 3), f[:, ::-1]]).ravel())
    smooth = int(smooth) + SOFTEN_STEPS.get(int(soften or 0), 0)
    if smooth > 0:
        pd = pd.smooth_taubin(n_iter=int(smooth), pass_band=0.1)  # removes voxel steps without shrinking thin features
    # marching cubes already winds every face the same way, so the slow consistent-normals pass is left out (3.7 2.2,
    # R26: 1.4 s -> 0.2 s on a large membrane, same faces); flat sheets keep it (flat_membrane.py)
    return pd.compute_normals(auto_orient_normals=False, consistent_normals=False, split_vertices=False)


def binned_shape(shape, b):
    """Grid (nz, ny, nx) after "Open smaller" by b (3.6): whole blocks of b voxels in each direction."""
    return tuple(max(1, int(n) // int(b)) for n in shape) if b > 1 else tuple(shape)


def bin_volume(arr, b, average=False):
    """The volume at 1/b size in each direction (3.6 "Open smaller"), as a new compact array: the mean of each
    b x b x b block (average=True, for the tomogram; its data type is kept) or every b-th voxel (labels, scores)."""
    if b <= 1:
        return arr
    nz, ny, nx = binned_shape(arr.shape, b)
    if not average:
        return np.ascontiguousarray(arr[:nz * b:b, :ny * b:b, :nx * b:b])
    if min(arr.shape) < b:  # (thinner than one block: its last slices stand for the missing ones)
        arr = np.pad(arr, [(0, max(0, b - n)) for n in arr.shape], mode="edge")
    out = np.zeros((nz, ny, nx), np.float32)
    for z in range(b):  # one slice of the block at a time: no float copy of the whole volume
        sub = arr[z:nz * b:b, :ny * b, :nx * b].astype(np.float32)
        out += sub.reshape(nz, ny, b, nx, b).sum(axis=(2, 4))
    out /= b ** 3
    if arr.dtype.kind in "iu":
        info = np.iinfo(arr.dtype); out = np.clip(np.rint(out), info.min, info.max).astype(arr.dtype)
    return out


def missing_voxels(a):
    """How many voxels of a tomogram hold no number (NaN) or an infinite one."""
    if a.dtype.kind != "f" or not a.size or np.isfinite(a.min()) and np.isfinite(a.max()):
        return 0
    return int(sum(a[z].size - np.count_nonzero(np.isfinite(a[z])) for z in range(a.shape[0])))


def greys(v, lo, hi, invert=False):
    """Grey levels (uint8) of tomogram values between lo and hi; voxels that hold no number are black."""
    v = np.asarray(v); bad = ~np.isfinite(v) if v.dtype.kind == "f" else None
    if bad is not None and bad.any():
        v = np.where(bad, lo, v)
    else:
        bad = None
    g = np.clip((v - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8)
    g = 255 - g if invert else g
    if bad is not None:
        g[bad] = 0
    return g


class Dataset:
    """Optional tomogram plus structures from any number of segmentation sources.

    A structure is one label of one source (a label volume, or one thresholded score volume). Each has an internal
    integer id (k, used by the renderer) and a stable key "<source key>#<label>" that the settings use."""
    def __init__(self, smooth=15, step=1):
        self.tomo = None; self.vox = None; self._shape = None
        self._tomo_vox = self._seg_vox = None  # each source's own voxel size: the tomogram's wins
        self.tomo_name = self.seg_name = ""; self.tomo_version = None
        self.missing = 0  # voxels of the tomogram that hold no number (NaN, infinite): drawn black, left out of the contrast
        self.flip = ()  # axes of the volume shown flipped (3.5): a subset of "x", "y", "z"
        self.stretch = None     # 24 Dec 2026: how much (z, y, x) are drawn out so that unequal voxels become cubes (equal_voxels)
        self.file_sizes = None  # the voxel sizes (x, y, z) in Å in the files, when they are not the same
        self.classes, self.bbox, self.meshes, self.scores, self._comp, self._lev = {}, {}, {}, {}, {}, {}
        self._files = {}       # structure id -> (its source's array as in the file, "Open smaller"), when shown flipped or smaller
        self._labels = {}      # structure id -> (label array of its source, label value)
        self._models = {}      # PLAN-3.7 14: structure id -> (cropped mask z, y, x; offset z, y, x; drawn mesh) of a model
        self.model_info = {}   # 2026-12-13: structure id -> (the model's settings, Å per voxel) for its close-up detail
        self._mesh_cache = {}  # _cache_key() -> surface, kept while sources change
        self._piece_cache = {}  # 3.7 1.2: objects cut out of a flat sheet, (sheet key, objects, kind) -> (sheet, piece)
        self._mesh_lock = threading.Lock()  # surfaces and paths are also made in worker threads of the window: frozen()
        self.smooth, self.step = smooth, step
        self.params = {}       # structure key -> {"min_object_voxels": N, "smoothing": iterations, "soften": 0..3} (the user's choices)
        self.removed = set()   # PLAN-3.7 5.3: keys of structures removed from the project: no surface is made for them
        self.path_cache = {}   # camera paths along structures (paths.centre_line), computed once per change
        self.path_async = False  # the window computes missing paths in a worker thread instead of in build_plan
        self._fp = None        # (versions and flip, fingerprint()) of the voxels it was worked out for

    def frozen(self):
        """This dataset as it is now, for work that may last while the data changes (worker threads): keys, voxels, boxes and
        grid that belong together. Nothing is copied, because these dicts are never changed but replaced, all of them at once
        under _mesh_lock. Its caches of objects and paths are those of now, so a late result never reaches newer data."""
        with self._mesh_lock:
            return copy.copy(self)

    FINGERPRINT_VOXELS = 1_000_000

    def fingerprint(self):
        """What a movie shows of the data, to tell whether an interrupted movie can be continued (encode.settings_hash):
        the grid, the voxel size, the voxel count of each label structure, and about a million voxels of the tomogram and of
        each segmentation, taken as arr[::s, ::s, ::s] (nothing else is copied). The same voxels loaded again give the same
        answer. Thresholds and the flip are in the settings. Kept until the voxels or the flip change."""
        key = (self.tomo_version, tuple(sorted({str(c["data"]) for c in self.classes.values()})), self.flip, self.stretch)
        if self._fp is not None and self._fp[0] == key:
            return self._fp[1]
        counts = {c["key"]: c["voxels"] for c in self.classes.values() if c["kind"] == "label"}
        h = hashlib.sha256(json.dumps(dict(shape=self.shape, vox=self.vox, counts=counts), sort_keys=True, default=str).encode())
        arrays = {id(a): a for a in [lab for lab, _ in self._labels.values()] + [f["arr"] for f in self.scores.values()]}
        for a in ([self.tomo] if self.tomo is not None else []) + list(arrays.values()):
            s = max(1, round((a.size / self.FINGERPRINT_VOXELS) ** (1 / 3)))
            sample = np.ascontiguousarray(a[::s, ::s, ::s])
            h.update(f"{sample.dtype.str}{sample.shape}".encode()); h.update(sample.tobytes())
        self._fp = (key, h.hexdigest()[:16])
        return self._fp[1]

    @property
    def shape(self):
        """Grid (nz, ny, nx) of everything shown: the tomogram's, or else the segmentation's."""
        return tuple(self.tomo.shape) if self.tomo is not None else self._shape

    def set_tomogram(self, arr, vox, name):
        self._tomo_vox = vox if arr is not None else None; self.vox = self._tomo_vox or self._seg_vox
        self.tomo_version = new_version() if arr is not None else None
        if arr is None:
            self.tomo = None; self._lev = {}; self.tomo_name = ""; self.missing = 0
            return
        # 3.6: whole numbers (8-, 16-, 32-bit) and float32 are kept as they are; only the slice drawn is converted.
        # An 8-bit 1.5 GB tomogram took 6 GB as float32.
        keep = (arr.dtype.kind in "iu" and arr.dtype.itemsize <= 4) or arr.dtype == np.float32
        self.tomo = arr if keep else np.asarray(arr, dtype=np.float32)
        self._lev = {}; self.tomo_name = name; self.missing = missing_voxels(self.tomo)

    def has_seg(self):
        return bool(self.classes)

    def id_of(self, ref):
        """Structure id from an id, a number given as text, or a stable key; None if there is no such structure."""
        if isinstance(ref, (int, np.integer)):
            return int(ref) if int(ref) in self.classes else None
        if isinstance(ref, str):
            if ref.isdigit():
                return int(ref) if int(ref) in self.classes else None
            for k, c in self.classes.items():
                if c["key"] == ref:
                    return k
        return None

    def key_of(self, k):
        return self.classes[k]["key"]

    def mask(self, k, sl=None):
        if k in self._models:  # PLAN-3.7 14: a model's cropped mask, read through its offset
            return self._model_mask(k, sl)
        if k in self.scores:
            f = self.scores[k]; a = f["arr"] if sl is None else f["arr"][sl]
            return a >= f["thr"] * f["scale"]
        lab, v = self._labels[k]
        return (lab if sl is None else lab[sl]) == v

    def _model_mask(self, k, sl):
        crop, off, _m = self._models[k]; shape = self._shape
        sl = tuple(sl or ()) + (slice(None),) * (3 - len(sl or ()))
        rng = [s.indices(n)[:2] for s, n in zip(sl, shape)]
        out = np.zeros([b - a for a, b in rng], bool)
        src = [(max(a, o), min(b, o + n)) for (a, b), o, n in zip(rng, off, crop.shape)]
        if all(b > a for a, b in src):
            out[tuple(slice(a - r[0], b - r[0]) for (a, b), r in zip(src, rng))] = \
                crop[tuple(slice(a - o, b - o) for (a, b), o in zip(src, off))]
        return out

    @staticmethod
    def label_stats(lab):
        """(voxel count per label, bounding box per label) of a label volume."""
        from scipy import ndimage
        mx = int(lab.max()) if lab.size else 0
        # 3.6: counted in chunks and boxes found on the volume's own integer type: the int64 and int32 copies of a
        # 1.5 GB segmentation needed about 6 GB for a moment and took 3 s
        counts = np.zeros(mx + 1, np.int64); flat = lab.reshape(-1); step = 1 << 24
        for i in range(0, flat.size, step):
            counts += np.bincount(flat[i:i + step], minlength=mx + 1)[:mx + 1]
        native = lab if lab.dtype.kind in "iu" and lab.dtype.itemsize <= 4 else lab.astype(np.int32)
        boxes = ndimage.find_objects(native, max_label=max(mx, 1))
        return counts, boxes

    def set_segmentation(self, sources, vox=None, keep_background=False, shape=None):
        """sources: list of dicts in display order, each either
             dict(kind="labels", key, title, arr (int label volume on the grid), classes {label: {name, color}}), or
             dict(kind="scores", key, title, arr, scale, thr, name, color) for one easymode / Ais score volume.
        A label source may carry "_stats" = label_stats(arr); it is computed and stored there when missing. "version" names
        the voxels in arr (new_version()); together with the flip it is the "data" of each structure."""
        structs, bbox, scores, labels, models, info, files = {}, {}, {}, {}, {}, {}, {}
        k = 0
        for src in sources:
            if src.get("version") is None:
                src["version"] = new_version()
            data = (src["version"], self.flip) + ((self.stretch,) if self.stretch else ())
            if src["kind"] == "model":  # PLAN-3.7 14: one structure, drawn from its own mesh, a cropped mask for the rest
                if src.get("mask") is None:
                    continue
                k += 1; crop, off = src["mask"], tuple(int(v) for v in src["off"])
                structs[k] = dict(key=f"{src['key']}#1", name=src["name"], color=src.get("color") or PALETTE[(k - 1) % len(PALETTE)],
                                  kind="model", background=False, hidden=False, named=True, voxels=int(crop.sum()), label=1,
                                  source=src["key"], source_title=src.get("title", ""), data=data)
                bbox[k] = tuple(slice(o, o + n) for o, n in zip(off, crop.shape)); models[k] = (crop, off, src["mesh"])
                info[k] = (src.get("settings"), src.get("vox"))  # 2026-12-13: for its close-up detail (model_detail)
                continue
            if src["kind"] == "scores":
                k += 1; files[k] = src.get("in_file"); scores[k] = dict(src)  # its own: the source's arr may be replaced while a worker reads this one
                voxels, bbox[k] = self._score_box(src, src["thr"])
                structs[k] = dict(key=f"{src['key']}#1", name=src["name"], color=src.get("color") or PALETTE[(k - 1) % len(PALETTE)],
                                  kind="score", threshold=float(src["thr"]), background=False, hidden=False, named=True,
                                  voxels=voxels, label=1, source=src["key"], source_title=src.get("title", ""), data=data)
                continue
            lab = src["arr"]
            if not np.issubdtype(lab.dtype, np.integer):
                lab = src["arr"] = np.rint(lab).astype(np.int16)
            if src.get("_stats") is None:
                src["_stats"] = self.label_stats(lab)
            counts, boxes = src["_stats"]; classes = src.get("classes") or {}
            for v in range(1, len(counts)):
                if counts[v] == 0:
                    continue
                k += 1
                c = dict(dict(name=f"class {v}", color=PALETTE[(v - 1) % len(PALETTE)]), **(classes.get(v) or {}))
                c.update(key=f"{src['key']}#{v}", voxels=int(counts[v]), kind="label", label=v, source=src["key"],
                         source_title=src.get("title", ""), data=data)
                c["background"] = bool((not keep_background) and (c["name"].lower() in ("background", "bg") or counts[v] > 0.5 * lab.size))
                c["hidden"] = c.get("visible") is False and not c["background"]  # switched off in Dragonfly
                c["named"] = c.get("named", True)
                structs[k] = c; bbox[k] = boxes[v - 1]; labels[k] = (lab, v); files[k] = src.get("in_file")
        with self._mesh_lock:
            self.classes, self.bbox, self.scores, self._labels, self._models = structs, bbox, scores, labels, models
            self.model_info = info; self._files = files
            self._shape = tuple(shape) if shape is not None else (tuple(sources[0]["arr"].shape) if sources else None)
            self.seg_name = ", ".join(s.get("title", "") for s in sources); self._seg_vox = vox; self.vox = self._tomo_vox or vox
            self._comp, self.path_cache, self.meshes = {}, {}, {}
            for k in structs:  # surfaces made earlier for the same structure are reused
                if structs[k]["key"] in self.removed:
                    continue
                m = models[k][2] if k in models else self._mesh_cache.get(self._cache_key(k))
                if m is not None:
                    self.meshes[k] = m

    def param(self, k, name):
        """A structure's surface setting: minimum object size (voxels), smoothing iterations, or soften (0..3)."""
        v = (self.params.get(self.classes[k]["key"]) or {}).get(name)
        if name == "smoothing":
            return int(self.smooth if v is None else v)
        if name == "detail":  # 3.6: 1 full, 2 half (surface made on every 2nd voxel: about 4 times fewer triangles)
            return 2 if v == 2 else int(self.step)
        if name == "flat":  # 3.6: the flat-sheet settings (only used with soften FLAT)
            from .flat_membrane import key
            return key(v)
        return int(v or 0)

    def _cache_key(self, k, soften=None, params=None):
        """The data and the settings a surface is made with. soften: another level than the structure's own (a part's own,
        3.5); params: {"min_object_voxels", "smoothing", "soften"} wanted instead of the current ones."""
        c = self.classes[k]; p = params or {}
        mov = int(p["min_object_voxels"]) if "min_object_voxels" in p else self.param(k, "min_object_voxels")
        sm = int(p["smoothing"]) if "smoothing" in p else self.param(k, "smoothing")
        so = int(soften) if soften is not None else int(p["soften"]) if "soften" in p else self.param(k, "soften")
        st = (2 if p["detail"] == 2 else int(self.step)) if "detail" in p else self.param(k, "detail")
        if so == FLAT:  # 3.6: the flat-sheet settings belong to the surface too
            from .flat_membrane import key
            return (c["key"], c["data"], c.get("threshold"), mov, sm, so, st, key(p["flat"]) if "flat" in p else self.param(k, "flat"))
        return (c["key"], c["data"], c.get("threshold"), mov, sm, so, st)

    MESH_CACHE = 48  # surfaces kept (with many structures: all four levels of each), so going back to one is instant

    def make_surface(self, ref, soften=None, params=None):
        """The surface of a structure (its number now, or its key) with its settings (or this soften level, or these
        settings), from the cache or made now; None for a structure that is not loaded. Does not change which surface is
        shown, so it may run in a worker thread while the window draws or the data changes; a worker gives the key."""
        ds = self.frozen(); k = ds.id_of(ref)
        if k is None:
            return None
        if k in ds._models:  # PLAN-3.7 14: a model's own surface (no soften levels, no flat sheet)
            return ds._models[k][2]
        ck = ds._cache_key(k, soften, params)
        with self._mesh_lock:
            if ck in self._mesh_cache:
                m = self._mesh_cache[ck] = self._mesh_cache.pop(ck)  # recently used
                return m
        sl = ds.bbox.get(k)
        if sl is None:
            return None
        specks, smooth, soft, step = ck[3:7]; flat = ck[7] if len(ck) > 7 else None
        mask = ds.kept_mask(k, sl, specks)
        m = self._surface_of(mask, [s.start for s in sl], smooth, soft, step, flat, ds._shape) if mask.any() else None
        with self._mesh_lock:
            self._mesh_cache[ck] = m
            most = max(self.MESH_CACHE, 4 * len(self.classes))
            if len(self._mesh_cache) > most:
                kept = {id(x) for x in list(self.meshes.values())}
                for old in [c for c, v in self._mesh_cache.items() if id(v) not in kept][:len(self._mesh_cache) - most]:
                    del self._mesh_cache[old]
        return m

    def _surface_of(self, mask, off, smooth, soften, step=None, flat=None, shape=None):
        """surface(), or the same surface kept on disk from an earlier session (3.6, surface_cache). shape: the grid the
        mask belongs to (a frozen() dataset's, for work in a worker thread); the current one when left out."""
        from . import surface_cache
        step = int(self.step if step is None else step); shape = self.shape if shape is None else tuple(shape)
        # flat sheets: "flat-2" since 3.7 3.1.4 (points merged in NumPy), so only they are made again, not every surface
        sett = (int(smooth), step, int(soften or 0)) + ((tuple(flat), "flat-2") if int(soften or 0) == FLAT else ())
        fp = surface_cache.fingerprint(mask, off, shape, sett)
        m = surface_cache.load(fp)
        if m is not None:
            self.disk_hits = getattr(self, "disk_hits", 0) + 1
            return m or None
        if int(soften or 0) == FLAT:  # 3.7 3.1 (R19): in the helper process, so a crash can't take the window down
            from . import flat_process
            from .flat_membrane import settings
            m = flat_process.make(mask, off, shape, flat, smooth, step, half=settings(flat)["half"])
        else:
            m = surface(mask, off, smooth, step, soften, shape, flat)
        self.built = getattr(self, "built", 0) + 1
        surface_cache.save(fp, m)
        return m

    def surface_ready(self, k, soften=None, params=None):
        if k in self._models:
            return True
        return self._cache_key(k, soften, params) in self._mesh_cache

    def needs_surface(self, k, params=None):
        """True when structure k is drawn and its surface (with these settings) has still to be made."""
        return self.bbox.get(k) is not None and (k in self.meshes or not self.classes[k]["background"]) and \
            not self.surface_ready(k, params=params)

    def set_params(self, k, **kw):
        """Change a structure's minimum object size and / or smoothing; rebuilds its surface. Returns True if it changed."""
        key = self.classes[k]["key"]; before = self._cache_key(k)
        cur = dict(self.params.get(key) or {}); cur.update({n: v for n, v in kw.items() if n in ("min_object_voxels", "smoothing", "soften", "detail", "flat")})
        with self._mesh_lock:
            self.params = {**self.params, key: cur}; self.path_cache = {}
        if self._cache_key(k) == before:
            return False
        had = self.meshes.pop(k, None) is not None
        cached = self._mesh_cache.get(self._cache_key(k))
        if cached is not None:
            self.meshes[k] = cached
        elif self._cache_key(k) in self._mesh_cache:
            pass  # nothing left with these settings
        elif had or not self.classes[k]["background"]:
            self._mesh(k, force=True)
        return True

    def kept_mask(self, k, sl, n=None):
        """The structure's voxels in sl, without connected objects smaller than its minimum object size (or n)."""
        m = self.mask(k, sl); n = self.param(k, "min_object_voxels") if n is None else int(n)
        if n > 1 and m.any():
            from scipy import ndimage
            lbl, cnt = ndimage.label(m, structure=np.ones((3, 3, 3), bool))
            sizes = np.bincount(lbl.ravel())
            small = sizes < n; small[0] = True
            m = ~small[lbl]
        return m

    @staticmethod
    def _score_box(src, thr):
        """(Number of voxels, box or None) of a score volume at this threshold."""
        from scipy import ndimage
        m = src["arr"] >= thr * src["scale"]; n = int(m.sum())
        return n, ndimage.find_objects(m.astype(np.uint8))[0] if n else None

    def set_threshold(self, k, thr):
        thr = min(0.99, max(0.01, float(thr)))
        voxels, box = self._score_box(self.scores[k], thr)
        with self._mesh_lock:
            self.scores = {**self.scores, k: dict(self.scores[k], thr=thr)}; self.bbox = {**self.bbox, k: box}
            self.classes = {**self.classes, k: dict(self.classes[k], threshold=thr, voxels=voxels)}
            self._comp = {j: v for j, v in self._comp.items() if j != k}; self.path_cache = {}
        self.meshes.pop(k, None); self._mesh(k)

    def _mesh(self, k, force=False):
        """Build the surface of structure k; background structures only when asked for (force)."""
        sl = self.bbox.get(k)
        if sl is None or (self.classes[k]["background"] and not force) or self.classes[k]["key"] in self.removed:
            return
        m = self.make_surface(k)
        if m is not None:
            self.meshes[k] = m

    def _flat_mesh(self, k, log):
        """A flat sheet while loading: in the helper, stopped by the job's Cancel. When it can't be made, the usual
        surface shows for now (the window offers the sheet again, with the memory question)."""
        from . import flat_process as fp
        name = self.classes[k]["name"]
        try:
            with fp.watch(progress=lambda t: log(f"{name}: " + t.replace("Making the flat sheet: ", "flat sheet, ")),
                          cancelled=getattr(log, "cancelled", None), name=name):
                self._mesh(k)
        except fp.FlatFailed as exc:
            log(str(exc) + " The usual surface is shown for now.")
            if self.classes[k]["key"] not in self.removed:
                m = self.make_surface(k, 0)
                if m is not None:
                    self.meshes[k] = m

    def build_meshes(self, log=print):
        """Surfaces of every shown structure, one after another, each kept on disk for the next time (3.6).
        Measured on a 1.5 GB session (15 structures): threads gave nothing (the libraries hold Python's lock) and
        separate processes were slower (51 s instead of 21 s) and needed far more memory; the disk cache brings a
        second opening from 28 s to 7 s."""
        import time
        todo = [k for k in self.classes if k not in self.meshes and self.bbox.get(k) is not None and not self.classes[k]["background"]
                and self.classes[k]["key"] not in self.removed]
        t0 = time.monotonic(); hits0 = getattr(self, "disk_hits", 0)
        for i, k in enumerate(todo, 1):
            if len(todo) > 1:  # 3.6: stages with times while loading
                log(f"building surfaces {i}/{len(todo)}: {self.classes[k]['name']} ... ({time.monotonic() - t0:.0f} s)")
            if self.param(k, "soften") == FLAT:  # a flat sheet: progress, Cancel; out of memory = the usual surface
                self._flat_mesh(k, log)
            else:
                self._mesh(k)
        hits = getattr(self, "disk_hits", 0) - hits0
        log(f"built {len(self.meshes)} surfaces in {time.monotonic() - t0:.1f} s" + (f" ({hits} kept from an earlier time)" if hits else ""))

    def forget(self, source_key):
        """Drop cached surfaces of a source that was removed."""
        with self._mesh_lock:
            for ck in [ck for ck in self._mesh_cache if ck[0].rsplit("#", 1)[0] == source_key]:
                del self._mesh_cache[ck]

    def levels(self, p_lo, p_hi):
        if self.tomo is None:
            return 0.0, 1.0
        key = (float(p_lo), float(p_hi))
        if key not in self._lev:
            sub = self.tomo[::max(1, self.tomo.shape[0] // 32), ::4, ::4]
            if self.missing:
                sub = sub[np.isfinite(sub)]
            lo, hi = np.percentile(sub, key) if sub.size else (0.0, 1.0)
            self._lev[key] = (float(lo), float(hi) if hi > lo else float(lo) + 1e-6)
        return self._lev[key]

    # connected objects inside a structure, for click-to-focus
    def in_file(self, k):
        """(a function (z0, z1) -> structure k's voxels in those slices of its file, the file's shape); shown flipped or smaller."""
        arr = self._files[k][0]; sc = self.scores.get(k)
        return ((lambda z0, z1: arr[z0:z1] >= sc["thr"] * sc["scale"]) if sc else (lambda z0, z1: arr[z0:z1] == self._labels[k][1])), arr.shape

    def components(self, k):
        ds = self.frozen()
        if k not in ds._comp:
            from scipy import ndimage
            if ds._files.get(k) is None:
                lbl, _ = ndimage.label(ds.mask(k, ds.bbox[k]), structure=np.ones((3, 3, 3), bool))
            else:  # (plan S-4: numbered as in the file)
                from .object_numbers import shown_labels
                inside, shape = ds.in_file(k); lbl = shown_labels(inside, shape, ds.bbox[k], ds._files[k][1], ds.flip, ds.stretch)
                if ds.stretch and k in ds.scores:  # (scores are mixed between voxels: the edge is not quite that of the file's voxels)
                    m = ds.mask(k, ds.bbox[k])
                    if (m & (lbl == 0)).any():
                        lbl = lbl[tuple(ndimage.distance_transform_edt(lbl == 0, return_distances=False, return_indices=True))] if lbl.any() else m.astype(np.int32)
                    lbl = np.where(m, lbl, 0)
            ds._comp[k] = (lbl, ndimage.find_objects(lbl), np.bincount(lbl.ravel()))
        return ds._comp[k]

    def pick_component(self, k, xyz, r=4):
        lbl, _, _ = self.components(k); sl = self.bbox[k]
        p = np.array([xyz[2] - sl[0].start, xyz[1] - sl[1].start, xyz[0] - sl[2].start])
        c = np.rint(p).astype(int); lo = np.maximum(c - r, 0); hi = np.minimum(c + r + 1, lbl.shape)
        if np.any(hi <= lo):
            return None
        win = lbl[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]; nzp = np.argwhere(win > 0)
        if not len(nzp):
            return None
        j = int(np.argmin(((nzp + lo - p) ** 2).sum(1)))
        return int(win[tuple(nzp[j])])

    def _comp_slices(self, k, cid):
        _, objs, _ = self.components(k)
        if cid < 1 or cid > len(objs) or objs[cid - 1] is None:
            raise KeyError(cid)
        return tuple(slice(o.start + b.start, o.stop + b.start) for o, b in zip(objs[cid - 1], self.bbox[k]))

    def comp_mesh(self, k, cid, soften=None, plain=False):
        """The surface of one connected object of structure k. A structure drawn as a flat sheet: the object's piece cut
        out of the structure's sheet (3.7 1.2, R10), so it matches the sheet; plain=True: its ordinary surface instead
        (drawn meanwhile in the window, until the piece is ready)."""
        if k in self._models:  # a model is one object: its own surface
            return self._models[k][2]
        so = self.param(k, "soften") if soften is None else int(soften)
        if so == FLAT and not plain:
            m = self.flat_piece(k, (int(cid),), soften=so)
            if m is not None:
                return m
        lbl, objs, _ = self.components(k); o = objs[cid - 1]; sl = self._comp_slices(k, cid)
        return surface(lbl[o] == cid, [s.start for s in sl], self.param(k, "smoothing"), 1, 0 if so == FLAT else so, self._shape)

    PIECE_CACHE = 64

    def _piece_key(self, k, cids, kind, soften=None):
        return (self._cache_key(k, soften), tuple(sorted(int(c) for c in cids)), kind)

    def piece_ready(self, k, cids, kind="item", soften=None):
        return self._piece_key(k, cids, kind, soften) in self._piece_cache

    def flat_piece(self, k, cids, kind="item", soften=None):
        """Objects cids of a structure drawn as a flat sheet, cut out of that sheet (3.7 1.2, R10): the sheet's triangles
        within (thickness + 2) voxels of the objects' voxels (kind "item"), or all the others (kind "rest": the sheet
        without them). The cut edges are closed, so the close-up cut can cap the piece. Cached per sheet and objects;
        may run in a worker thread (the window) and never rebuilds the sheet itself per object. None: nothing of the
        sheet is near the objects. soften: FLAT for a part that draws this structure as a flat sheet (3.7 3.3)."""
        import pyvista as pv
        from scipy import ndimage
        ds = self.frozen(); ck = ds._piece_key(k, cids, kind, soften)
        sheet = ds.make_surface(k, soften)
        with self._mesh_lock:
            hit = self._piece_cache.get(ck)
        if hit is not None and hit[0] is sheet:
            return hit[1]
        out = None
        if sheet is not None and sheet.n_cells:
            T = float(np.asarray(sheet.field_data["thickness"]).ravel()[0]) if "thickness" in sheet.field_data else 3.0
            reach = T + 2.0; pad = int(np.ceil(reach)) + 2
            lbl, _, _ = ds.components(k); sb = ds.bbox[k]; nz, ny, nx = ds._shape
            boxes = [ds._comp_slices(k, int(c)) for c in cids]
            lo = [max(0, min(b[i].start for b in boxes) - pad) for i in range(3)]
            hi = [min((nz, ny, nx)[i], max(b[i].stop for b in boxes) + pad) for i in range(3)]
            sub = np.zeros([h - l for l, h in zip(lo, hi)], bool)
            a = [max(l, s.start) for l, s in zip(lo, sb)]; b = [min(h, s.stop) for h, s in zip(hi, sb)]
            if all(x < y for x, y in zip(a, b)):
                part = lbl[tuple(slice(x - s.start, y - s.start) for x, y, s in zip(a, b, sb))]
                sub[tuple(slice(x - l, y - l) for x, y, l in zip(a, b, lo))] = np.isin(part, [int(c) for c in cids])
            P = np.asarray(sheet.points, np.float64)
            q = np.stack([P[:, 2] - lo[0], P[:, 1] - lo[1], P[:, 0] - lo[2]])
            inside = np.all((q >= 0) & (q <= np.array(sub.shape)[:, None] - 1), axis=0)
            near = np.zeros(len(P), bool)
            if sub.any() and inside.any():
                dist = ndimage.distance_transform_edt(~sub)
                near[inside] = ndimage.map_coordinates(dist, q[:, inside], order=1, mode="nearest") <= reach
            faces = np.asarray(sheet.faces).reshape(-1, 4)[:, 1:]
            keep = near[faces].all(axis=1)
            cells = np.nonzero(keep if kind == "item" else ~keep)[0]
            if len(cells):
                pd = sheet.extract_cells(cells).extract_surface().triangulate().clean()
                closed = pd.fill_holes(4.0 * max(ds._shape)).triangulate().clean()
                if closed.n_cells >= pd.n_cells:
                    pd = closed
                pd = pd.compute_normals(cell_normals=False, auto_orient_normals=False, consistent_normals=True, split_vertices=False)
                pd.field_data["thickness"] = np.array([T], np.float32)
                out = pd
        with self._mesh_lock:
            self._piece_cache[ck] = (sheet, out)
            while len(self._piece_cache) > self.PIECE_CACHE:
                self._piece_cache.pop(next(iter(self._piece_cache)))
        return out

    def targets_box(self, tgt, pad=True):
        """The box containing the boxes of every item of a close-up target (one or several objects / structures)."""
        from .storyboard import target_items
        items = target_items(tgt)
        if not items:
            raise KeyError("no target")
        boxes = [self.target_box({"class": k, "component": c}, pad) for k, c in items]
        return np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)

    def main_axis(self, tgt):
        """Unit vector along the longest direction of the voxels of a close-up's items (for the cross-section)."""
        from .storyboard import target_items
        pts = []
        for key, comp in target_items(tgt):
            k = self.id_of(key)
            if k is None:
                continue
            if comp is None:
                sl = self.bbox[k]; z, y, x = np.nonzero(self.mask(k, sl))
            else:
                lbl, _, _ = self.components(k); sl = self.bbox[k]; z, y, x = np.nonzero(lbl == int(comp))
            step = max(1, len(x) // 20000)
            pts.append(np.c_[x[::step] + sl[2].start, y[::step] + sl[1].start, z[::step] + sl[0].start])
        if not pts:
            return np.array([0.0, 0.0, 1.0])
        p = np.vstack(pts).astype(float); p -= p.mean(0)
        w, v = np.linalg.eigh(p.T @ p)
        a = v[:, -1]
        return a if a[2] >= 0 else -a

    def target_box(self, tgt, pad=True):
        """Padded (lo, hi) box in (x,y,z) voxels around a structure or one of its connected objects (pad=False: tight)."""
        k = self.id_of(tgt["class"])
        if k is None:
            raise KeyError(tgt["class"])
        if k in self._models and self._models[k][2] is not None and self._models[k][2].n_points:
            # 2026-12-16: a model is framed by its own surface (its voxel mask is clipped to the grid), closely
            b = np.asarray(self._models[k][2].bounds, float).reshape(3, 2); lo, hi = b[:, 0], b[:, 1]
            if not pad:
                return lo, hi
            c = (lo + hi) / 2
            return c - np.maximum((hi - lo) / 2 * 1.1, 1.5), c + np.maximum((hi - lo) / 2 * 1.1, 1.5)
        sl = self._comp_slices(k, int(tgt["component"])) if tgt.get("component") is not None else self.bbox[k]
        lo = np.array([sl[2].start, sl[1].start, sl[0].start], float); hi = np.array([sl[2].stop, sl[1].stop, sl[0].stop], float) - 1
        if not pad:
            return lo, hi
        c = (lo + hi) / 2
        half = np.maximum((hi - lo) / 2 * (1.35 if tgt.get("component") is not None else 1.05), 8.0)
        half[:2] = np.maximum(half[:2], 0.03 * max(self.shape))  # keep some context around very small objects
        return c - half, c + half
