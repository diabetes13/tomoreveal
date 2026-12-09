"""PLAN-free-rotation Phase 0: tests that show why the view feels stuck. Each one states the behaviour the plan wants and
fails today (strict expected failures): when a later phase makes one pass, pytest reports it, and its mark comes off.

Today (survey of 3.8.0 + PLAN-3.7 Phase 5):
- the view is tilt + az + zoom + pan; a left drag (`gui.on_drag`) clamps tilt to 0..85 and turns only around Z: no view
  from below, no roll;
- the rotation centre is the focal point (box middle + pan); zoom towards the mouse (`Navigator.zoom_at`) and a
  double-click (`Navigator.double` -> `centre_on`) move it towards the point under the mouse, and `pick_point` also hits
  the tomogram slice, so the centre ends up on the slice;
- the wheel goes through `Navigator.wheel` (zoom 0.3..8) while the Zoom slider and `gui.on_wheel` (only used without a
  navigator) stop at 0.5..3.
"""
import numpy as np
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtTest  # noqa: E402

from test_navigate import finish, pump, window  # noqa: E402,F401 (fixture)

stuck = pytest.mark.xfail(strict=True, raises=AssertionError, reason="PLAN-free-rotation: not built yet")


def centre(win):
    """The point the view turns around: `Navigator.pivot_point()` once Phase 3 adds it, today the focal point."""
    nav = win.nav
    if hasattr(nav, "pivot_point"):
        return np.asarray(nav.pivot_point(), float)
    return np.asarray(win.st.ren.camera_frame()[1], float)


def slice_only(win):
    """A spot (fractions of the picture) where the mouse is over the tomogram slice and not over a structure."""
    ren = win.st.ren
    for fy in np.linspace(0.15, 0.85, 15):
        for fx in np.linspace(0.1, 0.9, 17):
            if ren.pick_point(fx, fy) is not None and ren.pick(fx, fy) is None:
                return float(fx), float(fy)
    pytest.fail("no spot over the slice alone in the demo's main view")


def drag(app, win, start, steps, button=QtCore.Qt.LeftButton):
    QtTest.QTest.mousePress(win.prev, button, QtCore.Qt.NoModifier, start)
    p = start
    for d in steps:
        p = p + d; QtTest.QTest.mouseMove(win.prev, p)
    QtTest.QTest.mouseRelease(win.prev, button, QtCore.Qt.NoModifier, p); pump(app)
    finish(app, win)


def test_a_long_drag_down_turns_the_tomogram_over(window):
    app, win, errors = window
    win.nav.apply(win.nav.look("top"), quick=False); finish(app, win)
    pos, foc, _, _, _ = win.st.ren.camera_frame(); above = (pos - foc) / np.linalg.norm(pos - foc)
    c = win.prev.to_widget(0.5, 0.5).toPoint()
    drag(app, win, c, [QtCore.QPoint(0, 40)] * 12)  # 480 px: about 190 degrees at 0.4 degrees per pixel
    pos, foc, _, _, _ = win.st.ren.camera_frame(); now = (pos - foc) / np.linalg.norm(pos - foc)
    assert not errors, errors
    assert float(now @ above) < -0.5, "the drag stopped at the side view: the tomogram cannot be seen from below"


def test_a_drag_near_the_edge_rolls_the_picture(window):
    app, win, errors = window
    _, _, _, up0, d0 = win.st.ren.camera_frame()
    W = win.prev.to_widget(1.0, 0.5).x() - win.prev.to_widget(0.0, 0.5).x()
    start = win.prev.to_widget(0.5, 0.03).toPoint()  # the top edge: outside the middle 80 % of the height
    drag(app, win, start, [QtCore.QPoint(round(W / 20), 0)] * 4)
    _, _, _, up1, d1 = win.st.ren.camera_frame()
    assert not errors, errors
    assert float(d0 @ d1) > 0.999, "an edge drag should keep the viewing direction"
    assert np.degrees(np.arccos(np.clip(float(up0 @ up1), -1, 1))) > 5, "no drag rolls the picture"


