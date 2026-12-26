"""PLAN-looks Phase 8 (stage B): the Painted look: cool shadows, watercolour colours in families, paint texture stuck to
the structures (or flickering on the movie clock), darker paint at the edges, wobbly ink outlines, paper grain."""
import colorsys

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import colour_families as cf, look as lk, paint, shading as sh
from tomoreveal.common import hex2rgb
from test_surface_styles import _frame, _ids, _keys

SIZE = (480, 270)
NEW = dict(family_pull=0.0, band_hue=0.0, granulation=0.0, edge_pool=0.0, outline_wobble=0.0, paper=0.0, texture_motion="stuck")


def _plain(spec):
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="")
    return spec


def _painted(studio, **kw):
    ds = studio.ds; spec = _plain(tr.default_spec(ds)); f = dict(_frame(spec, ds), slice=0.0)
    lk.apply_look(spec, "painted")
    if kw:
        lk.set_look(spec, **kw)
    return spec, f


def test_new_settings_default_to_the_picture_as_before():
    D = lk.STYLE35_DEFAULTS
    assert {k: D[k] for k in NEW} == NEW and D["families"] is None
    for name in lk.LOOK_PRESETS:
        if name != "painted":
            L = dict(D, **lk.LOOK_PRESETS[name])
            assert {k: L[k] for k in NEW} == NEW, name


def test_painted_is_a_look_made_only_of_settings():
    assert ("Painted", "painted") in lk.LOOKS and "painted" in dict(lk.LOOK_GROUPS)["Drawn"]
    L = dict(lk.STYLE35_DEFAULTS, **lk.LOOK_PRESETS["painted"])
    assert L["shading"] == "bands" and L["palette"] == "watercolour" and L["outline_colour"] == "shade"
    assert L["band_hue"] > 0.3 and L["granulation"] > 0 and L["edge_pool"] > 0 and L["outline_wobble"] > 0 and L["paper"] > 0
    assert L["background"] == "paper_warm" and lk.BG_COLOURS["paper_warm"] == "#f3ede0"
    assert L["glass"] and L["glass_outline"] == "all"
    assert "painter" not in lk.LOOK_NOTES["painted"].lower()


def test_watercolour_keeps_the_hue_and_softens_the_colour():
    for c in ((0.9, 0.1, 0.1), (0.1, 0.6, 0.2), (0.2, 0.3, 0.9), (0.05, 0.05, 0.3), (0.95, 0.9, 0.3)):
        w = cf.watercolour(c)
        h0, l0, s0 = colorsys.rgb_to_hls(*c); h1, l1, s1 = colorsys.rgb_to_hls(*w)
        assert min(abs(h0 - h1), 1 - abs(h0 - h1)) < 0.01
        assert 0.5 <= s1 <= 0.72 and 0.58 <= l1 <= 0.82, (c, w)
    g = cf.watercolour((0.5, 0.5, 0.5)); assert colorsys.rgb_to_hls(*g)[2] < 0.05  # grey stays grey


def test_shadows_are_cooler_with_a_shadow_colour(studio):
    ds, ren = studio.ds, studio.ren
    ids = _ids(ds); keys = _keys(ds)
    for c in ("#d03030", "#30a040", "#808080"):
        spec, f = _painted(studio, granulation=0.0, edge_pool=0.0, paper=0.0, outline="off", depth_fade="off",
                           palette="own", grey_colours=False, glass=False)
        spec["classes"].setdefault(keys["membrane"], {})["color"] = c
        _, _, idmap = ren._id_pass(SIZE)
        lk.set_look(spec, band_hue=0.0); plain = ren.draw(f, spec, SIZE).astype(float)
        lk.set_look(spec, band_hue=0.6); cool = ren.draw(f, spec, SIZE).astype(float)
        idimg = np.asarray(ren._id_pass(SIZE)[0])
        code = next(cc for cc, kk in ren._id_pass(SIZE)[2].items() if kk == ids["membrane"])
        m = np.all(idimg == np.asarray(code), axis=-1)
        dark = m & (plain.sum(2) < np.percentile(plain[m].sum(1), 40))
        blue = lambda img: (img[..., 2] - img[..., 0])[dark].mean()
        assert blue(cool) > blue(plain) + 4, c


def test_speckle_is_made_from_the_surface_points_once():
    pts = np.random.default_rng(3).random((500, 3)) * 50
    a = paint.speckle(pts, 0.35, 0); b = paint.speckle(pts.copy(), 0.35, 0)
    assert np.array_equal(a, b) and a.min() >= 1 - 0.35 * 0.25 - 1e-6 and a.max() <= 1.0 and a.std() > 0.005
    assert not np.array_equal(a, paint.speckle(pts, 0.35, 1))  # another seed: another pattern
    near = paint.speckle(pts + 0.05, 0.35, 0)  # smooth: a tiny shift changes it little
    assert np.abs(near - a).max() < 0.02
    assert np.array_equal(paint.speckle(pts, 0.0, 0), np.ones(len(pts), np.float32))


