"""PLAN-3.7 3.2 (R41): long jobs in the background. Loading can be cancelled (nothing changes); while surfaces are
made the window keeps answering; a newer flat-sheet request replaces an older one still being made."""
import argparse
import sys
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore")

from tomoreveal import flat_process as fp  # noqa: E402
from tomoreveal.volumes import FLAT, SURFACES  # noqa: E402


@pytest.fixture
def app_win(tmp_path, needs_3d, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    from tomoreveal.gui import build_gui
    app, w = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    yield app, w, errs
    w.close(); sys.excepthook = old


def load(app, w, paths):
    loop = QtCore.QEventLoop(); w.load(paths=paths); w.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(30):
        app.processEvents()


def test_cancel_loading_changes_nothing(app_win, demo):
    app, w, errs = app_win
    loop = QtCore.QEventLoop(); w.load(paths=[demo["tomogram"], demo["labels"]]); w.worker.finished.connect(loop.quit)
    w.cancel_job(); loop.exec()
    for _ in range(30):
        app.processEvents()
    assert "Cancelled" in w.msg_lbl.text() and not w.busy
    assert not w.st.seg_sources and w.st.ds.tomo is None  # nothing was added
    load(app, w, [demo["tomogram"], demo["labels"]])  # and it works afterwards
    assert w.st.can_show and w.info["structures"]
    assert not errs, errs


class Gaps:
    """The longest time the event loop could not run a 10 ms timer."""

    def __init__(self):
        self.last = time.perf_counter(); self.worst = 0.0
        self.t = QtCore.QTimer(); self.t.setInterval(10); self.t.timeout.connect(self.tick); self.t.start()

    def tick(self):
        now = time.perf_counter(); self.worst = max(self.worst, now - self.last); self.last = now


def run_until_idle(app, w, seconds=120):
    t0 = time.time()
    while time.time() - t0 < seconds:
        app.processEvents(QtCore.QEventLoop.AllEvents, 5)
        if w.param_timer.isActive():
            continue
        if not (w._surf_worker is not None and w._surf_worker.isRunning()):
            break
        QtCore.QThread.msleep(2)
    for _ in range(20):
        app.processEvents()


def choose(w, name, level):
    c = next(c for c in w.info["structures"] if c["name"] == name); key = c["key"]
    w._test_box = w._struct_details(c, w.spec["classes"][key])
    so = w._soften_cb[key]; i = next(j for j, (_, v) in enumerate(SURFACES) if v == level)
    so.setCurrentIndex(i); so.activated.emit(i)
    return key


def test_window_answers_while_surfaces_are_made(app_win, demo):
    app, w, errs = app_win
    load(app, w, [demo["tomogram"], demo["labels"]])
    w.st.ren.draw = lambda *a, **k: __import__("numpy").zeros((10, 10, 3), "uint8")  # only the building is measured here
    g = Gaps()
    choose(w, "vesicles", 3); choose(w, "membrane", FLAT)
    w.param_timer.stop(); g.last = time.perf_counter(); g.worst = 0.0; w.apply_params()
    run_until_idle(app, w)
    assert w.st.ds.param(w.st.ds.id_of(next(c["key"] for c in w.info["structures"] if c["name"] == "membrane")), "soften") == FLAT
    print("longest freeze while making surfaces", round(g.worst, 3))
    assert g.worst < 0.2, g.worst
    assert not errs, errs


def test_newer_flat_request_replaces_the_older(app_win, demo, monkeypatch):
    app, w, errs = app_win
    load(app, w, [demo["tomogram"], demo["labels"]])
    real = fp.FlatHelper.make
    monkeypatch.setattr(fp.FlatHelper, "make", lambda self, *a, **k: real(self, *a, **dict(k, sleep=30 if k.get("flat", a[3] if len(a) > 3 else None) is None or True else 0)))
    key = choose(w, "membrane", FLAT); w.param_timer.stop(); w.apply_params()
    t0 = time.time()
    while not getattr(w, "_flat_busy", {}).get(key) and time.time() - t0 < 30:
        app.processEvents(); QtCore.QThread.msleep(10)
    monkeypatch.setattr(fp.FlatHelper, "make", real)  # the newer one is quick
    w._param_changed(key, "flat", {"gaps": 1}); w.param_timer.stop(); w.apply_params()  # a newer request
    assert w.flat_stop.reason(key) == "newer" and w.flat_stop.keeps_choice(key)
    run_until_idle(app, w)
    w.param_timer.stop(); w.apply_params(); run_until_idle(app, w)
    k = w.st.ds.id_of(key)
    assert time.time() - t0 < 25  # the old one did not run its 30 s
    assert w.st.ds.param(k, "soften") == FLAT and w.st.ds.param(k, "flat")[0] == 1
    assert w.spec["classes"][key]["soften"] == FLAT  # not put back: it was replaced, not cancelled
    assert not errs, errs
