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
    far = fl.FADE_FAR * float(np.linalg.norm(np.array(ds.shape[::-1], float)))
    for g in main:  # (smoothed over time: only well away from it is nothing hidden)
        d = fl.distance_at(f, b, g["pose"]["pos"]); hide = (g.get("vis") or {}).get(key, 0.0)
        if d >= 2 * far:
            assert hide < 0.05
    # 3.13 fix: no flicker (the coarse map made the amounts jump between frames), and the legend keeps the rows
    for key2 in {kk for g in main for kk in (g.get("vis") or {})}:
        h = [(g.get("vis") or {}).get(key2, 0.0) for g in main]
        assert max(abs(x - y) for x, y in zip(h, h[1:])) < 0.12, key2
    assert all(set(g.get("near") or ()) <= set(g.get("vis") or {}) for g in main) and any(g.get("near") for g in main)


def test_a_fade_still_on_at_the_end_eases_out(ds):
    """3.13 fix: a structure still faded on the fly-through's last frame came back at once in the next part."""
    spec = tr.default_spec(ds); lo, hi = box(ds)
    p = sb.new_part("path", source=dict(kind="points", items=[]), interp=2, seconds=4, fade_near=True,
                    waypoints=fl.flight_points(spec, ds, lo, hi, "top", "middle", "middle", "straight"))
    spec["shots"] = [p, sb.new_part("hold", seconds=2)]
    plan = sb.build_plan(spec, ds); fr = plan.frames
    last = max(i for i, g in enumerate(fr) if g.get("part") == p["id"])
    before = fr[last].get("vis") or {}
    key, v = max(before.items(), key=lambda kv: kv[1])
    assert v > 0.2  # (it ends inside the volume, next to a structure)
    after = [(g.get("vis") or {}).get(key, 0.0) for g in fr[last + 1:last + 1 + round(fl.FADE_EDGE * plan.fps) + 2]]
    assert after[0] > 0.8 * v and after[-1] < 1e-3 and all(x >= y - 1e-9 for x, y in zip(after, after[1:]))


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
