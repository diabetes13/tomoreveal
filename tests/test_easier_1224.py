"""What a first-time user tripped over (2026-12-24): the picture stays on the part being edited, a structure in one part
only, a model's zoom-in, the angle found on the fresh view, the movie's length, arrows in photos, everyday search words."""
import copy
import json

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, edits, lengths as L, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def _draw(app, win):
    win.prev_timer.stop(); win.do_preview(); pump(app)


def _part_shown(win):
    return win.timeline.canvas.plan.frames[win.frame]["part"]


def test_the_picture_stays_on_the_part_being_edited(window):
    app, win, errors = window; ids = [p["id"] for p in win.spec["shots"]]
    win.select_part(ids[-1]); _draw(app, win); assert _part_shown(win) == ids[-1]
    win.parts_panel.set(ids[-1], "seconds", 1.0); _draw(app, win); assert _part_shown(win) == ids[-1]
    win.parts_panel.set(ids[0], "seconds", 1.0); _draw(app, win); assert _part_shown(win) == ids[-1]
    win.editor.undo(); _draw(app, win); assert _part_shown(win) == ids[-1]
    win.editor.move_by(ids[-1], -1); _draw(app, win); assert _part_shown(win) == ids[-1] and not errors


def test_a_place_outlives_an_edit(studio):
    ds = studio.ds; spec = tr.default_spec(ds); plan = sb.build_plan(copy.deepcopy(spec), ds)
    for f in range(0, len(plan.frames), 7):
        assert sb.frame_of_place(plan.frames, sb.place_in(plan, f)) == f
    at = sb.place_in(plan, sb.main_range(plan, spec["shots"][1]["id"])[0] + 5); gone = copy.deepcopy(spec); gone["shots"].pop(1)
    new = sb.build_plan(gone, ds); assert 0 <= sb.frame_of_place(new.frames, at) < len(new.frames)


def test_a_structure_in_one_part_only(window):
    from tomoreveal.gui_visibility import refresh_eyes
    app, win, errors = window; ids = [p["id"] for p in win.spec["shots"]]
    key = next(c["key"] for c in win.st.ds.classes.values() if c["name"] == "filaments")
    win.spec["classes"][key]["show"] = False; win.editor.commit(select=ids[-1]); refresh_eyes(win); before = json.dumps(win.spec["shots"])
    eye = win.part_eyes.eyes[key]["eye"]; assert eye.isEnabled() and not eye.isChecked()
    eye.click(); pump(app)
    assert win.spec["classes"][key]["show"] is True
    assert [key in sb.hidden_in(p) for p in win.spec["shots"]] == [True, True, False]
    win.editor.undo(); pump(app); assert json.dumps(win.spec["shots"]) == before and win.spec["classes"][key]["show"] is False and not errors


def test_a_closeup_keeps_the_angle_found_and_fades_the_others(window):
    from tomoreveal.gui_clicks import NewCloseup
    app, win, errors = window; pid = win.spec["shots"][-1]["id"]; win.select_part(pid); _draw(app, win)

    def click():
        for y in np.linspace(0.3, 0.7, 9):
            for x in np.linspace(0.2, 0.8, 13):
                if win.st.ren.pick(float(x), float(y)) is not None:
                    n = len(win.spec["shots"]); win.clicks.mode.click(win, float(x), float(y)); pump(app)
                    assert len(win.spec["shots"]) == n + 1; return next(p for p in win.spec["shots"] if p["id"] == win.selected_part)
        raise AssertionError("nothing to click")
    win.clicks.start(NewCloseup(pid)); pump(app); a = click()
    assert a["tilt"] == 0.0 and a["others"] == {"colour": "grey", "opacity": 0.25}
    win.clicks.start(NewCloseup(pid)); pump(app); win.fresh["view"].update(tilt=60.0, az=35.0); win.fresh["view"].pop("rot", None)
    win.do_preview(); b = click()
    assert b["tilt"] == 60.0 and b["view"]["az"] == 35.0 and not errors


