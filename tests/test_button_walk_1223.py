"""2026-12-23: what two agents found by pressing every button of the window (the user: "look at each and every button
there's clickable and see how it behaves"). Each test pins one fault that was fixed."""
import copy
import json

import numpy as np
import pytest
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

from tomoreveal import gui_ownview as ow
from tomoreveal import models as M
from tomoreveal import storyboard as sb
from tomoreveal.gui_widgets import when_set, when_slid
from test_model_box_and_colour_parts import _wait
from test_model_box_drag_and_zoom import _model_window
from test_models import pdb  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

Qt = QtCore.Qt


def _until(app, ok, seconds=5.0):
    t = QtCore.QElapsedTimer(); t.start()
    while not ok() and t.elapsed() < seconds * 1000:
        app.processEvents(QtCore.QEventLoop.AllEvents, 20)
    return ok()


def _show(win, app, pid):
    win.req = {"at": {"part": pid, "u": 0.5}}; win.do_preview(); pump(app)


def _part(win, pid):
    return win.parts_panel.part(pid)


# ---- the crashes
def test_searching_again_and_again_while_parts_are_opened(window):
    """Search read the window's layouts through QLayout.itemAt; rebuilding a part's settings between two searches crashed."""
    app, win, errs = window
    win.show(); pump(app); ids = [p["id"] for p in win.spec["shots"]]
    for i in range(25):
        win.search.setText("opacity"); win.search.refresh(); win.search.list.hide()
        win.select_part(ids[i % len(ids)]); app.processEvents()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    win.search.clear()
    import inspect
    from tomoreveal import help_texts
    for fn in (help_texts._containing_layout, help_texts._row_label):
        assert ".itemAt(" not in inspect.getsource(fn)
    assert not errs, errs


def test_row_labels_are_still_found():
    from tomoreveal.help_texts import _row_label
    w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w); a, b, c, d = (QtWidgets.QSpinBox() for _ in range(4))
    f.addRow("Opacity", a); row = QtWidgets.QHBoxLayout(); row.addWidget(QtWidgets.QLabel("Size:")); row.addWidget(b); f.addRow(row)
    g = QtWidgets.QGridLayout(); g.addWidget(QtWidgets.QLabel("Zoom"), 0, 0); g.addWidget(c, 0, 1); g.addWidget(d, 1, 1); f.addRow(g)
    assert [_row_label(x) for x in (a, b, c, d)] == ["Opacity", "Size", "Zoom", None]


def test_a_cards_colour_dialog_belongs_to_the_window(window, monkeypatch):
    """With the small button as its parent the dialog took over its zero sizes, and Qt's own colour dialog crashed."""
    app, win, errs = window
    seen = []
    monkeypatch.setattr(QtWidgets.QColorDialog, "getColor", lambda c, parent=None, *a: seen.append(parent) or c)
    win.show_step(win.STEP_MOVIE); win.editor.add("card"); pump(app)
    b = [x for x in win.inspector.findChildren(QtWidgets.QPushButton) if x.toolTip() == "Choose the colour"][0]
    b.click()
    assert seen == [win] and not errs, (seen, errs)


# ---- parts, Undo, Slices
def test_a_part_can_be_added_right_after_one_was_deleted(window):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    win.show_slices(True); pump(app); pid = win.spec["shots"][-1]["id"]
    win.editor.delete(pid); pump(app); _until(app, lambda: pid not in {s["part"] for s in win.editor.plan.segments})
    assert pid not in {s["part"] for s in win.editor.plan.segments}  # (the timeline follows while the slices are shown)
    win.show_slices(False); pump(app)
    pid = win.spec["shots"][0]["id"]; _show(win, app, pid)
    win.editor.delete(pid); win.editor.add("hold")  # (at once: the plan still knows the deleted part)
    assert win.spec["shots"][0]["type"] == "hold" and not errs, errs


