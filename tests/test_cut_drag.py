"""After PLAN-3.7 (10.1.5): dragging a cut's faces in the picture; the typed numbers follow, one drag = one Undo step."""
import numpy as np
import pytest

from tomoreveal import cuts as cm

GRID = (48, 320, 256)


def test_handles_and_drags():
    box = dict(cm.new_cut("box", GRID), box={"x": [64, 191], "y": [80, 239], "z": None})
    names = [h[0] for h in cm.handles(box, GRID)]
    assert names == ["x0", "x1", "y0", "y1", "z0", "z1", "all"]
    cm.dragged(box, "x1", [10.4, 5, 5], GRID)  # a face moves along its own axis only
    assert box["box"]["x"] == [64, 201] and box["box"]["y"] == [80, 239] and box["box"]["z"] is None
    cm.dragged(box, "x0", [500, 0, 0], GRID)  # never past the other face
    assert box["box"]["x"] == [200, 201]
    cm.dragged(box, "z1", [0, 0, -10], GRID)  # a whole side becomes a range
    assert box["box"]["z"] == [0, 37]
    cm.dragged(box, "all", [100, -100, 3], GRID)  # the whole box keeps its size and stays inside
    assert box["box"]["x"] == [254, 255] and box["box"]["y"] == [0, 159] and box["box"]["z"] == [3, 40]
    pl = dict(cm.new_cut("plane", GRID), plane={"point": [10, 10, 10], "normal": [0, 0, 1]})
    cm.dragged(pl, "along", [7, 7, 5], GRID)  # along its normal only
    assert pl["plane"]["point"] == [10, 10, 15]


QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_drag_a_face_in_the_window(window):
    app, win, errors = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    win.cuts_panel.add("box"); pump(app); win.do_preview(); pump(app)
    c = cm.cuts_of(win.spec)[0]; n0 = win.editor.history.pos; x0 = list(c["box"]["x"])
    from tomoreveal.gui_cutdrag import shown_handles
    hs = {h[0]: h for h in shown_handles(win, win.prev)}
    assert "x1" in hs and "all" in hs
    p = hs["x1"][2]; f0, ok = win.st.ren.project(p); assert ok
    f1, _ = win.st.ren.project(p + np.array([30.0, 0, 0]))
    ov = win.prev.overlay
    assert ov.press(f0, QtCore.Qt.NoModifier)
    for t in (0.3, 0.7, 1.0):
        ov.move((f0[0] + t * (f1[0] - f0[0]), f0[1] + t * (f1[1] - f0[1])), QtCore.Qt.NoModifier)
    ov.release(); pump(app)
    c = cm.cuts_of(win.spec)[0]
    assert c["box"]["x"][0] == x0[0] and abs(c["box"]["x"][1] - (x0[1] + 30)) <= 2, c["box"]
    assert win.editor.history.pos == n0 + 1  # one Undo step for the whole drag
    spins = [s.value() for s in win.cut_settings.findChildren(QtCore.QObject) if s.metaObject().className() == "QSpinBox"]
    assert c["box"]["x"][1] in spins  # the typed numbers follow
    win.editor.undo(); pump(app)
    assert cm.cuts_of(win.spec)[0]["box"]["x"] == x0
    c = cm.cuts_of(win.spec)[0]; c["lock"] = True
    assert ov.press(f0, QtCore.Qt.NoModifier); ov.move(f1, QtCore.Qt.NoModifier); ov.release(); pump(app)
    assert cm.cuts_of(win.spec)[0]["box"]["x"] == x0  # a locked cut stays
    assert not errors, errors
