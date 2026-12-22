"""2026-12-18 (the user: "group parts together and then speed up and slow down the whole thing")."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import groups as G, project as pj, storyboard as sb


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def _counts(plan):
    out = {}
    for f in plan.frames:
        if f.get("phase") == "main":
            out[f["part"]] = out.get(f["part"], 0) + 1
    return out


def test_a_group_plays_its_parts_faster_or_slower(ds):
    spec = tr.default_spec(ds)
    a, b, c = (sb.new_part("overview", motion="none", seconds=2.0) for _ in range(3))
    spec["shots"] = [a, b, c]
    n0 = _counts(sb.build_plan(copy.deepcopy(spec), ds))
    g = G.new_group(spec, a["id"], b["id"], speed=2.0)
    assert [x["ids"] for x in G.groups_of(spec)] == [[a["id"], b["id"]]] and "part_groups" in pj.requires_of(spec)
    n1 = _counts(sb.build_plan(copy.deepcopy(spec), ds))
    assert n1[a["id"]] == n0[a["id"]] // 2 and n1[b["id"]] == n0[b["id"]] // 2 and n1[c["id"]] == n0[c["id"]]
    assert spec["shots"][0]["seconds"] == 2.0  # (the parts keep their own lengths)
    G.set_speed(spec, g["id"], 0.5)
    assert _counts(sb.build_plan(copy.deepcopy(spec), ds))[a["id"]] == n0[a["id"]] * 2
    # deleting the group's first part: the group keeps the rest; deleting all of it: the group goes
    before = copy.deepcopy(spec); spec["shots"] = [b, c]
    assert G.tidy(spec, before) and G.groups_of(spec)[0]["ids"] == [b["id"]]
    before = copy.deepcopy(spec); spec["shots"] = [c]
    G.tidy(spec, before); assert not G.groups_of(spec) and "part_groups" not in spec
    G.remove_group(spec, "nothing")  # (no such group: nothing happens)


def test_overlapping_and_damaged_groups_are_left_out(ds):
    spec = tr.default_spec(ds)
    a, b, c = (sb.new_part("hold", seconds=1.0) for _ in range(3)); spec["shots"] = [a, b, c]
    spec["part_groups"] = [{"id": "x", "first": a["id"], "last": b["id"], "speed": "fast"},
                           {"id": "y", "first": b["id"], "last": c["id"], "speed": 3},
                           {"id": "z", "first": "gone", "last": c["id"]}, "junk"]
    gs = G.groups_of(spec)
    assert [g["id"] for g in gs] == ["x"] and gs[0]["speed"] == 1.0
    sb.build_plan(copy.deepcopy(spec), ds)
    G.new_group(spec, b["id"], c["id"], 2.0)  # (a new group takes its parts out of the old one)
    assert [g["ids"] for g in G.groups_of(spec)] == [[b["id"], c["id"]]]


from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def test_group_parts_in_the_window_and_its_bar(window, monkeypatch):
    import tomoreveal.gui_movie as gm
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    ids = [p["id"] for p in win.spec["shots"]]
    monkeypatch.setattr(gm, "ask_group", lambda w, pid: (ids[0], ids[1], 1.5))
    h = win.editor.history.pos; total = win.timeline.canvas.total
    win.editor.group(ids[0]); pump(app)
    g = G.groups_of(win.spec)[0]
    assert g["ids"] == ids[:2] and g["speed"] == 1.5 and win.editor.history.pos == h + 1
    assert win.timeline.canvas.total < total
    bars = win.timeline.canvas.group_bars(); assert len(bars) == 1 and bars[0][0]["id"] == g["id"]
    win.parts_panel.fill_details(ids[1]); pump(app)
    assert win._group_speed.value() == 150 and win._group_speed.toolTip()
    win._group_speed.setValue(200); pump(app); assert G.groups_of(win.spec)[0]["speed"] == 2.0
    menu = win.editor.group_menu(g["id"])
    sub = menu.actions()[0].menu()
    next(a for a in sub.actions() if a.text() == "50 %").trigger(); pump(app)
    assert G.groups_of(win.spec)[0]["speed"] == 0.5
    next(a for a in menu.actions() if a.text().startswith("Ungroup")).trigger(); pump(app)
    assert not G.groups_of(win.spec)
    win.editor.undo(); pump(app); assert G.groups_of(win.spec)[0]["speed"] == 0.5
    assert not errs, errs
