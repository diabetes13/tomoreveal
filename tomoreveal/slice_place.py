"""Where the tomogram slice is (plan fix3, S-2): one answer for the reveal, the cuts, the arrows and the depth effects. In a
frame the slice lies across Z (at "k"), across X or Y ("ax", "ak"), or, in a slide at an angle ("ax": "any"), on a plane at
right angles to "an", "ak" voxels from the middle of the volume. Without VTK, but for the mixin AngleSlice (the section of
a slide at an angle)."""
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import cuts as cutm

AT_AN_ANGLE = "any"
MOST_THREADS = 8


def at_an_angle(s):
    return s.get("ax") == AT_AN_ANGLE and s.get("an") is not None


def plane(s, shape):
    """(n, d): the slice of frame s is where p · n = d (p: voxels x, y, z; n: a unit vector, towards what is revealed)."""
    if at_an_angle(s):
        n = np.asarray(s["an"], float); n = n / (np.linalg.norm(n) or 1.0)
        return n, float(cutm.middle(shape) @ n) + float(s["ak"])
    i = "xy".index(s["ax"]) if s.get("ax") in ("x", "y") else 2
    n = np.zeros(3); n[i] = 1.0
    return n, float(s["k"] if i == 2 else s["ak"])


def beyond(s, shape, p):
    """How far (voxels) point p lies beyond the slice; a structure is revealed from 0.5 on (between two slices)."""
    n, d = plane(s, shape)
    return float(np.asarray(p, float) @ n) - d


def frame_cuts(spec, s, ds, clip):
    """The cuts drawn in frame s. In a slide at an angle the slice's own plane takes the place of the lower Z face that the
    box-like cuts and the clip box share: what takes something away from below in Z is cut on the processor there."""
    cs = cutm.active(spec, s, ds.shape, cutm.reach_of(spec, ds, s) if s.get("cutq") else None)
    if not at_an_angle(s):
        return cs
    out = [dict(c, by_processor=True) if (cutm.gpu_bounds([c], None, ds.shape) or [0] * 6)[4] > 0 else c for c in cs]
    if clip and clip[0][2] > 0:
        out.append(dict(id="clip box", shape="box", keep="inside", applies_to="all", by_processor=True,
                        box={"x": None, "y": None, "z": [clip[0][2], ds.shape[0] - 1]}))
    return out


def slice_bounds(cuts, lims, shape):
    """[x0, x1, y0, y1, z0, z1] that the clip box (lims: x0, y0, z0, x1, y1, z1) and the box-like cuts leave of the slice."""
    b = cutm.gpu_bounds([{k: v for k, v in c.items() if k != "by_processor"} for c in cuts], "slice", shape)
    own = [v for pair in zip(lims[:3], lims[3:]) for v in pair]
    return own if b is None else [max(a, c) if i % 2 == 0 else min(a, c) for i, (a, c) in enumerate(zip(own, b))]


def _points(o, e1, e2, step, m):
    t = np.arange(m, dtype=np.float32) * step
    return o[:, None, None] + e1[:, None, None] * t[None, None, :] + e2[:, None, None] * t[None, :, None]  # (3, j, i)


def on_volume(shape, o, e1, e2, step, m):
    """Which of the m x m points of a plane lie inside the volume."""
    P = _points(o, e1, e2, step, m); top = np.array(shape[::-1], float) - 1.0
    return np.all((P >= 0) & (P <= top[:, None, None]), axis=0)


