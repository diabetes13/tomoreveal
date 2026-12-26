"""Fix set 5, batch 3 (E-29, found by the batch's closing check): where a turned object rests after two parts moved it."""
import numpy as np

import tomoreveal as tr
from tomoreveal import objects as ob, storyboard as sb
from test_section_fade import ds, frames, still  # noqa: F401 (fixture)
from test_split_cuts import split


def turning(ds, angle, **kw):
    key = ds.key_of(next(iter(ds.meshes)))
    return dict(still(**kw), object_move=dict(ob.new_move([(key, None)], kind="turn"), angle=float(angle)))


def turns(spec, ds, pid):
    return [np.asarray(f["om"]["R"]) for f in frames(spec, ds) if f.get("part") == pid and f.get("om")]


def test_after_a_split_turn_the_object_stays_where_the_whole_turn_ended(ds):
    spec = tr.default_spec(ds); p, z = turning(ds, 90, seconds=2.0), still(); spec["shots"] = [still(), p, z]; whole = turns(spec, ds, z["id"])
    split(spec, ds, p["id"]); got = turns(spec, ds, z["id"]); assert len(got) == len(whole) and np.allclose(got, whole)
    h = sb.new_part("hold", seconds=1.0); spec["shots"].insert(2, h)  # (between the halves: where the first stopped)
    assert np.allclose(turns(spec, ds, h["id"]), turns(spec, ds, p["id"])[-1]) and np.allclose(turns(spec, ds, z["id"]), whole)


def test_after_two_parts_that_turn_it_the_object_stays_as_the_second_left_it(ds):
    spec = tr.default_spec(ds); a, b, m, z = turning(ds, 90), turning(ds, 30), still(), still(); spec["shots"] = [a, m, b, z]
    assert np.allclose(turns(spec, ds, m["id"]), turns(spec, ds, a["id"])[-1])
    assert np.allclose(turns(spec, ds, z["id"]), turns(spec, ds, b["id"])[-1])
