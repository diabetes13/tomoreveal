"""26 Dec 2026: what no test noticed. The review of 25 Dec broke the program on purpose in 24 places, one line at a time, and
18 of the breaks went unseen. Each test here fails with one of them (its letter is the break's in that review's tests.md)."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, auto_labels as al, blender as BL, camera, contact_sheet as cs, models as M, objects as ob
from tomoreveal import ready_made as rm, storyboard as sb
from test_levels import _part, normal, pump as settle  # noqa: F401 (fixture)
from test_models import pdb, studio_with_model  # noqa: F401 (fixtures)
from test_mrc_headers import quiet, write
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


# ---- automatic labels
def test_a2_a_zoom_into_a_model_names_the_model(studio_with_model):  # noqa: F811
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m); spec = tr.default_spec(ds); spec["models"] = [m]; leaves = ds.key_of(2)
    p = sb.focus_shot({"items": [{"structure": key, "component": None}, {"structure": leaves, "component": None}]}, "M", motion="none", seconds=4)
    p["swap"] = {"out": [leaves], "in": [key], "at": [0.3, 0.6]}; spec["shots"] = [p]; got, _ = al.label(st.ren, spec, sb.build_plan(spec, ds), [p["id"]])
    assert [a["anchor"]["structure"] for a in got[p["id"]]] == [key]


def test_a3_every_part_leaves_locked_parts_alone(window):  # noqa: F811
    from tomoreveal import gui_auto_labels as g
    app, win, errs = window; pid = next(p["id"] for p in win.spec["shots"] if al.can_label(win.spec, win.st.ds, p))
    win.editor.set_lock(pid=pid, on=True); pump(app); g.run(win); pump(app)
    assert "1 locked part was left" in win.msg_lbl.text() and not al.of_part(win.spec, pid) and al.of_part(win.spec, None) and not errs


# ---- Normal and Advanced
def _follow(win, k):
    p = sb.new_part("path", source=dict(kind="follow", items=[dict(structure=k, component=1)])); win.show_step(win.STEP_MOVIE); win.editor.insert(p, None)
    win.select_part(p["id"]); settle(win); return p["id"]


CHANGED = {  # the row's words: (a kind of part that has it, a change to it)
    "Move an object": ("focus", lambda k: dict(object_move=ob.new_move([(k, 1)], kind="lift"))),
    "Structures leave by": ("overview", lambda k: dict(go="shrink", each={k: "hide"})),
    "Pause before": ("slide_up", lambda k: dict(pause_before=1.0)), "Pause after": ("slide_up", lambda k: dict(pause_after=1.0)),
    "Camera push-in": ("focus", lambda k: dict(push={"on": True, "amount": 0.2})), "Highlight": ("focus", lambda k: dict(highlight={"kind": "pulse"})),
    "Object effect": ("focus", lambda k: dict(effect={"kind": "explode"})), "Axis": ("overview", lambda k: dict(motion="spin", spin_axis="x")),
    "Slice thickness": ("slide_up", lambda k: dict(slice_thickness=5)), "Slide along": ("slide_up", lambda k: dict(slice_axis="x")),
    "Slice crop": ("slide_up", lambda k: dict(slice_crop={"box": [10, 10, 100, 100], "outside": "dim"})),
    "Steadiness": ("follow", lambda k: dict(steadiness=80)), "Vignette": ("focus", lambda k: dict(vignette="off"))}


@pytest.mark.parametrize("label", list(CHANGED))
def test_l1_a_changed_option_of_a_part_comes_into_view_in_normal(normal, label):  # noqa: F811
    from PySide6 import QtWidgets as Q
    from tomoreveal.gui_fold import _row_label
    win = normal; kind, change = CHANGED[label]; k = win.listed_structures()[0]["key"]
    pid = _follow(win, k) if kind == "follow" else _part(win, kind, **({"target": {"items": [{"structure": k, "component": 1}]}} if kind == "focus" else {}))

    def in_view():
        form = win.parts_panel.rows[pid]["form"]; host = form.parentWidget()

        def folded_away(w):
            while w is not None and w is not host:
                if type(w).__name__ == "Fold" and w.isHidden():
                    return True
                w = w.parentWidget()
            return False
        return any(f.isRowVisible(i) and not folded_away(f.parentWidget()) for f in {form, *host.findChildren(Q.QFormLayout)} for i in range(f.rowCount()) if _row_label(f, i) == label)
    assert not in_view(); win.parts_panel.part(pid).update(change(k)); win.editor.commit(); settle(win); assert in_view()


def test_l2_the_choice_is_remembered(normal):  # noqa: F811
    from tomoreveal.gui_levels import Levels
    normal.levels.set_on(True); assert Levels(normal).on is True
    normal.levels.set_on(False); assert Levels(normal).on is False


def test_l3_a_changed_codec_comes_into_view(normal):  # noqa: F811
    from tomoreveal.gui_fold import _row_label
    win = normal; win.show_step(win.STEP_MAKE); settle(win); f = win.quality_cb.parentWidget().layout()
    row = lambda: next(f.isRowVisible(i) for i in range(f.rowCount()) if _row_label(f, i) == "Codec")  # noqa: E731
    assert not row(); win.spec["output"]["codec"] = "h265"; win.editor.commit(); win.levels.apply(); settle(win); assert row()


# ---- the Blender scene
@pytest.fixture
def scene(demo, needs_3d, tmp_path):
    """fn(parts, **style) -> (spec, dataset, plan, folder, what scene.json holds)"""
    st = tr.Studio(headless=True); st.load([demo["tomogram"], demo["labels"]], log=quiet); ds = st.ds; s = tr.default_spec(ds); s["output"].update(size=[480, 270], fps=10)

    def make(shots, **style):
        s["style"].update(style); s["shots"] = shots; plan = sb.build_plan(copy.deepcopy(s), ds); folder = str(tmp_path / "b"); BL.write(folder, s, ds, plan, st.ren, "m", False)
        with open(os.path.join(folder, BL.BS.SCENE), encoding="utf-8") as f:
            return s, ds, plan, folder, json.load(f)
    return make


def still(seconds=1, **kw):
    return sb.new_part("overview", motion="none", seconds=seconds, **kw)


def test_b1_surfaces_have_their_outside_outside(scene):
    import pyvista as pv
    *_, folder, d = scene([still()]); volume = {}
    for o in d["objects"]:
        m = pv.read(os.path.join(folder, o["file"])); p = np.asarray(m.points, float); a, b, c = (p[i] for i in np.asarray(m.faces).reshape(-1, 4)[:, 1:].T)
        volume[o["name"]] = float((a * np.cross(b, c)).sum() / 6.0)  # (positive: wound the way Blender expects)
    assert volume["particles"] > 0, volume


def test_b2_a_camera_comes_back_at_its_place_on_a_smaller_grid():
    row = dict(matrix=[[1, 0, 0, .1], [0, 1, 0, 0], [0, 0, 1, 5]], fov=30, height=None)
    d = dict(what="camera", fps=25, frames=[row, row], unit=0.01, centre=[50, 50, 20], shape=[40, 100, 100])
    full, half = (np.array(BL.camera_part(d, shape)["track"][0][:6]) for shape in ((40, 100, 100), (20, 50, 50))); assert np.allclose(full / 2, half)


def test_b3_an_orthographic_movie_keeps_its_size(scene):
    s, ds, plan, folder, d = scene([still()], ortho=True); fr = sb.Framer(ds.shape, 480 / 270, 30, True); f = plan.frames[-1]["pose"]
    pos, foc, up, _, _ = camera.pose_camera(fr, f); look = pos - foc; y = up - look * (up @ look) / (look @ look); y /= np.linalg.norm(y)
    a, b = (camera.project(fr, f, q, 480 / 270) for q in (foc, foc + 20 * y)); tall = d["camera"]["height"][-1][1]  # (20 voxels, as a share of the picture's height)
    assert abs(abs(a[1] - b[1]) - 20 * d["unit"] / tall) < 1e-3


def test_b4_a_structure_hidden_in_a_part_is_hidden_there(scene):
    p, q = still(2), still(2); s, ds, *_ = scene([p, q]); key = ds.key_of(2); q["each"] = {key: "hide"}
    d = scene([p, q])[-1]; o = next(o for o in d["objects"] if o["key"] == key); assert o["opacity"][0][1] > 0.99 and o["opacity"][-1][1] == 0


def test_b5_the_camera_never_whirls_round_between_two_frames(scene):
    d = scene([sb.new_part("overview", motion="spin", angle=360, seconds=3)])[-1]; q = np.array([r[4:8] for r in d["camera"]["matrix"]])
    assert len(q) > 10 and (q[1:] * q[:-1]).sum(1).min() > 0.9


# ---- unequal voxels
def test_m1_touching_labels_are_not_mixed_when_voxels_are_made_equal(tmp_path):
    lab = np.zeros((12, 24, 24), np.int8); lab[3:6, 5:19, 5:19] = 1; lab[6:9, 5:19, 5:19] = 3; vox = (10.0, 10.0, 30.0)
    t = write(tmp_path / "t.mrc", np.random.default_rng(0).normal(size=lab.shape).astype(np.float32), vox); p = write(tmp_path / "labels.mrc", lab, vox)
    st = tr.Studio(headless=True); st.add_files([t, p], log=quiet, make_renderer=False)
    assert sorted(c["voxels"] for c in st.ds.classes.values() if not c["background"]) == [3 * 14 * 14 * 3] * 2  # (no label 2 between them)


# ---- ready-made movies and the contact sheet
def test_r1_a_tour_shows_the_scale_bar(studio):
    parts = [p for p in rm.make("tour", tr.default_spec(studio.ds), studio.ds, "x") if p["type"] in ("focus", "overview")]
    assert parts and all(p["overlays"]["scale_bar"] == "show" for p in parts)


def test_r2_a_close_up_prefers_a_whole_object_to_a_larger_one_cut_off_at_the_edge(tmp_path):
    lab = np.zeros((20, 100, 100), np.int8); lab[5:15, 0:16, 42:58] = 1  # the largest, at the edge; two of half its size inside
    lab[5:15, 44:56, 30:40] = 1; lab[5:15, 44:56, 60:70] = 1; st = tr.Studio(headless=True); st.add_files([write(tmp_path / "l.mrc", lab)], log=quiet, make_renderer=False)
    ds = st.ds; k = next(k for k, c in ds.classes.items() if not c["background"]); lo, _hi = ds.target_box({"class": ds.key_of(k), "component": rm.best_object(ds, k)}, pad=False)
    assert lo[1] > 20


@pytest.fixture
def sheet(studio, needs_3d, monkeypatch):
    """(studio, spec, plan, the sheet, the words written on it)"""
    from PIL import ImageDraw
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"] = [sb.new_part("slide_up", seconds=2), still(2)]; plan = sb.build_plan(spec, ds); words = []; real = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", lambda s, xy, t, *a, **k: (words.append(t), real(s, xy, t, *a, **k))[1])
    return studio, spec, plan, cs.draw(studio.ren, spec, plan, ds, width=800), words


def test_c1_each_picture_of_the_sheet_is_its_own_part(sheet):
    from tomoreveal.gui_photo import with_arrows
    st, spec, plan, im, _words = sheet; gap = int(800 * 0.012); w = (800 - 3 * gap) // 2 // 2 * 2; h = int(round(w * 9 / 16)) // 2 * 2
    for i, (_p, f) in enumerate(cs.frames_of(plan, spec)):
        st.ren.reset_frame_state(); want = st.ren.draw(with_arrows(plan.frames[f], spec), spec, (w, h), aa="ssaa")[..., :3].astype(int); x = gap + i * (w + gap)
        assert np.abs(im[gap + 2:gap + h - 2, x + 2:x + w - 2].astype(int) - want[2:h - 2, 2:w - 2]).mean() < 2


def test_c2_the_times_on_the_sheet_are_right(sheet):
    st, spec, plan, _im, words = sheet; assert [w for w in words if ":" in w] == [f"0:{f / plan.fps:04.1f}" for _p, f in cs.frames_of(plan, spec)]


# ---- labels in a movie
def test_f1_a_movie_calms_its_labels(studio, needs_3d, tmp_path, monkeypatch):
    """The label of a spot that turns away goes gently in the frames of a movie file, not only when a test asks for it."""
    from test_arrows import orbit_spec
    from tomoreveal.movie import render_movie
    ds = studio.ds; key = ds.key_of(2); lo, hi = ds.target_box({"class": key, "component": 1}, pad=False); P = np.asarray(ds.meshes[2].points)
    P = P[np.all((P >= lo - 1) & (P <= hi + 1), axis=1)]; a = an.new_arrow(P[np.argmax(P[:, 0])], key, None, "side"); a["behind"] = "hide"
    spec, part = orbit_spec(ds, a, seconds=4); part["view"] = dict(tilt=75.0, az=0.0, zoom=1.0); spec["output"].update(size=[320, 180], fps=15); seen, shown = [], []; real = an._calm

    def calm(ren, aid, s):
        seen.append(s); shown.append(real(ren, aid, s)); return shown[-1]
    monkeypatch.setattr(an, "_calm", calm); render_movie(studio.ren, spec, str(tmp_path / "m.mp4"))
    assert np.abs(np.diff(seen)).max() > 0.5 and np.abs(np.diff(shown)).max() < 0.35


def test_f3_a_new_run_of_frames_forgets_the_one_before(studio, needs_3d):
    ren = studio.ren; ren.reset_frame_state(); ren.in_run = True; ren.clock = 1.0
    try:
        assert an._calm(ren, "a", 0.0) == 0.0; ren.clock = 1.1; assert an._calm(ren, "a", 1.0) < 0.9  # (gently, within a run)
        ren.reset_frame_state(); ren.in_run = True; ren.clock = 1.2; assert an._calm(ren, "a", 1.0) == 1.0
    finally:
        ren.reset_frame_state(); ren.in_run = False; ren.clock = None
