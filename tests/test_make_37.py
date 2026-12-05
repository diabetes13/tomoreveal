"""3.7 phase 3.6: the Make movie step. Left: what the movie is for (tiles; more than one), name and folder; right: the
check list, the estimate, Make movie, Quality details (folded); the stage shows the finished movie (PLAN-3.7, design
guide-3 "Step 6: Make movie" and guide-2 "The check list before the movie")."""
import os

from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def formats(win):
    return win.spec["output"].get("formats") or ["mp4"]


def test_what_the_movie_is_for_sets_size_and_files(window):
    app, win, errs = window
    win.show_step(win.STEP_MAKE); pump(app)
    g = win.purposes; left = win.steps.widget(win.STEP_MAKE)
    assert all(left.isAncestorOf(t) for t in g.tiles.values()) and left.isAncestorOf(win.name_le) and left.isAncestorOf(win.folder_le)
    assert g.chosen() == {"talk"} and g.tiles["talk"].isChecked()  # MP4 in HD, as before
    g.tiles["paper"].click(); pump(app)
    assert win.quality_cb.currentIndex() == 2 and formats(win) == ["mp4"] and g.chosen() == {"paper"}
    g.tiles["slide"].click(); pump(app)
    assert formats(win) == ["mp4", "mov-transparent"] and g.chosen() == {"paper", "slide"}
    assert win.export.fmt["mov-transparent"].isChecked()  # the details follow
    g.tiles["paper"].click(); pump(app)  # off again: only the see-through movie is left
    assert formats(win) == ["mov-transparent"] and g.chosen() == {"slide"}
    g.tiles["slide"].click(); pump(app)  # the last kind of file can't be taken away
    assert formats(win) == ["mov-transparent"] and g.tiles["slide"].isChecked() and "at least one" in win.msg_lbl.text()
    win.export.fmt["mp4"].setChecked(True); win.quality_cb.setCurrentIndex(0); pump(app)  # from the details: the tiles follow
    assert g.chosen() == {"quick", "slide"}
    assert not errs, errs


def test_the_make_page_check_list_and_button(window, tmp_path):
    app, win, errs = window
    pid = win.spec["shots"][0]["id"]; win.select_part(pid); pump(app)
    win.show_step(win.STEP_MAKE); pump(app)
    insp = win.inspector; page = insp.pages["make"]["page"]
    assert insp.current() == "make" and page.isAncestorOf(win.go_btn) and page.isAncestorOf(win.preflight)  # also with a part selected
    assert page.isAncestorOf(win.export.est_lbl) and page.isAncestorOf(win.quality_cb) and not win.quality_cb.isVisibleTo(page)  # folded
    assert page.minimumSizeHint().width() <= 360 and win.steps.widget(win.STEP_MAKE).minimumSizeHint().width() <= 360
    win.folder_le.setText(str(tmp_path)); win.name_le.setText("check"); win.preflight.refresh(); pump(app)
    st = win.preflight.state()
    assert st == {"parts": "ok", "voxel": "ok", "ready": "ok", "file": "ok"} and not win.preflight.ready.isHidden()
    assert "Ready." in win.preflight.ready.text() and win.go_btn.isEnabled()
    open(os.path.join(str(tmp_path), "check.mp4"), "wb").close()
    win.preflight.refresh(); pump(app)
    assert win.preflight.state()["file"] == "warn" and win.preflight.ready.isHidden() and win.go_btn.isEnabled()  # asked later
    for p in win.spec["shots"]:
        p["on"] = False
    win.editor.commit(); win.prev_timer.stop(); win.do_preview(); win.preflight.refresh(); pump(app)
    assert win.preflight.state()["parts"] == "stop" and not win.go_btn.isEnabled() and "no parts" in win.go_btn.toolTip()
    win.editor.undo(); win.prev_timer.stop(); win.do_preview(); win.preflight.refresh(); pump(app)
    assert win.preflight.state()["parts"] == "ok" and win.go_btn.isEnabled()
    win.show_step(win.STEP_MOVIE); pump(app)
    assert insp.current() == "part" and not win.preflight.timer.isActive()
    assert not errs, errs


def test_the_finished_movie_on_the_stage(window, tmp_path):
    app, win, errs = window
    win.show_step(win.STEP_MAKE); pump(app)
    win.show_done(True); assert win.right.currentIndex() != 2  # no movie yet
    f = os.path.join(str(tmp_path), "m.mp4"); open(f, "wb").close(); win.last_movie = f
    win.show_done(True); pump(app)
    assert win.right.currentIndex() == 2 and win.open_btn.isVisibleTo(win) and win.dir_btn.isVisibleTo(win)
    win.on_scrub(3); pump(app)
    assert win.right.currentIndex() == 0  # any move on the timeline: back to the picture
    win.show_done(True); win.show_step(win.STEP_LOOK); pump(app)
    assert win.right.currentIndex() == 0
    win.show_done(True); win.back_btn.click(); pump(app)
    assert win.right.currentIndex() == 0 and not win.slices_shown()
    assert not errs, errs
