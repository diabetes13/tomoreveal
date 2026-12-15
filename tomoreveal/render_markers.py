"""2026-12-15: a marker where a model is left out of a part (Renderer mixin, no Qt).

A model can be shown only in its close-up (Model settings ▸ In which parts of the movie). In the other parts a marker
stands for it (models.marker_of): a see-through box the model's size and turn with its edges drawn ("box"), only the
edges ("outline"), a small ball at its middle ("dot"), or nothing ("none", also older projects). The marker shows as
much as the model is hidden (frames' "vis", or a close-up's own "hide"), so it fades while the model fades in."""
import numpy as np

from . import models as M

FACE_OPACITY = 0.18   # a box's faces (its edges are drawn solid)
EDGE_PX = 2.5         # edge width in pixels of a 1080-line picture
DOT_SHARE = 0.6       # a dot's radius: this share of the model's largest half size, but at least DOT_MIN of the
DOT_MIN = 0.012       # volume's diagonal (a dot is for a model much smaller than the view: it must still be seen)
QUADS = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))
EDGES = ((0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7))


def hidden_share(s, gk):
    """How much the structure gk is hidden in frame s (0..1): left out of this part, or hidden by a close-up's own
    choice (as far as the close-up has come in)."""
    h = float((s.get("vis") or {}).get(gk, 0.0))
    mode = s.get("others")
    if isinstance(mode, dict) and (mode.get("each") or {}).get(gk) == "hide":
        h = max(h, float(s.get("e") or 0.0))
    return min(1.0, max(0.0, h))


class ModelMarkers:
    """Mixed into Renderer: marker_actors {structure id: (faces actor, edges actor, dot actor)}."""

    def _marker_shape(self, kk):
        """(corners, centre, half sizes) of model kk's box, kept while its surface stays the same object."""
        ds = self.ds; got = ds._models.get(kk) if hasattr(ds, "_models") else None
        info = (getattr(ds, "model_info", None) or {}).get(kk)
        if got is None or info is None or got[2] is None or not got[2].n_points:
            return None
        mesh = got[2]; cache = self.__dict__.setdefault("_marker_cache", {})
        hit = cache.get(kk)
        if hit is not None and hit[0] is mesh:
            return hit[1]
        shape = M.box_of(mesh.points, info[0].get("place"))
        cache[kk] = (mesh, shape)
        return shape

    def _marker_actors(self, kk):
        import pyvista as pv
        acts = self.__dict__.setdefault("marker_actors", {})
        got = acts.get(kk)
        if got is None:
            box = pv.PolyData(np.zeros((8, 3), np.float32), faces=np.hstack([[4, *q] for q in QUADS]))
            edges = pv.PolyData(np.zeros((8, 3), np.float32), lines=np.hstack([[2, *e] for e in EDGES]))
            dot = pv.Sphere(radius=1.0, theta_resolution=24, phi_resolution=16)
            fa = self.pl.add_mesh(box, color="white", lighting=False, render=False, reset_camera=False, pickable=False)
            ea = self.pl.add_mesh(edges, color="white", lighting=False, render=False, reset_camera=False, pickable=False)
            da = self.pl.add_mesh(dot, color="white", smooth_shading=True, render=False, reset_camera=False, pickable=False)
            fa._pd, ea._pd, da._pd, da._unit = box, edges, dot, np.asarray(dot.points, np.float32).copy()
            fa.GetProperty().SetBackfaceCulling(False)
            for a in (fa, ea, da):
                a.SetVisibility(False)  # (shown below only as the model's marker asks)
            got = acts[kk] = (fa, ea, da)
        return got

    def _model_legend(self, spec, rows, keys):
        """2026-12-15: rows of the legend with a model's row replaced by one row per chain (or polymer) when its look
        asks for it (look["legend_chains"], coloured by chain or polymer); each keeps the row's fade."""
        ds = self.ds; out = []
        for row, kk in zip(rows, keys):
            info = (getattr(ds, "model_info", None) or {}).get(kk)
            m = M.find(spec, ds.classes[kk]["key"].split(":", 1)[1].split("#")[0]) if info is not None else None
            subs = []
            if m is not None and (m.get("look") or {}).get("legend_chains"):
                try:
                    subs = M.legend_rows(M.read(m["path"]), m.get("look"))
                except Exception:  # noqa: BLE001 (the file went away: the model's own row)
                    subs = []
            out += [(n, c) + tuple(row[2:]) for n, c in subs] if subs else [row]
        return out

    def _apply_markers(self, s, spec, size):
        """Show each model's marker as much as the model is hidden in frame s. Returns True when one is see-through."""
        from .render import set_opacity
        acts = self.__dict__.get("marker_actors", {})
        for trio in acts.values():
            for a in trio:
                a.SetVisibility(False)
        ds = self.ds; translucent = False
        for kk, info in (getattr(ds, "model_info", None) or {}).items():
            if kk not in self.actors or kk not in ds.classes:
                continue
            gk = ds.classes[kk]["key"]; m = M.find(spec, gk.split(":", 1)[1].split("#")[0])
            kind = M.marker_of(m)
            if kind == "none" or not class_shown(spec, ds, kk):
                continue
            h = hidden_share(s, gk)
            if h <= 0.002:
                continue
            shape = self._marker_shape(kk)
            if shape is None:
                continue
            corners, centre, half = shape
            col = (getattr(self, "_legend_col", {}) or {}).get(kk) or self.actors[kk].GetProperty().GetColor()
            fa, ea, da = self._marker_actors(kk)
            if kind == "dot":
                r = max(DOT_MIN * float(np.linalg.norm(ds.shape)), DOT_SHARE * float(np.max(half)))
                da._pd.points = (da._unit * r + centre).astype(np.float32)
                da.GetProperty().SetColor(*col); set_opacity(da, h); da.SetVisibility(True); translucent |= h < 0.999
                continue
            ea._pd.points = corners.astype(np.float32)
            pr = ea.GetProperty(); pr.SetColor(*col); pr.SetLineWidth(max(1.0, EDGE_PX * size[1] / 1080.0)); pr.SetOpacity(h)
            ea.SetVisibility(True); translucent |= h < 0.999
            if kind == "box":
                fa._pd.points = corners.astype(np.float32)
                fa.GetProperty().SetColor(*col); fa.GetProperty().SetOpacity(FACE_OPACITY * h); fa.SetVisibility(True)
                translucent = True
        return translucent


def class_shown(spec, ds, kk):
    from .storyboard import class_spec
    return class_spec(spec, ds, kk).get("show", True)
