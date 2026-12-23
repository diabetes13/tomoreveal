"""2026-12-24: every sentence of the methods paragraph checked against what the movie really shows, with a voxel size that
is not 1 nm (13.48 Å: voxels and nm are not the same number)."""
import copy
import re

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import clips, methods as me, models as M
from tomoreveal import storyboard as sb
from tomoreveal.volumes import FLAT, write_mrc

VOX = 13.48


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    """A small tomogram, labels (a membrane and a ball) and a score volume, 13.48 Å per voxel."""
    d = tmp_path_factory.mktemp("true"); z, y, x = np.mgrid[0:16, 0:40, 0:48]
    lab = np.zeros((16, 40, 48), np.int8); lab[np.abs(x - 10) < 2] = 1; lab[(z - 8) ** 2 + (y - 20) ** 2 + (x - 30) ** 2 < 30] = 2
    write_mrc(str(d / "t.mrc"), np.random.default_rng(0).normal(size=lab.shape).astype(np.float32), VOX)
    write_mrc(str(d / "lab.mrc"), lab, VOX)
    (d / "lab.json").write_text('{"1": {"name": "membrane"}, "2": {"name": "ball"}}', encoding="utf-8")
    write_mrc(str(d / "t__vesicle.mrc"), np.where(lab == 2, 0.9, 0.0).astype(np.float32), VOX)
    return {k: str(d / v) for k, v in (("tomo", "t.mrc"), ("labels", "lab.mrc"), ("scores", "t__vesicle.mrc"))}


def studio_of(*paths):
    st = tr.Studio(headless=True); st.add_files(list(paths), log=lambda *a: None, make_renderer=False); return st


@pytest.fixture(scope="module")
def st(files):
    return studio_of(files["tomo"], files["labels"])


def text(spec, st):
    return me.paragraph(spec, st.ds, me.sources(st))


def test_the_tomogram_sentence_follows_what_the_parts_show(st):
    spec = tr.default_spec(st.ds)
    assert "(48 × 40 × 16 voxels, 13.48 Å per voxel) was shown as a single opaque slice moving through the volume." in text(spec, st)
    for p in spec["shots"]:
        p["tomogram"] = {"mode": "faded", "opacity": 0.3}
    assert "was shown as a single see-through slice (30 % opaque) moving through the volume." in text(spec, st)
    spec["shots"][0]["tomogram"] = {"mode": "shown"}
    assert "was shown as a single slice, opaque in some parts of the movie and see-through (30 % opaque) in others, moving through the volume." in text(spec, st)
    spec["style"]["tomogram"]["show"] = False  # the Look step's choice does not count where a part has its own
    assert "opaque in some parts" in text(spec, st)
    for p in spec["shots"]:
        p["tomogram"] = {"mode": "default"}
    assert "was not shown." in text(spec, st)
    spec["style"]["tomogram"]["show"] = True; spec["shots"][0]["on"] = spec["shots"][1]["on"] = False  # no slide plays
    assert "a single opaque slice." in text(spec, st)


def test_a_parts_own_flat_sheets_and_smoother_membranes_are_said(st):
    spec = tr.default_spec(st.ds); spec["shots"][2]["look"] = {"soften": FLAT}
    assert "In some parts of the movie, membrane was drawn as flat sheets of even thickness, a model of the membrane." in text(spec, st)
    spec["shots"][2]["look"] = {"soften": 2}
    assert "In some parts of the movie, membrane was drawn from the mask first blurred (Gaussian, σ = " in text(spec, st)
    spec["shots"][2]["on"] = False
    assert "In some parts" not in text(spec, st)


def test_parts_switched_off_are_not_described(st):
    spec = tr.default_spec(st.ds); p = sb.new_part("hold"); key = st.ds.classes[2]["key"]
    p["look"] = {"style": "clay", "styles": {key: {"colour_by": {"by": "size"}}}}; spec["shots"].append(p)
    t = text(spec, st); assert "one grey" in t and "Colours of ball" in t
    p["on"] = False; t = text(spec, st); assert "grey" not in t and "Colours of" not in t
    p["look"] = {"style": "painted"}; assert "painted" not in text(spec, st)


