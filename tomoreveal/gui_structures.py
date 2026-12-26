"""PLAN-3.7 Phase 5 in the window (R17, R21): one order for the structures, selecting several, removing structures from
the project and bringing them back. The settings: spec["order"] (structure keys, the rest after them by number) and
spec["removed"] (keys; the files are never changed). Every change is one undo step (`win.editor.record`)."""
from PySide6 import QtCore as QtC
from PySide6 import QtGui as QtG
from PySide6 import QtWidgets as QtW

from .gui_theme import DIM
from .gui_widgets import run_menu

SORTS = (("by name", "name"), ("by size", "size"), ("as in the file", "file"))


def listed(win, mesh_only=False):
    """The structures the window lists (panel, menus, close-ups, legend lists): in the structures' order, without the
    removed ones. mesh_only: only those with a surface (as the lists of things to show have always been)."""
    structs = (win.info or {}).get("structures", []) if win.spec is not None else []
    gone = set(win.spec.get("removed") or []) if win.spec is not None else set()
    rank = {kk: i for i, kk in enumerate((win.spec or {}).get("order") or [])}
    out = [c for c in structs if c["key"] not in gone and (c.get("mesh") or not mesh_only)]
    return sorted(out, key=lambda c: (rank.get(c["key"], len(rank)), c["id"]))


def removed(win):
    """The removed structures that are loaded: [(key, name)], in the order they were removed."""
    have = {c["key"]: c for c in (win.info or {}).get("structures", [])}
    return [(kk, ((win.spec or {}).get("classes", {}).get(kk) or {}).get("name") or have[kk]["name"])
            for kk in (win.spec or {}).get("removed") or [] if kk in have]


def moved(order, chosen, how):
    """The order (keys) with the chosen keys moved: "up" / "down" one place (as a group, keeping their order), "top" or
    "bottom"."""
    chosen = [k for k in order if k in set(chosen)]
    if not chosen:
        return list(order)
    rest = [k for k in order if k not in set(chosen)]
    if how == "top":
        return chosen + rest
    if how == "bottom":
        return rest + chosen
    out = list(order); step = -1 if how == "up" else 1
    for k in (chosen if how == "up" else chosen[::-1]):
        i = out.index(k); j = i + step
        if 0 <= j < len(out) and out[j] not in chosen:
            out[i], out[j] = out[j], out[i]
    return out


def _set_order(win, order):
    """Store a new order (all listed keys); one undo step. The order as in the file is no setting at all."""
    file_order = [c["key"] for c in sorted((win.info or {}).get("structures", []), key=lambda c: c["id"])]
    if [k for k in file_order if k in order] == order:
        win.spec.pop("order", None)
    else:
        win.spec["order"] = list(order)
    win.editor.record(); win.build_controls(); win.schedule(0)


def chosen(win, k):
    """The structures a menu entry acts on: the selected ones when the clicked one is among them, else the clicked."""
    order = [c["key"] for c in listed(win)]  # (as listed: a set has no order, and Move up looked at its first)
    sel = sorted((kk for kk in win.sel_structs if kk in win._grid_rows), key=lambda kk: order.index(kk) if kk in order else len(order))
    return sel if k in sel else [k]


def move(win, keys, how):
    if win.spec is None or not win._can_edit():
        return
    order = [c["key"] for c in listed(win)]
    new = moved(order, keys, how)
    if new != order:
        _set_order(win, new)


def sort(win, by):
    if win.spec is None or not win._can_edit():
        return
    structs = listed(win)
    if by == "name":
        structs = sorted(structs, key=lambda c: ((win.spec["classes"].get(c["key"]) or {}).get("name", c["name"]).lower(), c["id"]))
    elif by == "size":
        structs = sorted(structs, key=lambda c: (-int(c.get("voxels") or 0), c["id"]))
    else:
        structs = sorted(structs, key=lambda c: c["id"])
    _set_order(win, [c["key"] for c in structs])


