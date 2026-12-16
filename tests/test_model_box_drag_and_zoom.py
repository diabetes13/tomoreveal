"""2026-12-16 (the user's list): a model's box is moved and resized in the picture (place["scale"]); + Add a part ▸
Zoom into a model, with the model fading in while zooming or after the zoom; the zoom-in's scale bar follows the zoom."""
import copy

import numpy as np
import pytest

from tomoreveal import models as M
from tomoreveal import overlays as ov
from tomoreveal import storyboard as sb
from test_model_box_and_colour_parts import _wait
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_scale_makes_the_model_bigger_about_its_middle(pdb):
    mf = M.read(pdb); P = np.asarray(M.drawn(mf, {}).points)
    a = M.to_grid(P, mf, {"centre": [50, 50, 20]}, 10.0); b = M.to_grid(P, mf, {"centre": [50, 50, 20], "scale": 2.0}, 10.0)
    assert np.ptp(b, axis=0) == pytest.approx(2 * np.ptp(a, axis=0), rel=1e-6)
    assert M.from_grid(b, mf, {"centre": [50, 50, 20], "scale": 2.0}, 10.0) == pytest.approx(P, abs=1e-6)
    assert M.scale_of({}) == 1.0 and M.scale_of({"scale": "x"}) == 1.0 and M.scale_of({"scale": 1e9}) == M.SCALE_MAX
    assert "scale" not in M.stand_on(mf, {}, [10, 10, 10], [0, 0, 1], 10.0)
    assert M.stand_on(mf, {}, [10, 10, 10], [0, 0, 1], 10.0, scale=3.0)["scale"] == 3.0


def test_a_model_made_small_is_still_inside_the_volume(pdb):
    """The user's report: shrinking a model said it was outside the volume (a thin model fell between the voxels)."""
    mf = M.read(pdb)
    for sc in (1.0, 0.3, 0.1, M.SCALE_MIN):
        crop, off = M.voxel_mask(mf, {}, {"centre": [50, 50, 20], "scale": sc}, 10.0, (40, 100, 100))
        assert crop is not None and crop.any(), sc
        assert all(0 <= o for o in off)


def _model_window(app, win, pdb, monkeypatch):
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)
    win.show_step(win.STEP_MOVIE); pump(app)
    win.models_box.add_btn.click(); _wait(app, win)
    win.clicks.end(); pump(app)
    m = M.models_of(win.spec)[0]; key = M.key_of(m)
    win.select_structure(key); pump(app); win.do_preview(); pump(app)
    return m["id"], key


