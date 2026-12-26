"""Plan fix3, P-16 (D18): a model stays in its object, standing or lying as before, when the volume is flipped; flipping back is
exact; a fitted model counts as placed while the volume is a mirror image."""
import copy
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M, orient, project as pj, storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

SIZE = (120.0, 60.0, 30.0); SHAPE = (60, 200, 200)


def box(path, size=SIZE, seed=3):
    """A box mesh lying askew in its own file (its main directions are not the file's axes). Returns (path, its axes)."""
    import pyvista as pv
    from scipy.spatial.transform import Rotation
    Q = Rotation.random(random_state=seed).as_matrix() if seed is not None else np.eye(3)
    m = pv.Cube(x_length=size[0], y_length=size[1], z_length=size[2]).triangulate().subdivide(2); m.points = np.asarray(m.points) @ Q.T
    m.save(str(path)); return str(path), Q


def share(m, Q, place0, axes, size=SIZE):
    """How much of the model, where it stands now, lies in the mirror image of the body it filled at place0."""
    g = np.stack(np.meshgrid(*[np.arange(-s / 2 + 1, s / 2, 3) for s in size], indexing="ij"), -1).reshape(-1, 3)
    F = np.diag([-1.0 if a in axes else 1.0 for a in "xyz"]); now = (g @ Q.T) @ M.rot_of(m["place"]).T
    back = ((now @ F) @ M.rot_of(place0)) @ Q
    return float(np.mean(np.all(np.abs(back) <= np.array(size) / 2 * 1.02, axis=1)))


def turned(seed):
    from scipy.spatial.transform import Rotation
    return [float(v) for v in orient.from_matrix(Rotation.random(random_state=seed).as_matrix())]


def fitted_box(path, seed=5, **more):
    m = M.new_model(path); c = [100.0, 90.0, 20.0]
    m["place"] = dict(centre=c, rot=turned(seed), fit=dict(structure="labels:x#1", name="membrane", point=[101.0, 91.0, 21.0], fits=[dict(centre=c, rot=[1, 0, 0, 0], match=.9)], chosen=0), **more)
    return m


def flip(spec, *axes):
    return sb.flip_spec(spec, SHAPE, axes)


@pytest.mark.parametrize("size", [SIZE, (120.0, 100.0, 20.0), (150.0, 24.0, 24.0)])
@pytest.mark.parametrize("axes", ["x", "y", "z", "xy", "xyz"])
def test_it_stays_in_its_object_and_comes_back(tmp_path, axes, size):
    p, Q = box(tmp_path / "b.stl", size); m = fitted_box(p); s = {"models": [m], "shots": []}; p0 = copy.deepcopy(m["place"])
    flip(s, *axes); assert share(m, Q, p0, axes, size) > (0.94 if size[1] == size[2] else 0.99)  # (a square rod: any direction across it)
    assert np.linalg.det(M.rot_of(m["place"])) == pytest.approx(1.0) and bool(m["place"].get("mirror")) == (len(axes) % 2 == 1)
    n = dict(x=200, y=200, z=60); want = [n[a] - 1 - v if a in axes else v for a, v in zip("xyz", p0["fit"]["point"])]
    assert m["place"]["fit"]["point"] == want and m["place"]["fit"]["fits"] == []
    os.remove(p); flip(s, *axes)  # (whatever happened to the file in between)
    assert np.allclose(M.rot_of(m["place"]), M.rot_of(p0), atol=1e-5) and m["place"]["centre"] == p0["centre"] and "mirror" not in m["place"]


@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_standing_models_point_outwards_in_the_movie_and_in_a_step(tmp_path, axis):
    p, _Q = box(tmp_path / "b.stl"); n = np.array([0.3, 0.5, 0.8]) / np.linalg.norm([0.3, 0.5, 0.8]); pt = np.array([90.0, 80.0, 30.0])
    m = M.new_model(p); m["place"] = M.stand_on(M.read(p), None, pt, n, 10.0, axis=axis, structure="labels:x#1")
    up = dict(x=0, y=1, z=2)[axis]; step = dict(centre=[50.0, 60.0, 10.0], rot=turned(8)); s = {"models": [m], "shots": [{"id": "a", "model_place": {M.key_of(m): copy.deepcopy(step)}}]}
    before = M.rot_of(m["place"])[:, up], M.rot_of(step)[:, up]; assert np.allclose(before[0], n, atol=1e-5)
    flip(s, "z"); q = s["shots"][0]["model_place"][M.key_of(m)]
    for was, place in zip(before, (m["place"], q)):
        assert np.allclose(M.rot_of(place)[:, up], was * [1, 1, -1], atol=1e-5)
    flip(s, "x"); flip(s, "x"); flip(s, "z"); q = s["shots"][0]["model_place"][M.key_of(m)]
    assert np.allclose(M.rot_of(q), M.rot_of(step), atol=1e-5) and "mirror" not in m["place"]


