"""24 Dec 2026, findings of the overnight review of the drawing: see-through movies, the scale bar, memory, models close up,
cuts with moving objects, arrows, damaged caches, tomograms with NaN, and the smaller ones."""
import copy
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, cuts as cm, encode, fills as F, layers, look as lk, objects as ob, overlays as ov
from tomoreveal import storyboard as sb
from tomoreveal.common import hex2rgb

from test_tidy_panels import pump, window  # noqa: F401 (fixture)

SIZE = (480, 270)


def keys(ds):
    return {ds.classes[k]["name"]: ds.classes[k]["key"] for k in ds.classes}


def plain(ds, look="classic", bg=None, tomogram=False):
    """A spec without labels, without the slice unless asked."""
    s = tr.default_spec(ds); lk.apply_look(s, look); s["style"].update(legend=False, slice_label=False, title="")
    if bg:
        s["style"]["bg"] = bg
    s["style"]["tomogram"] = {"show": tomogram}
    return s


def only(ds, *names):
    return {k: "hide" for n, k in keys(ds).items() if n not in names}


def frames(spec, ds, part, phase="main"):
    return [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == part["id"] and (phase is None or f["phase"] == phase)]


def still(spec, seconds=1.0, **kw):
    p = sb.new_part("overview", motion="none", seconds=seconds, **kw); spec["shots"] = [p]
    return p


def off(a, b, by=8):
    """Pixels that differ by more than `by`."""
    return int((np.abs(np.asarray(a)[..., :3].astype(int) - np.asarray(b)[..., :3].astype(int)).max(-1) > by).sum())


def over_bg(rgba, spec):
    return encode.composite(rgba, [255 * v for v in hex2rgb(spec["style"]["bg"])])


# ---- 1: transparent pictures
@pytest.mark.parametrize("look,bg", [("glass", None), ("soft", None), ("cartoon", None), ("classic", "#000000"), ("classic", "#ffffff"),
                                     ("dark", None)])
@pytest.mark.parametrize("aa", ["off", "ssaa"])
def test_a_transparent_picture_over_its_background_is_the_ordinary_one(studio, look, bg, aa):
    ds, ren = studio.ds, studio.ren; s = plain(ds, look, bg); p = still(s); s["classes"][keys(ds)["membrane"]]["opacity"] = 0.4
    f = frames(s, ds, p)[5]
    a = ren.draw(f, s, SIZE, aa=aa); t = ren.draw(f, s, SIZE, aa=aa, transparent=True)
    assert t.shape[2] == 4 and (t[..., 3] == 0).any()
    shown = int((np.abs(a.astype(int) - a[0, 0]).max(-1) > 8).sum())
    assert off(a, over_bg(t, s)) < 0.004 * shown


def test_a_transparent_dissolve_and_a_blur_mix_what_is_seen():
    bg = np.array([0, 0, 0]); solid = np.full((4, 4, 4), 200, np.uint8); solid[..., 3] = 255
    empty = np.zeros((4, 4, 4), np.uint8)
    for got in (layers.blend(solid, empty, 0.5, transparent=True), layers.average([solid, empty])):
        assert np.allclose(encode.composite(got, bg), 100, atol=1)


def test_the_mp4_is_the_same_with_a_transparent_mov_beside_it(studio, tmp_path):
    import imageio_ffmpeg
    from tomoreveal.movie import render_movie

    def first(formats, name):
        s = plain(studio.ds, "glass"); still(s, 0.3); s["output"].update(size=[320, 180], fps=10, formats=formats)
        out = str(tmp_path / name); render_movie(studio.ren, s, out, poster=False)
        r = imageio_ffmpeg.read_frames(out); m = next(r); pic = np.frombuffer(next(r), np.uint8).reshape(m["size"][1], m["size"][0], 3)
        r.close(); return pic
    assert off(first(["mp4"], "a.mp4"), first(["mp4", "mov-transparent"], "b.mp4"), 16) < 60


