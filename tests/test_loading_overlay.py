"""The loading indicator over the empty stage: while the first files are read, the empty stage's headline, text and
buttons step aside, so the turning shape, its line and Cancel are not drawn on top of them, and its card has a
background of its own (it also shows over the picture during other long jobs)."""
import argparse
import sys

from test_motion_37 import wait
from test_tidy_panels import pump


def test_the_empty_stage_steps_aside_while_files_are_read(tmp_path):
    from tomoreveal.gui import build_gui
    app, win = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    try:
        win.resize(1400, 900); win.show(); pump(app)
        assert win.right.currentIndex() == 3 and win.empty.add_btn.isVisibleTo(win)  # the empty stage, before any data
        win.set_busy(True, "Reading the files ...")
        wait(app, 0.45)  # the indicator shows after 300 ms
        assert win.loading.isVisible()
        # before the fix: the headline, Add files and Try demo data were still there, under the indicator, and Add files
        # still opened the file dialog (and then did nothing, as a second job is refused while one runs)
        assert not win.empty.head.isVisibleTo(win) and not win.empty.add_btn.isVisibleTo(win)
        assert not win.empty.demo_btn.isVisibleTo(win)
        win.set_busy(False); pump(app)
        assert win.loading.isHidden() and win.empty.add_btn.isVisibleTo(win)  # back, e.g. after Cancel
        assert "QFrame#loading" in app.styleSheet()  # the card's own background, in both themes
        assert not errs, errs
    finally:
        sys.excepthook = old; win.close()
