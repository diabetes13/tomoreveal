"""2026-12-13: search (Edit ▸ Find…, Ctrl+F, the app bar's field): parts, structures, cuts, commands and settings."""
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtWidgets  # noqa: E402

from tomoreveal import gui_search  # noqa: E402
from test_tidy_panels import pump, window  # noqa: E402,F401 (fixture)


def titles(hits):
    return [h.title for h in hits]


def test_finds_things_commands_and_settings(window):
    app, win, errs = window
    assert gui_search.results(win, "") == []
    name = win.spec["classes"][next(iter(win.spec["classes"]))]["name"]
    hits = gui_search.results(win, name[:4])
    assert any(h.kind == "Structure" and h.title == name for h in hits)
    assert any(h.kind == "Command" and h.title == "Photo mode" for h in gui_search.results(win, "photo"))
    assert any(h.kind == "Part" for h in gui_search.results(win, "part 2"))
    assert any(h.kind == "Cut" for h in gui_search.results(win, "clip"))
    bright = [h for h in gui_search.results(win, "brightness") if h.kind == "Setting"]
    assert bright and "Look" in bright[0].detail
    # review 2026-12-13: the structures' "Colour brightness" is not a second "Brightness" (the light's), and a greyed
    # out setting comes after one that can be changed
    assert bright[0].title == "Colour brightness" and not bright[0].off
    assert [h.title for h in bright].count("Brightness") <= 1
    offs = [h.off for h in bright]; assert offs == sorted(offs)
    assert all("greyed out now" in h.detail for h in bright if h.off)
    assert gui_search.results(win, "zzqx nothing") == []
    assert not errs, errs


def test_choosing_a_setting_opens_it(window, monkeypatch):
    app, win, errs = window
    monkeypatch.setattr(gui_search, "FLASH_MS", 60_000)  # (on a busy computer the highlight was over before the look)
    win.show_step(win.STEP_DATA); pump(app)
    h = next(h for h in gui_search.results(win, "colour strength") if h.kind == "Setting")
    h.go(); pump(app)
    assert win.steps.currentIndex() == win.STEP_LOOK and win.inspector.current() == "look"
    from PySide6 import QtWidgets
    s = win.look35.strength.s; w = next((x for x in s.parentWidget().findChildren(QtWidgets.QWidget) if x.property("tomoreveal_flash")), s)
    assert w.isVisibleTo(win) and w.property("tomoreveal_flash")
    h = next(h for h in gui_search.results(win, "part 2") if h.kind == "Part"); h.go(); pump(app)
    assert win.steps.currentIndex() == win.STEP_MOVIE and win.selected_part == win.spec["shots"][1]["id"]
    assert not errs, errs


def test_the_field_and_ctrl_f(window):
    app, win, errs = window
    box = win.search
    assert win.app_bar.isAncestorOf(box) and win.find_act.shortcut().toString() == "Ctrl+F"
    win.find_act.trigger(); pump(app)
    box.setText("look"); box.refresh(); pump(app)
    assert box.list.count() >= 1 and box.hits
    first = box.hits[0]
    box.choose(); pump(app)
    assert box.text() == "" and not box.list.isVisible() and first.title in win._msg[0]
    box.setText("zzqx"); box.refresh()
    assert box.list.item(0).text().startswith("Nothing found")
    assert not errs, errs
