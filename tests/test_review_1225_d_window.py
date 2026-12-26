"""25 Dec 2026: the smaller points of the review with every skill (section D of its report), in the window."""
import copy
import gc
import json
import os
import weakref

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from tomoreveal import annotations as an, auto_labels as al, models as M, storyboard as sb
from test_levels import normal, pump as settle  # noqa: F401 (fixture)
from test_models import write_pdb
from test_review_1225_window import wait
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def _spin_labels(app, win):
    p = sb.new_part("overview", motion="none", seconds=6); win.editor.insert(p, None); win.select_part(p["id"]); pump(app)
    b = win.ann_panel.auto_btn; b.menu().aboutToShow.emit(); b.acts["part"].trigger(); pump(app); return p


def test_new_lets_go_of_the_old_volume(window):  # noqa: F811
    app, win, errs = window; ref = weakref.ref(win.st.ds); assert win.st._plan is not None
    win.unload(); busy = lambda: any(getattr(win, n, None) is not None and getattr(win, n).isRunning() for n in ("worker", "_surf_worker", "_shade_worker", "_path_worker"))  # noqa: E731
    wait(app, 20, lambda: not busy()); pump(app, 30); gc.collect(); assert ref() is None and not errs


def test_the_looks_are_not_pictures_of_a_title_card(window):  # noqa: F811
    from tomoreveal.gui_presets import looks_frame
    app, win, errs = window; card = sb.new_part("card", seconds=2); win.spec["shots"].insert(0, card); win.editor.commit(); pump(app)
    fr = win.timeline.canvas.plan.frames; i = looks_frame(fr, 3); assert fr[3].get("card") is not None and fr[i].get("card") is None and fr[i].get("pose") is not None
    j = next(k for k, f in enumerate(fr) if f.get("card") is None and not f.get("blend")); assert looks_frame(fr, j + 2) == j + 2


def test_a_renamed_structure_renames_its_labels(window):  # noqa: F811
    app, win, errs = window; p = _spin_labels(app, win); a = al.of_part(win.spec, p["id"])[0]; key = a["anchor"]["structure"]
    win.spec["classes"][key]["name"] = "Autophagosome"; win.editor.commit(); pump(app)
    assert an.find(win.spec, a["id"])["label"]["text"] == "Autophagosome" and al.untouched(an.find(win.spec, a["id"]))
    n = len(al.of_part(win.spec, None)); win.editor.delete(p["id"]); pump(app); assert not al.of_part(win.spec, None) and n
    win.editor.undo(); pump(app); assert len(al.of_part(win.spec, None)) == n and not errs


def test_a_part_without_labels_is_in_the_check_list(window):  # noqa: F811
    app, win, errs = window; b = win.ann_panel.auto_btn; b.menu().aboutToShow.emit(); b.acts["all"].trigger(); pump(app)
    rows = lambda: {r[0]: r for r in win.preflight.checks()}  # noqa: E731
    assert win.selected_part in {q for a in al.of_part(win.spec, None) for q in a["show"]["parts"]} and "labels" not in rows()
    win.editor.insert(sb.new_part("overview", motion="none", seconds=3), win.spec["shots"][-1]["id"]); pump(app); assert "has no labels" in rows()["labels"][2]
    win.select_part(win.spec["shots"][-1]["id"]); pump(app); assert "in other parts" in win.ann_panel.note.text() and not errs


def test_the_labels_page_in_normal_says_where_the_draw_tools_are(normal):  # noqa: F811
    win = normal; win.show(); win.show_step(win.STEP_LABELS); settle(win); note = win.levels.notes["left_labels"]
    assert note.isVisible() and "Draw tools" in note.text() and "Draw tools" not in win.ann_panel.note.text() and "Label automatically" in win.ann_panel.note.text()
    win.levels.apply(); assert note.isVisible() and "Draw tools" in note.text(); win.levels.set_on(True); assert "Draw tools are over" in win.ann_panel.note.text()


