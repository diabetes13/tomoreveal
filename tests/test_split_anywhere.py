"""PLAN-3.7 Phase 7 (R18): split slides, holds, overviews and close-ups anywhere; the pieces play exactly as the whole
part did (docs/dev/split.md); join them again; split an arrow's bar."""
import copy
import json

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, edits, look, project as pj
from tomoreveal import objects as ob, storyboard as sb


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def cases(ds):
    key = ds.key_of(next(iter(ds.meshes)))
    focus = lambda **kw: dict(sb.focus_shot({"class": key}, "c"), **kw)
    return {
        "slide": None, "hold": sb.new_part("hold", seconds=3),
        "still": sb.new_part("overview", seconds=3), "spin": sb.new_part("overview", motion="spin", seconds=4),
        "rock": sb.new_part("overview", motion="rock", seconds=4), "x spin": sb.new_part("overview", motion="spin", spin_axis="x", seconds=4),
        "orbit": focus(), "close-up rock": focus(motion="rock"), "wiggle": focus(motion="wiggle"),
        "push": focus(push=dict(on=True, start=1.0, end=1.6)),
        # Phase 9: camera moves around any axis
        "turn y": sb.new_part("overview", move=dict(kind="turn", axis="y"), angle=90, seconds=4),
        "turn z": sb.new_part("overview", move=dict(kind="turn", axis="z"), angle=90, seconds=4, steady_zoom=True),
        "wobble": sb.new_part("overview", move=dict(kind="wobble", axis="z", cycles=2), angle=10, seconds=4),
        "bank": sb.new_part("overview", move=dict(kind="bank"), angle=15, seconds=4),
        "close-up spin x": focus(move=dict(kind="spin", axis="x"), push=dict(on=True, start=1.0, end=1.3)),
        "close-up turn z": focus(move=dict(kind="turn", axis="z"), angle=90, ease_start="gentle"),
        "close-up wobble": focus(move=dict(kind="wobble", axis="view"), angle=10),
        # review 2026-12-09: object moves, peel and a whole-part tomogram fade played twice as fast in the first piece
        "object turn": dict(sb.new_part("overview", seconds=4), object_move=dict(ob.new_move([(key, None)], kind="turn"), angle=90.0)),
        "object turn in a hold": dict(sb.new_part("hold", seconds=3), object_move=dict(ob.new_move([(key, None)], kind="turn"), angle=90.0)),
        "peel": dict(sb.new_part("overview", seconds=4), each={key: "hide"}, peel=True),
        "tomogram fade": dict(sb.new_part("overview", seconds=4), tomogram=dict(mode="hidden", opacity=0.0, fade=0.5, whole=True)),
    }


def movie(ds, extra):
    spec = tr.default_spec(ds); spec["shots"] = sb.default_parts(rock=False) + ([extra] if extra else [])
    look.apply_look(spec, "soft")  # (a depth fade: its range must not jump at the join)
    pid = spec["shots"][-1]["id"] if extra else spec["shots"][1]["id"]  # (the slide: the reveal)
    return spec, pid


def _r(x):
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_r(v) for v in (x.tolist() if isinstance(x, np.ndarray) else x)]
    if isinstance(x, (float, np.floating)):
        return round(float(x), 9) + 0.0  # (the last bits: an overlap's frame positions are worked out a little differently)
    return x


def keys(plan):
    out = []
    for f in plan.frames:  # what each frame shows (not which part it belongs to, nor the part's own clock)
        g = {k: v for k, v in f.items() if k not in ("part", "shot", "tp", "rng", "transition")}
        out.append(json.dumps(_r(g), sort_keys=True))
    return out


def split_at(spec, ds, pid, frac):
    plan = sb.build_plan(copy.deepcopy(spec), ds); a, n = sb.main_range(plan, pid)
    edits.split_part(spec, ds, pid, a + max(1, int(n * frac)))
    return spec


