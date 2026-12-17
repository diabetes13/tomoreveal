"""2026-12-17, Steps stage 3 (handoff/model-steps-plan.md): a chain's own colour and see-through change smoothly at the
start of a part (over a step's Change takes), and a part may colour a model its own way (by chain, by element ...),
dissolved between parts like its form."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import chain_moves as cm, frame_passes as fp, models as M, parts, project as pj, storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)


def _two(look_a, look_b, step=None, fps=10):
    a = sb.new_part("overview", seconds=3.0); b = sb.new_part("hold", seconds=3.0)
    if look_a:
        a["chain_look"] = look_a
    if look_b:
        b["chain_look"] = look_b
    if step:
        b["step"] = {"change": step}
    spec = {"shots": [a, b]}
    frames = [dict(part=a["id"], phase="main") for _ in range(30)] + [dict(part=b["id"], phase="main") for _ in range(30)]
    cm.chain_frames(spec, frames, fps)
    return frames[30:]


def test_a_chains_look_blends_into_the_next_parts():
    k = "model:x#1"
    after = _two(None, {k: {"A": {"opacity": 0.2, "colour": "#ff0000"}}}, step=2.0)
    assert "mfx" not in after[0]  # (the first frame: still as usual)
    q = [f["mfx"][k]["A"] for f in after[1:]]
    ops = [1.0 - v[1] for v in q]
    assert ops[0] > 0.95 and ops[19] == pytest.approx(0.2) and ops[17] > 0.2001 and ops == sorted(ops, reverse=True)  # over the 2 s change
    assert q[0][2] == "#ff0000" and q[0][3] < 0.05 and len(q[25]) == 3  # its colour comes in with it, then stays
    # one red, the next blue: the colour goes through the colours between
    after = _two({k: {"A": {"colour": "#ff0000"}}}, {k: {"A": {"colour": "#0000ff"}}})
    mid = after[int(cm.GO_SECONDS * 10 / 2)]["mfx"][k]["A"][2]
    assert mid not in ("#ff0000", "#0000ff") and int(mid[1:3], 16) > 0 and int(mid[5:7], 16) > 0
    assert after[-1]["mfx"][k]["A"] == ["fade", 0.0, "#0000ff"]
    # back to its usual look: it goes, then the chain is drawn with the model again
    after = _two({k: {"A": {"opacity": 0.3}}}, None)
    assert "mfx" in after[0] and "mfx" not in after[-1]
    assert cm.look_entry({}, {}, 0.5) is None


def test_a_part_colours_the_model_its_own_way(studio_with_model):
    st, m = studio_with_model; ds, ren = st.ds, st.ren; key = M.key_of(m)
    k = next(k for k in ds.classes if ds.classes[k]["kind"] == "model")
    spec = tr.default_spec(ds); spec["models"] = [copy.deepcopy(m)]
    ov = next(p for p in spec["shots"] if p["type"] == "overview")
    ov["look"] = {"model_colours": {key: {"colour": "rainbow", "chains": ["A"]}, "x": {"colour": "nope"}}}
    assert fp.model_colours_of(ov) == {key: {"colour": "rainbow", "chains": ["A"]}} and "model_forms" in pj.requires_of(spec)
    h = parts.new_part("hold", seconds=1.0); spec["shots"].insert(spec["shots"].index(ov) + 1, h)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    hf = [f for f in plan.frames if f.get("part") == h["id"]]
    assert all(f["lk"]["model_colours"] == {key: {"colour": "rainbow", "chains": ["A"]}} for f in hf)  # (the Hold keeps it)
    f = next(f for f in plan.frames if f.get("part") == ov["id"] and f["phase"] == "main")
    ren.surface_async = False
    ren.draw(dict(f, lk={}), spec, (320, 180)); plain = ren.mesh_of(k)
    ren.draw(f, spec, (320, 180)); own = ren.mesh_of(k)
    assert own is not plain and own.n_points == plain.n_points and np.allclose(own.points, plain.points)
    rgb = np.asarray(own.point_data["model_rgb"]); assert len(np.unique(rgb, axis=0)) > 10  # (a rainbow)
    dim = np.asarray(own.point_data["model_dim"]); assert dim.min() == 0.0 and dim.max() > 0.5  # (chain B greyed)
    assert "model_dim" not in plain.point_data
    ren.draw(f, spec, (320, 180)); assert ren.mesh_of(k) is own  # (made once)
    ren.draw(dict(f, lk={}, mfx={key: {"B": ["fade", 0.3, "#ff0000", 0.5]}}), spec, (320, 180))  # half way to red
    a = ren.chain_actors[(k, "B")]
    assert a.GetVisibility() and a.GetProperty().GetOpacity() == pytest.approx(0.7, abs=0.02)
    if "model_rgb" in a._src.point_data:  # (colours per point: mixed per point)
        mix = np.asarray(a._src.point_data["mix_rgb"], float); base = np.asarray(a._src.point_data["model_rgb"], float)
        assert np.allclose(mix[:, 0], 0.5 * base[:, 0] + 127.5, atol=1.5)
    else:  # (one colour: half way from the model's)
        c0 = np.asarray(ren.actors[k].GetProperty().GetColor())
        assert np.allclose(a.GetProperty().GetColor(), 0.5 * c0 + 0.5 * np.array([1.0, 0, 0]), atol=0.01)


pytest.importorskip("PySide6.QtCore")
from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def test_the_colour_row_of_a_part(window, pdb):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    m = M.new_model(pdb); win.spec["models"] = [m]; key = M.key_of(m)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); win.select_part(ov["id"]); pump(app)
    cc = win._part_colour_cbs[key]
    assert cc.currentData() is None and cc.findData("element") >= 0 and cc.toolTip()
    cc.setCurrentIndex(cc.findData("element")); cc.activated.emit(cc.currentIndex()); pump(app)
    assert fp.model_colours_of(win.parts_panel.part(ov["id"])) == {key: {"colour": "element"}}
    cc = win._part_colour_cbs[key]; cc.setCurrentIndex(0); cc.activated.emit(0); pump(app)
    assert not fp.model_colours_of(win.parts_panel.part(ov["id"]))
    assert not errs, errs
