"""24 Dec 2026, findings of the overnight review of the drawing: see-through movies, the scale bar, memory, models close up,
cuts with moving objects, arrows, damaged caches, tomograms with NaN, and the smaller ones."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, cuts as cm, encode, fills as F, layers, look as lk, objects as ob, overlays as ov
from tomoreveal import storyboard as sb
from tomoreveal.common import hex2rgb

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
