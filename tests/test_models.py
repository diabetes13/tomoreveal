"""PLAN-3.7 Phase 14 (R7): models (atomic models, maps, meshes) opened from files, drawn from their own surface, placed
on the grid (standing on a surface, or typed), shown like structures; a flip mirrors their place, never their hand."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import methods, models as M, project as pj
from tomoreveal import storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

pytest.importorskip("gemmi")


def write_pdb(path, chains=2, n=60):
    """A made-up model: each chain a right-handed helix (radius 6 Å, 1.5 Å per residue) along Z, chains 20 Å apart."""
    lines, i = [], 0
    for c in range(chains):
        for r in range(n):
            t = r * 1.7; x, y, z = 6 * np.cos(t) + 20 * c, 6 * np.sin(t), 1.5 * r
            for name, el, dx in (("N", "N", -1.2), ("CA", "C", 0.0), ("C", "C", 1.2)):
                i += 1
                lines.append("ATOM  %5d  %-3s ALA %s%4d    %8.3f%8.3f%8.3f  1.00  0.00           %s"
                             % (i, name, "ABCDEFGH"[c], r + 1, x + dx, y, z, el))
    lines.append("END")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def hand(pts):
    """+1 for a right-handed helix through these points, -1 for a left-handed one (the sign of the triple product)."""
    p = np.asarray(pts, float)
    return float(np.sign(np.mean([np.linalg.det(np.stack([p[j + 1] - p[j], p[j + 2] - p[j], p[j + 3] - p[j]]))
                                  for j in range(len(p) - 3)])))


@pytest.fixture
def pdb(tmp_path):
    return write_pdb(str(tmp_path / "helices.pdb"))


def test_reading_and_the_three_looks(pdb):
    mf = M.read(pdb)
    assert mf.kind == "atoms" and len(mf.chains) == 2 and len(mf.atoms) == 360 and "2 chains" in mf.summary()
    assert hand(mf.ca[0]) == 1.0  # (the made-up helix is right-handed)
    surf, tube, balls = (M.drawn(mf, {"draw": d}) for d in ("surface", "tube", "balls"))
    for m in (surf, tube, balls):
        assert m.n_points > 100 and set(np.unique(m.point_data["chain"])) == {0, 1}
    b = np.array(surf.bounds).reshape(3, 2)
    assert b[2, 1] - b[2, 0] > 85 and b[0, 1] - b[0, 0] > 30  # (Å: 90 Å along Z, two chains 20 Å apart)
    coarse = M.drawn(mf, {"resolution": 20.0})
    assert np.ptp(np.asarray(coarse.points)[:, 1]) > np.ptp(np.asarray(surf.points)[:, 1]) + 5  # a lower resolution: blurrier
    assert M.kind_of("x.cif") == "atoms" and M.kind_of("emd_1.map.gz") == "map" and M.kind_of("a.stl") == "mesh"
    assert M.kind_of("t.mrc") == "map" and M.kind_of("notes.txt") is None
    with pytest.raises(tr.UserError):
        M.new_model("notes.txt")


def test_angstrom_to_voxels_and_the_mask(pdb):
    mf = M.read(pdb); place = M.put_at([50, 50, 20])
    a = M.placed(M.drawn(mf), mf, place, 10.0); b = M.placed(M.drawn(mf), mf, place, 20.0)
    ea, eb = (np.ptp(np.asarray(m.points), axis=0) for m in (a, b))
    assert ea[2] == pytest.approx(2 * eb[2], rel=0.01)  # twice the voxel size: half as many voxels
    assert ea[2] == pytest.approx(np.ptp(np.asarray(M.drawn(mf).points)[:, 2]) / 10.0, rel=0.01)
    assert np.allclose(np.asarray(a.points).mean(0), [50, 50, 20], atol=1.5)
    assert M._winding(a) == M.ref_winding()  # wound as TomoReveal's surfaces (see-through culling, normals)
    crop, off = M.voxel_mask(mf, None, place, 10.0, (48, 100, 100))
    z, y, x = np.nonzero(crop)
    assert crop.sum() > 20 and abs(z.mean() + off[0] - 20) < 1.5 and abs(x.mean() + off[2] - 50) < 1.5
    assert M.voxel_mask(mf, None, M.put_at([500, 50, 20]), 10.0, (48, 100, 100)) == (None, None)  # outside the grid


def test_a_map_lands_where_its_origin_says(tmp_path):
    import mrcfile
    a = np.zeros((40, 40, 40), np.float32); a[18:23, 8:13, 28:33] = 1.0  # a blob at voxel x 30, y 10, z 20
    p = str(tmp_path / "blob.map")
    with mrcfile.new(p) as f:
        f.set_data(a); f.voxel_size = 2.0; f.header.origin = (100.0, 200.0, 300.0)
    mf = M.read(p); assert mf.kind == "map" and "40 × 40 × 40" in mf.summary()
    m = M.drawn(mf, {"contour": 0.5}); c = np.asarray(m.points).mean(0)
    assert np.allclose(c, [100 + 30 * 2, 200 + 10 * 2, 300 + 20 * 2], atol=1.0)


def test_standing_on_a_surface(pdb):
    mf = M.read(pdb); n = np.array([1.0, 1.0, 0.0]) / np.sqrt(2); pt = np.array([60.0, 40.0, 20.0])
    place = M.stand_on(mf, None, pt, n, 10.0, axis="z", structure="labels:x#1")
    m = M.placed(M.drawn(mf), mf, place, 10.0); P = np.asarray(m.points)
    h = (P - pt) @ n
    assert h.min() == pytest.approx(0.0, abs=0.6) and h.max() > 8  # its foot on the spot, 9 voxels high along the normal
    long_axis = np.linalg.svd(P - P.mean(0))[2][0]
    assert abs(long_axis @ n) > 0.95  # the model's Z (its long axis) along the normal
    assert place["on"]["structure"] == "labels:x#1" and place["on"]["axis"] == "z"
    turned = M.stand_on(mf, None, pt, n, 10.0, axis="z", spin=90.0)
    Q = np.asarray(M.placed(M.drawn(mf), mf, turned, 10.0).points)
    assert ((Q - pt) @ n).min() == pytest.approx(0.0, abs=0.6) and np.abs(Q - P).max() > 1.0  # turned about the normal


def test_a_flip_mirrors_the_place_not_the_hand(pdb):
    mf = M.read(pdb); shape = (48, 100, 100)
    place = M.stand_on(mf, None, [30, 40, 20], [0.3, 0.9, 0.3], 10.0, structure="labels:x#1")
    before = M.to_grid(mf.ca[0], mf, place, 10.0)
    for axes in (("x",), ("y", "z"), ("x", "y", "z")):
        flipped = M.flip_place(place, axes, shape)
        after = M.to_grid(mf.ca[0], mf, flipped, 10.0)
        assert hand(after) == hand(before) == 1.0  # still the right-handed protein
        mirrored = before.copy()
        for a in axes:
            i = "xyz".index(a); mirrored[:, i] = {"x": 100, "y": 100, "z": 48}[a] - 1 - mirrored[:, i]
        assert hand(mirrored) == (-1.0 if len(axes) % 2 else 1.0)  # (a plain mirror would change the hand)
        c0, c1 = M.to_grid([mf.centre()], mf, place, 10.0)[0], M.to_grid([mf.centre()], mf, flipped, 10.0)[0]
        for a in axes:
            i = "xyz".index(a); c0[i] = {"x": 100, "y": 100, "z": 48}[a] - 1 - c0[i]
        assert np.allclose(c1, c0, atol=1e-3)  # the place (the model's middle) is mirrored
        assert np.allclose(M.flip_place(flipped, axes, shape)["centre"], place["centre"], atol=1e-3)


@pytest.fixture
def studio_with_model(demo, pdb, needs_3d):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; mem = next(k for k in ds.classes if ds.classes[k]["name"] == "membrane")
    mesh = ds.meshes[mem]; P = np.asarray(mesh.points); pt = P[np.argmin(np.linalg.norm(P - [63, 150, 22], axis=1))]
    m = M.new_model(pdb); mf = M.read(pdb); m["look"]["resolution"] = M.RESOLUTION  # (the made-up helices: 8 Å, as written for)
    m["place"] = M.stand_on(mf, m["look"], pt, M.normal_at(mesh, pt), ds.vox, structure=ds.classes[mem]["key"])
    st.set_models([m], ds.vox, log=lambda *a: None)
    return st, m


def test_a_model_is_a_structure(studio_with_model):
    st, m = studio_with_model; ds = st.ds
    k = next(k for k in ds.classes if ds.classes[k]["kind"] == "model"); c = ds.classes[k]
    assert c["key"] == M.key_of(m) and c["name"] == "helices" and c["voxels"] > 10 and not st.model_notes
    assert ds.meshes[k] is ds.make_surface(k) is ds.comp_mesh(k, 1)  # its own surface, also as its one object
    sl = ds.bbox[k]; full = ds.mask(k, sl)
    assert full.sum() == c["voxels"] and ds.mask(k).shape == ds.shape and ds.mask(k).sum() == c["voxels"]
    z = sl[0].start + full.shape[0] // 2
    assert ds.mask(k, (slice(z, z + 1),))[0].sum() == full[z - sl[0].start].sum()
    assert len(ds.components(k)[1]) >= 1 and ds.surface_ready(k)
    spec = tr.default_spec(ds); assert spec["classes"][c["key"]]["show"]
    part = sb.new_part("focus", seconds=2.0); part["target"] = {"items": [{"structure": c["key"], "component": 1}]}
    spec["shots"] = [part]; plan = sb.build_plan(copy.deepcopy(spec), ds)
    f = plan.frames[len(plan.frames) // 2]
    with_model = st.ren.draw(f, spec, (320, 180))
    spec["classes"][c["key"]]["show"] = False
    assert not np.array_equal(st.ren.draw(f, spec, (320, 180)), with_model)
    assert any(r.startswith("legend") for r in st.ren.last_rects)
    # by chain: the colours of the chains
    m2 = dict(m, look=dict(m["look"], colour="chain")); st.set_models([m2], ds.vox, log=lambda *a: None)
    k2 = next(k for k in st.ds.classes if st.ds.classes[k]["kind"] == "model")
    assert "model_rgb" in st.ds.meshes[k2].point_data and len(np.unique(st.ds.meshes[k2].point_data["model_rgb"], axis=0)) == 2
    st.set_models([], ds.vox, log=lambda *a: None)
    assert not any(c["kind"] == "model" for c in st.ds.classes.values())


def test_a_missing_file_or_voxel_size_is_a_note(demo, pdb, tmp_path):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    m = M.new_model(pdb); gone = dict(M.new_model(pdb), path=str(tmp_path / "gone.pdb"))
    said = []; st.set_models([m, gone], st.ds.vox, log=said.append, make_renderer=False)
    assert gone["id"] in st.model_notes and m["id"] not in st.model_notes and any("can't be found" in s for s in said)
    assert sum(c["kind"] == "model" for c in st.ds.classes.values()) == 1  # (the other one, in the middle of the volume)


def test_project_files_feature_flip_and_methods(studio_with_model, tmp_path):
    st, m = studio_with_model; ds = st.ds
    spec = tr.default_spec(ds); assert pj.requires_of(spec) == []
    spec["models"] = [m]; assert pj.requires_of(spec) == ["models"]
    data = pj.make_project(pj.source_state(st), spec)
    ent = [e for e in data["sources"] if e["kind"] == "model"]
    assert [e["path"] for e in ent] == [m["path"]]
    assert all(e["kind"] != "model" for e in pj.saved_state(data, pj.resolve_sources(data))["sources"])
    # found again elsewhere (the same name near the project file, the same fingerprint)
    proj = str(tmp_path / "p.tomoreveal"); saved = json.loads(json.dumps(pj.with_file_facts(data, proj)))
    moved = str(tmp_path / "moved"); os.makedirs(moved); new = os.path.join(moved, "helices.pdb"); os.replace(m["path"], new)
    res = pj.resolve_sources(saved, proj)
    r = next(r for r in res if r["entry"]["kind"] == "model")
    assert r["status"] == "ok" and r["path"] == new
    sp = pj.project_spec(saved, res)
    assert sp["models"][0]["path"] == new
    # flip and Open smaller move the place; a new grid puts it back in the middle
    from tomoreveal.parts import bin_spec, flip_spec, merge_settings
    s2 = flip_spec(copy.deepcopy(spec), ds.shape, ("x",))
    assert s2["models"][0]["place"]["centre"][0] == pytest.approx(ds.shape[2] - 1 - m["place"]["centre"][0], abs=1e-3)
    s3 = bin_spec(copy.deepcopy(spec), 0.5)
    assert s3["models"][0]["place"]["centre"][1] == pytest.approx(m["place"]["centre"][1] * 0.5, abs=1e-3)
    s4 = merge_settings(copy.deepcopy(spec), tr.default_spec(ds), same_grid=False)
    assert s4["models"][0]["place"] is None
    # the methods paragraph names the file and how it was drawn and placed
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0)]
    text = methods.paragraph(spec, ds, methods.sources(st))
    assert "The atomic model helices.pdb was drawn as a molecular surface at 8 Å resolution" in text
    assert "standing on the surface of membrane" in text
    assert any(s["kind"] == "model" for s in methods.sources(st))


def test_adding_and_placing_in_the_window(window, pdb, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)
    win.show_step(win.STEP_MOVIE); pump(app)  # (2026-12-13: the Models list is in the Movie step)
    assert win.models_box.isVisibleTo(win.steps.widget(win.STEP_MOVIE)) and win.models_box.add_btn.toolTip()
    h0 = win.editor.history.pos

    def wait():
        if win.worker is not None and win.worker.isRunning():
            loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    win.models_box.add_btn.click(); wait()
    m = M.models_of(win.spec)[0]; key = M.key_of(m)
    k = win.st.ds.id_of(key)
    assert k is not None and key in win.spec["classes"] and isinstance(win.clicks.mode, gm.FitModel)  # (2026-12-14)
    win.clicks.start(gm.PlaceModel(m["id"]))  # (Stand on a surface…)
    assert win.models_box.rows.count() == 1
    # a click on the membrane: the model stands on it
    ds = win.st.ds; mem = next(j for j in ds.classes if ds.classes[j]["name"] == "membrane")
    P = np.asarray(ds.meshes[mem].points); pt = P[np.argmin(np.linalg.norm(P - [63, 150, 22], axis=1))]
    monkeypatch.setattr(win.st.ren, "pick", lambda fx, fy: (mem, tuple(pt)))
    win.clicks.click(0.5, 0.5); wait()
    m = M.models_of(win.spec)[0]
    assert m["place"]["on"]["structure"] == ds.classes[mem]["key"] and win.clicks.mode is None
    k = win.st.ds.id_of(key); P2 = np.asarray(win.st.ds.meshes[k].points)
    n = M.normal_at(ds.meshes[mem], pt)
    assert ((P2 - pt) @ n).min() == pytest.approx(0.0, abs=0.8)
    # its settings in the Structures step, within the inspector's width
    win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
    page = win.inspector.pages["structure"]["page"]
    assert page is not None and page.minimumSizeHint().width() <= 360
    from PySide6 import QtWidgets as QtW
    rows = [w for t in (QtW.QComboBox, QtW.QAbstractSpinBox, QtW.QPushButton, QtW.QSlider) for w in page.findChildren(t)
            if w.isVisibleTo(page) and not isinstance(w.parent(), QtW.QAbstractSpinBox)]
    assert rows and all(w.toolTip() for w in rows), [type(w).__name__ for w in rows if not w.toolTip()]
    assert any(isinstance(w, QtW.QPushButton) and w.text() == "Stand on a surface…" for w in rows)
    assert any(isinstance(w, QtW.QPushButton) and w.text() == "Fit into an object…" for w in rows)
    from tomoreveal.gui_models import PartsChecks  # 3.13 (2026-12-13: a list of the parts with tick boxes)
    assert any("a box marks where it is" in w.says.text() for w in page.findChildren(PartsChecks))  # (2026-12-16)
    assert not any(isinstance(w, QtW.QComboBox) and w.findText("Flat sheet, even thickness") >= 0 for w in rows)  # (no surface rows)
    # undo: the place, then the model
    win.editor.undo(); wait()
    assert M.models_of(win.spec)[0].get("place") is None
    win.editor.undo(); wait()
    assert not M.models_of(win.spec) and win.st.ds.id_of(key) is None
    assert win.editor.history.pos == h0
    assert not errs, errs


def test_a_model_too_big_for_the_memory_gets_a_note(monkeypatch, tmp_path):
    """Review 2026-12-09: placing built float64 points for the model's whole box with no memory check."""
    from tomoreveal import dragonfly, models as M
    monkeypatch.setattr(dragonfly, "free_memory", lambda: 1000)
    path = str(tmp_path / "ball.pdb")
    with open(path, "w", encoding="utf-8") as f:
        for i in range(30):
            f.write("ATOM  %5d  CA  ALA A%4d    %8.3f%8.3f%8.3f  1.00  0.00           C\n" % (i + 1, i + 1, 3.8 * i, 0.0, 0.0))
    mf = M.read(path)
    with pytest.raises(tr.UserError, match="too many to place"):
        M.voxel_mask(mf, {}, {"centre": [20.0, 20.0, 20.0]}, 1.0, (60, 60, 200))


def test_a_file_with_several_models_says_which_is_shown(pdb, tmp_path):
    assert "models in the file" not in M.read(pdb).summary()
    atoms = [s for s in open(pdb, encoding="utf-8").read().splitlines() if s.startswith("ATOM")]; p = str(tmp_path / "nmr.pdb")
    with open(p, "w", encoding="utf-8") as f:
        for i in range(1, 4):
            f.write(f"MODEL     {i:4d}\n" + "\n".join(atoms) + "\nENDMDL\n")
        f.write("END\n")
    mf = M.read(p); assert len(mf.atoms) == len(M.read(pdb).atoms) and "the first of 3 models in the file" in mf.summary()
