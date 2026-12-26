"""25 Dec 2026: the review with every skill: the points met in the window (numbers as in its report), and damaged .ply files."""
import copy
import os
import subprocess
import sys
import time

import numpy as np
import pytest

from tomoreveal import annotations as an, cuts as cm, models as M, storyboard as sb
from test_levels import _part, normal  # noqa: F401 (fixture)
from test_models import write_pdb
from test_mrc_headers import ball_files, job
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def wait(app, seconds, until=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        app.processEvents(); time.sleep(0.01)


def in_view(win, label):
    """Whether the open part's row (also in its folds) with these words is there to be seen"""
    from PySide6 import QtWidgets as Q
    from tomoreveal.gui_fold import _row_label
    f = win.parts_panel.rows[win.parts_panel.open_id]["form"]
    return any(g.isRowVisible(i) for g in [f] + f.parentWidget().findChildren(Q.QFormLayout) for i in range(g.rowCount()) if _row_label(g, i) == label)


def test_5_a_flip_says_that_models_no_longer_fit(window, tmp_path):  # noqa: F811
    app, win, errs = window; path = str(tmp_path / "m.pdb"); write_pdb(path)
    job(app, win, lambda: win.flip_volume(("x",))); assert "mirror" not in win.msg_lbl.text()  # (no model: nothing to say)
    m = M.new_model(path, "m"); m["place"] = dict(centre=[90.0, 150.0, 20.0], rot=[1.0, 0.0, 0.0, 0.0], on=None, fit=dict(fits=[], chosen=0)); win.spec["models"] = [m]
    win.editor.commit(); wait(app, 20, lambda: not win.busy and win.st.models); job(app, win, lambda: win.flip_volume(("x", "y")))
    wait(app, 20, lambda: not win.busy); wait(app, 0.3, lambda: win.busy); wait(app, 20, lambda: not win.busy); assert "mirror image" in win.msg_lbl.text() and "Fit it again" in win.msg_lbl.text()
    win.say(""); job(app, win, lambda: win.flip_volume(())); wait(app, 0.3, lambda: win.busy); wait(app, 20, lambda: not win.busy); assert "mirror" not in win.msg_lbl.text()  # (two at once: only turned)


def test_10_the_check_list_doubts_one_angstrom(window, monkeypatch):  # noqa: F811
    from tomoreveal import gui_guide, gui_preflight
    app, win, errs = window; win.spec.pop("data", None); rows = lambda: {r[0]: r for r in win.preflight.checks()} if hasattr(win, "preflight") and hasattr(win.preflight, "checks") else None  # noqa: E731
    monkeypatch.setattr(win.st.ds, "vox", 1.0); assert "probably wrong" in gui_guide.voxel_problem(win)
    pf = next(w for w in win.findChildren(gui_preflight.Preflight)); got = rows() or {r[0]: r for r in pf.checks()}
    assert got["voxel"][1] == "warn" and "probably wrong" in got["voxel"][2]
    win.spec["data"] = {"voxel_size_nm": 0.1}; assert gui_guide.voxel_problem(win) is None


def test_11_a_part_made_shorter_in_the_window_keeps_its_labels(window):  # noqa: F811
    from tomoreveal import auto_labels as al
    app, win, errs = window; p = sb.new_part("overview", motion="spin", angle=360, seconds=10); win.editor.insert(p, None); win.select_part(p["id"]); pump(app)
    b = win.ann_panel.auto_btn; b.menu().aboutToShow.emit(); b.acts["part"].trigger(); pump(app); n = len(al.of_part(win.spec, p["id"])); assert n >= 5
    win.editor.resized(p["id"], 4.0); pump(app, 30); assert len(al.of_part(win.spec, p["id"])) == n
    assert {k for f in win.timeline.canvas.plan.frames for k in f.get("ann") or ()} >= {a["id"] for a in al.of_part(win.spec, p["id"])}
    win.editor.undo(); pump(app); assert next(q for q in win.spec["shots"] if q["id"] == p["id"])["seconds"] == 10 and not errs


def test_12_everything_moves_along_when_the_voxels_become_cubes(window, tmp_path):  # noqa: F811
    app, win, errs = window; t, lab = ball_files(tmp_path)
    for key in [s["key"] for s in win.st.seg_sources] + ["file:" + p for p in win.st.tomo_files]:
        job(app, win, lambda key=key: win.data.run(lambda log: win.st.remove_source(key, log=log, make_renderer=False)))
    job(app, win, lambda: win.data.add_files([t, lab])); k = next(k for k, b in win.st.ds.bbox.items() if b is not None and not win.st.ds.classes[k].get("background"))
    middle = lambda: np.array([(s.start + s.stop - 1) / 2 for s in win.st.ds.bbox[k]][::-1])  # noqa: E731
    key = win.st.ds.classes[k]["key"]; path = sb.new_part("path", source={"kind": "points", "items": []}, seconds=3)
    path["waypoints"] = [{"point": middle().tolist()}, {"point": (middle() + [5, 5, 6]).tolist()}]; close = sb.focus_shot({"items": [{"structure": key, "component": 1}]}, "x")
    cut = cm.new_cut("box", win.st.ds.shape); cut["box"]["z"] = [10, 40]; slide = sb.new_part("slide_up"); slide["from"], slide["to"] = 5, 50
    win.spec["shots"] = [slide, path, close]; win.spec["cuts"] = [cut]; win.spec["clip"] = {"x": None, "y": None, "z": [6, 53]}
    win.spec["annotations"] = [an.new_arrow(middle().tolist(), key, 1, "x")]; win.editor.commit(); pump(app, 20); was = copy.deepcopy(win.spec); steps = len(win.editor.history.states)
    job(app, win, win.data.cubes_cb.click); s = win.spec; assert win.st.ds.shape[0] == 20
    tip = lambda: np.linalg.norm(np.array(win.spec["annotations"][0]["anchor"]["xyz"]) - middle())  # noqa: E731
    assert tip() < 1.0 and np.linalg.norm(np.array(s["shots"][1]["waypoints"][0]["point"]) - middle()) < 1.0
    assert s["cuts"][0]["box"]["z"] == [3, 13] and s["clip"]["z"] == [2, 17] and s["shots"][0]["from"] == 1 and s["shots"][0]["to"] == 16
    assert s["shots"][2]["target"]["items"][0]["component"] == 1 and "start again" not in win.msg_lbl.text() and "equal_voxels" not in s
    assert len(win.editor.history.states) >= steps and win.editor.history.can_undo  # (Undo goes on)
    job(app, win, win.data.cubes_cb.click); s = win.spec; assert win.st.ds.shape[0] == 60 and s["equal_voxels"] == was["equal_voxels"] and tip() < 1.0
    assert abs(s["clip"]["z"][0] - 6) <= 2 and abs(s["clip"]["z"][1] - 53) <= 2 and not errs


def _ply(path, cut=1.0, bad=False, quads=False, order="little"):
    import pyvista as pv
    m = pv.Sphere(); e = "<" if order == "little" else ">"; pts = np.asarray(m.points, e + "f4"); tri = np.asarray(m.faces).reshape(-1, 4)[:, 1:].astype(e + "i4").copy()
    if bad:
        tri[7, 1] = len(pts) + 3
    body = pts.tobytes()
    for i, t in enumerate(tri):
        t = np.append(t, t[2]) if quads and i % 2 else t; body += bytes([len(t)]) + np.asarray(t, e + "i4").tobytes()
    head = (f"ply\nformat binary_{order}_endian 1.0\ncomment made here\nelement vertex {len(pts)}\nproperty float x\nproperty float y\nproperty float z\n"
            f"element face {len(tri)}\nproperty list uchar int vertex_indices\nend_header\n").encode()
    data = head + body; open(path, "wb").write(data[:int(len(data) * cut)]); return path


def test_17_a_damaged_ply_is_refused_in_words(tmp_path):
    p = str(tmp_path / "m.ply")
    for kw in (dict(cut=0.95), dict(cut=0.6), dict(cut=0.2), dict(cut=0.01), dict(bad=True), dict(quads=True, cut=0.97), dict(quads=True, bad=True), dict(order="big", cut=0.9)):
        _ply(p, **kw)
        with pytest.raises(M.UserError, match="damaged or was not copied to the end"):
            M._check_ply(p)
    for kw in ({}, dict(quads=True), dict(order="big")):
        _ply(p, **kw); M._check_ply(p); assert M.read(p).mesh.n_cells > 100
        os.utime(p, (1, 1 + len(kw)))
    import pyvista as pv
    for binary in (True, False):  # (as other programs write them, with normals)
        q = str(tmp_path / f"pv{binary}.ply"); pv.Sphere().save(q, binary=binary); M._check_ply(q); assert M.read(q).mesh.n_cells > 100
    from tomoreveal import blender_script as BS
    q = str(tmp_path / "ours.ply"); BS.write_ply(q, np.random.rand(9, 3), np.arange(9).reshape(3, 3)); M._check_ply(q)


def test_17_the_program_goes_on(tmp_path):
    p = _ply(str(tmp_path / "half.ply"), cut=0.95); code = f"from tomoreveal import models as M\ntry:\n    M.read({p!r})\nexcept M.UserError as e:\n    print('said', e)"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120); assert r.returncode == 0 and "said half.ply is damaged" in r.stdout


