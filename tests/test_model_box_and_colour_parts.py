"""2026-12-16 (the user's list): + Add model… gives a box in the scene, put by a click, and the model itself shows in
its zoom-in; a structure's Colour by can be in some parts of the movie only; the Make movie tiles have no pictures."""
import numpy as np
import pytest

from tomoreveal import look as lk
from tomoreveal import models as M
from tomoreveal import storyboard as sb
from test_models import pdb  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def _wait(app, win):
    from PySide6 import QtCore
    if win.worker is not None and win.worker.isRunning():
        loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
    pump(app, 30)


def _on(spec):
    return [p for p in spec["shots"] if p.get("on", True)]


def test_a_new_model_is_a_box_put_by_a_click_and_shows_in_its_zoom_in(window, pdb, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)
    win.show_step(win.STEP_MOVIE); pump(app)
    h0 = win.editor.history.pos
    win.models_box.add_btn.click(); _wait(app, win)
    m = M.models_of(win.spec)[0]; key = M.key_of(m); mid = m["id"]
    assert m["marker"] == "box" and all((p.get("each") or {}).get(key) == "hide" for p in _on(win.spec))
    assert "box" in gm.words(win.spec, key) and "zoom-in" in gm.words(win.spec, key)
    assert isinstance(win.clicks.mode, gm.PlaceNew) and "box" in win.clicks.mode.text(win)
    # the box is drawn in the preview: the model is left out, its marker stands for it
    win.do_preview(); pump(app)
    acts = win.st.ren.marker_actors.get(win.st.ds.id_of(key))
    assert acts is not None and acts[0].GetVisibility()
    # a click puts its middle there (one Undo step), and the message offers the zoom-in
    monkeypatch.setattr(win.st.ren, "pick", lambda fx, fy: None)
    monkeypatch.setattr(win.st.ren, "point_under", lambda fx, fy, fast=False: ((40.0, 50.0, 10.0), True))
    h = win.editor.history.pos
    win.clicks.click(0.5, 0.5); _wait(app, win)
    assert win.clicks.mode is None and M.find(win.spec, mid)["place"]["centre"] == pytest.approx([40.0, 50.0, 10.0])
    assert win.editor.history.pos == h + 1
    assert win.snack.action.isVisibleTo(win.snack) and win.snack.action.text() == "Zoom into it"
    # a part added now leaves the model out as well (only the box shows)
    win.editor.add("hold"); _wait(app, win)
    assert all((p.get("each") or {}).get(key) == "hide" for p in _on(win.spec))
    # Zoom into it: a close-up in which the model itself shows; everywhere else the box
    n = len(win.spec["shots"])
    win.snack._fn = lambda: win.editor.zoom_to_model(mid, win.editor.anchor()); win.snack._act(); _wait(app, win)
    assert len(win.spec["shots"]) == n + 1
    shown = gm.shown_parts(win.spec, key)
    assert len(shown) == 1 and shown[0]["type"] == "focus" and shown[0].get("swap")
    for _ in range(20):  # (Undo waits while the model is placed again)
        if win.editor.history.pos <= h0:
            break
        win.editor.undo(); _wait(app, win)
    assert not M.models_of(win.spec) and not any(key in (p.get("each") or {}) for p in win.spec["shots"])
    assert not errs, errs


def test_shift_click_fits_a_new_model_into_the_object(window, pdb, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: pdb)
    win.show_step(win.STEP_MOVIE); pump(app)
    win.models_box.add_btn.click(); _wait(app, win)
    mid = M.models_of(win.spec)[0]["id"]
    ds = win.st.ds; ves = next(j for j in ds.classes if ds.classes[j]["name"] == "vesicles")
    P = np.asarray(ds.meshes[ves].points); pt = P[len(P) // 2]
    monkeypatch.setattr(win.st.ren, "pick", lambda fx, fy: (ves, tuple(pt)))
    monkeypatch.setattr(gm.QtW.QApplication, "keyboardModifiers", staticmethod(lambda: QtCore.Qt.ShiftModifier))
    got = []
    monkeypatch.setattr(gm, "fit_model", lambda w, m_, s_, p_, done=None: got.append((m_, s_)))
    win.clicks.click(0.5, 0.5); pump(app)
    assert got == [(mid, ds.classes[ves]["key"])] and win.clicks.mode is None
    assert not errs, errs


def test_colour_by_in_some_parts_only(studio):
    import tomoreveal as tr
    ds = studio.ds; spec = tr.default_spec(ds)
    kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    spec["classes"].setdefault(kv, {})["style"] = {"colour_by": {"by": "size"}}
    ids = [p["id"] for p in _on(spec)]
    assert all(lk.colour_by_in(spec, kv, p) for p in _on(spec))
    assert lk.set_colour_parts(spec, kv, {ids[-1]})
    assert [lk.colour_by_in(spec, kv, p) for p in _on(spec)] == [False] * (len(ids) - 1) + [True]
    assert spec["shots"][0]["look"]["styles"][kv] == {"colour_by": {"by": "own"}}
    assert not lk.set_colour_parts(spec, kv, {ids[-1]})  # (nothing to change)
    # the frames: own colour first, the measurement in the last part, blended at its start
    plan = sb.build_plan(spec, ds)
    by = [lk.style_of(spec, kv, (f.get("lk") or {}).get("styles")).get("colour_by", {}).get("by") for f in plan.frames
          if not f.get("card")]
    assert by[0] == "own" and by[-1] == "size"
    assert any("lkq" in f for f in plan.frames)
    assert lk.set_colour_parts(spec, kv, set(ids))  # every part again: no part keeps a look of its own
    assert not any("look" in p for p in spec["shots"])


def test_colour_parts_list_in_the_structure_settings(window):
    app, win, errs = window
    from tomoreveal.gui_look import ColourParts
    ds = win.st.ds; kv = next(ds.classes[k]["key"] for k in ds.meshes if ds.classes[k]["name"] == "vesicles")
    win.show_step(win.STEP_STRUCTURES); win.select_structure(kv); pump(app)
    rows = win._style_rows[kv]
    assert not rows["parts"].isVisibleTo(rows["colour"].parentWidget())  # (own colour: no list)
    by = rows["by"]; by.setCurrentIndex(by.findData("height")); by.activated.emit(by.currentIndex())
    win.editor.record_pending(); pump(app)
    w = win._colour_parts; assert isinstance(w, ColourParts) and w.toolTip() and "every part" in w.says.text()
    assert rows["parts"].minimumSizeHint().width() <= 360
    pid = _on(win.spec)[0]["id"]; h = win.editor.history.pos
    w.boxes[pid].setChecked(False); pump(app)
    assert not lk.colour_by_in(win.spec, kv, win.parts_panel.part(pid)) and win.editor.history.pos == h + 1
    assert "own colour in the others" in w.says.text()
    win.editor.undo(); pump(app)
    assert lk.colour_by_in(win.spec, kv, win.parts_panel.part(pid))
    assert not errs, errs


def test_make_movie_tiles_have_no_pictures(window):
    app, win, errs = window
    win.show_step(win.STEP_MAKE); pump(app)
    tiles = list(win.purposes.tiles.values())
    assert tiles and all(t.pic_h == 0 and t.icon().isNull() for t in tiles)
    for t in tiles:
        t.repaint()
    assert all(t.sizeHint().height() < 80 for t in tiles)
    assert not errs, errs
