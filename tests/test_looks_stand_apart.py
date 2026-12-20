"""After stage A (2026-12-20, the user's check on their own sessions): the looks were too alike. The slice now takes part
in a look, Clay keeps small structures in colour when none are chosen, grey structures get a colour in the looks that
change colours, Cel shading has stronger steps, outlines never swallow small objects, and Pastel poster draws each
outline in a dark shade of its own colour. Every new setting defaults to the picture as before."""
import colorsys

import numpy as np

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal.common import hex2rgb
from test_surface_styles import _frame, _ids, _keys

SIZE = (480, 270)


def _plain(spec):
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="")
    return spec


def _slice_pixels(ren, f, spec, size=SIZE):
    """(picture, mask of the pixels where only the slice is drawn)."""
    with_slice = ren.draw(dict(f, slice=1.0), spec, size).astype(int)
    without = ren.draw(dict(f, slice=0.0), spec, size).astype(int)
    _, zb, _ = ren._id_pass(size)
    return with_slice, (np.abs(with_slice - without).max(2) > 12) & (np.asarray(zb) >= 0.99999)


def test_new_settings_default_to_the_picture_as_before():
    D = lk.STYLE35_DEFAULTS
    assert D["slice_tone"] == "none" and D["grey_colours"] is False and D["outline_small"] is False
    for name in ("classic", "soft", "dark", "ceramic", "ceramic_glass", "glass", "illustration", "tomogram"):
        L = dict(D, **lk.LOOK_PRESETS[name])
        assert L["slice_tone"] == "none" and not L["grey_colours"] and not L["outline_small"], name


def test_the_slice_takes_part_in_the_look(studio):
    ds, ren = studio.ds, studio.ren
    spec = _plain(tr.default_spec(ds)); f = _frame(spec, ds); lk.apply_look(spec, "soft")
    lk.set_look(spec, background="paper", outline="off", depth_fade="off", shadow="none")
    plain, m = _slice_pixels(ren, f, spec)
    assert m.sum() > 2000
    paper = np.asarray(hex2rgb(lk.background_colour(spec, "paper"))) * 255
    lk.set_look(spec, slice_tone="background")
    toned = ren.draw(dict(f, slice=1.0), spec, SIZE).astype(int)
    # in the paper's colour: closer to the paper, and less contrast than the grey slice
    assert np.abs(toned[m] - paper).mean() < 0.6 * np.abs(plain[m] - paper).mean()
    assert toned[m].std(0).mean() < plain[m].std(0).mean()
    lk.set_look(spec, slice_tone="dim")
    dim = ren.draw(dict(f, slice=1.0), spec, SIZE).astype(int)
    assert dim[m].mean() < plain[m].mean() - 20
    lk.set_look(spec, slice_tone="clay")
    clay = ren.draw(dict(f, slice=1.0), spec, SIZE).astype(int)[m].mean(0)
    assert clay[0] > clay[2]  # warm
    lk.set_look(spec, slice_tone="hide")
    hidden = ren.draw(dict(f, slice=1.0), spec, SIZE).astype(int)
    assert np.abs(hidden[m] - paper).max() < 3
    lk.set_look(spec, slice_tone="none")
    assert np.array_equal(ren.draw(dict(f, slice=1.0), spec, SIZE).astype(int), plain)  # back exactly as before


def test_the_new_looks_style_the_slice():
    tones = {n: dict(lk.STYLE35_DEFAULTS, **lk.LOOK_PRESETS[n])["slice_tone"] for n in lk.LOOK_PRESETS}
    assert tones["clay"] == "clay" and tones["pastel_poster"] == "background" and tones["cartoon"] == "background"
    assert tones["shiny"] == "dim"
    assert {v for _, v in lk.SLICE_TONES} == {"none", "background", "clay", "dim", "hide"}


