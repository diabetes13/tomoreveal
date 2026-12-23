"""PLAN-looks Phase 6: Pastel poster (pastel colours in two soft shades, soft dark outlines in a cool ink, paler towards
the back, on cream paper)."""
import copy

import numpy as np

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal.common import hex2rgb
from test_shading import SIZE, pixels_of
from test_surface_styles import _frame, _ids

POSTER = dict(palette="pastel", paleness=0.3, shading="bands", bands=2, band_edge=0.12, band_dark=0.8, outline="medium",
              outline_colour="ink", outline_outer=1.4, depth_tint="paper", depth_fade="light", shadow="light",
              background="paper", glass=False, membrane_colour=None)


def test_pastel_poster_is_a_look_made_only_of_settings():
    assert ("Pastel poster", "pastel_poster") in lk.LOOKS
    assert lk.LOOK_NOTES["pastel_poster"].startswith("Like a painted poster: pastel colours")
    from tomoreveal.gui_presets import TILE_LINES
    assert TILE_LINES["pastel_poster"] == "Pastels, soft outlines, paper"
    L = lk.style35(lk.apply_look({}, "pastel_poster"))
    assert {k: L[k] for k in POSTER} == POSTER
    from tomoreveal.frame_passes import PART_LOOK
    assert ("Pastel poster", "pastel_poster") in PART_LOOK["style"]
    assert lk.STYLE35_DEFAULTS["paleness"] == lk.PASTEL_POSTER and lk.STYLE35_DEFAULTS["paper_colour"] is None


def test_the_outline_ink_is_a_cool_dark_shade_of_the_paper():
    assert lk.paper_ink("#f6efdf") == "#4a3f5c"  # (the plan's colour on cream paper)
    r, g, b = hex2rgb(lk.paper_ink("#ffffff"))
    assert b > r > g and max(r, g, b) < 0.45
    assert lk.paper_ink("#000000") == "#000000"


def poster(ds, **kw):
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); spec["style"].update(legend=False, slice_label=False)
    lk.apply_look(spec, "pastel_poster"); lk.set_look(spec, **kw)
    return spec, f


def test_colours_are_paler_than_their_own_and_paleness_sets_how_much(studio):
    ds = studio.ds
    spec, _ = poster(ds); lk.set_look(spec, fit_background=False)  # (the palette alone)
    for k in ds.classes:
        own = np.array(lk.look_appearance(spec, ds, dict(lk.style35(spec), palette="own"), k)[0])
        col = np.array(lk.look_appearance(spec, ds, lk.style35(spec), k)[0])
        assert np.allclose(col, own + (1 - own) * 0.3) and col.min() >= own.min()
        paler = np.array(lk.look_appearance(spec, ds, dict(lk.style35(spec), paleness=0.8), k)[0])
        assert np.all(paler >= col - 1e-9) and np.allclose(paler, own + (1 - own) * 0.8)


def test_far_pixels_are_closer_to_the_paper_than_near_ones(studio):
    ds, ren = studio.ds, studio.ren; km = _ids(ds)["membrane"]
    spec, f = poster(ds, outline="off")
    paper = np.array(hex2rgb(lk.BG_COLOURS["paper"])) * 255
    faded = ren.draw(f, spec, SIZE).astype(float)
    m = pixels_of(ren, SIZE, km); _, zb, _ = ren._id_pass(SIZE); z = np.asarray(zb)[m]
    flat = ren.draw(f, copy.deepcopy(lk.set_look(copy.deepcopy(spec), depth_fade="off")), SIZE).astype(float)
    ratio = np.abs(faded[m] - paper).sum(1) / np.maximum(np.abs(flat[m] - paper).sum(1), 1.0)  # how much is left
    near, far = z <= np.quantile(z, 0.25), z >= np.quantile(z, 0.75)
    assert np.median(ratio[far]) < np.median(ratio[near]) - 0.05, (np.median(ratio[far]), np.median(ratio[near]))


def test_a_paper_colour_of_your_own(studio):
    ds, ren = studio.ds, studio.ren
    spec, f = poster(ds, paper_colour="#e8f0e0")
    assert spec["style"]["bg"] == "#e8f0e0"
    img = ren.draw(f, spec, SIZE)
    assert np.abs(img[2, 2].astype(int) - np.array([0xe8, 0xf0, 0xe0])).max() <= 2
    lk.apply_look(spec, "soft"); assert spec["style"]["bg"] == "#ffffff"
    lk.apply_look(spec, "pastel_poster"); assert spec["style"]["bg"] == "#e8f0e0"  # remembered for the next paper look
    lk.set_look(spec, background="paper", paper_colour=None); assert spec["style"]["bg"] == lk.BG_COLOURS["paper"]


def test_the_inspector_offers_paleness_paper_colour_and_fade_into_the_paper(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    win.look_secs["depth"][0].set_open(True, remember=False)
    page = win.inspector.pages["look"]["page"]; L35 = win.look35; rows = L35.shading
    L35.choose("soft"); pump(app)
    assert not rows.paleness.isVisibleTo(page) and not rows.paper.isVisibleTo(page)
    assert L35.depth_form.labelForField(L35.fade).text() == "Depth fade"
    L35.choose("pastel_poster"); pump(app)
    assert rows.paleness.isVisibleTo(page) and rows.paper.isVisibleTo(page)
    assert rows.paleness.s.value() == 30 and rows.paper.width() == 32
    assert L35.depth_form.labelForField(L35.fade).text() == "Fade into the paper"
    rows.paleness.s.setValue(60); pump(app)
    assert lk.style35(win.spec)["paleness"] == 0.6 and lk.style35(win.spec)["preset"] == "custom"
    rows.set_paper("#eeeeee"); pump(app)
    assert win.spec["style"]["bg"] == "#eeeeee" and lk.style35(win.spec)["paper_colour"] == "#eeeeee"
    assert L35.ocol.findData("paper") >= 0 and L35.ocol.findData("black") >= 0 and L35.ocol.findData("shade") >= 0
    assert page.minimumSizeHint().width() <= 360
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
