"""Export and import parts in the window (PLAN-3.7 Phase 15, built after 3.14.0): a part's right-click ▸ Export parts…
(from / to, as Export as a clip), File ▸ Import parts… or a .trparts file dropped on the window. The matching dialog
shows only when something differs (structures, tomogram size, a look in the file). One Undo step."""
import os

from PySide6 import QtWidgets as QtW

from . import map_axes, trparts as T
from .common import UserError
from .object_numbers import in_words


def free_path(base):
    """base.trparts, or base_2.trparts, ...: a name no file has (2026-12-24: every part was offered the same one)."""
    p = base + ".trparts"; i = 2
    while os.path.exists(p):
        p = f"{base}_{i}.trparts"; i += 1
    return p


def ask_export(win, pid):
    """{first, last, path, look} or None (tests replace this)."""
    from .gui_theme import part_icon
    from .gui_widgets import flow_row
    from .parts import part_name
    shots = win.spec["shots"]; ids = [q["id"] for q in shots]
    d = QtW.QDialog(win); d.setWindowTitle("Export parts"); form = QtW.QFormLayout(d)
    first, last = QtW.QComboBox(), QtW.QComboBox()
    for i, q in enumerate(shots):
        for cb in (first, last):
            cb.addItem(part_icon(q), f"{i + 1} {part_name(q)}", q["id"])
    i0 = ids.index(pid) if pid in ids else 0
    first.setCurrentIndex(i0); last.setCurrentIndex(i0)
    first.setToolTip("The first part to export"); last.setToolTip("The last part to export (the parts between go too)")
    form.addRow("Parts", flow_row(first, QtW.QLabel("to"), last))
    folder = os.path.abspath(os.path.expanduser(win.folder_le.text().strip() or win.st.outdir))
    path = QtW.QLineEdit(free_path(os.path.join(folder, os.path.splitext(win.movie_name())[0] + "_parts")))
    path.setToolTip("Where the parts file is saved (card pictures go into a folder beside it)")
    pick = QtW.QPushButton("Choose..."); pick.setToolTip("Choose the file")

    def choose():
        f, _ = QtW.QFileDialog.getSaveFileName(d, "Export parts", path.text(), "TomoReveal parts (*.trparts)",
                                               options=QtW.QFileDialog.DontConfirmOverwrite)  # (Export asks)
        if f:
            path.setText(f if f.lower().endswith(".trparts") else f + ".trparts")
    pick.clicked.connect(choose)
    form.addRow("File", flow_row(path, pick))
    look = QtW.QCheckBox("Include the movie's look"); look.setToolTip(
        "Also save the Look step's settings, so another project can take them when it imports these parts")
    form.addRow("", look)
    btns = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Cancel); go = btns.addButton("Export", QtW.QDialogButtonBox.AcceptRole)
    go.setToolTip("Save the parts, with their arrows, text, cuts and models")
    btns.accepted.connect(d.accept); btns.rejected.connect(d.reject); form.addRow(btns)
    if d.exec() != QtW.QDialog.Accepted or not path.text().strip():
        return None
    return dict(first=first.currentData(), last=last.currentData(), path=os.path.abspath(os.path.expanduser(path.text().strip())),
                look=look.isChecked())


def export(win, pid):
    """Right-click a part ▸ Export parts…"""
    import tomoreveal.gui_trparts as me
    got = me.ask_export(win, pid)
    if not got:
        return None
    if os.path.exists(got["path"]) and not win.ask_left_out(f"{os.path.basename(got['path'])} already exists. Replace it?", "Replace"):
        return None
    ids = [q["id"] for q in win.spec["shots"]]
    a, b = sorted((ids.index(got["first"]), ids.index(got["last"])))
    from .methods import sources
    try:
        data = T.export_data(win.spec, win.st.ds, ids[a:b + 1], look=got["look"],
                             project=os.path.basename(win.project.path) if getattr(win.project, "path", None) else None,
                             data_files=[s["path"] for s in sources(win.st)])
        left = []; T.write(got["path"], data, left)
    except (UserError, OSError) as e:
        win.say(str(e) if isinstance(e, UserError) else f"The parts could not be saved: {e.strerror or e}.", "err"); return None
    n = b - a + 1
    win.say(" ".join([f"Exported {n} part{'s' if n != 1 else ''} to {os.path.basename(got['path'])}.",
                      *([f"Not copied, because it does not open as a picture: {', '.join(os.path.basename(p) for p in left)}."] if left else []),
                      *T.export_notes(win.spec, win.st.ds, ids[a:b + 1])]), "warn" if left else "ok")
    return got["path"]


def ask_file(win):
    """The .trparts file to import (tests replace this)."""
    path, _ = QtW.QFileDialog.getOpenFileName(win, "Import parts", os.path.expanduser("~"), "TomoReveal parts (*.trparts)")
    return path or None


def here_structures(win):
    """{key: {name, colour}} of this project's structures (the ones not removed)."""
    gone = set(win.spec.get("removed") or [])
    return {c["key"]: {"name": (win.spec.get("classes") or {}).get(c["key"], {}).get("name") or c["name"],
                       "colour": (win.spec.get("classes") or {}).get(c["key"], {}).get("color") or c.get("color")}
            for c in win.st.ds.classes.values() if c["key"] not in gone}


