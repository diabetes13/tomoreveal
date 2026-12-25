"""PLAN-3.7 Phase 10.2 (R3): slides along X or Y, cuts that move over a part, and the Reveal presets."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, project as pj
from tomoreveal import storyboard as sb
from tomoreveal.parts import bin_spec, flip_spec, part_name, slice_axis

GRID = (48, 320, 256)


@pytest.fixture(scope="module")
def demo_ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def side_spec(ds, ax="x", **kw):
    spec = tr.default_spec(ds)
    p = sb.new_part("reveal", slice_axis=ax, seconds=2.0, **kw)
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0), p, sb.new_part("overview", motion="none", seconds=1.0)]
    return spec, p


def test_a_slide_along_x_counts_along_x(demo_ds):
    ds = demo_ds; spec, p = side_spec(ds)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    main = [f for f in plan.frames if f.get("part") == p["id"] and f["phase"] == "main"]
    assert main[0]["ak"] == ds.shape[2] - 1 and main[-1]["ak"] == 0 and all(f["ax"] == "x" for f in main)
    assert all("ax" not in f for f in plan.frames if f.get("part") != p["id"])  # (the other parts are as before)
    assert main[0]["reveal"] and main[0]["cut"] is None
    k = plan.frames[0]["k"]; assert all(f["k"] == k for f in main)  # the Z slice stays where it was
    after = [f for f in plan.frames if f.get("part") == spec["shots"][2]["id"]]
    assert after[0]["reveal"] and after[0]["cut"] == "all"  # what the reveal showed stays shown
    assert slice_axis(p) == "x" and part_name(p) == "A wall sweeps along X"
    assert "slice_axis" in pj.requires_of(spec) and "slice_axis" not in pj.requires_of(tr.default_spec(ds))
    # numbers count along the axis; "current" goes on from the last slide along that axis
    q = sb.new_part("slide", slice_axis="y", structures="none", seconds=1.0, **{"from": 300, "to": 10})
    r = sb.new_part("slide", slice_axis="y", structures="none", seconds=1.0, **{"from": "current", "to": 20})
    spec["shots"] = [q, r]; plan = sb.build_plan(copy.deepcopy(spec), ds)
    fq = [f for f in plan.frames if f.get("part") == q["id"] and f["phase"] == "main"]
    fr = [f for f in plan.frames if f.get("part") == r["id"] and f["phase"] == "main"]
    assert (fq[0]["ak"], fq[-1]["ak"], fr[0]["ak"], fr[-1]["ak"]) == (300, 10, 10, 20)
    assert part_name(q) == "Slide along Y: y 301 → y 11 (no structures)"


def test_a_flip_and_half_size_keep_the_same_section():
    rng = np.random.default_rng(2); tomo = rng.normal(size=GRID).astype(np.float32)
    p = sb.new_part("slide", slice_axis="x", structures="above", **{"from": 40, "to": 200})
    spec = {"shots": [p]}
    before = tomo[:, :, 40]
    flip_spec(spec, GRID, ["x"]); f = spec["shots"][0]
    assert (f["from"], f["to"]) == (215, 55)
    assert np.array_equal(np.flip(tomo, 2)[:, :, f["from"]], before)  # the same section of the specimen
    flip_spec(spec, GRID, ["z", "y"]); assert (spec["shots"][0]["from"], spec["shots"][0]["to"]) == (215, 55)  # (not along X)
    bin_spec(spec, 0.5, (24, 160, 128)); assert (spec["shots"][0]["from"], spec["shots"][0]["to"]) == (108, 28)
    y = {"shots": [sb.new_part("slide", slice_axis="y", **{"from": 319, "to": 2})]}
    bin_spec(y, 0.5, (24, 160, 128)); assert (y["shots"][0]["from"], y["shots"][0]["to"]) == (159, 1)
    z = {"shots": [sb.new_part("slide", **{"from": 47, "to": 2})]}
    bin_spec(z, 0.5, (24, 160, 128)); assert z["shots"][0]["from"] == 23  # (Z as before)


def test_moving_cuts_wait_move_and_stay(demo_ds):
    ds = demo_ds; spec = tr.default_spec(ds)
    c = cm.new_cut("box", ds.shape); spec["cuts"] = [c]
    a, b, d = (sb.new_part("overview", motion="none", seconds=1.0) for _ in range(3))
    b["cuts"] = {"move": {c["id"]: {"kind": "close", "ease": "steady"}}}
    spec["shots"] = [a, b, d]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    qs = [(f.get("part"), f.get("phase"), (f.get("cutq") or {}).get(c["id"])) for f in plan.frames]
    assert all(q == [b["id"], 0.0] for p, _, q in qs if p == a["id"])  # waits at its start
    main = [q[1] for p, ph, q in qs if p == b["id"] and ph == "main"]
    assert main[0] == 0.0 and main[-1] == 1.0 and np.allclose(np.diff(main), main[1], atol=1e-4)  # steadily
    assert all(q is None for p, _, q in qs if p == d["id"])  # then where its own settings put it
    assert cm.on_in(spec, b) == [c["id"]]  # (a part with only "move" uses every cut)
    s0 = cm.active(spec, plan.frames[0], ds.shape)[0]
    nz, ny, nx = ds.shape
    assert cm.box_range(s0, ds.shape)[0] == [0.0, nx - 1.0] and s0["box"]["z"] is None
    # grow / sweep starts
    g = cm.start_of(c, {"kind": "grow"}, ds.shape); r = cm.box_range(c, ds.shape)
    assert g["box"]["x"] == [sum(r[0]) / 2] * 2 and "z" not in g["box"]
    pl = dict(cm.new_cut("plane", ds.shape), plane={"point": [100, 50, 10], "normal": [1, 0, 0]})
    assert cm.start_of(pl, {"kind": "sweep"}, ds.shape)["plane"]["point"] == [-0.5, 50.0, 10.0]  # keeps everything
    half = cm.moved(pl, cm.start_of(pl, {"kind": "sweep"}, ds.shape), 0.5, ds.shape)
    assert half["plane"]["point"][0] == pytest.approx(49.75) and pl["plane"]["point"] == [100, 50, 10]
    w = cm.new_cut("wedge", ds.shape); h = cm.moved(w, cm.start_of(w, {"kind": "grow"}, ds.shape), 0.25, ds.shape)
    assert h["angle"] == 22.5 and h["start"] == pytest.approx(33.75)  # (opens evenly from its middle, 45°)
    # 2026-12-18 (the user: edge cuts did nothing most of the time, then everything at once): closing and sweeping
    # cuts start just outside the structures they cut, not at the volume's edge
    assert cm.reach_of(spec, ds)(c) is None  # (a cut that also takes the slice away while it shows: from the edge)
    reach = cm.reach_of(spec, ds, {"slice": 0.0}); lo, hi = reach(c); M = cm.REACH_MARGIN
    s1 = cm.start_of(c, {"kind": "close"}, ds.shape, reach(c))
    assert s1["box"]["x"] == [max(0.0, float(lo[0]) - M), min(nx - 1.0, float(hi[0]) + M)]
    sw = cm.start_of(pl, {"kind": "sweep"}, ds.shape, reach(pl))["plane"]["point"][0]
    assert sw == pytest.approx(max(0.0, float(lo[0]) - M) - 0.5)
    keys = [k for k in ds.bbox if ds.bbox[k] is not None]
    only = dict(c, applies_to=keys[:1])
    assert np.all(np.asarray(cm.reach_of(spec, ds)(only)[1]) <= np.asarray(hi))  # (structures only: from around them)


def test_a_start_set_by_hand_follows_flips_and_sizes():
    c = dict(cm.new_cut("box", GRID), box={"x": [10, 100], "y": None, "z": None})
    p = sb.new_part("overview", motion="none")
    p["cuts"] = {"move": {c["id"]: {"kind": "custom", "from": {"box": {"x": [0, 20], "y": None, "z": None}}}}}
    spec = {"cuts": [c], "shots": [p]}
    flip_spec(spec, GRID, ["x"])
    assert spec["cuts"][0]["box"]["x"] == [155, 245] and p["cuts"]["move"][c["id"]]["from"]["box"]["x"] == [235, 255]
    bin_spec(spec, 0.5, (24, 160, 128))
    assert p["cuts"]["move"][c["id"]]["from"]["box"]["x"] == [118, 127]
    cm.reset_positions(spec)
    assert p["cuts"]["move"][c["id"]] == {"kind": "grow"}  # (another grid: worked out again)


def _colour_px(img, rgb, tol=40):
    return int((np.abs(img[..., :3].astype(int) - np.array(rgb)).max(-1) < tol).sum())


def test_the_section_and_the_moving_walls_are_drawn(studio):
    ds, ren = studio.ds, studio.ren
    spec, p = side_spec(ds, ax="x")
    spec["view"] = dict(tilt=60, az=-40, zoom=1)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    main = [f for f in plan.frames if f.get("part") == p["id"] and f["phase"] == "main"]
    f = main[len(main) // 2]; ren.draw(f, spec, (320, 200))
    act = ren.side_actors["x"]
    assert act.GetVisibility() and not ren.slice_actor.GetVisibility() and act._img.origin[0] == f["ak"]
    lo, hi = ds.levels(*spec["style"].get("contrast", [1, 99]))
    want = np.clip((ds.tomo[:, :, f["ak"]] - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8).ravel()
    assert np.array_equal(np.asarray(act._img.point_data["I"]), want)
    # the reveal plane faces along X; afterwards everything is back on Z
    assert tuple(ren.plane.GetNormal()) == (1.0, 0.0, 0.0) and ren.plane.GetOrigin()[0] == f["ak"] + 0.5
    ren.draw(plan.frames[-1], spec, (320, 200))
    assert tuple(ren.plane.GetNormal()) == (0.0, 0.0, 1.0) and not act.GetVisibility()
    assert tuple(ren.cplanes[0].GetNormal()) == (1.0, 0.0, 0.0)
    # walls closing in: nothing cut before the part, less membrane at its end
    key = {ds.classes[k]["name"]: ds.classes[k]["key"] for k in ds.meshes}
    mem = tr.common.hex2rgb(spec["classes"][key["membrane"]]["color"]); mem = [int(255 * v) for v in mem] if max(mem) <= 1 else mem
    sp = tr.default_spec(ds); c = cm.new_cut("box", ds.shape); sp["cuts"] = [c]
    a, b = sb.new_part("overview", motion="none", seconds=1.0), sb.new_part("overview", motion="none", seconds=1.0)
    b["cuts"] = {"move": {c["id"]: {"kind": "close"}}}; sp["shots"] = [a, b]
    plan = sb.build_plan(copy.deepcopy(sp), ds)
    plain = copy.deepcopy(sp); plain.pop("cuts")
    start = ren.draw(plan.frames[0], sp, (320, 200)); base = ren.draw(plan.frames[0], plain, (320, 200))
    end = ren.draw([f for f in plan.frames if f.get("part") == b["id"]][-1], sp, (320, 200))
    assert np.array_equal(start, base) and _colour_px(end, mem) < 0.8 * _colour_px(base, mem)


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_reveal_presets_in_the_window(window):
    app, win, errors = window
    win.show_step(win.STEP_MOVIE); pump(app)
    g = win.gallery; sub = g.subs["reveal"]; sub.aboutToShow.emit()
    assert [a.text() for a in sub.actions()] == [t for t, _ in __import__("tomoreveal.gui_movie", fromlist=["x"]).REVEAL_ENTRIES]
    n0, h0 = len(win.spec["shots"]), win.editor.history.pos
    next(a for a in sub.actions() if a.text() == "Walls close in").trigger(); pump(app)
    c = cm.cuts_of(win.spec)[-1]; pid = win.selected_part; part = next(p for p in win.spec["shots"] if p["id"] == pid)
    assert len(win.spec["shots"]) == n0 + 1 and win.editor.history.pos == h0 + 1  # one Undo step
    assert cm.moves_of(part) == {c["id"]: {"kind": "close", "ease": "gentle"}}
    # the part's settings say how the cut moves; changing it is one step
    win.select_part(pid); pump(app)
    assert win.inspector.pages["part"]["page"].minimumSizeHint().width() <= 360
    win.parts_panel.set(pid, "cuts", {"move": {c["id"]: {"kind": "custom", "ease": "steady", "from": cm.geometry(c)}}})
    win.editor.record_pending(); pump(app)
    assert cm.moves_of(next(p for p in win.spec["shots"] if p["id"] == pid))[c["id"]]["kind"] == "custom"
    win.editor.undo(); win.editor.undo(); pump(app)
    assert len(win.spec["shots"]) == n0 and not cm.cuts_of(win.spec)
    next(a for a in sub.actions() if a.text() == "A wall sweeps along Y").trigger(); pump(app)
    part = next(p for p in win.spec["shots"] if p["id"] == win.selected_part)
    assert part["slice_axis"] == "y" and part["structures"] == "above"
    assert not errors, errors


@pytest.mark.parametrize("axis", ["x", "y", "any"])
def test_a_side_slice_fades_out_where_it_stood(studio, axis):
    """2026-12-25: after a reveal from the side the slice jumped to the flat one while it faded, across the picture."""
    ds = studio.ds; spec = tr.default_spec(ds); a = sb.new_part("reveal", seconds=1); a["slice_axis"] = axis
    if axis == "any":
        a["slice_angle"] = {"tilt": 40.0, "turn": 20.0}
    b = sb.new_part("overview", motion="none", seconds=2); b["tomogram"] = sb.tomogram_setting("hidden"); spec["shots"] = [a, b]
    fr = sb.build_plan(spec, ds).frames; last = [f for f in fr if f["part"] == a["id"]][-1]; into = [f for f in fr if f["part"] == b["id"]]
    fading = [f for f in into if f["slice"] > 0]; assert len(fading) > 5 and into[-1]["slice"] == 0
    assert all(f.get("ax") == axis and f["ak"] == last["ak"] and f.get("an") == last.get("an") for f in fading)
    assert not any(f.get("ax") for f in into if f["slice"] == 0)
    size = (320, 180); step = [np.abs(studio.ren.draw(q, spec, size).astype(int) - studio.ren.draw(r, spec, size)).mean()
                               for q, r in zip([last] + fading[:-1], fading)]
    assert max(step) < 4 * np.median(step) + 1.0  # it fades, nothing jumps
    b["tomogram"] = sb.tomogram_setting("shown")  # a slice that stays is the next part's own
    assert not any(f.get("ax") for f in sb.build_plan(spec, ds).frames if f["part"] == b["id"])
