"""3.7 phase 3.1: the Data step. Left: Add files (with a menu) and the files; right: the settings of the data
(Scale, Orientation, Size, Keep only a part) or of the file clicked (PLAN-3.7, design guide-3 "Step 1: Data")."""
from PySide6 import QtWidgets

from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_data_settings_are_on_the_right_in_the_data_step(window):
    app, win, errs = window
    win.show_step(win.STEP_DATA); pump(app)
    insp = win.inspector; page = insp.pages["data"]["page"]
    assert insp.current() == "data"
    for w in (win.voxel_row, win.data.flip_w, win.data.bin_cb, win.clip_link, win.zr_s):
        assert page.isAncestorOf(w)
    clip = insp.pages["clip"]["page"]  # 2026-12-13: the clip box is the Cuts list's Whole movie; Data points to it
    assert clip.isAncestorOf(win.clip_s["z"]) and clip.isAncestorOf(win.clipfit_cb) and not page.isAncestorOf(win.clip_s["z"])
    left = win.steps.widget(win.STEP_DATA)
    assert left.isAncestorOf(win.data.add_btn) and not left.isAncestorOf(win.clip_s["x"])
    assert [a.text() for a in win.data.add_menu.actions() if a.text()] == ["Add tomogram...", "Add segmentation...", "Try demo data"]
    assert not any(b.text() in ("Remove", "Start over") for b in left.findChildren(QtWidgets.QPushButton))  # on the right / File ▸ New
    assert page.minimumSizeHint().width() <= 360
    win.show_step(win.STEP_MOVIE); pump(app)
    assert insp.isHidden() and not win.steps.widget(win.STEP_MOVIE).isAncestorOf(win.clip_s["x"])
    win.show_step(win.STEP_DATA); pump(app)
    assert insp.current() == "data"
    assert not errs, errs


def test_a_clicked_file_has_its_own_page(window):
    app, win, errs = window
    d = win.data; win.show_step(win.STEP_DATA); pump(app)
    tomo = next(k for k in d._rows if k.startswith("file:")); seg = next(k for k in d._rows if k.startswith("labels:"))
    d._rows[tomo].clicked.emit(); pump(app)
    assert win.inspector.current() == "file" and win.selected_file == tomo and d.swap_btn.text() == "Use as segmentation"
    assert "demo_tomogram" in win.inspector.pages["file"]["head"].text() and "Tomogram" in win.inspector.pages["file"]["sub"].text()
    d._rows[seg].clicked.emit(); pump(app)
    assert win.selected_file == seg and d.swap_btn.text() == "Use as tomogram" and "Segmentation" in win.inspector.pages["file"]["sub"].text()
    d.set_name(seg, "my labels"); pump(app)
    assert win.inspector.current() == "file" and "my labels" in win.inspector.pages["file"]["head"].text()
    asked = []
    d.ask_remove = lambda name: asked.append(name) or False  # Cancel: nothing happens
    d.remove_btn.click(); pump(app)
    assert asked == ["my labels"] and seg in d._files and win.selected_file == seg
    d._rows[seg].clicked.emit(); pump(app)  # a second click puts it away
    assert win.selected_file is None and win.inspector.current() == "data"
    d._rows[tomo].clicked.emit(); pump(app)
    win.timeline.part_selected.emit(win.spec["shots"][0]["id"]); pump(app)  # chosen last: the part
    assert win.inspector.current() == "part"
    win.steps.buttons[win.STEP_DATA].click(); pump(app)  # the Data step's button again: the data's settings
    assert win.inspector.current() == "data" and win.selected_file is None
    assert not errs, errs


def test_slices_in_the_movie(window):
    app, win, errs = window
    nz = win.info["dims"][2]
    assert win.zr_s.lo == 0 and win.zr_s.hi == nz - 1 and win.spec.get("z_range") is None
    win.zr_s.set_range(0, nz - 1, 5, 30); win.zr_s.changed.emit(5, 30); win.editor.record(); pump(app)
    assert win.spec["z_range"] == [5, 30] and win.zr_lbl.text() == "6 – 31" and "6 to 31" in win.explore.range_lbl.text()
    win.editor.undo(); pump(app)
    assert win.spec.get("z_range") is None and (win.zr_s.lo, win.zr_s.hi) == (0, nz - 1)
    win.explore.k = 10; win.explore.set_range(True); pump(app)  # Start the slice sweep here, in the Slices view
    assert win.spec["z_range"] == [10, nz - 1] and win.zr_s.lo == 10
    assert not errs, errs
