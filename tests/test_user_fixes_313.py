"""After 3.13.0, from the user's first try (2026-12-09): a button back from a double-clicked turning centre, a model in
chosen parts only, and a part's Tomogram row that says what its change really does."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import storyboard as sb
from tomoreveal.parts import tomo_change
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


@pytest.fixture
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def test_tomogram_change_in_plain_words(ds):
    spec = tr.default_spec(ds)
    a = sb.new_part("overview", motion="none", seconds=2.0); b = sb.new_part("overview", motion="none", seconds=2.0)
    c = sb.new_part("hold", seconds=2.0)
    spec["shots"] = [a, b, c]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert tomo_change(spec, plan, a["id"]) == ("The movie starts like this.", False)
    assert tomo_change(spec, plan, b["id"]) == ("Same as part 1: nothing changes.", False)
    b["tomogram"] = {"mode": "hidden", "opacity": 0.4, "fade": 1.5}
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    text, acts = tomo_change(spec, plan, b["id"])
    assert acts and text == "From part 1 (shown) to hidden, in the first 1.5 s of this part."
    c["tomogram"] = {"mode": "faded", "opacity": 0.4, "fade": 0.5, "whole": True}
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert tomo_change(spec, plan, c["id"]) == ("From part 2 (hidden) to 40 %, slowly, across the whole part (2 s).", True)
    # right after a close-up: the flight back makes the change
    k = next(iter(ds.meshes))
    f = sb.focus_shot({"class": int(k), "component": None}, "it"); spec["shots"] = [a, f, b]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert tomo_change(spec, plan, b["id"]) == ("The flight back from the close-up already makes this change.", False)
    assert tomo_change(spec, plan, b["id"], has_tomo=False) == ("", True)


def test_the_tomogram_row_in_the_window(window):
    app, win, errs = window
    from PySide6 import QtWidgets as QtW
    win.show_step(win.STEP_MOVIE); pump(app)
    pid = win.spec["shots"][1]["id"]
    win.select_part(pid); pump(app, 20)
    tomo = win.parts_panel.rows[pid]["tomo"]
    labels = [l.text() for l in tomo.findChildren(QtW.QLabel)]
    assert any(t.startswith(("Same as part 1", "From part 1")) for t in labels), labels
    combos = [c for c in tomo.findChildren(QtW.QComboBox)]
    assert combos[0].itemText(0).startswith("as in the Look step (") and combos[1].itemText(1) == "slowly, across the whole part"
    assert all(w.toolTip() for w in tomo.findChildren(QtW.QComboBox) + tomo.findChildren(QtW.QAbstractSpinBox) if not isinstance(w.parent(), QtW.QAbstractSpinBox))
    assert not errs, errs


def test_back_to_the_middle_button(window):
    app, win, errs = window
    win.show_step(win.STEP_MOVIE); win.do_preview(); pump(app, 30)
    chip = win.centre_chip
    assert not chip.isVisible() and chip.toolTip()
    P = np.asarray(win.st.ds.shape[::-1], float) / 3
    win.nav.set_pivot(P, centre=False); pump(app, 30)
    assert win.nav.view().get("pivot") is not None and chip.isVisible()
    chip.click(); pump(app, 30)
    assert win.nav.view().get("pivot") is None and not chip.isVisible()
    assert not errs, errs


def test_a_structure_in_chosen_parts_only(window):
    """(2026-12-13: a list of the parts with tick boxes instead of a drop-down, and buttons for the usual choices.)"""
    app, win, errs = window
    from tomoreveal import gui_models as gm
    key = next(iter(win.spec["classes"]))
    w = gm.PartsChecks(win, key); boxes = list(w.boxes.values())
    n = len([p for p in win.spec["shots"] if p.get("on", True)])
    assert len(boxes) == n and all(b.isChecked() for b in boxes) and w.says.text() == "The model is in every part."
    assert not w.only.isEnabled() and w.minimumSizeHint().width() <= 340  # (no part selected; fits the inspector)
    h0 = win.editor.history.pos
    boxes[0].setChecked(False); pump(app, 10)
    first = win.spec["shots"][0]
    assert (first.get("each") or {}).get(key) == "hide" and w.says.text().startswith("The model is in parts 2 ")
    boxes[1].setChecked(False); pump(app, 10)
    w.every.click(); pump(app, 10)
    assert not any((p.get("each") or {}).get(key) == "hide" for p in win.spec["shots"]) and all(b.isChecked() for b in boxes)
    win.editor.undo(); pump(app, 10)  # Every part was one step
    assert sum((p.get("each") or {}).get(key) == "hide" for p in win.spec["shots"]) == 2
    win.editor.undo(); win.editor.undo(); pump(app, 10)
    assert win.editor.history.pos == h0
    third = win.spec["shots"][2]["id"]; win.select_part(third); pump(app, 10)
    assert w.only.isEnabled() and w.only.text() == "Only part 3" and w.after.text() == "From part 3 on"
    w.after.click(); pump(app, 10)
    hid = [(p.get("each") or {}).get(key) == "hide" for p in win.spec["shots"]]
    assert hid[:2] == [True, True] and not any(hid[2:]) and win.editor.history.pos == h0 + 1
    assert "parts 3" in w.says.text() or "part 3" in w.says.text()
    w.only.click(); pump(app, 10)
    assert [(p.get("each") or {}).get(key) != "hide" for p in win.spec["shots"]].count(True) == 1
    assert not errs, errs
