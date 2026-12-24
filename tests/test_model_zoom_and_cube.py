"""2026-12-23, the user: a zoom into a model hid only the structure under it (the others fade now), and the view cube
"acts weird" on a model: it turned the wrong view on a step, broke on Top after Front, missed the face clicked during
the camera flight, and swung the model out of the picture."""
import copy

import numpy as np
import pytest
from PySide6 import QtCore as QtC, QtGui as QtG

from tomoreveal import gui_steps as gs, gui_turn as gt, gui_viewcube as vc, look as lk, orient, storyboard as sb
from test_model_box_drag_and_zoom import _model_window, _wait
from test_models import pdb, studio_with_model  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def _frames(win, pid, phase="main"):
    return [i for i, f in enumerate(win.editor.plan.frames) if f.get("part") == pid and f.get("phase") == phase]


def _goto(app, win, i):
    win.timeline.set_frame(i); win.frame = i; win.req = {"frame": i}; win.do_preview(); pump(app)


def _where(win, key):
    """Where the middle of the model is in the picture."""
    ds = win.st.ds; k = ds.id_of(key); lo, hi = ds.target_box({"class": key, "component": None}, pad=False)
    P = (lo + hi) / 2; M = win.st.ren.model_matrix(k)
    return np.asarray(win.st.ren.project(P if M is None else M[:3, :3] @ P + M[:3, 3])[0])


def _all_faces(app, win, key):
    for name, (n, _a, _b) in vc.faces(gt.framer(win)).items():
        win.nav.look_along(n); _wait(app, win); win.do_preview(); pump(app)
        back, up = win.view_cube.camera()[2], win.view_cube.camera()[1]
        assert back @ n == pytest.approx(1.0, abs=1e-4), name
        assert abs(back @ up) < 1e-6 and np.linalg.norm(up) == pytest.approx(1.0)
        assert np.all(np.abs(_where(win, key) - 0.5) < 0.2), (name, _where(win, key))


def _drag_cube(app, win, dx, dy=0):
    c = win.view_cube; a = QtC.QPointF(vc.SIZE / 2, vc.SIZE / 2); L = QtC.Qt.LeftButton

    def ev(kind, p, b, bs):
        return QtG.QMouseEvent(kind, p, p, b, bs, QtC.Qt.NoModifier)
    c.mousePressEvent(ev(QtC.QEvent.MouseButtonPress, a, L, L))
    for q in (0.3, 1.0):
        c.mouseMoveEvent(ev(QtC.QEvent.MouseMove, a + QtC.QPointF(dx * q, dy * q), QtC.Qt.NoButton, L)); pump(app)
    c.mouseReleaseEvent(ev(QtC.QEvent.MouseButtonRelease, a + QtC.QPointF(dx, dy), L, QtC.Qt.NoButton)); _wait(app, win)


@pytest.fixture
def zoomed(window, pdb, monkeypatch):
    app, win, errs = window
    mid, key = _model_window(app, win, pdb, monkeypatch)
    win.editor.zoom_to_model(mid); _wait(app, win)
    yield app, win, next(p for p in win.spec["shots"] if p.get("swap")), key
    assert not errs, errs


