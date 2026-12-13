"""2026-12-13: the Look step's Brightness and Colour strength of the structures (style35 brightness / colour_strength)."""
import colorsys

import pytest

import tomoreveal as tr
from tomoreveal import look as lk, project as pj


def test_tuned_leaves_colours_alone_at_100_percent():
    c = (0.8, 0.3, 0.2)
    assert lk.tuned(c) is c and lk.tuned(c, 1.0, 1.0) is c


def test_brightness_and_strength_move_lightness_and_saturation():
    c = (0.8, 0.3, 0.2); h, l, s = colorsys.rgb_to_hls(*c)
    dark, light = lk.tuned(c, 0.5), lk.tuned(c, 1.5)
    assert colorsys.rgb_to_hls(*dark)[1] == pytest.approx(l * 0.5) and colorsys.rgb_to_hls(*light)[1] == pytest.approx(l + (1 - l) * 0.5)
    assert colorsys.rgb_to_hls(*lk.tuned(c, 1.0, 0.0))[2] == pytest.approx(0.0)  # grey
    assert colorsys.rgb_to_hls(*lk.tuned((0.6, 0.4, 0.4), 1.0, 2.0))[2] > colorsys.rgb_to_hls(0.6, 0.4, 0.4)[2]
    assert all(0.0 <= v <= 1.0 for v in lk.tuned(c, 99, 99)) and lk.tuned(c, "x") is c


def test_structures_are_drawn_with_it(studio):
    ds = studio.ds; spec = tr.default_spec(ds); k = next(iter(ds.meshes))
    before, _ = lk.look_appearance(spec, ds, lk.style35(spec), k)
    lk.set_look(spec, brightness=0.6)
    after, _ = lk.look_appearance(spec, ds, lk.style35(spec), k)
    assert sum(after) < sum(before)
    assert "colour_tuning" in pj.requires_of(spec)
    lk.set_look(spec, brightness=1.0)
    assert "colour_tuning" not in pj.requires_of(spec)


QtCore = pytest.importorskip("PySide6.QtCore")
from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def test_look_step_sliders(window):
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    lc = win.look35
    assert lc.bright.s.value() == 100 and lc.strength.s.value() == 100
    lc.bright.s.setValue(130); lc.strength.s.setValue(50); pump(app)
    L = lk.style35(win.spec)
    assert L["brightness"] == pytest.approx(1.3) and L["colour_strength"] == pytest.approx(0.5)
    assert win.inspector.pages["look"]["page"].minimumSizeHint().width() <= 360
    assert not errs, errs
