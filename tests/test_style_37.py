"""3.7 phase 5: the look of the window (PLAN-3.7; design guide-5 "Building it in Qt", level 1): one source for the
values (gui_tokens), one application style sheet and a palette built from it, variants as properties, icons drawn
in the colours of the theme (no ⚙ ⋮ ✕ glyphs on buttons)."""
from PySide6 import QtGui, QtWidgets

from tomoreveal import gui_tokens as tk
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

GLYPHS = {"✕", "⋮", "⚙", "🎨", "▾", "⋯", "⋮"}


def test_tokens_palette_and_style_sheet(window):
    app, win, errs = window
    assert len(tk.COLOURS["light"]) == len(tk.COLOURS["dark"]) >= 60 and tk.CORNER["corner-md"] == 12
    for theme, dark in (("dark", True), ("light", False)):
        win.set_theme(theme); pump(app)
        pal = app.palette()
        assert pal.color(QtGui.QPalette.Window).name() == tk.colour("surface-container", dark)
        assert pal.color(QtGui.QPalette.Highlight).name() == tk.colour("primary", dark)
        assert pal.color(QtGui.QPalette.Base).name() == tk.colour("surface", dark)
        sheet = app.styleSheet()
        assert tk.colour("primary", dark) in sheet and tk.colour("stage", dark) in sheet and "%(" not in sheet
    assert not errs, errs


def test_variants_icons_and_no_glyph_buttons(window):
    app, win, errs = window
    win.show_step(win.STEP_MAKE); pump(app)
    assert win.go_btn.property("variant") == "filled" and win.go_btn.property("hero") is True and win.go_btn.height() >= 50
    assert win.steps.next_btn.property("variant") in ("tonal", None)  # (no Next in the last step)
    assert win.app_bar.make.property("variant") == "filled"
    assert all(not b.icon().isNull() for b in win.steps.buttons)  # the rail
    for b, name in ((win.app_bar.undo, "Undo"), (win.app_bar.redo, "Redo")):
        assert not b.icon().isNull() and b.text() == "" and b.accessibleName() == name and b.toolTip()
    for i in range(win.steps.count()):
        win.show_step(i); pump(app, 3)
        bad = [b for b in win.findChildren(QtWidgets.QAbstractButton) if b.isVisibleTo(win) and b.text().strip() in GLYPHS]
        assert not bad, [(type(b).__name__, b.text(), b.toolTip()) for b in bad]
    assert not errs, errs


def test_icons_follow_the_theme(window):
    app, win, errs = window

    def colour_of(btn):
        img = btn.icon().pixmap(24, 24).toImage()
        seen = [img.pixelColor(x, y) for x in range(img.width()) for y in range(img.height())]
        ink = [c for c in seen if c.alpha() > 200]
        return ink[len(ink) // 2] if ink else None

    def near(c, hexc):
        t = QtGui.QColor(hexc)
        return c is not None and max(abs(c.red() - t.red()), abs(c.green() - t.green()), abs(c.blue() - t.blue())) <= 2
    b = win.steps.buttons[win.STEP_LOOK]
    win.set_theme("light"); pump(app); light = colour_of(b)
    win.set_theme("dark"); pump(app); dark = colour_of(b)
    assert near(light, tk.colour("on-surface-variant", False)) and near(dark, tk.colour("on-surface-variant", True))
    win.set_theme("light"); pump(app)
    t = win.purposes.tiles["talk"]; assert t.corner() == 16
    t.setDown(True); assert t.corner() == 8  # the pressed corner (design)
    t.setDown(False)
    assert not errs, errs