def test_18_options_stay_when_a_choice_makes_the_rows_again(window):  # noqa: F811
    from PySide6 import QtWidgets as Q
    app, win, errs = window; win.show(); win.levels.set_on(True); pid = _part(win, "overview", motion="none"); pump(app)
    form = win.parts_panel.rows[pid]["form"]; cb = next(c for c in form.parentWidget().findChildren(Q.QComboBox) if c.findData("spin") >= 0 or any("spin" in c.itemText(i) for i in range(c.count())))
    i = next(i for i in range(cb.count()) if "spin" in cb.itemText(i)); cb.setCurrentIndex(i); cb.activated.emit(i); pump(app, 40)
    for label in ("Axis", "Centre", "Motion", "Move an object"):
        assert in_view(win, label), label
    win.levels.set_on(False); pump(app); assert not in_view(win, "Axis"); win.levels.set_on(True); pump(app); assert in_view(win, "Axis") and not errs


def test_18_a_changed_motion_stays_in_view_in_normal(normal):  # noqa: F811
    from PySide6 import QtWidgets
    win = normal; app = QtWidgets.QApplication.instance(); pid = _part(win, "overview", motion="spin"); assert not in_view(win, "Motion")
    win.parts_panel.set(pid, "steady_zoom", None, rebuild=True); pump(app, 30); assert in_view(win, "Motion")


