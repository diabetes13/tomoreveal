"""3.5: a whole look per part (Ceramic in the overview, see-through membranes in a close-up), smoother membrane
surfaces, soft shadows kept for the sets of structures a close-up switches between, the Presets tab before Movie,
evenly spaced frames when playback cannot keep up."""
import numpy as np

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from tomoreveal.volumes import surface
from test_part_effects import two_parts
from test_structure_settings import surfaces_made
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_a_part_can_have_a_whole_look_of_its_own(studio):
    ds, ren = studio.ds, studio.ren
    spec, a, b = two_parts(ds, second_look={"style": "ceramic_glass"})
    lk.apply_look(spec, "ceramic"); lk.set_look(spec, fit_background=False)  # (the cream exactly as the look has it)
    assert sb.part_look(b) == {"style": "ceramic_glass"} and sb.part_look({"look": {"style": "nonsense"}}) == {}
    plan = sb.build_plan(spec, ds); fr = plan.frames
    sa, sb_ = sb.main_range(plan, a["id"]), sb.main_range(plan, b["id"])
    mem = next(kk for kk, c in ds.classes.items() if c["name"] == "membrane")
    ren.draw(fr[sa[0] + 2], spec, (320, 180))
    assert ren.actors[mem].GetProperty().GetOpacity() > 0.99 and np.allclose(ren._legend_col[mem], tr.render.hex2rgb(lk.CREAM))
    ren.draw(fr[sb_[0] + sb_[1] - 1], spec, (320, 180))
    assert ren.actors[mem].GetProperty().GetOpacity() < 0.5  # see-through in this part only
    assert ren._l35["background"] == lk.style35(spec)["background"]  # the background stays the movie's
    spec2, _, b2 = two_parts(ds, second_look={"style": "ceramic", "outline": "off"})
    f = [g for g in sb.build_plan(spec2, ds).frames if g.get("part") == b2["id"]][-1]
    ren.draw(f, spec2, (320, 180))
    assert ren._l35["material"] == "ceramic" and ren._l35["outline"] == "off"  # single effects still change on top


def test_softened_surfaces_are_smoother_and_keep_thin_membranes():
    from scipy import ndimage
    rng = np.random.default_rng(0)
    z, y, x = np.mgrid[0:40, 0:60, 0:60]
    bump = ndimage.zoom(rng.integers(-1, 2, (15, 15)).astype(float), 4, order=0)[None]  # 1-voxel steps all over it
    rough_mask = np.abs(z - 20 - 3 * np.sin(x / 9.0) - bump) <= 1.5
    rough = surface(rough_mask, (0, 0, 0), 15, 1)
    soft = surface(rough_mask, (0, 0, 0), 15, 1, soften=3, full_shape=rough_mask.shape)

    def bumpiness(m):
        n, p = np.asarray(m.point_normals), np.asarray(m.points)
        inner = (p[:, 0] > 5) & (p[:, 0] < 54) & (p[:, 1] > 5) & (p[:, 1] < 54)
        return float(np.mean(np.abs(n[inner, 1])))  # the steps tilt the normals sideways
    assert bumpiness(soft) < 0.8 * bumpiness(rough)
    lo, hi = np.asarray(soft.bounds).reshape(3, 2).T
    lo0, hi0 = np.asarray(rough.bounds).reshape(3, 2).T
    assert np.all(np.abs(lo - lo0) < 1.0) and np.all(np.abs(hi - hi0) < 1.0)  # in the same place, also at the grid's edge
    thin = np.zeros((20, 30, 30), bool); thin[9:11, 5:25, 5:25] = True  # 2 voxels thick: still there with "much"
    m = surface(thin, (0, 0, 0), 15, 1, soften=3, full_shape=thin.shape)
    assert m is not None and m.n_points > 100


def test_soft_shadows_are_kept_for_the_sets_a_closeup_switches_between(studio):
    ds = studio.ds; ao = lk.BakedShadows(); ks = sorted(ds.meshes)
    ao.prepare(ds, ks, "normal"); full = ao.fields
    ao.prepare(ds, ks[:-1], "normal"); part = ao.fields
    assert part is not full
    ao.prepare(ds, ks, "normal"); assert ao.fields is full  # back to the first set: nothing worked out again
    assert len(ao._sets) <= lk.BakedShadows.KEEP_SETS


