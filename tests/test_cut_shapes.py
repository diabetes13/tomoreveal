"""2026-12-13: + Add cut offers boxes and wedges. "Half" and "Thin slab" are boxes (a plane, a slab), and a box can be
tilted (`cut["tilted"]` = {tilt, turn}: around X, then around Z, through its middle), so planes and slabs at any angle
are boxes too. Tilted boxes are cut on the processor; older plane and slab cuts still work."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, project as pj, storyboard as sb
from tomoreveal.parts import flip_spec

GRID = (60, 200, 300)  # nz, ny, nx


def local(c, pts, grid=GRID):
    m, R, bd = cm.box_frame(c, grid); q = (np.asarray(pts, float) - m) @ (R if R is not None else np.eye(3))
    return np.all([(q[:, i] >= bd[i][0] - 1e-6) & (q[:, i] <= bd[i][1] + 1e-6) for i in range(3)], axis=0)


def test_new_boxes_and_what_is_offered():
    assert [k for k, _ in cm.OFFERED] == ["box", "half", "thin", "wedge"] and cm.OFFERED_SHAPES == ("box", "wedge")
    h, t = cm.new_cut("half", GRID), cm.new_cut("thin", GRID)
    assert h["shape"] == t["shape"] == "box" and h["keep"] == t["keep"] == "inside"
    assert h["box"] == {"x": [150, 299], "y": None, "z": None} and t["box"]["x"] == [145, 155]
    assert cm.on_gpu(h) and cm.box_turn(h) is None
    tilted = dict(h, tilted={"tilt": 30, "turn": 0})
    assert not cm.on_gpu(tilted) and cm.box_turn(tilted) == (30.0, 0.0)
    assert cm.box_turn(dict(h, tilted={"tilt": 0, "turn": 0})) is None and cm.box_turn(dict(h, tilted={"tilt": "x"})) is None
    assert cm.cpu_key([h], GRID) != cm.cpu_key([tilted], GRID)
    assert [n for n, _p, _d in cm.handles(tilted, GRID)] == ["all"] and len(cm.handles(h, GRID)) == 7
    assert "tilted_boxes" in pj.requires_of({"cuts": [tilted]}) and "tilted_boxes" not in pj.requires_of({"cuts": [h]})


def test_rotation_turns_the_box_around_its_middle():
    c = dict(cm.new_cut("box", GRID), box={"x": [100, 200], "y": [50, 150], "z": [10, 50]}, tilted={"tilt": 0, "turn": 90})
    m, R, bd = cm.box_frame(c, GRID)
    assert np.allclose(R @ [1, 0, 0], [0, 1, 0]) and np.allclose(m, [150, 100, 30])
    m, R, bd = cm.box_frame(dict(cm.new_cut("half", GRID), tilted={"tilt": 10, "turn": 0}), GRID)  # around its face
    assert np.allclose(m, [149.5, 99.5, 29.5]) and bd[0] == [0.0, cm.BIG] and bd[1] == [-cm.BIG, cm.BIG]
    # turned 90° around Z: its x side (101 voxels) now runs along Y
    assert local(c, [[150, 100 + 50, 30]])[0] and not local(c, [[150 + 52, 100, 30]])[0]
    half = dict(cm.new_cut("half", GRID), tilted={"tilt": 0, "turn": 45})  # a plane at 45°: open on its other sides
    assert local(half, [[290, 0, 0], [299, 199, 59]]).all() and not local(half, [[0, 199, 30]])[0]


@pytest.mark.parametrize("axes", [["x"], ["y"], ["z"], ["x", "y"], ["x", "y", "z"]])
def test_a_flip_keeps_a_tilted_box_on_the_same_voxels(axes):
    c = dict(cm.new_cut("box", GRID), box={"x": [100, 220], "y": [40, 120], "z": [5, 40]}, tilted={"tilt": 25, "turn": -35})
    spec = {"cuts": [copy.deepcopy(c)], "shots": []}
    flip_spec(spec, GRID, axes)
    f = spec["cuts"][0]
    rng = np.random.default_rng(3); pts = rng.uniform([0, 0, 0], [299, 199, 59], (4000, 3))
    mirrored = pts.copy(); n = {"x": 300, "y": 200, "z": 60}
    for a in axes:
        i = cm.AXES[a]; mirrored[:, i] = n[a] - 1 - mirrored[:, i]
    assert np.array_equal(local(c, pts), local(f, mirrored))


def test_a_tilted_box_cuts_on_the_processor(studio):
    ds, ren = studio.ds, studio.ren
    key = {ds.classes[k]["name"]: (k, ds.classes[k]["key"]) for k in ds.meshes}
    km, mk = key["membrane"]; spec = tr.default_spec(ds); plan = sb.build_plan(copy.deepcopy(spec), ds)
    i = next(j for j, f in enumerate(plan.frames) if f["type"] == "overview" and f["phase"] == "main")
    nz, ny, nx = ds.shape
    c = dict(cm.new_cut("box", ds.shape, applies_to=[mk]),
             box={"x": [nx // 4, 3 * nx // 4], "y": [ny // 4, 3 * ny // 4], "z": None}, tilted={"tilt": 0, "turn": 30})
    sp = copy.deepcopy(spec); sp["cuts"] = [c]
    ren.draw(sb.build_plan(copy.deepcopy(sp), ds).frames[i], sp, (320, 180))
    m = ren.mesh_of(km); pts = np.asarray(m.points)
    assert m is not ds.meshes[km] and 0 < m.n_cells < ds.meshes[km].n_cells
    m_, R, bd = cm.box_frame(c, ds.shape); q = (pts - m_) @ R
    grow = [[a - 1.0, b + 1.0] for a, b in bd]  # (points on the cut faces)
    assert np.all([(q[:, j] >= grow[j][0]) & (q[:, j] <= grow[j][1]) for j in range(3)])
    straight = dict(c); straight.pop("tilted")
    assert not local(straight, pts, ds.shape).all()  # turned: not the straight box
    o = dict(c, keep="outside"); sp["cuts"] = [o]
    ren.draw(sb.build_plan(copy.deepcopy(sp), ds).frames[i], sp, (320, 180))
    q = (np.asarray(ren.mesh_of(km).points) - m_) @ R
    shrink = [[a + 1.0, b - 1.0] for a, b in bd]
    assert not np.all([(q[:, j] > shrink[j][0]) & (q[:, j] < shrink[j][1]) for j in range(3)], axis=0).any()


def test_a_cut_that_takes_a_whole_structure_away_draws_with_soft_shadows(studio):
    from tomoreveal.look import apply_look
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); apply_look(spec, "soft")
    k = next(iter(ds.meshes)); key = ds.classes[k]["key"]; nz, ny, nx = ds.shape
    far = [[nx + 50, ny + 50, nz + 50]]  # a tilted box far outside: nothing of the structure is inside it
    c = dict(cm.new_cut("box", ds.shape, applies_to=[key]), box={"x": [0, 1], "y": [0, 1], "z": [0, 1]},
             tilted={"tilt": 5, "turn": 5})
    assert not local(c, far, ds.shape)[0]
    sp = copy.deepcopy(spec); sp["cuts"] = [c]
    f = next(f for f in sb.build_plan(copy.deepcopy(sp), ds).frames if f["type"] == "overview" and f["phase"] == "main")
    img = ren.draw(f, sp, (320, 180))
    assert img.shape[:2] == (180, 320) and ren.mesh_of(k).n_points == 0


QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtWidgets  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_the_window_offers_boxes_and_tilts_them(window):
    app, win, errors = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    assert [a.text() for a in win.cuts_panel.add_btn.menu().actions() if a.text()] == \
        [t for _, t in cm.OFFERED] + ["Draw a box on the picture..."]
    win.cuts_panel.actions["half"].trigger(); pump(app)
    c = cm.cuts_of(win.spec)[-1]; assert c["shape"] == "box" and c["box"]["y"] is None and "(half)" in c["name"]
    page = win.inspector.pages["cut"]["page"]
    shape = next(b for b in page.findChildren(QtWidgets.QComboBox) if b.findData("wedge") >= 0)
    assert [shape.itemData(j) for j in range(shape.count())] == ["box", "wedge"]
    tilt = next(s for s in page.findChildren(QtWidgets.QSpinBox) if s.toolTip().startswith("Tilts the box"))
    tilt.setValue(20); win.editor.record_pending(); pump(app)
    assert cm.find(win.spec, c["id"])["tilted"] == {"tilt": 20.0, "turn": 0.0}
    assert page.minimumSizeHint().width() <= 360
    win.spec["cuts"].append(cm.new_cut("slab", win.st.ds.shape)); win.editor.commit(); pump(app)  # an older slab
    from tomoreveal.gui_cuts import select_cut
    select_cut(win, win.spec["cuts"][-1]["id"]); pump(app)
    shape = next(b for b in page.findChildren(QtWidgets.QComboBox) if b.findData("wedge") >= 0)
    assert shape.currentData() == "slab" and "(older)" in shape.currentText()
    assert not errors, errors