def test_a_model_in_focus_is_never_hidden_in_its_own_closeup():
    k = "model:ab12#1"
    assert edits.about(sb.focus_shot({"class": k}, "m")) == {k}
    assert edits.about(dict(sb.focus_shot({"class": "x"}, "m"), swap={"out": ["x"], "in": [k]})) == {"x", k}
    assert edits.about(sb.new_part("hold")) == set()


def test_the_movie_gets_the_length_asked_for(studio):
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"].append(sb.new_part("title_card")); spec["shots"][0]["lock"] = True
    first = [p["seconds"] for p in spec["shots"]]; build = lambda s: sb.build_plan(copy.deepcopy(s), ds)  # noqa: E731
    for want in (30.0, 18.0, 45.5):
        got = L.fit_length(spec, build, want)
        assert abs(got - want) <= 0.15 and abs(L.seconds_of(build(spec)) - got) < 1e-6
        assert spec["shots"][0]["seconds"] == first[0] and spec["shots"][-1]["seconds"] == first[-1]
    got = L.fit_length(spec, build, 1.0)
    assert got > 1.0 and min(p["seconds"] for p in spec["shots"]) >= L.LEAST


def test_the_length_box(window):
    app, win, errors = window; _draw(app, win); plan = win.timeline.canvas.plan
    assert win.length_sb.value() == pytest.approx(L.seconds_of(plan), abs=0.06)
    before = json.dumps(win.spec["shots"]); n = win.editor.history.pos
    win.length_sb.setValue(12.0); win._length_typed(); _draw(app, win)
    assert L.seconds_of(win.timeline.canvas.plan) == pytest.approx(12.0, abs=0.15) and win.editor.history.pos == n + 1
    win.editor.undo(); _draw(app, win); assert json.dumps(win.spec["shots"]) == before and not errors


def test_photos_have_the_parts_arrows(window):
    from tomoreveal.gui_photo import with_arrows
    app, win, errors = window; pid = win.spec["shots"][-1]["id"]; win.select_part(pid); _draw(app, win)
    a = an.new_arrow((20, 20, 10), label="x", parts=[pid]); win.spec["annotations"] = [a]; win.editor.commit(); _draw(app, win)
    plan = win.timeline.canvas.plan; s = plan.frames[sb.main_range(plan, pid)[0]]
    assert (s.get("ann") or {}).get(a["id"], [0])[0] < 0.2 and with_arrows(s, win.spec)["ann"][a["id"]][0] == 1.0
    other = plan.frames[sb.main_range(plan, win.spec["shots"][0]["id"])[0]]
    assert a["id"] not in (with_arrows(other, win.spec).get("ann") or {}) and not errors


@pytest.mark.parametrize("words, found", [("duration", "Movie length"), ("reorder", "Change the order"), ("peel", "Peel away"), ("path", "Camera path"),
                                          ("zoom", "Close-up"), ("transparent", "Opacity"), ("crop", "clip box")])
def test_search_knows_everyday_words(window, words, found):
    from tomoreveal import gui_search as gs
    app, win, errors = window; win.select_part(win.spec["shots"][0]["id"]); pump(app)
    got = [f"{h.title} {h.detail}" for h in gs.results(win, words)]
    assert any(found.lower() in t.lower() for t in got), got[:12]


