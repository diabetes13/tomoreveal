"""PLAN-looks stage B, found in the window on a real session (2026-12-21): the cross-section part's name, its
depth value readable, the four fill methods in clearly different colours, a fill without a parent in a colour
that shows, a long message never under its button, and "Making the fills ..." gone once they are made."""
import numpy as np
import pytest

from tomoreveal import fills as F, parts, section as sec
from tomoreveal.gui_tokens import colour

QtCore = pytest.importorskip("PySide6.QtCore")
import tomoreveal.gui_fills as gf  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def _rgb(h):
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def test_a_cross_section_part_is_named_so():
    p = parts.new_part("hold"); p["section"] = {"on": True, "cut": "c1", "depth": 30}
    assert parts.part_name(p) == "Cross-section"
    assert parts.part_name(parts.new_part("hold")) == "Hold"


@pytest.mark.parametrize("dark", [False, True])
def test_the_fill_methods_have_clearly_different_colours(dark):
    cs = [_rgb(colour(gf.METHOD_TOKENS[k], dark)) for k in ("closed", "slices", "bridge", "surrounded")]
    for i in range(len(cs)):
        for j in range(i + 1, len(cs)):
            assert np.abs(cs[i] - cs[j]).max() >= 60, (i, j)


def test_a_fill_without_a_parent_has_a_colour_that_shows():
    spec = {"classes": {}}
    c = _rgb(F.colour_of(spec, {"source": {"kind": "points"}}))
    assert c.max() - c.min() >= 40, "not a grey"
    assert c.mean() < 215, "not nearly white"


def test_long_messages_with_a_button_and_the_fill_message(window, monkeypatch, tmp_path):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    snack = win.snack if hasattr(win, "snack") else win.msg_lbl.parentWidget()
    win.say(F.Leak().args[0], "err", ("Close gaps up to 30 nm", lambda: None)); pump(app)
    lab, act = snack.label.geometry(), snack.action.geometry()
    assert not lab.intersects(act), (lab, act)
    assert snack.label.heightForWidth(lab.width()) <= lab.height() + 1, "every line of the message shows"
    # the fills are made in the thread; the message goes when they are ready
    ves = next(c["key"] for c in win.st.ds.classes.values() if c["name"] == "vesicles")
    monkeypatch.setattr(gf, "ask_inside", lambda w, ch, st: {"keys": [ves], "method": "auto", "bridge_nm": 16.0})
    win.show_step(win.STEP_STRUCTURES); pump(app); win.st.ren._fill_masks = {} if hasattr(win.st.ren, "_fill_masks") else None
    gf.add_inside(win); pump(app)
    for _ in range(6):
        gf.wait(win); pump(app); win.prev_timer.stop(); win.do_preview(); pump(app)
        if not getattr(win.st.ren, "fills_pending", None) and getattr(win, "_fill_thread", None) is None:
            break
    assert not (snack.isVisible() and "Making the fills" in snack.label.text())
    # the cross-section's depth: its number fits its box
    win.show_step(win.STEP_MOVIE); pump(app); win.editor.add_section(); pump(app)
    pid = next(p["id"] for p in win.spec["shots"] if sec.section_of(p)); win.select_part(pid); pump(app)
    row = win.parts_panel._section_depth; lab = row.lab
    assert lab.fontMetrics().horizontalAdvance(lab.text()) + 6 <= lab.width(), lab.text()
    assert not errors


def test_deleting_a_fill_with_its_own_button_and_undo(window, monkeypatch, tmp_path):
    """The user's crash (2026-12-21): Delete this fill rebuilt the page that holds the button while its click ran."""
    import gc
    from PySide6 import QtWidgets as QtW
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    ves = next(c["key"] for c in win.st.ds.classes.values() if c["name"] == "vesicles")
    monkeypatch.setattr(gf, "ask_inside", lambda w, ch, st: {"keys": [ves], "method": "auto", "bridge_nm": 16.0})
    win.show_step(win.STEP_STRUCTURES); pump(app)
    for _ in range(2):
        gf.add_inside(win); pump(app); gf.wait(win); pump(app)
        assert win.inspector.current() == "fill"
        rm = next(b for b in win.fill_settings.findChildren(QtW.QPushButton) if b.text() == "Delete this fill" and not b.isHidden())
        seen = []  # a slot after the page's own: is the clicked button still alive, held by the page?
        rm.clicked.connect(lambda *_: (gc.collect(), seen.append(rm.parent() is not None)))
        rm.click(); gc.collect(); pump(app)
        assert seen == [True], "the button was taken out of its page (and freed) while its click ran"
        assert not F.fills_of(win.spec)
        win.editor.undo(); pump(app); assert len(F.fills_of(win.spec)) == 1
        win.editor.redo(); pump(app); assert not F.fills_of(win.spec)
    assert not errors
