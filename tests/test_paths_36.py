"""3.6 phase 8: calm ends of camera paths (R9) and laying out a path from above (R19)."""
import json

import numpy as np
import pytest
from PySide6 import QtCore, QtGui, QtTest

import tomoreveal as tr
from tomoreveal import camera, paths
from tomoreveal import storyboard as sb

from test_arrows import window  # noqa: F401 (fixture)

FOC = [128.0, 160.0, 24.0]
WPS = [dict(pos=[20.0, 20.0, 150.0], focal=FOC), dict(pos=[200.0, 60.0, 150.0], focal=FOC), dict(pos=[220.0, 300.0, 150.0], focal=FOC)]


def _turns(ds, spec):
    plan = sb.build_plan(spec, ds); fr = sb.Framer(ds.shape, 16 / 9, 30.0)
    D = []
    for f in plan.frames:
        pos, foc, _, _, _ = camera.pose_camera(fr, f["pose"]); d = foc - pos; D.append(d / np.linalg.norm(d))
    D = np.array(D)
    turn = np.degrees(np.arccos(np.clip((D[1:] * D[:-1]).sum(1), -1, 1)))
    return plan, turn


def _three(ds, legacy=False):
    spec = tr.default_spec(ds)
    a = sb.new_part("overview", motion="none", seconds=1)
    p = sb.new_part("path", seconds=6, source=dict(kind="points", items=[]), waypoints=[dict(w) for w in WPS])
    b = sb.new_part("overview", motion="none", seconds=1)
    if legacy:
        p.pop("auto_flight")
    spec["shots"] = [a, p, b]
    return spec, p


def test_flights_into_and_out_of_a_path_turn_gently(studio):
    ds = studio.ds; spec, p = _three(ds)
    plan, turn = _turns(ds, spec)
    trans = [i for i, f in enumerate(plan.frames[1:]) if f["phase"] == "transition"]
    assert len(trans) > 40 and turn[trans].max() < 2.0  # was 10.3° per frame on the way in (0.5 s)
    spec, p = _three(ds, legacy=True)  # older path parts: as before (half a second)
    plan, turn = _turns(ds, spec)
    into = [f for f in plan.frames if f["phase"] == "transition" and f["part"] == p["id"]]
    assert len(into) == 15


@pytest.mark.parametrize("pts", [
    [[10, 10, 30], [200, 250, 30]],
    [[10, 10, 30], [10, 10, 30], [200, 250, 30]],
    [[10, 10, 30], [10.0001, 10, 30], [100, 100, 30], [100, 100, 30.00001]] + [[100 + 10 * k, 100 + 15 * k, 30] for k in range(6)],
])
def test_no_nan_and_the_ends_on_the_points(studio, pts):
    ds = studio.ds; spec = tr.default_spec(ds)
    p = sb.new_part("path", seconds=4, source=dict(kind="points", items=[]), waypoints=[dict(point=list(map(float, q)), pause=0.0) for q in pts])
    spec["shots"] = [p]
    main = [f for f in sb.build_plan(spec, ds).frames if f["part"] == p["id"] and f["phase"] == "main"]
    C = np.array([f["pose"]["c"] for f in main], float)
    assert np.isfinite(C).all() and np.allclose(C[0], pts[0], atol=1e-3) and np.allclose(C[-1], pts[-1], atol=1e-3)


def test_hold_at_the_ends(studio):
    ds = studio.ds; spec, p = _three(ds); p["pause_before"] = 1.0; p["pause_after"] = 0.5
    plan = sb.build_plan(spec, ds); fps = plan.fps
    held = [f for f in plan.frames if f["part"] == p["id"] and f["phase"] == "pause"]
    assert len(held) == round(1.5 * fps)
    main = [f for f in plan.frames if f["part"] == p["id"] and f["phase"] == "main"]
    assert np.allclose(held[0]["pose"]["pos"], main[0]["pose"]["pos"]) and np.allclose(held[-1]["pose"]["pos"], main[-1]["pose"]["pos"])