def test_the_points_of_a_path_can_be_seen_from_above(window):
    app, win, errors = window; win.show(); win.editor.add_points_path(); pump(app)
    pid = win.selected_part; assert win.top_edit is not None
    from tomoreveal import gui_topview as gt
    for f in ((0.35, 0.4), (0.5, 0.6), (0.65, 0.45)):
        _draw(app, win); gt.click(win, f); pump(app)
    _draw(app, win); assert len(win.parts_panel.part(pid)["waypoints"]) == 3
    assert win.path_point == (pid, 2) and win.points_table.selectionModel().selectedRows()[0].row() == 2
    from PySide6 import QtGui
    from tomoreveal.gui_paths import paint_path
    view = win.st.ren.shown_path; assert not any(m["cam"][3] for m in view["marks"]), "the camera itself is out of sight"
    img = QtGui.QImage(win.prev.size(), QtGui.QImage.Format_RGB32)

    def painted(above):
        img.fill(QtGui.QColor("#808080")); p = QtGui.QPainter(img); paint_path(p, win.prev, view, above=above); p.end()
        at = [win.prev.to_widget(m["look"][0], m["look"][1]).toPoint() for m in view["marks"]]
        return [QtGui.QColor(img.pixel(q.x() - 5, q.y() + 4)).saturation() > 90 for q in at]
    assert painted(True) == [True] * 3 and painted(False) == [False] * 3
    win.path_point = None; gt.stop(win); _draw(app, win); assert _part_shown(win) == pid and not errors



def test_the_outlines_of_the_others_fade_with_them(studio):
    from tomoreveal import look as lk
    ds, ren = studio.ds, studio.ren; spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); spec["style"].update(legend=False, slice_label=False)
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")

    def dark(soft):
        p = sb.focus_shot({"class": key, "component": 1}, "", motion="none", others={"colour": "grey", "opacity": 0.25}, zoom=0.5)
        p["tomogram"] = dict(mode="hidden", opacity=0.4, fade=0.0)
        if soft:
            p["soft_others"] = True
        s = dict(copy.deepcopy(spec), shots=[p]); plan = sb.build_plan(s, ds); f = plan.frames[sum(sb.main_range(plan, p["id"])) - 5]
        img = ren.draw(f, s, (640, 360)).astype(int); return img
    a, b = dark(False), dark(True)
    assert (b.max(-1) < 90).sum() < 0.6 * (a.max(-1) < 90).sum(), "fewer dark lines"
    blue = (a[..., 2] - a[..., 0] > 60); assert np.abs(a[blue] - b[blue]).mean() < 3, "the object in focus is drawn as before"


def test_a_long_title_stays_on_the_card():
    from tomoreveal import cards
    from tomoreveal.render import get_font
    p = sb.new_part("title_card", title="Montage_21-A_cropA_recon_rotx_ddw_ep139_bin4_denoised")
    im, rects = cards.draw_card(p, (960, 540), get_font); x0, _, x1, _ = rects["block:0"]["box"]
    assert x0 >= 0 and x1 <= 960 and x1 - x0 > 700
    short = sb.new_part("title_card", title="Demo"); a = cards.draw_card(short, (960, 540), get_font)[1]["block:0"]["box"]
    assert a[2] - a[0] < 300


