"""Fitting a high-resolution structure into one segmented object by its shape (2026-12-14, the user's wish: load a
structure from anywhere, click the object it belongs to, then move it by hand if needed). No Qt.

The structure is blurred to about the segmentation's detail and put on the tomogram's grid; the score is a Dice overlap
with the object's mask (2 |A ∩ B| / (|A| + |B|)), on a slightly blurred mask while searching. Turns tried: the
structure's main axes onto the object's (4 hands x 24 turns about the longest axis) and uniformly random ones; the best
are refined by small random steps. Deterministic (fixed seeds). Tested on made-up objects: within 4° at 4 Å voxels; at
13.6 Å a small blob can come out end for end, so the other good fits are kept (`fits`)."""
import numpy as np

from . import models as M
from .common import UserError

RANDOM_TURNS = 1500
REFINE = 12            # how many of the best turns are refined
REFINE_STEPS = 220
MAX_VOXELS = 400_000   # above this (object or structure on the grid) both are worked out on a coarser grid
DISTINCT = 20.0        # degrees: fits closer than this to a better one are the same fit
SIZE_OFF = 1.33        # lengths differing more than this (either way) get a note
BINS = (2, 3, 4, 8)    # lengths differing by about one of these: perhaps the tomogram was binned after import
BIN_NEAR = 0.15        # (within 15 %)
NEAR_CLICK = 1.5       # an object longer than this times the structure: fitted only near the click
NEAR_REACH = 0.75      # (within this times the structure's length of the click)


def resolution_for(vox):
    """The blur that makes a structure look like a segmentation on this grid (Å)."""
    return max(15.0, 2.0 * float(vox))


def structure_points(mf, look, vox):
    """Points (Å, minus the model's centre) inside the structure blurred to about the segmentation's detail, about
    one per voxel of the tomogram."""
    look = dict(look or {})
    if mf.kind == "atoms":
        look["resolution"] = resolution_for(vox)
    g, lo, step, level = M.field(mf, look)
    stride = max(1, int(round(float(vox) / float(step[0]))))
    gs = g[::stride, ::stride, ::stride]
    ijk = np.argwhere(gs >= level)[:, ::-1] * stride  # (x y z grid index)
    if not len(ijk):
        raise UserError("The model has nothing inside its surface to fit. For a density map, lower its Contour in the model's settings.")
    return lo + ijk * np.asarray(step) - mf.centre()


def object_mask(ds, k, cid):
    """(bool mask z y x, offset z y x) of object cid of structure k."""
    lbl, objs, _n = ds.components(k)
    if cid is None or cid < 1 or cid > len(objs) or objs[cid - 1] is None:
        raise UserError("No object there: click on a structure.")
    o = objs[cid - 1]; b = ds.bbox[k]
    pad = 4
    sl = tuple(slice(max(0, s.start - pad), min(n, s.stop + pad)) for s, n in zip(o, lbl.shape))
    off = np.array([s.start + bb.start for s, bb in zip(sl, b)])
    return np.ascontiguousarray(lbl[sl] == cid), off


def _length(pts):
    """The longest extent (4 standard deviations along the main axis), in the points' units."""
    if len(pts) < 4:
        return 0.0
    w = np.linalg.eigvalsh(np.cov(np.asarray(pts, float).T))
    return 4.0 * float(np.sqrt(max(w[-1], 0.0)))