def test_enter_in_preferences_clears_nothing(window):  # noqa: F811
    from tomoreveal.gui_prefs import Preferences
    app, win, errs = window; d = Preferences(win); auto = [b.text() for b in d.findChildren(QtWidgets.QPushButton) if b.isDefault() or b.autoDefault()]
    assert all("Close" in t for t in auto) and auto; d.deleteLater()


def test_text_fields_have_an_edge_in_the_dark_window(window):  # noqa: F811
    app, win, errs = window; win.show(); win.show_step(win.STEP_LABELS); old = app.palette()
    from tomoreveal import gui_theme as gt, gui_tokens as tk
    for dark in (True, False):
        css = gt.style_sheet(dark); edge = QtGui.QColor(tk.colour("outline", dark)); i = css.index("QTextEdit#words"); assert edge.name() in css[i:i + 200].lower()
    assert win.title_le.edit.objectName() == "words" and app.palette() == old


def test_esc_brings_the_picture_back(window, tmp_path):  # noqa: F811
    from tomoreveal.gui_clicks import NewCloseup
    from tomoreveal.gui_models import FitModel
    app, win, errs = window; pid = win.spec["shots"][-1]["id"]; win.select_part(pid); pump(app); was = win.req
    path = str(tmp_path / "m.pdb"); write_pdb(path); m = M.new_model(path, "m"); win.spec["models"] = [m]; mode = FitModel(m["id"]); assert mode.main and not mode.fresh
    win.clicks.start(mode); assert win.req != was; assert win.clicks.escape() and win.req == was and NewCloseup


def test_the_upper_make_movie_button_is_not_a_second_one(window):  # noqa: F811
    app, win, errs = window; assert win.app_bar.make.isEnabled(); win.show_step(win.STEP_MAKE); pump(app)
    assert not win.app_bar.make.isEnabled() and win.go_btn.isEnabled(); win.show_step(win.STEP_LOOK); assert win.app_bar.make.isEnabled()


def test_eyes_and_colours_have_names(window):  # noqa: F811
    from tomoreveal.gui_visibility import EyeButton
    app, win, errs = window; eyes = [e.accessibleName() for e in win.struct_list.parentWidget().findChildren(EyeButton)] if hasattr(win.struct_list, "parentWidget") else []
    eyes = eyes or [e.accessibleName() for e in win.findChildren(EyeButton)]; assert "Show membrane" in eyes and all(eyes)
    assert all(b.width() >= 28 for b in win.findChildren(QtWidgets.QPushButton) if b.accessibleName().startswith("Colour of "))


def test_clear_colours_promise_what_they_keep(window, monkeypatch):  # noqa: F811
    from tomoreveal import gui_structures as gs
    app, win, errs = window; gs.clear_colours(win); assert "easy to tell apart" in win._msg[0] and "first 9" not in win._msg[0]
    monkeypatch.setattr(win, "listed_structures", lambda: [dict(key=f"k{i}", name=str(i)) for i in range(12)]); monkeypatch.setattr(win.editor, "commit", lambda *a, **k: None)
    gs.clear_colours(win); assert "The first 9" in win._msg[0]


def test_quality_details_open_with_the_line_below(normal):  # noqa: F811
    win = normal; win.show_step(win.STEP_MAKE); settle(win); win.quality_sec.set_open(False); win.levels.notes["make"].click(); assert win.quality_sec.is_open()


def test_a_turned_model_and_a_bar_without_its_edge_stay_in_view(normal, tmp_path):  # noqa: F811
    from tomoreveal import gui_levels as gl
    assert gl._unturned([1.0, 0, 0, 0]) and gl._unturned(None) and not gl._unturned([0.9, 0.4, 0, 0])
    p = {"type": "overview", "overlays": {"scale_bar": "hide"}}; assert gl._ov(p, {}) and not gl._ov({"type": "focus", "overlays": {"scale_bar": "show"}}, {})
    win = normal; e = next(x for x in win.levels.entries if x.widget is win.overlay_controls.bar_edge); win.levels.apply(); assert e.hidden
    from tomoreveal.overlays import set_item
    set_item(win.spec, "scale_bar", edge=False); win.levels.apply(); assert not e.hidden


