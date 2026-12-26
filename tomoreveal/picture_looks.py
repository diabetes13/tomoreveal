"""The look of a frame after VTK has drawn it (3.5): soft shadows baked into the surface colours, see-through
membranes, outlines and depth fade from the depth buffer and a flat-colour pass, the vignette and the background blur.
Mixed into Renderer, which provides pl, ds, vtk, shape, size, img, cplanes, actors, comp_actors and the other actors."""
import collections
import contextlib

import numpy as np

from .kept import Kept
from .shading import FLOOR_DARK

from .common import hex2rgb
from .storyboard import class_spec

INK_SHADE = (0.36, 0.34, 0.42)  # (after stage A) "ink" outlines: the colour as drawn, darker and a little cooler


def square(a, r, op):
    """A bool picture eroded (op = logical_and) or dilated (logical_or) by a (2r+1) square: shifted copies along each
    axis (far faster than SciPy's min / max filters on bool pictures; works with NumPy and CuPy). Edges repeat."""
    for ax in (0, 1):
        b = a.copy(); n = a.shape[ax]
        for d in range(1, min(r, n - 1) + 1):
            lo = [slice(None)] * 2; hi = [slice(None)] * 2
            lo[ax] = slice(0, n - d); hi[ax] = slice(d, n)
            op(b[tuple(lo)], a[tuple(hi)], out=b[tuple(lo)]); op(b[tuple(hi)], a[tuple(lo)], out=b[tuple(hi)])
        a = b
    return a


def beside(key, bg, reach, nd, xp):
    """The structure (its id colour as one number) at or next to each pixel, 0 where there is none within `reach` pixels.
    A pixel right beside one takes that one; only those further out look further (26 Dec 2026: the outer pixels of wide or
    wobbly outlines found none and were drawn nearly black)."""
    key = xp.where(bg, 0, key); near = nd.grey_dilation(key, size=3)
    return near if reach <= 1 else xp.where(near > 0, near, nd.grey_dilation(key, size=2 * reach + 1))


def plus(a):
    """A bool picture grown by one pixel up, down, left and right (NumPy or CuPy)."""
    b = a.copy()
    b[1:] |= a[:-1]; b[:-1] |= a[1:]; b[:, 1:] |= a[:, :-1]; b[:, :-1] |= a[:, 1:]
    return b

RIM_LIGHT = 0.4      # how far towards white the outlines round the outside go on a dark background
FLOOR_COVER = 0.07   # Clay's floor shadow: at most this dark on average (a crowded tomogram shades everything)


# where the ink of the outlines sits (PictureLooks._ink_places); moved: `turned` by id colour, filled in per id picture
InkPlaces = collections.namedtuple("InkPlaces", "inv voxels turned moved", defaults=({},))