def test_soft_shadows_of_a_long_fade_are_worked_out_once(studio, monkeypatch):
    """2026-12-25: on the way into a model several groups of structures fade at once, more sets than are kept, and each
    was worked out again in every frame (3 to 5 s a frame on the user's T. denticola session)."""
    ds = studio.ds; ao = lk.BakedShadows(); ks = sorted(ds.meshes); calls = []; blur = lk.blurred
    monkeypatch.setattr(lk, "blurred", lambda *a, **k: (calls.append(1), blur(*a, **k))[1])
    sets = [ks[:i] + ks[j:] for i in range(len(ks)) for j in range(i, len(ks) + 1)]
    sets = [list(t) for t in dict.fromkeys(tuple(t) for t in sets) if t][:12]; assert len(sets) > ao.KEEP_SETS
    mesh = ds.meshes[ks[0]]; first = [ao.factor_in(ds, t, "normal", mesh, 0.3) for t in sets]; n = len(calls); assert n == len(sets)
    again = [ao.factor_in(ds, t, "normal", mesh, 0.3) for _ in range(3) for t in sets]
    assert len(calls) == n and all(a is b for a, b in zip(again, first * 3)) and len(ao._sets) <= ao.KEEP_SETS
    for t, f in zip(sets, first):  # (the same numbers as worked out on their own)
        own = lk.BakedShadows(); own.prepare(ds, t, "normal"); assert np.array_equal(own.factor(mesh, 0.3), f)
    assert ao.ready(ds, sets, "normal", [mesh], 0.3) and not ao.ready(ds, sets, "normal", [ds.meshes[ks[1]]], 0.3)
    ao.KEEP_FACTORS = 3
    for t in sets:
        ao.factor_in(ds, t, "normal", ds.meshes[ks[1]], 0.3)
    assert len(ao._recent) == 3 and len(ao._factor) <= 6  # (the sets not used for longest go)


def test_presets_come_before_movie_and_membranes_can_be_smoother(window):
    app, win, errs = window
    names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    assert names == ["Data", "Structures", "Movie", "Look", "Labels", "Make movie"]  # 3.7: the six steps
    assert names[win.TAB_PRESETS] == "Look" and names[win.TAB_MOVIE] == "Movie" and names[win.TAB_LOOK] == "Look"
    ds = win.st.ds; mem = next(c["key"] for c in ds.classes.values() if c["name"] == "membrane")
    k = ds.id_of(mem); before = ds.meshes[k]
    win.look35.smooth_mem.setChecked(True); win.apply_params(); surfaces_made(app, win)
    assert win.spec["classes"][mem]["soften"] == 2 and ds.param(k, "soften") == 2 and ds.meshes[k] is not before
    win.look35.sync(); assert win.look35.smooth_mem.isChecked()
    win.look35.smooth_mem.setChecked(False); win.apply_params(); surfaces_made(app, win)
    assert ds.param(k, "soften") == 0 and not errs


def test_slow_playback_shows_evenly_spaced_frames(window):
    import time
    app, win, errs = window
    win.tabs.setCurrentIndex(win.TAB_MOVIE); pump(app)
    ren = win.st.ren; real = ren.draw
    def slow(*a, **kw):
        time.sleep(0.1); return real(*a, **kw)
    ren.draw = slow
    try:
        win.timeline.set_frame(0); win.start_play(); shown = []; step = []
        t0 = time.monotonic()
        while win.playing and time.monotonic() - t0 < 4.0:  # (3.13: 2.5 s saw only 6 frames late in a full run)
            app.processEvents()
            if win.playing and win.playing["last"] is not None and (not shown or shown[-1] != win.playing["last"]):
                shown.append(win.playing["last"]); step.append(win.playing.get("step"))
        win.stop_play()
    finally:
        ren.draw = real
    # N-14: every frame is one step after the one before, with the step in force then: it may grow when drawing gets
    # slower, but a step is never cut short (it flipped between 6 and 7 at every frame, and steps of 1, 9 and 3 were seen)
    settled = [i for i in range(1, len(shown)) if step[i - 1]]
    assert len(settled) > 6 and all(shown[i] - shown[i - 1] == step[i - 1] > 1 for i in settled), list(zip(shown, step))
    assert not errs