class _Scorer:
    def __init__(self, P, mask, vox):
        from scipy import ndimage
        self.P, self.vox, self.mask = P, float(vox), mask
        self.soft = ndimage.gaussian_filter(mask.astype(np.float32), 1.0)
        self.nB = float(mask.sum())
        zyx = np.argwhere(mask)[:, ::-1].astype(float)
        self.cB = zyx.mean(0)
        w, v = np.linalg.eigh(np.cov(zyx.T)); ax = v[:, ::-1].copy()
        if np.linalg.det(ax) < 0:
            ax[:, 2] *= -1
        self.axesB = ax
        self.Pm = P.mean(0)
        self.shape = np.array(mask.shape[::-1])

    def centre_for(self, R):
        return self.cB - (self.Pm @ R.T) / self.vox

    def score(self, R, c, hard=False):
        ij = np.rint(self.P @ R.T / self.vox + c).astype(np.int64)
        ok = np.all((ij >= 0) & (ij < self.shape), 1)
        vol = self.mask if hard else self.soft
        inter = float(vol[ij[ok, 2], ij[ok, 1], ij[ok, 0]].sum())
        if hard:
            nA = len(np.unique(ij[:, 0] + 1_000_003 * (ij[:, 1] + 1_000_003 * ij[:, 2])))
        else:
            nA = len(self.P)
        return 2.0 * inter / (nA + self.nB)

    def inside(self, R, c):
        """The share of the structure's voxels inside the object (0..1)."""
        ij = np.unique(np.rint(self.P @ R.T / self.vox + c).astype(np.int64), axis=0)
        ok = np.all((ij >= 0) & (ij < self.shape), 1)
        return float(self.mask[ij[ok, 2], ij[ok, 1], ij[ok, 0]].sum()) / max(len(ij), 1)


def _random_turns(n, seed):
    from scipy.spatial.transform import Rotation
    return list(Rotation.random(n, random_state=seed).as_matrix())


def _about(axis, deg):
    from scipy.spatial.transform import Rotation
    return Rotation.from_rotvec(np.radians(deg) * np.asarray(axis, float)).as_matrix()


def angle_between(R1, R2):
    c = (np.trace(np.asarray(R1).T @ np.asarray(R2)) - 1.0) / 2.0
    return float(np.degrees(np.arccos(np.clip(c, -1.0, 1.0))))


def _candidates(S):
    w, v = np.linalg.eigh(np.cov((S.P - S.Pm).T)); A = v[:, ::-1].copy()
    out = []
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        Am = A * np.array([sx, sy, 1.0]); Am[:, 2] = np.cross(Am[:, 0], Am[:, 1])
        R0 = S.axesB @ Am.T  # (Am is orthonormal: its inverse is its transpose)
        for a in range(0, 360, 15):
            out.append(_about(S.axesB[:, 0], a) @ R0)
    return out + _random_turns(RANDOM_TURNS, 0)


def _refine(S, R, c, seed):
    rng = np.random.default_rng(seed); best = S.score(R, c)
    for i in range(REFINE_STEPS):
        t = 1.0 - i / REFINE_STEPS
        R2 = _about(rng.normal(0, 1, 3) / np.sqrt(3), rng.normal(0, 6 * t + 0.5)) @ R
        c2 = c + rng.normal(0, 1.5 * t + 0.2, 3)
        s = S.score(R2, c2)
        if s > best:
            R, c, best = R2, c2, s
    return R, c, best


def near_click(mask, offset, point, reach):
    """(mask, offset) cut down to a box of half-width `reach` voxels around `point` (grid x y z), or as they are when
    the box would hold almost nothing of the object."""
    p = np.asarray(point, float)[::-1] - np.asarray(offset, float)  # (z y x in the crop)
    r = int(np.ceil(reach))
    sl = tuple(slice(max(0, int(np.floor(c)) - r), min(n, int(np.ceil(c)) + r + 1)) for c, n in zip(p, mask.shape))
    if any(s.stop - s.start < 2 for s in sl):
        return mask, offset
    sub = mask[sl]
    if sub.sum() < 4:
        return mask, offset
    return np.ascontiguousarray(sub), np.asarray(offset) + np.array([s.start for s in sl])


