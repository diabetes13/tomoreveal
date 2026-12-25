"""2026-12-24: the numbers a scientist reads off a movie, checked exactly on data with 13.48 Å per voxel. The demo has 1 nm
per voxel, where voxels and nm are the same number and a missing or doubled conversion shows nowhere."""
import copy
import json

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import chimerax as cx, models as M, orient, overlays as ov, pieces as P, surface_styles as ss
from tomoreveal import storyboard as sb
from tomoreveal.volumes import write_mrc

NM = 1.348


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    """A tomogram and labels: a wall (3 voxels thick, x 9 to 11), a bar of 10 x 4 x 4 voxels and a hollow box."""
    d = tmp_path_factory.mktemp("exact"); lab = np.zeros((16, 40, 48), np.int8)
    lab[:, :, 9:12] = 1; lab[4:8, 4:8, 20:30] = 2; lab[3:13, 20:32, 30:42] = 3; lab[5:11, 22:30, 32:40] = 0
    write_mrc(str(d / "t.mrc"), np.random.default_rng(0).normal(size=lab.shape).astype(np.float32), 10 * NM)
    write_mrc(str(d / "lab.mrc"), lab, 10 * NM)
    (d / "lab.json").write_text('{"1": {"name": "wall"}, "2": {"name": "bar"}, "3": {"name": "box"}}', encoding="utf-8")
    return str(d / "t.mrc"), str(d / "lab.mrc")


@pytest.fixture(scope="module")
def st(files, needs_3d):
    s = tr.Studio(headless=True); s.add_files(list(files), log=lambda *a: None); s.ensure_renderer(); return s


def frame(spec, ds, **kw):
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=0.5)]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[2]; f.update(kw); return f


def test_the_slice_number_and_its_depth(st, monkeypatch):
    said = {}; real = ov.Painter.text_item
    monkeypatch.setattr(ov.Painter, "text_item", lambda self, name, item, text, *a, **k: (said.__setitem__(name, text), real(self, name, item, text, *a, **k))[1])
    spec = tr.default_spec(st.ds); ov.set_item(spec, "slice_label", show_depth=True)
    st.ren.draw(frame(spec, st.ds, k=11), spec, (320, 180))
    assert said["slice_label"] == "slice 12/16 · 15 nm"  # (11 voxels x 1.348 nm above the first slice)
    st.ren.draw(frame(spec, st.ds, k=0), spec, (320, 180)); assert said["slice_label"] == "slice 1/16 · 0 nm"


@pytest.mark.parametrize("typed,nm", [(None, NM), (2.0, 2.0)])
def test_a_bar_lying_on_the_slice_is_as_long_as_it_says(st, typed, nm):
    spec = tr.default_spec(st.ds); ov.set_show(spec, "scale_bar", True); ov.set_item(spec, "scale_bar", mode="slice", length_nm=20.0)
    spec["data"] = {"voxel_size_nm": typed}
    st.ren.draw(frame(spec, st.ds), spec, (320, 180))
    x0, x1 = st.ren.bar_actor.mapper.GetInput().GetBounds()[:2]
    assert (x1 - x0) * nm == pytest.approx(20.0, rel=1e-4)


def test_sizes_and_distances_are_in_nm(st):
    ds = st.ds; spec = tr.default_spec(ds); nm = ss.nm_per_voxel(spec, ds); assert nm == pytest.approx(NM)
    bar = ds.id_of(ds.classes[2]["key"]); mesh = ds.meshes[bar]; cb = dict(ss.COLOUR_DEFAULTS, by="size")
    v, lo, hi = ss.values(ds, bar, mesh, cb, nm)
    assert lo == hi == pytest.approx(10 * NM) and np.allclose(v, lo)  # (its own length: 25 Dec 2026)
    v, lo, hi = ss.values(ds, bar, mesh, dict(cb, size="volume"), nm); assert lo == pytest.approx(160 * NM ** 3)
    box = ds.id_of(ds.classes[3]["key"])  # hollow: the volume of its wall, and the words say so
    v, lo, hi = ss.values(ds, box, ds.meshes[box], dict(cb, size="volume"), nm); assert lo == pytest.approx((10 * 12 * 12 - 6 * 8 * 8) * NM ** 3)
    assert ss.measure_name(dict(cb, size="volume"))[0] == "segmented volume" and "its wall" in ss.methods_words(dict(cb, size="volume"), "box", lo, hi, {}, nm)
    wall = ds.id_of(ds.classes[1]["key"]); d = dict(ss.COLOUR_DEFAULTS, by="distance", to=ds.classes[1]["key"], within=50.0)
    v, lo, hi = ss.values(ds, bar, mesh, d, nm, other_mesh=ds.meshes[wall])
    assert (lo, hi) == (0.0, 50.0) and v.min() == pytest.approx((20 - 11 - 1) * NM, abs=0.7 * NM)  # (wall x 11 to bar x 20)
    assert v.max() == pytest.approx((29 - 11) * NM, abs=1.2 * NM)


