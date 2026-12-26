"""Fix set 5, batch 5 (W-12): Zoom into it is one Undo step, and the model shows in its own zoom-in."""
import copy

import pytest

from tomoreveal import gui_models as gm, models as M
from test_models import pdb  # noqa: F401 (fixture)
from test_model_box_and_colour_parts import _wait
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


@pytest.fixture
def placed(window, pdb):
    app, win, errs = window; win.show_step(win.STEP_MOVIE)
    gm.add(win, pdb); _wait(app, win); win.clicks.end(); m = M.models_of(win.spec)[0]
    m["place"] = {"centre": [60.0, 60.0, 20.0], "rot": [1.0, 0, 0, 0]}; win.editor.commit(); _wait(app, win)
    yield app, win, m["id"], M.key_of(m)
    assert not errs, errs


def said(win):
    return win.snack.label.text()


def test_zoom_into_it_is_one_undo_step(placed):
    app, win, mid, key = placed; before = copy.deepcopy(win.spec); h = win.editor.history.pos
    win.editor.zoom_to_model(mid); _wait(app, win)
    assert win.editor.history.pos == h + 1 and [p["type"] for p in gm.shown_parts(win.spec, key)] == ["focus"]
    win.editor.undo(); _wait(app, win); assert win.spec == before
    gm.set_parts(win, key, {p["id"] for p in win.spec["shots"]}); _wait(app, win); h = win.editor.history.pos; win.editor.zoom_to_model(mid); _wait(app, win)
    assert win.editor.history.pos == h + 1 and len(gm.shown_parts(win.spec, key)) == 1


def test_the_message_about_a_locked_part_stays(placed):
    app, win, mid, key = placed; gm.set_parts(win, key, {p["id"] for p in win.spec["shots"]}); _wait(app, win)
    p = win.spec["shots"][0]; win.editor.set_lock(p["id"]); _wait(app, win); n = len(win.spec["shots"])
    win.editor.zoom_to_model(mid); _wait(app, win)
    assert said(win).startswith("Part 1 is locked")
    assert len(win.spec["shots"]) == n + 1 and key not in (win.spec["shots"][0].get("each") or {})
