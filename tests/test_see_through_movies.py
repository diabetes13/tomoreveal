"""24 Dec 2026, the user: "at 1:02 to 1:06 there's a flicker". One frame at the end of a close-up's fade was drawn
see-through, and movies with smooth edges ("Best") drew see-through structures unsorted: what is listed last showed
through every wall. The preview, without smooth edges, was right."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk, storyboard as sb
from conftest import load_demo_studio


@pytest.fixture(scope="module")
def studio(demo, needs_3d):
    return load_demo_studio(demo)


def still(ds, look="classic"):
    spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=1.0)
    if look != "classic":
        lk.apply_look(spec, look)
    p["tomogram"] = dict(mode="hidden", opacity=0.4, fade=0.0); spec["shots"] = [p]; spec["style"].update(legend=False, slice_label=False)
    return spec, sb.build_plan(spec, ds).frames[-1]


def with_opacity(spec, op):
    s = copy.deepcopy(spec)
    for c in s["classes"].values():
        c["opacity"] = op
    return s


@pytest.mark.parametrize("aa", ["ssaa", "fxaa", False])
def test_almost_solid_looks_solid_with_and_without_smooth_edges(studio, aa):
    ren = studio.ren; spec, f = still(studio.ds)
    a, b = (ren.draw(f, with_opacity(spec, op), (640, 360), aa=aa).astype(int) for op in (1.0, 0.9985))
    assert np.abs(a - b).mean() < 0.1 and (np.abs(a - b).max(2) > 40).sum() < 20


def test_a_movie_shows_see_through_structures_as_the_preview_does(studio):
    ren = studio.ren; spec, f = still(studio.ds); s = with_opacity(spec, 0.5)
    a, b = (ren.draw(f, s, (640, 360), aa=aa).astype(float) for aa in ("ssaa", False))
    small = lambda x: x.reshape(45, 8, 80, 8, 3).mean((1, 3))  # (edges aside)
    assert np.abs(small(a) - small(b)).max() < 14
    ren.draw(f, spec, (640, 360), aa="ssaa"); assert not ren.peeling  # (solid again: the quick way)


def test_no_flash_where_the_others_are_almost_back(studio):
    """The share of the other structures runs through 0.998 to 0.999 in some frame of nearly every flight."""
    from tomoreveal.look import closeup_factor
    ds, ren = studio.ds, studio.ren; spec, _f = still(ds, "soft"); key = next(c["key"] for c in ds.classes.values() if c["name"] == "filaments")
    p = sb.focus_shot({"class": key}, "", motion="none", seconds=1.0, others={"colour": "grey", "opacity": 0.25}, soft_others=True)
    p["tomogram"] = dict(mode="hidden", opacity=0.4, fade=0.0); spec["shots"] = [p]; f = sb.main_range(sb.build_plan(spec, ds), p["id"])[0] + 5
    f = sb.build_plan(spec, ds).frames[f]; pics = []
    for q in (0.9975, 0.9985, 0.9995):
        g = dict(f, e=(1.0 - q) / 0.75); assert closeup_factor(g, "") == pytest.approx(q, abs=1e-6)
        pics.append(ren.draw(g, spec, (640, 360), aa="ssaa").astype(int))
    assert np.abs(pics[0] - pics[1]).mean() < 0.3 and np.abs(pics[1] - pics[2]).mean() < 0.3


def test_the_sorting_follows_the_picture_at_once(studio):
    """Glass, then a solid look with soft lighting (its own render passes): the first solid picture is the same as the next."""
    ren = studio.ren; glass, g = still(studio.ds, "glass"); spec, f = still(studio.ds, "soft"); spec["look"]["lighting"] = dict(preset="soft")
    ren.draw(g, glass, (480, 270), aa="ssaa"); a = ren.draw(f, spec, (480, 270)); assert np.array_equal(a, ren.draw(f, spec, (480, 270)))
    b = ren.draw(g, glass, (480, 270), aa="ssaa"); assert np.array_equal(b, ren.draw(g, glass, (480, 270), aa="ssaa"))