# ---- 2: the scale bar is true in every frame
def close_and_wide(ds):
    s = tr.default_spec(ds); ov.set_show(s, "scale_bar", True)
    a, c = (sb.new_part("overview", motion="none", seconds=1.0) for _ in range(2))
    b = sb.new_part("focus", target={"items": [{"structure": keys(ds)["particles"], "component": 3}]}, seconds=1.0, zoom=2.0)
    s["shots"] = [a, b, c]; s["output"].update(size=[1920, 1080])
    return s, a, b, c


def bar_shares(s, ds, fs):
    vox = ov.voxel_size(s, ds); W, H = s["output"]["size"]
    return [ov.px_per_voxel(f["pose"], H, 30.0, False) * f["bar_nm"] * 10 / vox / W for f in fs]


def test_the_automatic_scale_bar_fits_in_flights_and_on_zooming_paths(studio):
    ds = studio.ds; s, a, b, c = close_and_wide(ds); z = ds.shape[0] / 2
    fs = sb.build_plan(copy.deepcopy(s), ds).frames
    assert all(0.069 <= x <= 0.36 for x in bar_shares(s, ds, fs))
    for p in (a, b, c):  # and stays the same while a part stands still
        assert len({f["bar_nm"] for f in fs if f["part"] == p["id"] and f["phase"] == "main"}) == 1
    p = sb.new_part("path", seconds=3, source=dict(kind="points", items=[]),
                    waypoints=[{"point": [60, 60, z], "zoom": 1.0}, {"point": [120, 160, z], "zoom": 8.0}, {"point": [200, 260, z], "zoom": 1.0}])
    s["shots"] = [a, p]
    assert all(0.069 <= x <= 0.36 for x in bar_shares(s, ds, sb.build_plan(copy.deepcopy(s), ds).frames))


def test_a_typed_scale_bar_longer_than_the_picture_is_left_out_and_named(studio):
    ds, ren = studio.ds, studio.ren; s, a, b, c = close_and_wide(ds); ov.set_item(s, "scale_bar", length_nm=200)
    plan = sb.build_plan(copy.deepcopy(s), ds)
    ren.draw([f for f in plan.frames if f["part"] == a["id"]][3], s, SIZE); assert ren.last_rects["scale_bar"]["shown"]
    ren.draw([f for f in plan.frames if f["part"] == b["id"] and f["phase"] == "main"][3], s, SIZE)
    assert not ren.last_rects["scale_bar"]["shown"]
    assert b["id"] in ov.typed_bar_misfits(plan, s, ds, (1920, 1080)) and a["id"] not in ov.typed_bar_misfits(plan, s, ds, (1920, 1080))
    ov.set_item(s, "scale_bar", length_nm="auto"); assert ov.typed_bar_misfits(plan, s, ds, (1920, 1080)) == []


def test_the_bar_fades_round_a_change_of_its_length_and_the_edge_makes_it_readable(studio):
    ds, ren = studio.ds, studio.ren; s, a, b, c = close_and_wide(ds)
    fs = sb.build_plan(copy.deepcopy(s), ds).frames
    shown = [(f["bar_nm"], f.get("bar_a", 1.0), f["phase"]) for f in fs]
    for (L0, a0, _), (L1, a1, _) in zip(shown, shown[1:]):
        assert L0 == L1 or max(a0, a1) < 0.1, "the length only changes while the bar is not seen"
    assert all(x == 1.0 for _, x, ph in shown[5:20]) and min(x for _, x, _ in shown) == 0.0
    f = dict([g for g in fs if g["part"] == a["id"] and g["phase"] == "main"][3])
    s["style"]["bg"] = "#ffffff"; s["style"]["tomogram"] = {"show": False}; f["slice"] = 0.0
    ren.draw(f, s, SIZE); x0, y0, x1, y1 = ren.last_rects["scale_bar"]["box"]; assert ren.last_rects["scale_bar"]["shown"]
    from PIL import Image, ImageDraw
    for edge, light in ((False, 0), (True, 40)):
        layer = Image.new("RGBA", SIZE, (0, 0, 0, 0)); P = ov.Painter(layer, ren._font, SIZE, (1, 1, 1))
        P.scale_bar(dict(ov.DEFAULTS["scale_bar"], edge=edge), 80, "50 nm", True)
        px = np.asarray(layer); assert ((px[..., :3].min(-1) > 200) & (px[..., 3] > 100)).sum() >= light and (edge or not ((px[..., 0] > 200) & (px[..., 3] > 100)).any())


