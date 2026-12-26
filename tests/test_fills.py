"""PLAN-looks Phase 10.1-10.5: fills (illustrations of the space inside or between structures), the computations: the
four ways to fill an object's inside, between two objects, a clicked fill (with gaps closed, closing lines, and a leak
refused), a drawn region; never on a structure, `gap` voxels away from it; positions follow flips and binning."""
import os

import numpy as np
import pytest
from scipy import ndimage as nd

from tomoreveal import fills as F
from tomoreveal.common import UserError


def ball(shape, c, r):
    z, y, x = np.ogrid[:shape[0], :shape[1], :shape[2]]
    return (z - c[0]) ** 2 + (y - c[1]) ** 2 + (x - c[2]) ** 2 <= r * r


def disc(shape2, c, r):
    y, x = np.ogrid[:shape2[0], :shape2[1]]
    return (y - c[0]) ** 2 + (x - c[1]) ** 2 <= r * r


SH = (20, 48, 48)


def shell():  # closed in 3D
    return ball(SH, (10, 24, 24), 9) & ~ball(SH, (10, 24, 24), 7)


def tube():  # a ring in every slice, open at both ends: closed in each slice
    ring = disc(SH[1:], (24, 24), 10) & ~disc(SH[1:], (24, 24), 8)
    return np.repeat(ring[None], SH[0], 0)


def gapped():  # a ring with a 2-voxel gap: bridged
    t = tube(); t[:, 23:25, 28:] = False
    return t


def c_shape():  # open on one side, a quarter of the way round: mostly surrounded
    t = tube(); y, x = np.ogrid[:SH[1], :SH[2]]
    t[:, (x > 24) & (np.abs(y - 24) < 7)] = False
    return t


def sheet():  # a flat sheet: nothing inside
    s = np.zeros(SH, bool); s[:, 24:26, 6:42] = True
    return s


@pytest.mark.parametrize("make, want", [(shell, "closed"), (tube, "slices"), (gapped, "bridge"),
                                        (c_shape, "surrounded"), (sheet, None)])
def test_each_shape_is_filled_the_expected_way_and_nothing_outside(make, want):
    obj = make()
    m, how = F.inside_object(obj, ~obj, vox_nm=2.0, bridge_nm=16.0, surrounded=True)
    assert how == want
    if want is None:
        assert not m.any(); return
    assert not (m & obj).any() and m.sum() > 20
    hull = nd.binary_fill_holes(nd.binary_closing(obj, np.ones((1, 15, 15)), iterations=1) | obj)
    assert not (m & ~nd.binary_dilation(hull, iterations=2)).any(), "nothing outside the object"


def test_a_method_chosen_by_name_is_the_only_one_tried():
    obj = tube()
    assert F.inside_object(obj, ~obj, 2.0, 16.0, True, method="closed")[1] is None
    assert F.inside_object(obj, ~obj, 2.0, 16.0, True, method="slices")[1] == "slices"


def test_mostly_surrounded_is_for_vesicle_like_structures_by_default():
    obj = c_shape()
    assert F.inside_object(obj, ~obj, 2.0, 16.0, surrounded=False)[1] is None


def test_a_fill_keeps_its_gap_from_every_structure():
    obj = tube(); other = np.zeros(SH, bool); other[:, 24, 24] = True
    occ = obj | other
    m, _ = F.inside_object(obj, ~occ, 2.0, 16.0, True)
    g = F.with_gap(m, occ, 1)
    assert not (g & nd.binary_dilation(occ, iterations=1)).any() and g.sum() > 0.5 * m.sum()


def test_fill_inside_counts_each_method():
    lab = np.zeros(SH, np.uint8); lab |= tube().astype(np.uint8)
    lab[:, 2:6, 2:6] = 2  # a solid block: nothing inside
    m, report, each = F.fill_inside_labels(lab, {1: "tube", 2: "block"}, [1, 2], vox_nm=2.0)
    assert report == {"slices": 1, "none": 1} and m.sum() > 0 and not (m & (lab > 0)).any()
    assert [(k, how) for k, cid, how in each] == [(1, "slices"), (2, None)]


def test_between_two_parallel_sheets_fills_only_between_with_a_smooth_edge():
    a = np.zeros(SH, bool); b = np.zeros(SH, bool)
    a[4:16, 10:12, 8:40] = True; b[4:16, 34:36, 8:40] = True
    m = F.between(a, b, ~(a | b))
    assert m.any() and not (m & (a | b)).any()
    ys = np.nonzero(m.any(axis=(0, 2)))[0]
    assert ys.min() >= 11 and ys.max() <= 35
    zs = np.nonzero(m.any(axis=(1, 2)))[0]
    assert zs.min() >= 4 and zs.max() <= 15  # only where both exist
    row = m[10, :, 24]; assert row[14:32].all()