@pytest.mark.parametrize("kind", ["slide", "hold", "still", "spin", "rock", "x spin", "orbit", "close-up rock", "wiggle", "push",
                                  "turn y", "turn z", "wobble", "bank", "close-up spin x", "close-up turn z", "close-up wobble",
                                  "object turn", "object turn in a hold", "peel", "tomogram fade"])
def test_the_pieces_play_exactly_as_the_whole_part(ds, kind):
    spec, pid = movie(ds, cases(ds)[kind])
    before = keys(sb.build_plan(copy.deepcopy(spec), ds))
    split_at(spec, ds, pid, 1 / 3)
    assert len(spec["shots"]) == (5 if kind != "slide" else 4)
    after = keys(sb.build_plan(copy.deepcopy(spec), ds))
    assert after == before
    q = spec["shots"][[p["id"] for p in spec["shots"]].index(pid) + 1]
    split_at(spec, ds, q["id"], 0.5)  # the second piece split again
    assert keys(sb.build_plan(copy.deepcopy(spec), ds)) == before
    assert edits.can_join(spec, pid) and edits.can_join(spec, q["id"])


def test_two_sample_frames_per_piece_draw_the_same(studio):
    ds = studio.ds; spec, pid = movie(ds, cases(ds)["spin"]); ren = studio.ren
    p0 = sb.build_plan(copy.deepcopy(spec), ds); split_at(spec, ds, pid, 0.4); p1 = sb.build_plan(copy.deepcopy(spec), ds)
    pieces = [pid, spec["shots"][-1]["id"]]
    for q in pieces:
        a, n = sb.main_range(p1, q)
        for i in (a + 1, a + n - 2):
            x = ren.draw(p0.frames[i], spec, (240, 135)); y = ren.draw(p1.frames[i], spec, (240, 135))
            assert np.abs(x.astype(int) - y.astype(int)).mean() < 0.5, (q, i)


def test_split_twice_and_join_gives_the_original(ds):
    key = ds.key_of(next(iter(ds.meshes)))
    spec, pid = movie(ds, sb.focus_shot({"class": key}, "c"))
    spec["annotations"] = [an.new_arrow([10, 20, 5], parts=[pid])]
    orig = copy.deepcopy(spec)
    split_at(spec, ds, pid, 0.3); b = spec["shots"][-1]["id"]; split_at(spec, ds, b, 0.5)
    assert len(spec["shots"]) == 6 and len(spec["annotations"]) >= 2
    edits.join_parts(spec, b); edits.join_parts(spec, pid)
    p, o = spec["shots"][-1], orig["shots"][-1]
    assert p["seconds"] == pytest.approx(o["seconds"]) and {k: v for k, v in p.items() if k != "seconds"} == {k: v for k, v in o.items() if k != "seconds"}
    assert len(spec["annotations"]) == 1 and spec["annotations"][0]["show"] == orig["annotations"][0]["show"]
    assert keys(sb.build_plan(copy.deepcopy(spec), ds)) == keys(sb.build_plan(copy.deepcopy(orig), ds))
    with pytest.raises(tr.UserError):
        edits.join_parts(spec, pid)  # nothing to join with any more


