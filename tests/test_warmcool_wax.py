"""PLAN-looks stage C (cut by the user on 2026-12-21 to two looks): Warm–cool (9.2) and Wax (9.5)."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk, shading as sh
from test_shading import SIZE, pixels_of
from test_surface_styles import _frame

WARMCOOL = dict(shading="warmcool", palette="own", outline="thin", outline_colour="shade", shadow="light",
                background="white", depth_fade="light", lighting=True, light_from="upper_left")
WAX = dict(shading="wrap", outline="off", shadow="light", background="darkgrey", depth_fade="light", lighting=True,
           richer=True, light_from="upper_left")


@pytest.mark.parametrize("name, values, line, note", [
    ("warmcool", WARMCOOL, "Warm towards the light, cool away", "Like a technical illustration"),
    ("wax", WAX, "Translucent, light glows through", "Soft and translucent like wax")])
def test_the_two_looks_are_made_of_settings(name, values, line, note):
    assert name in dict((d, t) for t, d in lk.LOOKS)
    assert name in dict(lk.LOOK_GROUPS)["Lit"]
    assert lk.LOOK_NOTES[name].startswith(note)
    from tomoreveal.gui_presets import TILE_LINES
    assert TILE_LINES[name] == line
    L = lk.style35(lk.apply_look({}, name))
    assert {k: L[k] for k in values} == values
    from tomoreveal.frame_passes import PART_LOOK
    assert name in [d for _, d in PART_LOOK["style"]]
    if name == "wax":
        assert L["glow"] > 0
    assert lk.STYLE35_DEFAULTS["glow"] == 0.0  # (every other look as before)


def sphere_picture(L35, own=(0.5, 0.5, 0.5)):
    """A smooth sphere seen straight on with a parallel camera, drawn with the look's light (as in test_shading)."""
    import pyvista as pv
    pl = pv.Plotter(off_screen=True, window_size=(200, 200))
    act = pl.add_mesh(pv.Sphere(radius=1.0, theta_resolution=240, phi_resolution=240), color=own, smooth_shading=True)
    act.GetProperty().SetAmbient(0.25); act.GetProperty().SetDiffuse(0.8)
    pl.set_background("black"); pl.enable_parallel_projection()
    pl.camera_position = [(0, 0, 10), (0, 0, 0), (0, 1, 0)]; pl.camera.parallel_scale = 1.25
    sh.apply([act], dict(lk.STYLE35_DEFAULTS, **L35))
    img = pl.screenshot(None).astype(float)[..., :3]; pl.close()
    H, W = img.shape[:2]; yy, xx = np.mgrid[0:H, 0:W]
    x = (xx + 0.5 - W / 2) / (W / 2) * 1.25; y = -(yy + 0.5 - H / 2) / (H / 2) * 1.25
    inside = x ** 2 + y ** 2 < 0.85 ** 2
    n = np.stack([x[inside], y[inside], np.sqrt(1 - x[inside] ** 2 - y[inside] ** 2)], 1)
    return img[inside], n


def test_warm_towards_the_light_cool_away_and_never_dark(studio):
    studio.ren  # (the session's renderer chose how to draw: the same here)
    L35 = dict(shading="warmcool", light_from="upper_left")
    px, n = sphere_picture(L35)
    L = sh.light_dir(dict(lk.STYLE35_DEFAULTS, **L35))
    facing = n @ L
    lo, hi = np.percentile(facing, [15, 85])  # (on the visible side of the sphere nothing faces far away from it)
    lit, away = px[facing >= hi], px[facing <= lo]
    assert len(lit) > 50 and len(away) > 50
    yellow = lambda p: (p[:, 0] + p[:, 1]) / 2 - p[:, 2]  # noqa: E731 (yellower: more red and green than blue)
    assert yellow(lit).mean() > yellow(away).mean() + 20, (yellow(lit).mean(), yellow(away).mean())
    assert (away[:, 2] - away[:, 0]).mean() > 15  # the far side is bluer than it is red
    assert (px.sum(1) >= 0.35 * 0.5 * 3 * 255).all(), px.sum(1).min()  # never darker than 35 % of its colour
    # the shader draws exactly the formula (sh.warmcool_colour), as for the shiny materials
    want = sh.warmcool_colour(np.full((len(n), 3), 0.5), n, L) * 255
    err = np.abs(px - want).max(1)
    assert np.percentile(err, 99) <= 4 and err.max() <= 12, (np.percentile(err, 99), err.max())