def test_the_settings_of_a_part_that_is_gone_close(window):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); win.editor.add("overview"); pump(app)
    assert win.parts_panel.open_id is not None and win.inspector.current() == "part"
    win.editor.undo(); pump(app)
    assert win.parts_panel.open_id is None and win.inspector.current() != "part"
    assert win.parts_panel.form.count() == 0 and not errs, errs


def test_undo_leaves_the_settings_you_are_using(window):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); win.select_part(win.spec["shots"][0]["id"]); pump(app)
    win.show_step(win.STEP_STRUCTURES); k = win.listed_structures()[0]["key"]; win.select_structure(k); pump(app)
    win.spec["classes"][k]["opacity"] = 0.4; win.editor.commit(); pump(app)
    win.editor.undo(); pump(app)
    assert win.inspector.current() == "structure" and win.selected_structure == k
    win.show_step(win.STEP_LOOK); pump(app); win.spec["style"]["title"] = "x"; win.editor.commit(); win.editor.undo(); pump(app)
    assert win.inspector.current() == "look" and not errs, errs


def test_make_movie_and_click_modes_while_slices_are_shown(window):
    from tomoreveal.gui_clicks import NewArrow
    app, win, errs = window
    win.show(); win.show_slices(True); win.show_step(win.STEP_MAKE); pump(app)
    assert win.inspector.current() == "make" and win.go_btn.isVisible()
    win.show_step(win.STEP_LABELS); pump(app); assert win.slices_shown()
    win.clicks.start(NewArrow()); assert not win.slices_shown()  # (the click is on the movie's picture)
    win.clicks.end(); assert not errs, errs


# ---- the view of a step or a close-up
@pytest.mark.parametrize("kind", ["focus", "step"])
def test_keys_and_menu_change_the_part_on_screen(window, kind):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); k = win.listed_structures()[1]["key"]
    p = sb.new_part("focus", target={"items": [{"structure": k, "component": None}]}, motion="none", push=None)
    win.editor.insert(p, win.spec["shots"][-1]["id"]); pump(app); pid = p["id"]; _show(win, app, pid)
    if kind == "step":
        pid = win.editor.next_step(pid); pump(app); _show(win, app, pid)
    assert ow.here(win)["id"] == pid
    main = copy.deepcopy(win.spec["view"]); ren = win.st.ren
    for key, mods in ((Qt.Key_Left, Qt.NoModifier), (Qt.Key_Left, Qt.ShiftModifier), (Qt.Key_3, Qt.NoModifier),
                      (Qt.Key_5, Qt.NoModifier), (Qt.Key_7, Qt.NoModifier), (Qt.Key_Plus, Qt.NoModifier)):
        before = copy.deepcopy(_part(win, pid)); QTest.keyClick(win.prev, key, mods); pump(app)
        assert win.spec["view"] == main and _part(win, pid) != before, key
    d = np.asarray(ren.camera_frame()[4], float)
    assert d[2] < -0.999  # 7: straight from above
    win.nav.look_at("side"); pump(app); assert abs(ren.camera_frame()[4][2]) < 1e-3
    lo, hi = sb.main_box(win.spec_for(), win.st.ds.shape); P = np.asarray(lo, float) + 0.4 * (np.asarray(hi, float) - lo)
    win.nav.centre_here(P); pump(app)
    (x, y), ok = ren.project(P); assert ok and abs(x - 0.5) < 0.02 and abs(y - 0.5) < 0.02
    win.nav.fit_shown(np.asarray(lo, float), np.asarray(hi, float)); pump(app)
    (x, y), ok = ren.project((np.asarray(lo, float) + hi) / 2); assert ok and abs(x - 0.5) < 0.03 and abs(y - 0.5) < 0.03
    n = win.editor.history.pos; win.nav.straighten(); QTest.keyClick(win.prev, Qt.Key_F); pump(app)
    assert win.spec["view"] == main and win.editor.history.pos >= n
    same = copy.deepcopy(_part(win, pid)); win.nav.use_view(_part(win, pid))  # (it threw the turned angle away)
    assert _part(win, pid) == same and not errs, errs


