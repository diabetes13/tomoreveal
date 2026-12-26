"""2026-12-24, the night review of the window: sequences and races (pasted line breaks, cancelled jobs, answers that come back
late, old data kept in memory), and a short random walk through the real widgets with Undo and Redo."""
import json
import os
import time
import weakref

import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from tomoreveal import annotations as an
from tomoreveal import cuts as cm
from tomoreveal import fills as F
from tomoreveal import gui_fills as gf
from tomoreveal import gui_models as gm
from tomoreveal import models as M
from tomoreveal import storyboard as sb
from test_models import pdb  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

Qt = QtCore.Qt


def spin(ms):
    """A real event loop for ms milliseconds (deferred deletions happen too)."""
    loop = QtCore.QEventLoop(); QtCore.QTimer.singleShot(int(ms), loop.quit); loop.exec()


def until(ok, seconds=20.0):
    end = time.monotonic() + seconds
    while not ok() and time.monotonic() < end:
        spin(10)
    return ok()


def idle(win):
    assert until(lambda: not win.busy, 60); spin(20)


def on_by_part(win):
    return [cm.on_in(win.spec, p) for p in win.spec["shots"]]


def cut_box(win, i=0):
    return [b for b in win.parts_panel.details.findChildren(QtWidgets.QCheckBox) if b.property("cid")][i]


def keys(win):
    return [c["key"] for c in win.listed_structures(mesh_only=True)]


# ---- 0: a pasted line break
def test_a_line_break_pasted_into_a_name_becomes_a_space_and_the_picture_is_drawn(window):
    app, win, errs = window
    win.show_step(win.STEP_STRUCTURES); k = keys(win)[0]; win.select_structure(k); pump(app)
    QtWidgets.QApplication.clipboard().setText("Outer\nmembrane\n")  # a cell copied from a spreadsheet
    le = win.sname_le.edit; le.setFocus(); le.selectAll(); QtTest.QTest.keyClick(le, Qt.Key_V, Qt.ControlModifier); pump(app)
    assert win.spec["classes"][k]["name"] == "Outer membrane"
    assert not errs, errs


def test_a_project_whose_names_have_line_breaks_already_is_drawn(studio):
    import tomoreveal as tr
    spec = tr.default_spec(studio.ds); next(iter(spec["classes"].values()))["name"] = "Outer\nmembrane\n"
    for p in spec["shots"]:
        p["caption"] = "one\ntwo"
    frames, _ = tr.build_timeline(spec, studio.ds)
    assert studio.ren.draw(frames[-1], spec, (320, 180)).shape[:2] == (180, 320)


# ---- 1, 4: cuts in a part
def test_the_only_cut_can_be_switched_off_in_a_part(window):
    app, win, errs = window
    p = win.spec["shots"][2]; win.selected_part = None; win.cuts_panel.add("box"); cid = win.spec["cuts"][0]["id"]
    win.open_part(p["id"]); pump(app); cut_box(win).click(); pump(app)
    assert on_by_part(win) == [[cid], [cid], []]
    win.open_part(win.spec["shots"][0]["id"]); win.open_part(p["id"]); pump(app)
    assert not cut_box(win).isChecked()
    cut_box(win).click(); assert on_by_part(win)[2] == [cid]
    assert not errs, errs


def test_a_cut_added_in_a_part_that_switched_another_off_is_on_there(window):
    app, win, errs = window
    p = win.spec["shots"][2]; win.selected_part = None; win.cuts_panel.add("box")
    win.open_part(p["id"]); pump(app); cut_box(win).click(); win.editor.record_pending()
    win.cuts_panel.add("half"); mine = win.spec["cuts"][-1]["id"]
    assert on_by_part(win) == [[win.spec["cuts"][0]["id"]], [win.spec["cuts"][0]["id"]], [mine]]
    win.selected_part = None; win.cuts_panel.add("box"); every = win.spec["cuts"][-1]["id"]  # "on in every part": there too
    assert all(every in on for on in on_by_part(win))
    assert not errs, errs


# ---- 2, 8: fills worked out in the background
def slow_fills(monkeypatch, seconds):
    real = F.compute

    def compute(*a, **k):
        time.sleep(seconds); return real(*a, **k)
    monkeypatch.setattr(F, "compute", compute)


