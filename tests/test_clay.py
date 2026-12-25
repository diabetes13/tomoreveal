"""PLAN-looks Phase 5: Clay with colour (everything matte grey clay, the structures you choose in colour; what a
close-up is about comes into colour over its ramp; a part may choose its own)."""
import colorsys

import numpy as np

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from tomoreveal.common import hex2rgb
from test_shading import SIZE, pixels_of
from test_surface_styles import _frame, _ids

CLAY = dict(palette="clay", clay_colour="#c9c5be", in_colour=["focus", "auto"], shading="smooth", material="ceramic", shadow="strong",
            reach="long", outline="off", background="clay", floor=True, depth_fade="light", glass=False, lighting=True,
            pastel=False, richer=True)


def test_clay_with_colour_is_a_look_made_only_of_settings():
    assert ("Clay with colour", "clay") in lk.LOOKS
    assert lk.LOOK_NOTES["clay"].startswith("Everything in matte grey clay")
    from tomoreveal.gui_presets import TILE_LINES
    assert TILE_LINES["clay"] == "Grey clay, your pick in colour"
    L = lk.style35(lk.apply_look({}, "clay"))
    assert {k: L[k] for k in CLAY} == CLAY
    assert lk.STYLE35_DEFAULTS["in_colour"] is None and lk.STYLE35_DEFAULTS["palette"] == "own"  # (old projects: as before)
    assert ("Clay with colour", "clay") in sb.PART_LOOK["style"]
    assert [d for _, d in sb.PART_LOOK["in_colour"]] == [None, "focus", "ticked", "both"]


def clay_spec(ds, ticked=()):
    spec = tr.default_spec(ds); spec["style"].update(legend=False, slice_label=False)
    lk.apply_look(spec, "clay"); lk.set_look(spec, in_colour=[ds.key_of(k) for k in ticked] + ["focus"])
    return spec


def saturation(px):
    return np.array([colorsys.rgb_to_hsv(*(p / 255.0))[1] for p in px])


def test_a_ticked_structure_keeps_its_colour_and_the_rest_are_clay(studio):
    ds, ren = studio.ds, studio.ren; ids = _ids(ds); kv, km = ids["vesicles"], ids["membrane"]
    spec = clay_spec(ds, [kv]); L = lk.style35(spec)
    own = hex2rgb(spec["classes"][ds.key_of(kv)].get("color", ds.classes[kv]["color"]))
    assert np.allclose(lk.look_appearance(spec, ds, L, kv)[0], lk.richer(own))  # full colour (richer on a light background)
    assert np.allclose(lk.look_appearance(spec, ds, L, km)[0], hex2rgb(lk.CLAY))
    f = dict(_frame(spec, ds), slice=0.0)
    img = ren.draw(f, spec, SIZE)
    v, m = img[pixels_of(ren, SIZE, kv)], img[pixels_of(ren, SIZE, km)]
    assert np.median(saturation(v)) > 0.4 and np.median(saturation(m)) < 0.12


def test_what_a_close_up_is_about_comes_into_colour_over_its_ramp(studio):
    ds = studio.ds; km = _ids(ds)["membrane"]
    spec = clay_spec(ds)
    part = sb.new_part("focus", target={"items": [{"structure": ds.key_of(km), "component": None}]}, seconds=2)
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1), part]
    frames = sb.build_plan(spec, ds).frames
    L = lk.style35(spec); grey, own = np.array(hex2rgb(lk.CLAY)), np.array(lk.richer(hex2rgb(ds.classes[km]["color"])))
    cols = np.array([lk.appearance(spec, ds, L, f, km)[0] for f in frames])
    top = int(np.argmax([f["e"] for f in frames]))  # (the close-up fully in; it ramps out again at its end)
    assert np.allclose(cols[0], grey) and np.allclose(cols[top], own, atol=1e-3) and np.allclose(cols[-1], grey)
    assert np.abs(np.diff(cols, axis=0)).max() < 0.25 * np.abs(own - grey).max()  # never in one frame
    assert sum(0.1 < np.abs(c - grey).max() / np.abs(own - grey).max() < 0.9 for c in cols) >= 3  # through the ramp
    lk.set_look(spec, in_colour=[])  # "focus" not chosen: it stays clay
    assert all(np.allclose(lk.appearance(spec, ds, lk.style35(spec), f, km)[0], grey) for f in frames)


