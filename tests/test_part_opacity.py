"""2026-12-13: a structure see-through in some parts only (`part["opacity"]` = {structure key: share of its opacity in
the movie}): frames "pop", faded at the part's edges like hiding; the renderer multiplies it in; Movie step boxes."""
import numpy as np

import tomoreveal as tr
from tomoreveal import frame_passes, parts, project, storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def spec_with(ds, share):
    spec = tr.default_spec(ds); key = next(iter(spec["classes"]))
    part = next(p for p in spec["shots"] if p["type"] == "overview")
    part["opacity"] = {key: share}
    return spec, key, part


def test_opacity_in_keeps_only_real_values():
    assert parts.opacity_in({"opacity": {"a": 0.3, "b": 1.0, "c": 2.0, "d": -1, "e": "x", "f": True, "g": float("nan")}}) \
        == {"a": 0.3, "d": 0.0}
    assert parts.opacity_in({}) == {} and parts.opacity_in(None) == {}


def test_frames_carry_the_share_in_that_part_only_and_fade_at_its_edges(studio):
    ds = studio.ds; plain = sb.build_plan(tr.default_spec(ds), ds).frames
    assert not any("pop" in f for f in plain)  # without it: plans unchanged
    spec, key, part = spec_with(ds, 0.25)
    frames = sb.build_plan(spec, ds).frames
    mine = [f for f in frames if f.get("part") == part["id"] and f["phase"] == "main"]
    assert mine and all(f["pop"][key] == 0.25 for f in mine[len(mine) // 4: -len(mine) // 4])
    vals = [(f.get("pop") or {}).get(key, 1.0) for f in frames]
    assert vals[0] == 1.0 and min(vals) == 0.25
    steps = np.abs(np.diff(vals)); n = round(sb.HIDE_FADE * spec["output"]["fps"])
    assert steps.max() <= 0.75 / n + 1e-3  # a ramp, not a jump
    others = [f for f in frames if f.get("part") not in (part["id"], None) and f["phase"] == "main"]
    assert any(key not in (f.get("pop") or {}) for f in others)
    assert len(frames) == len(plain) and [f["k"] for f in frames] == [f["k"] for f in plain]


def test_state_key_and_project_feature():
    a = dict(pose=dict(c=[0, 0, 0], tilt=0, az=0, dist=1), others="grey", k=0, reveal=True, slice=1, e=0, target=None, caption="")
    assert sb.state_key(a) != sb.state_key(dict(a, pop={"x": 0.5})) and sb.state_key(a) == sb.state_key(dict(a, pop={}))
    assert "part_opacity" in project.requires_of({"shots": [{"opacity": {"x": 0.5}}]})
    assert "part_opacity" not in project.requires_of({"shots": [{}]})


def test_ramp_is_the_old_moving_average():
    t = np.zeros((20, 1)); t[8:14] = 1
    r = frame_passes.ramp(t, 4)
    assert r[0, 0] == 0 and r[11, 0] == 1 and 0 < r[7, 0] < 1 and frame_passes.ramp(t, 1) is t


def test_the_part_draws_the_structure_see_through(studio, needs_3d):
    ds = studio.ds; ren = studio.ren
    spec, key, part = spec_with(ds, 0.2)
    f = next(f for f in sb.build_plan(spec, ds).frames if f.get("part") == part["id"] and (f.get("pop") or {}).get(key) == 0.2)
    kk = next(k for k in ren.actors if ds.classes[k]["key"] == key)
    ren.draw(f, spec, (320, 180)); op = ren.actors[kk].GetProperty().GetOpacity()
    ren.draw(dict(f, pop=None), spec, (320, 180)); full = ren.actors[kk].GetProperty().GetOpacity()
    assert abs(op - 0.2 * full) < 1e-6 and full > 0.5


def test_movie_step_box_sets_it_for_the_selected_part(window):
    app, win, errs = window
    eyes = win.part_eyes
    win.selected_part = None; pump(app)
    assert all(not e["op"].isEnabled() for e in eyes.eyes.values())
    pid = win.spec["shots"][1]["id"]; win.select_part(pid); pump(app)
    k, e = next(iter(eyes.eyes.items()))
    assert e["op"].isEnabled() and e["op"].value() == 100
    e["op"].setValue(40); pump(app); win.editor.record()  # (settled: one undo step)
    assert win.parts_panel.part(pid)["opacity"] == {k: 0.4} and win.spec["classes"][k].get("opacity", 1.0) == 1.0
    other = win.spec["shots"][0]["id"]; win.select_part(other); pump(app)
    assert eyes.eyes[k]["op"].value() == 100
    win.select_part(pid); pump(app); assert eyes.eyes[k]["op"].value() == 40
    eyes.eyes[k]["op"].setValue(100); pump(app); win.editor.record()
    assert "opacity" not in win.parts_panel.part(pid)
    win.editor.undo(); pump(app)
    assert win.parts_panel.part(pid)["opacity"] == {k: 0.4} and eyes.eyes[k]["op"].value() == 40
    assert not errs, errs
