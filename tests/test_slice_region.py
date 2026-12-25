"""PLAN-3.7 Phase 10.5 (R11, answer 6): a close-up part of a region of the tomogram slice."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import project as pj
from tomoreveal import storyboard as sb
from tomoreveal.parts import bin_spec, flip_spec, merge_settings, part_name, slice_region

GRID = (48, 320, 256)


def region_part(k=10, reg=None):
    p = sb.new_part("slide_up", seconds=2, pause_before=0.0, pause_after=0.0, structures="none", caption="",
                    view=dict(tilt=0.0, az=0.0, zoom=1.0))
    p["from"] = p["to"] = k; p["slice_region"] = reg or {"x": [40, 80], "y": [100, 160]}
    return p


def test_the_region_fills_the_picture(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds); p = region_part(); spec["shots"] = [p]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    f = [f for f in plan.frames if f.get("part") == p["id"] and f["phase"] == "main"][0]
    assert np.allclose(f["pose"]["c"][:2], [60, 130], atol=0.6) and f["k"] == 10 and not f["reveal"]
    w, h = spec["output"]["size"]; fr = sb.Framer(ds.shape, w / h, float(spec["style"].get("fov", 30)), False)
    whole = fr.fit(np.zeros(3), np.array(ds.shape[::-1], float) - 1, 0.0, 0.0, 1.07)
    assert f["pose"]["dist"] < 0.5 * whole["dist"]  # much closer than the whole slice
    assert part_name(p) == "Close-up of the slice 11 (x 41–81, y 101–161)" and slice_region(p) == ((40, 100), (80, 160))
    assert "slice_region" in pj.requires_of(spec) and "slice_region" not in pj.requires_of(tr.default_spec(ds))


def test_the_region_follows_flips_sizes_and_another_grid():
    p = region_part(); spec = {"shots": [p]}
    flip_spec(spec, GRID, ["x"]); assert p["slice_region"] == {"x": [175, 215], "y": [100, 160]}
    flip_spec(spec, GRID, ["y", "z"]); assert p["slice_region"]["y"] == [159, 219] and p["from"] == 37
    bin_spec(spec, 0.5, (24, 160, 128)); assert p["slice_region"] == {"x": [87, 107], "y": [79, 109]}  # (whole voxels that hold it)
    spec.update(classes={}, clip=None, z_range=None)
    merge_settings(spec, {"classes": {}}, same_grid=False)
    assert "slice_region" not in spec["shots"][0]


def test_the_region_is_drawn_close_up(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); p = region_part(); spec["shots"] = [p]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    f = [f for f in plan.frames if f.get("part") == p["id"] and f["phase"] == "main"][0]
    ren.draw(f, spec, (320, 180))
    # the region's corners are inside the picture, near its edges in one direction
    cs = [ren.project(np.array([x, y, 10.0]))[0] for x in (40, 80) for y in (100, 160)]
    xs, ys = [c[0] for c in cs], [c[1] for c in cs]
    assert min(xs) >= -0.01 and max(xs) <= 1.01 and min(ys) >= -0.01 and max(ys) <= 1.01
    assert max(max(xs) - min(xs), max(ys) - min(ys)) > 0.85


def test_crop_outside_dims_and_blurs_only_outside():
    from tomoreveal.render import crop_outside
    rng = np.random.default_rng(3); g = rng.integers(0, 255, (60, 80)).astype(np.uint8)
    c = {"x": [10, 29], "y": [5, 24], "outside": "dim", "dim": 0.25}
    d = crop_outside(g, c, (0.0, 0.0, 0.0))
    assert np.array_equal(d[5:25, 10:30], g[5:25, 10:30])
    assert np.allclose(d[40:, 50:], (g[40:, 50:].astype(np.float32) * 0.25).astype(np.uint8), atol=1)
    b = crop_outside(g, dict(c, outside="blur"), (0.0, 0.0, 0.0))
    assert np.array_equal(b[5:25, 10:30], g[5:25, 10:30]) and b[40:, 50:].std() < 0.5 * g[40:, 50:].std()


def test_a_crop_is_only_in_its_part_and_moves_with_the_grid(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds); plan0 = sb.build_plan(copy.deepcopy(spec), ds)
    p = spec["shots"][1]; p["slice_crop"] = {"x": [20, 60], "y": [30, 90], "outside": "hide", "dim": 0.3, "outline": None}
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert all(("crop" in f) == (f.get("part") == p["id"]) for f in plan.frames)
    assert all("crop" not in f for f in plan0.frames) and "slice_crop" in pj.requires_of(spec)
    sp = {"shots": [copy.deepcopy(p)]}; flip_spec(sp, GRID, ["x"]); bin_spec(sp, 0.5, (24, 160, 128))
    assert sp["shots"][0]["slice_crop"]["x"] == [97, 117] and sp["shots"][0]["slice_crop"]["y"] == [15, 45]


def test_a_crop_is_drawn(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=1.0)
    p["slice_crop"] = {"x": [60, 170], "y": [90, 220], "outside": "hide", "dim": 0.3, "outline": "#f0b41e"}
    spec["shots"] = [p]; f = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == p["id"]][5]
    ren.draw(f, spec, (320, 200))
    pl = ren.slice_actor._own_planes; assert [round(q.GetOrigin()[i], 1) for q, i in zip(pl, (0, 0, 1, 1))] == [59.5, 170.5, 89.5, 220.5]
    assert ren.crop_actor.GetVisibility() and np.allclose(ren.crop_actor.GetProperty().GetColor(), tr.common.hex2rgb("#f0b41e"))
    p["slice_crop"]["outside"] = "dim"; f = dict(f, crop=p["slice_crop"]); ren.draw(f, spec, (320, 200))
    grey = np.asarray(ren.img.point_data["I"]).reshape(ds.shape[1], ds.shape[2])
    assert np.array_equal(grey[100:200, 70:160], ren._slice_grey[100:200, 70:160]) and grey[:50, :40].mean() < ren._slice_grey[:50, :40].mean()
    f = dict(f); f.pop("crop"); ren.draw(f, spec, (320, 200))
    assert not ren.crop_actor.GetVisibility() and np.array_equal(np.asarray(ren.img.point_data["I"]).reshape(grey.shape), ren._slice_grey)


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_drawing_a_region_of_the_slice(window):
    app, win, errors = window
    from tomoreveal import gui_clicks as clk
    win.show_step(win.STEP_MOVIE); pump(app)
    first = win.spec["shots"][0]["id"]; win.select_part(first); win.req = {"at": {"part": first, "u": 0.0}}
    win.prev_timer.stop(); win.do_preview(); pump(app)
    n0, h0 = len(win.spec["shots"]), win.editor.history.pos
    win.clicks.start(clk.SliceRegion(None, first)); win.clicks.boxed(0.35, 0.45, 0.6, 0.7); pump(app)
    p = next(x for x in win.spec["shots"] if x["id"] == win.selected_part)
    assert len(win.spec["shots"]) == n0 + 1 and win.editor.history.pos == h0 + 1
    r = p["slice_region"]; assert r["x"][1] - r["x"][0] > 10 and r["y"][1] - r["y"][0] > 10
    assert p["overlays"] == {"scale_bar": "show"} and p["structures"] == "none" and p["view"]["tilt"] == 0.0
    win.select_part(p["id"]); pump(app)
    assert win.inspector.pages["part"]["page"].minimumSizeHint().width() <= 360
    win.parts_panel.set(p["id"], "slice_region", {"x": [10, 50], "y": [10, 50]}); win.editor.record_pending(); pump(app)
    assert slice_region(win.parts_panel.part(p["id"])) == ((10, 10), (50, 50))
    win.clicks.start(clk.SliceRegion(None, first)); win.clicks.boxed(0.5, 0.5, 0.505, 0.505); pump(app)  # too small
    assert len(win.spec["shots"]) == n0 + 1
    win.editor.undo(); win.editor.undo(); pump(app); assert len(win.spec["shots"]) == n0
    # a crop in the first part: choosing "outside dimmed" asks for a frame
    win.select_part(first); win.req = {"at": {"part": first, "u": 0.0}}; win.prev_timer.stop(); win.do_preview(); pump(app)
    win.parts_panel._set_crop(first, "dim"); assert isinstance(win.clicks.mode, clk.SliceCrop)
    win.clicks.boxed(0.35, 0.45, 0.6, 0.7); pump(app)
    c = win.parts_panel.part(first)["slice_crop"]; assert c["outside"] == "dim" and c["x"][1] > c["x"][0]
    # "Draw it again...": a second frame over the first (review 2026-12-09: a TypeError, both held x and y)
    x0 = list(c["x"]); win.clicks.start(clk.SliceCrop(first, "dim")); win.clicks.boxed(0.4, 0.5, 0.55, 0.65); pump(app)
    c = win.parts_panel.part(first)["slice_crop"]; assert c["x"] != x0 and c["outside"] == "dim"
    win.parts_panel._set_crop(first, outline="#ffffff"); pump(app)
    assert win.parts_panel.part(first)["slice_crop"]["outline"] == "#ffffff"
    win.parts_panel._set_crop(first, "none"); pump(app); assert "slice_crop" not in win.parts_panel.part(first)
    assert not errors, errors
