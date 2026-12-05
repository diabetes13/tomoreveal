"""3.7 phase 3.3: the Movie step. Left: Add a part (a gallery of kinds of part), the outline of the parts (number,
name, length, switch), Return to the overview at the end; Reset in the ⋮ menu (PLAN-3.7, design guide-3 "Step 3")."""
from PySide6 import QtCore, QtWidgets

from test_tidy_panels import pump, window  # noqa: F401 (fixture)
from tomoreveal.gui_gallery import PART_TILES, kind_picture


def test_gallery_tiles_add_parts_after_the_playhead(window):
    app, win, errs = window
    win.show_step(win.STEP_MOVIE); pump(app)
    page = win.steps.widget(win.STEP_MOVIE); g = win.gallery
    assert [t.name for t in g.tiles.values()] == [n for _, n, _ in PART_TILES] and all(page.isAncestorOf(t) for t in g.tiles.values())
    assert all(t.isEnabled() for t in g.tiles.values())  # the demo has a tomogram and a segmentation
    assert page.minimumSizeHint().width() <= 360
    first = win.spec["shots"][0]["id"]; win.select_part(first); win.req = {"at": {"part": first, "u": 0.5}}; win.do_preview(); pump(app)
    n = len(win.spec["shots"])
    g.tiles["overview"].click(); pump(app)
    shots = win.spec["shots"]
    assert len(shots) == n + 1 and shots[1]["type"] == "overview" and win.selected_part == shots[1]["id"]  # after part 1, selected
    assert win.inspector.current() == "part"
    g.tiles["hold"].click(); pump(app)
    assert any(p["type"] == "hold" for p in win.spec["shots"])
    win.editor.undo(); win.editor.undo(); pump(app)
    assert len(win.spec["shots"]) == n
    assert not errs, errs


def test_the_pick_tile_is_the_click_mode(window):
    app, win, errs = window
    tile = win.gallery.tiles["pick"]
    assert win.pick_btn is tile and tile.isCheckable()
    tile.click(); pump(app)
    assert tile.isChecked() and win.clicks.mode is not None
    tile.click(); pump(app)
    assert not tile.isChecked() and win.clicks.mode is None
    assert not errs, errs


def test_menu_tiles_and_greyed_tiles(window):
    app, win, errs = window
    g = win.gallery; seen = []
    QtCore.QTimer.singleShot(50, lambda: (seen.append([a.text() for a in QtWidgets.QApplication.activePopupWidget().actions()]),
                                          QtWidgets.QApplication.activePopupWidget().close()))
    g.tiles["card"].click(); pump(app)
    assert seen and seen[0] == ["Title card", "End card (thank you)", "Blank card"]
    win.info = dict(win.info, has_tomogram=False); g.sync()
    assert not g.tiles["slide_up"].isEnabled() and g.tiles["slide_up"].why == "Needs a tomogram"
    assert g.tiles["overview"].isEnabled()
    win.info = dict(win.info, has_tomogram=True); g.sync()
    assert g.tiles["slide_up"].isEnabled() and g.tiles["slide_up"].why == ""
    for kind, _, _ in PART_TILES:
        assert not kind_picture(kind).isNull()
    assert not errs, errs


def test_outline_reset_and_return_to_overview(window):
    app, win, errs = window
    panel = win.parts_panel; pid = win.spec["shots"][0]["id"]; r = panel.rows[pid]
    assert "arrow" not in r and r["num"].text() == "1" and r["on"].isChecked()
    names = [a.text() for a in panel.row_menu(pid).actions() if a.text()]
    assert names == ["Duplicate", "Move up", "Move down", "Delete"]
    page = win.steps.widget(win.STEP_MOVIE)
    assert page.isAncestorOf(win.rto_cb) and page.isAncestorOf(win.movie_more)
    win.editor.add("hold"); pump(app); n = len(win.spec["shots"])
    win.reset_parts_act.trigger(); pump(app)
    assert len(win.spec["shots"]) == 3 < n
    win.editor.undo(); pump(app)
    assert len(win.spec["shots"]) == n
    assert not errs, errs
