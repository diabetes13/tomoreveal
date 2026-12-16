"""2026-12-16 stress and bug test of chains going, assembly, deep zoom, chain looks and morph (the user: "do a stress
test and bug test for these"). Each test pins a bug the stress run found, or an edge case it tried."""
import copy
import random

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import chain_moves as cm
from tomoreveal import edits
from tomoreveal import models as M
from tomoreveal import morph as mo
from tomoreveal import storyboard as sb
from test_model_box_and_colour_parts import _wait
from test_model_box_drag_and_zoom import _model_window
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

JUNK = [None, 3, "x", [], {}, -1, 1e9, True, ["A", 5, None], {"q": 1}]


def test_damaged_chain_settings_never_stop_the_movie():
    """A project edited by hand (or damaged) with a number or a word where a list of chains belongs: the plan is
    made, the damaged setting is left out."""
    rng = random.Random(5)
    for _ in range(200):
        a, b = sb.new_part("overview", seconds=0.5), sb.new_part("hold", seconds=0.5)
        for name in ("chains_hidden", "chains_go", "assemble", "chain_look", "morph"):
            b[name] = rng.choice(JUNK + [{"model:x#1": rng.choice(JUNK)}])
        frames = [dict(part=p["id"], phase="main") for p in (a, b) for _ in range(8)]
        cm.chain_frames({"shots": [a, b]}, frames, 10)
        mo.morph_frames({"shots": [a, b]}, frames, 10)
        for f in frames:
            for key, cs in (f.get("mfx") or {}).items():
                assert all(0.0 <= v[1] <= 1.0 and c not in (f.get("mch") or {}).get(key, []) for c, v in cs.items())