def test_speckle_stays_on_the_structures_while_the_camera_turns(studio):
    ds, ren = studio.ds, studio.ren
    spec, f = _painted(studio)
    ren.draw(f, spec, SIZE)
    before = {kk: np.asarray(a.mapper.GetInput().point_data[sh.ARRAY]).copy() for kk, a in ren.actors.items()
              if a.GetVisibility() and a.mapper.GetScalarVisibility()}
    assert before
    g = dict(f, pose=dict(f["pose"], az=float(f["pose"].get("az", 0)) + 20)); ren.draw(g, spec, SIZE)
    for kk, arr in before.items():
        assert np.array_equal(np.asarray(ren.actors[kk].mapper.GetInput().point_data[sh.ARRAY]), arr)
    lk.set_look(spec, granulation=0.0); ren.draw(f, spec, SIZE)
    assert any(not np.array_equal(np.asarray(ren.actors[kk].mapper.GetInput().point_data[sh.ARRAY]), arr)
               for kk, arr in before.items())


@pytest.mark.parametrize("fps", [24, 30, 60])
def test_flicker_changes_eight_times_a_second(fps):
    seeds = {paint.flicker_seed(i / fps, "flicker") for i in range(fps)}
    assert len(seeds) == 8
    assert {paint.flicker_seed(i / fps, "stuck") for i in range(fps)} == {0}
    assert paint.flicker_seed(None, "flicker") == 0


def test_flickering_paint_follows_the_renderers_clock(studio):
    ren = studio.ren; spec, f = _painted(studio, texture_motion="flicker")
    try:
        ren.clock = 0.0; a = ren.draw(f, spec, SIZE)
        ren.clock = 0.05; b = ren.draw(f, spec, SIZE)
        ren.clock = 0.2; c = ren.draw(f, spec, SIZE)
    finally:
        ren.clock = None
    assert np.array_equal(a, b) and not np.array_equal(a, c)


def test_group_automatically_and_by_hand(studio):
    ds = studio.ds; keys = _keys(ds)
    spec = tr.default_spec(ds); lk.apply_look(spec, "painted")
    cf.group_families(spec, ds)
    fam = cf.family_of(spec, keys["membrane"]); assert fam == "membranes"
    assert cf.family_of(spec, keys["filaments"]) == "filaments"
    assert cf.family_of(spec, keys["vesicles"]) == "vesicles and organelles"
    cf.set_family(spec, keys["vesicles"], "filaments")  # by hand
    cf.group_families(spec, ds)
    assert cf.family_of(spec, keys["vesicles"]) == "filaments"
    cf.set_family(spec, keys["filaments"], None)
    assert cf.family_of(spec, keys["filaments"]) is None
    L = lk.style35(spec)  # a structure in a family is pulled towards the family's hue
    ids = _ids(ds); hue = L["families"]["membranes"]["hue"] / 360.0
    c = lk.look_appearance(spec, ds, L, ids["membrane"])[0]; own = hex2rgb(ds.classes[ids["membrane"]]["color"])
    d = lambda x: min(abs(x - hue), 1 - abs(x - hue))
    assert d(colorsys.rgb_to_hls(*c)[0]) < d(colorsys.rgb_to_hls(*own)[0])
    lk.apply_look(spec, "soft")  # the families stay, but only a look that pulls the colours uses them
    assert lk.style35(spec)["families"] and lk.style35(spec)["family_pull"] == 0
    L = lk.style35(spec); plain = dict(L, families=None)
    assert np.allclose(lk.look_appearance(spec, ds, L, ids["membrane"])[0], lk.look_appearance(spec, ds, plain, ids["membrane"])[0])


def _edges_of(ids, bg):
    from tomoreveal.picture_looks import plus
    e = np.zeros(bg.shape, bool)
    e[:-1] |= np.any(ids[:-1] != ids[1:], -1); e[1:] |= np.any(ids[:-1] != ids[1:], -1)
    e[:, :-1] |= np.any(ids[:, :-1] != ids[:, 1:], -1); e[:, 1:] |= np.any(ids[:, :-1] != ids[:, 1:], -1)
    return plus(e) & ~bg


def test_wet_edges_are_darker_near_edges_and_nothing_outside(studio):
    from scipy import ndimage as nd
    ren = studio.ren; spec, f = _painted(studio); ren.draw(f, spec, SIZE)
    idimg, zb, _ = ren._id_pass(SIZE); idimg = np.asarray(idimg); bg = np.asarray(zb) >= 0.99999
    img = np.full(idimg.shape, 200.0, np.float32)
    out = paint.wet_edge(img.copy(), idimg, bg, 0.5, SIZE[1], np, nd)
    assert np.array_equal(out[bg], img[bg])
    near = _edges_of(idimg, bg); far = ~bg & ~nd.binary_dilation(near, iterations=6)
    assert out[near].mean() < 200 - 10 and far.any() and out[far].mean() > out[near].mean() + 8
    assert np.array_equal(paint.wet_edge(img.copy(), idimg, bg, 0.0, SIZE[1], np, nd), img)