# ---- removing (5.3, R21) ----
def uses_of(win, keys):
    """What uses these structures, in plain words, for the removal dialog."""
    from . import parts as pt
    keys = set(keys); spec = win.spec; out = []
    for i, p in enumerate(spec.get("shots", []), 1):
        name = pt.part_name(p, spec, win.st.ds)
        if p.get("type") == "focus":
            its = [key for key, _ in pt.target_items(p.get("target"))]
            if its and all(key in keys for key in its):
                out.append(f'Part {i} "{name}" shows nothing else, so it stays in the timeline but is skipped.')
        elif p.get("type") == "path" and (p.get("source") or {}).get("kind", "follow") == "follow":
            if any(it.get("structure") in keys for it in (p.get("source") or {}).get("items") or []):
                out.append(f'Part {i} "{name}" keeps the camera line it worked out.')
    for a in spec.get("annotations") or []:
        anc = (a.get("pin") if a.get("kind") == "text" else a.get("anchor")) or {}
        if anc.get("structure") in keys:
            what = "Text" if a.get("kind") == "text" else "Arrow"
            label = (a.get("text") or "").strip().splitlines()[0][:30] if (a.get("text") or "").strip() else ""
            out.append(f'{what}{" " + chr(34) + label + chr(34) if label else ""} stays where it is (it no longer follows the structure).')
    return out