class PictureLooks:
    # ---------- 3.5 looks: baked soft shadows, see-through membranes, outlines, depth fade ----------
    def _membrane(self, spec, kk):
        from .look import is_membrane
        c = self.ds.classes[kk]
        return is_membrane(spec, c["key"], class_spec(spec, self.ds, kk).get("name", c["name"]))

    def _apply_baked_shadows(self, spec, L35):
        """Soft shadows baked into the vertex colours (the colour each actor has now, times the shadow factor)."""
        from .look import SHADOW_DARKEST, BakedShadows
        from .shading import stepped_shadow, vertex_colours
        on = L35["shadow"] != "none"
        glow = float(L35.get("glow", 0.0) or 0.0)  # PLAN-looks 9.5 (Wax): light through thin parts
        acts = [(kk, act, act._shown_mesh if getattr(act, "_rest", False) else self.mesh_of(kk)) for kk, act in self.actors.items()]
        acts += [(kk, act, act._shown_mesh) for (kk, _), act in self.comp_actors.items() if act is not None]  # objects in focus
        gran = float(L35.get("granulation", 0.0) or 0.0)
        if not on and (gran > 0 or glow > 0):  # PLAN-looks 8 / 9.5: paint texture or glow without soft shadows
            if not hasattr(self, "_ao"):
                self._ao = BakedShadows()
            for kk, act, mesh in acts:
                if not act.GetVisibility() or mesh is None or mesh.n_points == 0 or getattr(act, "_shown_mesh", mesh) is not mesh:
                    act.mapper.ScalarVisibilityOff(); continue
                cb = getattr(act, "_cb_rgb", None)
                f = self._speckle(mesh, L35) if gran > 0 else None
                cb = cb if cb is not None and len(cb) == mesh.n_points else None
                col = np.array(act.GetProperty().GetColor(), np.float32)
                f = self._glowing(f, mesh, kk, glow, col, cb)
                vertex_colours(act, mesh, col, f, cb)
            return
        if not on:
            for _, act, _ in acts:
                if act.mapper.GetScalarVisibility():
                    act.mapper.ScalarVisibilityOff()
            return
        if not hasattr(self, "_ao"):
            self._ao = BakedShadows()
        shown = sorted({kk for kk, act, _ in acts if act.GetVisibility()} | set(getattr(self, "_layer_shown", ())))  # an object in focus counts its structure
        # 3.7 1.4 (R20): structures on their way in or out are blended, never switched in one frame. Those fading
        # together (the usual case, a part change) are one group; groups at different stages are added one after another:
        # f = f(without them), then for each group g: f = (1 - w_g) * f + w_g * f(with the groups so far and g).
        pres = {kk: w for kk, w in getattr(self, "_presence", {}).items() if kk in shown}
        if getattr(self, "_under", None) is not None:  # 2026-12-24: a close-up's faded neighbours shade what is in focus
            q = round(float(self._under[1]), 3)  # only as much as they show (a pink membrane was dark brown among them)
            seen = {kk for kk, act, _ in acts if act.GetVisibility()}
            pres.update({kk: q * pres.get(kk, 1.0) for kk in getattr(self, "_layer_shown", ()) if kk not in seen})
        groups = {}
        for kk, w in pres.items():
            groups.setdefault(round(w, 3), []).append(kk)
        sets = [sorted(set(shown) - set(pres))]
        for w in sorted(groups, reverse=True):
            sets.append(sorted(set(sets[-1]) | set(groups[w])))
        weights = sorted(groups, reverse=True)
        dark = SHADOW_DARKEST[L35["shadow"]]
        todo = sets if weights else [shown]  # hidden structures cast no shadows
        if getattr(self, "shadows_async", False):  # 3.7 4.5b: the window works them out in a worker; none meanwhile
            need = [mesh for kk, act, mesh in acts if act.GetVisibility() and mesh is not None and
                    getattr(act, "_shown_mesh", mesh) is mesh and not class_spec(spec, self.ds, kk).get("no_shadow")]
            thin = [(mesh, kk) for kk, act, mesh in acts if glow > 0 and act.GetVisibility() and mesh is not None and
                    mesh.n_points and getattr(act, "_shown_mesh", mesh) is mesh and not getattr(act, "_moving", False)]
            if not self._ao.ready(self.ds, todo, L35["reach"], need, dark, thin):
                self.shadows_wanted = (self.ds, todo, L35["reach"], need, dark, thin)
                for _, act, _ in acts:
                    if act.mapper.GetScalarVisibility():
                        act.mapper.ScalarVisibilityOff()
                return

        shaded = lambda kk, act, mesh: act.GetVisibility() and mesh is not None and mesh.n_points > 0 and \
            getattr(act, "_shown_mesh", mesh) is mesh and not getattr(act, "_moving", False) and \
            not class_spec(spec, self.ds, kk).get("no_shadow")  # noqa: E731 (this structure without soft shadows
        # (Structures step); PLAN-3.7 Phase 11: nor while it turns, shrinks or sinks: the shadows assume still surfaces;
        # nor a surface a cut took away entirely, 2026-12-13)
        one = lambda ks, mesh: self._ao.factor_in(self.ds, ks, L35["reach"], mesh, dark)  # noqa: E731
        for ks in todo[1:]:  # (set by set, so that each set's fields are worked out once: 25 Dec 2026)
            for kk, act, mesh in acts:
                if shaded(kk, act, mesh):
                    one(ks, mesh)

        def factor(mesh):
            f = one(todo[0], mesh)
            for w, ks in zip(weights, todo[1:]):
                f = (1.0 - w) * f + w * one(ks, mesh)
            return f
        for kk, act, mesh in acts:
            if not shaded(kk, act, mesh):
                act.mapper.ScalarVisibilityOff(); continue
            f = factor(mesh)
            f = stepped_shadow(f, dark, L35.get("shadow_steps", 0))  # PLAN-looks 3: shadows in flat steps (0: smooth)
            f = self._painted_factor(f, mesh, dark, L35)  # PLAN-looks 8: cooler shadows, paint texture
            col = np.array(act.GetProperty().GetColor(), np.float32)
            cb = getattr(act, "_cb_rgb", None)  # PLAN-3.7 12: colours from a measurement, per point
            if cb is not None and len(cb) != len(f):
                cb = None
            f = self._glowing(f, mesh, kk, glow, col, cb)  # PLAN-looks 9.5: thin parts lighter (Wax)
            vertex_colours(act, mesh, col, f, cb)  # PLAN-looks 2.1: one composer, one array ("shade_rgb")

    def _ink_places(self, size):
        """What fixes the ink of the outlines to the structures (paint.ink_field): `inv` from the picture (-1..1, depth
        too) back into the scene, `voxels` a pixel is wide where the camera looks, and `turned` {id(actor): the matrix
        that undoes its own} of the actors that are moved."""
        W, H = size; cam = self.pl.renderer.GetActiveCamera()
        M = cam.GetCompositeProjectionTransformMatrix(W / H, -1, 1)
        inv = np.linalg.inv(np.array([[M.GetElement(i, j) for j in range(4)] for i in range(4)]))
        high = 2.0 * (cam.GetParallelScale() if cam.GetParallelProjection()
                      else cam.GetDistance() * np.tan(np.radians(cam.GetViewAngle()) / 2.0))
        turned = {}
        for a in (*self.actors.values(), *self.comp_actors.values()):
            if a is not None and a.GetVisibility():
                m = a.GetMatrix(); m = np.array([[m.GetElement(i, j) for j in range(4)] for i in range(4)])
                if not np.array_equal(m, np.eye(4)) and abs(np.linalg.det(m)) > 1e-12:
                    turned[id(a)] = np.linalg.inv(m)
        return InkPlaces(inv, high / H, turned)

    def _speckle(self, mesh, L35):
        """PLAN-looks 8: the paint texture of a surface (paint.speckle from its own points), kept per surface and seed."""
        from .paint import flicker_seed, speckle
        gran = float(L35.get("granulation", 0.0) or 0.0)
        seed = flicker_seed(getattr(self, "clock", None), L35.get("texture_motion", "stuck"))
        cache = self.__dict__.setdefault("_speck", Kept()); hit = cache.get((mesh,), (round(gran, 4), seed))
        if hit is None:
            cache.drop(lambda extra: extra[1] == seed)  # (flickering paint: only the texture of now)
            hit = cache.put((mesh,), (round(gran, 4), seed), speckle(np.asarray(mesh.points), gran, seed))
        return hit

    def _glowing(self, f, mesh, kk, glow, col, cb=None):
        """PLAN-looks 9.5: the factor f (None, (n,) or (n, 3)) times the glow of thin parts (look.glow_factor: lighter
        and paler, same hue), for the actor's colour col or the colours per point cb (the same array again for the same
        inputs). The light follows the camera, so light from behind always comes through the same parts: the glow does
        not depend on the camera and is baked like the soft shadows."""
        if glow <= 0 or kk not in getattr(self.ds, "classes", {}):
            return f
        from .look import glow_factor
        t = self._ao.thickness(mesh, self.ds, kk)
        ctup = tuple(np.round(np.asarray(col, np.float32), 4))
        cache = self.__dict__.setdefault("_glowf", Kept()); own = tuple(x for x in (f, t, cb) if x is not None)
        extra = (f is None, cb is None, ctup, round(glow, 4)); hit = cache.get(own, extra)
        if hit is not None:
            return hit
        base = col if cb is None else (cb[:, :3].astype(np.float32) / 255.0 if cb.dtype == np.uint8 else cb)
        g = glow_factor(base, t, glow)
        out = g if f is None else (g * (f[:, None] if np.ndim(f) == 1 else f)).astype(np.float32)
        return cache.put(own, extra, out)

    def _painted_factor(self, f, mesh, dark, L35):
        """The baked shadow f with the look's shadow colour and paint texture (the same array again for the same
        inputs, so nothing is sent to the card again)."""
        from .shading import cool_shadow
        hue = float(L35.get("band_hue", 0.0) or 0.0); gran = float(L35.get("granulation", 0.0) or 0.0)
        if hue <= 0 and gran <= 0:
            return f
        sp = self._speckle(mesh, L35) if gran > 0 else None
        cache = self.__dict__.setdefault("_paintf", Kept()); own = (f,) if sp is None else (f, sp)
        extra = (round(hue, 4), round(dark, 4)); hit = cache.get(own, extra)
        if hit is not None:
            return hit
        g = cool_shadow(f, dark, hue)
        if sp is not None:
            g = (g * (sp[:, None] if g.ndim == 2 else sp)).astype(np.float32)
        return cache.put(own, extra, g if g is not f else g.copy())  # (a value never refers to its owner)

    def _apply_floor(self, spec, L35, transparent, box):
        """PLAN-looks 2.3: a soft shadow on a floor under the lowest point of the shown box, from a light above the
        scene: one unlit square in the background's colour, darker where the structures' shadow falls. Never in
        transparent pictures (nor layer movies), and only on a plain background colour."""
        import pyvista as pv
        from .shading import floor_shadow
        bg = spec.get("style", {}).get("bg", "#000000")
        want = bool(L35.get("floor")) and not transparent and L35.get("background") not in ("gradient", "tomogram")
        act = getattr(self, "floor_actor", None)
        if not want:
            if act is not None:
                act.SetVisibility(False)
            return
        nz, ny, nx = self.shape  # (the clip box's faces may stand far outside the grid when nothing is clipped)
        x0, y0, z0, x1, y1, z1 = box
        x0, y0, z0 = max(float(x0), -0.5), max(float(y0), -0.5), max(float(z0), -0.5)
        x1, y1 = min(float(x1), nx - 0.5), min(float(y1), ny - 0.5)
        vis = self._visible_points(); zf = float(z0) - 0.5
        key = (zf, x0, y0, x1, y1, bg, bool(L35.get("fit_background")), tuple((kk, id(m), M, b) for kk, m, M, b in vis))
        if getattr(self, "_floor_key", None) != key or not all(a is b for a, b in zip(getattr(self, "_floor_src", []), [w[1] for w in vis])):
            m, (ox, oy), cell = floor_shadow(self._shadow_points(vis), zf, (x0, y0), (x1, y1))
            if L35.get("fit_background"):  # (2026-12-23: a crowded tomogram turned the whole floor a dirty grey)
                m = m * min(1.0, FLOOR_COVER / max(1e-6, float(m.mean())))
            gy, gx = m.shape
            grid = pv.ImageData(dimensions=(gx, gy, 1), spacing=(cell, cell, 1.0), origin=(ox, oy, zf)).extract_surface(algorithm=None)
            rgb = np.asarray(hex2rgb(bg), np.float32)[None, :] * (1.0 - FLOOR_DARK * m.ravel()[:, None])
            grid.point_data["floor_rgb"] = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
            if act is None:
                act = self.floor_actor = self.pl.add_mesh(grid, scalars="floor_rgb", rgb=True, lighting=False, pickable=False,
                                                          reset_camera=False, render=False, show_scalar_bar=False)
            else:
                act.mapper.SetInputData(grid)
            self._floor_key, self._floor_src = key, [w[1] for w in vis]
        act.SetVisibility(True)

    def _slice_depth(self, W, H):
        """Distance from the camera (along its view direction) of the tomogram slice at every pixel (rows from the top),
        inf where the slice is not. Worked out from the camera, so it is right also while the slice is see-through."""
        cam = self.pl.renderer.GetActiveCamera()
        M = cam.GetCompositeProjectionTransformMatrix(W / H, -1, 1)
        inv = np.linalg.inv(np.array([[M.GetElement(i, j) for j in range(4)] for i in range(4)]))
        from .look import bands, in_threads
        return np.concatenate(in_threads(lambda ab: self._slice_depth_rows(W, H, inv, *ab), bands(H)))

    def _slice_depth_rows(self, W, H, inv, y0, y1):
        """`_slice_depth` of the rows y0 .. y1 of the picture; inv: from the picture back into the scene."""
        cam = self.pl.renderer.GetActiveCamera()
        xs = (np.arange(W) + 0.5) / W * 2 - 1; ys = 1 - (np.arange(y0, y1) + 0.5) / H * 2
        X, Y = np.meshgrid(xs, ys)
        def unproject(zn):
            p = np.stack([X, Y, np.full_like(X, zn), np.ones_like(X)], -1) @ inv.T
            return p[..., :3] / p[..., 3:4]
        a, b = unproject(-1.0), unproject(1.0)
        at = getattr(self, "_slice_at", (2, None))
        i = at[0] if at[1] is not None else 2  # PLAN-3.7 10.2: a section along X or Y lies across that axis
        n, z = at[1] if i == "any" else (np.eye(3)[i], float(self.img.origin[2]) if i == 2 else at[1])  # (any: at an angle)
        with np.errstate(divide="ignore", invalid="ignore"):  # (looking along the slice: no t; those pixels are left out below)
            t = (z - a @ n) / ((b - a) @ n)
            P = a + (b - a) * t[..., None]
        nz, ny, nx = self.shape
        if i == 2:
            xl, xh = max(0.0, self.cplanes[0].GetOrigin()[0]), min(nx - 1.0, self.cplanes[1].GetOrigin()[0])
            yl, yh = max(0.0, self.cplanes[2].GetOrigin()[1]), min(ny - 1.0, self.cplanes[3].GetOrigin()[1])
            inside = np.isfinite(t) & (t >= 0) & (t <= 1) & (P[..., 0] >= xl) & (P[..., 0] <= xh) & (P[..., 1] >= yl) & (P[..., 1] <= yh)
        else:
            inside = np.isfinite(t) & (t >= 0) & (t <= 1)
            for j in range(3):
                if j != i:
                    inside &= (P[..., j] >= at[2][j][0]) & (P[..., j] <= at[2][j][1])
        pos = np.array(cam.GetPosition()); d = np.array(cam.GetDirectionOfProjection())
        with np.errstate(invalid="ignore"):
            depth = (P - pos) @ d
        return np.where(inside, depth, np.inf)

    @contextlib.contextmanager
    def _flat_pass(self):
        """Plain drawing for the passes that are read, not shown: no multisampling and no FXAA (both blend colours at
        the edges, so the colour that names a structure would be lost there), and none of the render passes (SSAA,
        SSAO, shadows: SSAA draws into a buffer of its own and leaves the window's depth buffer as it was). All is put
        back afterwards."""
        rw, ren = self.pl.ren_win, self.pl.renderer
        samples, fxaa, passes = rw.GetMultiSamples(), ren.GetUseFXAA(), ren.GetPass()
        rw.SetMultiSamples(0); ren.SetUseFXAA(False); ren.SetPass(None)
        try:
            yield
        finally:
            ren.SetPass(passes); ren.SetUseFXAA(fxaa); rw.SetMultiSamples(samples)

    def scene_depth(self):
        """Depth buffer (0..1, 1 where nothing is; rows from the top) of the frame just drawn, read when first asked
        for and kept for that frame; None for a card. The outline pass draws over the window's depth buffer, and with a
        render pass (Best, SSAO, shadows) VTK never writes the scene's depth into it: then the scene is drawn once more,
        plainly, which gives the depth of "Off" exactly."""
        if not getattr(self, "_depth_ok", False):
            return None
        if self._depth is None:
            from vtkmodules.util.numpy_support import vtk_to_numpy
            W, H = self.size; redraw = self.pl.renderer.GetPass() is not None
            with self._flat_pass():
                if redraw:
                    from .render import own_gl
                    own_gl(self.pl.ren_win); self.pl.render()
                arr = self.vtk.vtkFloatArray(); self.pl.ren_win.GetZbufferData(0, 0, W - 1, H - 1, arr)
            self._depth = vtk_to_numpy(arr).reshape(H, W)[::-1].copy()
        return self._depth

    def _id_look(self, a):
        """The mapper and property an actor is drawn with in the id pass: unlit, opaque, no colour array, on the same
        surface and clipping planes. Kept on the actor, so the surfaces are not sent to the graphics card again: switching
        the actor's own colour array off and back on did that twice a picture (about 60 ms each with 9 million
        triangles on the NVIDIA card)."""
        src = a.GetMapper(); mesh = src.GetInput()
        m = getattr(a, "_id_mapper", None)
        if m is None:
            m = self.vtk.vtkPolyDataMapper(); m.ScalarVisibilityOff(); m.SetClippingPlanes(src.GetClippingPlanes())
            m.SetResolveCoincidentTopology(src.GetResolveCoincidentTopology())
            fu = (self.vtk.reference(0.0), self.vtk.reference(0.0))
            src.GetRelativeCoincidentTopologyPolygonOffsetParameters(*fu)
            m.SetRelativeCoincidentTopologyPolygonOffsetParameters(float(fu[0]), float(fu[1]))
            pr = self.vtk.vtkProperty(); pr.SetLighting(False); pr.SetOpacity(1.0)
            pr.SetAmbient(1.0); pr.SetDiffuse(0.0); pr.SetSpecular(0.0); pr.SetFrontfaceCulling(False)
            a._id_mapper, a._id_prop = m, pr
        if src.GetClippingPlanes() is not m.GetClippingPlanes():
            m.SetClippingPlanes(src.GetClippingPlanes())
        if m.GetInput() is not mesh:
            m.SetInputData(mesh)
        own = a.GetProperty(); pr = a._id_prop
        pr.SetRepresentation(own.GetRepresentation()); pr.SetBackfaceCulling(own.GetBackfaceCulling())
        return m, pr

    def _id_pass(self, size, skip=()):
        """Draw every shown structure in a flat colour of its own, opaque, without the slice: (RGB image, depth buffer
        (rows from the top), {id colour: structure id}). For outlines between touching structures and of see-through ones."""
        from vtkmodules.util.numpy_support import vtk_to_numpy
        from . import shading
        self.scene_depth()  # kept before this pass draws over it
        saved = []; W, H = size; ids = {}; self._id_actors = {}
        objs = [(kk, a) for kk, a in self.actors.items() if a.GetVisibility() and kk not in skip] + \
               [(k[0], a) for k, a in self.comp_actors.items() if a is not None and a.GetVisibility() and k[0] not in skip]
        hidden = [a for kk, a in self.actors.items() if kk in skip and a.GetVisibility()] + \
                 [a for k, a in self.comp_actors.items() if a is not None and k[0] in skip and a.GetVisibility()]
        others = [self.slice_actor, self.bar_actor, *self.sil_actors.values(), *self.glow_actors.values(), *self.cut_actors.values(),
                  *getattr(self, "inner_actors", {}).values(), *getattr(self, "side_actors", {}).values(),
                  *getattr(self, "fill_actors", {}).values(), *getattr(self, "fill_surfaces", {}).values(),
                  *getattr(self, "fill_clouds", {}).values(),
                  *([self.angle_actor] if getattr(self, "angle_actor", None) is not None else []),
                  getattr(self, "crop_actor", None), *getattr(self, "line_actors", {}).values(),
                  *[a for t in getattr(self, "marker_actors", {}).values() for a in t],
                  *getattr(self, "blur_actors", {}).values(), *getattr(self, "chain_actors", {}).values(),
                  getattr(self, "morph_actor", None), getattr(self, "floor_actor", None)]
        # (10.4: the structure's own actor stands for its inside here; 12: mesh lines get no outline)
        for a in others + hidden:
            if a is not None:
                saved.append(("vis", a, a.GetVisibility())); a.SetVisibility(False)
        for i, (kk, a) in enumerate(objs, start=1):
            c = (40 * (i % 6) + 30, 40 * ((i // 6) % 6) + 30, 40 * ((i // 36) % 6) + 30)  # well apart, so edges are clear
            ids[c] = kk; self._id_actors[c] = a
            m, pr = self._id_look(a)
            pr.SetColor(c[0] / 255, c[1] / 255, c[2] / 255)
            saved.append(("look", a, (a.GetMapper(), a.GetProperty()))); a.SetMapper(m); a.SetProperty(pr)
            own_sp = shading.for_id_pass(a)  # PLAN-looks 2.3: the look's shader code never reaches the id picture
            if own_sp is not None:
                saved.append(("shader", a, own_sp))
        peel = self.peeling; self._set_peeling(False)
        self.pl.set_background((0, 0, 0)); self.bg = None  # set again by the next frame
        # Plain drawing for this pass (_flat_pass): real shadows with these unlit flat colours gave "Could not set shader
        # program" errors on NVIDIA (see shadows.unlit_to_ambient), SSAO would darken the colours that name each
        # structure, and smoothing would blend them at the edges.
        try:
            with self._flat_pass():
                from .render import own_gl
                own_gl(self.pl.ren_win); self.pl.render(); img = self.pl.screenshot(None)
                arr = self.vtk.vtkFloatArray(); self.pl.ren_win.GetZbufferData(0, 0, W - 1, H - 1, arr)
                zb = vtk_to_numpy(arr).reshape(H, W)[::-1].copy()
        finally:
            for kind, a, v in saved:
                if kind == "vis":
                    a.SetVisibility(v)
                elif kind == "shader":
                    a.SetShaderProperty(v)
                else:
                    a.SetMapper(v[0]); a.SetProperty(v[1])
            self._set_peeling(peel)
        self._last_id = (img[..., :3], zb)
        return img[..., :3], zb, ids

    def _fx_mods(self):
        """(array module, ndimage module) for the picture effects of this frame: CuPy's on the NVIDIA card for the
        preview when chosen and ready (`draw` sets `_fx_gpu`, 3.7 4.6), else NumPy's and SciPy's (always for movies)."""
        from .gpu_effects import modules
        return modules(getattr(self, "_fx_gpu", False))

    def _halo(self, L35, H):
        """Rows beside a band of the picture that the outlines and wet edges of the band look at (a multiple of 2)."""
        from .look import OUTLINE_PX
        from .paint import WET_WIDTH
        w = OUTLINE_PX[L35["outline"]] * H / 1080.0 * max(1.0, float(L35.get("outline_outer", 1.0) or 1.0))
        reach = 12 + 4 * w + (18.0 * H / 1080.0 if L35["outline_colour"] == "glow" else 0.0) + \
            (4 * WET_WIDTH * H / 1080.0 if float(L35.get("edge_pool", 0.0) or 0.0) > 0 else 0.0)
        return 2 * int(np.ceil(reach / 2.0))

    def _outlines_and_fade(self, img, s, spec, size, L35, transparent):
        """The depth fade, wet edges and outlines. What VTK has to draw or tell comes first; the work on the pixels is
        then done in bands of rows, in threads (NumPy lets go of Python's lock; the same numbers as in one piece: each
        band sees `_halo` rows beyond its own)."""
        from .look import THREADS, in_threads
        xp, _ = self._fx_mods(); W, H = size; pool = float(L35.get("edge_pool", 0.0) or 0.0) > 0
        zb = sd = idp = full = None; inks = []
        if L35["depth_fade"] != "off":
            zb = self.scene_depth()
            if 0.0 < (float(s.get("slice", 0)) if self.slice_visible() else 0.0) < 1.0:
                sd = self._slice_depth(W, H)

        def id_picture(skip=()):  # (picture, depth, ids, actors); the next pass numbers its own
            return (*self._id_pass(size, skip), self._id_actors)
        if pool:
            idp = id_picture()
        if L35["outline"] != "off":
            going = dict(getattr(self, "_presence", {}))
            if going:  # [(None, without all that goes), (how far it is there, with that too), ...]: what goes at another pace is a
                # step of its own (2026-12-24: a structure going while a model came shared one mean of a half, so the model's
                # outlines switched on in one frame at the end), as for the shadows
                groups = {}; skip = set(going); inks = [(None, id_picture(set(skip)))]
                for kk, w in going.items():
                    groups.setdefault(round(w, 1) if len(set(going.values())) > 2 else w, []).append(kk)
                for g in sorted(groups, reverse=True):
                    skip -= set(groups[g]); inks.append((float(np.mean([going[kk] for kk in groups[g]])), id_picture(set(skip))))
            else:
                full = id_picture() if idp is None else idp
        place = self._ink_places(size) if float(L35.get("outline_wobble", 0.0) or 0.0) > 0 else None
        n = THREADS if xp is np and not (zb is not None and not s.get("dr")) else 1  # (no range given: it is measured on the whole)
        halo = self._halo(L35, H); n = max(1, min(n, H // max(2, 2 * halo)))
        cuts = [2 * int(v) for v in np.linspace(0, H // 2, n + 1)]; cuts[-1] = H
        res = np.empty_like(img) if n > 1 else None

        def band(i):
            a, b = cuts[i], cuts[i + 1]; lo, hi = max(0, a - halo), min(H, b + halo)

            def rows(x):
                return None if x is None else x[lo:hi]

            def ids(p):
                return None if p is None else (p[0][lo:hi], p[1][lo:hi], *p[2:])
            got = self._ink_band(img[lo:hi], s, spec, size, L35, transparent, rows(zb), rows(sd), ids(idp), [(w, ids(p)) for w, p in inks], ids(full), place, lo)
            if res is None:
                return got
            res[a:b] = got[a - lo:b - lo]
        got = in_threads(band, range(n))
        return got[0] if res is None else res

    def _ink_band(self, img, s, spec, size, L35, transparent, zb, sd, idp, inks, full, place, y0):
        """`_outlines_and_fade` of the rows of the picture from y0 on: img, the scene's depth zb, the see-through slice's
        depth sd, and the id pictures (picture, depth, ids) for the wet edges and the outlines (None: not needed);
        inks: the id pictures of the outlines step by step while something is going."""
        xp, nd = self._fx_mods()
        from .look import FADE_AMOUNT
        W, H = size; out = xp.asarray(img).astype(xp.float32)
        cam = self.pl.renderer.GetActiveCamera(); n, f = cam.GetClippingRange(); ortho = cam.GetParallelProjection()

        def linear(zb):
            if ortho:
                return n + zb * (f - n)
            zn = 2.0 * zb - 1.0
            return 2.0 * n * f / xp.maximum(1e-9, f + n - zn * (f - n))
        bgc = xp.asarray(hex2rgb(spec.get("style", {}).get("bg", "#000000"))) * 255
        if L35["depth_fade"] != "off":  # far things fade towards the background (towards white over the slice)
            zb = xp.asarray(zb); fg = zb < 0.99999; lin = linear(zb)
            amount = FADE_AMOUNT[L35["depth_fade"]]

            def fade_of(lin, fg):
                near, far = s.get("dr") or (float(xp.min(lin[fg])) if fg.any() else n, float(xp.max(lin[fg])) if fg.any() else f)
                t = xp.clip((lin - (near + 0.4 * (far - near))) / max(1e-6, 0.6 * (far - near)), 0, 1) * amount
                t[~fg] = 0
                return t
            op = float(s.get("slice", 0)) if self.slice_visible() else 0.0
            if 0.0 < op < 1.0:
                # A see-through slice is not in the depth buffer: without this the far slice lost its fade (and the picture
                # jumped) the moment the slice began to fade out. Its depth is worked out here instead, and the fade
                # goes smoothly from "with the slice" (opaque) to "without it" (gone).
                sd = xp.asarray(sd)
                ok = xp.isfinite(sd) & (~fg | (sd < lin))
                t = op * fade_of(xp.where(ok, sd, lin), fg | ok) + (1 - op) * fade_of(lin, fg)
            else:
                t = fade_of(lin, fg)
            m = t > 0.002
            to = xp.asarray([255.0, 255.0, 255.0]) if L35["background"] == "tomogram" else bgc
            tint = L35.get("depth_tint", "none")  # PLAN-looks 2.3: towards the background itself, or a pale haze
            if tint == "haze":
                from .look import HAZE
                to = xp.asarray(hex2rgb(HAZE)) * 255
            elif tint == "paper":
                to = bgc
            out[..., :3][m] = out[..., :3][m] * (1 - t[m][:, None]) + to * t[m][:, None]
        if idp is not None:  # PLAN-looks 8: darker paint along the inside of each edge
            from .paint import wet_edge
            idimg, zb = xp.asarray(idp[0]), xp.asarray(idp[1])
            out = wet_edge(out, idimg, zb >= 0.99999, float(L35["edge_pool"]), H, xp, nd)
        if L35["outline"] != "off":
            if inks:  # 3.7 1.4 (R20): the outlines with and without what is going, blended by how far it is there
                plain = out; out = self._outlines(plain.copy(), s, spec, size, L35, transparent, linear, f, inks[0][1], place, y0)
                for w, pic in inks[1:]:
                    more = self._outlines(plain.copy(), s, spec, size, L35, transparent, linear, f, pic, place, y0)
                    out = (1.0 - w) * out + w * more
            else:
                out = self._outlines(out, s, spec, size, L35, transparent, linear, f, full, place, y0)
        return xp.clip(xp.round(out), 0, 255).astype(xp.uint8)

    def _outlines(self, out, s, spec, size, L35, transparent, linear, f, idp, place=None, y0=0):
        """The outlines of the id picture idp drawn over `out` (float, changed and returned), both the picture's rows from
        y0 on; place: `_ink_places`, for the wobble."""
        xp, nd = self._fx_mods(); bf = {} if xp is np else {"brute_force": True}  # (CuPy: more than one iteration)
        from .look import OUTLINE_PX
        W, H = size
        if True:
            idimg, zb, ids, actors = idp
            idimg, zb = xp.asarray(idimg), xp.asarray(zb)
            bg = zb >= 0.99999; lin = xp.where(bg, f * 4.0, linear(zb))
            thr = 0.012 if float(s.get("e", 0)) > 0.5 else 0.02
            from .look import outline_edges
            edge = outline_edges(lin, bg, idimg if L35["between"] else None, thr, xp=xp)
            only = (s.get("lk") or {}).get("outline_only")  # this part outlines these structures only
            only = None if only is None else set(only)

            def plain_one(kk):
                if only is not None:
                    return self.ds.classes.get(kk, {}).get("key") not in only
                return class_spec(spec, self.ds, kk).get("no_outline")
            plain = [c[0] * 65536 + c[1] * 256 + c[2] for c, kk in ids.items() if plain_one(kk)]
            if plain:  # structures drawn without an outline (Structures step, or this part's list): no edge on them
                code = idimg[..., 0].astype(xp.int64) * 65536 + idimg[..., 1].astype(xp.int64) * 256 + idimg[..., 2]
                edge &= ~xp.isin(code, xp.asarray(plain))
            w = OUTLINE_PX[L35["outline"]] * H / 1080.0
            it = grown = int(max(0, round((w - 1.0) / 2)))
            outer = float(L35.get("outline_outer", 1.0) or 1.0)
            if outer > 1.0:  # PLAN-looks 2.3: silhouettes (next to the background) thicker than the edges inside
                sil = edge & nd.binary_dilation(bg, iterations=1, **bf)
                it_o = grown = int(max(0, round((w * outer - 1.0) / 2)))
                # (PLAN-looks 4: the extra width grows outwards only, into the background, so thin filaments and small
                # particles keep their colour inside a bold outline)
                edge = (nd.binary_dilation(edge, iterations=it, **bf) if it else edge) | \
                    ((nd.binary_dilation(sil, iterations=it_o, **bf) & bg) if it_o else sil)
            elif it:
                edge = nd.binary_dilation(edge, iterations=it, **bf)
            if L35.get("outline_small"):  # (after stage A) on objects too small for the outline: a ring round the outside
                r = max(2, int(round(w * 1.5)))  # (an opening with a square, at half size for wide lines)
                q = 2 if r >= 4 else 1
                u = ~bg[::q, ::q]; rq = max(1, r // q)
                wide = square(square(u, rq, xp.logical_and), rq, xp.logical_or)
                if q > 1:
                    wide = xp.repeat(xp.repeat(wide, q, axis=0), q, axis=1)[:bg.shape[0], :bg.shape[1]]
                se = edge & ~(wide | bg)  # edges on small objects
                if se.any():
                    edge = (edge & ~se) | (plus(se) & bg)  # (a plus, not a square: round rings, not boxes)
            if float(L35.get("outline_wobble", 0.0) or 0.0) > 0:  # PLAN-looks 8: ink of uneven width
                from .paint import ink_field, wobble
                code = idimg[..., 0].astype(xp.int32) * 65536 + idimg[..., 1].astype(xp.int32) * 256 + idimg[..., 2]
                moved = {c[0] * 65536 + c[1] * 256 + c[2]: place.turned[id(a)] for c, a in actors.items() if id(a) in place.turned}
                field = ink_field(edge, bg, zb, code, place._replace(moved=moved), grown, W, H, y0, xp, nd)
                edge = wobble(edge, float(L35["outline_wobble"]), field)
            if L35["glass"] and L35["glass_outline"] != "all":  # see-through membranes: only their outer edge, or none
                key0 = idimg[..., 0].astype(xp.int64) * 65536 + idimg[..., 1].astype(xp.int64) * 256 + idimg[..., 2]
                glass_ids = [c[0] * 65536 + c[1] * 256 + c[2] for c, kk in ids.items() if self._membrane(spec, kk)]
                if glass_ids:
                    gm = xp.isin(key0, xp.asarray(glass_ids)) & ~bg
                    if L35["glass_outline"] == "none":
                        edge &= ~nd.binary_dilation(gm, iterations=2, **bf)
                    else:  # keep the edge where a membrane meets something else; drop its folds and inner walls
                        edge &= ~nd.binary_erosion(gm, iterations=2, **bf)
            reach = grown + 3  # (the line itself, the wobble, the soft edge and small objects' rings)
            alpha = xp.clip(nd.gaussian_filter(edge.astype(xp.float32), 0.5) * 1.6, 0, 1) * 0.9
            glow = L35["outline_colour"] == "glow"
            col = xp.zeros((*edge.shape, 3), xp.float32) + {"black": 0.0, "glow": 190.0}.get(L35["outline_colour"], 40.0)
            if L35["outline_colour"] == "paper":  # PLAN-looks 2.3: a dark shade of the background
                from .look import paper_ink  # (PLAN-looks 6: turned cool, an ink line on the paper)
                col = col * 0 + xp.asarray(hex2rgb(paper_ink(spec.get("style", {}).get("bg", "#000000"))), xp.float32) * 255
            if L35["outline_colour"] == "ink" and not L35["glass"]:  # (after stage A) the colour under the line, darker
                from .look import paper_ink  # and cooler; round the outside (over the background) the paper's own ink
                m = alpha > 0.004; ink = xp.asarray(INK_SHADE, xp.float32)
                paper = xp.asarray(hex2rgb(paper_ink(spec.get("style", {}).get("bg", "#000000"))), xp.float32) * 255
                col[m] = xp.where(bg[m][:, None], paper, out[..., :3][m] * ink)
            elif L35["outline_colour"] in ("shade", "glow", "ink") or L35["glass"]:
                key = idimg[..., 0].astype(xp.int64) * 65536 + idimg[..., 1].astype(xp.int64) * 256 + idimg[..., 2]
                lut = {c[0] * 65536 + c[1] * 256 + c[2]: kk for c, kk in ids.items()}
                near_id = beside(key, bg, reach, nd, xp)  # the structure next to each outline pixel
                for code, kk in lut.items():
                    m = near_id == code
                    if not m.any():
                        continue
                    if L35["glass"] and self._membrane(spec, kk):  # see-through membranes: a lighter, warm outline
                        alpha[m] *= 0.55; col[m] = xp.asarray((110.0, 100.0, 85.0), xp.float32)
                    elif L35["outline_colour"] == "ink":  # (after stage A) a dark, slightly cool shade of the colour as drawn
                        c = xp.asarray(getattr(self, "_legend_col", {}).get(kk) or hex2rgb(
                            class_spec(spec, self.ds, kk).get("color", self.ds.classes[kk]["color"])), xp.float32)
                        col[m] = c * xp.asarray(INK_SHADE, xp.float32) * 255
                    elif L35["outline_colour"] == "shade":
                        c = class_spec(spec, self.ds, kk).get("color", self.ds.classes[kk]["color"])
                        col[m] = xp.asarray(hex2rgb(c)) * 255 * 0.45
                    elif glow:  # the structure's own colour, lighter, so the edge seems to shine
                        c = xp.asarray(hex2rgb(class_spec(spec, self.ds, kk).get("color", self.ds.classes[kk]["color"])))
                        col[m] = (c + (1.0 - c) * 0.2) * 255
            from .look import is_dark
            if L35.get("fit_background") and not glow and is_dark(spec.get("style", {}).get("bg", "#000000")):
                # 2026-12-23: a dark line vanishes on black and only makes the objects smaller: round their outside the
                # line is a light shade of each one's own colour (between structures it stays dark)
                key = idimg[..., 0].astype(xp.int64) * 65536 + idimg[..., 1].astype(xp.int64) * 256 + idimg[..., 2]
                near_id = beside(key, bg, reach, nd, xp)
                rim = nd.binary_dilation(bg, iterations=it + 2, **bf) & (alpha > 0.004)
                for c, kk in ids.items():
                    m = rim & (near_id == c[0] * 65536 + c[1] * 256 + c[2])
                    if m.any():
                        own = xp.asarray(getattr(self, "_legend_col", {}).get(kk) or hex2rgb(
                            class_spec(spec, self.ds, kk).get("color", self.ds.classes[kk]["color"])), xp.float32)
                        col[m] = (own + (1.0 - own) * RIM_LIGHT) * 255
            if glow:
                alpha = xp.minimum(1.0, alpha / 0.9)
            m = alpha > 0.004  # only where there is an outline
            a3 = alpha[m][:, None]
            if transparent and out.shape[2] == 4:  # the line laid over what is there, which may be nothing
                was = out[..., 3][m][:, None] / 255.0 * (1 - a3); al = was + a3
                out[..., :3][m] = (out[..., :3][m] * was + col[m] * a3) / al; out[..., 3][m] = al[:, 0] * 255
            else:
                out[..., :3][m] = out[..., :3][m] * (1 - a3) + col[m] * a3
            if glow:  # a soft halo around each edge, added on top (light adds up, as on an X-ray screen)
                sg = 4.0 * H / 1080.0
                halo = xp.stack([nd.gaussian_filter(alpha * col[..., i], sg) for i in range(3)], axis=-1) * 0.9
                if transparent and out.shape[2] == 4:
                    al = xp.maximum(out[..., 3], xp.clip(halo.max(axis=-1), 0, 255)); on = al > 0.5
                    out[..., :3][on] = (out[..., :3][on] * out[..., 3][on][:, None] + halo[on] * 255) / al[on][:, None]
                    out[..., 3] = al
                else:
                    out[..., :3] = out[..., :3] + halo
        return out

    def _vignette_state(self, s, spec, lk, size):
        """Vignette (and background blur) of this frame, or None: the close-up's own settings, else the Look step's."""
        part = self._part(spec, s.get("part")) or {}
        lv = lk["vignette"]; own = part.get("vignette") if part.get("type") == "focus" and isinstance(part.get("vignette"), dict) else None
        cfg = dict(lv); cfg["blur"] = dict(lv["blur"])
        if own:
            cfg.update({k: v for k, v in own.items() if k != "blur"}); cfg["blur"].update(own.get("blur") or {})
        e = float(s["e"]); items = self._focus_items(s["target"]); in_close = bool(items) and e > 0
        if own is not None and own.get("on") != "default":
            f = e if (own.get("on", True) and in_close) else 0.0
        elif lv["when"] == "always":  # (3.6: own "on": "default" = the Look step's vignette, with this close-up's own blur)
            f = 1.0
        elif lv["when"] == "closeups":
            f = e if in_close else 0.0
        else:
            f = 0.0
        # background blur: in close-ups only, whatever the vignette does (the close-up's own choice, else the Look step's)
        own_blur = (own.get("blur") or {}).get("on") if own is not None and "blur" in own else None
        fb = e if in_close and (lv["blur"].get("on") if own_blur is None else own_blur) else 0.0
        if f <= 0 and fb <= 0:
            return None
        W, H = size; cx, cy = W / 2, H / 2
        if in_close:  # centred on the focused objects, wherever they are in the frame
            try:
                lo, hi = self.ds.targets_box(s["target"]); c = (np.asarray(lo) + np.asarray(hi)) / 2
                ren = self.pl.renderer; ren.SetWorldPoint(*c, 1.0); ren.WorldToDisplay(); dx, dy, _ = ren.GetDisplayPoint()
                cx, cy = min(max(dx, 0), W), min(max(H - dy, 0), H)
            except (KeyError, IndexError, TypeError, ValueError):
                pass
        col = (0, 0, 0) if cfg.get("colour", "black") == "black" else tuple(255 * v for v in hex2rgb(spec.get("style", {}).get("bg", "#000000")))
        blur = float(cfg["blur"].get("strength", 0.5)) * fb
        if getattr(self, "blur_cap", None) is not None:  # preview playback: the lightest level (3.6)
            blur = min(blur, float(self.blur_cap) * fb)
        return dict(a=float(cfg["strength"]) * max(0.0, f), cx=cx, cy=cy, size=float(cfg["size"]), soft=float(cfg["softness"]),
                    shape=cfg.get("shape", "round"), colour=col, blur=blur, target=s["target"])

    def _apply_vignette(self, img, v, transparent):
        from .look import vignette_weight
        xp, _ = self._fx_mods(); img = xp.asarray(img); H, W = img.shape[:2]
        key = (W, H, round(v["cx"]), round(v["cy"]), v["size"], v["soft"], v["shape"])
        if getattr(self, "_vig_w", (None,))[0] != key:
            self._vig_w = (key, vignette_weight(W, H, v["cx"], v["cy"], v["size"], v["soft"], v["shape"]))
        if xp is not np and getattr(self, "_vig_w_card", (None,))[0] is not self._vig_w:  # a copy on the card, made once
            self._vig_w_card = (self._vig_w, xp.asarray(self._vig_w[1]))
        if xp is np:  # (in bands of rows, in threads)
            from .look import bands, in_threads
            col = np.asarray(v["colour"], np.float32); alpha = transparent and img.shape[2] == 4

            def rows(ab):
                r = slice(*ab); w = self._vig_w[1][r] * v["a"]; out = img[r].astype(np.float32)
                if alpha:
                    out[..., 3] *= 1 - w
                else:
                    out[..., :3] = out[..., :3] * (1 - w[..., None]) + col * w[..., None]
                return out.astype(np.uint8)
            return np.concatenate(in_threads(rows, bands(H)))
        w = self._vig_w_card[1] * v["a"]
        out = img.astype(xp.float32)
        if transparent and img.shape[2] == 4:
            out[..., 3] *= 1 - w
        else:
            out[..., :3] = out[..., :3] * (1 - w[..., None]) + xp.asarray(v["colour"], xp.float32) * w[..., None]
        return out.astype(xp.uint8)

    def _apply_blur(self, v):
        """Before drawing: VTK's own depth of field is never used (it kept only a thin slab sharp, so it blurred
        nearly everything); see `_background_blur`."""
        if getattr(self, "_dof", False):
            self.pl.disable_depth_of_field(); self._dof = False

    def _background_blur(self, img, v, zb, size):
        """Background blur in close-ups (3.5): the objects in focus stay sharp and everything else (the tomogram, the
        other structures, the background) is blurred: a little where it is as far from the camera as the objects, fully
        where it is clearly in front of them or behind them. Sharp pixels are left out of the blur, so no halo spreads
        around the objects."""
        xp, nd = self._fx_mods(); img, zb = xp.asarray(img), xp.asarray(zb)
        H, W = img.shape[:2]
        cam = self.pl.renderer.GetActiveCamera(); n, f = cam.GetClippingRange(); ortho = cam.GetParallelProjection()
        if ortho:
            lin = n + zb * (f - n)
        else:
            lin = 2.0 * n * f / xp.maximum(1e-9, f + n - (2.0 * zb - 1.0) * (f - n))
        lin = xp.where(zb >= 0.99999, xp.inf, lin)
        pos = np.array(cam.GetPosition()); d = np.array(cam.GetDirectionOfProjection())
        try:
            lo, hi = self.ds.targets_box(v["target"], pad=False)
            corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
            dep = (corners - pos) @ d; near, far = float(dep.min()), float(dep.max())
        except (KeyError, IndexError, TypeError, ValueError):
            near = far = float(np.linalg.norm(np.array(cam.GetFocalPoint()) - pos))
        span = max(0.25 * (far - near), 0.03 * max(far, 1e-6))
        wd = xp.clip(xp.maximum(lin - far, near - lin) / span, 0, 1)  # 0 at the objects' depth .. 1 well away from it
        # the objects in focus: their pixels in the flat-colour pass (the outline pass may have drawn it already)
        if getattr(self, "_last_id", None) is None:
            self._id_pass(size)
        idimg = xp.asarray(self._last_id[0])
        want = set()
        for k, comp in self._focus_items(v["target"]):
            a = None if comp is None else self.comp_actors.get((k, int(comp)))
            if a is None or not a.GetVisibility():  # a whole structure, or its objects drawn by the structure itself ("keep")
                a = self.actors.get(k)
            want.update(c for c, act in self._id_actors.items() if act is a)
        sharp = xp.zeros((H, W), bool)
        for c in want:
            sharp |= (idimg[..., 0] == c[0]) & (idimg[..., 1] == c[1]) & (idimg[..., 2] == c[2])
        w = xp.where(sharp, 0.0, 0.55 + 0.45 * wd).astype(xp.float32)
        sigma = (2.0 + 16.0 * float(v["blur"])) * H / 1080.0; sw = 0.8 * H / 1080.0 + 0.4
        out = img.astype(xp.float32); keep = (~sharp).astype(xp.float32)
        if out.shape[2] == 4:  # (a see-through picture: empty pixels have no colour to blur in)
            out[..., :3] *= out[..., 3:4] / 255.0
        if xp is np:  # (all the blurs at once, in threads; the same numbers)
            from .look import bands, blurred, in_threads
            nc = out.shape[2]
            w, wt, *bl = blurred([w, keep] + [out[..., c] * keep for c in range(nc)], [sw] + [sigma] * (nc + 1))

            def rows(ab):
                r = slice(*ab)
                for c in range(nc):
                    out[r, :, c] = out[r, :, c] * (1 - w[r]) + bl[c][r] / np.maximum(wt[r], 1e-4) * w[r]
                if nc == 4:
                    out[r, :, :3] *= 255.0 / np.maximum(out[r, :, 3:4], 0.5)
                return np.clip(np.round(out[r]), 0, 255).astype(np.uint8)
            return np.concatenate(in_threads(rows, bands(H)))
        w = nd.gaussian_filter(w, sw); wt = nd.gaussian_filter(keep, sigma)
        for c in range(out.shape[2]):
            bl = nd.gaussian_filter(out[..., c] * keep, sigma) / xp.maximum(wt, 1e-4)
            out[..., c] = out[..., c] * (1 - w) + bl * w
        if out.shape[2] == 4:
            out[..., :3] *= 255.0 / xp.maximum(out[..., 3:4], 0.5)
        return xp.clip(xp.round(out), 0, 255).astype(xp.uint8)
