"""25 Dec 2026: the review with every skill (twelve reviewers): the results that were wrong. The numbers in the names of the
tests are the points of its report."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import blender as BL, look as lk, methods as me, models as M, overlays as ov, storyboard as sb, surface_styles as ss
from test_blender import made, run  # noqa: F401 (fixture)
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)


@pytest.fixture
def own_vox(studio, monkeypatch):
    """Sets the file's voxel size for one test"""
    return lambda v: monkeypatch.setattr(studio.ds, "vox", v)


# ---- the methods paragraph
def test_1_a_placeholder_voxel_size_stays_a_blank_at_half_size(studio, own_vox):
    ds = studio.ds; spec = tr.default_spec(ds); own_vox(2.0); spec["bin"] = 2  # (the file says 1 Å, shown at half size)
    assert ov.voxel_in_doubt(spec, ds) and "____ Å per voxel" in me.paragraph(spec, ds) and me.settings_record(spec, ds)["data"]["voxel_size_A"] is None
    spec["data"] = {"voxel_size_nm": 1.348}; assert "26.96 Å per voxel" in me.paragraph(spec, ds)
    own_vox(20.0); spec.pop("data"); assert "20.0 Å per voxel" in me.paragraph(spec, ds)


def test_2_only_structures_that_show_are_described(studio):
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"] = [sb.new_part("slide_up", seconds=2)]
    assert "Surfaces" not in me.paragraph(spec, ds)
    key = ds.key_of(2); name = next(c["name"] for c in ds.classes.values() if c["key"] == key)
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=2)]; spec["classes"].setdefault(key, {})["style"] = {"colour_by": {"by": "height"}}
    assert "Surfaces were made" in me.paragraph(spec, ds) and f"Colours of {name}" in me.paragraph(spec, ds)
    spec["shots"][0]["each"] = {key: "hide"}; assert f"Colours of {name}" not in me.paragraph(spec, ds)
    spec["shots"][0].pop("each"); spec["classes"][key]["show"] = False; assert f"Colours of {name}" not in me.paragraph(spec, ds)


def test_2_one_object_in_a_closeup_that_hides_the_rest_still_counts(studio):
    ds = studio.ds; spec = tr.default_spec(ds); key = ds.key_of(2)
    spec["shots"] = [sb.focus_shot({"items": [{"structure": key, "component": 1}]}, "x", motion="none", seconds=3, others={"colour": "hide", "opacity": 0.0})]
    spec["shots"][0]["transition"] = 0.0; seen = me._seen(spec, ds); assert key in seen


def test_3_a_flip_and_moved_objects_are_said(studio):
    ds = studio.ds; spec = tr.default_spec(ds); base = me.paragraph(spec, ds); assert "mirrored" not in base and "moved" not in base
    spec["flip"] = ["x"]; assert "mirrored along X compared with the files, which reverses its handedness." in me.paragraph(spec, ds)
    spec["flip"] = ["x", "z"]; t = me.paragraph(spec, ds); assert "turned by 180°" in t and "along X and Z" in t and "reverses" not in t
    spec.pop("flip"); key = ds.key_of(2); p = sb.new_part("overview", motion="none", seconds=2); spec["shots"] = [p]
    p["object_move"] = {"items": [{"structure": key, "component": 1}], "move": {"kind": "lift"}}
    assert "were turned or moved away from their places for the movie only" in me.paragraph(spec, ds)
    p["object_move"]["move"]["kind"] = "fade"; assert "moved away" not in me.paragraph(spec, ds)  # (it only fades where it is)
    p.pop("object_move"); p["look"] = {"style": "wax"}; assert "as if light shone through them" in me.paragraph(spec, ds)


