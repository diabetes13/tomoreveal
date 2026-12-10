"""PLAN-3.7 3.1.3 / 3.1.5 in the window: a flat sheet shows its progress with Cancel; Cancel and a failure put Surface
back; the memory question's "half size" makes the sheet from every second voxel."""
import argparse
import sys

import pytest

QtCore = pytest.importorskip("PySide6.QtCore")

from tomoreveal import flat_process as fp  # noqa: E402
from tomoreveal.volumes import FLAT, SURFACES  # noqa: E402


@pytest.fixture
def win(tmp_path, demo, needs_3d, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    from tomoreveal.gui import build_gui
    app, w = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    loop = QtCore.QEventLoop(); w.load(paths=[demo["tomogram"], demo["labels"]]); w.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(30):
        app.processEvents()
    yield app, w, errs
    w.close(); sys.excepthook = old


def choose_flat(app, w, name="membrane"):
    c = next(c for c in w.info["structures"] if c["name"] == name); key = c["key"]
    w._test_box = w._struct_details(c, w.spec["classes"][key])  # kept, as the inspector keeps it
    so = w._soften_cb[key]; i = next(j for j, (_, v) in enumerate(SURFACES) if v == FLAT)
    so.setCurrentIndex(i); so.activated.emit(i)
    w.param_timer.stop(); w.apply_params()
    return key


def wait(app, w, until=None, seconds=120):
    import time
    t0 = time.time()
    while time.time() - t0 < seconds:
        app.processEvents()
        if until is not None and until():
            return True
        if until is None and not (w._surf_worker is not None and w._surf_worker.isRunning()):
            break
        QtCore.QThread.msleep(20)
    for _ in range(30):
        app.processEvents()
    return until is None


def slow_helper(monkeypatch, seconds=30):
    real = fp.FlatHelper.make
    monkeypatch.setattr(fp.FlatHelper, "make", lambda self, *a, **k: real(self, *a, **dict(k, sleep=seconds)))


def test_progress_then_ready(win):
    app, w, errs = win
    key = choose_flat(app, w)
    assert wait(app, w, lambda: bool(getattr(w, "_flat_busy", {}).get(key)))  # progress shows in its settings
    fb = w._flat_box[key]
    assert fb.progress.active and "flat sheet" in fb.progress.text.text().lower()
    wait(app, w)
    assert not fb.progress.active and w.st.ds.param(w.st.ds.id_of(key), "soften") == FLAT
    assert "Flat sheet for membrane ready" in w.msg_lbl.text()
    assert not errs, errs


def test_cancel_puts_surface_back(win, monkeypatch):
    app, w, errs = win
    slow_helper(monkeypatch)
    key = choose_flat(app, w)
    assert wait(app, w, lambda: bool(getattr(w, "_flat_busy", {}).get(key)))
    w._flat_box[key].progress.cancel.click()
    wait(app, w)
    assert w.spec["classes"][key]["soften"] != FLAT and "cancelled" in w.msg_lbl.text()
    assert not errs, errs


def test_failure_message_and_surface_back(win, monkeypatch):
    app, w, errs = win

    def boom(self, *a, **k):
        raise fp.FlatFailed(fp.died_message(fp._watching().get("name"), "memory"))
    monkeypatch.setattr(fp.FlatHelper, "make", boom)
    key = choose_flat(app, w)
    wait(app, w)
    assert 'The flat sheet for "membrane" could not be made: the computer ran out of memory' in w.msg_lbl.text()
    assert w.spec["classes"][key]["soften"] != FLAT  # Surface went back; the window goes on
    assert not errs, errs


def test_memory_question_half_size(win, monkeypatch):
    app, w, errs = win
    asked = []
    monkeypatch.setattr(fp, "too_big", lambda box: (18e9, 12e9))
    monkeypatch.setattr(type(w.project), "ask_flat_size", lambda self, name, need, free, half: (asked.append((name, need, free, half)), "half")[1])
    key = choose_flat(app, w)
    wait(app, w)
    assert asked and asked[0][0] == "membrane" and asked[0][3] < asked[0][1]
    assert w.spec["classes"][key]["flat"]["half"] is True
    k = w.st.ds.id_of(key)
    assert w.st.ds.param(k, "soften") == FLAT and w.st.ds.param(k, "flat")[-1] == "half"
    assert "half size" in w._flat_box[key].widgets[3].text()
    assert not errs, errs


def test_memory_question_cancel(win, monkeypatch):
    app, w, errs = win
    monkeypatch.setattr(fp, "too_big", lambda box: (18e9, 12e9))
    monkeypatch.setattr(type(w.project), "ask_flat_size", lambda self, *a: "cancel")
    key = choose_flat(app, w)
    wait(app, w)
    assert w.spec["classes"][key]["soften"] != FLAT
    assert not errs, errs


def _flat_todo(w, key):
    import copy
    from tomoreveal.gui_render import surfaces_wanted
    w.spec["classes"][key]["soften"] = FLAT; w.spec["classes"][key]["flat"] = {}
    spec = copy.deepcopy(w.spec)  # the movie's own copy
    return spec, [t for t in surfaces_wanted(w, spec) if t[0] == key]


def test_memory_question_during_make_movie(win, monkeypatch):
    """Review note 1: the movie's own copy of the settings follows "half size"; "cancel" stops it with a plain message."""
    from tomoreveal.common import UserError
    from tomoreveal.gui_render import flat_sizes
    app, w, errs = win
    key = next(c["key"] for c in w.info["structures"] if c["name"] == "membrane")
    monkeypatch.setattr(fp, "too_big", lambda box: (18e9, 12e9))
    spec, todo = _flat_todo(w, key); assert todo
    monkeypatch.setattr(type(w.project), "ask_flat_size", lambda self, *a: "half")
    flat_sizes(w, todo, spec)
    assert spec["classes"][key]["flat"]["half"] is True and w.spec["classes"][key]["flat"]["half"] is True
    spec, todo = _flat_todo(w, key)
    monkeypatch.setattr(type(w.project), "ask_flat_size", lambda self, *a: "cancel")
    with pytest.raises(UserError, match="flat sheet for membrane was not made"):
        flat_sizes(w, todo, spec)
    assert not errs, errs


def test_cancel_in_one_structure_stops_only_its_sheet(win):
    app, w, errs = win
    w.flat_stop = fp.FlatStop()
    w.cancel_flat("a#1")
    assert w.flat_stop.stopped("a#1") and not w.flat_stop.stopped("b#1") and not w.flat_stop.keeps_choice("a#1")
    assert not errs, errs


def test_a_cancelled_movie_keeps_the_flat_choice(win, monkeypatch):
    """Review 2026-12-10: cancelling Make movie stops the sheet still being made, but Surface stays Flat sheet."""
    import time
    app, w, errs = win
    real = fp.FlatHelper.make
    monkeypatch.setattr(fp.FlatHelper, "make", lambda self, *a, **k: real(self, *a, **dict(k, sleep=30)))
    key = choose_flat(app, w)
    t0 = time.time()
    while not getattr(w, "_flat_busy", {}).get(key) and time.time() - t0 < 30:
        app.processEvents()
    w.flat_stop.stop(None, "movie")  # as _surfaces does when the movie is cancelled
    wait(app, w)
    assert time.time() - t0 < 25 and w.spec["classes"][key]["soften"] == FLAT
    assert not errs, errs