def test_wax_light_wraps_round_and_never_goes_black(studio):
    studio.ren
    L35 = dict(shading="wrap", light_from="upper_left")
    px, n = sphere_picture(L35)
    L = sh.light_dir(dict(lk.STYLE35_DEFAULTS, **L35))
    want = sh.wrap_colour(np.full((len(n), 3), 0.5), n, L) * 255
    err = np.abs(px - want).max(1)
    assert np.percentile(err, 99) <= 4 and err.max() <= 12, (np.percentile(err, 99), err.max())
    facing = n @ L
    side = px[np.abs(facing) < 0.1].mean(); lit = px[facing > 0.8].mean()
    assert side > 0.45 * lit, (side, lit)  # the light reaches round the side (plain light: about a third)


def test_the_id_picture_is_the_same_in_the_new_looks(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0)
    lk.apply_look(spec, "soft"); lk.set_look(spec, outline="off", shadow="none", depth_fade="off")
    ren.draw(f, spec, SIZE); ref = ren._id_pass(SIZE)[0].copy()
    for name in ("warmcool", "wax"):
        sp = copy.deepcopy(spec); lk.apply_look(sp, name); lk.set_look(sp, outline="off", shadow="none", depth_fade="off")
        ren.draw(f, sp, SIZE)
        assert np.array_equal(ren._id_pass(SIZE)[0], ref), name


# ---------------------------------------------------------------------------------------------------------------
# Wax: light glows through thin parts (thickness behind each point, baked like the soft shadows)
# ---------------------------------------------------------------------------------------------------------------
@pytest.fixture
def plate_and_ball(tmp_path):
    """A thin plate (label 1, 3 voxels thick) and a thick ball (label 2, radius 14) in the same colour."""
    from tomoreveal.volumes import write_mrc
    lab = np.zeros((48, 64, 96), np.uint8)
    lab[22:25, 12:52, 8:44] = 1
    zz, yy, xx = np.mgrid[0:48, 0:64, 0:96]
    lab[(zz - 24) ** 2 + (yy - 32) ** 2 + (xx - 70) ** 2 <= 14 ** 2] = 2
    tomo = np.random.default_rng(0).normal(0, 1, lab.shape).astype(np.float32)
    write_mrc(str(tmp_path / "t.mrc"), tomo, 10.0); write_mrc(str(tmp_path / "l.mrc"), lab, 10.0)
    with open(tmp_path / "l.json", "w", encoding="utf-8") as fh:
        json.dump({"1": {"name": "plate", "color": "#b07a50"}, "2": {"name": "ball", "color": "#b07a50"}}, fh)
    st = tr.Studio(headless=True)
    st.load([str(tmp_path / "t.mrc"), str(tmp_path / "l.mrc")], log=lambda *a: None)
    return st


def test_thickness_behind_each_point(plate_and_ball):
    st = plate_and_ball; ds = st.ds
    ids = {ds.classes[k]["name"]: k for k in ds.meshes}
    ao = lk.BakedShadows()
    tp = ao.thickness(ds.meshes[ids["plate"]], ds, ids["plate"])
    tb = ao.thickness(ds.meshes[ids["ball"]], ds, ids["ball"])
    assert np.median(tp) < 7, np.median(tp)           # 3 voxels (measured on the half-size grid)
    assert np.median(tb) > 16, np.median(tb)          # most of the ball is far thicker
    assert ao.thickness(ds.meshes[ids["plate"]], ds, ids["plate"]) is tp  # kept, not worked out again


