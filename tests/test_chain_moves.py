"""2026-12-16 (the user's list): leftover close-ups of removed models; chains leaving and coming back between parts
(Fade / Fly away / Shrink / Sink, asked at once); a model put together or taken apart chain by chain in an order the
user chooses; close-ups zoom up to 50x (the view narrows past 4x)."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import chain_moves as cm
from tomoreveal import models as M
from tomoreveal import storyboard as sb
from test_model_box_and_colour_parts import _wait
from test_model_box_drag_and_zoom import _model_window
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def _frames(spec, fps=10):
    a, b = spec["shots"][:2]
    frames = [{"part": a["id"], "phase": "main"}] * 30 + [{"part": b["id"], "phase": "main"}] * 30
    frames = [dict(f) for f in frames]
    cm.chain_frames(spec, frames, fps)
    return frames


def test_a_chain_leaves_and_comes_back_the_chosen_way():
    a, b, c = sb.new_part("overview"), sb.new_part("hold"), sb.new_part("hold")
    b["chains_hidden"] = {"model:x#1": ["A"]}; b["chains_go"] = {"model:x#1": "shrink"}
    spec = {"shots": [a, b, c]}
    fr = _frames(spec)
    assert "mfx" not in fr[29] and "mch" not in fr[29]
    assert "mch" not in fr[30] and "mfx" not in fr[30]  # (its first frame: still in place)
    assert fr[31]["mfx"]["model:x#1"]["A"][0] == "shrink" and fr[31]["mfx"]["model:x#1"]["A"][1] < 0.05
    q = [f.get("mfx", {}).get("model:x#1", {}).get("A", [None, None])[1] for f in fr[30:45]]
    assert all(x is None or y is None or y >= x for x, y in zip(q, q[1:]))  # (it goes, steadily)
    assert fr[59]["mch"] == {"model:x#1": ["A"]} and "mfx" not in fr[59]
    assert cm.go_of(c, "model:x#1") == "fade" and cm.go_of(b, "model:x#1") == "shrink"
    # coming back in part c: gone -> in place
    frames = [dict(part=p["id"], phase="main") for p in (a, b, c) for _ in range(30)]
    cm.chain_frames(spec, frames, 10)
    assert frames[60]["mch"] == {"model:x#1": ["A"]} and frames[61]["mfx"]["model:x#1"]["A"][1] > 0.95 and "mfx" not in frames[89] and "mch" not in frames[89]


def test_assembly_in_the_chosen_order():
    a, b = sb.new_part("focus"), sb.new_part("hold")
    a["assemble"] = {"model:x#1": {"order": ["C", "A"], "gap": 1.0, "each": 1.0, "how": "fly"}, "bad": {"order": []}}
    assert list(cm.assembly_of(a)) == ["model:x#1"] and cm.assembly_seconds(cm.assembly_of(a)["model:x#1"]) == 2.0
    fr = _frames({"shots": [a, b]})
    assert set(fr[0]["mch"]["model:x#1"]) == {"A", "C"}  # (both still away at the start)
    assert "C" in fr[5]["mfx"]["model:x#1"] and "A" in fr[5]["mch"]["model:x#1"]  # (C first)
    assert "A" in fr[15]["mfx"]["model:x#1"] and "C" not in fr[15].get("mch", {}).get("model:x#1", [])
    assert "mfx" not in fr[29] and "mch" not in fr[29]  # (all in place)
    a["assemble"]["model:x#1"]["kind"] = "disassemble"
    fr = _frames({"shots": [a, b]})
    assert "mch" not in fr[0] and fr[29]["mch"]["model:x#1"] == ["A", "C"]


def test_placements_move_shrink_and_fade():
    M4, op = cm.placement("fade", 0.5, [0, 0, 0], [10, 0, 0], 20)
    assert np.allclose(M4, np.eye(4)) and op == 0.5
    M4, op = cm.placement("shrink", 0.5, [0, 0, 0], [10, 0, 0], 20)
    assert np.allclose(M4[:3, :3], 0.5 * np.eye(3)) and np.allclose(M4[:3, :3] @ [10, 0, 0] + M4[:3, 3], [10, 0, 0])
    M4, op = cm.placement("fly", 1.0, [0, 0, 0], [10, 0, 0], 20)
    assert (M4[:3, :3] @ [10, 0, 0] + M4[:3, 3])[0] > 30 and op == 0.0
    M4, _op = cm.placement("fly", 0.0, [0, 0, 0], [10, 0, 0], 20); assert np.allclose(M4, np.eye(4))


def test_the_renderer_moves_chains_on_their_own(studio_with_model):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m); k = ds.id_of(key)
    spec = tr.default_spec(ds); spec["models"] = [m]
    a = sb.focus_shot({"items": [{"structure": key, "component": None}]}, "M", motion="none", seconds=4.0)
    a["assemble"] = {key: {"order": ["A", "B"], "kind": "assemble"}}
    spec["shots"] = [a]
    plan = sb.build_plan(copy.deepcopy(spec), ds); s0, n = sb.main_range(plan, a["id"])
    f = next(f for f in plan.frames[s0:] if (f.get("mfx") or {}).get(key, {}).get("A"))
    st.ren.draw(f, spec, (320, 180))
    acts = [x for (kk, c), x in st.ren.chain_actors.items() if kk == k and x.GetVisibility()]
    shown = st.ren.mesh_of(k)  # (the model without its moving chains: B waits, A flies on its own actor)
    assert acts and (shown.n_points == 0 or 0 not in set(np.unique(shown.point_data["chain"])))
    end = plan.frames[s0 + n - 1]; assert "mfx" not in end
    st.ren.draw(end, spec, (320, 180))
    assert not any(x.GetVisibility() for x in st.ren.chain_actors.values())
    assert set(np.unique(st.ren.mesh_of(k).point_data["chain"])) == {0, 1}


@pytest.mark.parametrize("own", [False, True])
def test_several_coloured_chains_fly_at_once(studio_with_model, own):
    """2026-12-25: with a model coloured by chain the second chain in the air stopped the movie ('vtkTypeUInt8Array'
    object has no attribute 'n_points'): the first one's colours had taken the place of the model it is cut out of."""
    st, m = studio_with_model; ds = st.ds; m["look"]["colour"] = "chain"
    st.set_models([m], None); ds = st.ds; key = M.key_of(m); k = ds.id_of(key); st.ensure_renderer()
    assert "model_rgb" in ds.meshes[k].point_data
    spec = tr.default_spec(ds); spec["models"] = [m]
    a = sb.focus_shot({"items": [{"structure": key, "component": None}]}, "M", motion="none", seconds=4.0)
    a["assemble"] = {key: {"order": ["A", "B"], "kind": "assemble", "gap": 0.1}}
    if own:
        a["chain_look"] = {key: {"A": {"colour": "#ff0000"}}}
    spec["shots"] = [a]
    f = next(f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if len((f.get("mfx") or {}).get(key, {})) == 2
             and all(v[1] < 0.6 for v in f["mfx"][key].values()))
    st.ren.draw(f, spec, (320, 180)); st.ren.draw(f, spec, (320, 180))
    acts = {c: x for (kk, c), x in st.ren.chain_actors.items() if kk == k and x.GetVisibility()}
    assert set(acts) == {"A", "B"} and acts["A"]._src is not acts["B"]._src


