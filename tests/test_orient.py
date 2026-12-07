"""PLAN-free-rotation Phase 1: the quaternion helpers of orient.py."""
import itertools

import numpy as np
import pytest

from tomoreveal import orient
from tomoreveal.camera import pose_camera
from tomoreveal.storyboard import Framer

FRAMERS = [Framer((60, 200, 300), 16 / 9), Framer((60, 300, 200), 16 / 9), Framer((40, 128, 128), 3 / 4, ortho=True)]
GRID = list(itertools.product([0.0, 10.0, 42.0, 85.0], [-170.0, -45.0, 0.0, 30.0, 90.0, 179.0]))


@pytest.mark.parametrize("fr", FRAMERS)
def test_from_tilt_az_is_the_turntable_view(fr):
    for t, a in GRID:
        back, up = orient.axes(orient.from_tilt_az(fr, t, a))
        d, u = fr.axes(t, a)
        assert np.allclose(back, d, atol=1e-12) and np.allclose(up, u, atol=1e-12)


@pytest.mark.parametrize("fr", FRAMERS)
def test_a_free_pose_draws_the_same_camera_as_the_turntable_pose(fr):
    for t, a in GRID:
        p = fr.fit((0, 0, 0), (99, 79, 39), t, a)
        back, up = orient.axes(orient.from_tilt_az(fr, t, a))
        q = dict(p, pos=p["c"] + p["dist"] * back, up=up)
        for x, y in zip(pose_camera(fr, p), pose_camera(fr, q)):
            assert (x is None and y is None) or np.allclose(x, y, atol=1e-9)


@pytest.mark.parametrize("fr", FRAMERS)
def test_to_tilt_az_round_trips_and_angles_xyz_round_trip(fr):
    for t, a in GRID:
        if t == 0.0:
            continue  # straight down: the azimuth comes from the up vector, checked below
        tt, aa = orient.to_tilt_az(fr, orient.from_tilt_az(fr, t, a))
        assert tt == pytest.approx(t, abs=1e-6) and ((aa - a + 180) % 360 - 180) == pytest.approx(0, abs=1e-6)
    tt, aa = orient.to_tilt_az(fr, orient.from_tilt_az(fr, 0.0, 30.0))
    assert tt == pytest.approx(0, abs=1e-6) and aa == pytest.approx(30, abs=1e-6)
    rng = np.random.default_rng(1)
    for _ in range(50):
        x, y, z = rng.uniform(-180, 180), rng.uniform(-89, 89), rng.uniform(-180, 180)
        q = orient.from_angles_xyz(fr, x, y, z)
        assert np.allclose(orient.angles_xyz(fr, q), (x, y, z), atol=1e-6)
        assert np.allclose(orient.from_angles_xyz(fr, *orient.angles_xyz(fr, q)), q, atol=1e-9)


def test_turn_slerp_and_the_short_way():
    fr = FRAMERS[0]; q0 = orient.from_tilt_az(fr, 0, 0)
    q1 = orient.turn(q0, "x", 200)  # below and upside down: no clamp
    assert orient.angle_between(q0, q1) == pytest.approx(160)  # the short way is 160 degrees
    back = orient.axes(q1)[0]
    assert back[2] < -0.9  # seen from below
    mids = [orient.slerp(q0, q1, u) for u in np.linspace(0, 1, 31)]
    steps = [orient.angle_between(a, b) for a, b in zip(mids, mids[1:])]
    assert max(steps) == pytest.approx(160 / 30, rel=1e-6) and min(steps) == pytest.approx(160 / 30, rel=1e-6)
    assert np.allclose(orient.slerp(q0, q1, 1.0), q1) and np.allclose(orient.slerp(q0, -q1, 0.0), q0)
    up = orient.screen_axis(q0, "up")
    rolled = orient.turn(q0, orient.screen_axis(q0, "back"), 30)
    assert np.allclose(orient.axes(rolled)[0], orient.axes(q0)[0])  # a roll keeps the view direction
    assert float(orient.axes(rolled)[1] @ up) == pytest.approx(np.cos(np.radians(30)))


def test_view_rot_and_stored():
    assert orient.view_rot({"tilt": 40}) is None and orient.view_rot(None) is None
    assert orient.view_rot({"rot": [0, 0, 0, 0]}) is None and orient.view_rot({"rot": "x"}) is None
    q = orient.view_rot({"rot": [-2, 0, 0, 0]})
    assert np.allclose(q, [1, 0, 0, 0])
    s = orient.stored(orient.turn(q, "z", 33))
    assert all(isinstance(v, float) for v in s) and len(s) == 4


def test_upright_takes_the_roll_out():
    fr = FRAMERS[0]; q = orient.turn(orient.from_tilt_az(fr, 50, 20), orient.screen_axis(orient.from_tilt_az(fr, 50, 20), "back"), 40)
    back, up = orient.axes(q)
    u = orient.upright(back, up)
    assert abs(float(u @ back)) < 1e-12 and u[2] > 0
    assert np.allclose(u, fr.axes(50, 20)[1], atol=1e-9)