def ask_remove(win, names, uses):
    """The removal dialog: True to remove. Tests replace this function."""
    box = QtW.QMessageBox(win); box.setWindowTitle("Remove from this project"); box.setIcon(QtW.QMessageBox.Question)
    what = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    box.setText(f"Remove {what} from this project?")
    info = ("What uses them:\n" + "\n".join("• " + u for u in uses) + "\n\n") if uses else ""
    box.setInformativeText(info + "Your files are not changed. You can bring them back at any time (Structures step ▸ Removed).")
    yes = box.addButton("Remove", QtW.QMessageBox.AcceptRole); box.addButton("Cancel", QtW.QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is yes


def remove(win, keys):
    """Remove these structures from the project (one undo step): gone from every list, the legend and every part; no
    surface; arrows pinned to them stay at their spot."""
    if win.spec is None or not win._can_edit() or not keys:
        return False
    names = [(win.spec["classes"].get(k) or {}).get("name", k) for k in keys]
    if not ask_remove(win, names, uses_of(win, keys)):
        return False
    keys = set(keys)
    for a in win.spec.get("annotations") or []:
        anc = (a.get("pin") if a.get("kind") == "text" else a.get("anchor")) or {}
        if anc.get("structure") in keys:
            anc["structure"] = None; anc["component"] = None
    win.spec["removed"] = [k for k in win.spec.get("removed") or [] if k not in keys] + sorted(keys, key=list(win._grid_rows).index)
    win.sel_structs = set(); win.select_structure(None)
    sync_removed(win); win.editor.record(); win.build_controls(); win.schedule(0)
    win.say(f"Removed {len(keys)} structure{'s' if len(keys) > 1 else ''}. Bring back: Structures step ▸ Removed.", "ok")
    return True


def bring_back(win, key):
    if win.spec is None or not win._can_edit():
        return
    win.spec["removed"] = [k for k in win.spec.get("removed") or [] if k != key]
    if not win.spec["removed"]:
        del win.spec["removed"]
    win.editor.record(); sync_removed(win); win.build_controls(); win.schedule(0)


def sync_removed(win):
    """The surfaces in step with spec["removed"] (after a removal, Bring back, undo or opening a project): removed ones
    are dropped at once; brought-back ones are made again in the background."""
    st = win.st
    if win.spec is None or st.ds is None or not st.can_show:
        return
    need = st.set_removed(win.spec.get("removed") or [])
    if need and not win.busy:
        def build(log):
            out = None
            for key in need:
                out = st.build_structure(key, log=log, make_renderer=False)
            return out
        names = ", ".join((win.spec["classes"].get(k) or {}).get("name", k) for k in need)

        def back():
            win.spec["removed"] = [k for k in win.spec.get("removed") or [] if k not in need] + need; st.set_removed(win.spec["removed"])
        win.run_job(build, f"Bringing back {names} ...", back=back)


# ---- the Structures panel ----
def row_clicked(win, k):
    """A click on a row: alone, it selects (or unselects) that structure; Ctrl adds or takes it away; Shift selects
    from the last one clicked to this one."""
    mods = QtW.QApplication.keyboardModifiers(); order = list(win._grid_rows)
    if mods & QtC.Qt.ControlModifier:
        win.sel_structs ^= {k}; win._sel_anchor = k
        win.select_structure(k if k in win.sel_structs else next(iter(win.sel_structs), None), keep=True)
    elif mods & QtC.Qt.ShiftModifier and getattr(win, "_sel_anchor", None) in order:
        i, j = sorted((order.index(win._sel_anchor), order.index(k)))
        win.sel_structs = set(order[i:j + 1]); win.select_structure(k, keep=True)
    else:
        win._sel_anchor = k
        win.select_structure(None if win.selected_structure == k and win.sel_structs == {k} else k)


def row_renamed(win, k):
    """A double-click on a row: its settings, with the name ready to be typed over."""
    win._sel_anchor = k; win.select_structure(k)
    QtC.QTimer.singleShot(0, win, lambda: (win.sname_le.edit.setFocus(), win.sname_le.edit.selectAll()))


def ask_specks(win, start, note):
    """The smallest size to keep (voxels), or None. Tests replace this."""
    n, ok = QtW.QInputDialog.getInt(win, "Remove specks", note, start, 0, 100_000_000, 50)
    return n if ok else None


def speck_size(ds, keys):
    """A size to begin with (voxels): pieces so small that together they are under 2 % of each structure and yet are most
    of its pieces; at least 30."""
    import numpy as np
    out = []
    for key in keys:
        k = ds.id_of(key)
        if k is None or ds.classes[k].get("kind") == "model" or ds.bbox.get(k) is None or k not in ds._comp:
            continue  # (only structures already taken apart: it must not stop the window)
        n = np.sort(np.asarray(ds.components(k)[2][1:], float)); n = n[n > 0]
        if len(n) > 3:
            small = np.searchsorted(np.cumsum(n), 0.02 * n.sum()); out.append(float(n[min(small, len(n) - 1)]))
    return int(max(30, round(float(np.median(out)), -1))) if out else 30


def remove_specks(win):
    """Every structure's "Remove specks smaller than" at once; one Undo step."""
    from .overlays import voxel_size
    keys = [c["key"] for c in win.listed_structures() if not c.get("background") and c.get("kind") != "model"]
    if not keys or win.st.ds is None:
        return
    vox = voxel_size(win.spec, win.st.ds); n = speck_size(win.st.ds, keys)
    note = "Leave out every piece smaller than this many voxels, in all structures" + (
        f"\n(1000 voxels are {1000 * (vox / 10.0) ** 3:,.0f} nm\u00b3 here). 0 keeps everything." if vox else ".\n0 keeps everything.")
    import tomoreveal.gui_structures as me
    n = me.ask_specks(win, n, note)
    if n is None:
        return
    for key in keys:
        win.spec["classes"].setdefault(key, {})["min_object_voxels"] = int(n)
    win.editor.commit(); win.apply_params()
    win.say(f"Pieces smaller than {n:,} voxels are left out of {len(keys)} structures." if n else "Every piece is shown again.", "ok",
            ("Undo", lambda: win.editor.undo()))


def clear_colours(win):
    """Every structure gets the next colour of common.CLEAR_COLOURS, in the window's order; one Undo step."""
    from .common import CLEAR_COLOURS
    keys = [c["key"] for c in win.listed_structures() if not c.get("background")]
    for i, k in enumerate(keys):
        win.spec["classes"].setdefault(k, {})["color"] = CLEAR_COLOURS[i % len(CLEAR_COLOURS)]
    win.editor.commit()
    n, good = len(keys), 9  # (measured: from the tenth on some are close to others, most of all for colour-blind readers)
    win.say(f"{n} structure{'s have new colours that are' if n != 1 else ' has a new colour that is'} easy to tell apart, also for colour-blind readers." if n <= good else
            f"{n} structures have new colours. The first {good} are easy to tell apart, also for colour-blind readers; for the others use labels, or hide some.", "ok", ("Undo", lambda: win.editor.undo()))


def menu_for(win, k):
    """The right-click menu of a structure's row (built here so tests can trigger its actions)."""
    row = win._grid_rows.get(k)
    m = QtW.QMenu(win); m.setToolTipsVisible(True)
    if row is None:
        return m
    keys = chosen(win, k); several = len(keys) > 1
    m.addAction("Settings", lambda: win.select_structure(k))
    a = m.addAction("Zoom into it" if str(k).startswith("model:") else "Add close-up", lambda: win._struct_closeup(k)); a.setEnabled(row["mesh"])
    from . import gui_fills  # 2026-12-23: one click, without the dialog
    a = m.addAction("Fill inside", lambda: gui_fills.add_one(win, k)); a.setEnabled(row["mesh"])
    a.setToolTip("Fill the space inside this structure with a soft see-through colour, for illustration. An open shape is "
                 "closed where the segmentation ends.")
    m.addAction("Choose colour...", lambda: win.pick_color(k))
    m.addSeparator()
    order = list(win._grid_rows); first, last = order.index(keys[0]) == 0, order.index(keys[-1]) == len(order) - 1
    for text, how, sc, off in (("Move up", "up", "Alt+↑", first), ("Move down", "down", "Alt+↓", last),
                               ("Move to top", "top", "", first), ("Move to bottom", "bottom", "", last)):
        a = m.addAction(text + ("\t" + sc if sc else ""), lambda how=how: move(win, keys, how)); a.setEnabled(not off)
        a.setToolTip("Lists, menus and the legend follow this order; the picture is not changed")
    a = m.addAction("Give all clear colours", lambda: clear_colours(win))
    a.setToolTip("New colours for every structure that are easy to tell apart, also for colour-blind readers. Undo brings yours back.")
    a = m.addAction("Remove specks everywhere...", lambda: remove_specks(win))
    a.setToolTip("Leave the small pieces of every structure out of the movie at once. Your files are not changed; 0 brings them back.")
    sub = m.addMenu("Sort all"); sub.setToolTipsVisible(True)
    for text, by in SORTS:
        a = sub.addAction(text, lambda by=by: sort(win, by)); a.setToolTip("Put every structure in this order")
    m.addSeparator()
    a = m.addAction(f"Remove {len(keys)} structures from this project..." if several else "Remove from this project...",
                    lambda: remove(win, keys))
    a.setToolTip("Leave it out of the movie, the legend and every list; your files are not changed. Bring it back at any time.")
    return m


def show_menu(win, k, pos):
    row = win._grid_rows.get(k)
    if row is not None:
        run_menu(menu_for(win, k), row["w"].mapToGlobal(pos))


def removed_box(win):
    """The "Removed (n)" line at the foot of the Structures list, unfolding to one line per removed structure with
    Bring back; None when nothing is removed."""
    gone = removed(win)
    if not gone:
        return None
    box = QtW.QWidget(); v = QtW.QVBoxLayout(box); v.setContentsMargins(0, 8, 0, 0); v.setSpacing(2)
    head = QtW.QToolButton(); head.setCheckable(True); head.setChecked(bool(getattr(win, "_removed_open", False)))
    head.setAutoRaise(True); head.setToolButtonStyle(QtC.Qt.ToolButtonTextBesideIcon)
    head.setText(f"Removed ({len(gone)})"); head.setArrowType(QtC.Qt.DownArrow if head.isChecked() else QtC.Qt.RightArrow)
    head.setToolTip("Structures removed from this project: they are left out of the movie and every list. Click to see them.")
    v.addWidget(head); inner = QtW.QWidget(); il = QtW.QVBoxLayout(inner); il.setContentsMargins(18, 0, 0, 0); v.addWidget(inner)
    win._removed_buttons = {}
    for kk, name in gone:
        r = QtW.QWidget(); h = QtW.QHBoxLayout(r); h.setContentsMargins(0, 0, 0, 0)
        lab = QtW.QLabel(name); lab.setStyleSheet(DIM); h.addWidget(lab, 1)
        b = QtW.QPushButton("Bring back"); b.setToolTip(f"Put {name} back into the project, with its settings")
        b.clicked.connect(lambda _=False, kk=kk: bring_back(win, kk)); h.addWidget(b); il.addWidget(r)
        win._removed_buttons[kk] = b
    inner.setVisible(head.isChecked())

    def toggled(on):
        win._removed_open = on; inner.setVisible(on); head.setArrowType(QtC.Qt.DownArrow if on else QtC.Qt.RightArrow)
    head.toggled.connect(toggled); win._removed_head = head
    return box


def install(win):
    """Alt+↑ / Alt+↓: move the selected structures, while the Structures step is open and the focus is not in a text field."""
    def go(how):
        if win.steps.currentIndex() != win.STEP_STRUCTURES or isinstance(QtW.QApplication.focusWidget(), (QtW.QLineEdit, QtW.QAbstractSpinBox)):
            return
        keys = [k for k in win._grid_rows if k in win.sel_structs] or ([win.selected_structure] if win.selected_structure else [])
        if keys:
            move(win, keys, how)
    for seq, how in ((QtG.QKeySequence("Alt+Up"), "up"), (QtG.QKeySequence("Alt+Down"), "down")):
        sc = QtG.QShortcut(seq, win); sc.setContext(QtC.Qt.WindowShortcut); sc.activated.connect(lambda how=how: go(how))