# ---- 3: memory of a moving cut
def test_a_moving_cut_does_not_keep_the_surfaces_of_every_frame(studio, monkeypatch):
    import gc
    import pyvista as pv
    from tomoreveal import render
    monkeypatch.setattr(render, "CUTS_MB", 10)
    ds, ren = studio.ds, studio.ren

    def alive():
        gc.collect(); return sum(isinstance(o, pv.PolyData) for o in gc.get_objects())
    for look in ("soft", "painted", "wax"):
        s = plain(ds, look); p = still(s, 2.0); c = cm.new_cut("half", ds.shape); c["tilted"] = {"tilt": 0, "turn": 20}
        s["cuts"] = [c]; p["cuts"] = {"on": [c["id"]], "move": {c["id"]: {"kind": "close", "ease": "steady"}}}
        s["classes"][keys(ds)["vesicles"]]["style"] = {"kind": "normal", "colour_by": {"by": "height"}}
        fs = frames(s, ds, p)[::2]; ren.draw(fs[0], s, (160, 90)); n = alive()
        for f in fs[1:]:
            ren.draw(f, s, (160, 90))
        assert alive() - n < 25, look  # (4 surfaces a frame, 29 frames)


# ---- 4: models drawn as a tube
def test_a_model_drawn_as_a_tube_stays_a_tube_close_up(demo, needs_3d, tmp_path):
    from test_models import write_pdb
    from tomoreveal import model_detail as D, models as M
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False); ds = st.ds
    m = M.new_model(write_pdb(str(tmp_path / "long.pdb"), chains=3, n=400)); nz, ny, nx = ds.shape
    m["place"] = {"centre": [nx / 2, ny / 2, nz / 2], "rot": [1.0, 0, 0, 0]}
    for draw, own in (("tube", True), ("balls", True), ("surface", False)):
        m["look"]["draw"] = draw; st.set_models([m], ds.vox, log=lambda *a: None); st.ensure_renderer(); k = ds.id_of(M.key_of(m))
        s = plain(ds); s["models"] = [m]; p = still(s, view={"tilt": 60.0, "az": 0.0, "zoom": 6.0})
        st.ren.draw(frames(s, ds, p)[-1], s, SIZE); assert (st.ren._shown[k] is ds.meshes[k]) == own, draw
    m["look"]["chain_draw"] = {"A": "cartoon"}; a = D.detail(copy.deepcopy(m), 10.0, "mix"); m["look"]["draw"] = "tube"
    assert D.detail(m, 10.0, "mix") is not a


# ---- 5, 6, 10, 11, 14: cuts, moving objects, styles, fills and shadows together

@pytest.mark.parametrize("tilted", [None, {"tilt": 0, "turn": 1}])
def test_objects_that_move_stay_cut(studio, tilted):
    ds, ren = studio.ds, studio.ren; V = keys(ds)["vesicles"]; k = ds.id_of(V); s = plain(ds); p = still(s); p["each"] = only(ds, "vesicles")
    c = cm.new_cut("half", ds.shape); s["cuts"] = [c]; p["cuts"] = {"on": [c["id"]]}
    if tilted:
        c["tilted"] = tilted
    f = frames(s, ds, p)[5]; a = ren.draw(f, s, SIZE)
    p["object_move"] = ob.new_move([(V, 1)], kind="fade"); f = dict(frames(s, ds, p)[0]); b = ren.draw(f, s, SIZE)  # (not begun yet)
    assert off(a, b, 60) < 40


