"""PLAN-3.7 Phase 10.1 (R22): cuts as objects: boxes, planes, slabs and wedges that cut some structures only."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, project as pj
from tomoreveal import storyboard as sb
from tomoreveal.parts import bin_spec, flip_spec, merge_settings

GRID = (48, 320, 256)


def test_new_cuts_and_which_are_on():
    box, wedge = cm.new_cut("box", GRID), cm.new_cut("wedge", GRID, applies_to=["k#2"])
    assert box["keep"] == "inside" and box["box"]["z"] is None and wedge["keep"] == "outside" and wedge["angle"] == 90
    spec = {"cuts": [box, wedge], "shots": []}
    assert cm.on_in(spec, {}) == [box["id"], wedge["id"]]
    assert cm.on_in(spec, {"cuts": {"on": [wedge["id"]]}}) == [wedge["id"]]
    assert cm.applies(box, "anything") and cm.applies(wedge, "k#2") and not cm.applies(wedge, "k#1")


def test_boxes_and_planes_along_an_axis_merge_into_the_clip_box_planes():
    a = dict(cm.new_cut("box", GRID), box={"x": [10, 100], "y": None, "z": [5, 40]})
    b = dict(cm.new_cut("plane", GRID, applies_to=["m"]), plane={"point": [0, 50, 0], "normal": [0, -1, 0]})
    c = cm.new_cut("wedge", GRID)
    assert cm.on_gpu(a) and cm.on_gpu(b) and not cm.on_gpu(c) and not cm.on_gpu(dict(a, keep="outside"))
    big = 1e9
    assert cm.gpu_bounds([a, b, c], "m", GRID) == [10, 100, -big, 49.5, 5, 40]  # (a plane keeps the side it faces)
    assert cm.gpu_bounds([b, c], "other", GRID) is None
    # "Keep: the other side" of a plane along an axis (review 2026-12-09: it kept the same side)
    assert cm.gpu_bounds([dict(b, keep="outside")], "m", GRID) == [-big, big, 50.5, big, -big, big]
    assert [x["id"] for x in cm.cpu_cuts([a, b, c], "m")] == [c["id"]]


def wedge_inside(c, pts):
    p, n1, n2 = cm.wedge_planes(c, GRID); f1 = (pts - p) @ n1; f2 = (pts - p) @ n2
    return (np.maximum(f1, f2) <= 0) if c["angle"] <= 180 else (np.minimum(f1, f2) <= 0)


@pytest.mark.parametrize("axes", [["x"], ["y"], ["z"], ["x", "y"], ["x", "y", "z"]])
def test_a_flip_keeps_every_cut_on_the_same_places(axes):
    rng = np.random.default_rng(1); pts = rng.uniform([0, 0, 0], [255, 319, 47], (2000, 3)); n = np.array([256, 320, 48])
    flipped = pts.copy()
    for a in axes:
        i = cm.AXES[a]; flipped[:, i] = n[i] - 1 - flipped[:, i]
    for angle, start, axis in ((90, 0, "z"), (45, 30, "z"), (200, 100, "x"), (60, 250, "y")):
        c = dict(cm.new_cut("wedge", GRID), angle=float(angle), start=float(start), axis=axis, plane={"point": [100, 150, 20], "normal": [1, 0, 0]})
        spec = {"cuts": [c], "shots": []}; before = wedge_inside(c, pts)
        flip_spec(spec, GRID, axes)
        assert (wedge_inside(spec["cuts"][0], flipped) == before).all(), (angle, start, axis)
    b = dict(cm.new_cut("box", GRID), box={"x": [10, 100], "y": [0, 50], "z": None})
    pl = dict(cm.new_cut("plane", GRID), plane={"point": [30, 40, 10], "normal": [0.6, 0.8, 0]})
    spec = {"cuts": [b, pl], "shots": []}; flip_spec(spec, GRID, ["x"])
    assert spec["cuts"][0]["box"]["x"] == [155, 245] and spec["cuts"][1]["plane"]["point"] == [225, 40, 10]
    assert spec["cuts"][1]["plane"]["normal"] == [-0.6, 0.8, 0]


def test_half_size_and_another_grid():
    b = dict(cm.new_cut("box", GRID), box={"x": [10, 101], "y": None, "z": None})
    s = dict(cm.new_cut("slab", GRID), plane={"point": [40, 40, 20], "normal": [1, 0, 0]})
    spec = {"cuts": [b, s], "shots": []}; bin_spec(spec, 0.5, (24, 160, 128))
    assert spec["cuts"][0]["box"]["x"] == [5, 50] and spec["cuts"][1]["plane"]["point"] == [20, 20, 10] and spec["cuts"][1]["width"] == 5
    new = {"classes": {}}; spec.update(classes={}, shots=[], clip=None, z_range=None)
    merge_settings(spec, new, same_grid=False)
    assert spec["cuts"][0]["box"] == {"x": None, "y": None, "z": None} and spec["cuts"][1]["plane"]["point"] is None


def test_frames_carry_cuts_only_when_the_movie_has_them(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    spec = tr.default_spec(st.ds); plan = sb.build_plan(copy.deepcopy(spec), st.ds)
    assert all("cuts" not in f for f in plan.frames) and "cuts" not in pj.requires_of(spec)
    c = cm.new_cut("box", st.ds.shape); spec["cuts"] = [c]
    spec["shots"][0]["cuts"] = {"on": []}
    plan = sb.build_plan(copy.deepcopy(spec), st.ds); first = spec["shots"][0]["id"]
    assert all(f["cuts"] == ([] if f["part"] == first else [c["id"]]) for f in plan.frames if f.get("part"))
    assert "cuts" in pj.requires_of(spec)


def _colour_px(img, rgb, tol=40):
    return int((np.abs(img[..., :3].astype(int) - np.array(rgb)).max(-1) < tol).sum())


def test_a_box_cuts_one_structure_and_a_wedge_cuts_on_the_processor(studio):
    ds, ren = studio.ds, studio.ren
    key = {ds.classes[k]["name"]: (k, ds.classes[k]["key"]) for k in ds.meshes}
    spec = tr.default_spec(ds); plan = sb.build_plan(copy.deepcopy(spec), ds)
    i = next(j for j, f in enumerate(plan.frames) if f["type"] == "overview" and f["phase"] == "main")
    base = ren.draw(plan.frames[i], spec, (320, 180))
    km, mk = key["membrane"]; kv, vk = key["vesicles"]
    mem, ves = tr.common.hex2rgb(spec["classes"][mk]["color"]), tr.common.hex2rgb(spec["classes"][vk]["color"])
    mem = [int(255 * v) for v in mem] if max(mem) <= 1 else mem
    ves = [int(255 * v) for v in ves] if max(ves) <= 1 else ves
    # a box keeping x <= 120 of the membrane only: some membrane goes, the vesicles stay
    sp = copy.deepcopy(spec); sp["cuts"] = [dict(cm.new_cut("box", ds.shape, applies_to=[mk]), box={"x": [0, 120], "y": None, "z": None})]
    img = ren.draw(sb.build_plan(copy.deepcopy(sp), ds).frames[i], sp, (320, 180))
    assert _colour_px(img, mem) < 0.8 * _colour_px(base, mem)
    assert abs(_colour_px(img, ves) - _colour_px(base, ves)) <= 0.1 * _colour_px(base, ves) + 5
    # a wedge on the vesicles: cut on the processor; no point of the drawn surface inside the wedge
    w = dict(cm.new_cut("wedge", ds.shape, applies_to=[vk]), plane={"point": list(ds.meshes[kv].center), "normal": [1, 0, 0]})
    sp = copy.deepcopy(spec); sp["cuts"] = [w]
    ren.draw(sb.build_plan(copy.deepcopy(sp), ds).frames[i], sp, (320, 180))
    m = ren.mesh_of(kv)
    assert m is not ds.meshes[kv] and 0 < m.n_cells < ds.meshes[kv].n_cells
    assert wedge_inside(dict(w, angle=90.0), np.asarray(m.points)).mean() < 0.02  # (only points on the faces)
    assert ren.mesh_of(km) is ds.meshes[km]  # (the membrane is not cut)
    # a box keeping its outside: nothing of the filaments inside it
    kf, fk = key["filaments"]
    o = dict(cm.new_cut("box", ds.shape, applies_to=[fk], keep="outside"), box={"x": [60, 200], "y": [0, 170], "z": None})
    sp = copy.deepcopy(spec); sp["cuts"] = [o]
    ren.draw(sb.build_plan(copy.deepcopy(sp), ds).frames[i], sp, (320, 180))
    pts = np.asarray(ren.mesh_of(kf).points)
    inside = (pts[:, 0] > 60) & (pts[:, 0] < 200) & (pts[:, 1] > 0) & (pts[:, 1] < 170)
    assert inside.mean() < 0.02
    # without cuts the picture is exactly as before
    again = ren.draw(plan.frames[i], spec, (320, 180))
    assert np.array_equal(again, base)


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_cuts_in_the_window(window):
    app, win, errors = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    n0 = win.editor.history.pos
    win.cuts_panel.add("box"); pump(app)
    c = cm.cuts_of(win.spec)[0]
    assert win.inspector.current() == "cut" and win.editor.history.pos == n0 + 1 and c["id"] in win.cuts_panel.rows
    assert win.inspector.pages["cut"]["page"].minimumSizeHint().width() <= 360
    from PySide6 import QtWidgets
    faces = next(b for b in win.inspector.pages["cut"]["page"].findChildren(QtWidgets.QComboBox) if b.findData("pale") >= 0)
    faces.setCurrentIndex(faces.findData("pale")); faces.activated.emit(faces.currentIndex()); win.editor.record_pending(); pump(app)
    assert cm.cuts_of(win.spec)[0]["cap"] == "pale"; win.editor.undo(); pump(app)  # (10.4: one step)
    win.cut_settings.change(lambda c: c.__setitem__("applies_to", ["x#1"])); win.editor.record_pending(); pump(app)
    assert cm.cuts_of(win.spec)[0]["applies_to"] == ["x#1"] and win.editor.history.pos == n0 + 2
    # a part switches it off
    pid = win.spec["shots"][0]["id"]; win.select_part(pid); pump(app)
    win.parts_panel.set(pid, "cuts", {"on": []}); win.editor.record_pending(); pump(app)
    assert cm.on_in(win.spec, win.spec["shots"][0]) == []
    # delete, undo, redo
    win.show_step(win.STEP_STRUCTURES); from tomoreveal.gui_cuts import select_cut
    select_cut(win, c["id"]); pump(app); win.cut_settings.delete(); pump(app)
    assert not cm.cuts_of(win.spec) and win.spec["shots"][0]["cuts"] == {"on": []}
    win.editor.undo(); pump(app); assert len(cm.cuts_of(win.spec)) == 1
    win.editor.undo(); win.editor.undo(); win.editor.undo(); pump(app); assert not cm.cuts_of(win.spec)
    win.editor.redo(); pump(app); assert len(cm.cuts_of(win.spec)) == 1
    assert not errors, errors