def test_wet_edges_on_the_card_and_with_numpy_agree(studio, needs_cuda):
    from scipy import ndimage as nd
    from tomoreveal import gpu_effects
    xp, nx = gpu_effects.modules(True)
    ren = studio.ren; spec, f = _painted(studio); ren.draw(f, spec, SIZE)
    idimg, zb, _ = ren._id_pass(SIZE); idimg = np.asarray(idimg); bg = np.asarray(zb) >= 0.99999
    img = np.random.default_rng(0).random(idimg.shape).astype(np.float32) * 255
    a = paint.wet_edge(img.copy(), idimg, bg, 0.5, SIZE[1], np, nd)
    b = xp.asnumpy(paint.wet_edge(xp.asarray(img), xp.asarray(idimg), xp.asarray(bg), 0.5, SIZE[1], xp, nx))
    assert np.abs(a - b).max() <= 2


def test_wobbly_outlines_stay_near_the_plain_ones_and_do_not_change_between_draws(studio):
    from scipy import ndimage as nd
    ren = studio.ren; big = (960, 540)
    spec, f = _painted(studio, granulation=0.0, edge_pool=0.0, paper=0.0, depth_fade="off", shadow="none",
                       outline_colour="black", outline_wobble=0.0, palette="own", glass=False, band_hue=0.0)
    lk.set_look(spec, shading="flat"); spec["classes"] = {k: dict(v) for k, v in spec["classes"].items()}
    plain = ren.draw(f, spec, big).astype(int).max(2) < 30
    lk.set_look(spec, outline_wobble=0.6)
    w1 = ren.draw(f, spec, big); w2 = ren.draw(f, spec, big); wob = w1.astype(int).max(2) < 30
    assert np.array_equal(w1, w2)
    assert not np.array_equal(plain, wob)
    assert (wob & ~nd.binary_dilation(plain, iterations=2)).sum() <= 0.01 * wob.sum()
    assert (plain & ~nd.binary_dilation(wob, iterations=2)).sum() <= 0.01 * plain.sum()


def test_paper_grain_on_the_picture_never_in_transparent_movies(studio):
    ren = studio.ren
    spec, f = _painted(studio, paper=0.0); flat = ren.draw(f, spec, SIZE).astype(int)
    lk.set_look(spec, paper=0.25); grain = ren.draw(f, spec, SIZE).astype(int)
    _, zb, _ = ren._id_pass(SIZE); bg = np.asarray(zb) >= 0.99999
    d = np.abs(grain - flat).max(2)
    assert (d[bg] > 0).mean() > 0.3 and d.max() < 40
    lk.set_look(spec, paper=0.0); ta = ren.draw(f, spec, SIZE, transparent=True)
    lk.set_look(spec, paper=0.25); tb = ren.draw(f, spec, SIZE, transparent=True)
    assert np.array_equal(ta, tb)
    g1 = paint.paper_grain(64, 36); assert g1 is paint.paper_grain(64, 36)  # made once per size


def test_the_id_picture_is_the_same_in_the_painted_look(studio):
    ds, ren = studio.ds, studio.ren
    spec = _plain(tr.default_spec(ds)); f = dict(_frame(spec, ds), slice=0.0); lk.apply_look(spec, "soft")
    ren.draw(f, spec, SIZE); ref = np.asarray(ren._id_pass(SIZE)[0]).copy()
    lk.apply_look(spec, "painted"); ren.draw(f, spec, SIZE)
    assert np.array_equal(np.asarray(ren._id_pass(SIZE)[0]), ref)


def test_a_movie_tells_the_renderer_its_clock_and_flickering_holds_are_drawn_again(studio, tmp_path):
    ren = studio.ren; spec, f = _painted(studio, texture_motion="flicker")
    spec["shots"] = [tr.storyboard.new_part("hold", seconds=1.0)]
    spec["output"] = dict(spec.get("output", {}), size=list(SIZE), fps=10)
    seen = []; orig = ren.draw
    ren.draw = lambda s, *a, **k: (seen.append(ren.clock), orig(s, *a, **k))[1]
    try:
        job = tr.movie.MovieJob(ren, spec, str(tmp_path / "m.mp4"), poster=False)
        for _ in range(6):
            next(job)
        job.close()
    finally:
        del ren.draw; ren.clock = None
    assert seen == [0.0, 0.2, 0.3, 0.4, 0.5]  # a still hold drawn again for each new texture (8 a second)


def test_the_window_keeps_one_picture_per_texture(studio):
    from tomoreveal.gui_framestore import frame_key
    ren = studio.ren; spec, f = _painted(studio)
    key = lambda t: (setattr(ren, "clock", t), frame_key(spec, f, SIZE, "off", True, None, ren))[1]
    try:
        assert key(0.0) == key(0.3)  # stuck: the same picture at any time
        lk.set_look(spec, texture_motion="flicker")
        assert key(0.0) == key(0.1) != key(0.2)
    finally:
        ren.clock = None
