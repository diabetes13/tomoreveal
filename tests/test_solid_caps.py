"""After PLAN-3.7 (10.4.2): solid cut faces: the inside of what a cut opens drawn in one flat colour, a little darker
than the structure, so the cut reads as a closed face (a hollow structure as a ring)."""
import copy

import numpy as np

import tomoreveal as tr
from tomoreveal import cuts as cm, project as pj
from tomoreveal import storyboard as sb


def test_solid_faces(studio):
    ds, ren = studio.ds, studio.ren
    kv = next(k for k in ds.meshes if ds.classes[k]["name"] == "vesicles"); vk = ds.classes[kv]["key"]
    lo, hi = ds.targets_box({"class": vk}, pad=False)
    c = cm.open_cut("quarter", [vk], lo, hi, [0, -1, 1], ds.shape)
    spec = tr.default_spec(ds); spec["cuts"] = [c]; spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0)]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[5]
    c["cap"] = "pale"; pale = ren.draw(f, spec, (320, 200))
    c["cap"] = "solid"; solid = ren.draw(f, spec, (320, 200))
    inner = ren.inner_actors[kv]; act = ren.actors[kv]; pr = inner.GetProperty()
    col = np.array(act.GetProperty().GetColor())
    assert inner.GetVisibility() and np.allclose(pr.GetColor(), col * ren.CAP_SOLID)
    assert pr.GetAmbient() == 1.0 and pr.GetDiffuse() == 0.0 and pr.GetSpecular() == 0.0  # flat: no shading
    want = np.round(col * ren.CAP_SOLID * 255)
    changed = np.any(solid[..., :3] != pale[..., :3], axis=-1)  # where the opened inside shows
    flat = np.all(np.abs(solid[..., :3].astype(int) - want) <= 3, axis=-1) & changed
    assert changed.sum() > 30 and flat.sum() >= 0.8 * changed.sum(), (changed.sum(), flat.sum())
    # an older version is told, and pale stays as it was
    assert "solid_caps" in pj.requires_of(spec)
    c["cap"] = "pale"; assert "solid_caps" not in pj.requires_of(spec)
    again = ren.draw(f, spec, (320, 200)); assert np.array_equal(again, pale)
