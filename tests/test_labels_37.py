"""3.7 phase 3.5: the Labels step. Left: six rows (legend, slice number, scale bar, title, captions, orientation
marker), each with a switch, then Add arrow / Add text and the list; right: the settings of the one selected (PLAN-3.7,
design guide-3 "Step 5: Labels")."""
from tomoreveal import annotations as an
from tomoreveal import overlays as ov
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def test_six_rows_with_a_switch_and_their_settings_on_the_right(window):
    app, win, errs = window
    win.show_step(win.STEP_LABELS); pump(app)
    oc = win.overlay_controls; insp = win.inspector; left = win.steps.widget(win.STEP_LABELS)
    assert list(oc.rows) == list(ov.NAMES) and all(left.isAncestorOf(r) for r in oc.rows.values())
    assert insp.isHidden()  # nothing selected yet
    assert all(b.isHidden() for b in win.toolbar.btn.values()) and not win.toolbar.boxes.isHidden()  # the switches are the rows
    oc.cb["scale_bar"].setChecked(True); pump(app)
    assert win.spec["overlays"]["scale_bar"]["show"]
    oc.rows["scale_bar"].clicked.emit(); pump(app)
    page = insp.pages["label"]["page"]
    assert insp.current() == "label" and win.selected_label == ("item", "scale_bar") and "Scale bar" in insp.pages["label"]["head"].text()
    assert page.isAncestorOf(oc.bar_mode) and oc.bar_mode.isVisibleTo(page) and not oc.leg_cols.isVisibleTo(page)
    assert oc.rows["scale_bar"].autoFillBackground()
    oc.rows["title"].clicked.emit(); pump(app)
    assert win.title_le.isVisibleTo(page) and not oc.bar_mode.isVisibleTo(page)
    win.title_le.setText("Sample A"); pump(app)
    assert win.spec["style"]["title"] == "Sample A" and oc.notes["title"].text() == "Sample A"
    assert page.minimumSizeHint().width() <= 360 and left.minimumSizeHint().width() <= 360
    oc.rows["title"].clicked.emit(); pump(app)  # a second click puts it away
    assert win.selected_label is None and insp.isHidden()
    oc.rows["legend"].clicked.emit(); pump(app)
    win.steps.reselected.emit(win.STEP_LABELS); pump(app)  # the rail button again
    assert win.selected_label is None and insp.isHidden()
    assert not errs, errs


def test_arrows_and_text_list_left_settings_right(window):
    app, win, errs = window
    from tomoreveal import gui_annotations as ga
    pid = win.spec["shots"][-1]["id"]
    a = an.new_arrow([128.0, 160.0, 20.0], parts=[pid]); win.spec["annotations"] = [a]; win.editor.commit(select=pid)
    win.show_step(win.STEP_LABELS); pump(app)
    ap = win.ann_panel; row = ap._row_w[a["id"]]
    assert row.name.text() == "Arrow" and ap.note.isHidden()
    row.clicked.emit(); pump(app)
    assert win.selected_label == ("ann", a["id"]) and win.inspector.current() == "label" and win.ann_mouse.selected == [a["id"]]
    det = ap.details; assert win.inspector.isAncestorOf(det) and not win.overlay_controls.pages_box.isVisibleTo(win.label_page)
    label = det.findChildren(ga.QtW.QLineEdit)[0]; label.setText("vesicle"); label.editingFinished.emit(); pump(app)
    assert an.find(win.spec, a["id"])["label"]["text"] == "vesicle"
    assert ap.details is det and ap._row_w[a["id"]] is row and row.name.text() == "vesicle"  # filled in place, not made again
    an.find(win.spec, a["id"])["label"]["text"] = "membrane"; ga.commit(win); pump(app)  # changed elsewhere (a menu)
    assert ap.details is not det and ap.details.findChildren(ga.QtW.QLineEdit)[0].text() == "membrane"
    win.overlay_controls.rows["legend"].clicked.emit(); pump(app)  # one selection: the arrow is put away
    assert win.selected_label == ("item", "legend") and win.ann_mouse.selected == [] and not row.autoFillBackground()
    row.clicked.emit(); pump(app)
    dele = [b for b in ap.details.findChildren(ga.QtW.QPushButton) if b.text() == "Delete"][0]
    dele.click(); pump(app)
    assert an.find(win.spec, a["id"]) is None and win.selected_label is None and not ap.note.isHidden()
    assert win.inspector.current() == "part"  # the part selected before comes back
    win.editor.undo(); pump(app)
    assert an.find(win.spec, a["id"]) is not None and len(ap._row_w) == 1
    assert not errs, errs


def test_a_new_text_is_selected(window):
    app, win, errs = window
    from tomoreveal import gui_annotations as ga
    win.show_step(win.STEP_LABELS); pump(app)
    t = ga.add_text_at(win, None); pump(app)
    if win.label_editor is not None:
        win.label_editor.setText("Mitochondrion"); win.label_editor.returnPressed.emit(); pump(app)
    assert win.selected_label == ("ann", t["id"]) and win.inspector.current() == "label"
    assert "Mitochondrion" in win.inspector.pages["label"]["head"].text() or "Text" in win.inspector.pages["label"]["head"].text()
    assert not errs, errs
