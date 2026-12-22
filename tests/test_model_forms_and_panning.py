"""2026-12-17 (the user: "when i use my middle mouse button to move around it tilts and its glitchy", "different forms
of the model in different scenes, like cartoon, ribbon ... the transition to account for this", "the zoomed in version
looks jagged"): a pan in a close-up moves the close-up, the middle button moves a step's camera; a part draws a model
its own way and the picture dissolves between two forms; round shapes get more sides when there are few of them."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import frame_passes as fp, model_detail as D, models as M, parts, project as pj, storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)


def _spec(st, m):
    spec = tr.default_spec(st.ds); spec["models"] = [copy.deepcopy(m)]
    return spec, M.key_of(m)


def test_a_part_draws_the_model_its_own_way_and_the_change_dissolves(studio_with_model):
    st, m = studio_with_model; ds = st.ds; spec, key = _spec(st, m)
    ov = next(p for p in spec["shots"] if p["type"] == "overview")
    ov["look"] = {"models": {key: "cartoon", "model:nope#1": "bad"}}
    assert fp.model_forms_of(ov) == {key: "cartoon"} and "model_forms" in pj.requires_of(spec)
    h = parts.new_part("hold", seconds=1.0); spec["shots"].insert(spec["shots"].index(ov) + 1, h)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    of = lambda pid: [f for f in plan.frames if f.get("part") == pid]  # noqa: E731
    assert all(f["lk"]["models"] == {key: "cartoon"} for f in of(ov["id"]) + of(h["id"]))  # (a Hold goes on with it)
    # a step after it in sticks: the dissolve takes the whole change, with the camera
    fr = sb.Framer(ds.shape, 16 / 9, 30.0, False)
    s = parts.new_step(ov, parts.camera_json(fr, of(ov["id"])[-1]["pose"]))
    s["look"] = {"models": {key: "sticks"}}; s["step_camera"]["scale"] *= 0.5
    s["step_camera"]["pos"] = [c + 0.5 * (p - c) for c, p in zip(s["step_camera"]["c"], s["step_camera"]["pos"])]
    spec["shots"].insert(spec["shots"].index(h) + 1, s)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    sf = [f for f in plan.frames if f.get("part") == s["id"]]
    change = [f for f in sf if f["phase"] == "transition"]
    assert len(change) == round(30 * parts.STEP_CHANGE)
    assert all(f["lk"]["models"] == {key: "sticks"} and f["lkfrom"]["models"] == {key: "cartoon"} for f in change)
    q = [f["lkq"] for f in change]
    assert q == sorted(q) and q[0] < 0.05 and q[-1] > 0.95
    assert "lkfrom" not in next(f for f in sf if f["phase"] == "main")


def test_the_renderer_draws_the_parts_form_at_any_size(studio_with_model):
    st, m = studio_with_model; ds, ren = st.ds, st.ren; spec, key = _spec(st, m)
    k = next(k for k in ds.classes if ds.classes[k]["kind"] == "model")
    f = next(f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["type"] == "overview" and f["phase"] == "main")
    ren.surface_async = False
    ren.draw(dict(f, lk={"models": {key: "cartoon"}}), spec, (320, 180))  # far away, yet a cartoon
    cart = ren.mesh_of(k)
    assert cart is not ds.meshes[k] and cart is D.ready(dict(ds.model_info[k][0], look=dict(m["look"], close="cartoon")),
                                                        ds.model_info[k][1], "cartoon")
    ren.draw(dict(f, lk={}), spec, (320, 180)); assert ren.mesh_of(k) is ds.meshes[k]
    m2 = copy.deepcopy(m); m2["look"]["close"] = "sticks"; spec["models"] = [m2]  # close up it would be sticks ...
    b = ds.bbox[k]; mid = [(b[2].start + b[2].stop) / 2, (b[1].start + b[1].stop) / 2, (b[0].start + b[0].stop) / 2]
    close = dict(f, pose=dict(f["pose"], c=list(mid), dist=float(np.linalg.norm([x.stop - x.start for x in b]))))
    ren.draw(dict(close, lk={"models": {key: "far"}}), spec, (320, 180))  # ... but this part says "as from afar"
    assert ren.mesh_of(k) is ds.meshes[k]


def test_round_shapes_get_more_sides_when_there_are_few(pdb):
    assert D.sphere_res(1000) == (14, 10) and D.sphere_res(100_000) == (8, 6) and D.sphere_res(10 ** 6) == (6, 4)
    mf = M.read(pdb)
    small = D.sticks(mf)
    assert small.n_cells > len(mf.atoms) * 2 * 14 * 8  # (knobs of 14 x 10, not 6 x 4)
    assert D.cartoon(mf).n_points > sum(len(c) for c in mf.ca) * 8 * 16 * 0.9


pytest.importorskip("PySide6.QtCore")
from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def _drag(win, app, button):
    from PySide6 import QtCore
    P = QtCore.QPointF; nav = win.nav
    assert nav.press((0.5, 0.5), button, QtCore.Qt.NoModifier, P(100, 100))
    for i in range(1, 6):
        nav.move((0.5, 0.5), P(100 + 10 * i, 100 + 4 * i)); pump(app)
    nav.release((0.5, 0.5), P(150, 120)); pump(app)


def test_the_middle_button_moves_a_close_up_a_hold_and_a_step(window):
    from PySide6 import QtCore
    from tomoreveal import gui_steps
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app); win.frame_store.limit_mb(0)
    keys = list(win.spec["classes"]); ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    f = parts.new_part("focus", target={"items": [{"structure": keys[1], "component": 1}]}, motion="none")
    win.editor.insert(f, ov["id"]); pump(app); gui_steps.show_main(win, f["id"]); pump(app)
    main = copy.deepcopy(win.spec["view"]); up0 = win.st.ren.camera_frame()[3]
    _drag(win, app, QtCore.Qt.MiddleButton)
    frame = win.timeline.canvas.plan.frames[win.frame]
    assert win.spec["view"] == main and frame["part"] == f["id"]  # the main view is left alone: no jump to the overview
    assert np.linalg.norm(win.parts_panel.part(f["id"])["view"]["pan"]) > 1
    assert np.allclose(win.st.ren.camera_frame()[3], up0, atol=1e-6)  # (no tilt)
    h = parts.new_part("hold"); win.editor.insert(h, f["id"]); pump(app); gui_steps.show_main(win, h["id"]); pump(app)
    pan0 = list(win.parts_panel.part(f["id"])["view"]["pan"])
    _drag(win, app, QtCore.Qt.MiddleButton)
    assert win.spec["view"] == main and win.parts_panel.part(f["id"])["view"]["pan"] != pan0
    assert win.timeline.canvas.plan.frames[win.frame]["part"] == h["id"]
    win.select_part(h["id"]); pump(app)
    sid = win.editor.next_step(); pump(app)
    cam0 = dict(win.parts_panel.part(sid)["step_camera"])
    _drag(win, app, QtCore.Qt.MiddleButton)  # a step: its own camera moves, and the picture shows it (its first drag
    st_ = win.parts_panel.part(sid)          # adds the change before it)
    assert st_["step_camera"]["c"] != cam0["c"] and win.spec["view"] == main
    fr_ = win.timeline.canvas.plan.frames[win.frame]
    assert fr_["part"] == sid and fr_["phase"] == "main"
    assert not errs, errs


def test_the_model_form_row_of_a_part(window, pdb):
    app, win, errs = window
    from tomoreveal import gui_models
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    m = M.new_model(pdb); win.spec["models"] = [m]; key = M.key_of(m)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); win.select_part(ov["id"]); pump(app)
    cb = win._part_form_cbs[key]
    assert cb.currentData() is None and cb.findData("sticks") >= 0 and cb.toolTip()
    cb.setCurrentIndex(cb.findData("cartoon")); cb.activated.emit(cb.currentIndex()); pump(app)
    assert fp.model_forms_of(win.parts_panel.part(ov["id"])) == {key: "cartoon"}
    win.editor.undo(); pump(app); win.editor.redo(); pump(app)
    assert win._part_form_cbs[key].currentData() == "cartoon"  # (filled again from the part)
    gui_models.set_model_form(win, ov["id"], key, None); pump(app)
    assert "look" not in win.parts_panel.part(ov["id"]) or not win.parts_panel.part(ov["id"])["look"].get("models")
    assert not errs, errs
