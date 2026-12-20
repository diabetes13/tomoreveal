"""PLAN-free-rotation Phase 2: turning with the mouse like a ball (gui_turn and the window)."""
import numpy as np
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtTest  # noqa: E402

from tomoreveal import gui_turn as gt, orient  # noqa: E402
from tomoreveal.storyboard import Framer  # noqa: E402
from test_navigate import finish, pump, window  # noqa: E402,F401 (fixture)

FR = Framer((60, 200, 300), 16 / 9)
V0 = dict(tilt=42.0, az=20.0, zoom=1.0)


def q_of(v):
    return gt.rot_of(FR, v)


def test_a_drag_there_and_back_returns_exactly():
    for dx, dy in ((130, 0), (0, -70)):  # two drags: across, then back (or up, then down)
        b = gt.turned(FR, gt.turned(FR, V0, None, dx, dy), None, -dx, -dy)
        assert orient.angle_between(q_of(b), q_of(V0)) < 1e-6
    for how in (None, "x", "y", "z"):  # one drag that comes back to where it started: no drift
        assert orient.angle_between(q_of(gt.turned(FR, V0, how, 0, 0)), q_of(V0)) < 1e-6, how


def test_one_axis_at_a_time():
    q0 = q_of(V0)
    for how in ("x", "y", "z"):
        a = np.eye(3)[("x", "y", "z").index(how)]
        q = q_of(gt.turned(FR, V0, how, 90, 40))
        b0, u0 = orient.axes(q0); b, u = orient.axes(q)
        assert float(b @ a) == pytest.approx(float(b0 @ a)) and float(u @ a) == pytest.approx(float(u0 @ a))
        assert orient.angle_between(q, q0) > 5
    r = gt.turned(FR, V0, "roll", roll=40)
    assert np.allclose(orient.axes(q_of(r))[0], orient.axes(q0)[0]) and orient.angle_between(q_of(r), q0) == pytest.approx(40)


def test_ctrl_snaps_to_15_degrees():
    q = q_of(gt.turned(FR, V0, None, 50, 0, ctrl=True))  # 20° -> 15°
    assert orient.angle_between(q, q_of(V0)) == pytest.approx(15)
    q = q_of(gt.turned(FR, V0, "roll", roll=37, ctrl=True))
    assert orient.angle_between(q, q_of(V0)) == pytest.approx(30)


def test_upright_turning_goes_below_without_rot():
    v = gt.turned(FR, V0, None, 0, 2000, view_mode="upright")
    assert v["tilt"] == 180.0 and "rot" not in v
    v = gt.turned(FR, V0, None, 0, 200, view_mode="upright")
    assert v["tilt"] == pytest.approx(92.0) and "rot" not in v  # past the side, no 85° stop


def test_a_turn_that_lands_on_a_turntable_view_stays_plain_numbers():
    v = gt.turned(FR, dict(tilt=90.0, az=0.0, zoom=1.0), None, 50, 0)  # a side view turned around the screen's up = Z
    assert "rot" not in v and v["az"] == pytest.approx(-20.0)


def test_straighten():
    q = orient.turn(q_of(V0), orient.screen_axis(q_of(V0), "back"), 33)  # rolled
    v = gt.straightened(FR, dict(V0, rot=orient.stored(q)))
    assert "rot" not in v and v["tilt"] == pytest.approx(42.0) and v["az"] == pytest.approx(20.0)
    q = orient.turn(orient.from_tilt_az(FR, 0, 0), "x", 10)  # nearly from the top, a little tipped
    v = gt.straightened(FR, dict(V0, rot=orient.stored(q)))
    assert orient.axes(q_of(v))[0] == pytest.approx([0, 0, 1])


def test_looks_and_half_turn():
    assert gt.look_from(dict(V0, rot=[1, 0, 0, 0]), "bottom") == dict(V0, tilt=180.0, az=0.0)
    h = gt.half_turn(FR, V0, "free")
    b0 = orient.axes(q_of(V0))[0]; bh = orient.axes(q_of(h))[0]
    assert float(bh @ orient.screen_axis(q_of(V0), "up")) == pytest.approx(float(b0 @ orient.screen_axis(q_of(V0), "up")))
    assert float(bh @ b0) < -0.5  # from the other side
    assert gt.half_turn(FR, V0, "upright")["az"] == pytest.approx(-160.0)


