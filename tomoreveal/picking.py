"""What is under the mouse in the preview, and where a 3D point appears on it: the Renderer's questions about the
picture on screen (clicking structures, adding points, framing a region, moving around in the preview). Each first
makes sure that this picture is the frame in the renderer (_on_screen); what is asked while a frame is being
drawn uses the plain helpers (_project)."""
import math

import numpy as np

LOCATE_FROM = 20000  # surfaces with more triangles get a cell locator for picking (VTK otherwise tests every triangle)
LOCATORS_KEPT = 64


class PreviewPicking:
    """Mixed into Renderer, which provides pl (the PyVista plotter), size, vtk, slice_actor, actors and comp_actors,
    draw(), and the state of show() (_draws, _shown_args, _shown_mark, shown_*)."""

    def show(self, s, spec, size, **kw):
        """draw() for the picture on screen (the window's preview and playback). Its arguments are kept when it
        succeeds, so every question about the picture (below) is answered for this frame, also after thumbnails,
        size estimates or Explore drew other frames in this renderer: it is drawn again first. The overlay boxes, the
        camera path drawing and the size of that picture are kept too (shown_rects, shown_path, shown_path3d,
        shown_size). Surfaces not made yet are asked for (surface_async), as in every draw for the screen."""
        part = self.preview_part; self.surface_async = True; self._screen_draw = True  # (effects on the card: 3.7 4.6)
        if self._shown_args is not None and self._draws != self._shown_mark:  # other pictures were drawn since (3.7 1.1)
            self.reset_frame_state()
        try:
            img = self.draw(s, spec, size, **kw)
        finally:
            self.surface_async = False; self._screen_draw = False
        self._shown_args, self._shown_mark = (s, spec, size, kw, part), self._draws
        self.shown_rects, self.shown_path, self.shown_path3d = dict(self.last_rects), self.path_view, self._path3d
        self.shown_size = (int(size[0]) // 2 * 2, int(size[1]) // 2 * 2)
        return img

    def _plain_picker(self):
        pk = self.vtk.vtkCellPicker(); pk.SetTolerance(0.003)
        return pk

    def _picker(self):
        """A cell picker that finds the triangle under the mouse through a locator per large surface. Without one VTK
        tests every triangle: about 50 ms per million, so each wheel step of a zoom on a real segmentation waited
        a quarter of a second or more (only moving around the view uses it: see pick_point). A locator is built once per surface (about 45 ms per million triangles) and
        kept while that surface is unchanged; the picked point is the same (clipping planes still apply)."""
        pk = self._plain_picker()
        kept = self.__dict__.setdefault("_pick_locators", {}); used = set()
        acts = self.pl.renderer.GetActors(); acts.InitTraversal()
        for _ in range(acts.GetNumberOfItems()):
            a = acts.GetNextActor()
            if a is None or not a.GetVisibility() or not a.GetPickable() or a.GetMapper() is None:
                continue
            data = a.GetMapper().GetInput()
            if data is None or not data.IsA("vtkPolyData") or data.GetNumberOfCells() < LOCATE_FROM:
                continue
            key = id(data); have = kept.get(key)
            if have is None or have[0] is not data or have[1] != data.GetMTime():
                loc = self.vtk.vtkStaticCellLocator(); loc.SetDataSet(data); loc.BuildLocator()
                have = kept[key] = (data, data.GetMTime(), loc)
            kept[key] = kept.pop(key)  # (the most recently used last)
            if key not in used:
                pk.AddLocator(have[2]); used.add(key)
        while len(kept) > LOCATORS_KEPT:
            kept.pop(next(iter(kept)))
        return pk

    def _on_screen(self):
        """Before a question about the picture on screen: draw it again if anything else was drawn since (show).
        False when that picture is a card, which has nothing to pick. Without show() (movies, tests, the browser):
        the last frame drawn is asked about."""
        a = self._shown_args
        if a is None:
            return True
        s, spec, size, kw, part = a
        if s.get("card"):
            return False
        if self._draws != self._shown_mark:
            keep = self.preview_part; self.preview_part = part; self.surface_async = True
            try:
                self.draw(s, spec, size, **kw)
            finally:
                self.preview_part = keep; self.surface_async = False
            self._shown_mark = self._draws
        return True

    def _sight_line(self, fx, fy):
        """The near and far points of the line of sight through a position (fractions of the last frame)."""
        ren = self.pl.renderer; W, H = self.size; pts = []
        for depth in (0.0, 1.0):
            ren.SetDisplayPoint(fx * W, (1 - fy) * H, depth); ren.DisplayToWorld(); w = ren.GetWorldPoint()
            pts.append(np.array(w[:3]) / (w[3] or 1.0))
        return pts

    def to_plane(self, fx, fy, z):
        """The point on the plane at height z under a position (fractions of the picture), or None."""
        self._on_screen()
        a, b = self._sight_line(fx, fy); dz = b[2] - a[2]
        if abs(dz) < 1e-9:
            return None
        t = (z - a[2]) / dz
        return a + (b - a) * t

    def pick_point(self, fx, fy, fast=False):
        """A 3D point on a structure or on the tomogram slice under a position (fractions), or None. fast: through
        the locators of _picker (moving around the view); clicks keep VTK's plain picker, whose tolerance also takes
        a triangle just beside the line of sight (the locator gives the exact crossing, up to a voxel or two deeper,
        and can miss the edge of a small object)."""
        if not self._on_screen():
            return None
        pk = self._picker() if fast else self._plain_picker()
        self.slice_actor.SetPickable(True)
        try:
            ok = pk.Pick(fx * self.size[0], (1 - fy) * self.size[1], 0, self.pl.renderer)
        finally:
            self.slice_actor.SetPickable(False)
        return np.array(pk.GetPickPosition()) if ok and pk.GetActor() is not None else None

    # ---------- moving around in the preview (3.5 phase 1B) ----------
    def camera_frame(self):
        """(position, focal point, unit right, unit up, unit direction camera -> focal) of the picture."""
        self._on_screen()
        cam = self.pl.renderer.GetActiveCamera()
        pos, foc = np.array(cam.GetPosition()), np.array(cam.GetFocalPoint())
        d = foc - pos; d /= np.linalg.norm(d) or 1.0
        up = np.array(cam.GetViewUp()); up = up - d * float(up @ d); up /= np.linalg.norm(up) or 1.0
        return pos, foc, np.cross(d, up), up, d

    def world_per_height(self, depth):
        """World units spanned by the full frame height at a distance `depth` in front of the camera."""
        self._on_screen()
        cam = self.pl.renderer.GetActiveCamera()
        if cam.GetParallelProjection():
            return 2.0 * cam.GetParallelScale()
        return 2.0 * max(1e-6, depth) * math.tan(math.radians(cam.GetViewAngle()) / 2)

    def ray(self, fx, fy):
        """(origin, unit direction) of the line of sight through a position (fractions of the picture)."""
        self._on_screen()
        a, b = self._sight_line(fx, fy); d = b - a
        return a, d / (np.linalg.norm(d) or 1.0)

    def point_under(self, fx, fy, fast=False):
        """The 3D point under a position: on a structure or the slice, else on the plane through the focal point
        facing the camera. Returns (point, hit something). fast: see pick_point (the wheel and pan of the view)."""
        p = self.pick_point(fx, fy, fast=fast)
        if p is not None:
            return np.asarray(p, float), True
        o, r = self.ray(fx, fy); _, foc, _, _, d = self.camera_frame()
        den = float(r @ d)
        t = float((foc - o) @ d) / den if abs(den) > 1e-9 else float(np.linalg.norm(foc - o))
        return o + r * t, False

    def project(self, p):
        """Position (fractions of the picture) of a 3D point, and whether it is in front of the camera (never on a card)."""
        if not self._on_screen():
            return (0.5, 0.5), False
        return self._project(p)

    def _project(self, p):
        """project() for the frame being drawn now."""
        ren = self.pl.renderer; W, H = self.size
        ren.SetWorldPoint(*[float(v) for v in p], 1.0); ren.WorldToDisplay(); x, y, z = ren.GetDisplayPoint()
        return (x / W, 1 - y / H), 0.0 <= z <= 1.0

    def region_box(self, fx0, fy0, fx1, fy1, max_points=40000):
        """The 3D box (lo, hi) in voxels (x, y, z) around what is visible inside a rectangle of the last frame (fractions
        of the frame), from the depth buffer: structures and the slice there, not the empty background. None if the
        rectangle shows nothing. Used to frame a close-up on a region drawn in the preview (3.5)."""
        if not self._on_screen():
            return None
        W, H = self.size
        x0, x1 = sorted((int(round(min(max(fx0, 0), 1) * (W - 1))), int(round(min(max(fx1, 0), 1) * (W - 1)))))
        y0, y1 = sorted((int(round((1 - min(max(fy0, 0), 1)) * (H - 1))), int(round((1 - min(max(fy1, 0), 1)) * (H - 1)))))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return None
        zb = self.scene_depth()
        if zb is None:
            return None
        if self._last_id is None:  # see-through structures are not in the scene's depth: also the flat pass's
            self._id_pass(self.size)
        zb = np.minimum(zb, self._last_id[1])[::-1]  # the nearer of both, rows from the bottom
        z = zb[y0:y1 + 1, x0:x1 + 1]
        ys, xs = np.nonzero(z < 0.99999)
        if len(xs) < 10:
            return None
        step = max(1, len(xs) // max_points); ys, xs = ys[::step], xs[::step]
        d = z[ys, xs].astype(float)
        cam = self.pl.renderer.GetActiveCamera()
        m = cam.GetCompositeProjectionTransformMatrix(W / H, -1, 1)
        M = np.array([[m.GetElement(i, j) for j in range(4)] for i in range(4)]); Minv = np.linalg.inv(M)
        ndc = np.c_[2 * (xs + x0 + 0.5) / W - 1, 2 * (ys + y0 + 0.5) / H - 1, 2 * d - 1, np.ones(len(d))]
        w = ndc @ Minv.T; pts = w[:, :3] / w[:, 3:4]
        lo, hi = np.percentile(pts, 2, axis=0), np.percentile(pts, 98, axis=0)
        c = (lo + hi) / 2; half = np.maximum((hi - lo) / 2, 3.0)
        return c - half, c + half

    def pick(self, x, y):
        """x, y in 0..1 from the top-left of the picture -> (class, xyz) or None. 2026-12-13 (picking objects to move
        was slow): through the locators first; only when that finds no structure, VTK's plain picker, whose tolerance
        also takes a triangle just beside the line of sight (the edge of a small object)."""
        if not self._on_screen():
            return None
        for pk in (self._picker(), self._plain_picker()):
            if pk.Pick(x * self.size[0], (1 - y) * self.size[1], 0, self.pl.renderer) and pk.GetActor() is not None:
                hit = self._structure_hit(pk)
                if hit is not None:
                    return hit
        return None

    def _structure_hit(self, pk):
        """(class, xyz) of the structure a picker found, or None."""
        addr = pk.GetActor().GetAddressAsString("")
        for kk, a in self.actors.items():
            if a.GetAddressAsString("") == addr:
                return kk, pk.GetPickPosition()
        for (kk, _), a in self.comp_actors.items():
            if a is not None and a.GetAddressAsString("") == addr:
                return kk, pk.GetPickPosition()
        owner = self.line_owner(pk.GetActor()) if hasattr(self, "line_owner") else None  # PLAN-3.7 12: a mesh's lines
        for kk, a in list(self.actors.items()) + [(k[0], a) for k, a in self.comp_actors.items() if a is not None]:
            if owner is not None and a is owner:
                return kk, pk.GetPickPosition()
        return None
