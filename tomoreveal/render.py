"""Off-screen 3D drawing of one frame (see movie.py for writing movies)."""
import glob
import json
import math
import os
import sys

import numpy as np

from . import cuts as cutm

from . import orient
from .common import hex2rgb
from .parts import mean_slice
from .picking import PreviewPicking
from .camera import pose_camera
from .kept import Kept
from .picture_looks import PictureLooks
from .render_styles import MeshStyles
from .render_markers import ChainMoves, ModelMarkers, ModelMorph, ModelSharpen
from .shadows import restore_unlit, unlit_to_ambient
from .storyboard import Framer, class_spec, clip_box, others_of, target_items
from .volumes import FLAT, greys


def get_font(px, bold=False):
    from PIL import ImageFont
    cands = ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf") if bold else ()
    for cand in cands + ("DejaVuSans.ttf", "Arial.ttf", "arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(cand, px)
        except OSError:
            pass
    try:
        import matplotlib
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        return ImageFont.truetype(os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data/fonts/ttf", name), px)
    except Exception:
        pass
    try:
        return ImageFont.load_default(size=px)
    except TypeError:
        return ImageFont.load_default()


def software_rendering_available():
    """True where VTK's OSMesa window can start. Elsewhere (Windows, macOS, no mesalib) it crashes the
    whole process on the first draw, so headless rendering falls back to the normal off-screen window."""
    if not sys.platform.startswith("linux"):
        return False
    import vtk
    if not hasattr(vtk, "vtkOSOpenGLRenderWindow"):
        return False
    import ctypes.util
    return bool(ctypes.util.find_library("OSMesa") or glob.glob(os.path.join(sys.prefix, "lib", "libOSMesa*")))


def no_screen():
    """True on Linux with no display to open a window on (no DISPLAY / WAYLAND_DISPLAY)."""
    return sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


EGL_TEST = """
import os, sys
os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = "vtkEGLRenderWindow"
import vtk
rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.SetSize(64, 64)
r = vtk.vtkRenderer(); rw.AddRenderer(r)
s = vtk.vtkSphereSource(); m = vtk.vtkPolyDataMapper(); m.SetInputConnection(s.GetOutputPort())
a = vtk.vtkActor(); a.SetMapper(m); r.AddActor(a); rw.Render()
from tomoreveal.diagnose import renderer_string, built_in
t = renderer_string(rw)
ok = rw.GetClassName() == "vtkEGLRenderWindow" and t and "llvmpipe" not in t.lower() and "softpipe" not in t.lower()
print(t); sys.exit(0 if ok else 1)
"""


def card_without_screen():
    """PLAN-3.7 after Phase 17: (True, card) when VTK can draw on the graphics card without a window (EGL), tested in a
    separate process because a broken driver may crash; (False, "") otherwise. Linux only."""
    import vtk
    if not sys.platform.startswith("linux") or not hasattr(vtk, "vtkEGLRenderWindow"):
        return False, ""
    import subprocess
    try:
        r = subprocess.run([sys.executable, "-c", EGL_TEST], capture_output=True, timeout=60, text=True)
    except Exception:
        return False, ""
    return (r.returncode == 0, r.stdout.strip() if r.returncode == 0 else "")


def use_card_without_screen():
    """Make every later Renderer (headless=False) draw on the card through EGL."""
    global _WINDOW_ENV
    _WINDOW_ENV = "vtkEGLRenderWindow"
    os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = _WINDOW_ENV


CUTS_MB = 400  # processor cuts kept at most (the newest of each surface always)
PEELS = 10  # layers of see-through surfaces drawn correctly


def crop_outside(g, crop, bg):
    """PLAN-3.7 10.5 D2: the slice picture g (ny, nx, grey) dimmed towards the background, or blurred, outside the crop."""
    ny, nx = g.shape
    (x0, x1), (y0, y1) = sorted(int(round(float(v))) for v in crop["x"]), sorted(int(round(float(v))) for v in crop["y"])
    inside = np.zeros(g.shape, bool); inside[max(0, y0):max(0, y1 + 1), max(0, x0):max(0, x1 + 1)] = True
    f = g.astype(np.float32)
    if crop.get("outside") == "blur":
        from scipy.ndimage import gaussian_filter
        out = gaussian_filter(f, sigma=max(2.0, 0.012 * max(nx, ny)))
    else:  # dim: as if the slice were see-through there, over the background (grey: its brightness)
        a = float(min(1.0, max(0.0, crop.get("dim", 0.3)))); bgv = 255.0 * float(np.mean(bg[:3]))
        out = f * a + bgv * (1.0 - a)
    return np.where(inside, f, out).astype(np.uint8)


def steps_pass(p):
    """The vtkRenderStepsPass inside a render pass p (as PyVista nests them), or None."""
    if p is None or p.GetClassName() == "vtkRenderStepsPass":
        return p
    if hasattr(p, "GetPasses") and p.GetPasses() is not None:
        ps = p.GetPasses()
        return next((q for q in (steps_pass(ps.GetItemAsObject(i)) for i in range(ps.GetNumberOfItems())) if q is not None), None)
    return steps_pass(p.GetDelegatePass()) if hasattr(p, "GetDelegatePass") else None


SOLID = 0.999  # from this opacity on a structure is drawn solid


def set_opacity(act, op):
    """Opacity of a structure's actor (3.5 phase 1A). Opacity 0 hides it, so its outline (which follows the actor's
    visibility and opacity) and its shadow go too. A see-through closed surface would show its near and its far wall,
    so 40 % would look like 64 %: see-through surfaces draw only the walls that face the camera. Our surfaces are wound
    inwards, so those are the faces VTK calls back faces, and the front faces are culled."""
    op = float(min(1.0, max(0.0, op)))
    if op >= SOLID:  # (exactly 1: VTK draws 0.9995 with the see-through ones, unsorted when nothing else is see-through)
        op = 1.0
    pr = act.GetProperty(); pr.SetOpacity(op); pr.SetFrontfaceCulling(op < SOLID)
    if op <= 0.002:
        act.SetVisibility(False)


_WINDOW_ENV = os.environ.get("VTK_DEFAULT_OPENGL_WINDOW")  # as TomoReveal found it (3.6: put back for the graphics card)
_GL_LOADED = None  # the kind of VTK window whose OpenGL functions this process has loaded last (see own_gl)


def own_gl(rw, started=False):
    """Call before a VTK window draws. VTK loads the OpenGL functions once for the whole process, from the library of
    the window that started its drawing context last (OSMesa, EGL, GLX). A window of another kind made later (a
    `tomoreveal preview` without --headless and without a screen draws through EGL on the card) leaves the earlier
    window calling the wrong library: an OSMesa picture came back with the wrong view, missing structures and random
    pixels, for good, even after the other window closed. Starting a throwaway window of this window's kind loads its
    functions again (VTK 9.6 has no call that reloads them for a window already started)."""
    global _GL_LOADED
    kind = rw.GetClassName()
    if started:  # (a window that has just started its context has loaded its own functions)
        _GL_LOADED = kind if rw.GetInitialized() else _GL_LOADED
        return
    if _GL_LOADED not in (None, kind) and rw.GetInitialized():
        import vtk
        tmp = getattr(vtk, kind)(); tmp.SetOffScreenRendering(1); tmp.SetSize(2, 2)
        tmp.AddRenderer(vtk.vtkRenderer()); tmp.Render(); tmp.Finalize()
    _GL_LOADED = kind


from .render_fills import FillFaces  # PLAN-looks 10.7  # noqa: E402


HEAVY_WHILE_MOVING = True  # 2026-12-20 (the user's window lagged with a 13.7 M triangle .glb): a mesh model's whole
# mesh ("full", a close-up or a part's own form) is drawn only in still pictures; rough pictures while moving draw its
# light far copy (0.2 s -> 0.05 s per picture on an RTX 4070 with the user's TD session)


def _smooth(mesh):
    """The mesh with its array "Normals" in use: copied by name alone, VTK drew the surface in flat facets (25 Dec 2026)."""
    if "Normals" in mesh.point_data:
        mesh.point_data.active_normals_name = "Normals"
    return mesh


class Renderer(PreviewPicking, PictureLooks, MeshStyles, ModelMarkers, ModelSharpen, ChainMoves, ModelMorph, FillFaces):
    def __init__(self, ds, headless=False):
        if headless and software_rendering_available():
            os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = "vtkOSOpenGLRenderWindow"
        elif _WINDOW_ENV is None:  # a software renderer made earlier set it for the whole process: undo that
            os.environ.pop("VTK_DEFAULT_OPENGL_WINDOW", None)
        else:
            os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = _WINDOW_ENV
        # 3.7 (after the restart, question 16 step 0): NVIDIA's driver made every off-screen picture wait for the screen's
        # refresh (60 Hz: a Classic preview took 18 ms instead of 7; movies too). The pictures are identical without the
        # wait. Read when the drawing context is made; a value the user set stays. Other drivers ignore it.
        os.environ.setdefault("__GL_SYNC_TO_VBLANK", "0")
        import pyvista as pv, vtk
        from .diagnose import use_threads
        use_threads()  # 3.7 2.3: VTK's filters on all cores
        self.pv, self.vtk, self.ds = pv, vtk, ds
        self.size, self.aa, self.bg, self.shown, self.peeling = (960, 540), "off", None, False, False
        self._light_key, self._ssao, self._real_shadows, self.real_shadows_ok = ("default",), False, False, False
        self.sil_actors, self._dots = {}, {}  # cartoon outlines and thinned-out meshes for dots, per structure
        self.glow_actors, self.cut_actors, self._cut_cache, self._fx_meshes = {}, {}, {}, Kept()  # close-up animations
        self._markers, self._path_actors, self.preview_part, self._path3d, self.path_view = [], [], None, None, None
        self._slice_grey, self._shadow_key = None, None
        self.surface_async, self.surfaces_pending, self._soften_now = False, set(), {}  # smoother membranes per part (3.5)
        self.model_failed = {}  # asked_key -> (path, reason) of a close-up mesh the window could not make
        self.model_pending, self._cam_now = {}, None  # 2026-12-13: models' close-up meshes the window makes in a thread
        self.model_live = {}  # 2026-12-13: structure id -> 4x4 matrix of a model being turned with the mouse
        self.shadows_async, self.shadows_wanted = False, None  # 3.7 4.5b: soft shadows worked out by the window's worker
        self.rough_direct = False  # (the Slices view's 3D picture, drawn without preview helpers)
        # 3.7 4.6 (R40): picture effects on the NVIDIA card for the preview ("gpu", set by the window from Preferences);
        # effects_failed(reason): called once when the card fails and the effects go back to the processor
        self.effects_on, self.effects_failed = "cpu", None
        self.rough = None  # 3.7 4.1: "same" / "classic" while the window draws a rough picture (preview only)
        self.clock = None  # PLAN-looks 8: seconds into the movie of the frame drawn (paint that flickers); None: 0
        self.pieces_pending = set()  # 3.7 1.2: (structure, objects, kind, level) of flat sheets, made by the window in a worker
        self.surfaces_failed = set()  # 3.7 3.3: (structure, level) the window could not make: the usual surface is drawn
        self.text_ref_h = None  # the window's preview: text sized for a picture this high, also in smaller quick frames (3.6)
        self.hide_overlay = None; self.last_layer = None; self._preview_draw = False; self._split = None  # 3.6: an overlay item being dragged (drawn by the window meanwhile)
        self.pl = pv.Plotter(off_screen=True, window_size=list(self.size))
        # VTK's window starts with 8 samples: "Off" would smooth until the mode first changes, and see-through
        # structures (depth peeling) can't be drawn multisampled. No mode uses multisampling (Multisample is drawn as Best).
        self.pl.ren_win.SetMultiSamples(0)
        own_gl(self.pl.ren_win, started=True)
        self.shape = ds.shape; nz, ny, nx = self.shape
        self.img = pv.ImageData(dimensions=(nx, ny, 1), spacing=(1, 1, 1), origin=(0, 0, 0))
        self.img.point_data["I"] = np.zeros(nx * ny, np.uint8); self._slice_key = None
        self.slice_actor = self.pl.add_mesh(self.img, scalars="I", cmap="gray", clim=(0, 255), lighting=False,
                                            show_scalar_bar=False, pickable=False)
        self.plane = vtk.vtkPlane(); self.plane.SetNormal(0, 0, 1)
        # clip box: x-, x+, y-, y+, z+ (the reveal plane is never below the lower z face); that is the 6 OpenGL allows
        self.cplanes = []
        for nrm in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, -1)):
            p = vtk.vtkPlane(); p.SetNormal(*nrm); self.cplanes.append(p)
        for p in self.cplanes[:4]:
            self.slice_actor.mapper.AddClippingPlane(p)
        self.actors, self.comp_actors, self._fonts = {}, {}, {}
        self._cuts_now, self._cpu_cut_cache = [], {}  # PLAN-3.7 10.1: the cuts of the frame being drawn; processor cuts
        self._shown = {}  # structure id -> the surface its actor shows: the structure's own, or a part's (3.5)
        self.bar_actor, self.last_rects = None, {}
        self._card_cache = {}
        self._depth, self._depth_ok, self._last_id = None, False, None  # scene_depth() of the frame just drawn
        self._under, self._layer_shown, self._scene_only = None, (), False  # 2026-12-24: _draw_others_once
        # show(): the frame on screen, what it showed, and the number of draws when it was drawn (see picking.py)
        self._draws, self._shown_args, self._shown_mark = 0, None, 0
        self.shown_rects, self.shown_path, self.shown_path3d, self.shown_size = {}, None, None, self.size
        for k, m in ds.meshes.items():
            self.actors[k] = self._add(m); self._shown[k] = m

    def _add(self, mesh, front=False):
        a = self.pl.add_mesh(mesh, color="white", smooth_shading=True, specular=0.2, specular_power=15, ambient=0.25, diffuse=0.8,
                             render=False)  # 3.7 3.2: no whole redraw per added surface (the next frame draws it)
        a.mapper.AddClippingPlane(self.plane)
        for p in self.cplanes:
            a.mapper.AddClippingPlane(p)
        if front:  # drawn just in front of the identical surface of its parent class
            a.mapper.SetResolveCoincidentTopologyToPolygonOffset()
            a.mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(-2.0, -2.0)
        return a

    def reset_frame_state(self):
        """Forget what the frames drawn so far left behind (3.7 1.1, R24): shadow colours, the slice texture and its
        shadows, the lights, a part's own surfaces, objects in focus, the vignette, depth peeling. The next frame is
        then drawn as by a fresh renderer. Called when a movie starts and when the preview takes the renderer back
        after other pictures (thumbnails, estimates, Explore)."""
        from .shading import forget
        ds = self.ds
        self._sight = {}  # (how much of each label's tip was in sight: annotations._calm)
        self._shadow_key, self._shadow_src, self._slice_key, self._slice_src = None, [], None, None
        self._light_key, self._soften_now, self._vig, self.bg, self._card_cache = None, {}, None, None, {}
        for k, act in self.actors.items():
            m = ds.meshes.get(k)
            if m is not None:  # (a style may have put a thinned-out copy in, see _apply_styles)
                act.mapper.SetInputData(m)
            self._shown[k] = m; act._shown_mesh = m; act._rest = False
            forget(act)
        for a in self.comp_actors.values():
            if a is not None:
                self.pl.remove_actor(a, render=False)
        self.comp_actors = {}
        self._set_peeling(False)

    def _use_surfaces(self, spec, level):
        """The surfaces this frame needs: a part may smooth its membranes more or less than the Structures step (3.5).
        In the window (surface_async) a surface not made yet is asked for (surfaces_pending) and the usual one is drawn
        meanwhile; in a movie it is made at once. The structure's own surface (ds.meshes) is never changed here."""
        ds = self.ds; now = {}; uncut = self._uncut = {}  # (structure id -> its surface before the cuts)
        for kk, act in self.actors.items():
            lvl = None
            if level is not None and self._membrane(spec, kk) and int(level) != ds.param(kk, "soften") \
                    and ds.param(kk, "soften") != FLAT:  # a flat sheet stays a flat sheet in every part (3.7 1.2, R10)
                lvl = int(level)
                if self.surface_async and not ds.surface_ready(kk, lvl):
                    if (kk, lvl) not in self.surfaces_failed:
                        self.surfaces_pending.add((kk, lvl))
                    lvl = None
            if lvl is not None:
                now[kk] = lvl
            own = ds.make_surface(kk, lvl) if lvl is not None else None
            mesh = own if own is not None else ds.meshes.get(kk)
            if self._cam_now is not None and kk in (getattr(ds, "model_info", None) or {}):  # 2026-12-13: a model seen
                gk = ds.classes[kk]["key"]                                                    # from close up
                form = (getattr(self, "_forms_now", None) or {}).get(gk)  # 2026-12-17: the part's own form wins
                if form != "far":
                    mesh = self._model_close(spec, kk, form) or mesh
                cols = (getattr(self, "_colours_now", None) or {}).get(gk)
                if cols and mesh is not None:
                    mesh = self._recoloured(kk, mesh, cols)
                hid = sorted(set((getattr(self, "_mch_now", None) or {}).get(gk) or []) | set((getattr(self, "_mfx_now", None) or {}).get(gk) or {}))
                self.__dict__.setdefault("_chain_src", {})[kk] = mesh  # (the moving chains are cut from it)
                if hid and mesh is not None:
                    mesh = self._without_chains(kk, mesh, hid)
            uncut[kk] = mesh
            if mesh is not None and self._cuts_now:  # PLAN-3.7 10.1: cuts that need the processor (kept once made)
                cc = cutm.cpu_cuts(self._cuts_now, ds.classes[kk]["key"])
                if cc:
                    mesh = self._cpu_cut(kk, mesh, cc)
            if mesh is None or mesh is self._shown.get(kk):
                continue
            self._shown[kk] = mesh; act.mapper.SetInputData(mesh); act._shown_mesh = mesh; act._ao_key = None
            for key in [key for key in self.comp_actors if key[0] == kk]:  # objects in focus: made again with this level
                c = self.comp_actors.pop(key)
                if c is not None:
                    self.pl.remove_actor(c, render=False)
        self._soften_now = now

    def _model_close(self, spec, kk, form=None):
        """A model's close-up mesh (model_detail) when it fills look["close_at"] of the picture, else None. In the window
        a mesh not made yet is asked for (model_pending) and the far one drawn meanwhile; in a movie it is made at once.
        form (2026-12-17): the part's own form (surface / cartoon / sticks / balls), drawn at any size."""
        from . import model_detail as D, models as M
        settings, vox = self.ds.model_info[kk]
        if not settings or not vox:
            return None
        cur = M.find(spec, str(settings.get("id"))) or settings
        if form is not None:
            how = form if settings.get("kind", "atoms") == "atoms" else "full" if settings.get("kind") == "mesh" else "same"
        else:
            how, at = D.close_of(cur.get("look"), settings.get("kind", "atoms"))
        tiles = None; mixed = how == "mix"  # (chains drawn their own way: only from close_at on, as set)
        as_surface = (settings.get("look") or {}).get("draw", "surface") == "surface"  # (a tube or balls stay so close up)
        if settings.get("kind", "atoms") == "atoms" and (how == "surface" or as_surface and how in ("same", "mix")):  # 2026-12-18: 2 Å where seen
            tiles = self._fine_tiles(kk, settings, vox, fine=how == "surface")
            if tiles is not None:
                how = ("tiles",) + tiles
        if how == "same":
            return None
        if how == "full" and getattr(self, "_rough_now", False) and HEAVY_WHILE_MOVING:  # 2026-12-20: the light copy while moving
            return None
        b = self.ds.bbox.get(kk)
        if b is None:
            return None
        lo = [b[2].start, b[1].start, b[0].start]; hi = [b[2].stop, b[1].stop, b[0].stop]
        pos, _foc, _up, angle, scale = self._cam_now
        if form is None and (tiles is None or mixed) and D.share_of_picture(lo, hi, pos, angle, scale) < at:
            return None
        now = cur.get("look") or {}  # (look keys that change no surface are read from the settings now: 2026-12-16)
        base = {k: v for k, v in (settings.get("look") or {}).items() if k not in M.DRAWN_ONLY}
        m = dict(settings, look={**base, **{k: now[k] for k in M.DRAWN_ONLY if k in now}, "close": how})
        got = D.ready(m, vox, how)
        if got is not None and tiles is not None:
            self.__dict__.setdefault("_last_fine", {})[kk] = (D.key_of(m, vox, "tiles"), got)
        if got is None and self.surface_async:
            if D.asked_key(m, vox, how) not in self.model_failed:
                self.model_pending[(kk, "tiles" if tiles else how)] = (m, vox, how)
            if tiles is not None:  # (meanwhile the pieces made for the picture before, if it is the same model)
                last = (getattr(self, "_last_fine", None) or {}).get(kk)
                try:
                    if last is not None and last[0] == D.key_of(m, vox, "tiles"):
                        return last[1]
                except OSError:
                    pass
            return None
        if got is None:
            try:
                got = D.detail(m, vox, how)
            except (M.UserError, OSError):
                return None
        return got

    def _fine_tiles(self, kk, settings, vox, fine=False):
        """(resolution, pieces) of model kk's fine surface this frame's camera needs (model_detail.seen_tiles), or None.
        The camera is taken into the model's own frame (through a part's own place and a mouse turn, if any)."""
        from . import model_detail as D, models as M
        try:
            mf = M.read(settings["path"])
        except (M.UserError, OSError, KeyError, TypeError):
            return None
        if mf.kind != "atoms":
            return None
        pos, foc, up, angle, scale = self._cam_now
        pos, foc, up = (np.asarray(v, float) for v in (pos, foc, up))
        gk = self.ds.classes[kk]["key"]; own = (getattr(self, "_mpl_raw", None) or {}).get(gk)
        Mm = None
        try:
            Mm = np.asarray(own, float).reshape(4, 4) if own is not None else None
        except (TypeError, ValueError):
            Mm = None
        live = (self.model_live or {}).get(kk)
        if live is not None:
            Mm = np.asarray(live, float) if Mm is None else np.asarray(live, float) @ Mm
        pts = np.array([pos, foc, foc + up])
        if Mm is not None:
            pts = (np.c_[pts, np.ones(3)] @ np.linalg.inv(Mm).T)[:, :3]
        place = settings.get("place") or {}
        try:
            a = M.from_grid(pts, mf, place, vox)
        except (TypeError, ValueError):
            return None
        d = a[1] - a[0]; dist = float(np.linalg.norm(d))
        if dist < 1e-9:
            return None
        d /= dist; u = a[2] - a[1]
        sc = None if scale is None else float(scale) * float(vox) / M.scale_of(place)
        H = float((getattr(self, "size", None) or (1920, 1080))[1])
        return D.seen_tiles(mf, settings.get("look") or {}, a[0], d, u, angle, sc, H, fine=fine)

    def _recoloured(self, kk, mesh, cols):
        """A model's mesh in a part's own colours (2026-12-17), kept per mesh and colours."""
        from . import models as M
        key = (kk, id(mesh), json.dumps(cols, sort_keys=True)); cache = self.__dict__.setdefault("_recolour_cache", {})
        hit = cache.get(key)
        if hit is not None and hit[0] is mesh:
            return hit[1]
        settings, vox = self.ds.model_info[kk]
        try:
            mf = M.read(settings["path"]); out = M.recolour(mesh, mf, settings.get("place"), vox, cols)
        except (M.UserError, OSError, KeyError, TypeError, ValueError):
            return mesh
        if len(cache) > 16:
            cache.clear()
        cache[key] = (mesh, out)
        return out

    def _without_chains(self, kk, mesh, ids):
        """A model's mesh without the chains a part hides (2026-12-16), kept per mesh and set of chains."""
        from . import models as M
        key = (kk, id(mesh), tuple(ids)); cache = self.__dict__.setdefault("_chain_cache", {})
        hit = cache.get(key)
        if hit is not None and hit[0] is mesh:
            return hit[1]
        settings, _vox = self.ds.model_info[kk]
        try:
            mf = M.read(settings["path"])
        except (M.UserError, OSError, KeyError, TypeError):
            return mesh
        out = M.without_chains(mesh, mf, ids)
        if len(cache) > 16:
            cache.clear()
        cache[key] = (mesh, out)
        return out

    def uncut_of(self, k):
        """The surface of structure k as it is without the cuts of this frame."""
        m = getattr(self, "_uncut", {}).get(k)
        return m if m is not None else self.mesh_of(k)

    def mesh_of(self, k):
        """The surface of structure k that is drawn now (None: there is none)."""
        return self._shown.get(k)

    def _flat_pending(self, k, cids, kind="item"):
        """True (and the piece asked for) when an object of a flat sheet is drawn for the screen and its piece is not made
        yet: the window makes it in a worker thread (pieces_pending) and its ordinary surface is drawn meanwhile."""
        lvl = self._soften_now.get(k)
        if self.level_of(k) != FLAT or not self.surface_async or self.ds.piece_ready(k, cids, kind, lvl):
            return False
        self.pieces_pending.add((k, tuple(sorted(int(c) for c in cids)), kind, lvl))
        return True

    def level_of(self, k):
        """The soften level structure k is drawn with now: a part's own (3.5; FLAT since 3.7 3.3) or the structure's."""
        return self._soften_now.get(k, self.ds.param(k, "soften"))

    def _comp_actor(self, k, cid):
        key = (k, cid); old = self.comp_actors.get(key)
        if old is not None and getattr(old, "_plain", False) and not self._flat_pending(k, (cid,)):
            self.pl.remove_actor(old, render=False); del self.comp_actors[key]  # the flat piece is ready now
        if key not in self.comp_actors:
            plain = self._flat_pending(k, (cid,))
            m = self.ds.comp_mesh(k, cid, self._soften_now.get(k), plain=plain)
            self.comp_actors[key] = self._add(m, front=True) if m is not None else None
            if m is not None:
                self.comp_actors[key]._shown_mesh = m; self.comp_actors[key]._plain = plain
        return self.comp_actors[key]

    def _framer(self, spec, size):
        """The Framer of a picture of this size with the movie's field of view and projection."""
        style = spec.get("style", {})
        return Framer(self.shape, size[0] / size[1], float(style.get("fov", 30)), bool(style.get("ortho", False)))

    def _set_camera(self, pos, focal, up, angle, scale):
        cam = self.pl.camera
        cam.focal_point = tuple(focal); cam.position = tuple(pos); cam.up = tuple(up)
        if scale is not None:
            cam.parallel_projection = True; cam.parallel_scale = scale
        else:
            cam.parallel_projection = False; cam.view_angle = angle

    def _off_axis(self):
        """An orthographic view exactly along X, Y or Z with a fill cloud in it: turned by 0.02 degrees (a tenth of a voxel
        from top to bottom: nothing of it can be seen; with a thousandth of a degree 1 turn in 80 still stopped, with 0.006 none). 2026-12-24: VTK's volume drawing went on for ever at some turns of the picture, and the window
        stood still for good."""
        cam = self.pl.renderer.GetActiveCamera()
        if not cam.GetParallelProjection() or not any(v.GetVisibility() for v in (getattr(self, "fill_clouds", None) or {}).values()):
            return
        p, f, up = (np.asarray(v, float) for v in (cam.GetPosition(), cam.GetFocalPoint(), cam.GetViewUp()))
        d = f - p; L = float(np.linalg.norm(d)); d = d / (L or 1.0); side = np.cross(d, up)
        if L > 0 and np.sort(np.abs(d))[1] < 2e-4:
            cam.SetPosition(*(p + L * 3e-4 * (up / (np.linalg.norm(up) or 1.0) + 0.7 * side / (np.linalg.norm(side) or 1.0))))

    def _font(self, px, bold=False):
        if (px, bold) not in self._fonts:
            self._fonts[(px, bold)] = get_font(px, bold)
        return self._fonts[(px, bold)]

    def _part(self, spec, pid):
        return next((p for p in spec.get("shots", []) if p.get("id") == pid), None)

    def _effects(self, fr_img, s, spec, size, L35, transparent, preview):
        """The work on the finished picture: outlines and depth fade, background blur, vignette. On the NVIDIA card
        (CuPy) for pictures on the screen (preview, playback: drawn through `show`) when `effects_on` is "gpu" and the
        card is ready (3.7 4.6, R40), else with NumPy; movies, estimates and thumbnails (plain `draw`) always with NumPy,
        so they never change. A failure on the card moves the effects back to
        the processor for the session and calls `effects_failed(reason)` once."""
        from . import gpu_effects
        screen = preview or getattr(self, "_screen_draw", False)
        self._fx_gpu = bool(screen and self.effects_on == "gpu" and gpu_effects.ready())
        try:
            return self._effects_with(fr_img, s, spec, size, L35, transparent)
        except Exception as e:  # out of card memory, a driver error: the processor from now on
            if not self._fx_gpu:
                raise
            gpu_effects.fail(f"{type(e).__name__}: {e}"); self._fx_gpu = False
            if self.effects_failed is not None:
                self.effects_failed(str(e))
            return self._effects_with(fr_img, s, spec, size, L35, transparent)
        finally:
            self._fx_gpu = False

    def _effects_with(self, fr_img, s, spec, size, L35, transparent):
        from .gpu_effects import to_host
        blur_zb = self.scene_depth() if self._vig is not None and self._vig["blur"] > 0.001 else None
        if L35["outline"] != "off" or L35["depth_fade"] != "off" or float(L35.get("edge_pool", 0.0) or 0.0) > 0:
            fr_img = self._outlines_and_fade(fr_img, s, spec, size, L35, transparent)  # (3.5 looks; PLAN-looks 8 wet edges)
        if blur_zb is not None:
            fr_img = self._background_blur(fr_img, self._vig, blur_zb, size)
        if self._vig is not None and self._vig["a"] > 0.001:
            fr_img = self._apply_vignette(fr_img, self._vig, transparent)
        if float(L35.get("paper", 0.0) or 0.0) > 0 and not transparent:  # PLAN-looks 8: paper grain, fixed to the picture
            from .paint import apply_paper
            from .look import THREADS, bands, in_threads
            from .paint import paper_grain
            xp, _ = self._fx_mods(); H = fr_img.shape[0]; paper_grain(fr_img.shape[1], H)  # (made once, not in every thread)

            def rows(ab):
                a = xp.asarray(fr_img[ab[0]:ab[1]]).astype(xp.float32)
                return xp.clip(xp.round(apply_paper(a, float(L35["paper"]), xp, (ab[0], H))), 0, 255).astype(xp.uint8)
            got = in_threads(rows, bands(H, THREADS if xp is np else 1)); fr_img = got[0] if len(got) == 1 else np.concatenate(got)
        return to_host(fr_img)

    def draw_card(self, s, spec, size, aa=False, transparent=False, annotate=True):
        """A card frame: the card image (cached per part and size), faded, or dissolving into the next frame, which is
        drawn each time as it is now (its settings, smoothing and surfaces may have changed), opaque unless the movie
        is transparent."""
        import json as _json
        from .cards import card_frame
        part = self._part(spec, s["card"]) or {}
        if s.get("clip_t") is not None:  # PLAN-3.7 15: a frame of a movie file (fit or fill), faded as a card
            from .clips import frame_at
            bgc = np.array(hex2rgb(spec.get("style", {}).get("bg", "#000000"))) * 255
            try:
                rgb = frame_at(part, s["clip_t"], size, bgc)
            except Exception:  # noqa: BLE001 (a missing or broken file: the background, and the window says why)
                rgb = np.broadcast_to(bgc.astype(np.uint8), (size[1], size[0], 3))
            a = np.concatenate([rgb.astype(np.float32), np.full(rgb.shape[:2] + (1,), 255.0, np.float32)], 2)
            fade = float(s.get("card_fade", 1.0))
            if fade < 1.0:
                if transparent:
                    a[..., 3] *= fade
                else:
                    a[..., :3] *= fade
            rects = {}
        else:
            key = (_json.dumps(part, sort_keys=True, default=str), tuple(size), round(float(s.get("card_fade", 1.0)), 4), bool(transparent))
            if self._card_cache.get("key") != key:
                a, rects = card_frame(part, size, self._font, float(s.get("card_fade", 1.0)), transparent)
                self._card_cache = dict(key=key, img=a, rects=rects)
            a, rects = self._card_cache["img"], self._card_cache["rects"]
        out = np.clip(a, 0, 255).astype(np.uint8)
        if not transparent:
            al = out[..., 3:4].astype(np.float32) / 255.0
            bgc = np.array(hex2rgb(spec.get("style", {}).get("bg", "#000000"))) * 255
            out = (out[..., :3] * al + bgc * (1 - al)).astype(np.uint8)
        q = float(s.get("dissolve", 0.0) or 0.0); nxt_layers = None
        if q > 0 and s.get("dissolve_to") is not None:
            b = self.draw(dict(s["dissolve_to"], blend=None), spec, size, aa=aa, transparent=transparent, annotate=annotate)  # (it may blend this card)
            if isinstance(b, dict):  # separate layers (3.6): the next part's arrows and labels fade in on their own layers
                nxt_layers = {k: v * q for k, v in b.items() if k != "base"}; b = b["base"]
            from .layers import blend
            out = blend(out, b, q)
        self._depth, self._depth_ok, self._last_id = None, False, None  # a card has no depth
        if not annotate:
            self.last_rects = dict(rects); return out
        img = self.annotate(out, s, spec, size, False, transparent)
        self.last_rects.update(rects)
        if isinstance(img, dict) and q > 0 and s.get("dissolve_to") is not None and nxt_layers is not None:
            from .layers import over
            img = dict(img, **{k: over(img[k], v) for k, v in nxt_layers.items()})
        return img

    def draw_layers(self, s, spec, size, aa=False, transparent=False):
        """One frame as separate layers (3.6, R12): {"base": the 3D picture without any overlay (RGB, RGBA when
        transparent), "arrows": arrows and text, "labels": legend, scale bar, captions ...} (layers: straight RGBA
        uint8). The 3D scene is drawn once; laying the layers over the base gives the frame `draw` returns."""
        from .layers import straight
        self._split = {}
        try:
            out = self.draw(s, spec, size, aa=aa, transparent=transparent)
        finally:
            self._split = None
        return {k: (v if k == "base" else straight(v)) for k, v in out.items()}

    def draw(self, s, spec, size, aa=False, transparent=False, annotate=True, preview=False):
        """One frame. preview=True also shows helpers that never go into a movie (the path of a camera path part)."""
        own_gl(self.pl.ren_win)  # first: a new window size already makes OSMesa call OpenGL
        self._preview_draw = bool(preview)  # 3.6: the orientation marker shows in the preview, in movies only if asked
        self._draws += 1
        ds, style = self.ds, spec.get("style", {})
        size = (int(size[0]) // 2 * 2, int(size[1]) // 2 * 2)
        if s.get("blend"):  # a dissolve or a fade through black / white between two parts (3.5)
            b = s["blend"]; q = float(b["q"])
            a_img = self.draw(dict(b["src"], blend=None), spec, size, aa, transparent, annotate, preview)
            b_img = self.draw(dict(s, blend=None), spec, size, aa, transparent, annotate, preview)
            from .layers import blend
            return blend(a_img, b_img, q, b["via"], transparent)
        if s.get("lkfrom") is not None and float(s.get("lkq", 1.0)) < 1.0:  # a part with other effects begins (3.5)
            q = float(s["lkq"])
            a_img = self.draw(dict(s, lk=s["lkfrom"], lkfrom=None), spec, size, aa, transparent, annotate, preview)
            b_img = self.draw(dict(s, lkfrom=None), spec, size, aa, transparent, annotate, preview)
            from .layers import blend
            return blend(a_img, b_img, q, "dissolve", transparent)
        if s.get("hand") and not s.get("card"):  # one close-up hands over to the next (2026-12-24)
            h = s["hand"]; q = float(h["q"]); new = {k: v for k, v in s.items() if k != "hand"}
            if q >= 0.999:
                return self.draw(new, spec, size, aa, transparent, annotate, preview)
            a_img = self.draw(dict(new, target=h["target"], others=h["others"]), spec, size, aa, transparent, annotate, preview)
            if q <= 0.001:
                return a_img
            b_img = self.draw(new, spec, size, aa, transparent, annotate, preview)
            from .layers import blend
            return blend(a_img, b_img, q, "dissolve", transparent)
        if s.get("card"):
            return self.draw_card(s, spec, size, aa, transparent, annotate)
        if s.get("cutfrom") is not None:  # 2026-12-24: from the cuts of the part before to this part's (cuts._soft_changes)
            a_img = self.draw(dict(s, cuts=s["cutfrom"], cutfrom=None), spec, size, aa, transparent, annotate, preview)
            b_img = self.draw(dict(s, cutfrom=None), spec, size, aa, transparent, annotate, preview)
            from .layers import blend
            return blend(a_img, b_img, float(s["cutm"]), "dissolve", transparent)
        if s.get("backdrop"):  # 2026-12-13 (photo mode): the slice drawn behind every structure, like a background
            s0 = {k: v for k, v in s.items() if k != "backdrop"}
            back = self.draw(dict(s0, cut="none"), spec, size, aa, transparent, False, preview)  # the slice alone
            front = self.draw(dict(s0, slice=0.0, cut="all"), spec, size, aa, True, annotate, preview)  # the rest, last:
            from .layers import composite  # (what is asked about the picture afterwards is about the structures)
            out = composite(back, [front])
            if not transparent:
                return out
            al = np.maximum(back[..., 3:4].astype(np.float32), front[..., 3:4].astype(np.float32))
            return np.concatenate([out, al.astype(np.uint8)], axis=2)
        q = self._layer_share(s)
        if q is not None:
            return self._draw_others_once(q, s, spec, size, aa, transparent, annotate, preview)
        inset = self._inset_picture(s, spec, size, aa, transparent, preview)  # 10.5.2 (drawn first: the camera stays the frame's)
        self._depth, self._depth_ok, self._last_id = None, False, None
        if size != self.size:
            self.pl.window_size = list(size); self.size = size
        from .look import aa_mode, look_settings
        lk = look_settings(spec); mode = aa_mode(aa)
        if mode != self.aa:  # switching is costly: only when the mode changes
            self.pl.disable_anti_aliasing()
            if mode != "off":
                import warnings
                with warnings.catch_warnings():  # with OSMesa, VTK uses SSAA for FXAA and says so
                    warnings.simplefilter("ignore")
                    self.pl.enable_anti_aliasing(mode)
            self.aa = mode
        from .look import GRADIENT_TOP, part_style35
        own = s.get("lk") or {}
        L35 = part_style35(spec, own)  # this part's own look and effects (3.5)
        rough = self.rough if (preview or self.rough_direct) else None  # 3.7 4.1: a rough picture while the user moves something
        self._rough_now = bool(rough)
        if rough:
            from .look import rough_style35
            L35 = rough_style35(L35, rough); lk["shadows"]["real"]["on"] = False
        if "tomo_shadow" in own:
            lk["shadows"]["slice"]["on"] = bool(own["tomo_shadow"])
        self._l35 = L35
        self._cuts_now = cutm.active(spec, s, self.shape, cutm.reach_of(spec, self.ds, s) if s.get("cutq") else None)  # PLAN-3.7 10.1
        self._mch_now = s.get("mch") if isinstance(s.get("mch"), dict) else {}  # 2026-12-16: chains hidden in this part
        self._mfx_now = s.get("mfx") if isinstance(s.get("mfx"), dict) else {}  # ... and chains moving (chain_moves)
        self._crop_now = s.get("crop") if isinstance(s.get("crop"), dict) else None  # 10.5 D2
        self._cam_now = pose_camera(self._framer(spec, size), s["pose"]) if getattr(ds, "model_info", None) else None
        self._mpl_raw = s.get("mpl") if isinstance(s.get("mpl"), dict) else {}  # (2026-12-18: read by _fine_tiles)
        self._forms_now = own.get("models") if isinstance(own.get("models"), dict) else {}  # 2026-12-17: a model's form here
        self._colours_now = own.get("model_colours") if isinstance(own.get("model_colours"), dict) else {}  # ... colours
        self._use_surfaces(spec, own.get("soften"))
        bg = style.get("bg", "#000000"); bgkey = (bg, L35["background"] == "gradient")
        if bgkey != self.bg:
            if bgkey[1]:  # light grey at the top to white at the bottom
                self.pl.set_background(hex2rgb(bg), top=hex2rgb(GRADIENT_TOP))
            else:
                self.pl.set_background(hex2rgb(bg))
            self.bg = bgkey
        # tomogram slice
        con = style.get("contrast", [1, 99]); inv = bool(style.get("invert", False)); k = int(s["k"])
        th = int(s.get("th") or 1)  # PLAN-3.7 10.6: the mean of th neighbouring slices
        key = (k, tuple(con), inv, id(ds.tomo), ds.tomo_version, ds.flip) + ((th,) if th != 1 else ())  # (the array checked too: ids are reused)
        if ds.tomo is not None and (key != self._slice_key or getattr(self, "_slice_src", None) is not ds.tomo):
            self._slice_src = ds.tomo
            lo, hi = ds.levels(con[0], con[1])
            self._slice_grey = greys(mean_slice(ds.tomo, k, th), lo, hi, inv); self._slice_key = key; self._shadow_key = None
        if tuple(self.img.origin) != (0.0, 0.0, float(k)):  # (PyVista's setter marks the image changed even for the same
            self.img.origin = (0, 0, float(k))           # value, and VTK then sent the slice to the card again: 20 ms)
        show_slice = ds.tomo is not None and s["slice"] > 0.01
        # No depth peeling for a see-through slice alone: with software rendering (VTK 9.6, OSMesa, 3.2) it hid the slice
        # in frames drawn without anti-aliasing. Plain blending looks right for the slice.
        ax = s.get("ax") if s.get("ax") in ("x", "y") else None  # PLAN-3.7 10.2: a section along X or Y instead
        tilted = s.get("ax") == "any" and s.get("an") is not None  # (after PLAN-3.7, 10.2.5: along any angle)
        flat_z = ax is None and not tilted  # the ordinary Z slice
        self.slice_actor.SetVisibility(show_slice and flat_z); self.slice_actor.GetProperty().SetOpacity(float(s["slice"]))
        # the cutting plane keeps what lies above it: structures above the slice, all of them, or none
        cut = s.get("cut") or ("above" if s["reveal"] else "none")
        cb = clip_box(spec, self.shape); far = 1e9
        (x0, y0, z0), (x1, y1, z1) = cb if cb else ((-far, -far, -far), (far, far, far))
        for p, o in zip(self.cplanes, ((x0 - 0.5, 0, 0), (x1 + 0.5, 0, 0), (0, y0 - 0.5, 0), (0, y1 + 0.5, 0), (0, 0, z1 + 0.5))):
            p.SetOrigin(*o)
        if tilted:  # the reveal plane faces the slide's direction (the clip box's lower Z face is not used meanwhile)
            self._axis_planes(2); n = np.asarray(s["an"], float); n = n / (np.linalg.norm(n) or 1.0)
            mid = np.array([(self.shape[2] - 1) / 2.0, (self.shape[1] - 1) / 2.0, (self.shape[0] - 1) / 2.0])
            d = {"above": float(s["ak"]) + 0.5, "all": -1e5}.get(cut, 1e5)
            self.plane.SetNormal(*n); self.plane.SetOrigin(*(mid + n * d)); self._plane_axis = None
        elif ax is None:
            self._axis_planes(2)
            self.plane.SetOrigin(0, 0, max({"above": k + 0.5, "all": -10.0}.get(cut, self.shape[0] + 10), z0 - 0.5))
        else:  # the reveal plane faces along the axis; that axis's lower clip face (now merged into it) takes the lower Z face
            i = "xyz".index(ax); ak = int(s["ak"]); lo_i = (x0, y0)[i]
            self._axis_planes(i)
            o = [0.0, 0.0, 0.0]; o[i] = max({"above": ak + 0.5, "all": -10.0}.get(cut, self.shape[2 - i] + 10), lo_i - 0.5)
            self.plane.SetOrigin(*o); self.cplanes[2 * i].SetOrigin(0, 0, z0 - 0.5)
        self._side_slice(s, ax, show_slice, (x0, y0, z0, x1, y1, z1), con, inv)
        self._angle_slice(s if tilted else None, show_slice, z0, con, inv)
        self._sync_cut_planes()  # PLAN-3.7 10.1: boxes of some structures tighten their own planes
        self._crop_outline(k, show_slice and flat_z)  # 10.5 D2
        self._tone_slice(L35, bg)  # (after stage A) the slice in the look's colours, or hidden
        # structures
        e, tgt, mode = float(s["e"]), s["target"], s["others"]
        from .look import closeup_factor
        self._fill_rest = closeup_factor(s, "") if isinstance(mode, dict) else 1.0  # (fills of no structure fade with the others)
        items = self._focus_items(tgt)
        legacy = not isinstance(mode, dict); ocol, oop = others_of(mode)
        self._fill_grey = (e, {ds.classes[k]["key"] for k, _c in items if k in ds.classes} | set(mode.get("stay") or ())) \
            if items and not legacy and mode.get("lines") == "fade" and ocol == "grey" else None  # (see _fill_now)
        keep = (mode == "keep") if legacy else (ocol == "keep" and oop >= 0.999)
        vis = s.get("vis") or {}  # hidden in this part (3.6): {key: 0..1}
        all_op = float(min(1.0, max(0.0, style.get("structures_opacity", 1.0))))
        from .look import appearance, legend_colour
        for kk, act in self.actors.items():  # the structure's own surface again (see below, and a cut in _apply_fx)
            if getattr(act, "_rest", False):
                act.mapper.SetInputData(self.mesh_of(kk)); act._rest = False; act._shown_mesh = self.mesh_of(kk)
        objects = {}  # structure id -> its objects in focus, drawn by actors of their own
        for tid, comp in items if e > 0 and not keep else ():
            if comp is not None:
                objects.setdefault(tid, []).append(int(comp))
        translucent = False; self._legend_col = {}
        self._reset_moves(); self._goes = {}  # PLAN-3.7 Phase 11
        from .look import presence
        self._presence = {}  # 3.7 1.4: structures on their way in or out (0..1); their shadows and outlines are blended
        for kk, act in self.actors.items():
            if not class_spec(spec, ds, kk).get("show", True):
                act.SetVisibility(False); continue
            w = presence(s, ds.classes[kk]["key"])
            if 0.002 < w < 0.999:
                self._presence[kk] = w
            self._legend_col[kk] = legend_colour(spec, ds, L35, s, kk)  # the colour the legend shows: as drawn by the look
            col, op = appearance(spec, ds, L35, s, kk)
            gk = ds.classes[kk]["key"]; style = (s.get("vgo") or {}).get(gk)
            op *= float((s.get("pop") or {}).get(gk, 1.0))  # see-through in this part only (2026-12-13)
            if style:  # PLAN-3.7 11.4: shrinking, sinking into the slice or popping instead of fading
                from .objects import go_amounts
                fo, sc, sink = go_amounts(style, vis.get(gk, 0.0)); op *= fo
                if sc < 1.0 or sink > 0.0:
                    self._goes[kk] = (sc, sink)
            else:
                op *= 1.0 - vis.get(gk, 0.0)  # hidden in this part (3.6), fading out and in at part changes
            act.SetVisibility(True); set_opacity(act, op); translucent |= op < 0.999 and act.GetVisibility()
            act.GetProperty().SetColor(*col)
            if op < 0.999 and kk in objects:  # see-through: drawn without its objects in focus (they can't match
                rest = self._rest_cut(kk, tuple(sorted(objects[kk])))  # when drawn over their own glass)
                if rest is not None:
                    act.mapper.SetInputData(rest); act._rest = True; act._shown_mesh = rest
        for act in self.comp_actors.values():
            if act is not None:
                act.SetVisibility(False)
        for tid, cids in objects.items():  # single objects in focus: drawn over their structure, in the look
            for cid in cids:
                act = self._comp_actor(tid, cid)
                if act is not None:
                    self._cut_object(tid, cid, act)
                    col, op = appearance(spec, ds, L35, s, tid, cid)
                    act.SetVisibility(True); act.GetProperty().SetColor(*col); set_opacity(act, op)
                    translucent |= op < 0.999 and act.GetVisibility()
        self._fill_moves = {}  # structure id -> how its objects' fills go with them (render_fills)
        translucent |= self._apply_object_moves(s, spec, L35)  # PLAN-3.7 Phase 11: objects turning, coming and going
        self._mpl_now = {}  # 2026-12-17 Steps stage 2: a model placed its own way in this part (frames "mpl")
        for gk, Ml in (s.get("mpl") or {}).items():
            kk = ds.id_of(gk)
            if kk is not None and kk in self.actors:
                try:
                    self._mpl_now[kk] = np.asarray(Ml, float).reshape(4, 4)
                except (TypeError, ValueError):
                    pass
        for kk in set(self.model_live) | set(self._mpl_now):  # 2026-12-13: a model being turned by the mouse
            M4 = self.model_matrix(kk)
            if kk in self.actors and M4 is not None:
                for a in [self.actors[kk], getattr(self, "sil_actors", {}).get(kk)] + \
                        [c for key, c in self.comp_actors.items() if key[0] == kk and c is not None]:
                    if a is not None:
                        self._set_matrix(a, M4); a._moving = True
        self._own_styles = own.get("styles"); self._style_size = size; self._styles_reset()  # PLAN-3.7 12
        translucent |= self._apply_styles(spec, lk, all_op)
        self._apply_baked_shadows(spec, L35)
        self._plain_colours()  # 12: colours from a measurement where the shadows did not take them
        self._apply_caps()  # PLAN-3.7 10.4: pale inner faces where a cut opens a structure
        translucent |= self._apply_fx(s.get("fx") or {}, items, spec, e, keep, all_op)
        translucent |= self._apply_sharpen(s, spec)  # 2026-12-15: a model sharpening out of its blurred self
        translucent |= self._apply_chain_moves(s, spec)  # 2026-12-16: chains flying, shrinking, sinking or fading
        translucent |= self._apply_morph(s, spec)  # 2026-12-16: one model flowing into another
        translucent |= self._apply_markers(s, spec, size)  # 2026-12-15: a box where a model is left out
        # Depth peeling only while some structure is see-through and the slice is opaque or hidden: with OSMesa (VTK 9.6)
        # peeling plus a see-through slice gives an all-black frame when drawn without anti-aliasing (3.2 and 3.4 pitfall).
        translucent = translucent and not (show_slice and float(s["slice"]) < 0.999)
        self._set_peeling(translucent)
        # camera
        fr = self._framer(spec, size)
        self._set_camera(*pose_camera(fr, s["pose"]))  # the one writer of the VTK camera (3.6, camera.pose_camera)
        self._cull_lines()  # 12: mesh lines on the far side of their surfaces are hidden
        self._show_path(s, spec, preview)
        self._apply_lighting(lk)
        self._apply_slice_texture(s, spec, lk, show_slice and flat_z, cb)
        # PLAN-looks 10.7: fills where they are cut open (after the camera, which picks the faces' side, and after the
        # slice's own picture, which a tint shows through)
        self._apply_fill_faces(s, spec, show_slice and flat_z)
        self._apply_floor(spec, L35, transparent, (x0, y0, z0, x1, y1, z1))  # PLAN-looks 2.3
        self._vig = self._vignette_state(s, spec, lk, size)
        if rough and self._vig is not None:
            self._vig = dict(self._vig, blur=0.0)  # (the background blur waits for the full picture)
        self._apply_blur(self._vig)
        self._peel_steps(translucent)  # (last: the lighting may have made the render passes anew)
        self.pl.renderer.ResetCameraClippingRange()
        self._bar_label = self._prepare_slice_bar(s, spec, size, show_slice and flat_z) if annotate else None
        self._off_axis()  # (before anything is drawn: the first picture of a program draws once here)
        if not self.shown:
            self.pl.show(auto_close=False); self.shown = True
        lit = unlit_to_ambient(self.pl.renderer) if self._real_shadows else []
        try:
            clouds = self._clouds_apart()  # 2026-12-24: hidden here, laid over the picture below
            self.pl.render()
            fr_img = self.pl.screenshot(None, transparent_background=bool(transparent))
        finally:
            restore_unlit(lit)
        if clouds:  # (before the colours are taken apart from the background: the clouds' pictures are as VTK gives them)
            fr_img = self._add_clouds(fr_img, clouds, size, transparent)
        if transparent:
            from .layers import unmixed
            fr_img = unmixed(fr_img, hex2rgb(bg))
        self._depth_ok = True  # scene_depth() may be asked from now on
        fr_img = self._effects(fr_img, s, spec, size, L35, transparent, preview)
        under, self._under = self._under, None
        if under is not None:  # (the close-up's other structures, see _draw_others_once)
            from .layers import blend
            fr_img = blend(fr_img, under[0], under[1], "dissolve", transparent); s = under[2]
        if inset is not None:
            fr_img = self._put_inset(fr_img, inset, transparent)
        if not annotate or self._scene_only:
            return fr_img
        img = self.annotate(fr_img, s, spec, size, show_slice, transparent)
        if self._path3d:
            self._project_path(size)
        return img

    # ---- 2026-12-24: the faded other structures of a close-up as one layer
    def _layer_share(self, s):
        """How much of the other structures close-up frame s shows, when they are faded as one layer (new close-ups,
        others "lines": "fade"); None: drawn as they are (all there, all gone, or an older close-up)."""
        from .look import closeup_factor
        m = s.get("others")
        if not isinstance(m, dict) or m.get("lines") != "fade" or "layer" in m or not self._focus_items(s.get("target")) \
                or isinstance(s.get("crop"), dict):  # (a slice crop's inset is a picture of its own)
            return None
        q = closeup_factor(s, "")
        return q if 0.002 < q < SOLID else None  # (up to where they are solid: a frame between 0.998 and 0.999 was drawn
        # see-through, a flash of everything inside: 24 Dec 2026, seen by the user at 1:04 of a movie)

    def _draw_others_once(self, q, s, spec, size, aa, transparent, annotate, preview):
        """A close-up whose other structures show at q, 0..1: drawn solid with them and once more without, then mixed.
        See-through surfaces instead added up: a vesicle wrapped in a rough S-layer sat in black murk."""
        keep = self._scene_only; self._scene_only = True
        try:
            b = self.draw(dict(s, others=dict(s["others"], layer=1.0)), spec, size, aa, transparent, annotate, preview)
        finally:
            self._scene_only = keep
        there = {k: a.GetProperty().GetOpacity() for k, a in self.actors.items() if a.GetVisibility()}
        self._under, self._layer_shown = (b, q, s), set(there)
        try:
            img = self.draw(dict(s, others=dict(s["others"], layer=0.0)), spec, size, aa, transparent, annotate, preview)
        finally:
            self._under, self._layer_shown = None, ()
        self.scene_depth()  # (of the picture without them, as see-through structures never were in it)
        for k, op in there.items():  # what a click asks for afterwards: they are there, faint
            a = self.actors[k]
            if not a.GetVisibility():
                a.SetVisibility(True); set_opacity(a, op * q)
        self._last_id = None; self._fill_rest = q
        return img

    # ---- 10.5.2: the inset, a zoomed-in picture of a slice crop in a corner box with lines to it
    INSET_CORNERS = ("tr", "tl", "br", "bl")

    def _inset_picture(self, s, spec, size, aa, transparent, preview):
        """(picture, box (x0, y0, x1, y1) px, crop corners px) of a crop's inset, or None. The same frame seen from the
        same direction, aimed at the crop's middle on the slice and as close as it needs to fill the box."""
        c = s.get("crop") if isinstance(s.get("crop"), dict) else None
        ins = c.get("inset") if c else None
        if not isinstance(ins, dict) or getattr(self, "_insetting", False) or s.get("ax") is not None or not c.get("x"):
            return None
        from .camera import pose_camera, project
        W, H = size; frac = min(0.6, max(0.1, float(ins.get("size", 0.3))))
        w = int(W * frac) // 2 * 2; h = int(round(w * H / W)) // 2 * 2
        if w < 16 or h < 16:
            return None
        fr = self._framer(spec, size); pos, focal, up, angle, scale = pose_camera(fr, s["pose"])
        k = float(s["k"]) + 0.5; (x0, x1), (y0, y1) = c["x"], c["y"]
        corners = [np.array([x, y, k], float) for x, y in ((x0 - 0.5, y0 - 0.5), (x1 + 0.5, y0 - 0.5), (x1 + 0.5, y1 + 0.5), (x0 - 0.5, y1 + 0.5))]
        px = []
        for P in corners:
            fx, fy, ok = project(fr, s["pose"], P, W / H)
            if not ok:
                return None
            px.append((fx * W, fy * H))
        mid = np.mean(corners, axis=0); d = pos - focal; dist = float(np.linalg.norm(d)) or 1.0; d = d / dist
        half = 0.5 * float(np.linalg.norm(corners[2] - corners[0])) * 1.05
        pose = dict(s["pose"]); pose.update(c=[float(v) for v in mid], up=[float(v) for v in up], free=True)
        pose.pop("tilt", None); pose.pop("az", None)
        if scale is not None:
            pose["scale"] = half; pose["pos"] = [float(v) for v in mid + d * dist]
        else:
            dd = half / math.tan(math.radians(angle) / 2.0); pose["pos"] = [float(v) for v in mid + d * dd]; pose["dist"] = dd
        crop = dict(c); crop.pop("inset", None)
        self._insetting = True
        try:
            img = self.draw(dict(s, pose=pose, crop=crop), spec, (w, h), aa, transparent, annotate=False, preview=preview)
        finally:
            self._insetting = False
        corner = ins.get("corner") if ins.get("corner") in self.INSET_CORNERS else "br"
        m = int(round(0.03 * H)); bx = W - m - w if corner[1] == "r" else m; by = m if corner[0] == "t" else H - m - h
        return img, (bx, by, bx + w, by + h), px, corner, bool(ins.get("lines", True))

    def _put_inset(self, fr_img, inset, transparent):
        """The inset laid over the frame, with a white frame and (when asked) two lines from the crop to it."""
        from PIL import Image, ImageDraw
        img, (bx, by, bx2, by2), px, corner, lines = inset
        base = Image.fromarray(fr_img); H = base.height; lw = max(1, int(round(2 * H / 1080)))
        base.paste(Image.fromarray(img), (bx, by))
        dr = ImageDraw.Draw(base)
        col = (255, 255, 255, 255) if base.mode == "RGBA" else (255, 255, 255)
        halo = (0, 0, 0, 160) if base.mode == "RGBA" else (0, 0, 0)
        if lines:
            xs, ys = [p[0] for p in px], [p[1] for p in px]
            a, b = (min(xs), min(ys)), (max(xs), max(ys))
            if corner in ("tr", "bl"):  # lines that don't cross the crop or the box
                pairs = [((a[0], a[1]), (bx, by)), ((b[0], b[1]), (bx2, by2))]
            else:
                pairs = [((b[0], a[1]), (bx2, by)), ((a[0], b[1]), (bx, by2))]
            for p, q in pairs:
                dr.line([p, q], fill=halo, width=lw + 2); dr.line([p, q], fill=col, width=lw)
            dr.line([px[0], px[1], px[2], px[3], px[0]], fill=col, width=lw)
        dr.rectangle([bx, by, bx2 - 1, by2 - 1], outline=col, width=lw)
        return np.asarray(base)

    def _set_peeling(self, on):
        """Depth peeling for see-through structures, set up by hand (3.5 phase 1A). PyVista's enable_depth_peeling()
        leaves multisampling on, and peeling with multisampling drew every see-through mesh invisible (OSMesa, VTK 9.6);
        the window has no multisampling (see __init__)."""
        rw, ren = self.pl.ren_win, self.pl.renderer
        if on == self.peeling:
            return
        if on:
            rw.SetAlphaBitPlanes(1)
            ren.SetUseDepthPeeling(1); ren.SetMaximumNumberOfPeels(PEELS); ren.SetOcclusionRatio(0.0)
        else:
            ren.SetUseDepthPeeling(0)
        self.peeling = on

    def _peel_steps(self, on):
        """The same for pictures drawn through render passes (smooth edges "Best" in movies, SSAO, real shadows): their own
        list of steps draws see-through surfaces one after the other, whatever the renderer is told, so the structure
        listed last showed through every wall (24 Dec 2026: the preview was right, the movie was not)."""
        steps = steps_pass(self.pl.renderer.GetPass())
        if steps is None or (steps.GetTranslucentPass().GetClassName() != "vtkTranslucentPass") == bool(on):
            return
        import vtk
        old = steps.GetTranslucentPass(); plain = vtk.vtkTranslucentPass()
        if on:
            peel = vtk.vtkDualDepthPeelingPass(); peel.SetTranslucentPass(plain); peel.SetMaximumNumberOfPeels(PEELS); peel.SetOcclusionRatio(0.0)
        steps.SetTranslucentPass(peel if on else plain); old.ReleaseGraphicsResources(self.pl.ren_win)

    # ---------- camera paths: drawn in the preview only ----------
    def _show_path(self, s, spec, preview):
        """The selected camera path part, for the preview only (3.5: drawn in 2D by the window, never in a movie):
        3D lines and points here; projected after the frame is drawn (`_project_path`) into self.path_view."""
        self._markers = []; self._path3d = None; self.path_view = None
        for a in getattr(self, "_path_actors", []):
            self.pl.renderer.RemoveActor(a)
        self._path_actors = []
        sel = getattr(self, "preview_part", None)
        part = self._part(spec, sel) if preview and sel else None
        if not part or part.get("type") != "path" or not part.get("show_path_in_preview", True):
            return
        from .paths import PATH_CAMERA, PathPending, catmull_rom, follow_rails, path_line, point_values
        src = part.get("source") or {}; lines = []; marks = []
        try:
            if src.get("kind", "follow") == "follow":
                items = [(it.get("structure"), it.get("component")) for it in src.get("items", [])]
                line = path_line(self.ds, items, clip_box(spec, self.shape)) if items else None
                if line is not None and part.get("reverse"):
                    line = line[::-1]
                if line is not None and part.get("steadiness") is not None:
                    v = spec.get("view", {}); fr = self._framer(spec, spec.get("output", {}).get("size", [1920, 1080]))  # the movie's shape (3.6; was 16/9)
                    md, _ = orient.view_axes(fr, v)
                    crail, look = follow_rails(part, line, dict(PATH_CAMERA, **(part.get("camera") or {}), _main_dir=list(md)))
                    lines = [("rail", crail), ("look", look)]
                elif line is not None:
                    lines = [("path", line)]
            else:
                wps = part.get("waypoints") or []
                v = spec.get("view", {}); fr = self._framer(spec, spec.get("output", {}).get("size", [1920, 1080]))  # the movie's shape (3.6; was 16/9)
                md, _ = orient.view_axes(fr, v)
                D = 60.0 * float(dict(PATH_CAMERA, **(part.get("camera") or {}))["distance"])
                zooms, _ = point_values(part, "zoom", 1.0) if part.get("interp") == 2 else ([1.0] * len(wps), None)
                cams, looks, raws = [], [], []
                for w, z in zip(wps, zooms):
                    F = np.asarray(w.get("focal") or w.get("point") or w.get("pos"), float)
                    P = np.asarray(w["pos"], float) if w.get("pos") is not None else F + D * np.asarray(md, float)
                    cams.append(F + (P - F) / max(1e-3, z)); looks.append(F); raws.append(P)
                marks = list(zip(range(len(wps)), cams, looks))
                if len(cams) >= 2:
                    lines = [("path", catmull_rom(cams)[0])]
        except (PathPending, Exception):
            lines, marks = [], []
        self._path3d = dict(lines=lines, marks=marks, raw=locals().get("raws", []))
        self._markers = [(i + 1, f) for i, _, f in marks]

    def _project_path(self, size):
        """Project the path of `_show_path` onto the frame just drawn, with what is hidden behind structures or the
        slice (from the depth buffer): self.path_view, and the point boxes in last_rects ("marker:i", "look:i")."""
        if not self._path3d:
            return
        W, H = size; ren = self.pl.renderer
        zb = self.scene_depth()[::-1]  # rows from the bottom

        def proj(P):
            ren.SetWorldPoint(*[float(v) for v in P], 1.0); ren.WorldToDisplay(); x, y, z = ren.GetDisplayPoint()
            xi, yi = int(round(x)), int(round(y))
            inside = 0 <= xi < W and 0 <= yi < H and 0 <= z <= 1
            vis = bool(inside and z <= zb[yi, xi] + 2e-4)
            return (x / W, 1 - y / H, vis, 0 <= z <= 1)
        lines = []
        for kind, pts in self._path3d["lines"]:
            step = max(1, len(pts) // 400)
            lines.append(dict(kind=kind, pts=[proj(P) for P in pts[::step]] + [proj(pts[-1])]))
        marks = []; n = len(self._path3d["marks"])
        for i, P, F in self._path3d["marks"]:
            c, l = proj(P), proj(F)
            marks.append(dict(i=i, cam=c, look=l, kind="start" if i == 0 else "end" if i == n - 1 else "mid"))
            r = 11
            if c[3]:
                self.last_rects[f"marker:{i}"] = dict(box=(c[0] * W - r, c[1] * H - r, c[0] * W + r, c[1] * H + r), shown=True)
            if l[3]:
                self.last_rects[f"look:{i}"] = dict(box=(l[0] * W - 7, l[1] * H - 7, l[0] * W + 7, l[1] * H + 7), shown=True)
        self.path_view = dict(lines=lines, marks=marks)

    # ---------- close-up animations (fx) ----------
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
                    out.point_data["Normals"] = np.asarray(mesh.point_data["Normals"])[~drop]; _smooth(out)
        self._rest_kept.put((mesh,), (k, tuple(cids)), (out,))
        return out

    def _fx_mesh(self, k, cid, kind="item"):
        """Surfaces used by the effects, cached: the item itself, the item with outward-facing polygons (for capped
        clipping), and the rest of a structure without some of its objects (cid: a tuple of them)."""
        src = self.mesh_of(k); key = (k, cid, kind, tuple(sorted(self._soften_now.items())))
        if src is None or (cid is None and kind == "item"):
            return src
        # (single objects and the rest of a structure do not depend on how a cut opens it now: 24 Dec 2026)
        own = (src if cid is None else self.uncut_of(k),)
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
        return got[0]

    def _clipped(self, k, cid, normal, origin):
        """(body, cap) of an item cut by a plane on the CPU (the six OpenGL clipping planes are all in use); cached by the
        plane's position rounded to 0.5 voxel."""
        n = np.asarray(normal, float); o = np.round(np.asarray(origin, float) * 2) / 2
        src = self.mesh_of(k)
        meanwhile = cid is not None and self._flat_pending(k, (int(cid),))  # a flat piece not made yet (3.7 1.2)
        key = (k, cid, tuple(np.round(n, 3)), tuple(o), id(src), meanwhile)
        if key in self._cut_cache and self._cut_cache[key][2] is src:
            return self._cut_cache[key][:2]
        vtk, pv = self.vtk, self.pv
        m = self._fx_mesh(k, cid, "outward")
        body = cap = None
        if m is not None:
            f = vtk.vtkClipClosedSurface(); pc = vtk.vtkPlaneCollection(); pl = vtk.vtkPlane(); pl.SetNormal(*n); pl.SetOrigin(*o)
            pc.AddItem(pl); f.SetClippingPlanes(pc); f.SetInputData(m); f.SetScalarModeToLabels(); f.Update()
            out = pv.wrap(f.GetOutput())
            if out.n_cells:
                lab = np.asarray(out.cell_data["Labels"])
                body = out.extract_cells(np.nonzero(lab == 0)[0]).extract_surface(algorithm="dataset_surface") if (lab == 0).any() else None
                cap = out.extract_cells(np.nonzero(lab == 1)[0]).extract_surface(algorithm="dataset_surface") if (lab == 1).any() else None
        if len(self._cut_cache) > 96:
            self._cut_cache.pop(next(iter(self._cut_cache)))
        self._cut_cache[key] = (body, cap, src)
        return body, cap

    def _cut_actor(self, key, part):
        a = self.cut_actors.get((key, part))
        if a is None:
            a = self._add(self.pv.Sphere(radius=0.01), front=key[1] is not None); a.SetPickable(False)
            self.cut_actors[(key, part)] = a
        return a

    def _apply_fx(self, fx, items, spec, e, keep, all_op):
        """Pulse, glowing outline, fade and cutting of the objects in focus. Returns True when something is see-through."""
        from colorsys import hsv_to_rgb, rgb_to_hsv
        for a in list(self.glow_actors.values()) + list(self.cut_actors.values()):
            a.SetVisibility(False)
        if not fx or not items:
            return False
        ds = self.ds; translucent = False
        targets = []  # (structure id, component, actor drawing it now)
        for k, cid in items:
            act = self.actors.get(k) if cid is None else self.comp_actors.get((k, int(cid)))
            if act is not None and (cid is None or (e > 0 and not keep)):
                targets.append((k, cid, act))
        for k, cid, act in targets:
            pr = act.GetProperty(); cut_body = None
            if "pulse" in fx:  # brighter and back, n times
                h, sat, v = rgb_to_hsv(*pr.GetColor()); v = min(1.0, v * (1 + 0.35 * float(fx["pulse"])))
                pr.SetColor(*hsv_to_rgb(h, sat, v))
            if "fade" in fx:
                set_opacity(act, pr.GetOpacity() * float(fx["fade"])); act.SetVisibility(act.GetVisibility() and fx["fade"] > 0.002)
                translucent |= float(fx["fade"]) < 0.999
            if "cut" in fx:
                c = fx["cut"]; body, cap = self._clipped(k, cid, c["normal"], c["origin"]); cut_body = body
                if cid is None:
                    act.SetVisibility(False)
                else:  # the greyed structure must not draw this object (nor the others in focus) uncut over the cut
                    cids = tuple(sorted(int(c) for kk, c in items if kk == k and c is not None))
                    act.SetVisibility(False); rest = self._fx_mesh(k, cids, "rest"); sa = self.actors.get(k)
                    if sa is not None and rest is not None:
                        sa.mapper.SetInputData(rest); sa._rest = True; sa._shown_mesh = rest
                col = np.array(pr.GetColor())
                for part_name, mesh, colour in (("body", body, col), ("cap", cap, col + (1 - col) * (0.45 if c.get("mode") == "section" else 0.0))):
                    if mesh is None or mesh.n_cells == 0:
                        continue
                    ca = self._cut_actor((k, cid), part_name); ca.mapper.SetInputData(mesh)
                    cp = ca.GetProperty(); cp.SetColor(*colour); cp.SetOpacity(pr.GetOpacity())
                    cp.SetAmbient(pr.GetAmbient()); cp.SetDiffuse(pr.GetDiffuse()); cp.SetSpecular(pr.GetSpecular())
                    ca.SetVisibility(pr.GetOpacity() > 0.002)
            if "glow" in fx:
                mesh = cut_body if "cut" in fx else act._shown_mesh if cid is not None or getattr(act, "_rest", False) \
                    else self.mesh_of(k)  # the outline follows the cut (also the part's own cuts)
                if mesh is not None:
                    g = self.glow_actors.get((k, cid))
                    if g is None or getattr(g, "_mesh", None) is not mesh:
                        g = self._silhouette(("glow", k, cid), mesh); self.glow_actors[(k, cid)] = g
                    g.GetMapper().SetClippingPlanes(act.GetMapper().GetClippingPlanes())
                    col = np.array(pr.GetColor()); gp = g.GetProperty()
                    gp.SetColor(*(col + (1 - col) * 0.6)); gp.SetLineWidth(2 + 4 * float(fx["glow"])); gp.LightingOff()
                    g.SetVisibility(bool(act.GetVisibility() or ("cut" in fx and pr.GetOpacity() > 0.002)))
        return translucent

    def _focus_items(self, tgt):
        """[(structure id, component or None)] of a close-up target that are loaded."""
        out = []
        for key, comp in target_items(tgt):
            k = self.ds.id_of(key)
            if k is not None:
                out.append((k, comp))
        return out

    # ---------- lighting, styles, shadows ----------
    def _apply_lighting(self, lk):
        """Lights of the chosen preset; 'default' keeps PyVista's light kit, as in every earlier version."""
        L = lk["lighting"]; pre = L.get("preset", "default")
        key = (pre, round(float(L["azimuth"]), 2), round(float(L["elevation"]), 2), bool(L["follow_camera"]), round(float(L["intensity"]), 3),
               round(float(L["fill"]), 3), round(float(L["ssao_radius"]), 4), round(float(L["ssao_strength"]), 3),
               bool(lk["shadows"]["real"]["on"] and self.real_shadows_ok), round(float(lk["shadows"]["real"]["strength"]), 3),
               bool(getattr(self, "_l35", {}).get("lighting")), bool(getattr(self, "_rough_now", False)),
               self._ssao_scale(), getattr(self, "_l35", {}).get("light_from", "front"))
        if key == self._light_key:
            return
        pv = self.pv; pl = self.pl
        pl.remove_all_lights()
        want_ssao = pre in ("soft", "full") and not key[11]  # (no screen-space shadows in a rough picture, 3.7 4.1)
        if pre == "default" and key[10]:  # 3.5 looks: a head light (70 %) and a fill light from the upper left (30 %)
            from .look import LOOK_LIGHTS  # (PLAN-looks 3: or mostly from the upper left; camera lights either way)
            for pos, amount in LOOK_LIGHTS.get(key[13], LOOK_LIGHTS["front"]):
                lt = pv.Light(position=pos, focal_point=(0, 0, 0), light_type="camera light", intensity=amount); lt.positional = False
                pl.add_light(lt)
        elif pre == "default":
            pl.enable_lightkit()
        elif pre != "flat":
            from .look import camera_direction, direction
            inten = float(L["intensity"]) * (0.8 if want_ssao else 1.0)
            c = np.array(self.shape[::-1], float) / 2
            for sign, amount in ((1, inten), (-1, inten * float(L["fill"]))):
                if amount <= 0:
                    continue
                if L["follow_camera"]:
                    v = camera_direction(float(L["azimuth"]), float(L["elevation"])) * np.array([sign, 1, 1])
                    lt = pv.Light(position=tuple(v), focal_point=(0, 0, 0), light_type="camera light", intensity=amount)
                else:
                    v = direction(float(L["azimuth"]) + (180 if sign < 0 else 0), float(L["elevation"]) if sign > 0 else 30.0)
                    lt = pv.Light(position=tuple(c + v * 1e4), focal_point=tuple(c), light_type="scene light", intensity=amount)
                lt.positional = False
                if sign > 0 and key[8]:
                    lt.shadow_attenuation = float(lk["shadows"]["real"]["strength"])
                pl.add_light(lt)
        ssao = key[6:8] if want_ssao else False
        real = key[8]
        if ssao != self._ssao:
            if self._ssao:
                pl.disable_ssao()
            if want_ssao:
                pl.enable_ssao(radius=float(L["ssao_radius"]) * key[12], bias=0.01, kernel_size=64, blur=True)
            self._ssao = ssao
        elif want_ssao:  # 2026-12-14: only the reach changed (what the camera shows): set it on the pass as it is
            ps = getattr(getattr(pl.renderer, "_render_passes", None), "_ssao_pass", None)  # (rebuilding the pass for
            if ps is not None:                                                                 # each view crashed OSMesa)
                ps.SetRadius(float(L["ssao_radius"]) * key[12])
        if real != self._real_shadows:
            pl.enable_shadows() if real else pl.disable_shadows()
            self._real_shadows = real
        self._light_key = key

    def _ssao_scale(self):
        """What the soft shadows' reach (ssao_radius) is a share of, in voxels: the tomogram's size, or the height the
        camera shows when that is smaller (2026-12-14: in a close-up of a thin structure, a reach of 15 % of the whole
        tomogram turned it almost black). Rounded to steps of 25 % so a moving camera does not remake the pass each frame."""
        full = float(max(self.shape))
        try:
            cam = self.pl.camera
            if cam.GetParallelProjection():
                h = 2.0 * float(cam.GetParallelScale())
            else:
                h = 2.0 * float(cam.GetDistance()) * np.tan(np.radians(float(cam.GetViewAngle())) / 2.0)
        except Exception:  # noqa: BLE001 (no camera yet)
            return full
        if not np.isfinite(h) or h <= 0 or h >= full:
            return full
        step = 1.25 ** np.round(np.log(h) / np.log(1.25))
        return float(min(full, max(1.0, round(step, 3))))

    def _apply_styles(self, spec, lk, all_op):
        """Surface style (normal / cartoon / dots / glossy; 12: mesh kinds and colour by a measurement) and lighting
        amounts of every structure actor."""
        from .look import GLOSS
        L = lk["lighting"]; pre = L.get("preset", "default"); ds = self.ds
        amb, spec_amt = (0.25, 0.2) if pre == "default" else (float(L["ambient"]), float(L["specular"]))
        matte = pre == "default" and bool(getattr(self, "_l35", {}).get("lighting"))  # 3.5 looks: a matte surface
        if matte:
            amb, spec_amt = 0.45, 0.04
        ceramic = pre == "default" and getattr(self, "_l35", {}).get("material") == "ceramic"
        glass = False
        objs = [(kk, act, False) for kk, act in self.actors.items()] + \
               [(kk, act, True) for (kk, _), act in self.comp_actors.items() if act is not None and act.GetVisibility()]
        for kk, act, obj in objs:  # obj: an object in focus, drawn by an actor of its own (its structure's style)
            st = self.style_for(spec, kk); pr = act.GetProperty(); kind = st["kind"]
            pr.SetRepresentationToSurface(); pr.SetInterpolationToPhong(); pr.SetMetallic(0.0); pr.SetRoughness(0.5)
            pr.RenderPointsAsSpheresOff(); pr.SetLighting(pre != "flat")
            pr.SetAmbient(amb); pr.SetDiffuse(0.6 if matte else 0.8); pr.SetSpecular(spec_amt); pr.SetSpecularPower(15)
            if ceramic:  # a porcelain model: bright, matte, with a broad soft sheen
                pr.SetAmbient(0.5); pr.SetDiffuse(0.62); pr.SetSpecular(0.12); pr.SetSpecularPower(6)
            mesh = None if obj else act._shown_mesh if getattr(act, "_rest", False) else self.mesh_of(kk)
            # (an object keeps its own surface: no dots, no outline; a structure without some objects: the rest of it)
            if kind == "dots" and mesh is not None:
                pr.SetRepresentationToPoints(); pr.RenderPointsAsSpheresOn(); pr.SetPointSize(float(st["point_size"]))
                dm = self._dots_mesh(kk, mesh, float(st["point_size"]))
                if getattr(act, "_shown_mesh", None) is not dm:
                    act.mapper.SetInputData(dm); act._shown_mesh = dm
            elif mesh is not None and not getattr(act, "_rest", False) and getattr(act, "_shown_mesh", None) not in (None, mesh):
                act.mapper.SetInputData(mesh); act._shown_mesh = mesh
            if kind == "cartoon":
                pr.SetAmbient(0.6); pr.SetDiffuse(0.4); pr.SetSpecular(0.0)
            elif kind == "glossy":
                m, r, o = GLOSS.get(st.get("gloss", "shiny"), GLOSS["shiny"])
                pr.SetInterpolationToPBR(); pr.SetMetallic(m); pr.SetRoughness(r)
                if o < 1:
                    pr.SetOpacity(pr.GetOpacity() * o); glass |= bool(act.GetVisibility())
            if pre == "flat":
                pr.SetAmbient(1.0); pr.SetDiffuse(0.0); pr.SetSpecular(0.0)
            sil = self.sil_actors.get(kk) if not obj else None
            if kind == "cartoon" and mesh is not None:
                sil = self._silhouette(kk, mesh)
                col = np.array(pr.GetColor())
                sp = sil.GetProperty(); sp.SetLineWidth(float(st["outline_width"])); sp.LightingOff()
                sp.SetColor(*((0.0, 0.0, 0.0) if st.get("outline_color", "black") == "black" else tuple(col * 0.45)))
                sp.SetOpacity(pr.GetOpacity()); sil.SetVisibility(act.GetVisibility())
            elif sil is not None:
                sil.SetVisibility(False)
            self._colour_by(spec, kk, act, st, self._drawn_mesh(kk, act))  # PLAN-3.7 12: colour by a measurement
            glass |= self._mesh_style(spec, kk, act, st, getattr(self, "_style_size", self.size))  # 12: mesh styles
            pr.SetFrontfaceCulling(pr.GetOpacity() < 0.999)  # see-through: one layer per wall (see set_opacity)
        from . import shading  # PLAN-looks 2.3: how light falls (steps, flat, shiny), on the graphics card
        from .look import material_look  # (PLAN-looks 7: a structure's own shiny material)
        l35 = getattr(self, "_l35", {})
        for kk, act, _ in objs:
            shading.apply([act], material_look(l35, self.style_for(spec, kk)))
        return glass

    def _dots_mesh(self, k, mesh, size):
        """The surface thinned out so that dots of this size stay apart."""
        key = (k, round(size, 1), id(mesh))
        if self._dots.get(k, (None,))[0] != key or self._dots[k][2] is not mesh:
            target = max(0.0, min(0.95, 1.0 - 1.0 / max(1.0, size * 0.6) ** 2))
            m = mesh.decimate(target) if target > 0.05 and mesh.n_cells > 2000 else mesh
            self._dots[k] = (key, m, mesh)
        return self._dots[k][1]

    # ---- PLAN-3.7 10.2: sections along X or Y
    def _axis_planes(self, i):
        """Point the reveal plane along axis i (0 x, 1 y, 2 z). For X or Y, that axis's lower clip face is not needed
        (the reveal plane is never below it) and takes the lower Z face instead, so there are still 6 planes."""
        if getattr(self, "_plane_axis", 2) == i:
            return
        n = [0.0, 0.0, 0.0]; n[i] = 1.0; self.plane.SetNormal(*n)
        self.cplanes[0].SetNormal(*((0, 0, 1) if i == 0 else (1, 0, 0)))
        self.cplanes[2].SetNormal(*((0, 0, 1) if i == 1 else (0, 1, 0)))
        self._plane_axis = i

    def _tone_slice(self, L35, bg):
        """The grey slice (Z, side and angled sections) in the look's colours (look.slice_lut), or hidden. "none" puts
        back each actor's own grey colour table, so the picture is exactly as before."""
        from .look import slice_lut
        tone = L35.get("slice_tone") or "none"
        acts = [self.slice_actor] + list((getattr(self, "side_actors", None) or {}).values()) + \
            ([self.angle_actor] if getattr(self, "angle_actor", None) is not None else [])
        key = (tone, bg, L35.get("clay_colour")) if tone not in ("none", "hide") else tone
        for act in acts:
            if tone == "hide":
                act.SetVisibility(False)
            if getattr(act, "_tone", "none") == key:
                continue
            m = act.GetMapper()
            if not hasattr(act, "_grey_lut"):
                act._grey_lut = m.GetLookupTable()
            if tone in ("none", "hide"):
                m.SetLookupTable(act._grey_lut)
            else:
                lut = self.vtk.vtkLookupTable(); lut.SetNumberOfTableValues(256); lut.SetTableRange(0, 255)
                for i, c in enumerate(slice_lut(tone, bg, L35.get("clay_colour"))):
                    lut.SetTableValue(i, float(c[0]), float(c[1]), float(c[2]), 1.0)
                lut.Build(); m.SetLookupTable(lut); m.SetScalarRange(0, 255)
            act._tone = key

    def _side_slice(self, s, ax, show, lims, con, inv):
        """The grey section along X (a YZ picture at x = ak) or Y (XZ at y = ak), drawn instead of the Z slice."""
        acts = getattr(self, "side_actors", None)
        if acts is None:
            acts = self.side_actors = {}
        for a, act in acts.items():
            if a != ax:
                act.SetVisibility(False)
        self._slice_at = (2, None)
        if ax is None:
            return
        ds, pv, vtk = self.ds, self.pv, self.vtk; nz, ny, nx = self.shape; i = "xyz".index(ax)
        if ax not in acts:
            img = pv.ImageData(dimensions=(1, ny, nz) if i == 0 else (nx, 1, nz), spacing=(1, 1, 1), origin=(0, 0, 0))
            img.point_data["I"] = np.zeros(img.n_points, np.uint8)
            act = self.pl.add_mesh(img, scalars="I", cmap="gray", clim=(0, 255), lighting=False, show_scalar_bar=False,
                                   pickable=False, render=False)
            act._img, act._key, act._planes = img, None, []
            for nrm in ((0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)) if i == 0 else ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)):
                p = vtk.vtkPlane(); p.SetNormal(*nrm); act.mapper.AddClippingPlane(p); act._planes.append(p)
            acts[ax] = act
        act = acts[ax]; ak = int(min((nx, ny)[i] - 1, max(0, int(s["ak"]))))
        on = show and ds.tomo is not None
        act.SetVisibility(on)
        if not on:
            return
        th = int(s.get("th") or 1)  # (10.6: averaged along the section's own axis)
        key = (ak, tuple(con), inv, id(ds.tomo), ds.tomo_version, ds.flip, th)
        if key != act._key or getattr(act, "_src", None) is not ds.tomo:
            lo, hi = ds.levels(con[0], con[1])
            sec = mean_slice(ds.tomo, ak, th, ax)  # (nz, ny) or (nz, nx): z rows, the other axis fastest
            act._img.point_data["I"] = greys(np.asarray(sec, np.float32), lo, hi, inv).ravel(); act._key, act._src = key, ds.tomo
        o = (float(ak), 0.0, 0.0) if i == 0 else (0.0, float(ak), 0.0)
        if tuple(act._img.origin) != o:
            act._img.origin = o
        act.GetProperty().SetOpacity(float(s["slice"]))
        x0, y0, z0, x1, y1, z1 = lims
        cs = self._cuts_now; b = cutm.gpu_bounds(cs, "slice", self.shape) if cs else None  # (10.1: cuts on the slice)
        if b is not None:
            x0, x1, y0, y1 = max(x0, b[0]), min(x1, b[1]), max(y0, b[2]), min(y1, b[3])
            z0, z1 = max(z0, b[4]), min(z1, b[5])
        u0, u1 = (y0, y1) if i == 0 else (x0, x1)
        for p, v in zip(act._planes, (u0 - 0.5, u1 + 0.5, z0 - 0.5, z1 + 0.5)):
            o = [0.0, 0.0, 0.0]; o[1 if i == 0 else 0] = v if p.GetNormal()[2] == 0 else 0.0
            if p.GetNormal()[2] != 0:
                o[2] = v
            p.SetOrigin(*o)
        nn = (nx, ny, nz)
        self._slice_at = (i, float(ak), [(max(0.0, l - 0.5) if l > -1e8 else 0.0, min(nn[j] - 1.0, h + 0.5) if h < 1e8 else nn[j] - 1.0)
                                         for j, (l, h) in enumerate(((x0, x1), (y0, y1), (z0, z1)))])

    ANGLE_PX = 1024  # the longest side of a section along any angle, in samples (larger tomograms: a coarser step)

    def _angle_slice(self, s, show, z0, con, inv):
        """10.2.5: the grey section on a plane at any angle (the tomogram resampled on it, nothing outside), drawn
        instead of the Z slice, clipped by the clip box."""
        act = getattr(self, "angle_actor", None)
        if s is None or not show or self.ds.tomo is None:
            if act is not None:
                act.SetVisibility(False)
            return
        ds, pv, vtk = self.ds, self.pv, self.vtk; nz, ny, nx = self.shape
        L = float(np.linalg.norm([nx, ny, nz])); step = max(1.0, L / self.ANGLE_PX); m = int(math.ceil(L / step)) + 1
        if act is None or act._img.dimensions[:2] != (m, m):
            if act is not None:
                self.pl.remove_actor(act, render=False)
            img = pv.ImageData(dimensions=(m, m, 1), spacing=(step, step, 1), origin=(0, 0, 0))
            img.point_data["I"] = np.full(img.n_points, np.nan, np.float32)
            act = self.pl.add_mesh(img, scalars="I", cmap="gray", clim=(0, 255), lighting=False, show_scalar_bar=False,
                                   nan_opacity=0.0, pickable=False, render=False)
            act._img, act._key = img, None
            for p in self.cplanes:  # (the clip box: x, y and the top; its own lower Z face)
                act.mapper.AddClippingPlane(p)
            act._z0 = vtk.vtkPlane(); act._z0.SetNormal(0, 0, 1); act.mapper.AddClippingPlane(act._z0)
            self.angle_actor = act
        n = np.asarray(s["an"], float); n = n / (np.linalg.norm(n) or 1.0)
        e1 = np.cross(n, [0.0, 0.0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0.0, 0.0]); e1 /= np.linalg.norm(e1); e2 = np.cross(n, e1)
        mid = np.array([(nx - 1) / 2.0, (ny - 1) / 2.0, (nz - 1) / 2.0]); ak = float(s["ak"])
        o = mid + n * ak - (m - 1) / 2.0 * step * (e1 + e2)
        key = (round(ak, 2), tuple(np.round(n, 6)), tuple(con), inv, id(ds.tomo), ds.tomo_version, ds.flip, m)
        if key != act._key or getattr(act, "_src", None) is not ds.tomo:
            from scipy.ndimage import map_coordinates
            t = np.arange(m, dtype=np.float32) * step
            P = o[:, None, None] + e1[:, None, None] * t[None, None, :] + e2[:, None, None] * t[None, :, None]  # (3, j, i)
            v = map_coordinates(ds.tomo, [P[2], P[1], P[0]], order=1, mode="constant", cval=np.nan, prefilter=False)
            lo, hi = ds.levels(con[0], con[1])
            g = np.clip((v.astype(np.float32) - lo) * (255.0 / (hi - lo)), 0, 255)
            g = 255.0 - g if inv else g
            if ds.missing:  # (inside the tomogram, but no number there: black, not see-through)
                g[~np.isfinite(v) & np.all([(P[2 - i] >= 0) & (P[2 - i] <= n_ - 1) for i, n_ in enumerate(ds.tomo.shape)], axis=0)] = 0.0
            act._img.point_data["I"] = g.ravel().astype(np.float32); act._key, act._src = key, ds.tomo
        M = vtk.vtkMatrix4x4()
        for r in range(3):
            M.SetElement(r, 0, e1[r]); M.SetElement(r, 1, e2[r]); M.SetElement(r, 2, n[r]); M.SetElement(r, 3, o[r])
        act.SetUserMatrix(M); act._z0.SetOrigin(0, 0, z0 - 0.5 if z0 > -1e8 else -1e5)
        act.SetVisibility(True); act.GetProperty().SetOpacity(float(s["slice"]))
        self._slice_at = (2, None)

    def _crop_outline(self, k, show):
        """10.5 D2: a line around the crop of the slice, in the colour the part chose (none: no line)."""
        crop = self._crop_now; a = getattr(self, "crop_actor", None)
        col = crop.get("outline") if crop is not None else None
        if not (show and col and self.ds.tomo is not None):
            if a is not None:
                a.SetVisibility(False)
            return
        (x0, x1), (y0, y1) = sorted(map(float, crop["x"])), sorted(map(float, crop["y"]))
        z = float(k) + 0.05; key = (x0, x1, y0, y1, z)
        if a is None or getattr(a, "_key", None) != key:
            pts = np.array([[x0 - 0.5, y0 - 0.5, z], [x1 + 0.5, y0 - 0.5, z], [x1 + 0.5, y1 + 0.5, z], [x0 - 0.5, y1 + 0.5, z]])
            line = self.pv.PolyData(pts, lines=np.array([5, 0, 1, 2, 3, 0]))
            if a is None:
                a = self.crop_actor = self.pl.add_mesh(line, color="white", line_width=2.5, lighting=False, pickable=False, render=False)
            else:
                a.GetMapper().SetInputData(line)
            a._key = key
        a.GetProperty().SetColor(*hex2rgb(col)); a.GetProperty().SetLineWidth(2.5); a.SetVisibility(True)

    def slice_visible(self):
        """Whether a slice (Z, or a section along X or Y) is drawn in the last frame."""
        aa = getattr(self, "angle_actor", None)
        return (self.slice_actor.GetVisibility() or any(a.GetVisibility() for a in getattr(self, "side_actors", {}).values())
                or (aa is not None and aa.GetVisibility()))

    # ---- PLAN-3.7 10.1: cuts
    _CUT_NORMALS = ((0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, -1))  # reveal, x-, x+, y-, y+, z+

    def _own_planes(self, act, b, n=6):
        """Give an actor planes of its own, tightened to the bounds b that its cuts keep (None: back to the shared ones)."""
        if b is None:
            if getattr(act, "_shared_pc", None) is not None:
                act.GetMapper().SetClippingPlanes(act._shared_pc); act._shared_pc = None
            return
        vtk = self.vtk; m = act.GetMapper()
        if getattr(act, "_shared_pc", None) is None:
            act._shared_pc = m.GetClippingPlanes()
            if getattr(act, "_own_pc", None) is None:
                pc = vtk.vtkPlaneCollection(); act._own_planes = []
                for nrm in (self._CUT_NORMALS if n == 6 else self._CUT_NORMALS[1:5]):
                    p = vtk.vtkPlane(); p.SetNormal(*nrm); pc.AddItem(p); act._own_planes.append(p)
                act._own_pc = pc
            m.SetClippingPlanes(act._own_pc)
        sh = ([self.plane] if n == 6 else []) + (self.cplanes if n == 6 else self.cplanes[:4])
        for own, shared in zip(act._own_planes, sh):
            own.SetNormal(*shared.GetNormal())  # (10.2: the shared planes turn with a section along X or Y)
            o = list(shared.GetOrigin()); nrm = own.GetNormal(); i = int(np.argmax(np.abs(nrm)))
            lim = b[2 * i] - 0.5 if nrm[i] > 0 else b[2 * i + 1] + 0.5
            o[i] = max(o[i], lim) if nrm[i] > 0 else min(o[i], lim)
            own.SetOrigin(*o)

    def _sync_cut_planes(self):
        ds, cs = self.ds, self._cuts_now
        for kk, act in self.actors.items():
            b = cutm.gpu_bounds(cs, ds.classes[kk]["key"], self.shape) if cs else None
            self._own_planes(act, b)
            sil = getattr(self, "sil_actors", {}).get(kk)
            if sil is not None and sil.GetMapper().GetClippingPlanes() is not act.GetMapper().GetClippingPlanes():
                sil.GetMapper().SetClippingPlanes(act.GetMapper().GetClippingPlanes())
        b = cutm.gpu_bounds(cs, "slice", self.shape) if cs else None
        crop = getattr(self, "_crop_now", None)
        if crop is not None and crop.get("outside") == "hide":  # 10.5: the slice only inside the crop
            big = 1e9; b = list(b) if b is not None else [-big, big, -big, big, -big, big]
            (x0, x1), (y0, y1) = sorted(map(float, crop["x"])), sorted(map(float, crop["y"]))
            b[0], b[1], b[2], b[3] = max(b[0], x0), min(b[1], x1), max(b[2], y0), min(b[3], y1)
        self._own_planes(self.slice_actor, b, n=4)

    # ---- PLAN-3.7 Phase 11: objects that turn, come and go
    def model_matrix(self, kk):
        """The 4 x 4 matrix on model kk's actors now: a mouse drag (model_live) after the part's own place (mpl)."""
        live = (self.model_live or {}).get(kk); own = (getattr(self, "_mpl_now", None) or {}).get(kk)
        if live is None:
            return own
        return np.asarray(live, float) if own is None else np.asarray(live, float) @ own

    def _set_matrix(self, act, M):
        if act is None:
            return
        if M is None:
            if getattr(act, "_om_M", None) is not None:
                act.SetUserMatrix(None); act._om_M = None
            return
        m = self.vtk.vtkMatrix4x4()
        for i in range(4):
            for j in range(4):
                m.SetElement(i, j, float(M[i][j]))
        act.SetUserMatrix(m); act._om_M = M

    def _reset_moves(self):
        for act in list(self.actors.values()) + [a for a in self.comp_actors.values() if a is not None] + \
                list(getattr(self, "sil_actors", {}).values()) + list(getattr(self, "inner_actors", {}).values()):
            self._set_matrix(act, None); act._moving = False; act._om_cut = False

    def _om_clipped(self, key, mesh, c, n):
        """A turning object cut by a plane through c fixed to it: what lies on the side n points to (kept)."""
        n = np.asarray(n, float); n = n / (np.linalg.norm(n) or 1.0)
        ck = (key, id(mesh), tuple(np.round(c, 2)), tuple(np.round(n, 4)))
        cache = self.__dict__.setdefault("_om_cut_cache", {})
        hit = cache.get(ck)
        if hit is not None and hit[0] is mesh:
            return hit[1]
        pl = self.vtk.vtkPlane(); pl.SetOrigin(*c); pl.SetNormal(*n)
        f = self.vtk.vtkClipPolyData(); f.SetClipFunction(pl); f.SetValue(0.0); f.SetInputData(mesh); f.Update()
        out = self.pv.wrap(f.GetOutput())
        if len(cache) > 32:
            cache.pop(next(iter(cache)))
        cache[ck] = (mesh, out)
        return out

    def _apply_object_moves(self, s, spec, L35):
        """11.1 / 11.2: the objects of frame s["om"] turn about its centre (actor matrices; the structure meanwhile shows
        its surface without them), cut by a plane fixed to them when asked. 11.4: shrinking and sinking structures.
        Moving actors are drawn without baked shadows (they assume still surfaces). Returns True when see-through."""
        from .look import appearance
        from .objects import matrix
        ds = self.ds; translucent = False
        for kk, (sc, sink) in self._goes.items():  # 11.4
            act = self.actors.get(kk)
            if act is None or not act.GetVisibility():
                continue
            lo, hi = ds.target_box({"class": ds.classes[kk]["key"]}, pad=False)
            self._fill_moves[kk] = [(None, None, min(sc, 1.0 - sink))]  # (its fills fade meanwhile)
            if sc < 1.0:
                M = matrix(np.eye(3), (np.asarray(lo) + np.asarray(hi)) / 2.0, sc)
                for a in (act, getattr(self, "sil_actors", {}).get(kk)):
                    self._set_matrix(a, M)
                act._moving = True
            if sink > 0.0:  # cut away from the top down to its bottom
                big = 1e9; cs = self._cuts_now
                b = list(cutm.gpu_bounds(cs, ds.classes[kk]["key"], self.shape) or [-big, big, -big, big, -big, big]) if cs else [-big, big, -big, big, -big, big]
                b[5] = min(b[5], float(hi[2]) + 0.5 - sink * (float(hi[2]) - float(lo[2]) + 1.0))
                self._own_planes(act, b)
                sil = getattr(self, "sil_actors", {}).get(kk)
                if sil is not None:
                    sil.GetMapper().SetClippingPlanes(act.GetMapper().GetClippingPlanes())
        from .objects import moves_in
        oms = moves_in(s); alone, wholly = {}, set()  # structure -> its objects that move on their own, in any of the moves
        for om in oms:
            for key, comp in om["items"]:
                k = ds.id_of(key)
                if k is not None and comp is None:
                    wholly.add(k)
                elif k is not None:
                    alone.setdefault(k, set()).add(int(comp))
        for om in sorted(oms, key=lambda o: all(comp is not None for _k, comp in o["items"])):  # (whole structures first)
            translucent |= self._apply_object_move(om, s, spec, L35, alone, wholly)
        for k, cids in alone.items():  # (every object of it moves on its own: nothing of the structure is left behind)
            if k in self.actors and self._fx_mesh(k, tuple(sorted(cids)), "rest") is None:
                self.actors[k].SetVisibility(False)
        return translucent

    def _apply_object_move(self, om, s, spec, L35, alone, wholly):
        """One of the frame's object moves (_apply_object_moves). alone: {structure: its objects moved on their own}: their
        structure is drawn without all of them, also while it moves as a whole (wholly: those structures)."""
        from .look import appearance
        from .objects import matrix
        ds = self.ds; translucent = False

        def without(k):  # (structure k's surface, cut as it is, without the objects that move on their own)
            return self._rest_cut(k, tuple(sorted(alone[k]))) if alone.get(k) else self.mesh_of(k)
        R, c, n = np.asarray(om["R"], float), np.asarray(om["c"], float), om.get("cut")
        M = matrix(R, c, t=om.get("t"))  # (11.5: a lift moves them up too)
        ex = om.get("ex")  # 11.5: explode, each object its own way
        gone = min(1.0, max(0.0, float(om.get("fade") or 0.0)))  # 2026-12-17: objects peeling away
        byk = {}
        for key, comp in om["items"]:
            k = ds.id_of(key)
            if k is not None and k in self.actors:
                byk.setdefault(k, []).append(comp)
        for k, comps in byk.items():
            sa = self.actors[k]; there = sa.GetVisibility()
            focus = [int(x) for x in comps if x is not None and self.comp_actors.get((k, int(x))) is not None and self.comp_actors[(k, int(x))].GetVisibility()]
            if not there and not focus:  # (hidden others of a close-up: what is in focus still moves, 2026-12-24)
                continue
            if not there:
                comps = focus
            shift = max(0.0, 1.0 - 8.0 * float(ex["a"])) if ex is not None else 1.0  # (exploding: the fills are gone early)
            self._fill_moves.setdefault(k, []).append((None if any(c is None for c in comps) else tuple(sorted(int(x) for x in comps)),
                                                       None if ex is not None or gone > 0.0 else M,
                                                       shift if any(c is None for c in comps) else shift * (1.0 - gone)))
            if ex is not None and any(cid is None for cid in comps):  # every object of the structure moves apart
                m = self._exploded(k, without(k), c, float(ex["a"]) * float(ex.get("far", 1.0)))
                if m is not getattr(sa, "_shown_mesh", None):  # (an actor not drawn from a surface of its own yet has none)
                    sa.mapper.SetInputData(m); sa._shown_mesh = m
                sa._rest = True; sa._moving = True
                continue
            if alone.get(k) and any(cid is None for cid in comps):  # (its own objects are drawn by their own moves)
                m = without(k)
                if m is not None:
                    sa.mapper.SetInputData(m); sa._rest = True; sa._shown_mesh = m
            if gone > 0.0 and any(cid is None for cid in comps):  # the whole structure peels away
                set_opacity(sa, sa.GetProperty().GetOpacity() * (1.0 - gone)); sa.SetVisibility(gone < 0.998)
                sil = getattr(self, "sil_actors", {}).get(k)
                if sil is not None and gone >= 0.998:  # (as look.presence counts it as gone: its shadow goes with it)
                    sil.SetVisibility(False)
                translucent |= gone < 0.999
                continue
            if any(cid is None for cid in comps):  # the whole structure turns
                if n is not None:
                    m = self._om_clipped((k, None), without(k), c, n)
                    sa.mapper.SetInputData(m); sa._rest = True; sa._shown_mesh = m; sa._om_cut = True
                for a in (sa, getattr(self, "sil_actors", {}).get(k)):
                    self._set_matrix(a, M)
                sa._moving = True
                continue
            cids = tuple(sorted(int(x) for x in comps))
            rest = without(k)  # the structure without them, so they are not seen twice
            if rest is not None and k not in wholly:  # (else its own move put it there)
                sa.mapper.SetInputData(rest); sa._rest = True; sa._shown_mesh = rest
            for cid in cids:
                act = self._comp_actor(k, cid)
                if act is None:
                    continue
                whole = self._moved_cut(k, cid, act)  # (cut as it stands; its cut face moves with it)
                m = self._om_clipped((k, cid), whole, c, n) if n is not None else whole
                if act.GetMapper().GetInput() is not m:
                    act.mapper.SetInputData(m); act._shown_mesh = m
                act._om_cut = n is not None
                col, op = appearance(spec, ds, L35, s, k, cid)
                op = (min(op, sa.GetProperty().GetOpacity()) if there else op) * (1.0 - gone)
                act.SetVisibility(gone < 0.999); act.GetProperty().SetColor(*col); set_opacity(act, op)
                translucent |= op < 0.999
                Mi = M
                if ex is not None:  # 11.5: this object moves away from the middle
                    from .objects import object_centres
                    oc = object_centres(ds, k).get(cid)
                    if oc is not None:
                        Mi = matrix(np.eye(3), c, t=(oc - c) * float(ex["a"]) * float(ex.get("far", 1.0)))
                self._set_matrix(act, Mi); act._moving = True
        return translucent

    def _lifted_points(self, om):
        """11.5: the surface points of the objects a lift moves, moved above every slice (for their shadow)."""
        from .surface_styles import object_of_points
        out = []; byk = {}
        for key, comp in om.get("items") or []:
            k = self.ds.id_of(key)
            if k is not None and self.mesh_of(k) is not None:
                byk.setdefault(k, []).append(comp)
        cache = self.__dict__.setdefault("_lift_cache", {})
        for k, comps in byk.items():
            mesh = self.mesh_of(k); ck = (k, tuple(sorted(-1 if c is None else int(c) for c in comps)))
            hit = cache.get(ck)
            if hit is None or hit[0] is not mesh:
                pts = np.asarray(mesh.points, np.float32)
                if not any(c is None for c in comps):
                    pts = pts[np.isin(object_of_points(self.ds, k, pts), [int(c) for c in comps])]
                p = pts.copy(); p[:, 2] = self.shape[0] + 1.0
                hit = cache[ck] = (mesh, p)
            if len(hit[1]):
                out.append(hit[1])
        return out

    def _exploded(self, k, mesh, c, amount):
        """11.5: structure k's surface with every object moved away from c by `amount` × its distance from it (one
        copy per amount; the object of each point found once per surface)."""
        if amount <= 0.0 or mesh is None:
            return mesh
        cache = self.__dict__.setdefault("_ex_cache", {})
        base = cache.get(("ids", k))
        if base is None or base[0] is not mesh:
            from .objects import object_centres
            from .surface_styles import object_of_points
            pts = np.asarray(mesh.points, float); ids = object_of_points(self.ds, k, pts)
            cen = object_centres(self.ds, k); table = np.zeros((int(ids.max(initial=0)) + 1, 3))
            for i, p in cen.items():
                if i < len(table):
                    table[i] = p
            base = (mesh, pts, ids, table, ids > 0); cache.clear(); cache[("ids", k)] = base
        _, pts, ids, table, has = base
        key = (k, id(mesh), tuple(np.round(c, 2)), round(amount, 4))
        hit = cache.get(key)
        if hit is not None:
            return hit
        off = (table[ids] - c) * amount; off[~has] = 0.0
        from vtkmodules.util.numpy_support import numpy_to_vtk
        out = mesh.copy(deep=False); vp = self.vtk.vtkPoints()  # (points of its own: a shallow copy shares them)
        vp.SetData(numpy_to_vtk(np.ascontiguousarray((pts + off).astype(np.asarray(mesh.points).dtype)), deep=True))
        out.SetPoints(vp)
        if len(cache) > 16:
            cache.pop(next(k2 for k2 in cache if k2[0] != "ids"))
        cache[key] = out
        return out

    # ---- PLAN-3.7 10.4: pale inner faces
    CAP_WHITE = 0.6  # how far the inner face's colour goes towards white
    CAP_SOLID = 0.72  # after PLAN-3.7 (10.4.2): a solid face is the structure's colour this much as bright
    CAP_PAINTED = 0.18  # PLAN-looks 8.4: a cross-section's cut face, the structure's colour this far towards white

    def _capped(self, k):
        """Whether a cut that asks for pale or solid faces cuts structure k in this frame."""
        return self._cap_kind(k) is not None

    def _cap_kind(self, k):
        """'solid' when a cut cutting structure k asks for solid faces, else 'pale' when one asks for pale, else None."""
        k = k[0] if isinstance(k, tuple) else k
        key = self.ds.classes[k]["key"]
        kinds = {c.get("cap") for c in self._cuts_now or [] if cutm.applies(c, key)}
        return next((c for c in ("painted", "solid", "pale") if c in kinds), None)

    def _apply_caps(self):
        """Where a cut opens a structure, its inside shows. Our surfaces are wound inwards, so from inside one sees the
        faces VTK calls front faces: a second actor draws only those, in a pale tint of the structure's colour without
        its baked shadows, and the structure's own actor draws only the outside (its front faces culled)."""
        acts = getattr(self, "inner_actors", None)
        if acts is None:
            acts = self.inner_actors = {}
        want = {}
        def solid(a):  # (a see-through structure shows only its near walls: no inside to colour)
            return a.GetVisibility() and a.GetProperty().GetOpacity() >= 0.999
        for k, act in self.actors.items():
            if solid(act) and (self._capped(k) or getattr(act, "_om_cut", False)):
                want[k] = (act, False)
        for (k, cid), act in self.comp_actors.items():
            if act is not None and solid(act) and (self._capped(k) or getattr(act, "_om_cut", False)):
                want[(k, cid)] = (act, True)
        for key, a in acts.items():
            if key not in want:
                a.SetVisibility(False)
        for key, (act, front) in want.items():
            mesh = act.GetMapper().GetInput()  # (what the structure's actor draws now: cut, rest or whole)
            if mesh is None:
                continue
            inner = acts.get(key)
            if inner is None:
                inner = acts[key] = self._add(mesh, front=front); inner.SetPickable(False)
                inner.GetMapper().ScalarVisibilityOff()
            if inner.GetMapper().GetInput() is not mesh:
                inner.GetMapper().SetInputData(mesh)
            if inner.GetMapper().GetClippingPlanes() is not act.GetMapper().GetClippingPlanes():
                inner.GetMapper().SetClippingPlanes(act.GetMapper().GetClippingPlanes())
            pr, ip = act.GetProperty(), inner.GetProperty()
            col = np.array(pr.GetColor())
            if self._cap_kind(key) == "painted" and not getattr(act, "_om_cut", False):  # PLAN-looks 8.4: flat, lighter
                ip.SetColor(*(col + (1.0 - col) * self.CAP_PAINTED)); ip.SetAmbient(1.0); ip.SetDiffuse(0.0)
            elif self._cap_kind(key) == "solid" and not getattr(act, "_om_cut", False):
                # (10.4.2) one flat colour, no shading: through the opening the inside reads as a flat face, and a
                # hollow structure's lumen keeps its own lit wall, so it shows as a ring
                ip.SetColor(*(col * self.CAP_SOLID)); ip.SetAmbient(1.0); ip.SetDiffuse(0.0)
            else:
                ip.SetColor(*(col + (1.0 - col) * self.CAP_WHITE)); ip.SetAmbient(max(0.35, pr.GetAmbient())); ip.SetDiffuse(pr.GetDiffuse())
            ip.SetOpacity(pr.GetOpacity())
            ip.SetSpecular(0.0); ip.SetBackfaceCulling(True); ip.SetFrontfaceCulling(False)
            pr.SetFrontfaceCulling(True)
            self._set_matrix(inner, getattr(act, "_om_M", None))  # (Phase 11: turning with its object)
            inner.SetVisibility(pr.GetOpacity() > 0.002)

    def _rest_cut(self, k, cids):
        """Structure k without the objects cids, cut as the structure is."""
        rest = self._fx_mesh(k, cids, "rest")
        cc = cutm.cpu_cuts(self._cuts_now, self.ds.classes[k]["key"]) if self._cuts_now and rest is not None else []
        return self._cpu_cut((k, "rest"), rest, cc) if cc else rest

    def _moved_cut(self, k, cid, act):
        """The surface of an object that moves on its own: every cut of its structure applied where the object stands
        (also the ones drawn with planes, which stay behind while it moves)."""
        whole = getattr(act, "_whole", None)
        if whole is None:
            whole = act._whole = act._shown_mesh
        sa = self.actors[k]; pc = getattr(sa, "_shared_pc", None) or sa.GetMapper().GetClippingPlanes()
        if act.GetMapper().GetClippingPlanes() is not pc:
            act.GetMapper().SetClippingPlanes(pc)
        cc = [c for c in self._cuts_now or [] if cutm.applies(c, self.ds.classes[k]["key"])]
        return self._cpu_cut((k, cid, "moved"), whole, cc) if cc else whole

    def _cut_object(self, k, cid, act):
        """10.3: an object in focus (an actor of its own) is cut like its structure: processor cuts on its surface, and
        its structure's planes (boxes merged with the clip box)."""
        whole = getattr(act, "_whole", None)
        if whole is None:  # (a new actor: objects get new actors when their surface is made again)
            whole = act._whole = act._shown_mesh
        cc = cutm.cpu_cuts(self._cuts_now, self.ds.classes[k]["key"]) if self._cuts_now else []
        m = self._cpu_cut((k, cid), whole, cc) if cc else whole
        if m is not act._shown_mesh:
            act.mapper.SetInputData(m); act._shown_mesh = m; act._ao_key = None
        sa = self.actors.get(k)
        if sa is not None and act.GetMapper().GetClippingPlanes() is not sa.GetMapper().GetClippingPlanes():
            act.GetMapper().SetClippingPlanes(sa.GetMapper().GetClippingPlanes())

    def _clip_through(self, mesh, fn, keep_in):
        """mesh without what the implicit function fn takes away (keep_in: its negative side stays). VTK cuts only the
        triangles the cut goes through; the others are kept or dropped whole (2026-12-24: 6 million triangles went through
        VTK's filter for each new place of a cut: 1.5 s, now 0.25 s)."""
        vtk, pv = self.vtk, self.pv

        def clip(m):
            f = vtk.vtkClipPolyData(); f.SetValue(0.0); f.SetInsideOut(keep_in); f.SetClipFunction(fn); f.SetInputData(m); f.Update()
            return pv.wrap(f.GetOutput())
        if mesh.n_cells < 20000 or not mesh.is_all_triangles or len(mesh.cell_data):
            return clip(mesh)
        from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
        pts = np.ascontiguousarray(mesh.points, np.float64); given = numpy_to_vtk(pts)  # (kept while VTK reads them)
        val = vtk.vtkDoubleArray(); val.SetNumberOfTuples(len(pts)); fn.FunctionValue(given, val)  # (it does not make room itself)
        v = vtk_to_numpy(val).copy(); v = -v if keep_in else v
        tri = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]; s = np.sign(v).astype(np.int8)[tri]
        whole = (s > 0).all(1); through = ~whole & ~(s < 0).all(1)

        def part(rows):  # (these triangles with only their own points)
            t = tri[rows]; used = np.zeros(mesh.n_points, bool); used[t.ravel()] = True; new = np.cumsum(used) - 1
            m = pv.PolyData(np.asarray(mesh.points)[used], np.column_stack([np.full(len(t), 3), new[t]]).ravel())
            for name in mesh.point_data.keys():
                m.point_data[name] = np.asarray(mesh.point_data[name])[used]
            return _smooth(m)
        if not through.any():
            return part(whole) if whole.any() else pv.PolyData()
        cut = clip(part(through))
        if not whole.any() or not cut.n_cells:
            return cut if not whole.any() else part(whole)
        a = part(whole); fa = np.asarray(a.faces); fb = np.asarray(cut.faces)
        if not cut.is_all_triangles:
            return clip(mesh)
        fb = fb.reshape(-1, 4).copy(); fb[:, 1:] += a.n_points
        out = pv.PolyData(np.vstack([a.points, cut.points]), np.concatenate([fa, fb.ravel()]))
        for name in a.point_data.keys():
            if name in cut.point_data:
                out.point_data[name] = np.concatenate([np.asarray(a.point_data[name]), np.asarray(cut.point_data[name])])
        return _smooth(out)

    def _cpu_cut(self, k, mesh, cc):
        """Structure k's surface with the processor cuts cc applied (no caps yet: 10.4); kept per surface and cut."""
        key = (k, id(mesh), cutm.cpu_key(cc, self.shape))
        hit = self._cpu_cut_cache.get(key)
        if hit is not None and hit[0] is mesh:
            return hit[1]
        vtk = self.vtk; out = mesh
        for c in cc:
            keep_in = c.get("keep", "inside") == "inside"
            if c["shape"] == "box" and cutm.box_turn(c) is not None:  # 2026-12-13: a tilted box, in its own frame
                m, R, bd = cutm.box_frame(c, self.shape); fn = vtk.vtkBox(); fn.SetBounds(*[v for lo_hi in bd for v in lo_hi])
                M = np.eye(4); M[:3, :3] = R.T; M[:3, 3] = -R.T @ m  # world -> the box's frame (its middle at 0)
                t = vtk.vtkTransform(); t.SetMatrix([float(v) for v in M.ravel()]); fn.SetTransform(t)
            elif c["shape"] == "box":  # (a box that keeps its inside is drawn with planes)
                fn = vtk.vtkBox(); fn.SetBounds(*[v for lo_hi in cutm.box_faces(c, self.shape) for v in lo_hi])
            elif c["shape"] == "plane":  # keeps the side the normal points to (inside); outside: the other side
                fn = vtk.vtkPlane(); fn.SetOrigin(*cutm.point_of(c, self.shape)); fn.SetNormal(*(-cutm.normal_of(c)))
            else:
                p = cutm.point_of(c, self.shape); fn = vtk.vtkImplicitBoolean()
                if c["shape"] == "slab":
                    nrm = cutm.normal_of(c); w = float(c.get("width", 10.0)) / 2.0
                    faces = [(p + w * nrm, nrm), (p - w * nrm, -nrm)]; fn.SetOperationTypeToIntersection()
                else:  # wedge
                    p, n1, n2 = cutm.wedge_planes(c, self.shape); faces = [(p, n1), (p, n2)]
                    (fn.SetOperationTypeToIntersection if float(c.get("angle", 90.0)) <= 180.0 else fn.SetOperationTypeToUnion)()
                for o, nrm in faces:
                    pl = vtk.vtkPlane(); pl.SetOrigin(*o); pl.SetNormal(*nrm); fn.AddFunction(pl)
            wr = cutm.within_range(c, self.shape)
            if wr is not None:  # 10.3: only inside a box of its own: what goes is (the shape or the rest of it) and the box
                box = vtk.vtkBox(); (x0, x1), (y0, y1), (z0, z1) = wr; box.SetBounds(x0, x1, y0, y1, z0, z1)
                g = vtk.vtkImplicitBoolean()
                if keep_in:  # the box without the shape goes
                    g.SetOperationTypeToDifference(); g.AddFunction(box); g.AddFunction(fn)
                else:  # the shape inside the box goes
                    g.SetOperationTypeToIntersection(); g.AddFunction(fn); g.AddFunction(box)
                fn, keep_in = g, False
            # the function is negative inside the cut's shape; clip keeps the positive side unless InsideOut
            out = self._clip_through(out, fn, keep_in)
        cache = self._cpu_cut_cache; cache[key] = (mesh, out, out.actual_memory_size / 1024.0)
        total = sum(v[2] for v in cache.values())  # MB: a moving cut makes new surfaces in every frame
        for old in list(cache):
            if (total <= CUTS_MB and len(cache) <= 32) or old == key:
                break
            if any(q != old and q[0] == old[0] for q in cache):  # (the newest one of each surface stays)
                total -= cache.pop(old)[2]
        return out

    def _silhouette(self, k, mesh):
        """Outline actor of a cartoon structure: drawn where the surface turns away from the camera, with the same
        clipping planes as the structure, so cut-away parts have no outline."""
        a = self.sil_actors.get(k)
        if a is not None and getattr(a, "_mesh", None) is mesh:
            return a
        if a is not None:
            self.pl.renderer.RemoveActor(a)
        vtk = self.vtk
        src = mesh  # outlines are found on the CPU every frame: large surfaces use a thinned-out copy (measured in 3.4)
        if mesh.n_cells > 200_000:
            src = mesh.decimate(1.0 - 200_000 / mesh.n_cells)
        f = vtk.vtkPolyDataSilhouette(); f.SetInputData(src); f.SetCamera(self.pl.renderer.GetActiveCamera())
        f.SetDirectionToCameraOrigin(); f.BorderEdgesOn(); f.SetFeatureAngle(60)
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(f.GetOutputPort()); m.ScalarVisibilityOff()
        m.SetResolveCoincidentTopologyToPolygonOffset(); m.SetRelativeCoincidentTopologyLineOffsetParameters(-2.0, -2.0)
        m.AddClippingPlane(self.plane)
        for p in self.cplanes:
            m.AddClippingPlane(p)
        a = vtk.vtkActor(); a.SetMapper(m); a.PickableOff(); a._mesh = mesh; a._filter = f
        self.pl.renderer.AddActor(a); self.sil_actors[k] = a
        own = self.actors.get(k) if not isinstance(k, tuple) else None
        if own is not None and getattr(own, "_shared_pc", None) is not None:  # PLAN-3.7 10.1: its structure's own cuts
            m.SetClippingPlanes(own.GetMapper().GetClippingPlanes())
        return a

    def _visible_points(self):
        """[(structure id, surface drawn, its matrix (16 numbers) or None, the bounds its straight cuts keep or None)] of
        what casts a shadow on the slice or the floor: as drawn now, without what is cut away, peeled or moved off."""
        out = []; cs = self._cuts_now or []
        whole = [(kk, act, act._shown_mesh if getattr(act, "_rest", False) else self.mesh_of(kk)) for kk, act in self.actors.items()]
        own = [(kk, act, act._shown_mesh) for (kk, _), act in self.comp_actors.items()  # (their structure is drawn without them)
               if act is not None and kk in self.actors and getattr(self.actors[kk], "_rest", False)]
        for kk, act, mesh in whole + own:
            if act.GetVisibility() and act.GetProperty().GetOpacity() > 0.02 and mesh is not None:
                M = getattr(act, "_om_M", None); b = cutm.gpu_bounds(cs, self.ds.classes[kk]["key"], self.shape) if cs and M is None else None
                out.append((kk, mesh, None if M is None else tuple(np.round(np.asarray(M, float).ravel(), 3)), None if b is None else tuple(b)))
        return out

    @staticmethod
    def _shadow_points(vis):
        """The points of _visible_points where they are drawn."""
        out = []
        for _, mesh, M, b in vis:
            p = np.asarray(mesh.points)
            if M is not None:
                M = np.asarray(M, np.float32).reshape(4, 4); p = p @ M[:3, :3].T + M[:3, 3]
            if b is not None:
                p = p[np.all((p >= np.array(b[0::2]) - 0.5) & (p <= np.array(b[1::2]) + 0.5), axis=1)]
            out.append(p)
        return out

    def _apply_slice_texture(self, s, spec, lk, show_slice, cb):
        """The grey slice, darkened where structures above it cast their shadow (slice shadows)."""
        if self._slice_grey is None:
            return
        sh = lk["shadows"]["slice"]; L = lk["lighting"]
        cut = s.get("cut") or ("above" if s["reveal"] else "none")
        on = bool(sh.get("on")) and float(sh.get("strength", 0)) > 0 and show_slice and cut != "none"
        key = ("off", self._slice_key)
        if on:
            from .look import camera_direction, direction, to_world
            if L.get("follow_camera"):
                cam = self.pl.camera
                v = to_world(camera_direction(float(L["azimuth"]), float(L["elevation"])), cam.position, cam.focal_point, cam.up)
            else:
                v = direction(float(L["azimuth"]), float(L["elevation"]))
            vis = self._visible_points()
            key = (int(s["k"]), tuple(np.round(v, 3)), tuple((kk, id(m), M, b) for kk, m, M, b in vis), round(float(sh["strength"]), 3),
                   round(float(sh["softness"]), 2), cb, self._slice_key)
        crop = self._crop_now if self._crop_now is not None and self._crop_now.get("outside") in ("dim", "blur") else None
        bg = spec.get("style", {}).get("bg", "#000000")
        key = (key, json.dumps(crop, sort_keys=True) if crop else None, bg if crop else None)  # (10.5)
        from .objects import moves_in  # 11.5: a lift's own soft shadow (the newest one's, when several are held up)
        om = next((o for o in reversed(moves_in(s)) if float(o.get("shadow") or 0.0) > 0), {})
        lifted = float(om.get("shadow") or 0.0) if show_slice and not on else 0.0
        if lifted > 0.0:
            key = (key, "lift", json.dumps(om.get("items")), round(lifted, 3), int(s["k"]))
        if key == self._shadow_key and (not on or all(a is b for a, b in zip(getattr(self, "_shadow_src", []), [w[1] for w in vis]))):
            return
        g = self._slice_grey
        if on:
            from .look import shadow_mask
            m = shadow_mask(self._shadow_points(vis), int(s["k"]), v, self.shape, float(sh["softness"]), clip=cb)
            if m is not None:
                g = (g.astype(np.float32) * (1.0 - float(sh["strength"]) * m)).astype(np.uint8)
        if lifted > 0.0:
            from .look import shadow_mask
            pts = self._lifted_points(om)
            m = shadow_mask(pts, int(s["k"]), (0.0, 0.0, 1.0), self.shape, 8.0) if pts else None
            if m is not None:
                g = (g.astype(np.float32) * (1.0 - 0.45 * lifted * m)).astype(np.uint8)
        if crop is not None:
            g = crop_outside(g, crop, hex2rgb(bg))
        self.img.point_data["I"] = g.ravel(); self._shadow_key = key; self._shadow_src = [w[1] for w in vis] if on else []

    def annotate(self, fr_img, s, spec, size, show_slice, transparent=False):
        """Draw the overlay items (legend, slice number, scale bar, title, caption) on a rendered frame.
        Their boxes are kept in self.last_rects (pixels) for the preview, which lets the user drag them."""
        from PIL import Image
        from . import overlays as ov
        ds, style = self.ds, spec.get("style", {}); W, H = size; k = int(s["k"])
        items = ov.items_for(spec, s); pid = s.get("part")  # (5.2: with the part's own places)

        def shown(name, base):
            if s.get("clip_hide"):  # PLAN-3.7 15: a clip has its own labels burnt in
                return False
            if name == self.hide_overlay:  # being dragged in the window: its picture moves over the preview (3.6)
                return False
            c = ov.part_choice(spec, pid, name)
            return items[name]["show"] and base if c == "default" else (c == "show")
        im = Image.fromarray(fr_img).convert("RGBA"); layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        P = ov.Painter(layer, self._font, size, hex2rgb(style.get("bg", "#000000")), ref_h=self.text_ref_h)
        sl = items["slice_label"]; nz = self.shape[0]
        fmt = str(sl.get("format") or "slice {k}/{n}")
        if s.get("ax") in ("x", "y"):  # PLAN-3.7 10.2: numbers along the section's own axis ("x 120/708")
            k = int(s["ak"]); nz = self.shape[2 - "xyz".index(s["ax"])]
            fmt = fmt.replace("slice", s["ax"]) if "slice" in fmt else f"{s['ax']} " + fmt
        elif s.get("ax") == "any" and s.get("an") is not None:  # 10.2.5: planes along its own direction ("plane 40/310")
            from .parts import plane_range
            lo, hi = plane_range(np.asarray(s["an"], float), self.shape)
            k = int(round(float(s["ak"]) - lo)); nz = int(round(hi - lo)) + 1
            fmt = fmt.replace("slice", "plane") if "slice" in fmt else "plane " + fmt
        txt = fmt.replace("{k}", str(k + 1)).replace("{n}", str(nz))
        vox = ov.voxel_size(spec, ds)
        if sl.get("show_depth") and vox:
            txt += f" \u00b7 {k * vox / 10.0:.0f} nm"
        base_slice = show_slice and s["slice"] > 0.5
        P.text_item("slice_label", sl, txt, lambda px: (round(px * 1.5), round(px * 1.1)),
                    shown("slice_label", base_slice) and ds.tomo is not None)
        P.text_item("title", items["title"], str(style.get("title") or ""), lambda px: (round(px * 1.5), H - round(px * 2.4)),
                    shown("title", True), runs=style.get("title_runs"))  # (13.2: styled words)
        e, tgt, mode = float(s["e"]), s["target"], s["others"]
        focused = {k for k, _ in self._focus_items(tgt)}
        keep = mode == "keep" if not isinstance(mode, dict) else others_of(mode) == ("keep", 1.0)
        from .surface_styles import ramp_colour  # PLAN-3.7 12
        cks = getattr(self, "_cb_keys", {})

        def legend_colour(kk):
            ck = cks.get(ds.classes[kk]["key"])
            if ck is not None:  # (25 Dec 2026: coloured by a measurement: a piece of its ramp, not a colour nothing has)
                return ["#%02x%02x%02x" % tuple(int(round(255 * v)) for v in ramp_colour(ck["cb"], t)) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
            c = getattr(self, "_legend_col", {}).get(kk)
            return "#%02x%02x%02x" % tuple(int(round(255 * v)) for v in c) if c is not None else \
                class_spec(spec, ds, kk).get("color", ds.classes[kk]["color"])
        from .storyboard import swap_of
        ghost = swap_of(self._part(spec, s.get("part")) or {}) or {}  # 2026-12-15: a ghosted segmentation stays listed
        ghost = set(ghost["out"]) if ghost.get("style") == "ghost" else set()
        pvis = {k: v for k, v in (s.get("vis") or {}).items() if k not in (s.get("near") or ()) and k not in ghost}  # hidden in this part (3.6)
        # (3.13: not the structures faded only because the camera passes them in a fly-through)

        def leaves(kk):  # in a close-up, the rows of the structures that are greyed or hidden
            hid = isinstance(mode, dict) and (mode.get("each") or {}).get(ds.classes[kk]["key"]) == "hide"
            stays = isinstance(mode, dict) and ds.classes[kk]["key"] in (mode.get("stay") or ())
            return hid or bool(focused and not keep and kk not in focused and not stays), hid
        if items["legend"].get("fixed"):  # 3.6: every row keeps its place; leaving rows fade (to faint, or out if hidden)
            q = min(1.0, max(0.0, (e - 0.25) / 0.5)); q = q * q * (3 - 2 * q)
            close = items["legend"].get("empty_rows") == "close"  # 3.7 1.3 (R16): hidden rows give up their place
            rows, row_keys = [], []
            for kk in ov.legend_order(spec, ds, self.actors):  # 5.1 / 5.2: the structures' order, or the legend's own
                if not class_spec(spec, ds, kk).get("show", True):
                    continue
                go, hid = leaves(kk)
                hidden = hid or others_of(mode)[1] <= 0.0
                a = 1.0 - q * (1.0 if hidden else 0.7) if go else 1.0
                there = 1.0 - pvis.get(ds.classes[kk]["key"], 0.0)
                row = (class_spec(spec, ds, kk).get("name", ds.classes[kk]["name"]), legend_colour(kk), a * there)
                if close:  # a leaving row fades first, then its place closes (2026-12-24: the row sliding up lay on top of
                    h = there * ((1.0 - q) if go and hidden else 1.0)  # it); faint rows of greyed structures keep theirs
                    row = row[:2] + ((1.0 if hidden or not go else a) * max(0.0, 2.0 * h - 1.0), min(1.0, 2.0 * h))
                rows.append(row); row_keys.append(kk)
        else:
            row_keys = [kk for kk in ov.legend_order(spec, ds, self.actors) if class_spec(spec, ds, kk).get("show", True)
                        and pvis.get(ds.classes[kk]["key"], 0.0) <= 0.5
                        and not (e > 0.5 and leaves(kk)[0])]
            rows = [(class_spec(spec, ds, kk).get("name", ds.classes[kk]["name"]), legend_colour(kk)) for kk in row_keys]
        rows, row_keys = self._fill_legend(spec, rows, row_keys, with_keys=True)  # PLAN-looks 10.7: a named fill's row
        rows = self._model_legend(spec, rows, row_keys)  # 2026-12-15: a model's chains, each on a row of its own
        P.name_runs = {class_spec(spec, ds, kk).get("name", ds.classes[kk]["name"]): class_spec(spec, ds, kk).get("name_runs")
                       for kk in self.actors if class_spec(spec, ds, kk).get("name_runs")}  # 13.2: styled names
        P.legend(items["legend"], rows, shown("legend", bool(s["reveal"])))
        self._scale_bar(P, items["scale_bar"], s, spec, size, vox, shown("scale_bar", True))
        P.caption(items["caption"], s["caption"] or "", shown("caption", True), float(s.get("cap_a", 1.0)),
                  runs=(self._part(spec, pid) or {}).get("caption_runs"))  # 13.2
        ax_item = items["axes"]
        in_window = self._preview_draw or self.text_ref_h is not None  # the preview, also while it plays (text_ref_h is set then)
        if shown("axes", True) and (in_window or ax_item.get("in_movie")):  # orientation marker (3.6)
            from .camera import frame_axes
            _, dvec, up, right = frame_axes(self._framer(spec, size), s["pose"])
            P.axes(ax_item, {a: (float(e @ right), float(e @ up), float(-(e @ dvec))) for a, e in
                             (("x", np.array([1.0, 0, 0])), ("y", np.array([0, 1.0, 0])), ("z", np.array([0, 0, 1.0])))}, True)
        else:
            P.axes(ax_item, {}, False)
        # the colour key, in the legend's order; a structure hidden in this part takes its bar along (25 Dec 2026)
        order, there = [], {}
        for kk in ov.legend_order(spec, ds, self.actors):
            key = ds.classes[kk]["key"]; go, hid = leaves(kk); gone = go and (hid or others_of(mode)[1] <= 0.0)
            there[key] = (1.0 - pvis.get(key, 0.0)) * (1.0 - min(1.0, e) if gone else 1.0); order.append(key)
        P.colour_key(items["colour_key"], [(cks[k]["title"], cks[k]["lo"], cks[k]["hi"], lambda t, cb=cks[k]["cb"]: ramp_colour(cb, t), there[k])
                                           for k in order if k in cks], shown("colour_key", True),
                     below=(P.rects["legend"]["box"][3] if P.rects.get("legend", {}).get("shown") and items["legend"].get("x") is None
                            and items["legend"].get("anchor", "top-right") == "top-right" else None))
        arrows = Image.new("RGBA", im.size, (0, 0, 0, 0)) if self._split is not None else None
        if s.get("ann"):  # arrows and text boxes (3.5), on top of everything
            from .annotations import draw as draw_annotations
            zb = self.scene_depth(); zb = zb[::-1] if zb is not None else None  # rows from the bottom
            if arrows is None:
                draw_annotations(layer, P, self, s, spec, size, zb)
            else:  # separate layer movies (3.6): the 3D picture stays as it is; each layer is kept on its own
                draw_annotations(layer, P, self, s, spec, size, zb, only="labels")
                draw_annotations(arrows, P, self, s, spec, size, zb, only="arrows")
        self.last_rects = P.rects; self.last_layer = layer  # the text and marks alone (a dragged item's picture)
        if arrows is not None:
            from .layers import premul
            return {"base": fr_img if transparent else np.asarray(fr_img)[..., :3], "arrows": premul(arrows), "labels": premul(layer)}
        im = Image.alpha_composite(im, layer)
        return np.asarray(im if transparent else im.convert("RGB"))

    def _scale_bar(self, P, item, s, spec, size, vox, show):
        from . import overlays as ov
        style = spec.get("style", {}); W, H = size
        on_slice = item.get("mode") == "slice"
        if not vox:
            P.scale_bar(item, 0, "", False); return
        if on_slice:
            if self._bar_label is None:
                P.scale_bar(item, 0, "", False); return
            at, L = self._bar_label
            P.scale_bar(item, 0, ov.length_text(L), show, at=at); return
        L = item.get("length_nm")
        typed = L not in (None, "auto"); L = float(L) if typed else s.get("bar_nm")
        fr = Framer(self.shape, W / H, float(style.get("fov", 30)), bool(style.get("ortho", False)))
        if L is None:
            L = ov.auto_length(ov.px_per_voxel(s["pose"], H, fr.fov, fr.ortho) * 10.0 / vox, W)
        px = ov.px_per_voxel(s["pose"], H, fr.fov, fr.ortho) * float(L) * 10.0 / vox
        P.scale_bar(item, px, ov.length_text(L), show and ov.bar_fits(px, W), alpha=1.0 if typed else float(s.get("bar_a", 1.0)))

    def _prepare_slice_bar(self, s, spec, size, show_slice):
        """Before rendering: the on-slice scale bar, when it is used in this frame. Returns (label position, nm) or None."""
        from . import overlays as ov
        if self.bar_actor is not None:
            self.bar_actor.SetVisibility(False)
        item = ov.items_for(spec, s)["scale_bar"]; vox = ov.voxel_size(spec, self.ds)  # (5.2: the part's own size)
        if item.get("mode") != "slice" or not vox or self.ds.tomo is None or not show_slice:
            return None
        c = ov.part_choice(spec, s.get("part"), "scale_bar")
        if not (item["show"] if c == "default" else c == "show"):
            return None
        nz, ny, nx = self.shape; L = item.get("length_nm")
        L = float(L) if L not in (None, "auto") else ov.auto_length(1.0 / (vox / 10.0), nx) or 10.0  # 10-25 % of the slice width
        return self._slice_bar(item, s, spec, size, L * 10.0 / vox), L

    def _slice_bar(self, item, s, spec, size, L_vox):
        """A flat bar lying on the slice (exact in every view), near the slice corner closest to the item's anchor.
        Returns the screen position (pixels) for its label."""
        pv = self.pv; W, H = size; k = float(s["k"]); nz, ny, nx = self.shape
        cb = clip_box(spec, self.shape)
        (x0, y0, _), (x1, y1, _) = cb if cb else ((0, 0, 0), (nx - 1, ny - 1, nz - 1))
        corners = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
        ren = self.pl.renderer; ax = float(item.get("x") if item.get("x") is not None else 0.97) * W
        ay = float(item.get("y") if item.get("y") is not None else 0.95) * H

        def screen(x, y, z):
            ren.SetWorldPoint(x, y, z, 1.0); ren.WorldToDisplay(); dx, dy, _ = ren.GetDisplayPoint()
            return dx, H - dy
        cx, cy = min(corners, key=lambda c: sum((a - b) ** 2 for a, b in zip(screen(c[0], c[1], k), (ax, ay))))
        m = 0.04 * max(x1 - x0, y1 - y0); th = max(1.0, 0.012 * max(x1 - x0, y1 - y0)) * float(item.get("thickness", 1.0))
        sx, sy = (1 if cx == x0 else -1), (1 if cy == y0 else -1)
        bx0 = cx + sx * m; bx1 = bx0 + sx * L_vox; by = cy + sy * m
        box = pv.Box(bounds=(min(bx0, bx1), max(bx0, bx1), min(by, by + sy * th), max(by, by + sy * th), k + 0.2, k + 0.6))
        col = (1, 1, 1) if item.get("color", "auto") == "auto" and sum(hex2rgb(spec.get("style", {}).get("bg", "#000000"))) < 1.5 else \
            (0, 0, 0) if item.get("color", "auto") == "auto" else hex2rgb(item["color"])
        if self.bar_actor is None:
            self.bar_actor = self.pl.add_mesh(box, color=col, lighting=False, pickable=False, render=False)
        else:
            self.bar_actor.mapper.SetInputData(box); self.bar_actor.GetProperty().SetColor(*col)
        self.bar_actor.SetVisibility(True)
        return screen((bx0 + bx1) / 2, by + sy * th * 2, k)

    def update_class(self, k):
        """Swap in the new surface of one structure (after a threshold change)."""
        a = self.actors.pop(k, None); self._shown.pop(k, None)
        if a is not None:
            self.pl.remove_actor(a, render=False)
        for key in [key for key in self.comp_actors if key[0] == k]:
            c = self.comp_actors.pop(key)
            if c is not None:
                self.pl.remove_actor(c, render=False)
        sil = self.sil_actors.pop(k, None)
        if sil is not None:
            self.pl.renderer.RemoveActor(sil)
        self._dots.pop(k, None)
        for key in [key for key in self.glow_actors if key[0] == k]:
            self.pl.renderer.RemoveActor(self.glow_actors.pop(key))
        for key in [key for key in self.sil_actors if isinstance(key, tuple) and key[1] == k]:
            self.pl.renderer.RemoveActor(self.sil_actors.pop(key))
        self._fx_meshes.drop(lambda key: key[0] != k)
        self._cut_cache = {key: v for key, v in self._cut_cache.items() if key[0] != k}
        if k in self.ds.meshes:
            self.actors[k] = self._add(self.ds.meshes[k]); self._shown[k] = self.ds.meshes[k]

    def close(self):
        try:
            self.pl.close()
        except Exception:
            pass
