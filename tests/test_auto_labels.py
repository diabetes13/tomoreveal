"""25 Dec 2026: Labels step ▸ Label automatically (auto_labels.py, gui_auto_labels.py): arrows with the structures' names that
find their own place, as in the movies made for the user."""
import copy
import json

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an
from tomoreveal import auto_labels as al
from tomoreveal import models as M
from tomoreveal import objects as ob
from tomoreveal import storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def _label(st, spec, *pids):
    plan = sb.build_plan(spec, st.ds); got, left = al.label(st.ren, spec, plan, pids or [p["id"] for p in spec["shots"]])
    return got, left


def _drawn(st, spec, frame, size=(960, 540)):
    """{label's words: (tip, box of the words)} as the movie draws them"""
    st.ren.draw(frame, spec, size); r = st.ren.last_rects; out = {}
    for a in an.items(spec):
        if f"anntail:{a['id']}" in r and a["id"] in (frame.get("ann") or {}):
            t = r[f"anntip:{a['id']}"]["box"]; out[a["label"]["text"]] = (((t[0] + t[2]) / 2, (t[1] + t[3]) / 2), r[f"anntail:{a['id']}"]["box"])
    return out


def test_every_structure_gets_its_name_where_it_is_seen(studio):
    ds, ren = studio.ds, studio.ren; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=4); spec["shots"] = [p]
    got, left = _label(studio, spec); labels = got[p["id"]]; want = [n for _, _, n in al.names(spec, ds, p)][:al.MOST]
    assert sorted(a["label"]["text"] for a in labels) == sorted(want) and len(want) >= 2 and not left
    assert all(al.untouched(a) and a["show"]["parts"] == [p["id"]] for a in labels) and json.dumps(labels)
    spec["annotations"] = labels; f = [f for f in sb.build_plan(spec, ds).frames if f["part"] == p["id"]][-5]
    seen = _drawn(studio, spec, f); assert set(seen) == set(want)  # every tip is on something that is seen (behind: hide)
    ids = al.Seen(ren, spec, f, (960, 540)); boxes = []
    for a in labels:
        (x, y), b = seen[a["label"]["text"]]
        assert ids.ids[int(y), int(x)] == ds.id_of(a["anchor"]["structure"])  # on its own structure
        assert 0 <= b[0] and 0 <= b[1] and b[2] <= 960 and b[3] <= 540
        assert not any(al._over(b, q) for q in boxes); boxes.append(b)


def test_a_closeup_names_what_it_is_about_and_points_at_that_object(studio):
    ds = studio.ds; spec = tr.default_spec(ds); key = ds.key_of(2); p = sb.focus_shot({"items": [{"structure": key, "component": 2}]}, "x", motion="none", seconds=3)
    spec["shots"] = [p]; a, = _label(studio, spec)[0][p["id"]]
    assert a["anchor"]["structure"] == key and a["anchor"]["component"] == 2 and a["behind"] == "normal"
    lo, hi = ds.target_box({"class": key, "component": 2}, pad=False); assert np.all(np.array(a["anchor"]["xyz"]) >= lo - 2) and np.all(np.array(a["anchor"]["xyz"]) <= hi + 2)


def test_labels_change_while_the_view_turns_and_come_last_in_a_reveal(studio):
    ds = studio.ds; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="spin", angle=360, seconds=10); q = sb.new_part("reveal", seconds=4)
    s = sb.new_part("slide_up", seconds=2); spec["shots"] = [s, q, p]; got, _ = _label(studio, spec)
    assert s["id"] not in got  # (the slices alone: nothing to name)
    sets = sorted({a["show"]["end"] or 99 for a in got[p["id"]]}); assert 3 <= len(sets) <= 6
    assert all(sum((a["show"]["end"] or 99) == e for a in got[p["id"]]) <= al.FEWER for e in sets)
    assert all(a["show"]["start"] > 2.0 for a in got[q["id"]])
    fr = studio.ren._framer(spec, (960, 540)); plan = sb.build_plan(spec, ds)
    assert al.windows(fr, al.moments(plan, q["id"])) == [(0, len(al.moments(plan, q["id"])) - 1)]
    rock = sb.new_part("overview", motion="rock", angle=25, seconds=5); spec["shots"] = [rock]; plan = sb.build_plan(spec, ds)
    assert len(al.windows(fr, al.moments(plan, rock["id"]))) == 1  # a gentle rock keeps its labels


def test_hidden_locked_and_hand_made_ones_are_respected(studio):
    ds = studio.ds; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=3); spec["shots"] = [p]
    keys = [k for _, k, _ in al.names(spec, ds, p)]; p["each"] = {keys[0]: "hide"}
    mine = an.new_arrow([10, 10, 10], keys[1], None, "my own words", parts=[p["id"]]); spec["annotations"] = [mine]
    names = {a["anchor"]["structure"] for a in _label(studio, spec)[0][p["id"]]}; assert keys[0] not in names and keys[1] not in names
    mine["visible"] = False; assert keys[1] not in {a["anchor"]["structure"] for a in _label(studio, spec)[0][p["id"]]}  # (switched off: not wanted)
    spec["annotations"] = []; a = _label(studio, spec)[0][p["id"]][0]; assert al.untouched(a) and al.untouched(json.loads(json.dumps(a)))
    b = copy.deepcopy(a); b["label"]["text"] = "changed"; assert not al.untouched(b)
    c = copy.deepcopy(a); c["anchor"]["xyz"] = [1, 2, 3]; assert al.untouched(c)  # (a flip or a smaller volume moves the tips)