def test_points_no_closer_than_30_px():
    from tomoreveal.gui_topview import spaced
    from tomoreveal import drawing
    t = np.linspace(0, 1, 400); px = np.column_stack([100 + 500 * t, 200 + 80 * np.sin(6 * t)])
    k = spaced(drawing.simplify(px, 1.5))
    gaps = np.hypot(*np.diff(k, axis=0).T)
    assert gaps.min() >= 15 and np.all(gaps[:-1] >= 30) and np.allclose(k[0], px[0]) and np.allclose(k[-1], px[-1])


def test_older_paths_are_offered_the_smoother_method():
    from tomoreveal.gui_paths import make_paths_smoother, old_path_parts
    a = sb.as_legacy(sb.new_part("path", source=dict(kind="points", items=[]), waypoints=[]))
    b = sb.as_legacy(sb.new_part("path")); c = sb.new_part("path")
    spec = {"shots": [a, b, c, sb.new_part("overview")]}
    assert old_path_parts(spec) == [a, b]
    assert make_paths_smoother(spec) == 2 and not old_path_parts(spec)
    assert a["interp"] == 2 and b["steadiness"] == 50.0 and a["auto_flight"] and b["auto_flight"]


# ---- the window ------------------------------------------------------------------------------------------------------
def _path_part(app, win):
    p = sb.new_part("path", seconds=4, source=dict(kind="points", items=[]), waypoints=[])
    win.editor.insert(p); win.parts_panel.open(p["id"])
    for _ in range(5):
        app.processEvents()
    return p["id"]


def _draw(app, win):
    win.prev_timer.stop(); win.do_preview()
    for _ in range(3):
        app.processEvents()


def test_four_clicks_from_above_and_the_view_comes_back(window):
    from tomoreveal import gui_topview as tv
    app, win, errs = window
    pid = _path_part(app, win); _draw(app, win)
    view0 = json.dumps(win.spec["view"], sort_keys=True)
    win.parts_panel.set(pid, "top_height", 30.0)
    tv.start(win, pid); _draw(app, win)
    assert win.locked_part(say=False) is not None  # the camera cannot be turned meanwhile
    clicks = [(0.3, 0.3), (0.6, 0.35), (0.65, 0.7), (0.35, 0.65)]; want = []
    for f in clicks:
        want.append(win.st.ren.to_plane(f[0], f[1], 30.0)); win.on_click(*f); _draw(app, win)
    ws = win.parts_panel.part(pid)["waypoints"]
    assert len(ws) == 4
    for w, q in zip(ws, want):
        assert np.linalg.norm(np.asarray(w["point"][:2]) - q[:2]) <= 1.0 and w["point"][2] == 30.0
    # the height strip: drag point 2 up
    st = win._top_strip; assert st.isVisible()
    q = st._xy(1, 4, 30.0).toPoint()
    QtTest.QTest.mousePress(st, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, q)
    QtTest.QTest.mouseMove(st, QtCore.QPoint(q.x(), q.y() - 20))
    QtTest.QTest.mouseRelease(st, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(q.x(), q.y() - 20))
    assert win.parts_panel.part(pid)["waypoints"][1]["point"][2] > 31
    QtTest.QTest.keyClick(win, QtCore.Qt.Key_Escape); _draw(app, win)
    assert win.top_edit is None and json.dumps(win.spec["view"], sort_keys=True) == view0 and not st.isVisible()
    win.parts_panel.part(pid)["waypoints"] = []; win.editor.commit(); win.req = {"at": {"part": win.spec["shots"][0]["id"], "u": 0}}
    _draw(app, win)
    assert not errs, errs


def test_draw_a_path_from_above(window):
    from tomoreveal import gui_topview as tv
    app, win, errs = window
    pid = _path_part(app, win); win.parts_panel.set(pid, "top_height", 20.0)
    tv.start(win, pid); _draw(app, win)
    win.top_edit["draw"] = True
    t = np.linspace(0, 1, 160); fr = [(0.2 + 0.6 * x, 0.5 + 0.2 * np.sin(5 * x)) for x in t]
    pts = [win.prev.to_widget(*q).toPoint() for q in fr]
    QtTest.QTest.mousePress(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pts[0])
    for q in pts[1:]:
        QtTest.QTest.mouseMove(win.prev, q)
    QtTest.QTest.mouseRelease(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pts[-1])
    for _ in range(5):
        app.processEvents()
    ws = win.parts_panel.part(pid)["waypoints"]
    stroke_px = np.array([(p.x(), p.y()) for p in pts], float)
    assert 3 <= len(ws) <= paths_len_px(stroke_px) / 30 + 2  # at most one point per 30 px
    line = np.array([win.st.ren.to_plane(f[0], f[1], 20.0)[:2] for f in fr])
    curve, _ = paths.catmull_rom(np.array([w["point"] for w in ws]), 20)
    d = [np.min(np.hypot(*(line - c[:2]).T)) for c in curve]
    assert max(d) <= 3.0 and all(w["point"][2] == 20.0 for w in ws)  # the path stays within 3 voxels of the line
    assert not win.top_edit["draw"]
    tv.stop(win); assert not errs, errs


