"""PLAN-3.7 Phase 6 (R9): locking a part, an arrow / text / shape or a label. One guard where undo steps are recorded
puts back whatever changed in something locked; undo never takes an older edit back from something still locked."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, edits, overlays as ov
from tomoreveal import storyboard as sb
from tomoreveal.common import UserError


def spec_with_parts():
    spec = {"shots": [sb.new_part("slide_up"), sb.new_part("hold"), sb.new_part("overview")], "annotations": []}
    return spec, [p["id"] for p in spec["shots"]]


def test_every_edit_function_refuses_a_locked_part():
    spec, (a, b, c) = spec_with_parts(); edits.set_lock(spec, part_id=b)
    for fn in (lambda: edits.remove_part(spec, b), lambda: edits.move_part(spec, b, 0),
               lambda: edits.set_part(spec, b, seconds=9), lambda: edits.split_part(spec, None, b, 10)):
        with pytest.raises(UserError, match="Part 2 is locked. Click its padlock"):
            fn()
    assert [p["id"] for p in spec["shots"]] == [a, b, c] and spec["shots"][1]["seconds"] == 2
    edits.set_part(spec, a, seconds=3); edits.move_part(spec, c, 0)  # the others still change
    edits.duplicate_part(spec, b); copy_ = spec["shots"][[p["id"] for p in spec["shots"]].index(b) + 1]
    assert copy_["id"] != b and "lock" not in copy_  # a copy of a locked part can be changed
    edits.set_lock(spec, part_id=b, on=False); edits.set_part(spec, b, seconds=4)
    assert spec["shots"][[p["id"] for p in spec["shots"]].index(b)]["seconds"] == 4


def test_the_guard_puts_back_locked_parts_items_and_labels():
    spec, (a, b, c) = spec_with_parts()
    t = an.new_text("hello"); own = an.new_arrow([1, 2, 3], parts=[b]); free = an.new_arrow([4, 5, 6])
    spec["annotations"] = [t, own, free]
    edits.set_lock(spec, part_id=b); edits.set_lock(spec, item_id=t["id"]); edits.set_lock(spec, item_id="legend")
    old = copy.deepcopy(spec); part_b = spec["shots"][1]
    part_b["seconds"] = 9; t["text"] = "changed"; own["tail"]["angle"] = 10.0; free["tail"]["angle"] = 20.0
    ov.ensure(spec)["legend"]["x"] = 0.4; spec["shots"][0]["seconds"] = 1.5
    bad = edits.locked_changes(old, spec)
    assert set(bad) == {("part", b), ("ann", t["id"]), ("ann", own["id"]), ("label", "legend")}
    edits.put_back(old, spec, bad)
    assert spec["shots"][1] is part_b and part_b["seconds"] == 2  # the same dict, its old settings
    assert t["text"] == "hello" and own["tail"]["angle"] == 135.0 and ov.overlay_settings(spec)["legend"]["x"] is None
    assert free["tail"]["angle"] == 20.0 and spec["shots"][0]["seconds"] == 1.5  # what is not locked keeps its change
    del spec["shots"][1]; spec["annotations"] = [free]  # deleted: back where they were
    edits.put_back(old, spec, edits.locked_changes(old, spec))
    assert [p["id"] for p in spec["shots"]] == [a, b, c] and [x["id"] for x in spec["annotations"]] == [t["id"], own["id"], free["id"]]
    assert edits.locked_message(spec, "ann", own["id"]).startswith("Part 2 is locked")  # (locked through its part)
    assert edits.locked_message(spec, "label", "legend") == "The legend is locked. Right-click it and choose Unlock to change it."


def test_locking_and_unlocking_are_not_changes_of_locked_things():
    spec, (a, b, c) = spec_with_parts(); old = copy.deepcopy(spec)
    edits.set_lock(spec, part_id=b); assert edits.locked_changes(old, spec) == []
    old = copy.deepcopy(spec); edits.set_lock(spec, part_id=b, on=False); assert edits.locked_changes(old, spec) == []


def test_undo_keeps_what_is_still_locked_and_undoing_a_lock_unlocks():
    spec, (a, b, c) = spec_with_parts(); h = edits.History()
    edits.set_lock(spec, part_id=b); h.push(spec)                       # locked, 2 s
    spec["shots"][1]["seconds"] = 7.0; spec["shots"][0]["seconds"] = 3.0; h.push(spec)  # (made while locked elsewhere)
    snap = edits.keep_locked(spec, h.undo())
    assert snap["shots"][1]["seconds"] == 7.0 and snap["shots"][0]["seconds"] == 7  # the locked part keeps its settings
    h2 = edits.History(); s2, (a2, b2, c2) = spec_with_parts(); h2.push(s2)
    edits.set_lock(s2, part_id=b2); h2.push(s2)
    back = edits.keep_locked(s2, h2.undo())
    assert not edits.part_locked(back["shots"][1])  # undoing the lock unlocks
    fwd = edits.keep_locked(back, h2.redo())
    assert edits.part_locked(fwd["shots"][1])


def test_view_locked_by_the_part_lock():
    p = sb.new_part("overview")
    assert not edits.view_locked(p)
    p["lock"] = True; assert edits.view_locked(p) and not p.get("locked")


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtTest  # noqa: E402

from test_navigate import finish, pump, window  # noqa: E402,F401 (fixture)


def part(win, i):
    return win.spec["shots"][i]


def test_a_locked_part_refuses_every_window_edit(window):
    app, win, errors = window
    p = part(win, 1); pid = p["id"]; win.select_part(pid); pump(app)
    win.editor.set_lock(pid); pump(app)
    assert edits.part_locked(p) and p.get("view") and win.parts_panel.lock_btn.isChecked()
    assert not win.parts_panel.details.isEnabled() and win.parts_panel.rows[pid]["pad"].isVisibleTo(win.parts_panel)
    before = copy.deepcopy(p); n = len(win.spec["shots"]); hist = len(win.editor.history.states)
    win.parts_panel.set(pid, "seconds", 11.0); win.parts_panel.set_on(pid, False)
    win.editor.delete(pid); win.editor.move_by(pid, -1); win.editor.resized(pid, 12.0); win.editor.resizing(pid, 12.0)
    win.editor.moved(pid, 0); win.editor.toggle(pid); pump(app)
    assert part(win, 1) == before and len(win.spec["shots"]) == n
    assert "Part 2 is locked. Click its padlock" in win.snack.label.text()
    # a change made straight in the settings (as many window edits are) is put back when it is recorded
    p["seconds"] = 13.0; p["caption"] = "sneaky"; win.editor.record(); pump(app)
    assert p == before and len(win.editor.history.states) == hist
    # the timeline: its edge only selects; its padlock unlocks
    c = win.timeline.canvas; r = c.block_rect(pid)
    y = int(r.center().y()); x = int(r.right()) - 1
    QtTest.QTest.mousePress(c, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(x, y))
    QtTest.QTest.mouseMove(c, QtCore.QPoint(x + 60, y))
    QtTest.QTest.mouseRelease(c, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(x + 60, y)); pump(app)
    assert p["seconds"] == before["seconds"]
    lr = c.lock_rect(pid); assert lr is not None
    QtTest.QTest.mouseClick(c, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, lr.center().toPoint()); pump(app)
    assert not edits.part_locked(p) and win.parts_panel.details.isEnabled()
    win.parts_panel.set(pid, "seconds", 11.0); pump(app)
    assert p["seconds"] == 11.0
    assert not errors, errors


def test_a_movie_wide_change_still_applies_and_says_so(window):
    app, win, errors = window
    pid = part(win, 2)["id"]; win.editor.set_lock(pid); pump(app)
    key = next(iter(win.spec["classes"])); win.spec["classes"][key]["color"] = "#00ff00"; win.editor.record(); pump(app)
    assert win.spec["classes"][key]["color"] == "#00ff00" and "This also changes locked part 3." in win.snack.label.text()
    assert not errors, errors


def test_locked_arrows_and_labels_are_selected_not_moved(window):
    app, win, errors = window
    t = an.new_text("locked box", x=0.4, y=0.4); win.spec["annotations"] = [t]; win.editor.commit(); finish(app, win)
    win.editor.set_lock(item=t["id"]); finish(app, win)
    req = win._main_req(); req["at"]["u"] = 0.5; win.req = req; win.prev_timer.stop(); win.do_preview(); pump(app)  # (it fades in)
    od = win.prev.overlay; box = od.rects()[f"ann:{t['id']}"][0]; f = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    pos0 = copy.deepcopy(t["pos"])
    assert od.press(f, QtCore.Qt.NoModifier)
    od.move((f[0] + 0.1, f[1] + 0.1), QtCore.Qt.NoModifier); od.release(); pump(app)
    assert t["pos"] == pos0 and "This text box is locked" in win.snack.label.text()
    win.editor.set_lock(item="legend"); win.req = dict(req); win.prev_timer.stop(); win.do_preview(); pump(app)
    lg = od.rects()["legend"][0]; g = ((lg[0] + lg[2]) / 2, (lg[1] + lg[3]) / 2); before = dict(ov.overlay_settings(win.spec)["legend"])
    assert od.press(g, QtCore.Qt.NoModifier)
    od.move((g[0] - 0.2, g[1] + 0.2), QtCore.Qt.NoModifier); od.release(); pump(app)
    assert ov.overlay_settings(win.spec)["legend"] == before and "The legend is locked" in win.snack.label.text()
    n = win.st.ren._draws; win.prev.repaint(); assert win.st.ren._draws == n  # the padlocks are painted, never drawn
    win.act_unlock_all.trigger(); pump(app)
    assert not edits.locked_things(win.spec)
    assert not errors, errors


def test_edit_menu_lock_all_and_undo(window):
    app, win, errors = window
    win.sync_edit_menu(); assert win.act_lock_all.isEnabled() and not win.act_unlock_all.isEnabled()
    win.act_lock_all.trigger(); pump(app)
    assert all(edits.part_locked(p) for p in win.spec["shots"])
    win.editor.undo(); pump(app)
    assert not any(edits.part_locked(p) for p in win.spec["shots"])  # undoing the lock unlocks
    win.editor.redo(); pump(app)
    assert all(edits.part_locked(p) for p in win.spec["shots"])
    assert not errors, errors


def test_a_flip_moves_a_locked_part_too(window):
    """Review 2026-12-09 (a suspected problem, not real: a flip starts a new history): a locked part moves with a flip."""
    from PySide6 import QtCore
    from tomoreveal import storyboard as sb
    app, win, errors = window
    ds = win.st.ds; key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    f = sb.new_part("overview", seconds=2); f["centre"] = [10.0, 20.0, 5.0]
    win.editor.insert(f, "start"); pump(app); pid = f["id"]; win.editor.set_lock(pid); pump(app)
    nx = ds.shape[2]
    loop = QtCore.QEventLoop(); win.flip_volume(("x",)); win.worker.finished.connect(loop.quit)
    if win.worker.isRunning():
        loop.exec()
    pump(app, 40)
    g = win.parts_panel.part(pid)
    assert edits.part_locked(g) and g["centre"][0] == nx - 1 - 10.0 and g["centre"][1:] == [20.0, 5.0]
    win.editor.record(); pump(app)  # (a later step must not put it back either)
    assert win.parts_panel.part(pid)["centre"][0] == nx - 1 - 10.0
    assert not errors, errors