def test_a_part_chooses_what_is_in_colour_in_it_only_and_blends_at_the_change(studio):
    ds = studio.ds; kv = _ids(ds)["vesicles"]; key = ds.key_of(kv)
    spec = clay_spec(ds, [kv])
    a = sb.new_part("overview", motion="none", seconds=1); b = sb.new_part("overview", motion="none", seconds=1)
    b["look"] = {"in_colour": "focus"}; spec["shots"] = [a, b]
    assert lk.part_style35(spec, sb.part_look(a))["in_colour"] == [key, "focus"]
    assert lk.part_style35(spec, sb.part_look(b))["in_colour"] == ["focus"]
    assert lk.part_style35(spec, {"in_colour": "ticked"})["in_colour"] == [key]
    assert lk.part_style35(spec, {"in_colour": "both"})["in_colour"] == [key, "focus"]
    assert lk.part_style35(spec, {"style": "clay"})["in_colour"] == [key, "focus", "auto"]  # a part's whole look keeps the ticks
    L = lk.part_style35(spec, sb.part_look(b))
    assert np.allclose(lk.look_appearance(spec, ds, L, kv)[0], hex2rgb(lk.CLAY))  # the vesicles are clay in that part only
    frames = sb.build_plan(spec, ds).frames
    blend = [f for f in frames if f.get("lkfrom") is not None]
    assert blend and blend[-1]["lk"] == {"in_colour": "focus"} and all(0 < f["lkq"] < 1 for f in blend)


def test_the_inspector_offers_colours_and_what_stays_in_colour(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    win.look_secs["depth"][0].set_open(True, remember=False)
    page = win.inspector.pages["look"]["page"]; rows = win.look35.shading
    win.look35.choose("soft"); pump(app)
    assert rows.palette.currentData() == "own" and not rows.keep.isVisibleTo(page)
    win.look35.choose("clay"); pump(app)
    assert rows.palette.currentData() == "clay" and rows.keep.isVisibleTo(page)
    acts = {a.data(): a for a in rows.keep.menu().actions() if a.isCheckable()}
    key = win.info["structures"][0]["key"]
    assert acts["focus"].isChecked() and not acts[key].isChecked()
    acts[key].trigger(); pump(app)
    assert key in lk.style35(win.spec)["in_colour"] and "focus" in lk.style35(win.spec)["in_colour"]
    acts["focus"].trigger(); pump(app)
    assert lk.style35(win.spec)["in_colour"] == [key, "auto"]  # ("auto" waits while one is ticked)
    assert "1" in rows.keep.text()  # the button says how many are kept in colour
    rows.palette.setCurrentIndex(rows.palette.findData("pastel")); rows.palette.activated.emit(rows.palette.currentIndex()); pump(app)
    assert lk.style35(win.spec)["palette"] == "pastel" and not rows.keep.isVisibleTo(page)
    from tomoreveal.gui_movie import PartsPanel
    assert ("In colour here", "in_colour") in PartsPanel.EFFECT_ROWS
    assert page.minimumSizeHint().width() <= 360
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)


def test_the_legend_shows_the_colour_of_what_is_in_focus(studio):
    """2026-12-25: a close-up brought a structure into colour, and its row in the legend stayed grey."""
    ds = studio.ds; spec = tr.default_spec(ds); lk.apply_look(spec, "clay"); lk.set_look(spec, in_colour=["focus"])
    k = next(k for k, c in ds.classes.items() if not c["background"]); key = ds.classes[k]["key"]; L35 = lk.style35(spec)
    p = sb.focus_shot({"items": [{"structure": key, "component": 1}]}, "x", motion="none", seconds=2); spec["shots"] = [p]
    f = max(sb.build_plan(spec, ds).frames, key=lambda x: x["e"]); clay = lk.look_appearance(spec, ds, L35, k)[0]; own = lk.look_appearance(spec, ds, L35, k, unclay=True)[0]
    assert f["e"] == 1.0 and max(abs(a - b) for a, b in zip(clay, own)) > 0.1
    assert lk.legend_colour(spec, ds, L35, f, k) == own and lk.legend_colour(spec, ds, L35, dict(f, e=0.0), k) == clay
    other = next(q for q, c in ds.classes.items() if q != k and not c["background"])
    assert lk.legend_colour(spec, ds, L35, f, other) == lk.look_appearance(spec, ds, L35, other)[0]
    studio.ren.draw(f, spec, (320, 180)); assert studio.ren._legend_col[k] == own
