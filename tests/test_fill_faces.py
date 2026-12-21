"""PLAN-looks 10.7: fills are drawn only where they are cut open: a flat face on the slice's reveal plane, a cut with
faces, or a cross-section; never as a surface (above the slice the picture is the same with and without a fill)."""
import copy

import numpy as np

import tomoreveal as tr
from tomoreveal import fills as F, look as lk, section as sec, storyboard as sb

SIZE = (480, 270)


def _spec(ds):
    spec = tr.default_spec(ds); lk.apply_look(spec, "classic")
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="")
    return spec


def _slide_frame(spec, ds):
    p = sb.new_part("slide", seconds=2.0, structures="above"); spec["shots"] = [p]
    fs = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == p["id"] and f["phase"] == "main"]
    f = dict(fs[len(fs) // 2]); assert f.get("reveal")
    return f


def _fg(ren):
    _, zb, _ = ren._id_pass(SIZE)
    from scipy import ndimage as nd
    return nd.binary_erosion(np.asarray(zb) < 0.99999, iterations=2)


def test_a_wash_shows_only_at_the_slice_never_above_it(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds); f = _slide_frame(spec, ds)
    a = ren.draw(f, spec, SIZE).astype(int); fg = _fg(ren)
    spec["fills"] = [F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, ds.shape[0] - 1]}, colour="#ff00ff")]
    b = ren.draw(f, spec, SIZE).astype(int)
    diff = np.abs(a - b).max(-1) > 3
    assert diff.sum() > 500, "the wash shows as a flat face at the slice"
    assert not (diff & fg).any(), "the structures above the slice are drawn exactly as before"
    pink = (b[..., 0] > 200) & (b[..., 1] < 80) & (b[..., 2] > 200)
    assert pink.sum() > 300
    spec["fills"] = []; c = ren.draw(f, spec, SIZE).astype(int)
    assert np.array_equal(a, c) and not any(x.GetVisibility() for x in ren.fill_actors.values())


def test_an_uncut_vesicle_looks_the_same_with_its_fill(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds)
    p = sb.new_part("overview", motion="none", seconds=1.0); spec["shots"] = [p]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[5]
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    a = ren.draw(f, spec, SIZE)
    spec["fills"] = [F.new_fill({"kind": "inside", "structures": [key], "objects": "all"})]
    b = ren.draw(f, spec, SIZE)
    assert np.array_equal(a, b)


def test_a_fill_shows_in_a_cross_section_and_goes_with_its_structure(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds)
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    part, cut = sec.new_section(spec, ds.shape); part["look"] = {}; spec["shots"] = [part]
    f = [x for x in sb.build_plan(copy.deepcopy(spec), ds).frames if x.get("part") == part["id"] and x["phase"] == "main"][3]
    a = ren.draw(f, spec, SIZE).astype(int)
    spec["fills"] = [F.new_fill({"kind": "inside", "structures": [key], "objects": "all"}, colour="#00ff00")]
    b = ren.draw(f, spec, SIZE).astype(int)
    green = (b[..., 1] > 200) & (b[..., 0] < 60) & (b[..., 2] < 60)
    assert green.sum() > 100 and (np.abs(a - b).max(-1) > 3).sum() > 100
    part["each"] = {key: "hide"}  # hidden in this part: its fill goes too
    f2 = [x for x in sb.build_plan(copy.deepcopy(spec), ds).frames if x.get("part") == part["id"] and x["phase"] == "main"][3]
    c = ren.draw(f2, spec, SIZE).astype(int)
    assert ((c[..., 1] > 200) & (c[..., 0] < 60) & (c[..., 2] < 60)).sum() == 0


def test_a_legend_row_only_when_typed_under_its_structure_and_marked_as_an_illustration(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds)
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    k = ds.id_of(key); other = next(kk for kk in ds.classes if kk != k)
    rows = [("vesicles", "#00ff00", 1.0), ("x", "#0000ff", 0.5)]
    spec["fills"] = [F.new_fill({"kind": "inside", "structures": [key], "objects": "all"}, colour="#ff0000")]
    assert ren._fill_legend(spec, rows, [k, other]) == rows
    spec["fills"][0]["legend"] = "lumen"
    got = ren._fill_legend(spec, rows, [k, other])
    assert got[0] == rows[0] and got[2] == rows[1]
    assert got[1][0].strip() == "lumen (illustration)" and got[1][0].startswith(" ") and got[1][1:] == ("#ff0000", 1.0)
    spec["fills"][0]["legend"] = "lumen (illustration)"
    assert ren._fill_legend(spec, rows, [k, other])[1][0].strip() == "lumen (illustration)"
    spec["fills"][0]["on"] = False
    assert ren._fill_legend(spec, rows, [k, other]) == rows


def test_always_draws_the_fill_as_a_surface_and_texture_makes_its_face_uneven(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds); f = _slide_frame(spec, ds)
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    fill = F.new_fill({"kind": "inside", "structures": [key], "objects": "all"}, colour="#ff0000", in_3d="always")
    spec["fills"] = [fill]
    ren.draw(f, spec, SIZE)
    surf = [a for a in ren.fill_surfaces.values() if a.GetVisibility()]
    assert len(surf) == 1 and surf[0].GetMapper().GetInput().GetNumberOfPoints() > 100
    assert np.allclose(surf[0].GetProperty().GetColor(), (1.0, 0.0, 0.0))
    fill["in_3d"] = "cut"; ren.draw(f, spec, SIZE)
    assert not any(a.GetVisibility() for a in ren.fill_surfaces.values())
    wash = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, ds.shape[0] - 1]}, colour="#808080")
    spec["fills"] = [wash]
    pic = ren._face_picture(spec, [wash], 2, float(f["k"]) + 0.5, 1)
    on = pic[..., 3] > 0
    assert on.sum() > 1000 and np.ptp(pic[..., 0][on]) == 0
    wash["texture"] = 0.6
    pic = ren._face_picture(spec, [wash], 2, float(f["k"]) + 0.5, 1)
    assert np.ptp(pic[..., 0][on]) > 10


def test_a_cross_sections_far_face_shows_every_lumen_in_the_slab(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds)
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    part, cut = sec.new_section(spec, ds.shape); part["look"] = {}; spec["shots"] = [part]
    fill = F.new_fill({"kind": "inside", "structures": [key], "objects": "all"})
    spec["fills"] = [fill]
    fr = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == part["id"] and f["phase"] == "main"][3]
    ren.draw(fr, spec, SIZE)
    planes = ren._face_planes(fr)
    near = [p for p in planes if p[3] is None and p[0] == 2]; far = [p for p in planes if p[3] is not None]
    assert len(far) == 1 and far[0][0] == 2
    lo, hi = far[0][3]; assert abs((hi - lo) - sec.depth_of(part)) <= 1
    lo, hi = max(0, lo), min(ds.shape[0], hi)  # (the demo is thinner than the slab)
    m = ren.fill_mask(spec, fill)
    pic = ren._face_picture(spec, [fill], *far[0])
    assert m[lo:hi].any() and np.array_equal(pic[..., 3] > 0, m[lo:hi].any(0))  # every lumen in the slab, from above
