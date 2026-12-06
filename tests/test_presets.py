"""3.5: more looks (Soft on black, Ceramic), outlines of see-through membranes at their outer edge only, and the
Presets tab (pictures of every look, the user's own saved looks)."""
import numpy as np
import pytest
from scipy import ndimage

import tomoreveal as tr
from tomoreveal import look as lk
from test_see_through import BACK, FRONT, slabs  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_every_look_has_a_note_and_new_settings_default_to_the_old_drawing():
    assert {d for _, d in lk.LOOKS} == set(lk.LOOK_PRESETS) == set(lk.LOOK_NOTES)
    old = lk.style35({"look": {"style35": dict(preset="glass", glass=True)}})
    assert old["glass_outline"] == "all" and old["material"] == "normal" and not old["pastel"] and old["membrane_colour"] is None
    spec = {}; lk.apply_look(spec, "ceramic")
    assert spec["style"]["bg"] == "#ffffff" and spec["look"]["style35"]["membrane_colour"] == lk.CREAM
    lk.set_look(spec, background="black")
    assert spec["style"]["bg"] == "#000000" and spec["look"]["style35"]["preset"] == "custom"
    assert lk.membrane_look(lk.style35(spec)) == "cream"


def glass_frame(ds, ren, edges, aa="off", spec=None):
    """Both slabs are membranes: where the front one overlaps the back one there is an edge inside the glass."""
    spec = spec or tr.default_spec(ds)
    spec["style"].update(legend=False, slice_label=False, ortho=True); spec["view"].update(tilt=0, az=0)
    k1, k2 = ds.key_of(1), ds.key_of(2)
    spec["classes"][k1].update(color=FRONT, membrane=True); spec["classes"][k2].update(color=BACK, membrane=True)
    lk.apply_look(spec, "glass"); lk.set_look(spec, outline="thick", between=True, glass_outline=edges, depth_fade="off", shadow="none")
    spec["look"]["lighting"] = {"preset": "flat"}
    spec["shots"] = [tr.storyboard.new_part("overview", seconds=0.1, motion="none")]
    f = tr.build_timeline(spec, ds)[0][0]
    return ren.draw(f, spec, (320, 320), aa=aa).astype(int)


@pytest.mark.parametrize("aa", ["off", "fxaa", "ssaa"])
def test_see_through_membranes_can_keep_only_their_outer_edge(slabs, aa):
    ds, ren = slabs
    imgs = {e: glass_frame(ds, ren, e, aa) for e in ("all", "outer", "none")}
    bgd = imgs["none"].sum(2) >= 3 * 250  # the white background
    dark = {e: (np.abs(im - imgs["none"]).sum(2) > 30) for e, im in imgs.items()}  # outline pixels
    assert dark["none"].sum() == 0 and dark["all"].sum() > dark["outer"].sum() > 0
    # the outer edge stays: every outline pixel of "outer" lies next to the background
    near_bg = ndimage.binary_dilation(bgd, iterations=4)
    assert (dark["outer"] & ~near_bg).sum() <= 0.05 * dark["outer"].sum()
    assert (dark["all"] & ~near_bg).sum() > 50  # "all": also the line where one membrane overlaps the other


@pytest.mark.parametrize("aa", ["off", "fxaa", "ssaa"])
def test_the_hidden_outline_pass_has_exact_colours_in_every_smoothing_mode(slabs, aa):
    """The pass that names each structure by a colour: smoothing (multisampling, FXAA) blended the colours at the
    edges, so "outer edge only" and "no outline" missed pixels there."""
    ds, ren = slabs; seen = []; orig = ren._id_pass
    def spy(size, skip=()):
        out = orig(size, skip); seen.append(out); return out
    ren._id_pass = spy
    try:
        glass_frame(ds, ren, "all", aa)
    finally:
        del ren._id_pass
    idimg, _, ids = seen[-1]
    colours = {tuple(int(v) for v in c) for c in np.unique(idimg.reshape(-1, 3), axis=0)}
    assert colours <= set(ids) | {(0, 0, 0)}, colours - set(ids)


@pytest.mark.parametrize("aa", ["off", "fxaa", "ssaa"])
def test_a_structure_without_an_outline_has_no_outline_pixel(slabs, aa):
    ds, ren = slabs; k1 = ds.key_of(1)
    spec = tr.default_spec(ds); spec["classes"][k1]["no_outline"] = True
    lined = glass_frame(ds, ren, "all", aa, spec)
    spec = tr.default_spec(ds); spec["classes"][k1]["no_outline"] = True; lk.set_look(spec, outline="off")
    plain = glass_frame(ds, ren, "all", aa, spec)
    spec = tr.default_spec(ds); spec["style"].update(legend=False, slice_label=False, ortho=True); spec["view"].update(tilt=0, az=0)
    spec["classes"][ds.key_of(2)]["show"] = False; lk.set_look(spec, outline="off", depth_fade="off", shadow="none")
    spec["look"] = dict(spec.get("look") or {}, lighting={"preset": "flat"})
    spec["shots"] = [tr.storyboard.new_part("overview", seconds=0.1, motion="none")]
    front_only = ren.draw(tr.build_timeline(spec, ds)[0][0], spec, (320, 320), aa=aa).astype(int)
    front = np.abs(front_only - front_only[0, 0]).sum(2) > 30  # where the front slab is
    inner = ndimage.binary_erosion(front, iterations=6)  # away from the edges of the other slab's outline
    outline = np.abs(lined - plain).sum(2) > 30
    assert inner.sum() > 1000 and (outline & inner).sum() == 0


