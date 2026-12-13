"""2026-12-13: a model seen from close up (model_detail): a fine surface, a cartoon of ribbons or every atom once it fills
enough of the picture; made the first time it is needed (in a thread for the window, at once for a movie); turning a
model with the mouse."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import model_detail as D, models as M, storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)


class Fake:
    def __init__(self, ca, recs=None, nums=None):
        self.ca = [np.asarray(ca, float)]; self.chains = ["A"]; self.file_ss = {"A": recs or []}
        n = len(ca); self.backbone = [dict(ox=np.full((n, 3), np.nan), num=np.arange(1, n + 1) if nums is None else nums, ss=None)]


def ideal():
    r = np.arange(20)
    helix = np.c_[2.3 * np.cos(np.radians(100) * r), 2.3 * np.sin(np.radians(100) * r), 1.5 * r]
    strand = np.c_[3.3 * r, 0.9 * (-1.0) ** r, np.zeros(20)] + [0, 30, 0]
    return np.vstack([helix, strand])


def test_helices_and_strands_from_the_backbone_or_the_file():
    ss = "".join(D.secondary(Fake(ideal()), 0))
    assert ss[2:18] == "H" * 16 and ss[22:36] == "E" * 14
    ss = "".join(D.secondary(Fake(ideal(), recs=[(1, 5, "E")]), 0))  # the file's records win
    assert ss[:5] == "EEEEE" and set(ss[5:]) == {"C"}


def test_close_of_and_the_share_of_the_picture():
    assert D.close_of({}) == ("same", D.CLOSE_AT) and D.close_of({"close": "cartoon"}, "map")[0] == "same"
    assert D.close_of({"close": "cartoon", "close_at": 0.5}) == ("cartoon", 0.5) and D.close_of({"close": "x"})[0] == "same"
    near = D.share_of_picture([0, 0, 0], [10, 10, 10], [5, 5, 40], 30, None)
    far = D.share_of_picture([0, 0, 0], [10, 10, 10], [5, 5, 400], 30, None)
    assert near > 0.5 > far and D.share_of_picture([0, 0, 0], [10, 0, 0], [0, 0, 9], 30, 10.0) == pytest.approx(0.5)


def test_the_close_up_meshes(pdb):
    mf = M.read(pdb)
    for how in ("cartoon", "sticks", "surface", "balls"):
        m = D.close_mesh(mf, how)
        assert m.n_cells > 1000 and "chain" in m.point_data and set(np.unique(m.point_data["chain"])) == {0, 1}, how
    cart = D.cartoon(mf); b = np.array(cart.bounds).reshape(3, 2); a = mf.atoms
    assert np.all(b[:, 0] > a.min(0) - 4) and np.all(b[:, 1] < a.max(0) + 4)  # along the backbone
    fine, far = D.close_mesh(mf, "surface"), M.drawn(mf)
    assert fine.n_cells > far.n_cells  # finer than the 8 Å surface


def test_the_renderer_draws_it_from_close_up(studio_with_model):
    st, m = studio_with_model; ds, ren = st.ds, st.ren
    m2 = copy.deepcopy(m); m2["look"]["close"] = "cartoon"; st.set_models([m2], ds.vox, log=lambda *a: None); ds = st.ds
    k = next(k for k in ds.classes if ds.classes[k]["kind"] == "model")
    spec = tr.default_spec(ds); spec["models"] = [m2]
    f = next(f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["type"] == "overview" and f["phase"] == "main")
    ren.draw(f, spec, (320, 180))
    assert ren.mesh_of(k) is ds.meshes[k]  # far: its own surface
    b = ds.bbox[k]; mid = [(b[2].start + b[2].stop) / 2, (b[1].start + b[1].stop) / 2, (b[0].start + b[0].stop) / 2]
    close = dict(f, pose=dict(f["pose"], c=list(mid), dist=float(np.linalg.norm([s.stop - s.start for s in b]))))
    ren.surface_async = True; ren.model_pending = {}
    ren.draw(close, spec, (320, 180))  # the window: asked for, the far one meanwhile
    assert ren.mesh_of(k) is ds.meshes[k] and list(ren.model_pending) == [(k, "cartoon")]
    ren.surface_async = False
    ren.draw(close, spec, (320, 180))  # a movie: made at once
    shown = ren.mesh_of(k)
    assert shown is not ds.meshes[k] and shown is D.ready(dict(ds.model_info[k][0], look=dict(m2["look"])), ds.model_info[k][1], "cartoon")
    spec["models"][0]["look"]["close"] = "same"  # changed back: the far surface, nothing made again
    ren.draw(close, spec, (320, 180)); assert ren.mesh_of(k) is ds.meshes[k]


pytest.importorskip("PySide6.QtCore")
from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def test_close_up_row_and_turning_with_the_mouse(window, pdb):
    from PySide6 import QtCore, QtWidgets as QtW
    from tomoreveal import gui_models as gm
    app, win, errs = window
    ds = win.st.ds; m = M.new_model(pdb)
    m["place"] = M.put_at([(n - 1) / 2 for n in ds.shape[::-1]])
    win.spec["models"] = [m]; win.editor.commit()
    if win.worker is not None and win.worker.isRunning():
        loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
    pump(app, 30)
    key = M.key_of(m); win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
    page = win.inspector.pages["structure"]["page"]
    near = next(c for c in page.findChildren(QtW.QComboBox) if c.findData("sticks") >= 0)
    near.setCurrentIndex(near.findData("cartoon")); near.activated.emit(near.currentIndex()); pump(app)
    assert M.models_of(win.spec)[0]["look"]["close"] == "cartoon"
    btn = next(b for b in page.findChildren(QtW.QPushButton) if b.text() == "Turn with the mouse")
    btn.setChecked(True); assert win.model_turn == m["id"]
    r0 = M.rot_of(M.models_of(win.spec)[0]["place"])
    nav = win.nav; P = QtCore.QPoint
    assert nav.press((0.5, 0.5), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, P(100, 100))
    view0 = copy.deepcopy(win.spec["view"])
    nav.move((0.6, 0.5), P(160, 100)); pump(app)
    assert win.st.ren.model_live and nav.drag["model_R"] is not None
    nav.release((0.6, 0.5), P(160, 100)); pump(app)
    if win.worker is not None and win.worker.isRunning():
        loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
    pump(app, 20)
    r1 = M.rot_of(M.models_of(win.spec)[0]["place"])
    assert not np.allclose(r0, r1) and win.spec["view"] == view0 and not win.st.ren.model_live  # the model, not the view
    win.keyPressEvent(__import__("PySide6.QtGui", fromlist=["QKeyEvent"]).QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    assert win.model_turn is None
    assert not errs, errs


def test_the_window_makes_the_close_up_in_a_thread(window, pdb):
    import time
    from PySide6 import QtCore
    from tomoreveal import project as pj
    app, win, errs = window
    ds = win.st.ds; m = M.new_model(pdb); m["place"] = M.put_at([(n - 1) / 2 for n in ds.shape[::-1]])
    m["look"].update(close="sticks", close_at=0.02)  # (close enough from anywhere)
    win.spec["models"] = [m]; win.editor.commit()
    assert "model_closeup" in pj.requires_of(win.spec)
    if win.worker is not None and win.worker.isRunning():
        loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
    pump(app, 30); win.frame_store.limit_mb(0)
    win.prev_timer.stop(); win.do_preview(); pump(app)
    k = win.st.ds.id_of(M.key_of(m)); t0 = time.time()
    while (getattr(win, "_detail_thread", None) is not None or win.prev_timer.isActive()) and time.time() - t0 < 30:
        pump(app, 5); time.sleep(0.02)
    win.prev_timer.stop(); win.do_preview(); pump(app)
    shown = win.st.ren.mesh_of(k)
    assert shown is not None and shown is not win.st.ds.meshes[k] and shown.n_cells > win.st.ds.meshes[k].n_cells
    assert not errs, errs