def test_clip_seconds_are_those_of_the_movie(st, tmp_path):
    imageio = pytest.importorskip("imageio.v2"); f = str(tmp_path / "c.mp4")
    with imageio.get_writer(f, fps=30, macro_block_size=8) as w:
        for i in range(60):
            w.append_data(np.full((48, 64, 3), i, np.uint8))
    spec = tr.default_spec(st.ds)
    for p in spec["shots"]:
        p["seconds"] = 1.0
    spec["shots"][0]["pause_after"] = 1.7
    c = clips.new_clip(f); spec["shots"] += [c, sb.new_part("overview", motion="none", seconds=1.0), clips.new_clip(f)]
    fr = sb.build_plan(copy.deepcopy(spec), st.ds).frames; got = re.findall(r"About seconds ([\d.]+)–([\d.]+) of", text(spec, st))
    assert len(got) == 2
    for (a, b), pid in zip(got, (c["id"], spec["shots"][-1]["id"])):
        i = [i for i, s in enumerate(fr) if s.get("part") == pid and s.get("clip_t") is not None]
        assert float(a) == pytest.approx(i[0] / 30, abs=0.06) and float(b) == pytest.approx((i[-1] + 1) / 30, abs=0.06)


def test_scores_say_their_threshold_and_labels_do_not(files):
    st = studio_of(files["tomo"], files["scores"]); k = next(iter(st.ds.classes)); st.set_threshold(k, 0.2)
    assert "Surfaces were made from t__vesicle.mrc by marching cubes at a score of 0.2, with 15" in text(tr.default_spec(st.ds), st)


def test_a_smaller_size_says_so(files):
    st = studio_of(files["tomo"], files["labels"]); st.set_bin(2, log=lambda *a: None, make_renderer=False)
    spec = tr.default_spec(st.ds); spec["bin"] = 2; t = text(spec, st)
    assert "(24 × 20 × 8 voxels, 26.96 Å per voxel, the mean of 2 × 2 × 2 voxels of the file)" in t
    assert "by marching cubes on every 2nd voxel, with" in t


def test_motion_blur_is_said(st):
    spec = tr.default_spec(st.ds); assert "blur" not in text(spec, st)
    spec["output"]["motion_blur"] = True
    assert "30 frames per second with motion blur and encoded" in text(spec, st)


def test_models_as_they_are_drawn(files, tmp_path):
    pytest.importorskip("gemmi")
    from test_models import write_pdb
    st = studio_of(files["tomo"]); m = M.new_model(write_pdb(str(tmp_path / "helices.pdb"))); m["look"]["resolution"] = 5.0
    m["place"] = {"centre": [20.0, 20.0, 8.0], "rot": [1.0, 0, 0, 0], "scale": 1.5}
    st.set_models([m], VOX, log=lambda *a: None, make_renderer=False)
    spec = tr.default_spec(st.ds); spec["models"] = [m]; key = M.key_of(m); t = text(spec, st)
    assert "Surfaces were made" not in t  # there is no segmentation
    assert "helices.pdb was drawn as a molecular surface at 5 Å resolution" in t and "shown at 1.5 times its real size (not to scale)" in t
    m["look"]["close"] = "cartoon"
    assert "for each atom), and from close up as a cartoon (ribbons), placed" in text(spec, st)
    m["look"]["close"] = "same"; spec["shots"][2]["look"] = {"models": {key: "sticks"}}
    assert "for each atom), and in some parts as sticks, placed" in text(spec, st)
    spec["classes"][key]["show"] = False
    assert "helices.pdb" not in text(spec, st)


def test_a_renamed_structure_is_called_that_in_the_sentence_too(st):
    spec = tr.default_spec(st.ds); a, b = st.ds.classes[1]["key"], st.ds.classes[2]["key"]
    spec["classes"][a]["name"] = "outer membrane"
    spec["classes"][b]["style"] = {"colour_by": {"by": "distance", "to": a, "within": 30}}
    assert "Colours of ball show the distance to outer membrane (0–30 nm" in text(spec, st)
