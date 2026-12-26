"""Fix set 5, E-30: one close-up per object from the second half of a split close-up: the camera flies to every object."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import edits, storyboard as sb
from tomoreveal.camera import pose_camera
from test_part_copies import two_objects
from test_section_fade import ds, still  # noqa: F401 (fixture)
from test_split_cuts import split


def plan(spec, ds):
    return sb.build_plan(copy.deepcopy(spec), ds)


def biggest_step(spec, ds, pids):
    """The largest move of the camera from one frame to the next, from the frame before these parts to their last."""
    fr = sb.Framer(ds.shape, 16 / 9, 30.0, False); fs = plan(spec, ds).frames
    at = [i for i, f in enumerate(fs) if f.get("part") in pids]; pos = [np.asarray(pose_camera(fr, f["pose"])[0], float) for f in fs[at[0] - 1:at[-1] + 1]]
    return max(float(np.linalg.norm(b - a)) for a, b in zip(pos, pos[1:]))


def phases(spec, ds, pids):
    return [(sg["phase"], sg["count"]) for sg in plan(spec, ds).segments if sg["part"] in pids]


@pytest.mark.parametrize("motion", ["none", "orbit", "rock"])
@pytest.mark.parametrize("piece", [1, 2])
@pytest.mark.parametrize("transition", [None, 2.0])
def test_the_camera_flies_to_every_object(ds, motion, piece, transition):
    spec = tr.default_spec(ds); spec["return_to_overview"] = False; p = two_objects(ds); p.update(motion=motion, transition=transition)
    spec["shots"] = [still(), p]; pid = split(spec, ds, p["id"], 0.4)
    if piece == 2:  # (the third of three pieces)
        pid = split(spec, ds, pid, 0.5)
    secs = next(q for q in spec["shots"] if q["id"] == pid)["seconds"]
    alone = tr.default_spec(ds); alone["return_to_overview"] = False; w = copy.deepcopy(p); w["seconds"] = secs; alone["shots"] = [still(), w]
    want = edits.closeup_each(alone, w["id"], lambda k: "n"); new = edits.closeup_each(spec, pid, lambda k: "n")
    assert phases(spec, ds, new) == phases(alone, ds, want)  # (as from a close-up that was never split)
    assert [ph for ph, _ in phases(spec, ds, new)] == ["transition", "main"] * 2
    assert biggest_step(spec, ds, new) < 1.5 * biggest_step(alone, ds, want)
    assert all(edits.piece_of(q) is None for q in spec["shots"] if q["id"] in new)
    assert edits.can_join(spec, p["id"]) == (piece == 2)  # (the pieces before it are left alone)


def test_the_first_half_is_made_as_before(ds):
    spec = tr.default_spec(ds); p = two_objects(ds); spec["shots"] = [still(), p]; split(spec, ds, p["id"], 0.4); span = copy.deepcopy(spec["shots"][1]["span"])
    new = edits.closeup_each(spec, p["id"], lambda k: "n")
    assert [q["span"] for q in spec["shots"] if q["id"] in new] == [span, span]
    assert [ph for ph, _ in phases(spec, ds, new)] == ["transition", "main"] * 2
