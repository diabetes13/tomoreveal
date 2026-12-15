"""2026-12-15 (the user's list): a camera path through points looks from its own angle (straight above, an angle you
set, or from behind looking ahead); new points go on a flat plane at the top, painted faintly over the view from above;
the camera's corner picture has no legend; text boxes and labels get a size, spacing rows named as spacing, and the
item's More is a drop-down."""
import copy

import numpy as np
from PySide6 import QtWidgets as QtW

from tomoreveal import annotations as an
from tomoreveal import project as pj
from tomoreveal import storyboard as sb
from test_arrows import window  # noqa: F401 (fixture)
from test_paths_36 import _draw

PTS = [[40.0, 60.0, 30.0], [120.0, 160.0, 30.0], [200.0, 260.0, 30.0]]


def _path_spec(ds, look_from=None):
    import tomoreveal as tr
    spec = tr.default_spec(ds)
    p = sb.new_part("path", seconds=4, source=dict(kind="points", items=[]), interp=2,
                    waypoints=[dict(point=list(q)) for q in PTS])
    if look_from is not None:
        p["look_from"] = look_from
    spec["shots"] = [p]
    return spec, p


def _dirs(ds, spec, pid):
    """Unit vectors from what the camera looks at to the camera, over the path's main frames."""
    plan = sb.build_plan(copy.deepcopy(spec), ds); fr = sb.Framer(ds.shape, 16 / 9, 30.0)
    from tomoreveal import camera
    out = []
    for f in plan.frames:
        if f.get("part") == pid and f["phase"] == "main":
            pos, foc, _, _, _ = camera.pose_camera(fr, f["pose"]); d = pos - foc; out.append(d / np.linalg.norm(d))
    return np.array(out)


def test_a_points_path_looks_from_the_angle_chosen(studio):
    ds = studio.ds
    spec, p = _path_spec(ds)
    main = _dirs(ds, spec, p["id"])
    fr = sb.Framer(ds.shape, 16 / 9, 30.0); want, _ = fr.axes(42.0, 0.0)
    assert np.allclose(main, want, atol=1e-3)  # nothing chosen: the main view's angle, as before
    assert "path_look_from" not in pj.requires_of(spec)
    spec, p = _path_spec(ds, {"kind": "above"})
    assert np.allclose(_dirs(ds, spec, p["id"]), [0, 0, 1], atol=1e-3)
    assert "path_look_from" in pj.requires_of(spec)
    spec, p = _path_spec(ds, {"kind": "angle", "tilt": 60.0, "az": 30.0})
    want, _ = fr.axes(60.0, 30.0)
    assert np.allclose(_dirs(ds, spec, p["id"]), want, atol=1e-3)
    spec, p = _path_spec(ds, {"kind": "behind", "tilt": 30.0})
    d = _dirs(ds, spec, p["id"])
    T = np.asarray(PTS[-1]) - PTS[0]; T[2] = 0; T /= np.linalg.norm(T)
    assert (d @ T < -0.7).all() and (d[:, 2] > 0.4).all()  # behind the way it goes, above it, looking ahead and down


def _new_path(app, win):
    win.show_step(win.STEP_MOVIE); _draw(app, win)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    win.editor.add_points_path(ov["id"]); _draw(app, win)
    return win.top_edit["pid"]


