"""PLAN-3.7 Phase 10.3 (R23): reveal the inside: cut a structure (or one object) open, peel a structure away."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, project as pj
from tomoreveal import storyboard as sb
from tomoreveal.parts import bin_spec, flip_spec, part_name

GRID = (48, 320, 256)


def test_open_cuts_face_the_camera_and_stay_in_their_box():
    lo, hi = np.array([100.0, 150, 10]), np.array([140.0, 190, 30]); t = np.array([0.0, -1.0, 1.0])
    q = cm.open_cut("quarter", ["k#2"], lo, hi, t, GRID)
    p, n1, n2 = cm.wedge_planes(q, GRID)
    assert q["shape"] == "wedge" and q["keep"] == "outside" and q["applies_to"] == ["k#2"] and q["angle"] == 90
    assert np.allclose(p, (lo + hi) / 2) and q["within"] == {"x": [99, 141], "y": [149, 191], "z": [9, 31]}
    towards = np.array([0.0, -1.0, 0.0]); assert (towards @ n1) < 0 and (towards @ n2) < 0  # inside the wedge
    assert not cm.on_gpu(q) and not cm.on_gpu(dict(cm.open_cut("plane", ["k#2"], lo, hi, [0, 0, 1], GRID)))
    e = cm.open_cut("eighth", ["k#2"], lo, hi, t, GRID); assert e["within"]["z"] == [20, 31]
    pl = cm.open_cut("plane", ["k#2"], lo, hi, t, GRID)
    assert pl["keep"] == "inside" and np.allclose(cm.normal_of(pl), -t / np.linalg.norm(t))  # keeps the far side
    s = cm.start_of(pl, {"kind": "sweep"}, GRID)  # sweeps in from the near edge of its own box
    corners = np.array([[x, y, z] for x in (99, 141) for y in (149, 191) for z in (9, 31)], float)
    assert np.all((corners - s["plane"]["point"]) @ cm.normal_of(pl) >= 0.49)
    # flips, half size, another grid
    spec = {"cuts": [q], "shots": []}; flip_spec(spec, GRID, ["x"])
    assert spec["cuts"][0]["within"]["x"] == [114, 156]
    bin_spec(spec, 0.5, (24, 160, 128)); assert spec["cuts"][0]["within"]["y"] == [74, 95]
    cm.reset_positions(spec); assert "within" not in spec["cuts"][0]


def test_a_cut_open_already_is_only_in_its_part():
    c = cm.new_cut("wedge", GRID); a, b = {"id": "a"}, {"id": "b"}; c["only_in"] = ["b"]
    spec = {"cuts": [c], "shots": [a, b]}
    assert cm.on_in(spec, a) == [] and cm.on_in(spec, b) == [c["id"]]


def test_peel_away_fades_over_the_whole_part(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds); key = ds.key_of(1)
    pe = sb.new_part("overview", motion="none", seconds=2.0); pe["each"] = {key: "hide"}; pe["peel"] = True
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0), pe]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    m = [f for f in plan.frames if f.get("part") == pe["id"] and f["phase"] == "main"]
    v = [(f.get("vis") or {}).get(key, 0.0) for f in m]
    assert v[0] < 0.02 and 0.3 < v[len(v) // 2] < 0.7 and v[-1] > 0.98 and all(b >= a - 1e-9 for a, b in zip(v, v[1:]))
    assert "peel" in pj.requires_of(spec) and part_name(pe, spec).startswith("Peel away ")
    pe.pop("peel"); plan = sb.build_plan(copy.deepcopy(spec), ds)  # (without it: the usual quick fade)
    m = [f for f in plan.frames if f.get("part") == pe["id"] and f["phase"] == "main"]
    assert (m[len(m) // 2].get("vis") or {}).get(key) == 1.0


def test_one_object_is_cut_and_the_rest_of_its_structure_stays_whole(studio):
    ds, ren = studio.ds, studio.ren
    kv = next(k for k in ds.meshes if ds.classes[k]["name"] == "vesicles"); vk = ds.classes[kv]["key"]
    tgt = {"items": [{"structure": vk, "component": 1}]}
    lo, hi = ds.targets_box(tgt, pad=False)
    c = cm.open_cut("quarter", [vk], lo, hi, [0, -1, 1], ds.shape)
    spec = tr.default_spec(ds); spec["cuts"] = [c]
    p = sb.focus_shot(tgt, "v", motion="none", tilt=55.0, seconds=1.0); spec["shots"] = [p]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    f = [f for f in plan.frames if f.get("part") == p["id"] and f["phase"] == "main"][-1]
    assert f["e"] > 0.99
    ren.draw(f, spec, (320, 200))
    act = ren.comp_actors[(kv, 1)]
    whole = ds.comp_mesh(kv, 1, None)
    assert act._shown_mesh is not act._whole and 0 < act._shown_mesh.n_cells < act._whole.n_cells
    wr = np.asarray(cm.within_range(c, ds.shape))
    def outside(pts):
        pts = np.asarray(pts); return int((~np.all((pts >= wr[:, 0]) & (pts <= wr[:, 1]), axis=1)).sum())
    cut = ren.mesh_of(kv)
    assert outside(cut.points) == outside(ds.meshes[kv].points) and cut.n_cells < ds.meshes[kv].n_cells  # others whole
    assert whole is not None
    # its structure's planes too (a box that keeps its inside)
    spec["cuts"].append(dict(cm.new_cut("box", ds.shape, applies_to=[vk]), box={"x": [0, 60], "y": None, "z": None}))
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    ren.draw([f for f in plan.frames if f.get("part") == p["id"] and f["phase"] == "main"][-1], spec, (320, 200))
    assert act.GetMapper().GetClippingPlanes() is ren.actors[kv].GetMapper().GetClippingPlanes()


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_cut_open_and_peel_in_the_window(window, monkeypatch):
    app, win, errors = window
    import tomoreveal.gui_movie as gm
    ds = win.st.ds; mk = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "membrane")
    monkeypatch.setattr(gm, "ask_cut_open", lambda w, structures=None, peel=False: {"key": mk, "kind": "quarter", "opens": "over"})
    n0, h0 = len(win.spec["shots"]), win.editor.history.pos
    win.editor.cut_open(None); pump(app)
    part = next(p for p in win.spec["shots"] if p["id"] == win.selected_part); c = cm.cuts_of(win.spec)[-1]
    assert part["type"] == "focus" and part["motion"] == "none" and cm.moves_of(part) == {c["id"]: {"kind": "grow", "ease": "gentle"}}
    assert c["applies_to"] == [mk] and c.get("within") and win.editor.history.pos == h0 + 1 and len(win.spec["shots"]) == n0 + 1
    # already open, only in that part (2026-12-15: no longer a button in a close-up's settings, + Add cut does it;
    # the editor keeps the step for parts that use it)
    monkeypatch.setattr(gm, "ask_cut_open", lambda w, structures=None, peel=False: {"key": None, "kind": "plane", "opens": "already"})
    win.select_part(part["id"]); pump(app)
    QPB = __import__("PySide6.QtWidgets", fromlist=["x"]).QPushButton
    assert not [b for b in win.inspector.pages["part"]["page"].findChildren(QPB) if b.text() == "Cut it open..."]
    win.editor.cut_open(part["id"]); pump(app)
    c2 = cm.cuts_of(win.spec)[-1]
    assert c2["shape"] == "plane" and c2["only_in"] == [part["id"]] and win.editor.history.pos == h0 + 2
    assert win.inspector.pages["part"]["page"].minimumSizeHint().width() <= 360
    monkeypatch.setattr(gm, "ask_cut_open", lambda w, structures=None, peel=False: {"key": mk, "kind": None, "opens": None})
    # 2026-12-15: Peel away is an entry of + Add a part of its own, not under Close-up
    gal = win.gallery
    sub = __import__("PySide6.QtWidgets", fromlist=["x"]).QMenu(); win.editor._fill_closeups(sub, None)
    assert not [a for a in sub.actions() if a.text().startswith(("Peel away", "Cut it open"))]
    gal.sync(); assert gal.entries["peel"].isEnabled()
    gal.entries["peel"].trigger(); pump(app)
    pe = next(p for p in win.spec["shots"] if p["id"] == win.selected_part)
    assert pe["peel"] and pe["each"] == {mk: "hide"} and win.editor.history.pos == h0 + 3
    win.editor.undo(); win.editor.undo(); win.editor.undo(); pump(app)
    assert len(win.spec["shots"]) == n0 and not cm.cuts_of(win.spec)
    assert not errors, errors


def test_pale_inner_faces(studio):
    """10.4 prototype: a cut asking for pale faces gives the opened structure a second actor drawing only its inside."""
    ds, ren = studio.ds, studio.ren
    kv = next(k for k in ds.meshes if ds.classes[k]["name"] == "vesicles"); vk = ds.classes[kv]["key"]
    lo, hi = ds.targets_box({"class": vk}, pad=False)
    c = cm.open_cut("quarter", [vk], lo, hi, [0, -1, 1], ds.shape)
    spec = tr.default_spec(ds); spec["cuts"] = [c]; spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0)]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[5]
    open_ = ren.draw(f, spec, (320, 200))
    assert not any(a.GetVisibility() for a in getattr(ren, "inner_actors", {}).values())
    c["cap"] = "pale"; pale = ren.draw(f, spec, (320, 200))
    inner = ren.inner_actors[kv]; act = ren.actors[kv]
    assert inner.GetVisibility() and inner.GetMapper().GetInput() is ren.mesh_of(kv)
    assert inner.GetProperty().GetBackfaceCulling() and act.GetProperty().GetFrontfaceCulling()
    assert inner.GetMapper().GetClippingPlanes() is act.GetMapper().GetClippingPlanes()
    col = np.array(act.GetProperty().GetColor()); assert np.allclose(inner.GetProperty().GetColor(), col + (1 - col) * ren.CAP_WHITE)
    assert not np.array_equal(open_, pale)
    # the other structures are not touched, and a see-through structure gets no inside
    assert not any(ren.inner_actors.get(k) is not None and ren.inner_actors[k].GetVisibility() for k in ds.meshes if k != kv)
    spec["classes"][vk]["opacity"] = 0.5; ren.draw(f, spec, (320, 200))
    assert not inner.GetVisibility()
    spec["cuts"] = []; spec["classes"][vk]["opacity"] = 1.0; again = ren.draw(f, spec, (320, 200))
    assert not inner.GetVisibility() and not act.GetProperty().GetFrontfaceCulling()