def ask_import(win, data, mapping):
    """{mapping, positions, look} or None (tests replace this). Structures matched by key, name or colour first."""
    from .gui_widgets import flow_row
    here = here_structures(win); n = len(data["parts"])
    d = QtW.QDialog(win); d.setWindowTitle(f"Import {n} part{'s' if n != 1 else ''}"); form = QtW.QFormLayout(d)
    combos = {}
    for k, s in (data.get("structures") or {}).items():
        cb = QtW.QComboBox(); cb.addItem("Leave out", None)
        for hk, hv in here.items():
            cb.addItem(hv["name"], hk)
        cb.setCurrentIndex(max(0, cb.findData(mapping.get(k))))
        cb.setToolTip(f"Which structure here stands for {s.get('name') or k} in the imported parts (Leave out: they skip it)")
        cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combos[k] = cb; form.addRow(s.get("name") or k, cb)
    pos = QtW.QComboBox()
    for key, text in T.POSITIONS.items():
        pos.addItem(text, key)
    same_grid = list((data.get("source") or {}).get("grid") or []) == list(win.st.ds.shape)
    pos.setCurrentIndex(pos.findData("same" if same_grid else "scale"))
    pos.setToolTip("Same voxels: camera points, arrows and cuts keep their numbers. Scale to this tomogram: they stretch with "
                   "its size. Relative to the clip box: they keep their place in the kept part of the tomogram.")
    form.addRow("Positions", pos)
    look = QtW.QComboBox(); look.addItem("Keep this project's look", False)
    look.setToolTip("Whether the imported parts bring the look of the movie they come from")
    if data.get("look"):
        look.addItem("Take the file's look", True)
    else:
        look.setEnabled(False)
    form.addRow("Look", flow_row(look))
    btns = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Cancel); go = btns.addButton("Import", QtW.QDialogButtonBox.AcceptRole)
    go.setToolTip("Put the parts after the part under the playhead")
    btns.accepted.connect(d.accept); btns.rejected.connect(d.reject); form.addRow(btns)
    if d.exec() != QtW.QDialog.Accepted:
        return None
    return dict(mapping={k: cb.currentData() for k, cb in combos.items()}, positions=pos.currentData(), look=bool(look.currentData()))


def ask_flip(win, text):
    """Import parts that were made with another flip, or not (tests replace this)."""
    box = QtW.QMessageBox(win); box.setWindowTitle("Import parts"); box.setIcon(QtW.QMessageBox.Question); box.setText(text)
    yes = box.addButton("Import", QtW.QMessageBox.AcceptRole); no = box.addButton("Cancel", QtW.QMessageBox.RejectRole)
    box.setDefaultButton(no); box.exec()
    return box.clickedButton() is yes


def import_file(win, path=None):
    """File ▸ Import parts…: the parts after the part under the playhead, one Undo step. Returns the new part ids."""
    import tomoreveal.gui_trparts as me
    if not win.project.free("import parts"):
        return None
    if win.spec is None or win.st.ds is None:
        win.say("Add a tomogram or a segmentation first: the parts are matched to it.", "err"); return None
    path = path or me.ask_file(win)
    if not path:
        return None
    try:
        data = T.read(path)
    except UserError as e:
        win.say(str(e), "err"); return None
    text = T.flip_question(data, win.st.ds)
    if text and not me.ask_flip(win, text):
        return None
    mapping = T.match(data, here_structures(win))
    if T.all_matched(data, mapping, win.st.ds.shape):
        got = dict(mapping=mapping, positions="same", look=False)
    else:
        got = me.ask_import(win, data, mapping)
        if not got:
            return None
    from . import storyboard as sb
    after = sb.part_at_frame(win.editor.plan, win.timeline.frame) if win.editor.plan is not None else None
    rep = {}
    try:
        new, ids = T.imported(win.spec, data, got["mapping"], got["positions"], got["look"], after, win.st.ds.shape, win.st.ds, rep)
    except Exception as e:  # 2026-12-24 (damaged in a way read() does not know)
        print(f"  note: {os.path.basename(path)}: {type(e).__name__}: {e}")
        win.say(str(e) if isinstance(e, UserError) else f"{os.path.basename(path)} is damaged: its parts can't be imported. Nothing was changed.", "err")
        return None
    turned = map_axes.check(new)  # P-03: maps from an older file, drawn mirrored or turned there
    win.spec.clear(); win.spec.update(new)  # (widgets keep the same settings object)
    win.editor.commit(select=ids[0] if ids else None)
    n = len(ids); g = rep.get("group")
    win.say(f"Imported {n} part{'s' if n != 1 else ''} from {os.path.basename(path)}."
            + (f" In {g['name']} {'they play' if n != 1 else 'it plays'} at {100 * g['speed']:g} %, as the parts beside {'them' if n != 1 else 'it'}."
               if g else ""), "ok")
    if rep.get("lost"):
        win.working.add(f"Not the same object in this project, or not there: an object in {in_words(win.spec, rep['lost'])}. Choose it again."
                        + (" A score file with another threshold has other objects." if rep.get("score") else ""))
    if rep.get("check"):
        win.working.add("This parts file is from an older TomoReveal, which did not save which object is meant. Check the object in "
                        f"{in_words(win.spec, rep['check'])}.")
    if turned:
        win.working.add(map_axes.turned_note(turned))
    return ids