def test_3_a_model_moved_in_a_step_is_said(studio_with_model):
    st, m = studio_with_model; ds = st.ds; spec = tr.default_spec(ds); spec["models"] = [m]; key = M.key_of(m); p = sb.new_part("overview", motion="none", seconds=2); spec["shots"] = [p]
    from tomoreveal.model_steps import movie_place
    base = movie_place(spec, key, ds.shape); p["model_place"] = {key: copy.deepcopy(base)}; assert "moved or turned" not in me.paragraph(spec, ds)
    p["model_place"][key] = dict(copy.deepcopy(base), centre=[c + 5 for c in base["centre"]], scale=2.0 * M.scale_of(base))
    t = me.paragraph(spec, ds); assert "was moved or turned in parts of the movie for illustration" in t and "not to scale" in t


def test_4_a_long_model_says_the_resolution_it_is_drawn_at(studio, tmp_path):
    p = str(tmp_path / "long.pdb"); n = 400
    with open(p, "w") as f:
        for i in range(n):
            f.write(f"ATOM  {i + 1:5d}  CA  ALA A{i + 1:4d}    {0.0:8.3f}{0.0:8.3f}{i * 3.75:8.3f}  1.00  0.00           C\n")
        f.write("END\n")
    m = M.new_model(p, "long"); m["look"]["resolution"] = 2.0; far = M.far_resolution(M.read(p), m["look"]); assert far > 3
    spec = tr.default_spec(studio.ds); part = sb.new_part("overview", motion="none", seconds=2); spec["shots"] = [part]
    assert me._resolution_words(spec, m) == f"{far:.3g} Å resolution, and at 2 Å where seen close up"
    part["look"] = {"models": {M.key_of(m): "far"}}; assert me._resolution_words(spec, m) == f"{far:.3g} Å resolution"


# ---- the pictures
def test_6_filaments_of_one_length_have_one_size(tmp_path):
    from tomoreveal.volumes import write_mrc
    lab = np.zeros((40, 200, 200), np.int8); lab[8:12, 10:14, 20:140] = 1; t = np.linspace(0, 120, 600)
    for d in t:
        c = int(round(60 + d / 2 ** 0.5)); r = int(round(40 + d / 2 ** 0.5)); lab[28:32, r:r + 4, c:c + 4] = 1
    z, y, x = np.mgrid[:40, :200, :200]; lab[(z - 20) ** 2 + (y - 180) ** 2 + (x - 30) ** 2 <= 15 ** 2] = 1
    p = str(tmp_path / "f.mrc"); write_mrc(p, lab, 10.0); st = tr.Studio(headless=True); st.add_files([p], log=lambda *a: None, make_renderer=False)
    k = next(iter(st.ds.meshes)); got = sorted(ss.object_sizes(st.ds, k, False, 1.0).values())
    assert got[0] == pytest.approx(31, abs=2)  # the ball: its diameter
    assert got[1] == pytest.approx(120, rel=0.05) and got[2] == pytest.approx(123, rel=0.05)


def test_7_no_two_structures_get_one_colour_from_a_look():
    from tomoreveal.common import CLEAR_COLOURS, PALETTE, hex2rgb
    for n in (10, 16):
        got = lk._for_greys(tuple(PALETTE[:n])); full = [np.array(hex2rgb(g or c)) for g, c in zip(got, PALETTE)]
        assert min(np.linalg.norm(a - b) for i, a in enumerate(full) for b in full[:i]) > 0.1, n
    assert lk._for_greys(("#ffffff", "#888888", CLEAR_COLOURS[2])) == (lk.GREY_SET[0], lk.GREY_SET[1], None)  # (as before without a clash)
    many = lk._for_greys(("#ffffff",) * 12); assert len(set(many)) == 12


def _rows(monkeypatch, studio, frame, spec):
    got = {}; old = ov.Painter.legend; key = ov.Painter.colour_key
    monkeypatch.setattr(ov.Painter, "legend", lambda self, item, rows, shown: (got.update(rows=rows), old(self, item, rows, shown))[1])
    monkeypatch.setattr(ov.Painter, "colour_key", lambda self, item, entries, shown, below=None: (got.update(key=entries), key(self, item, entries, shown, below))[1])
    studio.ren.draw(frame, spec, (640, 360)); return got


