"""In a close-up the mouse wheel, the + and - keys and Ctrl + right drag never zoom the main view (that jumped back to
the overview): they zoom the close-up itself (2026-12-16); a locked one says where its zoom is set instead."""
import copy

import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtGui, QtTest  # noqa: E402

from tomoreveal import storyboard as sb  # noqa: E402
from test_navigate import finish, pump, window  # noqa: E402,F401 (fixture)


def at_closeup(app, win):
    key = win.st.ds.key_of(next(iter(win.st.ds.meshes)))
    win.add_focus({"class": key}, "close"); pump(app); finish(app, win)
    f = next(p for p in win.spec["shots"] if p["type"] == "focus")
    plan = win.timeline.canvas.plan; a, n = sb.main_range(plan, f["id"]); win.frame = a + n // 2
    win.prev_timer.stop(); win.do_preview(); pump(app)
    assert win.view_source() is f and win.nav.closeup_here() is f
    return f


def test_zooming_in_a_closeup_zooms_the_closeup_not_the_main_view(window):
    """2026-12-16 (the user: the zoom into a model could not be zoomed): the wheel, + / - and Ctrl + right drag zoom the
    close-up itself (its Zoom box); the main view never changes. A close-up whose view is locked still says why not."""
    app, win, errors = window
    f = at_closeup(app, win); view0 = copy.deepcopy(win.spec["view"]); frame0 = win.frame
    z = lambda: float(win.parts_panel.part(f["id"]).get("zoom", 1.0))  # noqa: E731
    z0 = z()
    win.prev.wheelEvent(QtGui.QWheelEvent(QtCore.QPointF(300, 200), QtCore.QPointF(300, 200), QtCore.QPoint(), QtCore.QPoint(0, 120),
                                          QtCore.Qt.NoButton, QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False)); pump(app)
    z1 = z(); assert z1 != pytest.approx(z0)
    QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_Plus); pump(app)
    z2 = z(); assert z2 == pytest.approx(min(4.0, z1 * 1.25))
    c = win.prev.rect().center()
    QtTest.QTest.mousePress(win.prev, QtCore.Qt.RightButton, QtCore.Qt.ControlModifier, c)
    QtTest.QTest.mouseMove(win.prev, c + QtCore.QPoint(0, 40))
    QtTest.QTest.mouseRelease(win.prev, QtCore.Qt.RightButton, QtCore.Qt.ControlModifier, c + QtCore.QPoint(0, 40)); pump(app)
    assert z() < z2  # (down = further away)
    finish(app, win)
    assert win.spec["view"] == view0 and win.frame == frame0 and win.nav._anim is None
    win.parts_panel.part(f["id"])["locked"] = True; win.say("")
    QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_Plus); pump(app)
    assert "can't zoom here" in win.snack.label.text()
    win.snack.action.click(); pump(app)  # Open settings: the close-up is selected in the Movie step
    assert win.selected_part == f["id"] and win.steps.currentIndex() == win.STEP_MOVIE
    assert not errors, errors


def test_zooming_outside_a_closeup_still_works(window):
    app, win, errors = window
    z0 = win.spec["view"].get("zoom", 1.0)
    QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_Plus); pump(app); finish(app, win)
    assert win.spec["view"]["zoom"] == pytest.approx(z0 * 1.25)
    assert not errors, errors
