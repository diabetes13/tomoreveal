"""PLAN-free-rotation Phase 5: every place that takes "the current view" keeps its whole orientation (free view in,
same free view out)."""
import copy

import numpy as np
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")

import tomoreveal as tr  # noqa: E402
from tomoreveal import gui_turn as gt, orient  # noqa: E402
from tomoreveal import storyboard as sb  # noqa: E402
from tomoreveal.camera import frame_axes  # noqa: E402
from test_navigate import finish, pump, window  # noqa: E402,F401 (fixture)


def free_main(win):
    """Give the main view a free orientation (from below and rolled) with a turning centre of its own."""
    fr = gt.framer(win); q = orient.turn(orient.from_tilt_az(fr, 0, 0), "x", 140)
    q = orient.turn(q, orient.screen_axis(q, "back"), 25)
    t, a = orient.to_tilt_az(fr, q)
    win.spec["view"].update(rot=orient.stored(q), tilt=t, az=a, pivot=[40.0, 50.0, 10.0]); win.schedule(0)
    return q


def back_of(fr, pose):
    _, d, up, _ = frame_axes(fr, pose)
    return -d, up


def test_use_this_view_add_view_from_here_and_lock_keep_the_orientation(window):
    app, win, errors = window
    q = free_main(win); finish(app, win)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); ov.pop("view", None)
    win.select_part(ov["id"]); win.nav.use_view(ov); pump(app)
    assert ov["view"]["rot"] == orient.stored(q) and ov["view"]["pivot"] == [40.0, 50.0, 10.0]
    win.editor.add("view"); pump(app)
    vp = next(p for p in win.spec["shots"] if p.get("view") and p is not ov and p["type"] != "focus")
    assert vp["view"]["rot"] == orient.stored(q)
    sl = next(p for p in win.spec["shots"] if p["type"] == "slide" and not p.get("view"))
    win.parts_panel.lock(sl["id"], True); pump(app)
    assert sl["view"]["rot"] == orient.stored(q) and sl["locked"]
    plan = sb.build_plan(copy.deepcopy(win.spec_for()), win.st.ds); fr = gt.framer(win)
    i = sb.main_range(plan, ov["id"])[0]
    b, u = back_of(fr, plan.frames[i]["pose"])
    assert np.allclose(b, orient.axes(q)[0], atol=1e-6) and np.allclose(u, orient.axes(q)[1], atol=1e-6)
    assert not errors, errors


def test_a_closeup_starts_from_the_whole_orientation(window):
    app, win, errors = window
    q = free_main(win); finish(app, win)
    key = win.st.ds.key_of(next(iter(win.st.ds.meshes)))
    win.add_focus({"class": key}, "close"); pump(app)
    f = next(p for p in win.spec["shots"] if p["type"] == "focus"); f["motion"] = "orbit"; f["steady_zoom"] = True
    win.nav.use_view(f); pump(app)
    assert f["view"]["rot"] == orient.stored(q)
    plan = sb.build_plan(copy.deepcopy(win.spec_for()), win.st.ds); fr = gt.framer(win)
    a, n = sb.main_range(plan, f["id"])
    b0, _ = back_of(fr, plan.frames[a]["pose"])
    assert np.allclose(b0, orient.axes(q)[0], atol=1e-6)
    zs = {round(float(back_of(fr, plan.frames[i]["pose"])[0][2]), 6) for i in range(a, a + n)}
    assert len(zs) == 1  # the orbit turns around the tomogram's Z: the height above the slices stays
    dists = {round(float(plan.frames[i]["pose"]["dist"]), 6) for i in range(a, a + n)}
    assert len(dists) == 1  # steady
    f["push"] = dict(on=True, start=1.0, end=1.6); f["motion"] = "wiggle"
    plan = sb.build_plan(copy.deepcopy(win.spec_for()), win.st.ds)  # wiggle and push from a free view: no error
    a, n = sb.main_range(plan, f["id"])
    assert all(orient.angle_between(orient.from_axes(*back_of(fr, plan.frames[i]["pose"])), q) < 20 for i in range(a, a + n))
    assert not errors, errors


def test_view_undo_and_fit_keep_the_orientation(window):
    app, win, errors = window
    q = free_main(win); finish(app, win)
    before = dict(win.spec["view"])
    win.nav.push(force=True); win.nav.apply(dict(win.nav.view(), tilt=10.0, az=5.0, rot=None), quick=False); finish(app, win)
    assert "rot" not in win.spec["view"]
    win.nav.undo(); finish(app, win)
    assert win.spec["view"]["rot"] == before["rot"] and win.spec["view"]["pivot"] == before["pivot"]
    cb = (np.array([10.0, 10, 2]), np.array([60.0, 60, 20]))
    v = win.nav.fit_box(*cb)
    assert v["rot"] == before["rot"] and v["zoom"] > before.get("zoom", 1.0)
    win.nav.apply(win.nav.home(), quick=False); finish(app, win)
    assert win.spec["view"]["rot"] == before["rot"] and win.spec["view"]["zoom"] == 1.0
    assert not errors, errors


def test_flip_and_half_size_move_the_turning_centre(demo):
    st = tr.Studio(headless=True)
    st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    spec = tr.default_spec(st.ds); nz, ny, nx = st.ds.shape
    spec["view"].update(rot=[0.5, 0.5, 0.5, 0.5], pivot=[10.0, 20.0, 5.0], pan=[1.0, 2.0, 3.0])
    sb.flip_spec(spec, st.ds.shape, "xz")
    assert spec["view"]["pivot"] == [nx - 1 - 10.0, 20.0, nz - 1 - 5.0] and spec["view"]["rot"] == [0.5, 0.5, 0.5, 0.5]
    assert spec["view"]["pan"] == [-1.0, 2.0, -3.0]
    sb.bin_spec(spec, 0.5)
    assert spec["view"]["pivot"] == pytest.approx([(nx - 11.0) / 2, 10.0, (nz - 6.0) / 2])