def paths_len_px(px):
    return float(np.hypot(*np.diff(px, axis=0).T).sum())


def _button(win, text):
    from PySide6 import QtWidgets as QtW
    got = [b for b in win.findChildren(QtW.QPushButton) if b.text() == text and b.isVisibleTo(win.window())]
    assert got, text
    return got[-1]


def test_draw_starts_from_above_and_all_points_go_level(window):
    """2026-12-15: Draw the path works at once (it starts Edit from above), an empty path says how to begin, a path
    through points shows no camera side or angle, and All the same height levels the points."""
    from PySide6 import QtWidgets as QtW
    from tomoreveal import gui_points
    app, win, errs = window
    pid = _path_part(app, win); _draw(app, win)
    labels = [l.text() for l in win.findChildren(QtW.QLabel) if l.isVisibleTo(win.window())]
    assert any(t.startswith("No points yet") for t in labels)
    assert not any(t == "Looks" for t in labels)  # (the follow path's camera side and angle are not offered)
    drawb = _button(win, "Draw the path"); assert drawb.isEnabled()
    drawb.click(); _draw(app, win)
    assert win.top_edit is not None and win.top_edit["pid"] == pid and win.top_edit["draw"]
    assert _button(win, "Draw the path").isChecked()
    p = win.parts_panel.part(pid)
    p["waypoints"] = [dict(point=[10.0 * i, 20.0, z], pause=0.0) for i, z in enumerate((5.0, 25.0, 45.0))]
    win.editor.commit(select=pid); _draw(app, win)
    win._top_strip.repaint()  # (the axis and labels paint without errors)

    def heights():
        return [w["point"][2] for w in win.parts_panel.part(pid)["waypoints"]]
    gui_points.select(win, pid, []); gui_points.level(win, pid); _draw(app, win)
    assert heights() == [25.0, 25.0, 25.0]  # none selected: the average of all points
    win.editor.undo(); _draw(app, win); assert heights() == [5.0, 25.0, 45.0]
    gui_points.select(win, pid, [2]); gui_points.level(win, pid); _draw(app, win)
    assert heights() == [45.0, 45.0, 45.0]  # one selected: its height
    win.editor.undo(); _draw(app, win)
    gui_points.select(win, pid, [0, 1]); gui_points.level(win, pid); _draw(app, win)
    assert heights() == [15.0, 15.0, 15.0]  # several selected: their average, not that of all points
    win.editor.undo(); _draw(app, win); assert heights() == [5.0, 25.0, 45.0]
    from tomoreveal import gui_topview as tv
    tv.stop(win); assert not errs, errs


def test_the_height_strip_is_readable_on_the_dark_window(window):
    """2026-12-15: the strip's point numbers were black, lost on the dark window; they take the theme's text colour."""
    from tomoreveal import gui_theme, gui_topview as tv
    app, win, errs = window
    pid = _path_part(app, win)
    win.parts_panel.part(pid)["waypoints"] = [dict(point=[10.0 * i, 20.0, z], pause=0.0) for i, z in enumerate((5.0, 25.0))]
    win.editor.commit(select=pid); tv.start(win, pid); _draw(app, win)
    st = win._top_strip; st.setPalette(gui_theme.dark_palette()); st.resize(600, st.height())
    img = st.grab().toImage()
    q = st._xy(0, 2, 5.0)  # point 1: its number is drawn just above it
    light = [QtGui.QColor(img.pixel(x, y)).lightness() for x in range(int(q.x()) - 8, int(q.x()) + 9)
             for y in range(int(q.y()) - 19, int(q.y()) - 8)]
    every = [QtGui.QColor(img.pixel(x, y)).lightness() for x in range(0, img.width(), 7) for y in range(0, img.height(), 5)]
    assert float(np.median(every)) < 80  # a dark strip
    assert max(light) > 150, max(light)  # light text on it
    tv.stop(win); assert not errs, errs


