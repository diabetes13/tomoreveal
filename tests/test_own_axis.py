"""2026-12-19 (the user: "can I rotate the model through its axis? am I missing it?"): a model turns about its own long
axis in its settings (Turn about its own axis), and in a part (object move axis "own")."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M, objects as O, project
from tomoreveal import storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)
from waiting import wait_for_job

pytest.importorskip("gemmi")



def test_turning_about_its_own_axis_keeps_the_axis_and_the_middle(pdb):
    m = M.new_model(pdb); m["look"]["resolution"] = M.RESOLUTION
    m["place"] = M.put_at([50.0, 60.0, 20.0]); m["place"]["rot"] = [0.9, 0.2, -0.3, 0.25]
    a0 = M.own_axis(m)
    turned = dict(m, place=M.turned_about_own_axis(m, 90.0))
    assert np.allclose(M.own_axis(turned), a0, atol=1e-6) and turned["place"]["centre"] == m["place"]["centre"]
    R0, R1 = M.rot_of(m["place"]), M.rot_of(turned["place"])
    assert not np.allclose(R0, R1, atol=1e-3)
    rel = R1 @ R0.T  # (the change, in the grid: a turn of 90° about the axis)
    ang = np.degrees(np.arccos(np.clip((np.trace(rel) - 1) / 2, -1, 1)))
    assert ang == pytest.approx(90.0, abs=0.01) and np.allclose(rel @ a0, a0, atol=1e-6)
    four = m
    for _ in range(4):
        four = dict(four, place=M.turned_about_own_axis(four, 90.0))
    assert np.allclose(M.rot_of(four["place"]), R0, atol=1e-5)  # (four quarter turns: back where it was)
    stood = dict(m, place=dict(m["place"], on={"structure": "x", "point": [1, 2, 3], "axis": [0, 0, 1], "spin": 0}))
    assert "on" not in M.turned_about_own_axis(stood, 15.0)


def test_a_part_spins_the_model_about_its_own_axis(studio_with_model):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m)
    spec = tr.default_spec(ds); spec["models"] = [m]
    p = sb.new_part("overview", seconds=2.0)
    p["object_move"] = O.new_move([(key, None)], kind="spin", axis="own")
    spec["shots"] = [p]
    assert "own_axis" in project.requires_of(spec)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    fs = [f for f in plan.frames if f.get("om") and f["part"] == p["id"]]
    assert len(fs) > 10
    a = M.own_axis(m, [m]); mid = fs[len(fs) // 2]
    R = np.asarray(mid["om"]["R"], float)
    assert np.allclose(R @ a, a, atol=1e-4) and not np.allclose(R, np.eye(3), atol=1e-2)
    assert spec["shots"][0]["object_move"]["move"]["axis"] == "own"  # (the settings keep "own")
    st.ren.draw(mid, spec, (240, 135))  # (draws)


def test_any_object_has_an_own_axis(demo, needs_3d):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; k = next(k for k in ds.classes if ds.classes[k]["name"] == "membrane")
    a = O.own_axis({}, ds, [(ds.classes[k]["key"], None)])
    assert np.linalg.norm(a) == pytest.approx(1.0)


def test_the_button_turns_the_model(window, pdb, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm, gui_objects
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)

    def wait():
        if win.worker is not None and win.worker.isRunning():
            wait_for_job(win.worker)
        pump(app, 30)
    win.show_step(win.STEP_MOVIE); pump(app)
    win.models_box.add_btn.click(); wait()
    win.clicks.end() if win.clicks.mode is not None else None
    m = M.models_of(win.spec)[0]; key = M.key_of(m); mid = m["id"]
    win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
    btn, by = win._own_turn_btn, win._own_turn_by
    assert btn.toolTip() and by.toolTip() and by.value() == 90
    R0 = M.rot_of(M.find(win.spec, mid)["place"]); a0 = M.own_axis(M.find(win.spec, mid), M.models_of(win.spec))
    h = win.editor.history.pos
    by.setValue(45); btn.click(); wait()
    R1 = M.rot_of(M.find(win.spec, mid)["place"])
    assert win.editor.history.pos == h + 1 and not np.allclose(R0, R1, atol=1e-3)
    assert np.allclose(M.own_axis(M.find(win.spec, mid), M.models_of(win.spec)), a0, atol=1e-5)
    win.editor.undo(); wait()
    assert np.allclose(M.rot_of(M.find(win.spec, mid)["place"]), R0, atol=1e-6)
    # Spin it in this part: the selected part's object move, about its own axis
    pid = next(p["id"] for p in win.spec["shots"] if p["type"] not in ("card", "clip")); win.select_part(pid); win.select_structure(key); pump(app)
    assert win._own_spin_btn.toolTip()
    win._own_spin_btn.click(); wait(); assert not win.parts_panel.part(pid).get("object_move")  # (W-15: a new model is hidden in it)
    gm.set_parts(win, key, {p["id"] for p in win.spec["shots"]}); wait(); win.select_part(pid); win.select_structure(key); pump(app)
    win._own_spin_btn.click(); wait()
    om = win.parts_panel.part(pid)["object_move"]
    assert om["move"] == {**om["move"], "kind": "spin", "axis": "own"} and om["items"][0]["structure"] == key
    assert not errs, errs
