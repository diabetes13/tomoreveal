"""PLAN-looks Phase 3: the Cel shading look (light in flat steps, shadows in two steps, light from the upper left that
turns with the camera, dark outlines)."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk, shading as sh
from tomoreveal import storyboard as sb
from tomoreveal.volumes import Dataset
from test_shading import SIZE, pixels_of
from test_surface_styles import _frame, _ids

CEL = dict(shading="bands", bands=3, band_edge=0.03, band_dark=0.55, highlight="none", palette="own", richer=True,
           outline="medium", outline_colour="shade", outline_outer=1.6, shadow="light", shadow_steps=2, background="white",
           depth_fade="off", glass=False, lighting=True, light_from="upper_left")


def test_cel_shading_is_a_look_made_only_of_settings():
    assert ("Cel shading", "cel") in lk.LOOKS
    assert lk.LOOK_NOTES["cel"].startswith("Like an animated film")
    from tomoreveal.gui_presets import TILE_LINES
    assert TILE_LINES["cel"] == "Light in flat steps, dark outlines"
    L = lk.style35(lk.apply_look({}, "cel"))
    assert {k: L[k] for k in CEL} == CEL
    assert lk.STYLE35_DEFAULTS["shadow_steps"] == 0 and lk.STYLE35_DEFAULTS["light_from"] == "front"  # (today's look)
    assert sh.shader_code(L) is not None
    from tomoreveal.frame_passes import PART_LOOK
    assert ("Cel shading", "cel") in PART_LOOK["style"]  # a part may have it as its own look


def test_shadows_in_steps():
    rng = np.random.default_rng(1); f = rng.uniform(0.6, 1.0, 1000).astype(np.float32)
    assert sh.stepped_shadow(f, 0.6, 0) is f  # 0: smooth, as before
    s = sh.stepped_shadow(f, 0.6, 2)
    assert np.allclose(np.unique(s), [0.6, 1.0])
    assert (s[f > 0.81] == 1.0).all() and (s[f < 0.79] == np.float32(0.6)).all()
    assert sh.stepped_shadow(f, 0.6, 2) is s  # the same array again: nothing sent to the card again
    assert len(np.unique(sh.stepped_shadow(f, 0.6, 3))) == 3


def light_on(ren, img, spec, ds, key):
    m = pixels_of(ren, SIZE, key)
    col, _ = lk.look_appearance(spec, ds, lk.style35(spec), key)
    return img.astype(float)[m].sum(1) / (np.sum(col) * 255.0)


def near(r, levels, tol=0.025):
    return np.min(np.abs(r[:, None] - np.asarray(levels)[None, :]), axis=1) < tol


def test_the_cel_look_draws_its_steps_and_shadows_in_steps(studio):
    ds, ren = studio.ds, studio.ren; kv = _ids(ds)["vesicles"]
    spec = tr.default_spec(ds); f = dict(_frame(spec, ds), slice=0.0); spec["style"].update(legend=False, slice_label=False)
    lk.apply_look(spec, "cel")
    steps = np.array([0.55, 0.775, 1.0])
    plain = copy.deepcopy(spec); lk.set_look(plain, outline="off", shadow="none")
    r = light_on(ren, ren.draw(f, plain, SIZE), plain, ds, kv)
    assert near(r, steps).mean() > 0.9, near(r, steps).mean()
    assert sum((np.abs(r - x) < 0.025).mean() > 0.05 for x in steps) >= 2
    shaded = copy.deepcopy(spec); lk.set_look(shaded, outline="off")
    r = light_on(ren, ren.draw(f, shaded, SIZE), shaded, ds, kv)
    both = np.concatenate([steps, steps * lk.SHADOW_DARKEST["light"]])
    assert near(r, both, 0.02).mean() > 0.9, near(r, both, 0.02).mean()
    whole = ren.draw(f, spec, SIZE)  # the look as it is: outlines too
    assert whole.shape == (SIZE[1], SIZE[0], 3) and np.abs(whole.astype(int) - ren.draw(f, plain, SIZE).astype(int)).max() > 50


def test_a_part_in_cel_shading_blends_with_the_parts_around_it(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); spec["style"].update(legend=False, slice_label=False)
    a = sb.new_part("overview", motion="none", seconds=1); b = sb.new_part("overview", motion="none", seconds=1)
    b["look"] = {"style": "cel"}; spec["shots"] = [a, b]
    plan = sb.build_plan(spec, ds); fr = plan.frames
    first = fr[sb.main_range(plan, a["id"])[0] + 5]
    blend = [x for x in fr if x.get("lkfrom") is not None]
    assert blend and blend[0]["lkfrom"] == {} and blend[-1]["lk"] == {"style": "cel"}
    soft = ren.draw(dict(first, lk={}), spec, (320, 180)).astype(int)
    cel = ren.draw(dict(first, lk={"style": "cel"}), spec, (320, 180)).astype(int)
    assert np.abs(soft - cel).mean() > 2.0
    mid = blend[len(blend) // 2]; q = mid["lkq"]
    m = ren.draw(dict(mid, pose=first["pose"]), spec, (320, 180)).astype(int)
    assert np.abs(m - (soft * (1 - q) + cel * q)).mean() < 2.0


@pytest.fixture(scope="module")
def ball(needs_3d):
    n = 80; z, y, x = np.mgrid[0:n, 0:n, 0:n].astype(np.float32)
    lab = (np.sqrt((x - 40) ** 2 + (y - 40) ** 2 + (z - 40) ** 2) < 26).astype(np.int16)
    ds = Dataset()
    ds.set_segmentation([dict(kind="labels", key="labels:ball", title="ball", arr=lab,
                              classes={1: {"name": "ball", "color": "#3080c0"}})], vox=10.0)
    ds.build_meshes(log=lambda *a: None)
    import pyvista as pv  # an exact sphere for its surface: the test is about the light, not about a voxel ball's facets
    ds.meshes[next(iter(ds.meshes))] = pv.Sphere(radius=26, center=(40, 40, 40), theta_resolution=300,
                                                 phi_resolution=300).compute_normals()
    from tomoreveal.render import Renderer
    ren = Renderer(ds, headless=True)
    yield ds, ren
    ren.close()


def steps_of(ds, ren, az):
    """The step (0, 1, 2) of each pixel of the ball, -1 off it, seen from azimuth `az`."""
    spec = tr.default_spec(ds); lk.apply_look(spec, "cel")
    lk.set_look(spec, outline="off", shadow="none", band_edge=0.0)
    spec["style"].update(legend=False, slice_label=False, scale_bar=False); spec["view"].update(tilt=60, az=az)
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=0.2)]
    f = dict(tr.build_timeline(spec, ds)[0][0], slice=0.0)
    img = ren.draw(f, spec, SIZE, aa=False)
    key = next(iter(ds.meshes))
    r = light_on(ren, img, spec, ds, key); m = pixels_of(ren, SIZE, key)
    out = np.full(m.shape, -1); out[m] = np.argmin(np.abs(r[:, None] - np.array([0.55, 0.775, 1.0])[None, :]), axis=1)
    return out


def test_the_steps_keep_their_place_on_the_screen_while_the_camera_turns(ball):
    from scipy.ndimage import distance_transform_edt
    ds, ren = ball
    a, b = steps_of(ds, ren, 0.0), steps_of(ds, ren, 90.0)  # (a quarter turn: the box round the ball is framed alike)

    from scipy.ndimage import binary_erosion

    def edges(s):  # step boundaries 3 px or more inside the ball (where they meet its rim, they run along it)
        inner = binary_erosion(s >= 0, iterations=3)
        e = (s != np.roll(s, 1, 0)) | (s != np.roll(s, 1, 1))
        return e & inner
    ea, eb = edges(a), edges(b)
    assert ea.sum() > 100 and eb.sum() > 100  # (step boundaries are there to compare)
    d = distance_transform_edt(~eb)[ea]
    assert np.percentile(d, 99) <= 2.0, np.percentile(d, 99)
    # lit from the upper left of the screen: the brightest step lies up and to the left of the ball's middle
    ys, xs = np.nonzero(a >= 0); ty, tx = np.nonzero(a == 2)
    assert tx.mean() < xs.mean() - 5 and ty.mean() < ys.mean() - 5


def test_the_inspector_offers_the_steps(window):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    rows = win.look35.shading; page = win.inspector.pages["look"]["page"]
    for key in ("depth", "shadows"):
        win.look_secs[key][0].set_open(True, remember=False)
    win.look35.choose("cel"); pump(app)
    for w in (rows.kind, rows.steps, rows.softness, rows.darkest, rows.light_from):
        assert page.isAncestorOf(w) and w.isVisibleTo(page), w
    assert win.look35.shadow_steps.isChecked()
    assert rows.steps.value() == 3 and rows.softness.s.value() == 3 and rows.darkest.s.value() == 55
    rows.steps.setValue(2); pump(app)
    assert lk.style35(win.spec)["bands"] == 2 and lk.style35(win.spec)["preset"] == "custom"
    rows.darkest.s.setValue(70); pump(app)
    assert lk.style35(win.spec)["band_dark"] == pytest.approx(0.70)
    win.look35.choose("soft"); pump(app)
    assert not rows.steps.isVisibleTo(page) and rows.kind.currentData() == "smooth"
    assert not win.look35.shadow_steps.isChecked()
    assert page.minimumSizeHint().width() <= 360
    assert not errs, errs


from test_tidy_panels import window  # noqa: E402,F401 (fixture)
