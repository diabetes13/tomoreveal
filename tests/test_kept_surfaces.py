"""Fix set 5, batch 4 (P-09, P-17): what is kept while a cut or the slice moves does not grow with every frame, and a
structure drawn without some of its objects is cut like the structure."""
import copy

import numpy as np
import pytest
import pyvista as pv

import tomoreveal as tr
from tomoreveal import cuts as cm, fills as F, objects as ob, storyboard as sb
from test_section_fade import ds  # noqa: F401 (fixture)

SIZE = (240, 136)
TILTED, STRAIGHT = [-1.0, 0.3, 0.0], [-1.0, 0.0, 0.0]


@pytest.fixture
def balls(needs_3d):
    """One structure of three balls along x, in a renderer: (Studio, structure id, key)."""
    nz, ny, nx = 60, 120, 160; L = np.zeros((nz, ny, nx), np.int16); Z, Y, X = np.mgrid[:nz, :ny, :nx]
    for (x, y, z), r in (((40, 60, 30), 14), ((85, 60, 30), 10), ((125, 60, 30), 14)):
        L[(X - x) ** 2 + (Y - y) ** 2 + (Z - z) ** 2 < r * r] = 1
    st = tr.Studio(headless=True); st.add_arrays(L, "balls") if hasattr(st, "add_arrays") else st.load([_written(L)], log=lambda *a: None)
    st.ensure_renderer(); k = next(iter(st.ds.meshes))
    return st, k, st.ds.key_of(k)


def _written(L):
    import os
    import tempfile
    p = os.path.join(tempfile.mkdtemp(), "balls_labels.mrc"); tr.write_mrc(p, L, 10.0)
    return p


def plane(ds, normal, at=(100, 60, 30)):
    c = cm.new_cut("plane", ds.shape); c["plane"] = {"point": list(at), "normal": list(normal)}
    return c