def test_rows_that_wrap_are_not_cut_in_the_path_settings(window):
    """2026-12-15: a row of settings that goes on in a second line (FlowLayout) gets the height of all its lines; in
    the path settings Smooth the path and Update from this view were cut in half."""
    from PySide6 import QtWidgets as QtW
    from tomoreveal.gui_widgets import FlowLayout
    app, win, errs = window
    win.resize(1600, 1000); win.show_step(win.STEP_MOVIE)
    pid = _path_part(app, win)
    win.parts_panel.part(pid)["waypoints"] = [dict(point=[30.0 + 25 * i, 40.0, 10.0], pause=0.0) for i in range(5)]
    from tomoreveal import gui_points
    win.editor.commit(select=pid); win.parts_panel.open(pid); gui_points.select(win, pid, [1])  # (a point selected: Update shows)
    for _ in range(30):
        app.processEvents()
    rows = [w for w in win.findChildren(QtW.QWidget) if isinstance(w.layout(), FlowLayout) and w.isVisibleTo(win.window())
            and w.width() > 0]
    wrapped = [r for r in rows if r.layout().heightForWidth(r.width()) > max(
        (c.sizeHint().height() for c in r.findChildren(QtW.QWidget) if c.parent() is r), default=0) + 4]
    assert any(any(b.text() == "Smooth the path" for b in r.findChildren(QtW.QPushButton)) for r in wrapped)
    for r in wrapped:
        assert r.height() >= r.layout().heightForWidth(r.width()), [b.text() for b in r.findChildren(QtW.QPushButton)]
    assert not errs, errs


def _shows_the_structures(win):
    """The view from above as the preview draws it shows the structures (2026-12-15: an empty new path drew the slice
    alone, a blank picture once the tomogram was hidden, while clicks still found the hidden surfaces)."""
    from tomoreveal import gui_topview as tv
    spec = win.spec_for(); plan, i = win.st.plan_frame(spec, {"t": win.frame / max(1, win.total - 1)})
    s, dspec = tv.draw_state(win, spec, plan.frames, i, (480, 270))
    img = win.st.ren.draw(s, dspec, (480, 270), aa="off")[..., :3].astype(int)
    drawn = (np.abs(img - img[0, 0]).sum(-1) > 30).mean()
    assert drawn > 0.1, drawn


def test_an_empty_path_after_the_overview_shows_the_segmentation_from_above(window):
    """The user's case: the playhead in the overview (tomogram hidden there), + Add part ▸ Camera path through points
    after it: the view from above shows every structure, not a blank picture."""
    app, win, errs = window
    win.show_step(win.STEP_MOVIE)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    win.select_part(ov["id"]); start, n = sb.main_range(sb.build_plan(win.spec_for(), win.st.ds), ov["id"])
    win.frame = start + n - 1; _draw(app, win)
    win.editor.add_points_path(ov["id"]); _draw(app, win)
    assert win.top_edit is not None and not win.parts_panel.part(win.top_edit["pid"])["waypoints"]
    _shows_the_structures(win)
    from tomoreveal import gui_topview as tv
    tv.stop(win); assert not errs, errs


