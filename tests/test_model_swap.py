"""2026-12-13 (the user's wish): a segmented filament with a high-resolution model of it. The model lies along the
filament (models.lie_along), and a close-up flies in while the segmentation fades out and the model fades in
(part["swap"], storyboard.part_visibility)."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M, orient, project as pj
from tomoreveal import storyboard as sb
from test_models import write_pdb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


@pytest.fixture
def pdb(tmp_path):
    return write_pdb(str(tmp_path / "filament.pdb"))


@pytest.fixture
def data(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def _named(ds, name):
    return next(k for k in ds.meshes if ds.classes[k]["name"] == name)


def test_a_model_lies_along_a_filament(data, pdb):
    ds = data; fk = _named(ds, "filaments"); mesh = ds.meshes[fk]; P = np.asarray(mesh.points, float)
    pt = P[len(P) // 3]
    mf = M.read(pdb); place = M.lie_along(mf, None, mesh, pt, ds.vox, ds.classes[fk]["key"])
    ax, ext = M.long_axis(mf); assert ext > 80  # (the made-up helices: 90 Å along Z)
    c, d = M.filament_near(mesh, pt, ext / ds.vox)
    assert np.linalg.norm(np.asarray(place["centre"]) - c) < 1e-3  # on the filament's middle line
    assert abs(float(orient.matrix(place["rot"]) @ ax @ d)) > 0.98  # its longest direction along the filament
    near = P[np.linalg.norm(P - c, axis=1) < 6]
    assert np.linalg.norm(near.mean(0) - c) < 3.0  # (the middle of the filament there, not its surface)
    vk = _named(ds, "vesicles"); V = np.asarray(ds.meshes[vk].points, float)
    with pytest.raises(tr.UserError, match="no clear direction"):  # a round vesicle has no direction
        M.lie_along(mf, None, ds.meshes[vk], V[0], ds.vox)


def test_the_segmentation_turns_into_the_model_during_the_close_up(data):
    ds = data; fk = ds.classes[_named(ds, "filaments")]["key"]; model = "model:abc#1"
    spec = tr.default_spec(ds)
    part = sb.focus_shot({"class": fk}, "zoom", seconds=6.0, others={"colour": "keep", "opacity": 1.0})
    part["swap"] = {"out": [fk], "in": [model], "at": [0.3, 0.7]}
    after = sb.new_part("hold", seconds=1.0)
    spec["shots"] = spec["shots"][:1] + [part, after]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    main = [f for f in plan.frames if f.get("part") == part["id"] and f["phase"] == "main"]
    vis = lambda f, k: (f.get("vis") or {}).get(k, 0.0)  # noqa: E731
    assert vis(main[0], fk) < 0.01 and vis(main[0], model) > 0.99  # the segmentation first, the model hidden
    late = main[int(len(main) * 0.85)]  # (the very end blends into the next part, which shows the filament again)
    assert vis(late, fk) > 0.99 and vis(late, model) < 0.01  # then the model only
    mid = main[len(main) // 2]; assert 0.2 < vis(mid, fk) < 0.8 and 0.2 < vis(mid, model) < 0.8
    outs = [vis(f, fk) for f in main[:int(len(main) * 0.85)]]
    assert all(b >= a - 1e-9 for a, b in zip(outs, outs[1:]))  # steadily
    first = next(f for f in plan.frames if f.get("part") == spec["shots"][0]["id"])
    assert vis(first, fk) == 0.0  # other parts: as before (the model's own parts come from its tick boxes)
    assert pj.requires_of(spec) and "model_swap" in pj.requires_of(spec)
    assert sb.swap_of({"swap": {"out": [fk], "in": []}}) is None and sb.swap_of({"swap": {"in": [model], "at": "x"}})["at"] == sb.SWAP_AT


def test_zoom_in_to_a_model_in_the_window(window, tmp_path, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm
    path = write_pdb(str(tmp_path / "filament.pdb")); monkeypatch.setattr(gm, "ask_file", lambda w: path)

    def wait():
        if win.worker is not None and win.worker.isRunning():
            loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    win.models_box.add_btn.click(); wait()
    m = M.models_of(win.spec)[0]; key = M.key_of(m); ds = win.st.ds
    fk = _named(ds, "filaments"); P = np.asarray(ds.meshes[fk].points); pt = P[len(P) // 3]
    win.clicks.end(); win.clicks.start(gm.PlaceModel(m["id"], along=True))
    assert "filament" in win.clicks.mode.message
    monkeypatch.setattr(win.st.ren, "pick", lambda fx, fy: (fk, tuple(pt)))
    win.clicks.click(0.5, 0.5); wait()
    m = M.models_of(win.spec)[0]; assert "on" not in m["place"] and win.clicks.mode is None
    n0 = len(win.spec["shots"]); h0 = win.editor.history.pos
    win.editor.zoom_to_model(m["id"], win.spec["shots"][-1]["id"]); wait()
    part = next(p for p in win.spec["shots"] if p.get("swap"))
    assert len(win.spec["shots"]) == n0 + 1 and part["type"] == "focus" and part["push"]["on"] and part["push"]["start"] < 0.5
    assert ds.classes[fk]["key"] in part["swap"]["out"] and part["swap"]["in"] == [key]
    assert [p["id"] for p in win.spec["shots"] if (p.get("each") or {}).get(key) != "hide"] == [part["id"]]  # this part only
    assert M.models_of(win.spec)[0]["look"]["close"] == "cartoon"
    win.select_part(part["id"]); pump(app)
    page = win.inspector.pages["part"]["page"]
    from PySide6 import QtWidgets as QtW
    assert any(isinstance(w, QtW.QLabel) and "→" in w.text() for w in page.findChildren(QtW.QLabel))
    assert page.minimumSizeHint().width() <= 360
    spins = [w for w in page.findChildren(QtW.QSpinBox) if w.prefix() == "starts at "]
    assert spins and spins[0].value() == 35
    spins[0].setValue(10); spins[0].editingFinished.emit(); win.editor.record_pending(); pump(app)
    assert win.parts_panel.part(part["id"])["swap"]["at"][0] == pytest.approx(0.1)
    win.editor.undo(); win.editor.undo(); win.editor.undo(); wait()
    assert len(win.spec["shots"]) == n0 and win.editor.history.pos == h0
    assert not errs, errs