def test_a_lifted_object_is_pointed_at_where_it_is(studio):
    ds = studio.ds; spec = tr.default_spec(ds); key = ds.key_of(2); p = sb.focus_shot({"items": [{"structure": key, "component": 1}]}, "x", motion="none", seconds=4)
    p["object_move"] = ob.new_move([(key, 1)], kind="lift"); spec["shots"] = [p]; a, = _label(studio, spec)[0][p["id"]]
    lo, hi = ds.target_box({"class": key, "component": 1}, pad=False); x = np.array(a["anchor"]["xyz"])
    assert np.all(x >= lo - 2) and np.all(x <= hi + 2)  # pinned to where the object stands at rest: it rises with it


def test_the_chains_of_a_model_are_named(studio_with_model):
    st, m = studio_with_model; m["look"].update(colour="chain", chain_names={"A": "Head"}); st.set_models([m], st.ds.vox, log=lambda *a: None)
    st.ensure_renderer(); ds = st.ds; key = M.key_of(m); spec = tr.default_spec(ds); spec["models"] = [m]
    p = sb.focus_shot({"items": [{"structure": key, "component": None}]}, "M", motion="none", seconds=3); spec["shots"] = [p]
    a = _label(st, spec)[0][p["id"]]; assert {x["label"]["text"] for x in a} == {"Head", "chain B"}
    mf = M.read(m["path"]); pts = M.to_grid(mf.atoms, mf, m["place"], ds.vox)
    for x in a:  # each on its own chain
        i = int(np.argmin(np.linalg.norm(pts - x["anchor"]["xyz"], axis=1))); assert mf.chains[mf.chain[i]] == {"Head": "A", "chain B": "B"}[x["label"]["text"]]
    m["look"]["colour"] = "one"; st.set_models([m], ds.vox, log=lambda *a: None); st.ensure_renderer()
    a, = _label(st, spec)[0][p["id"]]; assert a["label"]["text"] == m["name"]


def test_place_keeps_words_in_the_picture_and_apart():
    size = (960, 540); busy = np.zeros((540, 960), bool); busy[:, :600] = True; w = al.words_size("Outer membrane", 540)
    ang, L, boxes, _ = al.place([(0.6, 0.5)], w, busy, [], [], size); assert boxes[0][0] >= 0.6  # on the empty side
    placed = []
    for y in np.linspace(0.3, 0.7, 6):
        got = al.place([(0.6, y)], w, busy, [], placed, size); assert got is not None and not any(al._over(got[2][0], q[0][0]) for q in placed)
        placed.append((got[2], [(0.6, y)], got[3]))
    assert al.place([(0.5, 0.5)], w, busy, [(0, 0, 1, 1)], [], size) is None  # no room at all


def test_words_stay_off_the_caption_all_the_way_through_a_rock(studio):
    ds = studio.ds; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="rock", angle=30, seconds=4, caption="A caption that is quite long, right across")
    p["view"] = dict(tilt=35.0, az=0.0, zoom=1.7); spec["shots"] = [p]; got, _ = _label(studio, spec); spec["annotations"] = got[p["id"]]; assert got[p["id"]]
    fs = [f for f in sb.build_plan(spec, ds).frames if f["part"] == p["id"] and f["phase"] == "main"]
    for f in fs[len(fs) // 3::9]:
        words = _drawn(studio, spec, f); c = studio.ren.last_rects["caption"]["box"]
        assert not any(al._over(b, c) for _, b in words.values()), words


def test_the_button(window):
    app, win, errs = window; b = win.ann_panel.auto_btn; win.show_step(win.STEP_LABELS); pump(app)
    pid = next(p["id"] for p in win.spec["shots"] if al.can_label(win.spec, win.st.ds, p)); win.select_part(pid); pump(app)
    b.menu().aboutToShow.emit(); assert b.acts["part"].isEnabled() and b.acts["all"].isEnabled() and not b.acts["clear_all"].isEnabled()
    h = win.editor.history.pos; b.acts["part"].trigger(); pump(app); first = al.of_part(win.spec, pid)
    f = win.timeline.canvas.plan.frames[win.frame]; assert f["part"] == pid and {a["id"] for a in first if a["show"]["end"] is None} & set(f.get("ann") or {})
    assert first and win.editor.history.pos == h + 1 and al.of_part(win.spec, None) == first and "label" in win.msg_lbl.text()
    a = an.find(win.spec, first[0]["id"]); a["label"]["text"] = "Mine"; win.editor.commit(); pump(app)  # one changed by hand
    b.acts["all"].trigger(); pump(app)
    assert an.find(win.spec, a["id"])["label"]["text"] == "Mine"  # it stays, and its structure gets no second one there
    here = [x for x in an.items(win.spec) if an.shown_in(x, pid)]; assert len({x["anchor"]["structure"] for x in here}) == len(here) or len(here) > al.MOST
    assert not {x["id"] for x in first[1:]} & {x["id"] for x in an.items(win.spec)}  # the others were made anew, not doubled
    assert len({x["show"]["parts"][0] for x in al.of_part(win.spec, None)}) > 1
    n = len(an.items(win.spec)); win.editor.undo(); pump(app); assert len(an.items(win.spec)) == len(first); win.editor.redo(); pump(app); assert len(an.items(win.spec)) == n
    b.menu().aboutToShow.emit(); assert b.acts["clear_all"].isEnabled(); b.acts["clear_all"].trigger(); pump(app)
    assert [x["id"] for x in an.items(win.spec)] == [a["id"]]
    from tomoreveal import gui_search
    assert any("label" in x.title.lower() and "automatic" in x.title.lower() for x in gui_search.results(win, "label automatically"))
    win.spec["shots"][[p["id"] for p in win.spec["shots"]].index(pid)]["lock"] = True
    b.menu().aboutToShow.emit(); assert not b.acts["part"].isEnabled() and "locked" in b.acts["part"].toolTip()
    assert not errs, errs