@pytest.mark.parametrize("where", ["flight", "start", "end", "spinning"])
def test_the_cube_on_a_zoom_into_a_model(zoomed, where):
    app, win, z, key = zoomed
    if where == "spinning":
        z["motion"] = "orbit"; win.editor.commit(); _wait(app, win)
    F = _frames(win, z["id"]); T = _frames(win, z["id"], "transition")
    _goto(app, win, {"flight": T[len(T) // 2], "start": F[2], "end": F[-2], "spinning": F[len(F) // 3]}[where])
    main = copy.deepcopy(win.spec["view"])
    _all_faces(app, win, key)
    b0 = win.view_cube.camera()[2]; h = win.editor.history.pos
    _drag_cube(app, win, 40)
    b1 = win.view_cube.camera()[2]
    assert 5 < np.degrees(np.arccos(np.clip(b0 @ b1, -1, 1))) < 40
    assert np.all(np.abs(_where(win, key) - 0.5) < 0.2)  # (it swung to 0.22 / off the picture)
    assert win.spec["view"] == main and win.editor.history.pos == h + 1


def test_the_cube_on_a_step_turns_the_step(zoomed):
    app, win, z, key = zoomed
    sid = gs.next_step(win, z["id"]); _wait(app, win)
    _goto(app, win, _frames(win, sid)[-2]); main = copy.deepcopy(win.spec["view"])
    _all_faces(app, win, key)  # (Top after Front left the step without an up: the movie could not be made)
    cam = copy.deepcopy(win.parts_panel.part(sid)["step_camera"]); h = win.editor.history.pos
    _drag_cube(app, win, 40)
    assert win.parts_panel.part(sid)["step_camera"] != cam and win.spec["view"] == main  # (the main view turned)
    assert win.editor.history.pos == h + 1
    win.editor.undo(); _wait(app, win); assert win.parts_panel.part(sid)["step_camera"] == cam


def test_the_cube_in_the_main_view_zoomed_in_on_a_model(window, pdb, monkeypatch):
    app, win, errs = window
    monkeypatch.setattr("tomoreveal.gui_motion.less_motion", lambda: True)
    mid, key = _model_window(app, win, pdb, monkeypatch)
    lo, hi = win.st.ds.target_box({"class": key, "component": None}, pad=False)
    v = win.nav.centre_on((lo + hi) / 2); v["zoom"] = 5.0; win.nav.apply(v, quick=False); pump(app)
    _all_faces(app, win, key)
    win.nav.turn_by(90, 0); _wait(app, win); win.do_preview(); pump(app); assert np.all(np.abs(_where(win, key) - 0.5) < 0.2)
    assert not errs, errs


def test_up_is_never_lost():
    F, T = [1.0, 0, 0], [0, 0, 1.0]
    assert orient.up_from(T, F, T) == pytest.approx([-1, 0, 0])  # (front ends at the lower edge)
    assert orient.up_from([0, 0, -1.0], F, T) == pytest.approx([1, 0, 0])
    assert orient.up_from(T, [0.6, 0, 0.8], [-0.8, 0, 0.6]) == pytest.approx([-1, 0, 0])


def test_the_others_fade_in_a_zoom_but_not_what_turns_into_the_model(zoomed):
    app, win, z, key = zoomed
    assert z["others"] == {"colour": "keep", "opacity": sb.ZOOM_OTHERS}
    outs = z["swap"]["out"]; ds = win.st.ds
    rest = [ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["key"] not in outs + [key] and not ds.classes[k].get("background")]
    assert rest
    fs = win.editor.plan.frames; F = _frames(win, z["id"])
    for i in (F[0], F[-1]):
        assert all(lk.closeup_factor(fs[i], k) == pytest.approx(sb.ZOOM_OTHERS) for k in rest)
        assert all(lk.closeup_factor(fs[i], k) == 1.0 for k in outs + [key])
    _goto(app, win, F[-1]); ren = win.st.ren
    for k in rest:
        a = ren.actors[ds.id_of(k)]
        assert not a.GetVisibility() or a.GetProperty().GetOpacity() <= sb.ZOOM_OTHERS + 1e-6


def test_a_fill_of_no_structure_fades_with_the_others(zoomed):
    from tomoreveal import fills as FI
    app, win, z, key = zoomed; ren = win.st.ren
    f = FI.new_around(win.spec, win.st.ds)
    _goto(app, win, 0); assert ren._fill_share(win.spec, f) == 1.0
    _goto(app, win, _frames(win, z["id"])[-1]); assert ren._fill_share(win.spec, f) == pytest.approx(sb.ZOOM_OTHERS)


def test_a_step_after_the_zoom_keeps_the_model(zoomed):
    """24 Dec 2026: every other part leaves the model out, so + Next step left it out of the new step too: it was gone."""
    app, win, part, key = zoomed
    ids = [win.editor.next_step(part["id"])]; _wait(app, win)
    ids.append(win.editor.next_step(ids[0])); _wait(app, win)
    for pid in ids:
        step = win.parts_panel.part(pid)
        assert (step.get("each") or {}).get(key) != "hide"
        last = win.editor.plan.frames[_frames(win, pid)[-1]]
        assert (last.get("vis") or {}).get(key, 0.0) == 0.0
