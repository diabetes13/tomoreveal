"""3.7 phase 1: the frame of the window (gui_shell): rail of six steps, app bar, stage with Movie / Slices, inspector,
timeline across the whole width (PLAN-3.7)."""
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_six_steps_next_and_make_movie(window):
    app, win, errs = window
    st = win.steps
    assert [st.tabText(i) for i in range(st.count())] == ["Data", "Structures", "Movie", "Look", "Labels", "Make movie"]
    assert all(st.isTabVisible(i) for i in range(6))  # data are loaded: every step can be opened
    win.show_step(win.STEP_DATA); pump(app)
    seen = [st.currentIndex()]
    while not st.next_btn.isHidden():  # Next leads through every step, then goes away at the last one
        assert st.next_btn.text() == f"Next: {st.tabText(seen[-1] + 1)}"
        st.next_btn.click(); pump(app); seen.append(st.currentIndex())
    assert seen == list(range(6)) and win.inspector.isAncestorOf(win.go_btn)
    win.show_step(win.STEP_DATA); win.app_bar.make.click(); pump(app)
    assert st.currentIndex() == win.STEP_MAKE and st.buttons[win.STEP_MAKE].isChecked()
    assert win.TAB_PRESETS == win.STEP_LOOK and win.tabs is st  # the old names, for one release
    assert not errs, errs


def test_pages_hold_what_their_tab_held(window):
    app, win, errs = window
    page = win.steps.widget
    assert page(win.STEP_DATA).isAncestorOf(win.data)
    assert page(win.STEP_STRUCTURES).isAncestorOf(win.struct_box) and page(win.STEP_STRUCTURES).isAncestorOf(win.vis_scope)
    assert page(win.STEP_MOVIE).isAncestorOf(win.gallery.button) and page(win.STEP_MOVIE).isAncestorOf(win.movie_group)
    look = page(win.STEP_LOOK)
    assert look.isAncestorOf(win.presets.save_btn) and look.isAncestorOf(win.bg_row)
    assert win.inspector.isAncestorOf(win.look35.group) and win.inspector.isAncestorOf(win.look_controls.light_group)
    assert page(win.STEP_LABELS).isAncestorOf(win.overlay_controls.group)
    assert page(win.STEP_MAKE).isAncestorOf(win.purposes) and win.inspector.pages["make"]["page"].isAncestorOf(win.cancel_btn)
    # the timeline runs under the panes, not inside the stage
    assert not win.right.isAncestorOf(win.timeline) and win.vsplit.indexOf(win.timeline) == 1
    for i in range(6):  # the picture's toolbars are over the picture in the Labels step only
        win.show_step(i); pump(app)
        assert win.drawbar.isHidden() == win.toolbar.isHidden() == (i != win.STEP_LABELS)
    assert not errs, errs


def test_slices_view_and_its_settings_in_the_inspector(window):
    app, win, errs = window
    win.resize(1600, 900); win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    left = win.hsplit.sizes()[0]
    assert win.inspector.isHidden() and not win.slices_shown()
    win.stage_btns["slices"].click(); pump(app)
    assert win.slices_shown() and not win.inspector.isHidden() and win.inspector.isAncestorOf(win.explore)
    assert win.hsplit.sizes()[0] == left  # the inspector takes its room from the picture
    win.show_step(win.STEP_LOOK); pump(app)
    assert win.slices_shown()  # a view of the stage, not a step: opening a step keeps it
    win.stage_btns["movie"].click(); pump(app)
    assert not win.slices_shown() and win.inspector.current() == "look"  # 3.4: the Look step's own settings
    win.show_step(win.STEP_MOVIE); pump(app)
    assert win.inspector.isHidden()
    assert not errs, errs


def test_app_bar_undo_theme_and_title(window):
    app, win, errs = window
    bar = win.app_bar
    win._spec_set("return_to_overview", not win.spec.get("return_to_overview")); win.editor.record(); pump(app)
    assert bar.undo.isEnabled() == win.editor.undo_btn.isEnabled() and bar.undo.isEnabled()
    bar.undo.click(); pump(app)
    assert bar.redo.isEnabled()
    from tomoreveal.gui_shell import is_dark
    dark = is_dark(); bar.theme.click(); pump(app)
    assert is_dark() != dark and bar.theme.text() == ("Light window" if is_dark() else "Dark window")
    bar.theme.click(); pump(app); assert is_dark() == dark
    win.project.refresh(); pump(app)
    assert bar.title.text() and "TomoReveal –" not in bar.title.text()
    assert not errs, errs


def test_the_step_is_kept_in_the_project(window):
    app, win, errs = window
    win.show_step(win.STEP_LABELS); win.show_slices(True); pump(app)
    ui = win.project.ui_state()
    assert ui["tab"] == "Labels" and ui["slices"]
    win.show_step(win.STEP_DATA); win.show_slices(False); pump(app)
    win.project.restore_step(ui); pump(app)
    assert win.steps.currentIndex() == win.STEP_LABELS and win.slices_shown()
    win.project.restore_step({"tab": "Presets"}); pump(app)  # a project saved before 3.7
    assert win.steps.currentIndex() == win.STEP_LOOK and not win.slices_shown()
    win.project.restore_step({"tab": "Explore"}); pump(app)
    assert win.slices_shown()
    assert not errs, errs


def test_before_data_only_the_data_step(tmp_path):
    import argparse
    from tomoreveal.gui import build_gui
    app, win = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    try:
        st = win.steps
        assert [st.isTabVisible(i) for i in range(6)] == [True] + [False] * 5
        assert all(not b.isEnabled() and "Load data first" in b.toolTip() for b in st.buttons[1:])
        assert st.next_btn.isHidden() and not win.stage_btns["slices"].isEnabled()
        win.show_step(win.STEP_LOOK); assert st.currentIndex() == win.STEP_DATA
    finally:
        win.close()
