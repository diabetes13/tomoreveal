"""2026-12-17, Steps stage 2 (handoff/model-steps-plan.md): a model placed its own way in a part (model_place): the
movie moves, turns and resizes it there smoothly; the renderer moves its actors, box and moving chains; in the window
the box drag and turning write into the step on screen, not the movie's own place."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import model_steps as ms, models as M, orient, parts, project as pj, storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)


def _apply(T, p):
    return np.asarray(T, float)[:3, :3] @ np.asarray(p, float) + np.asarray(T, float)[:3, 3]


def test_places_and_the_matrix_between_them():
    a = {"centre": [10, 20, 30], "rot": [1, 0, 0, 0]}
    b = {"centre": [40, 20, 30], "rot": list(orient.from_matrix(orient.rotation([0, 0, 1], 90))), "scale": 2.0}
    T = ms.transform(a, b)
    assert np.allclose(_apply(T, a["centre"]), b["centre"])  # the middle goes to the new middle
    assert np.allclose(_apply(T, [11, 20, 30]) - b["centre"], 2.0 * orient.rotation([0, 0, 1], 90) @ [1, 0, 0])
    h = ms.between(a, b, 0.5)
    assert h["centre"] == [25, 20, 30] and h["scale"] == pytest.approx(2 ** 0.5)
    assert ms.places_of({"model_place": {"model:x#1": {"centre": [1, 2]}, "model:y#1": {"centre": [1, 2, 3], "rot": "no"}}}) \
        == {"model:y#1": {"centre": [1.0, 2.0, 3.0]}}


def test_a_step_moves_the_model_smoothly_and_the_next_part_brings_it_back(studio_with_model):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m)
    spec = tr.default_spec(ds); spec["models"] = [copy.deepcopy(m)]
    ov = next(p for p in spec["shots"] if p["type"] == "overview"); i = spec["shots"].index(ov)
    fr = sb.Framer(ds.shape, 16 / 9, 30.0, False)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    s1 = parts.new_step(ov, parts.camera_json(fr, [f for f in plan.frames if f.get("part") == ov["id"]][-1]["pose"]))
    home = ms.movie_place(spec, key, ds.shape)
    there = dict(home, centre=[home["centre"][0] + 20, home["centre"][1], home["centre"][2]], scale=1.5)
    s1["model_place"] = {key: there}
    s2 = parts.new_step(s1, dict(s1["step_camera"]))  # (copies the place: the model stays there)
    after = parts.new_part("hold", seconds=1.0, view={"tilt": 30.0, "az": 0.0, "zoom": 1.0})  # (a view: not held)
    spec["shots"][i + 1:i + 1] = [s1, s2, after]
    assert "model_steps" in pj.requires_of(spec) and s2["model_place"] == s1["model_place"]
    frames = sb.build_plan(copy.deepcopy(spec), ds).frames
    of = lambda pid: [f for f in frames if f.get("part") == pid]  # noqa: E731
    assert all("mpl" not in f for f in of(ov["id"]))
    one = of(s1["id"]); T_end = ms.transform(home, there)
    assert np.allclose(one[-1]["mpl"][key], T_end, atol=1e-5)  # held at the step's place
    moved = [float(np.linalg.norm(_apply(f["mpl"][key], home["centre"]) - home["centre"])) if "mpl" in f else 0.0 for f in one]
    n = round(30 * parts.STEP_CHANGE)
    assert moved[:n] == sorted(moved[:n]) and moved[1] < 1.0 and moved[n] == pytest.approx(20.0, abs=1e-3)  # gently there
    assert all(np.allclose(f["mpl"][key], T_end, atol=1e-5) for f in of(s2["id"]))  # (stays in the next step)
    last = of(after["id"])
    assert "mpl" in last[0] and "mpl" not in last[-1]  # the part after goes back to the movie's place, smoothly
    flipped = parts.flip_spec(copy.deepcopy(spec), ds.shape, "x")
    assert flipped["shots"][i + 1]["model_place"][key]["centre"][0] == pytest.approx(ds.shape[2] - 1 - there["centre"][0], abs=1e-2)
    half = parts.bin_spec(copy.deepcopy(spec), 0.5)
    assert half["shots"][i + 1]["model_place"][key]["centre"][1] == pytest.approx(there["centre"][1] * 0.5, abs=1e-2)


def test_the_renderer_puts_the_model_and_its_box_in_the_parts_place(studio_with_model):
    st, m = studio_with_model; ds, ren = st.ds, st.ren; key = M.key_of(m); k = ds.id_of(key)
    spec = tr.default_spec(ds); spec["models"] = [copy.deepcopy(m)]; spec["models"][0]["marker"] = "box"
    f = next(f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["type"] == "overview" and f["phase"] == "main")
    T = np.eye(4); T[:3, 3] = [15, 0, 0]
    ren.draw(dict(f, mpl={key: T.tolist()}), spec, (320, 180), preview=True)
    act = ren.actors[k]
    assert act.GetUserMatrix() is not None and act.GetUserMatrix().GetElement(0, 3) == pytest.approx(15)
    ren.draw(f, spec, (320, 180), preview=True)
    assert act.GetUserMatrix() is None or act.GetUserMatrix().GetElement(0, 3) == pytest.approx(0)
    ren.draw(dict(f, mpl={key: T.tolist()}, mfx={key: {"A": ["fade", 0.5]}}), spec, (320, 180))  # a chain going
    a = ren.chain_actors[(k, "A")]
    assert a.GetUserMatrix().GetElement(0, 3) == pytest.approx(15)


pytest.importorskip("PySide6.QtCore")
from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)
from test_model_box_and_colour_parts import _wait  # noqa: E402
from test_model_box_drag_and_zoom import _model_window  # noqa: E402


def test_dragging_the_box_in_a_step_moves_the_model_there_only(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_boxdrag as bd, gui_steps
    mid, key = _model_window(app, win, pdb, monkeypatch)
    home = copy.deepcopy(M.find(win.spec, mid).get("place"))
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    for p in win.spec["shots"]:  # (the new model is hidden in every part: shown here)
        if isinstance(p.get("each"), dict):
            p["each"].pop(key, None)
    win.editor.commit(); pump(app)
    win.select_part(ov["id"]); pump(app)
    sid = win.editor.next_step(); pump(app)
    win.select_structure(key); pump(app); win.do_preview(); pump(app)
    assert gui_steps.model_step(win) is not None and gui_steps.model_step(win)["id"] == sid
    hs = {n: (w, p) for n, w, p in bd.shown(win, win.prev)}
    f = win.prev.frac(hs["mid"][0])
    assert win.prev.overlay.press(f, None) and win.prev.overlay.drag["mode"] == "box"
    win.prev.overlay.move((f[0] + 0.05, f[1]), None); pump(app)
    win.prev.overlay.release(); _wait(app, win); pump(app)
    assert M.find(win.spec, mid).get("place") == home  # the movie's own place is left alone
    own = ms.places_of(win.parts_panel.part(sid))[key]
    assert np.linalg.norm(np.subtract(own["centre"], (home or ms.movie_place(win.spec, key, win.st.ds.shape))["centre"])) > 1
    win.do_preview(); pump(app)
    fr_ = win.timeline.canvas.plan.frames[win.frame]
    assert fr_["part"] == sid and key in fr_.get("mpl", {})
    from tomoreveal import gui_models as gm
    win.model_turn = mid; d = {}
    gm.turn_drag(win, d, 60, 0); gm.turn_done(win, d); win.model_turn = None; pump(app)
    own2 = ms.places_of(win.parts_panel.part(sid))[key]
    assert own2["centre"] == own["centre"] and abs(own2["rot"][0]) < 0.999  # turned in the step ...
    assert M.find(win.spec, mid).get("place") == home  # ... not in the movie
    assert not errs, errs
