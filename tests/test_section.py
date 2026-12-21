"""PLAN-looks 8.4 / 8.5: the painted cross-section, a part setting for any look: a slab cut seen face on, nearly flat
(a narrow field of view), its cut faces painted a little lighter than the structure, membranes solid so their cut is a
band, and only `depth` voxels behind the cut shown, fading into the paper."""
import copy
import math

import numpy as np

import tomoreveal as tr
from tomoreveal import cuts as cm, look as lk, project, section as sec, storyboard as sb
from tomoreveal.camera import frame_axes
from tomoreveal.storyboard import Framer

SIZE = (480, 270)
from test_surface_styles import data  # noqa: E402,F401 (fixture)


def _spec(ds):
    spec = tr.default_spec(ds)
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="")
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0)]
    return spec


def _main(plan, pid):
    return [f for f in plan.frames if f.get("part") == pid and f["phase"] == "main"]


def test_a_new_section_is_a_slab_cut_seen_from_above_in_its_own_part(data):
    spec = _spec(data)
    part, cut = sec.new_section(spec, data.shape)
    assert part["type"] == "hold" and sec.section_of(part)["cut"] == cut["id"] and sec.depth_of(part) == sec.DEPTH
    assert cut["shape"] == "slab" and cut["cap"] == "painted" and cut["only_in"] == [part["id"]]
    assert cut["width"] == sec.DEPTH and cm.find(spec, cut["id"]) is cut
    assert part["look"]["style"] == "painted" and part["look"]["membranes"] == "own"
    assert part["view"]["tilt"] == 0.0 and part["tomogram"]["mode"] == "hidden"
    spec["shots"].append(part); assert "section" in project.requires_of(spec)
    sec.set_depth(spec, part, 12.0)
    assert sec.depth_of(part) == 12.0 and cut["width"] == 12.0


def test_its_frames_are_nearly_flat_and_fade_over_the_depth_behind_the_cut(data):
    spec = _spec(data)
    part, cut = sec.new_section(spec, data.shape); spec["shots"].append(part)
    plan = sb.build_plan(copy.deepcopy(spec), data)
    fs = _main(plan, part["id"]); assert fs
    style = spec["style"]; fr = Framer(data.shape, 16 / 9, float(style.get("fov", 30)), bool(style.get("ortho", False)))
    for f in fs[:: max(1, len(fs) // 4)]:
        p = f["pose"]; assert p["fov"] == sec.FOV
        cam, d, up, right = frame_axes(fr, p)
        n = cm.normal_of(cut); m = cm.point_of(cut, data.shape); w = float(cut["width"])
        t = sorted(float(((m + s * n * w / 2) - cam) @ n) / float(d @ n) for s in (-1, 1))
        assert np.allclose(f["dr"], t, atol=0.5)
    ov = _main(plan, spec["shots"][0]["id"])[0]["pose"]  # the same size in the picture as an ordinary view
    q = fs[0]["pose"]
    assert math.isclose(q["dist"] * math.tan(math.radians(q["fov"]) / 2),
                        ov["dist"] * math.tan(math.radians(fr.fov) / 2), rel_tol=0.25)
    plain = sb.build_plan(copy.deepcopy(_spec(data)), data)  # a movie without it: no narrow view, no change
    assert all("fov" not in f["pose"] for f in plain.frames)


def test_the_cut_faces_are_painted_lighter_and_membranes_cut_as_bands(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds); lk.apply_look(spec, "soft")
    part, cut = sec.new_section(spec, ds.shape); spec["shots"].append(part)
    plan = sb.build_plan(copy.deepcopy(spec), ds); f = _main(plan, part["id"])[3]
    ren.draw(f, spec, SIZE)
    inner = {k: a for k, a in ren.inner_actors.items() if a.GetVisibility()}
    assert inner, "the cut opens structures"
    for k, a in inner.items():
        own = np.array(ren.actors[k if not isinstance(k, tuple) else k[0]].GetProperty().GetColor())
        cap = np.array(a.GetProperty().GetColor())
        assert cap.sum() > own.sum() and a.GetProperty().GetAmbient() == 1.0
    mem = [k for k in ren.actors if lk.is_membrane(spec, ds.classes[k]["key"], ds.classes[k]["name"])]
    assert mem and all(ren.actors[k].GetProperty().GetOpacity() >= 0.999 for k in mem if ren.actors[k].GetVisibility())


def test_only_the_depth_behind_the_cut_is_drawn_and_cut_faces_get_ink(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds)
    part, cut = sec.new_section(spec, ds.shape); spec["shots"].append(part)
    plan = sb.build_plan(copy.deepcopy(spec), ds); f = _main(plan, part["id"])[3]
    img = ren.draw(f, spec, SIZE)
    cam = ren.pl.renderer.GetActiveCamera(); n, far = cam.GetClippingRange()
    zb = np.asarray(ren.scene_depth()); fg = zb < 0.99999
    lin = 2.0 * n * far / (far + n - (2.0 * zb - 1.0) * (far - n))
    assert fg.sum() > 200
    lo, hi = f["dr"]
    assert lin[fg].min() > lo - 2.0 and lin[fg].max() < hi + 2.0
    from tomoreveal.paint import shape_edges
    idimg, zb2, _ = ren._id_pass(SIZE); idimg = np.asarray(idimg); bg = np.asarray(zb2) >= 0.99999
    e = shape_edges(idimg, bg, np)
    inside = ~bg & ~e
    assert img[..., :3][e].mean() < img[..., :3][inside].mean() - 10  # ink round the cut faces


def test_depth_scales_with_half_size(data):
    spec = _spec(data)
    part, cut = sec.new_section(spec, data.shape); spec["shots"].append(part)
    from tomoreveal.parts import bin_spec
    bin_spec(spec, 0.5)
    assert sec.depth_of(part) == sec.DEPTH / 2


def test_a_painted_part_counts_as_painted_for_the_model_hint(data):
    from tomoreveal.gui_paint import painted_anywhere
    spec = _spec(data); lk.apply_look(spec, "soft")
    assert not painted_anywhere(spec)
    part, _ = sec.new_section(spec, data.shape); spec["shots"].append(part)
    assert painted_anywhere(spec)