def test_a_view_can_be_given_to_another_part(window):
    """From a close-up on screen to an overview: the angle and the place on screen, not the main view."""
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); k = win.listed_structures()[1]["key"]
    f = sb.new_part("focus", target={"items": [{"structure": k, "component": None}]}, motion="none", push=None)
    win.editor.insert(f, win.spec["shots"][-1]["id"]); pump(app); _show(win, app, f["id"]); win.nav.look_at("side"); pump(app)
    foc, d = (np.asarray(win.st.ren.camera_frame()[i], float) for i in (1, 4))
    over = next(p for p in win.spec["shots"] if p["type"] == "overview"); over["motion"] = "none"
    win.nav.use_view(over); pump(app); _show(win, app, over["id"])
    foc1, d1 = (np.asarray(win.st.ren.camera_frame()[i], float) for i in (1, 4))
    assert np.allclose(d, d1, atol=1e-3) and np.allclose(foc, foc1, atol=0.5) and not errs, errs


# ---- number boxes and sliders
def test_arrows_of_a_number_box_count_after_a_moment():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    b = QtWidgets.QDoubleSpinBox(); b.setRange(0, 90); b.setSingleStep(15); got = []
    when_set(b, lambda: got.append(b.value())); b.stepUp(); b.stepUp()
    assert got == [] and _until(app, lambda: got) and got == [30.0]
    b.editingFinished.emit(); assert got == [30.0]  # (left without a change: nothing again)
    b.setValue(45); b.editingFinished.emit(); assert got == [30.0, 45.0]
    s = QtWidgets.QSlider(); s.setRange(0, 100); moved = []; when_slid(s, lambda: moved.append(s.value()))
    s.triggerAction(QtWidgets.QAbstractSlider.SliderPageStepAdd); assert _until(app, lambda: moved)
    s.setSliderDown(True); s.setValue(70); s.setSliderDown(False); assert moved[-1] == 70


def test_the_models_turn_box_works(window, pdb, monkeypatch):  # noqa: F811
    app, win, errs = window
    win.show(); mid, key = _model_window(app, win, pdb, monkeypatch); m = M.find(win.spec, mid)
    m["place"] = {**(m.get("place") or {}), "on": {"axis": "z", "spin": 0.0}}
    win.select_structure(key); win.select_structure(None); win._struct_rows(); win.select_structure(key); pump(app)
    box = [b for b in win.findChildren(QtWidgets.QDoubleSpinBox) if b.toolTip() == "Turn the model about the axis it stands on"][-1]
    box.stepUp(); assert _until(app, lambda: M.find(win.spec, mid)["place"]["on"].get("spin") == 15.0)
    _wait(app, win); assert not errs, errs


def test_typing_two_means_two():
    from tomoreveal.gui_numbers import nearest_step
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    s = QtWidgets.QSlider(); s.setRange(50, 300)
    assert [nearest_step(s, lambda v: f"{v / 100:.1f}x", x) for x in (1, 1.5, 2)] == [100, 150, 200]


# ---- rows that did nothing
def test_a_step_offers_no_transition_that_does_nothing(window):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pid = win.spec["shots"][-1]["id"]; win.select_part(pid); pump(app)
    has = lambda: {t for t in ("Kind", "Overlap", "Leave / arrive") if any(  # noqa: E731
        lab.text() == t for lab in win.inspector.pages["part"]["page"].findChildren(QtWidgets.QLabel))}
    assert has() == {"Kind", "Overlap", "Leave / arrive"}
    win.editor.next_step(pid); pump(app); assert has() == {"Leave / arrive"} and not errs, errs


