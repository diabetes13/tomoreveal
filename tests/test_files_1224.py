"""2026-12-24: files, other windows and programs, and work that got lost (the overnight check's list)."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import common, encode
from tomoreveal.common import UserError
from test_movie_output import make, movie_file, problems_of, short_spec, window  # noqa: F401 (fixture)


@pytest.fixture
def other_program():
    """A program that runs for the whole test, standing in for another TomoReveal window."""
    p = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    yield p
    p.stdin.close(); p.wait()


# ---- 1. two windows on one movie name

def claimed_by(out, pid, **kw):
    """A movie's record as another window writes it, with one finished chunk on disk."""
    rec = dict(settings="x", total=600, fps=30, size=[160, 90], chunk_frames=300, formats=["mp4"], chunks_done=1,
               who=dict(common.this_process(pid), **kw))
    json.dump(rec, open(out[:-4] + ".partial.json", "w")); open(out[:-4] + ".partial.000.mp4", "wb").write(b"chunk")


def test_a_process_is_told_from_a_later_one_with_its_number(other_program):
    who = common.this_process(other_program.pid)
    assert common.still_running(who) and common.still_running(common.this_process())
    if who["start"] is not None:
        assert not common.still_running(dict(who, start="another time"))
    assert not common.still_running(dict(who, pid=2 ** 22 + 5)) and not common.still_running(None) and not common.still_running({})


def test_the_name_of_a_movie_another_window_makes_is_refused(studio, tmp_path, other_program):
    out = str(tmp_path / "m.mp4"); claimed_by(out, other_program.pid)
    for resume in (True, False):
        with pytest.raises(UserError, match="being made"):
            tr.movie_frames(studio.ren, short_spec(studio), out, resume=resume)
    assert sorted(os.listdir(tmp_path)) == ["m.partial.000.mp4", "m.partial.json"]  # nothing of it is touched
    claimed_by(out, 2 ** 22 + 5)  # that window is gone: an interrupted movie, as before
    job = tr.movie_frames(studio.ren, short_spec(studio), out); assert job.start == 0
    job.close()


@pytest.mark.parametrize("reuse", [False, True])
def test_two_jobs_of_one_name_in_one_program(studio, tmp_path, reuse):
    kw = dict(reuse=dict(dir=str(tmp_path / "store"), limit_gb=None)) if reuse else {}
    out = str(tmp_path / "m.mp4"); a = tr.movie_frames(studio.ren, short_spec(studio), out, chunk_frames=2, **kw)
    for _ in range(5):
        next(a)
    with pytest.raises(UserError, match="being made"):
        tr.movie_frames(studio.ren, short_spec(studio), out, chunk_frames=2, resume=True, **kw)
    for _ in a:
        pass
    assert encode.count_frames(out) == len(a) and not encode.in_use(out) and not [f for f in os.listdir(tmp_path) if "partial" in f]


def test_a_stopped_movie_can_be_continued_while_its_window_is_open(studio, tmp_path):
    spec = short_spec(studio); out = str(tmp_path / "m.mp4"); a = tr.movie_frames(studio.ren, spec, out, chunk_frames=2)
    for _ in range(5):
        next(a)
    assert encode.in_use(out)
    a.close(keep=True); assert not encode.in_use(out)
    assert "who" not in json.load(open(out[:-4] + ".partial.json"))  # (another window may continue it too)
    b = tr.movie_frames(studio.ren, spec, out, chunk_frames=2, resume=True); assert b.start == 4
    b.close()


def test_the_window_does_not_call_it_interrupted(window, tmp_path, other_program, monkeypatch):
    app, win, errs = window; out = movie_file(win); os.makedirs(os.path.dirname(out), exist_ok=True)
    claimed_by(out, other_program.pid); win.say("")
    monkeypatch.setattr(type(win.project), "loaded", property(lambda self: False))
    win.project.note_partial_movies(); assert "interrupted" not in win.msg_lbl.text()
    monkeypatch.undo()
    monkeypatch.setattr(win, "ask_resume", lambda *a: pytest.fail("it asked to continue"))
    make(app, win)
    assert win.gen is None and "Another TomoReveal window is making" in win.msg_lbl.text()
    assert os.path.exists(out[:-4] + ".partial.000.mp4") and not errs, errs


