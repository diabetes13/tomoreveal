"""PLAN-3.7 4.1 / 4.2 (R36, R37): while something moves, the preview draws a quick rough picture of the newest
request, and the full picture once the mouse pauses. Movies never use rough pictures."""
import argparse
import os
import sys
import time

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import storyboard as sb

SIZE = (320, 180)


@pytest.fixture(scope="module")
def own(demo, needs_3d, tmp_path_factory):
    """A Studio of its own: pixel comparisons need a renderer no other test has drawn with."""
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", str(tmp_path_factory.mktemp("data")))
    st = tr.Studio(headless=True)
    st.load([demo["tomogram"], demo["labels"]], log=lambda *a: None)
    return st


def soft_frame(st, look="soft"):
    spec = tr.default_spec(st.ds); lk.apply_look(spec, look)
    spec["look"]["lighting"] = dict(spec["look"].get("lighting") or {}, preset="soft")
    plan = sb.build_plan(spec, st.ds); ov = next(p for p in spec["shots"] if p["type"] == "overview")
    start, count = sb.main_range(plan, ov["id"])
    return spec, plan.frames[start + count // 2]


def test_rough_picture_leaves_out_the_slow_work_and_the_full_one_is_unchanged(own):
    ren = own.ren; spec, f = soft_frame(own)
    full_a = ren.show(f, spec, SIZE, preview=True)
    assert ren._ssao
    calls = []; real = ren._id_pass
    ren._id_pass = lambda *a, **k: (calls.append(1), real(*a, **k))[1]
    try:
        ren.rough = "same"; rough = ren.show(f, spec, SIZE, preview=True)
        assert not calls and not ren._ssao  # no outline pass, no screen-space shadows
        ren.rough = None; full_b = ren.show(f, spec, SIZE, preview=True)
        assert calls and ren._ssao
    finally:
        del ren._id_pass; ren.rough = None
    assert np.array_equal(full_a, full_b)  # switching back keeps every cache: the same picture
    assert not np.array_equal(full_a, rough)


def test_classic_rough_picture_is_solid_and_same_keeps_glass(own):
    ren = own.ren; spec, f = soft_frame(own, "glass")
    try:
        ren.rough = "same"; ren.show(f, spec, SIZE, preview=True)
        assert ren.peeling  # see-through membranes stay see-through
        ren.rough = "classic"; ren.show(f, spec, SIZE, preview=True)
        assert not ren.peeling
    finally:
        ren.rough = None


def test_a_movie_never_draws_a_rough_picture(own):
    ren = own.ren; spec, f = soft_frame(own)
    plain = ren.draw(f, spec, SIZE)
    try:
        ren.rough = "classic"; again = ren.draw(f, spec, SIZE)  # preview=False: a movie frame
    finally:
        ren.rough = None
    assert np.array_equal(plain, again)


# ---- the window ----

@pytest.fixture
def win(tmp_path, demo, needs_3d, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    from PySide6 import QtCore
    from tomoreveal.gui import build_gui
    app, w = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    loop = QtCore.QEventLoop(); w.load(paths=[demo["tomogram"], demo["labels"]]); w.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(30):
        app.processEvents()
    w.prev_timer.stop(); w.frame_store.limit_mb(0)  # these tests count what is drawn (kept frames: test_frame_store_37)
    yield app, w, errs
    w.close(); sys.excepthook = old


def run_for(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(); time.sleep(0.002)


def spy_draws(w, slow=0.0):
    """Every picture the window draws: (rough look, size, frame)."""
    seen = []; real = w.st.ren.show

    def show(state, spec, size, *a, **k):
        seen.append((w.st.ren.rough, tuple(size), state.get("part"), id(state)))
        if slow:
            time.sleep(slow)
        return real(state, spec, size, *a, **k)
    w.st.ren.show = show
    return seen


def test_scrubbing_draws_rough_pictures_then_the_full_one(win, monkeypatch):
    app, w, errs = win
    seen = spy_draws(w); monkeypatch.setattr(w, "moving", lambda: True)
    for f in range(0, 40, 4):
        w.on_scrub(f); run_for(app, 0.03)
    assert seen and all(r == "same" for r, *_ in seen)
    full = w.st._psize(w.spec_for())
    assert all(s[0] < full[0] for _, s, *_ in seen)  # quick pictures are smaller
    monkeypatch.setattr(w, "moving", lambda: False); n = len(seen)
    run_for(app, 0.5)
    assert len(seen) == n + 1 and seen[-1][0] is None and seen[-1][1] == tuple(full) and w.frame == 36
    assert not errs, errs


def test_only_the_newest_request_is_drawn(win, monkeypatch):
    """30 requests while slow pictures draw: far fewer pictures, and the last one is of the last request."""
    app, w, errs = win
    seen = spy_draws(w, slow=0.08); monkeypatch.setattr(w, "moving", lambda: True)
    from PySide6 import QtCore
    asked = []
    t = QtCore.QTimer(); t.setInterval(5)
    t.timeout.connect(lambda: (asked.append(1), w.on_scrub(len(asked))) if len(asked) < 30 else t.stop())
    t.start(); run_for(app, 1.0)
    monkeypatch.setattr(w, "moving", lambda: False); run_for(app, 0.6)
    assert len(asked) == 30 and len(seen) <= 12, len(seen)
    assert w.frame == 30 and seen[-1][0] is None
    assert not errs, errs


def test_a_look_setting_dragged_keeps_its_look_and_full_picture_mode(win, monkeypatch):
    app, w, errs = win
    seen = spy_draws(w); monkeypatch.setattr(w, "moving", lambda: True)
    w.schedule(); run_for(app, 0.05)  # a look slider: the quick picture keeps the full look
    assert seen and seen[-1][0] is None
    w.settings.setValue("preview/while_moving", "full")
    w.on_scrub(10); run_for(app, 0.05)
    assert seen[-1][0] is None
    w.settings.setValue("preview/while_moving", "classic")
    w.on_scrub(12); run_for(app, 0.05)
    assert seen[-1][0] == "classic"
    w.settings.remove("preview/while_moving")
    assert not errs, errs


def test_a_drag_that_pauses_gets_the_full_picture(win, monkeypatch):
    from PySide6.QtCore import QPoint, Qt
    app, w, errs = win
    seen = spy_draws(w); monkeypatch.setattr(w, "moving", lambda: True)  # the button is held
    w.nav.press((0.5, 0.5), Qt.LeftButton, Qt.NoModifier, QPoint(300, 200))
    for i in range(5):
        w.nav.move((0.5, 0.5), QPoint(310 + 8 * i, 200)); app.processEvents()
    assert seen and all(r == "same" for r, *_ in seen)
    w.schedule(0, rough=True)  # (new soft shadows ready in the middle of the drag: no full picture yet)
    app.processEvents()
    assert all(r == "same" for r, *_ in seen)
    run_for(app, 0.4)  # the mouse is held still
    assert seen[-1][0] is None
    monkeypatch.setattr(w, "moving", lambda: False)
    w.nav.release((0.5, 0.5), QPoint(0, 0)); run_for(app, 0.1)
    assert not errs, errs


# ---- 4.5b: soft shadows off the window's thread; slices in 3D ----

def test_soft_shadows_are_worked_out_in_the_background(own):
    """For the screen (shadows_async) the picture is drawn without soft shadows until the worker has them; a movie frame
    always has them at once."""
    ren = own.ren; spec, f = soft_frame(own)
    ren._ao = tr.look.BakedShadows()  # nothing worked out yet
    with_shadows = ren.draw(f, spec, SIZE)  # a movie frame: worked out at once
    ren._ao = tr.look.BakedShadows()
    try:
        ren.shadows_async = True; ren.shadows_wanted = None
        before = ren.draw(f, spec, SIZE)
        assert ren.shadows_wanted is not None and not np.array_equal(before, with_shadows)
        ren._ao.warm(*ren.shadows_wanted); ren.shadows_wanted = None  # what the window's worker does
        after = ren.draw(f, spec, SIZE)
        assert ren.shadows_wanted is None and np.array_equal(after, with_shadows)
    finally:
        ren.shadows_async = False; ren.shadows_wanted = None


def test_the_window_draws_the_shadows_when_they_are_ready(win):
    app, w, errs = win
    lk.apply_look(w.spec, "soft"); w.st.ren._ao = tr.look.BakedShadows()
    w.req = {"frame": 60}; w.do_preview()
    assert w._shade_worker is not None  # asked for in the background
    end = time.monotonic() + 30
    while (w._shade_worker.isRunning() or w.prev_timer.isActive()) and time.monotonic() < end:
        app.processEvents()
    run_for(app, 0.3)
    assert w.st.ren.shadows_wanted is None and any(a.mapper.GetScalarVisibility() for a in w.st.ren.actors.values())
    assert not errs, errs


def test_slices_in_3d_step_with_rough_pictures(win, monkeypatch):
    app, w, errs = win
    w.show_slices(True); app.processEvents(); w.explore.mode_3d.setChecked(True); app.processEvents()
    seen = []; real = w.st.ren.draw
    monkeypatch.setattr(w.st.ren, "draw", lambda s, sp, size, **k: (seen.append((w.st.ren.rough, tuple(size), k.get("aa"))), real(s, sp, size, **k))[1])
    builds = []
    import tomoreveal.gui_explore as ge
    real_bt = ge.build_timeline
    monkeypatch.setattr(ge, "build_timeline", lambda *a, **k: (builds.append(1), real_bt(*a, **k))[1])
    for _ in range(4):
        w.explore.step(1); app.processEvents()
    assert seen and all(r == "same" and aa == "off" for r, _, aa in seen) and len(builds) <= 1
    run_for(app, 0.5)
    assert seen[-1][0] is None and seen[-1][2] == lk.look_settings(w.spec)["aa"]["preview"] and seen[-1][1][0] > seen[0][1][0]
    assert not errs, errs


# ---- after the restart (question 16, step 0): two waits found on the graphics card ----

def test_the_slice_is_not_sent_again_when_it_did_not_change(own):
    """PyVista's origin setter marks the slice image changed even for the same value, and VTK then prepared and sent it
    to the graphics card again for every picture (20 ms at twice the demo's size)."""
    ren = own.ren; spec, f = soft_frame(own, "classic")
    ren.draw(f, spec, SIZE); t = ren.img.GetMTime()
    ren.draw(f, spec, SIZE); ren.draw(dict(f, pose=dict(f["pose"], az=f["pose"].get("az", 0) + 5)), spec, SIZE)
    assert ren.img.GetMTime() == t
    ren.draw(dict(f, k=int(f["k"]) + 1), spec, SIZE)
    assert ren.img.GetMTime() != t and ren.img.origin[2] == int(f["k"]) + 1


def test_no_wait_for_the_screen_refresh(own):
    """NVIDIA's driver made off-screen pictures wait for the screen's refresh (60 Hz); the pictures are the same without."""
    assert os.environ.get("__GL_SYNC_TO_VBLANK") == "0"
