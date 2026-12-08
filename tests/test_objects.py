"""PLAN-3.7 Phase 11 (R1, R2, R20): single objects turn (and are cut) while everything else stays; how structures go."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import objects as ob, project as pj
from tomoreveal import storyboard as sb
from tomoreveal.parts import bin_spec, flip_spec, merge_settings


def _keys(ds):
    return {ds.classes[k]["name"]: ds.classes[k]["key"] for k in ds.meshes}


def _main(plan, pid):
    return [f for f in plan.frames if f.get("part") == pid and f["phase"] == "main"]


def _rz(deg):
    t = np.radians(deg); c, s = np.cos(t), np.sin(t)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


@pytest.fixture
def data(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def test_a_turn_moves_only_its_object_and_it_stays_turned(data):
    ds = data; key = _keys(ds); spec = tr.default_spec(ds)
    a = sb.new_part("overview", motion="none", seconds=2.0); b = sb.new_part("overview", motion="none", seconds=1.0)
    spec["shots"] = [a, b]
    before = sb.build_plan(copy.deepcopy(spec), ds)
    assert all("om" not in f and "vgo" not in f for f in before.frames)  # nothing chosen: plans unchanged
    assert not {"object_moves", "go_styles"} & set(pj.requires_of(spec))
    a["object_move"] = ob.new_move([(key["filaments"], 1)], kind="turn"); a["object_move"]["angle"] = 90.0
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert [sb.state_key({k: v for k, v in f.items() if k != "om"}) for f in plan.frames] == \
        [sb.state_key(f) for f in before.frames]  # the camera and the rest stay
    m = _main(plan, a["id"])
    assert np.allclose(m[0]["om"]["R"], np.eye(3), atol=1e-6) and np.allclose(m[-1]["om"]["R"], _rz(90), atol=1e-5)
    assert all(np.allclose(f["om"]["R"], _rz(90), atol=1e-5) for f in plan.frames if f.get("part") == b["id"])
    lo, hi = ds.targets_box({"items": [{"structure": key["filaments"], "component": 1}]}, pad=False)
    assert np.allclose(m[0]["om"]["c"], (np.asarray(lo) + np.asarray(hi)) / 2, atol=1e-3)
    ang = [np.degrees(np.arctan2(f["om"]["R"][1][0], f["om"]["R"][0][0])) for f in m]
    assert all(y >= x - 1e-6 for x, y in zip(ang, ang[1:])) and ang[1] - ang[0] < ang[len(ang) // 2] - ang[len(ang) // 2 - 1]  # gently
    assert "object_moves" in pj.requires_of(spec)
    # a spin comes back where it started; a spin in the next part takes over the same object
    b["object_move"] = ob.new_move([(key["filaments"], 1)], kind="spin")
    plan = sb.build_plan(copy.deepcopy(spec), ds); mb = _main(plan, b["id"])
    assert np.allclose(mb[0]["om"]["R"], np.eye(3), atol=1e-6) and np.allclose(mb[-1]["om"]["R"], np.eye(3), atol=1e-5)
    assert sb.state_key(m[-1]) != sb.state_key({k: v for k, v in m[-1].items() if k != "om"})


def test_arrows_pinned_to_the_object_follow_it():
    s = {"om": {"items": [["f#1", 2]], "R": _rz(90).tolist(), "c": [10.0, 10.0, 5.0], "cut": None}}
    assert np.allclose(ob.moved_point(s, {"structure": "f#1", "component": 2}, [12.0, 10.0, 5.0]), [10.0, 12.0, 5.0])
    assert ob.moved_point(s, {"structure": "f#1", "component": 3}, [12.0, 10.0, 5.0]) == [12.0, 10.0, 5.0]  # another object
    assert ob.moved_point({}, {"structure": "f#1", "component": 2}, [1, 2, 3]) == [1, 2, 3]
    s["om"]["items"] = [["f#1", None]]  # the whole structure turns: every object of it
    assert np.allclose(ob.moved_point(s, {"structure": "f#1", "component": 7}, [10.0, 13.0, 5.0]), [7.0, 10.0, 5.0])


def test_each_way_of_going_ends_shown_or_gone(data):
    for style in ("fade", "shrink", "sink", "pop"):
        assert ob.go_amounts(style, 0.0) == (1.0, 1.0, 0.0)
        o, sc, sink = ob.go_amounts(style, 1.0)
        assert o == 0.0
    assert ob.go_amounts("shrink", 0.5)[:2] == (1.0, 0.5) and ob.go_amounts("sink", 0.4) == (1.0, 1.0, 0.4)
    assert ob.go_amounts("pop", 0.4)[0] == 1.0 and ob.go_amounts("pop", 0.6)[0] == 0.0
    ds = data; key = _keys(ds); spec = tr.default_spec(ds)
    a = sb.new_part("overview", motion="none", seconds=1.0); b = sb.new_part("overview", motion="none", seconds=1.0)
    c = sb.new_part("overview", motion="none", seconds=1.0)
    b["each"] = {key["membrane"]: "hide"}; spec["shots"] = [a, b, c]
    assert all("vgo" not in f for f in sb.build_plan(copy.deepcopy(spec), ds).frames)  # fade: as always
    b["go"] = "shrink"; plan = sb.build_plan(copy.deepcopy(spec), ds)
    on_way = [f for f in plan.frames if 0 < (f.get("vis") or {}).get(key["membrane"], 0) < 1]
    assert on_way and all(f["vgo"] == {key["membrane"]: "shrink"} for f in on_way)  # going and coming back
    assert {f.get("part") for f in on_way} >= {b["id"], c["id"]} or len({f.get("part") for f in on_way}) >= 2
    assert "go_styles" in pj.requires_of(spec)


def test_object_moves_follow_flips_half_size_and_another_grid():
    shape = (40, 100, 80)
    om = ob.new_move([("f#1", 2)], kind="turn", axis=[1.0, 0, 0]); om["centre"] = [10.0, 20.0, 5.0]; om["cut"] = {"normal": [0, 1.0, 0]}
    spec = {"shots": [{"id": "a", "type": "overview", "object_move": om}]}
    flip_spec(spec, shape, ["y"])
    o = spec["shots"][0]["object_move"]
    assert o["centre"] == [10.0, 79.0, 5.0] and o["cut"]["normal"] == [0, -1.0, 0] and o["move"]["axis"] == [1.0, 0, 0]
    flip_spec(spec, shape, ["x"]); assert o["move"]["axis"] == [-1.0, 0, 0] and o["centre"][0] == 69.0
    bin_spec(spec, 0.5, (20, 50, 40)); assert o["centre"] == [34.5, 39.5, 2.5]
    new = {"classes": {}, "shots": []}
    spec["classes"] = {}; merge_settings(spec, new, same_grid=False)
    assert spec["shots"][0]["object_move"]["centre"] is None and spec["shots"][0]["object_move"]["items"]


def test_the_object_is_drawn_turned_cut_and_put_back(studio):
    ds, ren = studio.ds, studio.ren
    key = _keys(ds); kv = next(k for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    spec = tr.default_spec(ds)
    p = sb.new_part("overview", motion="none", seconds=1.0); spec["shots"] = [p]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[5]
    base = ren.draw(f, spec, (320, 200))
    p["object_move"] = ob.new_move([(key["vesicles"], 1)], kind="turn"); p["object_move"]["angle"] = 90.0
    p["object_move"]["cut"] = {"normal": [0, 1.0, 0]}
    plan = sb.build_plan(copy.deepcopy(spec), ds); g = _main(plan, p["id"])[-1]
    turned = ren.draw(g, spec, (320, 200))
    act = ren.comp_actors[(kv, 1)]
    assert act.GetVisibility() and act._moving and act._om_cut and act.GetUserMatrix() is not None
    assert act._shown_mesh.n_cells < act._whole.n_cells  # cut in half
    assert ren.actors[kv]._shown_mesh.n_cells < ds.meshes[kv].n_cells  # the structure without it: never seen twice
    assert not ren.actors[next(k for k in ds.meshes if k != kv)]._moving  # the rest stays
    assert not np.array_equal(turned, base)
    inner = getattr(ren, "inner_actors", {}).get(("om", kv, 1)) or next(
        (a for a in getattr(ren, "inner_actors", {}).values() if a.GetVisibility()), None)
    assert inner is not None and inner.GetVisibility()  # the cut face is pale (closed)
    assert np.array_equal(ren.draw(f, spec, (320, 200)), base)  # and back as before


def test_shrink_and_sink_are_drawn(studio):
    ds, ren = studio.ds, studio.ren
    km = next(k for k in ds.meshes if ds.classes[k]["name"] == "membrane"); mk = ds.classes[km]["key"]
    spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=1.0); spec["shots"] = [p]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[5]
    base = ren.draw(f, spec, (320, 200))
    shr = ren.draw(dict(f, vis={mk: 0.5}, vgo={mk: "shrink"}), spec, (320, 200))
    assert ren.actors[km].GetUserMatrix() is not None and ren.actors[km]._moving
    snk = ren.draw(dict(f, vis={mk: 0.5}, vgo={mk: "sink"}), spec, (320, 200))
    assert not np.array_equal(shr, base) and not np.array_equal(snk, base) and not np.array_equal(shr, snk)
    ren.draw(dict(f, vis={mk: 1.0}, vgo={mk: "pop"}), spec, (320, 200)); assert not ren.actors[km].GetVisibility()
    assert np.array_equal(ren.draw(f, spec, (320, 200)), base)


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_move_an_object_in_the_window(window, monkeypatch):
    app, win, errors = window
    from PySide6 import QtWidgets as QtW
    import tomoreveal.gui_clicks as clk
    ds = win.st.ds; fk = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "filaments")
    mk = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "membrane")
    picks = iter([{"found": True, "class": fk, "component": 1, "name": "filaments", "voxels": 10}] * 2
                 + [{"found": True, "class": fk, "component": 2, "name": "filaments", "voxels": 10}])
    monkeypatch.setattr(clk, "_pick", lambda w, fx, fy: next(picks))
    n0, h0 = len(win.spec["shots"]), win.editor.history.pos
    # + Add a part ▸ Close-up ▸ Turn an object...
    win.clicks.start(clk.TurnObject()); win.clicks.mode.click(win, 0.5, 0.5); pump(app)
    part = next(p for p in win.spec["shots"] if p["id"] == win.selected_part)
    assert part["type"] == "focus" and part["motion"] == "none" and len(win.spec["shots"]) == n0 + 1
    assert ob.move_of(part)["items"] == [(fk, 1)] and ob.move_of(part)["move"]["kind"] == "spin"
    assert win.editor.history.pos == h0 + 1
    # Pick objects...: a second click on the same one takes it out, another one is added
    pid = part["id"]; win.select_part(pid); pump(app)
    win.clicks.start(clk.MoveObjects(pid)); win.clicks.mode.click(win, 0.5, 0.5); win.editor.record_pending(); pump(app)
    assert ob.move_of(win.parts_panel.part(pid)) is None
    win.clicks.mode.click(win, 0.5, 0.5); win.editor.record_pending(); pump(app)
    assert ob.move_of(win.parts_panel.part(pid))["items"] == [(fk, 2)]
    win.clicks.end(); win.select_part(pid); pump(app)
    page = win.inspector.pages["part"]["page"]
    assert page.minimumSizeHint().width() <= 360
    kind = next(c for c in page.findChildren(QtW.QComboBox) if c.findData("rock") >= 0 and c.findData("bank") < 0)  # (not the camera's)
    kind.setCurrentIndex(kind.findData("turn")); kind.activated.emit(kind.currentIndex()); win.editor.record_pending(); pump(app)
    assert win.parts_panel.part(pid)["object_move"]["move"]["kind"] == "turn"
    page = win.inspector.pages["part"]["page"]
    cut = next(c for c in page.findChildren(QtW.QComboBox) if c.findData("plane") >= 0 and c.findData("none") >= 0)
    cut.setCurrentIndex(cut.findData("plane")); cut.activated.emit(cut.currentIndex()); win.editor.record_pending(); pump(app)
    n = win.parts_panel.part(pid)["object_move"]["cut"]["normal"]; assert abs(np.linalg.norm(n) - 1) < 1e-3
    # How hidden structures go (an overview hiding the membrane)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    win.parts_panel.set(ov["id"], "each", {mk: "hide"}); win.editor.record_pending(); win.select_part(ov["id"]); pump(app)
    page = win.inspector.pages["part"]["page"]
    go = next(c for c in page.findChildren(QtW.QComboBox) if c.findData("sink") >= 0)
    go.setCurrentIndex(go.findData("sink")); go.activated.emit(go.currentIndex()); win.editor.record_pending(); pump(app)
    assert win.parts_panel.part(ov["id"])["go"] == "sink" and page.minimumSizeHint().width() <= 360
    while win.editor.history.pos > h0:
        win.editor.undo()
    pump(app)
    assert len(win.spec["shots"]) == n0 and all("go" not in p and not p.get("object_move") for p in win.spec["shots"])
    assert not errors, errors
