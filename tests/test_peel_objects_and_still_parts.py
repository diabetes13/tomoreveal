"""2026-12-17, the user: "can i have peel away for objects that i click" and "the default for all modes should be hold
still not wiggle". Objects clicked fade away (object move kind "fade") and stay gone; new close-ups hold still."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import objects as ob, project as pj
from tomoreveal import storyboard as sb


def _main(plan, pid):
    return [f for f in plan.frames if f.get("part") == pid and f["phase"] == "main"]


def test_clicked_objects_peel_away_and_stay_gone(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    spec = tr.default_spec(ds)
    a = sb.new_part("overview", motion="none", seconds=3.0); b = sb.new_part("overview", motion="none", seconds=1.0)
    a["object_move"] = dict(ob.new_move([(kv, 1)], kind="fade"), back=False); spec["shots"] = [a, b]
    plan = sb.build_plan(copy.deepcopy(spec), ds); m = _main(plan, a["id"])
    g = [f["om"]["fade"] for f in m]
    assert g[0] == 0.0 and g[-1] == pytest.approx(1.0) and all(y >= x for x, y in zip(g, g[1:]))
    assert np.allclose(m[0]["om"]["R"], np.eye(3)) and "t" not in m[0]["om"] and "ex" not in m[0]["om"]
    assert all(f["om"]["fade"] == pytest.approx(1.0) for f in plan.frames if f.get("part") == b["id"])  # stays gone
    assert "object_fade" in pj.requires_of(spec)
    a["object_move"]["back"] = True
    plan = sb.build_plan(copy.deepcopy(spec), ds); g = [f["om"]["fade"] for f in _main(plan, a["id"])]
    assert max(g) == pytest.approx(1.0) and g[-1] == pytest.approx(0.0, abs=1e-6)
    assert all("om" not in f for f in plan.frames if f.get("part") == b["id"])


def test_a_peeling_object_is_drawn_fading(studio):
    ds, ren = studio.ds, studio.ren; kv = next(k for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=3.0); spec["shots"] = [p]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[5]
    base = ren.draw(f, spec, (320, 200))
    p["object_move"] = ob.new_move([(ds.classes[kv]["key"], 1)], kind="fade")
    g = _main(sb.build_plan(copy.deepcopy(spec), ds), p["id"])
    half = ren.draw(g[len(g) // 2], spec, (320, 200)); act = ren.comp_actors[(kv, 1)]
    assert act.GetVisibility() and 0.05 < act.GetProperty().GetOpacity() < 0.95
    gone = ren.draw(g[-1], spec, (320, 200))
    assert not act.GetVisibility() and not np.array_equal(gone, base) and not np.array_equal(half, gone)
    assert np.array_equal(ren.draw(f, spec, (320, 200)), base)  # and back as before
    p["object_move"] = ob.new_move([(ds.classes[kv]["key"], None)], kind="fade")  # a whole structure (Shift-click)
    g = _main(sb.build_plan(copy.deepcopy(spec), ds), p["id"])
    ren.draw(g[-1], spec, (320, 200))
    assert not ren.actors[kv].GetVisibility()
    assert np.array_equal(ren.draw(f, spec, (320, 200)), base)


from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def test_new_close_ups_hold_still_and_peel_away_takes_clicked_objects(window, monkeypatch):
    import tomoreveal.gui_movie as gm
    from tomoreveal import gui_clicks as clk
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    ds = win.st.ds; kv = next(k for k in ds.meshes if ds.classes[k]["name"] == "vesicles"); key = ds.classes[kv]["key"]
    win.editor.add_closeup(key, "vesicles"); pump(app)
    p = win.spec["shots"][-1]
    assert p["type"] == "focus" and p["motion"] == "none"
    frames = [f for f in sb.build_plan(win.spec, ds).frames if f.get("part") == p["id"] and f["phase"] == "main"]
    assert len({(round(f["pose"]["az"], 6), round(f["pose"]["tilt"], 6), round(f["pose"]["dist"], 6)) for f in frames}) == 1
    monkeypatch.setattr(gm, "ask_cut_open", lambda w, structures=None, peel=False: {"key": gm.CLICK_OBJECTS, "kind": None, "opens": None})
    win.editor.peel_away(); pump(app)
    part = win.spec["shots"][-1]; mode = win.clicks.mode
    assert isinstance(mode, clk.MoveObjects) and "fade away" in mode.text(win)
    monkeypatch.setattr(clk, "_pick", lambda w, fx, fy: {"class": key, "component": 1, "name": "vesicles"})
    win.clicks.click(0.5, 0.5); pump(app)
    om = win.parts_panel.part(part["id"])["object_move"]
    assert om["move"]["kind"] == "fade" and om["items"] == [{"structure": key, "component": 1}] and om["back"] is False
    assert "fade away" in win.msg_lbl.text()
    win.clicks.end(); pump(app)
    assert not errs, errs