def test_cards_and_paths_are_not_split_and_a_split_project_requires_span(ds):
    spec = tr.default_spec(ds); spec["shots"] = [sb.new_part("title_card"), sb.new_part("overview", motion="spin")]
    plan = sb.build_plan(copy.deepcopy(spec), ds); a, n = sb.main_range(plan, spec["shots"][0]["id"])
    with pytest.raises(tr.UserError, match="can't be split yet"):
        edits.split_part(spec, ds, spec["shots"][0]["id"], a + n // 2)
    assert "span" not in pj.requires_of(spec)
    split_at(spec, ds, spec["shots"][1]["id"], 0.5)
    assert "span" in pj.requires_of(spec)
    dup = copy.deepcopy(spec); edits.duplicate_part(dup, dup["shots"][2]["id"])
    assert "split_from" not in dup["shots"][3] and not edits.can_join(dup, dup["shots"][2]["id"])


def test_an_arrow_bar_splits_at_a_time():
    spec = {"shots": [sb.new_part("hold", seconds=4)]}; a = an.new_arrow([1, 2, 3]); spec["annotations"] = [a]
    new = edits.split_annotation(spec, a["id"], 1.5)
    b = an.find(spec, new)
    assert a["show"]["end"] == 1.5 and b["show"]["start"] == 1.5 and b["show"]["end"] is None and b["anchor"] == a["anchor"]
    with pytest.raises(tr.UserError):
        edits.split_annotation(spec, a["id"], 3.0)  # after its end


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def to_frame(app, win, f):
    win.timeline.set_frame(f); win.frame = f; win.editor.refresh_buttons(); pump(app)


def fresh_plan(app, win):
    win.prev_timer.stop(); win.do_preview(); pump(app)
    return win.timeline.canvas.plan


def test_split_a_spin_in_the_window_undo_and_join(window):
    app, win, errors = window
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    win.parts_panel.set(ov["id"], "motion", "spin"); win.editor.record(); pump(app)
    plan = fresh_plan(app, win); before = keys(plan); n_parts = len(win.spec["shots"])
    a, n = sb.main_range(plan, ov["id"]); to_frame(app, win, a + n // 2)
    assert win.editor.can_split()
    win.editor.split(); pump(app)
    assert len(win.spec["shots"]) == n_parts + 1 and keys(fresh_plan(app, win)) == before
    second = win.spec["shots"][[p["id"] for p in win.spec["shots"]].index(ov["id"]) + 1]
    # a motion setting of a piece asks first: Change both halves
    import tomoreveal.gui_movie as gm
    asked = []; gm.ask_split_change = lambda w, p: asked.append(p["id"]) or "both"
    win.parts_panel.set(second["id"], "angle", 40.0); win.editor.record_pending(); pump(app)
    assert asked and second["angle"] == 40.0 and next(p for p in win.spec["shots"] if p["id"] == ov["id"])["angle"] == 40.0
    win.parts_panel.set(second["id"], "angle", 41.0); win.parts_panel.set(second["id"], "angle", 42.0)  # slider steps
    assert len(asked) == 1 and second["angle"] == 42.0  # asked once, not at every step
    win.editor.record_pending(); pump(app)
    gm.ask_split_change = lambda w, p: "own"
    win.parts_panel.set(second["id"], "motion", "rock"); win.editor.record_pending(); pump(app)
    assert "span" not in second and "split_from" not in second and second["motion"] == "rock"
    gm.ask_split_change = lambda w, p: "both"
    win.editor.undo(); win.editor.undo(); pump(app)
    second = win.spec["shots"][[p["id"] for p in win.spec["shots"]].index(ov["id"]) + 1]
    assert edits.can_join(win.spec, ov["id"])
    win.editor.join(ov["id"]); pump(app)
    assert len(win.spec["shots"]) == n_parts and "span" not in next(p for p in win.spec["shots"] if p["id"] == ov["id"])
    win.editor.undo(); pump(app); assert len(win.spec["shots"]) == n_parts + 1
    while len(win.spec["shots"]) != n_parts:
        win.editor.undo(); pump(app)
    assert keys(fresh_plan(app, win)) == before  # undo restores the original
    assert not errors, errors


def test_the_playhead_leaves_a_camera_flight_before_splitting(window):
    app, win, errors = window
    key = win.st.ds.key_of(next(iter(win.st.ds.meshes)))
    win.add_focus({"class": key}, "close"); pump(app); plan = fresh_plan(app, win)  # (a close-up is flown into)
    sg = next(g for g in plan.segments if g["phase"] == "transition" and g.get("transition") and g["count"] > 4)
    to_frame(app, win, sg["start"] + 1); n_parts = len(win.spec["shots"])
    assert win.editor.can_split()
    win.editor.split(); pump(app)
    assert len(win.spec["shots"]) == n_parts and win.timeline.frame in (sg["start"] - 1, sg["start"] + sg["count"])
    assert "can't be split during a camera flight" in win.snack.label.text()
    assert not errors, errors
