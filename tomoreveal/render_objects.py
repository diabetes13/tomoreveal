"""Surfaces of single objects and of a structure without some of its objects (Renderer mixin): what close-ups, their
effects and moving objects draw. They do not depend on the cuts, so a moving cut keeps one of each, not one per frame
(P-09); `_rest_mesh` is the one place that gives a structure without some objects, cut like the structure (P-17)."""
import numpy as np

from . import cuts as cutm
from .volumes import FLAT

KEPT = 32  # surfaces kept at most (more only while the pictures drawn just now need them)


class ObjectSurfaces:
    def _own_mesh(self, k, cid):
        """The surface that structure k's pieces depend on: its own; for the whole structure (cid None) the one drawn."""
        return self.mesh_of(k) if cid is None else self.ds.meshes.get(k)

    def _fx_mesh(self, k, cid, kind="item"):
        """Surfaces used by the effects, cached: the item itself, the item with outward-facing polygons (for capped
        clipping), and the rest of a structure without some of its objects (cid: a tuple of them; uncut, see _rest_mesh)."""
        src = self._own_mesh(k, cid); key = (k, cid, kind, id(src), tuple(sorted(self._soften_now.items())))
        hit = self._fx_meshes.pop(key, None)
        if hit is None or hit[0] is not src:
            ds = self.ds
            cids = [int(c) for c in (cid if isinstance(cid, tuple) else (cid,))] if cid is not None else []
            if kind == "rest" and self.level_of(k) == FLAT:  # 3.7 1.2: the sheet without them
                if self._flat_pending(k, cids, "rest"):
                    return self.mesh_of(k)  # the whole sheet meanwhile (not kept: asked again next frame)
                m = ds.flat_piece(k, cids, "rest", self._soften_now.get(k))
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
            hit = (src, m)
            for old in [q for q, v in self._fx_meshes.items() if self._draws - v[2] > 3][:max(0, len(self._fx_meshes) - KEPT + 1)]:
                del self._fx_meshes[old]  # (the ones not used for longest)
        self._fx_meshes[key] = (hit[0], hit[1], self._draws)
        return hit[1]

    def _rest_mesh(self, k, cids):
        """Structure k without its objects cids, cut like the structure."""
        rest = self._fx_mesh(k, tuple(sorted(int(c) for c in cids)), "rest")
        cc = cutm.cpu_cuts(self._cuts_now, self.ds.classes[k]["key"]) if self._cuts_now and rest is not None else []
        return self._cpu_cut((k, "rest"), rest, cc) if cc else rest
