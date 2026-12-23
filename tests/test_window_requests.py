"""The window changes the user asked for on 2026-12-10, and their review fixes (REVIEW-3.14-fixes.md): each one is
checked here so a later change can't undo it quietly."""
import argparse
import os
import sys

import numpy as np
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtWidgets as QtW  # noqa: E402


@pytest.fixture
def win(tmp_path, demo, needs_3d, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    from tomoreveal.gui import build_gui
    app, w = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    loop = QtCore.QEventLoop(); w.load(paths=[demo["tomogram"], demo["labels"]]); w.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(30):
        app.processEvents()
    yield app, w, errs
    w.close(); sys.excepthook = old


def pump(app, n=20):
    for _ in range(n):
        app.processEvents()


def test_new_parts_hide_the_tomogram_and_the_movie_ends_on_its_last_part(win):
    from tomoreveal.parts import shot_tomogram
    app, w, errs = win
    assert w.spec["return_to_overview"] is False
    key = w.st.ds.key_of(next(iter(w.st.ds.meshes)))
    w.add_focus({"class": key}, "close"); pump(app)
    assert shot_tomogram(w.spec["shots"][-1])["mode"] == "hidden"
    w.editor.add("overview"); pump(app)
    assert shot_tomogram(w.spec["shots"][-1] if w.spec["shots"][-1]["type"] == "overview"
                         else next(p for p in reversed(w.spec["shots"]) if p["type"] == "overview"))["mode"] == "hidden"
    w.editor.add("slice_close"); pump(app)  # a close-up of the slice asks for it: kept (2026-12-13: drawn on the slice)
    assert w.fresh is not None and w.fresh["kind"] == "slice"
    w.clicks.boxed(0.3, 0.3, 0.7, 0.7); pump(app)
    p = next(p for p in w.spec["shots"] if (p.get("tomogram") or {}).get("mode") == "shown")
    assert p is not None
    n = len(w.spec["shots"]); w.editor.add("slide"); pump(app)
    slides = [q for q in w.spec["shots"] if q["type"] == "slide"]
    assert len(w.spec["shots"]) == n + 1 and all(shot_tomogram(q)["mode"] != "hidden" for q in slides[:2])
    assert not errs, errs


def test_the_outline_list_stays_open(win):
    from PySide6.QtTest import QTest
    from tomoreveal.gui_movie import StayOpenMenu
    app, w, errs = win
    m = StayOpenMenu(w); a = m.addAction("membrane"); a.setCheckable(True); b = m.addAction("vesicles"); b.setCheckable(True)
    refills = []; m.after = lambda: refills.append(1)
    m.popup(w.mapToGlobal(QtCore.QPoint(100, 100))); pump(app)
    QTest.mouseClick(m, QtCore.Qt.LeftButton, pos=m.actionGeometry(a).center()); pump(app)
    QTest.mouseClick(m, QtCore.Qt.LeftButton, pos=m.actionGeometry(b).center()); pump(app)
    assert a.isChecked() and b.isChecked() and m.isVisible() and refills  # both ticked, still open, ticks refilled
    m.close()
    assert not errs, errs


def test_one_lock_only(win):
    app, w, errs = win
    pp = w.parts_panel; ov = next(p for p in w.spec["shots"] if p["type"] == "overview")
    holder = QtW.QWidget(); form = QtW.QFormLayout(holder); pp._lock_row(ov["id"], dict(ov, locked=False), form)
    assert form.rowCount() == 0  # 'Lock this part' at the top is the lock
    pp._lock_row(ov["id"], dict(ov, locked=True), form)
    assert form.rowCount() == 1  # an older part locked this way can still be unlocked
    assert not errs, errs


def test_two_points_make_a_level_axis(win, monkeypatch):
    from tomoreveal import moves
    from tomoreveal.gui_moves import AxisPoints, set_move
    app, w, errs = win
    ov = next(p for p in w.spec["shots"] if p["type"] == "overview"); pid = ov["id"]
    w.select_part(pid); pump(app); set_move(w.parts_panel, pid, kind="spin"); pump(app)
    ren = w.st.ren; picks = iter([(10.0, 20.0, 5.0), (30.0, 40.0, 30.0)])
    monkeypatch.setattr(ren, "pick_point", lambda fx, fy: next(picks))
    monkeypatch.setattr(ren, "to_plane", lambda fx, fy, z: (30.0, 40.0, z))
    mode = AxisPoints(pid); w.clicks.start(mode); mode.click(w, 0.3, 0.3); mode.click(w, 0.6, 0.6); pump(app)
    ax = np.asarray(moves.move_of(w.parts_panel.part(pid))["axis"], float)
    assert abs(ax[2]) < 1e-6 and np.linalg.norm(ax) > 0.9  # level: no Z part (the structure behind was at z 30)
    # seen from the side the level gives no point in the volume: the clicked point is used, never "Nothing there"
    picks2 = iter([(10.0, 20.0, 5.0), (12.0, 20.0, 40.0)])
    monkeypatch.setattr(ren, "pick_point", lambda fx, fy: next(picks2))
    monkeypatch.setattr(ren, "to_plane", lambda fx, fy, z: (1e6, 1e6, z))
    mode = AxisPoints(pid); w.clicks.start(mode); mode.click(w, 0.3, 0.3); mode.click(w, 0.6, 0.6); pump(app)
    ax = np.asarray(moves.move_of(w.parts_panel.part(pid))["axis"], float)
    assert ax[2] > 0.9 and "Nothing there" not in w.msg_lbl.text()
    assert not errs, errs


def test_the_click_banner_shows_the_whole_message(win):
    app, w, errs = win
    text = ("Click the objects that should move; click one again to take it out; Shift-click takes the whole structure. "
            "Press Esc when done.")
    w.banner.show_text(text); pump(app)
    lab = w.banner.label
    fm = lab.fontMetrics()
    assert w.banner.width() <= 560 and fm.horizontalAdvance(text) > lab.width()  # too long for one line ...
    assert lab.height() >= 2 * fm.lineSpacing() - 2  # ... so it goes on in a second line instead of being cut off
    w.banner.show_text(None)
    assert not errs, errs


def test_held_keys_are_let_go_when_the_window_is_left(win, monkeypatch):
    app, w, errs = win
    monkeypatch.setattr(w, "isActiveWindow", lambda: False)
    w.nav.held = "x"
    app.sendEvent(w, QtCore.QEvent(QtCore.QEvent.ActivationChange))
    assert w.nav.held is None
    assert not errs, errs


def test_closing_stops_a_long_job(win):
    app, w, errs = win
    from tomoreveal.flat_process import FlatStop
    w._job_cancel = False; w.flat_stop = FlatStop()
    w.close(); pump(app)
    assert w._job_cancel and w.flat_stop.stopped("any") and w.flat_stop.reason("any") == "close"


def test_after_undo_a_split_piece_asks_again(win):
    app, w, errs = win
    w.parts_panel._both_for = ("a", "b", ("angle",))
    w.editor.record(); w.spec["style"]["title"] = "x"; w.editor.record(); w.editor.undo(); pump(app)
    assert w.parts_panel._both_for is None
    assert not errs, errs


def test_picture_as_the_movie_follows_the_quality_box(win):
    import tomoreveal.gui_still as gs
    app, w, errs = win
    w.quality_cb.setCurrentIndex(0)
    assert gs.picture_size(w, w.spec, None) == tuple(w.quality_cb.currentData())
    assert not errs, errs


def test_render_says_plainly_when_the_folder_cannot_be_made(win, tmp_path, capsys):
    from tomoreveal import cli, project as pj
    from tomoreveal.common import UserError
    app, w, errs = win
    proj = str(tmp_path / "p.tomoreveal")
    data = pj.make_project(pj.source_state(w.st), w.spec_for(), ui=dict(quality=0, movie_name="m"))
    pj.write_atomic(proj, pj.with_file_facts(data, proj))
    blocker = tmp_path / "file"; blocker.write_text("x")  # a file where the folder should be
    args = argparse.Namespace(project=[proj], out=str(blocker / "sub" / "m.mp4"), quality="saved", format=None, parts=None,
                              reuse=False, frames_dir=None, data_folder=None, headless=True)
    with pytest.raises(UserError, match="movie folder could not be made"):
        cli.cmd_render(args)


def test_render_reuse_uses_the_windows_folder(tmp_path):
    from PySide6 import QtCore as QtC
    from tomoreveal import cli
    s = QtC.QSettings("TomoReveal", "TomoReveal")
    s.setValue("movie/cache_dir", str(tmp_path / "pieces")); s.setValue("movie/cache_gb", 7); s.sync()
    try:
        got = cli._window_pieces()
        assert got["dir"] == str(tmp_path / "pieces") and got["limit_gb"] == 7
    finally:
        s.remove("movie/cache_dir"); s.remove("movie/cache_gb"); s.sync()


def test_cache_settings_read_one_way(tmp_path):
    """Review 2026-12-10 (T4): the window and `tomoreveal render` read the cache settings through pieces.cache_prefs."""
    from tomoreveal import pieces as P
    vals = {"movie/reuse": "true", "movie/cache_dir": str(tmp_path), "movie/cache_gb": "0"}
    assert P.cache_prefs(lambda k, d=None: vals.get(k, d)) == (True, str(tmp_path), None)
    assert P.cache_prefs(lambda k, d=None: d) == (False, None, P.DEFAULT_GB)


def test_window_part_defaults_rule():
    """Review 2026-12-10 (T3): the rule itself, without the window."""
    from tomoreveal.parts import new_part, shot_tomogram, tomogram_setting, window_part_defaults
    for kind in ("overview", "hold"):
        assert shot_tomogram(window_part_defaults(new_part(kind), True))["mode"] == "hidden"
    assert shot_tomogram(window_part_defaults(new_part("overview"), False))["mode"] == "default"  # no tomogram
    assert shot_tomogram(window_part_defaults(new_part("hold", tomogram=tomogram_setting("shown")), True))["mode"] == "shown"
