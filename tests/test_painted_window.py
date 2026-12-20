"""PLAN-looks Phase 8: the Painted look in the window: its rows on the Look page, families grouped when it is chosen,
and a structure's colour family (with its hue from a colour wheel)."""
import tomoreveal.gui_paint as gp
from tomoreveal import look as lk

from test_tidy_panels import window  # noqa: F401 (fixture)


def test_the_painted_rows_and_colour_families(window, monkeypatch):
    from test_tidy_panels import pump
    app, win, errs = window
    win.show_step(win.STEP_LOOK); pump(app)
    win.look_secs["depth"][0].set_open(True, remember=False)
    page = win.inspector.pages["look"]["page"]; rows = win.look35.paint
    win.look35.choose("soft"); pump(app)
    assert not rows.texture.isVisibleTo(page) and not rows.group.isVisibleTo(page)
    win.look35.choose("painted"); pump(app)
    L = lk.style35(win.spec)
    assert L["families"], "choosing Painted groups the structures"
    assert rows.texture.isVisibleTo(page) and rows.group.isVisibleTo(page) and rows.cool.isVisibleTo(page)
    assert rows.texture.s.value() == 35 and rows.wet.s.value() == 50 and rows.motion.currentData() == "stuck"
    rows.texture.s.setValue(60); pump(app)
    rows.motion.setCurrentIndex(rows.motion.findData("flicker")); rows.motion.activated.emit(rows.motion.currentIndex())
    L = lk.style35(win.spec)
    assert L["granulation"] == 0.6 and L["texture_motion"] == "flicker" and L["preset"] == "custom"
    # a structure's family (Structures step), by hand, with its own hue
    win.show_step(win.STEP_STRUCTURES); key = next(iter(win._grid_rows)); win.select_structure(key); pump(app)
    cb, hue = win._family_cb[key][:2]
    cb.setCurrentIndex(cb.findData("filaments")); cb.activated.emit(cb.currentIndex()); pump(app)
    assert lk.family_of(win.spec, key) == "filaments"
    monkeypatch.setattr(gp, "ask_hue", lambda w, h: 100.0)
    hue.click(); pump(app)
    assert lk.style35(win.spec)["families"]["filaments"]["hue"] == 100.0
    rows.group.click(); pump(app)  # Group automatically keeps a family chosen by hand
    assert lk.family_of(win.spec, key) == "filaments"
    win.look35.choose("soft"); pump(app)  # the families stay with the project, Soft does not use them
    assert lk.style35(win.spec)["families"] and not rows.texture.isVisibleTo(page)
    win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
    assert not win._family_cb[key][0].isVisible()
    assert not errs
