"""2026-12-17 Steps, stage 1 (handoff/model-steps-plan.md): a step starts where the part before ends and moves smoothly
to a camera of its own, keeping the close-up's look; in the window Next step makes one and the mouse moves its camera."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import camera, parts, project as pj, storyboard as sb
from tomoreveal.storyboard import Framer


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def _fr(ds):
    return Framer(ds.shape, 16 / 9, 30.0, False)


def _cam(fr, p):
    pos, foc, up, _, _ = camera.pose_camera(fr, p)
    return np.concatenate([pos, foc, up / np.linalg.norm(up)])


def _zoomed_in(ds):
    spec = parts.default_spec(ds); keys = list(spec["classes"])
    f = parts.new_part("focus", target={"items": [{"structure": keys[1], "component": 1}]}, motion="none",
                       push={"on": True, "start": 0.3, "end": 1.6})
    spec["shots"] = spec["shots"][:3] + [f]
    return spec, f


def _of(frames, pid, phase=None):
    return [x for x in frames if x.get("part") == pid and (phase is None or x["phase"] == phase)]


def test_a_step_starts_where_the_part_ends_and_moves_to_its_camera(ds):
    fr = _fr(ds); spec, f = _zoomed_in(ds)
    end = _of(sb.build_plan(spec, ds).frames, f["id"], "main")[-1]
    s1 = parts.new_step(f, parts.camera_json(fr, end["pose"])); spec["shots"].append(s1)
    frames = sb.build_plan(copy.deepcopy(spec), ds).frames
    a = _of(frames, s1["id"])
    assert a[0]["phase"] == "main"  # nothing to change: no flight
    assert np.allclose(_cam(fr, a[0]["pose"]), _cam(fr, end["pose"]), atol=1e-3) and a[0]["e"] == 1.0
    assert parts.part_name(s1) == "Step" and "steps" in pj.requires_of(spec)
    # a second step looks from the side and closer: the change is gentle and ends exactly there
    from tomoreveal.gui_steps import turned, zoomed
    s2 = parts.new_step(s1, zoomed(turned(s1["step_camera"], 150, -60), 1.5)); spec["shots"].append(s2)
    frames = sb.build_plan(copy.deepcopy(spec), ds).frames
    mn = _of(frames, s2["id"], "main"); i0 = next(i for i, x in enumerate(frames) if x is mn[0])
    ch = [x for x in frames[:i0] if x.get("part") == s2["id"]]  # (not the flight back at the movie's end)
    assert len(ch) == round(30 * parts.STEP_CHANGE) and len(mn) == round(30 * parts.STEP_HOLD)
    want = _cam(fr, parts.step_camera(s2, fr))
    assert np.allclose(_cam(fr, mn[0]["pose"]), want, atol=1e-3) and np.allclose(_cam(fr, mn[-1]["pose"]), want, atol=1e-3)
    assert np.allclose(_cam(fr, ch[0]["pose"]), _cam(fr, _of(frames, s1["id"], "main")[-1]["pose"]), atol=0.5)  # (no jump)
    steps = [float(np.linalg.norm(_cam(fr, x["pose"])[:3] - _cam(fr, y["pose"])[:3])) for x, y in zip(ch, ch[1:])]
    assert steps[0] < steps[len(steps) // 2] and steps[-1] < steps[len(steps) // 2]  # gently at both ends
    assert all(x["e"] == 1.0 and x.get("target") for x in ch + mn)  # the close-up's look stays
    s2["step"] = {"change": 0}
    frames = sb.build_plan(copy.deepcopy(spec), ds).frames
    mn = _of(frames, s2["id"], "main")
    assert frames[next(i for i, x in enumerate(frames) if x is mn[0]) - 1]["part"] != s2["id"]  # a cut


def test_steps_follow_a_flip_and_half_size(ds):
    fr = _fr(ds); spec, f = _zoomed_in(ds)
    end = _of(sb.build_plan(spec, ds).frames, f["id"], "main")[-1]
    s = parts.new_step(f, parts.camera_json(fr, end["pose"])); spec["shots"].append(s)
    c0 = list(s["step_camera"]["c"])
    flipped = parts.flip_spec(copy.deepcopy(spec), ds.shape, "x")
    assert flipped["shots"][-1]["step_camera"]["c"][0] == pytest.approx(ds.shape[2] - 1 - c0[0])
    half = parts.bin_spec(copy.deepcopy(spec), 0.5)
    assert half["shots"][-1]["step_camera"]["c"] == pytest.approx([v * 0.5 for v in c0])
    assert half["shots"][-1]["step_camera"]["scale"] == pytest.approx(s["step_camera"]["scale"] * 0.5)
    bad = copy.deepcopy(spec); bad["shots"][-1]["step_camera"] = {"c": "x"}
    sb.build_plan(bad, ds)  # (a damaged camera never stops the movie)


from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def test_next_step_and_the_mouse_move_the_steps_camera(window):
    from PySide6 import QtCore
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    win.frame_store.limit_mb(0)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); win.select_part(ov["id"]); pump(app)
    assert win.editor.step_btn.isEnabled()
    h = win.editor.history.pos
    pid = win.editor.next_step(); pump(app)
    step = win.parts_panel.part(pid)
    assert step["type"] == "hold" and step.get("step_camera") and win.editor.history.pos == h + 1
    assert win.timeline.canvas.plan.frames[win.frame]["part"] == pid and "Changing step" in win.prev.note.text()
    assert win.view_source() is step
    cam0 = dict(step["step_camera"])
    nav = win.nav; P = QtCore.QPointF
    assert nav.press((0.5, 0.5), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, P(100, 100))
    nav.move((0.6, 0.5), P(180, 120)); nav.release((0.6, 0.5), P(180, 120)); pump(app)
    step = win.parts_panel.part(pid)
    assert step["step_camera"]["pos"] != cam0["pos"] and step["step_camera"]["c"] == cam0["c"]
    assert win.editor.history.pos == h + 2  # (one drag, one Undo step; the movie's own view is left alone)
    d0 = np.linalg.norm(np.subtract(step["step_camera"]["pos"], step["step_camera"]["c"]))
    nav.wheel(120, (0.5, 0.5)); pump(app)
    step = win.parts_panel.part(pid)
    assert np.linalg.norm(np.subtract(step["step_camera"]["pos"], step["step_camera"]["c"])) < d0 * 0.95
    win.editor.undo(); pump(app)
    assert np.linalg.norm(np.subtract(win.parts_panel.part(pid)["step_camera"]["pos"], win.parts_panel.part(pid)["step_camera"]["c"])) == pytest.approx(d0, rel=1e-3)
    assert not errs, errs


def test_the_view_cube_turns_the_step_on_screen_not_the_movie(window):
    """2026-12-18 (the user: the view cube moved the whole scene): on a step the cube's arrows and faces turn that
    step's own camera; the movie's main view stays."""
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app); win.frame_store.limit_mb(0)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); win.select_part(ov["id"]); pump(app)
    pid = win.editor.next_step(); pump(app)
    main = copy.deepcopy(win.spec["view"]); cam0 = dict(win.parts_panel.part(pid)["step_camera"]); h = win.editor.history.pos
    win.nav.turn_by(30, 0); pump(app)
    cam1 = win.parts_panel.part(pid)["step_camera"]
    assert win.spec["view"] == main and cam1["pos"] != cam0["pos"] and cam1["c"] == cam0["c"]
    d0 = np.linalg.norm(np.subtract(cam0["pos"], cam0["c"])); d1 = np.linalg.norm(np.subtract(cam1["pos"], cam1["c"]))
    assert d1 == pytest.approx(d0, rel=1e-3) and win.editor.history.pos == h + 1
    win.nav.look_along([0, 0, 1.0]); pump(app)
    cam2 = win.parts_panel.part(pid)["step_camera"]; b = np.subtract(cam2["pos"], cam2["c"])
    assert b[2] == pytest.approx(d0, rel=1e-3) and win.spec["view"] == main
    assert not errs, errs


def test_a_step_rocks_spins_or_turns_around_what_it_looks_at(ds):
    """2026-12-18 (the user): a step's camera may rock, spin or turn (after its change), keeping its distance."""
    from tomoreveal import moves
    fr = _fr(ds); spec, f = _zoomed_in(ds)
    end = _of(sb.build_plan(spec, ds).frames, f["id"], "main")[-1]
    s = parts.new_step(f, parts.camera_json(fr, end["pose"])); spec["shots"].append(s)
    s["motion"] = "rock"  # (an old Hold key never moves a step)
    still = _of(sb.build_plan(copy.deepcopy(spec), ds).frames, s["id"], "main")
    assert all(np.allclose(_cam(fr, x["pose"]), _cam(fr, still[0]["pose"]), atol=1e-6) for x in still)
    s.update(moves.stored_step(dict(kind="rock", axis="screen")), angle=20.0)
    assert moves.step_move(s)["kind"] == "rock" and "camera_moves" in pj.requires_of(spec)
    mn = _of(sb.build_plan(copy.deepcopy(spec), ds).frames, s["id"], "main")
    want = _cam(fr, parts.step_camera(s, fr))
    c = np.asarray(s["step_camera"]["c"], float); d0 = np.linalg.norm(np.asarray(s["step_camera"]["pos"]) - c)
    cams = [_cam(fr, x["pose"]) for x in mn]
    assert np.allclose(cams[0], want, atol=1e-3) and np.allclose(cams[-1], want, atol=1e-3)  # (back where it began)
    assert max(np.linalg.norm(x[:3] - want[:3]) for x in cams) > 0.1 * d0  # (it swung)
    assert all(np.linalg.norm(x[3:6] - c) < 1e-3 and abs(np.linalg.norm(x[:3] - c) - d0) < 1e-3 * d0 for x in cams)
    s.update(moves.stored_step(dict(kind="turn", axis="screen")), angle=90.0); spec["shots"].append(sb.new_part("hold", seconds=1.0))
    frames = sb.build_plan(copy.deepcopy(spec), ds).frames
    mn = _of(frames, s["id"], "main"); nxt = _of(frames, spec["shots"][-1]["id"], "main")
    assert np.allclose(_cam(fr, nxt[0]["pose"]), _cam(fr, mn[-1]["pose"]), atol=1e-3)  # (a turn stays turned)
    a = _cam(fr, mn[-1]["pose"])[:3] - c; b = want[:3] - c
    assert np.degrees(np.arccos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1))) > 45


def test_a_steps_settings_offer_camera_movement_and_no_move_objects(window):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); win.select_part(ov["id"]); pump(app)
    pid = win.editor.next_step(); pump(app)
    win.parts_panel.fill_details(pid); pump(app)
    from PySide6 import QtWidgets as QtW
    form = win.parts_panel.rows[pid]["form"]
    labels = [form.itemAt(i, QtW.QFormLayout.LabelRole).widget().text() for i in range(form.rowCount())
              if form.itemAt(i, QtW.QFormLayout.LabelRole) and form.itemAt(i, QtW.QFormLayout.LabelRole).widget()]
    assert "Camera movement" in labels and not any("objects" in t.lower() and "move" in t.lower() for t in labels), labels
    from tomoreveal.gui_moves import set_move
    set_move(win.parts_panel, pid, kind="spin"); pump(app)
    assert win.parts_panel.part(pid)["move"] == {"kind": "spin", "axis": "screen"} and "motion" not in win.parts_panel.part(pid)
    assert not errs, errs
