"""PLAN-3.7 Phase 9 (9.1, 9.2): camera moves (Turn, Spin, Rock, Wobble, Bank) around any axis, for overviews and
close-ups; older keys read as a move; steady size; centres; project features; flips and half size."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import moves, orient, parts, project as pj
from tomoreveal import storyboard as sb


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def main_poses(ds, part, before=()):
    spec = tr.default_spec(ds); spec["shots"] = sb.default_parts(rock=False) + list(before) + [part]
    plan = sb.build_plan(spec, ds)
    a, n = sb.main_range(plan, part["id"])
    return plan, [plan.frames[i]["pose"] for i in range(a, a + n)]


def axes(ds, p):
    fr = sb.Framer(ds.shape, 16 / 9, 30.0)
    return orient.pose_axes(fr, p)


def focus(ds, **kw):
    key = ds.key_of(next(iter(ds.meshes)))
    return dict(sb.focus_shot({"class": key}, "c"), **kw)


# --- reading and writing a move ---------------------------------------------------------------------------------

def test_older_keys_are_read_as_a_move():
    assert moves.move_of({"type": "overview"})["kind"] == "rock"
    assert moves.move_of({"type": "overview", "motion": "spin", "spin_axis": "x"}) == dict(kind="spin", axis="x", turns=1.0, cycles=1.0)
    assert moves.move_of({"type": "overview", "motion": "none", "spin_axis": "x"})["axis"] == "z"
    assert moves.move_of({"type": "focus"})["kind"] == "spin"  # orbit = spin around Z
    assert moves.move_of({"type": "focus", "motion": "wiggle"})["kind"] == "wiggle"
    assert moves.move_of({"type": "focus", "motion": "none"})["kind"] == "none"
    assert moves.move_of({"type": "focus", "move": {"kind": "bank", "axis": "x"}})["axis"] == "view"
    assert not moves.is_new({"type": "overview", "motion": "spin"})


def test_a_move_older_versions_know_is_stored_with_the_older_keys():
    ov, fo = {"type": "overview"}, {"type": "focus"}
    assert moves.stored(ov, dict(kind="spin", axis="x")) == {"motion": "spin", "move": None, "spin_axis": "x"}
    assert moves.stored(ov, dict(kind="rock", axis="z")) == {"motion": "rock", "move": None, "spin_axis": None}
    assert moves.stored(fo, dict(kind="spin", axis="z")) == {"motion": "orbit", "move": None}
    assert moves.stored(fo, dict(kind="wiggle", axis="z")) == {"motion": "wiggle", "move": None}
    s = moves.stored(fo, dict(kind="spin", axis="x"))
    assert s["move"] == {"kind": "spin", "axis": "x"} and s["motion"] == "orbit"
    s = moves.stored(ov, dict(kind="spin", axis="z", turns=-2))
    assert s["move"]["turns"] == -2 and s["spin_axis"] is None
    assert moves.stored(ov, dict(kind="bank", axis="x"))["move"]["axis"] == "view"


def test_a_project_with_a_move_requires_it(ds):
    spec = tr.default_spec(ds)
    assert "camera_moves" not in pj.requires_of(spec)
    spec["shots"].append(sb.new_part("overview", move=dict(kind="turn", axis="y")))
    assert "camera_moves" in pj.requires_of(spec)
    spec["shots"].append(sb.new_part("overview", centre=[10.0, 20.0, 5.0]))
    assert "turn_centre_point" in pj.requires_of(spec)


# --- each kind ends where it should ---------------------------------------------------------------------------

@pytest.mark.parametrize("axis", ["y", "x", "screen_side", [1.0, 1.0, 0.0]])
def test_an_overview_turn_ends_at_its_angle(ds, axis):
    p = sb.new_part("overview", move=dict(kind="turn", axis=axis), angle=90, seconds=3)
    _, ps = main_poses(ds, p)
    b0, u0 = axes(ds, ps[0]); b1, _ = axes(ds, ps[-1])
    a = moves.axis_vector(axis, b0, u0)
    assert abs(float(np.degrees(np.arccos(np.clip(b0 @ b1, -1, 1)))) - 90.0) < 0.5 or abs(a @ b0) > 0.1  # (90° unless b0 leans on the axis)
    R = sb._turn(a, 90.0)
    assert np.allclose(R @ b0, b1, atol=1e-6)
    d = [q["dist"] for q in ps]
    assert max(d) - min(d) < 1e-9  # one distance for every angle


def test_a_z_turn_ends_at_its_angle_and_the_next_part_starts_there(ds):
    p = sb.new_part("overview", move=dict(kind="turn", axis="z"), angle=90, seconds=3)
    nxt = sb.new_part("hold", seconds=1)
    spec = tr.default_spec(ds); spec["shots"] = sb.default_parts(rock=False) + [p, nxt]
    plan = sb.build_plan(spec, ds)
    a, n = sb.main_range(plan, p["id"]); ps = [plan.frames[i]["pose"] for i in range(a, a + n)]
    assert abs(((ps[-1]["az"] - ps[0]["az"] - 90 + 180) % 360) - 180) < 1e-6
    b, m = sb.main_range(plan, nxt["id"])
    assert plan.frames[b]["pose"]["az"] == pytest.approx(ps[-1]["az"])  # a hold stays where the turn ended


@pytest.mark.parametrize("move", [dict(kind="spin", axis="x", turns=2), dict(kind="spin", axis="y", turns=-1),
                                  dict(kind="rock", axis="screen_side", cycles=2), dict(kind="wobble", axis="z"),
                                  dict(kind="wobble", axis="view", cycles=3), dict(kind="bank")])
def test_spin_rock_wobble_and_bank_end_where_they_began(ds, move):
    p = sb.new_part("overview", move=move, angle=20, seconds=3)
    _, ps = main_poses(ds, p)
    for k in ("pos", "up"):
        assert np.allclose(ps[0][k], ps[-1][k], atol=1e-6), k
    moved = max(float(np.linalg.norm(np.asarray(q["pos"]) - ps[0]["pos"]) + np.linalg.norm(np.asarray(q["up"]) - ps[0]["up"])) for q in ps)
    assert moved > 0.05


def test_bank_tilts_the_picture_around_the_viewing_direction(ds):
    p = sb.new_part("overview", move=dict(kind="bank"), angle=15, seconds=2)
    _, ps = main_poses(ds, p)
    ups = [np.asarray(q["up"]) for q in ps]
    assert all(np.allclose(q["pos"], ps[0]["pos"]) for q in ps)  # the camera stays put
    roll = max(float(np.degrees(np.arccos(np.clip(u @ ups[0], -1, 1)))) for u in ups)
    assert roll == pytest.approx(15.0, abs=0.3)


def test_wobble_leans_by_its_angle_and_starts_calmly(ds):
    p = sb.new_part("overview", move=dict(kind="wobble", axis="view"), angle=10, seconds=4)
    _, ps = main_poses(ds, p)
    b = [axes(ds, q)[0] for q in ps]
    lean = [float(np.degrees(np.arccos(np.clip(x @ b[0], -1, 1)))) for x in b]
    assert max(lean) == pytest.approx(10.0, abs=0.3)
    assert lean[1] < 0.05 and lean[-2] < 0.05


def test_old_rock_and_spin_frames_are_unchanged_when_written_as_a_move(ds):
    """The same move, written with the older keys (as the window does), plays exactly as before."""
    for kw in (dict(motion="spin", spin_axis="x"), dict(motion="rock"), dict(motion="spin")):
        p = sb.new_part("overview", seconds=2, **kw)
        q = dict(p, **moves.stored(p, moves.move_of(p)))
        assert not moves.is_new(q)
        _, a = main_poses(ds, p); _, b = main_poses(ds, {k: v for k, v in q.items() if v is not None})
        assert all(np.allclose(x["pos"] if "pos" in x else x["dist"], y["pos"] if "pos" in y else y["dist"]) for x, y in zip(a, b))


def test_steady_zoom_on_a_z_turn_keeps_one_distance(ds):
    p = sb.new_part("overview", move=dict(kind="turn", axis="z"), angle=120, seconds=2, steady_zoom=True)
    _, ps = main_poses(ds, p)
    assert max(q["dist"] for q in ps) - min(q["dist"] for q in ps) < 1e-9
    p2 = dict(p, steady_zoom=None); _, ps2 = main_poses(ds, p2)
    assert max(q["dist"] for q in ps2) - min(q["dist"] for q in ps2) > 1e-3  # without it: refitted per angle, as before


def test_a_clicked_centre_is_the_middle_of_the_turn(ds):
    c = [40.0, 50.0, 10.0]
    p = sb.new_part("overview", move=dict(kind="spin", axis="x"), centre=c, seconds=2)
    _, ps = main_poses(ds, p)
    assert all(np.allclose(q["c"], c) for q in ps)


# --- close-ups (9.2) ---------------------------------------------------------------------------------------------

def test_a_close_up_spins_around_x_at_one_distance(ds):
    p = focus(ds, move=dict(kind="spin", axis="x"), steady_zoom=True)
    _, ps = main_poses(ds, p)
    b = np.array([axes(ds, q)[0] for q in ps])
    assert np.ptp(b[:, 0]) < 1e-6  # the viewing direction turns around X: its x part stays
    assert np.ptp([q["dist"] for q in ps]) < 1e-9
    assert np.allclose(ps[0]["pos"], ps[-1]["pos"], atol=1e-6)
    seen = np.degrees(np.arctan2(b[:, 2], b[:, 1]))
    assert np.ptp(np.unwrap(np.radians(seen))) > np.radians(300)  # a whole turn


def test_a_close_up_turn_around_its_objects_own_axis(ds):
    p = focus(ds, move=dict(kind="turn", axis="object"), angle=90)
    _, ps = main_poses(ds, p)
    tgt = p["target"]; a = ds.main_axis(tgt)
    b0, _ = axes(ds, ps[0]); b1, _ = axes(ds, ps[-1])
    assert np.allclose(sb._turn(a, 90.0) @ b0, b1, atol=1e-6)


def test_a_close_up_push_in_still_works_with_a_turn(ds):
    p = focus(ds, move=dict(kind="rock", axis="y"), push=dict(on=True, start=1.0, end=1.4))
    _, ps = main_poses(ds, p)
    assert ps[-1]["dist"] < ps[0]["dist"]
    for q in ps:  # the camera sits at its distance along its turned direction
        assert np.allclose(np.asarray(q["pos"]) - q["c"], q["dist"] * np.asarray(q["wdir"]), atol=1e-6)


def test_a_close_up_z_turn_with_a_gentle_start(ds):
    p = focus(ds, move=dict(kind="turn", axis="z"), angle=60, ease_start="gentle")
    _, ps = main_poses(ds, p)
    da = [abs(((ps[i + 1]["az"] - ps[i]["az"] + 180) % 360) - 180) for i in range(len(ps) - 1)]
    assert da[0] < 0.2 * max(da)
    assert abs(((ps[-1]["az"] - ps[0]["az"] - 60 + 180) % 360) - 180) < 1e-6


def test_old_close_ups_are_unchanged(ds):
    for kw in ({}, dict(motion="rock"), dict(motion="wiggle"), dict(steady_zoom=True)):
        p = focus(ds, **kw)
        q = dict(p, **{k: v for k, v in moves.stored(p, moves.move_of(p)).items() if v is not None})
        assert not moves.is_new(q)
        _, a = main_poses(ds, p); _, b = main_poses(ds, q)
        assert all(x["az"] == y["az"] and x["dist"] == y["dist"] for x, y in zip(a, b))


# --- flips, half size, other data ------------------------------------------------------------------------------

def test_the_centre_and_a_direction_follow_flips_and_half_size():
    shape = (40, 100, 200)
    spec = {"shots": [{"id": "a", "type": "overview", "centre": [10.0, 20.0, 5.0], "move": {"kind": "spin", "axis": [1.0, 0.0, 0.5]}}]}
    parts.flip_spec(spec, shape, ["x", "z"])
    p = spec["shots"][0]
    assert p["centre"] == [189.0, 20.0, 34.0] and p["move"]["axis"] == [-1.0, 0.0, -0.5]
    parts.bin_spec(spec, 0.5, (20, 50, 100))
    assert p["centre"] == [94.5, 10.0, 17.0] and p["move"]["axis"] == [-1.0, 0.0, -0.5]


def test_a_clicked_centre_is_dropped_when_the_grid_changes(ds):
    spec = tr.default_spec(ds); spec["shots"].append(sb.new_part("overview", centre=[1.0, 2.0, 3.0]))
    parts.merge_settings(spec, copy.deepcopy(tr.default_spec(ds)), same_grid=False)
    assert "centre" not in spec["shots"][-1]


def test_a_new_move_changes_the_frame_key(ds):
    from types import SimpleNamespace
    from tomoreveal.gui_framestore import frame_key
    fake = SimpleNamespace(preview_part=None, hide_overlay=None, text_ref_h=None)
    p = sb.new_part("overview", move=dict(kind="turn", axis="y"), angle=90, seconds=2)
    plan, _ = main_poses(ds, p)
    spec = tr.default_spec(ds); spec["shots"] = sb.default_parts(rock=False) + [p]
    a, n = sb.main_range(plan, p["id"]); f = plan.frames[a + n // 2]
    k0 = frame_key(spec, f, (640, 360), "off", True, None, fake)
    spec["shots"][-1]["move"] = dict(kind="turn", axis="x")
    assert frame_key(spec, f, (640, 360), "off", True, None, fake) != k0