def fit_into(mf, look, mask, offset, vox, cancelled=None, point=None):
    """The structure fitted into one object: {"fits": [{centre (grid x y z), rot (quaternion), match 0..1}, ...] best
    first, up to 3 different ones; "inside" = the share of the structure inside the object; "note": a size warning or ""; "lengths": (structure, object) in nm; "near": True
    when only the part of the object near `point` (grid x y z, the click) was used}.
    2026-12-14: an object much longer than the structure (a membrane, a long fibre) is fitted near the click: its
    middle may be far away, or empty (the inside of a cell)."""
    from . import orient
    vox = float(vox)
    P = structure_points(mf, look, vox)
    Ls = _length(P) / 10.0; Lo = _length(np.argwhere(mask)) * vox / 10.0
    near = point is not None and Lo > NEAR_CLICK * Ls
    if near:
        mask, offset = near_click(mask, offset, point, NEAR_REACH * Ls * 10.0 / vox + 2)
    f = 1
    while max(int(mask[::f, ::f, ::f].sum()), len(P) // (f ** 3)) > MAX_VOXELS and f < 8:
        f += 1
    mk = np.ascontiguousarray(mask[::f, ::f, ::f]) if f > 1 else mask
    if mk.sum() < 4:
        raise UserError("That object is too small to fit a model into. Click a larger one, or Shift-click to put the model there.")
    S = _Scorer(P, mk, vox * f)
    cands = _candidates(S)
    scored = []
    for i, R in enumerate(cands):
        if cancelled and i % 200 == 0 and cancelled():
            raise UserError("Cancelled: the model was not moved.")
        scored.append((S.score(R, S.centre_for(R)), i))
    scored.sort(reverse=True)
    top = []
    for j, (_s, i) in enumerate(scored[:REFINE]):
        R = cands[i]; top.append(_refine(S, R, S.centre_for(R), seed=j + 1))
    top.sort(key=lambda x: -x[2])
    distinct = []
    for R, c, s in top:
        if all(angle_between(R, R2) > DISTINCT for R2, _c, _s in distinct):
            distinct.append((R, c, s))
    fits = []
    for R, c, _s in distinct[:3]:
        centre = np.asarray(c) * f + np.asarray(offset[::-1], float)  # (crop voxels x y z → grid)
        fits.append(dict(centre=[round(float(v), 3) for v in centre],
                         rot=[round(float(v), 6) for v in orient.from_matrix(R)],
                         match=round(float(S.score(R, c, hard=True)), 3), inside=round(S.inside(R, c), 3)))
    fits.sort(key=lambda d: -d["match"])
    note = ""
    if Ls > SIZE_OFF * Lo:
        note = f"The model is {Ls:.0f} nm long, the object {Lo:.0f} nm: part of the model is outside it."
    elif Lo > SIZE_OFF * Ls:
        note = f"The model is {Ls:.0f} nm long, the object {Lo:.0f} nm: it fills only part of the object."
    if note and not near:  # (a long fibre or a membrane says nothing about binning)
        note += binned_hint(Ls, Lo)
    if near:
        note = (f"The object is much longer than the model ({Lo:.0f} nm, the model {Ls:.0f} nm): it was "
                "fitted near your click.")
    return dict(fits=fits, note=note, lengths=[round(Ls, 1), round(Lo, 1)], near=near)


def binned_hint(a, b):
    """A hint when two lengths differ by about a binning factor (2, 3, 4, 8): the voxel size may be the unbinned one
    (2026-12-14: a session said 0.4 nm for a tomogram binned by 4)."""
    if a <= 0 or b <= 0:
        return ""
    r = max(a, b) / min(a, b)
    for n in BINS:
        if abs(r - n) <= BIN_NEAR * n:
            return (f" They differ by about {n}×: if the tomogram was binned after import, check its voxel size (Data "
                    "step, Scale).")
    return ""


def end_for_end(place, mf, look=None):
    """The place turned half way round about a line square to the structure's longest direction, through its middle."""
    from . import orient
    a, _ext = M.long_axis(mf, look)
    p = np.cross(a, [1.0, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1.0, 0]); p /= np.linalg.norm(p)
    R = M.rot_of(place) @ (2.0 * np.outer(p, p) - np.eye(3))
    out = dict(place or {}); out["rot"] = [round(float(v), 6) for v in orient.from_matrix(R)]
    out.setdefault("centre", [0.0, 0.0, 0.0])
    return out
