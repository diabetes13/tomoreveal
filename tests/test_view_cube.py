"""PLAN-free-rotation Phase 4: the view cube, the box outline while turning, and typed angles."""
import numpy as np
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtTest  # noqa: E402

from tomoreveal import gui_turn as gt, orient  # noqa: E402
from tomoreveal.storyboard import Framer  # noqa: E402
from test_navigate import finish, pump, window  # noqa: E402,F401 (fixture)

FR = Framer((60, 200, 300), 16 / 9)


def test_angles_of_a_turntable_view_are_its_tilt_and_turn():
    for fr in (FR, Framer((60, 300, 200), 16 / 9)):
        x, y, z, roll = gt.angles_of(fr, dict(tilt=40.0, az=25.0))
        assert sorted([abs(x), abs(y)]) == pytest.approx([0, 40]) and z == pytest.approx(25) and roll == pytest.approx(0, abs=1e-9)


def test_typed_angles_round_trip_and_roll():
    v = gt.with_angles(FR, dict(tilt=40.0, az=25.0, zoom=1.0), x=30, y=-20, z=100)
    assert gt.angles_of(FR, v)[:3] == pytest.approx((30, -20, 100))
    r = gt.with_angles(FR, v, roll=35)
    assert gt.angles_of(FR, r)[3] == pytest.approx(35)
    assert np.allclose(orient.axes(gt.rot_of(FR, r))[0], orient.axes(gt.rot_of(FR, v))[0])  # a roll keeps the direction
    k = gt.key_turn(FR, dict(tilt=40.0, az=25.0), roll=-15)  # Ctrl+Shift+→ turns the picture clockwise: roll +15
    assert gt.angles_of(FR, k)[3] == pytest.approx(15)


def face_point(cube, name):
    g = cube.geometry_now(); n = g[5][name][0]
    return cube.to2d(g, n).toPoint()


def look_dir(win):
    pos, foc, _, _, _ = win.st.ren.camera_frame()
    return (pos - foc) / np.linalg.norm(pos - foc)


def test_the_cube_shows_in_a_free_corner_and_a_face_click_looks_from_there(window):
    app, win, errors = window
    cube = win.view_cube; cube.place(); pump(app)
    assert cube.isVisible()
    a, b = win.prev.to_widget(0, 0), win.prev.to_widget(1, 1)
    assert a.x() <= cube.x() and cube.x() + cube.width() <= b.x() + 1 and a.y() <= cube.y() and cube.y() + cube.height() <= b.y() + 1
    vis = [n for n, _ in cube.visible_faces(cube.geometry_now())]
    assert "Top" in vis  # the demo's main view is seen from above
    QtTest.QTest.mouseClick(cube, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, face_point(cube, "Top")); pump(app); finish(app, win)
    assert look_dir(win) == pytest.approx([0, 0, 1], abs=1e-6)
    assert [n for n, _ in cube.visible_faces(cube.geometry_now())] == ["Top"]  # from straight above only the top is seen
    QtTest.QTest.mouseClick(cube, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, cube.buttons()["down"].center().toPoint()); pump(app); finish(app, win)
    d = look_dir(win); assert abs(d[2]) < 1e-6  # turned 90°: a side view
    name = next(n for n, f in cube.visible_faces(cube.geometry_now()) if np.allclose(f[0], d, atol=1e-6))
    assert name in ("Front", "Back", "Left", "Right")
    assert not errors, errors


def test_edges_corners_and_roll_buttons(window):
    app, win, errors = window
    cube = win.view_cube; cube.place(); pump(app)
    g = cube.geometry_now(); name, (n, e1, e2) = cube.visible_faces(g)[0]
    corner = cube.to2d(g, n + 0.9 * e1 + 0.9 * e2).toPoint()
    h = cube.hit(QtCore.QPointF(corner))
    assert h[0] == "dir" and np.count_nonzero(np.round(h[1], 6)) == 3  # a corner: three faces at once
    QtTest.QTest.mouseClick(cube, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, corner); pump(app); finish(app, win)
    assert look_dir(win) == pytest.approx(h[1], abs=1e-6)
    d0 = look_dir(win); x0 = gt.angles_of(gt.framer(win), win.spec["view"])[3]
    QtTest.QTest.mouseClick(cube, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, cube.buttons()["cw"].center().toPoint()); pump(app); finish(app, win)
    assert look_dir(win) == pytest.approx(d0, abs=1e-6)
    assert ((gt.angles_of(gt.framer(win), win.spec["view"])[3] - x0 + 180) % 360) - 180 == pytest.approx(90, abs=1e-4)
    assert not errors, errors


