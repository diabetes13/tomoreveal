"""PLAN-3.7 Phase 12 (R6, R32): mesh styles (mesh, mesh over surface, square mesh) and colour by a measurement with a
colour key."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import methods, project as pj
from tomoreveal import storyboard as sb
from tomoreveal import surface_styles as ss


def _ids(ds):
    return {ds.classes[k]["name"]: k for k in ds.meshes}


def _keys(ds):
    return {ds.classes[k]["name"]: ds.classes[k]["key"] for k in ds.meshes}


@pytest.fixture
def data(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def _frame(spec, ds):
    p = sb.new_part("overview", motion="none", seconds=1.0); spec["shots"] = [p]
    return sb.build_plan(copy.deepcopy(spec), ds).frames[5]


def test_square_mesh_lines_lie_on_the_planes_and_face_the_camera(data):
    m = data.meshes[_ids(data)["vesicles"]]
    L = ss.square_lines(m, 4.0)
    assert len(L.pts) > 100 and len(L.pts) % 2 == 0
    # each segment lies in one plane x, y or z = j * 4 (pushed LINE_PUSH outwards along the normal)
    p0, p1 = L.pts[0::2] + ss.LINE_PUSH * L.nrm[0::2], L.pts[1::2] + ss.LINE_PUSH * L.nrm[1::2]
    on = np.zeros(len(p0), bool)
    for a in range(3):
        on |= (np.abs(p0[:, a] / 4 - np.rint(p0[:, a] / 4)) < 0.02) & (np.abs(p1[:, a] / 4 - np.rint(p1[:, a] / 4)) < 0.02)
    assert on.mean() > 0.98
    # the segments kept for a camera above are those on the upper side of the vesicles (inward normals point down there)
    cam = np.array([128.0, 160.0, 1000.0]); keep = L.facing(cam)
    assert 0.3 < keep.mean() < 0.7
    assert L.seg_n[keep][:, 2].mean() < 0 < L.seg_n[~keep][:, 2].mean()
    # hollow vesicles: the inner wall is a second piece of the same object; its lines are left out
    obj = ss.object_of_points(data, _ids(data)["vesicles"], np.asarray(m.points, np.float64))
    inner = ss.inner_walls(m, obj)
    assert 0.1 < inner.mean() < 0.5
    pts = np.asarray(m.points)
    for o in np.unique(obj):  # the inner wall lies inside the outer one
        a_, b_ = pts[(obj == o) & ~inner], pts[(obj == o) & inner]
        if len(b_):
            assert (b_.max(0) - b_.min(0)).max() < (a_.max(0) - a_.min(0)).max()
    L.drop_inner(inner); assert L.inner.any() and not (L.facing(cam) & L.inner).any()
    T = ss.triangle_lines(m, 4.0)
    assert 0 < len(T.pts) // 2 < m.n_cells  # fewer edges than the surface has triangles: thinned


def test_values_of_each_measurement(data):
    ids = _ids(data); kv, km, kp = ids["vesicles"], ids["membrane"], ids["particles"]
    mv, mm = data.meshes[kv], data.meshes[km]
    v, lo, hi = ss.values(data, kv, mv, dict(ss.COLOUR_DEFAULTS, by="height"), 1.0)
    assert np.allclose(v, np.asarray(mv.points)[:, 2]) and (lo, hi) == (0.0, data.shape[0] - 1.0)
    cb = dict(ss.COLOUR_DEFAULTS, by="distance", to=data.classes[kp]["key"], within=15.0)
    v, lo, hi = ss.values(data, km, mm, cb, 1.0, other_mesh=data.meshes[kp])
    assert (lo, hi) == (0.0, 15.0) and v.min() < 3.0 and v.max() == 15.0
    v, lo, hi = ss.values(data, kv, mv, dict(ss.COLOUR_DEFAULTS, by="curvature"), 1.0)
    assert np.median(v) > 0  # balls curve towards the inside: positive
    v, lo, hi = ss.values(data, kv, mv, dict(ss.COLOUR_DEFAULTS, by="size"), 1.0)
    sizes = ss.object_sizes(data, kv, False, 1.0)
    assert (lo, hi) == (min(sizes.values()), max(sizes.values()))
    ids_pt = ss.object_of_points(data, kv, np.asarray(mv.points)); assert (ids_pt > 0).all()
    for i, sz in sizes.items():  # every point of an object has that object's size
        assert np.allclose(v[ids_pt == i], sz)


def test_the_biggest_object_gets_the_top_colour(studio):
    ds, ren = studio.ds, studio.ren
    ids, keys = _ids(ds), _keys(ds); kv = ids["vesicles"]
    spec = tr.default_spec(ds); f = _frame(spec, ds)
    spec["classes"][keys["vesicles"]]["style"] = {"colour_by": {"by": "size"}}
    ren.draw(f, spec, (320, 200))
    act = ren.actors[kv]; cb = act._cb_rgb
    pts = np.asarray(act._cb_for.points); obj = ss.object_of_points(ds, kv, pts)
    sizes = ss.object_sizes(ds, kv, False, ss.nm_per_voxel(spec, ds) or 1.0); big = max(sizes, key=sizes.get)
    small = min(sizes, key=sizes.get)
    top, bottom = ss.lut("viridis")[-1], ss.lut("viridis")[0]
    assert np.allclose(cb[obj == big], top, atol=1e-6) and np.allclose(cb[obj == small], bottom, atol=1e-6)
    assert act.mapper.GetScalarVisibility()  # (the colours are shown: Classic has no baked shadows to carry them)
    key = ren._cb_keys[keys["vesicles"]]; assert ": size (nm)" in key["title"] and key["lo"] < key["hi"]
    r = ren.last_rects["colour_key"]; assert r["shown"]
    spec["classes"][keys["vesicles"]]["style"] = {}
    ren.draw(f, spec, (320, 200))
    assert not ren.last_rects["colour_key"]["shown"] and ren.actors[kv]._cb_rgb is None


def test_mesh_styles_are_drawn_and_put_back(studio):
    ds, ren = studio.ds, studio.ren
    ids, keys = _ids(ds), _keys(ds); kv = ids["vesicles"]
    spec = tr.default_spec(ds); f = _frame(spec, ds)
    base = ren.draw(f, spec, (320, 200))
    pics = {}
    for kind in ("mesh", "mesh_surface", "square_mesh"):
        spec["classes"][keys["vesicles"]]["style"] = {"kind": kind, "line_width": 2}
        pics[kind] = ren.draw(f, spec, (320, 200))
        act = ren.actors[kv]; la = ren.line_actors[id(act)]
        assert la.GetVisibility() and la._pd.n_lines > 0 and la._pd.n_verts == 0
        assert la._pd.n_lines < len(la._lines.pts) // 2  # the far side is left out
        assert not la.GetProperty().GetLighting()
        if kind == "mesh_surface":
            assert act.GetVisibility() and act.GetProperty().GetOpacity() == pytest.approx(ss.SURFACE_OPACITY)
        else:
            assert not act.GetVisibility()  # the lines alone
        assert not np.array_equal(pics[kind], base)
    assert not np.array_equal(pics["mesh"], pics["square_mesh"])
    spec["classes"][keys["vesicles"]]["style"] = {}
    assert np.array_equal(ren.draw(f, spec, (320, 200)), base)
    assert not any(la.GetVisibility() for la in ren.line_actors.values())


def test_mesh_styles_have_no_shadows_or_outlines_and_colours_go_under_shadows(studio):
    ds, ren = studio.ds, studio.ren
    from tomoreveal.look import apply_look
    ids, keys = _ids(ds), _keys(ds); kv, km = ids["vesicles"], ids["membrane"]
    spec = tr.default_spec(ds); f = _frame(spec, ds); apply_look(spec, "soft")
    spec["classes"][keys["vesicles"]]["style"] = {"kind": "mesh"}
    spec["classes"][keys["membrane"]]["style"] = {"colour_by": {"by": "height"}}
    ren.draw(f, spec, (320, 200))
    la = ren.line_actors[id(ren.actors[kv])]
    assert la.GetVisibility() and not ren.actors[kv].GetVisibility()  # no baked shadow on lines; no outline (hidden actor)
    img, _, idmap = ren._id_pass((320, 200))
    assert kv not in idmap.values() and km in idmap.values()
    am = ren.actors[km]
    assert am.mapper.GetScalarVisibility()
    arr = ren._drawn_mesh(km, am).point_data["shade_rgb"].astype(float)  # shadows times the height colours
    cb = am._cb_rgb * 255
    assert np.all(arr <= cb + 1.0) and np.corrcoef(arr[:, 2], cb[:, 2])[0, 1] > 0.5
    spec["classes"][keys["vesicles"]]["style"] = {}; spec["classes"][keys["membrane"]]["style"] = {}
    ren.draw(f, spec, (320, 200))


def test_a_part_style_and_the_project_feature(data):
    keys = _keys(data); spec = tr.default_spec(data)
    a = sb.new_part("overview", motion="none", seconds=1.0); b = sb.new_part("hold", seconds=1.0)
    spec["shots"] = [a, b]
    assert pj.requires_of(spec) == [] and not ss.used(spec)
    before = sb.build_plan(copy.deepcopy(spec), data).frames
    b["look"] = {"styles": {keys["vesicles"]: {"kind": "mesh", "colour_by": {"by": "size"}}}}
    plan = sb.build_plan(copy.deepcopy(spec), data)
    fa = [f for f in plan.frames if f["part"] == a["id"]]; fb = [f for f in plan.frames if f["part"] == b["id"]]
    assert all(not f.get("lk") for f in fa) and fb[-1]["lk"]["styles"][keys["vesicles"]]["kind"] == "mesh"
    assert any(f.get("lkfrom") is not None for f in fb)  # it blends in
    assert len(before) == len(plan.frames)
    assert pj.requires_of(spec) == ["surface_styles"]
    from tomoreveal.look import style_of
    spec["classes"][keys["vesicles"]]["style"] = {"colour_by": {"by": "distance", "to": keys["membrane"], "within": 9}}
    st = style_of(spec, keys["vesicles"], fb[-1]["lk"]["styles"])
    assert st["kind"] == "mesh" and st["colour_by"] == {"by": "size", "to": keys["membrane"], "within": 9}


def test_half_size_keeps_the_spacing_in_nm(data):
    from tomoreveal.parts import bin_spec
    keys = _keys(data); spec = tr.default_spec(data)
    spec["classes"][keys["membrane"]]["style"] = {"kind": "square_mesh", "spacing": 8.0}
    p = sb.new_part("hold", seconds=1.0); p["look"] = {"styles": {keys["vesicles"]: {"kind": "mesh", "spacing": 4.0}}}
    spec["shots"] = [p]
    bin_spec(spec, 0.5)
    assert spec["classes"][keys["membrane"]]["style"]["spacing"] == 4.0 and p["look"]["styles"][keys["vesicles"]]["spacing"] == 2.0


def test_methods_say_what_the_colours_show(data):
    keys = _keys(data); spec = tr.default_spec(data)
    spec["classes"][keys["vesicles"]]["style"] = {"colour_by": {"by": "size"}}
    spec["classes"][keys["membrane"]]["style"] = {"colour_by": {"by": "distance", "to": keys["particles"], "within": 25}}
    text = methods.paragraph(spec, data)
    lo, hi = min(ss.object_sizes(data, _ids(data)["vesicles"], False, 1.0).values()), \
        max(ss.object_sizes(data, _ids(data)["vesicles"], False, 1.0).values())
    assert f"Colours of vesicles show the size of each object (the mean of the two longest sides of its box along X, Y and Z) ({lo:.0f}–{hi:.0f} nm, viridis colour ramp)." in text
    assert "Colours of membrane show the distance to particles (0–25 nm, viridis colour ramp)." in text
    assert "Colours of" not in methods.paragraph(tr.default_spec(data), data)


def test_saved_looks_keep_the_styles_by_name(data):
    pytest.importorskip("PySide6.QtCore")
    from tomoreveal.gui_presets import apply_preset, preset_of
    keys = _keys(data); spec = tr.default_spec(data)
    spec["classes"][keys["membrane"]]["style"] = {"kind": "square_mesh", "colour_by": {"by": "distance", "to": keys["particles"]}}
    p = preset_of(spec)
    assert p["styles"]["membrane"]["colour_by"]["to"] == "particles"
    other = tr.default_spec(data); apply_preset(other, p)
    assert other["classes"][keys["membrane"]]["style"]["kind"] == "square_mesh"
    assert other["classes"][keys["membrane"]]["style"]["colour_by"]["to"] == keys["particles"]


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_style_and_colour_rows_in_the_window(window):
    app, win, errors = window
    from PySide6 import QtWidgets as QtW
    ds = win.st.ds; kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    h0 = win.editor.history.pos
    win.select_structure(kv); pump(app)
    rows = win._style_rows[kv]; kind, by = rows["kind"], rows["by"]
    kind.setCurrentIndex(kind.findData("square_mesh")); kind.activated.emit(kind.currentIndex()); win.editor.record_pending(); pump(app)
    assert win.spec["classes"][kv]["style"]["kind"] == "square_mesh"
    by.setCurrentIndex(by.findData("size")); by.activated.emit(by.currentIndex()); win.editor.record_pending(); pump(app)
    assert win.spec["classes"][kv]["style"]["colour_by"]["by"] == "size"
    win.do_preview(); pump(app)
    assert win.st.ren.last_rects["colour_key"]["shown"]
    page = win.inspector.pages["structure"]["page"] if isinstance(win.inspector.pages.get("structure"), dict) else None
    for w in [rows["opts"], rows["colour"]] + ([page] if page is not None else []):
        assert w.minimumSizeHint().width() <= 360
    spin = next(s for s in rows["opts"].findChildren(QtW.QDoubleSpinBox))
    spin.setValue(6.0); win.editor.record_pending(); pump(app)
    assert win.spec["classes"][kv]["style"]["spacing"] == pytest.approx(6.0 / ss.nm_per_voxel(win.spec, ds))
    # a part's own style
    pid = win.spec["shots"][0]["id"]; win.select_part(pid); pump(app)
    ps = win.parts_panel._part_style; ps["which"].setCurrentIndex(ps["which"].findData(kv)); ps["which"].activated.emit(ps["which"].currentIndex())
    ps["kind"].setCurrentIndex(ps["kind"].findData("mesh")); ps["kind"].activated.emit(ps["kind"].currentIndex())
    win.editor.record_pending(); pump(app)
    assert win.parts_panel.part(pid)["look"]["styles"][kv] == {"kind": "mesh"}
    assert "colour_key" in win.overlay_controls.rows
    while win.editor.history.pos > h0:
        win.editor.undo()
    pump(app)
    assert not (win.spec["classes"][kv].get("style") or {}) and not (win.parts_panel.part(pid).get("look") or {}).get("styles")
    assert not errors, errors
