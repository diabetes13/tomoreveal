"""2026-12-24: faults found in whole movies of three real sessions (fills, close-ups, cuts, models), on the demo data."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import fills as F, look as lk, storyboard as sb

SIZE = (480, 270)


def _spec(ds, look="classic"):
    spec = tr.default_spec(ds); lk.apply_look(spec, look)
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="", bg="#ffffff")
    return spec


def _key(ds, name):
    return next(c["key"] for c in ds.classes.values() if c["name"] == name)


# ---- 1: clouds with smooth edges (VTK's volume mapper and its smoothing pass do not go together)
def _frames(spec, ds):
    P = sb.build_plan(copy.deepcopy(spec), ds); main = lambda i: [f for f in P.frames if f["part"] == spec["shots"][i]["id"] and f["phase"] == "main"]
    return main(0)[len(main(0)) // 2], main(1)[len(main(1)) // 2], main(2)[3]


@pytest.mark.parametrize("kind", ["around", "inside"])
def test_no_cloud_shows_before_the_reveal_with_smooth_edges(studio, kind):
    ds, ren = studio.ds, studio.ren; spec = _spec(ds); sweep, _reveal, over = _frames(spec, ds)
    a = ren.draw(sweep, spec, SIZE, aa=True).astype(int)
    spec["fills"] = [F.new_around(spec, ds) if kind == "around" else
                     F.new_fill({"kind": "inside", "structures": [_key(ds, "vesicles")], "objects": "all"})]
    for before in (None, over, sweep):  # (the picture also depended on the one drawn before it)
        if before is not None:
            ren.draw(before, spec, SIZE, aa=True)
        b = ren.draw(sweep, spec, SIZE, aa=True).astype(int)
        assert np.abs(b - a).max() <= 1, "a fill is not shown while the structures are not"


@pytest.mark.parametrize("which", [1, 2])
def test_a_cloud_with_smooth_edges_is_the_cloud_drawn_large(studio, which):
    ds, ren = studio.ds, studio.ren; spec = _spec(ds); fr = _frames(spec, ds)[which]
    spec["fills"] = [F.new_around(spec, ds)]; W, H = SIZE
    big = ren.draw(fr, spec, (W * 2, H * 2)).astype(float).reshape(H, 2, W, 2, 3).mean((1, 3))
    b = ren.draw(fr, spec, SIZE, aa=True).astype(float)
    far = np.abs(b - big).max(2) > 30
    assert far.mean() < 0.02, f"{far.mean():.1%} of the picture is not as it should be"
    assert np.array_equal(ren.draw(fr, spec, SIZE, aa=True), b.astype(np.uint8)), "drawn again: the same picture"
    assert ren.scene_depth().shape == (H, W)


# ---- 6: a close-up's faded others are one faint layer, however many surfaces lie in front of each other
def _closeup(ds, soft, opacity=0.25):
    spec = _spec(ds, "soft"); p = sb.focus_shot({"class": _key(ds, "vesicles")}, "", motion="none", seconds=1.0, tilt=50.0,
                                                 others={"colour": "grey", "opacity": opacity})
    if soft:
        p["soft_others"] = True
    spec["shots"] = [p]; P = sb.build_plan(copy.deepcopy(spec), ds)
    return spec, [f for f in P.frames if f["phase"] == "main"][3]


def test_faded_others_never_add_up_to_black(studio):
    ds, ren = studio.ds, studio.ren; spec, fr = _closeup(ds, True)
    img = ren.draw(fr, spec, SIZE, annotate=False).astype(int)
    alone = ren.draw(dict(fr, others={"colour": "hide", "opacity": 1.0}), spec, SIZE, annotate=False).astype(int)
    empty = alone.min(2) > 250  # (white background behind the others, or nothing)
    seen = empty & (img.min(2) < 250)
    assert seen.sum() > 500, "the others are there, faintly"
    assert img[seen].min() > 170, "25 % of dark grey on white is a pale grey, also where many surfaces overlap"
    old = ren.draw(_closeup(ds, False)[1], _closeup(ds, False)[0], SIZE, annotate=False).astype(int)
    assert old[seen].min() < 120, "an older close-up is drawn as before (its surfaces add up)"


def test_faded_others_come_and_go_smoothly_and_can_be_clicked(studio):
    ds, ren = studio.ds, studio.ren; spec, fr = _closeup(ds, True)
    full = ren.draw(dict(fr, e=0.0), spec, SIZE, annotate=False).astype(int)
    first = ren.draw(dict(fr, e=0.01), spec, SIZE, annotate=False).astype(int)
    assert np.abs(first - full).mean() < 2.0
    img = ren.draw(fr, spec, SIZE)
    a = next(a for k, a in ren.actors.items() if ds.classes[k]["name"] != "vesicles" and not ds.classes[k].get("background"))
    assert a.GetVisibility() and a.GetProperty().GetOpacity() < 0.3
    assert img.shape == (SIZE[1], SIZE[0], 3) and ren._under is None and not ren._scene_only


# ---- 3: the inside of a vesicle whose ring is closed in some slices only
def _broken_vesicle():
    """A round vesicle, 24 slices; its ring is closed in 3 slices, has a small gap in half of the others and a wide one
    (a sixth of the way round) in the rest. A small closed vesicle touches it."""
    z, y, x = np.ogrid[:24, :70, :110]; r = np.hypot(y - 35, x - 35); ring = np.broadcast_to((r > 24) & (r < 27), (24, 70, 110)).copy()
    a = np.degrees(np.arctan2(y - 35, x - 35))[0]
    for i in range(24):
        if i not in (5, 12, 13):
            ring[i] &= ~(np.abs(a - 180) < 6) & ~(np.abs(a + 180) < 6) if i % 2 else ~(np.abs(a - 90) < 30)
    r2 = np.hypot(y - 35, x - 72); small = np.broadcast_to((r2 > 7) & (r2 < 11), ring.shape)
    return ring | small, np.broadcast_to(r < 23, ring.shape), np.broadcast_to(r > 28, ring.shape) & ~np.broadcast_to(r2 < 11, ring.shape)


def test_a_vesicle_is_filled_in_every_slice_not_only_where_its_ring_closes():
    obj, lumen, outside = _broken_vesicle()
    old, how = F.inside_object(obj, ~obj, 4.0, 16.0, True)
    assert how == "slices" and sum(old[z][lumen[z]].mean() > 0.9 for z in range(24)) <= 3, "older fills: as before"
    m, how = F.inside_object(obj, ~obj, 4.0, 16.0, True, even=True)
    share = [m[z][lumen[z]].mean() for z in range(24)]
    assert min(share[1:]) > 0.85, [round(float(v), 2) for v in share]
    assert (m & outside).sum() < 0.01 * m.sum(), "nothing leaks out"


def test_new_fills_are_even_and_say_what_is_filled_in_part():
    f = F.new_fill({"kind": "inside", "structures": ["a"], "objects": "all"}); assert f["even"] is True
    old = {k: v for k, v in f.items() if k != "even"}
    assert F.compute_key(old, "d") != F.compute_key(f, "d"), "an older project keeps its own fill"
    assert F.summary({"slices": 5, "none": 1, "partly": 2}) == "5 objects filled (2 only in part), 1 not"
    assert F.summary({"slices": 5, "none": 1}) == "5 objects filled, 1 not"


# ---- 4: a cut that is on in some parts only comes and goes along the flight
def _cut_movie(ds, soft=True, flight=True):
    from tomoreveal import cuts as cm
    spec = _spec(ds); a = sb.new_part("overview", motion="none", seconds=1.0, transition=1.0); b = sb.new_part("overview", motion="none", seconds=1.0, transition=1.0)
    c2 = sb.new_part("overview", motion="none", seconds=1.0, transition=1.0); spec["shots"] = [a, b, c2]
    if flight:
        b["view"] = dict(tilt=60.0, az=20.0, zoom=1.0)
    c = cm.new_cut("half", ds.shape); c["only_in"] = [b["id"]]; spec["cuts"] = [c]
    if not soft:
        c.pop("soft")
    return spec, sb.build_plan(copy.deepcopy(spec), ds).frames


@pytest.mark.parametrize("flight", [True, False])
def test_a_cut_of_one_part_fades_in_and_out(studio, flight):
    ds, ren = studio.ds, studio.ren; spec, fr = _cut_movie(ds, flight=flight)
    pid = spec["shots"][1]["id"]; first = next(i for i, f in enumerate(fr) if f["part"] == pid)
    out = next(i for i, f in enumerate(fr) if f["part"] == spec["shots"][2]["id"])
    for i in (first, out):
        im = {j: ren.draw(fr[j], spec, SIZE).astype(int) for j in range(i - 1, i + 2)}
        assert np.abs(im[i] - im[i - 1]).mean() < 2.0, "no jump"
        q = [f["cutm"] for f in fr[i:] if f["part"] == fr[i]["part"] and f.get("cutfrom") is not None]
        assert len(q) > 10 and q == sorted(q) and q[0] < 0.03 and q[-1] > 0.9
    assert "cutfrom" not in fr[-1] and "cutfrom" not in fr[out - 1]
    assert len({sb.state_key(f) for f in fr[first:first + 10]}) == 10
    old = _cut_movie(ds, soft=False)[1]; assert not any("cutfrom" in f for f in old), "an older cut: as before"


# ---- 5: zooming into a model of one filament, among the others of the same structure
def test_the_zoom_into_a_model_does_not_look_through_another_filament():
    from types import SimpleNamespace
    from tomoreveal import flythrough as fl
    m = np.zeros((60, 120, 120), bool)
    m[8:12, :, 58:62] = True      # the filament the model is in, along y
    m[34:44, :, 40:80] = True     # a thick one right above it, of the same structure
    ds = SimpleNamespace(shape=m.shape, meshes={1: object()}, scores={}, _labels={1: ("m",)}, bbox={1: (slice(0, 60), slice(0, 120), slice(0, 120))},
                         mask=lambda k, sl: m[sl], key_of=lambda k: "f", classes={1: dict(key="f", name="filaments")})
    spec = {"classes": {"f": {"show": True}}}; fr = sb.Framer(m.shape, 16 / 9, 30.0, False); C = np.array([60.0, 60.0, 10.0])

    def hits(t, a):
        d = np.asarray(fr.axes(t, a)[0], float); P = [np.rint(C + d * s).astype(int) for s in np.arange(16, 100, 0.5)]
        return sum(bool(m[z, y, x]) for x, y, z in P if 0 <= z < 60 and 0 <= y < 120 and 0 <= x < 120)
    old = fl.clear_view(spec, ds, fr, C, {"f"}, (20.0, 0.0), 100.0)
    assert old[:2] == (20.0, 0.0) and hits(*old[:2]) > 0
    t, a, n = fl.clear_view(spec, ds, fr, C, {"f"}, (20.0, 0.0), 100.0, beyond={"f"}, size=16.0)
    assert n == 0 and hits(t, a) == 0


# ---- 8 and the smaller ones
def test_the_methods_say_a_model_was_fitted_and_how_it_was_drawn_close_up():
    from types import SimpleNamespace
    from tomoreveal import methods, models as M
    m = dict(M.new_model("/x/filament.pdb"), look={"draw": "surface", "resolution": 2.0, "close": "cartoon"})
    fit = dict(structure="f#1", name="Flagella", fits=[{"match": 0.59, "inside": 0.61}], chosen=0, moved=False)
    m["place"] = dict(centre=[1, 2, 3], rot=[1, 0, 0, 0], fit=fit)
    spec = {"models": [m], "classes": {"f#1": {"name": "Flagella"}}}; ds = SimpleNamespace(shape=(20, 40, 40), classes={1: dict(key=M.key_of(m), kind="model")})
    s = methods._model_words(spec, ds)[0]
    assert "fitted into one object of Flagella" in s and "61 % of the model lies inside it" in s and "by hand" not in s
    assert "from close up as a cartoon (ribbons)" in s
    fit["moved"] = True; assert "then moved by hand" in methods._model_words(spec, ds)[0]
    m["place"].pop("fit"); assert methods._model_words(spec, ds)[0].endswith(", placed.")  # (how is not known: no mark of a fit)


def test_a_leaving_legend_row_is_gone_before_the_next_one_slides_up(studio, monkeypatch):
    from tomoreveal import overlays as ov
    ds, ren = studio.ds, studio.ren; spec = _spec(ds); ov.set_item(spec, "legend", show=True, fixed=True, empty_rows="close")
    key = _key(ds, "vesicles"); fr = _frames(spec, ds)[2]; seen = []; real = ov.Painter.legend
    monkeypatch.setattr(ov.Painter, "legend", lambda self, item, rows, shown: (seen.append(rows), real(self, item, rows, shown))[1])
    for h in np.linspace(0, 1, 21):
        ren.draw(dict(fr, vis={key: float(h)}), spec, SIZE)
        r = next(r for r in seen[-1] if r[0] == "vesicles")
        assert r[2] <= 0.002 or r[3] >= 0.999, "seen only while it has its whole place"
    assert seen[0] and next(r for r in seen[0] if r[0] == "vesicles")[2:] == (1.0, 1.0) and next(r for r in seen[-1] if r[0] == "vesicles")[3] == 0.0


def test_outlines_come_and_go_at_each_structures_own_pace(studio):
    ds, ren = studio.ds, studio.ren; spec = _spec(ds, "soft"); fr = _frames(spec, ds)[2]; fr["slice"] = 0.0
    ks = [c["key"] for k, c in ds.classes.items() if k in ren.actors and not c.get("background")][:2]
    end = ren.draw(dict(fr, vis={ks[0]: 1.0, ks[1]: 0.01}), spec, SIZE, annotate=False).astype(int)
    last = ren.draw(dict(fr, vis={ks[0]: 0.99, ks[1]: 0.01}), spec, SIZE, annotate=False).astype(int)
    assert np.abs(end - last).max() < 25, "what is almost gone does not take half of the outlines of what has come"


def test_greyed_structures_do_not_keep_coloured_insides(studio):
    ds, ren = studio.ds, studio.ren; ves = _key(ds, "vesicles"); other = next(c["key"] for k, c in ds.classes.items() if k in ren.actors and c["key"] != ves and not c.get("background"))
    f = F.new_fill({"kind": "inside", "structures": [ves], "objects": "all"}, colour="#ff8800")
    for target, soft, grey in ((other, True, True), (ves, True, False), (other, False, False)):
        spec = _spec(ds, "soft"); p = sb.focus_shot({"class": target}, "", motion="none", seconds=1.0, others={"colour": "grey", "opacity": 0.25})
        if soft:
            p["soft_others"] = True
        spec["shots"] = [p]; spec["fills"] = [f]
        ren.draw([q for q in sb.build_plan(copy.deepcopy(spec), ds).frames if q["phase"] == "main"][3], spec, SIZE)
        r, g, b = lk_hex(ren._fill_now(spec, f, F.tint_colour))
        assert (max(r, g, b) - min(r, g, b) < 0.02) == grey, (target, soft)


def lk_hex(h):
    from tomoreveal.common import hex2rgb
    return hex2rgb(h)


def test_a_new_arrows_words_have_a_plate_behind_them(studio):
    from tomoreveal import annotations as an
    ds, ren = studio.ds, studio.ren; spec = _spec(ds, "soft"); fr = _frames(spec, ds)[2]
    a = an.new_arrow([d / 2 for d in ds.shape[::-1]], label="a vesicle"); assert a["style"]["label_box"] is True
    pics = []
    for box in (True, False):
        a["style"]["label_box"] = box; spec["annotations"] = [a]
        pics.append(ren.draw([q for q in sb.build_plan(copy.deepcopy(spec), ds).frames if q.get("ann")][20], spec, SIZE).astype(int))
    x0, y0, x1, y1 = (int(v) for v in ren.last_rects[f"anntail:{a['id']}"]["box"])
    d = np.abs(pics[0] - pics[1]).max(2); inside = d[y0:y1, x0:x1]
    assert (inside > 5).mean() > 0.2 and (d > 5).sum() < 3 * (inside > 5).sum()