def test_a_fill_ready_after_file_new_is_dropped(window, monkeypatch, demo):
    app, win, errs = window; slow_fills(monkeypatch, 0.5)
    gf.add_one(win, keys(win)[1]); win.start_over(); gf.wait(win); spin(50)
    assert win.spec is None and not errs, errs
    win.load(paths=[demo["tomogram"], demo["labels"]]); idle(win)
    k = keys(win)[1]; gf.add_one(win, k); win.start_over(); win.load(paths=[demo["tomogram"], demo["labels"]]); idle(win)
    assert until(lambda: getattr(win, "_fill_thread", None) is None); spin(50)
    assert not win.spec.get("fills") and not errs, errs


def test_two_fills_asked_for_one_after_the_other_are_both_made(window, monkeypatch):
    app, win, errs = window; slow_fills(monkeypatch, 0.2); a, b = keys(win)[:2]
    gf.add_one(win, a); gf.add_one(win, b); gf.add_one(win, a)
    assert until(lambda: len(F.fills_of(win.spec)) == 2 and getattr(win, "_fill_thread", None) is None)
    spin(300); assert [f["source"]["structures"] for f in F.fills_of(win.spec)] == [[a], [b]]
    assert not errs, errs


# ---- 3: old data
def test_data_of_an_earlier_project_is_not_kept(window, demo):
    import gc
    app, win, errs = window; win.show(); win.do_preview(); pump(app)
    assert win.frame_store.items
    old = weakref.ref(win.st.ds); win.start_over(); spin(50); gc.collect()
    assert not win.frame_store.items and win.frame_store.used == 0
    win.load(paths=[demo["tomogram"], demo["labels"]]); idle(win); win.do_preview(); spin(50); gc.collect()
    assert old() is None
    assert not errs, errs


# ---- 5: a skipped file
def test_a_skipped_file_stays_in_the_project(window, tmp_path, demo, monkeypatch):
    import shutil
    app, win, errs = window; lab = str(tmp_path / "own_labels.mrc"); shutil.copy(demo["labels"], lab)
    win.start_over(); win.load(paths=[demo["tomogram"], lab]); idle(win)
    f = str(tmp_path / "p.tomoreveal"); assert win.project.save_to(f)
    os.rename(lab, lab + ".away"); assert win.project.open(f); idle(win)
    assert not win.info.get("has_segmentation") and not win.project.dirty
    win.spec["shots"][0]["caption"] = "x"; win.editor.commit(); assert win.project.save()
    assert [e["path"] for e in json.load(open(f, encoding="utf-8"))["sources"]].count(lab) == 1
    os.rename(lab + ".away", lab); assert win.project.open(f); idle(win)
    assert win.info.get("has_segmentation") and win.spec["shots"][0]["caption"] == "x"
    win.start_over(); win.load(paths=[demo["tomogram"]]); idle(win)
    assert lab not in [e["path"] for e in win.project.data()["sources"]]  # (another project does not know it)
    assert not errs, errs


# ---- 6, 7: a cancelled job
def slow_job(monkeypatch, win, name):
    real = getattr(type(win.st), name)

    def slow(self, *a, log=print, **k):
        for _ in range(100):
            time.sleep(0.02); log("working ...")
        return real(self, *a, log=log, **k)
    monkeypatch.setattr(type(win.st), name, slow)


def test_cancel_while_a_new_model_is_placed_takes_it_out_again(window, pdb, monkeypatch):
    app, win, errs = window; before = json.dumps(win.spec); n = win.editor.history.pos
    with monkeypatch.context() as m:
        slow_job(m, win, "set_models"); gm.add(win, pdb); assert win.busy
        win.cancel_job(); idle(win)
    assert json.dumps(win.spec) == before and win.editor.history.pos == n and "nothing was changed" in win.msg_lbl.text()
    gm.add(win, pdb); idle(win); win.clicks.end()
    assert len(win.st.models) == 1 and win.st.ds.id_of(M.key_of(win.spec["models"][0])) is not None
    assert not errs, errs


def test_cancel_while_a_model_is_moved_puts_it_back(window, pdb, monkeypatch):
    app, win, errs = window; gm.add(win, pdb); idle(win); win.clicks.end()
    m = win.spec["models"][0]; m["place"] = M.put_at([30.0, 40.0, 20.0], None); win.editor.commit(); idle(win); n = win.editor.history.pos
    with monkeypatch.context() as mp:
        slow_job(mp, win, "set_models"); m = win.spec["models"][0]
        m["place"] = M.put_at([90.0, 90.0, 20.0], m["place"]); win.editor.commit(); assert win.busy
        win.cancel_job(); idle(win)
    assert win.spec["models"][0]["place"]["centre"] == win.st.models[0]["place"]["centre"] and win.editor.history.pos == n
    assert not errs, errs