def test_drag_inside_the_box_moves_the_model_and_a_corner_resizes_it(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_boxdrag as bd
    mid, key = _model_window(app, win, pdb, monkeypatch)
    assert bd.selected(win) is not None
    hs = {n: (w, p) for n, w, p in bd.shown(win, win.prev)}
    assert len(hs) == 9
    kk = win.st.ds.id_of(key); c0 = np.asarray(win.st.ren._marker_shape(kk)[1], float)  # (a new model: no place yet)
    mid_w = hs["mid"][0]; f = win.prev.frac(mid_w)
    h = win.editor.history.pos
    assert win.prev.overlay.press(f, None) and win.prev.overlay.drag["mode"] == "box"
    f2 = (f[0] + 0.05, f[1]); win.prev.overlay.move(f2, None); pump(app)
    assert kk in win.st.ren.model_live  # (shown at once, before the release)
    win.prev.overlay.release(); _wait(app, win)
    c1 = np.asarray(M.find(win.spec, mid)["place"]["centre"], float)
    assert np.linalg.norm(c1 - c0) > 1.0 and win.editor.history.pos == h + 1 and not win.st.ren.model_live
    # a corner dragged away from the middle: bigger (one Undo step), the box follows when it is placed again
    win.select_structure(key); win.do_preview(); pump(app)
    hs = {n: (w, p) for n, w, p in bd.shown(win, win.prev)}
    half0 = win.st.ren._marker_shape(kk)[2]
    cw, mw = hs["c7"][0], hs["mid"][0]
    fa = win.prev.frac(cw); fm = win.prev.frac(mw)
    assert win.prev.overlay.press(fa, None) and win.box_drag.drag["kind"] == "corner"
    fb = (fm[0] + 2.0 * (fa[0] - fm[0]), fm[1] + 2.0 * (fa[1] - fm[1]))
    win.prev.overlay.move(fb, None); pump(app); win.prev.overlay.release(); _wait(app, win)
    sc = M.scale_of(M.find(win.spec, mid)["place"])
    assert 1.5 < sc < 2.5 and win.editor.history.pos == h + 2
    assert win._model_size.value() == pytest.approx(sc, abs=0.01)
    half1 = win.st.ren._marker_shape(win.st.ds.id_of(key))[2]
    assert np.max(half1) == pytest.approx(sc * np.max(half0), rel=0.1)
    # much smaller: still placed (no "outside the volume"), its box shrinks with it
    win.select_structure(key); win.do_preview(); pump(app)
    hs = {n: (w, p) for n, w, p in bd.shown(win, win.prev)}
    fa = win.prev.frac(hs["c7"][0]); fm = win.prev.frac(hs["mid"][0])
    assert win.prev.overlay.press(fa, None)
    fb = (fm[0] + 0.1 * (fa[0] - fm[0]), fm[1] + 0.1 * (fa[1] - fm[1]))
    win.prev.overlay.move(fb, None); pump(app); win.prev.overlay.release(); _wait(app, win)
    assert M.scale_of(M.find(win.spec, mid)["place"]) < 0.5 * sc
    assert mid not in win.st.model_notes and win.st.ds.id_of(key) is not None
    # Undo while the model is placed again: the placing starts only once the panels are filled
    win.editor.undo(); _wait(app, win)
    assert M.scale_of(M.find(win.spec, mid)["place"]) == pytest.approx(sc, abs=1e-3)
    # typed: Real size puts it back
    win._model_size.setValue(1.0); win._model_size.editingFinished.emit(); _wait(app, win)
    assert "scale" not in M.find(win.spec, mid)["place"]
    assert not errs, errs


def test_zoom_into_a_model_menu_and_zoom_first(window, pdb, monkeypatch):
    app, win, errs = window
    mid, key = _model_window(app, win, pdb, monkeypatch)
    from tomoreveal.gui_gallery import PartGallery
    g = win.findChildren(PartGallery)[0]
    g.sync(); assert g.entries["model"].isEnabled()
    sub = g.subs["model"]; sub.aboutToShow.emit()
    acts = [a for a in sub.actions() if a.text()]
    assert [a.text() for a in acts] == ["Fades in while zooming", "Zoom first, then it fades in"] and all(a.toolTip() for a in acts)
    n = len(win.spec["shots"]); acts[1].trigger(); _wait(app, win)
    assert len(win.spec["shots"]) == n + 1
    p = next(q for q in win.spec["shots"] if q.get("swap"))
    assert sb.zoom_order(p) == "first" and p["push"]["until"] == sb.ZOOM_FIRST_PUSH
    assert p["overlays"]["scale_bar"] == "show"
    # the part's settings: When = After the zoom; switching back is one Undo step
    from PySide6 import QtWidgets as QtW
    win.select_part(p["id"]); pump(app)
    when = win.findChild(QtW.QComboBox, "swap_when"); assert when is not None and when.currentData() == "first"
    h = win.editor.history.pos
    when.setCurrentIndex(when.findData("together")); win.editor.record_pending(); pump(app)
    q = win.parts_panel.part(p["id"])
    assert sb.zoom_order(q) == "together" and "until" not in q["push"] and win.editor.history.pos == h + 1
    assert not errs, errs


def test_zoom_first_frames_push_then_fade(studio):
    import tomoreveal as tr
    ds = studio.ds; spec = tr.default_spec(ds)
    kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    part = sb.focus_shot({"items": [{"structure": kv, "component": None}]}, "x", motion="none", seconds=8.0,
                         push={"on": True, "start": 0.15, "end": 1.6})
    part["swap"] = {"out": [], "in": [kv], "at": list(sb.SWAP_AT)}
    spec["shots"] = [part]
    first = copy.deepcopy(spec); first["shots"][0]["swap"], first["shots"][0]["push"] = sb.with_zoom_order(part, "first")

    def track(sp):
        plan = sb.build_plan(copy.deepcopy(sp), ds)
        main = [f for f in plan.frames if f.get("phase") == "main"]
        return [f["pose"]["dist"] for f in main], [(f.get("vis") or {}).get(kv, 0.0) for f in main]
    d0, v0 = track(spec); d1, v1 = track(first)
    half = len(d1) // 2
    assert d1[half + 2] == pytest.approx(d1[-1], rel=1e-3) and d0[half] > d0[-1] * 1.05  # zoomed in by half way
    assert v1[int(0.5 * len(v1))] > 0.95 and v1[-1] < 0.05  # hidden until the zoom is done, then shown
    assert v0[int(0.5 * len(v0))] < v1[int(0.5 * len(v1))]


def test_the_scale_bar_follows_a_zoom_in(studio):
    import tomoreveal as tr
    ds = studio.ds; spec = tr.default_spec(ds)
    kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    part = sb.focus_shot({"items": [{"structure": kv, "component": None}]}, "x", motion="none", seconds=8.0,
                         push={"on": True, "start": 0.15, "end": 1.6})
    spec["shots"] = [part]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    bars = [f.get("bar_nm") for f in plan.frames if f.get("phase") == "main"]
    assert len(set(bars)) > 1 and bars[-1] < bars[0]  # shorter lengths as the camera comes closer
    W, H = spec["output"]["size"]; fr = sb.Framer(ds.shape, W / H, float(spec["style"].get("fov", 30)), bool(spec["style"].get("ortho")))
    vox = ov.voxel_size(spec, ds)
    for f in plan.frames:
        if f.get("phase") == "main":
            px = ov.px_per_voxel(f["pose"], H, fr.fov, fr.ortho) * f["bar_nm"] * 10.0 / vox
            assert 0.05 * W <= px <= 0.36 * W
    assert ov.zooms_in(part) and not ov.zooms_in(sb.new_part("overview"))


# ---- 2026-12-16, the user's second try

def test_a_model_outside_the_tomogram_still_shows_and_a_zoom_frames_it(studio_with_model):
    st, m = studio_with_model; ds = st.ds
    far = dict(m, place=dict(m["place"], centre=[60.0, 60.0, ds.shape[0] + 30.0], scale=0.2)); far.pop("marker", None)
    far["place"].pop("on", None)
    st.set_models([far], ds.vox, log=lambda *a: None)
    key = M.key_of(far); k = st.ds.id_of(key)
    assert far["id"] not in st.model_notes and k is not None  # (no "outside the volume": drawn from its own surface)
    b = np.asarray(st.ds.meshes[k].bounds).reshape(3, 2)
    lo, hi = st.ds.target_box({"class": key, "component": None})
    assert np.all(lo <= b[:, 0]) and np.all(hi >= b[:, 1]) and np.all(hi - lo < 1.3 * (b[:, 1] - b[:, 0]) + 3.1)


def test_the_flight_into_a_zoom_ends_where_the_push_in_starts(studio):
    import tomoreveal as tr
    ds = studio.ds; spec = tr.default_spec(ds)
    kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    part = sb.focus_shot({"items": [{"structure": kv, "component": None}]}, "x", motion="none", seconds=6.0,
                         push={"on": True, "start": 0.15, "end": 1.6})
    spec["shots"] = [sb.new_part("overview", seconds=2.0), part]
    fr = sb.build_plan(copy.deepcopy(spec), ds).frames
    i = next(j for j, f in enumerate(fr) if f["part"] == part["id"] and f.get("phase") == "main")
    d = [f["pose"]["dist"] for f in fr]
    assert d[i - 1] == pytest.approx(d[i], rel=0.08)  # (it went all the way in, then jumped out)


def test_removing_a_model_takes_its_zoom_in_and_a_locked_part_hides_a_new_model(window, pdb, monkeypatch):
    app, win, errs = window
    win.editor.lock_all(True); pump(app)
    mid, key = _model_window(app, win, pdb, monkeypatch)
    assert all((p.get("each") or {}).get(key) == "hide" for p in win.spec["shots"] if p.get("on", True))  # (locked too)
    win.editor.lock_all(False); pump(app)
    win.editor.zoom_to_model(mid); _wait(app, win)
    n = len(win.spec["shots"])
    from tomoreveal import gui_models as gm
    gm.remove(win, mid); _wait(app, win)
    assert len(win.spec["shots"]) == n - 1
    assert not any(key in json_of(p) for p in win.spec["shots"])
    win.editor.undo(); _wait(app, win)
    assert len(win.spec["shots"]) == n and M.find(win.spec, mid) is not None
    assert not errs, errs


def json_of(p):
    import json
    return json.dumps(p)


def test_a_locked_part_gives_a_free_view_while_the_model_is_edited(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_fresh
    mid, key = _model_window(app, win, pdb, monkeypatch)
    win.editor.lock_all(True); win.select_structure(key); pump(app)
    views = json_of([p.get("view") for p in win.spec["shots"]]) + json_of(win.spec["view"])
    win.on_drag(40, 10); win.on_release(); pump(app)
    assert gui_fresh.on(win)  # (the model's settings open over a locked part: a free view)
    assert json_of([p.get("view") for p in win.spec["shots"]]) + json_of(win.spec["view"]) == views
    win.select_part(win.spec["shots"][0]["id"]); pump(app); win.prev.repaint(); pump(app)
    assert not gui_fresh.on(win)
    assert not errs, errs


def test_a_model_is_kept_inside_the_volume():
    lo, hi = np.array([-5.0, -5, -10]), np.array([5.0, 5, 10])  # (a box 10 x 10 x 20 voxels at its real size)
    shape = (30, 100, 100)  # z y x
    p = {"centre": [50.0, 50.0, 15.0], "rot": [1, 0, 0, 0]}
    assert M.kept_inside(p, lo, hi, shape) is p  # (inside: left as it is)
    q = M.kept_inside(dict(p, centre=[50.0, 50.0, 40.0]), lo, hi, shape)  # (above the top)
    C = M.corners_at(q, lo, hi); assert C.max(0)[2] <= 29 + 1e-6 and C.min(0)[2] >= 0
    big = M.kept_inside(dict(p, scale=3.0), lo, hi, shape)  # (60 voxels tall in a 30-slice volume: made smaller)
    C = M.corners_at(big, lo, hi); assert M.scale_of(big) < 1.5 and C.min(0)[2] >= -1e-6 and C.max(0)[2] <= 29 + 1e-6


def test_dragging_the_box_stops_at_the_edge_of_the_volume(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_boxdrag as bd
    mid, key = _model_window(app, win, pdb, monkeypatch)
    hs = {n: (w, p) for n, w, p in bd.shown(win, win.prev)}
    f = win.prev.frac(hs["mid"][0])
    assert win.prev.overlay.press(f, None)
    win.prev.overlay.move((f[0] + 3.0, f[1] - 3.0), None); pump(app); win.prev.overlay.release(); _wait(app, win)
    kk = win.st.ds.id_of(key); C = np.asarray(win.st.ren._marker_shape(kk)[0], float)
    lo, hi = M.grid_limits(win.st.ds.shape)
    assert np.all(C.min(0) >= lo - 0.6) and np.all(C.max(0) <= hi + 0.6)
    # typed much bigger than the volume: made to fit
    win.select_structure(key); pump(app)
    win._model_size.setValue(M.SCALE_MAX); win._model_size.editingFinished.emit(); _wait(app, win)
    C = np.asarray(win.st.ren._marker_shape(win.st.ds.id_of(key))[0], float)
    assert np.all(C.min(0) >= lo - 0.6) and np.all(C.max(0) <= hi + 0.6)
    assert not errs, errs
