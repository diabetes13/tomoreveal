"""After PLAN-3.7 (11.5): objects lifted out of the tomogram (rise, turn, come back, a shadow on the slice) and moved
apart (each object away from the middle of them all, and back)."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import objects as ob, project as pj
from tomoreveal import storyboard as sb


def _key(ds, name):
    return next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == name)


def _main(plan, pid):
    return [f for f in plan.frames if f.get("part") == pid and f["phase"] == "main"]


@pytest.mark.parametrize("angle", [None, 90.0, 180.0, 360.0, 720.0])
def test_a_lifted_object_lands_as_it_stood(studio, angle):
    """2026-12-25: it came down half turned (180 degrees, the setting it starts with) and jumped back in the next part."""
    ds = studio.ds; spec = tr.default_spec(ds); a = sb.new_part("overview", motion="none", seconds=3); b = sb.new_part("overview", motion="none", seconds=1)
    a["object_move"] = dict(ob.new_move([(_key(ds, "vesicles"), 1)], kind="lift"), angle=angle)
    spec["shots"] = [a, b]; R = [np.array(f["om"]["R"]) for f in sb.build_plan(spec, ds).frames if f["part"] == a["id"] and f["phase"] == "main"]
    assert np.allclose(R[-1], np.eye(3), atol=0.02)
    turned = max(np.abs(r - np.eye(3)).max() for r in R); assert turned > 0.9  # (it does turn while it is up)
    assert max(np.abs(q - r).max() for q, r in zip(R[1:], R)) < 0.3 * max(1.0, (angle or 0) / 360)  # never at once


def test_lift_and_explode_frames(studio):
    ds = studio.ds; spec = tr.default_spec(ds)
    a = sb.new_part("overview", motion="none", seconds=3.0); b = sb.new_part("hold", seconds=1.0); spec["shots"] = [a, b]
    a["object_move"] = ob.new_move([(_key(ds, "vesicles"), 1)], kind="lift")
    plan = sb.build_plan(copy.deepcopy(spec), ds); m = _main(plan, a["id"])
    lo, hi = ds.targets_box({"items": [{"structure": _key(ds, "vesicles"), "component": 1}]}, pad=False)
    top = 1.5 * (hi[2] - lo[2] + 1)
    dz = [f["om"]["t"][2] for f in m]
    assert dz[0] == 0.0 and max(dz) == pytest.approx(top, rel=1e-3) and dz[-1] == pytest.approx(0.0, abs=1e-6)  # up, back
    mid = m[len(m) // 2]["om"]; assert mid["shadow"] == pytest.approx(1.0) and not np.allclose(mid["R"], np.eye(3))
    assert ob.moved_point(m[len(m) // 2], {"structure": _key(ds, "vesicles"), "component": 1}, [0, 0, 0])[2] == pytest.approx(
        top, rel=1e-3)  # arrows pinned to it rise with it
    assert "lift_explode" in pj.requires_of(spec)
    a["object_move"]["back"] = False  # stays up in the parts after it
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert all(f["om"]["t"][2] == pytest.approx(top, rel=1e-3) for f in plan.frames if f["part"] == b["id"])
    a["object_move"] = ob.new_move([(_key(ds, "vesicles"), None)], kind="explode")
    plan = sb.build_plan(copy.deepcopy(spec), ds); m = _main(plan, a["id"])
    amounts = [f["om"]["ex"]["a"] for f in m]
    assert amounts[0] == 0.0 and max(amounts) == pytest.approx(1.0) and amounts[-1] == pytest.approx(0.0, abs=1e-6)


def test_drawn(studio):
    ds, ren = studio.ds, studio.ren; kv = next(k for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=3.0); spec["shots"] = [p]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[5]
    base = ren.draw(f, spec, (320, 200))
    p["object_move"] = ob.new_move([(ds.classes[kv]["key"], 1)], kind="lift")
    g = _main(sb.build_plan(copy.deepcopy(spec), ds), p["id"]); up = g[len(g) // 2]
    lifted = ren.draw(up, spec, (320, 200))
    act = ren.comp_actors[(kv, 1)]; M = act.GetUserMatrix()
    assert act._moving and M is not None and M.GetElement(2, 3) > 1.0  # moved up
    assert not np.array_equal(lifted, base)
    slice_px = ren.img.point_data["I"].copy()
    up_noshadow = dict(up, om=dict(up["om"], shadow=0.0)); ren.draw(up_noshadow, spec, (320, 200))
    assert slice_px.sum() < ren.img.point_data["I"].sum()  # the shadow darkened the slice
    assert np.array_equal(ren.draw(f, spec, (320, 200)), base)  # and back as before
    p["object_move"] = ob.new_move([(ds.classes[kv]["key"], None)], kind="explode")
    g = _main(sb.build_plan(copy.deepcopy(spec), ds), p["id"]); apart = g[len(g) // 2]
    pts0 = np.asarray(ds.meshes[kv].points).copy()
    out = ren.draw(apart, spec, (320, 200)); sa = ren.actors[kv]
    pts1 = np.asarray(sa._shown_mesh.points)
    assert np.array_equal(np.asarray(ds.meshes[kv].points), pts0)  # the structure's own surface is not touched
    assert sa._moving and len(pts0) == len(pts1) and np.abs(pts1 - pts0).max() > 5.0  # each object moved out
    assert not np.array_equal(out, base) and np.array_equal(ren.draw(f, spec, (320, 200)), base)


QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_rows_in_the_window(window):
    app, win, errors = window
    from PySide6 import QtWidgets as QtW
    ds = win.st.ds; p = next(q for q in win.spec["shots"] if q["type"] == "overview"); pid = p["id"]
    win.parts_panel.set(pid, "object_move", ob.new_move([(_key(ds, "vesicles"), None)], kind="lift"), rebuild=True)
    win.editor.record_pending(); win.select_part(pid); pump(app)
    page = win.inspector.pages["part"]["page"]
    assert page.minimumSizeHint().width() <= 360
    back = next(c for c in page.findChildren(QtW.QCheckBox) if c.text() == "Go back at the end")
    sh = next(c for c in page.findChildren(QtW.QCheckBox) if c.text() == "Shadow on the slice")
    assert back.isChecked() and sh.isChecked() and back.toolTip() and sh.toolTip()
    h0 = win.editor.history.pos
    back.setChecked(False); win.editor.record_pending(); pump(app)
    assert win.parts_panel.part(pid)["object_move"]["back"] is False and win.editor.history.pos == h0 + 1
    page = win.inspector.pages["part"]["page"]
    kind = next(c for c in page.findChildren(QtW.QComboBox) if c.findData("explode") >= 0)
    kind.setCurrentIndex(kind.findData("explode")); kind.activated.emit(kind.currentIndex()); win.editor.record_pending(); pump(app)
    assert win.parts_panel.part(pid)["object_move"]["move"]["kind"] == "explode"
    page = win.inspector.pages["part"]["page"]
    assert not [c for c in page.findChildren(QtW.QCheckBox) if c.text() == "Shadow on the slice" and c.isVisible()]
    assert page.minimumSizeHint().width() <= 360
    assert not errors, errors


def test_explode_of_two_structures_in_the_first_picture(demo, needs_3d):
    """2026-12-15: exploding vesicles and particles together, drawn first thing by a new renderer, raised
    "'Actor' object has no attribute '_shown_mesh'"."""
    import copy
    import tomoreveal as tr
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None); ds = st.ds
    spec = tr.default_spec(ds)
    p = sb.new_part("overview", motion="none", seconds=2.0)
    p["object_move"] = ob.new_move([(_key(ds, "vesicles"), None), (_key(ds, "particles"), None)], kind="explode")
    spec["shots"] = [p]
    frames = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["phase"] == "main"]
    a = st.ren.draw(frames[0], spec, (320, 180), aa="off"); b = st.ren.draw(frames[len(frames) // 3], spec, (320, 180), aa="off")
    assert np.abs(a.astype(int) - b.astype(int)).sum() > 0  # they moved apart
