"""After PLAN-3.7 (10.5.2): the inset, a zoomed-in picture of a slice crop in a corner box with lines to the crop."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import project as pj
from tomoreveal import storyboard as sb


def _frame(ds, spec, p):
    return [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == p["id"]][5]


def test_the_inset_is_drawn_in_its_corner(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); p = sb.new_part("overview", motion="none", seconds=1.0); spec["shots"] = [p]
    p["slice_crop"] = {"x": [60, 120], "y": [90, 150], "outside": "dim", "dim": 0.3}
    f = _frame(ds, spec, p); plain = ren.draw(f, spec, (480, 270), annotate=False)
    cam = ren.pl.camera.position
    p["slice_crop"]["inset"] = {"corner": "tr", "size": 0.3, "lines": True}
    f = _frame(ds, spec, p); withi = ren.draw(f, spec, (480, 270), annotate=False)
    assert ren.pl.camera.position == cam  # the frame's own camera after the inset (clicks in the preview)
    w = int(480 * 0.3) // 2 * 2; h = int(round(w * 270 / 480)) // 2 * 2; m = int(round(0.03 * 270))
    box = (slice(m, m + h), slice(480 - m - w, 480 - m))
    assert not np.array_equal(withi[box], plain[box])  # the corner shows the zoomed picture
    inside = withi[m + 3:m + h - 3, 480 - m - w + 3:480 - m - 3].astype(float)
    assert inside.std() > 10  # (the slice's grain, close up)
    far = (slice(200, 260), slice(20, 100)); assert np.array_equal(withi[far], plain[far])  # the rest untouched
    p["slice_crop"]["inset"]["corner"] = "bl"; bl = ren.draw(_frame(ds, spec, p), spec, (480, 270), annotate=False)
    assert np.array_equal(bl[box], plain[box])
    assert "inset" in pj.requires_of(spec)
    p["slice_crop"].pop("inset"); assert "inset" not in pj.requires_of(spec)
    assert np.array_equal(ren.draw(_frame(ds, spec, p), spec, (480, 270), annotate=False), plain)


QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_inset_row(window):
    app, win, errors = window
    from PySide6 import QtWidgets as QtW
    p = next(q for q in win.spec["shots"] if q["type"] == "overview"); pid = p["id"]
    win.parts_panel.set(pid, "slice_crop", {"x": [60, 120], "y": [90, 150], "outside": "dim"}, rebuild=True)
    win.editor.record_pending(); win.select_part(pid); pump(app)

    def page():
        return win.inspector.pages["part"]["page"]
    for sec in page().findChildren(QtW.QWidget):  # (Slice crop sits under More settings)
        if hasattr(sec, "set_open"):
            sec.set_open(True)
    pump(app)
    box = next(c for c in page().findChildren(QtW.QCheckBox) if c.text() == "Inset")
    assert box.toolTip() and not box.isChecked()
    h0 = win.editor.history.pos
    box.setChecked(True); win.editor.record_pending(); pump(app)
    assert win.parts_panel.part(pid)["slice_crop"]["inset"]["corner"] == "br" and win.editor.history.pos == h0 + 1
    for sec in page().findChildren(QtW.QWidget):
        if hasattr(sec, "set_open"):
            sec.set_open(True)
    pump(app)
    assert page().minimumSizeHint().width() <= 360
    lines = next(c for c in page().findChildren(QtW.QCheckBox) if c.text() == "Lines"); assert lines.toolTip()
    assert not errors, errors
