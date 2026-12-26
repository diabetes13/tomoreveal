"""Plan fix3, batch 2: one answer to "where is the slice" (slice_place.py). In a slide at an angle the cuts, the clip box, the
arrows, the scale bar, averaged slices and the depth effects follow the tilted plane; and a cut stays where it is in the volume
when a model stands somewhere else in a step."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, models as M, storyboard as sb

TOL = 0.05  # voxels


def middle(ds):
    return np.array([(n - 1) / 2 for n in ds.shape[::-1]])


def cut(ds, shape="box", **k):
    c = cm.new_cut(shape, ds.shape, applies_to=k.pop("applies_to", "all")); c.update(k); return c


def slide(ds, axis="any", cuts=(), clip=None, mode="above", move=None, tilt=30.0, turn=20.0, n=1, **more):
    """(settings, n frames of a slide)"""
    s = tr.default_spec(ds); p = sb.new_part("slide", seconds=2.0); s["shots"] = [p]; s.update(more)
    p.update(slice_axis=axis, slice_angle={"tilt": tilt, "turn": turn}, structures=mode)
    if cuts:
        s["cuts"] = [copy.deepcopy(c) for c in cuts]
    if clip:
        s["clip"] = clip
    if move:
        p["cuts"] = {"move": {cuts[0]["id"]: {"kind": move, "ease": "steady"}}}
    fs = [f for f in sb.build_plan(copy.deepcopy(s), ds).frames if f.get("phase") == "main"]
    return s, [fs[int(i)] for i in (np.linspace(2, len(fs) - 3, n) if n > 1 else [len(fs) // 2])]


def drawn(act):
    """(points of the actor's surface in the volume, which of them its clipping planes keep)."""
    import pyvista as pv
    P = np.asarray(pv.wrap(act.GetMapper().GetInput()).points, float); T = act.GetUserMatrix()
    if T is not None:
        A = np.array([[T.GetElement(i, j) for j in range(4)] for i in range(4)]); P = P @ A[:3, :3].T + A[:3, 3]
    keep = np.ones(len(P), bool); pc = act.GetMapper().GetClippingPlanes()
    for i in range(pc.GetNumberOfItems()):
        keep &= (P - np.array(pc.GetItem(i).GetOrigin())) @ np.array(pc.GetItem(i).GetNormal()) >= -1e-3
    return P, keep


def allowed(s, f, ds, key, Q, t):
    """Points of Q that frame f should show: beyond the slice, in the clip box and in what its cuts keep (t voxels strict)."""
    w = np.ones(len(Q), bool); k = f.get("cut") or ("above" if f["reveal"] else "none")
    if k == "above":
        if f.get("ax") == "any":
            n = np.asarray(f["an"], float); n /= np.linalg.norm(n); w &= (Q - middle(ds)) @ n - f["ak"] - 0.5 >= t
        elif f.get("ax") in ("x", "y"):
            w &= Q[:, "xy".index(f["ax"])] - f["ak"] - 0.5 >= t
        else:
            w &= Q[:, 2] - f["k"] - 0.5 >= t
    cb = sb.clip_box(s, ds.shape)
    if cb:
        w &= np.all((Q >= np.array(cb[0]) - 0.5 + t) & (Q <= np.array(cb[1]) + 0.5 - t), 1)
    for c in cm.active(s, f, ds.shape, cm.reach_of(s, ds, f) if f.get("cutq") else None):
        if cm.applies(c, key):
            w &= np.asarray(cm.kept_distance(c, Q[:, 0], Q[:, 1], Q[:, 2], ds.shape)) >= t
    return w


def wrong(ren, s, f):
    """(points drawn, of them where nothing should be, points missing)"""
    from scipy.spatial import cKDTree
    ds = ren.ds; ren.draw(f, s, (320, 180)); tot = bad = lost = 0
    for k, act in ren.actors.items():
        if not act.GetVisibility():
            continue
        key = ds.classes[k]["key"]; P, keep = drawn(act); got = P[keep]; tot += len(got)
        bad += int((~allowed(s, f, ds, key, got, -TOL)).sum())
        whole = np.asarray(ds.meshes[k].points, float); want = whole[allowed(s, f, ds, key, whole, TOL)]
        if len(want):
            lost += len(want) if not len(got) else int((cKDTree(got).query(want)[0] > TOL).sum())
    return tot, bad, lost


def kinds(ds):
    nz, ny, nx = ds.shape; k0 = next(iter(ds.classes.values()))["key"]
    x34 = {"x": [int(nx * 0.75), nx - 1], "y": None, "z": None}; zc = {"x": None, "y": None, "z": [nz // 2, nz - 1]}
    return {"box from 3/4 of X": [cut(ds, box=x34)], "box from the middle of Z": [cut(ds, box=zc)],
            "one structure only": [cut(ds, box=x34, applies_to=[k0])], "both boxes": [cut(ds, box=x34), cut(ds, box=zc)],
            "plane along X": [cut(ds, "plane", plane={"point": [nx * 0.6, ny / 2, nz / 2], "normal": [1, 0, 0]})],
            "plane along Z": [cut(ds, "plane", plane={"point": [nx / 2, ny / 2, nz * 0.4], "normal": [0, 0, 1]})],
            "upper part of Z goes": [cut(ds, box={"x": None, "y": None, "z": [0, nz // 2]})], "slab": [cut(ds, "slab", width=70.0, keep="outside")]}


@pytest.mark.parametrize("name", ["box from 3/4 of X", "box from the middle of Z", "one structure only", "both boxes",
                                  "plane along X", "plane along Z", "upper part of Z goes", "slab"])
def test_cuts_in_a_slide_at_an_angle(studio, name):
    ds = studio.ds; s, (f,) = slide(ds, cuts=kinds(ds)[name])
    tot, bad, lost = wrong(studio.ren, s, f); assert tot and (bad, lost) == (0, 0), (tot, bad, lost)


def test_a_moving_cut_and_a_steep_slide(studio):
    ds = studio.ds; c = kinds(ds)["box from 3/4 of X"]
    s, fs = slide(ds, cuts=c, move="close", n=3)
    assert [wrong(studio.ren, s, f)[1:] for f in fs] == [(0, 0)] * 3
    s, (f,) = slide(ds, cuts=kinds(ds)["both boxes"], tilt=80.0); assert wrong(studio.ren, s, f)[1:] == (0, 0)


@pytest.mark.parametrize("mode", ["above", "all"])
def test_the_clip_box_in_a_slide_at_an_angle(studio, mode):
    ds = studio.ds; nz = ds.shape[0]
    s, (f,) = slide(ds, clip={"z": [nz // 2, nz - 1]}, mode=mode)
    tot, bad, lost = wrong(studio.ren, s, f); assert tot and (bad, lost) == (0, 0), (tot, bad, lost)


@pytest.mark.parametrize("axis", ["z", "x", "y"])
def test_other_slides_are_as_before(studio, axis):
    ds = studio.ds; nz = ds.shape[0]
    for cs in (kinds(ds)["both boxes"], kinds(ds)["plane along Z"]):
        s, (f,) = slide(ds, axis, cs, clip={"z": [nz // 4, nz - 1]}); assert wrong(studio.ren, s, f)[1:] == (0, 0)
        assert all(cm.on_gpu(c) for c in studio.ren._cuts_now)  # (as fast as before)


def test_the_slice_itself_is_cut(studio):
    ds, ren = studio.ds, studio.ren; nz, ny, nx = ds.shape
    for cs, clip in ((kinds(ds)["both boxes"], None), ((), {"z": [nz // 2, nz - 1], "x": [20, 90]})):
        s, (f,) = slide(ds, cuts=cs, clip=clip, mode="all"); ren.draw(f, s, (320, 180)); P, keep = drawn(ren.angle_actor)
        inside = np.all((P >= 0) & (P <= [nx - 1, ny - 1, nz - 1]), 1); want = allowed(s, f, ds, "slice", P, 0.0)
        assert (keep & inside).any() and not (keep & inside & ~want).any() and not (inside & want & ~keep).any()
    only = kinds(ds)["one structure only"]; s, (f,) = slide(ds, cuts=only, mode="all"); ren.draw(f, s, (320, 180))
    P, keep = drawn(ren.angle_actor); assert keep[np.all((P >= 0) & (P <= [nx - 1, ny - 1, nz - 1]), 1)].all()


# ---- P-18: a model placed its own way in a step

@pytest.fixture(scope="module")
def with_block(demo, needs_3d, tmp_path_factory):
    import pyvista as pv
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    stl = str(tmp_path_factory.mktemp("block") / "block.stl")
    pv.Cube(x_length=700, y_length=500, z_length=300).triangulate().subdivide(4).save(stl)
    nz, ny, nx = st.ds.shape; m = M.new_model(stl); m["place"] = dict(centre=[nx * 0.4, ny / 2, nz / 2], rot=[1.0, 0, 0, 0])
    st.set_models([m], vox=10.0); st.ensure_renderer(); return st, m


@pytest.mark.parametrize("name", ["straight", "tilted plane", "slab", "wedge", "outside a box", "a slide at an angle"])
def test_a_cut_stays_where_it_is_when_a_model_moves(with_block, name):
    st, m = with_block; ds = st.ds; nz, ny, nx = ds.shape; mid = [nx / 2, ny / 2, nz / 2]
    c = {"straight": lambda: cut(ds, "plane", plane={"point": mid, "normal": [1, 0, 0]}),
         "tilted plane": lambda: cut(ds, "plane", plane={"point": mid, "normal": [-0.7, 0.5, 0.5]}),
         "slab": lambda: cut(ds, "slab", width=30.0), "wedge": lambda: cut(ds, "wedge", angle=90.0),
         "outside a box": lambda: cut(ds, keep="outside", box={"x": [nx // 4, nx // 2 + 10], "y": [ny // 4, 3 * ny // 4], "z": None}),
         "a slide at an angle": lambda: cut(ds, box={"x": None, "y": None, "z": [nz // 2, nz - 1]})}[name]()
    s = tr.default_spec(ds); s["models"] = [m]; s["cuts"] = [c]; p = sb.new_part("slide" if name.startswith("a slide") else "hold", seconds=2.0)
    if name.startswith("a slide"):
        p.update(slice_axis="any", slice_angle={"tilt": 30.0, "turn": 20.0}, structures="all")
    p["model_place"] = {M.key_of(m): dict(centre=[nx * 0.4 + 50, ny / 2, nz / 2 + 5], rot=[0.92, 0, 0, 0.39])}; s["shots"] = [p]
    fs = [f for f in sb.build_plan(copy.deepcopy(s), ds).frames if f.get("phase") == "main"]; k = ds.id_of(M.key_of(m))
    for f in (fs[len(fs) // 6], fs[-1]):  # (on its way, and there)
        assert f.get("mpl"); f = dict(f, cut="all"); st.ren.draw(f, s, (320, 180)); act = st.ren.actors[k]
        P, keep = drawn(act); got = P[keep]; assert len(got) > 50
        d = np.asarray(cm.kept_distance(c, got[:, 0], got[:, 1], got[:, 2], ds.shape)); n_bad = int((d < -TOL).sum())
        assert n_bad <= (0.01 * len(d) if name == "wedge" else 0), n_bad  # (a wedge's sharp edge crosses triangles: a few points)


# ---- arrows, the scale bar, averaged slices, depth

def test_arrows_show_when_the_tilted_slice_has_passed(studio):
    from tomoreveal.annotations import _visible_here
    ds = studio.ds; key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    P = np.asarray(ds.meshes[ds.id_of(key)].points, float); P = P[:: max(1, len(P) // 12)]; n_checked = 0
    for axis in ("any", "x", "z"):
        s, fs = slide(ds, axis, n=12)
        for f in fs:
            for q in P:
                want = bool(allowed(s, f, ds, key, q[None], 0.0)[0]); n_checked += 1
                a = dict(kind="arrow", anchor=dict(xyz=[float(v) for v in q], structure=key))
                assert (_visible_here(a, f, s, ds, tuple(q)) > 0) == want, (axis, f.get("ak"), q)
    assert n_checked > 300


def test_no_scale_bar_on_a_slice_that_is_not_there(studio):
    ds, ren = studio.ds, studio.ren
    for axis, on in (("z", True), ("x", False), ("any", False)):
        s, (f,) = slide(ds, axis); s["data"] = {"voxel_size_nm": 1.0}
        s.setdefault("overlays", {}).setdefault("scale_bar", {}).update(show=True, mode="slice")
        ren.draw(f, s, (320, 180)); assert (ren.bar_actor is not None and bool(ren.bar_actor.GetVisibility())) == on, axis


@pytest.fixture
def noise(demo, needs_3d):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; ds.tomo = np.random.default_rng(0).normal(100, 10, ds.shape).astype(np.float32); ds.tomo_version += 1
    st.ensure_renderer(); return st


def test_averaged_slices_at_an_angle(noise):
    from tomoreveal.parts import mean_slice
    ds, ren = noise.ds, noise.ren; lo, hi = ds.levels(1, 99); sd = {}
    for th in (1, 5, 9, 1):
        s, (f,) = slide(ds, mode="all"); ren.draw(dict(f, th=th), s, (320, 180))
        v = np.asarray(ren.angle_actor._img.point_data["I"]); v = v[~np.isnan(v)]; assert len(v) > 5000; sd.setdefault(th, []).append(v.std())
        z = np.clip((mean_slice(ds.tomo, ds.shape[0] // 2, th) - lo) * 255.0 / (hi - lo), 0, 255)
        assert v.std() <= z.std() * 1.02, (th, v.std(), z.std())
    assert sd[1][0] == sd[1][1] and sd[5][0] < 0.7 * sd[1][0] and sd[9][0] < sd[5][0]


def test_layers_outside_the_volume_are_left_out(noise):
    ds, ren = noise.ds, noise.ren; ds.tomo = np.full(ds.shape, 100.0, np.float32); ds.tomo[0, 0, 0] = 0; ds.tomo[-1, -1, -1] = 200; ds.tomo_version += 1
    ds.levels = lambda *a: (0.0, 200.0); s, (f,) = slide(ds, mode="all"); out = {}
    for th in (1, 9):
        ren.draw(dict(f, th=th), s, (320, 180)); v = np.asarray(ren.angle_actor._img.point_data["I"]); out[th] = v[~np.isnan(v)]
    assert len(out[9]) == len(out[1]) and np.abs(out[9] - 127.5).max() < 2.0  # (the edge of the section is not darker, nor wider)


def test_the_depth_effects_use_the_tilted_plane(studio):
    ds, ren = studio.ds, studio.ren; W, H = 160, 90
    for cs, clip in (((), None), (kinds(ds)["box from 3/4 of X"], None), ((), {"x": [30, 90]})):
        s, (f,) = slide(ds, cuts=cs, clip=clip, mode="all"); ren.draw(f, s, (W, H)); d = ren._slice_depth(W, H); on = np.isfinite(d); assert on.sum() > 100
        cam = ren.pl.renderer.GetActiveCamera(); pos = np.array(cam.GetPosition()); n = np.asarray(f["an"], float); n /= np.linalg.norm(n)
        M4 = cam.GetCompositeProjectionTransformMatrix(W / H, -1, 1); inv = np.linalg.inv([[M4.GetElement(i, j) for j in range(4)] for i in range(4)])
        for r, c in np.argwhere(on)[:: max(1, on.sum() // 40)]:
            q = inv @ [(c + 0.5) / W * 2 - 1, 1 - (r + 0.5) / H * 2, 0.0, 1.0]; ray = q[:3] / q[3] - pos
            p = pos + ray * d[r, c] / (ray @ np.array(cam.GetDirectionOfProjection()))
            assert abs((p - middle(ds)) @ n - f["ak"]) < 0.1 and allowed(s, dict(f, cut="all"), ds, "slice", p[None], -0.6)[0]
