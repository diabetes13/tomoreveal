"""PLAN-3.7 Phase 5 (R15, R16, R17, R21), without the window: one order for the structures, the legend's own order,
a part's own label places (gliding between parts), and structures removed from the project."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import overlays as ov
from tomoreveal import project as pj
from tomoreveal import storyboard as sb

SIZE = (480, 270)


@pytest.fixture(scope="module")
def st(demo, needs_3d, tmp_path_factory):
    import os
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", str(tmp_path_factory.mktemp("data")))
    s = tr.Studio(headless=True); s.load([demo["tomogram"], demo["labels"]], log=lambda *a: None)
    return s


def keys(st):
    return {k: st.ds.classes[k]["key"] for k in st.ds.classes}


def legend_names(ren):
    return ren._legend_rows


def test_order_lists_structures_and_new_ones_go_at_the_end(st):
    spec = tr.default_spec(st.ds); kk = keys(st); ids = sorted(kk)
    assert sb.structure_order(spec, st.ds) == ids  # no order: by number, as before
    spec["order"] = [kk[ids[2]], kk[ids[0]]]
    assert sb.structure_order(spec, st.ds) == [ids[2], ids[0], ids[1], ids[3]]
    spec["removed"] = [kk[ids[0]]]
    assert sb.structure_order(spec, st.ds) == [ids[2], ids[1], ids[3]]
    assert sb.structure_order(spec, st.ds, removed=True) == [ids[2], ids[0], ids[1], ids[3]]


def test_legend_follows_the_order_its_own_order_and_leaves_out(st):
    spec = tr.default_spec(st.ds); kk = keys(st); ids = sorted(kk)
    assert ov.legend_order(spec, st.ds, ids) == ids
    spec["order"] = [kk[ids[3]]]
    assert ov.legend_order(spec, st.ds, ids) == [ids[3]] + ids[:3]
    ov.set_item(spec, "legend", own_order=[kk[ids[1]], kk[ids[0]]], left_out=[kk[ids[2]]])
    assert ov.legend_order(spec, st.ds, ids) == [ids[1], ids[0], ids[3]]


def test_the_legend_is_drawn_in_its_order(st):
    spec = tr.default_spec(st.ds); kk = keys(st); ids = sorted(kk)
    plan = sb.build_plan(spec, st.ds); ov_part = spec["shots"][2]
    a, c = sb.main_range(plan, ov_part["id"]); f = plan.frames[a + c // 2]
    before = st.ren.draw(f, spec, SIZE)
    spec2 = copy.deepcopy(spec); spec2["order"] = [kk[ids[3]], kk[ids[2]], kk[ids[1]], kk[ids[0]]]
    seen = []
    real = ov.Painter.legend
    try:
        ov.Painter.legend = lambda self, item, rows, show: (seen.append([r[0] for r in rows]), real(self, item, rows, show))[1]
        st.ren.draw(f, spec, SIZE); st.ren.draw(f, spec2, SIZE)
    finally:
        ov.Painter.legend = real
    names = [st.ds.classes[k]["name"] for k in ids]
    assert seen[0] == names and seen[1] == names[::-1]
    assert np.array_equal(before, st.ren.draw(f, spec, SIZE))  # no order: the same picture as before


def test_a_part_has_its_own_label_place_and_the_labels_glide_there(st):
    spec = tr.default_spec(st.ds); plan0 = sb.build_plan(spec, st.ds)
    assert not any("ovp" in f for f in plan0.frames)  # older projects: frames unchanged
    p3 = spec["shots"][2]
    p3["overlay_place"] = {"legend": {"x": 0.03, "y": 0.97, "anchor": "bottom-left", "size": 1.5}}
    assert not any(g.get("ovpfrom") for g in sb.build_plan(spec, st.ds).frames)  # no transition frames: it jumps (a cut)
    p3["transition"] = 1.0; p3["view"] = {"tilt": 70, "az": 40, "zoom": 1.2}  # a flight into part 3: the legend glides
    plan = sb.build_plan(spec, st.ds)
    a, c = sb.main_range(plan, p3["id"]); f = plan.frames[a + c // 2]
    items = ov.items_for(spec, f)
    assert items["legend"]["anchor"] == "bottom-left" and items["legend"]["size"] == 1.5
    assert items["legend"]["title"] == ov.overlay_settings(spec)["legend"]["title"]  # the rest is the movie's
    other = next(g for g in plan.frames if g.get("part") == spec["shots"][1]["id"] and g["phase"] == "main")
    assert ov.items_for(spec, other)["legend"]["anchor"] == "top-right"
    glide = [g for g in plan.frames if g.get("ovpfrom") is not None]
    assert glide and all(g["part"] == p3["id"] and g["phase"] == "transition" for g in glide)
    qs = [g["ovpq"] for g in glide]
    assert qs == sorted(qs) and 0 < qs[0] < qs[-1] < 1
    mid = glide[len(glide) // 2]; it = ov.items_for(spec, mid)["legend"]
    assert it["_from"]["anchor"] == "top-right" and 1.0 < it["size"] < 1.5
    W, H = SIZE; bw, bh = 80, 40
    x_from = ov.place(it["_from"], bw, bh, W, H, (0, 0)); x_to = ov.place({k: v for k, v in it.items() if k[0] != "_"}, bw, bh, W, H, (0, 0))
    x_mid = ov.place(it, bw, bh, W, H, (0, 0))
    assert min(x_from[0], x_to[0]) < x_mid[0] < max(x_from[0], x_to[0])
    assert sb.state_key(mid) != sb.state_key(dict(mid, ovpq=0.9))
    st.ren.draw(f, spec, SIZE); box = st.ren.last_rects["legend"]["box"]
    assert box[1] > H / 2 and box[0] < W / 2  # drawn bottom left


def test_removed_structures_are_not_drawn_listed_or_built(st):
    spec = tr.default_spec(st.ds); kk = keys(st); ids = sorted(kk); gone = ids[1]
    plan = sb.build_plan(spec, st.ds); p3 = spec["shots"][2]
    a, c = sb.main_range(plan, p3["id"]); f = plan.frames[a + c // 2]
    full = st.ren.draw(f, spec, SIZE)
    spec["removed"] = [kk[gone]]
    assert sb.class_spec(spec, st.ds, gone)["show"] is False and spec["classes"][kk[gone]]["show"] is True  # kept for Bring back
    need = st.set_removed(spec["removed"])
    assert need == [] and gone not in st.ds.meshes and gone not in st.ren.actors
    without = st.ren.draw(f, spec, SIZE)
    assert not np.array_equal(full, without)
    st.ds.build_meshes(log=lambda *a: None)
    assert gone not in st.ds.meshes  # never built while removed
    spec["removed"] = []
    need = st.set_removed([])
    assert need == [kk[gone]]
    st.build_structure(kk[gone], log=lambda *a: None)
    again = st.ren.draw(f, spec, SIZE)
    assert np.array_equal(full, again)  # removing and bringing back: the same picture


def test_a_close_up_of_a_removed_structure_is_skipped(st):
    spec = tr.default_spec(st.ds); kk = keys(st); k = sorted(kk)[1]
    spec["shots"].append(sb.focus_shot({"class": kk[k]}, "close"))
    spec["removed"] = [kk[k]]
    plan = sb.build_plan(spec, st.ds)
    assert "removed" in plan.problems[spec["shots"][-1]["id"]]


def test_flips_halves_and_merges_keep_order_removed_and_places(st):
    spec = tr.default_spec(st.ds); kk = keys(st); ids = sorted(kk)
    spec["order"] = [kk[ids[2]]]; spec["removed"] = [kk[ids[3]]]
    spec["shots"][2]["overlay_place"] = {"title": {"x": 0.5, "y": 0.1, "anchor": "top-center"}}
    keep = copy.deepcopy((spec["order"], spec["removed"], spec["shots"][2]["overlay_place"]))
    sb.flip_spec(spec, st.ds.shape, ["x"]); sb.bin_spec(spec, 2, st.ds.shape)
    sb.merge_settings(spec, tr.default_spec(st.ds))
    assert (spec["order"], spec["removed"], spec["shots"][2]["overlay_place"]) == keep


def test_the_project_requires_what_it_uses(st):
    state = dict(sources=[], tomogram_source=None, tomogram_auto=True, segmentation_enabled={})
    spec = tr.default_spec(st.ds); kk = keys(st); k = sorted(kk)[0]
    assert "requires" not in pj.make_project(state, spec)
    spec["order"] = [kk[k]]; spec["removed"] = [kk[k]]
    ov.set_item(spec, "legend", left_out=[kk[k]]); spec["shots"][1]["overlay_place"] = {"legend": {"size": 2.0}}
    assert pj.make_project(state, spec)["requires"] == ["label_places", "legend_order", "removed_structures", "structure_order"]
    ov.set_item(spec, "legend", left_out=[])
    assert "legend_order" not in pj.make_project(state, spec)["requires"]
