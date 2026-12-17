"""PLAN-3.7 1.4 (R20): showing and removing structures smoothly. While a structure fades out, the soft shadows it casts
on its neighbours, its outline and the picture as a whole change a little each frame, never in one jump."""
import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from tomoreveal.render import Renderer

SIZE = (320, 180)


def hide_in_second_part(ds, look="soft", how="eye"):
    spec = tr.default_spec(ds); lk.apply_look(spec, look); spec["style"].update(legend=False, slice_label=False)
    vesicles = ds.key_of(named(ds, "vesicles"))
    a = sb.new_part("overview", motion="none", seconds=1)
    if how == "eye":
        b = sb.new_part("overview", motion="none", seconds=1); b["each"] = {vesicles: "hide"}
    else:  # a close-up of the membrane that hides the others
        b = sb.focus_shot({"class": ds.key_of(named(ds, "particles"))}, "particles"); b["others"] = {"colour": "keep", "opacity": 0.0}
    spec["shots"] = [a, b]
    return spec


def fade_frames(plan, key):
    """Indices of the frames where the structure is on its way out, with one frame before and after."""
    idx = [i for i, f in enumerate(plan.frames) if 0.0 < (f.get("vis") or {}).get(key, 0.0) < 1.0]
    return list(range(idx[0] - 1, idx[-1] + 2))


def named(ds, name):
    return next(k for k, c in ds.classes.items() if c["name"] == name)


def shading(ren, k):
    return np.asarray(ren.actors[k].mapper.GetInput().point_data["shade_rgb"], float)  # every point of the structure


def smooth_shadows(shade):
    """The structure's brightness changes by less than 3 levels a frame, and no point takes more than a quarter of its
    whole change in one frame (before 3.7 all of it went in the frame where the other structure vanished)."""
    mean_steps = [abs(b.mean() - a.mean()) for a, b in zip(shade, shade[1:])]
    whole = np.abs(shade[-1] - shade[0]).max()
    steps = [np.abs(b - a).max() for a, b in zip(shade, shade[1:])]
    assert whole > 20, whole  # (the shadows really change)
    assert max(mean_steps) < 3.0, mean_steps
    assert max(steps) <= 0.25 * whole, (steps, whole)


@pytest.mark.parametrize("look", ["soft", "classic"])
def test_hiding_a_structure_changes_its_neighbour_a_little_each_frame(studio, look):
    ds = studio.ds; spec = hide_in_second_part(ds, look); plan = sb.build_plan(spec, ds)
    ren = Renderer(ds, headless=True); key = ds.key_of(named(ds, "vesicles")); filaments = named(ds, "filaments")
    frames = fade_frames(plan, key)
    assert len(frames) >= 8
    pics, shade = [], []
    for i in frames:
        f = dict(plan.frames[i], pose=plan.frames[frames[0]]["pose"])  # a still camera: only the fade changes the picture
        pics.append(ren.draw(f, spec, SIZE).astype(float))
        if look == "soft":
            shade.append(shading(ren, filaments))  # the vesicles cast shadows on the filaments
    if shade:
        smooth_shadows(shade)
    jumps = [np.abs(b - a).mean() for a, b in zip(pics, pics[1:])]
    total = np.abs(pics[-1] - pics[0]).mean()
    assert max(jumps) < 0.35 * total + 0.3, (jumps, total)  # no frame takes a large share of the whole change


def test_closeup_hiding_the_others_fades_their_shadows(studio):
    ds = studio.ds; spec = hide_in_second_part(ds, how="closeup"); plan = sb.build_plan(spec, ds)
    ren = Renderer(ds, headless=True)
    pid = spec["shots"][1]["id"]
    idx = [i for i, f in enumerate(plan.frames) if f["part"] == pid and 0.0 < float(f["e"]) < 1.0]
    idx = [i for j, i in enumerate(idx) if i - j == idx[0]]  # the way in only (e also goes down again at the end)
    assert len(idx) >= 6 and plan.frames[idx[-1] + 1]["e"] >= 0.999
    shade = []
    for i in [idx[0] - 1] + idx + [idx[-1] + 1]:
        ren.draw(plan.frames[i], spec, SIZE); shade.append(shading(ren, named(ds, "particles")))
    smooth_shadows(shade)  # the membrane next to the particles goes


def test_presence():
    s = dict(e=0.5, target={"class": "a#1"}, others={"colour": "keep", "opacity": 0.0}, vis={"b#2": 0.25})
    assert lk.presence(s, "b#2") == pytest.approx(0.75 * 0.5)
    assert lk.presence(dict(s, others={"colour": "keep", "opacity": 0.3}, vis={}), "b#2") == 1.0  # see-through, not going
    assert lk.presence(s, "a#1") == 1.0 and lk.presence(dict(s, e=0.0, vis={}), "b#2") == 1.0
