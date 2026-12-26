"""Plan fix3, E-12: exported parts keep the speed of their group."""
import copy

import tomoreveal as tr
from tomoreveal import groups as G, parts as pt, trparts as T
from tomoreveal.storyboard import build_plan


def frames(spec, ds, pid):
    return sum(f["part"] == pid and f["phase"] == "main" for f in build_plan(copy.deepcopy(spec), ds).frames)


def movie(ds, n=4):
    s = tr.default_spec(ds); s["shots"] = [pt.window_part_defaults(pt.new_part("overview", seconds=1.0), True) for _ in range(n)]
    ids = [p["id"] for p in s["shots"]]; G.new_group(s, ids[1], ids[2], 2.0, "fast"); return s, ids


def test_the_group_goes_with_the_parts(studio):
    ds = studio.ds; A, i = movie(ds); B, _ = movie(ds, 3); B.pop(G.KEY)
    data = T.export_data(A, ds, i); assert [(g["name"], g["first"], g["last"], g["speed"]) for g in data["groups"]] == [("fast", i[1], i[2], 2.0)]
    new, ids = T.imported(B, data, {}, "same")
    assert [frames(new, ds, x) for x in ids] == [frames(A, ds, x) for x in i] and [g["ids"] for g in G.groups_of(new)] == [ids[1:3]]
    one = T.export_data(A, ds, i[2:4]); new, ids = T.imported(B, one, {}, "same")  # (only the end of the group)
    assert [g["ids"] for g in G.groups_of(new)] == [ids[:1]]


def test_twice_into_its_own_project(studio):
    ds = studio.ds; A, i = movie(ds); data = T.export_data(A, ds, i[1:3])
    n1, a = T.imported(A, data, {}, "same"); n2, b = T.imported(n1, data, {}, "same"); gs = G.groups_of(n2)
    assert [g["ids"] for g in gs] == [i[1:3], a, b] and len({g["id"] for g in gs}) == 3 and len({g["name"] for g in gs}) == 3
    G.set_speed(n2, G.group_of(n2, a[0])["id"], 1.0)
    assert (G.speed_of(n2, i[1]), G.speed_of(n2, a[0]), G.speed_of(n2, b[0])) == (2.0, 1.0, 2.0)
    G.remove_group(n2, G.group_of(n2, b[0])["id"]); assert G.speed_of(n2, i[1]) == 2.0


def test_into_the_middle_of_a_group(studio):
    ds = studio.ds; A, i = movie(ds); B, j = movie(ds); G.set_speed(B, G.groups_of(B)[0]["id"], 0.5); rep = {}
    new, ids = T.imported(B, T.export_data(A, ds, i[1:3]), {}, "same", after=j[1], report=rep)
    assert [g["ids"] for g in G.groups_of(new)] == [[j[1], *ids, j[2]]] and rep["group"]["speed"] == 0.5
    rep = {}; T.imported(B, T.export_data(A, ds, i[1:3]), {}, "same", after=j[2], report=rep); assert "group" not in rep
