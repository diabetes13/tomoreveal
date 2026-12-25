"""2026-12-14 (the user's wish): a structure loaded from anywhere is fitted into the segmented object you click, by its
shape (fitting.fit_into), and can then be moved by hand. Other good fits are kept; a size mismatch gets a note."""
import numpy as np
import pytest
from scipy import ndimage

import tomoreveal as tr
from tomoreveal import fitting as F, models as M, orient
from test_models import write_pdb


@pytest.fixture
def pdb(tmp_path):
    return write_pdb(str(tmp_path / "helices.pdb"), chains=3, n=70)


def _blob(mf, R, vox):
    """A made-up segmentation of the structure turned by R: blurred more, a voxel thicker, a few bits missing."""
    P = F.structure_points(mf, None, vox)
    q = P @ R.T / vox; lo = np.floor(q.min(0)) - 6; q = q - lo
    mask = np.zeros((np.ceil(q.max(0)) + 7).astype(int)[::-1], bool)
    ij = np.rint(q).astype(int); mask[ij[:, 2], ij[:, 1], ij[:, 0]] = True
    mask = ndimage.binary_dilation(ndimage.binary_closing(mask, iterations=2))
    rng = np.random.default_rng(3); mask &= ~(ndimage.gaussian_filter(rng.random(mask.shape), 2) < 0.46)
    return mask, lo


@pytest.mark.parametrize("seed", [1, 2])
def test_the_fit_finds_a_known_place(pdb, seed):
    from scipy.spatial.transform import Rotation
    mf = M.read(pdb); vox = 4.0
    R = Rotation.random(random_state=seed).as_matrix()
    mask, lo = _blob(mf, R, vox)
    offset = np.array([10, 20, 30])  # (z y x: the crop's place in the volume)
    got = F.fit_into(mf, None, mask, offset, vox)
    assert 1 <= len(got["fits"]) <= 3 and got["note"] == ""
    best = got["fits"][0]; assert best["match"] > 0.6
    assert [f["match"] for f in got["fits"]] == sorted((f["match"] for f in got["fits"]), reverse=True)
    # the structure where it was: compare its points, not the angle (three helices look alike turned by 120°)
    P = F.structure_points(mf, None, vox)
    true = P @ R.T / vox - lo + offset[::-1]
    fit = M.to_grid(P + mf.centre(), mf, best, vox)
    from scipy.spatial import cKDTree
    d, _ = cKDTree(true).query(fit)
    assert np.median(d) < 1.0  # (voxels)


