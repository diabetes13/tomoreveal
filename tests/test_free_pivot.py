"""PLAN-free-rotation Phase 3: the turning centre (the middle of the segmentation, a point set by a double-click, or
the middle of the picture), kept apart from where the camera looks."""
import numpy as np
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtTest  # noqa: E402

from tomoreveal import gui_turn as gt  # noqa: E402
from test_navigate import finish, pump, window  # noqa: E402,F401 (fixture)


def structure_spot(win):
    ren = win.st.ren
    for fy in np.linspace(0.2, 0.8, 13):
        for fx in np.linspace(0.2, 0.8, 13):
            if ren.pick(fx, fy) is not None:
                return float(fx), float(fy)
    pytest.fail("no structure in the picture")


def drag(app, win, d=QtCore.QPoint(25, 12), n=5):
    c = win.prev.to_widget(0.5, 0.5).toPoint()
    QtTest.QTest.mousePress(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, c); p = c
    for _ in range(n):
        p = p + d; QtTest.QTest.mouseMove(win.prev, p)
    QtTest.QTest.mouseRelease(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p); pump(app); finish(app, win)


def test_the_default_centre_is_the_middle_of_the_segmentation(window):
    app, win, errors = window
    ds = win.st.ds; P = win.nav.pivot_point()
    los = np.array([[ds.bbox[k][2].start, ds.bbox[k][1].start, ds.bbox[k][0].start] for k in ds.meshes])
    his = np.array([[ds.bbox[k][2].stop - 1, ds.bbox[k][1].stop - 1, ds.bbox[k][0].stop - 1] for k in ds.meshes])
    assert np.allclose(P, (los.min(0) + his.max(0)) / 2)
    k = next(iter(ds.meshes)); key = ds.key_of(k)
    win.spec["classes"][key]["show"] = False
    assert not np.allclose(gt.shown_middle(win), P) or len(ds.meshes) == 1  # what is hidden does not count
    win.spec["classes"][key]["show"] = True
    assert not errors, errors


def test_a_drag_turns_around_the_centre_and_zoom_or_pan_leave_it(window):
    app, win, errors = window
    win.nav.apply(dict(win.nav.view(), pan=[30.0, -20.0, 5.0]), quick=False); finish(app, win)  # moved off the middle
    P = win.nav.pivot_point(); a, ok = win.st.ren.project(P); assert ok
    drag(app, win)
    b, ok = win.st.ren.project(P); assert ok
    assert np.allclose(a, b, atol=1e-3), (a, b)  # the centre stays where it was in the picture
    assert np.allclose(win.nav.pivot_point(), P)
    win.nav.marker_until = __import__("time").monotonic() + 5
    assert np.allclose(win.nav.marker()[0], b, atol=1e-3)  # the marker is drawn at the centre
    win.nav.wheel(360, (0.2, 0.7)); finish(app, win)
    assert np.allclose(win.nav.pivot_point(), P)
    assert not errors, errors


def test_double_click_a_structure_sets_the_centre_and_c_resets_it(window):
    app, win, errors = window
    P0 = win.nav.pivot_point(); f = structure_spot(win); hit = np.asarray(win.st.ren.pick(*f)[1], float)
    win.nav.double(f); finish(app, win)
    assert np.allclose(win.spec["view"]["pivot"], hit) and np.allclose(win.nav.pivot_point(), hit)
    _, foc, _, _, _ = win.st.ren.camera_frame(); assert np.linalg.norm(foc - hit) < 1.0  # brought to the middle
    win.sync_turning(); assert win.pivot_acts["point"].isChecked()
    win.prev.setFocus(); QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_C); finish(app, win)
    assert "pivot" not in win.spec["view"] and np.allclose(win.nav.pivot_point(), P0)
    win.editor.record_pending(); win.editor.undo(); pump(app)
    assert np.allclose(win.spec["view"]["pivot"], hit)  # one undo step each
    assert not errors, errors