def mean_on_plane(tomo, o, e1, e2, n, step, m, layers=1):
    """The tomogram on m x m points of a plane (from o along e1 and e2, `step` voxels apart), as the mean of `layers` planes one
    voxel apart along n (10.6). Layers outside the volume are left out; nan where the plane itself is outside."""
    from scipy.ndimage import map_coordinates
    P = _points(o, e1, e2, step, m); top = np.array(tomo.shape[::-1], float) - 1.0
    on = on_volume(tomo.shape, o, e1, e2, step, m); out = np.full((m, m), np.nan, np.float32)
    P = P[:, on]; h = int(layers) // 2

    def mean(P):
        if h == 0:
            return map_coordinates(tomo, P[::-1], order=1, mode="nearest", prefilter=False, output=np.float32)
        total = np.zeros(P.shape[1], np.float32); count = np.zeros(P.shape[1], np.float32)
        for j in range(-h, h + 1):
            q = P + (n * j)[:, None]; inside = np.all((q >= 0) & (q <= top[:, None]), axis=0)
            total[inside] += map_coordinates(tomo, q[::-1, inside], order=1, mode="nearest", prefilter=False, output=np.float32)
            count += inside
        return total / np.maximum(count, 1)
    # shared over the processor's cores: five layers of a large tomogram took three times as long as one
    parts = np.array_split(P, max(1, min(os.cpu_count() or 1, MOST_THREADS, P.shape[1] // 20000)), axis=1)
    if len(parts) == 1:
        out[on] = mean(P)
    else:
        with ThreadPoolExecutor(len(parts)) as pool:
            out[on] = np.concatenate(list(pool.map(mean, parts)))
    return out


class AngleSlice:
    ANGLE_PX = 1024  # the longest side of a section along any angle, in samples (larger tomograms: a coarser step)

    def _angle_slice(self, s, show, lims, con, inv):
        """10.2.5: the grey section on a plane at any angle (the tomogram resampled on it, nothing outside), drawn
        instead of the Z slice, clipped by the clip box and the cuts that cut the slice."""
        act = getattr(self, "angle_actor", None)
        if s is None or not show or self.ds.tomo is None:
            if act is not None:
                act.SetVisibility(False)
            return
        ds, pv, vtk = self.ds, self.pv, self.vtk
        L = float(np.linalg.norm(self.shape)); step = max(1.0, L / self.ANGLE_PX); m = int(math.ceil(L / step)) + 1
        if act is None or act._img.dimensions[:2] != (m, m):
            if act is not None:
                self.pl.remove_actor(act, render=False)
            img = pv.ImageData(dimensions=(m, m, 1), spacing=(step, step, 1), origin=(0, 0, 0))
            img.point_data["I"] = np.full(img.n_points, np.nan, np.float32)
            act = self.pl.add_mesh(img, scalars="I", cmap="gray", clim=(0, 255), lighting=False, show_scalar_bar=False,
                                   nan_opacity=0.0, pickable=False, render=False)
            act._img, act._key, act._faces = img, None, []
            for i in range(6):  # (planes of its own: x0, x1, y0, y1, z0, z1)
                p = vtk.vtkPlane(); nrm = [0.0, 0.0, 0.0]; nrm[i // 2] = -1.0 if i % 2 else 1.0; p.SetNormal(*nrm)
                act.mapper.AddClippingPlane(p); act._faces.append(p)
            self.angle_actor = act
        n, d = plane(s, self.shape)
        e1 = np.cross(n, [0.0, 0.0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0.0, 0.0]); e1 /= np.linalg.norm(e1); e2 = np.cross(n, e1)
        mid = cutm.middle(self.shape); o = mid + n * float(s["ak"]) - (m - 1) / 2.0 * step * (e1 + e2); th = int(s.get("th") or 1)
        key = (round(float(s["ak"]), 2), tuple(np.round(n, 6)), tuple(con), inv, id(ds.tomo), ds.tomo_version, ds.flip, m, th)
        if key != act._key or getattr(act, "_src", None) is not ds.tomo:
            lo, hi = ds.levels(con[0], con[1])
            v = mean_on_plane(ds.tomo, o, e1, e2, n, step, m, th); g = np.clip((v - lo) * (255.0 / (hi - lo)), 0, 255)
            g = 255.0 - g if inv else g
            if ds.missing:  # (inside the tomogram, but no number there: black, not see-through)
                g[on_volume(ds.tomo.shape, o, e1, e2, step, m) & ~np.isfinite(v)] = 0.0
            act._img.point_data["I"] = g.ravel().astype(np.float32); act._key, act._src = key, ds.tomo
        M = vtk.vtkMatrix4x4()
        for r in range(3):
            M.SetElement(r, 0, e1[r]); M.SetElement(r, 1, e2[r]); M.SetElement(r, 2, n[r]); M.SetElement(r, 3, o[r])
        act.SetUserMatrix(M); b = slice_bounds(self._cuts_now or [], lims, self.shape)
        for i, p in enumerate(act._faces):
            q = [0.0, 0.0, 0.0]; q[i // 2] = b[i] + (0.5 if i % 2 else -0.5); p.SetOrigin(*q)
        act.SetVisibility(True); act.GetProperty().SetOpacity(float(s["slice"]))
        top = [v - 1.0 for v in self.shape[::-1]]
        self._slice_at = (AT_AN_ANGLE, (n, d), [(max(0.0, b[2 * j] - 0.5), min(top[j], b[2 * j + 1] + 0.5)) for j in range(3)])