# ---- photo mode, saving
def test_photo_mode_leaves_no_undo_steps_and_ends_with_new(window):
    app, win, errs = window
    win.show(); win.show_step(win.STEP_LABELS); win.editor.record_pending(); pump(app)
    spec, pos, n = copy.deepcopy(win.spec), win.editor.history.pos, len(win.editor.history.states)
    win.photo.enter(); assert not win.drawbar.isVisible() and not win.toolbar.isVisible()
    win.set_view(tilt=70.0, az=33.0); win.editor.record_pending(); win.photo.leave(); pump(app)
    assert win.spec == spec and (win.editor.history.pos, len(win.editor.history.states)) == (pos, n)
    assert win.drawbar.isVisible()
    from tomoreveal.gui_photo import default_folder
    win.folder_le.setText("/tmp/somewhere"); assert default_folder(win) == "/tmp/somewhere"
    win.folder_le.setText(""); assert default_folder(win) == win.st.outdir
    win.photo.enter(); win.unload(); pump(app)
    assert not win.photo.on and win.steps.rail.isVisible() and win.app_bar.isVisible() and not win.act_undo.isEnabled()
    assert not errs, errs


def test_saving_takes_the_text_being_typed(window, tmp_path):
    from tomoreveal import gui_annotations as ga
    app, win, errs = window
    win.show(); win.show_step(win.STEP_LABELS); pump(app); ga.add_text_at(win, (0.3, 0.3)); pump(app)
    if win.label_editor is not None:
        QTest.keyClick(win.label_editor, Qt.Key_Return); pump(app)
    win.select_label(("ann", win.spec["annotations"][0]["id"])); pump(app)
    e = win.ann_panel.text_field.edit; win.activateWindow(); e.setFocus(); pump(app); e.selectAll(); QTest.keyClicks(e, "Typed")
    win.project.path = str(tmp_path / "a.tomoreveal"); win.project.save()
    assert json.load(open(win.project.path, encoding="utf-8"))["spec"]["annotations"][0]["text"] == "Typed" and not errs, errs


# ---- looks of the window
def test_no_settings_box_opens_as_a_window(window):
    """Made again twice in a row, a part's rows opened for a moment as windows of their own and took the focus."""
    app, win, errs = window
    seen = []

    class F(QtCore.QObject):
        def eventFilter(self, o, e):
            if e.type() == QtCore.QEvent.Show and isinstance(o, QtWidgets.QWidget) and o.isWindow() and o.windowType() == Qt.Window \
                    and not isinstance(o, (QtWidgets.QMainWindow, QtWidgets.QDialog, QtWidgets.QMenu)):
                seen.append(type(o).__name__)
            return False
    win.show(); win.show_step(win.STEP_MOVIE); pump(app); f = F(); app.installEventFilter(f)
    try:
        for p in win.spec["shots"]:
            win.select_part(p["id"]); win.parts_panel.fill_details(p["id"]); win.parts_panel.fill_details(p["id"]); pump(app)
        win.editor.next_step(win.spec["shots"][-1]["id"]); pump(app)
    finally:
        app.removeEventFilter(f)
    assert seen == [] and not errs, (seen, errs)


def test_changed_look_is_no_longer_ticked():
    from tomoreveal.look import apply_look, set_look
    for kw in (dict(shading="bands"), dict(brightness=1.3), dict(palette="pastel")):
        spec = {"style": {}}; apply_look(spec, "soft"); set_look(spec, **kw); assert spec["look"]["style35"]["preset"] == "custom", kw
    spec = {"style": {}}; apply_look(spec, "soft"); set_look(spec, solid_colour="#ffeecc")
    assert spec["look"]["style35"]["preset"] == "soft"


def test_the_window_fits_1200_px_with_a_text_box_selected(window):
    from tomoreveal import gui_annotations as ga
    app, win, errs = window
    win.show(); win.show_step(win.STEP_LABELS); pump(app); ga.add_text_at(win, (0.3, 0.3)); pump(app)
    assert win.minimumSizeHint().width() <= 1200 and not errs, errs
    assert win.cancel_btn.toolTip().startswith("Stop making the movie")
