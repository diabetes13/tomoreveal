"""3.7 phase 3.3: the Movie step. Left: Add a part (a gallery of kinds of part), the outline of the parts (number,
name, length, switch), Return to the overview at the end; Reset in the ⋮ menu (PLAN-3.7, design guide-3 "Step 3")."""
from PySide6 import QtCore, QtWidgets

from test_tidy_panels import pump, window  # noqa: F401 (fixture)
from tomoreveal.gui_gallery import PART_TILES, kind_picture


def test_add_a_part_menu_adds_parts_after_the_playhead(window):
    app, win, errs = window
    win.show_step(win.STEP_MOVIE); pump(app)
    page = win.steps.widget(win.STEP_MOVIE); g = win.gallery
    assert page.isAncestorOf(g.button) and g.button.menu() is g.menu  # one button with a drop-down menu (user's wish)
    assert [a.name for a in g.entries.values()] == [n for _, n, _ in PART_TILES]
    assert [a.text().split("  (")[0] for a in g.menu.actions() if not a.isSeparator()][:-1] == [n for _, n, _ in PART_TILES]  # (the last: a whole movie)
    g.sync()  # the demo has a tomogram and a segmentation; no model yet (2026-12-16: Zoom into a model waits for one)
    assert all(a.isEnabled() for k, a in g.entries.items() if k != "model") and not g.entries["model"].isEnabled()
    assert page.minimumSizeHint().width() <= 360
    first = win.spec["shots"][0]["id"]; win.select_part(first); win.req = {"at": {"part": first, "u": 0.5}}; win.do_preview(); pump(app)
    n = len(win.spec["shots"])
    g.entries["overview"].trigger(); pump(app)
    shots = win.spec["shots"]
    assert len(shots) == n + 1 and shots[1]["type"] == "overview" and win.selected_part == shots[1]["id"]  # after part 1, selected
    assert win.inspector.current() == "part"
    g.entries["hold"].trigger(); pump(app)
    assert any(p["type"] == "hold" for p in win.spec["shots"])
    win.editor.undo(); win.editor.undo(); pump(app)
    assert len(win.spec["shots"]) == n
    assert not errs, errs


def test_the_pick_entry_is_the_click_mode(window):
    app, win, errs = window
    a = win.gallery.entries["pick"]
    assert win.pick_btn is a and a.isCheckable()
    a.trigger(); pump(app)
    assert a.isChecked() and win.clicks.mode is not None
    a.trigger(); pump(app)
    assert not a.isChecked() and win.clicks.mode is None
    assert not errs, errs


def test_submenus_and_greyed_entries(window):
    app, win, errs = window
    g = win.gallery
    g.subs["card"].aboutToShow.emit()
    assert [a.text() for a in g.subs["card"].actions()] == ["Title card", "End card (thank you)", "Blank card"]
    g.subs["closeup"].aboutToShow.emit(); assert g.subs["closeup"].actions()  # the structures to choose from
    win.info = dict(win.info, has_tomogram=False); g.sync()
    a = g.entries["slide_up"]
    assert not a.isEnabled() and a.why == "needs a tomogram" and a.text() == "Slide up  (needs a tomogram)"
    assert g.entries["overview"].isEnabled()
    win.info = dict(win.info, has_tomogram=True); g.sync()
    assert g.entries["slide_up"].isEnabled() and g.entries["slide_up"].why == "" and g.entries["slide_up"].text() == "Slide up"
    for kind, _, _ in PART_TILES:
        assert not kind_picture(kind).isNull()
    assert not errs, errs


def test_outline_reset_and_return_to_overview(window):
    app, win, errs = window
    panel = win.parts_panel; pid = win.spec["shots"][0]["id"]; r = panel.rows[pid]
    assert "arrow" not in r and r["num"].text() == "1" and r["on"].isChecked()
    names = [a.text() for a in panel.row_menu(pid).actions() if a.text()]
    assert names == ["Lock", "Duplicate", "Move up", "Move down", "Continue in ChimeraX…", "Group parts…", "Delete"]  # (Lock: PLAN-3.7 Phase 6; groups 2026-12-18)
    page = win.steps.widget(win.STEP_MOVIE)
    assert page.isAncestorOf(win.rto_cb) and page.isAncestorOf(win.movie_more)
    win.editor.add("hold"); pump(app); n = len(win.spec["shots"])
    win.reset_parts_act.trigger(); pump(app)
    assert len(win.spec["shots"]) == 3 < n
    win.editor.undo(); pump(app)
    assert len(win.spec["shots"]) == n
    assert not errs, errs
