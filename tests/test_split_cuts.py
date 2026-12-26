"""Fix set 5, batch 3 (E-02, E-14, E-20): moving cuts through a split and between its halves;
which cuts are on in a part."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, edits, storyboard as sb
from test_section_fade import ds, frames, still  # noqa: F401 (fixture)


def drawn(spec, ds, f):
    """Every cut of a frame as it is drawn (its geometry only, rounded)."""
    r = lambda x: [r(v) for v in x] if isinstance(x, (list, tuple)) else {k: r(v) for k, v in x.items()} if isinstance(x, dict) \
        else round(x, 3) if isinstance(x, float) else x
    return [r(cm.geometry(c)) for c in cm.active(spec, f, ds.shape, cm.reach_of(spec, ds, f))]


def moving(ds, kind="grow", shape="box", ease="gentle", seconds=4.0, **part):
    spec = tr.default_spec(ds); p = still(seconds=seconds, **part); c = cm.new_cut(shape, ds.shape)
    p["cuts"] = {"move": {c["id"]: {"kind": kind, "ease": ease}}}
    spec["cuts"] = [c]; spec["shots"] = [still(), p, still()]
    return spec, p["id"], c["id"]


def split(spec, ds, pid, share=0.5):
    a, n = sb.main_range(sb.build_plan(copy.deepcopy(spec), ds), pid)
    edits.split_part(spec, ds, pid, a + int(n * share)); ids = [p["id"] for p in spec["shots"]]
    return ids[ids.index(pid) + 1]


def shares(spec, ds, pid, cid):
    """How far the cut has moved in each frame of a part (1: at its end)."""
    return [(f.get("cutq") or {}).get(cid, ["", 1.0])[1] for f in frames(spec, ds) if f.get("part") == pid]


@pytest.mark.parametrize("shape,kind,ease", [("box", "grow", "gentle"), ("box", "close", "steady"), ("wedge", "grow", "gentle"),
                                             ("plane", "sweep", "gentle"), ("slab", "grow", "steady")])
def test_a_moving_cut_plays_once_through_a_split(ds, shape, kind, ease):
    spec, pid, cid = moving(ds, kind, shape, ease); whole = [drawn(spec, ds, f) for f in frames(spec, ds)]
    new = split(spec, ds, pid, 0.4)
    assert [drawn(spec, ds, f) for f in frames(spec, ds)] == whole
    split(spec, ds, new, 0.5)  # (three pieces)
    assert [drawn(spec, ds, f) for f in frames(spec, ds)] == whole


@pytest.mark.parametrize("ptype", ["hold", "slide", "focus"])
def test_and_in_the_other_kinds_of_part(ds, ptype):
    spec, pid, cid = moving(ds); old = spec["shots"][1]
    key = ds.key_of(next(iter(ds.meshes)))
    p = sb.focus_shot({"class": key}, "c") if ptype == "focus" else sb.new_part(ptype, seconds=3.0)
    if ptype == "slide":
        p.update({"from": "first", "to": "last", "structures": "above"})
    p.update(id=pid, cuts=old["cuts"]); spec["shots"][1] = p
    whole = [drawn(spec, ds, f) for f in frames(spec, ds)]; split(spec, ds, pid)
    assert [drawn(spec, ds, f) for f in frames(spec, ds)] == whole


@pytest.mark.parametrize("fade", [dict(mode="hidden", whole=True), dict(mode="hidden", fade=1.0)])
def test_a_cut_that_takes_the_slice_too_while_the_slice_fades(ds, fade):
    spec, pid, cid = moving(ds, "close", tomogram=dict(opacity=0.0, fade=0.5) | fade)
    whole = [drawn(spec, ds, f) for f in frames(spec, ds)]
    assert any(len(q) > 2 for f in frames(spec, ds) for q in (f.get("cutq") or {}).values())
    split(spec, ds, pid)
    assert [drawn(spec, ds, f) for f in frames(spec, ds)] == whole
    # and a Hold between the halves: the cut stands still, where the first half stopped
    h = sb.new_part("hold", seconds=1.0); spec["shots"].insert(2, h); fs = frames(spec, ds)
    last = [f for f in fs if f.get("part") == pid][-1]
    assert all(drawn(spec, ds, f) == drawn(spec, ds, last) for f in fs if f.get("part") == h["id"])


def test_between_the_halves_the_cut_stays_where_the_first_stopped(ds):
    spec, pid, cid = moving(ds, ease="steady"); new = split(spec, ds, pid); h = sb.new_part("hold", seconds=1.0)
    spec["shots"].insert(2, h)
    end = shares(spec, ds, pid, cid)[-1]; assert 0.45 < end < 0.55
    assert set(shares(spec, ds, h["id"], cid)) == {end}
    assert shares(spec, ds, new, cid)[0] >= end and shares(spec, ds, new, cid)[-1] == 1.0
    assert set(shares(spec, ds, spec["shots"][-1]["id"], cid)) == {1.0}


def test_one_half_alone_and_the_halves_in_the_other_order(ds):
    spec, pid, cid = moving(ds, ease="steady"); new = split(spec, ds, pid); one, a, b, after = spec["shots"]
    s = dict(spec, shots=[one, a, after]); end = shares(s, ds, pid, cid)[-1]
    assert end < 0.55 and set(shares(s, ds, after["id"], cid)) == {end}  # the second half deleted
    s = dict(spec, shots=[one, b, after]); start = shares(s, ds, new, cid)[0]
    assert 0.45 < start < 0.55 and set(shares(s, ds, one["id"], cid)) == {start}  # the first half deleted
    assert set(shares(s, ds, after["id"], cid)) == {1.0}
    s = dict(spec, shots=[one, b, a, after])
    assert shares(s, ds, new, cid)[-1] == 1.0 and shares(s, ds, pid, cid)[0] == 0.0 and set(shares(s, ds, after["id"], cid)) == {end}


def test_a_whole_part_moves_its_cut_as_before(ds):
    spec, pid, cid = moving(ds, ease="steady", seconds=1.0)
    assert set(shares(spec, ds, spec["shots"][0]["id"], cid)) == {0.0}
    s = shares(spec, ds, pid, cid); n = len(s); assert s == [round(i / (n - 1), 5) for i in range(n)]
    assert all("cutq" not in f for f in frames(spec, ds) if f.get("part") == spec["shots"][2]["id"])


# ---- E-20: a part's own list is about the cuts of the whole movie
def test_a_cut_of_some_parts_follows_its_own_list():
    a, b = dict(id="a", shape="box", only_in=["p"]), dict(id="b", shape="box"); p = dict(id="p"); q = dict(id="q")
    spec = dict(cuts=[a, b], shots=[p, q])
    p["cuts"] = {"on": []}; assert cm.on_in(spec, p) == ["a"]
    p["cuts"] = {"on": ["b"]}; assert cm.on_in(spec, p) == ["a", "b"]
    q["cuts"] = {"on": ["a"]}; assert cm.on_in(spec, q) == []


def test_switching_a_cut_off_and_on_in_a_part_with_its_own_list():
    a, b = dict(id="a", shape="box", only_in=["p"]), dict(id="b", shape="box"); p = dict(id="p", cuts={"on": []})
    spec = dict(cuts=[a, b], shots=[p])
    def put(cut, on):
        new = cm.switched(spec, cut, "p", on); p["cuts"] = {} if new is None else {"on": new}
        return cm.on_in(spec, p)
    assert put(a, False) == [] and p["cuts"] == {"on": []}
    assert put(a, True) == ["a"] and put(b, True) == ["a", "b"] and put(b, False) == ["a"] and put(a, False) == []
    spec["cuts"] = [b]; p["cuts"] = {}; assert put(b, False) == [] and p["cuts"] == {"on": []}  # (kept, not "all of them")
