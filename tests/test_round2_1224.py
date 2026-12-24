"""What the second round of 2026-12-24 found where the night's fixes met: objects that move in new close-ups, arrows at objects
that went, quick cuts of large surfaces, shadows at the tomogram's edge, a project never saved while it is being opened."""
import copy
from types import SimpleNamespace

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, look as lk, models as M, parts as P, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)

SIZE = (480, 270)


def _key(ds, name):
    return next(c["key"] for c in ds.classes.values() if c["name"] == name)


def test_an_object_lifts_in_a_new_closeup_too(studio):
    ds, ren = studio.ds, studio.ren; ves = _key(ds, "vesicles")

    def lifted(others, soft):
        spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); spec["style"].update(legend=False, slice_label=False)
        p = sb.focus_shot({"class": ves, "component": 1}, "", motion="none", seconds=2.0, others=others, zoom=0.5, tilt=70.0)
        p["tomogram"] = dict(mode="hidden", opacity=0.4, fade=0.0)
        if soft:
            p["soft_others"] = True
        p["object_move"] = {"items": [{"structure": ves, "component": 1}], "move": {"kind": "lift"}, "angle": 60.0}
        spec["shots"] = [p]; plan = sb.build_plan(copy.deepcopy(spec), ds); a, n = sb.main_range(plan, p["id"])
        out = []
        for i in (a, a + n // 2):
            img = ren.draw(plan.frames[i], spec, SIZE).astype(int); m = (img[..., 2] - img[..., 0] > 70)  # (its strong blue)
            ys, xs = np.nonzero(m); out.append(np.array([xs.mean(), ys.mean()]) if len(xs) else np.array([0.0, 0.0]))
        return np.linalg.norm(out[1] - out[0])
    plain = lifted({"colour": "keep", "opacity": 1.0}, False); assert plain > 5
    assert lifted({"colour": "grey", "opacity": 0.25}, True) > 0.5 * plain
    assert lifted({"colour": "hide"}, False) > 0.5 * plain


def test_an_arrow_forgets_an_object_that_went_in_an_earlier_part():
    gone = {"items": [["v", 1]], "R": np.eye(3).tolist(), "c": [0, 0, 0], "fade": 1.0}
    other = {"items": [["f", 2]], "R": np.eye(3).tolist(), "c": [0, 0, 0]}
    assert an._still_there({"om": other, "om2": [gone]}, "v", 1, (), (1.0, 1.0, 1.0), (10, 10, 10)) == 0.0
    assert an._still_there({"om": other, "om2": [gone]}, "v", 3, (), (1.0, 1.0, 1.0), (10, 10, 10)) == 1.0


def test_only_the_triangles_a_cut_goes_through_are_cut(studio):
    ren = studio.ren; pv, vtk = ren.pv, ren.vtk; m = pv.Sphere(radius=30, theta_resolution=160, phi_resolution=160); m["v"] = np.arange(m.n_points, dtype=float)
    assert m.n_cells > 20000
    pl = vtk.vtkPlane(); pl.SetOrigin(3, 0, 0); pl.SetNormal(1, 0.3, 0.1); box = vtk.vtkBox(); box.SetBounds(-10, 50, -10, 50, -50, 50)
    both = vtk.vtkImplicitBoolean(); both.SetOperationTypeToIntersection(); both.AddFunction(pl); both.AddFunction(box)
    for fn in (pl, box, both):
        for keep_in in (True, False):
            f = vtk.vtkClipPolyData(); f.SetValue(0.0); f.SetInsideOut(keep_in); f.SetClipFunction(fn); f.SetInputData(m); f.Update(); want = pv.wrap(f.GetOutput())
            got = ren._clipped(m, fn, keep_in)
            assert got.n_cells == want.n_cells and got.area == pytest.approx(want.area, rel=1e-6) and np.allclose(got.bounds, want.bounds)
            assert set(got.point_data.keys()) >= {"Normals", "v"} and len(got["v"]) == got.n_points
    far = vtk.vtkPlane(); far.SetOrigin(500, 0, 0); far.SetNormal(1, 0, 0)
    assert ren._clipped(m, far, True).n_cells == m.n_cells and ren._clipped(m, far, False).n_cells == 0


def test_a_structure_that_runs_out_of_the_tomogram_is_not_dark_at_its_edge():
    pv = pytest.importorskip("pyvista"); lab = np.zeros((24, 60, 60), bool); lab[8:16, :, 20:40] = True
    ds = SimpleNamespace(shape=lab.shape, classes={1: {}}, bbox={1: (slice(0, 24), slice(0, 60), slice(0, 60))}, kept_mask=lambda k, sl: lab[sl], params={}, scores={}, meshes={}, param=lambda *a: 0)
    b = lk.BakedShadows(); b.prepare(ds, [1], "normal")
    pts = np.array([[30.0, y, 16.0] for y in (0.5, 1.0, 30.0, 58.5, 59.0)]); m = pv.PolyData(pts); m.point_data["Normals"] = np.tile([0.0, 0.0, 1.0], (5, 1)).astype(np.float32)
    f = b.factor(m, 0.3); assert f[0] >= f[2] - 0.02 and f[-1] >= f[2] - 0.02


def test_a_model_at_the_edge_is_put_inside_once():
    lo, hi = np.array([-5.0, -5.0, -5.0]), np.array([5.0, 5.0, 5.0]); p = {"centre": [2.0004, 30.0, 30.0], "rot": [1.0, 0.0, 0.0, 0.0]}
    q = M.kept_inside(p, lo, hi, (60, 60, 60)); assert q is not p and M.kept_inside(q, lo, hi, (60, 60, 60)) is q


def test_the_structures_named_by_object():
    spec = {"shots": [{"target": {"class": "a#1", "component": 3}}, {"target": {"class": "b#1"}}, {"object_move": {"items": [{"structure": "c#1", "component": 1}]}}],
            "annotations": [{"anchor": {"structure": "d#1", "component": None}}], "fills": [{"source": {"kind": "between", "a": ["e#1", 2], "b": ["e#1", 4]}}]}
    assert P.object_structures(spec) == {"a#1", "c#1", "e#1"} and P.object_structures(None) == set()


def test_no_save_while_a_project_is_being_opened(window, tmp_path):
    app, win, errors = window; path = tmp_path / "a.tomoreveal"; assert win.project.save_to(str(path)); was = path.read_bytes()
    win.project.pending = SimpleNamespace(data={})
    try:
        assert not win.project.save_to(str(path)) and path.read_bytes() == was and "still being opened" in win.msg_lbl.text()
    finally:
        win.project.pending = None


def test_a_fault_in_the_check_list_never_stops_what_asked_for_the_badges(window, monkeypatch):
    from tomoreveal import gui_guide as gg
    app, win, errors = window; monkeypatch.setattr(win.preflight, "checks", lambda: 1 / 0)
    assert win.STEP_DATA in gg.step_badges(win)
