"""One model turning into another (2026-12-16, the user: "it morphs into the other"; no Qt).

`part["morph"] = {"from": model key, "to": model key, "at": [start, end]}` (shares of the part's main phase; missing =
MORPH_AT). The shapes flow: both models' surfaces become signed distance fields on one grid around their middles
(made once), blended (1 - t)·A + t·B and contoured at zero, while the middle moves from A's to B's and the colour
blends. Frames get "mor" = {"from", "to", "t"} for every frame of the part; the renderer then hides both models and
draws the blend. Plans without it are unchanged."""
import numpy as np

MORPH_AT = (0.15, 0.85)
SAMPLES = 72        # grid points along the longer side of the shared box
STEPS = 120         # shapes kept per morph (t rounded to 1/STEPS)


def morph_of(part):
    m = (part or {}).get("morph")
    if not isinstance(m, dict) or not isinstance(m.get("from"), str) or not isinstance(m.get("to"), str) or m["from"] == m["to"]:
        return None
    at = m.get("at") if isinstance(m.get("at"), (list, tuple)) and len(m.get("at")) == 2 else MORPH_AT
    try:
        a, b = sorted((min(1.0, max(0.0, float(at[0]))), min(1.0, max(0.0, float(at[1])))))
    except (TypeError, ValueError):
        a, b = MORPH_AT
    return {"from": m["from"], "to": m["to"], "at": [a, b]}


def morph_frames(spec, frames, fps):
    from .chain_moves import ease
    shots = [p for p in spec.get("shots", []) if p.get("on", True)]
    from .parts import span_of
    mo = {p["id"]: morph_of(p) for p in shots}; by_id = {p["id"]: p for p in shots}
    if not any(mo.values()):
        return
    idx = {}
    for i, f in enumerate(frames):
        if f.get("phase") == "main" and mo.get(f.get("part")):
            idx.setdefault(f["part"], []).append(i)
    for i, f in enumerate(frames):
        w = mo.get(f.get("part"))
        if not w or f.get("card"):
            continue
        m = idx.get(f["part"], [])
        if not m:
            continue
        of, off, _to = span_of(by_id[f["part"]], len(m))  # (a split part: its pieces share one morph)
        u = (off / max(1, of - 1)) if i < m[0] else min(1.0, (off + len(m) - 1) / max(1, of - 1)) if i > m[-1] else (off + i - m[0]) / max(1, of - 1)
        a, b = w["at"]
        t = 0.0 if u <= a else 1.0 if u >= b else ease((u - a) / max(1e-6, b - a))
        f["mor"] = {"from": w["from"], "to": w["to"], "t": round(float(t), 4)}


def inside_grid(mesh, origin, step, n):
    """Bool n³ array (x, y, z order): grid points inside the closed surface, filled by VTK's scan conversion
    (vtkPolyDataToImageStencil: about a second even for millions of triangles; testing each point took minutes)."""
    from vtkmodules.vtkImagingStencil import vtkImageStencilToImage, vtkPolyDataToImageStencil
    from vtkmodules.util.numpy_support import vtk_to_numpy
    import pyvista as pv
    m = mesh.extract_surface() if not isinstance(mesh, pv.PolyData) else mesh
    m = m.triangulate()
    st = vtkPolyDataToImageStencil(); st.SetInputData(m)
    st.SetOutputOrigin(*[float(v) for v in origin]); st.SetOutputSpacing(step, step, step)
    st.SetOutputWholeExtent(0, n - 1, 0, n - 1, 0, n - 1); st.SetTolerance(0.0)
    im = vtkImageStencilToImage(); im.SetInputConnection(st.GetOutputPort())
    im.SetInsideValue(1); im.SetOutsideValue(0); im.SetOutputScalarTypeToUnsignedChar(); im.Update()
    a = vtk_to_numpy(im.GetOutput().GetPointData().GetScalars()).reshape(n, n, n)  # (z, y, x): x fastest
    return a.transpose(2, 1, 0).astype(bool)


def sdf_on(mesh, centre, half, n):
    """Signed distance (voxels; negative inside) of a closed surface on an n³ grid of half size `half` around centre."""
    from scipy import ndimage
    step = 2.0 * half / (n - 1)
    inside = inside_grid(mesh, np.asarray(centre, float) - half, step, n)
    if not inside.any():
        return np.full((n, n, n), half, np.float32), step
    out = ndimage.distance_transform_edt(~inside) - ndimage.distance_transform_edt(inside)
    return (out * step).astype(np.float32), step


class Morph:
    """The blended shapes of two placed surfaces (voxels of the volume). Each is sampled on a grid of its own size
    (distances in units of that size), so a model 50 times smaller than the other still has a shape; the blend
    mixes shape, size and place."""

    def __init__(self, a, b):
        ba, bb = np.array(a.bounds).reshape(3, 2), np.array(b.bounds).reshape(3, 2)
        self.ca, self.cb = ba.mean(1), bb.mean(1)
        self.ha = 0.6 * max(float(np.max(ba[:, 1] - ba[:, 0])), 1e-3)
        self.hb = 0.6 * max(float(np.max(bb[:, 1] - bb[:, 0])), 1e-3)
        self.n = SAMPLES
        A, _s = sdf_on(a, self.ca, self.ha, self.n)
        B, _s = sdf_on(b, self.cb, self.hb, self.n)
        self.A, self.B = A / self.ha, B / self.hb  # (in units of each one's own half size)
        self._kept = {}

    def at(self, t):
        """The surface at t (0 = the first model's shape at its place, 1 = the second's)."""
        import pyvista as pv
        k = int(round(min(1.0, max(0.0, float(t))) * STEPS))
        if k in self._kept:
            return self._kept[k]
        u = k / STEPS
        s = (1.0 - u) * self.A + u * self.B
        c = (1.0 - u) * self.ca + u * self.cb
        half = float(np.exp((1.0 - u) * np.log(self.ha) + u * np.log(self.hb)))  # (size grows evenly, not in a jump)
        step = 2.0 * half / (self.n - 1)
        g = pv.ImageData(dimensions=(self.n,) * 3, spacing=(step,) * 3, origin=tuple(c - half))
        g.point_data["s"] = s.ravel(order="F")
        mesh = g.contour([0.0], scalars="s")
        if mesh.n_points:
            mesh = mesh.smooth_taubin(n_iter=10, pass_band=0.1) if hasattr(mesh, "smooth_taubin") else mesh
            mesh = mesh.compute_normals(auto_orient_normals=False, consistent_normals=False, split_vertices=False)
        if len(self._kept) > STEPS + 2:
            self._kept.clear()
        self._kept[k] = mesh
        return mesh
