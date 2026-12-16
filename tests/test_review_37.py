"""Fixes from the review of 3.7.0: every Undo is blocked while a movie is made, and every page of the inspector fits
its 360 px (rows of settings go on in a second line)."""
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


def test_every_inspector_page_fits(window):
    """3.7.0: a card needed 571 px, a camera path 443 px and the Slices view 389 px of the inspector's 360 px."""
    from PySide6 import QtWidgets
    from tomoreveal import storyboard as sb
    from tomoreveal.gui_fold import Section
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)

    def width(key):
        page = win.inspector.pages[key]["page"]
        for s in page.findChildren(Section):  # folded sections count too
            s.set_open(True, remember=False)
        pump(app)
        return page.minimumSizeHint().width()
    wide = {}
    for kind in ("slide", "overview", "hold", "card", "path"):
        p = sb.new_part(kind); win.spec["shots"] = [p]; win.editor.commit(); win.select_part(p["id"]); pump(app)
        wide[kind] = width("part")
    win.spec["shots"] = []; win.editor.commit()
    win.add_focus({"class": list(win.spec["classes"])[0]}, "close-up"); pump(app)
    wide["close-up"] = width("part")
    win.stage_btns["slices"].click(); pump(app)
    wide["slices"] = width("slices")
    win.stage_btns["movie"].click(); pump(app)
    for key in ("data", "file", "structure", "look", "label", "make"):
        wide[key] = width(key)
    # (2026-12-17: the page shares its 360 px with the scroll bar when sections are open: a page of 354 px scrolled sideways)
    room = 360 - app.style().pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent)
    assert all(w <= room for w in wide.values()), (room, wide)
    assert not errs, errs


def test_a_row_of_settings_goes_on_in_a_second_line():
    """FlowLayout: side by side when there is room, two lines when not; never wider than its widest widget."""
    from PySide6 import QtWidgets
    from tomoreveal.gui_widgets import flow_row
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    a, b = QtWidgets.QPushButton("first setting here"), QtWidgets.QPushButton("second setting here")
    row = flow_row(a, b); lay = row.layout()
    assert lay.minimumSize().width() == max(a.minimumSizeHint().width(), b.minimumSizeHint().width())
    wide = a.sizeHint().width() + b.sizeHint().width() + 20
    row.resize(wide, lay.heightForWidth(wide)); row.show(); app.processEvents()
    assert a.geometry().top() == b.geometry().top() and b.geometry().left() > a.geometry().right()
    narrow = max(a.sizeHint().width(), b.sizeHint().width()) + 4
    row.resize(narrow, lay.heightForWidth(narrow)); app.processEvents()
    assert b.geometry().top() > a.geometry().bottom() and b.geometry().left() == a.geometry().left()
    assert lay.heightForWidth(narrow) > lay.heightForWidth(wide)
    b.hide(); app.processEvents()
    assert lay.heightForWidth(narrow) == lay.heightForWidth(wide)  # a hidden widget takes no room
    row.close()