# ---- in the window ----

def drag(app, win, start, steps, held=None):
    if held:
        QtTest.QTest.keyPress(win.prev, held)
    QtTest.QTest.mousePress(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, start)
    p = start
    for d in steps:
        p = p + d; QtTest.QTest.mouseMove(win.prev, p)
    QtTest.QTest.mouseRelease(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p); pump(app)
    if held:
        QtTest.QTest.keyRelease(win.prev, held)
    finish(app, win)


def view_q(win):
    return gt.rot_of(gt.framer(win), win.spec["view"])


def test_new_projects_turn_freely_and_each_drag_is_one_undo_step(window):
    app, win, errors = window
    assert win.spec["view_mode"] == "free"
    win.prev.setFocus(); q0 = view_q(win); c = win.prev.to_widget(0.5, 0.5).toPoint()
    drag(app, win, c, [QtCore.QPoint(20, 0)] * 5)
    q1 = view_q(win); assert orient.angle_between(q0, q1) == pytest.approx(40, abs=1)
    drag(app, win, c, [QtCore.QPoint(-20, 0)] * 5)
    assert orient.angle_between(view_q(win), q0) < 1e-4  # there and back again
    win.editor.record_pending(); win.editor.undo(); pump(app); finish(app, win)
    assert orient.angle_between(view_q(win), q1) < 1e-6
    win.editor.undo(); pump(app); finish(app, win)
    assert orient.angle_between(view_q(win), q0) < 1e-6
    assert not errors, errors


def test_holding_z_turns_only_around_the_tomograms_z(window):
    app, win, errors = window
    win.prev.setFocus(); b0, u0 = orient.axes(view_q(win)); c = win.prev.to_widget(0.5, 0.5).toPoint()
    drag(app, win, c, [QtCore.QPoint(15, 10)] * 6, held=QtCore.Qt.Key_Z)
    b, u = orient.axes(view_q(win))
    assert b[2] == pytest.approx(b0[2], abs=1e-6) and u[2] == pytest.approx(u0[2], abs=1e-6) and not np.allclose(b, b0)
    assert win.nav.held is None
    assert not errors, errors


def test_keys_roll_look_below_and_straighten(window):
    app, win, errors = window
    win.prev.setFocus(); b0 = orient.axes(view_q(win))[0]
    QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_Right, QtCore.Qt.ShiftModifier | QtCore.Qt.ControlModifier); finish(app, win)
    assert np.allclose(orient.axes(view_q(win))[0], b0, atol=1e-6) and "rot" in win.spec["view"]
    win.nav.straighten(); finish(app, win)
    assert "rot" not in win.spec["view"]
    QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_7, QtCore.Qt.ControlModifier); finish(app, win)
    assert win.spec["view"]["tilt"] == 180.0
    pos, foc, _, _, _ = win.st.ren.camera_frame()
    assert (pos - foc)[2] < 0  # from below
    QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_Up, QtCore.Qt.ShiftModifier); finish(app, win)
    assert orient.angle_between(view_q(win), orient.from_tilt_az(gt.framer(win), 180, 0)) == pytest.approx(15)
    for k in (QtCore.Qt.Key_Shift, QtCore.Qt.Key_Control):  # (Qt keeps the last key's modifiers as held: a later
        QtTest.QTest.keyRelease(win.prev, k)               # test's click was taken as a Shift-click)
    from PySide6 import QtWidgets
    assert QtWidgets.QApplication.keyboardModifiers() == QtCore.Qt.NoModifier
    assert not errors, errors


def test_the_turning_menu_is_stored_in_the_project(window):
    app, win, errors = window
    win.sync_turning(); assert win.turn_acts["free"].isChecked()
    win.turn_acts["upright"].trigger(); pump(app)
    assert "view_mode" not in win.spec and win.turn_acts["upright"].isChecked()
    win.editor.record_pending(); win.editor.undo(); pump(app)
    assert win.spec.get("view_mode") == "free"
    assert not errors, errors
