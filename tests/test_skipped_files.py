"""Plan fix3, E-09 (D14): a data file that is skipped at opening stays in the project; "Remove from project" forgets it."""
import json
import os

import numpy as np
import pytest

from tomoreveal import project as pj

QtCore = pytest.importorskip("PySide6.QtCore")
from test_project import asked, errors, pause, wait, work  # noqa: E402,F401 (fixtures)


@pytest.fixture
def answer(monkeypatch):
    """What is chosen for each missing file; answer.log: the number of files, for each time it was asked."""
    from tomoreveal.gui_project import ProjectManager

    class Answer:
        choice, log = "skip", []

    def ask(self, problems):
        a.log.append(len(problems))
        for r in problems:
            r["choice"] = a.choice
        return True
    a = Answer(); a.log = []; monkeypatch.setattr(ProjectManager, "ask_relink", ask); return a


@pytest.fixture
def saved(work, asked, answer, tmp_path):
    """The demo project, saved; and its label file, moved away."""
    app, win, d = work; asked[1]["save"] = "discard"
    path = str(tmp_path / "p.tomoreveal"); assert win.project.save_to(path); lab = d["labels"]; os.replace(lab, lab + ".away")
    return app, win, d, path, lab, lambda: os.replace(lab + ".away", lab)


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def files(path):
    return sorted((s["kind"], os.path.basename(s["path"])) for s in read(path)["sources"])


def reopen(app, win, path):
    wait(app, win, lambda: win.project.open(path)); pause(app, 200)


def test_a_skipped_file_stays_in_the_project(saved, answer):
    app, win, d, path, lab, back = saved; first = read(path)
    reopen(app, win, path); assert answer.log == [1] and not win.project.dirty and len(win.st.seg_sources) == 0
    win.project.save(); win.project.save(); now = read(path)
    assert files(path) == sorted((s["kind"], os.path.basename(s["path"])) for s in first["sources"])
    assert now["segmentation_enabled"] == first["segmentation_enabled"]
    old, new = (next(s for s in p["sources"] if s["kind"] == "labels") for p in (first, now)); assert new == old  # (its facts too)
    back(); reopen(app, win, path); assert answer.log == [1] and len(win.st.seg_sources) == 1 and not win.project.dirty
    win.project.save(); assert files(path) == files(path) and len(files(path)) == len(first["sources"])


def test_a_skipped_tomogram_is_the_chosen_one_again(work, asked, answer, tmp_path):
    from tomoreveal.volumes import write_mrc
    app, win, d = work; asked[1]["save"] = "discard"; two = str(tmp_path / "two.mrc")
    write_mrc(two, np.asarray(win.st.ds.tomo, np.float32), 10.0); wait(app, win, lambda: win.load(paths=[two]))
    wait(app, win, lambda: win.data.choose_tomogram("file:" + win.st._norm(d["tomogram"]))); path = str(tmp_path / "p.tomoreveal")
    win.project.save_to(path); first = read(path); assert first["tomogram_source"] == "file:" + win.st._norm(d["tomogram"])
    os.replace(d["tomogram"], d["tomogram"] + ".away"); reopen(app, win, path); win.project.save(); now = read(path)
    assert now["tomogram_source"] == first["tomogram_source"] and now["tomogram_auto"] == first["tomogram_auto"]
    os.replace(d["tomogram"] + ".away", d["tomogram"]); reopen(app, win, path); assert win.st.tomo_source == first["tomogram_source"]


def test_remove_from_project_forgets_the_file(saved, answer):
    app, win, d, path, lab, back = saved; answer.choice = "remove"
    reopen(app, win, path); assert win.project.dirty and "Removed from the project" in win.msg_lbl.text()
    keys = set(win.spec["classes"]); win.project.save(); assert not win.project.dirty and ("labels", os.path.basename(lab)) not in files(path)
    reopen(app, win, path); assert answer.log == [1]  # (not asked again)
    assert any(k.startswith("labels:") for k in keys) and any(k.startswith("labels:") for k in win.spec["classes"])  # (its settings stay)


def test_a_skipped_file_added_by_hand_is_listed_once(saved, answer):
    app, win, d, path, lab, back = saved
    reopen(app, win, path); back(); wait(app, win, lambda: win.load(paths=[lab])); win.project.save()
    assert files(path).count(("labels", os.path.basename(lab))) == 1
    wait(app, win, lambda: win.data.remove("labels:" + win.st._norm(lab))); win.project.save()
    assert ("labels", os.path.basename(lab)) not in files(path)  # (removed by hand: it does not come back)


def test_save_as_autosave_new_and_open(saved, answer, tmp_path):
    app, win, d, path, lab, back = saved
    reopen(app, win, path); other = str(tmp_path / "q.tomoreveal"); win.project.save_to(other); assert files(other) == files(path)
    assert win.project.autosave_now(); auto = read(win.project.autosave.path)
    assert ("labels", os.path.basename(lab)) in [(s["kind"], os.path.basename(s["path"])) for s in auto["sources"]]
    win.project.new(); assert win.project.skipped is None
    wait(app, win, lambda: win.load(paths=[d["tomogram"]])); third = str(tmp_path / "r.tomoreveal"); win.project.save_to(third)
    assert files(third) == [("tomogram", os.path.basename(d["tomogram"]))]


def test_a_changed_file_that_is_skipped_is_asked_for_again(saved, answer):
    """It is there, but it is not the file the project knew: saving must not take it as the right one."""
    app, win, d, path, lab, back = saved; back()
    with open(lab, "r+b") as f:
        f.seek(2000); f.write(b"\1\1\2\2" * 50)
    with open(lab, "ab") as f:
        f.write(b"\0" * 64)
    reopen(app, win, path); assert answer.log == [1]; win.project.save(); reopen(app, win, path); assert answer.log == [1, 1]


def test_the_window_has_the_button_for_data_files_only(saved, answer):
    from PySide6 import QtWidgets as QtW
    from tomoreveal.gui_project import RelinkDialog
    app, win, d, path, lab, back = saved
    data = [dict(entry=dict(kind=k, path=f"/x/{k}.dat"), path=None, status="missing") for k in ("labels", "image", "tomogram", "model")]
    dlg = RelinkDialog(win, data); buttons = [b for b in dlg.findChildren(QtW.QPushButton) if b.text() == "Remove from project"]
    assert len(buttons) == 2; buttons[0].click(); assert [r["choice"] for r in data] == ["remove", "skip", "skip", "skip"]
    assert data[0]["_state"].text() == "will be removed" and pj.skipped_files({}, data)["sources"] == [data[2]["entry"]]