def test_cancel_while_the_models_of_an_undo_are_placed_keeps_them_in_the_settings(window, pdb, monkeypatch):
    app, win, errs = window; gm.add(win, pdb); idle(win); win.clicks.end(); mid = win.spec["models"][0]["id"]
    gm.remove(win, mid); idle(win)
    with monkeypatch.context() as mp:
        slow_job(mp, win, "set_models"); win.editor.undo(); assert win.busy; win.cancel_job(); idle(win)
        assert not win.busy  # (not started again at once: Cancel would never end)
    assert [m["id"] for m in win.spec["models"]] == [mid] and "not shown" in " ".join(
        w.text() for w in win.models_box.findChildren(QtWidgets.QLabel))
    spin(50); win.editor.commit(); idle(win)  # the next change places it
    assert [m["id"] for m in win.st.models] == [mid] and not errs, errs


def test_cancel_while_a_structure_is_brought_back_leaves_it_removed(window, monkeypatch):
    from tomoreveal import gui_structures as gs
    app, win, errs = window; monkeypatch.setattr(gs, "ask_remove", lambda *a: True); k = keys(win)[1]
    gs.remove(win, [k]); idle(win); n = win.editor.history.pos
    with monkeypatch.context() as m:
        slow_job(m, win, "build_structure"); gs.bring_back(win, k); assert win.busy; win.cancel_job(); idle(win)
    assert win.spec["removed"] == [k] and win.editor.history.pos == n
    gs.bring_back(win, k); idle(win)
    assert k in keys(win) and win.st.ds.id_of(k) in win.st.ds.meshes and not errs, errs


# ---- 9, 9b
def test_a_close_up_for_each_object_keeps_the_cuts_and_the_text(window):
    app, win, errs = window; a, b = keys(win)[1:3]
    win.editor.insert(sb.new_part("focus", target=sb.make_target([(a, None), (b, None)]))); pid = win.selected_part
    win.cuts_panel.add("box"); cid = win.spec["cuts"][0]["id"]
    win.spec.setdefault("annotations", []).append(an.new_text("Hi", x=.4, y=.4, parts=[pid])); win.editor.commit()
    n = win.editor.history.pos; win.editor.split_closeup(pid)
    new = [p for p in win.spec["shots"] if p["type"] == "focus"]
    assert len(new) == 2 and win.editor.history.pos == n + 1 and all(cm.on_in(win.spec, p) == [cid] for p in new)
    assert all(any(an.shown_in(x, p["id"]) for x in win.spec["annotations"]) for p in new)
    assert not errs, errs


def test_a_camera_path_seen_from_above_can_be_deleted(window):
    app, win, errs = window; n = len(win.spec["shots"])
    win.editor.add_points_path(); pump(app); assert win.top_edit is not None
    win.editor.del_btn.click(); pump(app)
    assert not errs, errs
    assert len(win.spec["shots"]) == n == len(win.parts_panel.rows) and win.top_edit is None and "Removed part" in win.msg_lbl.text()


# ---- 9c
def test_a_part_that_starts_with_everything_behind_the_camera_has_a_depth_range(demo, studio):
    import tomoreveal as tr
    from tomoreveal import look as lk
    nz, ny, nx = studio.ds.shape; spec = tr.default_spec(studio.ds); lk.apply_look(spec, "dark")
    way = lambda y, z, fy: dict(pos=[nx / 2, float(y), float(z)], focal=[nx / 2, float(fy), 20.0], pause=0.0)
    spec["shots"].append(sb.new_part("path", source=dict(kind="points", items=[]), interp=2, waypoints=[way(ny + 60, 30, ny + 200), way(ny + 90, 30, ny + 300)]))
    for f in sb.build_plan(spec, studio.ds).frames:
        assert all(isinstance(v, float) for v in f["dr"])


# ---- 10 - 16
def test_the_parts_of_a_cut_follow_undo(window):
    from tomoreveal.gui_cuts import select_cut
    app, win, errs = window; win.selected_part = win.spec["shots"][2]["id"]; win.cuts_panel.add("box")
    win.editor.duplicate(win.spec["shots"][2]["id"]); win.show_step(win.STEP_MOVIE); select_cut(win, win.spec["cuts"][0]["id"])
    win.editor.undo(); pump(app)
    boxes = [b.property("pid") for b in win.cut_settings.findChildren(QtWidgets.QCheckBox) if b.property("pid") and not b.isHidden()]
    assert boxes == [p["id"] for p in win.spec["shots"]] and not errs, errs


