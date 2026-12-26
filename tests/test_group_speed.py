"""Fix set 5, batch 3 (E-11, D2): a group's speed reaches flights, pauses on a path and the tomogram's fade."""
import copy

import pytest

import tomoreveal as tr
from tomoreveal import groups as G, storyboard as sb
from test_section_fade import ds, frames, still  # noqa: F401 (fixture)


def lengths(spec, ds):
    """{(part, phase, k): frames} of the plan's segments."""
    out = {}
    for sg in sb.build_plan(copy.deepcopy(spec), ds).segments:
        k = (sg["part"], sg["phase"]); out.setdefault(k, []).append(sg["count"])
    return out


def path(**kw):
    wps = [dict(point=[20.0 + 60 * i, 30.0 + 40 * (i % 2), 20.0], **w) for i, w in enumerate(kw.pop("wps", [{}, {}, {}, {}]))]
    return sb.new_part("path", source=dict(kind="points", items=[]), waypoints=wps, seconds=6.0, **kw)


def movies(ds):
    key = ds.key_of(next(iter(ds.meshes))); focus = lambda **kw: dict(sb.focus_shot({"class": key}, "c"), **kw)
    view = lambda az, t=40.0: {"tilt": t, "az": az, "zoom": 1.0}
    return {
        "overviews": [still(transition=None, view=view(0)), still(transition=None, auto_flight=True, view=view(150, 10))],
        "close-ups": [still(), focus(), focus(motion="none"), still(transition=None)],
        "slides": [still(), focus(), sb.new_part("slide", **{"from": "first", "to": "last"}, seconds=3.0, pause_before=0.6, pause_after=0.8)],
        "side slide": [focus(), sb.new_part("slide", slice_axis="x", **{"from": "first", "to": "last"}, seconds=3.0)],
        "a hold with a view": [still(), sb.new_part("hold", seconds=2.0, view=view(70))],
        "paths": [still(), path(interp=2, auto_flight=True, wps=[{}, {"pause": 1.0}, {"seconds": 2.0}, {"pause": 0.4}]), still(transition=None, view=view(100))],
        "an older path": [still(), path(wps=[{}, {"pause": 1.0}, {}, {"pause": 0.4}])],
        "cards": [sb.new_part("card", seconds=3.0), still()],
    }


@pytest.mark.parametrize("name", ["overviews", "close-ups", "slides", "side slide", "a hold with a view", "paths", "an older path", "cards"])
@pytest.mark.parametrize("speed", [2.0, 0.5])
def test_every_piece_follows_the_speed(ds, name, speed):
    spec = tr.default_spec(ds); spec["return_to_overview"] = False; spec["shots"] = movies(ds)[name]; plain = lengths(spec, ds)
    G.new_group(spec, spec["shots"][0]["id"], spec["shots"][-1]["id"], speed); got = lengths(spec, ds)
    assert set(got) == set(plain)
    pauses = sum(1 for p in spec["shots"] for w in p.get("waypoints") or [] if w.get("pause"))
    for k, ns in plain.items():
        assert len(got[k]) == len(ns)
        for a, b in zip(ns, got[k]):
            assert abs(b - a / speed) <= 1 + (pauses if k[1] == "main" else 0), (k, a, b)


def test_a_time_per_stretch_keeps_its_share(ds):
    spec = tr.default_spec(ds); p = path(interp=2, wps=[{}, {"seconds": 1.0}, {}, {}]); spec["shots"] = [still(), p]
    at = lambda: [f["pose"]["c"] for f in frames(spec, ds) if f.get("part") == p["id"] and f["phase"] == "main"]
    a = at(); G.new_group(spec, p["id"], p["id"], 2.0); b = at()
    ends = lambda q: next(i for i, c in enumerate(q) if c[0] > 139.0) / (len(q) - 1)
    assert abs(ends(a) - ends(b)) < 0.03


@pytest.mark.parametrize("tomo", [None, dict(mode="hidden", opacity=0.0, fade=1.0), dict(mode="hidden", opacity=0.0, whole=True)])
def test_the_tomograms_fade(ds, tomo):
    spec = tr.default_spec(ds); p = still(seconds=3.0)
    if tomo is None:
        p["tomogram"] = {"mode": "hidden"}
    else:
        p["tomogram"] = tomo
    spec["shots"] = [still(), p]
    fading = lambda: sum(0.0 < f["slice"] < 1.0 for f in frames(spec, ds)); a = fading(); assert a > 5
    G.new_group(spec, p["id"], p["id"], 2.0); assert abs(fading() - a / 2) <= 1
    assert "fade" not in p["tomogram"] or p["tomogram"]["fade"] == (tomo or {}).get("fade", 0.5)  # (the part keeps its own)


def test_the_flight_back_at_the_end_keeps_its_speed(ds):
    spec = tr.default_spec(ds); key = ds.key_of(next(iter(ds.meshes))); spec["shots"] = [still(), sb.focus_shot({"class": key}, "c")]
    tail = lambda: [sg["count"] for sg in sb.build_plan(copy.deepcopy(spec), ds).segments][-2:]
    a = tail(); G.new_group(spec, spec["shots"][0]["id"], spec["shots"][1]["id"], 2.0); assert tail() == a


def test_a_movie_without_groups_does_not_change(ds):
    spec = tr.default_spec(ds); spec["shots"] = movies(ds)["overviews"]
    assert G.with_speeds(spec) is spec
