"""Plan fix3, E-10: imported parts name the same objects, or say that they are not there; parts made with another flip ask."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, object_numbers as on, parts as pt, trparts as T

quiet = lambda *a: None


def studio_of(demo, flip=(), b=1):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=quiet, make_renderer=False)
    if b > 1:
        st.set_bin(b, log=quiet, make_renderer=False)
    if flip:
        st.set_flip(flip, log=quiet, make_renderer=False)
    return st


def movie(ds, ns=(2,), name="vesicles"):
    key = next(c["key"] for c in ds.classes.values() if c["name"] == name); s = tr.default_spec(ds)
    s["shots"] = [pt.window_part_defaults(pt.focus_shot({"items": [{"structure": key, "component": n}]}, "x"), True) for n in ns]
    s["annotations"] = [an.new_arrow([9., 9., 9.], structure=key, component=ns[0], parts=[s["shots"][0]["id"]])]
    return s, key


def here(ds):
    return {c["key"]: {"name": c["name"], "colour": c["color"]} for c in ds.classes.values()}


def test_facts_are_the_same_in_every_view(demo):
    full = studio_of(demo).ds; views = [studio_of(demo, *v).ds for v in ((("z",), 1), ((), 2), (("x", "y"), 4))]
    for c in full.classes.values():
        n = len(full.components(full.id_of(c["key"]))[1]); a = on.facts(full, c["key"], range(1, n + 1))
        assert len(a) == n and sum(v for v, _c in a.values()) == c["voxels"]
        for ds in views:
            if ds.id_of(c["key"]) is not None:
                b = on.facts(ds, c["key"], range(1, n + 1)); assert a.keys() == b.keys() and all(on.same_object(a[i], b[i]) for i in a)
    g = np.random.default_rng(1); lab = g.random((70, 40, 30)) > 0.93  # (objects across the borders of the slabs)
    from scipy import ndimage
    l, n = ndimage.label(lab, structure=on.THREE); t = on.file_facts(lambda a, b: lab[a:b], lab.shape)
    assert t.shape[1] == n + 1 and np.array_equal(t[0, 1:], np.bincount(l.ravel())[1:])
    assert np.allclose((t[1:, 1:] / t[0, 1:]).T[:, ::-1], ndimage.center_of_mass(lab, l, range(1, n + 1)))


def test_the_same_object_at_another_size_and_flip(demo):
    seen = {v: studio_of(demo, *v).ds for v in (((), 1), (("z",), 1), ((), 2), (("x",), 4))}
    for a, A in seen.items():
        s, key = movie(A); data = T.export_data(s, A, [s["shots"][0]["id"]]); assert data["objects"][key]["2"] and data["source"]["flip"] == list(a[0])
        for ds in seen.values():
            rep = {}; new, ids = T.imported(tr.default_spec(ds) | {"shots": []}, data, T.match(data, here(ds)), "scale", grid=ds.shape, ds=ds, report=rep)
            assert new["shots"][0]["target"]["items"][0]["component"] == 2 and not rep["lost"] and not rep["check"]


def test_another_specimen_shows_no_other_object(demo):
    ds = studio_of(demo).ds; s, key = movie(ds, (2, 1)); data = T.export_data(s, ds, [p["id"] for p in s["shots"]])
    data["objects"][key]["2"][0] += 1; rep = {}
    new, ids = T.imported({**tr.default_spec(ds), "shots": []}, data, T.match(data, here(ds)), "same", ds=ds, report=rep)
    assert [p["target"]["items"][0]["component"] for p in new["shots"]] == [0, 1] and new["annotations"][0]["anchor"]["component"] == 0
    assert rep["lost"] == [("part", ids[0]), ("ann", new["annotations"][0]["id"])] and not rep["score"]
    data.pop("objects"); rep = {}; new, ids = T.imported({**tr.default_spec(ds), "shots": []}, data, {}, "same", ds=ds, report=rep)
    assert new["shots"][0]["target"]["items"][0]["component"] == 2 and ("part", ids[0]) in rep["check"]  # (an older file)
    left = T.imported({**tr.default_spec(ds), "shots": []}, data, {key: None}, "same", ds=ds, report=(rep := {})); assert left and not rep["check"]


def test_a_closeup_of_a_model_is_always_there(demo):
    ds = studio_of(demo, (), 2).ds; m = {"id": "abc", "path": "/x/a.pdb", "name": "a"}; s = tr.default_spec(ds); s["models"] = [m]
    s["shots"] = [pt.focus_shot({"class": "model:abc#1", "component": 1}, "x")]; data = T.export_data(s, ds, [s["shots"][0]["id"]]); rep = {}
    new, _ = T.imported({**tr.default_spec(ds), "shots": []}, data, {}, "same", ds=ds, report=rep)
    assert new["shots"][0]["target"]["component"] == 1 and not rep["lost"] and not rep["check"] and data["objects"] == {}


def test_the_question_about_the_flip(demo):
    a, b = studio_of(demo).ds, studio_of(demo, ("z",)).ds; s, _ = movie(a); d = T.export_data(s, a, [s["shots"][0]["id"]])
    assert T.flip_question(d, a) == "" and "not flipped. Here it is flipped in z." in T.flip_question(d, b)
    s, _ = movie(b); e = T.export_data(s, b, [s["shots"][0]["id"]]); assert "flipped in z. Here it is not flipped." in T.flip_question(e, a)
    e["source"].pop("flip"); assert T.flip_question(e, a) == ""


QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_in_the_window(window, tmp_path, monkeypatch):
    app, win, errors = window
    import tomoreveal.gui_trparts as gt
    s, key = movie(win.st.ds); data = T.export_data(s, win.st.ds, [s["shots"][0]["id"]]); data["objects"][key]["2"][0] += 5
    data["source"]["flip"] = ["z"]; f = T.write(str(tmp_path / "o.trparts"), data); n = len(win.spec["shots"]); asked = []; answer = [False]; said = []
    monkeypatch.setattr(gt, "ask_flip", lambda w, text: asked.append(text) or answer[0])
    monkeypatch.setattr(win.working, "add", lambda text, *a, **k: said.append(text))
    before = copy.deepcopy(win.spec); assert gt.import_file(win, f) is None and win.spec == before and "flipped in z" in asked[0]
    answer[0] = True; ids = gt.import_file(win, f); pump(app)
    at = [p["id"] for p in win.spec["shots"]].index(ids[0]) + 1
    assert len(win.spec["shots"]) == n + 1 and any(f"part {at}" in t.lower() and "Choose it again" in t for t in said)
    assert not errors, errors
