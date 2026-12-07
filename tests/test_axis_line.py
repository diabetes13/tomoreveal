"""PLAN-3.7 Phase 9.5 (R14): View ▸ Show rotation axis draws whichever axis the selected or shown part turns around:
overviews and close-ups, every kind and axis (the viewing direction of a bank shows as a ring), at the move's centre."""
import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import moves, orient
from tomoreveal import storyboard as sb


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def first_pose(ds, part):
    spec = tr.default_spec(ds); spec["shots"] = sb.default_parts(rock=False) + [part]
    plan = sb.build_plan(spec, ds); a, _ = sb.main_range(plan, part["id"])
    out = spec.get("output", {}); w, h = out.get("size", [1920, 1080])
    return sb.Framer(ds.shape, w / h, 30.0), plan.frames[a]["pose"]


@pytest.mark.parametrize("move,expect", [(dict(kind="spin", axis="x"), [1, 0, 0]), (dict(kind="turn", axis="y"), [0, 1, 0]),
                                         (dict(kind="rock", axis="z"), [0, 0, 1]), (dict(kind="spin", axis=[1.0, 1.0, 0.0]), [0.7071, 0.7071, 0])])
def test_the_axis_of_an_overview(ds, move, expect):
    p = sb.new_part("overview", move=move, angle=30, seconds=2)
    fr, pose = first_pose(ds, p)
    c, a, kind = moves.part_axis(fr, p, pose, ds)
    assert np.allclose(a, expect, atol=1e-3) and np.allclose(c, pose["c"]) and kind == move["kind"]


def test_screen_axes_and_bank_come_from_the_parts_own_camera(ds):
    p = sb.new_part("overview", move=dict(kind="bank"), angle=15, seconds=2)
    fr, pose = first_pose(ds, p); back, up = orient.pose_axes(fr, pose)
    assert np.allclose(moves.part_axis(fr, p, pose, ds)[1], back)
    p = sb.new_part("overview", motion="spin", spin_axis="screen", seconds=2)  # (an older part)
    fr, pose = first_pose(ds, p); back, up = orient.pose_axes(fr, pose)
    assert np.allclose(moves.part_axis(fr, p, pose, ds)[1], up)


def test_a_close_up_and_its_objects_axis(ds):
    key = ds.key_of(next(iter(ds.meshes)))
    p = dict(sb.focus_shot({"class": key}, "c"), move=dict(kind="spin", axis="object"))
    fr, pose = first_pose(ds, p)
    c, a, _ = moves.part_axis(fr, p, pose, ds)
    assert np.allclose(np.abs(a), np.abs(ds.main_axis(p["target"])))
    p2 = dict(sb.focus_shot({"class": key}, "c"))  # an orbit: around Z through the object's middle
    fr, pose = first_pose(ds, p2)
    assert np.allclose(moves.part_axis(fr, p2, pose, ds)[1], [0, 0, 1])


def test_still_parts_and_wiggles_have_none(ds):
    key = ds.key_of(next(iter(ds.meshes)))
    for p in (sb.new_part("overview", motion="none"), dict(sb.focus_shot({"class": key}, "c"), motion="wiggle"),
              sb.new_part("hold", seconds=1)):
        fr, pose = first_pose(ds, p)
        assert moves.part_axis(fr, p, pose, ds) is None


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_the_window_finds_the_selected_parts_axis(window):
    app, win, errors = window
    from tomoreveal.gui_navigate import rotation_axis
    key = win.st.ds.key_of(next(iter(win.st.ds.meshes)))
    part = dict(sb.focus_shot({"class": key}, "c"), move=dict(kind="rock", axis="x"))
    win.editor.insert(part, None); pump(app); win.select_part(part["id"]); pump(app)
    win.prev_timer.stop(); win.do_preview(); pump(app)
    found = rotation_axis(win)
    assert found is not None and np.allclose(found[1], [1, 0, 0]) and found[2]["id"] == part["id"]
    win.settings.setValue("nav/show_axis", True); win.prev.repaint(); pump(app)  # (it paints without errors)
    win.settings.setValue("nav/show_axis", False)
    assert not errors, errors