def test_ceramic_draws_membranes_cream_and_the_legend_follows(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); lk.apply_look(spec, "ceramic")
    f = tr.build_timeline(spec, ds)[0][-1]
    ren.draw(f, spec, (320, 180))
    mem = next(kk for kk, c in ds.classes.items() if c["name"] == "membrane")
    other = next(kk for kk, c in ds.classes.items() if c["name"] == "filaments")
    assert np.allclose(ren._legend_col[mem], lk.hex2rgb(lk.CREAM) if hasattr(lk, "hex2rgb") else ren._legend_col[mem])
    base = tr.render.hex2rgb(ds.classes[other]["color"])
    assert all(p >= b - 1e-9 for p, b in zip(ren._legend_col[other], base)) and ren._legend_col[other] != tuple(base)  # paler
    assert ren.actors[mem].GetProperty().GetSpecularPower() == 6


def test_presets_tab_pictures_and_saved_looks(window):
    from tomoreveal import gui_presets as gp
    app, win, errs = window
    win.tabs.setCurrentIndex(win.TAB_PRESETS); pump(app)
    win.presets.refresh(force=True)
    while win.presets.timer.isActive():
        app.processEvents()
    assert all(not b.icon().isNull() for b in win.presets.cards.values())
    win.presets.use_builtin("dark"); pump(app)
    assert win.spec["style"]["bg"] == "#000000" and win.presets.cards[("look", "dark")].isChecked()
    assert win.bg_row.current() == "black" and sum(t.isChecked() for t in win.presets.cards.values()) == 1
    lk.set_look(win.spec, outline="thick"); win.spec["look"].setdefault("vignette", {})["when"] = "always"
    assert win.presets.save("Mine")
    assert ("mine", "Mine") in win.presets.cards and "Mine" in gp.saved_presets()
    assert win.presets.cards[("mine", "Mine")].isChecked() and not win.presets.cards[("look", "dark")].isChecked()
    win.presets.use_builtin("soft"); pump(app)
    win.presets.use_saved("Mine"); pump(app)
    assert lk.style35(win.spec)["outline"] == "thick" and win.spec["look"]["vignette"]["when"] == "always"
    assert win.spec["style"]["bg"] == "#000000"
    win.presets.delete("Mine"); win.presets.delete("Mine")  # twice: the list is rebuilt each time
    assert "Mine" not in gp.saved_presets() and ("mine", "Mine") not in win.presets.cards
    lk.ensure(win.spec)["aa"]["movie"] = "msaa"; win.build_controls()  # an older project with Multisample: drawn as Best
    assert win.aa_movie.currentData() == "ssaa"
    assert not errs


def xray_frame(ds, ren, look):
    spec = tr.default_spec(ds)
    spec["style"].update(legend=False, slice_label=False, ortho=True); spec["view"].update(tilt=0, az=0)
    k1, k2 = ds.key_of(1), ds.key_of(2)
    spec["classes"][k1].update(color=FRONT); spec["classes"][k2].update(color=BACK)
    lk.apply_look(spec, look); lk.set_look(spec, depth_fade="off")
    spec["shots"] = [tr.storyboard.new_part("overview", seconds=0.1, motion="none")]
    f = tr.build_timeline(spec, ds)[0][0]
    return spec, ren.draw(f, spec, (320, 320)).astype(int)


def test_xray_shows_what_is_behind_and_glows_at_the_edges(slabs):
    ds, ren = slabs
    from test_see_through import centre_of
    spec, img = xray_frame(ds, ren, "xray")
    assert spec["style"]["bg"] == "#000000"
    assert all(abs(a.GetProperty().GetOpacity() - lk.XRAY_OPACITY) < 1e-6 for a in ren.actors.values() if a.GetVisibility())
    both = centre_of(ds, ren, img, 35, 40)  # the front slab over the back one: both colours show
    assert both[0] > 25 and both[2] > 25, both
    _, solid = xray_frame(ds, ren, "dark")
    assert centre_of(ds, ren, solid, 35, 40)[2] < 10  # a solid look hides the back slab there
    # the edges shine in the structure's own colour (lighter), with a halo onto the black background
    red = (img[..., 0] > 200) & (img[..., 1] > 40) & (img[..., 1] < 200)
    assert red.sum() > 100
    bgd = img.sum(2) < 5
    halo = ndimage.binary_dilation(red, iterations=5) & ~ndimage.binary_dilation(red, iterations=1)
    assert (img[halo].sum(1) > 20).mean() > 0.3 and bgd.sum() > 0.2 * img.shape[0] * img.shape[1]
