"""2026-12-16 (the user's list): a Photo button in the app bar; a close-up (a zoom into a model) turns and zooms with
the mouse; a model can be clipped (box / front half / thin slab, like ChimeraX's clip planes); chains of a model can
be hidden in some parts only; the eye of a locked part says so instead of failing."""
import copy

import numpy as np

import tomoreveal as tr
from tomoreveal import models as M
from tomoreveal import parts as P
from tomoreveal import storyboard as sb
from test_model_box_and_colour_parts import _wait
from test_model_box_drag_and_zoom import _model_window
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_chains_hidden_reach_the_frames_of_their_part_only():
    a, b = sb.new_part("overview", seconds=1.0), sb.new_part("hold", seconds=1.0)
    b["chains_hidden"] = {"model:x#1": ["B", "A", "A"], "bad": "no", "model:y#1": []}
    assert P.chains_hidden_in(b) == {"model:x#1": ["A", "B"]} and P.chains_hidden_in(a) == {}
    frames = [{"part": b["id"]}, {"part": b["id"], "card": True}]
    frames += [{"part": a["id"]} for _ in range(20)]
    from tomoreveal.frame_passes import part_chains
    part_chains({"shots": [b, a]}, frames)  # (the first part leaves them out at once; the next brings them back)
    assert [f.get("mch") for f in frames[:3]] == [{"model:x#1": ["A", "B"]}] * 3
    assert "mfx" in frames[8] and frames[-1].get("mch") is None and frames[-1].get("mfx") is None
    assert "mch" in sb.JSON_KEYS
    from tomoreveal import project
    assert project.FEATURES["model_chains"][1]({"shots": [b]}) and not project.FEATURES["model_chains"][1]({"shots": [a]})


def test_a_part_draws_a_model_without_its_hidden_chains(studio_with_model):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m); k = ds.id_of(key)
    assert set(np.unique(ds.meshes[k].point_data["chain"])) == {0, 1}  # (a placed model knows its chains)
    spec = tr.default_spec(ds); spec["models"] = [m]
    part = sb.new_part("overview", seconds=1.0); spec["shots"] = [part]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[-1]
    whole = st.ren.draw(f, spec, (320, 180)); n_all = st.ren.mesh_of(k).n_points
    part["chains_hidden"] = {key: ["A"]}
    g = sb.build_plan(copy.deepcopy(spec), ds).frames[-1]
    assert g["mch"] == {key: ["A"]}
    less = st.ren.draw(g, spec, (320, 180)); shown = st.ren.mesh_of(k)
    assert 0 < shown.n_points < n_all and set(np.unique(shown.point_data["chain"])) == {1}
    assert not np.array_equal(less, whole)
    part["chains_hidden"] = {key: ["A", "B"]}  # every chain hidden: nothing of it drawn, and no error
    st.ren.draw(sb.build_plan(copy.deepcopy(spec), ds).frames[-1], spec, (320, 180))
    assert st.ren.mesh_of(k).n_points == 0
    assert st.ren.draw(f, spec, (320, 180)) is not None and st.ren.mesh_of(k).n_points == n_all  # (the plain frame again)


def test_clip_cuts_cut_only_the_model(studio_with_model):
    from tomoreveal import gui_models as gm
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m); k = ds.id_of(key)
    b = ds.bbox[k]; lo = np.array([b[2].start, b[1].start, b[0].start], float); hi = np.array([b[2].stop - 1, b[1].stop - 1, b[0].stop - 1], float)
    box = gm.clip_cut("box", key, lo, hi, [0, 0, 1], ds.shape, "c")
    assert box["applies_to"] == [key] and box["shape"] == "box" and box["keep"] == "inside"
    assert box["box"]["z"] == [int(lo[2]), int(hi[2])]  # (around the model: it cuts nothing yet)
    slab = gm.clip_cut("slab", key, lo, hi, [0.1, 0.2, 1.0], ds.shape, "s")
    z0, z1 = slab["box"]["z"]; assert lo[2] < z0 < z1 < hi[2] and slab["box"]["x"] == box["box"]["x"]  # (thin across Z)
    half = gm.clip_cut("half", key, lo, hi, [0, 0, 1], ds.shape, "h")
    assert half["shape"] == "plane" and half["applies_to"] == [key] and half["within"]
    spec = tr.default_spec(ds); spec["models"] = [m]; spec["shots"] = [sb.new_part("overview", seconds=1.0)]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[-1]
    whole = st.ren.draw(f, spec, (320, 180))
    for c in (slab, half):
        spec["cuts"] = [c]
        g = sb.build_plan(copy.deepcopy(spec), ds).frames[-1]
        assert not np.array_equal(st.ren.draw(g, spec, (320, 180)), whole), c["name"]
    other = next(kk for kk in ds.classes if kk != k and ds.classes[kk]["kind"] != "model" and kk in ds.meshes)
    from tomoreveal import cuts as cm
    assert cm.applies(slab, key) and not cm.applies(slab, ds.classes[other]["key"])


