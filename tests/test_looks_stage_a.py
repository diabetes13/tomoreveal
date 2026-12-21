"""PLAN-looks Phase 11 for stage A: everywhere the five new looks appear (gallery order and headings, parts with their
own look, saved looks, see-through and layer movies, Keep the background)."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import encode, look as lk, storyboard as sb
from tomoreveal.gui_presets import TILE_NAMES, apply_preset, preset_of
from test_export import decode_frame, short_spec
from test_surface_styles import _frame

NEW = ["cel", "cartoon", "clay", "pastel_poster", "shiny"]
ORDER = ["soft", "dark", "ceramic", "ceramic_glass", "glass", "clay", "shiny", "warmcool", "wax",  # (+ stage C)
         "illustration", "cel", "cartoon", "pastel_poster", "painted", "tomogram", "classic"]


def test_the_gallery_order_and_short_tile_names():
    assert [k for _, k in lk.LOOKS] == ORDER
    assert [k for _, ks in lk.LOOK_GROUPS for k in ks] == ORDER
    assert [g for g, _ in lk.LOOK_GROUPS] == ["Lit", "Drawn", "Classic"]
    for name, key in lk.LOOKS:
        assert 1 <= len(TILE_NAMES.get(key, name).split()) <= 3, key


def test_the_gallery_shows_each_group_under_its_heading(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    pr = win.presets; g = pr.grid

    def row(w):
        return g.getItemPosition(g.indexOf(w))[0]
    heads = [row(pr.heads[n]) for n, _ in lk.LOOK_GROUPS]
    assert heads == sorted(heads)
    for (name, keys), h, nxt in zip(lk.LOOK_GROUPS, heads, heads[1:] + [10 ** 6]):
        assert all(h < row(pr.cards[("look", k)]) < nxt for k in keys), name
    assert not errs, errs


@pytest.mark.parametrize("name", NEW)
def test_a_part_with_a_new_look_blends_in_from_the_one_before(studio, name):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); spec["style"].update(legend=False, slice_label=False); lk.apply_look(spec, "soft")
    a = sb.new_part("overview", motion="none", seconds=1); b = sb.new_part("overview", motion="none", seconds=1)
    b["look"] = {"style": name}; spec["shots"] = [a, b]
    frames = sb.build_plan(spec, ds).frames
    blend = [f for f in frames if f.get("lkfrom") is not None]
    assert blend and all(0 < f["lkq"] < 1 for f in blend)
    mid = blend[len(blend) // 2]; lq = mid["lkq"]
    one = ren.draw(dict(mid, lkfrom=None, lkq=None), spec, (160, 90)).astype(float)  # the new look alone
    old = ren.draw(dict(mid, lk=mid["lkfrom"], lkfrom=None, lkq=None), spec, (160, 90)).astype(float)
    both = ren.draw(mid, spec, (160, 90)).astype(float)
    assert np.abs(both - (old * (1 - lq) + one * lq)).mean() < 3  # two whole pictures blended: no flicker in between


def test_saved_looks_keep_the_new_settings_and_old_ones_open_as_before():
    spec = {"classes": {}, "style": {}}
    lk.apply_look(spec, "pastel_poster"); lk.set_look(spec, paleness=0.6, paper_colour="#eeeeee")
    p = preset_of(spec)
    other = {"classes": {}, "style": {}}; apply_preset(other, copy.deepcopy(p))
    L = lk.style35(other)
    assert L["paleness"] == 0.6 and L["paper_colour"] == "#eeeeee" and other["style"]["bg"] == "#eeeeee"
    old = {"look": {"style35": {"preset": "soft", **lk.LOOK_PRESETS["soft"]}}, "bg": "#ffffff"}  # saved before these looks
    sp = {"classes": {}, "style": {}}; apply_preset(sp, old)
    L = lk.style35(sp)
    for k in ("shading", "palette", "paleness", "paper_colour", "matcap", "in_colour", "shadow_steps", "light_from"):
        assert L[k] == lk.STYLE35_DEFAULTS[k], k


@pytest.mark.parametrize("name", NEW)
def test_see_through_and_layer_pictures_work_with_every_new_look(studio, name):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); spec["style"].update(slice_label=False)
    lk.apply_look(spec, name)
    rgba = ren.draw(f, spec, (160, 90), transparent=True)
    assert rgba.shape[2] == 4 and rgba[1, 80, 3] == 0 and (rgba[..., 3] == 255).sum() > 200
    if lk.style35(spec).get("floor"):  # the floor shadow is not in a see-through picture
        assert not ren.floor_actor.GetVisibility()
    lay = ren.draw_layers(f, spec, (160, 90), transparent=True)
    assert set(lay) >= {"base", "labels"} and lay["base"].shape[2] == 4 and lay["base"][1, 80, 3] == 0


def test_keep_the_background_keeps_the_paper_in_a_see_through_movie(studio, tmp_path):
    spec = short_spec(studio.ds, formats=["mov-transparent"])
    lk.apply_look(spec, "pastel_poster"); spec["style"].update(legend=False, slice_label=False)
    out = str(tmp_path / "m.mp4")
    tr.render_movie(studio.ren, spec, out, poster=False)
    path = encode.output_paths(out, ["mov-transparent"])["mov-transparent"]
    assert decode_frame(path, 2, 320, 180)[2, 160, 3] == 0  # left out
    spec["output"]["keep_background"] = True; out2 = str(tmp_path / "k.mp4")
    tr.render_movie(studio.ren, spec, out2, poster=False)
    t = decode_frame(encode.output_paths(out2, ["mov-transparent"])["mov-transparent"], 2, 320, 180)
    assert t[2, 160, 3] >= 250 and np.abs(t[2, 160, :3].astype(int) - np.array([0xf6, 0xef, 0xdf])).max() <= 6


def test_the_make_movie_page_offers_keep_the_background_with_a_see_through_movie(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_MAKE); pump(app)
    ex = win.export
    win.spec["output"]["formats"] = ["mp4"]; ex.sync(); pump(app)
    assert not ex.form.isRowVisible(ex.keep_bg)
    win.spec["output"]["formats"] = ["mp4", "mov-transparent"]; ex.sync(); pump(app)
    assert ex.form.isRowVisible(ex.keep_bg)
    ex.keep_bg.setChecked(True); pump(app)
    assert win.spec["output"]["keep_background"] is True
    win.spec["output"]["formats"] = ["mp4"]; win.spec["output"].pop("keep_background"); ex.sync()
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
