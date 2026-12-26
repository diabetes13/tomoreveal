"""Plan fix3, E-06: the cuts and arrows of exported parts apply to the imported parts only, and each once."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, cuts as cm, parts as pt, section as sec, trparts as T
from tomoreveal.storyboard import build_plan


def still(**k):
    p = pt.window_part_defaults(pt.new_part("overview", seconds=1.0), True); p.update(copy.deepcopy(k)); return p


def movie(ds, shots, cuts=()):
    s = tr.default_spec(ds); s["shots"] = list(shots); s["cuts"] = list(cuts); return s


def box(ds, name="Cut 1", x=None, only=None):
    c = cm.new_cut("box", ds.shape, name=name); c["box"] = {"x": x, "y": None, "z": None}
    if only is not None:
        c["only_in"] = only
    return c


def carried(spec, ds, parts, into, after=None):
    data = T.export_data(spec, ds, [p["id"] for p in parts])
    here = {c["key"]: {"name": c["name"], "colour": c["color"]} for c in ds.classes.values()}
    return T.imported(into, data, T.match(data, here), "same", after=after, grid=ds.shape, ds=ds)


def drawn(spec, ds, pid):
    """The ranges of the cuts in each main frame of a part."""
    fs = [f for f in build_plan(copy.deepcopy(spec), ds).frames if f["part"] == pid and f["phase"] == "main"]
    return [sorted([[round(v, 2) for v in r] for r in cm.box_range(c, ds.shape)] for c in cm.active(spec, f, ds.shape, cm.reach_of(spec, ds, f)))
            for f in fs]


def test_a_cut_of_the_file_does_not_cut_the_parts_that_were_here(studio):
    ds = studio.ds; a, b = still(), still()
    wide, shared = box(ds, x=[10, 200]), box(ds, x=[30, 90]); shared["only_in"] = [a["id"], b["id"]]
    A = movie(ds, [a, b], [wide, shared]); mine = box(ds, "mine", [5, 9]); q = still(); B = movie(ds, [q], [mine])
    new, ids = carried(A, ds, [a], B)
    assert cm.on_in(new, new["shots"][0]) == [mine["id"]]
    assert len(cm.on_in(new, new["shots"][1])) == 2 and mine["id"] not in cm.on_in(new, new["shots"][1])
    assert all(c["only_in"] == ids for c in new["cuts"][1:])  # (b was not exported: not named)
    old = T.export_data(A, ds, [a["id"]]); old["cuts"] = copy.deepcopy(A["cuts"])  # (a file of an older version)
    new, ids = T.imported(B, old, {}, "same")
    assert cm.on_in(new, new["shots"][0]) == [mine["id"]] and all(c["only_in"] == ids for c in new["cuts"][1:])


def test_into_its_own_project_each_cut_and_arrow_once(studio):
    ds = studio.ds; a, b = still(), still(); A = movie(ds, [a, b], [box(ds, x=[10, 200])])
    A["annotations"] = [an.new_arrow([10., 20., 5.], label="all", parts="all"), an.new_arrow([1., 2., 5.], label="own", parts=[a["id"]])]
    new, ids = carried(A, ds, [a], A); again, more = carried(A, ds, [a], new)
    for spec, pid in ((new, ids[0]), (again, more[0])):
        assert drawn(spec, ds, pid) == drawn(A, ds, a["id"]) and len(drawn(spec, ds, pid)[0]) == 1
        assert sorted(x["label"]["text"] for x in spec["annotations"] if an.shown_in(x, pid)) == ["all", "own"]
    assert [len(cm.on_in(again, p)) for p in again["shots"]] == [1, 1, 1, 1]
    only = copy.deepcopy(A); only["annotations"][0]["show"]["parts"] = [b["id"]]  # (here it is not for all parts any more)
    new, ids = carried(A, ds, [a], only)
    assert sorted(x["label"]["text"] for x in new["annotations"] if an.shown_in(x, ids[0])) == ["all", "own"]


def test_a_painted_cross_section_keeps_its_own_cut(studio):
    ds = studio.ds; A = movie(ds, [still()]); p, _cut = sec.new_section(A, ds.shape, at=20); A["shots"].append(p)
    new, ids = carried(A, ds, [p], A); q = new["shots"][-1]
    assert q["section"]["cut"] != p["section"]["cut"] and q["section"]["cut"] in cm.on_in(new, q)
    width = lambda x: cm.find(new, x["section"]["cut"])["width"]
    was = width(p); sec.set_depth(new, q, 30.0)
    assert width(p) == was and width(q) == pytest.approx(30.0)


def test_a_cut_that_a_part_left_behind_moves(studio):
    ds = studio.ds; c = box(ds, "walls", [64, 191]); mv = {"move": {c["id"]: {"kind": "close", "ease": "steady"}}}
    before, one, between, two, after = still(), still(cuts=mv), still(), still(cuts=mv), still()
    A = movie(ds, [before, one, between, two, after], [c]); names = [p["id"] for p in A["shots"]]
    whole = [[0.0, float(n - 1)] for n in ds.shape[::-1]]
    for pick in ([before], [between], [after], [between, two], [between, two, after], [one, between], [before, one], [one, between, two, after]):
        new, ids = carried(A, ds, pick, movie(ds, []))
        for p, i in zip(pick, ids):
            want, got = drawn(A, ds, p["id"]), drawn(new, ds, i)
            if p is before and one not in pick:  # (waits at its start: at the volume's edge, whatever is shown there)
                assert got and all(g == [whole] for g in got)
            else:
                assert got[16:-8] == want[16:-8], [names.index(q["id"]) for q in pick]
    assert A["cuts"] == [c] and "on" not in A["shots"][2].get("cuts", {})  # (the project itself is not changed)


def test_a_cut_added_to_an_imported_part_later(studio):
    ds = studio.ds; a = still(); B = movie(ds, [still()], [box(ds, "mine", [5, 9])])
    new, ids = carried(movie(ds, [a]), ds, [a], B); q = new["shots"][-1]
    c = box(ds, "added", [50, 100], [q["id"]]); new["cuts"] += [c, box(ds, "later, whole movie", [7, 8])]
    q["cuts"]["move"] = {c["id"]: {"kind": "close", "ease": "steady"}}
    got = drawn(new, ds, q["id"])
    assert all(len(f) == 1 for f in got) and got[-1][0][0] == [50.0, 100.0] != got[0][0][0]