def test_a_size_mismatch_gets_a_note_and_end_for_end(pdb, demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; k = next(j for j in ds.classes if ds.classes[j]["name"] == "membrane")
    mask, off = F.object_mask(ds, k, 1)
    assert mask.any() and len(off) == 3
    mf = M.read(pdb)
    got = F.fit_into(mf, None, mask, off, ds.vox)
    assert "fills only part of the object" in got["note"]  # (a 10 nm structure in a membrane hundreds of nm long)
    with pytest.raises(tr.UserError):
        F.object_mask(ds, k, 9999)
    p = got["fits"][0]; q = F.end_for_end(p, mf)
    a, _ = M.long_axis(mf)
    assert float((orient.matrix(q["rot"]) @ a) @ (orient.matrix(p["rot"]) @ a)) == pytest.approx(-1.0, abs=1e-6)
    assert q["centre"] == p["centre"]


def test_a_flip_or_new_grid_drops_the_other_fits_but_keeps_the_mark():
    place = {"centre": [1, 2, 3], "rot": [1, 0, 0, 0], "fit": {"fits": [{"centre": [1, 2, 3]}]}}
    assert M.flip_place(place, ["x"], (10, 10, 10))["fit"]["fits"] == [] and M.bin_place(place, 0.5)["fit"]["fits"] == []
    assert M.put_at([4, 5, 6], place)["fit"] == place["fit"]  # (moving it by hand keeps the choices)


from test_tidy_panels import window  # noqa: E402,F401 (fixture)


def test_add_click_fit_choose_and_undo_in_the_window(window, pdb, monkeypatch):
    from PySide6 import QtCore, QtWidgets as QtW
    from tomoreveal import gui_models as gm
    from test_tidy_panels import pump
    app, win, errs = window
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)

    def wait():
        for _ in range(400):
            if win.worker is not None and win.worker.isRunning():
                loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
            if win.background.busy("fit"):
                win.background.wait("fit"); pump(app, 5); continue
            break
        pump(app, 30)
    win.show_step(win.STEP_MOVIE); pump(app)
    win.models_box.add_btn.click(); wait()
    m = M.models_of(win.spec)[0]; key = M.key_of(m)
    assert isinstance(win.clicks.mode, gm.PlaceNew)  # (2026-12-16: a box put by a click; Fit into an object… fits)
    win.clicks.start(gm.FitModel(m["id"])); assert "belongs to" in win.clicks.mode.text(win)
    ds = win.st.ds; ves = next(j for j in ds.classes if ds.classes[j]["name"] == "vesicles")
    P = np.asarray(ds.meshes[ves].points); pt = P[len(P) // 2]
    monkeypatch.setattr(win.st.ren, "pick", lambda fx, fy: (ves, tuple(pt)))
    h0 = win.editor.history.pos
    win.clicks.click(0.5, 0.5); wait()
    m = M.models_of(win.spec)[0]; fit = m["place"]["fit"]
    assert win.clicks.mode is None and fit["structure"] == ds.classes[ves]["key"] and fit["fits"] and fit["chosen"] == 0
    cid = ds.pick_component(ves, pt); mask, off = F.object_mask(ds, ves, cid)
    # in the clicked vesicle: most of the structure lies inside its (slightly widened) mask
    pts = np.rint(M.to_grid(F.structure_points(M.read(pdb), None, ds.vox) + M.read(pdb).centre(), M.read(pdb),
                            m["place"], ds.vox) - off[::-1]).astype(int)
    wide = ndimage.binary_dilation(mask, iterations=2)
    ok = np.all((pts >= 0) & (pts < np.array(wide.shape[::-1])), 1)
    assert ok.mean() > 0.9 and wide[pts[ok, 2], pts[ok, 1], pts[ok, 0]].mean() > 0.7
    assert win.editor.history.pos == h0 + 1
    # its settings: the fit rows, within the inspector's width, every control with a tooltip
    win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
    page = win.inspector.pages["structure"]["page"]
    assert page.minimumSizeHint().width() <= 360
    btns = {b.text(): b for b in page.findChildren(QtW.QPushButton) if b.isVisibleTo(page)}
    assert "End for end" in btns and "Fit again" in btns and all(b.toolTip() for b in btns.values())
    before = m["place"]["rot"]
    btns["End for end"].click(); wait()
    m = M.models_of(win.spec)[0]; assert m["place"]["rot"] != before and m["place"]["fit"]["moved"]
    win.editor.undo(); wait()
    assert M.models_of(win.spec)[0]["place"]["rot"] == before
    assert not errs, errs


def test_the_score_shown_for_a_fit_near_the_click():
    from tomoreveal.gui_models import score_of, score_words
    f = {"match": 0.31, "inside": 0.92}
    assert score_of(f, False) == 0.31 and score_of(f, True) == 0.92 and score_of({"match": 0.4}, True) == 0.4
    assert score_words(f, True) == "92 % of the structure inside it" and score_words(f, False) == "31 % match"


def test_a_binning_hint_when_the_sizes_differ_by_a_bin_factor():
    assert "binned" in F.binned_hint(180, 92) and "about 2×" in F.binned_hint(180, 92)
    assert "about 4×" in F.binned_hint(10, 41)
    assert F.binned_hint(100, 150) == "" and F.binned_hint(0, 5) == ""


def test_a_typed_voxel_size_follows_half_size():
    """2026-12-14: at half size (Open smaller) a voxel on screen is twice as large; the typed value (one voxel of the
    tomogram at full size, like the file's) was not doubled, so models came out twice too big."""
    from tomoreveal import overlays as ov

    class DS:
        vox = 8.0  # (the file's, already doubled by the Studio at half size)
    spec = {"data": {"voxel_size_nm": 1.6}}
    assert ov.voxel_size(spec, DS) == pytest.approx(16.0)
    spec["bin"] = 2
    assert ov.voxel_size(spec, DS) == pytest.approx(32.0)
    spec["bin"] = 4
    assert ov.voxel_size(spec, DS) == pytest.approx(64.0)
    assert ov.voxel_size({"bin": 2}, DS) == pytest.approx(8.0)  # the file's value is scaled by the Studio


def test_a_big_object_is_fitted_near_the_click(pdb):
    """A structure much smaller than the object (a membrane around a cell): the fit stays near the click, instead of
    starting in the empty middle of the cell (the user's 0 % fit, 2026-12-14)."""
    mf = M.read(pdb); vox = 4.0
    n = 140; zz, yy, xx = np.mgrid[:n, :n, :n]; r = np.sqrt((xx - 70) ** 2 + (yy - 70) ** 2 + (zz - 70) ** 2)
    shell = (r > 60) & (r < 66)
    offset = np.array([5, 6, 7])
    click = np.array([70 + 63, 70, 70], float) + offset[::-1]  # (x y z on the shell, in the volume)
    far = F.fit_into(mf, None, shell, offset, vox)
    got = F.fit_into(mf, None, shell, offset, vox, point=click)
    assert got["near"] and "near your click" in got["note"] and "differ by about" not in got["note"]
    assert got["fits"][0]["inside"] > 0.6  # (most of the structure in the shell; the Dice of the crop is lower)
    assert not far["near"]
    c = np.asarray(got["fits"][0]["centre"])
    reach = F.NEAR_REACH * got["lengths"][0] * 10 / vox + 2
    assert np.linalg.norm(c - click) < reach + 3
    assert got["fits"][0]["match"] > far["fits"][0]["match"]
    # a click outside the box gives the object as it is
    m2, o2 = F.near_click(shell, offset, [-500, -500, -500], 5)
    assert m2 is shell and list(o2) == list(offset)
