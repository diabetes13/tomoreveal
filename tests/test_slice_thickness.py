"""PLAN-3.7 Phase 10.6 (R30): slice thickness, the mean of neighbouring slices."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import methods, project as pj
from tomoreveal import storyboard as sb
from tomoreveal.explore import grey_slice
from tomoreveal.parts import mean_slice, thickness_of


def test_the_mean_of_neighbouring_slices():
    rng = np.random.default_rng(4); v = rng.normal(size=(12, 20, 30)).astype(np.float32)
    assert mean_slice(v, 5) is not None and np.array_equal(mean_slice(v, 5), v[5])  # one slice: itself
    assert np.allclose(mean_slice(v, 5, 5), np.mean(v[3:8], axis=0))
    assert np.allclose(mean_slice(v, 0, 5), np.mean(v[0:3], axis=0))  # (fewer at the edges)
    assert np.allclose(mean_slice(v, 11, 3), np.mean(v[10:12], axis=0))
    assert np.allclose(mean_slice(v, 7, 3, "x"), np.mean(v[:, :, 6:9], axis=2))
    assert np.allclose(mean_slice(v, 7, 5, "y"), np.mean(v[:, 5:10, :], axis=1))
    assert mean_slice(v, 7, 5).std() < 0.6 * v[7].std()  # less noise
    assert thickness_of({}) == 1 and thickness_of({"style": {"slice_thickness": 5}}) == 5
    assert thickness_of({"style": {"slice_thickness": 5}}, {"slice_thickness": 3}) == 3
    assert thickness_of({"style": {"slice_thickness": 4}}, {"slice_thickness": "x"}) == 1  # (only odd numbers)


def test_frames_carry_the_thickness_only_when_it_is_used(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds)
    assert all("th" not in f for f in sb.build_plan(copy.deepcopy(spec), ds).frames)
    assert "slice_thickness" not in pj.requires_of(spec)
    spec["style"]["slice_thickness"] = 5; spec["shots"][1]["slice_thickness"] = 3
    plan = sb.build_plan(copy.deepcopy(spec), ds); second = spec["shots"][1]["id"]
    assert all(f["th"] == (3 if f.get("part") == second else 5) for f in plan.frames)
    assert "slice_thickness" in pj.requires_of(spec)
    assert np.array_equal(grey_slice(ds, 20, n=5), grey_slice(ds, 20, n=5)) and not np.array_equal(grey_slice(ds, 20, n=5), grey_slice(ds, 20))
    # the methods paragraph says so, with the thickness in nm
    spec["voxel_size"] = 10.0
    text = methods.paragraph(spec, ds, [])
    assert "averaged over 5 neighbouring slices" in text and "(3 slices in some parts)" in text
    spec["style"]["slice_thickness"] = 1
    assert "(averaged over 3 neighbouring slices in some parts)" in methods.paragraph(spec, ds, [])


def test_the_drawn_slice_is_the_mean(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); plan = sb.build_plan(copy.deepcopy(spec), ds)
    f = next(f for f in plan.frames if f["phase"] == "main" and f["slice"] > 0.5)
    base = ren.draw(f, spec, (320, 180)); g1 = ren._slice_grey.copy()
    assert np.array_equal(ren.draw(dict(f, th=1), spec, (320, 180)), base)  # thickness 1: exactly as before
    ren.draw(dict(f, th=5), spec, (320, 180))
    lo, hi = ds.levels(*spec["style"].get("contrast", [1, 99]))
    want = np.clip((np.mean(np.asarray(ds.tomo[max(0, f["k"] - 2):f["k"] + 3], np.float32), axis=0) - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8)
    assert np.array_equal(ren._slice_grey, want) and not np.array_equal(ren._slice_grey, g1)
    assert np.array_equal(ren.draw(f, spec, (320, 180)), base)  # (and back)


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_thickness_in_the_window(window):
    app, win, errors = window
    win.show_step(win.STEP_LOOK); pump(app)
    h0 = win.editor.history.pos
    cb = win.thick_cb; cb.setCurrentIndex(cb.findData(5)); cb.activated.emit(cb.currentIndex()); win.editor.record_pending(); pump(app)
    assert win.spec["style"]["slice_thickness"] == 5 and win.editor.history.pos == h0 + 1
    win.build_controls(); pump(app); assert cb.currentData() == 5
    pid = win.spec["shots"][0]["id"]; win.parts_panel.set(pid, "slice_thickness", 3); win.editor.record_pending(); pump(app)
    plan = sb.build_plan(copy.deepcopy(win.spec), win.st.ds)
    assert {f["th"] for f in plan.frames if f.get("part") == pid} == {3}
    win.select_part(pid); pump(app); assert win.inspector.pages["part"]["page"].minimumSizeHint().width() <= 360
    win.editor.undo(); win.editor.undo(); pump(app); assert "slice_thickness" not in win.spec["style"] or win.spec["style"]["slice_thickness"] == 1
    assert not errors, errors