def wide(a):  # (a clicked fill must cover less than 8 % of the box)
    return np.pad(a, ((0, 0), (0, 48), (0, 48)))


def test_a_click_inside_a_closed_ring_fills_it_and_an_open_channel_leaks():
    walls = wide(tube())
    m = F.flood(walls, walls, seed=(24, 24, 10), vox_nm=2.0, bridge_nm=4.0)
    assert m is not None and m[10, 24, 24] and not (m & walls).any()
    assert m[:, 24, 24].sum() == SH[0]  # through the slices where the walls are
    ch = np.zeros((20, 96, 96), bool); ch[:, 18:20, :] = True; ch[:, 30:32, :] = True  # two walls: a channel open at both ends
    with pytest.raises(F.Leak) as e:
        F.flood(ch, ch, seed=(24, 25, 10), vox_nm=2.0, bridge_nm=4.0)
    assert e.value.region is not None and e.value.region[25, 24]
    m = F.flood(ch, ch, seed=(24, 25, 10), vox_nm=2.0, bridge_nm=4.0,
                lines=[[[4, 16], [4, 34]], [[44, 16], [44, 34]]])  # (x, y) closing lines across both ends
    assert m is not None and m[10, 25, 24] and not m[10, 25, 2] and not m[10, 25, 46]


def test_a_click_on_a_wall_says_so():
    walls = wide(tube())
    with pytest.raises(UserError, match="on a structure"):
        F.flood(walls, walls, seed=(33, 24, 10), vox_nm=2.0, bridge_nm=4.0)


def test_a_gap_in_the_wall_is_closed_when_small_enough():
    walls = wide(gapped())
    with pytest.raises(F.Leak):
        F.flood(walls, walls, seed=(24, 24, 10), vox_nm=2.0, bridge_nm=0.0)
    m = F.flood(walls, walls, seed=(24, 24, 10), vox_nm=2.0, bridge_nm=8.0)
    assert m is not None and m[10, 24, 24] and not m[10, 2, 2]


def test_a_drawn_region_through_slices_minus_structures():
    occ = np.zeros(SH, bool); occ[:, 20:24, 20:24] = True
    m = F.drawn(occ, [[10, 10], [38, 10], [38, 38], [10, 38]], (5, 14))
    assert m[5:15, 15, 15].all() and not m[:5].any() and not m[15:].any() and not (m & occ).any()
    w = F.whole_area(occ, (0, SH[0] - 1))
    assert w[:, 21, 21].sum() == 0 and not w[0, 2, 2]


def test_positions_follow_binning_and_flips():
    from tomoreveal.parts import bin_spec, flip_spec
    f = F.new_fill({"kind": "points", "points": [[10.0, 20.0, 4.0]], "walls": "membranes",
                    "lines": [[[2.0, 4.0], [6.0, 8.0]]]})
    d = F.new_fill({"kind": "drawn", "polygon": [[10.0, 10.0], [30.0, 10.0], [30.0, 30.0]], "z": [2, 18]})
    spec = {"shots": [], "fills": [f, d]}
    bin_spec(spec, 0.5)
    assert f["source"]["points"] == [[5.0, 10.0, 2.0]] and f["source"]["lines"] == [[[1.0, 2.0], [3.0, 4.0]]]
    assert d["source"]["polygon"][1] == [15.0, 5.0] and d["source"]["z"] == [1, 9]
    spec = {"shots": [], "fills": [f]}
    flip_spec(spec, (10, 24, 24), "x")
    assert f["source"]["points"] == [[18.0, 10.0, 2.0]] and f["source"]["lines"] == [[[22.0, 2.0], [20.0, 4.0]]]
    g = F.new_fill({"kind": "inside", "structures": ["a#1"], "objects": [1, 3]})
    spec = {"shots": [], "fills": [d, g]}
    flip_spec(spec, (10, 24, 24), "z")
    assert d["source"]["z"] == [0, 8] and g["source"]["objects"] == [1, 3]  # (in order; the chosen objects stay)