def test_8_the_legend_shows_the_ramp_and_the_key_leaves_with_its_structure(studio, monkeypatch):
    ds = studio.ds; key = ds.key_of(2); name = next(c["name"] for c in ds.classes.values() if c["key"] == key); spec = tr.default_spec(ds)
    spec["classes"].setdefault(key, {})["style"] = {"colour_by": {"by": "height"}}; p = sb.new_part("overview", motion="none", seconds=3)
    q = sb.new_part("overview", motion="none", seconds=3); q["each"] = {key: "hide"}; spec["shots"] = [p, q]; plan = sb.build_plan(spec, ds)
    fs = {i: [f for f in plan.frames if f["part"] == x["id"]] for i, x in enumerate((p, q))}
    for fixed in (False, True):
        spec.setdefault("overlays", {}).setdefault("legend", {})["fixed"] = fixed
        got = _rows(monkeypatch, studio, fs[0][len(fs[0]) // 2], spec); row = next(r for r in got["rows"] if r[0] == name)
        assert isinstance(row[1], list) and len(set(row[1])) == 5 and all(isinstance(r[1], str) for r in got["rows"] if r[0] != name)
        assert got["key"][0][4] == 1.0 and studio.ren.last_rects["colour_key"]["shown"]
        _rows(monkeypatch, studio, fs[1][-1], spec); assert not studio.ren.last_rects["colour_key"]["shown"]
        mid = next(f for f in plan.frames if 0.55 < (f.get("vis") or {}).get(key, 0) < 0.9 or 0.1 < (f.get("vis") or {}).get(key, 0) < 0.45)
        got = _rows(monkeypatch, studio, mid, spec); assert 0 < got["key"][0][4] < 1  # (on its way: half faded)


# ---- places and sizes
def test_9_an_object_from_blender_has_its_true_size_when_the_voxel_size_came_later(made, monkeypatch, tmp_path):  # noqa: F811
    st, s, plan, folder, path = made; ds = st.ds; k = next(k for k, c in ds.classes.items() if c["name"] == "vesicles")
    real = np.ptp(np.asarray(ds.comp_mesh(k, 1).points), 0); monkeypatch.setattr(ds, "vox", None); f2 = str(tmp_path / "late")
    p2, _ = BL.write(f2, s, ds, plan, st.ren, "m"); names, bpy, _scene = run(p2, monkeypatch)
    bpy.context.selected_objects = [next(o for o in bpy.linked if o.name == "vesicles, object 1")]; names["send_objects"](bpy.context)
    note = json.load(open(os.path.join(f2, "from_blender.json"))); d = BL.read_back(os.path.join(f2, note["file"]))
    for vox in (10.0, 13.48, 1.0):
        (m, _c), = BL.models_of_back(d, f2, ds.shape, vox); mf = M.read(m["path"])
        assert np.allclose(np.ptp(M.to_grid(mf.mesh.points, mf, m["place"], vox), 0), real, atol=0.05), vox


def test_10_one_angstrom_is_never_called_known(studio, own_vox):
    ds = studio.ds; spec = tr.default_spec(ds); own_vox(1.0); assert ov.voxel_in_doubt(spec, ds)
    spec["data"] = {"voxel_size_nm": 0.1}; assert not ov.voxel_in_doubt(spec, ds)  # (typed: the user knows)
    own_vox(None); spec.pop("data"); assert ov.voxel_in_doubt(spec, ds)


# ---- labels, lengths, the loop
def _all_labels(studio, spec):
    from tomoreveal import auto_labels as al
    got, _ = al.label(studio.ren, spec, sb.build_plan(spec, studio.ds), [p["id"] for p in spec["shots"]])
    spec["annotations"] = [a for v in got.values() for a in v]; return al


def _shown(spec, ds):
    """{label id: (first, last) share of its part at which it shows}"""
    plan = sb.build_plan(spec, ds); out = {}
    for p in spec["shots"]:
        fs = [f for f in plan.frames if f["part"] == p["id"] and f["phase"] == "main"]
        for i, f in enumerate(fs):
            for k in f.get("ann") or {}:
                a, _b = out.get(k, (i / len(fs), 0)); out[k] = (a, i / len(fs))
    return out


def test_11_labels_and_arrows_keep_their_moment_when_the_movie_gets_another_length(studio):
    from tomoreveal import annotations as an, lengths
    ds = studio.ds; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="spin", angle=360, seconds=12); spec["shots"] = [p]
    al = _all_labels(studio, spec); mine = an.new_arrow([20, 20, 20], None, None, "mine", parts=[p["id"]]); mine["show"].update(start=6.0, end=9.0)
    spec["annotations"].append(mine); n = len(spec["annotations"]); before = _shown(spec, ds); assert len(before) == n >= 6
    for secs in (4.0, 30.0):
        lengths.fit_length(spec, lambda s: sb.build_plan(s, ds), secs); now = _shown(spec, ds); assert set(now) == set(before)
        assert all(abs(now[k][0] - before[k][0]) < 0.06 for k in now), secs
        assert len(al.of_part(spec, p["id"])) == n - 1  # (still automatic: labelling again renews them)
    assert mine["show"]["start"] / p["seconds"] == pytest.approx(0.5, abs=0.01)


def test_11_a_part_made_longer_takes_only_untouched_automatic_labels_along(studio):
    from tomoreveal import annotations as an, edits
    ds = studio.ds; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="spin", angle=360, seconds=10); spec["shots"] = [p]
    al = _all_labels(studio, spec); mine = an.new_arrow([20, 20, 20], None, None, "mine", parts=[p["id"]]); mine["show"].update(start=5.0)
    spec["annotations"].append(mine); old = copy.deepcopy(spec); p["seconds"] = 5.0; edits.follow_lengths(old, spec)
    for a, b in zip(old["annotations"], spec["annotations"]):
        assert b["show"]["start"] == pytest.approx(a["show"]["start"] * (1.0 if b is mine else 0.5), abs=2e-3)
    assert len(al.of_part(spec, None)) == len(spec["annotations"]) - 1
    again = copy.deepcopy(spec); edits.follow_lengths(old, spec); assert spec == again  # (never twice)


