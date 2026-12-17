"""PLAN-looks Phase 4: the Cartoon look (bright flat colours in two shades, one shiny spot, bold outlines thicker round
the outside, sky-blue background) and Round off."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk, shading as sh
from test_shading import SIZE, pixels_of
from test_surface_styles import _frame, _ids

CARTOON = dict(shading="bands", bands=2, band_edge=0.0, band_dark=0.75, highlight="spot", palette="bright", outline="thick",
               outline_colour="black", outline_outer=2.2, shadow="none", depth_fade="off", background="sky", lighting=True)


def test_cartoon_is_a_look_made_only_of_settings():
    assert ("Cartoon", "cartoon") in lk.LOOKS
    assert lk.LOOK_NOTES["cartoon"].startswith("Like a children's book")
    from tomoreveal.gui_presets import TILE_LINES
    assert TILE_LINES["cartoon"] == "Bright and flat, bold outlines"
    L = lk.style35(lk.apply_look({}, "cartoon"))
    assert {k: L[k] for k in CARTOON} == CARTOON
    assert sh.shader_code(L) != sh.shader_code(dict(L, highlight="none"))  # (the shiny spot is in the look's shader code)
    from tomoreveal.frame_passes import PART_LOOK
    assert ("Cartoon", "cartoon") in PART_LOOK["style"]
    # the surface style of one structure that was called Cartoon is "Outlined" in the window (stored value unchanged)
    assert ("Outlined", "cartoon") in lk.STYLES and "Cartoon" not in [t for t, _ in lk.STYLES]


def cartoon_frame(ds):
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); spec["style"].update(legend=False, slice_label=False)
    lk.apply_look(spec, "cartoon")
    return spec, f


def test_two_shades_plus_the_shiny_spot(studio):
    ds, ren = studio.ds, studio.ren; kv = _ids(ds)["vesicles"]
    spec, f = cartoon_frame(ds); lk.set_look(spec, outline="off")
    img = ren.draw(f, spec, SIZE).astype(float); m = pixels_of(ren, SIZE, kv)
    col, _ = lk.look_appearance(spec, ds, lk.style35(spec), kv)
    assert np.allclose(col, lk.bright(lk.look_appearance(spec, ds, dict(lk.style35(spec), palette="own"), kv)[0]), atol=1e-6)
    px = img[m]; r = px.sum(1) / (np.sum(col) * 255.0)
    shade = np.min(np.abs(r[:, None] - np.array([0.75, 1.0])[None, :]), axis=1) < 0.03
    spot = px.min(1) > 0.8 * 255  # near white: the shiny spot (the colour mixed 90 % towards white)
    assert (shade | spot).mean() > 0.9, (shade | spot).mean()
    assert spot.sum() > 3 and spot.mean() < 0.15  # one spot, not a white structure
    assert all((np.abs(r - x) < 0.03).mean() > 0.05 for x in (0.75, 1.0))  # both shades are seen


def test_silhouettes_are_drawn_thicker_than_inner_lines(studio):
    ds, ren = studio.ds, studio.ren
    spec, f = cartoon_frame(ds); big = (960, 540)  # (smaller, the thick outline is under 2 px and cannot grow by whole pixels)
    thick = ren.draw(f, spec, big).astype(int)
    even = copy.deepcopy(spec); lk.set_look(even, outline_outer=1.0)
    same = ren.draw(f, even, big).astype(int)
    dark = lambda img: (img.sum(2) < 150).sum()  # noqa: E731 (outline pixels: 90 % black, over the sky about 70)
    assert dark(thick) > 1.3 * dark(same), (dark(thick), dark(same))
    # the extra width grows outwards only: thin filaments keep their colour inside the bold outline
    ren.draw(f, spec, big); fil = pixels_of(ren, big, _ids(ds)["filaments"])
    covered = lambda img: (img.sum(2)[fil] < 150).mean()  # noqa: E731
    assert covered(thick) < covered(same) + 0.05, (covered(thick), covered(same))


def test_the_inspector_offers_the_cartoon_settings_and_round_off(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    for key in ("depth", "outlines"):
        win.look_secs[key][0].set_open(True, remember=False)
    page = win.inspector.pages["look"]["page"]; L35 = win.look35; rows = L35.shading
    win.look35.choose("cartoon"); pump(app)
    for w in (L35.outer, rows.highlight, rows.round_off):
        assert page.isAncestorOf(w) and w.isVisibleTo(page), w
    assert L35.outer.s.value() == 220 and rows.highlight.currentData() == "spot"
    L35.outer.s.setValue(150); pump(app)
    assert lk.style35(win.spec)["outline_outer"] == pytest.approx(1.5) and lk.style35(win.spec)["preset"] == "custom"
    rows.highlight.setCurrentIndex(rows.highlight.findData("rim")); rows.highlight.activated.emit(rows.highlight.currentIndex())
    pump(app)
    assert lk.style35(win.spec)["highlight"] == "rim"
    keys = [c["key"] for c in win.info["structures"]]
    rows.round_off.setChecked(True); pump(app)
    assert all((win.spec["classes"].get(k) or {}).get("soften") == 3 for k in keys)
    rows.round_off.setChecked(False); pump(app)
    assert not any((win.spec["classes"].get(k) or {}).get("soften") for k in keys)
    assert page.minimumSizeHint().width() <= 360
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