def test_zoom_towards_the_mouse_over_the_slice_keeps_the_centre(window):
    app, win, errors = window
    f = slice_only(win); c0 = centre(win)
    win.nav.wheel(480, f); finish(app, win)
    assert not errors, errors
    assert win.spec["view"]["zoom"] > 1.5
    assert np.linalg.norm(centre(win) - c0) < 1.0, "zooming over the slice pulled the rotation centre towards the slice"


def test_a_double_click_on_the_slice_keeps_the_centre(window):
    app, win, errors = window
    f = slice_only(win); c0 = centre(win)
    win.nav.double(f); finish(app, win)
    assert not errors, errors
    assert np.linalg.norm(centre(win) - c0) < 1.0, "a double-click on the slice moved the rotation centre onto it"


def test_one_zoom_range(window):
    app, win, errors = window
    for _ in range(4):
        win.nav.wheel(480, (0.5, 0.5))
    finish(app, win)
    z = win.spec["view"]["zoom"]
    assert z > 3.0  # the wheel goes past the slider's end today
    assert win.zoom_s.maximum() / 100 >= z, "the Zoom slider stops at 3x while the wheel goes to 8x"


def test_the_preview_shows_a_stored_free_view_and_keeps_it(window):
    """Phase 1: a view with a free orientation draws as stored; zooming keeps it; the Tilt slider ends it."""
    from tomoreveal import orient
    app, win, errors = window
    fr = win.st.ren._framer(win.spec_for(), win.spec_for()["output"]["size"])
    q = orient.turn(orient.from_tilt_az(fr, 0, 0), "x", 150)  # from below
    win.spec["view"]["rot"] = orient.stored(q); win.schedule(0); finish(app, win)
    pos, foc, _, _, _ = win.st.ren.camera_frame()
    assert np.allclose((pos - foc) / np.linalg.norm(pos - foc), orient.axes(q)[0], atol=1e-6)
    win.nav.wheel(240, (0.5, 0.5)); finish(app, win)
    assert win.spec["view"]["zoom"] > 1.2 and win.spec["view"].get("rot") == orient.stored(q)
    win.tilt_s.setValue(30); finish(app, win)
    assert "rot" not in win.spec["view"] and win.spec["view"]["tilt"] == 30
    assert not errors, errors


def test_keep_upright_appears_for_a_free_view(window):
    from PySide6 import QtWidgets
    from tomoreveal import orient
    app, win, errors = window
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    ov["motion"] = "spin"; ov.pop("spin_axis", None); ov.pop("view", None)

    def box():
        win.parts_panel._filled = None; win.select_part(ov["id"]); pump(app)
        return [b for b in win.findChildren(QtWidgets.QCheckBox) if b.text().startswith("Keep the tomogram upright")]
    assert not box()  # a turntable view is always upright
    fr = win.st.ren._framer(win.spec_for(), win.spec_for()["output"]["size"])
    win.spec["view"]["rot"] = orient.stored(orient.turn(orient.from_tilt_az(fr, 40, 0), "y", 30))
    b = box(); assert len(b) == 1
    b[0].setChecked(True); pump(app)
    assert ov["keep_upright"] is True
    assert not errors, errors


def test_a_rolled_view_needs_a_newer_version_an_upright_free_one_does_not():
    """Review 2026-12-09: older versions played a freely turned view as the nearest upright view, without a word."""
    from tomoreveal import orient, project as pj, storyboard as sb
    fr = sb.Framer((60, 200, 300), 16 / 9)
    upright = orient.from_tilt_az(fr, 40.0, 25.0)
    spec = {"view": {"tilt": 40.0, "az": 25.0, "rot": orient.stored(upright)}, "shots": []}
    assert "free_views" not in pj.requires_of(spec)
    spec["view"]["rot"] = orient.stored(orient.turn(upright, orient.screen_axis(upright, "back"), 30.0))  # a roll
    assert "free_views" in pj.requires_of(spec)
    spec["view"].pop("rot"); spec["shots"] = [{"id": "a", "type": "overview", "view": {"rot": orient.stored(
        orient.turn(upright, orient.screen_axis(upright, "back"), 30.0))}}]
    assert "free_views" in pj.requires_of(spec)