def test_13_the_loop_begins_and_ends_with_the_same_picture(studio):
    from tomoreveal import ready_made as rm
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"] = rm.make("loop", spec, ds); spec["return_to_overview"] = False
    f = sb.build_plan(spec, ds).frames; assert f[0]["slice"] == f[-1]["slice"] == 0.0
    a, b = (np.asarray(studio.ren.draw(x, spec, (320, 180)), int) for x in (f[0], f[-1])); assert np.abs(a - b).mean() < 0.5


def test_16_a_label_costs_only_the_frames_near_it(studio, monkeypatch):
    from tomoreveal import annotations as an
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"] = [sb.new_part("overview", motion="spin", angle=360, seconds=4) for _ in range(5)]
    a = an.new_arrow([128, 160, 24], None, None, "x", parts=[spec["shots"][2]["id"]]); a["show"].update(start=1.0, end=2.0); spec["annotations"] = [a]
    calls = [0]; old = an.project; monkeypatch.setattr(an, "project", lambda *q: (calls.__setitem__(0, calls[0] + 1), old(*q))[1])
    plan = sb.build_plan(spec, ds); shown = [i for i, f in enumerate(plan.frames) if f.get("ann")]
    assert len(plan.frames) > 600 and 25 <= len(shown) <= 32 and calls[0] <= len(shown) + 30


