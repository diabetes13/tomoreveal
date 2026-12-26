"""Fix set 5, batch 4 (E-08): a project names the looks, backgrounds and styles that 3.14 doesn't have, so 3.14 says why
it can't open it instead of drawing it as something else; what 3.14 has is not named."""
import copy
import json

import pytest

from tomoreveal import gui_presets as gp
from tomoreveal import look as lk, looks_3_14 as L3, project as pj, storyboard as sb

NEW = ("a_newer_look", "a_newer_background", "a_newer_structure_style", "a_close-up_moved_with_the_mouse")


def spec(look=None):
    s = {"shots": [sb.new_part("overview")], "classes": {}, "style": {}}
    return lk.apply_look(s, look) if look else s


def named(s):
    return [n for n in pj.requires_of(s) if n in NEW]


@pytest.mark.parametrize("look", list(lk.LOOK_PRESETS))
def test_each_new_look_is_named_and_each_old_one_not(look):
    new = look in ("clay", "shiny", "warmcool", "wax", "cel", "cartoon", "pastel_poster", "painted")
    assert ("a_newer_look" in named(spec(look))) == new
    if not new:
        assert named(spec(look)) == []
    s = spec("soft"); s["shots"][0]["look"] = {"style": look}; assert named(s) == (["a_newer_look"] if new else [])  # in one part


@pytest.mark.parametrize("bg", [b for _t, b in gp.BACKGROUNDS] + ["darkgrey"])
def test_backgrounds(bg):
    s = spec("soft"); lk.set_look(s, background=bg)
    assert named(s) == (["a_newer_background"] if bg in ("sky", "paper", "clay", "paper_warm") else [])


@pytest.mark.parametrize("change", [{"shading": "bands"}, {"palette": "pastel"}, {"outline_colour": "ink"}, {"outline_outer": 2.0}, {"depth_tint": "haze"},
                                    {"slice_tone": "dim"}, {"glow": 0.5}, {"paper": 0.2}, {"grey_colours": True}, {"floor": True}])
def test_a_setting_of_the_new_looks_in_an_old_one(change):
    s = spec("soft"); lk.set_look(s, **change); assert named(s) == ["a_newer_look"]


def test_details_that_change_nothing_are_not_named():
    s = spec("ceramic"); lk.set_look(s, bands=5, clay_colour="#ffffff", matcap="pearl", paleness=0.1, families={"x": {"hue": 3, "structures": []}})
    assert named(s) == []


def test_every_setting_is_known_here():
    """A new setting of the looks is either in PLAIN, or draws nothing by itself."""
    details = {"brightness", "colour_strength", "bands", "band_edge", "band_dark", "clay_colour", "in_colour", "matcap", "paleness", "paper_colour",
               "texture_motion", "families",
               "fit_background"}  # (the strength of an old look's own fade, shadow and glass on a dark or light background)
    old = {"preset", "background", "shadow", "reach", "outline", "outline_colour", "between", "glass", "glass_opacity", "glass_colour", "depth_fade",
           "lighting", "richer", "glass_outline", "material", "pastel", "membrane_colour"}
    assert set(lk.STYLE35_DEFAULTS) == details | old | set(L3.PLAIN)
    assert all(lk.STYLE35_DEFAULTS[k] == v for k, v in L3.PLAIN.items())


@pytest.mark.parametrize("kind", [k for _t, k in lk.STYLES])
def test_a_structures_own_style(kind):
    s = spec(); s["classes"] = {"labels:x#1": {"style": {"kind": kind}}}; want = ["a_newer_structure_style"] if kind == "matcap" else []
    assert named(s) == want
    s = spec(); s["shots"][0]["look"] = {"styles": {"labels:x#1": {"kind": kind}}}; assert named(s) == want


def test_a_moved_close_up():
    s = spec(); p = sb.new_part("focus"); s["shots"].append(p); assert named(s) == []
    p["view"] = {"pan": [0.0, 0.0, 0.0]}; assert named(s) == []
    p["view"] = {"pan": [3.0, 0.0, 1.0]}; assert named(s) == ["a_close-up_moved_with_the_mouse"]
    q = copy.deepcopy(s); q["shots"][1]["type"] = "overview"; assert named(q) == []  # (3.14 has a pan in the other parts)


def test_damaged_settings_never_stop_the_check():
    for junk in (None, 3, "x", [], {}):
        for _words, used in L3.FEATURES.values():
            assert not used({"shots": [junk, {"look": junk, "view": junk, "type": "focus"}], "look": junk, "classes": {"a": junk}})
            assert not used({"look": {"style35": junk}, "shots": [{"look": {"styles": junk}}], "classes": junk})


def test_the_names_read_as_words_and_a_plain_project_needs_nothing(tmp_path):
    state = dict(sources=[], tomogram_source=None, segmentation_enabled={})
    assert "requires" not in pj.make_project(state, spec("soft"))
    data = json.loads(json.dumps(pj.make_project(state, spec("wax")))); assert data["requires"] == ["a_newer_look"] and pj.migrate_project(data)
    assert [n.replace("_", " ") for n in NEW] == ["a newer look", "a newer background", "a newer structure style", "a close-up moved with the mouse"]
