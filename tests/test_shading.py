"""PLAN-looks Phase 2: shared shading code (shading.py)."""
import numpy as np

import tomoreveal as tr
from tomoreveal import look as lk, shading as sh
from test_surface_styles import _frame, _ids, _keys


def shown_arrays(ren):
    """{actor: (the VTK array "shade_rgb" it shows, that array's modification time)} for every visible actor with colours."""
    out = {}
    for act in list(ren.actors.values()) + [a for a in ren.comp_actors.values() if a is not None]:
        if act.GetVisibility() and act.mapper.GetScalarVisibility():
            arr = act.mapper.GetInput().GetPointData().GetArray(sh.ARRAY)
            out[id(act)] = (arr, None if arr is None else arr.GetMTime())
    return out


def test_one_composer_and_nothing_sent_again_without_a_change(studio):
    """2.1: shadow colours and colours from a measurement go through one array, "shade_rgb", sent only on a change."""
    ds, ren = studio.ds, studio.ren; keys = _keys(ds)
    spec = tr.default_spec(ds); f = _frame(spec, ds); lk.apply_look(spec, "soft")
    spec["classes"][keys["membrane"]]["style"] = {"colour_by": {"by": "height"}}
    ren.draw(f, spec, (320, 200))
    first = shown_arrays(ren)
    assert first and all(arr is not None for arr, _ in first.values())  # every coloured actor shows "shade_rgb"
    ren.draw(f, spec, (320, 200))
    again = shown_arrays(ren)
    assert again.keys() == first.keys()
    for k, (arr, t) in again.items():
        assert arr is first[k][0] and t == first[k][1]  # the same array, not touched: nothing sent to the card
    lk.apply_look(spec, "classic")  # no shadows: the measurement's colours alone, through the same array
    ren.draw(f, spec, (320, 200))
    am = ren.actors[_ids(ds)["membrane"]]
    assert am.mapper.GetScalarVisibility() and am.mapper.GetArrayName() == sh.ARRAY
    got = np.asarray(am.mapper.GetInput().point_data[sh.ARRAY])
    assert np.array_equal(got, np.clip(am._cb_rgb * 255.0, 0, 255).astype(np.uint8))
    spec["classes"][keys["membrane"]]["style"] = {}
    ren.draw(f, spec, (320, 200))


# ---------------------------------------------------------------------------------------------------------------
# 2.2 / 2.3: settings, light in steps, shiny materials, outlines, colours, depth tint, floor
# ---------------------------------------------------------------------------------------------------------------
import copy  # noqa: E402

import pytest  # noqa: E402

from tomoreveal import storyboard as sb  # noqa: E402,F401
from tomoreveal.common import hex2rgb  # noqa: E402

SIZE = (480, 270)


def test_the_new_settings_default_to_todays_look():
    for k, v in dict(shading="smooth", highlight="none", palette="own", outline_outer=1.0, depth_tint="none", floor=False).items():
        assert lk.STYLE35_DEFAULTS[k] == v
    for k in ("sky", "paper", "clay"):
        assert k in lk.BG_COLOURS
    assert ("a dark shade of the background", "paper") in lk.OUTLINE_COLOURS
    assert sh.shader_code(lk.style35({})) is None  # nothing replaced in any existing look
    for name in ("classic", "soft", "dark", "ceramic", "ceramic_glass", "glass", "illustration", "tomogram"):  # (before Phase 3)
        assert sh.shader_code(lk.style35(lk.apply_look({}, name))) is None


def plain(ds, **kw):
    """A still frame of the demo: no outline, shadow, fade or slice, so a surface's pixels are its colour times its light."""
    spec = tr.default_spec(ds); f = _frame(spec, ds); lk.apply_look(spec, "classic")
    spec["style"].update(legend=False, slice_label=False)
    lk.set_look(spec, lighting=True, **kw)
    return spec, dict(f, slice=0.0)