def test_standing_x_up_on_nothing_keeps_its_shape_in_place(tmp_path):
    p, Q = box(tmp_path / "b.stl"); m = fitted_box(p, on=dict(structure=None, axis="x")); p0 = copy.deepcopy(m["place"])
    flip({"models": [m]}, "y"); assert share(m, Q, p0, "y") > 0.99


def test_a_model_never_placed_but_moved_in_a_step_and_half_size(tmp_path):
    p, _Q = box(tmp_path / "b.stl"); m = M.new_model(p); step = dict(centre=[50.0, 60.0, 10.0], rot=turned(8))
    s = {"models": [m], "shots": [{"id": "a", "model_place": {M.key_of(m): copy.deepcopy(step)}}]}
    flip(s, "x"); os.remove(p); flip(s, "x"); assert np.allclose(M.rot_of(s["shots"][0]["model_place"][M.key_of(m)]), M.rot_of(step), atol=1e-5)
    assert m["place"] is None and "mirror" not in m
    p, _Q = box(tmp_path / "c.stl"); m = fitted_box(p); place = M.bin_place(m["place"], 0.5)
    assert place["fit"]["point"] == [50.5, 45.5, 10.5] and place["fit"]["fits"] == [] and place["fit"]["name"] == "membrane"


def test_tick_boxes_one_after_the_other_in_the_window(window, tmp_path, monkeypatch):
    from PySide6 import QtCore
    from tomoreveal import model_flips as MF
    app, win, errs = window; said = []; real = win.working.add
    monkeypatch.setattr(win.working, "add", lambda t: (said.append(t), real(t))[1])

    def wait():
        for _ in range(200):
            pump(app, 5)
            if win.worker is not None and win.worker.isRunning():
                loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    p, Q = box(tmp_path / "thing.stl"); m = fitted_box(p); m["place"]["centre"] = [50.0, 60.0, 20.0]
    win.spec.setdefault("models", []).append(m); win.editor.commit(); wait(); p0 = copy.deepcopy(m["place"])
    note = "The volume is the mirror image of the one thing was fitted in. Fit it again."

    def now():
        return win.spec["models"][0]
    win.flip_volume(["x"]); wait(); assert share(now(), Q, p0, "x") > 0.99 and said.count(note) == 1
    assert MF.fitted(now()["place"]) is None
    f = str(tmp_path / ("m" + pj.EXT)); win.project.save_to(f); win.project.open(f); wait()
    win.flip_volume(["x", "y"]); wait(); assert share(now(), Q, p0, "xy") > 0.99 and "mirror" not in now()["place"]
    assert MF.fitted(now()["place"]) and said.count(note) == 1 and not errs


def test_the_page_of_a_fitted_model_says_it(window, tmp_path, monkeypatch):
    from PySide6 import QtWidgets as QtW
    from tomoreveal import gui_models as gm
    app, win, errs = window; p, _Q = box(tmp_path / "thing.stl"); m = fitted_box(p); win.spec.setdefault("models", []).append(m)
    asked = []; monkeypatch.setattr(gm, "fit_model", lambda w, mid, key, point, done=None: asked.append((key, point)))

    def page():
        w = QtW.QWidget(); form = QtW.QFormLayout(w); gm.fit_rows(win, form, m["id"], m["place"]); return w
    w = page(); assert "Fitted into membrane" in w.findChildren(QtW.QLabel)[0].text()
    flip(win.spec, "x"); w = page(); assert w.findChildren(QtW.QLabel)[0].text() == "The volume is the mirror image of the one thing was fitted in. Fit it again."
    next(b for b in w.findChildren(QtW.QPushButton) if b.text() == "Fit again").click(); assert asked == [("labels:x#1", [98.0, 91.0, 21.0])] and not errs
