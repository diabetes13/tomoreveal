"""2026-12-17, a walk through every step of the window looking for looks bugs (the user: "look for other ui bugs and
looks issues"). Each test pins one thing the walk found."""
from PySide6 import QtCore, QtGui, QtWidgets

from tomoreveal import gui_tokens as tk
from tomoreveal import models as M
from test_model_box_and_colour_parts import _wait
from test_model_box_drag_and_zoom import _model_window
from test_models import pdb  # noqa: F401 (fixture)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def _ink(w, x=None, y=None):
    img = w.grab().toImage()
    return img.pixelColor(img.width() // 2 if x is None else x, img.height() // 2 if y is None else y).name()


def test_text_tool_buttons_have_the_design_look(window):
    """+ Add a part, + Add cut, the Draw tools, Layout boxes and Compact were drawn by the plain Qt style (grey
    gradient, square corners, the menu arrow over "cut"), beside the design's rounded buttons."""
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    add = win.gallery.button if hasattr(win, "gallery") else None
    from tomoreveal.gui_gallery import PartGallery
    add = add or win.findChildren(PartGallery)[0].button
    assert add.property("variant") == "tonal"
    assert _ink(add, 12) == tk.colour("secondary-container", False)  # (left of the text: the tonal fill)
    cut = win.cuts_panel.add_btn
    assert cut.sizeHint().width() - cut.fontMetrics().horizontalAdvance(cut.text()) >= 30  # (room for the arrow)
    sheet = app.styleSheet()
    assert "QToolButton {" in sheet and 'QToolButton[popupMode="2"]' in sheet and 'QToolButton[variant="tonal"]' in sheet
    win.set_theme("dark"); pump(app)
    assert _ink(add, 12) == tk.colour("secondary-container", True)
    win.set_theme("light"); pump(app)
    assert not errs, errs


def test_menu_buttons_have_one_arrow_and_close_buttons_an_icon():
    """"Structure ▾" and "Structures in focus ▾" showed two arrows once the menu arrow was drawn; the remove buttons
    of models and close-up items were "✕" letters, not the design's icons."""
    import pathlib
    import re
    src = "".join(p.read_text(encoding="utf-8") for p in pathlib.Path("tomoreveal").glob("gui*.py"))
    assert not re.search(r'setText\([^)]*(▾|\\u25be)', src)
    assert not re.search(r'QToolButton\(\); *\w+\.setText\("(✕|×|\\u2715)"\)', src)


def test_colour_swatches_keep_their_size(window):
    """The style sheet's minimum height for buttons made the 22 x 16 swatches of the Structures list 30 px high, cut
    off by their 36 px rows."""
    app, win, errs = window
    win.show(); win.show_step(win.STEP_STRUCTURES); pump(app)
    sw = [b for b in win.findChildren(QtWidgets.QPushButton) if b.isVisible() and b.toolTip() == "Choose the colour of this structure"]
    assert sw and all((b.width(), b.height()) == (22, 16) for b in sw)
    for b in sw:
        row = b.parentWidget()
        assert row.rect().contains(b.geometry()), (b.geometry(), row.rect())
    assert not errs, errs


def test_a_dropdown_in_a_flowing_row_shows_its_whole_text():
    """'as in the Structures step' showed as 'as in the Struc': a short drop-down in a row that goes on in a second
    line gets the width of its text, up to the whole line."""
    from tomoreveal.gui_widgets import flow_row
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    a = QtWidgets.QComboBox(); a.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon); a.setMinimumContentsLength(8)
    a.addItems(["membrane"]); b = QtWidgets.QComboBox(); b.setSizeAdjustPolicy(a.sizeAdjustPolicy()); b.setMinimumContentsLength(8)
    b.addItems(["short", "as in the Structures step, in every part"])
    row = flow_row(a, b); row.resize(330, 100); row.show(); pump(app)
    need = b.fontMetrics().horizontalAdvance("as in the Structures step, in every part")
    b.setCurrentIndex(1); pump(app)
    row.layout().setGeometry(QtCore.QRect(0, 0, 330, 100))
    assert b.width() >= need + 20 and b.x() == 0 and b.y() > a.y()  # (its own line, wide enough)
    assert row.layout().minimumSize().width() < need  # (the row still never widens its page)
    row.layout().setGeometry(QtCore.QRect(0, 0, 120, 100))
    try:
        assert b.width() <= 120
    finally:  # (a window left open would be walked by later tests)
        row.close(); row.deleteLater(); pump(app)


