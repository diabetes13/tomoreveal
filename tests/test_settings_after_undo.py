"""Fix set 5, batch 5 (W-05): after Undo the pages of a cut and a fill show the values of the settings, and a box beside
the one changed does not write an undone value back."""
from PySide6 import QtWidgets as QtW

from tomoreveal import cuts as cm, fills as F
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def by_tip(page, kind, text):
    return next(b for b in page.findChildren(kind) if b.toolTip().startswith(text) and b.isVisibleTo(page))


def step(app, win):
    win.editor.record_pending(); pump(app)


def test_a_cut_shows_what_undo_gave_back(window):
    app, win, errs = window; win.show_step(win.STEP_MOVIE); win.cuts_panel.add("box"); pump(app)
    page = win.cut_settings; tilt = lambda: by_tip(page, QtW.QSpinBox, "Tilts the box"); turn = lambda: by_tip(page, QtW.QSpinBox, "Then turns it")
    tilt().setValue(30); step(app, win); assert cm.cuts_of(win.spec)[0]["tilted"]["tilt"] == 30.0
    win.editor.undo(); pump(app)
    assert not cm.cuts_of(win.spec)[0].get("tilted") and tilt().value() == 0
    turn().setValue(20); step(app, win); assert cm.cuts_of(win.spec)[0]["tilted"] == {"tilt": 0.0, "turn": 20.0}
    win.editor.undo(); pump(app); win.editor.redo(); pump(app); assert turn().value() == 20
    assert not errs, errs


def test_a_fill_shows_what_undo_gave_back(window):
    app, win, errs = window
    f = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, 3]}, name="All"); win.spec["fills"] = [f]; win.editor.commit()
    from tomoreveal.gui_fills import select_fill
    select_fill(win, f["id"]); pump(app); page = win.fill_settings
    op = lambda: by_tip(page, QtW.QSpinBox, "How solid"); was = op().value()
    op().setValue(37); step(app, win); assert F.fills_of(win.spec)[0]["opacity"] == 0.37
    win.editor.undo(); pump(app)
    assert op().value() == was
    assert not errs, errs


def test_typing_a_name_is_not_interrupted(window):
    """The box typed in stays the same box when the change becomes an Undo step."""
    app, win, errs = window; win.show_step(win.STEP_MOVIE); win.cuts_panel.add("box"); pump(app)
    for page in (win.cut_settings,):
        name = by_tip(page, QtW.QLineEdit, "The cut's name"); name.setText("Ho"); name.textEdited.emit("Ho")
        step(app, win); win.build_controls(); pump(app)
        assert by_tip(page, QtW.QLineEdit, "The cut's name") is name and name.text() == "Ho"
    f = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, 3]}, name="All"); win.spec["fills"] = [f]; win.editor.commit()
    from tomoreveal.gui_fills import select_fill
    select_fill(win, f["id"]); pump(app); name = by_tip(win.fill_settings, QtW.QLineEdit, "The fill's name"); name.textEdited.emit("Ho")
    step(app, win); win.build_controls(); pump(app)
    assert by_tip(win.fill_settings, QtW.QLineEdit, "The fill's name") is name
    assert not errs, errs


def test_a_fill_that_is_stopped_after_a_change_says_so(window, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_fills as gf
    f = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, 3]}, name="All"); win.spec["fills"] = [f]; win.editor.commit()
    gf.select_fill(win, f["id"]); pump(app)
    monkeypatch.setattr(gf, "stopped", lambda w, f: True)
    by_tip(win.fill_settings, QtW.QSpinBox, "How solid").setValue(41); step(app, win); win.build_controls(); pump(app)
    assert any(b.text() == "Make them" for b in win.fill_settings.findChildren(QtW.QPushButton))
    assert not errs, errs