def test_new_points_go_on_a_plane_at_the_top_painted_over_the_view(window):
    app, win, errs = window
    from tomoreveal import gui_topview as tv
    pid = _new_path(app, win); p = win.parts_panel.part(pid)
    assert p["place_on"] == "plane" and tv.on_plane(p)
    top = tv.plane_height(win, p); assert top == win.st.ds.shape[0] - 1
    for f in ((0.4, 0.45), (0.6, 0.5), (0.5, 0.6)):
        win.on_click(*f); _draw(app, win)
    wps = win.parts_panel.part(pid)["waypoints"]
    assert len(wps) == 3 and all(abs(w["point"][2] - top) < 1e-6 for w in wps)
    painted = []
    orig = tv.paint_plane
    tv.paint_plane = lambda p_, prev, w_: (painted.append(1), orig(p_, prev, w_))[1]
    try:
        win.prev.repaint(); app.processEvents()
    finally:
        tv.paint_plane = orig
    assert painted
    # the corner picture is drawn without the legend or other things on the picture
    calls = []; ren = win.st.ren; draw = ren.draw
    ren.draw = lambda *a, **k: (calls.append(k), draw(*a, **k))[1]
    try:
        _draw(app, win)
    finally:
        ren.draw = draw
    assert win._cam_inset is not None and any(k.get("annotate") is False for k in calls)
    # Points go: on the top surface (the choice in the path's settings)
    cb = next(c for c in win.findChildren(QtW.QComboBox) if c.findData("plane") >= 0 and c.findData("surface") >= 0)
    cb.setCurrentIndex(cb.findData("surface")); cb.activated.emit(cb.currentIndex()); _draw(app, win)
    assert win.parts_panel.part(pid)["place_on"] == "surface" and not tv.on_plane(win.parts_panel.part(pid))
    tv.stop(win); assert not errs, errs


def test_looks_from_in_the_path_settings(window):
    app, win, errs = window
    pid = _new_path(app, win)
    cb = next(c for c in win.findChildren(QtW.QComboBox) if c.findData("behind") >= 0)
    cb.setCurrentIndex(cb.findData("angle")); cb.activated.emit(cb.currentIndex()); _draw(app, win)
    lf = win.parts_panel.part(pid)["look_from"]
    assert lf["kind"] == "angle" and lf["tilt"] == 42.0
    tilt = next(s for s in win.findChildren(QtW.QDoubleSpinBox) if s.prefix() == "tilt " and s.isVisibleTo(win))
    tilt.setValue(70); _draw(app, win)
    assert win.parts_panel.part(pid)["look_from"]["tilt"] == 70.0
    for _ in range(3):  # Undo brings back the main view's angle before it takes the path away
        win.editor.undo(); _draw(app, win)
        if win.parts_panel.part(pid) is None or win.parts_panel.part(pid).get("look_from") is None:
            break
    assert win.parts_panel.part(pid) is not None and win.parts_panel.part(pid).get("look_from") is None
    from tomoreveal import gui_topview as tv
    tv.stop(win); assert not errs, errs


def test_text_size_spacing_names_and_the_more_drop_down(window):
    app, win, errs = window
    t = an.new_text("Vesicles"); a = an.new_arrow([100.0, 100.0, 20.0], None, None, "a label")
    win.spec.setdefault("annotations", []).extend([t, a]); win.editor.commit(); _draw(app, win)
    win.select_label(("ann", t["id"])); _draw(app, win)
    panel = win.ann_panel; h0 = win.editor.history.pos
    panel.size_spin.setValue(150); _draw(app, win)
    assert an.find(win.spec, t["id"])["style"]["size"] == 1.5 and win.editor.history.pos == h0 + 1
    names = [s.prefix() for s in panel.details.findChildren(QtW.QDoubleSpinBox)]
    assert {"letter spacing ", "line spacing ", "room round text ", "corner roundness "} <= set(names), names
    from tomoreveal.gui_fold import Fold
    assert any(f._text == "Spacing and corners" for f in panel.details.findChildren(Fold))
    more = next(b for b in panel.details.findChildren(QtW.QPushButton) if b.text() == "More")
    assert more.menu() is panel.more_menu
    panel.more_menu.aboutToShow.emit()
    texts = [x.text() for x in panel.more_menu.actions()]
    assert "Duplicate" in texts and "Delete" in texts
    panel.more_menu.aboutToShow.emit()  # filled again, not twice
    assert [x.text() for x in panel.more_menu.actions()] == texts
    win.select_label(("ann", a["id"])); _draw(app, win)
    panel.size_spin.setValue(80); _draw(app, win)
    assert an.find(win.spec, a["id"])["label"]["size"] == 0.8
    panel.size_spin.setValue(100); _draw(app, win)
    assert "size" not in an.find(win.spec, a["id"])["label"]
    assert not errs, errs