def test_a_reload_does_not_say_the_movie_is_ready_again(window):
    """Flipping the volume (or adding a model) ended with "Your movie is ready to play.", as if the files had just
    been opened."""
    app, win, errs = window
    win.show(); win.show_step(win.STEP_DATA); pump(app)
    win.flip_volume("x"); _wait(app, win)
    assert "ready to play" not in win.msg_lbl.text()
    assert not errs, errs


def test_the_model_pages_fit_and_the_chains_table_shows_every_chain(window, pdb, monkeypatch):  # noqa: F811
    """The Chains table scrolled both ways in a 205 px column (the third column cut to one letter), and a model's
    zoom-in with its push-in needed 397 px of the inspector."""
    from tomoreveal.gui_fold import Fold, Section
    app, win, errs = window
    mid, key = _model_window(app, win, pdb, monkeypatch)
    room = 360 - app.style().pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent)

    def width(page_key):
        for f in win.inspector.findChildren(Fold):
            if f.isVisible():
                f.button.setChecked(True)
        for s in win.inspector.findChildren(Section):
            s.set_open(True, remember=False)
        pump(app, 30)
        return win.inspector.pages[page_key]["page"].minimumSizeHint().width()
    win.select_structure(key); pump(app, 30)
    assert width("structure") <= room
    tab = win._chain_table
    assert not tab.horizontalScrollBar().isVisible() and not tab.verticalScrollBar().isVisible()
    assert tab.viewport().height() >= sum(tab.rowHeight(i) for i in range(tab.rowCount()))
    win.editor.zoom_to_model(mid, None); pump(app)
    pid = [p for p in win.spec["shots"] if p.get("swap")][0]["id"]
    win.select_part(pid); win.parts_panel.open(pid); pump(app, 30)
    assert width("part") <= room
    assert M.find(win.spec, mid) is not None and not errs, errs


def test_the_codec_row_wraps_instead_of_cutting_its_text(window):
    app, win, errs = window
    win.resize(1280, 720); win.show(); win.show_step(win.STEP_MAKE); pump(app, 30)
    cb = win.export.codec_cb
    need = cb.fontMetrics().horizontalAdvance("H.264 (plays everywhere)")
    assert cb.sizeHint().width() >= need + 20
    assert QtGui.QFontMetrics(cb.font()).horizontalAdvance(cb.currentText()) <= need and not errs, errs


def test_tick_boxes_and_radio_buttons_show_on_the_dark_window(window):
    """Fusion drew an unticked box near-black on the dark window ("Return to the overview at the end" showed no box);
    the style sheet now draws the boxes in the design's outline colour, ticks in the primary colour."""
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    for dark in (True, False):
        win.set_theme("dark" if dark else "light"); pump(app)
        for w in (QtWidgets.QCheckBox("not ticked"), QtWidgets.QRadioButton("not chosen")):
            w.setParent(win.inspector.parentWidget()); w.move(0, 0); w.show(); pump(app)
            img = w.grab().toImage(); ring = QtGui.QColor(tk.colour("on-surface-variant", dark))
            near = [img.pixelColor(x, y) for x in range(18) for y in range(img.height())
                    if max(abs(img.pixelColor(x, y).red() - ring.red()), abs(img.pixelColor(x, y).green() - ring.green()),
                           abs(img.pixelColor(x, y).blue() - ring.blue())) <= 24]
            assert len(near) >= 12, (dark, type(w).__name__, len(near))
            w.deleteLater()
    from tomoreveal.gui_theme import check_image
    assert check_image("#123456").endswith("tick-123456.png")
    assert not errs, errs


def test_a_problem_written_as_a_sentence_reads_well_in_the_parts_list(window):
    """A new camera path said "Choose the structure the camera should follow., so it is left out"."""
    from tomoreveal import storyboard as sb
    app, win, errs = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    p = sb.new_part("path"); win.editor.insert(p); pump(app, 30)
    why = win.parts_panel._reason(win.parts_panel.part(p["id"]))
    assert why and ".," not in why and "left out" in why, why
    assert not errs, errs
