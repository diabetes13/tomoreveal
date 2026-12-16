"""2026-12-15 (handoff/model-closeup-plan.md step 2): a marker (box / edges / dot / nothing) stands for a model in the
parts it is left out of, so the segmentation gives the context and the box says where the model is until its close-up."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M, orient, render_markers as RM
from tomoreveal import storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

pytest.importorskip("gemmi")


def test_the_box_turns_with_the_model():
    rng = np.random.default_rng(1)
    local = rng.uniform([-10, -4, -2], [10, 4, 2], (500, 3))
    q = orient.normalise(np.array([0.8, 0.3, -0.4, 0.33])); R = orient.matrix(q); c = np.array([50.0, 60.0, 20.0])
    pts = local @ R.T + c
    corners, centre, half = M.box_of(pts, {"centre": list(c), "rot": list(q)})
    assert np.allclose(sorted(half), sorted([10, 4, 2]), atol=0.3)
    back = (pts - centre) @ R  # every point inside the turned box
    assert (np.abs(back) <= half + 1e-6).all()
    assert np.allclose(corners.mean(0), centre)


def test_new_models_get_a_box_and_old_ones_nothing(pdb):
    assert M.new_model(pdb)["marker"] == "box"
    assert M.marker_of({"id": "x"}) == "none" and M.marker_of({"marker": "dot"}) == "dot"
    assert M.marker_of({"marker": "wobbly"}) == "none"


def test_how_much_a_model_is_hidden():
    assert RM.hidden_share({"vis": {"k": 0.4}}, "k") == pytest.approx(0.4)
    assert RM.hidden_share({"e": 0.7, "others": {"each": {"k": "hide"}}}, "k") == pytest.approx(0.7)
    assert RM.hidden_share({"e": 1.0, "others": "grey"}, "k") == 0.0


def _shown(st):
    """Which of the model's marker actors (faces, edges, dot) are drawn."""
    acts = getattr(st.ren, "marker_actors", None)
    return [bool(a.GetVisibility()) for a in next(iter(acts.values()))] if acts else [False] * 3


def test_a_box_where_the_model_is_left_out(studio_with_model):
    st, m = studio_with_model; ds = st.ds
    key = M.key_of(m); spec = tr.default_spec(ds)
    ov = sb.new_part("overview", seconds=1.0); ov["each"] = {key: "hide"}
    ov2 = sb.new_part("overview", seconds=1.0)
    spec["shots"] = [ov, ov2]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    f_out = next(f for f in plan.frames if f["part"] == ov["id"] and (f.get("vis") or {}).get(key, 0) > 0.99)
    f_in = [f for f in plan.frames if f["part"] == ov2["id"]][-1]
    pics = {}
    for kind in ("none", "box", "outline", "dot"):
        spec["models"] = [dict(m, marker=kind)]
        pics[kind] = st.ren.draw(f_out, spec, (320, 180), preview=True); vis = _shown(st)
        assert vis == {"none": [False] * 3, "box": [True, True, False], "outline": [False, True, False],
                       "dot": [False, False, True]}[kind]
    for kind in ("box", "outline", "dot"):
        assert not np.array_equal(pics[kind], pics["none"])
    spec["models"] = [dict(m, marker="box")]
    st.ren.draw(f_out, spec, (320, 180)); assert _shown(st) == [False] * 3  # (2026-12-16: never in the movie)
    st.ren.draw(f_in, spec, (320, 180), preview=True)
    assert _shown(st) == [False] * 3  # (the model itself is drawn there)
    spec["classes"][key]["show"] = False  # (a model switched off has no marker either)
    st.ren.draw(f_out, spec, (320, 180), preview=True); assert _shown(st) == [False] * 3


def test_the_marker_row_and_put_it_where_i_click(window, pdb, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)

    def wait():
        if win.worker is not None and win.worker.isRunning():
            loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    win.show_step(win.STEP_MOVIE); pump(app)
    win.models_box.add_btn.click(); wait()
    win.clicks.end() if win.clicks.mode is not None else None
    m = M.models_of(win.spec)[0]; key = M.key_of(m); mid = m["id"]
    assert m["marker"] == "box"
    win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
    # Put it where I click…: its middle goes to the spot
    assert win._put_btn.toolTip()
    win._put_btn.click(); assert isinstance(win.clicks.mode, gm.PutModel)
    monkeypatch.setattr(win.st.ren, "pick", lambda fx, fy: None)
    monkeypatch.setattr(win.st.ren, "point_under", lambda fx, fy, fast=False: ((40.0, 50.0, 10.0), True))
    h = win.editor.history.pos
    win.clicks.click(0.5, 0.5); wait()
    assert M.find(win.spec, mid)["place"]["centre"] == pytest.approx([40.0, 50.0, 10.0]) and win.clicks.mode is None
    assert win.editor.history.pos == h + 1
    # the marker: one Undo step
    win.select_structure(key); pump(app)
    cb = win._marker_cb; assert cb.toolTip() and cb.currentData() == "box"
    j = cb.findData("dot"); cb.setCurrentIndex(j); cb.activated.emit(j); wait()
    assert M.find(win.spec, mid)["marker"] == "dot" and win.editor.history.pos == h + 2
    win.editor.undo(); wait()
    assert M.find(win.spec, mid)["marker"] == "box"
    assert not errs, errs