def test_a_double_click_on_a_structure_types_its_name(window):
    from PySide6 import QtGui, QtTest
    app, win, errors = window; win.show(); win.show_step(win.STEP_STRUCTURES); pump(app)
    k = list(win._grid_rows)[1]; w = win._grid_rows[k]["w"]; at = QtCore.QPoint(w.width() // 2, w.height() // 2)
    QtTest.QTest.mouseClick(w, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at); assert win.selected_structure == k
    E = QtCore.QEvent.Type  # (a double-click: its second press arrives as a double-click event)
    for t in (E.MouseButtonDblClick, E.MouseButtonRelease):
        p, g = QtCore.QPointF(at), QtCore.QPointF(w.mapToGlobal(at)); L = QtCore.Qt.LeftButton
        app.sendEvent(w, QtGui.QMouseEvent(t, p, g, L, L, QtCore.Qt.NoModifier))
    pump(app)
    assert win.selected_structure == k and win.sname_le.edit.textCursor().hasSelection() and not errors
    QtTest.QTest.mouseClick(w, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at); assert win.selected_structure is None


def test_the_first_overview_keeps_one_size_when_it_spins(window):
    app, win, errors = window; p = win.spec["shots"][-1]; assert p["type"] == "overview" and p["motion"] == "none"
    s = copy.deepcopy(win.spec); s["shots"][-1].update(motion="spin", angle=360); plan = sb.build_plan(s, win.st.ds)
    d = [f["pose"]["dist"] for f in plan.frames if f["part"] == p["id"] and f["phase"] == "main"]
    assert max(d) / min(d) < 1.001 and not errors


def test_a_long_part_name_leaves_its_switch_in_view(window):
    app, win, errors = window; win.show(); win.show_step(win.STEP_MOVIE)
    key = next(c["key"] for c in win.st.ds.classes.values()); win.spec["classes"][key]["name"] = "Close-up of the long " * 6
    win.editor.add_closeup(key, ""); pump(app); r = win.parts_panel.rows[win.selected_part]
    assert "long" in r["name"].text() and r["on"].mapTo(r["box"], QtCore.QPoint(r["on"].width(), 0)).x() <= r["box"].width()
    assert r["box"].width() <= win.steps.panel.width() and not errors


def test_the_usual_short_names_are_membranes():
    from tomoreveal.look import is_membrane, membrane_name
    assert all(membrane_name(n) for n in ("OM", "IM", "Slayer", "S-layer", "Vescile", "dark vesciles", "light ves", "Extra membrane", "ER", "OMM 2"))
    assert not any(membrane_name(n) for n in ("Flagella", "Ribosomes", "actin", "PG", "MT", "int fila", "Omega", "image", "BACK", ""))
    assert not is_membrane({}, "k", "OM"), "projects made before are drawn as they were"


def test_the_others_stay_faint_from_one_closeup_to_the_next(studio):
    from tomoreveal import look as lk
    ds, ren = studio.ds, studio.ren; spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); spec["style"].update(legend=False, slice_label=False)
    key = {c["name"]: c["key"] for c in ds.classes.values()}

    def movie(soft):
        ps = [sb.focus_shot({"class": key[n]}, "", motion="none", seconds=1.0, others={"colour": "grey", "opacity": 0.25}, soft_others=soft)
              for n in ("vesicles", "filaments")]
        for p in ps:
            p["tomogram"] = dict(mode="hidden", opacity=0.4, fade=0.0)
        s = dict(copy.deepcopy(spec), shots=ps, return_to_overview=False); return s, sb.build_plan(s, ds), ps

    def red(s, f):  # the membrane, one of the others in both
        a = ren.draw(f, s, (480, 270)).astype(int); return int(((a[..., 0] - a[..., 1] > 60) & (a[..., 0] - a[..., 2] > 25)).sum())
    s, plan, ps = movie(True); fl = [f for f in plan.frames if f["part"] == ps[1]["id"] and f["phase"] == "transition"]
    assert all(f["e"] > 0.99 and f["hand"]["target"] == ps[0]["target"] for f in fl) and json.dumps([f["hand"] for f in fl])
    assert max(red(s, f) for f in fl[::6]) < 40
    s2, plan2, ps2 = movie(False); fl2 = [f for f in plan2.frames if f["part"] == ps2[1]["id"] and f["phase"] == "transition"]
    assert "hand" not in fl2[0] and max(red(s2, f) for f in fl2[::6]) > 400, "older parts are drawn as before"
    ends = [ren.draw(f, s, (480, 270)).astype(int) for f in (fl[0], dict(fl[0], hand=None, target=ps[0]["target"]))]
    assert np.abs(ends[0] - ends[1]).mean() < 1.0, "it begins as the close-up before it"
    keys = [sb.state_key(f) for f in fl]; assert len(set(map(str, keys))) == len(keys)


