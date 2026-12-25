"""Fix set 5, batch 4 (M-03): the file of a clip is let go when it is not being read, so it can be moved, renamed or
replaced on Windows; a replaced file shows its new pictures; a movie being made keeps its readers."""
import copy
import os
import shutil
import time

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import clips as C, storyboard as sb
from tomoreveal.movie import movie_frames
from test_clips import movie_file, stripe_width  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


@pytest.fixture
def mine(movie_file, tmp_path):
    C.close_all(); path = str(tmp_path / "mine.mp4"); shutil.copy(movie_file, path); yield path; C.close_all()


def green(path):
    """A movie of the same size that is all green."""
    import imageio_ffmpeg
    w = imageio_ffmpeg.write_frames(path, (320, 240), fps=25, quality=9, macro_block_size=8); w.send(None)
    for _ in range(50):
        a = np.zeros((240, 320, 3), np.uint8); a[..., 1] = 255; w.send(a)
    w.close()


def renamed(path):
    """The file can be renamed (on Windows only when nothing has it open), and is back afterwards."""
    os.rename(path, path + ".x"); os.rename(path + ".x", path); return True


def test_a_picture_without_a_movie_or_window_lets_go_at_once(mine, tmp_path):
    part = C.new_clip(mine); a = C.frame_at(part, 0.4, (320, 240)); assert stripe_width(a) == pytest.approx(64, abs=3)
    assert not C._READERS and renamed(mine)
    new = str(tmp_path / "green.mp4"); green(new); os.replace(new, mine); os.utime(mine, (time.time() + 5,) * 2)
    b = C.frame_at(part, 0.4, (320, 240)); assert b[..., 1].min() > 200 and b[..., 0].max() < 60


class Who:
    pass


def test_readers_stay_while_someone_keeps_them(mine):
    part = C.new_clip(mine); a, b = Who(), Who(); C.keep(a); C.keep(b)
    try:
        C.frame_at(part, 0.0, (320, 240)); r = C.reader(mine); C.frame_at(part, 0.04, (320, 240)); assert C.reader(mine) is r and r.at == 1
        C.let_go(60.0); assert C._READERS
        C.let_go(60.0, {mine}); assert C._READERS
        C.let_go(60.0, set()); assert not C._READERS and not C._LAST and renamed(mine)  # (no part has it any more)
        C.frame_at(part, 0.0, (320, 240)); C.reader(mine, "timeline").frame(3); C.leave(a); assert len(C._READERS) == 2
        C.let_go(0.0); assert not C._READERS and not C._LAST and renamed(mine)
    finally:
        C.leave(a); C.leave(b)
    C.keep(a); C.frame_at(part, 0.0, (320, 240)); C.leave(a); assert not C._READERS


def test_a_movie_keeps_its_readers_and_lets_go_at_its_end(studio, mine, tmp_path, monkeypatch):
    starts = []; real = C.Reader._start; monkeypatch.setattr(C.Reader, "_start", lambda self, i: (starts.append(i), real(self, i))[1])
    spec = tr.default_spec(studio.ds); spec["shots"] = [C.new_clip(mine)]; spec["output"].update(size=[320, 240], fps=25, aa=False)
    job = movie_frames(studio.ren, copy.deepcopy(spec), str(tmp_path / "out.mp4")); n = sum(1 for _ in job)
    assert n >= 50 and starts == [0] and not C._READERS and renamed(mine)
    job = movie_frames(studio.ren, copy.deepcopy(spec), str(tmp_path / "out2.mp4"))  # cancelled half way
    for _ in range(5):
        next(job)
    assert C._READERS; job.close(); assert not C._READERS and renamed(mine)


def _until(app, ok, secs=6.0):
    end = time.monotonic() + secs
    while time.monotonic() < end and not ok():
        pump(app, 5); time.sleep(0.02)
    return ok()


@pytest.fixture
def shown(window, mine, monkeypatch):
    app, win, errs = window; from tomoreveal import gui_clips as gc
    monkeypatch.setattr(gc, "ask_file", lambda w, title="": mine); win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    gc.add(win); pump(app, 30); p = next(q for q in win.spec["shots"] if q["type"] == "clip"); win.select_part(p["id"]); win.do_preview(); pump(app, 10)
    yield app, win, p
    assert not errs, errs


def test_the_window_lets_go_a_moment_after_the_last_picture(shown, mine, tmp_path):
    app, win, p = shown; C.frame_at(p, 0.4, (320, 240)); C.reader(mine, "timeline").frame(2); assert len(C._READERS) == 2
    assert _until(app, lambda: not C._READERS) and renamed(mine)
    new = str(tmp_path / "green.mp4"); green(new); os.replace(new, mine); os.utime(mine, (time.time() + 5,) * 2)
    win.do_preview(); a = C.frame_at(p, 0.4, (320, 240)); assert a[..., 1].min() > 200
    cv = win.timeline.canvas; cv.grab(); assert C.stamp(mine) in {k[1] for k in cv._thumbs if k[0] == mine}  # (the small pictures too)


def test_the_window_lets_go_when_the_part_goes_and_not_while_a_movie_is_made(shown, mine):
    app, win, p = shown; C.frame_at(p, 0.4, (320, 240)); win.gen = object()
    try:
        C._USED.update({k: 0.0 for k in C._READERS}); win.clip_files.tick(); assert C._READERS
    finally:
        win.gen = None
    C.frame_at(p, 0.4, (320, 240)); win.spec["shots"] = [q for q in win.spec["shots"] if q["type"] != "clip"]; win.editor.commit(); win.clip_files.tick()
    assert not C._READERS and renamed(mine)


def test_new_open_and_closing_let_go(shown, mine):
    app, win, p = shown; C.frame_at(p, 0.4, (320, 240)); win.unload(); assert not C._READERS and renamed(mine)
    C.keep(win.clip_files); C.reader(mine).frame(1); win.clip_files.close(); assert not C._READERS and win.clip_files not in C._KEEPERS
