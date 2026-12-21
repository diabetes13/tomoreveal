"""PLAN-looks 10.7: drawing fills (Renderer mixin). A fill shown "where cut open" (in_3d "cut", the default) is never
drawn as a surface: only its cut face, a flat picture lying on the plane where the slice's reveal plane, a cut with
solid / pale / painted faces, or a cross-section crosses it (so above the slice the picture is the same with and without
the fill, and at the slice the fill shows as a flat face). Faces of planes along X, Y or Z; one actor per plane, all fills
on it in one picture. A fill follows its structures: hidden, dimmed or faded with them in each part and close-up.

Masks: `fill_mask(spec, f)` keeps each fill's mask by its settings. In the window (draws for the screen: `surface_async`)
a missing one goes to `fills_pending` and the window makes it in a thread (`gui_fills.make_pending`); movies and the
command line make it at once. Fills shown "Always" get a surface of their own (`fill_surfaces`)."""
import numpy as np

from . import cuts as cutm
from . import fills as F
from .common import hex2rgb

LEGEND_INDENT = "    "  # a fill's legend row sits under its structure's, indented
FACE_LIFT = 0.55  # voxels off the plane, towards the camera: the face lies just above the slice it colours


class FillFaces:
    def fill_mask(self, spec, f):
        cache = getattr(self, "_fill_cache", None)
        if cache is None:
            cache = self._fill_cache = {}
        key = F.compute_key(f, [self.ds.fingerprint(), list(self.ds.shape)])
        hit = cache.get(key)
        if hit is not None and hit[0] is self.ds.classes:
            return hit[1]
        if getattr(self, "fills_async", False) or getattr(self, "surface_async", False):
            pend = self.fills_pending = getattr(self, "fills_pending", {})
            pend[key] = f
            return None
        try:
            m, _rep = F.compute(spec, self.ds, f)
        except F.UserError:  # (a clicked fill that leaks: nothing drawn; the window said so when it was made)
            m = None
        self.put_fill(key, m)
        return m

    def put_fill(self, key, mask):
        cache = getattr(self, "_fill_cache", None)
        if cache is None:
            cache = self._fill_cache = {}
        if len(cache) > 24:
            cache.pop(next(iter(cache)))
        cache[key] = (self.ds.classes, mask)
        getattr(self, "fills_pending", {}).pop(key, None)

    def _fill_legend(self, spec, rows, keys, with_keys=False):
        """Legend rows with a row for each fill that has a legend name, right under its first structure's row,
        indented, ending in "(illustration)", with that row's fade (no row without a typed name)."""
        named = [f for f in F.fills_of(spec) if f.get("on", True) and str(f.get("legend") or "").strip()]
        if not named:
            return (rows, keys) if with_keys else rows
        out = []; ok = []  # (ok: the keys, a fill's row under None, so a model's chain rows are never made of it)
        for row, kk in zip(rows, keys):
            out.append(row); ok.append(kk)
            key = self.ds.classes[kk]["key"] if kk in self.ds.classes else None
            for f in named:
                ps = F.parents(f)
                if ps and ps[0] == key:
                    out.append((LEGEND_INDENT + F.legend_text(f), F.colour_of(spec, f)) + tuple(row[2:])); ok.append(None)
        return (out, ok) if with_keys else out

    def _fill_share(self, spec, f):
        """How much of the fill shows in this frame (0..1): its structures' own opacity as drawn now."""
        keys = F.parents(f)
        if not keys:
            return 1.0
        best = 0.0
        for key in keys:
            k = self.ds.id_of(key); a = self.actors.get(k) if k is not None else None
            if a is not None and a.GetVisibility():
                best = max(best, float(a.GetProperty().GetOpacity()))
        return best

    def _face_planes(self, s):
        """(axis 0/1/2 = x/y/z, position in voxels, side +1 / -1 the camera is on, through) of each plane with faces
        now. through (a slab's far face): (lo, hi) voxels along the axis; that face shows every fill in the slab as
        seen along the axis (the lumen of each ring in a cross-section), behind the structures in the slab."""
        out = []
        cam = np.asarray(self.pl.camera.position, float)
        if s.get("reveal") and self.ds.has_seg() and s.get("ax") in (None, "z"):
            k = int(s.get("k", 0)); out.append((2, k + 0.5, 1 if cam[2] >= k + 0.5 else -1, None))
        for c in self._cuts_now or []:
            if c.get("cap") not in ("solid", "pale", "painted") or c.get("shape") not in ("plane", "slab"):
                continue
            n = cutm.normal_of(c); an = cutm.axis_normal(n)
            if an is None:
                continue
            ax, sg = an; p = cutm.point_of(c, self.shape)[ax]
            faces = [p] if c["shape"] == "plane" else [p - float(c.get("width", 10.0)) / 2.0, p + float(c.get("width", 10.0)) / 2.0]
            pos = min(faces, key=lambda v: abs(cam[ax] - v))  # (a slab: the face nearer the camera)
            side = 1 if cam[ax] >= pos else -1
            out.append((ax, float(pos), side, None))
            if c["shape"] == "slab" and c.get("keep", "inside") == "inside":
                far = max(faces, key=lambda v: abs(cam[ax] - v)); lo, hi = sorted(faces)
                out.append((ax, float(far), side, (int(np.ceil(lo)), int(np.floor(hi)) + 1)))
        return out

    def _apply_fill_surfaces(self, spec):
        """Fills shown "Always" in 3D: a surface of their own (marching cubes of the mask, kept by the mask's identity),
        clipped like the structures, in the fill's colour, with its structures' share of opacity."""
        from .render import set_opacity
        acts = getattr(self, "fill_surfaces", None)
        if acts is None:
            acts = self.fill_surfaces = {}
        want = {}
        for f in F.fills_of(spec):
            if not f.get("on", True) or f.get("in_3d", "cut") != "always" or f["source"].get("kind") == "drawn":
                continue
            share = self._fill_share(spec, f) * float(f.get("opacity", 1.0))
            if share <= 0.002:
                continue
            m = self.fill_mask(spec, f)
            if m is None or not m.any():
                continue
            want[f["id"]] = (f, m, share)
        for fid, a in acts.items():
            if fid not in want:
                a.SetVisibility(False)
        for fid, (f, m, share) in want.items():
            a = acts.get(fid)
            if a is None or getattr(a, "_fill_mask", None) is not m:
                if a is not None:
                    self.pl.remove_actor(a, render=False)
                mesh = self._fill_mesh(m)
                if mesh is None:
                    acts.pop(fid, None); continue
                a = acts[fid] = self._add(mesh); a._fill_mask = m; a.SetPickable(False)
            a.GetProperty().SetColor(*hex2rgb(F.colour_of(spec, f)))
            set_opacity(a, share); a.SetVisibility(True)

    def _fill_mesh(self, m):
        from .volumes import surface
        zs, ys, xs = (np.nonzero(m.any(axis=ax))[0] for ax in ((1, 2), (0, 2), (0, 1)))
        box = (slice(zs[0], zs[-1] + 1), slice(ys[0], ys[-1] + 1), slice(xs[0], xs[-1] + 1))
        return surface(m[box], (zs[0], ys[0], xs[0]), 15, 1, soften=1, full_shape=m.shape)

    def _apply_fill_faces(self, s, spec):
        self._apply_fill_surfaces(spec)
        acts = getattr(self, "fill_actors", None)
        if acts is None:
            acts = self.fill_actors = {}
        want = {}
        fl = [f for f in F.fills_of(spec) if f.get("on", True) and f.get("in_3d", "cut") == "cut"]
        if fl:
            for ax, pos, side, through in self._face_planes(s):
                pic = self._face_picture(spec, fl, ax, pos, side, through)
                if pic is not None:
                    want[(ax, round(pos, 2))] = (ax, pos + side * FACE_LIFT, pic)
        for key, a in acts.items():
            if key not in want:
                a.SetVisibility(False)
        for key, (ax, pos, pic) in want.items():
            a = acts.get(key); pk = (pos, hash(pic.tobytes()))
            if a is not None and getattr(a, "_fill_key", None) == pk:
                a.SetVisibility(True); continue
            mesh, alpha = self._face_mesh(ax, pos, pic)
            if a is None:
                a = acts[key] = self.pl.add_mesh(mesh, scalars="rgb", rgb=True, lighting=False, show_scalar_bar=False,
                                                 pickable=False, render=False)
                for p in self.cplanes[:5]:
                    a.mapper.AddClippingPlane(p)
                a.mapper.SetResolveCoincidentTopologyToPolygonOffset()
            else:
                a.mapper.SetInputData(mesh); a.mapper.SetScalarModeToUseCellData(); a.mapper.SelectColorArray("rgb")
            a._fill_key = pk; a.GetProperty().SetOpacity(alpha); a.SetVisibility(True)

    def _face_mesh(self, ax, pos, pic):
        """(the filled pixels of a plane's picture as opaque square cells, one opacity for them all). Only the filled
        cells are drawn, opaque when the fills are, so a face never makes the whole picture see-through (a plane with
        an alpha channel did: +160 ms per HD frame)."""
        pv = self.pv; nz, ny, nx = self.shape
        dims = {2: (nx + 1, ny + 1, 1), 1: (nx + 1, 1, nz + 1), 0: (1, ny + 1, nz + 1)}[ax]
        o = [-0.5, -0.5, -0.5]; o[ax] = pos
        img = pv.ImageData(dimensions=dims, spacing=(1, 1, 1), origin=o)
        flat = pic.reshape(-1, 4); keep = flat[:, 3] > 0
        img.cell_data["rgb"] = flat[:, :3]
        mesh = img.extract_cells(np.nonzero(keep)[0]).extract_surface(algorithm="dataset_surface")
        alpha = float(flat[keep, 3].max()) / 255.0 if keep.any() else 1.0
        return mesh, alpha

    def _face_picture(self, spec, fl, ax, pos, side, through=None):
        """RGBA (in the order of the plane's points) of every fill on one plane, or None when none crosses it. through
        (lo, hi): every fill between those voxels along the axis, seen along it."""
        nz, ny, nx = self.shape; n = (nx, ny, nz)[ax]
        i = int(np.clip(np.floor(pos + 0.5) if side > 0 else np.floor(pos - 0.5) + 0, 0, n - 1))
        out = None
        for f in fl:
            share = self._fill_share(spec, f)
            if share <= 0.002:
                continue
            m = self.fill_mask(spec, f)
            if m is None:
                continue
            # (z, y, x) -> the plane's points in ImageData order (its first axis fastest): (y, x), (z, x) or (z, y)
            if through is not None:
                lo, hi = max(0, through[0]), min(n, through[1])
                if hi <= lo:
                    continue
                sl = m[:, :, lo:hi].any(2) if ax == 0 else m[:, lo:hi, :].any(1) if ax == 1 else m[lo:hi].any(0)
            else:
                sl = m[:, :, i] if ax == 0 else m[:, i, :] if ax == 1 else m[i]
            if not sl.any():
                continue
            if out is None:
                out = np.zeros(sl.shape + (4,), np.uint8)
            c = np.asarray(hex2rgb(F.colour_of(spec, f)), np.float32) * 255
            tex = float(f.get("texture", 0.0) or 0.0)
            if tex > 0:  # paint texture: the Painted look's speckle, fixed to the voxels (NumPy noise)
                from .paint import speckle
                yy, xx = np.nonzero(sl)
                pts = np.zeros((len(yy), 3), np.float32)
                cols = {2: (0, 1), 1: (0, 2), 0: (1, 2)}[ax]  # (x, y, z) of the plane's two axes
                pts[:, cols[0]] = xx; pts[:, cols[1]] = yy; pts[:, ax] = i
                out[sl, :3] = np.clip(c[None, :] * speckle(pts, tex)[:, None], 0, 255).astype(np.uint8)
            else:
                out[sl, :3] = c.astype(np.uint8)
            out[sl, 3] = int(round(255 * float(f.get("opacity", 1.0)) * share))
        return out
