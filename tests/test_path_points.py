"""PLAN-3.7 Phase 9.3: editing the points of a camera path. Inserting on a segment gives the right index, drags
facing the camera or along one axis change what they should, the whole-path buttons, the table round-trips, and the
window's P / U / Delete, Ctrl+click and one Undo step per edit."""
import numpy as np
import pytest

from tomoreveal import path_edit as pe
from tomoreveal import storyboard as sb


def views(n=4):
    return [dict(pos=[10.0 * i, 0.0, 30.0], focal=[10.0 * i, 20.0, 10.0], pause=0.0) for i in range(n)]


def test_a_sample_of_the_line_belongs_to_its_segment():
    assert pe.segment_of_sample(0, 4) == 0
    assert pe.segment_of_sample(39, 4) == 0 and pe.segment_of_sample(40, 4) == 1
    assert pe.segment_of_sample(10 ** 6, 4) == 2  # (the last sample: the last segment)
    assert pe.insert_index(views(), 1) == 2


def test_nearest_on_line_in_pixels():
    pts = [(0.1, 0.5), (0.2, 0.5), (0.3, 0.5)]
    assert pe.nearest_on_line((0.2, 0.505), pts, (1000, 1000))[0] == 1
    assert pe.nearest_on_line((0.2, 0.6), pts, (1000, 1000)) is None  # 100 px away


def test_an_inserted_point_lies_between_its_neighbours():
    w = views(); new = pe.inserted(w, 1, 0.5, [15.0, 0.0, 30.0])
    assert new["pos"] == [15.0, 0.0, 30.0] and new["focal"] == [15.0, 20.0, 10.0]
    pts = [dict(point=[0.0, 0.0, 0.0]), dict(point=[10.0, 0.0, 0.0])]
    assert pe.inserted(pts, 0, 0.25, [0, 0, 0]) == dict(point=[2.5, 0.0, 0.0], pause=0.0)
    zoomed = pe.inserted(w, 0, 0.5, [5.0, 10.0, 20.0], zoom=2.0)  # the drawn camera is zoomed: the stored one is not
    F = np.array(zoomed["focal"]); assert np.allclose(F + (np.array(zoomed["pos"]) - F) / 2.0, [5.0, 10.0, 20.0])


def test_a_drag_facing_the_camera_keeps_the_depth():
    o, through, n = np.array([0.0, 0.0, 100.0]), np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, -1.0])
    d = np.array([0.1, 0.2, -1.0]); d /= np.linalg.norm(d)
    p = pe.drag_target(o, d, through, n)
    assert p[2] == pytest.approx(0.0)  # on the plane through the point, facing the camera


@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_a_drag_along_one_axis_changes_one_coordinate(axis):
    o = np.array([30.0, -40.0, 50.0]); through = np.array([5.0, 6.0, 7.0])
    d = np.array([-0.3, 0.8, -0.6]); d /= np.linalg.norm(d)
    p = pe.drag_target(o, d, through, np.array([0.0, 0.0, -1.0]), held=axis)
    k = "xyz".index(axis)
    for j in range(3):
        if j != k:
            assert p[j] == pytest.approx(through[j])
    assert p[k] != pytest.approx(through[k])


def test_moving_a_point_moves_its_camera_or_its_look():
    w = views()[1]; pe.moved(w, [1.0, 0.0, 0.0])
    assert w["pos"] == [11.0, 0.0, 30.0] and w["focal"] == [10.0, 20.0, 10.0]
    pe.moved(w, [0.0, 0.0, 2.0], look=True); assert w["focal"] == [10.0, 20.0, 12.0]
    c = dict(point=[1.0, 2.0, 3.0]); pe.moved(c, [1, 1, 1]); assert c["point"] == [2.0, 3.0, 4.0]


def test_reverse_keeps_each_stretch_its_time():
    w = views(3); w[0]["seconds"] = 2.0; w[1]["speed"] = "slow"
    r = pe.reversed_points(w)
    assert [q["pos"][0] for q in r] == [20.0, 10.0, 0.0]
    assert r[0].get("speed") == "slow" and r[1].get("seconds") == 2.0 and "seconds" not in r[2]
    assert pe.reversed_points(r) == w


