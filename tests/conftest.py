import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt":
    # Off-screen Qt looks for fonts in a folder of its own, which is empty on Windows: every letter became a box twice as
    # wide, and about 34 good tests of widths failed.
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"))


@pytest.fixture(scope="session")
def demo(tmp_path_factory):
    """A small made-up tomogram and label volume written once per test run."""
    from tomoreveal import make_demo
    return make_demo(str(tmp_path_factory.mktemp("demo")))


@pytest.fixture(scope="session")
def needs_3d():
    """The only place a test may skip for lack of 3D: draw one sphere with plain pyvista, using the same kind of
    window that Renderer(headless=True) would ask for. Errors in TomoReveal itself never reach this probe."""
    from tomoreveal.render import software_rendering_available
    try:
        if software_rendering_available():
            os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = "vtkOSOpenGLRenderWindow"
        import pyvista as pv
        pl = pv.Plotter(off_screen=True, window_size=[64, 64])
        pl.add_mesh(pv.Sphere()); pl.screenshot(); pl.close()
    except Exception as exc:  # no OpenGL / OSMesa on this machine
        pytest.skip(f"3D rendering is not available here: {exc}")


@pytest.fixture(scope="session")
def needs_cuda():
    """The only place a test may skip for lack of an NVIDIA card with CuPy (picture effects on the card, 3.7 4.6)."""
    from tomoreveal import gpu_effects
    if not gpu_effects.check():
        pytest.skip(f"no CUDA card with CuPy here: {gpu_effects.status()[1]}")


def load_demo_studio(demo):
    """The demo data loaded and drawn once. Any error is raised, so a broken load fails the test."""
    import tomoreveal as tr
    st = tr.Studio(headless=True)
    st.load([demo["tomogram"], demo["labels"]], log=lambda *a: None)
    spec = tr.default_spec(st.ds)
    frames, _ = tr.build_timeline(spec, st.ds)
    st.ren.draw(frames[-1], spec, (320, 180))
    return st


@pytest.fixture(scope="session")
def studio(demo, needs_3d):
    return load_demo_studio(demo)


@pytest.fixture(scope="session", autouse=True)
def private_settings(tmp_path_factory):
    """Window settings (theme, folders) go to a temporary place, never to the user's own settings."""
    try:
        from PySide6 import QtCore
    except ImportError:
        return
    # On Windows the native format is the registry, and setPath cannot move it; so tests use INI files instead.
    QtCore.QSettings.setDefaultFormat(QtCore.QSettings.IniFormat)
    QtCore.QSettings.setPath(QtCore.QSettings.IniFormat, QtCore.QSettings.UserScope, str(tmp_path_factory.mktemp("settings")))
    QtCore.QSettings(QtCore.QSettings.IniFormat, QtCore.QSettings.UserScope, "TomoReveal", "TomoReveal").setValue("ui/advanced", True)  # (26 Dec 2026: every option in view; test_levels.py tests Normal)


@pytest.fixture(autouse=True)
def _clean_settings(private_settings):
    """Each test starts with the window's first settings (26 Dec 2026: sections one file had folded were folded in the next,
    whose tests then failed, or not, by the order of the files)."""
    yield
    if "PySide6.QtCore" in __import__("sys").modules:
        from PySide6 import QtCore
        s = QtCore.QSettings(QtCore.QSettings.IniFormat, QtCore.QSettings.UserScope, "TomoReveal", "TomoReveal")
        s.clear(); s.setValue("ui/advanced", True); s.sync()


@pytest.fixture(autouse=True)
def free_closed_windows():
    """Delete the windows a test closed. Qt only hides a closed window: each one kept its menus, docks and timers
    (about 70 top-level widgets), and a theme change or a pumped event loop in a later test went through all of them.
    Over the whole suite the window tests became 3 to 600 times slower (test_theme: 0.3 s alone, 232 s at the end)."""
    yield
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        return
    app = QtWidgets.QApplication.instance()
    if app is None:
        return
    closed = [w for w in app.topLevelWidgets() if isinstance(w, QtWidgets.QMainWindow) and not w.isVisible()]
    for w in closed:
        w.deleteLater()
    if closed:
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()


