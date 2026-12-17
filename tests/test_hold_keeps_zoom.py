"""2026-12-17, the user: a zoomed-in close-up (a zoom-in to a model: push-in + swap) could not be held for a second
scene: a Hold after it zoomed back out and showed the segmentation again. A Hold now goes on with the close-up's last
picture: the pushed-in camera, the swap's end and the part's overlay choices."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import overlays as ov, parts, storyboard as sb


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def _spec(ds, **focus):
    spec = parts.default_spec(ds); keys = list(spec["classes"])
    f = parts.new_part("focus", target={"items": [{"structure": keys[1], "component": 1}]}, **focus)
    h = parts.new_part("hold")
    spec["shots"] = spec["shots"][:3] + [f, h]
    return spec, f, h, keys


def _edge(spec, ds, f, h):
    fr = sb.build_plan(spec, ds).frames
    i = max(j for j, x in enumerate(fr) if x.get("part") == f["id"])
    assert fr[i + 1].get("part") == h["id"]
    return fr, fr[i], fr[i + 1]


def _same(a, b):
    for k in ("c", "dist", "scale", "tilt"):
        assert np.allclose(np.asarray(a[k], float), np.asarray(b[k], float), atol=1e-6), (k, a[k], b[k])


def test_a_hold_after_a_push_in_stays_zoomed_in(ds):
    spec, f, h, _ = _spec(ds, push={"on": True, "start": 0.15, "end": 1.6})
    fr, a, b = _edge(spec, ds, f, h)
    _same(a["pose"], b["pose"])
    assert all(x["pose"]["dist"] == b["pose"]["dist"] for x in fr if x.get("part") == h["id"] and x.get("phase") == "main")


def test_a_hold_after_a_plain_close_up_is_unchanged(ds):
    spec, f, h, _ = _spec(ds)
    _, a, b = _edge(spec, ds, f, h)
    _same(a["pose"], b["pose"])


def test_a_hold_after_a_swap_keeps_the_model_and_the_scale_bar(ds):
    spec, f, h, keys = _spec(ds, push={"on": True, "start": 0.5, "end": 1.6}, overlays={"scale_bar": "show"})
    f["swap"] = {"out": [keys[1]], "in": [keys[2]], "at": [0.35, 1.0], "style": "crossfade"}
    fr, a, b = _edge(spec, ds, f, h)
    held = [x for x in fr if x.get("part") == h["id"] and x.get("phase") == "main"]
    assert all(x["vis"].get(keys[1], 0) > 0.99 for x in held)  # the segmentation stays gone
    assert all(x.get("vis", {}).get(keys[2], 0) < 0.01 for x in held)  # the model stays
    assert ov.part_choice(spec, h["id"], "scale_bar") == "show"
    ghost = copy.deepcopy(spec); ghost["shots"][3]["swap"]["style"] = "ghost"
    held = [x for x in sb.build_plan(ghost, ds).frames if x.get("part") == h["id"] and x.get("phase") == "main"]
    assert all(abs(x["vis"][keys[1]] - sb.GHOST_HIDE) < 0.15 for x in held)


def test_a_hold_with_its_own_choice_or_view_does_not_inherit(ds):
    spec, f, h, keys = _spec(ds, overlays={"scale_bar": "show"})
    h["overlays"] = {"scale_bar": "hide"}
    assert ov.part_choice(spec, h["id"], "scale_bar") == "hide"
    h.pop("overlays"); h["view"] = dict(tilt=30.0, az=0.0, zoom=1.0)
    assert ov.part_choice(spec, h["id"], "scale_bar") == "default"
    f["swap"] = {"out": [keys[1]], "in": [keys[2]]}
    assert sb.held_after([p for p in spec["shots"]], f["id"]) == []