def test_a_new_points_path_is_laid_out_from_above_on_the_top_surface(window):
    """2026-12-15: + Add part ▸ Camera path through points opens the tomogram seen from above (zoom 0.5x for the whole
    path); a click puts the point on the top surface under the mouse; the corner shows what the camera sees at the
    selected point, and clicks still refer to the view from above."""
    app, win, errs = window
    win.show_step(win.STEP_MOVIE); _draw(app, win)
    win.editor.add_points_path(); _draw(app, win)
    pid = win.selected_part; p = win.parts_panel.part(pid)
    assert p["type"] == "path" and win.top_edit is not None and win.top_edit["pid"] == pid
    assert p["zoom_all"] == 0.5 and p.get("top_height") is None
    _shows_the_structures(win)
    meshes = [np.asarray(m.points, float) for m in win.st.ds.meshes.values() if m is not None and m.n_points]
    P = np.concatenate(meshes)
    hits = []
    for f in [(x, y) for x in np.linspace(0.3, 0.7, 5) for y in np.linspace(0.3, 0.7, 5)]:
        n = len(win.parts_panel.part(pid)["waypoints"])
        win.on_click(*f); _draw(app, win)
        ws = win.parts_panel.part(pid)["waypoints"]
        if len(ws) == n + 1:
            q = np.asarray(ws[-1]["point"], float)
            near = P[np.hypot(P[:, 0] - q[0], P[:, 1] - q[1]) < 0.75]
            if len(near) and q[2] > 0.5:  # (on a structure, not on the bottom slice beside one)
                hits.append((q[2], near[:, 2].max()))
    assert len(hits) >= 3, hits  # (several clicks landed on structures)
    for z, top in hits:
        assert z >= top - 3.0, (z, top)  # on the top surface (a sloped one within 3 voxels), not underneath
    from tomoreveal import gui_points
    gui_points.select(win, pid, [1]); _draw(app, win)
    got = win._cam_inset
    assert got is not None and got[1] == 1 and not got[0].isNull() and got[0].width() < win.prev.width()
    n = len(win.parts_panel.part(pid)["waypoints"]); win.on_click(0.5, 0.5); _draw(app, win)  # (still the view from above)
    assert len(win.parts_panel.part(pid)["waypoints"]) == n + 1
    from tomoreveal import gui_topview as tv
    tv.stop(win); assert win._cam_inset is None
    # choosing "moves through points" for a path that followed a structure opens the view from above too
    key = next(k for k in win.st.ds.meshes)
    fol = sb.new_part("path", source=dict(kind="follow", items=[{"structure": key, "component": None}]))
    win.editor.insert(fol); win.parts_panel.open(fol["id"]); _draw(app, win)
    from PySide6 import QtWidgets as QtW
    cb = [c for c in win.findChildren(QtW.QComboBox) if c.findData("points") >= 0 and c.findData("follow") >= 0][-1]
    cb.setCurrentIndex(cb.findData("points")); cb.activated.emit(cb.currentIndex()); _draw(app, win)
    assert win.top_edit is not None and win.top_edit["pid"] == fol["id"]
    assert win.parts_panel.part(fol["id"])["source"]["kind"] == "points"
    tv.stop(win); assert not errs, errs


def test_the_view_from_above_ends_outside_its_path(window):
    """2026-12-19 (the user: the plane and the camera picture stayed through all the scenes): the view from above
    belongs to its path part; selecting another part, moving the playhead onto another part, playing the movie or
    opening another step ends it."""
    app, win, errs = window
    from tomoreveal import gui_topview as tv
    win.show_step(win.STEP_MOVIE); _draw(app, win)
    other = win.spec["shots"][0]["id"]
    win.editor.add_points_path(); _draw(app, win)
    pid = win.selected_part; assert win.top_edit and win.top_edit["pid"] == pid
    win.on_click(0.5, 0.5); win.on_click(0.6, 0.5); _draw(app, win)
    win.select_part(pid); _draw(app, win)
    assert win.top_edit is not None  # (its own part again: still on)
    win.select_part(other); _draw(app, win)
    assert win.top_edit is None and win._cam_inset is None
    # the playhead on another part
    tv.start(win, pid); _draw(app, win); assert win.top_edit is not None
    a, b = sb.main_range(win.editor.plan, pid)
    win.on_scrub(a + 1); _draw(app, win); assert win.top_edit is not None
    o0, _ = sb.main_range(win.editor.plan, other)
    win.on_scrub(o0); _draw(app, win); assert win.top_edit is None
    # another step
    tv.start(win, pid); _draw(app, win)
    win.show_step(win.STEP_LOOK); _draw(app, win); assert win.top_edit is None
    win.show_step(win.STEP_MOVIE); _draw(app, win)
    # playing
    tv.start(win, pid); _draw(app, win)
    win.start_play(); win.stop_play(); _draw(app, win); assert win.top_edit is None
    assert not errs, errs
