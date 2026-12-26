"""2026-12-26: the window follows the design's mockup: panes on a tinted window, a neutral ground round the picture, one
timeline bar, the step's name on top, room before the text of a number box."""
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtGui, QtWidgets  # noqa: E402

from tomoreveal import gui_theme, gui_tokens as tk  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def colour_at(win, w, x, y):
    p = w.mapTo(win, QtCore.QPoint(x, y)); return QtGui.QColor(win.grab().toImage().pixel(p)).name()


@pytest.mark.parametrize("dark", [False, True])
def test_panes_and_ground(window, dark):
    app, win, errors = window
    try:
        gui_theme.apply_theme(app, "dark" if dark else "light"); win.resize(1400, 1000); win.show_step(win.STEP_MOVIE); pump(app)
        want = tk.colour("surface", dark)
        assert colour_at(win, win.steps.panel, 3, win.steps.panel.height() // 2) == want
        assert colour_at(win, win.timeline, win.timeline.width() // 2, 3) == want
        a = win.prev.to_widget(0, 0); assert a.y() > 40  # (a strip above the picture)
        assert colour_at(win, win.prev, win.prev.width() // 2, int(a.y()) - 8) == tk.colour("stage", dark)
        corner = win.steps.panel.mapTo(win, QtCore.QPoint(0, 0))  # round corners: the window's own colour shows there
        assert QtGui.QColor(win.grab().toImage().pixel(corner)).name() != want
    finally:
        gui_theme.apply_theme(app, "light")
    assert not errors, errors


def test_the_whole_picture_is_shown(window):
    """The preview's padding cut 6 px off each side of the picture."""
    app, win, errors = window
    assert win.prev.contentsRect() == win.prev.rect()


def test_name_of_the_step_and_one_bar(window):
    app, win, errors = window
    for i in range(win.steps.count()):
        win.show_step(i); pump(app)
        assert win.steps.head.text() == win.steps.tabText(i) and win.steps.count_lbl.text() == f"{i + 1} of 6"
    win.show_step(win.STEP_MOVIE); pump(app)
    assert not win.coach.isVisible() or win.coach.geometry().top() > win.steps.head.geometry().top()
    tl = win.timeline
    assert abs(tl.mapFromGlobal(win.play_btn.mapToGlobal(win.play_btn.rect().center())).y()
               - tl.mapFromGlobal(win.editor.del_btn.mapToGlobal(win.editor.del_btn.rect().center())).y()) <= 3
    assert win.play_btn.mapTo(tl, QtCore.QPoint(0, 0)).y() < tl.canvas.y()


def test_room_before_the_number(window):
    app, win, errors = window
    win.show_step(win.STEP_MOVIE); win.select_part(win.spec["shots"][0]["id"]); pump(app)
    boxes = [b for b in win.findChildren(QtWidgets.QAbstractSpinBox) if b.isVisible()]
    assert boxes and all(b.lineEdit().textMargins().left() >= 6 for b in boxes)
    for b in boxes:  # and the text still fits
        e = b.lineEdit(); assert e.fontMetrics().horizontalAdvance(e.text()) + 6 <= e.width(), e.text()


def test_the_greys_are_neutral_and_the_text_reads():
    """Nothing beside the picture may tint the structures' colours: every ground and line is a pure grey."""
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]; v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

    def contrast(a, b):
        a, b = sorted((lum(a), lum(b)), reverse=True); return (a + 0.05) / (b + 0.05)
    for dark in (False, True):
        t = tk.theme(dark)
        for k in t:
            if k.startswith(("surface", "stage", "outline", "secondary", "primary", "disabled")):
                assert t[k][1:3] == t[k][3:5] == t[k][5:7], k
        for ink, ground in (("on-surface", "surface"), ("on-surface-variant", "surface"), ("on-surface-variant", "surface-container"),
                            ("on-surface-variant", "secondary-container"), ("on-primary", "primary"), ("on-secondary-container", "secondary-container"),
                            ("on-primary-container", "primary-container"), ("on-tertiary-container", "tertiary-container"),
                            ("inverse-primary", "inverse-surface")):
            assert contrast(t[ink], t[ground]) >= 4.5, (dark, ink, ground)
        assert contrast(t["outline"], t["surface"]) >= 3 and contrast(t["playhead"], t["surface"]) >= 3