def test_the_middle_of_the_picture_follows_panning(window):
    app, win, errors = window
    win.pivot_acts["picture"].trigger(); pump(app)
    assert win.spec["pivot_mode"] == "picture"
    P0 = win.nav.pivot_point(); win.nav.apply(win.nav.pan_by(win.nav.view(), 0.1, 0.0), quick=False); finish(app, win)
    _, foc, _, _, _ = win.st.ren.camera_frame()
    assert np.linalg.norm(win.nav.pivot_point() - P0) > 1 and np.allclose(win.nav.pivot_point(), foc, atol=1e-6)
    win.pivot_acts["shown"].trigger(); pump(app)
    assert "pivot_mode" not in win.spec
    assert not errors, errors


def test_turning_with_the_playhead_in_a_rocking_part_keeps_the_centre(window):
    """The user's report: with the picture moved off the middle, the turn did not go around the centre. The playhead was
    in a part that rocks, so the picture was the view turned by the rock; turning now shows the view itself."""
    from tomoreveal import storyboard as sb
    app, win, errors = window
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    ov.update(motion="rock", angle=30, ease_start="sudden", ease_end="sudden"); ov.pop("view", None); win.editor.commit(); pump(app)
    plan = win.timeline.canvas.plan; a, n = sb.main_range(plan, ov["id"]); win.frame = a + n // 4
    win.req = {"frame": win.frame}; win.prev_timer.stop(); win.do_preview(); pump(app)
    assert abs(plan.frames[win.frame]["pose"]["az"] - win.spec["view"]["az"]) > 20  # the picture is rocked
    c = win.prev.to_widget(0.5, 0.5).toPoint()
    QtTest.QTest.mousePress(win.prev, QtCore.Qt.RightButton, QtCore.Qt.NoModifier, c); p = c
    for _ in range(4):
        p = p + QtCore.QPoint(30, 15); QtTest.QTest.mouseMove(win.prev, p); pump(app, 5)
    QtTest.QTest.mouseRelease(win.prev, QtCore.Qt.RightButton, QtCore.Qt.NoModifier, p); pump(app)
    win.prev_timer.stop(); win.do_preview(); pump(app)
    P = win.nav.pivot_point(); a0, ok = win.st.ren.project(P); assert ok
    QtTest.QTest.mousePress(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, c); p = c
    for _ in range(6):
        p = p + QtCore.QPoint(25, 10); QtTest.QTest.mouseMove(win.prev, p); pump(app, 5)
        b, ok = win.st.ren.project(P)
        assert ok and np.allclose(a0, b, atol=1e-3), (a0, b)
    QtTest.QTest.mouseRelease(win.prev, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p); pump(app)
    win.frame = 0; win.prev_timer.stop(); win.do_preview(); pump(app)
    assert win._view_hold is None  # the playhead moved: the movie's own frames again
    assert not errors, errors


def test_zoomed_in_a_drag_turns_around_the_surface_at_the_middle(window):
    """2026-12-18 (the user: hard to turn when zoomed in; like ChimeraX): once what is shown does not fit in the
    picture, a drag turns around the point on the surface at the picture's middle, which stays there."""
    app, win, errors = window
    f = structure_spot(win); hit = np.asarray(win.st.ren.pick(*f)[1], float)
    win.nav.centre_on(hit) if hasattr(win.nav, "centre_on") else None
    v = win.nav.view(); look = gt.look_at(win, v); P0 = gt.pivot_of(win, v)
    win.nav.apply(dict(v, zoom=8.0, pan=[float(a) for a in np.add(v.get("pan") or [0, 0, 0], hit - look)]), quick=False); finish(app, win)
    P = win.st.ren.pick_point(0.5, 0.5)
    if P is None:
        pytest.skip("no surface at the middle of this zoomed picture")
    assert not np.allclose(gt.drag_centre(win, P0), P0)
    drag(app, win, d=QtCore.QPoint(10, 4), n=3)
    b, ok = win.st.ren.project(P); assert ok
    assert np.allclose(b, (0.5, 0.5), atol=0.02), b  # (around the middle of the old pivot it would swing far away)
    assert not errors, errors
