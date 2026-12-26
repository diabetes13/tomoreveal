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
from .kept import Kept

FACE_KEYS = ("ax", "pos", "i", "through", "cuts", "tint", "colour", "texture", "strength")  # (_face_parts, besides the mask)
LEGEND_INDENT = "    "  # a fill's legend row sits under its structure's, indented
FACE_LIFT = 0.55  # voxels off the plane, towards the camera: the face lies just above the slice it colours
SLICE_LIFT = 0.02  # a tint on the slice: just off it (and drawn in front of it by polygon offset)
CLOUD_CELLS = 240   # a cloud's grid: at most this many cells along x and y (easymode's cytoplasm is coarse, ~50 A/px)
CLOUD_KEEP = 0.5    # a finer grid until at least this share of the fill shows (small insides)
CLOUD_MOST = 16_000_000  # cells at most (the card's memory)
CLOUD_SMOOTH = 1.0  # cells: the cloud's soft edge (Gaussian sigma on its grid)
CLOUD_MAX = 0.4     # opacity per unit distance at full strength and full cover
CLOUD_UNIT = 60.0   # voxels: the longest unit distance (a cloud's own thickness, see _cloud_unit)
CLOUD_THIN = 6.0    # voxels: the shortest
TINT_EDGE = 1.2   # pixels: the soft edge of a tint (Gaussian sigma of the mask)
TINT_LIGHT = 0.3  # a tint's colour is first taken this far towards white, so dark colours keep the slice readable
TINT_GAIN = 1.15  # and lifted a little: a tinted area keeps about the slice's own brightness