def test_dragging_the_cube_turns_the_view_once_for_undo(window):
    app, win, errors = window
    cube = win.view_cube; cube.place(); pump(app); q0 = gt.rot_of(gt.framer(win), win.spec["view"])
    c = QtCore.QPoint(cube.width() // 2, cube.height() // 2)
    QtTest.QTest.mousePress(cube, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, c)
    for i in range(1, 6):
        QtTest.QTest.mouseMove(cube, c + QtCore.QPoint(8 * i, 0))
    QtTest.QTest.mouseRelease(cube, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, c + QtCore.QPoint(40, 0)); pump(app); finish(app, win)
    q1 = gt.rot_of(gt.framer(win), win.spec["view"])
    assert orient.angle_between(q0, q1) == pytest.approx(16, abs=0.5)
    win.editor.undo(); pump(app)
    assert orient.angle_between(gt.rot_of(gt.framer(win), win.spec["view"]), q0) < 1e-6
    win.cube_act.setChecked(False); pump(app)
    assert not cube.isVisible()
    win.cube_act.setChecked(True); pump(app)
    assert cube.isVisible()
    assert not errors, errors


def test_typed_angles_in_the_main_view(window):
    app, win, errors = window
    row = win.angle_row; row.sync()
    assert row.boxes["z"].value() == pytest.approx(round(win.spec["view"]["az"], 1), abs=0.05)
    P = win.nav.pivot_point(); a, _ = gt.on_picture(win, P)
    row.boxes["roll"].setValue(30.0); pump(app); finish(app, win)
    assert gt.angles_of(gt.framer(win), win.spec["view"])[3] == pytest.approx(30, abs=1e-6) and "rot" in win.spec["view"]
    b, _ = gt.on_picture(win, P)
    assert np.allclose(a, b, atol=1e-3)  # it turned around the turning centre
    row.boxes["x"].setValue(170.0); pump(app); finish(app, win)
    assert gt.angles_of(gt.framer(win), win.spec["view"])[0] == pytest.approx(170, abs=1e-6)
    assert not errors, errors


def test_the_box_outline_has_twelve_edges_and_shows_while_turning(window):
    app, win, errors = window
    assert len(gt.box_edges(win)) == 12
    win.nav.last_turn = True; import time; win.nav.marker_until = time.monotonic() + 5
    n = win.st.ren._draws; win.prev.repaint()
    assert win.st.ren._draws == n  # painting never draws
    assert not errors, errors


def test_the_cube_shows_the_axes_and_lights_up_the_one_held(window):
    """(2026-12-13: the X / Y / Z marker is a widget of its own beside the cube; View ▸ XYZ axes off puts it back
    in the cube.)"""
    app, win, errors = window
    cube = win.view_cube; cube.place(); pump(app)
    ax = cube.axes; assert ax.isVisible() and ax.toolTip() and "Y (green)" in cube.toolTip()
    assert not ax.geometry().intersects(cube.geometry())  # beside it
    plain = ax.grab().toImage()
    win.nav.hold("z"); pump(app)
    assert ax.grab().toImage() != plain  # the Z arrow is drawn brighter and thicker
    win.nav.hold(None); pump(app)
    assert ax.grab().toImage() == plain
    with_marker = cube.grab().toImage()
    act = win.axes_act; assert act.text() == "XYZ axes" and act.toolTip()
    act.setChecked(False); pump(app)
    assert not ax.isVisible() and cube.isVisible() and cube.grab().toImage() != with_marker  # drawn in the cube again
    win.cube_act.setChecked(False); pump(app); assert not cube.isVisible() and not ax.isVisible()
    act.setChecked(True); pump(app)
    assert ax.isVisible() and not cube.isVisible()  # alone in the corner
    win.cube_act.setChecked(True); pump(app)
    assert not errors, errors