def test_photo_button_and_the_eye_of_a_locked_part(window):
    app, win, errs = window
    b = win.app_bar.photo
    assert b.toolTip() and b.isCheckable()
    b.click(); pump(app)
    assert win.photo.on and win.photo_act.isChecked()
    win.photo.leave(); pump(app)
    assert not b.isChecked() and not win.photo.on
    # the eye of a locked part: a message, never an error
    from tomoreveal import gui_visibility as gv
    p = win.spec["shots"][0]; win.editor.lock_all(True); pump(app)
    key = next(iter(win.spec["classes"]))
    gv.set_hidden(win, p["id"], key, True); gv.set_opacity(win, p["id"], key, 0.5); pump(app)
    assert key not in (p.get("each") or {}) and key not in (p.get("opacity") or {})
    assert "locked" in win.msg_lbl.text()
    assert not errs, errs


def test_a_close_up_turns_and_zooms_with_the_mouse(window, pdb, monkeypatch):
    app, win, errs = window
    mid, key = _model_window(app, win, pdb, monkeypatch)
    win.editor.zoom_to_model(mid); _wait(app, win)
    p = next(q for q in win.spec["shots"] if q.get("swap"))
    win.select_part(p["id"]); pump(app)
    plan = win.timeline.canvas.plan; a, n = sb.main_range(plan, p["id"]); win.frame = a + n // 2; win.do_preview(); pump(app)
    from tomoreveal import gui_turn as gt
    assert gt.closeup_part(win) is p
    main = copy.deepcopy(win.spec["view"]); t0, az0 = float(p["tilt"]), float(p["view"]["az"])
    h = win.editor.history.pos
    win.nav.press(win.prev.frac(win.prev.rect().center()), _btn("left"), _mods(), win.prev.rect().center())
    from PySide6 import QtCore as QtC
    c = win.prev.rect().center(); win.nav.move(None, c + QtC.QPoint(60, 25)); win.nav.release(None, c); pump(app)
    q = win.parts_panel.part(p["id"])
    assert (abs(float(q["tilt"]) - t0) > 1 or abs(float(q["view"]["az"]) - az0) > 1 or q["view"].get("rot"))
    assert win.spec["view"] == main  # (the main view stays as it was)
    assert win.editor.history.pos == h + 1  # (one drag, one Undo step)
    z0 = float(q.get("zoom", 1.0)); win.nav.wheel(120, None); pump(app); win.editor.record_pending()
    assert float(win.parts_panel.part(p["id"])["zoom"]) > z0  # (the wheel zooms the close-up, no longer refused)
    win.editor.undo(); pump(app); win.editor.undo(); pump(app)
    r = win.parts_panel.part(p["id"])
    assert float(r["tilt"]) == t0 and float(r["view"]["az"]) == az0 and float(r.get("zoom", 1.0)) == z0
    assert not errs, errs


def test_clip_buttons_and_chain_ticks_in_the_window(window, pdb, monkeypatch):
    app, win, errs = window
    mid, key = _model_window(app, win, pdb, monkeypatch)
    pid = win.spec["shots"][0]["id"]; win.select_part(pid); pump(app)
    win.select_structure(key); pump(app)
    assert [b.text() for b in win._clip_btns] == ["Box", "Front half", "Thin slab"] and all(b.toolTip() for b in win._clip_btns)
    h = win.editor.history.pos
    win._clip_btns[2].click(); _wait(app, win)
    c = win.spec["cuts"][-1]
    assert c["applies_to"] == [key] and c["only_in"] == [pid] and win.selected_cut == c["id"] and win.editor.history.pos == h + 1
    # chain ticks in the part's settings (the model shown there)
    p = win.parts_panel.part(pid); p.pop("each", None); win.editor.commit(); pump(app)
    win.select_part(pid); pump(app); win.parts_panel.fill_details(pid); pump(app)
    boxes = win._part_chain_boxes[key]
    assert [cid for cid, _b in boxes] == ["A", "B"] and all(b.isChecked() and b.toolTip() for _c, b in boxes)
    boxes[0][1].setChecked(False); pump(app)
    assert win.parts_panel.part(pid)["chains_hidden"] == {key: ["A"]}
    from tomoreveal import gui_models as gm
    gm.remove(win, mid); _wait(app, win)
    assert "chains_hidden" not in win.parts_panel.part(pid)
    assert not errs, errs


def _btn(which):
    from PySide6 import QtCore as QtC
    return QtC.Qt.LeftButton if which == "left" else QtC.Qt.RightButton


def _mods():
    from PySide6 import QtCore as QtC
    return QtC.Qt.NoModifier