def test_a_peeled_object_leaves_nothing_behind(studio):
    ds, ren = studio.ds, studio.ren; V = keys(ds)["vesicles"]; k = ds.id_of(V)
    lo, hi = ds.targets_box({"items": [{"structure": V, "component": 1}]}, pad=False)

    def pic(kind="normal", fill=None, shadow=False, comp=1):
        s = plain(ds, bg="#ffffff", tomogram=shadow); p = still(s); p["each"] = only(ds, "vesicles"); s["classes"][V]["style"] = {"kind": kind}
        if shadow:
            s["look"]["shadows"] = {"slice": {"on": True, "strength": 0.9}}
        if fill:
            s["fills"] = [F.new_fill({"kind": "inside", "structures": [V], "objects": "all"}, in_3d=fill, colour="#ff00ff", opacity=1.0)]
        if comp:
            p["object_move"] = ob.new_move([(V, comp)], kind="fade")
        im = ren.draw(frames(s, ds, p)[-1], s, SIZE)
        fx, _ = ren.project((np.asarray(lo) + np.asarray(hi)) / 2); x, y = int(fx[0] * SIZE[0]), int(fx[1] * SIZE[1])
        return im[y - 12:y + 13, x - 20:x + 21].astype(int)
    for kind in ("dots", "cartoon"):
        assert pic(kind).min() > 240, kind
    for fill in ("cloud", "always"):
        assert pic(fill=fill).min() > 240, fill
    assert (pic(shadow=True).max(-1) < 40).mean() < 0.2


def test_a_fill_goes_with_the_object_that_turns_and_with_a_shrinking_structure(studio):
    ds, ren = studio.ds, studio.ren; V = keys(ds)["vesicles"]; s = plain(ds); p = still(s); p["each"] = only(ds, "vesicles")
    s["fills"] = [F.new_fill({"kind": "inside", "structures": [V], "objects": "all"}, in_3d="always", opacity=1.0)]
    p["object_move"] = ob.new_move([(V, 1)], kind="turn"); ren.draw(frames(s, ds, p)[-1], s, SIZE)
    seen = {n: a for n, a in ren.fill_surfaces.items() if a.GetVisibility()}
    assert len(seen) == 2 and sum(getattr(a, "_om_M", None) is not None for a in seen.values()) == 1
    b = sb.new_part("overview", motion="none", seconds=1.0); b["each"] = {x: "hide" for x in keys(ds).values()}; b["go"] = "shrink"
    p.pop("object_move"); s["shots"] = [p, b]
    f = min((f for f in sb.build_plan(copy.deepcopy(s), ds).frames if f.get("vgo")), key=lambda f: abs(f["vis"].get(V, 0) - 0.7))
    ren.draw(f, s, SIZE); assert all(a.GetProperty().GetOpacity() < 0.6 for a in ren.fill_surfaces.values() if a.GetVisibility())


def test_a_fill_stays_inside_a_structure_drawn_as_a_mesh(studio):
    ds, ren = studio.ds, studio.ren; V = keys(ds)["vesicles"]; s = plain(ds); p = still(s)
    s["classes"][V]["style"] = {"kind": "mesh"}; s["fills"] = [F.new_fill({"kind": "inside", "structures": [V], "objects": "all"})]
    ren.draw(frames(s, ds, p)[5], s, SIZE); assert any(v.GetVisibility() for v in ren.fill_clouds.values())
    p["each"] = {V: "hide"}; ren.draw(frames(s, ds, p)[5], s, SIZE); assert not any(v.GetVisibility() for v in ren.fill_clouds.values())


