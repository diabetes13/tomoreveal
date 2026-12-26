"""Plan fix3, P-06: the methods text says what was done, and nothing that was not."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import methods, model_flips as MF, models as M, storyboard as sb
from test_model_flips import box
from test_models import write_pdb


@pytest.fixture
def scene(demo, tmp_path):
    """(settings, volume, sources): a box model beside the demo's segmentation."""
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    p, _Q = box(tmp_path / "thing.stl"); m = M.new_model(p); s = tr.default_spec(st.ds); s["models"] = [m]
    st.set_models([m], 10.0, log=lambda *a: None, make_renderer=False); s["shots"] = [sb.new_part("overview", seconds=2.0), sb.new_part("overview", seconds=2.0)]  # (both show the model)
    return s, st, m


def said(s, st):
    return methods.paragraph(s, st.ds, methods.sources(st))


def test_how_a_model_was_placed(scene):
    s, st, m = scene; at = dict(centre=[60.0, 60.0, 20.0], rot=[1.0, 0, 0, 0]); head = "The mesh thing.stl was drawn as it is"
    fit = dict(structure="gone", name="membrane", point=[60.0, 60.0, 20.0], fits=[dict(at)], chosen=0)
    m["place"] = dict(at); assert f"{head}, placed." in said(s, st)
    key = st.ds.classes[1]["key"]; m["place"] = dict(at, on=dict(structure=key, point=[1, 2, 3], axis="z"))
    assert f"{head}, placed by hand standing on the surface of " in said(s, st)
    m["place"] = dict(at, fit=dict(fit)); assert f"{head}, fitted into one object of membrane by the overlap of their shapes." in said(s, st)
    m["place"]["fit"]["moved"] = True; assert f"{head}, fitted into one object of membrane by the overlap of their shapes, then moved by hand." in said(s, st)
    m["place"] = MF.bin_place(dict(at, fit=dict(fit)), 0.5); assert f"{head}, fitted into one object of membrane by the overlap of their shapes." in said(s, st)
    m["place"] = dict(at, fit=dict(fit)); sb.flip_spec(s, st.ds.shape, ("x",)); assert f"{head}, placed." in said(s, st)
    sb.flip_spec(s, st.ds.shape, ("y",)); assert f"{head}, fitted into one object of membrane by the overlap of their shapes." in said(s, st)


def test_not_to_scale(scene):
    s, st, m = scene; at = dict(centre=[60.0, 60.0, 20.0], rot=[1.0, 0, 0, 0]); key = M.key_of(m); m["place"] = dict(at)
    s["shots"][1]["model_place"] = {key: dict(at, centre=[50.0, 50.0, 20.0])}; assert "to scale" not in said(s, st)  # only moved
    s["shots"][1]["model_place"] = {key: dict(at, scale=3.0)}; assert "and shown at 3 times its real size in some parts (not to scale)" in said(s, st)
    s["shots"][1]["on"] = False; assert "to scale" not in said(s, st)
    lead = copy.deepcopy(m); lead.update(id="lead", place=dict(at, scale=2.0)); m["follow"] = "lead"; s["models"].append(lead)
    s["shots"][1].pop("model_place"); assert "and shown at 2 times its real size (not to scale)" in said(s, st)


def test_surfaces_are_not_said_of_models(scene, demo):
    s, st, m = scene; t = said(s, st); assert "Surfaces were made from" in t
    a = methods._surface_words(s, st.ds)[0]; st.ds.params = {**st.ds.params, M.key_of(m): {"smoothing": 30, "soften": 1}}
    assert methods._surface_words(s, st.ds)[0] == a and "thing:" not in a
    only = tr.Studio(headless=True); only.add_files([demo["tomogram"]], log=lambda *a: None, make_renderer=False)
    only.set_models([m], 10.0, log=lambda *a: None, make_renderer=False); t = said(dict(tr.default_spec(only.ds), models=[m]), only)
    assert "marching cubes" not in t and "The mesh thing.stl" in t


def test_no_voxel_size_no_nanometres(scene, monkeypatch):
    from tomoreveal import fills as F
    s, st, m = scene; key = next(c["key"] for c in st.ds.classes.values() if c["name"] == "membrane"); s["models"] = []
    s["fills"] = [F.new_fill({"kind": "inside", "structures": [key], "objects": "all"}, method="bridge")]
    k = st.ds.id_of(key); monkeypatch.setattr(F, "compute", lambda *a, **q: (None, {"bridge": 2}))
    import pyvista as pv
    mesh = st.ds.meshes[k].copy(); mesh.field_data["thickness"] = np.array([4.0]); st.ds.meshes[k] = mesh
    from tomoreveal.volumes import FLAT
    st.ds.params = {**st.ds.params, key: {"soften": FLAT}}
    t = said(s, st); assert "gaps up to 16 nm bridged" in t and "drawn as flat sheets 4 nm thick" in t
    monkeypatch.setattr(st.ds, "vox", 1.0); assert "gaps up to 160 voxels bridged" in said(s, st)  # (1 Å in a header: not trusted)
    monkeypatch.setattr(st.ds, "vox", None); t = said(s, st)
    assert " nm" not in t and "gaps up to 16 voxels bridged" in t and "drawn as flat sheets 4 voxels thick" in t


def test_clip_times_with_pauses_and_flights(scene, tmp_path):
    s, st, m = scene; s["models"] = []
    clip = sb.new_part("clip", seconds=3.0); clip["path"] = str(tmp_path / "x.mp4"); a, b = s["shots"]
    a.clear(); a.update(sb.new_part("slide", seconds=2.0)); a.update(pause_before=0.0, pause_after=0.0); s["shots"] = [a, clip, b]; fps = s["output"].get("fps", 30)

    def times():
        fs = sb.build_plan(copy.deepcopy(s), st.ds).frames; idx = [i for i, f in enumerate(fs) if f["part"] == clip["id"] and f["phase"] in ("main", "pause")]
        return f"About seconds {round(idx[0] / fps, 1):g}–{round((idx[-1] + 1) / fps, 1):g} of the movie are a clip from x.mp4"
    start = float(times().split()[2].split("–")[0]); assert times() in said(s, st)
    a["pause_after"] = 3.0; assert f"About seconds {start + 3:g}–{start + 6:g} " in times() and times() in said(s, st)
    a["view"] = dict(tilt=80, az=120, zoom=2.0); a["seconds"] = 4.0; s["shots"].insert(0, sb.new_part("overview", seconds=4.0)); t = times()
    assert t in said(s, st) and float(t.split()[2].split("–")[0]) > 11  # (the parts and the pause: 11 s; a flight takes time too)


def test_a_close_up_in_another_form(demo, tmp_path):
    p = write_pdb(str(tmp_path / "helices.pdb")); m = M.new_model(p); st = tr.Studio(headless=True)
    st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False); st.set_models([m], 10.0, log=lambda *a: None, make_renderer=False)
    s = tr.default_spec(st.ds); s["models"] = [m]; key = M.key_of(m); h = sb.new_part("overview", seconds=1.0); s["shots"] = [h]
    assert "(the sum of a Gaussian for each atom)." in said(s, st) or "(the sum of a Gaussian for each atom), " in said(s, st)
    m["look"]["close"] = "cartoon"; assert "each atom), and from close up as a cartoon (ribbons)" in said(s, st)
    m["look"]["close"] = "same"; h["look"] = {"models": {key: "sticks"}}; assert "each atom), and in some parts as sticks" in said(s, st)
    h["look"] = {"models": {key: "far"}}; assert "in some parts as" not in said(s, st)