def test_19_the_undo_beside_a_message_stays(window):  # noqa: F811
    app, win, errs = window; win.show(); b = win.ann_panel.auto_btn; b.menu().aboutToShow.emit(); b.acts["all"].trigger()
    assert not win.snack.isHidden() and "label" in win.msg_lbl.text(); wait(app, 2.0); assert not win.snack.isHidden() and "label" in win.msg_lbl.text()
    p = win.spec["shots"][0]; win.parts_panel.set(p["id"], "seconds", 3.0); wait(app, 2.0, lambda: win.snack.isHidden()); assert win.snack.isHidden()  # another change: gone


def test_20_search_finds_the_advanced_commands_and_a_parts_options(normal):  # noqa: F811
    from tomoreveal import gui_search as gs
    from PySide6 import QtWidgets
    win = normal; app = QtWidgets.QApplication.instance()
    for text in ("send to blender", "import parts", "less motion", "lock all parts"):
        hits = [h for h in gs.results(win, text) if h.kind == "Command"]; assert hits and "Advanced" in hits[0].detail, text
    ran = []; act = next(a for a in win.levels.actions if "Import parts" in a.text()); act.triggered.disconnect(); act.triggered.connect(lambda: ran.append(1))
    next(h for h in gs.results(win, "import parts") if h.kind == "Command").go(); assert ran and win.levels.on; win.levels.set_on(False)
    pid = _part(win, "overview", motion="spin"); hit = next(h for h in gs.results(win, "slow down at the end") if h.kind == "Setting"); hit.go(); pump(app, 20)
    assert win.levels.on and win.parts_panel.open_id == pid and in_view(win, "Slow down at the end")
    from PySide6 import QtWidgets as Q
    assert any(w.property("tomoreveal_flash") for w in win.inspector.findChildren(Q.QWidget))
