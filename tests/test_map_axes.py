"""Plan fix3, P-03: a density map is read in x, y, z order whatever order its file has; projects made before this say so once."""
import copy
import itertools
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M, project as pj, storyboard as sb, trparts
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

N, VOX, START = (48, 40, 32), (2.0, 3.0, 4.0), (5, -7, 11)  # x, y, z
SAID = "drawn mirrored or turned before, now the right way round. Fit or place again."


def spiral():
    """A right-handed spiral with a mark at one end: (z, y, x)."""
    z, y, x = np.indices(N[::-1]).astype(float); a = np.zeros(N[::-1], np.float32)
    for t in np.linspace(0, 10, 100):
        a = np.maximum(a, np.exp(-((x - 24 - 10 * np.cos(t)) ** 2 + (y - 20 - 10 * np.sin(t)) ** 2 + (z - 4 - 2.4 * t) ** 2) / 4))
    a[2:5, 18:23, 40:46] = 1
    return a


def write(path, order=(0, 1, 2), a=None, origin=None, codes=None):
    """The map stored with axis order[0] along its columns, order[1] along its rows, order[2] along its sections."""
    import mrcfile
    a = spiral() if a is None else a
    with mrcfile.new(path, overwrite=True, compression="gzip" if path.endswith(".gz") else None) as m:
        m.set_data(np.transpose(a, [2 - order[2], 2 - order[1], 2 - order[0]]).astype(np.float32).copy()); h = m.header
        h.mapc, h.mapr, h.maps = codes or [o + 1 for o in order]
        h.mx, h.my, h.mz = a.shape[::-1]; h.cella.x, h.cella.y, h.cella.z = [n * v for n, v in zip(a.shape[::-1], VOX)]
        h.nxstart, h.nystart, h.nzstart = [START[o] for o in order]
        if origin:
            h.origin.x, h.origin.y, h.origin.z = origin
    return path


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
@pytest.mark.parametrize("ext", [".mrc", ".map.gz"])
def test_every_order_gives_the_same_map(tmp_path, order, ext):
    p = write(str(tmp_path / f"m{ext}"), order); a, o, st = M.read(p).map
    assert a.shape == N[::-1] and np.allclose(a, spiral()) and np.allclose(st, VOX) and np.allclose(o, np.array(START) * VOX)
    p = write(str(tmp_path / f"o{ext}"), order, origin=(10.0, 20.0, 30.0)); assert np.allclose(M.read(p).map[1], (10, 20, 30))
    m = M.new_model(p); assert m["axes"] == [i + 1 for i in order]
    s = {"models": [m]}; assert ("map_axes" in pj.requires_of(s)) == (order != (0, 1, 2))


def test_a_large_map_and_a_header_that_makes_no_sense(tmp_path, monkeypatch):
    p = write(str(tmp_path / "zyx.mrc"), (2, 1, 0)); q = write(str(tmp_path / "odd.mrc"), codes=(0, 0, 0))
    a = M.read(q); assert np.allclose(a.map[0], spiral()) and "axis order" in a.note and M.new_model(q)["axes"] == [1, 2, 3]
    monkeypatch.setattr(M, "BIG_MAP", 100); a, o, st = M.read(p).map
    assert np.allclose(a, spiral()[::2, ::2, ::2]) and np.allclose(st, np.array(VOX) * 2) and np.allclose(o, np.array(START) * VOX)


def test_a_tomogram_in_another_order_is_only_warned_about(tmp_path):
    a = np.random.default_rng(0).normal(0, 1, N[::-1]).astype(np.float32)
    for order, warned in (((0, 1, 2), False), ((2, 1, 0), True)):
        p = write(str(tmp_path / f"t{warned}.mrc"), order, a); said = []
        st = tr.Studio(headless=True); st.add_files([p], log=lambda *t: said.append(" ".join(map(str, t))), make_renderer=False)
        assert any("stored in another axis order" in t for t in said) == warned
        assert np.array_equal(st.tomo_files[st._norm(p)]["arr"], np.transpose(a, [2 - order[2], 2 - order[1], 2 - order[0]]))  # nothing is turned


