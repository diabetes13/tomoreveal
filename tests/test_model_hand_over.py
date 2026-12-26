"""Fix set 5, batch 4 (W-06, W-10): removing a model leaves the ones that follow it where they are, locked steps too; a
click in and out of a place box changes nothing, and a number typed in one leaves the others exact."""
import copy
from types import SimpleNamespace

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import edits, methods, model_steps as ms, models as M, storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_review_fixes import _of, _plan, _step_after, _with_model

AT = {"centre": [40.0, 60.0, 20.0], "rot": [0.8, 0.6, 0.0, 0.0], "scale": 1.5}


def remove(spec, mid):
    """gui_models.remove without a window; returns the spec before."""
    from tomoreveal import gui_models as gm
    old = copy.deepcopy(spec); done = []
    gm.remove(SimpleNamespace(spec=spec, editor=SimpleNamespace(commit=lambda: done.append(1)), say=lambda *a: None), mid)
    assert done == [1]  # (one Undo step)
    return old


@pytest.fixture
def two(studio_with_model):
    """A leader fitted into something, two followers (one with a place of its own from before), and a step with a place."""
    st, ds, m, key, spec, a, there = _with_model(studio_with_model)
    lead = M.find(spec, m["id"]); lead["place"] = {**AT, "fit": {"structure": "labels:x#1", "fits": [1]}}
    f1 = dict(copy.deepcopy(m), id="foll1", follow=m["id"], place=None); f2 = dict(copy.deepcopy(m), id="foll2", follow=m["id"])
    f2["place"] = {"centre": [1.0, 2.0, 3.0]}; spec["models"] += [f1, f2]
    s = _step_after(ds, spec, a, model_place={key: {**there, "on": {"structure": "labels:y#1"}}, M.key_of(f2): {"centre": [9.0, 9.0, 9.0]}})
    return st, ds, spec, lead, a, s, [M.key_of(f1), M.key_of(f2)]


def matrices(spec, ds, part, keys):
    f = _of(_plan(spec, ds), part["id"])[-1]; movie = [ms.movie_place(spec, k, ds.shape) for k in keys]
    return [np.asarray((f.get("mpl") or {}).get(k, np.eye(4))) @ ms.transform({"centre": [0.0, 0, 0], "rot": [1.0, 0, 0, 0]}, p) for k, p in zip(keys, movie)]


@pytest.mark.parametrize("locked", [False, True])
def test_the_followers_stay_where_they_are(two, locked):
    st, ds, spec, lead, a, s, keys = two
    s.update({"lock": True} if locked else {})
    was = [matrices(spec, ds, p, keys) for p in (a, s)]
    old = remove(spec, lead["id"])
    now = [matrices(spec, ds, p, keys) for p in (a, s)]
    assert all(np.allclose(x, y, atol=1e-5) for p, q in zip(was, now) for x, y in zip(p, q))
    assert edits.locked_changes(old, spec) == []
    assert all("follow" not in m and not {"fit", "on"} & set(m["place"]) for m in M.models_of(spec) if M.key_of(m) in keys)
    assert not any({"fit", "on"} & set(p) for k, p in s["model_place"].items() if k in keys)


def test_the_stale_place_of_a_follower_goes_too(two):
    st, ds, spec, lead, a, s, keys = two; s["model_place"].pop(M.key_of(lead)); was = matrices(spec, ds, s, keys)
    old = remove(spec, lead["id"]); assert keys[1] not in (s.get("model_place") or {})
    assert all(np.allclose(x, y, atol=1e-5) for x, y in zip(was, matrices(spec, ds, s, keys)))
    old2 = copy.deepcopy(old); q = next(p for p in old2["shots"] if p["id"] == s["id"]); q["lock"] = True; new = copy.deepcopy(old2)
    remove(new, lead["id"]); assert edits.locked_changes(old2, new) == []


def test_a_leader_that_nothing_placed(two):
    st, ds, spec, lead, a, s, keys = two; lead.pop("place"); lead["mirror"] = [0.0, 1.0, 0.0]; remove(spec, lead["id"])
    for k in keys:
        m = next(m for m in M.models_of(spec) if M.key_of(m) == k); assert not m.get("place") and m["mirror"] == [0.0, 1.0, 0.0]


def test_the_methods_text_says_placed_not_fitted(two):
    st, ds, spec, lead, a, s, keys = two; remove(spec, lead["id"])
    st.set_models(spec["models"], ds.vox, log=lambda *a: None, make_renderer=False); words = " ".join(methods._model_words(spec, st.ds))
    assert ", placed" in words and "fitted" not in words


def test_a_real_move_in_a_locked_step_is_still_refused(two):
    st, ds, spec, lead, a, s, keys = two; s["lock"] = True
    for who in (M.key_of(lead), "gone"):
        new = copy.deepcopy(spec); q = next(p for p in new["shots"] if p["id"] == s["id"])
        if who == "gone":  # (the leader goes and a follower moves in the same edit)
            remove(new, lead["id"]); q["model_place"][keys[0]]["centre"][0] += 1.0
        else:
            q["model_place"][who] = {**q["model_place"][who], "centre": [0.0, 0.0, 0.0]}
        assert edits.locked_changes(spec, new) == [("part", s["id"])]
        edits.put_back(spec, new, [("part", s["id"])]); assert q["model_place"] == s["model_place"]