def test_faded_neighbours_shade_the_focus_only_as_much_as_they_show(studio):
    from tomoreveal import look as lk
    ds, ren = studio.ds, studio.ren; spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); lk.set_look(spec, outline="off", depth_fade="off", shadow="strong")
    spec["style"].update(legend=False, slice_label=False); key = next(c["key"] for c in ds.classes.values() if c["name"] == "filaments")

    def light(op):
        p = sb.focus_shot({"class": key}, "", motion="none", seconds=1.0, others={"colour": "grey", "opacity": op}, soft_others=True)
        p["tomogram"] = dict(mode="hidden", opacity=0.4, fade=0.0); s = dict(copy.deepcopy(spec), shots=[p]); plan = sb.build_plan(s, ds)
        a = ren.draw(plan.frames[sum(sb.main_range(plan, p["id"])) - 1], s, (640, 360)).astype(float)
        return a[..., 0]
    alone, faint, half = light(0.0), light(0.1), light(0.6); m = alone < 235  # (where the filaments are: a white background)
    m = m & np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1)
    assert abs(alone[m].mean() - faint[m].mean()) < 8 and faint[m].mean() > half[m].mean()


def test_a_selected_part_is_shown_with_its_fades_done(window):
    from tomoreveal.gui_visibility import show_only
    app, win, errors = window; ids = [p["id"] for p in win.spec["shots"]]; key = next(c["key"] for c in win.st.ds.classes.values() if c["name"] == "vesicles")
    show_only(win, ids[-1], key); win.parts_panel.open(ids[-1]); win.req = {"at": {"part": ids[-1], "u": 0}}; _draw(app, win)
    plan = win.timeline.canvas.plan; i = win.frame; assert plan.frames[i]["vis"][key] > 0.2, "the movie's own frame is half-way through"
    s = win._at_rest(plan, i); assert s.get("vis", {}).get(key, 0.0) < 0.01 and s["slice"] < 0.01 and s["pose"] == plan.frames[i]["pose"]
    assert win.screen_state(win.spec_for())[0].get("vis", {}).get(key, 0.0) < 0.01, "a photo saves what is seen"
    win.timeline.set_frame(i); win.on_scrub(i); _draw(app, win); assert win._at_rest(plan, i) is plan.frames[i], "moved by hand: the movie's own frame"
    j = sb.main_range(plan, ids[-1])[0] + 90; assert sb.settled(plan, j) is plan.frames[j] and not errors


def test_an_undo_beside_an_older_message_goes_with_the_next_change(window):
    app, win, errors = window; _draw(app, win); win.length_sb.setValue(12.0); win._length_typed(); pump(app)
    assert win.snack.action.text() == "Undo" and not win.snack.isHidden()
    win.parts_panel.set_on(win.spec["shots"][0]["id"], False); pump(app)
    assert win.snack.isHidden() or win.snack.action.text() != "Undo"
    assert not errors


def test_undo_from_inside_a_number_box(window):
    from PySide6 import QtTest
    app, win, errors = window; win.show(); win.show_step(win.STEP_MOVIE); _draw(app, win); win.activateWindow(); pump(app); box = win.length_sb
    box.setFocus(); pump(app)
    if not box.hasFocus():
        pytest.skip("no keyboard focus without a desktop")
    before = json.dumps(win.spec["shots"]); box.selectAll(); QtTest.QTest.keyClicks(box, "12"); QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return); pump(app)
    assert json.dumps(win.spec["shots"]) != before and box.hasFocus()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier); pump(app); assert json.dumps(win.spec["shots"]) == before and not errors


def test_the_panel_button_in_the_rail(window):
    app, win, errors = window; win.show(); pump(app); win.steps.hide_btn.click(); pump(app)
    assert win.steps.panel.isHidden() and win.steps.hide_btn.text() == "Show panel"
    win.steps.hide_btn.click(); pump(app); assert not win.steps.panel.isHidden() and not errors


@pytest.mark.parametrize("words, first", [("rename", "Rename a structure"), ("peel", "Peel away")])
def test_the_best_hit_comes_first(window, words, first):
    from tomoreveal import gui_search as gs
    app, win, errors = window; assert first in gs.results(win, words)[0].title