def test_a_thin_sheet_glows_lighter_than_a_thick_blob(plate_and_ball):
    st = plate_and_ball; ds, ren = st.ds, st.ren
    ids = {ds.classes[k]["name"]: k for k in ds.meshes}
    spec = tr.default_spec(ds); spec["style"].update(legend=False, slice_label=False)
    f = dict(_frame(spec, ds), slice=0.0)
    lk.apply_look(spec, "wax"); lk.set_look(spec, depth_fade="off")

    def brightness(sp):
        img = ren.draw(f, sp, SIZE).astype(float)
        return {n: img[pixels_of(ren, SIZE, k)].sum(1).mean() for n, k in ids.items()}
    on = brightness(spec)
    off = copy.deepcopy(spec); lk.set_look(off, glow=0.0)
    without = brightness(off)
    gain = {n: on[n] / without[n] for n in on}
    assert gain["plate"] > 1.15, gain
    assert gain["ball"] < 1.06, gain
    assert on["plate"] > on["ball"], on


def test_glow_is_worked_out_by_the_windows_worker(plate_and_ball):
    """With shadows made in the window's worker (shadows_async), the glow is made there too, never on the screen draw."""
    st = plate_and_ball; ds, ren = st.ds, st.ren
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); lk.apply_look(spec, "wax")
    if hasattr(ren, "_ao"):
        del ren._ao
    ren.shadows_async = True
    try:
        ren.draw(f, spec, SIZE)
        assert ren.shadows_wanted is not None
        ren._ao.warm(*ren.shadows_wanted); ren.shadows_wanted = None
        ren.draw(f, spec, SIZE)
        assert ren.shadows_wanted is None
    finally:
        ren.shadows_async = False; ren.shadows_wanted = None


def test_methods_say_thin_parts_were_drawn_lighter(plate_and_ball):
    from tomoreveal import methods
    st = plate_and_ball; spec = tr.default_spec(st.ds); lk.apply_look(spec, "wax")
    text = " ".join(methods._look_words(spec, st.ds))
    assert "thin" in text.lower() and "lighter" in text
    lk.apply_look(spec, "warmcool")
    assert not methods._look_words(spec, st.ds)


# ---------------------------------------------------------------------------------------------------------------
# Phase 11 for stage C: everywhere looks appear (the stage A checks, for these two looks)
# ---------------------------------------------------------------------------------------------------------------
import test_looks_stage_a as stage_a  # noqa: E402

NEW_C = ["warmcool", "wax"]


@pytest.mark.parametrize("name", NEW_C)
def test_a_part_in_a_new_look_blends_in_from_the_one_before(studio, name):
    stage_a.test_a_part_with_a_new_look_blends_in_from_the_one_before(studio, name)


@pytest.mark.parametrize("name", NEW_C)
def test_see_through_and_layer_pictures_in_the_new_looks(studio, name):
    stage_a.test_see_through_and_layer_pictures_work_with_every_new_look(studio, name)


def test_saved_looks_keep_the_glow_and_older_ones_have_none():
    from tomoreveal.gui_presets import apply_preset, preset_of
    spec = {"classes": {}, "style": {}}; lk.apply_look(spec, "wax"); lk.set_look(spec, glow=1.2)
    other = {"classes": {}, "style": {}}; apply_preset(other, copy.deepcopy(preset_of(spec)))
    assert lk.style35(other)["glow"] == 1.2 and lk.style35(other)["shading"] == "wrap"
    old = {"look": {"style35": {"preset": "soft", **lk.LOOK_PRESETS["soft"]}}, "bg": "#ffffff"}
    sp = {"classes": {}, "style": {}}; apply_preset(sp, old)
    assert lk.style35(sp)["glow"] == 0.0


def test_the_inspector_offers_the_two_lights_and_the_glow(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    win.look_secs["depth"][0].set_open(True, remember=False)
    page = win.inspector.pages["look"]["page"]; rows = win.look35.shading
    win.look35.choose("soft"); pump(app)
    assert rows.kind.findData("warmcool") >= 0 and rows.kind.findData("wrap") >= 0
    assert not rows.glow.isVisibleTo(page)
    win.look35.choose("wax"); pump(app)
    assert rows.kind.currentData() == "wrap" and rows.glow.isVisibleTo(page)
    rows.glow.s.setValue(40); pump(app)
    assert lk.style35(win.spec)["glow"] == pytest.approx(0.4)
    assert lk.style35(win.spec)["preset"] == "custom"
    win.look35.choose("warmcool"); pump(app)
    assert rows.kind.currentData() == "warmcool" and not rows.glow.isVisibleTo(page)
    assert page.minimumSizeHint().width() <= 360
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
