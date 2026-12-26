"""Fix set 5, batch 3 (S-3: E-01, E-21, E-23, D12, D15): a part made from another one has its cuts, arrows and speed."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, cuts as cm, edits, groups as G, section as sec, storyboard as sb
from test_section_fade import ds, frames, section, still  # noqa: F401 (fixture)
from test_split_cuts import drawn, shares, split
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def fades(spec, ds, pid):
    return [tuple(round(x, 3) for x in f["dr"]) for f in frames(spec, ds) if f.get("part") == pid and f.get("dr")]


def part_only(ds, p=None):
    """A movie of three parts, the middle one with a cut of its own and an arrow of its own."""
    spec = tr.default_spec(ds); p = p or still(seconds=2.0); spec["shots"] = [still(), p, still()]
    c = cm.new_cut("box", ds.shape); c["only_in"] = [p["id"]]; spec["cuts"] = [c]
    a = an.new_arrow([10.0, 20.0, 5.0], label="x"); a["show"] = {"parts": [p["id"]], "start": 0.2, "end": 1.0}; spec["annotations"] = [a]
    return spec, p, c, a


def after(spec, pid):
    ids = [p["id"] for p in spec["shots"]]; return spec["shots"][ids.index(pid) + 1]


def arrows(spec, pid):
    return [a for a in spec["annotations"] if an.shown_in(a, pid)]


def two_objects(ds, n=2):
    k = next(c["key"] for c in ds.classes.values() if len(ds.components(ds.id_of(c["key"]))[1]) > n and not c.get("background"))
    return sb.focus_shot({"items": [{"structure": k, "component": i + 1} for i in range(n)]}, "some")


def test_split_keeps_a_cut_of_this_part_and_join_takes_it_back(ds):
    spec, p, c, a = part_only(ds); was = copy.deepcopy(spec); whole = [drawn(spec, ds, f) for f in frames(spec, ds)]
    new = split(spec, ds, p["id"]); assert spec["cuts"][0]["only_in"] == [p["id"], new]
    assert [drawn(spec, ds, f) for f in frames(spec, ds)] == whole
    edits.join_parts(spec, p["id"]); assert spec["cuts"] == was["cuts"] and spec["shots"] == was["shots"]


def test_split_of_a_clip_too(ds, monkeypatch):
    p = sb.new_part("clip", path="x.mp4", seconds=4.0); spec, p, c, a = part_only(ds, p)
    split(spec, ds, p["id"]); assert spec["cuts"][0]["only_in"] == [p["id"], after(spec, p["id"])["id"]]


def test_duplicate_keeps_the_cut_and_gets_arrows_of_its_own(ds):
    spec, p, c, a = part_only(ds); p["lock"] = True
    edits.duplicate_part(spec, p["id"]); q = after(spec, p["id"])
    assert c["id"] in cm.on_in(spec, q) and cm.on_in(spec, spec["shots"][0]) == []
    mine, = arrows(spec, q["id"]); own, = arrows(spec, p["id"])
    assert mine["id"] != own["id"] and mine["show"] == dict(own["show"], parts=[q["id"]]) and own is a
    assert not edits.ann_locked(spec, mine) and edits.ann_locked(spec, own)


def test_a_cut_switched_off_in_the_part_stays_off_in_its_copies(ds):
    spec, p, c, a = part_only(ds); c["only_in"] = [spec["shots"][0]["id"]]; w = cm.new_cut("wedge", ds.shape); spec["cuts"].append(w)
    p["cuts"] = {"on": []}; edits.duplicate_part(spec, p["id"]); q = after(spec, p["id"]); r = after(spec, split(spec, ds, p["id"]))
    assert cm.on_in(spec, q) == cm.on_in(spec, r) == [] and cm.on_in(spec, spec["shots"][0]) == [c["id"], w["id"]]


def test_one_closeup_per_object_keeps_cuts_and_arrows(ds):
    spec, p, c, a = part_only(ds, two_objects(ds)); other = spec["shots"][0]["id"]
    b = copy.deepcopy(a); b["id"] = "both"; b["show"]["parts"] = [other, p["id"]]; spec["annotations"].append(b)
    new = edits.closeup_each(spec, p["id"], lambda k: "n")
    assert [q["id"] for q in spec["shots"]][1:3] == new and c["only_in"] == new
    for pid in new:
        assert c["id"] in cm.on_in(spec, next(q for q in spec["shots"] if q["id"] == pid)) and len(arrows(spec, pid)) == 2
    assert a["id"] not in [x["id"] for x in spec["annotations"]] and b["show"]["parts"] == [other, *new]  # (shown through several parts: in the new ones too)
    assert p["id"] not in repr([spec["cuts"], spec["annotations"], spec["shots"]])


def test_a_locked_arrow_is_left_alone(ds):
    spec, p, c, a = part_only(ds, two_objects(ds)); a["lock"] = True; was = copy.deepcopy(spec)
    new = edits.closeup_each(spec, p["id"], lambda k: "n")
    assert not edits.locked_changes(was, spec) and all(len(arrows(spec, i)) == 1 for i in new)


# ---- the cut of a cross-section
def test_a_duplicated_cross_section_has_a_cut_of_its_own(ds):
    spec, p, c = section(ds, "sweep"); own = lambda pid: [f for f in frames(spec, ds) if f.get("part") == pid and f["phase"] == "main"]
    fade = lambda pid: [f["dr"] for f in own(pid)]; whole = fade(p["id"]); cuts0 = [drawn(spec, ds, f) for f in own(p["id"])]
    edits.duplicate_part(spec, p["id"]); q = after(spec, p["id"]); mine = q["section"]["cut"]
    assert mine != c["id"] and list(q["cuts"]["move"]) == [mine] and cm.find(spec, mine)["only_in"] == [q["id"]] and c["only_in"] == [p["id"]]
    assert cm.find(spec, mine)["name"] != c["name"]
    assert fade(q["id"]) == whole and [drawn(spec, ds, f) for f in own(q["id"])] == cuts0
    before = copy.deepcopy(c); sec.set_depth(spec, q, 12.0)
    assert c == before and sec.depth_of(p) == sec.DEPTH and cm.find(spec, mine)["width"] == 12.0
    assert fade(p["id"]) == whole and fade(q["id"]) != whole


@pytest.mark.parametrize("kind", ["sweep", "grow", None])
def test_the_halves_of_a_cross_section_fade_as_the_whole(ds, kind):
    spec, p, c = section(ds, kind); whole = fades(spec, ds, p["id"]); new = split(spec, ds, p["id"])
    assert fades(spec, ds, p["id"]) + fades(spec, ds, new) == whole


def test_the_halves_of_a_split_cross_section_share_its_cut_and_depth(ds):
    spec, p, c = section(ds); new = split(spec, ds, p["id"]); q = after(spec, p["id"])
    assert q["section"]["cut"] == c["id"] and c["only_in"] == [p["id"], new] and len(spec["cuts"]) == 1
    sec.set_depth(spec, q, 12.0); assert sec.depth_of(spec["shots"][1]) == sec.depth_of(q) == 12.0


def test_a_cross_section_whose_cut_is_on_in_the_whole_movie(ds):
    spec, p, c = section(ds); c.pop("only_in")
    edits.duplicate_part(spec, p["id"]); q = after(spec, p["id"])
    assert cm.on_in(spec, q) == [q["section"]["cut"]] and cm.on_in(spec, p) == [c["id"]]  # (its copy only, not both)


# ---- groups
@pytest.mark.parametrize("i", [0, 1, 2])
def test_a_duplicate_plays_at_the_speed_of_its_original(ds, i):
    spec = tr.default_spec(ds); P = [still(seconds=2.0) for _ in range(3)]; spec["shots"] = P; G.new_group(spec, P[0]["id"], P[2]["id"], 2.0)
    n = lambda pid: sum(f.get("part") == pid and f.get("phase") == "main" for f in frames(spec, ds))
    for pid in (P[i]["id"], None):
        pid = pid or after(spec, P[i]["id"])["id"]  # (then a copy of the copy)
        edits.duplicate_part(spec, pid); assert n(pid) == n(after(spec, pid)["id"]) == 30
    assert len(G.groups_of(spec)[0]["ids"]) == 5


def test_a_group_of_one_part(ds):
    spec = tr.default_spec(ds); P = [still(), still()]; spec["shots"] = list(P); G.new_group(spec, P[0]["id"], P[0]["id"], 2.0)
    edits.duplicate_part(spec, P[0]["id"]); q = after(spec, P[0]["id"])
    assert G.groups_of(spec)[0]["ids"] == [P[0]["id"], q["id"]] and G.speed_of(spec, P[1]["id"]) == 1.0


# ---- in the window
def _movie(app, win, parts, cuts=()):
    win.spec["shots"] = parts; win.spec["cuts"] = list(cuts); win.spec["annotations"] = []; win.editor.commit(); win.do_preview(); pump(app)


@pytest.mark.parametrize("where", ["movie", "part"])
def test_a_next_step_leaves_the_cut_where_the_part_left_it(window, where):
    from tomoreveal.gui_steps import next_step
    app, win, errs = window; ds = win.st.ds; p = still(seconds=2.0); c = cm.new_cut("box", ds.shape)
    p["cuts"] = {"move": {c["id"]: {"kind": "grow", "ease": "steady"}}}
    if where == "part":
        c["only_in"] = [p["id"]]
    _movie(app, win, [p], [c]); h = win.editor.history.pos
    sid = next_step(win, p["id"]); pump(app); step = win.parts_panel.part(sid)
    assert win.editor.history.pos == h + 1 and c["id"] in cm.on_in(win.spec, step) and not cm.moves_of(step)
    assert set(shares(win.spec, ds, sid, c["id"])) == {1.0}
    own = copy.deepcopy(win.spec); own["shots"][1]["cuts"] = {"move": {c["id"]: {"kind": "grow", "ease": "steady"}}}  # (a move of its own plays)
    main = [f for f in frames(own, ds) if f.get("part") == sid and f["phase"] == "main"]
    assert main[0]["cutq"][c["id"]][1] == 0.0 and main[-1]["cutq"][c["id"]][1] == 1.0
    win.editor.undo(); pump(app); assert len(win.spec["shots"]) == 1 and win.spec["cuts"][0].get("only_in") == ([p["id"]] if where == "part" else None)
    assert not errs, errs


@pytest.mark.parametrize("half", [False, True])
def test_a_next_step_after_a_cross_section(window, half):
    from tomoreveal.gui_steps import next_step
    app, win, errs = window; ds = win.st.ds; win.spec["cuts"] = []; p, c = sec.new_section(win.spec, ds.shape)
    p["cuts"] = {"move": {c["id"]: {"kind": "sweep", "ease": "steady"}}}; _movie(app, win, [p], [c])
    if half:
        split(win.spec, ds, p["id"]); win.editor.commit(); win.do_preview(); pump(app)
    sid = next_step(win, p["id"]); pump(app); fs = frames(win.spec, ds)
    last = [f for f in fs if f.get("part") == p["id"]][-1]; mine = [f for f in fs if f.get("part") == sid]
    on = cm.on_in(win.spec, win.parts_panel.part(sid)); assert len(on) == 1 and on != [c["id"]]
    assert drawn(win.spec, ds, mine[0]) == drawn(win.spec, ds, mine[-1]) == drawn(win.spec, ds, last)
    assert not errs, errs


def test_duplicate_and_one_per_object_in_the_window(window):
    app, win, errs = window; ds = win.st.ds; spec, p, c, a = part_only(ds, two_objects(ds)); p["lock"] = True
    win.spec["shots"], win.spec["cuts"], win.spec["annotations"] = spec["shots"], spec["cuts"], spec["annotations"]; win.editor.commit(); pump(app)
    win.say("")
    win.editor.duplicate(p["id"]); pump(app); q = after(win.spec, p["id"])["id"]
    assert len(arrows(win.spec, q)) == 1 and c["id"] in cm.on_in(win.spec, win.parts_panel.part(q)) and "locked" not in win.snack.label.text()
    h = win.editor.history.pos; win.editor.split_closeup(q); pump(app); new = [x["id"] for x in win.spec["shots"][2:4]]
    assert win.editor.history.pos == h + 1 and all(len(arrows(win.spec, i)) == 1 for i in new)
    assert win.spec["cuts"][0]["only_in"] == [p["id"], *new]
    win.editor.undo(); pump(app); assert win.spec["cuts"][0]["only_in"] == [p["id"], q]
    assert not errs, errs


def test_a_cut_of_a_locked_part_still_says_so(window):
    app, win, errs = window; ds = win.st.ds; c = cm.new_cut("box", ds.shape); a, b = still(), still(); a["lock"] = True
    _movie(app, win, [a, b], [c]); win.say(""); win.cuts_panel.sync()
    cm.cuts_of(win.spec)[0]["box"]["x"] = [5, 60]; win.editor.commit(); pump(app)
    assert "This also changes locked part 1" in win.snack.label.text()
    win.say(""); cm.cuts_of(win.spec)[0]["only_in"] = [b["id"]]; win.editor.commit(); pump(app)  # (switched off there)
    assert "This also changes locked part 1" in win.snack.label.text()
    win.say(""); cm.cuts_of(win.spec)[0]["box"]["x"] = [5, 50]; win.editor.commit(); pump(app); assert "locked" not in win.snack.label.text()
    assert not errs, errs


def test_a_duplicate_in_a_group_with_a_locked_part(window):
    app, win, errs = window; a, b = still(), still(); _movie(app, win, [a, b])
    G.new_group(win.spec, a["id"], b["id"], 2.0); assert win.editor.commit(); win.editor.set_lock(a["id"]); pump(app)
    assert G.speeds_of(win.spec)[a["id"]] == 2.0  # (locked first, the group is refused: W-13)
    win.say(""); win.editor.duplicate(b["id"]); pump(app)
    assert "locked" not in win.snack.label.text() and len(G.groups_of(win.spec)[0]["ids"]) == 3
    assert not errs, errs


def test_a_cut_added_to_a_part_with_a_list_of_its_own(window):
    from PySide6 import QtWidgets
    app, win, errs = window; ds = win.st.ds; m = cm.new_cut("box", ds.shape); _movie(app, win, [still(), still()], [m]); pid = win.spec["shots"][0]["id"]
    part = lambda: win.parts_panel.part(pid)
    def page():
        win.show_step(win.STEP_MOVIE); win.select_part(pid); pump(app); win.parts_panel.open(pid); pump(app); return win.inspector.pages["part"]["page"]
    box = lambda cid: next(b for b in page().findChildren(QtWidgets.QCheckBox) if b.property("cid") == cid)
    box(m["id"]).setChecked(False); pump(app)
    assert part()["cuts"] == {"on": []} and cm.on_in(win.spec, part()) == []  # (the only cut of the movie: really off)
    win.selected_part = pid; win.cuts_panel.add("box"); pump(app); c = win.spec["cuts"][-1]
    assert cm.on_in(win.spec, part()) == [c["id"]] and all(f["cuts"] == [c["id"]] for f in frames(win.spec, ds) if f.get("part") == pid)
    combo = [q for q in page().findChildren(QtWidgets.QComboBox) if q.findData("grow") >= 0 and q.findData("none") >= 0][-1]
    combo.setCurrentIndex(combo.findData("grow")); pump(app)
    assert cm.moves_of(part()) and cm.on_in(win.spec, part()) == [c["id"]]
    box(c["id"]).setChecked(False); pump(app); assert cm.on_in(win.spec, part()) == []
    box(c["id"]).setChecked(True); pump(app); assert cm.on_in(win.spec, part()) == [c["id"]]
    assert not errs, errs


def test_the_depth_of_a_half_whose_other_half_is_locked(window):
    app, win, errs = window; ds = win.st.ds; win.spec["cuts"] = []; p, c = sec.new_section(win.spec, ds.shape); _movie(app, win, [p], [c])
    new = split(win.spec, ds, p["id"]); win.parts_panel.part(new)["lock"] = True; win.editor.commit(); pump(app); win.say("")
    win.show_step(win.STEP_MOVIE); win.select_part(p["id"]); pump(app); win.parts_panel.open(p["id"]); pump(app)
    assert "locked" not in win.snack.label.text()  # (nothing said by opening it)
    row = win.parts_panel._section_depth; row.s.setValue(12); pump(app)
    assert win.spec["cuts"][0]["width"] == sec.DEPTH == row.s.value() and "Part 2 is locked" in win.snack.label.text()
    assert not errs, errs
