"""2026-12-23: the bugs found in the review of steps, part groups, models per part and Continue in ChimeraX."""
import copy
from types import SimpleNamespace as NS

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, camera, chimerax as CX, cuts as cm, edits, groups as G, model_detail as D
from tomoreveal import model_steps as ms, models as M, parts, project as pj, storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def _fr(ds):
    return sb.Framer(ds.shape, 16 / 9, 30.0, False)


def _plan(spec, ds):
    return sb.build_plan(copy.deepcopy(spec), ds)


def _of(plan, pid, phase="main"):
    return [f for f in plan.frames if f.get("part") == pid and (phase is None or f["phase"] == phase)]


def _cam(ds, f):
    a = camera.pose_camera(_fr(ds), f["pose"]); return np.r_[a[0], a[1], a[2]]


def _still(seconds=1.0, typ="overview"):
    return sb.new_part(typ, seconds=seconds, **({"motion": "none"} if typ == "overview" else {}))


# ---- groups of parts
@pytest.mark.parametrize("typ,speed", [("overview", 2.0), ("hold", 2.0), ("overview", 0.25), ("overview", 1.5)])
def test_a_grouped_part_splits_where_the_playhead_is(ds, typ, speed):
    spec = tr.default_spec(ds); a, b = sb.new_part(typ, seconds=4.0), _still(typ="hold")
    if typ == "overview":
        a["motion"] = "spin"
    spec["shots"] = [a, b]; G.new_group(spec, a["id"], a["id"], speed)
    plan = _plan(spec, ds); start, n = sb.main_range(plan, a["id"]); old = copy.deepcopy(spec)
    edits.split_part(spec, ds, a["id"], start + n // 2); G.tidy(spec, old)
    q = spec["shots"][1]
    assert a["id"] == spec["shots"][0]["id"] and spec["shots"][0]["seconds"] == pytest.approx(2.0, abs=0.05)
    assert G.groups_of(spec)[0]["ids"] == [a["id"], q["id"]]  # (the last part of a group: both pieces stay in it)
    after = _plan(spec, ds)
    assert len(_of(after, a["id"])) == pytest.approx(n // 2, abs=1) and len(after.frames) == pytest.approx(len(plan.frames), abs=1)


@pytest.mark.parametrize("speed", [0.25, 0.5, 1.5, 3.0])
def test_a_split_part_in_a_group_turns_evenly_across_the_join(ds, speed):
    spec = tr.default_spec(ds); a = sb.new_part("overview", motion="spin", seconds=4.0); a["ease_start"] = a["ease_end"] = "sudden"
    spec["shots"] = [a]; edits.split_part(spec, ds, a["id"], len(_plan(spec, ds).frames) // 3)
    G.new_group(spec, spec["shots"][0]["id"], spec["shots"][1]["id"], speed)
    x = [_cam(ds, f)[:3] for f in _plan(spec, ds).frames if f["phase"] == "main"]
    step = [float(np.linalg.norm(p - q)) for p, q in zip(x, x[1:])]
    assert max(step) < 1.3 * np.median(step)


def test_splitting_a_grouped_close_up_per_object_keeps_the_group(ds):
    spec = tr.default_spec(ds); a, b, c = (_still(typ="hold") for _ in range(3)); spec["shots"] = [a, b, c]
    G.new_group(spec, b["id"], b["id"], 2.0)
    G.replaced(spec, b["id"], ["x1", "x2"]); spec["shots"] = [a, dict(b, id="x1"), dict(b, id="x2"), c]
    assert G.groups_of(spec)[0]["ids"] == ["x1", "x2"]


def test_text_keeps_its_time_in_a_faster_group(ds):
    spec = tr.default_spec(ds); a = _still(6.0); spec["shots"] = [a]
    t = an.new_text("hi"); t["show"].update(parts="all", start=4.0, end=None); spec["annotations"] = [t]
    n = lambda: sum(1 for f in _plan(spec, ds).frames if f.get("ann"))  # noqa: E731
    n0 = n(); assert n0 > 50
    g = G.new_group(spec, a["id"], a["id"], 2.0); assert n() == pytest.approx(n0 / 2, abs=2)
    G.set_speed(spec, g["id"], 0.5); assert n() == pytest.approx(n0 * 2, abs=3)


@pytest.mark.parametrize("who,to,want", [(0, 4, [1]), (1, 4, [0]), (2, 0, [0, 1]), (3, 1, [0, 3, 1])])
def test_moving_a_part_leaves_the_others_groups_alone(ds, who, to, want):
    ps = [_still(typ="hold") for _ in range(5)]; ids = [p["id"] for p in ps]; spec = tr.default_spec(ds); spec["shots"] = ps
    G.new_group(spec, ids[0], ids[1], 2.0); old = copy.deepcopy(spec)
    edits.move_part(spec, ids[who], to); G.tidy(spec, old)
    assert [ids.index(i) for i in G.groups_of(spec)[0]["ids"]] == want


def test_a_part_moved_inside_its_group_stays_in_it(ds):
    ps = [_still(typ="hold") for _ in range(4)]; ids = [p["id"] for p in ps]; spec = tr.default_spec(ds); spec["shots"] = ps
    G.new_group(spec, ids[0], ids[2], 2.0)
    edits.move_part(spec, ids[0], 2); assert [ids.index(i) for i in G.groups_of(spec)[0]["ids"]] == [1, 2, 0]
    edits.move_part(spec, ids[2], 3); assert [ids.index(i) for i in G.groups_of(spec)[0]["ids"]] == [1, 0]


# ---- steps
def _step_after(ds, spec, base, **kw):
    f = [f for f in _plan(spec, ds).frames if f.get("part") == base["id"]][-1]
    s = parts.new_step(parts.carried(spec["shots"], base), parts.camera_json(_fr(ds), f["pose"])); s.update(kw)
    spec["shots"].append(s)
    return s


@pytest.mark.parametrize("kind", ["turn", "rock", "spin"])
def test_a_split_step_plays_as_before(ds, kind):
    spec = tr.default_spec(ds); a = _still(2.0); spec["shots"] = [a]
    s = _step_after(ds, spec, a, move={"kind": kind, "axis": "screen"}, angle=90.0, seconds=4.0)
    before = _plan(spec, ds); start, n = sb.main_range(before, s["id"])
    edits.split_part(spec, ds, s["id"], start + n // 2); after = _plan(spec, ds)
    assert len(after.frames) == len(before.frames)
    d = [np.abs(_cam(ds, f) - _cam(ds, g)).max() for f, g in zip(before.frames, after.frames)]
    assert max(d) < 1e-3
    edits.join_parts(spec, s["id"]); assert len(_plan(spec, ds).frames) == len(before.frames)


def test_a_part_put_between_the_halves_of_a_turning_step_is_flown_out_of(ds):
    spec = tr.default_spec(ds); a = _still(2.0); spec["shots"] = [a]
    s = _step_after(ds, spec, a, move={"kind": "turn", "axis": "screen"}, angle=90.0, seconds=4.0)
    start, n = sb.main_range(_plan(spec, ds), s["id"]); edits.split_part(spec, ds, s["id"], start + n // 2)
    q = spec["shots"][2]; spec["shots"].insert(2, _still(1.0)); plan = _plan(spec, ds)
    assert _of(plan, q["id"], "transition")
    x = [_cam(ds, f)[:3] for f in _of(plan, q["id"], None)]
    step = [float(np.linalg.norm(u - v)) for u, v in zip(x, x[1:])]
    assert max(step) < 0.1 * np.linalg.norm(x[0] - spec_mid(ds))  # (no jump anywhere)


def spec_mid(ds):
    return (np.array(ds.shape[::-1]) - 1) / 2.0


def _with_model(studio_with_model, **over):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m)
    spec = tr.default_spec(ds); spec["models"] = [copy.deepcopy(m)]; a = _still(); spec["shots"] = [a]
    home = ms.movie_place(spec, key, ds.shape)
    return st, ds, m, key, spec, a, dict(home, centre=[home["centre"][0] + 20, *home["centre"][1:]])


def test_the_step_after_a_plain_hold_keeps_the_model_where_it_is(studio_with_model):
    st, ds, m, key, spec, a, there = _with_model(studio_with_model)
    s1 = _step_after(ds, spec, a, model_place={key: there}, look={"models": {key: "cartoon"}, "model_colours": {key: {"colour": "rainbow"}}})
    h = _still(typ="hold"); spec["shots"].append(h); s2 = _step_after(ds, spec, h)
    assert s2["model_place"] == s1["model_place"] and s2["look"] == s1["look"] and "model_place" not in h and "look" not in h
    p = _plan(spec, ds)
    assert all(np.allclose(f["mpl"][key], _of(p, s1["id"])[-1]["mpl"][key]) for f in _of(p, s2["id"], None))
    own = parts.carried(spec["shots"], dict(h, view={"tilt": 10.0}))  # (a Hold with a view of its own carries nothing on)
    assert "model_place" not in own


def test_a_model_that_follows_goes_with_its_leader_in_a_step(studio_with_model):
    st, ds, m, key, spec, a, there = _with_model(studio_with_model)
    f2 = dict(copy.deepcopy(m), id="foll", follow=m["id"], place=None); spec["models"].append(f2)
    s = _step_after(ds, spec, a, model_place={key: there})
    f = _of(_plan(spec, ds), s["id"])[-1]
    assert np.allclose(f["mpl"][key], f["mpl"][M.key_of(f2)])


@pytest.mark.parametrize("change,first", [(0, 20.0), (1.5, 0.0), (5.0, 0.0)])
def test_the_model_moves_over_change_takes_and_always_arrives(studio_with_model, change, first):
    st, ds, m, key, spec, a, there = _with_model(studio_with_model)
    s = _step_after(ds, spec, a, step={"change": change}, model_place={key: there})
    x = [f.get("mpl", {}).get(key, np.eye(4).tolist())[0][3] for f in _of(_plan(spec, ds), s["id"], None)]
    assert x[0] == pytest.approx(first, abs=0.5) and x[-1] == pytest.approx(20.0, abs=1e-3)
    plan = _plan(spec, ds); start, n = sb.main_range(plan, s["id"]); edits.split_part(spec, ds, s["id"], start + n // 3)
    ids = [p["id"] for p in spec["shots"][1:3]]  # (split in the middle of the change: it goes on)
    y = [f.get("mpl", {}).get(key, np.eye(4).tolist())[0][3] for f in _plan(spec, ds).frames if f.get("part") in ids]
    assert len(x) == len(y) and np.allclose(x, y, atol=1e-3)


def test_a_chains_own_look_changes_at_once_with_no_change_time():
    from tomoreveal.chain_moves import chain_frames
    a = dict(id="a", type="overview"); b = dict(id="b", type="hold", step={"change": 0}, chain_look={"model:x#1": {"A": {"opacity": 0.5}}})
    fs = [dict(part=p, phase="main") for p in "a" * 5 + "b" * 5]
    chain_frames({"shots": [a, b]}, fs, 10)
    assert fs[5]["mfx"]["model:x#1"]["A"] == ["fade", 0.5]
    b["step"]["change"] = 9; fs = [dict(part=p, phase="main") for p in "a" * 5 + "b" * 5]; chain_frames({"shots": [a, b]}, fs, 10)
    assert "mfx" not in fs[5] and fs[-1]["mfx"]["model:x#1"]["A"] == ["fade", 0.5]


# ---- Continue in ChimeraX
def test_chimerax_gets_only_the_models_that_show(studio_with_model, tmp_path):
    st, ds, m, key, spec, a, there = _with_model(studio_with_model)
    def text(name):
        f = _plan(spec, ds).frames[-1]
        return open(CX.write(str(tmp_path / name), spec, ds, f, camera.pose_camera(_fr(ds), f["pose"]), (1280, 720), []),
                    encoding="utf-8").read()
    assert m["path"] in text("a")
    a["each"] = {key: "hide"}; assert m["path"] not in text("b")
    a.pop("each"); spec["classes"].setdefault(key, {})["show"] = False; assert m["path"] not in text("c")


def test_chimerax_gets_what_a_close_up_shows(studio):
    from tomoreveal.gui_chimerax import drawn, structures_in
    ds = studio.ds; studio.ensure_renderer()

    def shown(spec, f):
        win = NS(spec=spec, spec_for=lambda: spec, st=studio); fr = _of(_plan(spec, ds), f["id"])[-1]
        drawn(win, fr); return structures_in(win, fr)
    spec = tr.default_spec(ds); k = next(k for k, c in ds.classes.items() if c["name"] == "membrane"); key = ds.classes[k]["key"]
    f = sb.new_part("focus", target={"items": [{"structure": key, "component": 1}]}, others={"colour": "hide"}, seconds=2.0)
    spec["shots"] = [f]; got = shown(spec, f)
    assert [g[0] for g in got] == ["membrane"] and got[0][3].n_cells == ds.comp_mesh(k, 1).n_cells
    f["others"] = {"colour": "keep", "opacity": 0.5}
    got = shown(spec, f)
    assert len(got) > 1 and all(g[2] <= 0.51 for g in got if g[0] != "membrane")  # (as see-through as in the picture)


# ---- a long model's fine surface
def test_fine_pieces_also_with_a_chain_drawn_its_own_way(tmp_path):
    mf = M.read(write_pdb(str(tmp_path / "long.pdb"), chains=3, n=400)); look = {"resolution": 2.0}
    how = ("tiles", 2.0, tuple(sorted(D._bins(mf, 2.0))[:4])); own = dict(look, chain_draw={mf.chains[0]: "hidden"})
    only = lambda x: int(np.isin(np.asarray(x.point_data["chain"]), [1, 2]).sum())  # noqa: E731
    fine, far = only(D.close_mesh(mf, how, look)), only(D.close_mesh(mf, "same", look))
    got = D.close_mesh(mf, how, own)
    assert fine > 1.2 * far and only(got) == pytest.approx(fine, rel=0.05) and not np.any(np.asarray(got.point_data["chain"]) == 0)


# ---- moving cuts
@pytest.mark.parametrize("shape,kind", [("box", "close"), ("plane", "sweep")])
def test_a_moving_cut_never_jumps_when_the_slice_goes(ds, shape, kind):
    a = sb.new_part("slide"); b = _still(5.0); b["tomogram"] = parts.tomogram_setting("hidden")
    spec = tr.default_spec(ds); spec["shots"] = [a, b]; c = cm.new_cut(shape, ds.shape); spec["cuts"] = [c]
    if shape == "plane":
        c["plane"]["point"] = [ds.shape[2] * 0.6, ds.shape[1] / 2, ds.shape[0] / 2]
    b["cuts"] = {"on": [c["id"]], "move": {c["id"]: {"kind": kind}}}
    x = []
    for f in _of(_plan(spec, ds), b["id"]):
        g = next(g for g in cm.active(spec, f, ds.shape, cm.reach_of(spec, ds, f)) if g["id"] == c["id"])
        x.append(g["box"]["x"][0] if shape == "box" else g["plane"]["point"][0])
    step = np.abs(np.diff(x)); own = c["box"]["x"][0] if shape == "box" and c["box"].get("x") else x[-1]
    assert step.max() < 2.5 and x[-1] == pytest.approx(own, abs=0.01)


# ---- shadows
def test_a_peeling_structure_counts_as_going():
    from tomoreveal.look import presence
    s = dict(e=0.0, others="grey", target=None, om=dict(items=[["a", None], ["b", 3]], fade=0.75))
    assert presence(s, "a") == pytest.approx(0.25) and presence(s, "b") == 1.0 and presence(s, "c") == 1.0


def test_the_shadow_fades_out_with_a_structure_that_peels_away(studio):
    from tomoreveal import look as lk, objects as ob
    st = studio; ds = st.ds; spec = tr.default_spec(ds); lk.apply_look(spec, "soft")
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "membrane")
    p = _still(4.0); p["object_move"] = dict(ob.new_move([(key, None)], kind="fade"), back=False); spec["shots"] = [p]
    ims = [st.ren.draw(f, spec, (480, 270)).astype(int) for f in _of(_plan(spec, ds), p["id"])[-14:]]
    d = [float(np.abs(b - a).mean()) for a, b in zip(ims, ims[1:])]
    assert max(d) < 0.3  # (it was 1.7 in the last frames)


# ---- the window
pytest.importorskip("PySide6.QtCore")
from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)
from test_model_box_and_colour_parts import _wait  # noqa: E402
from test_model_box_drag_and_zoom import _model_window  # noqa: E402


def _goto(win, app, pid):
    win.select_part(pid); pump(app)
    fs = [i for i, f in enumerate(win.editor.plan.frames) if f.get("part") == pid and f["phase"] == "main"]
    i = fs[len(fs) // 2]; win.timeline.set_frame(i); win.frame = i; win.req = {"frame": i}; win.do_preview(); pump(app)


def test_the_view_cube_leaves_a_locked_part_and_the_main_view_alone(window):
    app, win, errs = window; win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    key = next(iter(win.spec["classes"]))
    f = sb.new_part("focus", target={"items": [{"structure": key, "component": 1}]}, motion="none", seconds=2.0)
    win.editor.insert(f, win.spec["shots"][-1]["id"]); pump(app); _goto(win, app, f["id"])
    sid = win.editor.next_step(); pump(app)
    for pid in (f["id"], sid):
        for how in ("lock", "locked"):
            win.parts_panel.part(pid)[how] = True; win.editor.commit(); pump(app); _goto(win, app, pid)
            before = copy.deepcopy(win.spec)
            for turn in (lambda: win.nav.turn_by(dx=30), lambda: win.nav.look_along([1, 0, 0]), win.nav.straighten):
                turn(); pump(app); win.nav.finish(); pump(app)
            assert win.spec["view"] == before["view"] and win.spec["shots"] == before["shots"]
            win.parts_panel.part(pid).pop(how); win.editor.commit(); pump(app)
    assert not errs


def test_dragging_in_a_faster_group_follows_the_mouse(window):
    from PySide6 import QtCore, QtGui
    from PySide6.QtCore import Qt
    app, win, errs = window; win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    a, b = _still(6.0, "hold"), _still(6.0); b["view"] = {"tilt": 20.0, "az": 90.0, "zoom": 1.0}; b["transition"] = 2.0
    last = win.spec["shots"][-1]["id"]; win.editor.insert(a, last); win.editor.insert(b, a["id"]); pump(app)
    G.new_group(win.spec, a["id"], b["id"], 2.0)
    t = an.new_text("hi"); t["show"].update(parts=[b["id"]], start=1.0, end=3.0); win.spec["annotations"] = [t]
    win.editor.commit(); pump(app); c = win.timeline.canvas; got = {}
    c.transition_changed.connect(lambda pid, key, v: got.update({key: v}))
    c.annotation_changed.connect(lambda aid, pid, s0, s1: got.update(ann=(s0, s1)))
    c.transition_changed.disconnect(win.editor.transition_changed) if hasattr(win.editor, "transition_changed") else None

    def drag(x, y, dx):
        for typ, xx, bt in ((QtCore.QEvent.MouseButtonPress, x, Qt.LeftButton), (QtCore.QEvent.MouseMove, x + dx, Qt.NoButton),
                            (QtCore.QEvent.MouseButtonRelease, x + dx, Qt.LeftButton)):
            e = QtGui.QMouseEvent(typ, QtCore.QPointF(xx, y), QtCore.QPointF(xx, y), bt, Qt.LeftButton, Qt.NoModifier)
            {QtCore.QEvent.MouseButtonPress: c.mousePressEvent, QtCore.QEvent.MouseMove: c.mouseMoveEvent}.get(typ, c.mouseReleaseEvent)(e)
    px = c.ppf * c.plan.fps  # (pixels of a second of the movie)
    bar = next(x for x in c.ann_bars() if x[0] == t["id"]); r = c.ann_rect(bar) if hasattr(c, "ann_rect") else None
    y = r.center().y() if r is not None else next(yy for yy in range(int(c.height())) if (c.ann_at(QtCore.QPointF((bar[2] + bar[3]) / 2, yy)) or (None,))[0] is not None)
    drag((bar[2] + bar[3]) / 2, y, 0.5 * px); pump(app)
    assert got["ann"] == (pytest.approx(2.0, abs=0.11), pytest.approx(4.0, abs=0.11))  # (half a second of movie = 1 s of the part)
    sg, rect = next((sg, rr) for sg, rr in c.segment_rects() if sg.get("transition", "").startswith(b["id"]))
    drag(rect.right(), rect.center().y(), 0.4 * px); pump(app)
    assert got["overlap_next"] == pytest.approx(0.8, abs=0.11) and not errs


def test_a_removed_model_leaves_no_mention_behind(window, pdb, monkeypatch):
    app, win, errs = window; mid, key = _model_window(app, win, pdb, monkeypatch)
    from tomoreveal import gui_models as gm, objects as ob
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); other = next(iter(win.spec["classes"]))
    win.select_part(ov["id"]); pump(app); sid = win.editor.next_step(); pump(app); s = win.parts_panel.part(sid)
    s["model_place"] = {key: ms.movie_place(win.spec, key, win.st.ds.shape)}
    s["look"] = {"model_colours": {key: {"colour": "rainbow"}}}; s["opacity"] = {key: 0.5, other: 0.5}
    p = win.parts_panel.part(ov["id"]); p["object_move"] = ob.new_move([(key, None)], kind="spin", axis="own")
    own, both = cm.new_cut("box", win.st.ds.shape, applies_to=[key]), cm.new_cut("box", win.st.ds.shape, applies_to=[key, other])
    win.spec["cuts"] = [own, both]; s["cuts"] = {"on": [own["id"], both["id"]], "move": {own["id"]: {"kind": "close"}}}
    win.editor.commit(); _wait(app, win); pump(app); gm.remove(win, mid); _wait(app, win); pump(app)
    assert [c["applies_to"] for c in win.spec["cuts"]] == [[other]] and own["id"] not in str(win.spec["shots"])
    assert not [q for q in win.spec["shots"] if key in str(q)] and win.parts_panel.part(sid)["opacity"] == {other: 0.5}
    assert not {"model_steps", "own_axis", "object_moves", "model_forms"} & set(pj.requires_of(win.spec)) and not errs
