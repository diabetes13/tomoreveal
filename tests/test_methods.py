"""PLAN-3.7 Phase 8 (R29): name_settings.json and name_methods.txt next to every movie; every value from the project,
a blank for what is not known, no sentence about a feature that is not used."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import methods, project as pj
from tomoreveal import storyboard as sb
from tomoreveal.volumes import FLAT


@pytest.fixture(scope="module")
def st(demo):
    s = tr.Studio(headless=True); s.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return s


DEMO = ("Movies were made with TomoReveal {v}. The tomogram (256 × 320 × 48 voxels, 10.0 Å per voxel) was shown as a "
        "single opaque slice moving through the volume. Surfaces were made from demo_labels.mrc by marching cubes, with 15 "
        "Taubin smoothing steps. Movies were rendered at 1920 × 1080 pixels and 30 frames per second and "
        "encoded as H.264 (MP4).")


def test_the_demo_paragraph(st):
    spec = tr.default_spec(st.ds)
    assert methods.paragraph(spec, st.ds, methods.sources(st)) == DEMO.format(v=tr.__version__)
    assert [s["kind"] for s in methods.sources(st)] == ["tomogram", "segmentation (labels)"]


def test_unknown_values_are_blanks_not_guesses(st, monkeypatch):
    spec = tr.default_spec(st.ds)
    monkeypatch.setattr(st.ds, "vox", None)
    text = methods.paragraph(spec, st.ds, [])  # (no voxel size, no file names)
    assert "voxels, ____ Å per voxel" in text and "Surfaces were made from ____ by" in text
    assert "10.0 Å" not in text


def test_the_paragraph_follows_the_movie(st):
    ds = st.ds; spec = tr.default_spec(ds); src = methods.sources(st)
    spec["style"]["tomogram"]["opacity"] = 0.6
    spec["shots"] = [p for p in spec["shots"] if p["type"] != "slide"]
    t = methods.paragraph(spec, ds, src)
    assert "a single see-through slice (60 % opaque)." in t and "moving" not in t
    spec["style"]["tomogram"]["show"] = False
    assert "The tomogram (256 × 320 × 48 voxels, 10.0 Å per voxel) was not shown." in methods.paragraph(spec, ds, src)
    spec = tr.default_spec(ds); spec["output"].update(formats=["mp4", "mov-prores"], codec="h265", size=[1281, 721], fps=24)
    t = methods.paragraph(spec, ds, src)
    assert "rendered at 1280 × 720 pixels and 24 frames per second and encoded as H.265 (MP4) and ProRes 422 HQ (MOV)." in t


def test_structures_that_differ_are_named_and_flat_sheets_get_their_thickness(st, monkeypatch):
    ds = st.ds; spec = tr.default_spec(ds); ks = sorted(ds.meshes); assert len(ks) >= 3
    a, b = ks[0], ks[1]; na, nb = (ds.classes[k]["name"] for k in (a, b))
    own = {a: dict(smoothing=30, soften=2), b: dict(soften=FLAT)}
    real = ds.param
    monkeypatch.setattr(ds, "param", lambda k, name: own.get(k, {}).get(name, real(k, name)))
    t = methods.paragraph(spec, ds, methods.sources(st))
    assert f"with 15 Taubin smoothing steps ({na}: 30 steps, the mask first blurred (Gaussian, σ = 1 voxel) and 60 more smoothing steps); {nb} was drawn as flat sheets ____ nm thick." in t
    class Mesh:  # a flat sheet carries its thickness in voxels
        field_data = {"thickness": np.array([4.0])}
    monkeypatch.setitem(ds.meshes, b, Mesh())
    assert f"{nb} was drawn as flat sheets 4 nm thick." in methods.paragraph(spec, ds, methods.sources(st))
    spec["removed"] = [ds.classes[a]["key"]]  # a removed structure isn't described
    assert f"({na}:" not in methods.paragraph(spec, ds, methods.sources(st))


def test_a_movie_writes_its_settings_and_methods(studio, tmp_path):
    spec = tr.default_spec(studio.ds)
    for s in spec["shots"]:
        s["seconds"] = 0.3
    spec["output"].update(size=[160, 90], fps=10, aa=False)
    src = methods.sources(studio); out = str(tmp_path / "movie.mp4")
    tr.render_movie(studio.ren, copy.deepcopy(spec), out, sources=src)
    js, txt = str(tmp_path / "movie_settings.json"), str(tmp_path / "movie_methods.txt")
    text = open(txt, encoding="utf-8").read().strip()
    assert text.startswith(f"Movies were made with TomoReveal {tr.__version__}.") and "160 × 90 pixels and 10 frames" in text
    rec = json.load(open(js, encoding="utf-8"))
    assert rec["tomoreveal"] == tr.__version__ and rec["movies"] == ["movie.mp4"] and rec["settings"]["shots"] == spec["shots"]
    assert rec["data"] == {"grid_xyz": [256, 320, 48], "voxel_size_A": 10.0}
    for i, s in zip(rec["inputs"], src):
        assert i["name"] == os.path.basename(s["path"]) and i["size"] == os.path.getsize(s["path"])
        assert i["fingerprint"] == pj.fingerprint(s["path"])


def test_clay_says_which_structures_kept_their_colour(st):
    """PLAN-looks 12: the look changes what the picture shows, so the paragraph says so (and nothing for other looks)."""
    from tomoreveal import look as lk
    spec = tr.default_spec(st.ds); lk.apply_look(spec, "cel")
    assert "grey" not in methods.paragraph(spec, st.ds)
    keys = [c["key"] for c in st.ds.classes.values()]; name = st.ds.classes[st.ds.id_of(keys[0])]["name"]
    lk.apply_look(spec, "clay"); lk.set_look(spec, in_colour=[keys[0], "focus"])
    assert (f"All structures except {name} were drawn in one grey; in close-ups, the structures in focus came into "
            "their own colour.") in methods.paragraph(spec, st.ds)
    lk.apply_look(spec, "soft"); spec["shots"][0]["look"] = {"style": "clay"}
    assert "In some parts, structures other than the ones chosen were drawn in one grey." in methods.paragraph(spec, st.ds)


def test_fills_get_one_sentence_word_for_word(st, tmp_path, monkeypatch):
    """PLAN-looks 10.7: a fill is an illustration, and the paragraph says so (nothing when there are none)."""
    from tomoreveal import fills as F
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    spec = tr.default_spec(st.ds)
    assert "fill" not in methods.paragraph(spec, st.ds)
    key = next(c["key"] for c in st.ds.classes.values() if c["name"] == "vesicles")
    spec["fills"] = [F.new_fill({"kind": "inside", "structures": [key], "objects": "all"})]
    _, rep = F.compute(spec, st.ds, spec["fills"][0]); n = sum(rep.get(m, 0) for m in F.METHODS)
    assert n > 0
    assert (f"The inside of {n} objects of vesicles was shown as a soft see-through cloud for illustration (closed shapes filled "
            "in 3D); fills are not part of the segmentation.") in methods.paragraph(spec, st.ds)
    spec["fills"].append(F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, 10]}))
    assert ("for illustration (closed shapes filled in 3D), and other empty space was filled by hand; fills are not part "
            "of the segmentation.") in methods.paragraph(spec, st.ds)
    spec["fills"] = [F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, 10]})]
    assert ("Empty space was shown as a soft see-through cloud for illustration by hand; fills are not part of the "
            "segmentation.") in methods.paragraph(spec, st.ds)
    spec["fills"][0]["in_3d"] = "cut"; spec["fills"][0]["blend"] = "paint"
    assert "Empty space was filled with a flat colour for illustration by hand" in methods.paragraph(spec, st.ds)
    spec["fills"][0]["on"] = False
    assert "fill" not in methods.paragraph(spec, st.ds)


def test_an_opaque_slice(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    spec = tr.default_spec(st.ds); spec["style"].setdefault("tomogram", {}).update(show=True, opacity=1.0); spec["style"]["slice_thickness"] = 5
    from tomoreveal.parts import thickness_of
    assert thickness_of(spec) == 5
    words = methods._tomogram_words(spec, st.ds); assert words.startswith("an opaque slice averaged over 5")
    spec["style"]["tomogram"]["opacity"] = 0.5; assert methods._tomogram_words(spec, st.ds).startswith("a see-through slice (50 % opaque) averaged")
    spec["style"]["slice_thickness"] = 1; spec["style"]["tomogram"]["opacity"] = 1.0; assert methods._tomogram_words(spec, st.ds).startswith("a single opaque slice")
