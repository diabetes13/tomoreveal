"""Fix set 5, batch 3 (E-27): the depth fade of a painted cross-section lies on its cut while the cut moves."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, section as sec, storyboard as sb
from tomoreveal.camera import frame_axes


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def still(**kw):
    return sb.new_part("overview", motion="none", **{"seconds": 1.0, "transition": 0.0, **kw})


def frames(spec, ds):
    return sb.build_plan(copy.deepcopy(spec), ds).frames


def section(ds, kind=None):
    spec = tr.default_spec(ds); spec["shots"] = [still()]; p, c = sec.new_section(spec, ds.shape); spec["shots"] += [p, still()]
    if kind:
        p["cuts"] = {"move": {c["id"]: {"kind": kind, "ease": "steady"}}}
    return spec, p, c


@pytest.mark.parametrize("kind", ["sweep", "grow"])
def test_the_depth_fade_follows_the_moving_cut(ds, kind):
    spec, p, c = section(ds, kind); fr = sb.Framer(ds.shape, 16 / 9, 30.0, False); seen = set()
    for f in frames(spec, ds):
        if f.get("part") != p["id"] or f.get("phase") != "main":
            continue
        cut = next(x for x in cm.active(spec, f, ds.shape, cm.reach_of(spec, ds, f)) if x["id"] == c["id"])
        cam, d, _, _ = frame_axes(fr, f["pose"]); n = cm.normal_of(cut); m = cm.point_of(cut, ds.shape); w = float(cut["width"])
        want = sorted(float(((m + s * n * w / 2) - cam) @ n) / float(d @ n) for s in (-1, 1))
        assert np.allclose(f["dr"], [max(0.0, x) for x in want], atol=1e-6); seen.add(tuple(np.round(f["dr"], 3)))
    assert len(seen) > 20


def test_a_cross_section_that_stands_still_keeps_its_fade(ds):
    spec, p, c = section(ds)
    assert len({tuple(round(x, 3) for x in f["dr"]) for f in frames(spec, ds) if f.get("part") == p["id"] and f["phase"] == "main"}) == 1