def test_16_a_tip_that_leaves_the_picture_still_fades_as_before(studio, monkeypatch):
    """The same opacities as with the tip worked out in every frame"""
    from tomoreveal import annotations as an
    ds = studio.ds; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="spin", angle=360, seconds=5); q = sb.new_part("overview", motion="none", seconds=2)
    p["view"] = {"tilt": 60.0, "az": 0.0, "zoom": 2.6}; spec["shots"] = [q, p]
    spec["annotations"] = [an.new_arrow([5 + 60 * i, 20 + 50 * i, 24], None, None, f"x{i}", parts="all" if i % 2 else [p["id"]]) for i in range(5)]
    new = [f.get("ann") for f in sb.build_plan(spec, ds).frames]; one = an._plan_one

    def everywhere(a, frames, d, fr, fps, aspect, by=None):
        """how it was: `on` from every frame"""
        tips = [an.project(fr, f["pose"], a["anchor"]["xyz"], aspect) for f in frames]; got = one(a, frames, d, fr, fps, aspect, by)
        on = np.array([t[2] and -0.02 <= t[0] <= 1.02 and -0.02 <= t[1] <= 1.02 for t in tips]); w = np.clip(an.frames_from_off(on) / 12, 0, 1) if not on.all() else np.ones(len(on))
        for f, v in zip(frames, w):
            e = (f.get("ann") or {}).get(a["id"]); assert v > 0.002 or e is None, "drawn although it is out of the picture"
            assert e is None or e[0] <= round(float(v), 3) + 1e-3
        return got
    monkeypatch.setattr(an, "_plan_one", everywhere); assert [f.get("ann") for f in sb.build_plan(spec, ds).frames] == new
    assert any(v and any(0.01 < e[0] < 0.99 for e in v.values()) for v in new)


# ---- cuts and split parts
def test_14_cut_surfaces_stay_smooth(studio):
    ds, ren = studio.ds, studio.ren; k = max(ds.meshes, key=lambda q: ds.meshes[q].n_cells); mesh = ds.meshes[k]
    assert mesh.GetPointData().GetNormals() is not None
    from tomoreveal import cuts as cm
    cut = cm.new_cut("wedge", ds.shape)
    out = ren._cpu_cut(k, mesh, [cut]); assert 0 < out.n_cells < mesh.n_cells and out.GetPointData().GetNormals() is not None
    kv = next(q for q, c_ in ds.classes.items() if c_["name"] == "vesicles"); rest = ren._without_objects(ds.meshes[kv], kv, [1])
    assert rest is not None and rest.n_cells and rest.GetPointData().GetNormals() is not None


@pytest.mark.parametrize("kind", ("spin", "gentle", "rock", "tilted", "slide", "wall", "focus"))
def test_15_the_rest_of_a_split_part_begins_where_it_is(studio, kind):
    from tomoreveal import camera, edits
    ds = studio.ds; spec = tr.default_spec(ds); first = sb.new_part("overview", motion="none", seconds=2)
    p = {"spin": lambda: sb.new_part("overview", motion="spin", angle=360, seconds=6), "gentle": lambda: sb.new_part("overview", motion="spin", angle=360, seconds=6, ease_start="gentle", ease_end="gentle"),
         "rock": lambda: sb.new_part("overview", motion="rock", angle=40, seconds=6), "tilted": lambda: sb.new_part("overview", motion="spin", angle=360, seconds=6, spin_axis="x"),
         "slide": lambda: sb.new_part("slide_up", seconds=6), "wall": lambda: sb.new_part("slide_up", seconds=6, slice_axis="x"),
         "focus": lambda: sb.focus_shot({"items": [{"structure": ds.key_of(2), "component": 1}]}, "x", motion="orbit", seconds=6)}[kind]()
    spec["shots"] = [first, p]; fr = [i for i, f in enumerate(sb.build_plan(spec, ds).frames) if f["part"] == p["id"] and f["phase"] == "main"]
    edits.split_part(spec, ds, p["id"], fr[len(fr) // 3]); q = spec["shots"][-1]; edits.remove_part(spec, p["id"]); q["transition"] = 1.0; q["transition_in"] = {"kind": "flight"}
    F = studio.ren._framer(spec, (960, 540)); fs = sb.build_plan(spec, ds).frames; P = np.array([camera.pose_camera(F, f["pose"])[0] for f in fs])
    step = np.linalg.norm(np.diff(P, axis=0), axis=1); at = next(i for i, f in enumerate(fs) if f["part"] == q["id"] and f["phase"] == "main")
    assert step[at - 1] <= 1.6 * max(1.0, step[at:at + 5].max()), f"a jump of {step[at - 1]:.0f} voxels at the join"
    if kind in ("slide",):
        assert abs(fs[at]["k"] - fs[at - 1]["k"]) <= 1 and fs[at]["k"] > 5