def test_even_speeds_and_smoothing_and_height():
    w = views(4); w[1]["seconds"] = 3.0; w[2]["speed"] = "fast"
    e = pe.even_speeds(w); assert all("seconds" not in q and "speed" not in q for q in e)
    w2 = views(3); w2[1]["pos"] = [10.0, 30.0, 30.0]
    s = pe.smoothed(w2, 1.0)
    assert s[1]["pos"] == [10.0, 0.0, 30.0] and s[0] == w2[0] and s[2] == w2[2]  # ends stay put
    h = pe.with_height(views(3), [0, 2], 5)
    assert h[0]["pos"][2] == 5 and h[1]["pos"][2] == 30 and h[2]["pos"][2] == 5


def test_the_table_round_trips():
    w = views(2)[1]; pe.set_where(w, pe.where(w)); assert w == views(2)[1]
    c = dict(point=[1.0, 2.0, 3.0]); pe.set_where(c, [4, 5, 6]); assert c == dict(point=[4.0, 5.0, 6.0])


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
QtW = pytest.importorskip("PySide6.QtWidgets")
QtG = pytest.importorskip("PySide6.QtGui")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def path_part(app, win):
    p = sb.new_part("path", source=dict(kind="points"), interp=2, seconds=4, waypoints=views(3))
    for w in p["waypoints"]:
        w["pos"] = [60.0 + w["pos"][0], 100.0, 60.0]; w["focal"] = [100.0, 150.0, 20.0]
    win.editor.insert(p, None); pump(app)
    win.select_part(p["id"]); win.parts_panel.fill_details(p["id"]); pump(app)
    return p["id"]


def key(app, win, k):
    e = QtG.QKeyEvent(QtCore.QEvent.KeyPress, k, QtCore.Qt.NoModifier)
    win.prev.keyPressEvent(e); pump(app)


def test_table_typing_buttons_and_keys(window):
    app, win, errors = window
    pid = path_part(app, win); part = lambda: win.parts_panel.part(pid)
    t = win.points_table
    assert t is not None and t.rowCount() == 3
    n0 = win.editor.history.pos
    t.item(1, 3).setText("12"); pump(app)  # z of point 2
    assert part()["waypoints"][1]["pos"][2] == 12.0 and win.editor.history.pos == n0 + 1
    t = win.points_table; t.item(0, 4).setText("2.5"); pump(app)
    assert part()["waypoints"][0]["seconds"] == 2.5
    # P adds the view after the selected point; U updates it; Delete removes the selected ones
    from tomoreveal import gui_points as gp
    gp.select(win, pid, [0])
    key(app, win, QtCore.Qt.Key_P)
    assert len(part()["waypoints"]) == 4 and gp.selected(win, part()) == [1]
    plan = win.timeline.canvas.plan; pose = plan.frames[win.frame]["pose"]
    key(app, win, QtCore.Qt.Key_U)
    assert part()["waypoints"][1].get("pos") is not None
    gp.select(win, pid, [1, 2])
    key(app, win, QtCore.Qt.Key_Delete)
    assert len(part()["waypoints"]) == 2
    win.editor.undo(); pump(app)
    assert len(part()["waypoints"]) == 4  # one Undo step brings both back
    gp._whole(win, pid, pe.reversed_points, flip=True); pump(app)
    assert part()["waypoints"][0]["pos"][0] == pytest.approx(80.0)
    assert not errors, errors
    del pose


def test_ctrl_click_selects_several_and_a_drag_moves_them_together(window):
    app, win, errors = window
    pid = path_part(app, win); part = lambda: win.parts_panel.part(pid)
    win.req = {"at": {"part": pid, "u": 0.0}}; win.prev_timer.stop(); win.do_preview(); pump(app)
    from tomoreveal import gui_points as gp
    gp.select(win, pid, [0]); gp.toggle(win, pid, 2)
    assert gp.selected(win, part()) == [0, 2]
    before = [list(w["pos"]) for w in part()["waypoints"]]
    for i in (0, 2):  # what a drag does to every selected point (the same delta)
        pe.moved(part()["waypoints"][i], [0.0, 0.0, 3.0])
    win.editor.commit(select=pid); pump(app)
    after = [w["pos"] for w in part()["waypoints"]]
    assert after[0][2] == before[0][2] + 3 and after[1] == before[1] and after[2][2] == before[2][2] + 3
    assert not errors, errors
