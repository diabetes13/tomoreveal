"""How long the window stops answering during the long steps (PLAN-3.7 Phase 0.1 item 2, R41). Not an asv job.

    python benchmarks/window_stalls.py              # demo data, window off-screen
    python benchmarks/window_stalls.py --size 2     # the demo at twice the size along each axis (8 times the voxels)

A timer asks to run every 10 ms on the window's thread; the longest gap between two runs while a step goes on is
how long the window was frozen ("longest freeze"). "Took" is the step's whole time, including work in the background.
Phase 3 and Phase 4 run this again and put the numbers before and after into docs/dev/performance.md.
"""
import argparse
import faulthandler
import os
import signal
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


class Stalls:
    def __init__(self, app):
        from PySide6 import QtCore
        self.app = app; self.last = time.perf_counter(); self.worst = 0.0
        self.t = QtCore.QTimer(); self.t.setInterval(10); self.t.timeout.connect(self._tick); self.t.start()

    def _tick(self):
        now = time.perf_counter(); self.worst = max(self.worst, now - self.last); self.last = now

    def measure(self, name, start, done, limit=900):
        """Run start() on the window's thread, then keep the event loop going until done() is true."""
        self.app.processEvents(); self.last = time.perf_counter(); self.worst = 0.0; t0 = time.perf_counter()
        start()
        self._tick()
        while not done():
            self.app.processEvents()
            time.sleep(0.002)
            if time.perf_counter() - t0 > limit:
                raise TimeoutError(name)
        for _ in range(5):
            self.app.processEvents(); time.sleep(0.01)
        took = time.perf_counter() - t0
        print(f"| {name} | {self.worst:.2f} s | {took:.2f} s |", flush=True)
        return self.worst, took


def bigger_demo(folder, f):
    """The demo tomogram and labels repeated f times along each axis (same look, f**3 the voxels)."""
    import mrcfile
    import numpy as np
    import tomoreveal as tr
    d = tr.make_demo(os.path.join(folder, "small"))
    if f == 1:
        return d
    out = {}
    for name in ("tomogram", "labels"):
        with mrcfile.open(d[name], permissive=True) as m:
            a = np.asarray(m.data); vox = float(m.voxel_size.x)
        big = np.tile(a, (f, f, f))
        p = os.path.join(folder, os.path.basename(d[name]))
        with mrcfile.new(p, overwrite=True) as m:
            m.set_data(big); m.voxel_size = vox
        out[name] = p
    import shutil
    for extra in os.listdir(os.path.dirname(d["labels"])):  # the names and colours of the structures
        if not extra.endswith(".mrc"):
            shutil.copy(os.path.join(os.path.dirname(d["labels"]), extra), folder)
    return out


def main():
    faulthandler.register(signal.SIGUSR1)  # kill -USR1 <pid> prints where every thread is, if a step hangs
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", type=int, default=1, help="repeat the demo this many times along each axis")
    a = ap.parse_args()
    import tomoreveal.surface_cache as sc
    tmp = tempfile.mkdtemp(prefix="tomoreveal-stalls-")
    sc.folder = lambda: os.path.join(tmp, "surfaces")  # every surface is built, none comes from the disk cache
    os.environ["TOMOREVEAL_DATA_DIR"] = os.path.join(tmp, "appdata")  # own autosaves: no "restore?" question waits
    from tomoreveal.gui_project import ProjectManager
    ProjectManager.ask_save = lambda self, what: "discard"
    ProjectManager.ask_restore = lambda self, when: "later"
    from PySide6 import QtCore
    from tomoreveal.gui import build_gui
    from tomoreveal.render import software_rendering_available
    from tomoreveal.volumes import FLAT
    if software_rendering_available():
        os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = "vtkOSOpenGLRenderWindow"
    d = bigger_demo(tmp, a.size)
    app, win = build_gui(argparse.Namespace(files=[], outdir=tmp, headless=True))
    win.resize(1600, 1000); win.show()
    s = Stalls(app)

    def idle():
        wk = win._surf_worker
        return not win.busy and not win.param_timer.isActive() and not (wk is not None and wk.isRunning()) and \
            not (win.worker is not None and win.worker.isRunning())

    print(f"Demo x{a.size} ({'software' if software_rendering_available() else 'graphics card'} rendering)\n")
    print("| Step | Longest freeze | Took |\n|---|---|---|")
    s.measure("Open the tomogram and labels (surfaces made)", lambda: win.load(paths=[d["tomogram"], d["labels"]]),
              lambda: win.worker is not None and not win.worker.isRunning() and not win.busy)
    s.measure("First preview after opening", lambda: win.schedule(0), idle)
    key = {c["name"]: c["key"] for c in win.info["structures"]}
    s.measure("Smoother surface: vesicles to 'more'", lambda: win._param_changed(key["vesicles"], "soften", 2), idle)
    s.measure("Detail: membrane to half", lambda: win._param_changed(key["membrane"], "detail", 2), idle)
    s.measure("Detail: membrane back to full (surface kept)", lambda: win._param_changed(key["membrane"], "detail", None), idle)
    s.measure("Flat sheet: membrane", lambda: win._param_changed(key["membrane"], "soften", FLAT), idle)
    s.measure("Size: half", lambda: win.bin_volume(2), idle)
    s.measure("Size: full again", lambda: win.bin_volume(1), idle)

    def explore_steps():
        (win.show_slices(True) if hasattr(win, "show_slices") else win.tabs.setCurrentIndex(win.TAB_EXPLORE)); app.processEvents()  # 3.7: the Slices view
        for _ in range(10):
            win.explore.step(1); app.processEvents()
    s.measure("Slices (Explore): open, 10 slices on (2D)", explore_steps, idle)

    def explore_3d():
        win.explore.mode_3d.setChecked(True); app.processEvents()
        for _ in range(5):
            win.explore.step(1); app.processEvents()
    s.measure("Slices (Explore): 5 slices on in 3D", explore_3d, idle)
    win.close()


if __name__ == "__main__":
    main()
