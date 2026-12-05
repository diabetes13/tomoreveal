"""3.7 phase 3.4: the Look step. Left: one gallery of looks (built-in, then My looks with Save this look) and the
background as one row; right: the look's settings in sections (PLAN-3.7, design guide-3 "Step 4: Look")."""
from PySide6 import QtWidgets

from tomoreveal import look as lk
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

SECTIONS = ["Membranes", "Shadows", "Outlines", "Lighting", "Depth and colour", "Vignette", "Tomogram slice", "Preview quality"]


def test_the_look_step_has_the_gallery_left_and_the_settings_right(window):
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    insp = win.inspector; page = insp.pages["look"]["page"]; left = win.steps.widget(win.STEP_LOOK)
    assert insp.current() == "look"
    assert [g.title_text() for g in win.look_page.findChildren(QtWidgets.QGroupBox) if g.parentWidget() is win.look_page] == SECTIONS
    for w in (win.look35.membranes, win.look35.shadow, win.look_controls.slice_sh, win.look_controls.real_sh, win.look35.outline,
              win.look_controls.preset, win.look35.fade, win.look_controls.vig_when, win.tshow_cb, win.contrast_s, win.invert_cb,
              win.look_controls.aa_prev):
        assert page.isAncestorOf(w) and not left.isAncestorOf(w)
    assert all(left.isAncestorOf(t) for t in win.presets.cards.values()) and left.isAncestorOf(win.bg_row)
    shadows = win.look_controls.shadow_group.body
    heads = [lab.text() for lab in shadows.findChildren(QtWidgets.QLabel) if lab.text().startswith("<b>")]
    assert heads == ["<b>Soft shadows</b>", "<b>On the tomogram slice</b>", "<b>Between structures</b>"]
    assert win.look_controls.light_group.title_text() == "Lighting"
    assert win.look_controls.light_group.body.layout().labelForField(win.look_controls.preset).text() == "Lighting"
    assert page.minimumSizeHint().width() <= 360 and left.minimumSizeHint().width() <= 360
    assert win.title_le.parentWidget() is not None and win.steps.widget(win.STEP_LABELS).isAncestorOf(win.title_le)
    # a part chosen in the Look step shows its settings; the rail button again brings the look back
    pid = win.spec["shots"][0]["id"]; win.select_part(pid); pump(app)
    assert insp.current() == "part"
    win.steps.reselected.emit(win.STEP_LOOK); pump(app)
    assert insp.current() == "look"
    win.show_step(win.STEP_MOVIE); pump(app)
    assert insp.current() == "part"  # the look page belongs to the Look step
    assert not errs, errs


def test_one_look_is_marked_and_a_change_makes_it_your_own(window):
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    cards = win.presets.cards
    win.presets.use_builtin("soft"); pump(app)
    assert cards[("look", "soft")].isChecked() and sum(t.isChecked() for t in cards.values()) == 1
    assert win.presets.now_lbl.isHidden() and win.bg_row.current() == "white"
    win.bg_row.btns["black"].click(); pump(app)  # the background row
    assert win.spec["style"]["bg"] == "#000000" and lk.style35(win.spec)["background"] == "black"
    assert not any(t.isChecked() for t in cards.values()) and not win.presets.now_lbl.isHidden()
    assert win.bg_row.current() == "black" and win.bg_row.name.text() == "Black"
    win.presets.use_builtin("glass"); pump(app)
    assert cards[("look", "glass")].isChecked() and win.bg_row.current() == "white"
    win.look35.outline.setCurrentIndex(win.look35.outline.findData("thick")); win.look35.outline.activated.emit(win.look35.outline.currentIndex())
    pump(app)
    assert lk.style35(win.spec)["outline"] == "thick" and not cards[("look", "glass")].isChecked()
    assert not errs, errs


def test_deleting_a_saved_look_asks_first(window, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_presets as gp
    p = win.presets; assert p.save("Mine") and ("mine", "Mine") in p.cards and p.none_lbl.isHidden()
    answers = []
    monkeypatch.setattr(p, "ask_delete", lambda name: answers.pop(0))
    answers.append(False); p.menu_for("Mine").actions()[0].trigger()
    assert "Mine" in gp.saved_presets() and not answers
    answers.append(True); p.menu_for("Mine").actions()[0].trigger()
    assert "Mine" not in gp.saved_presets() and ("mine", "Mine") not in p.cards and not p.none_lbl.isHidden()
    assert not errs, errs


def test_membrane_rows_follow_the_choice(window):
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    L35 = win.look35; f = L35.mem_form
    win.presets.use_builtin("soft"); pump(app)
    assert not f.isRowVisible(L35.glass_op) and not f.isRowVisible(L35.glass_line)
    win.presets.use_builtin("glass"); pump(app)
    assert f.isRowVisible(L35.glass_op) and f.isRowVisible(L35.glass_line)
    assert not errs, errs