def pixels_of(ren, size, key):
    """Pixels of structure `key` (by the id pass of the frame just drawn) and that structure's colour (0..1)."""
    idimg, _, ids = ren._id_pass(size)
    code = next(c for c, kk in ids.items() if kk == key)
    return (idimg == np.array(code)).all(2)


def test_light_in_steps_has_as_many_levels_as_steps(studio):
    ds, ren = studio.ds, studio.ren; kv = _ids(ds)["vesicles"]

    def levels(**kw):
        spec, f = plain(ds, **kw)
        img = ren.draw(f, spec, SIZE).astype(float)
        m = pixels_of(ren, SIZE, kv)
        col, _ = lk.look_appearance(spec, ds, lk.style35(spec), kv)
        r = img[m].sum(1) / (np.sum(col) * 255.0)  # the light on each pixel of the vesicles
        return r
    q = np.array([0.6, 0.8, 1.0])  # 3 steps from 60 % (band_dark) to full
    r = levels(shading="bands", bands=3, band_edge=0.0, band_dark=0.6)
    near = np.min(np.abs(r[:, None] - q[None, :]), axis=1) < 0.03
    assert near.mean() > 0.9, near.mean()
    assert sum((np.abs(r - x) < 0.03).mean() > 0.05 for x in q) >= 2  # several steps are seen, not one colour
    smooth = levels()
    assert (np.min(np.abs(smooth[:, None] - q[None, :]), axis=1) < 0.03).mean() < 0.7  # (the test can tell smooth light)


def test_flat_shading_is_the_colour_itself(studio):
    ds, ren = studio.ds, studio.ren; kv = _ids(ds)["vesicles"]
    spec, f = plain(ds, shading="flat")
    img = ren.draw(f, spec, SIZE).astype(float); m = pixels_of(ren, SIZE, kv)
    col, _ = lk.look_appearance(spec, ds, lk.style35(spec), kv)
    inner = m & np.roll(m, 2, 0) & np.roll(m, -2, 0) & np.roll(m, 2, 1) & np.roll(m, -2, 1)
    assert np.abs(img[inner] - np.array(col) * 255).max() <= 2


@pytest.mark.parametrize("kind", ["plastic", "jelly", "pearl", "metal"])
def test_a_shiny_material_depends_only_on_the_view_space_normal(studio, kind):
    """A smooth sphere seen straight on with a parallel camera: every pixel's view-space normal is known, and the shader
    draws exactly sh.matcap_colour of it."""
    import pyvista as pv
    studio.ren  # (the session's renderer chose how to draw: the same here)
    pl = pv.Plotter(off_screen=True, window_size=(200, 200))
    own = (0.27, 0.65, 0.85)
    act = pl.add_mesh(pv.Sphere(radius=1.0, theta_resolution=240, phi_resolution=240), color=own, smooth_shading=True)
    act.GetProperty().SetAmbient(0.25); act.GetProperty().SetDiffuse(0.8)
    pl.set_background("black"); pl.enable_parallel_projection()
    pl.camera_position = [(0, 0, 10), (0, 0, 0), (0, 1, 0)]; pl.camera.parallel_scale = 1.25
    sh.apply([act], dict(lk.STYLE35_DEFAULTS, shading="matcap", matcap=kind))
    img = pl.screenshot(None).astype(float)[..., :3]; pl.close()
    H, W = img.shape[:2]; yy, xx = np.mgrid[0:H, 0:W]
    x = (xx + 0.5 - W / 2) / (W / 2) * 1.25; y = -(yy + 0.5 - H / 2) / (H / 2) * 1.25
    inside = x ** 2 + y ** 2 < 0.85 ** 2  # (away from the rim, where pixels mix with the background)
    n = np.stack([x[inside], y[inside], np.sqrt(1 - x[inside] ** 2 - y[inside] ** 2)], 1)
    want = sh.matcap_colour(np.repeat(np.array(own)[None, :], len(n), 0), n, kind) * 255
    err = np.abs(img[inside] - want).max(1)
    assert np.percentile(err, 99) <= 4 and err.max() <= 12, (np.percentile(err, 99), err.max())
    other = sh.matcap_colour(np.array([own]), np.array([[0.7, 0.0, 0.714]]), kind)[0]
    assert np.abs(other - sh.matcap_colour(np.array([own]), np.array([[0.0, 0.0, 1.0]]), kind)[0]).max() > 0.03