def test_clay_keeps_small_structures_in_colour_when_none_are_chosen(studio):
    ds = studio.ds; ids = _ids(ds); keys = _keys(ds)
    spec = tr.default_spec(ds); lk.apply_look(spec, "clay"); L = lk.style35(spec)
    assert "auto" in L["in_colour"]
    clay = np.asarray(lk.tuned(hex2rgb(L["clay_colour"]), 1, 1))
    col = {n: np.asarray(lk.look_appearance(spec, ds, L, ids[n])[0]) for n in ids}
    assert np.allclose(col["membrane"], clay, atol=1e-6) and np.allclose(col["vesicles"], clay, atol=1e-6)  # membranes
    biggest = max(ids, key=lambda n: ds.classes[ids[n]]["voxels"])
    coloured = [n for n in ids if not np.allclose(col[n], clay, atol=0.02)]
    assert coloured and biggest not in coloured
    # ticking a structure: only the ticked ones are in colour (no more automatic choice)
    lk.set_look(spec, in_colour=[keys["filaments"], "focus", "auto"]); L = lk.style35(spec)
    for n in ids:
        c = lk.look_appearance(spec, ds, L, ids[n])[0]
        assert np.allclose(c, clay, atol=1e-6) == (n != "filaments"), n


def test_grey_structures_get_a_colour_in_looks_that_change_colours(studio):
    ds = studio.ds; ids = _ids(ds); keys = _keys(ds)
    spec = tr.default_spec(ds)
    for n in ("filaments", "particles"):
        spec["classes"].setdefault(keys[n], {})["color"] = "#808080"
    lk.apply_look(spec, "pastel_poster"); L = lk.style35(spec); assert L["grey_colours"]
    a = lk.look_appearance(spec, ds, L, ids["filaments"])[0]; b = lk.look_appearance(spec, ds, L, ids["particles"])[0]
    assert colorsys.rgb_to_hsv(*a)[1] > 0.15 and colorsys.rgb_to_hsv(*b)[1] > 0.15
    assert not np.allclose(a, b, atol=0.05)
    keep = lk.look_appearance(spec, ds, L, ids["vesicles"])[0]  # a structure with its own colour keeps it
    lk.set_look(spec, grey_colours=False); L2 = lk.style35(spec)
    assert np.allclose(keep, lk.look_appearance(spec, ds, L2, ids["vesicles"])[0])
    assert colorsys.rgb_to_hsv(*lk.look_appearance(spec, ds, L2, ids["filaments"])[0])[1] < 0.05
    lk.apply_look(spec, "soft"); L3 = lk.style35(spec)  # looks that keep the colours as they are: grey stays grey
    assert colorsys.rgb_to_hsv(*lk.look_appearance(spec, ds, L3, ids["filaments"])[0])[1] < 0.05


def test_cel_steps_are_strong():
    L = dict(lk.STYLE35_DEFAULTS, **lk.LOOK_PRESETS["cel"])
    assert L["band_dark"] <= 0.42 and L["band_edge"] <= 0.015


def test_outlines_never_swallow_small_objects(studio):
    ds, ren = studio.ds, studio.ren
    spec = _plain(tr.default_spec(ds)); f = dict(_frame(spec, ds), slice=0.0); lk.apply_look(spec, "cartoon")
    lk.set_look(spec, outline_small=False, slice_tone="none")
    small = (240, 136)
    off = ren.draw(f, spec, small).astype(int)
    lk.set_look(spec, outline_small=True)
    on = ren.draw(f, spec, small).astype(int)
    _, zb, _ = ren._id_pass(small); fg = np.asarray(zb) < 0.99999
    black = lambda img: (img.max(2) < 40)
    assert black(on)[fg].sum() < 0.8 * black(off)[fg].sum()  # more of the objects' own colour inside
    assert black(on)[~fg].sum() >= black(off)[~fg].sum() * 0.9  # the ring moved outwards, not gone
    big = (960, 540)  # wide objects keep their outlines as they were
    lk.set_look(spec, outline_small=False); a = ren.draw(f, spec, big).astype(int)
    lk.set_look(spec, outline_small=True); b = ren.draw(f, spec, big).astype(int)
    assert (np.abs(a - b).max(2) > 30).mean() < 0.02


