"""PLAN-3.7 1.1 (R24): with the playhead in one part, a movie got that part's shadows all over. Frames drawn after any
other use of the renderer (a preview of another part, Explore, thumbnails) must equal frames from a fresh renderer."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from tomoreveal.render import Renderer

from picture_compare import compare

SIZE = (320, 180)


def two_parts(ds):
    """A: strong soft shadows, slice shadows on, one structure hidden; B: no shadows, everything shown."""
    spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); spec["style"].update(legend=False, slice_label=False)
    lk.look_settings(spec)  # fills the defaults
    spec.setdefault("look", {}).setdefault("shadows", {}).setdefault("slice", {}).update(on=True, strength=0.6)
    a = sb.new_part("overview", motion="none", seconds=1); b = sb.new_part("overview", motion="none", seconds=1)
    c = sb.new_part("overview", motion="none", seconds=1)
    hidden = ds.key_of(2)
    a["look"] = {"shadow": "strong"}; a["each"] = {hidden: "hide"}
    b["look"] = {"shadow": "none"}
    spec["shots"] = [a, b, c]
    return spec, a, b, c


def samples(plan, spec):
    out = []
    for p in spec["shots"]:
        start, count = sb.main_range(plan, p["id"])
        out += [plan.frames[start], plan.frames[start + count // 2], plan.frames[start + count - 1]]
    return out


def state(ren):
    """The shadow colouring of every shown surface and the slice texture: what a stray shadow would change."""
    out = {}
    for kk, act in ren.actors.items():
        m = act.mapper.GetInput()
        out[kk] = (bool(act.GetVisibility()), bool(act.mapper.GetScalarVisibility()),
                   None if m is None or "shade_rgb" not in m.point_data else np.asarray(m.point_data["shade_rgb"]).copy())
    out["slice"] = np.asarray(ren.img.point_data["I"]).copy()
    return out


def same_state(a, b):
    assert a.keys() == b.keys()
    for k in a:
        if k == "slice":
            assert np.array_equal(a[k], b[k]), "slice texture differs"
            continue
        va, sa, ra = a[k]; vb, sb_, rb = b[k]
        assert (va, sa) == (vb, sb_), (k, a[k][:2], b[k][:2])
        if va and sa:
            assert ra is not None and rb is not None and np.array_equal(ra, rb), f"shadow colours of structure {k} differ"


def run(ren, frames, spec):
    pics, states = [], []
    for f in frames:
        pics.append(ren.draw(f, spec, SIZE)); states.append(state(ren))
    return pics, states


def check(used, fresh, frames, spec):
    pu, su = run(used, frames, spec)
    pf, sf = run(fresh, frames, spec)
    for i, (a, b, x, y) in enumerate(zip(pu, pf, su, sf)):
        same_state(x, y)
        d = compare(a, b)
        assert d.mean < 0.05 and d.changed == 0, (i, frames[i]["part"], str(d))


@pytest.fixture
def setup(studio):
    ds = studio.ds; spec, a, b, c = two_parts(ds)
    plan = sb.build_plan(spec, ds)
    return ds, spec, plan, a


def test_movie_after_a_preview_of_another_part(setup):
    ds, spec, plan, a = setup
    used = Renderer(ds, headless=True)
    start, count = sb.main_range(plan, a["id"])
    used.draw(plan.frames[start + count // 2], spec, (640, 360), preview=True)  # the playhead in part A
    check(used, Renderer(ds, headless=True), samples(plan, spec), spec)


def test_movie_after_many_shadow_sets(setup):
    """Factor arrays of shadow sets no longer kept are let go; a new array may get the same id()."""
    ds, spec, plan, a = setup
    used = Renderer(ds, headless=True)
    keys = list(ds.classes)
    for i in range(8):  # more sets than BakedShadows keeps
        s2 = dict(spec, shots=[dict(p) for p in spec["shots"]])
        s2["shots"][0] = dict(s2["shots"][0], each={ds.key_of(keys[i % len(keys)]): "hide"})
        p2 = sb.build_plan(s2, ds); st, n = sb.main_range(p2, s2["shots"][0]["id"])
        used.draw(p2.frames[st + n // 2], s2, SIZE)
    check(used, Renderer(ds, headless=True), samples(plan, spec), spec)


def test_reset_frame_state_clears_the_caches(setup):
    ds, spec, plan, a = setup
    ren = Renderer(ds, headless=True)
    ren.draw(plan.frames[0], spec, SIZE)
    ren.reset_frame_state()
    assert ren._shadow_key is None and ren._light_key is None and ren._soften_now == {}
    assert all(getattr(act, "_sh_key", None) is None for act in ren.actors.values())
    check(ren, Renderer(ds, headless=True), samples(plan, spec), spec)


def test_movie_job_starts_from_a_clean_renderer(setup, tmp_path):
    ds, spec, plan, a = setup
    ren = Renderer(ds, headless=True)
    ren.draw(plan.frames[0], spec, SIZE)
    called = []
    orig = ren.reset_frame_state
    ren.reset_frame_state = lambda: (called.append(1), orig())[1]
    s2 = dict(spec, output=dict(spec.get("output", {}), size=list(SIZE), fps=5))
    job = tr.movie.MovieJob(ren, s2, str(tmp_path / "m.mp4"), poster=False)
    job.close()
    assert called


def test_preview_after_thumbnails_of_other_looks(setup):
    """The preview takes the renderer back after other pictures (the Look step's thumbnails, estimates, Explore)."""
    ds, spec, plan, a = setup
    ren, fresh = Renderer(ds, headless=True), Renderer(ds, headless=True)
    f = plan.frames[sb.main_range(plan, a["id"])[0] + 3]
    ren.show(f, spec, SIZE)
    for name in ("dark", "ceramic", "ceramic_glass"):  # thumbnails of other looks, drawn in the same renderer
        other = lk.apply_look(copy.deepcopy(spec), name)
        ren.draw(plan.frames[-1], other, (160, 90))
    got = ren.show(f, spec, SIZE); want = fresh.show(f, spec, SIZE)
    same_state(state(ren), state(fresh))
    d = compare(got, want); assert d.mean < 0.05 and d.changed == 0, str(d)
