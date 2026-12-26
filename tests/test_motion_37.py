"""3.7 phase 6 (level 2 of the design): a drawn switch, the wavy progress bar of making a movie, the loading shape on
the stage while files are read, the pressed corner of the main buttons, and View > Less motion."""
import time

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from tomoreveal import gui_motion as gm
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def wait(app, secs):
    t0 = time.monotonic()
    while time.monotonic() - t0 < secs:
        app.processEvents()


def test_switches_in_the_rows(window):
    app, win, errs = window
    oc = win.overlay_controls; sw = oc.cb["scale_bar"]
    assert isinstance(sw, gm.Switch) and sw.sizeHint() == QtCore.QSize(40, 24)
    pid = win.spec["shots"][0]["id"]; tick = win.parts_panel.rows[pid]["on"]
    assert isinstance(tick, gm.Switch) and tick.isChecked()
    before = win.spec["overlays"]["scale_bar"]["show"]
    win.show_step(win.STEP_LABELS); win.resize(1400, 900); win.show(); pump(app)
    QtTest.QTest.mouseClick(sw, QtCore.Qt.LeftButton); pump(app)
    assert win.spec["overlays"]["scale_bar"]["show"] != before and sw.isChecked() != before
    sw.setChecked(before); assert sw._pos == (1.0 if before else 0.0)  # set from code: no slide
    img = sw.grab().toImage(); assert img.width() >= 40
    tick.setChecked(False); pump(app)
    assert win.parts_panel.part(pid)["on"] is False
    assert not errs, errs


def test_wavy_progress_and_less_motion(window):
    app, win, errs = window
    s = QtCore.QSettings()
    try:
        p = win.progress; assert isinstance(p, gm.WavyProgress) and isinstance(p, QtWidgets.QProgressBar)
        p.setMaximum(200); p.setValue(50); assert abs(p.fraction() - 0.25) < 1e-9
        win.show_step(win.STEP_MAKE); win.resize(1400, 900); win.show(); p.show(); pump(app)
        assert p.isVisible() and p.timer.isActive()  # the wave moves
        img = p.grab().toImage(); assert not img.isNull()
        p.hide(); assert not p.timer.isActive()
        win.less_motion_act.setChecked(True); assert gm.less_motion() and s.value(gm.KEY, type=bool)
        p.show(); pump(app); assert not p.timer.isActive()  # a straight bar
        p.hide()
        sw = win.overlay_controls.cb["legend"]; win.show_step(win.STEP_LABELS); win.resize(1400, 900); win.show(); pump(app)
        was = sw.isChecked(); sw.click(); assert sw._pos == (0.0 if was else 1.0)  # no slide: at its end at once
        assert gm.duration("dur-fast-spatial") == 0
    finally:
        win.less_motion_act.setChecked(False)
    assert not gm.less_motion() and gm.duration("dur-fast-spatial") == 350
    assert not errs, errs


def test_loading_shape_while_files_are_read(window):
    app, win, errs = window
    win.resize(1400, 900); win.show(); pump(app)
    win.set_busy(True, "Reading the files ...")
    try:
        assert win.loading.isHidden()  # a wait shorter than 300 ms shows nothing
        wait(app, 0.45)
        assert win.loading.isVisible() and "Reading" in win.loading.label.text() and win.loading.timer.isActive()
        assert win.loading.parentWidget() is win.stage_w
    finally:
        win.set_busy(False)
    assert win.loading.isHidden() and not win.loading.timer.isActive()
    assert not errs, errs


def test_the_pressed_corner(window):
    app, win, errs = window
    win.show_step(win.STEP_MAKE); win.resize(1400, 900); win.show(); pump(app)
    b = win.go_btn; c = b._corner; assert c.rest == 6 and c.pressed == 3  # (2026-12-26: small corners)
    win.less_motion_act.setChecked(True)  # instant: easy to check
    try:
        ev = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonPress, QtCore.QPointF(5, 5), QtCore.QPointF(5, 5), QtCore.Qt.LeftButton,
                               QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
        c.eventFilter(b, ev); assert c.radius == 3 and "3px" in b.styleSheet()
        ev = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonRelease, QtCore.QPointF(5, 5), QtCore.QPointF(5, 5), QtCore.Qt.LeftButton,
                               QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
        c.eventFilter(b, ev); assert c.radius == 6
    finally:
        win.less_motion_act.setChecked(False)
    c._go(3); wait(app, 0.4); assert c.radius == 3  # with motion: it gets there over the fast duration
    c._go(6); wait(app, 0.4); assert c.radius == 6
    assert not errs, errs
