"""2026-12-15 (the user's wish): the close-up's "cross-section sweep" effect is offered no more (a moving cut does it);
a part that already has it keeps it, shown as "(old)", and plays as before."""
from tomoreveal import storyboard as sb
from tomoreveal.gui_movie import EFFECTS, OLD_SECTION
from test_tidy_panels import window, pump  # noqa: F401 (fixture)


def _effect_texts(win):
    """The items of the open close-up's Object effect list (it may sit in a folded section)."""
    from PySide6 import QtWidgets
    lists = [{cb.itemText(i) for i in range(cb.count())} for cb in win.findChildren(QtWidgets.QComboBox)]
    lists = [t for t in lists if "grow in" in t]
    assert len(lists) == 1, lists
    return lists[0]


def test_the_sweep_is_not_offered_but_old_parts_keep_it(window):
    app, win, errs = window
    assert "section" not in [v for _t, v in EFFECTS]
    ds = win.st.ds
    target = sb.make_target([(ds.key_of(2), None)])
    old = sb.new_part("focus", target=target, effect=dict(kind="section"))
    new = sb.new_part("focus", target=target)
    win.editor.insert(old); win.editor.insert(new); win.build_controls(); pump(app)
    win.show_step(win.STEP_MOVIE)
    win.select_part(new["id"]); pump(app, 30)
    texts = _effect_texts(win)
    assert not any("cross-section" in t for t in texts)
    win.select_part(old["id"]); pump(app, 30)
    assert OLD_SECTION[0] in _effect_texts(win)
    assert next(p for p in win.spec["shots"] if p["id"] == old["id"])["effect"]["kind"] == "section"
    assert not errs, errs
