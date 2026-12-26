"""2026-12-24: "Size: half / quarter / full" and a flip keep every place set in the movie, the Undo steps too, and full
size gives back exactly what was there (the clip box, cuts, models, pans and slice numbers were thrown away, and Undo was
emptied)."""
import copy
import json

import pytest

import tomoreveal as tr
from tomoreveal import cuts as cm, models as M
from tomoreveal import storyboard as sb
from tomoreveal.edits import put_back_size
from tomoreveal.volumes import FLAT
from test_models import write_pdb
from test_tidy_panels import window  # noqa: F401 (fixture)


def job(app, win, start, most=60.0):
    """Do something that runs in the worker, and wait for its end (25 Dec 2026: it waited for the worker's "finished", for
    ever when the work was done before it began to listen)."""
    import time
    from PySide6 import QtCore
    start(); end = time.monotonic() + most
    while win.busy and time.monotonic() < end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 20); time.sleep(0.005)
    assert not win.busy, "the work did not end"
    for _ in range(5):
        app.processEvents()


def places(spec):
    """Everything in the settings that is a place or a size in voxels."""
    s = spec["shots"]
    return json.loads(json.dumps(dict(
        clip=spec["clip"], z=spec["z_range"], cut=spec["cuts"][0]["box"], pan=spec["view"].get("pan"), pivot=spec["view"].get("pivot"),
        slide=[s[0]["from"], s[0]["to"]], centre=s[2].get("centre"), crop=s[3].get("slice_crop"), focus=s[4]["target"],
        arrow=spec["annotations"][0]["anchor"]["xyz"], model=(spec["models"][0]["place"] if spec.get("models") else None),
        specks={k: c.get("min_object_voxels") for k, c in spec["classes"].items()})))


def dress(win, tmp_path=None):
    from tomoreveal import annotations as an
    spec = win.spec; key = {c["name"]: k for k, c in spec["classes"].items()}; ds = win.st.ds
    spec["clip"] = {"x": [21, 200], "y": [41, 301], "z": [5, 41]}; spec["z_range"] = [5, 41]
    c = cm.new_cut("box", ds.shape, name="c"); c["box"] = {"x": [41, 101], "y": None, "z": [3, 33]}; spec["cuts"] = [c]
    spec["view"].update(pan=[11.0, 21.0, 0.0], pivot=[101.0, 90.0, 21.0])
    s = spec["shots"]; s[0].update({"from": 11, "to": 31}); s[2]["centre"] = [51.0, 61.0, 21.0]
    s.append(sb.new_part("hold")); s[3]["slice_crop"] = {"x": [21, 61], "y": [31, 91], "outside": "dim"}; s[3]["lock"] = True
    s.append(sb.new_part("focus", target={"items": [{"structure": key["vesicles"], "component": 2}]}))
    spec["annotations"] = [an.new_arrow([129.0, 61.0, 43.0], key["vesicles"])]
    spec["classes"][key["filaments"]]["min_object_voxels"] = 45
    if tmp_path is not None:
        pytest.importorskip("gemmi")
        m = M.new_model(write_pdb(str(tmp_path / "helices.pdb"))); m["place"] = {"centre": [61.0, 81.0, 21.0], "rot": [1.0, 0, 0, 0]}
        spec["models"] = [m]
    win.editor.commit()


def test_half_size_keeps_the_places_and_full_size_gives_them_back(window, tmp_path):
    app, win, errs = window
    dress(win, tmp_path); job(app, win, lambda: None if win.busy else win.build_controls())
    before = places(win.spec)
    job(app, win, lambda: win.bin_volume(2)); half = places(win.spec)
    assert win.st.bin == 2 and half["model"]["centre"] == [30.5, 40.5, 10.5]
    assert half["clip"]["x"] == [10, 100] and half["z"] == [2, 20] and half["pan"][:2] == [5.5, 10.5]
    assert half["crop"]["x"] == [10, 30] and half["slide"] == [5, 15] and half["cut"]["x"] == [20, 50] and half["centre"][0] == 25.5
    assert win.spec["shots"][3]["lock"] is True
    win.spec["view"]["pan"] = [6.0, 10.5, 0.0]; win.editor.commit()  # changed at half size: the change stays
    job(app, win, lambda: win.bin_volume(4)); job(app, win, lambda: win.bin_volume(1)); back = places(win.spec)
    assert "bin" not in win.spec and back.pop("pan") == [12.0, 21.0, 0.0]
    before.pop("pan"); assert back == before
    assert not errs