@pytest.fixture(scope="session", autouse=True)
def no_nvidia_smi():
    """3.7: the window asks nvidia-smi why an NVIDIA card does not draw (a driver updated without a restart). Never in
    the tests, whatever this computer has: its message would replace others. Tests of it set diagnose.NVIDIA_SMI."""
    from tomoreveal import diagnose
    diagnose.NVIDIA_SMI = []


@pytest.fixture(scope="session", autouse=True)
def private_data_dir(tmp_path_factory):
    """Autosaves and logs go to a temporary folder, and the window never waits for an answer in a dialog."""
    os.environ["TOMOREVEAL_DATA_DIR"] = str(tmp_path_factory.mktemp("appdata"))
    try:
        from tomoreveal.gui_project import ProjectManager
    except ImportError:
        return
    ProjectManager.ask_save = lambda self, what: "discard"
    ProjectManager.ask_revert = lambda self: True
    ProjectManager.ask_restore = lambda self, when: "later"
    ProjectManager.ask_changed = lambda self: "replace"  # 2026-12-24
    ProjectManager.ask_relink = lambda self, problems: True
    ProjectManager.ask_smoother_paths = lambda self, n: False
    ProjectManager.ask_flat_size = lambda self, name, need, free, half: "anyway"
    import tomoreveal.gui_movie as gm
    gm.ask_split_change = lambda win, part: "both"  # PLAN-3.7 Phase 7 (tests set their own answer)
    gm.ask_flythrough = lambda win: None  # PLAN-3.7 9.4 (tests set their own answer)
    gm.ask_cut_open = lambda win, structures=None, peel=False: None  # PLAN-3.7 10.3
    gm.exec_menu = lambda menu, pos: None
    gm.ask_group = lambda win, pid: None  # 2026-12-18 (tests set their own answer)
    import tomoreveal.gui_chimerax as gcx
    gcx.ask = lambda win, has, start: None; gcx.launch = lambda exe, path: True  # 2026-12-18 (tests set their own answer)
    import tomoreveal.gui_blender as gbl  # 2026-12-24 (tests set their own answer)
    gbl.ask = lambda win, start, has_slice: None; gbl.ask_file = lambda win, start: None; gbl.launch = lambda exe, path: True
    import tomoreveal.gui_trparts as gt  # PLAN-3.7 15 (tests set their own answers)
    gt.ask_export = lambda win, pid: None
    gt.ask_import = lambda win, data, mapping: None
    gt.ask_file = lambda win: None
    import tomoreveal.gui_still as gs  # File > Save picture (tests set their own answer)
    gs.ask_still = lambda win: None; gs.ask_sheet = lambda win: None
    import tomoreveal.gui_structures as gst
    gst.ask_specks = lambda win, start, note: None
    import tomoreveal.gui_photo as gph  # 2026-12-13: photo mode's settings dialog
    gph.ask_settings = lambda win, cur: None
    import tomoreveal.gui_models as gmo  # 2026-12-16: the order of a model's chains (tests set their own answer)
    gmo.ask_assembly = lambda win, chains, cur, kind: None
    gmo.ask_colour = lambda win, start: None
    import tomoreveal.gui_looks35 as gl35  # PLAN-looks 6: the paper's colour wheel
    gl35.ask_paper = lambda win, current: None
    import tomoreveal.gui_paint as gpaint  # PLAN-looks 8: a colour family's hue
    gpaint.ask_hue = lambda win, hue: None
    from tomoreveal import gui_fills as gfill  # PLAN-looks 10.6 (tests set their own answer)
    gfill.ask_inside = lambda win, choices, start: None
    gfill.ask_colour = lambda win, start: None