class FillFaces:
    def fill_mask(self, spec, f):
        cache = getattr(self, "_fill_cache", None)
        if cache is None:
            cache = self._fill_cache = {}
        key = F.key_of(spec, self.ds, f)
        hit = cache.get(key)
        if hit is not None and hit[0] is self.ds.classes:
            return hit[1]
        if key in self.__dict__.setdefault("fills_stopped", set()) and getattr(self, "surface_async", False):
            return None  # (Cancel was pressed: the preview does not ask again by itself; a movie makes it)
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

    def put_fill(self, key, mask, why=None):
        """Keep a fill's mask (None: it can't be made; why: the reason in words, shown in the fill's settings). One that
        was cancelled is not kept as one that can't be made."""
        stop = self.__dict__.setdefault("fills_stopped", set()); stop.discard(key)
        if why == F.NOT_MADE:
            stop.add(key); getattr(self, "fills_pending", {}).pop(key, None); return
        notes = self.__dict__.setdefault("fill_notes", {})
        if why:
            notes[key] = why
        else:
            notes.pop(key, None)
        cache = getattr(self, "_fill_cache", None)
        if cache is None:
            cache = self._fill_cache = {}
        if len(cache) > 24:
            cache.pop(next(iter(cache)))
        cache[key] = (self.ds.classes, mask)
        getattr(self, "fills_pending", {}).pop(key, None)

    def restart_fills(self):
        """The fills that were cancelled may be made again."""
        self.__dict__.setdefault("fills_stopped", set()).clear()

    def _fill_cuts(self, spec, f):
        """The cuts of the frame being drawn that take away from fill f too (see fills.cut_by)."""
        cs = self._cuts_now or []
        if not cs:
            return []
        from .parts import class_spec
        gone = set(spec.get("removed") or [])
        keys = [c["key"] for k, c in self.ds.classes.items() if not c.get("background") and c["key"] not in gone
                and class_spec(spec, self.ds, k).get("show", True)]
        return [c for c in cs if F.cut_by(c, f, keys)]

    def _fill_bounds(self, cuts):
        """cuts.gpu_bounds of a fill's cuts, a side at the edge of the tomogram open (a fill's wall lies right on it)."""
        b = cutm.gpu_bounds(cuts, None, self.shape)
        if b is None:
            return None
        top = [n - 1.0 for n in self.shape[::-1]]
        return [(-1e9 if v <= 0 else v) if i % 2 == 0 else (1e9 if v >= top[i // 2] else v) for i, v in enumerate(b)]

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
                    out.append((LEGEND_INDENT + F.legend_text(f), self._legend_colour(spec, f)) + tuple(row[2:]))
                    ok.append(None)
        for f in named:  # (a fill of no structure, the cytoplasm: its own row at the end, not indented)
            if not F.parents(f) and self._fill_share(spec, f) > 0.002:
                out.append((F.legend_text(f), self._legend_colour(spec, f)) + (tuple(rows[0][2:]) if rows else ()))
                ok.append(None)
        return (out, ok) if with_keys else out

    @staticmethod
    def _legend_colour(spec, f):
        """The colour a fill shows in: a tint or a cloud its strong colour, a flat fill its paler one."""
        see = f.get("in_3d") == "cloud" or (f.get("in_3d", "cut") == "cut" and f.get("blend", "tint") == "tint")
        return F.tint_colour(spec, f) if see else F.colour_of(spec, f)

    def _fill_now(self, spec, f, colour):
        """A fill's colour in this frame: greyed with its structures in a new close-up about something else (2026-12-24:
        grey vesicles kept orange insides)."""
        c = colour(spec, f); e, keys = getattr(self, "_fill_grey", None) or (0.0, ())
        if e <= 0 or not F.parents(f) or any(k in keys for k in F.parents(f)):
            return c
        rgb = np.asarray(hex2rgb(c), float); g = float(rgb @ (0.299, 0.587, 0.114))
        return "#" + "".join(f"{int(round(255 * v)):02x}" for v in rgb + (g - rgb) * e)

    def _fill_share(self, spec, f):
        """How much of the fill shows in this frame (0..1): its structures' own opacity as drawn now."""
        keys = F.parents(f)
        if not keys:
            return float(getattr(self, "_fill_rest", 1.0))  # (a close-up fades it with the other structures)
        best = 0.0
        for key in keys:
            k = self.ds.id_of(key); a = self.actors.get(k) if k is not None else None
            drawn = getattr(a, "_mesh_share", None)  # (drawn as a mesh: its lines stand for it)
            if a is not None and (a.GetVisibility() or drawn is not None):
                best = max(best, float(a.GetProperty().GetOpacity() if drawn is None else drawn))
        return best

    def _fill_pieces(self, f, m):
        """[(suffix, mask, matrix or None, share)] of a fill as this frame draws it: whole, or in two when objects of its
        structure move or peel away on their own (24 Dec 2026: their fills stood in the air without them)."""
        moves = getattr(self, "_fill_moves", None) or {}
        if not moves or (f.get("source") or {}).get("kind") != "inside" or m is None:
            return [("", m, None, 1.0)]
        for key in F.parents(f):
            k = self.ds.id_of(key)
            for cids, M, share in moves.get(k) or ():
                if cids is None:
                    return [("", m, M, share)]
                mine, rest = self._fill_split(k, cids, m)
                return [("", rest, None, 1.0), (":moved", mine, M, share)]
        return [("", m, None, 1.0)]

    def _fill_split(self, k, cids, m):
        """(the part of the mask m inside objects cids of structure k, the rest of it), kept while the mask is."""
        cache = self.__dict__.setdefault("_fill_splits", Kept()); got = cache.get((m,), (k, cids))
        if got is None:
            from scipy import ndimage as nd
            mine = np.zeros_like(m)
            for cid in cids:  # (what lies in the object's box and touches it: a fill keeps `gap` voxels away from its wall)
                try:
                    obj, box = F.object_mask(self.ds, k, cid)
                except (IndexError, TypeError):  # (no such object any more)
                    continue
                lab, _ = nd.label(m[box]); near = np.unique(lab[nd.binary_dilation(obj, iterations=4)])
                mine[box] |= np.isin(lab, near[near > 0])
            got = cache.put((m,), (k, cids), (mine, m & ~mine))
        return got

    def _face_planes(self, s):
        """(axis 0/1/2 = x/y/z, position in voxels, side +1 / -1 the camera is on, through, the cut's id or None) of each
        plane with faces now. through (a slab's far face): (lo, hi) voxels along the axis; that face shows every fill in the slab as
        seen along the axis (the lumen of each ring in a cross-section), behind the structures in the slab."""
        out = []
        cam = np.asarray(self.pl.camera.position, float)
        if s.get("reveal") and self.ds.has_seg() and s.get("ax") in (None, "z"):
            k = int(s.get("k", 0)); out.append((2, k + 0.5, 1 if cam[2] >= k + 0.5 else -1, None, None))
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
            out.append((ax, float(pos), side, None, c["id"]))
            if c["shape"] == "slab" and c.get("keep", "inside") == "inside":
                far = max(faces, key=lambda v: abs(cam[ax] - v)); lo, hi = sorted(faces)
                out.append((ax, float(far), side, (int(np.ceil(lo)), int(np.floor(hi)) + 1), c["id"]))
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
            if not f.get("on", True) or f.get("in_3d", "cut") != "always":
                continue
            share = self._fill_share(spec, f) * float(f.get("opacity", 1.0))
            if share <= 0.002:
                continue
            for suffix, m, M, w in self._fill_pieces(f, self.fill_mask(spec, f)):
                if m is not None and share * w > 0.002 and m.any():
                    want[f["id"] + suffix] = (f, m, share * w, M)
        for fid, a in acts.items():
            if fid not in want:
                a.SetVisibility(False)
        for fid, (f, m, share, M) in want.items():
            a = acts.get(fid)
            if a is None or getattr(a, "_fill_mask", None) is not m:
                if a is not None:
                    self.pl.remove_actor(a, render=False)
                mesh = self._fill_mesh(m)
                if mesh is None:
                    acts.pop(fid, None); continue
                a = acts[fid] = self._add(mesh); a._fill_mask = m; a.SetPickable(False)
                a._fill_whole = a._fill_drawn = mesh
            cs = self._fill_cuts(spec, f); cc = [c for c in cs if not cutm.on_gpu(c)]  # (cut like a structure)
            mesh = self._cpu_cut(("fill", fid), a._fill_whole, cc) if cc else a._fill_whole
            if a._fill_drawn is not mesh:
                a.GetMapper().SetInputData(mesh); a._fill_drawn = mesh
            self._own_planes(a, self._fill_bounds(cs))
            a.GetProperty().SetColor(*hex2rgb(self._fill_now(spec, f, F.colour_of)))
            self._set_matrix(a, M); set_opacity(a, share); a.SetVisibility(mesh.n_cells > 0)

    def _fill_mesh(self, m):
        from .volumes import surface
        zs, ys, xs = (np.nonzero(m.any(axis=ax))[0] for ax in ((1, 2), (0, 2), (0, 1)))
        box = (slice(zs[0], zs[-1] + 1), slice(ys[0], ys[-1] + 1), slice(xs[0], xs[-1] + 1))
        return surface(m[box], (zs[0], ys[0], xs[0]), 15, 1, soften=1, full_shape=m.shape)

    def _slice_grey_now(self):
        """The slice's grey picture as drawn now ((y, x) uint8, shadows and crop included)."""
        nz, ny, nx = self.shape
        return np.asarray(self.img.point_data["I"]).reshape(ny, nx)

    def _apply_fill_faces(self, s, spec, show_slice=True):
        self._apply_fill_surfaces(spec)
        self._apply_fill_clouds(spec)
        acts = getattr(self, "fill_actors", None)
        if acts is None:
            acts = self.fill_actors = {}
        want, at = {}, {}  # (one picture object per face, not per position: P-09; at: the face shown at a position)
        fl = [f for f in F.fills_of(spec) if f.get("on", True) and f.get("in_3d", "cut") == "cut"]
        if fl:
            slice_on = show_slice and float(s.get("slice", 1.0)) >= 0.999 and not s.get("an")
            for ax, pos, side, through, own in self._face_planes(s):
                key = (own or "slice", ax, through is not None)
                at_slice = slice_on and ax == 2 and through is None and abs(pos - (int(s.get("k", 0)) + 0.5)) < 1e-6
                grey = self._slice_grey_now() if at_slice else None
                parts = self._face_parts(spec, fl, ax, pos, side, through, own, grey is not None)
                # (at the slice: on its own points and right on it, drawn exactly as the slice is; a face a voxel above it
                # was shifted against the slice's grain when seen at an angle)
                at = int(s.get("k", 0)) + side * SLICE_LIFT if at_slice else pos + side * FACE_LIFT
                want[(ax, round(pos, 2))] = ((ax, own, through is not None), ax, at, grey, parts)
        shown = {plane for plane, *_ in want.values()}
        for plane, a in list(acts.items()):
            if plane not in shown:
                a.SetVisibility(False)
        for plane, ax, at, grey, parts in want.values():
            self._show_face(plane, ax, at, grey, parts)

    def _show_face(self, plane, ax, at, grey, parts):
        """The face of one plane, kept while nothing it is made of changes: 35-75 ms a picture on a slice of 1000 x 1300
        (26 Dec 2026). One actor per plane, whatever its place: a slide left a hidden face behind for every slice."""
        acts = self.fill_actors; a = acts.get(plane)
        masks = [p["m"] for p in parts]  # (compared by identity: a fill made again is another mask)
        key = (at, None if grey is None else (grey.shape, hash(grey.tobytes())), repr([[p[k] for k in FACE_KEYS] for p in parts]))
        if a is not None and a._face_key == key and len(a._face_masks) == len(masks) and all(x is y for x, y in zip(a._face_masks, masks)):
            a.SetVisibility(a._face_any); return
        pic = self._paint_face(parts, grey)
        if pic is None:  # (nothing of any fill on it)
            if a is not None:
                a.SetVisibility(False); a._face_key, a._face_masks, a._face_any = key, masks, False
            return
        mesh, alpha = self._slice_face(at, pic, grey) if grey is not None else self._face_mesh(ax, at, pic)
        if a is not None and a._point_face != (grey is not None):
            self.pl.remove_actor(a, render=False); a = None
        if a is None:
            a = acts[plane] = self.pl.add_mesh(mesh, scalars="rgb", rgb=True, lighting=False, show_scalar_bar=False,
                                               pickable=False, render=False)
            for p in self.cplanes[:5]:
                a.mapper.AddClippingPlane(p)
            a.mapper.SetResolveCoincidentTopologyToPolygonOffset()
        else:
            a.mapper.SetInputData(mesh); a.mapper.SelectColorArray("rgb")
            if grey is not None:
                a.mapper.SetScalarModeToUsePointFieldData()
            else:
                a.mapper.SetScalarModeToUseCellData()
        a._point_face = grey is not None; a._face_key, a._face_masks, a._face_any = key, masks, True
        a.GetProperty().SetOpacity(alpha); a.SetVisibility(True)

    def _slice_face(self, pos, pic, grey):
        """A face on the slice (z) as the slice is drawn: colours on the voxel centres, smooth between them. Every cell
        with a tinted corner is drawn; its other corners carry the slice's own grey, so the edge fades into the slice."""
        pv = self.pv; nz, ny, nx = self.shape
        img = pv.ImageData(dimensions=(nx, ny, 1), spacing=(1, 1, 1), origin=(0.0, 0.0, pos))
        on = pic[..., 3] > 0
        rgb = np.repeat(grey[..., None], 3, -1).astype(np.uint8); w = pic[on, 3:4] / 255.0  # (mixed here, the face stays opaque)
        rgb[on] = np.round(pic[on, :3] * w + rgb[on] * (1.0 - w)).astype(np.uint8)
        img.point_data["rgb"] = rgb.reshape(-1, 3)
        c = on[:-1, :-1] | on[1:, :-1] | on[:-1, 1:] | on[1:, 1:]  # (cells (y, x), x fastest)
        mesh = img.extract_cells(np.nonzero(c.ravel())[0]).extract_surface(algorithm="dataset_surface")
        return mesh, 1.0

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

    def _face_picture(self, spec, fl, ax, pos, side, through=None, own=None, grey=None):
        """RGBA (in the order of the plane's points) of every fill on one plane, or None when none crosses it. through
        (lo, hi): every fill between those voxels along the axis, seen along it. grey ((y, x) uint8): the slice drawn
        under this face; a fill with blend "tint" (the default) then shows it through, coloured, with soft edges, as
        opaque cells (a see-through face made the whole picture see-through: +160 ms). own: the id of the cut whose face
        this is; every other cut takes its share of the face away."""
        return self._paint_face(self._face_parts(spec, fl, ax, pos, side, through, own, grey is not None), grey)

    def _face_parts(self, spec, fl, ax, pos, side, through, own, at_slice):
        """What the picture of a plane is made of: a dict per fill that may show on it (FACE_KEYS and its mask "m").
        _paint_face reads nothing else, so a face is made again exactly when one of these changes."""
        n = self.shape[2 - ax]; out = []
        i = int(np.clip(np.floor(pos + 0.5) if side > 0 else np.floor(pos - 0.5) + 0, 0, n - 1))
        for f in fl:
            share = self._fill_share(spec, f)
            if share <= 0.002:
                continue
            m = self.fill_mask(spec, f)
            if m is None:
                continue
            _, m, _, w = self._fill_pieces(f, m)[0]  # (a moved object's fill leaves the face)
            tint = at_slice and f.get("blend", "tint") == "tint"
            cuts = [c for c in self._fill_cuts(spec, f) if c["id"] != own]
            if at_slice:
                cuts += [c for c in self._cuts_now or [] if cutm.applies(c, "slice") and cutm.on_gpu(c)]
            out.append(dict(m=m, ax=ax, pos=float(pos), i=i, through=through, cuts=cuts, tint=tint,
                            colour=self._fill_now(spec, f, F.tint_colour if tint else F.colour_of),
                            texture=float(f.get("texture", 0.0) or 0.0), strength=float(f.get("opacity", 1.0)) * share * w))
        return out

    def _paint_face(self, parts, grey):
        """The RGBA picture of a plane from its `_face_parts` (see _face_picture)."""
        out = None
        for p in parts:
            m, ax, i, through = p["m"], p["ax"], p["i"], p["through"]
            # (z, y, x) -> the plane's points in ImageData order (its first axis fastest): (y, x), (z, x) or (z, y)
            if through is not None:
                lo, hi = max(0, through[0]), min(m.shape[2 - ax], through[1])
                if hi <= lo:
                    continue
                sl = m[:, :, lo:hi].any(2) if ax == 0 else m[:, lo:hi, :].any(1) if ax == 1 else m[lo:hi].any(0)
            else:
                sl = m[:, :, i] if ax == 0 else m[:, i, :] if ax == 1 else m[i]
            sl = self._face_kept(sl, p["cuts"], ax, p["pos"])
            if not sl.any():
                continue
            if out is None:
                out = np.zeros(sl.shape + (4,), np.uint8)
            if p["tint"]:
                self._tint(out, grey, sl, p["colour"], p["strength"]); continue
            c = np.asarray(hex2rgb(p["colour"]), np.float32) * 255
            if p["texture"] > 0:  # paint texture: the Painted look's speckle, fixed to the voxels (NumPy noise)
                from .paint import speckle
                yy, xx = np.nonzero(sl)
                pts = np.zeros((len(yy), 3), np.float32)
                cols = {2: (0, 1), 1: (0, 2), 0: (1, 2)}[ax]  # (x, y, z) of the plane's two axes
                pts[:, cols[0]] = xx; pts[:, cols[1]] = yy; pts[:, ax] = i
                out[sl, :3] = np.clip(c[None, :] * speckle(pts, p["texture"])[:, None], 0, 255).astype(np.uint8)
            else:
                out[sl, :3] = c.astype(np.uint8)
            out[sl, 3] = int(round(255 * p["strength"]))
        return out

    def _face_kept(self, sl, cuts, ax, pos):
        """The pixels of a face (sl, as _face_picture has them) that the cuts leave."""
        if not cuts or not sl.any():
            return sl
        q = [None, None, None]; q[ax] = np.float32(pos)
        i, j = [a for a in (2, 1, 0) if a != ax]  # (the picture's rows and columns: z before y before x)
        q[i], q[j] = np.arange(sl.shape[0])[:, None], np.arange(sl.shape[1])[None, :]
        for c in cuts:
            sl = sl & (cutm.kept_distance(c, *q, self.shape) > 0)
        return sl

    @staticmethod
    def _tint(out, grey, sl, colour, strength):
        """The slice under the fill, coloured (2026-12-21, the user: "subtle, and still see the things inside it", like
        easymode's cytoplasm): each pixel keeps the slice's lightness and takes the fill's colour, by its strength (opacity),
        fading out over TINT_EDGE pixels at its edge. Fills on the same plane tint one after another."""
        from scipy import ndimage as nd
        a = nd.gaussian_filter(sl.astype(np.float32), TINT_EDGE) if TINT_EDGE > 0 else sl.astype(np.float32)
        a = np.maximum(a, sl) * strength  # (full strength inside, soft only outside)
        on = a > 0.03
        if not on.any():
            return
        c = np.asarray(hex2rgb(colour), np.float32)
        c = (c + (1.0 - c) * TINT_LIGHT) * TINT_GAIN
        had = out[..., 3] > 0
        base = np.where(had[..., None], out[..., :3], grey[..., None]).astype(np.float32)[on]
        g = grey.astype(np.float32)[on][:, None]
        k = a[on][:, None]
        out[on, :3] = np.clip(base * (1.0 - k) + np.clip(g * c[None, :], 0, 255) * k, 0, 255).astype(np.uint8)
        out[on, 3] = 255


    def _apply_fill_clouds(self, spec):
        """Fills shown as a soft cloud (in_3d "cloud", the cytoplasm's default): a volume of the mask binned to at most
        CLOUD_CELLS cells across and smoothed, in the fill's colour, its opacity by the fill's strength. Clipped like the
        structures (reveal plane, clip box and cuts); never in outlines (hidden in the id pass)."""
        clouds = getattr(self, "fill_clouds", None)
        if clouds is None:
            clouds = self.fill_clouds = {}
        want = {}
        for f in F.fills_of(spec):
            if not f.get("on", True) or f.get("in_3d", "cut") != "cloud":
                continue
            share = self._fill_share(spec, f) * float(f.get("opacity", F.CLOUD_DEFAULT))
            if share <= 0.002:
                continue
            for suffix, m, M, w in self._fill_pieces(f, self.fill_mask(spec, f)):
                if m is not None and share * w > 0.002 and m.any():
                    want[f["id"] + suffix] = (f, m, share * w, M)
        for fid, v in clouds.items():  # (a piece of a fill is as dense as the whole: `like`, below)
            if fid not in want:
                v.SetVisibility(False)
        for fid, (f, m, share, M) in want.items():
            v = clouds.get(fid)
            if v is None or getattr(v, "_fill_mask", None) is not m:
                if v is not None:
                    self.pl.remove_actor(v, render=False)
                v = clouds[fid] = self._cloud_actor(m, self.fill_mask(spec, f)); v._fill_mask = m
            self._cut_cloud(v, self._fill_cuts(spec, f))
            self._set_matrix(v, M); self._cloud_look(v, self._fill_now(spec, f, F.tint_colour), share)
            v.SetVisibility(M is not None or not self._cloud_cut_off(v))

    @staticmethod
    def _cloud_cut_off(v):
        """True when one of a cloud's clipping planes leaves nothing of it (no structures shown: the reveal plane)."""
        b = np.asarray(v._grid.bounds, float).reshape(3, 2); pc = v.GetMapper().GetClippingPlanes()
        for i in range(pc.GetNumberOfItems()):
            p = pc.GetItem(i); n = np.asarray(p.GetNormal(), float)
            if np.where(n > 0, b[:, 1], b[:, 0]) @ n <= np.asarray(p.GetOrigin(), float) @ n:
                return True
        return False

    def _clouds_apart(self):
        """The clouds of this frame, hidden for the picture itself, when a render pass draws it (smooth edges, SSAO,
        shadows): VTK's volume mapper then tested the clouds against the depth of some earlier picture, so they showed
        through the slice and the structures, in shifted tiles, each time another way (2026-12-24). [] otherwise."""
        if self.pl.renderer.GetPass() is None:
            return []
        out = [v for v in (getattr(self, "fill_clouds", None) or {}).values() if v.GetVisibility()]
        for v in out:
            v.SetVisibility(False)
        return out

    def _add_clouds(self, img, clouds, size, transparent):
        """The picture `img` (drawn without its clouds) with them: what they change in a plain drawing of the same
        scene, twice as large and averaged when the edges are smooth. Pixels without a cloud stay exactly as they were."""
        from .render import own_gl
        W, H = size; q = 2 if self.aa != "off" else 1; rw = self.pl.ren_win
        try:
            if q > 1:
                own_gl(rw); self.pl.window_size = [W * q, H * q]
            with self._flat_pass():
                pics = []
                for on in (True, False):
                    for v in clouds:
                        v.SetVisibility(on)
                    own_gl(rw); self.pl.render()
                    pics.append(self.pl.screenshot(None, transparent_background=bool(transparent)).astype(np.int16))
        finally:
            for v in clouds:
                v.SetVisibility(True)
            if q > 1:
                own_gl(rw); self.pl.window_size = [W, H]
        d = pics[0] - pics[1]
        if q > 1:
            d = d.reshape(H, q, W, q, -1).mean((1, 3), dtype=np.float32)
        return np.clip(np.round(img + d), 0, 255).astype(np.uint8)

    def _cut_cloud(self, v, cuts):
        """A cloud cut like the structures: boxes and straight planes tighten its clipping planes; the other cuts take
        the cover away on its grid (fading over one cell, so the face is smooth), kept until the cuts change."""
        self._own_planes(v, self._fill_bounds(cuts))
        cc = [c for c in cuts if not cutm.on_gpu(c)]; key = cutm.cpu_key(cc, self.shape)
        if key == v._cut_key:
            return
        g = v._grid; cover = v._cover
        if cc:
            (nx, ny, nz), sp, o = g.dimensions, g.spacing, g.origin
            x, y, z = (o[i] + sp[i] * np.arange(n, dtype=np.float32) for i, n in enumerate((nx, ny, nz)))
            cover = cover.reshape(nz, ny, nx).copy()
            for c in cc:
                d = cutm.kept_distance(c, x[None, None, :], y[None, :, None], z[:, None, None], self.shape)
                cover *= np.clip(d / max(sp) + 0.5, 0.0, 1.0)
            cover = cover.ravel()
        g.point_data["cover"] = cover; g.Modified(); v._cut_key = key

    def _cloud_grid(self, m, like=None):
        """(point grid of the cover 0..1, binned and smoothed) of a mask (z, y, x) in voxel coordinates. The grid is as
        coarse as CLOUD_CELLS allows while it keeps CLOUD_KEEP of the fill (small insides, vesicles, need a finer one),
        and never more than CLOUD_MOST cells."""
        part, m = m, m if like is None else like  # (a piece on the grid of the whole fill)
        nz, ny, nx = m.shape; total = max(1, int(m.sum()))
        coarse = max(1, int(np.ceil(max(nx, ny) / CLOUD_CELLS)))
        least = max(1, int(np.ceil((nx * ny * nz / CLOUD_MOST) ** (1 / 3))))
        for bxy in range(coarse, least - 1, -1):
            g, kept = self._binned(m, bxy)
            if kept >= CLOUD_KEEP * total or bxy <= least:
                break
        return g if part is m else self._binned(part, bxy)[0]

    def _binned(self, m, bxy):
        from scipy import ndimage as nd
        nz, ny, nx = m.shape
        bz = max(1, min(bxy, int(np.ceil(nz / 32))))
        pz, py, px = (-nz) % bz, (-ny) % bxy, (-nx) % bxy
        mm = np.pad(m, ((0, pz), (0, py), (0, px))) if (pz or py or px) else m
        Z, Y, X = mm.shape[0] // bz, mm.shape[1] // bxy, mm.shape[2] // bxy
        c = mm.reshape(Z, bz, Y, bxy, X, bxy).mean((1, 3, 5), dtype=np.float32)
        c = nd.gaussian_filter(c, CLOUD_SMOOTH, mode="constant")  # (the cloud fades at the box's edges too)
        kept = float((c >= 0.4).sum()) * bxy * bxy * bz
        g = self.pv.ImageData(dimensions=(X, Y, Z), spacing=(bxy, bxy, bz),
                              origin=((bxy - 1) / 2.0, (bxy - 1) / 2.0, (bz - 1) / 2.0))
        g.point_data["cover"] = np.ascontiguousarray(c.transpose(2, 1, 0)).ravel(order="F")
        return g, kept

    def _cloud_actor(self, m, like=None):
        import vtk
        like = m if like is None else like; g = self._cloud_grid(m, like)
        mapper = vtk.vtkSmartVolumeMapper(); mapper.SetInputData(g); mapper.SetBlendModeToComposite()
        mapper.SetScalarModeToUsePointFieldData(); mapper.SelectScalarArray("cover")
        mapper.AddClippingPlane(self.plane)
        for p in self.cplanes:
            mapper.AddClippingPlane(p)
        prop = vtk.vtkVolumeProperty(); prop.SetInterpolationTypeToLinear(); prop.ShadeOff()
        prop.SetScalarOpacityUnitDistance(self._cloud_unit(like))
        v = vtk.vtkVolume(); v.SetMapper(mapper); v.SetProperty(prop); v.SetPickable(False)
        v._grid = g; v._cover = np.array(g.point_data["cover"]); v._cut_key = ()  # (the whole cloud; no cuts yet)
        self.pl.renderer.AddVolume(v)
        return v

    @staticmethod
    def _cloud_unit(m):
        """The opacity unit distance of a cloud: its own mean thickness (voxels along z where it is), so thin insides
        show as strongly as the whole slab; between CLOUD_THIN and CLOUD_UNIT."""
        area = int(m.any(0).sum())
        depth = float(m.sum()) / area if area else CLOUD_UNIT
        return float(np.clip(depth, CLOUD_THIN, CLOUD_UNIT))

    def _cloud_look(self, v, colour, share):
        import vtk
        key = (colour, round(share, 3))
        if getattr(v, "_look", None) == key:
            return
        r, g, b = hex2rgb(colour); a = CLOUD_MAX * min(1.0, share)
        ct = vtk.vtkColorTransferFunction(); ct.AddRGBPoint(0.0, r, g, b); ct.AddRGBPoint(1.0, r, g, b)
        ot = vtk.vtkPiecewiseFunction()  # (cover 0..0.15: nothing; then up to full strength where all is cytoplasm)
        ot.AddPoint(0.0, 0.0); ot.AddPoint(0.15, 0.0); ot.AddPoint(0.4, a * 0.35); ot.AddPoint(0.7, a * 0.75); ot.AddPoint(1.0, a)
        v.GetProperty().SetColor(ct); v.GetProperty().SetScalarOpacity(ot); v._look = key
