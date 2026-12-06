"""Timed jobs on the demo data (PLAN-3.7, Phase 0.2 step 7, R35). Run before each release and compare:

    asv run --python=same --quick          # or: asv run --environment existing:python
    asv compare <before> <after>

Development tool only (asv is not an app dependency). Surfaces are made without the disk cache, so every run builds them.
"""
import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PREVIEW = (960, 540)   # the preview's usual size
MOVIE = (640, 360)     # small, so software rendering finishes in a reasonable time


def _demo():
    import tomoreveal as tr
    folder = os.path.join(tempfile.gettempdir(), "tomoreveal-bench-demo")
    if not os.path.exists(os.path.join(folder, "demo_labels.mrc")):
        tr.make_demo(folder)
    return {"tomogram": os.path.join(folder, "demo_tomogram.mrc"), "labels": os.path.join(folder, "demo_labels.mrc")}


def _no_disk_cache():
    from tomoreveal import surface_cache
    d = tempfile.mkdtemp(prefix="tomoreveal-bench-surfaces-")
    surface_cache.folder = lambda: d


def _software():
    from tomoreveal.render import software_rendering_available
    if software_rendering_available():
        os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = "vtkOSOpenGLRenderWindow"


def _studio(renderer=True):
    import tomoreveal as tr
    _no_disk_cache(); _software(); d = _demo()
    st = tr.Studio(headless=True)
    st.load([d["tomogram"], d["labels"]], log=lambda *a: None, make_renderer=renderer)
    return st


class Load:
    """Read the tomogram and labels and build every surface (what opening the demo costs)."""
    timeout = 600
    number = 1
    repeat = 3

    def setup(self):
        _demo()

    def time_load_with_surfaces(self):
        _studio(renderer=False)

    def peakmem_load_with_surfaces(self):
        _studio(renderer=False)


class Surfaces:
    """Surfaces of every structure again, after the data is in memory."""
    timeout = 600
    number = 1
    repeat = 3

    def setup(self):
        self.st = _studio(renderer=False)

    def time_build_surfaces(self):
        _no_disk_cache()   # an empty folder: loading in setup saved every surface to the one before
        ds = self.st.ds; ds.meshes.clear(); ds._mesh_cache.clear(); hits = getattr(ds, "disk_hits", 0)
        ds.build_meshes(log=lambda *a: None)
        assert getattr(ds, "disk_hits", 0) == hits, "a surface came from the disk cache"


class FlatSheet:
    """The demo membrane as a flat sheet (R19)."""
    timeout = 900
    number = 1
    repeat = 3

    def setup(self):
        from tomoreveal.volumes import FLAT
        self.st = _studio(renderer=False); ds = self.st.ds
        self.k = ds.id_of(ds.key_of(1)); self.want = dict(soften=FLAT, flat=(3, 3.0, None))

    def time_flat_sheet(self):
        ds = self.st.ds; ds._mesh_cache.pop(ds._cache_key(self.k, params=self.want), None)
        ds.make_surface(self.k, params=self.want)


class PreviewFrame:
    """One preview frame of the overview in each look."""
    timeout = 600
    params = ["classic", "soft", "glass"]
    param_names = ["look"]

    def setup(self, look):
        import tomoreveal as tr
        from tomoreveal import look as lk
        self.st = _studio()
        self.spec = tr.default_spec(self.st.ds); lk.apply_look(self.spec, look)
        frames, _ = tr.build_timeline(self.spec, self.st.ds)
        self.frame = [f for f in frames if f["type"] == "overview"][0]
        self.st.ren.draw(self.frame, self.spec, PREVIEW, aa=False)   # warm up: shadows, caches

    def time_preview_frame(self, look):
        self.st.ren.draw(self.frame, self.spec, PREVIEW, aa=False)


class Movie:
    """A 60-frame movie (2 s at 30 frames a second), drawn and encoded."""
    timeout = 1200
    number = 1
    repeat = 2

    def setup(self):
        import tomoreveal as tr
        self.st = _studio()
        spec = tr.default_spec(self.st.ds)
        spec["shots"] = [s for s in spec["shots"] if s["type"] == "overview"][:1]
        spec["shots"][0]["seconds"] = 2
        spec["output"].update(size=list(MOVIE), fps=30)
        self.spec = spec; self.out = tempfile.mkdtemp(prefix="tomoreveal-bench-movie-")

    def time_movie_60_frames(self):
        from tomoreveal.movie import render_movie
        n, _ = render_movie(self.st.ren, self.spec, os.path.join(self.out, "m.mp4"), poster=False)
        assert n == 60, n