def test_a_movie_with_missing_frames_is_never_called_finished(studio, tmp_path):
    out = str(tmp_path / "m.mp4"); open(out, "wb").write(b"old movie"); short = str(tmp_path / "short.mp4")
    p = encode.Pipe(short, (160, 90), 10, encode.video_args()); p.write(np.zeros((90, 160, 3), np.uint8)); p.close()
    job = tr.movie_frames(studio.ren, short_spec(studio), out, chunk_frames=4)
    for _ in range(6):
        next(job)
    os.replace(short, out[:-4] + ".partial.000.mp4")  # (what the second window did to a finished chunk)
    with pytest.raises(UserError, match=r"of \d+ frames"):
        for _ in job:
            pass
    assert job.close(keep=True) == 0  # (its chunks can't be trusted: from the beginning next time)
    assert open(out, "rb").read() == b"old movie" and sorted(os.listdir(tmp_path)) == ["m.mp4"]


def test_a_short_piece_is_made_again(studio, tmp_path):
    from tomoreveal import pieces as P
    out = str(tmp_path / "m.mp4"); store = str(tmp_path / "store"); kw = dict(reuse=dict(dir=store, limit_gb=None))
    for _ in tr.movie_frames(studio.ren, short_spec(studio), out, **kw):
        pass
    job = tr.movie_frames(studio.ren, short_spec(studio), out, **kw); key = job.writer.keys[0]; n = len(job)
    f = next(iter(P.files_of(store, key)[0].values()))
    p = encode.Pipe(f, (160, 90), 10, encode.video_args()); p.write(np.zeros((90, 160, 3), np.uint8)); p.close()
    with pytest.raises(UserError, match=r"of \d+ frames"):
        for _ in job:
            pass
    job.close()
    job = tr.movie_frames(studio.ren, short_spec(studio), out, **kw)
    for _ in job:
        pass
    assert encode.count_frames(out) == n and job.made and job.reused


# ---- 2. a clip recorded again

def film(path, size, colour, n=30):
    p = encode.Pipe(path, size, 30, encode.video_args())
    for _ in range(n):
        p.write(np.full((size[1], size[0], 3), colour, np.uint8))
    p.close()


def test_a_clip_recorded_again_shows_the_new_pictures(tmp_path):
    from tomoreveal import clips as C
    path = str(tmp_path / "clip.mp4"); film(path, (320, 240), (200, 0, 0)); part = C.new_clip(path)
    assert C.frame_at(part, 0.5, (320, 240))[120, 160].argmax() == 0
    old = os.stat(path)
    for i, (size, colour) in enumerate((((320, 240), (0, 0, 200)), ((640, 360), (0, 200, 0)))):
        film(path, size, colour); os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns + (i + 1) * 10 ** 9))
        for t in (0.5, 0.7, 0.1, 0.9):
            assert C.frame_at(part, t, (320, 240))[120, 160].argmax() == np.argmax(colour), (size, t)


def test_a_kept_preview_picture_goes_when_its_clip_or_card_picture_changed(studio, tmp_path):
    from tomoreveal.gui_framestore import frame_key
    f = str(tmp_path / "a.mp4"); open(f, "wb").write(b"1")
    for part in (dict(id="aa", type="clip", path=f), dict(id="aa", type="card", background=dict(kind="image", image=f), blocks=[])):
        spec = dict(shots=[part]); s = dict(part="aa"); args = (spec, s, (64, 36), "off", False, None, studio.ren)
        os.utime(f, (1, 1)); a = frame_key(*args); assert a == frame_key(*args)
        os.utime(f, (5, 5)); assert frame_key(*args) != a


# ---- 3. a project whose settings can't be used

@pytest.fixture
def work(demo, tmp_path, needs_3d):
    """A window with the demo data, and what its question boxes were asked (answers: Yes)."""
    from test_project import copy_demo, new_window, wait
    from PySide6 import QtWidgets
    d = copy_demo(demo, str(tmp_path / "data")); errs = []; old = sys.excepthook
    sys.excepthook = lambda t, v, tb: errs.append(v)
    app, win = new_window(tmp_path); wait(app, win, lambda: win.load(paths=[d["tomogram"], d["labels"]]))
    win.asked = []; win.answer = QtWidgets.QMessageBox.Yes
    from tomoreveal import gui_widgets as gw
    real = gw.question; gw.question = lambda parent, title, text, *a, **k: (win.asked.append(text), win.answer)[1]
    yield app, win, d
    gw.question = real; win.gen = None; win.close(); sys.excepthook = old
    assert not errs, errs


