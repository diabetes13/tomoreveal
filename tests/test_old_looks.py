"""2026-12-23, the user: "yeah remove them": three looks that were near copies of others are no longer offered. Older
projects, parts and saved looks that use one still open and are drawn as before."""
import pytest

from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

OLD = ["ceramic_glass", "illustration", "tomogram"]


def test_the_old_looks_are_not_offered_but_keep_their_settings():
    assert [k for _, k in lk.OLD_LOOKS] == OLD
    assert not set(OLD) & ({k for _, k in lk.LOOKS} | {k for _, ks in lk.LOOK_GROUPS for k in ks})
    for k in OLD:
        spec = {}; lk.apply_look(spec, k); L = lk.style35(spec)
        assert L["preset"] == k and all(L[n] == v for n, v in lk.LOOK_PRESETS[k].items())
    for k in OLD[:2]:
        assert sb.part_look({"look": {"style": k}}) == {"style": k}


@pytest.mark.parametrize("key", OLD)
def test_a_movie_with_an_old_look_says_so_in_the_gallery(window, key):  # noqa: F811
    app, win, errs = window
    assert ("look", key) not in win.presets.cards
    lk.apply_look(win.spec, key); before = dict(lk.style35(win.spec)); win.build_controls(); pump(app)
    name = dict((d, t) for t, d in lk.OLD_LOOKS)[key]
    assert name in win.presets.now_lbl.text() and not win.presets.now_lbl.isHidden()
    assert lk.style35(win.spec) == before and not any(t.isChecked() for t in win.presets.cards.values())
    win.presets.use_builtin("soft"); pump(app)
    assert win.presets.now_lbl.isHidden() and win.presets.cards[("look", "soft")].isChecked()
    assert not errs, errs


def _style_box(win):
    from PySide6 import QtWidgets as QtW
    return next(c for c in win.findChildren(QtW.QComboBox) if c.toolTip().startswith("A whole look for this part only"))


def test_a_part_offers_an_old_look_only_where_it_uses_it(window):  # noqa: F811
    app, win, errs = window
    win.show_step(win.STEP_MOVIE); a, b = [p["id"] for p in win.spec["shots"]][:2]
    win.parts_panel.set(a, "look", {"style": "illustration"}, rebuild=True); pump(app)
    win.select_part(a); pump(app); box = _style_box(win)
    assert box.currentText() == "Illustration" and box.findText("Ceramic with see-through membranes") < 0
    box.activated.emit(box.findText("Cel shading")); pump(app)  # the index still means the look shown
    assert win.parts_panel.part(a)["look"]["style"] == "cel"
    win.select_part(b); pump(app)
    assert _style_box(win).findText("Illustration") < 0 and not errs, errs
