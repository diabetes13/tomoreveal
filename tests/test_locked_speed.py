"""Fix set 5, batch 5 (W-13, D6): a locked part plays at the same speed before and after every change of the groups."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import edits, groups as G, storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def four(lock=1, speed=None):
    spec = {"shots": [sb.new_part("hold", seconds=2.0) for _ in range(4)]}; ids = [p["id"] for p in spec["shots"]]
    if speed:
        G.new_group(spec, ids[0], ids[2], speed)
    if lock is not None:
        spec["shots"][lock]["lock"] = True
    return spec, ids


def after(spec, change):
    """The settings after a change went through the lock guard, and what it refused."""
    new = copy.deepcopy(spec); change(new); G.tidy(new, spec); bad = edits.locked_changes(spec, new); edits.put_back(spec, new, bad)
    assert G.speeds_of(new).get(next(p["id"] for p in spec["shots"] if p.get("lock")), 1.0) == G.speeds_of(spec).get(next(p["id"] for p in spec["shots"] if p.get("lock")), 1.0)
    assert edits.locked_changes(spec, new) == []
    return new, bad


def test_the_guard_keeps_the_speed():
    spec, ids = four(speed=2.0); gid = spec["part_groups"][0]["id"]
    for change in (lambda s: G.set_speed(s, gid, 0.5), lambda s: G.remove_group(s, gid),
                   lambda s: G.new_group(s, ids[2], ids[3], 3.0)):  # (the last: part 3 leaves the old group, which goes)
        new, bad = after(spec, change); assert bad and new["part_groups"] == spec["part_groups"]
    plain, ids = four(); new, bad = after(plain, lambda s: G.new_group(s, ids[0], ids[2], 2.0)); assert bad and "part_groups" not in new


def test_what_leaves_the_speed_alone_is_allowed():
    plain, ids = four(); new, bad = after(plain, lambda s: G.new_group(s, ids[0], ids[2], 1.0)); assert not bad and new["part_groups"]
    spec, ids = four(speed=2.0)
    new, bad = after(spec, lambda s: s["shots"].pop(0)); assert not bad and G.groups_of(new)[0]["ids"] == ids[1:3]
    new, bad = after(spec, lambda s: s["shots"].pop(2)); assert not bad and G.groups_of(new)[0]["ids"] == ids[:2]
    new, bad = after(spec, lambda s: G.set_speed(s, "another", 3.0)); assert not bad


def test_a_locked_part_does_not_leave_or_enter_a_group():
    spec, ids = four(speed=2.0)
    def out(s):
        before = [p["id"] for p in s["shots"]]; s["shots"].append(s["shots"].pop(1)); G.moved(s, ids[1], before)
    new, bad = after(spec, out); assert bad and [p["id"] for p in new["shots"]] == ids
    new, bad = after(spec, lambda s: s["shots"].pop(1)); assert [p["id"] for p in new["shots"]] == ids and G.groups_of(new)[0]["ids"] == ids[:3]


def test_a_clip_in_a_group_has_its_own_speed():
    spec, ids = four(speed=2.0); spec["shots"][1]["type"] = "clip"
    new, bad = after(spec, lambda s: G.set_speed(s, s["part_groups"][0]["id"], 3.0)); assert not bad and G.groups_of(new)[0]["speed"] == 3.0


@pytest.fixture
def locked(window):
    app, win, errs = window; win.show_step(win.STEP_MOVIE); pump(app)
    while len(win.spec["shots"]) < 3:
        win.editor.add("hold"); pump(app)
    pid = win.spec["shots"][0]["id"]; win.editor.set_lock(pid); pump(app)
    yield app, win, pid
    assert not errs, errs


def said(win):
    return win.snack.label.text()


def test_group_parts_with_a_locked_part(locked, monkeypatch):
    import tomoreveal.gui_movie as gm
    app, win, pid = locked; ids = [p["id"] for p in win.spec["shots"]]; total = win.timeline.canvas.total
    monkeypatch.setattr(gm, "ask_group", lambda w, p: (ids[0], ids[1], 0.5)); win.editor.group(ids[0]); pump(app)
    assert not G.groups_of(win.spec) and win.timeline.canvas.total == total and said(win).startswith("Part 1 is locked")
    monkeypatch.setattr(gm, "ask_group", lambda w, p: (ids[0], ids[1], 1.0)); win.editor.group(ids[0]); pump(app)
    assert G.groups_of(win.spec)[0]["ids"] == ids[:2] and "play at 100 %" in said(win)
    win.select_part(ids[1]); pump(app); win._group_speed.setValue(200); pump(app)
    assert G.groups_of(win.spec)[0]["speed"] == 1.0 and said(win).startswith("Part 1 is locked")
    assert win._group_speed.value() == 100  # (the box jumps back)


def test_ungroup_with_a_locked_part(locked):
    app, win, pid = locked; ids = [p["id"] for p in win.spec["shots"]]; win.editor.set_lock(pid, on=False); pump(app)
    g = G.new_group(win.spec, ids[0], ids[1], 0.5); assert win.editor.commit() is True; win.editor.set_lock(pid); pump(app)
    total = win.timeline.canvas.total; win.editor.ungroup(g["id"]); pump(app)
    assert G.groups_of(win.spec) and win.timeline.canvas.total == total and said(win).startswith("Part 1 is locked")
    win.editor.undo(); pump(app); assert not edits.part_locked(win.spec["shots"][0]) and G.groups_of(win.spec)
    win.editor.undo(); pump(app); assert not G.groups_of(win.spec)


def test_an_allowed_group_does_not_warn_about_another_locked_part(locked, monkeypatch):
    import tomoreveal.gui_movie as gm
    app, win, pid = locked; ids = [p["id"] for p in win.spec["shots"]]
    monkeypatch.setattr(gm, "ask_group", lambda w, p: (ids[1], ids[2], 2.0)); win.editor.group(ids[1]); pump(app)
    assert G.groups_of(win.spec)[0]["speed"] == 2.0 and "play at 200 %" in said(win)
    win.editor.ungroup(G.groups_of(win.spec)[0]["id"]); pump(app); assert not G.groups_of(win.spec) and said(win).startswith("Ungrouped")