def test_blender_entries_offers_and_messages(normal, tmp_path, monkeypatch):  # noqa: F811
    from tomoreveal import blender_script as BS, gui_blender as gb
    win = normal; acts = {a.text(): a for a in win.levels.actions if "Blender" in a.text()}; assert len(acts) == 2 and not any(a.isVisible() for a in acts.values())
    d = gb.Ask(win, str(tmp_path), True); assert "Not taken along" in d.lost.text() and "outlines" in d.lost.text(); d.deleteLater()
    monkeypatch.setattr(gb, "ask", lambda w, start, has: dict(folder=str(tmp_path), slices=False, program=None)); path = gb.send(win); assert path and all(a.isVisible() for a in acts.values())
    folder = os.path.dirname(path)
    for note in ("[]", '{"file": "%s"}' % BS.INBOX, "{" * 5):
        open(os.path.join(folder, BS.INBOX), "w").write(note); win.say(""); assert gb.take(win, os.path.join(folder, BS.INBOX)) is None and "Blender" in win._msg[0]
    monkeypatch.setattr(win, "busy", True); gb.bring_back(win); assert "Not while a movie" in win._msg[0]; monkeypatch.setattr(win, "busy", False)
    json.dump({"what": "camera", "file": "c.json"}, open(os.path.join(folder, BS.INBOX), "w")); open(os.path.join(folder, "c.json"), "w").write("{}"); win._blender_seen = None; gb.look(win)
    assert "camera from Blender is ready" in win._msg[0] and win.snack.timer.interval() > 60000; win.settings.remove("blender/used")


def test_the_original_can_be_hidden_after_an_object_comes_back(window):  # noqa: F811
    from tomoreveal import gui_blender as gb
    app, win, errs = window; key = next(k for k, c in win.spec["classes"].items() if c["name"] == "membrane"); gb.hide(win, [key]); assert win.spec["classes"][key]["show"] is False
    win.editor.undo(); pump(app); assert win.spec["classes"][key]["show"] is True


def test_a_zoom_in_says_what_it_did(window, tmp_path):  # noqa: F811
    app, win, errs = window; path = str(tmp_path / "m.pdb"); write_pdb(path); m = M.new_model(path, "m"); m["place"] = dict(centre=[90.0, 150.0, 20.0], rot=[1.0, 0.0, 0.0, 0.0], on=None)
    win.spec["models"] = [m]; win.editor.commit(); wait(app, 20, lambda: not win.busy and win.st.models); wait(app, 0.3)
    win.editor.zoom_to_model(m["id"]); wait(app, 0.3); wait(app, 20, lambda: not win.busy); wait(app, 0.3); assert "Added a zoom-in" in win.msg_lbl.text()


def test_a_segmentation_added_later_gets_its_membranes(window, tmp_path):  # noqa: F811
    from tomoreveal.volumes import write_mrc
    from test_mrc_headers import job
    app, win, errs = window; a = np.zeros(win.st.ds.shape, np.int8); a[10:20, 50:80, 50:80] = 1; p = str(tmp_path / "more.mrc"); write_mrc(p, a, 10.0)
    (tmp_path / "more.json").write_text('{"1": "lysosomes"}'); before = copy.deepcopy(win.spec["classes"]); job(app, win, lambda: win.load(paths=[p])); pump(app)
    new = [c for k, c in win.spec["classes"].items() if k not in before]; assert [c["name"] for c in new] == ["lysosomes"] and new[0]["membrane"] is True and QtCore


def test_the_new_choices_of_a_fill(window):  # noqa: F811
    from tomoreveal import fills as F, gui_fills as gf
    app, win, errs = window; key = next(k for k, c in win.spec["classes"].items() if c["name"] == "vesicles"); f = F.new_fill({"kind": "inside", "structures": [key], "objects": "all"})
    win.spec["fills"] = [f]; win.editor.commit(); gf.select_fill(win, f["id"]); pump(app)
    box = next(b for b in win.findChildren(QtWidgets.QCheckBox) if b.text() == "Leave out the vesicles inside it"); assert box.isChecked() and box.toolTip()
    box.click(); assert F.find(win.spec, f["id"])["vesicles_out"] is False and not errs
