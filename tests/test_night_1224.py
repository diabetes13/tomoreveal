"""The design and wording findings of the night of 2026-12-24: new arrows show at once and their text is kept, one Add part
menu, the side panel, Play beside the time, the check list and Preferences fit, plain questions."""
import json

import pytest

from tomoreveal import annotations as an, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtWidgets  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def _arrow(app, win):
    from tomoreveal.gui_annotations import add_arrow_at
    pid = next(p["id"] for p in win.spec["shots"] if p["type"] == "overview")
    win.select_part(pid); win.prev_timer.stop(); win.do_preview(); pump(app)
    a = None
    for f in ((0.5, 0.5), (0.4, 0.5), (0.6, 0.5), (0.5, 0.6), (0.5, 0.4), (0.3, 0.6)):
        a = add_arrow_at(win, f)
        if a is not None:
            break
    assert a is not None
    pump(app); return a


def test_a_new_arrow_shows_at_once_and_keeps_its_text_when_you_leave(window):
    app, win, errors = window; a = _arrow(app, win)
    assert win.timeline.canvas.plan.frames[win.frame]["tp"] >= a["show"]["fade"]
    assert any(k.endswith(a["id"]) for k in win.prev.overlay.rects()), "it is on the picture"
    le = win.label_editor; le.setText("spike"); win.show_step(win.STEP_LOOK); pump(app)
    assert win.label_editor is None and an.find(win.spec, a["id"])["label"]["text"] == "spike"
    assert len(an.find(win.spec, a["id"])["label"]["text"]) == 5 and not errors


def test_both_add_part_menus_are_the_same(window):
    app, win, errors = window; m = QtWidgets.QMenu()
    win.gallery.sync(); win.editor.fill_add_menu(m)
    names = lambda menu: [a.text() for a in menu.actions()]  # noqa: E731
    assert names(m) == names(win.gallery.menu) and names(m).count("") == 4
    n = len(win.spec["shots"]); next(a for a in m.actions() if a.text() == "Hold").trigger()
    assert len(win.spec["shots"]) == n + 1 and not errors


def test_the_side_panel_hides_and_comes_back(window):
    app, win, errors = window; win.show(); pump(app); w = win.hsplit.sizes()
    win.panel_act.trigger(); pump(app)
    assert win.steps.panel.isHidden() and win.hsplit.sizes()[1] >= w[1] + w[0] - 20
    win.steps.buttons[win.STEP_LOOK].click(); pump(app)
    assert not win.steps.panel.isHidden() and win.panel_act.isChecked() and win.steps.currentIndex() == win.STEP_LOOK
    assert abs(win.hsplit.sizes()[0] - w[0]) <= 2 and not errors


def test_the_make_page_fits_with_a_long_name_that_exists(window, tmp_path):
    app, win, errors = window
    win.folder_le.setText(str(tmp_path)); win.name_le.setText("a_very_long_movie_name_of_a_lamella_tilt_series_0042")
    (tmp_path / "a_very_long_movie_name_of_a_lamella_tilt_series_0042.mp4").write_bytes(b"x")
    win.show_step(win.STEP_MAKE); win.preflight.refresh(); pump(app)
    assert any(r[0] == "file" and r[1] != "ok" for r in win.preflight.rows)
    assert win.inspector.pages["make"]["page"].minimumSizeHint().width() <= 360 and not errors


def test_preferences_open_at_full_height(window):
    from tomoreveal.gui_prefs import Preferences
    app, win, errors = window; d = Preferences(win); d.show(); pump(app)
    try:
        assert d.height() >= d.layout().minimumSize().height() and d.height() >= d.layout().heightForWidth(d.width())
    finally:
        d.close(); d.deleteLater()


def test_the_top_bar_waits_for_data(window):
    app, win, errors = window
    assert win.app_bar.make.isEnabled() and win.app_bar.photo.isEnabled()
    win.start_over(); pump(app)
    assert not win.app_bar.make.isEnabled() and not win.app_bar.photo.isEnabled() and "first" in win.app_bar.make.toolTip()
    assert not errors


def test_names_on_the_timeline_can_be_read():
    from PySide6 import QtGui
    from tomoreveal.gui_theme import TYPE_COLOURS, ink_on

    def lum(c):
        c = QtGui.QColor(c); v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (c.redF(), c.greenF(), c.blueF())]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    for kind, col in TYPE_COLOURS.items():
        a, b = sorted((lum(col), lum(ink_on(col)))); assert (b + 0.05) / (a + 0.05) >= 4.3, kind


def test_a_reorder_keeps_the_lines_and_undo_brings_them_back(window):
    app, win, errors = window; ed, panel = win.editor, win.parts_panel; pump(app)
    first = [p["id"] for p in win.spec["shots"]]; boxes = {k: r["box"] for k, r in panel.rows.items()}; before = json.dumps(win.spec["shots"])
    ed.move_by(first[0], 1); pump(app)
    now = [p["id"] for p in win.spec["shots"]]; assert now != first and list(panel.rows) == now
    assert all(panel.rows[k]["box"] is boxes[k] and panel.lay.indexOf(boxes[k]) == i for i, k in enumerate(now))
    assert [panel.rows[k]["num"].text() for k in now] == [str(i + 1) for i in range(len(now))]
    ed.insert(sb.new_part("hold"), "start"); ed.undo(); ed.undo(); pump(app)
    assert json.dumps(win.spec["shots"]) == before and list(panel.rows) == first and not errors
    pid = first[0]; panel.rows[pid]["on"].setChecked(False); pump(app)  # a kept line still changes its own part
    assert panel.part(pid)["on"] is False