def middle(spec, ds, pid, want=lambda f: True):
    fs = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == pid and f.get("phase") == "main" and want(f)]
    return fs[len(fs) // 2]


def drawn_beyond(ren, act, normal, at=(100, 60, 30)):
    """Points of this actor drawn on the side a cut takes away."""
    if act is None or not act.GetVisibility():
        return 0
    P = np.asarray(pv.wrap(act.GetMapper().GetInput()).points); n = np.array(normal) / np.linalg.norm(normal)
    on = (P - np.array(at)) @ n < -1.0; pc = act.GetMapper().GetClippingPlanes()
    for i in range(pc.GetNumberOfItems()):
        p = pc.GetItem(i); on &= (P - np.array(p.GetOrigin())) @ np.array(p.GetNormal()) >= 0
    return int(on.sum())


@pytest.mark.parametrize("normal", [TILTED, STRAIGHT], ids=["tilted", "straight"])
@pytest.mark.parametrize("kind", ["spin", "turn", "lift", "explode", "fade"])
def test_the_rest_stays_cut_while_an_object_moves(balls, kind, normal):
    st, k, key = balls; spec = tr.default_spec(st.ds); q = sb.new_part("hold", seconds=1.0); q["object_move"] = ob.new_move([(key, 1)], kind=kind)
    spec["cuts"] = [plane(st.ds, normal)]; spec["shots"].append(q); f = middle(spec, st.ds, q["id"], lambda f: f.get("om")); st.ren.draw(f, spec, SIZE)
    assert drawn_beyond(st.ren, st.ren.actors[k], normal) == 0
    assert np.asarray(st.ren.actors[k].GetMapper().GetInput().GetBounds())[0] > 60  # (the first ball is drawn on its own)


@pytest.mark.parametrize("opacity", [0.4, 1.0])
@pytest.mark.parametrize("fx", [None, "section", "halves"])
def test_the_rest_stays_cut_in_a_closeup_and_with_its_cut_effect(balls, fx, opacity):
    st, k, key = balls; spec = tr.default_spec(st.ds); q = sb.new_part("focus", seconds=2.0, target=sb.make_target([(key, 2)]))
    q["others"] = {"color": "keep", "opacity": opacity}
    if fx:
        q["animation"] = {"kind": "cut", "mode": fx}
    spec["cuts"] = [plane(st.ds, TILTED)]; spec["shots"].append(q); f = dict(middle(spec, st.ds, q["id"]))
    if fx:
        f["fx"] = {"cut": {"normal": [0.0, 1.0, 0.0], "origin": [85.0, 60.0, 30.0], "mode": fx}}
    st.ren.draw(f, spec, SIZE); assert drawn_beyond(st.ren, st.ren.actors[k], TILTED) == 0


def moving(ds, key, fx=None):
    spec = tr.default_spec(ds); q = sb.new_part("focus", seconds=3.0, target=sb.make_target([(key, 1)])); q["others"] = {"color": "keep", "opacity": 0.3}
    c = plane(ds, TILTED, (80, 60, 30)); q["cuts"] = {"move": {c["id"]: {"kind": "sweep"}}}; spec["cuts"] = [c]; spec["shots"] = [q]
    return spec, [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["phase"] == "main"]


def test_a_moving_cut_keeps_one_surface_not_one_per_frame(balls):
    st, k, key = balls; spec, fs = moving(st.ds, key)
    for f in fs[10:50]:
        st.ren.draw(f, spec, SIZE)
    kept = [q for _own, q in st.ren._fx_meshes._d if q[2] == "rest"]
    assert len({tuple(np.ravel(f["cutq"][spec["cuts"][0]["id"]][1])) for f in fs[10:50]}) > 30 and len(kept) == 1


def test_at_most_32_are_kept_and_what_one_picture_needs_stays(balls):
    st, k, _ = balls; r = st.ren
    for i in range(50):
        r._draws += 1; r._soften_now = {"x": i}; assert r._fx_mesh(k, (1,), "rest") is not None
    assert len(r._fx_meshes) <= 32
    first = [None] * 40  # (40 at once: made once, then found again)
    for round_ in range(3):
        r._draws += 1
        for i in range(40):
            r._soften_now = {"y": i}; m = r._fx_mesh(k, (2,), "rest"); assert first[i] is None or first[i] is m; first[i] = m
    r._soften_now = {}


def test_the_faces_of_a_moving_slice_and_cut_use_the_same_picture_objects(balls):
    st, k, key = balls; ds = st.ds; spec = tr.default_spec(ds); p = sb.new_part("slide", seconds=2.0, structures="above"); spec["shots"] = [p]
    spec["fills"] = [F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, ds.shape[0] - 1]}, colour="#ff00ff", blend="paint", in_3d="cut")]
    fs = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["phase"] == "main" and f.get("reveal")]
    seen = set()
    for f in fs[::4]:
        st.ren.draw(f, spec, SIZE)
        seen |= {f["k"]} if any(a.GetVisibility() for a in st.ren.fill_actors.values()) else set()
    assert len(seen) > 8 and len(st.ren.fill_actors) == 1


@pytest.mark.parametrize("shape", ["slab", "two planes"])
def test_two_faces_on_the_same_axis_at_once(balls, shape):
    st, k, key = balls; ds = st.ds; spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=0.5); spec["shots"] = [p]
    spec["fills"] = [F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, ds.shape[0] - 1]}, colour="#ff00ff", blend="paint", in_3d="cut")]
    if shape == "slab":
        c = cm.new_cut("slab", ds.shape); c.update(plane={"point": [85, 60, 30], "normal": [1.0, 0, 0]}, width=10.0, keep="inside"); cs = [c]
    else:
        cs = [plane(ds, [1.0, 0, 0], (40, 60, 30)), plane(ds, [-1.0, 0, 0], (120, 60, 30))]
    for c in cs:
        c.update(cap="solid", applies_to="all")
    spec["cuts"] = cs; f = middle(spec, ds, p["id"]); st.ren.draw(f, spec, SIZE)
    def faces():  # (across x: not the slice's own)
        return [a for a in st.ren.fill_actors.values() if a.GetVisibility() and a.GetBounds()[1] - a.GetBounds()[0] < 1.0]
    on = faces(); xs = sorted(round(a.GetBounds()[0]) for a in on)
    assert len(on) == 2 and xs[1] - xs[0] >= 9
    spec["cuts"] = []; st.ren.draw(middle(spec, ds, p["id"]), spec, SIZE); assert not faces()