def test_the_id_picture_is_the_same_in_every_look_and_with_every_shading(studio, monkeypatch):
    ds, ren = studio.ds, studio.ren
    spec, f = plain(ds)
    ren.draw(f, spec, SIZE); ref = ren._id_pass(SIZE)[0].copy()
    tries = [dict(look=n) for _, n in lk.LOOKS + lk.OLD_LOOKS] + [dict(shading=k, highlight=h) for k in ("bands", "flat", "matcap")
                                                  for h in ("none", "spot", "rim")]
    for t in tries:
        sp = copy.deepcopy(spec)
        if "look" in t:
            lk.apply_look(sp, t["look"])
        else:
            lk.set_look(sp, **t)
        ren.draw(f, sp, SIZE)
        assert np.array_equal(ren._id_pass(SIZE)[0], ref), t
    # the test can fail: without the swap of the shader property, the steps reach the id picture
    sp = copy.deepcopy(spec)
    for act in ren.actors.values():  # (a replacement that also works in shaders without light)
        act.GetShaderProperty().AddFragmentShaderReplacement(sh.TAG, True, sh.TAG + "\nfragOutput0.rgb *= 0.5;\n", False)
    try:
        ren.draw(f, sp, SIZE)
        assert np.array_equal(ren._id_pass(SIZE)[0], ref)  # swapped out: the id picture is still flat
        monkeypatch.setattr(sh, "for_id_pass", lambda act: None)
        for act in ren.actors.values():  # (again: VTK builds a shader anew only when its replacements change)
            act.GetShaderProperty().ClearAllFragmentShaderReplacements()
            act.GetShaderProperty().AddFragmentShaderReplacement(sh.TAG, True, sh.TAG + "\nfragOutput0.rgb *= 0.5;\n", False)
        ren.draw(f, sp, SIZE)
        assert not np.array_equal(ren._id_pass(SIZE)[0], ref)
    finally:
        for act in ren.actors.values():
            act.GetShaderProperty().ClearAllFragmentShaderReplacements()
        monkeypatch.undo(); ren.draw(f, spec, SIZE)


def test_silhouettes_are_thicker_than_inner_edges(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); f = _frame(spec, ds); lk.apply_look(spec, "soft"); spec["style"].update(legend=False, slice_label=False)
    lk.set_look(spec, outline="thick", shadow="none", depth_fade="off"); big = (960, 540); f = dict(f, slice=0.0)
    one = ren.draw(f, spec, big).astype(int)
    _, zb, _ = ren._id_pass(big); bg = zb >= 0.99999
    lk.set_look(spec, outline_outer=2.5)
    thick = ren.draw(f, spec, big).astype(int)
    changed = np.abs(one - thick).max(2) > 30
    assert changed.sum() > 200
    from scipy import ndimage
    near_bg = ndimage.binary_dilation(bg, iterations=8)
    assert changed[~near_bg].sum() <= 0.02 * changed.sum()  # only round the outside
    lk.set_look(spec, outline_outer=1.0)
    assert np.array_equal(ren.draw(f, spec, big).astype(int), one)