def opened(app, win, path):
    from test_project import wait
    wait(app, win, lambda: win.project.open(path, ask=False)); wait(app, win)


def typed(win, monkeypatch, path):
    """The file dialog's answer."""
    from PySide6 import QtWidgets
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (path, "")))


DAMAGE = {
    "unknown part": lambda d: d["spec"]["shots"][1].update(type="orbit_of_4_0"),
    "no type": lambda d: d["spec"]["shots"][0].pop("type"),
    "no list of parts": lambda d: d["spec"].update(shots=None),
    "a part that is text": lambda d: d["spec"]["shots"].append("x"),
    "settings that are a list": lambda d: d.update(spec=[1]),
    "sources that are text": lambda d: d.update(sources=["x"]),
    "a source without a path": lambda d: d["sources"][0].pop("path"),
    "seconds that are text": lambda d: d["spec"]["shots"][0].update(seconds="x"),
}


def test_a_damaged_project_leaves_the_open_one_and_its_file_alone(work, tmp_path):
    app, win, d = work; good, bad = str(tmp_path / "good.tomoreveal"), str(tmp_path / "bad.tomoreveal")
    win.spec["style"]["title"] = "three evenings of work"; win.editor.commit(); assert win.project.save_to(good)
    for what, damage in DAMAGE.items():
        x = json.load(open(good)); damage(x); text = json.dumps(x); open(bad, "w").write(text); win.say("")
        opened(app, win, bad)
        assert "bad.tomoreveal could not be opened" in win.msg_lbl.text() or "damaged" in win.msg_lbl.text(), (what, win.msg_lbl.text())
        assert win.project.path == good or win.spec is None and win.project.path is None, what
        if win.spec is None:
            opened(app, win, good)
        assert win.spec["style"]["title"] == "three evenings of work" and open(bad).read() == text, what


def test_settings_that_fail_late_empty_the_window_and_the_project_is_not_saved_over(work, tmp_path, monkeypatch):
    app, win, d = work; p = str(tmp_path / "p.tomoreveal"); assert win.project.save_to(p); text = open(p).read()
    with monkeypatch.context() as m:
        m.setattr(win.project, "restore_step", lambda ui: (_ for _ in ()).throw(KeyError("a new bug")))
        opened(app, win, p)
    assert "p.tomoreveal could not be opened" in win.msg_lbl.text() and win.project.path is None and win.spec is None
    assert not win.project.act_save.isEnabled() and open(p).read() == text
    opened(app, win, p); assert win.project.path == p and win.spec is not None


def test_numbers_where_names_belong_do_not_stop_a_project(work, tmp_path):
    app, win, d = work; p = str(tmp_path / "p.tomoreveal"); assert win.project.save_to(p)
    x = json.load(open(p)); x["ui"].update(movie_name=5, playhead_frame="x", coach_closed=3); json.dump(x, open(p, "w"))
    opened(app, win, p); assert win.project.path == p and win.name_le.text() == "5"


def test_the_version_before_comes_back(work, tmp_path):
    app, win, d = work; p = str(tmp_path / "p.tomoreveal")
    for title in ("first", "second"):
        win.spec["style"]["title"] = title; win.editor.commit(); assert win.project.save_to(p)
    assert win.project.act_previous.isEnabled()
    from test_project import wait
    wait(app, win, win.project.act_previous.trigger); wait(app, win)
    assert win.spec["style"]["title"] == "first" and win.project.path == p and win.project.dirty
    assert json.load(open(p))["spec"]["style"]["title"] == "second"  # (until it is saved)
    assert win.project.save() and json.load(open(p + ".bak"))["spec"]["style"]["title"] == "second"  # and back again
    # a project that can't be opened offers it
    open(p, "w").write("{ half a file"); opened(app, win, p)
    assert "could not be opened" in win.msg_lbl.text() and win.snack.action.text() == "Open the earlier version"
    wait(app, win, win.snack.action.click); wait(app, win)
    assert win.project.path == p and win.spec["style"]["title"] == "second"