def test_the_colour_key_runs_from_low_to_high_with_the_names_in_use(st, monkeypatch):
    got = []; real = ov.Painter.colour_key
    monkeypatch.setattr(ov.Painter, "colour_key", lambda self, item, entries, *a, **k: (got.append(entries), real(self, item, entries, *a, **k))[1])
    ds = st.ds; spec = tr.default_spec(ds); wall, bar = ds.classes[1]["key"], ds.classes[2]["key"]
    spec["classes"][wall]["name"] = "outer membrane"
    spec["classes"][bar]["style"] = {"colour_by": {"by": "distance", "to": wall, "within": 30}}
    st.ren.draw(frame(spec, ds), spec, (320, 180))
    (title, lo, hi, _colour, there), = got[-1]; assert there == 1.0
    assert (lo, hi) == (0.0, 30.0) and title == "bar: distance to outer membrane (nm)"


def test_continue_in_chimerax_uses_the_typed_voxel_size(st):
    spec = tr.default_spec(st.ds); f = frame(spec, st.ds)
    assert np.allclose(cx.scene_of(spec, st.ds, f)[0][:3, :3], np.eye(3) * 13.48)
    spec["data"] = {"voxel_size_nm": 2.0}
    assert np.allclose(cx.scene_of(spec, st.ds, f)[0][:3, :3], np.eye(3) * 20.0)


def test_the_slices_view_gives_the_typed_depth(files, needs_3d, tmp_path):
    import argparse
    QtCore = pytest.importorskip("PySide6.QtCore")
    from tomoreveal.explore import readout
    from tomoreveal.gui import build_gui
    app, win = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    loop = QtCore.QEventLoop(); win.load(paths=list(files)); win.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(20):
        app.processEvents()
    win.explore.k = 10
    assert win.explore._z_text() == " · z = 13.5 nm" and readout(win.st.ds, win.spec, 10, 0, 0)["z_nm"] == pytest.approx(13.48)
    win.spec["data"] = {"voxel_size_nm": 2.0}
    assert win.explore._z_text() == " · z = 20.0 nm" and readout(win.st.ds, win.spec, 10, 0, 0)["z_nm"] == pytest.approx(20.0)
    win.close()


def test_a_kept_movie_piece_is_not_used_for_other_data_or_another_look(st, files, tmp_path):
    spec = tr.default_spec(st.ds)
    def key(ds, sp):
        return P.context(sp, ds, ["mp4"], (320, 180), 30, False, None)
    k = key(st.ds, spec); assert key(st.ds, json.loads(json.dumps(spec))) == k
    look = copy.deepcopy(spec); look["look"] = dict(look.get("look") or {}, vignette={"on": True}); assert key(st.ds, look) != k
    # the same names, grid and labels, one voxel of the tomogram changed
    import mrcfile
    d = tmp_path / "again"; d.mkdir(); a = mrcfile.read(files[0]).copy(); a[8, 20, 20] += 5.0
    write_mrc(str(d / "t.mrc"), a, 10 * NM)
    other = tr.Studio(headless=True); other.add_files([str(d / "t.mrc"), files[1]], log=lambda *q: None, make_renderer=False)
    assert other.ds.shape == st.ds.shape and other.ds.fingerprint() != st.ds.fingerprint() and key(other.ds, spec) != k


def test_a_flip_mirrors_which_way_a_model_points():
    q = orient.from_matrix(orient.matrix(np.array([0.9, 0.3, 0.2, 0.1]) / np.linalg.norm([0.9, 0.3, 0.2, 0.1])))
    place = {"centre": [10.0, 5.0, 3.0], "rot": [float(v) for v in q]}; way = orient.matrix(place["rot"]) @ np.array([0.0, 0, 1])
    out = M.flip_place(place, ("x",), (16, 40, 48))
    assert out["centre"] == [37.0, 5.0, 3.0] and np.allclose(orient.matrix(out["rot"]) @ np.array([0.0, 0, 1]), way * [-1, 1, 1], atol=1e-5)
    assert np.linalg.det(orient.matrix(out["rot"])) == pytest.approx(1.0)  # turned, never mirrored


def test_a_surface_lies_exactly_on_its_voxels():
    """2026-12-24: surfaces shifted by half a voxel (planted on purpose) were noticed by no test."""
    from tomoreveal.volumes import surface
    z, y, x = np.mgrid[:24, :30, :40]; ball = (x - 25) ** 2 + (y - 11) ** 2 + (z - 9) ** 2 <= 36
    for smooth in (0, 15):
        m = surface(ball, (100, 50, 7), smooth, 1)
        assert np.allclose(m.center, (25 + 7, 11 + 50, 9 + 100), atol=0.02) and abs(abs(m.volume) / ball.sum() - 1) < 0.05


def test_a_session_s_voxel_size_is_in_angstrom(tmp_path):
    """2026-12-24: ten times the wrong size (planted on purpose) was noticed by no test without the real sessions."""
    from fake_session import write_session
    from tomoreveal.dragonfly import OrsSession
    p = str(tmp_path / "s.ORSSession"); write_session(p); s = OrsSession(p)  # (its voxels are 1 nm)
    el = next(e for e in s.root.iter() if e.find("orientationBox") is not None)
    dims, sizes = s._grid(el); assert dims == (6, 5, 4) and sizes == pytest.approx((10.0, 10.0, 10.0))