def test_opening_something_while_a_movie_is_made_says_why_not(window, tmp_path, demo):
    app, win, errs = window; f = str(tmp_path / "p.tomoreveal"); win.project.save_to(f)
    win.quality_cb.setCurrentIndex(0); win.folder_le.setText(str(tmp_path)); win.name_le.setText("m"); win.make_movie()
    try:
        for do in (lambda: win.project.open(f), lambda: win.load(paths=[demo["tomogram"]])):
            win.say(""); do(); assert "Not while a movie is made" in win.msg_lbl.text()
    finally:
        win.cancel_render()
    assert not errs, errs


def test_a_clip_is_not_the_finished_movie(window, tmp_path, monkeypatch):
    from tomoreveal import gui_clips
    from tomoreveal.gui_guide import step_badges
    app, win, errs = window; win.quality_cb.setCurrentIndex(0); pid = win.spec["shots"][2]["id"]
    for p in win.spec["shots"]:
        p["seconds"] = 0.3
    win.editor.commit()
    monkeypatch.setattr(gui_clips, "ask_export", lambda w, p: dict(first=pid, last=pid, path=str(tmp_path / "c.mp4"), quality="draft", labels=True))
    gui_clips.export(win, pid); assert until(lambda: win.gen is None, 60); spin(50)
    assert step_badges(win)[win.STEP_MAKE] is None and "clip" in win.done_title.text().lower()
    assert not errs, errs


def test_italics_of_a_name_stay_when_another_structure_is_clicked(window):
    app, win, errs = window; win.show_step(win.STEP_STRUCTURES); a, b = keys(win)[1:3]; win.select_structure(a); pump(app)
    ed = win.sname_le.edit; ed.selectAll(); win.sname_le.toggle("i"); c = ed.textCursor(); c.movePosition(QtGui.QTextCursor.End)
    ed.setTextCursor(c); QtTest.QTest.keyClicks(ed, "xy"); win.select_structure(b); pump(app)
    cls = win.spec["classes"][a]; assert "".join(r["text"] for r in cls["name_runs"]) == cls["name"] and cls["name"].endswith("xy")
    assert "name_runs" not in win.spec["classes"][b] and not errs, errs


def test_a_closed_menu_is_deleted(window):
    from tomoreveal.gui_widgets import run_menu
    app, win, errs = window; hit = []
    m = QtWidgets.QMenu(win); a = m.addAction("x", lambda: hit.append(1)); gone = weakref.ref(m)
    QtCore.QTimer.singleShot(50, lambda: (m.setActiveAction(a), QtTest.QTest.keyClick(m, Qt.Key_Return)))
    from shiboken6 import isValid
    run_menu(m, QtCore.QPoint(5, 5)); spin(20)
    assert hit == [1] and not isValid(m) and gone is not None and not errs, errs


def test_undo_can_be_pressed_right_after_the_first_change(window):
    app, win, errs = window; win.editor.reset_history(); pump(app); assert not win.act_undo.isEnabled()
    was = json.dumps(win.spec); win.topac_s.setValue(33)
    assert win.act_undo.isEnabled() and win.editor.undo_btn.isEnabled()
    win.act_undo.trigger(); assert json.dumps(win.spec) == was and not errs, errs


def test_a_model_moved_while_a_movie_is_made_is_placed_afterwards(window, pdb, tmp_path):
    app, win, errs = window; gm.add(win, pdb); idle(win); win.clicks.end(); m = win.spec["models"][0]
    win.quality_cb.setCurrentIndex(0); win.folder_le.setText(str(tmp_path)); win.make_movie()
    m["place"] = M.put_at([20.0, 20.0, 20.0], m.get("place")); win.editor.commit(); win.cancel_render()
    assert until(lambda: win.busy, 5); idle(win)
    assert win.st.models[0]["place"]["centre"] == win.spec["models"][0]["place"]["centre"] and not errs, errs


