"""3.7 phase 3.2: the Structures step. Left: "All structures" above one row per structure (eye, colour, name, count);
right: the clicked structure's name, colour, Add close-up and its settings in sections (PLAN-3.7, design guide-3
"Step 2: Structures")."""
from PySide6 import QtWidgets

from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_rows_on_the_left_settings_on_the_right(window):
    app, win, errs = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    left = win.steps.widget(win.STEP_STRUCTURES); page = win.inspector.pages["structure"]["page"]
    assert left.isAncestorOf(win.allop_s) and not win.steps.widget(win.STEP_LOOK).isAncestorOf(win.allop_s)
    k, row = next(iter(win._grid_rows.items()))
    assert row["name"].text() == win.spec["classes"][k]["name"] and left.isAncestorOf(row["w"])
    assert not any(isinstance(w, QtWidgets.QLineEdit) for w in win.struct_box.findChildren(QtWidgets.QWidget))  # names: right
    assert not any(b.text() in ("Zoom", "⚙") for b in left.findChildren(QtWidgets.QAbstractButton))
    row["w"].clicked.emit(); pump(app)
    assert win.selected_structure == k and win.inspector.current() == "structure" and row["w"].autoFillBackground()
    assert page.isAncestorOf(win.sname_le) and win.sname_le.text() == win.spec["classes"][k]["name"]
    titles = [g.title_text() for g in row["det"].findChildren(QtWidgets.QGroupBox) if hasattr(g, "title_text")]
    assert titles == ["Appearance", "Surface", "Style", "In the look"]
    assert page.minimumSizeHint().width() <= 360
    # rename on the right: the row follows, one undo step brings it back
    old = win.spec["classes"][k]["name"]
    win.sname_le.setText("outer membrane"); win.editor.record(); pump(app)
    assert row["name"].text() == "outer membrane" and "outer membrane" in win.inspector.pages["structure"]["head"].text()
    win.editor.undo(); pump(app)
    assert win._grid_rows[k]["name"].text() == old == win.sname_le.text()
    # the colour: row and page together
    win.set_struct_colour(k, "#12ab34"); pump(app)
    assert "#12ab34" in win._grid_rows[k]["colb"].styleSheet() and "#12ab34" in win.scol_btn.styleSheet()
    # a second click, or the rail button again, puts it away
    win._grid_rows[k]["w"].clicked.emit(); pump(app)
    assert win.selected_structure is None
    win._grid_rows[k]["w"].clicked.emit(); pump(app)
    win.steps.reselected.emit(win.STEP_STRUCTURES); pump(app)
    assert win.selected_structure is None and win.inspector.current() != "structure"
    assert not errs, errs


def test_add_closeup_from_the_inspector(window):
    app, win, errs = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    k = next(key for key, r in win._grid_rows.items() if r["mesh"]); win.select_structure(k); pump(app)
    n = len(win.spec["shots"])
    assert win.sclose_btn.isEnabled()
    win.sclose_btn.click(); pump(app)
    assert len(win.spec["shots"]) == n + 1
    new = [p for p in win.spec["shots"] if p["type"] == "focus"][-1]
    assert k in str(new.get("target"))
    assert not errs, errs


def test_all_structures_slider(window):
    app, win, errs = window
    win.allop_s.setValue(40); pump(app)
    assert abs(win.spec["style"]["structures_opacity"] - 0.4) < 1e-9
    win.editor.record(); win.editor.undo(); pump(app)
    assert win.allop_s.value() == round(100 * float(win.spec["style"].get("structures_opacity", 1.0)))
    assert not errs, errs
