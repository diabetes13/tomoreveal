"""2026-12-23, the user: "make sure all the looks are compatible with white and black background"."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from tomoreveal.common import hex2rgb

FITTED = [k for _t, k in lk.LOOKS + lk.OLD_LOOKS if k != "classic"]


def _spec(ds, look, bg, colours=None):
    spec = tr.default_spec(ds)
    for k, c in (colours or {}).items():
        spec["classes"][k]["color"] = c
    lk.apply_look(spec, look); lk.set_look(spec, background=bg)
    return spec


def test_a_colour_is_changed_only_as_much_as_it_takes():
    blue, yellow = (0.0, 0.0, 0.6), (1.0, 1.0, 0.0)
    assert lk.fit_colour((0.8, 0.2, 0.2), "#ffffff") == (0.8, 0.2, 0.2) and lk.fit_colour(yellow, "#000000") == yellow
    y = lk.fit_colour(yellow, "#ffffff"); b = lk.fit_colour(blue, "#000000")
    assert lk.contrast(y, (1, 1, 1)) == pytest.approx(lk.FIT_ON_LIGHT, abs=0.02) and y[0] == pytest.approx(y[1]) and y[2] == 0
    assert lk.contrast(b, (0, 0, 0)) == pytest.approx(lk.FIT_ON_DARK, abs=0.03) and b[2] > b[0]


@pytest.mark.parametrize("bg", ["white", "black"])
@pytest.mark.parametrize("look", FITTED)
def test_every_structure_shows_in_every_look(studio, look, bg):
    ds = studio.ds
    keys = [c["key"] for c in ds.classes.values()]
    hard = dict(zip(keys, ["#fffff0", "#ffff40", "#000050", "#101010"]))  # (white on white, navy on black)
    spec = _spec(ds, look, bg, hard); L = lk.style35(spec); b = np.asarray(hex2rgb(spec["style"]["bg"]))
    assert L["fit_background"]
    for k in ds.meshes:
        col, op = lk.look_appearance(spec, ds, L, k)
        seen = lk.contrast(np.asarray(col) * op + b * (1 - op), b)
        assert seen > 1.2 if op < 0.99 else seen > 1.4, (ds.classes[k]["name"], seen)


def test_classic_and_older_projects_keep_their_colours(studio):
    ds = studio.ds
    spec = _spec(ds, "classic", "white"); assert not lk.style35(spec)["fit_background"]
    old = _spec(ds, "ceramic", "white"); del old["look"]["style35"]["fit_background"]  # (saved before)
    k = next(iter(ds.meshes)); mem = next(k for k in ds.meshes if ds.classes[k]["name"] == "membrane")
    assert lk.look_appearance(old, ds, lk.style35(old), mem)[0] == pytest.approx(hex2rgb(lk.CREAM)) and k in ds.meshes
    part = lk.part_style35(old, {"style": "glass"}); assert part["fit_background"] is False
    new = _spec(ds, "ceramic", "white"); assert lk.part_style35(new, {"style": "glass"})["fit_background"] is True
    assert lk.part_style35(new, {"style": "classic"})["fit_background"] is False
    assert new["look"]["style35"]["preset"] != "x" and lk.style35(_spec(ds, "soft", "white"))["preset"] == "soft"


def test_outlines_on_black_do_not_eat_the_objects(studio):
    """A dark line on black made every object smaller: round the outside it is a light shade of the object's colour."""
    ren = studio.ensure_renderer() or studio.ren; ds = studio.ds; size = (480, 270); got = {}
    for fit in (True, False):
        spec = _spec(ds, "illustration", "black"); lk.set_look(spec, fit_background=fit); spec["look"]["style35"]["glass"] = False
        spec["shots"] = [sb.new_part("overview", seconds=1.0)]
        f = dict(sb.build_plan(copy.deepcopy(spec), ds).frames[-1], slice=0.0, cut="all")
        ren.reset_frame_state(); a = np.asarray(ren.draw(f, spec, size, annotate=False))[..., :3]
        got[fit] = int((a.max(-1) > 60).sum())
    assert got[True] > 1.04 * got[False], got
