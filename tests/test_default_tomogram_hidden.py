"""New window projects: after slide up and slide back, the default movie shows the segmentation only (the tomogram is
hidden in every later default part, fading out gently at its start). The command line's default movie is unchanged."""
import argparse
import sys

import pytest

QtCore = pytest.importorskip("PySide6.QtCore")

from tomoreveal import storyboard as sb  # noqa: E402
from tomoreveal.parts import default_parts, shot_tomogram  # noqa: E402


@pytest.fixture
def window(tmp_path, demo, needs_3d):
    from tomoreveal.gui import build_gui
    app, win = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    win.resize(1400, 900); win.show()
    errors = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errors.append(v)
    loop = QtCore.QEventLoop(); win.load(paths=[demo["tomogram"], demo["labels"]]); win.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(30):
        app.processEvents()
    yield app, win, errors
    sys.excepthook = old; win.close()


def test_default_parts_after_the_reveal_hide_the_tomogram(window):
    app, win, errors = window
    parts = win.spec["shots"]
    assert [p["type"] for p in parts[:3]] == ["slide", "slide", "overview"]
    modes = [shot_tomogram(p)["mode"] for p in parts]
    assert modes[:2] == ["default", "default"]  # slide up and slide back as before
    assert all(m == "hidden" for m in modes[2:])
    ov = parts[2]; fade = shot_tomogram(ov)["fade"]
    assert fade > 0  # it fades out, it does not cut

    plan = sb.build_plan(win.spec_for(), win.st.ds)
    reveal = [f for f in plan.frames if f["part"] == parts[1]["id"] and f["phase"] == "main"]
    assert reveal and all(f["slice"] > 0 for f in reveal)  # the slice still shows while the segmentation is revealed
    start, count = sb.main_range(plan, ov["id"])
    later = plan.frames[start + int(round(fade * plan.fps)) + 1:start + count]
    assert later and all(f["slice"] == 0 for f in later)
    mine = [f["slice"] for f in plan.frames if f["part"] == ov["id"]]
    steps = [abs(b - a) for a, b in zip(mine, mine[1:])]
    assert max(steps) < 0.5 * max(f["slice"] for f in reveal)  # a gentle fade, no jump
    assert not errors


def test_command_line_default_movie_unchanged():
    assert all(shot_tomogram(p)["mode"] == "default" for p in default_parts())
    assert all(shot_tomogram(p)["mode"] == "default" for p in default_parts(rock=False))
