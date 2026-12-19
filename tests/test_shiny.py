"""PLAN-looks Phase 7: Shiny (shiny materials made by TomoReveal: plastic, jelly, pearl, metal; a fixed studio
reflection that depends only on which way a surface faces the camera)."""
import copy
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk, shading as sh
from test_shading import SIZE
from test_surface_styles import _frame, _ids

SHINY = dict(shading="matcap", matcap="plastic", palette="own", richer=False, outline="off", shadow="light",
             background="darkgrey", depth_fade="light")
KINDS = ["plastic", "jelly", "pearl", "metal"]


def test_shiny_is_a_look_made_only_of_settings():
    assert ("Shiny", "shiny") in lk.LOOKS
    assert lk.LOOK_NOTES["shiny"].startswith("Shiny surfaces with a fixed studio reflection")
    from tomoreveal.gui_presets import TILE_LINES
    assert TILE_LINES["shiny"] == "Glossy, like plastic or jelly"
    L = lk.style35(lk.apply_look({}, "shiny"))
    assert {k: L[k] for k in SHINY} == SHINY
    from tomoreveal.frame_passes import PART_LOOK
    assert ("Shiny", "shiny") in PART_LOOK["style"]


@pytest.mark.parametrize("kind", KINDS)
def test_the_material_picture_is_looked_up_by_the_view_space_normal(kind):
    img = sh.make_matcap(kind, size=256)
    assert img.shape == (256, 256, 6)
    axes = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
    mul, add = sh.matcap_layers(axes, kind)
    got = sh.matcap_lookup(img, axes)
    assert np.abs(got[:, :3] - mul).max() < 0.02 and np.abs(got[:, 3:] - add).max() < 0.02
    # facing away (only seen at a silhouette) is drawn as facing the camera
    assert np.allclose(sh.matcap_layers(axes[5:], kind)[0], sh.matcap_layers(axes[4:5], kind)[0])
    own = np.array([[0.8, 0.3, 0.2]] * 6)
    assert np.allclose(sh.matcap_colour(own, axes, kind), np.clip(own * mul + add, 0, 1))
    # +x and -x differ (the light comes from the upper left), and so do +y and -y
    assert np.abs(mul[0] - mul[1]).max() > 0.05 and np.abs(mul[2] - mul[3]).max() > 0.05


def test_material_pictures_are_cached_by_version(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    a = sh.make_matcap("jelly", size=64)
    path = os.path.join(str(tmp_path), "matcaps", f"jelly-v{sh.MATCAP_VERSION}-64.npz")
    assert os.path.exists(path)
    monkeypatch.setattr(sh, "matcap_layers", lambda *a, **k: (_ for _ in ()).throw(AssertionError("made again")))
    assert np.allclose(sh.make_matcap("jelly", size=64), a)  # read from the file
    monkeypatch.undo(); monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sh, "MATCAP_VERSION", sh.MATCAP_VERSION + 1)
    sh.make_matcap("jelly", size=64)
    assert os.path.exists(os.path.join(str(tmp_path), "matcaps", f"jelly-v{sh.MATCAP_VERSION}-64.npz"))


@pytest.mark.parametrize("kind", ["plastic", "jelly", "metal"])
def test_highlights_stay_white_on_a_red_structure(studio, kind):
    import pyvista as pv
    studio.ren
    _, add = sh.matcap_layers(np.array([sh.HALF]), kind)
    assert np.ptp(add[0]) < 1e-9 and add[0, 0] > 0.3  # the highlight layer has no tint
    pl = pv.Plotter(off_screen=True, window_size=(200, 200))
    act = pl.add_mesh(pv.Sphere(radius=1.0, theta_resolution=120, phi_resolution=120), color=(0.85, 0.05, 0.05), smooth_shading=True)
    pl.set_background("black"); pl.enable_parallel_projection()
    pl.camera_position = [(0, 0, 10), (0, 0, 0), (0, 1, 0)]; pl.camera.parallel_scale = 1.25
    sh.apply([act], dict(lk.STYLE35_DEFAULTS, shading="matcap", matcap=kind))
    img = pl.screenshot(None).astype(float)[..., :3]; pl.close()
    px = img.reshape(-1, 3); top = px[np.argmax(px[:, 1])]  # the brightest green: the highlight
    assert abs(top[1] - top[2]) <= 3 and top[1] > 0.3 * 255, top