def test_outlines_in_a_dark_shade_of_the_background(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); lk.apply_look(spec, "soft")
    spec["style"].update(legend=False, slice_label=False); lk.set_look(spec, outline="thick", background="paper", depth_fade="off")
    dark = ren.draw(f, spec, SIZE).astype(int)
    lk.set_look(spec, outline_colour="paper")
    paper = ren.draw(f, spec, SIZE).astype(int)
    d = np.abs(dark - paper).max(2) > 10
    assert d.sum() > 100
    bg = np.array([int(lk.BG_COLOURS["paper"][i:i + 2], 16) for i in (1, 3, 5)])
    _, zb, _ = ren._id_pass(SIZE); over = d & (np.asarray(zb) >= 0.99999)  # outline over the paper: ink and paper only
    px = paper[over]; darkest = px[np.argmin(px.sum(1))]  # the outline's own colour, where it is solid
    ratio = darkest / bg  # (PLAN-looks 6: turned cool, blue-violet, like ink: lk.paper_ink)
    assert ratio.max() < 0.8 and ratio[2] > ratio[0] > ratio[1]  # (thin at this size: mixed with the paper)


def test_palettes():
    import colorsys
    c = (0.2, 0.5, 0.3)
    b = lk.bright(c); h0 = colorsys.rgb_to_hsv(*c); h1 = colorsys.rgb_to_hsv(*b)
    assert abs(h0[0] - h1[0]) < 0.01 and h1[1] >= h0[1] and h1[2] > h0[2]
    assert lk.bright((0.05, 0.05, 0.1))[2] > 0.3  # dark colours lifted
    p = lk.pastel(c, 0.45); assert np.allclose(p, [x + (1 - x) * 0.45 for x in c])


def test_clay_greys_all_but_the_chosen_and_the_focus(studio):
    ds = studio.ds; keys = _keys(ds); ids = _ids(ds)
    spec = tr.default_spec(ds); lk.apply_look(spec, "soft")
    lk.set_look(spec, palette="clay", in_colour=[keys["vesicles"]])
    L = lk.style35(spec); clay = hex2rgb(L["clay_colour"])
    assert np.allclose(lk.look_appearance(spec, ds, L, ids["membrane"])[0], lk.tuned(clay, 1, 1), atol=1e-6)
    own = lk.look_appearance(spec, ds, L, ids["vesicles"])[0]
    assert not np.allclose(own, clay)
    # "focus": what a close-up is about comes into colour as the close-up begins
    lk.set_look(spec, in_colour=["focus"]); L = lk.style35(spec)
    s = dict(e=0.0, others={"colour": "keep", "opacity": 1.0}, target={"items": [{"structure": keys["membrane"], "component": None}]})
    grey = lk.appearance(spec, ds, L, s, ids["membrane"])[0]
    full = lk.appearance(spec, ds, L, dict(s, e=1.0), ids["membrane"])[0]
    half = lk.appearance(spec, ds, L, dict(s, e=0.5), ids["membrane"])[0]
    assert np.allclose(grey, clay, atol=0.02) and not np.allclose(full, clay, atol=0.05)
    assert np.allclose(half, (np.asarray(grey) + np.asarray(full)) / 2, atol=0.03)


def test_far_things_mix_towards_a_pale_haze(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); lk.apply_look(spec, "soft")
    spec["style"].update(legend=False, slice_label=False); lk.set_look(spec, background="black", depth_fade="strong", outline="off")
    base = ren.draw(f, spec, SIZE).astype(float)
    lk.set_look(spec, depth_tint="haze")
    haze = ren.draw(f, spec, SIZE).astype(float)
    d = np.abs(base - haze).max(2) > 8
    assert d.sum() > 200
    hz = np.asarray(hex2rgb(lk.HAZE)) * 255
    assert (np.linalg.norm(haze[d] - hz, axis=1) < np.linalg.norm(base[d] - hz, axis=1)).mean() > 0.95


