"""PLAN-3.7 Phase 17.1: `tomoreveal render project.tomoreveal` makes the movie of a saved project without the window;
the same frames as Make movie in the window. Moved data files: --data-folder, else a plain message."""
import argparse
import glob
import os
import shutil

import numpy as np
import pytest

from tomoreveal import cli, project as pj
from tomoreveal.common import UserError
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_parts_wanted():
    assert cli.parts_wanted("2-4", 6) == [1, 2, 3] and cli.parts_wanted("1, 3", 6) == [0, 2]
    with pytest.raises(UserError, match="parts 1 to 3"):
        cli.parts_wanted("2-5", 3)
    with pytest.raises(UserError, match="not a part number"):
        cli.parts_wanted("two", 3)


def render_args(projects, **kw):
    a = dict(project=projects, out=None, quality="saved", format=None, parts=None, reuse=False, frames_dir=None,
             data_folder=None, headless=True)
    a.update(kw)
    return argparse.Namespace(**a)


def save_project(win, path):
    from test_movie_output import make_short
    make_short(win)
    for p in win.spec["shots"][2:]:
        p["on"] = False
    data = pj.make_project(pj.source_state(win.st), win.spec_for(), ui=dict(quality=0, movie_name="cli", movie_folder=os.path.dirname(path)))
    pj.write_atomic(path, pj.with_file_facts(data, path))


def test_the_same_frames_as_the_window(window, tmp_path, monkeypatch, capsys):
    app, win, errs = window
    proj = str(tmp_path / "p.tomoreveal"); save_project(win, proj)
    # the window: Make movie, with every frame kept as a picture
    from tomoreveal import gui_render
    real = gui_render.movie_frames
    monkeypatch.setattr(gui_render, "movie_frames", lambda *a, **k: real(*a, frames_dir=str(tmp_path / "fw"), **k))
    from PySide6 import QtWidgets
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a, **k: QtWidgets.QMessageBox.Yes)
    win.folder_le.setText(str(tmp_path / "w")); win.name_le.setText("w")
    from test_movie_output import make
    make(app, win)
    # the command line
    cli.cmd_render(render_args([proj], frames_dir=str(tmp_path / "fc")))
    out = capsys.readouterr().out
    assert "Project   p.tomoreveal" in out and "Saved     " in out and os.path.isfile(str(tmp_path / "cli.mp4"))
    assert os.path.isfile(str(tmp_path / "cli_methods.txt")) and os.path.isfile(str(tmp_path / "cli_settings.json"))
    import imageio.v2 as imageio
    fw, fc = sorted(glob.glob(str(tmp_path / "fw" / "*.png"))), sorted(glob.glob(str(tmp_path / "fc" / "*.png")))
    assert fw and len(fw) == len(fc)
    worst = max(float(np.abs(imageio.imread(a).astype(int) - imageio.imread(b).astype(int)).mean()) for a, b in zip(fw, fc))
    assert worst < 0.5, worst  # (two renderers in one process: see the note on SSAA in CLAUDE.md)
    assert not errs, errs


def test_moved_files_and_parts(window, tmp_path, capsys):
    app, win, errs = window
    data_dir = tmp_path / "data"; os.makedirs(data_dir)
    for s in pj.source_state(win.st)["sources"]:
        shutil.copy(s["path"], data_dir)
    proj = str(tmp_path / "proj" / "p.tomoreveal"); os.makedirs(os.path.dirname(proj))
    save_project(win, proj)
    d = pj.read_project(proj)
    for e in d["sources"]:  # the project names files that are not there any more
        e["path"] = str(tmp_path / "gone" / os.path.basename(e["path"])); e.pop("relpath", None)
    pj.write_atomic(proj, d)
    with pytest.raises(UserError, match="can't be found .*--data-folder"):
        cli.cmd_render(render_args([proj], out=str(tmp_path / "o.mp4")))
    with pytest.raises(UserError, match="parts 1 to"):
        cli.cmd_render(render_args([proj], out=str(tmp_path / "o.mp4"), data_folder=[str(data_dir)], parts="7-9"))
    cli.cmd_render(render_args([proj], out=str(tmp_path / "o.mp4"), data_folder=[str(data_dir)], parts="1"))
    out = capsys.readouterr().out
    assert "(1 part," in out and os.path.isfile(str(tmp_path / "o.mp4"))
    assert "render" in cli.build_parser().format_help()
    assert not errs, errs


def test_without_a_screen(window, tmp_path):
    """No display: the graphics card without a window (EGL) when it can, else the processor (after Phase 17)."""
    import subprocess
    import sys
    if sys.platform == "win32":
        pytest.skip("Windows always has a screen")
    from tomoreveal.render import card_without_screen
    app, win, errs = window
    proj = str(tmp_path / "p.tomoreveal"); save_project(win, proj)
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env["PYTHONPATH"] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-m", "tomoreveal", "render", proj, "--parts", "1", "-o", str(tmp_path / "o.mp4")],
                       env=env, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    assert os.path.isfile(str(tmp_path / "o.mp4"))
    if card_without_screen()[0]:
        assert "(without a screen)" in r.stdout, r.stdout
    else:
        assert "drawing on the processor" in r.stdout, r.stdout
    assert not errs, errs
