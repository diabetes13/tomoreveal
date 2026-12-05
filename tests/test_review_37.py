"""Fixes from the review of 3.7.0: every Undo is blocked while a movie is made."""
import json

from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def _start_movie(win, app, folder, name):
    win.show(); win.show_step(win.STEP_MAKE); pump(app)
    win.quality_cb.setCurrentIndex(0); win.folder_le.setText(str(folder)); win.name_le.setText(name)
    for f, cb in win.export.fmt.items():
        cb.setChecked(f == "mp4")
    win.make_movie(); pump(app)
    assert win.gen is not None


def test_no_undo_of_any_kind_while_a_movie_is_made(window, tmp_path):
    """The app bar's Undo and Redo changed the settings while the movie was made (the Edit menu did not), and the Make
    movie step was then ticked as done for settings the movie was not made with."""
    app, win, errs = window
    ed = win.editor
    win.set_view(tilt=15, az=40); ed.record_pending(); ed.record()
    win.set_view(tilt=25, az=60); ed.record_pending(); ed.record(); pump(app)
    ed.undo(); pump(app)  # something to redo as well
    assert ed.history.can_undo and ed.history.can_redo
    before = json.dumps(win.spec, sort_keys=True)
    _start_movie(win, app, tmp_path, "undo_check")
    bar = win.app_bar
    try:  # (a failed check must not leave the movie running: closing the window would then wait for an answer)
        assert not bar.undo.isEnabled() and not bar.redo.isEnabled()
        assert not win.act_undo.isEnabled() and not win.act_redo.isEnabled()
        for click in (bar.undo.click, bar.redo.click, ed.undo, ed.redo, ed.undo_btn.click, lambda: win._edit("undo")):
            click(); pump(app)
            assert json.dumps(win.spec, sort_keys=True) == before
    finally:
        win.cancel_render(); pump(app, 50)
    assert win.gen is None and bar.undo.isEnabled() and bar.redo.isEnabled()  # usable again afterwards
    bar.undo.click(); pump(app)
    assert json.dumps(win.spec, sort_keys=True) != before
    assert not errs, errs

