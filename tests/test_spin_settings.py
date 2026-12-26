"""Fix set 5, batch 5 (W-15): the settings of a spin show in every part that has one; a spin that can't be seen is
refused with the reason."""
import copy

import pytest
from PySide6 import QtWidgets as QtW

from tomoreveal import gui_models as gm, objects as ob, storyboard as sb
from test_models import pdb  # noqa: F401 (fixture)
from test_model_box_and_colour_parts import _wait
from test_tidy_panels import pump, window  # noqa: F401 (fixture)
from test_zoom_one_step import placed, said  # noqa: F401 (fixture)


def rows_of(win, pid):
    win.parts_panel.fill_details(pid)
    return [b for b in win.parts_panel.details.findChildren(QtW.QPushButton) if b.text() == "Stop moving"]


def test_a_hidden_model_says_why_it_does_not_spin(placed):
    app, win, mid, key = placed; p = win.spec["shots"][0]; win.select_part(p["id"]); press(app, win, key)
    assert not p.get("object_move") and "hidden in part 1" in said(win)
    gm.set_parts(win, key, {p["id"] for p in win.spec["shots"]}); _wait(app, win); win.spec["classes"][key]["show"] = False; press(app, win, key)
    assert not win.spec["shots"][0].get("object_move") and "hidden in the whole movie" in said(win)


def press(app, win, key):
    from tomoreveal.gui_objects import spin_model
    spin_model(win, key); pump(app)


def test_a_locked_part_says_only_that(placed):
    app, win, mid, key = placed; gm.set_parts(win, key, {p["id"] for p in win.spec["shots"]}); _wait(app, win); p = win.spec["shots"][0]
    win.select_part(p["id"]); win.editor.set_lock(p["id"]); _wait(app, win); press(app, win, key)
    assert not win.spec["shots"][0].get("object_move") and said(win).startswith("Part 1 is locked")


@pytest.mark.parametrize("kind", ["overview", "hold", "step", "slide", "view"])
def test_the_settings_of_a_spin_show_in_its_part(placed, kind):
    app, win, mid, key = placed; gm.set_parts(win, key, {p["id"] for p in win.spec["shots"]}); _wait(app, win)
    if kind == "step":
        win.select_part(win.spec["shots"][0]["id"]); pump(app); win.editor.next_step(); _wait(app, win); part = win.parts_panel.part(win.selected_part)
        assert part.get("step_camera")
    else:
        part = sb.new_part(kind); win.editor.insert(part, win.spec["shots"][0]["id"]); _wait(app, win); part = win.parts_panel.part(part["id"])
    pid = part["id"]
    if kind not in ("overview", "hold"):  # (as short as before without a spin)
        assert not rows_of(win, pid)
    win.select_part(pid); press(app, win, key); part = win.parts_panel.part(pid)
    assert ob.move_of(part)["move"] == {"kind": "spin", "axis": "own", "turns": 1.0, "cycles": 1.0} and rows_of(win, pid)
    assert "Its settings say how" in said(win)
    f = [f for f in sb.build_plan(copy.deepcopy(win.spec), win.st.ds).frames if f.get("part") == pid and f["phase"] == "main"]
    assert f[len(f) // 3]["om"]["R"] != f[0]["om"]["R"]  # (it does play there)


def test_a_card_and_no_part_say_so(placed):
    app, win, mid, key = placed; win.selected_part = None; press(app, win, key); assert "Select the part" in said(win)