def test_undo_goes_on_through_a_size_change_and_a_flip(window):
    app, win, errs = window
    dress(win); win.spec["style"]["title"] = "one"; win.editor.commit()
    win.spec["clip"]["x"] = [31, 150]; win.editor.commit()
    job(app, win, lambda: win.bin_volume(2))
    assert win.act_undo.isEnabled() and win.spec["clip"]["x"] == [15, 75]
    win.editor.undo(); assert win.spec["clip"]["x"] == [10, 100] and win.spec["bin"] == 2 and win.spec["style"]["title"] == "one"
    win.editor.redo(); assert win.spec["clip"]["x"] == [15, 75]
    job(app, win, lambda: win.flip_volume(["x"]))
    assert win.spec["clip"]["x"] == [127 - 75, 127 - 15]
    win.editor.undo(); assert win.spec["clip"]["x"] == [127 - 100, 127 - 10] and win.spec["flip"] == ["x"]
    k = win.st.ds.id_of(win.spec["shots"][4]["target"]["items"][0]["structure"])
    sl = win.st.ds._comp_slices(k, win.spec["shots"][4]["target"]["items"][0]["component"])
    assert (sl[2].start + sl[2].stop) / 2 == pytest.approx(127 - 60, abs=3)  # the same vesicle (x 120 at full size)
    assert not errs


def test_only_what_did_not_change_is_put_back():
    was = {"a": 41, "b": {"x": [1, 3], "fit": 7}, "shots": [{"id": "p", "from": 11}, {"id": "q", "from": 13}]}
    then = {"a": 20, "b": {"x": [0, 2]}, "shots": [{"id": "p", "from": 6}, {"id": "q", "from": 6}], "bin": 2}
    now = copy.deepcopy(then); now["shots"].reverse(); now["shots"][0]["from"] = 9; now["b"]["new"] = 1
    out = put_back_size(now, then, was)
    assert out == {"a": 41, "b": {"x": [1, 3], "fit": 7, "new": 1}, "shots": [{"id": "q", "from": 9}, {"id": "p", "from": 11}]}
    out["b"]["x"][0] = 99; assert was["b"]["x"] == [1, 3]


def test_a_typed_flat_sheet_keeps_its_thickness_in_nm():
    spec = {"shots": [], "classes": {"k": {"soften": FLAT, "flat": {"thickness": 6.0, "gaps": 6}}, "m": {"flat": {"thickness": None}}}}
    sb.bin_spec(spec, 0.5)
    assert spec["classes"]["k"]["flat"]["thickness"] == 3.0 and spec["classes"]["k"]["flat"]["gaps"] == 3
    assert spec["classes"]["m"]["flat"].get("thickness") is None
    sb.bin_spec(spec, 0.5); assert spec["classes"]["k"]["flat"]["gaps"] == 1  # one of the sizes the window offers


def test_another_grid_says_that_places_and_undo_start_again(window, tmp_path):
    from tomoreveal.volumes import write_mrc
    import numpy as np
    app, win, errs = window
    p = str(tmp_path / "other.mrc"); write_mrc(p, np.random.default_rng(0).normal(size=(20, 60, 50)).astype(np.float32), 13.48)
    win.spec["clip"] = {"x": [21, 200], "y": [41, 301], "z": [5, 41]}; win.editor.commit()
    seg = next(s["key"] for s in win.st.seg_sources)
    job(app, win, lambda: win.set_segmentation(seg, False)); job(app, win, lambda: win.load(paths=[p]))
    if win.st.ds.shape != (20, 60, 50):  # (the old tomogram still chosen)
        job(app, win, lambda: win.set_tomogram("file:" + p))
    assert win.st.ds.shape == (20, 60, 50) and win.spec["clip"] is None and not win.act_undo.isEnabled()
    assert "Undo starts again" in win.msg_lbl.text() and "Reset: the clip box" in win.msg_lbl.text() and not errs


def test_a_surface_is_smoothed_from_ordinary_arrays(monkeypatch):
    """The crash after Size: half with a model: VTK's accelerated contour filter gives arrays filled in at the first read,
    which the smoothing did on many threads at once."""
    import numpy as np
    import pyvista as pv
    import vtk  # noqa: F401 (loads the accelerated filters, as the window does)
    seen = []; real = pv.PolyData.smooth_taubin
    def smooth(self, *a, **k):
        seen.append([x.GetClassName() for x in (self.GetPoints().GetData(), self.GetPolys().GetConnectivityArray(), self.GetPolys().GetOffsetsArray())])
        return real(self, *a, **k)
    monkeypatch.setattr(pv.PolyData, "smooth_taubin", smooth)
    z, y, x = np.mgrid[0:30, 0:30, 0:30]; g = np.sqrt((z - 15.0) ** 2 + (y - 15.0) ** 2 + (x - 15.0) ** 2)
    m = M._contour(g, (0, 0, 0), (1, 1, 1), 8.0)
    assert seen and not any("vtkm" in c.lower() for c in seen[0]), seen
    assert np.linalg.norm(np.asarray(m.points) - 15.0, axis=1) == pytest.approx(8.0, abs=0.4)
