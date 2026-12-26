"""Surfaces of single objects and of a structure without some of its objects (Renderer mixin): what close-ups, their
effects and moving objects draw. They do not depend on the cuts, so a moving cut keeps one of each, not one per frame
(P-09); they are kept as long as the surface they were made from (`Kept`). `_rest_mesh` is the one place that gives a
structure without some objects, cut like the structure (P-17)."""
import numpy as np

from . import cuts as cutm
from .kept import Kept
from .volumes import FLAT


def smooth_normals(mesh):
    """The mesh with its array "Normals" in use: copied by name alone, VTK drew the surface in flat facets (25 Dec 2026)."""
    if "Normals" in mesh.point_data:
        mesh.point_data.active_normals_name = "Normals"
    return mesh


KEPT = 32  # surfaces kept at most (more only while the pictures drawn just now need them)


class ObjectSurfaces:
    def _own_mesh(self, k, cid):
        """The surface that structure k's pieces depend on: the one drawn for the whole structure (cid None), else its
        surface before the cuts."""
        return self.mesh_of(k) if cid is None else self.uncut_of(k)

    def _without_objects(self, mesh, k, cids):
        """The surface `mesh` of structure k without the closed pieces that are its objects cids, or None when they can't be
        told apart there (softened into their neighbours). (2026-12-24: made anew from the voxels it stopped the window for 1
        to 3 s at the first picture of a close-up in a large session; the pieces are the same ones.)"""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        from .surface_styles import object_of_points
        got = self.__dict__.setdefault("_rest_kept", Kept()).get((mesh,), (k, tuple(cids)))
        if got is not None:
            return got[0]
        ds = self.ds; out = None; pts = np.asarray(mesh.points)
        if k in getattr(ds, "_models", {}) or not mesh.n_cells or not mesh.is_all_triangles:
            return None
        near = np.zeros(len(pts), bool); key = ds.classes[k]["key"]
        for cid in cids:
            lo, hi = ds.target_box({"class": key, "component": int(cid)}, pad=False)
            near |= np.all((pts >= np.asarray(lo) - 3.0) & (pts <= np.asarray(hi) + 3.0), axis=1)
        tri = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]; some = near[tri].any(1); idx = np.flatnonzero(near)
        if len(idx):
            t = tri[some]; use, inv = np.unique(t, return_inverse=True); inv = inv.reshape(t.shape)
            e = np.vstack([inv[:, :2], inv[:, 1:]]); n = len(use)
            _, piece = connected_components(coo_matrix((np.ones(len(e), np.int8), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
            ids = object_of_points(ds, k, pts[use]); mine = np.isin(ids, [int(c) for c in cids])
            theirs = np.isin(piece, np.unique(piece[mine])); other = theirs & ~mine & (ids > 0)
            if mine.any() and not other.any() and near[use][theirs].all():  # (whole pieces of these objects only)
                drop = np.zeros(len(pts), bool); drop[use[theirs]] = True; keep = ~drop[tri[:, 0]]; new = np.cumsum(~drop) - 1
                f = new[tri[keep]]; out = self.pv.PolyData(pts[~drop], np.column_stack([np.full(len(f), 3), f]).ravel()) if len(f) else self.pv.PolyData()
                if len(f) and "Normals" in mesh.point_data:
                    out.point_data["Normals"] = np.asarray(mesh.point_data["Normals"])[~drop]; smooth_normals(out)
        self._rest_kept.put((mesh,), (k, tuple(cids)), (out,))
        return out

    def _fx_mesh(self, k, cid, kind="item"):
        """Surfaces used by the effects, cached: the item itself, the item with outward-facing polygons (for capped
        clipping), and the rest of a structure without some of its objects (cid: a tuple of them)."""
        src = self.mesh_of(k); key = (k, cid, kind, tuple(sorted(self._soften_now.items())))
        if src is None or (cid is None and kind == "item"):
            return src
        # (single objects and the rest of a structure do not depend on how a cut opens it now: 24 Dec 2026)
        own = (self._own_mesh(k, cid),)
        got = self._fx_meshes.get(own, key)
        if got is None:
            ds = self.ds
            cids = [int(c) for c in (cid if isinstance(cid, tuple) else (cid,))] if cid is not None else []
            if kind == "rest" and self.level_of(k) == FLAT:  # 3.7 1.2: the sheet without them
                if self._flat_pending(k, cids, "rest"):
                    return src  # the whole sheet meanwhile (not kept: asked again next frame)
                m = ds.flat_piece(k, cids, "rest", self._soften_now.get(k))
            elif kind == "rest" and self._without_objects(own[0], k, cids) is not None:
                m = self._without_objects(own[0], k, cids)
            elif kind == "rest":
                from .volumes import surface
                lbl, _, _ = ds.components(k); sl = ds.bbox[k]
                m = surface(ds.kept_mask(k, sl) & ~np.isin(lbl, cids), [x.start for x in sl], ds.param(k, "smoothing"), ds.step,
                            self._soften_now.get(k, ds.param(k, "soften")), ds.shape)
            else:
                if cid is not None and self._flat_pending(k, (int(cid),)):
                    return ds.comp_mesh(k, int(cid), self._soften_now.get(k), plain=True)  # meanwhile, not kept
                m = src if cid is None else ds.comp_mesh(k, int(cid), self._soften_now.get(k))
                if m is not None and kind == "outward":
                    m = m.compute_normals(flip_normals=True, split_vertices=False)  # our surfaces are wound inwards
            got = self._fx_meshes.put(own, key, (m if m is not own[0] else m.copy(deep=False),))
        used = self.__dict__.setdefault("_fx_used", {}); used[key] = self._draws
        if len(self._fx_meshes) > KEPT:  # (the ones not used for longest go)
            old = sorted((q for q, d in used.items() if self._draws - d > 3), key=used.get)[:len(self._fx_meshes) - KEPT]
            for q in old:
                del used[q]
            self._fx_meshes.drop(lambda q: q not in old)
        return got[0]

    def _rest_mesh(self, k, cids):
        """Structure k without its objects cids, cut like the structure."""
        rest = self._fx_mesh(k, tuple(sorted(int(c) for c in cids)), "rest")
        cc = cutm.cpu_cuts(self._cuts_now, self.ds.classes[k]["key"]) if self._cuts_now and rest is not None else []
        return self._cpu_cut((k, "rest"), rest, cc) if cc else rest
