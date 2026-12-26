"""Plan fix3, batch 2: values that belong to a point of a surface stay with it: when the objects move apart (P-02) and when a
cut takes a part of a structure away (P-05). And the curvature of round objects is right (P-10)."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, objects as ob, storyboard as sb, surface_styles as ss

SHAPE = (40, 100, 300); C = 150
BALLS = [((C - 33, 43, 20), 4), ((C - 33, 57, 20), 4), ((C - 60, 50, 20), 18), ((C + 33, 43, 20), 4), ((C + 33, 57, 20), 4), ((C + 60, 50, 20), 18)]


@pytest.fixture(scope="module")
def balls(tmp_path_factory, needs_3d):
    """Small balls that land where large ones were, once they have moved apart (1 nm voxels)."""
    import mrcfile
    lab = np.zeros(SHAPE, np.int16); z, y, x = np.indices(SHAPE)
    for (cx, cy, cz), r in BALLS:
        lab[(x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2 < r * r] = 1
    p = str(tmp_path_factory.mktemp("balls") / "balls.mrc")
    with mrcfile.new(p) as m:
        m.set_data(lab); m.voxel_size = 10.0
    st = tr.Studio(headless=True); st.load([p], log=lambda *a: None, as_labels=[p]); st.ensure_renderer(); return st


def apart(ds, style, cuts=()):
    """(settings, the frame with the objects furthest apart, the same frame with them in place)"""
    k = next(iter(ds.classes)); key = ds.classes[k]["key"]; s = tr.default_spec(ds); s["classes"][key]["style"] = style
    h = sb.new_part("hold", seconds=2.0); h["object_move"] = ob.new_move([(key, None)], kind="explode"); s["shots"].append(h)
    if cuts:
        s["cuts"] = list(cuts)
    fs = sb.build_plan(copy.deepcopy(s), ds).frames
    f = max((f for f in fs if (f.get("om") or {}).get("ex")), key=lambda f: f["om"]["ex"]["a"]); still = dict(f); still.pop("om")
    return k, s, f, still


def where(ds, k, f):
    """[(middle of ball i when moved apart, radius)]"""
    c = np.asarray(f["om"]["c"], float); a = f["om"]["ex"]["a"] * f["om"]["ex"].get("far", 1.0)
    return [(np.asarray(b, float) + (np.asarray(b, float) - c) * a, r) for b, r in BALLS]


@pytest.mark.parametrize("kind", ["normal", "dots"])
@pytest.mark.parametrize("cutting", [False, True])
def test_sizes_go_with_the_objects_when_they_move_apart(balls, kind, cutting):
    ds, ren = balls.ds, balls.ren
    c = cm.new_cut("plane", ds.shape); c["plane"] = {"point": [C, 50, 24], "normal": [0.0, 0.3, -1.0]}
    k, s, f, _ = apart(ds, dict(kind=kind, point_size=4.0, colour_by=dict(by="size")), [c] if cutting else ())
    ren.draw(f, s, (320, 180)); act = ren.actors[k]; P = np.asarray(ren._drawn_mesh(k, act).points, float); rgb = act._cb_rgb
    lo, hi = (ren._cb_keys[ds.classes[k]["key"]][q] for q in ("lo", "hi")); cb = ss.colour_of(s["classes"][ds.classes[k]["key"]]["style"])
    assert lo == pytest.approx(7.0, abs=0.6) and hi > 30 and len(rgb) == len(P)
    for (m, r) in where(ds, k, f):
        near = np.linalg.norm(P - m, axis=1) < r + 1.5; want = ss.to_rgb([lo if r == 4 else hi], lo, hi, cb)[0]
        assert near.any() and np.abs(rgb[near] - want).max() < 0.02, (m, r)
    assert sum((np.linalg.norm(P - m, axis=1) < r + 1.5).sum() for m, r in where(ds, k, f)) == len(P)  # all moved


@pytest.mark.parametrize("kind", ["mesh", "square_mesh", "mesh_surface"])
def test_every_object_moved_apart_has_its_lines(balls, kind):
    ds, ren = balls.ds, balls.ren; k, s, f, still = apart(ds, dict(kind=kind))
    for g, places in ((still, BALLS), (f, where(ds, k, f))):
        ren.draw(g, s, (320, 180)); la = ren._line_actor(ren.actors[k]); L = la._lines; mid = L.seg_c[~L.inner]
        for m, r in places:
            assert (np.linalg.norm(mid - np.asarray(m), axis=1) < r + 2).any(), (kind, m, r)


def test_the_outline_moves_with_the_objects(balls):
    import pyvista as pv
    ds, ren = balls.ds, balls.ren; k, s, f, _ = apart(ds, dict(kind="cartoon")); ren.draw(f, s, (320, 180))
    src = np.asarray(pv.wrap(ren.sil_actors[k].GetMapper().GetInputAlgorithm().GetInput()).points)
    assert src[:, 0].min() < min(m[0] - r for m, r in where(ds, k, f)) + 2


# ---- P-05
@pytest.mark.parametrize("by", ["distance", "curvature", "size"])
@pytest.mark.parametrize("soft", [None, 3])
def test_a_cut_does_not_change_what_was_measured(studio, by, soft):
    ds, ren = studio.ds, studio.ren; K = {c["name"]: c["key"] for c in ds.classes.values()}; nz, ny, nx = ds.shape
    s = tr.default_spec(ds); s["data"] = {"voxel_size_nm": 1.0}; name = "membrane" if soft else "vesicles"; other = "vesicles" if soft else "membrane"
    s["classes"][K[name]]["style"] = dict(kind="normal", colour_by=dict(by=by, to=K[other], within=60.0))
    p = sb.new_part("overview", motion="none", seconds=1.0); s["shots"] = [p]
    if soft:
        p["look"] = {"soften": soft}
    k = ds.id_of(K[name]); got = {}
    c = cm.new_cut("plane", ds.shape); c["plane"] = {"point": [nx / 2, ny / 2, nz / 2], "normal": [0.7, 0.5, 0.5]}
    for cuts in ((), (c,)):
        s["cuts"] = list(cuts); f = sb.build_plan(copy.deepcopy(s), ds).frames[5]; ren.draw(f, s, (320, 180)); mesh = ren.mesh_of(k)
        v, lo, hi = ren._values_of(s, k, mesh, ss.colour_of(s["classes"][K[name]]["style"])); got[len(cuts)] = (np.asarray(mesh.points, float), v, lo, hi)
    (P0, v0, lo0, hi0), (P1, v1, lo1, hi1) = got[0], got[1]
    assert (lo0, hi0) == (lo1, hi1) and 0 < len(P1) < len(P0)
    from scipy.spatial import cKDTree
    d, i = cKDTree(P0).query(P1); same = d < 1e-4; assert same.sum() > 100 and np.array_equal(v0[i[same]], v1[same])


# ---- P-10
@pytest.mark.parametrize("r", [4, 6, 8, 12, 14, 24])
def test_the_curvature_of_a_ball(r):
    from tomoreveal.volumes import surface
    n = 2 * r + 16; z, y, x = np.indices((n, n, n)) - (n - 1) / 2 - 0.13
    m = surface(x * x + y * y + z * z < r * r, (0, 0, 0), 15, 1, 0, (n, n, n))
    assert np.mean(ss._curvature(m)) * r == pytest.approx(1.0, abs=0.05)


def test_the_curvature_of_other_shapes():
    from tomoreveal.volumes import surface
    z, y, x = np.indices((50, 90, 90)) - np.array([24.5, 44.5, 44.5])[:, None, None, None]
    flat = surface(np.abs(z) < 5, (0, 0, 0), 15, 1, 0, (50, 90, 90)); P = np.asarray(flat.points) - [44.5, 44.5, 24.5]
    mid = (np.abs(P[:, :2]) < 25).all(1); assert np.abs(ss._curvature(flat)[mid]).max() < 0.004
    saddle = surface(np.abs(z - (x * x - y * y) / 160) < 4, (0, 0, 0), 15, 1, 0, (50, 90, 90)); P = np.asarray(saddle.points) - [44.5, 44.5, 24.5]
    mid = (np.abs(P[:, :2]) < 15).all(1); assert abs(ss._curvature(saddle)[mid].mean()) < 0.004
    tube = surface((y * y + z * z < 100), (0, 0, 0), 15, 1, 0, (50, 90, 90)); P = np.asarray(tube.points) - [44.5, 44.5, 24.5]
    assert ss._curvature(tube)[np.abs(P[:, 0]) < 20].mean() == pytest.approx(0.05, rel=0.06)  # (1 / 2r)