# ---- the short random walk
def test_random_edits_can_all_be_undone_and_redone_and_saved(window, tmp_path, monkeypatch):
    """Random edits through the editor, the open part's own widgets and the picture, Undo and Redo between them. After each:
    no error, settings that can be written as JSON, ids used once, and what holds is what Undo knows. At the end: Undo all the
    way gives the first settings, Redo all the way the last, and saving and opening the same."""
    import random
    from tomoreveal import edits
    from tomoreveal import gui_movie as me
    app, win, errs = window; R = random.Random(12); E = win.editor; E.history.limit = 10 ** 6; win.show(); win.frame_store.limit_mb(0)
    monkeypatch.setattr(me, "ask_split_change", lambda w, p: R.choice(["both", "own", None]))
    monkeypatch.setattr(me, "ask_cut_open", lambda w, s=None, peel=False: {"key": s[0][0], "kind": "quarter", "opens": "over"} if s else None)
    E.reset_history(); done = []; end = time.monotonic() + 20

    def some():
        return R.choice(win.spec["shots"])["id"]

    def poke():
        ws = [w for w in win.parts_panel.details.findChildren(QtWidgets.QWidget) if w.isVisible() and w.isEnabled()]
        boxes = [w for w in ws if isinstance(w, QtWidgets.QComboBox) and w.count() and "ont" not in w.currentText()]
        nums = [w for w in ws if isinstance(w, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox))]
        ticks = [w for w in ws if isinstance(w, QtWidgets.QCheckBox)]
        kind = R.choice([k for k in (boxes, nums, ticks) if k] or [[None]]); w = R.choice(kind)
        if kind is boxes:
            j = R.randrange(w.count()); w.setCurrentIndex(j) if "…" not in w.itemText(j) and "..." not in w.itemText(j) else None; w.activated.emit(w.currentIndex())
        elif kind is nums:
            w.setValue(type(w.value())(w.minimum() + R.random() * (min(w.maximum(), w.minimum() + 9) - w.minimum())))
        elif kind is ticks:
            w.click()

    def drag():
        r = win.prev.rect().center(); b = R.choice([Qt.LeftButton, Qt.RightButton])
        QtTest.QTest.mousePress(win.prev, b, Qt.NoModifier, r)
        for i in (20, 45):
            QtTest.QTest.mouseMove(win.prev, r + QtCore.QPoint(i, R.randint(-20, 20)))
        QtTest.QTest.mouseRelease(win.prev, b, Qt.NoModifier, r + QtCore.QPoint(45, 0))
    acts = {"add": lambda: E.add(R.choice(["slide_up", "reveal", "overview", "view", "hold", "card", "reveal_x", "walls_close", "box_open"]), some()),
            "close-up": lambda: E.add_closeup(R.choice(keys(win)), "n"), "path": lambda: E.add_points_path(), "peel": lambda: E.peel_away(),
            "section": lambda: E.add_section(), "step": lambda: E.next_step(some()), "duplicate": lambda: E.duplicate(some()),
            "split": lambda: E.split(), "delete": lambda: len(win.spec["shots"]) > 2 and E.delete(some()), "move": lambda: E.move_by(some(), R.choice([-1, 1])),
            "switch": lambda: E.toggle(some()), "length": lambda: E.resized(some(), R.uniform(0.3, 6)), "select": lambda: win.open_part(some()),
            "join": lambda: [E.join(p["id"]) for p in win.spec["shots"] if edits.can_join(win.spec, p["id"])][:1],
            "scrub": lambda: win.on_scrub(R.randrange(max(1, win.timeline.canvas.total))), "undo": lambda: [E.undo() for _ in range(R.randint(1, 3))],
            "redo": lambda: E.redo(), "poke": poke, "drag": drag, "poke ": poke, "poke  ": poke, "Esc": lambda: win.clicks.escape()}
    while time.monotonic() < end and len(done) < 150:
        done.append(R.choice(list(acts))) if len(win.spec["shots"]) < 12 else done.append("delete")
        acts[done[-1]](); spin(R.choice([1, 1, 20])); idle_now = not win.busy or idle(win); assert idle_now is not False
        assert not errs, (errs, done[-8:])
        json.dumps(win.spec); ids = [p["id"] for p in win.spec["shots"]]; assert len(set(ids)) == len(ids), done[-8:]
        if not E.hist_timer.isActive():
            assert E.history.current == win.spec, done[-8:]
    assert len(done) >= 40
    win.clicks.end(); win.nav.finish(); E.record_pending()
    while E.history.can_redo:
        E.redo()
    first, last = E.history.states[0], json.loads(json.dumps(win.spec)); n = E.history.pos
    for _ in range(n):
        E.undo()
    assert win.spec == first and not E.history.can_undo, done
    for _ in range(n):
        E.redo()
    assert win.spec == last and not errs, (errs, done)
    f = str(tmp_path / "r.tomoreveal"); assert win.project.save_to(f) and win.project.open(f); idle(win)
    assert json.loads(json.dumps(win.spec)) == last and not win.project.dirty and not errs, errs
