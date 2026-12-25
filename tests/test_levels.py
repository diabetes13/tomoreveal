"""26 Dec 2026: the window shows the options most movies need; Advanced shows the rest (gui_levels.py, after Scipion)."""
import copy

import pytest

from tomoreveal import annotations as an
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from test_tidy_panels import window  # noqa: F401 (fixture)


def pump(win, n=10):
    from PySide6 import QtWidgets
    for _ in range(n):
        QtWidgets.QApplication.processEvents()


@pytest.fixture
def normal(window):  # noqa: F811
    """A window with the options most movies need (the other tests run with every option in view)"""
    _, win, errs = window
    win.levels.set_on(False); pump(win); yield win
    win.levels.set_on(True); assert not errs


def _part(win, kind, **kw):
    p = sb.new_part(kind, **kw); win.show_step(win.STEP_MOVIE); win.editor.insert(p, None); win.select_part(p["id"]); pump(win)
    return p["id"]


def _rows(win):
    """The words beside the rows of the open part that are in view"""
    from PySide6 import QtWidgets as Q
    from tomoreveal.gui_fold import _row_label
    f = win.parts_panel.rows[win.parts_panel.open_id]["form"]
    return {_row_label(f, i) for i in range(f.rowCount()) if f.isRowVisible(i) and _row_label(f, i)}, \
        {w.key for w in f.parentWidget().findChildren(Q.QWidget) if type(w).__name__ == "Fold" and not w.isHidden()}


def test_a_part_shows_what_most_movies_need_and_advanced_shows_the_rest(normal):
    win = normal; key = win.listed_structures()[0]["key"]
    _part(win, "focus", target={"items": [{"structure": key, "component": None}]}); rows, folds = _rows(win)
    assert {"Camera movement", "Zoom", "Duration", "Caption"} <= rows and not rows & {"Blur the background", "Move an object"}
    assert folds == {"part_transition"}
    n = win.levels.hidden("part"); note = win.levels.notes["part"]; assert n > 10 and note.text() == f"{n} more options (Advanced)" and not note.isHidden()
    note.click(); pump(win); rows, folds = _rows(win)
    assert win.levels.on and {"Blur the background", "Move an object"} <= rows and {"part_effects", "part_each", "part_more_focus"} <= folds
    assert note.text() == "Show fewer options" and win.app_bar.levels.isChecked() and win.levels.act.isChecked() and win.levels.hidden("part") == 0
    win.app_bar.levels.click(); pump(win); assert not win.levels.on and _rows(win)[1] == {"part_transition"}


def test_an_advanced_option_that_was_changed_stays_in_view(normal):
    win = normal; pid = _part(win, "overview", motion="none"); assert not _rows(win)[1] & {"part_effects", "part_more_overview"}
    p = win.parts_panel.part(pid); p["ease_end"] = not p.get("ease_end"); p["look"] = {"shadow": "strong"}; win.editor.commit(); pump(win)
    assert {"part_effects", "part_more_overview"} <= _rows(win)[1]
    p = win.parts_panel.part(pid); p.pop("look"); win.editor.commit(); pump(win); assert "part_effects" in _rows(win)[1]  # not away under the mouse
    win.show_step(win.STEP_LOOK); win.show_step(win.STEP_MOVIE); win.select_part(pid); pump(win); assert "part_effects" not in _rows(win)[1]
    f = win.look_secs["depth"][1]; L = win.look35; win.show_step(win.STEP_LOOK); pump(win); row = lambda w: f.isRowVisible(w)
    assert row(L.fade) and row(L.bright) and not row(L.pastel) and win.look_secs["vignette"][0].isHidden()
    L.set(pastel=not lk.style35(win.spec)["pastel"]); pump(win); assert lk.style35(win.spec)["preset"] == "custom" and row(L.pastel) and not row(L.richer)
    win.spec["look"]["vignette"] = {"when": "always"}; win.editor.commit(); pump(win); assert not win.look_secs["vignette"][0].isHidden()
    win.editor.undo(); win.levels.fresh(); assert win.look_secs["vignette"][0].isHidden()


def test_every_look_opens_without_advanced_rows(normal):
    win = normal; win.show_step(win.STEP_LOOK)
    for _, name in lk.LOOKS:
        lk.apply_look(win.spec, name); win.look35.sync(); win.levels.fresh()
        assert not [e.label or e.widget for e in win.levels.entries if e.page == "look" and e.wanted and not e.hidden], name


def test_search_finds_a_hidden_option_and_shows_it(normal):
    from tomoreveal import gui_search as gs
    win = normal; win.show_step(win.STEP_LOOK); pump(win)
    gs.results(win, "paler colours")[0].go(); pump(win)
    assert win.levels.on and win.look_secs["depth"][1].isRowVisible(win.look35.pastel)


def test_menus_left_side_and_the_draw_tools(normal):
    win = normal; g = win.gallery; g.sync(); assert not g.entries["clip"].isVisible() and g.entries["overview"].isVisible()
    assert win.cuts_panel.isHidden() and win.fills_panel.isHidden() and win.levels.notes["left_movie"].text() == "Cuts (Advanced)"
    win.show_step(win.STEP_LABELS); assert win.drawbar.isHidden()
    a = an.new_text("hello"); win.spec["annotations"] = [a]; win.editor.commit(); win.select_label(("ann", a["id"])); pump(win); few = win.levels.hidden("label"); assert few >= 3
    acts = win.levels.actions; assert acts and not any(x.isVisible() for x in acts) and all(x.shortcut().isEmpty() for x in acts)
    before = copy.deepcopy(win.spec); win.levels.set_on(True); g.sync(); pump(win)
    assert g.entries["clip"].isVisible() and not win.cuts_panel.isHidden() and not win.drawbar.isHidden() and all(x.isVisible() for x in acts)
    assert win.spec == before  # (only the window changes, never the movie)


def test_a_cut_brings_its_list_back(normal):
    from tomoreveal import cuts as cm
    win = normal; win.show_step(win.STEP_MOVIE); win.spec["cuts"] = [cm.new_cut("box", win.st.ds.shape)]
    win.editor.commit(); pump(win); assert not win.cuts_panel.isHidden()


def test_told_once_where_the_other_options_are(normal):
    from PySide6 import QtCore
    win = normal; QtCore.QSettings().remove("ui/levels_told"); win.say("Read this first."); win.levels.tell_once(); assert "Read this" in win._msg[0]
    win.say(""); win.levels.tell_once(); assert "Advanced" in win._msg[0]
    win.say(""); win.levels.tell_once(); assert "Advanced" not in win._msg[0]


def test_a_models_chains_bring_the_choices_for_the_others(normal, tmp_path):
    from PySide6 import QtCore
    from test_models import write_pdb
    from tomoreveal import gui_models as gm
    from tomoreveal import models as M
    win = normal; path = str(tmp_path / "m.pdb"); write_pdb(path); gm.add(win, path)
    if win.worker is not None and win.worker.isRunning():
        loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
    pump(win, 30); m = M.models_of(win.spec)[0]; key = M.key_of(m); win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(win)
    assert win.levels.hidden("structure") >= 8 and win._others_cb.isHidden() or not win._others_cb.isVisibleTo(win)
    m["look"]["chains"] = ["A"]; win.levels.apply(); pump(win); assert win._others_cb.isVisibleTo(win.inspector)
