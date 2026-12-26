"""Fix set 5, batch 5 (W-16): while a movie is made or files are read, New, Open, Recent, Import, Revert and a dropped
file say so, before any file window opens."""
import pytest
from PySide6 import QtCore, QtGui, QtWidgets as QtW

from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def drop(win, path):
    m = QtCore.QMimeData(); m.setUrls([QtCore.QUrl.fromLocalFile(path)])
    win.dropEvent(QtGui.QDropEvent(QtCore.QPointF(5, 5), QtCore.Qt.CopyAction, m, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))


@pytest.mark.parametrize("busy", ["movie", "files"])
def test_every_way_in_says_why_not(window, tmp_path, monkeypatch, busy):
    import tomoreveal.gui_trparts as gt
    app, win, errs = window; pr = win.project; path = str(tmp_path / "a.tomoreveal"); assert pr.save_to(path)
    win.spec["style"]["title"] = "changed"; win.editor.commit(); pump(app); spec = win.spec
    no = lambda *a, **k: pytest.fail("a window opened")
    for name in ("getOpenFileName", "getSaveFileName"):
        monkeypatch.setattr(QtW.QFileDialog, name, no)
    for name in ("ask_save", "ask_revert"):
        monkeypatch.setattr(pr, name, no)
    monkeypatch.setattr(gt, "ask_file", no)
    if busy == "movie":
        win.gen = object()
    else:
        win.busy = True
    start = "A movie is being made" if busy == "movie" else "Files are being read"
    ways = dict(new=pr.new, open=pr.open_dialog, recent=lambda: pr.open(path), revert=pr.revert, parts=lambda: gt.import_file(win),
                dropped=lambda: drop(win, path), dropped_parts=lambda: drop(win, str(tmp_path / "x.trparts")),
                dropped_data=lambda: drop(win, str(tmp_path / "x.mrc")))
    try:
        for name, go in ways.items():
            win.say(""); go(); assert win.msg_lbl.text().startswith(start) and win._msg[1] == "err", name
        assert win.spec is spec and pr.path == path
    finally:
        win.gen = None; win.busy = False
    assert not errs, errs


def test_import_without_data_says_so(window):
    import tomoreveal.gui_trparts as gt
    app, win, errs = window; win.unload(); pump(app); win.say(""); assert gt.import_file(win) is None
    assert "first" in win.msg_lbl.text() and not errs
