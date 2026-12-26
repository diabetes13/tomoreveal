"""PLAN-3.7 Phase 12 in the renderer (mixed into Renderer): mesh styles drawn by a line actor beside each structure's
actor, and colours from a measurement (per point, also under the baked soft shadows). Geometry and values come from
surface_styles; this module keeps the VTK side and the caches (checked by identity: ids are reused)."""
import numpy as np

from . import surface_styles as ss

CACHE = 24


def _remember(cache, key, owner, value):
    cache[key] = (owner, value)
    while len(cache) > CACHE:
        cache.pop(next(iter(cache)))
    return value


def _lookup(cache, key, owner):
    hit = cache.get(key)
    return hit[1] if hit is not None and hit[0] is owner else None


def _set_cb(act, rgb, mesh):
    """act._cb_rgb = rgb for `mesh`, keeping the earlier array when the colours are the same (PLAN-looks 2.1: then the
    composer sends nothing to the graphics card again)."""
    old = getattr(act, "_cb_rgb", None)
    if old is not None and getattr(act, "_cb_for", None) is mesh and old.shape == rgb.shape and old.dtype == rgb.dtype \
            and np.array_equal(old, rgb):
        return
    act._cb_rgb = rgb; act._cb_for = mesh


class MeshStyles:
    def _styles_reset(self):
        """Each frame, before the styles: no structure coloured yet (the key lists what this frame colours)."""
        self._cb_keys = {}
        live = {id(a): a for a in list(self.actors.values()) + [a for a in self.comp_actors.values() if a is not None]}
        acts = getattr(self, "line_actors", {})
        for key in [k for k, la in acts.items() if live.get(k) is not la._owner]:
            self.pl.remove_actor(acts.pop(key), render=False)  # (its structure or object is gone)
        for la in acts.values():
            la.SetVisibility(False)

    def style_for(self, spec, kk):
        from .look import style_of
        return style_of(spec, self.ds.classes[kk]["key"], getattr(self, "_own_styles", None))

    def _drawn_mesh(self, kk, act):
        """The PyVista surface an actor draws now (its mapper holds a copy made by PyVista, not this object)."""
        m = getattr(act, "_shown_mesh", None)
        return m if m is not None else self.mesh_of(kk)

    # ---- colour by a measurement
    def _values_of(self, spec, kk, mesh, cb):
        """(values per point of `mesh` (structure kk's surface, a cut or thinned copy, or one of its objects), lo, hi)."""
        ds = self.ds; nm = ss.nm_per_voxel(spec, ds); base = self._whole_of(kk)  # (a cut changes no measurement: P-05)
        other = None
        if cb["by"] == "distance" and cb.get("to"):
            oid = ds.id_of(cb["to"]); other = self._whole_of(oid) if oid is not None else None
        ck = (kk, id(base), id(other), nm, tuple(sorted((k, str(v)) for k, v in cb.items() if k not in ("ramp", "reverse"))))
        if not hasattr(self, "_cb_vals"):
            self._cb_vals, self._cb_moved = {}, {}
        got = _lookup(self._cb_vals, ck, base)
        if got is None or (other is not None and got[3] is not other):
            v, lo, hi = ss.values(ds, kk, base, cb, nm, other_mesh=other)
            got = _remember(self._cb_vals, ck, base, (v, lo, hi, other))
        v, lo, hi, _ = got

        def carried(src, vals, dst):  # (the nearest point of the surface it was made from)
            if dst is src:
                return vals
            tk = (id(src), id(dst), ck); moved = _lookup(self._cb_moved, tk, dst)
            if moved is None or moved[1] is not got:
                moved = _remember(self._cb_moved, tk, dst, (ss.transfer(np.asarray(src.points), vals, np.asarray(dst.points)), got))
            return moved[0]
        apart = self._apart.get(kk)
        if apart is not None and (mesh is apart or mesh is self._drawn_mesh(kk, self.actors[kk])):
            # P-02: objects moved apart: the same points in the same order as before (dots: a thinned copy of those)
            return carried(apart, carried(base, v, self.mesh_of(kk)), mesh), lo, hi
        return carried(base, v, mesh), lo, hi

    def _whole_of(self, kk):
        """Structure kk's surface as this frame draws it, before any cut."""
        m = self.whole.get(kk)
        return m if m is not None else self.mesh_of(kk)

    def _objects_at(self, kk, mesh):
        """The object of each point of a surface; objects moved apart are looked up where they were (the same points)."""
        src = self.mesh_of(kk) if mesh is self._apart.get(kk) else mesh
        return ss.object_of_points(self.ds, kk, np.asarray(src.points, np.float64))

    def _colour_by(self, spec, kk, act, st, mesh):
        """act._cb_rgb: N x 3 colours (0..1) for `mesh`, blended towards the actor's colour where the part greys or tints
        the structure; None for its own colour."""
        cb = ss.colour_of(st)
        pd = mesh.point_data if mesh is not None else {}
        if cb is None and mesh is not None and mesh.n_points and ("model_rgb" in pd or "model_dim" in pd):  # PLAN-3.7 14
            own = np.asarray(self._legend_col.get(kk, act.GetProperty().GetColor()), np.float32)  # a model coloured by
            rgb = np.asarray(pd["model_rgb"], np.float32) / 255.0 if "model_rgb" in pd else \
                np.repeat(own[None, :], mesh.n_points, 0)                                       # chain, element...
            if "model_dim" in pd:  # 2026-12-15: the chains not highlighted, towards grey
                d = np.asarray(pd["model_dim"], np.float32)[:, None]; g = np.float32(0.68)  # (a light grey)
                rgb = (1 - d) * rgb + d * g
            col = np.asarray(act.GetProperty().GetColor(), np.float32); d = float(np.linalg.norm(col - own))
            if d > 1e-3:
                t = min(1.0, d / 0.3); rgb = (1 - t) * rgb + t * col[None, :]
            _set_cb(act, rgb, mesh); return
        if cb is None or mesh is None or mesh.n_points == 0:
            act._cb_rgb = None; return
        try:
            v, lo, hi = self._values_of(spec, kk, mesh, cb)
        except (KeyError, ValueError, IndexError, MemoryError):
            act._cb_rgb = None; return
        rgb = ss.to_rgb(v, lo, hi, cb)
        own = np.asarray(self._legend_col.get(kk, act.GetProperty().GetColor()), np.float32)
        col = np.asarray(act.GetProperty().GetColor(), np.float32); d = float(np.linalg.norm(col - own))
        if d > 1e-3:  # greyed or tinted in this part: towards that colour, smoothly with the change
            t = min(1.0, d / 0.3); rgb = (1 - t) * rgb + t * col[None, :]
        _set_cb(act, rgb, mesh)
        ds = self.ds; key = ds.classes[kk]["key"]
        if key not in self._cb_keys:
            names = {c["key"]: c.get("name", c["key"]) for c in ds.classes.values()}
            from .parts import class_spec
            nm = ss.nm_per_voxel(spec, ds)
            self._cb_keys[key] = dict(title=ss.key_title(cb, class_spec(spec, ds, kk).get("name", ds.classes[kk]["name"]), names, nm),
                                      lo=lo, hi=hi, cb=cb)

    def _plain_colours(self):
        """Structures coloured by a measurement whose colours the baked shadows did not take: the colours alone."""
        acts = list(self.actors.values()) + [a for a in self.comp_actors.values() if a is not None]
        for act in acts:
            cb = getattr(act, "_cb_rgb", None)
            if cb is None or not act.GetVisibility() or act.mapper.GetScalarVisibility():
                continue
            m = getattr(act, "_cb_for", None)
            if m is None or m.n_points != len(cb):
                continue
            from .shading import vertex_colours
            vertex_colours(act, m, None, None, cb)  # PLAN-looks 2.1: the same composer as the shadows

    # ---- mesh styles
    def _lines_of(self, kk, mesh, kind, spacing):
        if not hasattr(self, "_line_cache"):
            self._line_cache = {}
        key = (id(mesh), kind, round(float(spacing), 2))
        got = _lookup(self._line_cache, key, mesh)
        if got is None:
            L = ss.lines_for(kind, mesh, spacing)
            try:  # (inner walls of hollow objects: their lines are left out)
                L.drop_inner(ss.inner_walls(mesh, self._objects_at(kk, mesh)))
            except (KeyError, ValueError, IndexError, TypeError):
                pass
            got = _remember(self._line_cache, key, mesh, L)
        return got

    def _line_actor(self, act):
        acts = getattr(self, "line_actors", None)
        if acts is None:
            acts = self.line_actors = {}
        la = acts.get(id(act))
        if la is None or la._owner is not act:
            import pyvista as pv
            pd = pv.PolyData(np.zeros((2, 3), np.float32), lines=np.array([2, 0, 1]))
            la = self.pl.add_mesh(pd, color="white", lighting=False, pickable=True, render=False, reset_camera=False)
            la._owner, la._pd, la._lines, la._shown_sel, la._rgb = act, pd, None, None, None
            acts[id(act)] = la
        return la

    def _mesh_style(self, spec, kk, act, st, size):
        """Draw act's surface as a mesh (its line actor) when its style asks for one. Returns True for a see-through
        surface left under the mesh (depth peeling)."""
        if not ss.is_mesh(st) or not act.GetVisibility():
            return False
        mesh = self._drawn_mesh(kk, act)
        if mesh is None or mesh.n_points == 0:
            return False
        kind = st["kind"]; sp = st.get("spacing") or ss.auto_spacing(self.ds, kk)
        try:
            L = self._lines_of(kk, mesh, kind, float(sp))
        except (MemoryError, ValueError):
            return False
        la = self._line_actor(act); pr, ap = la.GetProperty(), act.GetProperty()
        if la._lines is not L:  # a new set of lines: a new polydata (its segments are chosen in _cull_lines)
            import pyvista as pv
            la._pd = pv.PolyData(); la._pd.points = L.pts if len(L.pts) else np.zeros((2, 3), np.float32)  # (no point cells)
            la.mapper.SetInputData(la._pd); la._lines, la._shown_sel, la._rgb = L, None, None
        cb = getattr(act, "_cb_rgb", None)
        lc = st.get("line_colour") or "own"
        base = np.asarray(ap.GetColor(), np.float32)
        if cb is not None and len(cb) == mesh.n_points and len(L.src):
            rgb = cb[np.minimum(L.src, len(cb) - 1)]
        else:
            rgb = np.repeat(base[None, :], max(1, len(L.pts)), 0)
        if lc == "darker":
            rgb = rgb * 0.45
        elif lc in ("black", "white"):
            rgb = np.full_like(rgb, 0.0 if lc == "black" else 1.0)
        rgb8 = np.clip(rgb * 255, 0, 255).astype(np.uint8)
        if la._rgb is None or la._rgb.shape != rgb8.shape or not np.array_equal(la._rgb, rgb8):
            if len(rgb8) == la._pd.n_points:
                la._pd.point_data["rgb"] = rgb8; la.mapper.SetScalarModeToUsePointFieldData(); la.mapper.SelectColorArray("rgb")
                la.mapper.SetColorModeToDirectScalars(); la.mapper.ScalarVisibilityOn()
            la._rgb = rgb8
        w = float(st.get("line_width") or 1.0) * size[1] / 1080.0
        pr.SetLineWidth(max(1.0, w)); pr.LightingOff(); pr.SetOpacity(ap.GetOpacity())
        if la.mapper.GetClippingPlanes() is not act.mapper.GetClippingPlanes():
            la.mapper.SetClippingPlanes(act.mapper.GetClippingPlanes())
        la.SetUserMatrix(act.GetUserMatrix()); la.SetVisibility(len(L.pts) > 0)
        if kind == "mesh_surface":
            from .render import set_opacity
            op = float(st.get("surface_opacity") if st.get("surface_opacity") is not None else ss.SURFACE_OPACITY)
            set_opacity(act, ap.GetOpacity() * op)
            return True
        act.SetVisibility(False)  # (the lines alone; the actor stays the structure's, for everything else)
        return False

    def _cull_lines(self):
        """After the camera is set: each line actor shows only the segments on the near side of its surfaces."""
        acts = getattr(self, "line_actors", {})
        if not acts:
            return
        cam = self.pl.renderer.GetActiveCamera(); pos = np.array(cam.GetPosition())
        ortho = np.array(cam.GetDirectionOfProjection()) if cam.GetParallelProjection() else None
        for la in acts.values():
            L = la._lines
            if not la.GetVisibility() or L is None:
                continue
            m = la.GetUserMatrix(); p, d = pos, ortho
            if m is not None:  # the camera in the lines' own frame (an object turning on its own)
                M = np.array([[m.GetElement(i, j) for j in range(4)] for i in range(4)]); Mi = np.linalg.inv(M)
                p = (Mi @ np.append(pos, 1.0))[:3]
                d = None if ortho is None else Mi[:3, :3] @ ortho
            sel = L.facing(p, d)
            if la._shown_sel is not None and len(la._shown_sel) == len(sel) and np.array_equal(la._shown_sel, sel):
                continue
            idx = np.flatnonzero(sel)
            if len(idx) == 0:
                la.SetVisibility(False); continue
            cells = np.empty((len(idx), 3), np.int64); cells[:, 0] = 2; cells[:, 1] = 2 * idx; cells[:, 2] = 2 * idx + 1
            la._pd.lines = cells.ravel(); la._shown_sel = sel

    def line_owner(self, actor):
        """The structure actor a picked line actor draws for, or None."""
        for la in getattr(self, "line_actors", {}).values():
            if la is actor or la.GetAddressAsString("") == actor.GetAddressAsString(""):
                return la._owner
        return None
