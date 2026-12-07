"""PLAN-3.7 Phase 5 in the window: reordering structures (menu, Sort, Alt+↑), selecting several, removing them and
bringing them back, the legend's own order, and a part's own label places (user's answers: select rows first; every
label)."""
from PySide6 import QtCore, QtGui, QtWidgets

from tomoreveal import gui_structures as gs
from tomoreveal import overlays as ov
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def act(menu, text):
    """Trigger the menu entry whose text starts with `text` (also in submenus)."""
    for a in menu.actions():
        if a.menu() is not None:
            if act(a.menu(), text):
                return True
        elif a.text().split("\t")[0].startswith(text):
            a.trigger(); return True
    return False


def order(win):
    return list(win._grid_rows)


def wait_job(app, win):
    if win.worker is not None and win.worker.isRunning():
        loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
    pump(app, 30)


def test_move_and_sort_from_the_menu_is_one_undo_step_each(window):
    app, win, errs = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    first = order(win); k = first[2]
    assert act(gs.menu_for(win, k), "Move to top"); pump(app)
    assert order(win) == [k] + first[:2] + first[3:] and win.spec["order"] == order(win)
    assert [c["key"] for c in win.listed_structures()] == order(win)
    assert act(gs.menu_for(win, k), "Move down"); pump(app)
    assert order(win)[1] == k
    win.editor.undo(); pump(app)
    assert order(win)[0] == k
    win.editor.undo(); pump(app)
    assert order(win) == first and "order" not in win.spec  # back to the file's order: no setting at all
    assert act(gs.menu_for(win, k), "by name"); pump(app)
    names = [win.spec["classes"][x]["name"].lower() for x in order(win)]
    assert names == sorted(names)
    menu = gs.menu_for(win, order(win)[0])
    assert not next(a for a in menu.actions() if a.text().startswith("Move up")).isEnabled()
    assert not errs, errs


def test_alt_up_moves_the_selected_structure(window):
    app, win, errs = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    first = order(win); win._grid_rows[first[1]]["w"].clicked.emit(); pump(app)
    sc = next(s for s in win.findChildren(QtGui.QShortcut) if s.key().toString() == "Alt+Up")
    sc.activated.emit(); pump(app)
    assert order(win)[0] == first[1]
    assert not errs, errs


def test_several_selected_are_removed_together_and_come_back(window, monkeypatch):
    app, win, errs = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    ks = order(win); a, b = ks[1], ks[3]
    win._grid_rows[a]["w"].clicked.emit(); pump(app)
    monkeypatch.setattr(QtWidgets.QApplication, "keyboardModifiers", staticmethod(lambda: QtCore.Qt.ControlModifier))
    win._grid_rows[b]["w"].clicked.emit(); pump(app)
    monkeypatch.setattr(QtWidgets.QApplication, "keyboardModifiers", staticmethod(lambda: QtCore.Qt.NoModifier))
    assert win.sel_structs == {a, b}
    asked = []
    monkeypatch.setattr(gs, "ask_remove", lambda w, names, uses: (asked.append((names, uses)), True)[1])
    menu = gs.menu_for(win, a)
    assert act(menu, "Remove 2 structures"); pump(app)
    assert asked and len(asked[0][0]) == 2
    assert win.spec["removed"] == [a, b] and order(win) == [ks[0], ks[2]]
    ids = {c["key"]: c["id"] for c in win.info["structures"]}
    assert ids[a] not in win.st.ren.actors and ids[a] not in win.st.ds.meshes
    assert win._removed_head.text() == "Removed (2)"
    assert all(c["key"] not in (a, b) for c in win.listed_structures(mesh_only=True))
    win._removed_buttons[b].click(); wait_job(app, win)
    assert win.spec["removed"] == [a] and ids[b] in win.st.ds.meshes and b in order(win)
    win.editor.undo(); pump(app)  # undo Bring back: removed again at once
    assert win.spec["removed"] == [a, b] and ids[b] not in win.st.ds.meshes
    win.editor.undo(); wait_job(app, win)  # undo the removal: both back, with surfaces
    assert "removed" not in win.spec and ids[a] in win.st.ds.meshes and ids[b] in win.st.ds.meshes
    assert order(win) == ks
    assert not errs, errs


def test_the_removal_lists_what_uses_the_structure(window):
    app, win, errs = window
    k = order(win)[1]
    win.add_focus({"class": k}, "close"); pump(app)
    win.spec.setdefault("annotations", []).append(dict(id="a1", kind="arrow", text="pore",
                                                       anchor=dict(xyz=[10, 10, 5], structure=k, component=None)))
    uses = gs.uses_of(win, [k])
    assert any("stays in the timeline but is skipped" in u for u in uses)
    assert any(u.startswith('Arrow "pore"') for u in uses)
    assert not errs, errs


def test_legend_order_of_its_own_and_left_out(window):
    app, win, errs = window
    win.show_step(win.STEP_LABELS); win.select_label(("item", "legend")); pump(app)
    oc = win.overlay_controls
    assert oc.leg_order.currentData() == "structures" and not oc.leg_up.isEnabled()
    oc.leg_order.setCurrentIndex(1); oc.leg_order.activated.emit(1); pump(app)
    keys = ov.overlay_settings(win.spec)["legend"]["own_order"]
    assert keys == [c["key"] for c in win.listed_structures(mesh_only=True)]
    oc.leg_list.setCurrentRow(2); oc.leg_up.click(); pump(app)
    new = ov.overlay_settings(win.spec)["legend"]["own_order"]
    assert new[1] == keys[2] and new[2] == keys[1] and oc.leg_list.currentRow() == 1
    oc.leg_list.item(0).setCheckState(QtCore.Qt.Unchecked); pump(app)
    assert ov.overlay_settings(win.spec)["legend"]["left_out"] == [new[0]]
    assert not errs, errs


def test_a_part_gets_its_own_label_place(window):
    app, win, errs = window
    p3 = win.spec["shots"][2]; win.select_part(p3["id"]); pump(app)
    win.show_step(win.STEP_LABELS); win.select_label(("item", "scale_bar")); pump(app)
    oc = win.overlay_controls; movie = dict(ov.overlay_settings(win.spec)["scale_bar"])
    assert oc.scope.model().item(1).isEnabled() and oc.scope.itemText(1).startswith("this part (3 ")
    oc.scope.setCurrentIndex(1); oc.scope.activated.emit(1); pump(app)
    pl = oc.place["scale_bar"]; j = pl.findData("top-left"); pl.setCurrentIndex(j); pl.activated.emit(j); pump(app)
    assert p3["overlay_place"]["scale_bar"]["anchor"] == "top-left"
    assert ov.overlay_settings(win.spec)["scale_bar"] == movie  # the movie's place is unchanged
    assert oc.own_row.isVisible() and "Part 3" in oc.own_lbl.text()
    win.prev.overlay.update("scale_bar", size=2.0)  # a drag in the picture: the part's too
    assert p3["overlay_place"]["scale_bar"]["size"] == 2.0 and ov.overlay_settings(win.spec)["scale_bar"]["size"] == movie["size"]
    oc.own_btn.click(); pump(app)
    assert "overlay_place" not in p3
    oc.scope.setCurrentIndex(0); oc.scope.activated.emit(0); pump(app)
    pl.setCurrentIndex(j); pl.activated.emit(j); pump(app)
    assert ov.overlay_settings(win.spec)["scale_bar"]["anchor"] == "top-left" and "overlay_place" not in p3
    assert not errs, errs