def test_ink_outlines_are_a_dark_shade_of_each_drawn_colour(studio):
    ds, ren = studio.ds, studio.ren
    spec = _plain(tr.default_spec(ds)); f = dict(_frame(spec, ds), slice=0.0); lk.apply_look(spec, "pastel_poster")
    L = lk.style35(spec); assert L["outline_colour"] == "ink"
    lk.set_look(spec, outline="thick", depth_fade="off", shadow="none", outline_small=False)
    img = ren.draw(f, spec, (960, 540)).astype(float)
    idimg, zb, ids = ren._id_pass((960, 540)); idimg = np.asarray(idimg)
    L = lk.style35(spec); found = 0
    for code, kk in ids.items():
        m = np.all(idimg == np.asarray(code), axis=-1)
        if m.sum() < 400:
            continue
        drawn = np.asarray(lk.look_appearance(spec, ds, L, kk)[0])
        px = img[m]; dark = px[px.sum(1) <= np.percentile(px.sum(1), 3)].mean(0) / 255  # the outline inside it
        h_drawn, h_dark = colorsys.rgb_to_hsv(*drawn)[0], colorsys.rgb_to_hsv(*np.clip(dark, 0, 1))[0]
        dh = min(abs(h_drawn - h_dark), 1 - abs(h_drawn - h_dark))
        assert dark.sum() < 0.7 * drawn.sum() and dh < 0.12, (ds.classes[kk]["name"], drawn, dark)
        found += 1
    assert found >= 2


def test_clay_keeps_only_the_smallest_in_colour_and_a_single_structure_always(studio):
    ds = studio.ds; ids = _ids(ds); keys = _keys(ds)
    spec = tr.default_spec(ds); lk.apply_look(spec, "clay")
    auto = lk.clay_auto(spec, ds)
    shown = [ds.classes[k]["voxels"] for k in ids.values()]
    kept = sum(ds.classes[k]["voxels"] for k in ids.values() if ds.classes[k]["key"] in auto)
    assert auto and (kept <= lk.AUTO_SHARE * sum(shown) or len(auto) == 1)
    for n in ids:  # one structure left (the others hidden): it is in colour, even though it is the biggest
        if n != "membrane":
            spec["classes"].setdefault(keys[n], {})["show"] = False
    spec["classes"].setdefault(keys["membrane"], {})["membrane"] = False
    assert lk.clay_auto(spec, ds) == {keys["membrane"]}


def test_the_look_page_offers_the_slice_grey_colours_small_objects_and_automatic_clay(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    for key in ("depth", "tomogram", "outlines"):
        win.look_secs[key][0].set_open(True, remember=False)
    page = win.inspector.pages["look"]["page"]; rows = win.look35.shading; L35 = win.look35
    win.look35.choose("soft"); pump(app)
    assert rows.slice_tone.currentData() == "none" and not rows.grey.isChecked() and not L35.outline_small.isChecked()
    win.look35.choose("clay"); pump(app)
    assert rows.slice_tone.currentData() == "clay" and rows.grey.isChecked() and rows.slice_tone.isVisibleTo(page)
    acts = {a.data(): a for a in rows.keep.menu().actions() if a.isCheckable()}
    assert acts["auto"].isChecked() and acts["focus"].isChecked()
    acts["auto"].trigger(); pump(app)
    assert "auto" not in lk.style35(win.spec)["in_colour"]
    rows.slice_tone.setCurrentIndex(rows.slice_tone.findData("hide")); rows.slice_tone.activated.emit(rows.slice_tone.currentIndex())
    rows.grey.setChecked(False); pump(app)
    L = lk.style35(win.spec)
    assert L["slice_tone"] == "hide" and L["grey_colours"] is False and L["preset"] == "custom"
    win.look35.choose("pastel_poster"); pump(app)
    assert L35.outline_small.isChecked() and L35.ocol.currentData() == "ink"
    L35.outline_small.setChecked(False); pump(app)
    assert lk.style35(win.spec)["outline_small"] is False
    assert not errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