@pytest.mark.parametrize("floor", [False, True])
def test_what_a_straight_cut_takes_away_casts_no_shadow(studio, floor):
    ds, ren = studio.ds, studio.ren; pics = []
    for t in (None, {"tilt": 0, "turn": 0.2}):  # (tilted a little: cut on the processor, which was always right)
        s = plain(ds, "clay" if floor else "classic", tomogram=not floor); p = still(s)
        s["look"]["shadows"] = {"slice": {"on": not floor, "strength": 0.9}}
        c = cm.new_cut("half", ds.shape, applies_to=list(keys(ds).values())); c["tilted"] = t; s["cuts"] = [c]; p["cuts"] = {"on": [c["id"]]}
        pics.append(ren.draw(frames(s, ds, p)[5], s, SIZE))
    assert off(*pics, 30) < 700


def test_the_highlight_ring_is_cut_too(studio):
    ds, ren = studio.ds, studio.ren; V = keys(ds)["vesicles"]; s = plain(ds)
    p = sb.new_part("focus", target={"items": [{"structure": V, "component": 1}]}, seconds=2.0, others=dict(colour="hide", opacity=0), motion="none")
    s["shots"] = [p]; f = dict(frames(s, ds, p)[30], fx={"glow": 1.0}); a = ren.draw(f, s, SIZE); lit = np.argwhere(a.max(-1) > 40)
    c = cm.new_cut("half", ds.shape); s["cuts"] = [c]; f = dict(frames(s, ds, p)[30], fx={"glow": 1.0}); b = ren.draw(f, s, SIZE)
    top = int(lit[:, 0].min()); assert (b[top:top + 60].max(-1) > 40).sum() == 0


# ---- 7: arrows
def test_an_arrow_goes_with_what_it_points_at(studio):
    ds, ren = studio.ds, studio.ren; V = keys(ds)["vesicles"]; lo, hi = ds.targets_box({"items": [{"structure": V, "component": 1}]}, pad=False)
    mid = [float(v) for v in (np.asarray(lo) + np.asarray(hi)) / 2]

    def shown(**kw):
        s = plain(ds); p = still(s, 2.0); c = kw.pop("cut", None); p.update(kw)
        if c is not None:
            s["cuts"] = [c]; p["cuts"] = {"on": [c["id"]]}
        a = an.new_arrow(mid, V, 1, label="vesicle"); s["annotations"] = [a]; ren.draw(frames(s, ds, p)[-1], s, SIZE)
        return "ann:" + a["id"] in ren.last_rects
    c = cm.new_cut("half", ds.shape); c["box"]["x"] = [200, ds.shape[2] - 1]
    assert shown() and shown(opacity={V: 0.3})
    assert not shown(each={V: "hide"}) and not shown(opacity={V: 0.0}) and not shown(cut=c)
    assert not shown(object_move=ob.new_move([(V, None)], kind="fade")) and not shown(object_move=ob.new_move([(V, 1)], kind="fade"))
    assert shown(object_move=ob.new_move([(V, 2)], kind="fade"))


def test_an_arrow_follows_an_exploding_object_and_a_slide_at_an_angle(studio):
    ds, ren = studio.ds, studio.ren; V = keys(ds)["vesicles"]; lo, hi = ds.targets_box({"items": [{"structure": V, "component": 3}]}, pad=False)
    mid = [float(v) for v in (np.asarray(lo) + np.asarray(hi)) / 2]; s = plain(ds); p = still(s, 2.0); a = an.new_arrow(mid, V, 3); s["annotations"] = [a]
    p["object_move"] = ob.new_move([(V, None)], kind="explode")
    f = max(frames(s, ds, p), key=lambda f: ((f.get("om") or {}).get("ex") or {"a": 0})["a"]); assert f["om"]["ex"]["a"] > 0.5
    ren.draw(f, s, SIZE); m = ren.actors[ds.id_of(V)]._shown_mesh
    P = np.asarray(m.points); q = np.array(an._moved(ds, f, a["anchor"], mid)); assert np.linalg.norm(q - mid) > 5
    d = np.linalg.norm(P - q, axis=1); assert 5 < d.min() < 20  # (in the middle of a hollow vesicle again)
    p = sb.new_part("slide", seconds=2.0, structures="above", slice_axis="any", slice_angle={"tilt": 90, "turn": 0}); s["shots"] = [p]; a["show"]["fade"] = 0
    seen = []
    for f in frames(s, ds, p)[::10]:
        ren.draw(f, s, (320, 180)); up = (np.array(mid) - (np.array(ds.shape[::-1]) - 1) / 2) @ np.asarray(f["an"]) > f["ak"] + 0.5
        seen.append((("ann:" + a["id"]) in ren.last_rects, bool(up and f["reveal"])))
    assert all(x == y for x, y in seen) and {y for _, y in seen} == {True, False}


