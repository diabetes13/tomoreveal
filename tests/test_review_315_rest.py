"""The last open findings of REVIEW-3.15.md: 4 (the ink wobble stays on the structures) and 7 (the faces of fills are made
again only when something about them changed; the look table in a module of its own)."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import fills as F, look as lk, paint, storyboard as sb

SIZE = (540, 540)  # (square: turned a quarter, the picture has the same shape)


def _spec(ds, look):
    spec = tr.default_spec(ds); lk.apply_look(spec, look)
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="")
    return spec


def _ink(studio, wobble, az):
    """The outlines alone, seen from straight above and turned by az: True where there is ink."""
    ds, ren = studio.ds, studio.ren; spec = _spec(ds, "painted")
    lk.set_look(spec, granulation=0.0, edge_pool=0.0, paper=0.0, depth_fade="off", shadow="none", outline_colour="black",
                outline_wobble=wobble, palette="own", glass=False, band_hue=0.0, shading="flat")
    spec["view"].update(tilt=0.0, az=float(az)); spec["style"]["ortho"] = True
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0)]
    f = dict(sb.build_plan(copy.deepcopy(spec), ds).frames[5], slice=0.0)
    return ren.draw(f, spec, SIZE).astype(int).max(2) < 60


def _same(a, b):
    return (a & b).sum() / max(1, (a | b).sum())


def test_the_ink_wobble_turns_with_the_structures(studio):
    """REVIEW-3.15 4: the thick and thin stretches stood still on the screen and the outlines turned under them."""
    thin = [_ink(studio, 0.0, az) for az in (0, 180)]
    ink = [_ink(studio, 0.7, az) for az in (0, 180)]
    assert _same(thin[0], thin[1][::-1, ::-1]) > 0.97, "the same outlines, half a turn on"
    more = [i & ~t for i, t in zip(ink, thin)]  # (where the wobble makes them thicker)
    assert min(m.sum() for m in more) > 200
    assert _same(more[0], more[1][::-1, ::-1]) > 0.8
    assert _same(more[0], more[1]) < 0.5, "not the same places of the screen"


def test_the_wobble_follows_an_object_that_is_moved(studio):
    ren = studio.ren; _ink(studio, 0.7, 0)
    k, a = next((k, a) for k, a in ren.actors.items() if a.GetVisibility())
    p = np.array([[10.0, 20.0, 30.0]]); still = ren._ink_places(SIZE)
    M = np.eye(4); M[:3, 3] = (7.0, -3.0, 5.0)
    was = a.user_matrix
    try:
        a.user_matrix = M; moved = ren._ink_places(SIZE)
    finally:
        a.user_matrix = was
    assert np.allclose(paint.own_points(p, still.turned.get(id(a))), p)
    assert np.allclose(paint.own_points(p + M[:3, 3], moved.turned[id(a)]), p, atol=1e-4)


def test_the_wobble_is_as_wide_on_the_screen_near_and_far():
    """Its features stay 30-60 px long at any zoom, and change over without a jump."""
    pts = np.random.default_rng(0).random((20000, 3)).astype(np.float32) * 400
    last = None
    for s in np.geomspace(4.0, 32.0, 61):
        v = paint.ink_noise(pts, s)
        assert 0.35 < v.mean() < 0.65 and 0.09 < v.std() < 0.16, s
        if last is not None:
            assert np.abs(v - last).max() < 0.12, s
        last = v
    line = np.zeros((4000, 3), np.float32); line[:, 0] = np.linspace(0, 400, 4000)
    turns = [np.count_nonzero(np.diff(np.sign(paint.ink_noise(line, s) - 0.5))) for s in (4.0, 32.0)]
    assert turns[0] > 4 * turns[1] > 0, "finer when the camera is near"


def test_the_ink_noise_is_the_same_on_the_card(needs_cuda):
    from tomoreveal import gpu_effects
    xp, _ = gpu_effects.modules(True)
    pts = np.random.default_rng(0).random((5000, 3)).astype(np.float32) * 300 - 50
    assert np.abs(xp.asnumpy(paint.ink_noise(xp.asarray(pts), 11.0, xp)) - paint.ink_noise(pts, 11.0)).max() < 1e-4


def test_wide_and_wobbly_outlines_keep_their_colour(studio):
    """Found on the way: outline pixels more than a pixel from their structure were nearly black (dashes along membranes)."""
    ds, ren = studio.ds, studio.ren
    spec = _spec(ds, "painted"); lk.set_look(spec, granulation=0.0, edge_pool=0.0, paper=0.0, depth_fade="off", shadow="none",
                                             outline_wobble=1.0, palette="own", glass=False, shading="flat", outline_outer=2.5)
    for c in ds.classes.values():
        spec["classes"].setdefault(c["key"], {})["color"] = "#ffb0b0"  # (a darker shade of it is still red)
    f = dict(sb.build_plan(copy.deepcopy(spec), ds).frames[-1], slice=0.0)
    im = ren.draw(f, spec, (960, 540)).astype(int)[..., :3]
    line = im.max(2) < 150; assert line.sum() > 500
    assert not (line & (im[..., 0] - im[..., 1] < 15)).any()


def _no_faces(ren):
    for a in getattr(ren, "fill_actors", {}).values():
        ren.pl.remove_actor(a, render=False)
    ren.fill_actors = {}


def _slide(studio, **kw):
    ds = studio.ds; spec = _spec(ds, "classic")
    p = sb.new_part("slide", seconds=2.0, structures="above"); spec["shots"] = [p]
    fs = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == p["id"] and f["phase"] == "main"]
    spec["fills"] = [F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, ds.shape[0] - 1]}, colour="#ff00ff", in_3d="cut", **kw)]
    return spec, fs


@pytest.mark.parametrize("blend", ["tint", "paint"])
def test_a_face_is_made_once_while_nothing_about_it_changes(studio, monkeypatch, blend):
    ren = studio.ren; spec, fs = _slide(studio, blend=blend); f = dict(fs[len(fs) // 2]); made = []
    paint_face = type(ren)._paint_face
    monkeypatch.setattr(type(ren), "_paint_face", lambda self, *a, **k: (made.append(1), paint_face(self, *a, **k))[1])
    a = ren.draw(f, spec, SIZE); n = len(made); assert n
    assert np.array_equal(ren.draw(f, spec, SIZE), a) and len(made) == n

    def again(what):
        """The kept face and one made from nothing give the same picture."""
        kept = ren.draw(f, spec, SIZE)
        assert len(made) > n, what
        _no_faces(ren)
        assert np.array_equal(kept, ren.draw(f, spec, SIZE)), what
        return kept
    spec["fills"][0]["colour"] = "#00ff00"; b = again("colour"); assert not np.array_equal(a, b)
    n = len(made); spec["fills"][0]["opacity"] = 0.3; c = again("opacity"); assert not np.array_equal(b, c)
    n = len(made); f = dict(fs[len(fs) // 2 + 6]); assert not np.array_equal(c, again("another slice"))
    n = len(made); spec["fills"][0]["source"]["z"] = [0, 2]; again("the fill itself")
    spec["fills"] = []; ren.draw(f, spec, SIZE)
    assert not any(x.GetVisibility() for x in ren.fill_actors.values())


def test_a_slide_does_not_leave_a_face_behind_for_every_slice(studio):
    """Each held a whole slice in memory until the window was closed (about 100 MB for a slice of 1000 x 1000)."""
    ren = studio.ren; spec, fs = _slide(studio); _no_faces(ren)
    for f in fs[::4]:
        ren.draw(f, spec, (160, 90))
    assert len({f["k"] for f in fs[::4]}) > 5 and len(ren.fill_actors) <= 2


def test_the_look_table_has_its_own_module():
    from tomoreveal import colour_families, looks_table
    assert lk.LOOK_PRESETS is looks_table.LOOK_PRESETS and lk.STYLE35_DEFAULTS is looks_table.STYLE35_DEFAULTS
    assert not hasattr(lk, "group_families") and colour_families.watercolour((1.0, 0.0, 0.0))
    with open(lk.__file__, encoding="utf-8") as fh:
        assert sum(1 for _ in fh) < 1000
