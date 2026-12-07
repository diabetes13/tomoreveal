"""PLAN-3.7 Phase 9.4 (R4): fly-through camera paths. The widest gap, the points of a flight (outside to inside,
straight or curved), fading the structures the camera passes, the project feature, and the window's preset."""
import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import flythrough as fl, project as pj
from tomoreveal import storyboard as sb


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def box(ds):
    nz, ny, nx = ds.shape
    return np.zeros(3), np.array([nx - 1, ny - 1, nz - 1], float)


def room_along(ds, spec, P, e, L):
    keys = fl.shown_keys(spec, ds); b = fl._step(ds.shape)
    fields = [fl.structure_field(ds, k, b)[0] for k in keys]
    return min(fl.distance_at(f, b, P + e * t) for f in fields for t in np.linspace(0, L, 25))


@pytest.mark.parametrize("start", ["front", "side", "top"])
def test_the_widest_gap_has_more_room_than_the_middle(ds, start):
    spec = tr.default_spec(ds); lo, hi = box(ds)
    G = fl.widest_gap(spec, ds, lo, hi, start, "middle")
    a = fl.AXIS[start]; e = fl.DIRS[start]; L = 0.5 * (hi[a] - lo[a])
    M = (lo + hi) / 2; M[a] = hi[a] if start == "top" else lo[a]
    assert np.all(G >= lo - 1e-6) and np.all(G <= hi + 1e-6)
    assert room_along(ds, spec, G, e, L) >= room_along(ds, spec, M, e, L) - 1e-6


def test_a_flight_starts_outside_and_ends_inside_or_out(ds):
    spec = tr.default_spec(ds); lo, hi = box(ds)
    inside = lambda P: bool(np.all(np.asarray(P) >= lo) and np.all(np.asarray(P) <= hi))
    w = fl.flight_points(spec, ds, lo, hi, "front", "gap", "middle", "curve")
    assert not inside(w[0]["pos"]) and inside(w[-1]["pos"])
    assert w[0]["pos"][2] > w[2]["pos"][2]  # a gentle curve comes down into the gap
    w2 = fl.flight_points(spec, ds, lo, hi, "side", "middle", "out", "straight")
    assert not inside(w2[0]["pos"]) and not inside(w2[-1]["pos"])
    P = np.array([q["pos"] for q in w2]); d = P - P[0]
    assert np.allclose(d[:, 1:], 0.0, atol=1e-6)  # one straight line along X
    for q in w2:  # every point looks ahead
        assert (np.asarray(q["focal"]) - q["pos"])[0] > 0


def test_a_flight_plays_as_a_path_through_points(ds):
    spec = tr.default_spec(ds); lo, hi = box(ds)
    p = sb.new_part("path", source=dict(kind="points", items=[]), interp=2, seconds=4,
                    waypoints=fl.flight_points(spec, ds, lo, hi))
    spec["shots"].append(p); plan = sb.build_plan(spec, ds)
    assert p["id"] not in plan.problems
    a, n = sb.main_range(plan, p["id"]); ys = [plan.frames[i]["pose"]["pos"][1] for i in range(a, a + n)]
    assert ys[0] < lo[1] < ys[-1]  # it flies in through the front face


def test_structures_fade_while_the_camera_passes_close(ds):
    spec = tr.default_spec(ds); lo, hi = box(ds)
    p = sb.new_part("path", source=dict(kind="points", items=[]), interp=2, seconds=4,
                    waypoints=fl.flight_points(spec, ds, lo, hi, "top", "middle", "out", "straight"))
    spec["shots"].append(p)
    plain = sb.build_plan(spec, ds)
    assert not any(f.get("vis") for f in plain.frames)  # without the option: nothing fades
    p["fade_near"] = True; plan = sb.build_plan(spec, ds)
    a, n = sb.main_range(plan, p["id"]); main = plan.frames[a:a + n]
    assert any(max((f.get("vis") or {0: 0}).values()) > 0.99 for f in main)  # gone while the camera is inside one
    assert not main[0].get("vis")  # far outside: nothing fades
    assert not any(f.get("vis") for f in plan.frames[:a])  # other parts are unchanged
    k = next(iter(ds.meshes)); key = ds.key_of(k); f, b = fl.structure_field(ds, k)
    for g in main:
        d = fl.distance_at(f, b, g["pose"]["pos"]); hide = (g.get("vis") or {}).get(key, 0.0)
        far = fl.FADE_FAR * float(np.linalg.norm(np.array(ds.shape[::-1], float)))
        assert (hide == 0.0) == (d >= far - 1e-6) or hide < 1e-3


def test_a_project_that_fades_requires_it(ds):
    spec = tr.default_spec(ds)
    spec["shots"].append(sb.new_part("path", source=dict(kind="points", items=[]), fade_near=True))
    assert "fade_near" in pj.requires_of(spec)


# ---------------------------------------------------------------- the window
QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_the_fly_through_preset_in_the_window(window, monkeypatch):
    app, win, errors = window
    import tomoreveal.gui_movie as gm
    monkeypatch.setattr(gm, "ask_flythrough", lambda w: dict(start="side", through="gap", end="out", path="curve", seconds=6.0, fade=True))
    n = len(win.spec["shots"]); n0 = win.editor.history.pos
    win.editor.add_flythrough(None); pump(app)
    assert len(win.spec["shots"]) == n + 1 and win.editor.history.pos == n0 + 1
    p = next(q for q in win.spec["shots"] if q.get("fly"))
    assert p["type"] == "path" and p["fade_near"] and p["seconds"] == 6.0 and len(p["waypoints"]) >= 5
    monkeypatch.setattr(gm, "ask_flythrough", lambda w: None)  # Cancel: nothing added
    win.editor.add_flythrough(None); pump(app)
    assert len(win.spec["shots"]) == n + 1
    win.editor.undo(); pump(app)
    assert len(win.spec["shots"]) == n
    assert not errors, errors