# ---- 8: damaged files in TomoReveal's own folder
def test_a_cache_file_cut_short_is_made_again(studio, monkeypatch, tmp_path):
    from tomoreveal import shading, surface_cache as sc
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path)); ds = studio.ds; s = plain(ds)
    f = F.new_fill({"kind": "inside", "structures": [keys(ds)["vesicles"]], "objects": "all"})
    mesh = next(iter(ds.meshes.values())); sc.save("abc", mesh); m, _ = F.compute(s, ds, f); img = shading.make_matcap("plastic", 32)
    files = [os.path.join(d, n) for d, _, ns in os.walk(tmp_path) for n in ns if n.endswith(".npz")]; assert len(files) == 3
    for keep in (0, 100, 0.5):
        for p in files:
            with open(p, "rb") as fh:
                raw = fh.read()
            with open(p, "wb") as fh:
                fh.write(raw[:int(len(raw) * keep) if keep == 0.5 else keep])
        assert sc.load("abc") is None
        assert np.array_equal(F.compute(s, ds, f)[0], m) and np.allclose(shading.make_matcap("plastic", 32), img); sc.save("abc", mesh)


# ---- 9, 13, 16: volumes
def test_voxels_without_a_number_are_black_and_named(demo, needs_3d, tmp_path):
    from tomoreveal.volumes import load_volume, write_mrc
    t = np.array(load_volume(demo["tomogram"])[0]); t[:, :20] = np.nan; t[5, 40, 40] = np.inf; write_mrc(str(tmp_path / "t.mrc"), t, 10.0)
    st = tr.Studio(headless=True); st.add_files([str(tmp_path / "t.mrc")], as_tomogram=[str(tmp_path / "t.mrc")], log=lambda *a: None)
    lo, hi = st.ds.levels(1, 99); assert np.isfinite([lo, hi]).all() and st.ds.missing == 20 * t.shape[0] * t.shape[2] + 1
    assert "hold no number" in st.info()["data_note"] and "6.3 %" in st.info()["data_note"]
    from tomoreveal.explore import grey_slice
    for inv in (False, True):
        g = grey_slice(st.ds, 10, (1, 99), inv); assert not g[:20].any() and 60 < g[20:].mean() < 200
    s = plain(st.ds, tomogram=True)
    for kw in ({}, dict(slice_axis="x"), dict(slice_axis="any", slice_angle={"tilt": 40, "turn": 0})):
        p = sb.new_part("slide", seconds=1.0, structures="none", **kw); s["shots"] = [p]; f = frames(s, st.ds, p); im = st.ren.draw(f[len(f) // 2], s, SIZE)
        assert (im.max(-1) > 60).sum() > 3000, kw


def test_open_smaller_works_on_very_thin_volumes():
    from tomoreveal.volumes import bin_volume
    a = np.random.default_rng(0).random((3, 40, 32)).astype(np.float32)
    for n in (1, 2, 3):
        for b in (2, 4):
            out = bin_volume(a[:n], b, average=True); assert out.shape == (max(1, n // b), 40 // b, 32 // b) and abs(out.mean() - 0.5) < 0.1


@pytest.mark.parametrize("fac", [2, 4, 8])
def test_a_score_map_at_another_binning_lies_where_it_belongs(fac):
    from tomoreveal.volumes import regrid
    a = np.zeros((8, 32, 24), np.float32); a[2, 1, 21] = 1.0
    o = regrid(a, tuple(n * fac for n in a.shape), "x", log=lambda *q: None); w = np.indices(o.shape).reshape(3, -1) @ o.ravel() / o.sum()
    assert np.allclose(w, [(i + 0.5) * fac - 0.5 for i in (2, 1, 21)], atol=0.3)


# ---- 12: colours from a measurement
def test_cutting_the_other_structure_open_does_not_change_the_distances(studio):
    from tomoreveal import surface_styles as ss
    ds, ren = studio.ds, studio.ren; K = keys(ds); k = ds.id_of(K["vesicles"]); s = plain(ds); p = still(s); out = []
    for by in ("distance", "curvature"):
        s["classes"][K["vesicles"]]["style"] = {"kind": "normal", "colour_by": {"by": by, "to": K["membrane"], "within": 60.0}}; s["cuts"] = []
        for cut in (False, True):
            if cut:
                c = cm.new_cut("half", ds.shape); c["tilted"] = {"tilt": 0, "turn": 5}; s["cuts"] = [c]
            ren.draw(frames(s, ds, p)[3], s, SIZE); cb = ss.colour_of(s["classes"][K["vesicles"]]["style"]); out.append(ren._values_of(s, k, ren.uncut_of(k), cb))
        assert np.array_equal(out[-1][0], out[-2][0]) and out[-1][1:] == out[-2][1:]


# ---- 15, 17, 18: labels
def test_the_bar_on_the_slice_waits_while_the_slice_is_at_an_angle(studio):
    ds, ren = studio.ds, studio.ren; s = plain(ds, tomogram=True); ov.set_show(s, "scale_bar", True); ov.set_item(s, "scale_bar", mode="slice")
    for kw, shown in (({}, True), (dict(slice_axis="any", slice_angle={"tilt": 60, "turn": 0}), False)):
        p = sb.new_part("slide", seconds=1.0, structures="none", **kw); s["shots"] = [p]; ren.draw(frames(s, ds, p)[9], s, SIZE)
        assert bool(ren.last_rects["scale_bar"]["shown"]) == shown


def test_a_styled_legend_name_stays_styled_while_it_fades():
    from PIL import Image
    from tomoreveal.render import get_font

    def row(alpha, runs):
        layer = Image.new("RGBA", SIZE, (0, 0, 0, 0)); P = ov.Painter(layer, get_font, SIZE, (0, 0, 0)); P.name_runs = {"vesicles": runs}
        P.legend(dict(ov.DEFAULTS["legend"], fixed=True, box=False), [("vesicles", "#45b9e8", alpha)], True); return np.asarray(layer)[..., 3].astype(float)
    bold = [{"text": "vesicles", "b": True}]; full, faint, plain_ = row(1.0, bold), row(0.9, bold), row(0.9, None)
    assert np.abs(faint - 0.9 * full).mean() < 0.3 * np.abs(faint - plain_).mean()


def test_slanted_words_off_the_picture_are_left_out(monkeypatch):
    from PIL import Image
    from tomoreveal import fonts
    from tomoreveal.render import get_font
    from tomoreveal.textruns import Block
    monkeypatch.setattr(fonts, "face", lambda fam, px, b=False, i=False: (get_font(px, b), i))
    im = Image.new("RGBA", SIZE)
    for x, y in ((-400, 50), (-90, 50), (50, -200), (700, 50), (50, 50)):
        Block("vesicle", None, "x", 20, italic=True).draw(im, x, y, (255,) * 4)
    assert np.asarray(im).any()


def test_the_check_list_names_a_typed_bar_that_does_not_fit(window):
    app, win, errs = window
    assert win.spec["overlays"]["scale_bar"]["edge"], "new projects: a readable bar"
    p = sb.new_part("focus", target={"items": [{"structure": keys(win.st.ds)["particles"], "component": 3}]}, seconds=1.0, zoom=2.0)
    win.spec["shots"].append(p); ov.set_show(win.spec, "scale_bar", True); ov.set_item(win.spec, "scale_bar", length_nm=200)
    win.editor.commit(); win.prev_timer.stop(); win.do_preview(); win.show_step(win.STEP_MAKE); pump(app); win.preflight.refresh()
    row = next(r for r in win.preflight.rows if r[0] == "scale_bar"); assert row[1] == "warn" and "200 nm" in row[2] and win.go_btn.isEnabled()
    row[4](); win.prev_timer.stop(); win.do_preview(); win.preflight.refresh()
    assert "scale_bar" not in win.preflight.state() and win.spec["overlays"]["scale_bar"]["length_nm"] == "auto" and not errs, errs


def test_the_window_says_once_that_voxels_hold_no_number(window, demo, tmp_path):
    from PySide6 import QtCore
    from tomoreveal.volumes import load_volume, write_mrc
    app, win, errs = window; t = np.array(load_volume(demo["tomogram"])[0]); t[:, :20] = np.nan; write_mrc(str(tmp_path / "gaps.mrc"), t, 10.0)
    loop = QtCore.QEventLoop(); win.load(paths=[str(tmp_path / "gaps.mrc")]); win.worker.finished.connect(loop.quit); loop.exec(); pump(app)
    assert "gaps.mrc hold no number" in win.msg_lbl.text(), win.msg_lbl.text()
    win.say(""); win.apply_info(win.st.info()); assert "hold no number" not in win.msg_lbl.text() and not errs, errs


# ---- the abort in VTK's smoothing (exit 134)
def test_a_models_surface_is_made_of_ordinary_arrays_that_threads_may_read(tmp_path):
    """VTK 9.6's Viskores contour gives triangles that the first reading thread turns into ordinary ones; the next filter
    reads them with every core at once, and now and then the program was gone (benchmarks/vtk_abort.py)."""
    import vtk
    from test_models import write_pdb
    from tomoreveal import models as M
    mf = M.read(write_pdb(str(tmp_path / "m.pdb"), chains=2, n=20)); M.drawn(mf, {"resolution": 8.0})
    for cls in (vtk.vtkContourFilter, vtk.vtkThreshold, vtk.vtkCutter, vtk.vtkTableBasedClipDataSet):
        assert "vtkm" not in cls().GetClassName(), "TomoReveal's filters are VTK's own"


@pytest.mark.parametrize("what", ["model", "morph"])
def test_a_surface_is_smoothed_from_ordinary_arrays(what):
    """The same crash, met after Size: half with a model (falsifier, 24 Dec 2026). In a process of its own: only there is
    this the first use of VTK."""
    import subprocess
    import sys
    code = """
import numpy as np, pyvista as pv, vtk
seen = []; real = pv.PolyData.smooth_taubin
def smooth(self, *a, **k):
    seen.extend(x.GetClassName() for x in (self.GetPoints().GetData(), self.GetPolys().GetConnectivityArray(), self.GetPolys().GetOffsetsArray()))
    return real(self, *a, **k)
pv.PolyData.smooth_taubin = smooth
if WHAT == "model":
    from tomoreveal import models as M
    z, y, x = np.mgrid[0:30, 0:30, 0:30]; g = np.sqrt((z - 15.0) ** 2 + (y - 15.0) ** 2 + (x - 15.0) ** 2)
    m = M._contour(g, (0, 0, 0), (1, 1, 1), 8.0); assert np.allclose(np.linalg.norm(np.asarray(m.points) - 15.0, axis=1), 8.0, atol=0.4)
else:
    from tomoreveal.morph import Morph
    Morph(pv.Sphere(radius=8.0), pv.Sphere(radius=12.0)).at(0.5)
assert seen and not any("vtkm" in c.lower() for c in seen), seen
""".replace("WHAT", repr(what))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(os.path.abspath(tr.__file__))))
    assert r.returncode == 0, r.stderr[-600:]
