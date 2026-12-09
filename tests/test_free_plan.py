"""PLAN-free-rotation Phase 1: views with a free orientation (view["rot"]) in the movie plan."""
import copy
import json

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import orient
from tomoreveal import project as pj
from tomoreveal.camera import frame_axes, pose_camera
from tomoreveal.storyboard import Framer, build_plan, new_part


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True)
    st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def framer(spec, ds):
    w, h = spec["output"]["size"]; style = spec.get("style", {})
    return Framer(ds.shape, w / h, float(style.get("fov", 30)), bool(style.get("ortho", False)))


def cameras(spec, ds):
    fr = framer(spec, ds); plan = build_plan(copy.deepcopy(spec), ds)
    return fr, plan, [pose_camera(fr, f["pose"]) for f in plan.frames]


def turn_steps(fr, plan):
    """Degrees the camera turns from each frame to the next (view direction and roll together)."""
    qs = []
    for f in plan.frames:
        _, d, up, _ = frame_axes(fr, f["pose"])
        qs.append(orient.from_axes(-d, up))
    return [orient.angle_between(a, b) for a, b in zip(qs, qs[1:])]


def test_a_free_view_equal_to_the_turntable_view_draws_the_same_movie(ds):
    spec = tr.default_spec(ds); fr = framer(spec, ds)
    v = spec["view"]; free = copy.deepcopy(spec)
    free["view"]["rot"] = orient.stored(orient.from_tilt_az(fr, v["tilt"], v["az"]))
    _, pa, a = cameras(spec, ds); _, pb, b = cameras(free, ds)
    assert len(a) == len(b)
    for x, y in zip(a, b):
        for p, q in zip(x, y):
            assert (p is None and q is None) or np.allclose(p, q, atol=1e-6)
    assert all(f["pose"].get("pos") is None for f in pa.frames)  # the old movie has no free cameras at all


def test_a_view_from_below_and_rolled(ds):
    spec = tr.default_spec(ds); fr = framer(spec, ds)
    q = orient.turn(orient.from_tilt_az(fr, 0, 0), "x", 160)  # from below
    q = orient.turn(q, orient.screen_axis(q, "back"), 30)  # and rolled
    spec["view"]["rot"] = orient.stored(q)
    spec["shots"] = [dict(new_part("overview"), motion="still", seconds=1)]
    _, plan, cams = cameras(spec, ds)
    pos, foc, up, _, _ = cams[-1]
    back = (pos - foc) / np.linalg.norm(pos - foc)
    want_b, want_u = orient.axes(q)
    assert np.allclose(back, want_b, atol=1e-9) and np.allclose(up, want_u, atol=1e-9) and back[2] < -0.8
    lo, hi = np.zeros(3), np.array(ds.shape[::-1], float) - 1
    assert np.allclose(foc, (lo + hi) / 2)  # it turns around the middle of what is shown
    t, _ = orient.to_tilt_az(fr, q)
    assert plan.frames[-1]["pose"]["tilt"] == pytest.approx(t)  # the nearest turntable numbers, for older readers


@pytest.mark.parametrize("keep", [False, True])
def test_a_spin_from_a_free_view_turns_around_the_tomograms_z(ds, keep):
    spec = tr.default_spec(ds); fr = framer(spec, ds)
    q = orient.turn(orient.from_tilt_az(fr, 50, 20), orient.screen_axis(orient.from_tilt_az(fr, 50, 20), "back"), 35)
    spec["view"]["rot"] = orient.stored(q)
    part = dict(new_part("overview"), motion="spin", seconds=3, steady_zoom=True, keep_upright=keep)
    spec["shots"] = [part]
    _, plan, cams = cameras(spec, ds)
    main = [i for i, f in enumerate(plan.frames) if f["phase"] == "main"]
    b0 = None
    for i in main:
        pos, foc, up, _, _ = cams[i]
        back = (pos - foc) / np.linalg.norm(pos - foc)
        if b0 is None:
            b0, up0 = back, up
        assert back[2] == pytest.approx(b0[2], abs=1e-9)  # the height above the slices stays: a turn around Z
        roll = float(up @ orient.upright(back, up))
        assert roll == pytest.approx(1.0 if keep else np.cos(np.radians(35)), abs=1e-6)
    dist = {round(float(np.linalg.norm(cams[i][0] - cams[i][1])), 6) for i in main}
    assert len(dist) == 1  # steady: one distance at every angle
    steps = turn_steps(fr, plan)
    assert max(steps) < 2 * 360 / len(main)  # a 360° spin: no jumps (an eased end turns at most twice the mean speed)


def test_a_flight_from_below_to_the_top_turns_smoothly(ds):
    spec = tr.default_spec(ds); fr = framer(spec, ds); spec["output"]["fps"] = 30
    below = orient.turn(orient.from_tilt_az(fr, 0, 0), "x", 175)
    a = dict(new_part("overview"), motion="still", seconds=1, view=dict(rot=orient.stored(below), zoom=1.0))
    b = dict(new_part("overview"), motion="still", seconds=1, view=dict(tilt=0.0, az=0.0, zoom=1.0), transition=1.0)
    spec["shots"] = [a, b]
    _, plan, _ = cameras(spec, ds)
    steps = turn_steps(fr, plan)
    assert sum(steps) > 170  # it really turned over
    assert max(steps) <= 175 / 30 * 2.0  # never a jump: at most twice the even speed (the gentle ease peaks at 1.5x)


def test_a_part_view_of_its_own_and_framing(ds):
    from tomoreveal.storyboard import view_framing
    spec = tr.default_spec(ds); fr = framer(spec, ds)
    q = orient.turn(orient.from_tilt_az(fr, 30, 0), "y", 120)
    z, pan = view_framing(spec, ds.shape, np.zeros(3), np.array([20.0, 20, 10]), 0, 0, rot=q)
    assert z > 1 and len(pan) == 3
    z0, p0 = view_framing(spec, ds.shape, np.zeros(3), np.array([20.0, 20, 10]), 40, 10)
    z1, p1 = view_framing(spec, ds.shape, np.zeros(3), np.array([20.0, 20, 10]), 0, 0, rot=orient.from_tilt_az(fr, 40, 10))
    assert z1 == pytest.approx(z0) and p1 == pytest.approx(p0)


def test_a_free_view_round_trips_through_a_project_file(ds, tmp_path):
    spec = tr.default_spec(ds); fr = framer(spec, ds)
    spec["view"]["rot"] = orient.stored(orient.turn(orient.from_tilt_az(fr, 10, 10), "x", 140))
    state = dict(sources=[], tomogram_source=None, segmentation_enabled={})
    data = pj.make_project(state, spec)
    back = pj.migrate_project(json.loads(json.dumps(data)))
    assert back["spec"]["view"]["rot"] == spec["view"]["rot"]
    assert "free_views" in back.get("requires", [])  # a roll older versions can't show: they refuse it by name
    spec["view"]["rot"] = orient.stored(orient.from_tilt_az(fr, 10, 10))  # no roll: older versions read tilt and az
    assert "requires" not in pj.make_project(state, spec)
