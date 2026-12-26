"""Plan fix3, E-07, E-15, E-18: models with exported parts: the ones they show, with their own settings and leaders."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import models as M, parts as pt, trparts as T


def part(kind="overview", *hides, **k):
    p = pt.window_part_defaults(pt.new_part(kind, seconds=1.0), True); p.update(copy.deepcopy(k))
    if hides:
        p["each"] = {M.key_of(m): "hide" for m in hides}
    return p


def model(name, **k):
    return {"id": M.new_id(), "path": f"/files/{name}.pdb", "name": name, "place": {"centre": [80., 80., 20.], "rot": [1., 0, 0, 0]}, **k}


def movie(ds, shots, models):
    s = tr.default_spec(ds); s["shots"] = list(shots); s["models"] = copy.deepcopy(list(models)); return s


def into(spec, ds, pick, B, after=None):
    data = T.export_data(spec, ds, [p["id"] for p in pick]); here = {c["key"]: {"name": c["name"], "colour": c["color"]} for c in ds.classes.values()}
    new, ids = T.imported(B, data, T.match(data, here), "same", after=after, grid=ds.shape, ds=ds)
    return data, new, [next(p for p in new["shots"] if p["id"] == i) for i in ids]


names = lambda spec: [m["name"] for m in spec["models"]]
hidden = lambda spec, p: sorted(m["name"] for m in spec["models"] if M.key_of(m) in pt.hidden_in(p))


def test_only_the_models_that_the_parts_show(studio):
    ds = studio.ds; lead = model("lead"); follower = model("follower", follow=lead["id"]); other = model("other")
    a, b = part("overview", lead, follower, other), part("overview", lead, other)
    A = movie(ds, [a, b], [lead, follower, other]); mine = model("mine"); q = part("overview", mine); zoom = part(); off = part("overview", mine, on=False)
    B = movie(ds, [q, zoom, off], [mine])
    data, new, (p,) = into(A, ds, [b], B)
    assert names(data) == ["lead", "follower"] and names(new) == ["mine", "lead", "follower"]
    assert hidden(new, p) == ["lead", "mine"]  # (as in the file; mine shows only in its own part)
    assert [hidden(new, x) for x in new["shots"][:3]] == [["follower", "lead", "mine"], ["follower", "lead"], ["follower", "lead", "mine"]]
    data["models"] = copy.deepcopy(A["models"])  # (a file of an older version holds them all)
    assert names(T.imported(B, data, {}, "same")[0]) == ["mine", "lead", "follower"]
    assert names(into(A, ds, [a], B)[0]) == [] and names(into(A, ds, [b], A)[1]) == names(A)


def test_a_hold_or_step_in_front_shows_what_the_part_before_it_shows(studio):
    ds = studio.ds; mine = model("mine"); q, zoom = part("overview", mine), part(); B = movie(ds, [q, zoom], [mine])
    hold, plain = part("hold"), part(); step = part("hold", step={"change": 1.0}); A = movie(ds, [plain, hold, step], [])
    for pick, at, want in (([hold], zoom, [[]]), ([step], zoom, [[]]), ([hold], q, [["mine"]]), ([plain], zoom, [["mine"]]), ([hold, step], zoom, [[], []]),
                           ([plain, hold], zoom, [["mine"], ["mine"]])):
        _d, new, ps = into(A, ds, pick, B, after=at["id"])
        assert [hidden(new, p) for p in ps] == want


def test_models_are_never_taken_for_a_structure(studio):
    """A model only mentioned (hidden in the part), with the name of a structure here: that structure was hidden instead."""
    ds = studio.ds; here = {"other#1": {"name": "ribosome", "colour": "#ff0000"}, "model:x#1": {"name": "vesicles", "colour": "#00ff00"}}
    data = {"structures": {"model:a#1": {"name": "Ribosome", "colour": "#ff0000"}, "b#1": {"name": "vesicles", "colour": "#00ff00"}}, "parts": [],
            "source": {"grid": [4, 4, 4]}}
    assert T.match(data, here) == {"b#1": None}
    assert T.all_matched({**data, "structures": {"model:a#1": {}}}, {}, (4, 4, 4))
    m = model("ribosome"); p = part("overview", m); q = part(look={"model_colours": {M.key_of(m): {"colour": "#ff0000"}}}, model_place={M.key_of(m): m["place"]})
    A = movie(ds, [p, q], [m])
    d, new, (x,) = into(A, ds, [q], movie(ds, [part()], []))
    assert not [k for k in d["structures"] if k.startswith("model:")] and x["look"] == q["look"] and x["model_place"] == q["model_place"]
    d["structures"][M.key_of(m)] = {"name": "vesicles", "colour": "#000000"}  # (the list of an older file)
    m2 = T.match(d, {"z#1": {"name": "vesicles"}}); got, ids = T.imported(movie(ds, [], []), d, {**m2, M.key_of(m): None}, "same")
    assert m2 == {} and got["shots"][0]["look"] == q["look"]


def test_a_follower_follows_its_own_leader(studio):
    ds = studio.ds; lead = model("lead"); follower = model("follower", follow=lead["id"]); b = part(); A = movie(ds, [b], [lead, follower])
    for clash in ([lead], [lead, follower]):  # (other files with the same numbers)
        B = movie(ds, [part()], [{**model(f"else {m['name']}"), "id": m["id"]} for m in clash])
        _d, new, (p,) = into(A, ds, [b], B); by = {m["name"]: m for m in new["models"]}
        assert M.leader_of(new["models"], by["follower"]) is by["lead"] and len({m["id"] for m in new["models"]}) == len(new["models"])
        assert hidden(new, p) == sorted(m["name"] for m in B["models"])
    _d, new, _p = into(A, ds, [b], movie(ds, [part()], [lead])); assert names(new) == ["lead", "follower"]
    assert new["models"][1]["follow"] == lead["id"]


QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_a_locked_part_stays_as_it_is(window, studio, tmp_path):
    app, win, errors = window
    import tomoreveal.gui_trparts as gt
    m = model("new"); A = movie(win.st.ds, [part()], [m]); f = T.write(str(tmp_path / "m.trparts"), T.export_data(A, win.st.ds, [A["shots"][0]["id"]]))
    pid = win.spec["shots"][0]["id"]; win.editor.set_lock(pid); pump(app)
    assert gt.import_file(win, f); pump(app)
    assert "new" in names(win.spec) and hidden(win.spec, win.spec["shots"][0]) == ["new"] and win.spec["shots"][0]["lock"]