def test_the_default_colour_is_the_parents_paler_and_follows_it():
    spec = {"classes": {"a#1": {"color": "#204060"}}}
    f = F.new_fill({"kind": "inside", "structures": ["a#1"], "objects": "all"})
    c1 = F.colour_of(spec, f)
    spec["classes"]["a#1"]["color"] = "#ff0000"
    assert F.colour_of(spec, f) != c1 and F.colour_of(spec, dict(f, colour="#123456")) == "#123456"
    from tomoreveal.common import hex2rgb
    r = hex2rgb(F.colour_of(spec, f)); assert abs(r[1] - 0.55) < 0.02  # 55 % towards white


def test_fills_are_a_project_feature_and_a_removed_parents_fill_is_kept():
    from tomoreveal import project
    f = F.new_fill({"kind": "inside", "structures": ["gone#1"], "objects": "all"})
    spec = {"shots": [], "fills": [f], "classes": {}}
    assert "fills" in project.requires_of(spec)
    assert F.usable(spec, f) is False and spec["fills"] == [f]


def test_a_fill_of_the_demo_data_is_kept_on_disk_and_never_on_a_structure(tmp_path, monkeypatch):
    import tomoreveal as tr
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    from tomoreveal.demo import make_demo
    p = make_demo(str(tmp_path / "demo"))
    st = tr.Studio(headless=True); st.add_files([p["tomogram"], p["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds)
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "membrane")
    f = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, ds.shape[0] - 1]})
    m, rep = F.compute(spec, ds, f)
    occ = F.occupied_of(ds)
    assert m.any() and not (m & nd.binary_dilation(occ)).any() and rep["filled"] > 0
    calls = []
    monkeypatch.setattr(F, "whole_area", lambda *a: calls.append(1) or None)
    m2, _ = F.compute(spec, ds, f)
    assert not calls and np.array_equal(m, m2)  # from the disk
    g = F.new_fill({"kind": "inside", "structures": [key], "objects": "all"})
    m3, rep3 = F.compute(spec, ds, g)
    assert sum(rep3.get(k, 0) for k in F.METHODS) + rep3.get("none", 0) - rep3.get("whole", 0) == len(rep3["each"]) > 0
    assert m3 is not None and not (m3 & occ).any()


def test_a_background_class_is_not_a_wall_and_misspelt_vesicles_count_as_vesicles():
    class DS:  # (a segmentation whose "background" label fills the space around everything)
        shape = SH
        def __init__(self):
            self.lab = np.where(tube(), 1, 2).astype(np.uint8)
            self.classes = {1: {"key": "s#1", "name": "ring"}, 2: {"key": "s#2", "name": "background", "background": True}}
            self.bbox = {1: tuple(slice(0, n) for n in SH), 2: tuple(slice(0, n) for n in SH)}
        def mask(self, k, sl):
            return self.lab[sl] == k
    occ = F.occupied_of(DS())
    assert np.array_equal(occ, tube())
    assert F.vesicle_like("dark vesciles") and F.vesicle_like("Vescles") and not F.vesicle_like("actin")


PLAN_FILLED = 206 + 3 + 3 + 10  # PLAN-looks 10.2: the prototype's objects filled on montage_tomo (each way together)


@pytest.mark.skipif(not os.environ.get("TOMOREVEAL_TEST_DATA"), reason="set TOMOREVEAL_TEST_DATA to a folder of real sessions")
def test_the_inside_of_a_real_session_is_filled_quickly(tmp_path, monkeypatch):
    import time
    import tomoreveal as tr
    from tomoreveal import look as lk
    path = os.path.join(os.environ["TOMOREVEAL_TEST_DATA"], "montage_tomo.ORSSession")
    if not os.path.exists(path):
        pytest.skip("montage_tomo.ORSSession is not in TOMOREVEAL_TEST_DATA")
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    st = tr.Studio(headless=True); st.add_files([path], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds)
    keys = [c["key"] for c in ds.classes.values() if not c.get("background")
            and (F.vesicle_like(c["name"]) or lk.is_membrane(spec, c["key"], c["name"]))]
    t = time.perf_counter(); total = {}
    for k in keys:
        m, rep = F.compute(spec, ds, F.new_fill({"kind": "inside", "structures": [k], "objects": "all"}))
        for how in list(F.METHODS) + ["none"]:
            total[how] = total.get(how, 0) + rep.get(how, 0)
    took = time.perf_counter() - t
    filled = sum(total[m] for m in F.METHODS)
    assert took < 30.0, (took, total)
    assert abs(filled - PLAN_FILLED) <= 0.1 * PLAN_FILLED, total
    assert total["slices"] > total["closed"] + total["bridge"] + total["surrounded"], "most are closed in each slice"
