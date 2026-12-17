"""PLAN-3.7 Phase 9 in the window: the Camera movement rows of overviews and close-ups (kind, Axis, Centre, How far,
How many), one Undo step per change, the clicked centre and the locked part."""
import pytest

from tomoreveal import moves, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
QtW = pytest.importorskip("PySide6.QtWidgets")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def rows(app, win, pid):
    win.select_part(pid); win.parts_panel.fill_details(pid); pump(app)
    form = win.parts_panel.rows[pid]["form"]
    out = {}
    for i in range(form.rowCount()):
        lab = form.itemAt(i, QtW.QFormLayout.LabelRole); fld = form.itemAt(i, QtW.QFormLayout.FieldRole)
        if lab is not None and lab.widget() is not None and fld is not None and fld.widget() is not None:
            out.setdefault(lab.widget().text(), fld.widget())
    return out


def choose(app, cb, value):
    i = cb.findData(value); assert i >= 0, value
    cb.setCurrentIndex(i); cb.activated.emit(i); pump(app)


def steps(win):
    win.editor.record_pending() if hasattr(win.editor, "record_pending") else None
    return win.editor.history.pos


def test_overview_turn_around_y_then_undo(window):
    app, win, errors = window
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); pid = ov["id"]
    r = rows(app, win, pid)
    n0 = steps(win)
    choose(app, r["Camera movement"], "turn"); n1 = steps(win)
    r = rows(app, win, pid)
    assert {"Camera movement", "Axis", "Centre", "How far"} <= set(r)
    p = win.parts_panel.part(pid)
    assert moves.move_of(p)["kind"] == "turn" and p["angle"] == 90 and p["ease_start"] == "gentle"
    assert n1 == n0 + 1  # one Undo step for the kind, its angle and its easing
    r = rows(app, win, pid); choose(app, r["Axis"], "y")
    assert win.parts_panel.part(pid)["move"] == {"kind": "turn", "axis": "y"}
    plan = sb.build_plan(win.spec, win.st.ds); a, n = sb.main_range(plan, pid)
    assert plan.frames[a]["pose"]["pos"] is not None
    win.editor.undo(); pump(app); win.editor.undo(); pump(app)
    p = win.parts_panel.part(pid)
    assert "move" not in p and moves.move_of(p)["kind"] != "turn"
    assert not errors, errors


def test_a_spin_written_with_the_older_keys(window):
    app, win, errors = window
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); pid = ov["id"]
    r = rows(app, win, pid); choose(app, r["Camera movement"], "spin")
    r = rows(app, win, pid); choose(app, r["Axis"], "x")
    p = win.parts_panel.part(pid)
    assert p["motion"] == "spin" and p["spin_axis"] == "x" and "move" not in p  # an older version plays it the same
    r = rows(app, win, pid); n = r["How many"].findChild(QtW.QSpinBox); n.setValue(2); pump(app)
    assert win.parts_panel.part(pid)["move"] == {"kind": "spin", "axis": "x", "turns": 2.0}
    assert not errors, errors


def test_close_up_spin_around_x_and_a_clicked_centre(window):
    app, win, errors = window
    key = win.st.ds.key_of(next(iter(win.st.ds.meshes)))
    part = sb.focus_shot({"class": key}, "c"); win.editor.insert(part, None); pump(app)
    pid = part["id"]
    assert win.parts_panel.part(pid)["motion"] == "none"  # (2026-12-17: new close-ups hold still)
    win.parts_panel.part(pid)["motion"] = "orbit"; win.editor.commit(); pump(app)
    r = rows(app, win, pid)
    assert r["Camera movement"].currentData() == "spin" and r["Axis"].currentData() == "z"  # an orbit, read as a spin around Z
    choose(app, r["Axis"], "x")
    p = win.parts_panel.part(pid)
    assert p["move"] == {"kind": "spin", "axis": "x"} and p["motion"] == "orbit"
    r = rows(app, win, pid); choose(app, r["Camera movement"], "wiggle")
    p = win.parts_panel.part(pid)
    assert p["motion"] == "wiggle" and "move" not in p
    win.editor.undo(); pump(app)
    # a clicked centre: the click mode puts the point the renderer finds into the part
    r = rows(app, win, pid); choose(app, r["Centre"], "point")
    from tomoreveal.gui_moves import TurnCentre
    assert isinstance(win.clicks.mode, TurnCentre)
    win.st.ren.pick_point = lambda fx, fy: (10.0, 20.0, 5.0)
    win.clicks.click(0.5, 0.5); pump(app)
    assert win.parts_panel.part(pid)["centre"] == [10.0, 20.0, 5.0] and win.clicks.mode is None
    assert not errors, errors


def test_a_locked_part_keeps_its_move(window):
    app, win, errors = window
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); pid = ov["id"]
    r = rows(app, win, pid)
    win.editor.set_lock(pid=pid, on=True); pump(app)
    before = dict(win.parts_panel.part(pid))
    assert r["Camera movement"].findData("bank") < 0  # not offered (rock around the viewing direction does it)
    choose(app, r["Camera movement"], "wobble")
    assert win.parts_panel.part(pid).get("move") == before.get("move") and win.parts_panel.part(pid).get("motion") == before.get("motion")
    assert not errors, errors
