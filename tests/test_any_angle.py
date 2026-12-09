"""After PLAN-3.7 (10.2.5): a slide along any angle: a tilted plane sweeps through the tomogram (the slice resampled on
it), structures beyond it show; it follows flips and half size; the window's Angle rows."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import project as pj
from tomoreveal import storyboard as sb
from tomoreveal.parts import bin_spec, flip_spec, part_name, plane_range, slice_angle


def _slide(ds, tilt=40.0, turn=30.0):
    spec = tr.default_spec(ds); p = sb.new_part("slide", seconds=2.0)
    p.update(slice_axis="any", slice_angle={"tilt": tilt, "turn": turn}, structures="above")
    p["from"], p["to"] = "first", "last"; spec["shots"] = [p]
    return spec, p


def test_frames_and_settings(studio):
    ds = studio.ds; spec, p = _slide(ds)
    n = slice_angle(p); assert np.linalg.norm(n) == pytest.approx(1.0) and n[2] == pytest.approx(np.cos(np.radians(40)))
    m = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["part"] == p["id"] and f["phase"] == "main"]
    lo, hi = plane_range(n, ds.shape)
    assert all(f["ax"] == "any" and np.allclose(f["an"], n, atol=1e-6) for f in m)
    assert m[0]["ak"] == pytest.approx(lo, abs=0.01) and m[-1]["ak"] == pytest.approx(hi, abs=0.01)
    assert sb.state_key(m[0]) != sb.state_key(dict(m[0], an=[0, 0, 1.0]))  # its direction is part of the picture
    assert "any_angle" in pj.requires_of(spec) and part_name(p).startswith("Slide at an angle")
    # a flip keeps the same plane (direction mirrored, distance from the middle the same); half size halves distances
    q = copy.deepcopy(spec); flip_spec(q, ds.shape, ["x"]); nq = slice_angle(q["shots"][0])
    assert np.allclose(nq, n * [-1, 1, 1], atol=1e-6)
    q = copy.deepcopy(spec); q["shots"][0]["from"] = -20.0; bin_spec(q, 0.5, (24, 160, 128))
    assert q["shots"][0]["from"] == pytest.approx(-10.0) and slice_angle(q["shots"][0]) == pytest.approx(n)


def test_drawn(studio):
    ds, ren = studio.ds, studio.ren; spec, p = _slide(ds)
    m = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f["part"] == p["id"] and f["phase"] == "main"]
    f = m[len(m) // 2]; img = ren.draw(f, spec, (320, 200))
    act = ren.angle_actor; n = np.asarray(f["an"])
    assert act.GetVisibility() and not ren.slice_actor.GetVisibility()
    assert np.allclose(ren.plane.GetNormal(), n, atol=1e-6)  # structures beyond the plane show
    vals = np.asarray(act._img.point_data["I"]); inside = vals[~np.isnan(vals)]
    assert np.isnan(vals).any() and inside.size > 1000 and inside.std() > 5  # the tomogram on the plane, nothing outside
    plain = dict(m[0], ax=None, an=None); plain.pop("ax"); plain.pop("an"); plain.pop("ak")
    ren.draw(plain, spec, (320, 200))
    assert not act.GetVisibility() and np.allclose(ren.plane.GetNormal(), [0, 0, 1])  # back to the Z slice
    assert not np.array_equal(img, ren.draw(plain, spec, (320, 200)))


QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_angle_rows(window):
    app, win, errors = window
    from PySide6 import QtWidgets as QtW
    p = next(q for q in win.spec["shots"] if q["type"] == "slide"); pid = p["id"]
    win.select_part(pid); pump(app)

    def page():
        return win.inspector.pages["part"]["page"]
    along = next(c for c in page().findChildren(QtW.QComboBox) if c.findData("any") >= 0)
    h0 = win.editor.history.pos
    along.setCurrentIndex(along.findData("any")); along.activated.emit(along.currentIndex()); win.editor.record_pending(); pump(app)
    part = win.parts_panel.part(pid)
    assert part["slice_axis"] == "any" and part["slice_angle"] == {"tilt": 30.0, "turn": 0.0} and win.editor.history.pos == h0 + 1
    cam = next(b for b in page().findChildren(QtW.QPushButton) if b.text() == "Use the camera's direction")
    assert cam.toolTip(); cam.click(); win.editor.record_pending(); pump(app)
    a = win.parts_panel.part(pid)["slice_angle"]; assert 0.0 <= a["tilt"] <= 90.0 and win.editor.history.pos == h0 + 2
    assert page().minimumSizeHint().width() <= 360
    win.do_preview(); pump(app); assert not errors, errors
