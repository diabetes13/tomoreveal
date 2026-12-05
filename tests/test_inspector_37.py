"""3.7 phase 2: the inspector right of the picture shows the settings of what is selected (PLAN-3.7)."""
from tomoreveal import storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def closeup(win, app):
    p = sb.new_part("focus", target={"class": win.st.ds.key_of(2), "component": 1}); win.editor.insert(p); pump(app)
    return p["id"]


def test_a_part_selected_anywhere_shows_its_settings_on_the_right(window):
    app, win, errs = window
    win.resize(1600, 900); win.show(); pump(app)
    pid = closeup(win, app); panel = win.parts_panel
    win.show_step(win.STEP_MOVIE); panel.close_open(); win.selected_part = None; pump(app)
    assert win.inspector.isHidden()
    left = win.hsplit.sizes()[0]
    win.timeline.part_selected.emit(pid); pump(app)  # from the timeline
    assert win.inspector.current() == "part" and panel.open_id == pid and win.inspector.isAncestorOf(panel.details)
    assert "Close-up" in win.inspector.pages["part"]["head"].text() and win.hsplit.sizes()[0] == left
    assert not panel.details.isHidden() and panel.form.rowCount() > 5
    other = win.spec["shots"][0]["id"]
    panel.rows[other]["head"].clicked.emit(); pump(app)  # from the outline in the Movie step
    assert panel.open_id == other and "Part 1:" in win.inspector.pages["part"]["head"].text()
    panel.rows[other]["head"].clicked.emit(); pump(app)  # a second click puts it away
    assert panel.open_id is None and win.inspector.isHidden() and win.hsplit.sizes()[0] == left
    assert not errs, errs


def test_a_structure_and_a_part_the_one_chosen_last_is_shown(window):
    app, win, errs = window
    pid = closeup(win, app); win.select_part(pid); pump(app)
    k = next(iter(win._grid_rows)); row = win._grid_rows[k]
    row["w"].clicked.emit(); pump(app)  # its row in the Structures step
    assert win.selected_structure == k and win.inspector.current() == "structure" and not row["det"].isHidden()
    assert win.inspector.isAncestorOf(row["det"]) and win.selected_part == pid  # the part stays selected (eyes)
    assert win.spec["classes"][k]["name"] in win.inspector.pages["structure"]["head"].text()
    others = [r["det"] for key, r in win._grid_rows.items() if key != k]
    assert all(d.isHidden() for d in others)  # one structure at a time
    win.select_part(pid); pump(app)  # choosing the part puts the structure away
    assert win.inspector.current() == "part" and win.selected_structure is None and row["w"].autoFillBackground() is False
    row["w"].clicked.emit(); pump(app)
    assert win.inspector.current() == "structure"
    row["w"].clicked.emit(); pump(app)  # a second click puts it away again: the part that is still selected comes back
    assert win.selected_structure is None and win.inspector.current() == "part"
    win.show_slices(True); pump(app)
    assert win.inspector.current() == "slices"  # the stage's Slices view comes first
    win.show_slices(False); pump(app)
    assert win.inspector.current() == "part"
    assert not errs, errs


def test_structure_settings_survive_an_edit_and_undo(window):
    app, win, errs = window
    k = next(iter(win._grid_rows)); win.select_structure(k); pump(app)
    det = win._grid_rows[k]["det"]
    win.parts_panel.set_on(win.spec["shots"][0]["id"], False); pump(app)  # an edit elsewhere: the panel is not made again
    assert win._grid_rows[k]["det"] is det and not det.isHidden()
    win.editor.undo(); pump(app)
    assert win.selected_structure == k and not win._grid_rows[k]["det"].isHidden() and win.inspector.current() == "structure"
    assert not errs, errs


def test_movie_step_eyes_hide_in_the_selected_part(window):
    app, win, errs = window
    eyes = win.part_eyes
    win.selected_part = None; pump(app)
    assert eyes.eyes and all(not e["eye"].isEnabled() for e in eyes.eyes.values())
    pid = win.spec["shots"][1]["id"]; win.select_part(pid); pump(app)
    k, e = next(iter(eyes.eyes.items()))
    assert e["eye"].isEnabled() and e["eye"].isChecked() and "part 2" in eyes.head.text()
    e["eye"].click(); pump(app)
    assert win.parts_panel.part(pid)["each"][k] == "hide" and win.spec["classes"][k]["show"]  # this part only
    assert not eyes.eyes[k]["eye"].isChecked() and eyes.eyes[k]["eye"].dot
    win.editor.undo(); pump(app)
    assert "each" not in win.parts_panel.part(pid) and eyes.eyes[k]["eye"].isChecked()
    assert not errs, errs