def test_a_morph_close_up_frames_both_models_and_ends_on_the_second(studio_with_model, tmp_path):
    """The close-up framed only the first model; the second, elsewhere, was out of the picture, so the shape flowed
    off-screen and the second model ended greyed as "the rest"."""
    st, m = studio_with_model; ds = st.ds
    other = M.new_model(write_pdb(str(tmp_path / "three.pdb"), chains=3, n=30))
    other["place"] = M.put_at([float(v) + 30 for v in m["place"]["centre"]], {})
    st.set_models([m, other], ds.vox, log=lambda *a: None); ds = st.ds
    ka, kb = M.key_of(m), M.key_of(other)
    spec = tr.default_spec(ds); spec["models"] = [m, other]
    p = sb.focus_shot({"items": [{"structure": ka, "component": None}]}, "M", motion="none", seconds=3.0)
    p["morph"] = {"from": ka, "to": kb}; p["zoom"] = 3.0; spec["shots"] = [p]  # (a zoom chosen for the first model alone)
    keep = copy.deepcopy(p)
    plan = sb.build_plan(copy.deepcopy(spec), ds); s0, n = sb.main_range(plan, p["id"])
    end = plan.frames[s0 + n - 1]
    assert {it["structure"] for it in end["target"]["items"]} == {ka, kb}
    mid = plan.frames[s0 + n // 2]; st.ren.draw(mid, spec, (320, 180))
    for k in (ka, kb):
        (x, y), _f = st.ren.project(np.array(ds.meshes[ds.id_of(k)].center)); assert 0 <= x <= 1 and 0 <= y <= 1, ("mid", k, x, y)
    assert p == keep  # (the part itself is not changed)
    st.ren.draw(end, spec, (320, 180))
    for k in (ka, kb):  # both on the screen
        (x, y), _front = st.ren.project(np.array(ds.meshes[ds.id_of(k)].center))
        assert 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0, (k, x, y)


def test_a_morph_between_very_different_sizes_has_a_shape_all_the_way():
    """One grid for both: a model 60 times smaller fell between its points, and the morph drew nothing until the
    second model popped in at the end."""
    pv = pytest.importorskip("pyvista")
    a = pv.Sphere(radius=1.0, center=(0, 0, 0))
    b = pv.Cube(center=(30, 0, 0), x_length=120, y_length=60, z_length=60).triangulate().subdivide(2)
    m = mo.Morph(a, b)
    sizes = []
    for t in (0.0, 0.02, 0.25, 0.5, 0.75, 1.0):
        s = m.at(t); assert s.n_points, t
        sizes.append(float(np.ptp(np.asarray(s.points)[:, 0])))
    assert sizes[0] == pytest.approx(2.0, abs=0.3) and sizes[-1] == pytest.approx(120, rel=0.05)
    assert all(y > x for x, y in zip(sizes, sizes[1:]))  # (grows evenly, no jump)


def test_deep_zoom_never_puts_the_camera_inside_the_model(studio_with_model):
    """A tall model seen from above: zoom 4 moved the camera into it (the picture was all wall)."""
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m)
    spec = tr.default_spec(ds); spec["models"] = [m]
    p = sb.focus_shot({"items": [{"structure": key, "component": None}]}, "M", motion="none", seconds=1.0)
    spec["shots"] = [p]
    blo, bhi = sb.focus_box(p, ds)
    lo, hi = np.asarray(blo, float), np.asarray(bhi, float)
    sizes = {}
    for z in (1.0, 4.0, 8.0, 50.0):
        p["zoom"] = z; plan = sb.build_plan(copy.deepcopy(spec), ds); s0, n = sb.main_range(plan, p["id"])
        pose = plan.frames[s0 + n // 2]["pose"]
        from tomoreveal import orient
        w_, h_ = spec["output"].get("size", [1920, 1080]); fr = sb.Framer(ds.shape, w_ / h_, float(spec["style"].get("fov", 30)))
        b, _u = orient.pose_axes(fr, pose); cam = np.asarray(pose["c"], float) + pose["dist"] * b
        assert not np.all((cam > lo) & (cam < hi)), (z, cam, lo, hi)  # (outside the framed box)
        fov = pose.get("fov", float(spec["style"].get("fov", 30)))
        sizes[z] = pose["dist"] * np.tan(np.radians(fov) / 2)  # (half the picture's height at the object)
    for z in (4.0, 8.0, 50.0):  # the magnification is still the zoom asked for
        assert sizes[1.0] / sizes[z] == pytest.approx(z, rel=0.02)


def test_splitting_a_part_does_not_restart_its_assembly_or_morph(studio_with_model, tmp_path):
    """Split anywhere copies the part: the second piece started the chains flying in (and the morph) again."""
    st, m = studio_with_model; ds = st.ds
    other = M.new_model(write_pdb(str(tmp_path / "three.pdb"), chains=3, n=30))
    other["place"] = M.put_at([float(v) + 10 for v in m["place"]["centre"]], {})
    st.set_models([m, other], ds.vox, log=lambda *a: None); ds = st.ds
    ka, kb = M.key_of(m), M.key_of(other)
    spec = tr.default_spec(ds); spec["models"] = [m, other]; spec["output"]["fps"] = 10
    p = sb.new_part("hold", seconds=6.0)
    p["assemble"] = {ka: {"order": ["A", "B"], "gap": 1.0, "each": 2.0}}
    p["morph"] = {"from": ka, "to": kb}
    spec["shots"] = [sb.new_part("overview", seconds=1.0), p]
    whole = sb.build_plan(copy.deepcopy(spec), ds); s0, n = sb.main_range(whole, p["id"])
    want = [(f.get("mfx"), f.get("mch"), (f.get("mor") or {}).get("t")) for f in whole.frames[s0:s0 + n]]
    sp = copy.deepcopy(spec)
    edits.split_part(sp, ds, p["id"], s0 + n // 2)
    assert len(sp["shots"]) == 3
    plan = sb.build_plan(copy.deepcopy(sp), ds)
    got = []
    for q in sp["shots"][1:]:
        a0, an = sb.main_range(plan, q["id"])
        got += [(f.get("mfx"), f.get("mch"), (f.get("mor") or {}).get("t")) for f in plan.frames[a0:a0 + an]]
    assert len(got) == len(want)
    assert got == want


def test_removing_a_model_used_by_a_morph_clears_the_morph(window, pdb, monkeypatch, tmp_path):
    app, win, errs = window
    from tomoreveal import gui_models as gm
    mid, key = _model_window(app, win, pdb, monkeypatch)
    monkeypatch.setattr(gm, "ask_file", lambda w: write_pdb(str(tmp_path / "three.pdb"), chains=3, n=30))
    win.models_box.add_btn.click(); _wait(app, win); win.clicks.end(); pump(app)
    m2 = next(m for m in M.models_of(win.spec) if M.key_of(m) != key); k2 = M.key_of(m2)
    pid = win.spec["shots"][1]["id"]
    gm.set_morph(win, pid, key, k2); pump(app)
    assert win.parts_panel.part(pid)["morph"] == {"from": key, "to": k2}
    gm.remove(win, m2["id"]); _wait(app, win); pump(app)
    assert "morph" not in win.parts_panel.part(pid)
    sb.build_plan(copy.deepcopy(win.spec), win.st.ds)
    win.editor.undo(); _wait(app, win); pump(app)
    assert win.parts_panel.part(pid)["morph"] == {"from": key, "to": k2}  # (Undo brings both back)
    win.do_preview(); pump(app)
    assert not errs, errs


def test_window_edge_cases_for_chains(window, pdb, monkeypatch):
    """Odd side-chain text, a message's choice clicked after its part was deleted, locked parts, undo and redo."""
    app, win, errs = window
    from tomoreveal import gui_models as gm
    mid, key = _model_window(app, win, pdb, monkeypatch)
    win.select_structure(key); pump(app)
    for text in ("A:xx-", "Z:1-5", "  ", "A:9999", "B:3-1, , A"):
        win._side_le.setText(text); win._side_le.editingFinished.emit(); pump(app)
        win.do_preview(); pump(app)
    shots = win.spec["shots"]; pb = shots[1]
    for p in shots:
        p.pop("each", None)
    win.editor.commit(); pump(app)
    win.select_part(pb["id"]); pump(app); win.parts_panel.fill_details(pb["id"]); pump(app)
    win._part_chain_boxes[key][0][1].setChecked(False); pump(app)
    assert win.snack.more
    later = win.snack.more[0]
    win.editor.delete(pb["id"]); pump(app)
    later.click(); pump(app)  # (the part is gone: nothing happens, no error)
    win.editor.undo(); pump(app)
    # a locked part refuses every chain change
    pid = win.spec["shots"][1]["id"]; win.editor.set_lock(pid=pid, on=True); pump(app)
    before = copy.deepcopy(win.parts_panel.part(pid))
    gm.set_chains_hidden(win, pid, key, ["A", "B"]); gm.set_go(win, pid, key, "fly")
    gm.set_chain_look(win, pid, key, "A", opacity=0.2); gm.set_morph(win, pid, key, key)
    monkeypatch.setattr(gm, "ask_assembly", lambda w, chains, cur, kind: dict(kind=kind, order=["A"], gap=0.5, each=1.0, how="fly"))
    gm.set_assembly(win, pid, key, "assemble"); pump(app)
    assert win.parts_panel.part(pid) == before
    win.editor.set_lock(pid=pid, on=False); pump(app)
    # undo / redo of an assembly
    h = win.editor.history.pos
    gm.set_assembly(win, pid, key, "assemble"); pump(app)
    assert win.parts_panel.part(pid)["assemble"][key]["order"] == ["A"]
    win.editor.undo(); pump(app); assert "assemble" not in win.parts_panel.part(pid)
    win.editor.redo(); pump(app); assert win.parts_panel.part(pid)["assemble"][key]["order"] == ["A"]
    assert win.editor.history.pos == h + 1
    win.do_preview(); pump(app)
    assert not errs, errs


def test_saved_flipped_binned_and_locked_keep_the_new_settings(studio_with_model, tmp_path):
    import json
    from tomoreveal import parts as P, project
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m)
    spec = tr.default_spec(ds); spec["models"] = [m]
    a, b = sb.new_part("overview", seconds=1.0), sb.new_part("hold", seconds=2.0)
    b["chains_hidden"] = {key: ["A"]}; b["chains_go"] = {key: "sink"}
    b["assemble"] = {key: {"order": ["B"], "kind": "disassemble"}}; b["chain_look"] = {key: {"B": {"opacity": 0.5}}}
    b["morph"] = {"from": key, "to": "model:other#1"}
    spec["shots"] = [a, b]
    assert {"model_chains", "chain_moves", "model_morph"} <= set(project.requires_of(spec))
    for junk in JUNK:  # (a damaged part never stops the check)
        project.requires_of({"shots": [dict(b, chains_go=junk, assemble=junk, morph=junk, chain_look=junk)]})
    back = json.loads(json.dumps(spec))
    keys = ("chains_hidden", "chains_go", "assemble", "chain_look", "morph")
    assert {k: back["shots"][1][k] for k in keys} == {k: b[k] for k in keys}
    flipped = copy.deepcopy(spec); P.flip_spec(flipped, ds.shape, "z")
    binned = copy.deepcopy(spec); P.bin_spec(binned, 2, ds.shape)
    for s in (flipped, binned):
        assert {k: s["shots"][1][k] for k in keys} == {k: b[k] for k in keys}
    # a locked part: a change to its chains is put back
    old = copy.deepcopy(spec); old["shots"][1]["lock"] = True
    new = copy.deepcopy(old); new["shots"][1]["assemble"] = {key: {"order": ["A", "B"]}}; new["shots"][1]["chain_look"] = {}
    changed = edits.locked_changes(old, new)
    assert changed
    edits.put_back(old, new, changed)
    assert new["shots"][1]["assemble"] == b["assemble"] and new["shots"][1]["chain_look"] == b["chain_look"]


def test_the_methods_text_says_moves_and_morphs_are_illustrations():
    from tomoreveal import methods
    a = sb.new_part("hold"); a["assemble"] = {"model:x#1": {"order": ["A"]}}; a["morph"] = {"from": "model:x#1", "to": "model:y#1"}
    spec = {"models": [{"id": "x", "path": "/d/one.pdb"}, {"id": "y", "path": "/d/two.pdb"}], "shots": [a]}
    words = " ".join(methods._motion_words(spec))
    assert "illustrations, not measured" in words and "from one.pdb to two.pdb is a shape interpolation" in words
    assert methods._motion_words({"shots": [sb.new_part("hold")]}) == []


def _all_frames(app, win, step=6):
    """The playhead through the whole movie, a picture at each stop."""
    plan = sb.build_plan(copy.deepcopy(win.spec), win.st.ds)
    for i in range(0, len(plan.frames), step):
        win.timeline.set_frame(i); win.frame = i; win.do_preview(); pump(app, 2)
    return plan


def test_the_window_scrubs_plays_flips_bins_saves_and_reopens(window, pdb, monkeypatch, tmp_path):
    """Everything at once in the window: a morph, an assembly and hidden chains, then the volume flipped and binned
    and the project saved and opened again."""
    from PySide6 import QtCore
    app, win, errs = window
    from tomoreveal import gui_models as gm
    win.frame_store.limit_mb(0)
    mid, key = _model_window(app, win, pdb, monkeypatch)
    monkeypatch.setattr(gm, "ask_file", lambda w: write_pdb(str(tmp_path / "three.pdb"), chains=3, n=30))
    win.models_box.add_btn.click(); _wait(app, win); win.clicks.end(); pump(app)
    k2 = next(M.key_of(m) for m in M.models_of(win.spec) if M.key_of(m) != key)
    shots = win.spec["shots"]; p1, p2 = shots[0]["id"], shots[1]["id"]
    gm.set_morph(win, p1, key, k2); pump(app)
    monkeypatch.setattr(gm, "ask_assembly", lambda w, chains, cur, kind: dict(kind=kind, order=["B", "A"], gap=0.3, each=0.8, how="fly"))
    gm.set_assembly(win, p2, key, "assemble"); pump(app)
    gm.set_chains_hidden(win, p2, key, ["A"]); pump(app)
    want = {n: copy.deepcopy(win.parts_panel.part(p).get(n)) for p in (p1, p2) for n in ("morph", "assemble", "chains_hidden")}
    _all_frames(app, win)
    win.timeline.set_frame(0); win.start_play()
    t = QtCore.QElapsedTimer(); t.start()
    while t.elapsed() < 1500:
        app.processEvents()
    win.toggle_play() if getattr(win, "playing", False) else None; pump(app)
    for how in (lambda: win.flip_volume(("x",)), lambda: win.bin_volume(2)):
        loop = QtCore.QEventLoop(); how(); win.worker.finished.connect(loop.quit)
        if win.worker.isRunning():
            loop.exec()
        _wait(app, win); pump(app, 10)
        assert {n: win.parts_panel.part(p).get(n) for p in (p1, p2) for n in ("morph", "assemble", "chains_hidden")} == want
        plan = _all_frames(app, win, 12)
        assert any("mor" in f for f in plan.frames) and any("mfx" in f for f in plan.frames)
    path = str(tmp_path / "motion.tomoreveal")
    assert win.project.save_to(path)
    before = sb.build_plan(copy.deepcopy(win.spec), win.st.ds).frames
    win.project.open(path, ask=False); _wait(app, win); pump(app, 20); _wait(app, win)
    after = sb.build_plan(copy.deepcopy(win.spec), win.st.ds).frames
    keys = ("mch", "mfx", "mor")
    assert len(after) == len(before) and [{k: f.get(k) for k in keys} for f in after] == [{k: f.get(k) for k in keys} for f in before]
    _all_frames(app, win, 15)
    assert not errs, errs


def test_after_a_morph_the_first_model_stays_gone_in_the_flight_on():
    """A real session: in the flight into the next part the first model came back and faded out again."""
    a = sb.new_part("hold"); b = sb.new_part("hold")
    a["morph"] = {"from": "model:x#1", "to": "model:y#1"}
    frames = ([dict(part=a["id"], phase="main") for _ in range(10)] + [dict(part=a["id"], phase="pause")]
              + [dict(part=b["id"], phase="transition") for _ in range(5)] + [dict(part=b["id"], phase="main") for _ in range(5)])
    mo.morph_frames({"shots": [a, b]}, frames, 10)
    assert [f["mor"]["t"] for f in frames[:11]][-2:] == [1.0, 1.0]
    assert all(f.get("mor", {}).get("t") == 1.0 for f in frames[11:16])  # (the flight: still the second model only)
    assert all("mor" not in f for f in frames[16:])
