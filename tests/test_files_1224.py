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