def test_deep_zoom_narrows_the_view_past_4x(studio_with_model):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m)
    spec = tr.default_spec(ds); spec["models"] = [m]
    p = sb.focus_shot({"items": [{"structure": key, "component": None}]}, "M", motion="none", seconds=2.0)
    spec["shots"] = [p]
    poses = {}
    for z in (4.0, 20.0):
        p["zoom"] = z; plan = sb.build_plan(copy.deepcopy(spec), ds); s0, n = sb.main_range(plan, p["id"])
        poses[z] = plan.frames[s0 + n // 2]["pose"]
    assert poses[20.0]["dist"] == pytest.approx(poses[4.0]["dist"]) and poses[20.0]["fov"] < float(spec["style"].get("fov", 30)) / 4
    assert "fov" not in poses[4.0]
    st.ren.draw(plan.frames[s0 + n // 2], spec, (320, 180))  # (draws)


def test_leftover_closeups_are_offered_for_removal(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_models as gm
    gone = sb.focus_shot({"class": "model:deadbeef#1"}, "Old", motion="none")
    win.spec["shots"][0]["each"] = {"model:deadbeef#1": "hide"}
    win.spec["shots"].append(gone); win.editor.commit(); pump(app)
    parts, keys = gm.orphans(win.spec)
    assert parts == [gone["id"]] and keys == {"model:deadbeef#1"}
    gm.offer_tidy(win); assert "no longer in the project" in win.msg_lbl.text()
    n = len(win.spec["shots"]); assert gm.tidy(win) == 1
    assert len(win.spec["shots"]) == n - 1 and gm.orphans(win.spec) == ([], set())
    win.editor.undo(); pump(app); assert len(win.spec["shots"]) == n
    assert not errs, errs


def test_hiding_a_chain_asks_how_and_put_together(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_models as gm
    mid, key = _model_window(app, win, pdb, monkeypatch)
    shots = win.spec["shots"]; pa, pb = shots[0], shots[1]
    for p in (pa, pb):
        p.pop("each", None)
    win.editor.commit(); pump(app)
    win.select_part(pb["id"]); pump(app); win.parts_panel.fill_details(pb["id"]); pump(app)
    boxes = win._part_chain_boxes[key]; boxes[0][1].setChecked(False); pump(app)
    assert win.parts_panel.part(pb["id"])["chains_hidden"] == {key: ["A"]}
    assert "leaves at the start of part 2" in win.msg_lbl.text()
    texts = [b.text() for b in win.snack.more]; assert texts == ["Fly away", "Shrink", "Sink"] and win.snack.action.text() == "Fade"
    win.snack.more[0].click(); pump(app)
    assert win.parts_panel.part(pb["id"])["chains_go"] == {key: "fly"}
    win.parts_panel.fill_details(pb["id"]); pump(app)
    assert win._chains_go_cb.currentData() == "fly"
    # put together, in the order chosen
    monkeypatch.setattr(gm, "ask_assembly", lambda w, chains, cur, kind: dict(kind=kind, order=["B", "A"], gap=0.5, each=1.0, how="fly"))
    pb["seconds"] = 1.0; win.editor.commit(); win.parts_panel.fill_details(pb["id"]); pump(app)
    win._assembly_acts[0].trigger(); pump(app)
    a = win.parts_panel.part(pb["id"])["assemble"][key]
    assert a["order"] == ["B", "A"] and a["kind"] == "assemble"
    from tomoreveal.chain_moves import ASSEMBLE_REST
    assert win.parts_panel.part(pb["id"])["seconds"] == pytest.approx(0.5 + 1.0 + ASSEMBLE_REST)  # (the part fits it)
    assert win._assembly_btn.text() == "Assembly" and win._assembly_btn.toolTip()
    assert [b.text() for b in win._assembly_acts] == ["Put together…", "Take apart…", "Stop"] and all(b.toolTip() for b in win._assembly_acts)
    win._assembly_acts[2].trigger(); pump(app)
    assert "assemble" not in win.parts_panel.part(pb["id"])
    assert not errs, errs


def test_chimerax_looks_each_chain_its_own_way_and_side_chains(pdb):
    from tomoreveal import model_detail as D
    mf = M.read(pdb)
    assert mf.resnum is not None and mf.resnum.min() >= 1
    assert M.parse_residues("A:40-60, B:12, 7, x:y") == [{"chain": "A", "from": 40, "to": 60}, {"chain": "B", "from": 12, "to": 12},
                                                         {"chain": None, "from": 7, "to": 7}]
    assert M.residues_text(M.parse_residues("A:60-40, 7")) == "A:40-60, 7"
    sel = M.residue_atoms(mf, M.parse_residues("A:10-12"))
    assert sel.sum() == 9 and set(mf.chain[sel]) == {0}
    look = {"chain_draw": {"A": "cartoon", "B": "hidden"}}
    assert D.close_of(look, "atoms")[0] == "mix" and D.close_of({}, "atoms")[0] == "same"
    mesh = D.close_mesh(mf, "mix", look)
    assert set(np.unique(mesh.point_data["chain"])) == {0}  # (B hidden close up)
    both = D.close_mesh(mf, "cartoon", {"sticks_for": M.parse_residues("B:5-8")})
    assert both.n_points > D.close_mesh(mf, "cartoon", {}).n_points
    ch, num, name, at = M.residue_at(mf, mf.atoms[200])
    assert ch in mf.chains and num == int(mf.resnum[200]) and len(at) == 3


def test_a_chain_see_through_and_coloured_in_one_part(studio_with_model):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m); k = ds.id_of(key)
    spec = tr.default_spec(ds); spec["models"] = [m]
    p = sb.new_part("overview", seconds=1.0); p["chain_look"] = {key: {"B": {"opacity": 0.4, "colour": "#FF0000"}, "A": {"opacity": 2}}}
    assert cm.chain_look_of(p) == {key: {"B": {"opacity": 0.4, "colour": "#ff0000"}}}
    spec["shots"] = [p]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[-1]
    assert f["mfx"] == {key: {"B": ["fade", 0.6, "#ff0000"]}}
    st.ren.draw(f, spec, (320, 180))
    a = st.ren.chain_actors[(k, "B")]
    assert a.GetVisibility() and a.GetProperty().GetOpacity() == pytest.approx(0.4, abs=0.02)
    assert a.GetProperty().GetColor() == pytest.approx((1.0, 0.0, 0.0))


def test_one_model_morphs_into_another(studio_with_model, tmp_path):
    from tomoreveal import morph as mo
    st, m = studio_with_model; ds = st.ds
    other = M.new_model(write_pdb(str(tmp_path / "three.pdb"), chains=3, n=30))
    other["place"] = M.put_at([float(v) + 20 for v in m["place"]["centre"]], {})
    st.set_models([m, other], ds.vox, log=lambda *a: None); ds = st.ds
    ka, kb = M.key_of(m), M.key_of(other)
    spec = tr.default_spec(ds); spec["models"] = [m, other]
    p = sb.new_part("overview", seconds=3.0); p["morph"] = {"from": ka, "to": kb}
    assert mo.morph_of(p)["at"] == list(mo.MORPH_AT) and mo.morph_of({"morph": {"from": ka, "to": ka}}) is None
    spec["shots"] = [p]
    plan = sb.build_plan(copy.deepcopy(spec), ds); s0, n = sb.main_range(plan, p["id"])
    ts = [f["mor"]["t"] for f in plan.frames[s0:s0 + n]]
    assert ts[0] == 0.0 and ts[-1] == 1.0 and all(b >= a for a, b in zip(ts, ts[1:]))
    mid = plan.frames[s0 + n // 2]
    st.ren.draw(mid, spec, (320, 180))
    a = st.ren.morph_actor; A, B = st.ren.actors[ds.id_of(ka)], st.ren.actors[ds.id_of(kb)]
    assert a.GetVisibility() and not A.GetVisibility() and not B.GetVisibility()
    mm = st.ren._morph[2]; c = np.array(mm.at(0.5).bounds).reshape(3, 2).mean(1)
    assert np.linalg.norm(c - (mm.ca + mm.cb) / 2) < 0.25 * np.linalg.norm(mm.cb - mm.ca) + 2  # (half way between them)
    st.ren.draw(plan.frames[s0 + n - 1], spec, (320, 180))
    assert not a.GetVisibility() and B.GetVisibility() and not A.GetVisibility()


def test_side_chains_label_and_part_chain_looks_in_the_window(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_models as gm
    mid, key = _model_window(app, win, pdb, monkeypatch)
    win.select_structure(key); pump(app)
    t = win._chain_table; assert set(t.draws) == {"A", "B"}
    cb = t.draws["B"]; cb.setCurrentIndex(cb.findData("cartoon")); cb.activated.emit(cb.currentIndex()); pump(app)
    assert M.find(win.spec, mid)["look"]["chain_draw"] == {"B": "cartoon"}
    win.select_structure(key); pump(app)
    win._side_le.setText("A:5-9"); win._side_le.editingFinished.emit(); pump(app)
    assert M.find(win.spec, mid)["look"]["sticks_for"] == [{"chain": "A", "from": 5, "to": 9}]
    assert win._label_res_btn.toolTip()
    pid = win.spec["shots"][1]["id"]; win.spec["shots"][1].pop("each", None); win.editor.commit(); pump(app)
    win.select_part(pid); pump(app); win.parts_panel.fill_details(pid); pump(app)
    op, sw = win._part_chain_looks[(key, "A")]
    op.setValue(30); pump(app)
    assert win.parts_panel.part(pid)["chain_look"] == {key: {"A": {"opacity": 0.3}}}
    monkeypatch.setattr(gm, "ask_colour", lambda w, start: "#00ff00")
    win.parts_panel.fill_details(pid); pump(app)
    op, sw = win._part_chain_looks[(key, "A")]; sw.click(); pump(app)
    assert win.parts_panel.part(pid)["chain_look"][key]["A"] == {"opacity": 0.3, "colour": "#00ff00"}
    assert not errs, errs


def test_the_morph_row_in_a_part(window, pdb, monkeypatch, tmp_path):
    app, win, errs = window
    from tomoreveal import gui_models as gm
    mid, key = _model_window(app, win, pdb, monkeypatch)
    other = write_pdb(str(tmp_path / "three.pdb"), chains=3, n=30)
    monkeypatch.setattr(gm, "ask_file", lambda w: other)
    win.models_box.add_btn.click(); _wait(app, win); win.clicks.end(); pump(app)
    k2 = next(M.key_of(m) for m in M.models_of(win.spec) if M.key_of(m) != key)
    shots = win.spec["shots"]; pid = shots[1]["id"]
    win.select_part(pid); pump(app); win.parts_panel.fill_details(pid); pump(app)
    a, b = win._morph_cbs; assert a.toolTip() and b.toolTip() and not b.isEnabled()
    h = win.editor.history.pos
    a.setCurrentIndex(a.findData(key)); a.activated.emit(a.currentIndex()); pump(app)
    p = win.parts_panel.part(pid)
    assert p["morph"] == {"from": key, "to": k2} and win.editor.history.pos == h + 1
    assert (shots[0].get("each") or {}).get(k2) == "hide" and key not in (p.get("each") or {}) and k2 not in (p.get("each") or {})
    assert all((q.get("each") or {}).get(key) == "hide" for q in shots[2:] if q.get("on", True) and not q.get("lock"))
    a, b = win._morph_cbs; a.setCurrentIndex(0); a.activated.emit(0); pump(app)
    assert "morph" not in win.parts_panel.part(pid)
    assert not errs, errs