def shiny(ds, **kw):
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); spec["style"].update(legend=False, slice_label=False)
    lk.apply_look(spec, "shiny"); lk.set_look(spec, **kw)
    return spec, f


def test_jelly_shows_a_structure_behind_another(studio):
    ds, ren = studio.ds, studio.ren; kv = _ids(ds)["vesicles"]; key = ds.key_of(kv)
    spec, f = shiny(ds, matcap="jelly", shadow="none", depth_fade="off")
    assert lk.look_appearance(spec, ds, lk.style35(spec), kv)[1] == pytest.approx(lk.JELLY_OPACITY)
    plain = copy.deepcopy(spec); lk.set_look(plain, matcap="plastic")
    assert lk.look_appearance(plain, ds, lk.style35(plain), kv)[1] == pytest.approx(1.0)

    def shows(sp):  # pixels that change when the vesicles are hidden
        a = ren.draw(f, sp, SIZE).astype(int)
        hid = copy.deepcopy(sp); hid["classes"].setdefault(key, {})["show"] = False
        b = ren.draw(f, hid, SIZE).astype(int)
        return (np.abs(a - b).max(2) > 6).sum()
    assert shows(spec) > 1.05 * shows(plain), (shows(spec), shows(plain))


def test_a_structure_may_have_a_shiny_material_of_its_own(studio):
    ds, ren = studio.ds, studio.ren; kv, km = _ids(ds)["vesicles"], _ids(ds)["membrane"]
    spec, f = shiny(ds)
    spec["classes"].setdefault(ds.key_of(kv), {})["style"] = {"kind": "matcap", "matcap": "metal"}
    assert ("Shiny material", "matcap") in lk.STYLES
    L = lk.style35(spec)
    assert lk.material_look(L, lk.style_of(spec, ds.key_of(kv)))["matcap"] == "metal"
    assert lk.material_look(L, lk.style_of(spec, ds.key_of(km)))["matcap"] == "plastic"
    ren.draw(f, spec, SIZE)
    assert ren.actors[kv]._shade_code == sh.shader_code(dict(L, matcap="metal"))
    assert ren.actors[km]._shade_code == sh.shader_code(L)
    soft = copy.deepcopy(spec); lk.apply_look(soft, "soft")  # without the shiny light it is drawn as normal
    ren.draw(f, soft, SIZE)
    assert ren.actors[kv]._shade_code is None
    jelly = copy.deepcopy(spec); jelly["classes"][ds.key_of(kv)]["style"]["matcap"] = "jelly"
    assert lk.look_appearance(jelly, ds, lk.style35(jelly), kv)[1] == pytest.approx(lk.JELLY_OPACITY)
    assert lk.look_appearance(jelly, ds, lk.style35(jelly), km)[1] == pytest.approx(1.0)


def test_the_inspector_offers_the_shiny_material_without_the_word_matcap(window):
    from PySide6 import QtWidgets as QtW
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    win.look_secs["depth"][0].set_open(True, remember=False)
    page = win.inspector.pages["look"]["page"]; rows = win.look35.shading
    win.look35.choose("soft"); pump(app)
    assert rows.kind.findData("matcap") >= 0 and not rows.material.isVisibleTo(page)
    win.look35.choose("shiny"); pump(app)
    assert rows.kind.currentData() == "matcap" and rows.material.isVisibleTo(page)
    assert [rows.material.itemData(i) for i in range(rows.material.count())] == KINDS
    assert all(not rows.material.itemIcon(i).isNull() for i in range(rows.material.count()))
    rows.material.setCurrentIndex(rows.material.findData("jelly")); rows.material.activated.emit(rows.material.currentIndex())
    pump(app)
    assert lk.style35(win.spec)["matcap"] == "jelly"
    words = [rows.kind.itemText(i) for i in range(rows.kind.count())]
    for w in page.findChildren(QtW.QWidget):
        words += [w.toolTip(), getattr(w, "text", lambda: "")() if callable(getattr(w, "text", None)) else ""]
        if isinstance(w, QtW.QComboBox):
            words += [w.itemText(i) for i in range(w.count())]
    assert not any("matcap" in (t or "").lower() for t in words)
    assert page.minimumSizeHint().width() <= 360
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