def test_removing_in_the_window_and_undo(window, pdb, monkeypatch):
    app, win, errs = window; mid, key, wait = _model_in(window, pdb, monkeypatch)
    f = copy.deepcopy(M.find(win.spec, mid)); f.update(id="foll", follow=mid); f.pop("place", None); win.spec["models"].append(f)
    p = next(q for q in win.spec["shots"] if q["type"] not in ("card", "clip")); p["model_place"] = {key: {"centre": [50.0, 50.0, 20.0], "rot": [1.0, 0, 0, 0]}}; p["lock"] = True
    win.editor.commit(); wait(); before = copy.deepcopy(win.spec); h = win.editor.history.pos
    from tomoreveal import gui_models as gm
    gm.remove(win, mid); wait()
    assert win.editor.history.pos == h + 1 and [m["id"] for m in M.models_of(win.spec)] == ["foll"]
    q = next(x for x in win.spec["shots"] if x["id"] == p["id"]); assert q["model_place"][M.key_of(f)]["centre"] == [50.0, 50.0, 20.0]
    assert "locked" not in win.msg_lbl.text() or "Removed" in win.msg_lbl.text()
    win.editor.undo(); wait(); assert M.models_of(win.spec) == M.models_of(before) and not errs, errs


# ---- W-10
EXACT = {"centre": [61.237, 71.468, 21.913], "rot": [0.93, 0.21, -0.17, 0.247]}


def _model_in(window, pdb, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)

    def wait():
        if win.worker is not None and win.worker.isRunning():
            loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    win.show_step(win.STEP_MOVIE); pump(app); win.models_box.add_btn.click(); wait()
    if win.clicks.mode is not None:
        win.clicks.end()
    m = M.models_of(win.spec)[0]; return m["id"], M.key_of(m), wait


@pytest.fixture
def boxes(window, pdb, monkeypatch):
    app, win, errs = window; mid, key, wait = _model_in(window, pdb, monkeypatch)

    def put(place):
        M.find(win.spec, mid)["place"] = copy.deepcopy(place); win.editor.commit(); wait()
        win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
        return win._model_pos + win._model_rot + [win._model_size, win._model_stand_turn]
    yield win, put, lambda: M.find(win.spec, mid)["place"], wait
    assert not errs, errs


def test_a_click_in_and_out_changes_nothing(boxes):
    win, put, now, wait = boxes; place = {**EXACT, "scale": 1.2345, "fit": {"structure": "labels:x#1"}}
    bs = put(place); h = win.editor.history.pos; was = copy.deepcopy(now())
    for b in bs:
        b.editingFinished.emit(); wait()
    assert now() == was and win.editor.history.pos == h and "moved" not in now()["fit"]


def test_a_number_typed_leaves_the_others_exact(boxes):
    win, put, now, wait = boxes; bs = put({**EXACT, "fit": {"structure": "labels:x#1"}}); h = win.editor.history.pos; c = list(now()["centre"])
    bs[0].setValue(55.0); bs[0].editingFinished.emit(); wait()
    assert now()["centre"] == [55.0, c[1], c[2]] and win.editor.history.pos == h + 1 and now()["fit"]["moved"] is True
    assert np.allclose(now()["rot"], EXACT["rot"] / np.linalg.norm(EXACT["rot"]), atol=1e-2)
    from tomoreveal.gui_model_place import _angles
    bs = put(EXACT); a = _angles(now()); c = list(now()["centre"]); bs[5].setValue(75.0); bs[5].editingFinished.emit(); wait()
    b = _angles(now()); assert b[2] == pytest.approx(75.0, abs=1e-3) and b[:2] == pytest.approx(a[:2], abs=1e-3) and now()["centre"] == c


def test_turn_on_a_surface_turns_it(boxes):
    win, put, now, wait = boxes; ds = win.st.ds; k = next(k for k in ds.classes if ds.classes[k]["name"] == "membrane")
    P = np.asarray(ds.meshes[k].points); pt = P[np.argmin(np.linalg.norm(P - [63, 150, 22], axis=1))]
    m = M.models_of(win.spec)[0]; place = M.stand_on(M.read(m["path"]), m["look"], pt, M.normal_at(ds.meshes[k], pt), ds.vox, structure=ds.classes[k]["key"])
    b = put(place)[-1]; R0 = M.rot_of(now()); h = win.editor.history.pos
    b.editingFinished.emit(); wait(); assert win.editor.history.pos == h
    b.setValue(90.0); b.editingFinished.emit(); wait()
    assert now()["on"]["spin"] == 90.0 and win.editor.history.pos == h + 1
    R = M.rot_of(now()) @ R0.T; assert np.degrees(np.arccos((np.trace(R) - 1) / 2)) == pytest.approx(90.0, abs=0.5)
    assert win._own_spin_btn.toolTip()