def old_project(tmp_path, demo):
    """(settings, {name: file}) with four maps in another order and one in the usual order; no notes of the axes yet."""
    a = np.zeros((20, 24, 28), np.float32); a[5:15, 5:12, 8:20] = 1; f = {}
    for n in ("clicked", "unplaced", "follower", "in a part"):
        f[n] = write(str(tmp_path / f"{n}.mrc"), (1, 0, 2), a)
    f["usual"] = write(str(tmp_path / "usual.mrc"), (0, 1, 2), a); f["bent"] = str(tmp_path / "bent.stl")
    import pyvista as pv
    pv.Cube(x_length=120, y_length=60, z_length=30).triangulate().save(f["bent"])
    at = lambda **k: dict(centre=[100.0, 100.0, 20.0], rot=[1.0, 0, 0, 0], **k)
    fit = dict(fits=[], chosen=0, moved=False, structure="membrane"); ms = {}
    for n, p in f.items():
        ms[n] = m = M.new_model(p); m.pop("axes", None)
    ms["bent"]["place"] = at(); ms["clicked"]["place"] = at(fit=dict(fit)); ms["usual"]["place"] = at(fit=dict(fit)); ms["follower"]["follow"] = ms["bent"]["id"]
    step = {M.key_of(ms["in a part"]): at(fit=dict(fit))}
    return list(ms.values()), step, f


def test_an_older_project_is_told_once_and_its_fits_go(tmp_path, demo):
    ms, step, f = old_project(tmp_path, demo); p = sb.new_part("hold", seconds=1.0); p["model_place"] = step
    data = {"spec": {"models": ms, "shots": [p]}, "sources": []}; os.replace(f["unplaced"], f["unplaced"] + "x")
    sp = pj.project_spec(data, []); by = {m["name"]: m for m in sp["models"]}
    said = data.pop(pj.TURNED_MAPS); assert said == ["clicked", "follower", "in a part"]
    assert "fit" not in by["clicked"]["place"] and "fit" in by["usual"]["place"] and "fit" not in list(sp["shots"][0]["model_place"].values())[0]
    assert by["clicked"]["axes"] == [2, 1, 3] and by["usual"]["axes"] == [1, 2, 3] and "axes" not in by["unplaced"] and "axes" not in by["bent"]
    os.replace(f["unplaced"] + "x", f["unplaced"]); data = {"spec": sp, "sources": []}
    sp = pj.project_spec(data, []); assert data.pop(pj.TURNED_MAPS) == ["unplaced"]  # (the file is back)
    data = {"spec": sp, "sources": []}; pj.project_spec(data, []); assert pj.TURNED_MAPS not in data


def test_the_window_says_it_once(window, tmp_path, demo, monkeypatch):
    from PySide6 import QtCore
    app, win, errs = window; P = win.project; ms, step, f = old_project(tmp_path, demo); said = []
    real = win.working.add; monkeypatch.setattr(win.working, "add", lambda t: (said.append(t), real(t))[1])

    def wait():
        for _ in range(200):
            pump(app, 5)
            if win.worker is not None and win.worker.isRunning():
                loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    from tomoreveal import gui_models as gm
    gm.add(win, f["clicked"]); wait(); win.clicks.end(); assert win.spec["models"][0]["axes"] == [2, 1, 3] and not said  # a new one: nothing to say
    win.spec["models"][:] = ms; win.spec["shots"][0]["model_place"] = step; win.editor.commit(); wait()
    path = str(tmp_path / ("m" + pj.EXT)); P.save_to(path); d = json.load(open(path, encoding="utf-8"))
    for m in d["spec"]["models"]:
        m.pop("axes", None)
    json.dump(d, open(path, "w", encoding="utf-8")); said.clear()
    P.open(path); wait()
    assert len(said) == 1 and said[0] == f"clicked, unplaced, follower and in a part: {SAID}" and P.dirty
    from tomoreveal import methods
    assert not (win.spec["models"][0].get("place") or {}).get("fit") and "fitted into" not in methods.paragraph(
        {**win.spec, "models": [m for m in win.spec["models"] if m["name"] != "usual"]}, win.st.ds, methods.sources(win.st))
    P.save_to(path); said.clear(); P.open(path); wait(); assert not said and not P.dirty and not errs


def test_the_command_and_imported_parts_say_it(tmp_path, demo, needs_3d):
    from tomoreveal import prepare
    ms, step, f = old_project(tmp_path, demo); st = tr.Studio(headless=True)
    st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False); s = tr.default_spec(st.ds); s["models"] = ms
    path = str(tmp_path / ("c" + pj.EXT)); json.dump(pj.with_file_facts(pj.make_project(pj.source_state(st), s), path), open(path, "w", encoding="utf-8"))
    said = []; _st, sp, _d = prepare.open_project(path, log=lambda *t: said.append(" ".join(map(str, t))))
    assert sum(SAID in t for t in said) == 1 and not (sp["models"][0]["place"] or {}).get("fit")
    here = tr.default_spec(st.ds); p = sb.new_part("hold", seconds=1.0)
    new, _ids = trparts.imported(here, {"parts": [p], "models": copy.deepcopy(ms)}, {}, "same")
    from tomoreveal import map_axes
    assert map_axes.check(new) == ["clicked", "unplaced", "follower", "in a part"]
