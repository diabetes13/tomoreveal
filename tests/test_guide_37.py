"""3.7 phase 4: guidance, messages and one undo (PLAN-3.7; design guide-2 "Guiding the user"): the empty stage,
messages at the bottom of the stage (Snackbar), the banner while a click chooses something (PickBanner), one coach
card per step (closed per project), badges on the rail, and Edit > Undo for every change."""
import argparse
import sys

import pytest
from PySide6 import QtCore, QtGui, QtTest

from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_empty_stage_then_the_movie_and_a_message_with_play(tmp_path, demo):
    from tomoreveal.gui import build_gui
    app, win = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    try:
        pump(app)
        assert win.right.currentIndex() == 3 and win.empty.add_btn.isVisibleTo(win) and not win.coach.isVisibleTo(win)
        assert all(b.badge is None for b in win.steps.buttons)
        win.empty.set_drop(True); assert win.empty.head.text() == "Drop to load"
        win.empty.set_drop(False); assert win.empty.head.text().startswith("Drop your tomogram")
        loop = QtCore.QEventLoop(); win.load(paths=[demo["tomogram"], demo["labels"]]); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 40)
        if win.st.ren is None:
            pytest.skip("3D rendering is not available here")
        assert win.right.currentIndex() == 0 and win.msg_lbl.text() == "Your movie is ready to play."
        assert win.snack.action.text() == "Play" and not win.snack.action.isHidden() and win.snack.parentWidget() is win.stage_w
        assert win.steps.buttons[win.STEP_DATA].badge == "done"
        win.snack.action.click(); pump(app)
        assert win.playing and win.snack.isHidden()
        win.stop_play()
        win.say(""); assert win.snack.isHidden()
        win.say("Something went wrong", "err"); assert win.snack.timer.interval() == 8000 and "color:" in win.msg_lbl.styleSheet()
        win.start_over(); pump(app)
        assert win.right.currentIndex() == 3 and win.coach_closed == set() and win.steps_seen == set()
        assert not errs, errs
    finally:
        sys.excepthook = old; win.close()


def test_the_banner_says_what_a_click_is_for(window):
    app, win, errs = window
    win.resize(1400, 900); win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    win.pick_btn.trigger(); pump(app)
    assert win.banner.isVisible() and "close-up" in win.banner.label.text() and win.banner.parentWidget() is win.stage_w
    assert win.banner.geometry().top() >= win.right.geometry().top()  # under the Movie / Slices switch, over the picture
    win.banner.close_btn.click(); pump(app)
    assert win.banner.isHidden() and win.clicks.mode is None and not win.pick_btn.isChecked()
    win.pick_btn.trigger(); pump(app); QtTest.QTest.keyClick(win.prev, QtCore.Qt.Key_Escape); pump(app)
    assert win.banner.isHidden() and win.clicks.mode is None
    assert not errs, errs


def test_one_coach_card_closed_for_the_project_and_badges(window):
    app, win, errs = window
    win.show_step(win.STEP_MOVIE); pump(app)
    assert win.coach.isVisibleTo(win) and win.coach.title.text() == "This is your movie" and win.coach.key == "tip:movie"
    win.coach.close_btn.click(); pump(app)
    assert not win.coach.isVisibleTo(win) and "tip:movie" in win.coach_closed
    win.show_step(win.STEP_LOOK); pump(app)
    assert win.coach.key == "tip:look" and win.steps.buttons[win.STEP_LOOK].badge == "done"  # opened once
    win.show_step(win.STEP_MOVIE); pump(app)
    assert not win.coach.isVisibleTo(win)  # closed stays closed
    ui = win.project.ui_state()
    assert "tip:movie" in ui["coach_closed"] and "look" in ui["steps_seen"]
    assert win.steps.buttons[win.STEP_MOVIE].badge is None and win.steps.buttons[win.STEP_MAKE].badge is None
    win.saved_movie_spec = win.spec_key(); win.sync_guide()
    assert win.steps.buttons[win.STEP_MAKE].badge == "done" and "(done)" in win.steps.buttons[win.STEP_MAKE].toolTip()
    win.spec["shots"][0]["seconds"] += 1; win.editor.commit(); pump(app)
    assert win.steps.buttons[win.STEP_MAKE].badge is None  # changed since the movie was saved
    for p in win.spec["shots"]:
        p["on"] = False
    win.editor.commit(); win.prev_timer.stop(); win.do_preview(); win.sync_guide()
    assert win.steps.buttons[win.STEP_MAKE].badge == 1  # one thing stops the movie
    assert not errs, errs


def test_one_undo_for_every_change(window):
    app, win, errs = window
    win.resize(1400, 900); win.show(); pump(app)
    n = len(win.spec["shots"]); pid = win.spec["shots"][0]["id"]; win.select_part(pid); pump(app)
    win.sync_edit_menu(); assert win.act_del.isEnabled()
    win.act_del.trigger(); pump(app)
    assert len(win.spec["shots"]) == n - 1
    win.act_undo.trigger(); pump(app)
    assert len(win.spec["shots"]) == n
    az = win.spec["view"]["az"]; win.set_view(az=az + 30); win.editor.record(); pump(app)  # a view change is a step too
    assert win.act_undo.shortcut().matches(QtGui.QKeySequence("Ctrl+Z")) == QtGui.QKeySequence.ExactMatch  # anywhere in the window
    win.act_undo.trigger(); pump(app)
    assert abs(win.spec["view"]["az"] - az) < 1e-6
    win.set_busy(True); assert not win.act_undo.isEnabled() and not win.act_redo.isEnabled()
    win.set_busy(False); assert win.act_redo.isEnabled()
    acts = [a.text() for a in win.edit_menu.actions() if a.text()]
    assert acts[:2] == ["Undo", "Redo"] and [a.text() for a in win.menuBar().actions()][:3] == ["File", "Edit", "View"]
    assert not errs, errs