def test_a_floor_shadow_under_the_scene_and_never_in_a_transparent_movie(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); lk.apply_look(spec, "soft")
    spec["style"].update(legend=False, slice_label=False); lk.set_look(spec, outline="off", depth_fade="off", background="clay")
    spec["view"].update(tilt=50)
    off = ren.draw(f, spec, SIZE).astype(int)
    lk.set_look(spec, floor=True)
    on = ren.draw(f, spec, SIZE).astype(int)
    _, zb, _ = ren._id_pass(SIZE); bgpix = zb >= 0.99999
    darker = (on.sum(2) < off.sum(2) - 15) & bgpix
    assert darker.sum() > 300  # a shadow on the floor, where there is no structure
    clear = ren.draw(f, spec, SIZE, transparent=True)
    assert clear.shape[2] == 4 and (clear[..., 3][bgpix] == 0).mean() > 0.99  # transparent: no floor
    lk.set_look(spec, floor=False)
    assert np.array_equal(ren.draw(f, spec, SIZE).astype(int), off)


def test_steps_and_tint_on_the_card_and_with_numpy_agree(studio, needs_cuda):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); f = _frame(spec, ds); lk.apply_look(spec, "soft")
    lk.set_look(spec, shading="bands", outline="thick", outline_outer=2.0, depth_tint="haze", outline_colour="paper")
    try:
        ren.effects_on = "cpu"; a = ren.show(f, spec, (320, 180), preview=True)
        ren.effects_on = "gpu"; b = ren.show(f, spec, (320, 180), preview=True)
    finally:
        ren.effects_on = "cpu"
        ren._shown_args = None  # (the shared renderer: later tests ask about their own last frame, not this shown one)
    assert np.abs(a.astype(int) - b.astype(int)).max() <= 2


REFERENCE = __import__("os").path.join(__import__("os").path.dirname(__file__), "data", "shading_reference.npz")
REF_KINDS = {"bands": {"shading": "bands"}, "flat": {"shading": "flat"},
             "plastic": {"shading": "matcap", "matcap": "plastic"}, "metal": {"shading": "matcap", "matcap": "metal"},
             "spot": {"shading": "bands", "highlight": "spot"}, "rim": {"shading": "smooth", "highlight": "rim"}}


def reference_pictures(st):
    """One frame of the demo in Ceramic (no screen-space shadows), outlines off, in each shading kind, at 320 x 180."""
    import copy
    spec = tr.default_spec(st.ds); lk.apply_look(spec, "ceramic"); lk.set_look(spec, fit_background=False)
    frames, _ = tr.build_timeline(spec, st.ds); fr = frames[len(frames) // 2]
    out = {}
    for name, kw in REF_KINDS.items():
        sp = copy.deepcopy(spec); lk.set_look(sp, outline="off", **kw)
        st.ren.reset_frame_state(); st.ren.draw(fr, sp, (320, 180))
        out[name] = np.asarray(st.ren.draw(fr, sp, (320, 180))[..., :3])
    return out


def test_every_shading_kind_matches_the_graphics_card_picture(studio):
    """The tests draw with software rendering (OSMesa) where it is installed; the stored pictures were drawn on the
    user's NVIDIA card (python tests/test_shading.py). Same within 3 levels of 255 on 99 % of the pixels."""
    ref = np.load(REFERENCE)
    for name, pic in reference_pictures(studio).items():
        d = np.abs(pic.astype(int) - ref[name].astype(int)).max(2)
        assert (d <= 3).mean() >= 0.99, (name, (d <= 3).mean())


if __name__ == "__main__":  # the reference pictures, on the graphics card (run on purpose only, with a screen)
    import os
    import tempfile
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", tempfile.mkdtemp())
    from tomoreveal.demo import make_demo
    from tomoreveal.diagnose import renderer_string
    d = make_demo(tempfile.mkdtemp()); st = tr.Studio(headless=False)
    st.load([d["tomogram"], d["labels"]], log=lambda *a: None)
    pics = reference_pictures(st)
    print(renderer_string(st.ren.pl.ren_win), flush=True)
    np.savez_compressed(REFERENCE, **pics); os._exit(0)
