"""Models in the window (PLAN-3.7 Phase 14, R7): the Models list of the Movie step (+ Add model…; Data step before 2026-12-13), placing a model by a
click (it stands on the surface clicked; Shift: just put there), the Model rows of its settings, and keeping the Studio's
models in step with spec["models"] (also after undo and when a project opens)."""
import json
import os

import numpy as np
from PySide6 import QtCore as QtC, QtWidgets as QtW

from . import edits, model_flips
from . import models as M
from .gui_icons import set_icon
from .common import UserError
from .gui_clicks import Mode


def ask_file(win):
    """The model file to open (tests replace this)."""
    path, _ = QtW.QFileDialog.getOpenFileName(win, "Add a model", os.path.expanduser("~"), M.DIALOG_FILTER + ";;All files (*)")
    return path or None


def voxel(win):
    from .overlays import voxel_size
    return voxel_size(win.spec, win.st.ds) if win.spec and win.st.ds is not None else None


def add(win, path=None):
    """+ Add model…: a file (anywhere), then a click on the object it belongs to: it is fitted in (2026-12-14)."""
    if not win.spec or win.busy or win.gen is not None:
        win.say("Open a tomogram or a segmentation first: a model is placed on its grid.", "err"); return
    path = path or ask_file(win)
    if not path:
        return
    if M.kind_of(path) is None:
        win.say(f"{os.path.basename(path)} is not a model file TomoReveal can open (PDB, mmCIF, a map or a mesh).", "err"); return
    if not voxel(win):
        win.say("Set the voxel size first (Data step, Scale): a model is in Å.", "err"); return
    m = M.new_model(path)
    win.spec.setdefault("models", []).append(m); win._model_place = m["id"]
    key = M.key_of(m)  # 2026-12-16 (the user's wish): a box in the scene; the model itself only in its zoom-in
    for p in win.spec.get("shots") or []:
        if p.get("on", True):
            p["each"] = {**(p.get("each") or {}), key: "hide"}
    win.editor.commit()  # (sync() places it on the grid in the background; then the click comes)


def remove(win, mid):
    """The model goes, and with it every mention of it: its zoom-in parts, its hiding and swaps in other parts
    (2026-12-16: a zoom part kept pointing at a removed model and zoomed into nothing)."""
    key = f"model:{mid}#1"
    win.spec["models"] = [m for m in M.models_of(win.spec) if m["id"] != mid]
    if not win.spec["models"]:
        win.spec.pop("models")
    gone = 0
    for p in list(win.spec.get("shots") or []):
        if edits.part_locked(p):
            continue
        from .parts import target_items  # (every form of target: 2026-12-16, an old {"class": key} one was missed)
        items = [k for k, _c in target_items(p.get("target") or {})]
        sw = p.get("swap") if isinstance(p.get("swap"), dict) else None
        if p.get("type") == "focus" and items and set(items) == {key}:
            win.spec["shots"].remove(p); gone += 1; continue
        if isinstance(p.get("each"), dict) and key in p["each"]:
            p["each"] = {k: v for k, v in p["each"].items() if k != key}
            if not p["each"]:
                p.pop("each")
        for name in ("chains_hidden", "chains_go", "assemble", "chain_look", "model_place", "opacity"):  # (2026-12-16, -23)
            if isinstance(p.get(name), dict) and key in p[name]:
                p[name] = {k: v for k, v in p[name].items() if k != key}
                if not p[name]:
                    p.pop(name)
        lk = p.get("look")  # (2026-12-17: its own form in a part)
        for name in ("models", "model_colours", "styles"):
            if isinstance(lk, dict) and isinstance(lk.get(name), dict) and key in lk[name]:
                lk[name] = {k: v for k, v in lk[name].items() if k != key}
                if not lk[name]:
                    lk.pop(name)
        if isinstance(lk, dict) and not lk:
            p.pop("look")
        om = p.get("object_move")
        if isinstance(om, dict) and isinstance(om.get("items"), list):
            left = [it for it in om["items"] if not (isinstance(it, dict) and it.get("structure") == key)]
            if len(left) < len(om["items"]):
                om["items"] = left
                if not left:
                    p.pop("object_move")
        mo = p.get("morph")
        if isinstance(mo, dict) and key in (mo.get("from"), mo.get("to")):  # (2026-12-16 stress test: a morph to a removed model)
            p.pop("morph")
        if sw is not None:
            sw["in"] = [k for k in sw.get("in") or [] if k != key]; sw["out"] = [k for k in sw.get("out") or [] if k != key]
            if not sw["in"]:
                p.pop("swap")
    _drop_cuts(win.spec, key)
    win.editor.commit()
    if gone:
        win.say(f"Removed the model and its zoom-in ({gone} part{'s' if gone > 1 else ''}). Undo brings them back.", "ok")


def _drop_cuts(spec, key):
    """Cuts made only for the structure `key` go with it; the others no longer name it (2026-12-23)."""
    cuts = spec.get("cuts") if isinstance(spec.get("cuts"), list) else []
    named = [c for c in cuts if isinstance(c, dict) and isinstance(c.get("applies_to"), list) and key in c["applies_to"]]
    for c in named:
        c["applies_to"] = [k for k in c["applies_to"] if k != key]
    gone = [c for c in named if not c["applies_to"]]; ids = {c.get("id") for c in gone}
    if not gone:
        return
    spec["cuts"] = [c for c in cuts if not any(c is g for g in gone)]
    if not spec["cuts"]:
        spec.pop("cuts")
    for p in spec.get("shots") or []:
        own = p.get("cuts") if isinstance(p.get("cuts"), dict) and not edits.part_locked(p) else {}
        if isinstance(own.get("on"), list):
            own["on"] = [i for i in own["on"] if i not in ids]
        if isinstance(own.get("move"), dict):
            own["move"] = {i: m for i, m in own["move"].items() if i not in ids}


def keep_inside(win):
    """Every model's box inside the volume (2026-12-16, the user: a model may not be placed outside the tomogram's
    box). Called before each undo step (MovieEditor._push); returns the names of the models moved."""
    st = win.st; ds = st.ds if st is not None else None
    if win.spec is None or ds is None or not hasattr(ds, "_models"):
        return []
    moved = []; cache = win.__dict__.setdefault("_local_boxes", {})
    for m in M.models_of(win.spec):
        if M.leader_of(M.models_of(win.spec), m) is not None or not isinstance(m.get("place"), dict):
            continue
        kk = ds.id_of(M.key_of(m)); got = ds._models.get(kk) if kk is not None else None
        info = (getattr(ds, "model_info", None) or {}).get(kk)
        if got is None or info is None or got[2] is None or not got[2].n_points or not (info[0] or {}).get("place"):
            continue
        hit = cache.get(m["id"])
        if hit is None or hit[0] is not got[2]:
            hit = cache[m["id"]] = (got[2], M.local_box(got[2].points, info[0]["place"]))
        new = M.kept_inside(m["place"], *hit[1], ds.shape)
        if new is not m["place"]:
            m["place"] = new; moved.append(m.get("name") or "the model")
    return moved


def _sent(win):
    models = [{**{k: v for k, v in m.items() if k != "marker"},  # (a marker, names and the legend are drawn, not placed)
               "look": {k: v for k, v in (m.get("look") or {}).items() if k not in ("chain_names", "legend_chains")}}
              for m in M.models_of(win.spec)]
    return json.dumps([models, voxel(win)], sort_keys=True, default=float)


def orphans(spec):
    """(close-ups showing only models that are gone, model keys of gone models mentioned anywhere in the parts)."""
    from .parts import target_items
    have = {M.key_of(m) for m in M.models_of(spec)}
    gone = lambda k: isinstance(k, str) and k.startswith("model:") and k not in have  # noqa: E731
    parts, keys = [], set()
    for p in spec.get("shots") or []:
        items = [k for k, _c in target_items(p.get("target") or {})]
        if p.get("type") == "focus" and items and all(gone(k) for k in items):
            parts.append(p["id"])
        for name in ("each", "chains_hidden", "opacity", "chains_go", "assemble", "chain_look"):
            keys |= {k for k in (p.get(name) or {}) if gone(k)}
    return parts, keys


def tidy(win):
    """Remove the close-ups of models that are gone and every mention of them (one Undo step)."""
    parts, keys = orphans(win.spec)
    if not parts and not keys:
        return 0
    locked = [p for p in win.spec["shots"] if p["id"] in parts and edits.part_locked(p)]
    win.spec["shots"] = [p for p in win.spec["shots"] if p["id"] not in parts or p in locked]
    for p in win.spec["shots"]:
        if edits.part_locked(p):
            continue
        for name in ("each", "chains_hidden", "opacity", "chains_go", "assemble", "chain_look"):
            if isinstance(p.get(name), dict) and keys & set(p[name]):
                p[name] = {k: v for k, v in p[name].items() if k not in keys}
                if not p[name]:
                    p.pop(name)
    win.editor.commit()
    n = len(parts) - len(locked)
    win.say(f"Removed {n} close-up{'s' if n != 1 else ''} of models that are no longer in the project."
            + (" Locked parts were kept." if locked else "") + " Undo brings them back.", "ok")
    return n


def offer_tidy(win):
    """Once per project: close-ups of removed models (older versions left them) are offered for removal."""
    parts, _keys = orphans(win.spec)
    if not parts or getattr(win, "_tidy_offered", None) == set(parts):
        return
    win._tidy_offered = set(parts)  # (not again for the same parts, e.g. after Undo)
    nums = [str(i) for i, p in enumerate(win.spec["shots"], 1) if p["id"] in parts]
    win.say(f"Part{'s' if len(nums) > 1 else ''} {', '.join(nums)} zoom{'' if len(nums) > 1 else 's'} into a model "
            "that is no longer in the project, so nothing shows there.", "warn", ("Remove them", lambda: tidy(win)))


def sync(win):
    """The Studio's models in step with the settings: placed again (in the background) when they changed."""
    st = win.st
    if win.spec is None or st.ds is None or not st.can_show:
        return
    if not win.busy and win.gen is None:
        offer_tidy(win)
    if not M.models_of(win.spec) and not st.models:
        win._models_sent = _sent(win); return
    now = _sent(win)
    if now == getattr(win, "_models_sent", None) or win.busy or win.gen is not None:
        return
    win._models_sent = now
    models, vox = M.models_of(win.spec), voxel(win)
    pending = getattr(win, "_model_place", None)

    def then():
        if pending and any(m["id"] == pending for m in models) and pending not in win.st.model_notes:
            QtC.QTimer.singleShot(0, win, lambda: win.clicks.start(PlaceNew(pending)))  # (2026-12-16: a box, put by a click)
        win._model_place = None
        offer, win._offer_zoom = getattr(win, "_offer_zoom", None), None
        if offer:  # (after the job's own message)
            QtC.QTimer.singleShot(0, win, lambda: offer_zoom(win, *offer))
        notes = [f"{(M.find(win.spec, mid) or {}).get('name', 'a model')}: {why}" for mid, why in win.st.model_notes.items()]
        return "Model not shown: " + "; ".join(notes) if notes else ""
    win.run_job(lambda log: st.set_models(models, vox, log=log, make_renderer=False), "Placing the model ...", then)


# ---- bringing a model from ChimeraX (2026-12-15)

class ChimeraXGuide(QtW.QDialog):
    """+ Models ▸ From ChimeraX…: the steps, the ChimeraX commands with Copy buttons (M.CHIMERAX_SAVES), then Choose
    the .glb file, which adds it like + Add model…."""

    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Bring a model from ChimeraX")
        self.setMinimumWidth(720)  # (the longest command shows whole)
        v = QtW.QVBoxLayout(self)
        def para(t):
            lb = QtW.QLabel(t); lb.setWordWrap(True); v.addWidget(lb); return lb
        para("<b>1</b>  In ChimeraX, make it look the way you want: colours, threshold, cartoon or surface. Hide "
             "what you don't want: only what is shown is saved.")
        para("<b>2</b>  Copy a command and paste it into ChimeraX's command line, then press Enter.")
        h = QtW.QHBoxLayout(); h.addWidget(QtW.QLabel("File name:"))
        self.name = QtW.QLineEdit("my_model"); self.name.setToolTip("The name of the file ChimeraX saves (on your Desktop)")
        self.name.textChanged.connect(self.sync); h.addWidget(self.name, 1); v.addLayout(h)
        self.cmds, self.copies = [], []
        for title, _tmpl, tip in M.CHIMERAX_SAVES:
            v.addWidget(QtW.QLabel(title))
            row = QtW.QHBoxLayout(); ed = QtW.QLineEdit(); ed.setReadOnly(True); ed.setToolTip(tip)
            ed.setStyleSheet("font-family: monospace"); row.addWidget(ed, 1)
            bt = QtW.QPushButton("Copy"); bt.setToolTip("Copy this command, to paste into ChimeraX")
            bt.clicked.connect(lambda _=False, ed=ed: self.copy(ed)); row.addWidget(bt); v.addLayout(row)
            self.cmds.append(ed); self.copies.append(bt)
        para("<b>3</b>  Then choose the file ChimeraX saved. Its sizes are in Å, so the scale bar is right.")
        self.choose = QtW.QPushButton("Choose the .glb file…"); self.choose.setToolTip("Open the file ChimeraX saved")
        self.choose.clicked.connect(self.pick); v.addWidget(self.choose)
        self.said = QtW.QLabel(""); self.said.setStyleSheet("color: palette(placeholder-text)"); v.addWidget(self.said)
        self.sync()

    def file_name(self):
        n = "".join(c for c in self.name.text().strip() if c.isalnum() or c in "-_.") or "my_model"
        return n[:-4] if n.lower().endswith(".glb") else n

    def sync(self):
        for ed, (_t, tmpl, _tip) in zip(self.cmds, M.CHIMERAX_SAVES):
            ed.setText(tmpl.format(name=self.file_name()))

    def copy(self, ed):
        QtW.QApplication.clipboard().setText(ed.text()); self.said.setText("Copied: paste it into ChimeraX.")

    def pick(self):
        path = ask_file(self.win)
        if path:
            self.accept(); add(self.win, path)


def show_guide(win):
    """The From ChimeraX… card (tests replace exec with show)."""
    dlg = ChimeraXGuide(win); win._cx_guide = dlg; dlg.exec()


def notes_rows(win, form, mf, m):
    """2026-12-15: what TomoReveal found in a .glb (M.glb_notes), each a line with a Copy button for a command."""
    for kind, text, cmd in M.glb_notes(mf, M.chimerax_name(m)):
        lab = QtW.QLabel(text); lab.setWordWrap(True)
        from .gui_theme import message_color
        lab.setStyleSheet(f"color:{message_color('err')}" if kind == "warn" else "color: palette(placeholder-text)")
        if cmd:
            bt = QtW.QPushButton("Copy the command"); bt.setToolTip(f"Copy this ChimeraX command: {cmd}")
            bt.clicked.connect(lambda _=False, c=cmd: QtW.QApplication.clipboard().setText(c))
            w = QtW.QWidget(); vv = QtW.QVBoxLayout(w); vv.setContentsMargins(0, 0, 0, 0); vv.addWidget(lab); vv.addWidget(bt, 0, QtC.Qt.AlignLeft)
            form.addRow("", w)
        else:
            form.addRow("", lab)
        win.__dict__.setdefault("_glb_notes", []).append(text)


# ---- placing by a click

class PlaceModel(Mode):
    """Click a spot on a structure: the model stands on its surface there (its axis along the outward normal); Shift:
    its middle goes to the spot. Esc: it stays where it is (the middle of the volume when it was just added)."""
    message = "Click a structure: the model stands on it. Shift-click: put it there."
    ALONG = "Click a filament: the model lies along it there. Shift-click: put it there."

    def __init__(self, mid, along=False):
        self.mid, self.along = mid, along  # along (2026-12-13): lie along a filament instead of standing on a surface
        if along:
            self.message = self.ALONG

    def click(self, win, fx, fy):
        m = M.find(win.spec, self.mid)
        if m is None:
            return False
        ren = win.st.ren; ds = win.st.ds
        shift = bool(QtW.QApplication.keyboardModifiers() & QtC.Qt.ShiftModifier)
        hit = ren.pick(float(fx), float(fy)) if ren is not None else None
        own = M.key_of(m)
        if hit is not None and ds.classes.get(hit[0], {}).get("key") == own:
            hit = None  # (the model itself)
        if shift or hit is None:
            p, _on = ren.point_under(float(fx), float(fy)) if hit is None else (hit[1], True)
            if p is None:
                win.say("Click on the picture.", "err"); return True
            place = M.put_at(p, m.get("place")); what = "Put the model there."
        elif self.along:  # 2026-12-13: along the filament clicked
            k, pos = hit; name = (win.spec["classes"].get(ds.classes[k]["key"]) or {}).get("name", ds.classes[k]["name"])
            try:
                place = M.lie_along(M.read(m["path"]), m.get("look"), ds.meshes[k], pos, voxel(win), ds.classes[k]["key"],
                                      scale=M.scale_of(m.get("place")))
            except UserError as exc:
                win.say(str(exc), "err"); return True
            except Exception as exc:  # noqa: BLE001
                win.say(f"Could not place the model: {exc}", "err"); return True
            what = f"The model lies along {name}."
        else:
            k, pos = hit
            try:
                mf = M.read(m["path"])
                n = M.normal_at(ds.meshes[k], pos)
                on = (m.get("place") or {}).get("on") or {}
                place = M.stand_on(mf, m.get("look"), pos, n, voxel(win), axis=on.get("axis", "z"), spin=on.get("spin", 0.0),
                                   structure=ds.classes[k]["key"], scale=M.scale_of(m.get("place")))
            except Exception as exc:  # noqa: BLE001
                win.say(f"Could not place the model: {exc}", "err"); return True
            name = (win.spec["classes"].get(ds.classes[k]["key"]) or {}).get("name", ds.classes[k]["name"])
            what = f"The model stands on {name}."
        m["place"] = place; win.editor.commit(); win.say(what + " Click it in the Movie step's Models list for its settings.", "ok")
        return False


class PutModel(Mode):
    """2026-12-15: click a spot: the model's middle goes there (a structure under the mouse, else the slice or the
    middle of the volume behind the click). Esc: it stays where it is."""
    message = "Click where the model's middle goes."

    def __init__(self, mid):
        self.mid = mid

    def click(self, win, fx, fy):
        m = M.find(win.spec, self.mid); ren = win.st.ren
        if m is None or ren is None:
            return False
        hit = ren.pick(float(fx), float(fy))
        if hit is not None and win.st.ds.classes.get(hit[0], {}).get("key") == M.key_of(m):
            hit = None  # (the model itself)
        p = hit[1] if hit is not None else ren.point_under(float(fx), float(fy))[0]
        if p is None:
            win.say("Click on the picture.", "err"); return True
        place = M.put_at(p, m.get("place"))
        if place.get("fit"):
            place["fit"] = {**place["fit"], "moved": True}
        m["place"] = place; win.editor.commit(); win.say("Put the model there.", "ok")
        return False


class LabelResidue(Mode):
    """2026-12-16: click a model: an arrow to the residue under the mouse, labelled "LYS 42 (A)"."""
    message = "Click a residue of the model to label it."

    def __init__(self, mid):
        self.mid = mid

    def click(self, win, fx, fy):
        from . import annotations as an
        from .gui_annotations import commit, part_on_screen
        m = M.find(win.spec, self.mid); ren = win.st.ren; ds = win.st.ds
        if m is None or ren is None or ds is None:
            return False
        kk = ds.id_of(M.key_of(m)); hit = ren.pick(float(fx), float(fy))
        if kk is None or hit is None or hit[0] != kk:
            win.say("Click on the model itself.", "err"); return True
        settings, vox = ds.model_info[kk]
        try:
            mf = M.read(m["path"])
        except UserError as exc:
            win.say(str(exc), "err"); return False
        place = settings.get("place") or {}
        got = M.residue_at(mf, M.from_grid(np.asarray([hit[1]], float), mf, place, vox)[0])
        if got is None:
            win.say("This model has no residues to label.", "err"); return False
        ch, num, name, at = got
        xyz = M.to_grid(np.asarray([at], float), mf, place, vox)[0]
        ok, pid = part_on_screen(win)
        if not ok:
            return False
        a = an.new_arrow(xyz, M.key_of(m), None, f"{name.title()} {num} ({ch})", parts=[pid] if pid else "all")
        win.spec.setdefault("annotations", []).append(a); commit(win, select=pid)
        win.say(f"Labelled {name.title()} {num} of chain {ch}. Click another residue, or press Esc.", "ok")
        return True


class ChainTable(QtW.QTableWidget):
    """2026-12-15: the model's chains: a tick highlights a chain, the second column is the name it goes by (legend)."""

    def __init__(self, win, mid, mf, look, put_look):
        cols = 3 if mf.kind == "atoms" else 2  # (2026-12-16: how each chain is drawn close up, as in ChimeraX)
        super().__init__(len(mf.chains), cols); self.win, self.mid, self.mf, self.put_look = win, mid, mf, put_look
        self.setHorizontalHeaderLabels(["Piece" if mf.pieces else "Chain", "Name", "Close up"][:cols]); self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(False)
        self.setToolTip("Tick chains to highlight them (the others are greyed or hidden, as chosen below). Type a name "
                        "for a chain (FlaB1, a domain's name): the legend uses it when it lists the chains.")
        want = set((look or {}).get("chains") or []); names = M.chain_names(look, mf)
        self.blockSignals(True)
        for i, c in enumerate(mf.chains):
            a = QtW.QTableWidgetItem(c); a.setFlags(QtC.Qt.ItemIsUserCheckable | QtC.Qt.ItemIsEnabled)
            if mf.pieces:  # (a .glb's piece: its colour in the file)
                from PySide6 import QtGui as QtG
                pm = QtG.QPixmap(12, 12); pm.fill(QtG.QColor(mf.pieces[i]["colour"])); a.setIcon(QtG.QIcon(pm))
            a.setCheckState(QtC.Qt.Checked if c in want else QtC.Qt.Unchecked); self.setItem(i, 0, a)
            b = QtW.QTableWidgetItem(names.get(c, "")); self.setItem(i, 1, b)
            if mf.pieces and mf.pieces[i].get("name"):  # (a .glb piece: the ChimeraX model it came from)
                a.setToolTip(f"From the ChimeraX model {mf.pieces[i].get('file_name') or mf.pieces[i]['name']}"); b.setToolTip(a.toolTip())
                if not names.get(c):
                    self.blockSignals(True); b.setText(mf.pieces[i]["name"]); self.blockSignals(False)
        self.blockSignals(False)
        self.draws = {}
        if cols == 3:
            own = (look or {}).get("chain_draw") or {}
            for i, c in enumerate(mf.chains):
                cb = QtW.QComboBox()
                for t, d in M.CHAIN_DRAWS:
                    cb.addItem(t, d)
                cb.setCurrentIndex(max(0, cb.findData(own.get(c))))
                cb.setToolTip(f"How chain {c} is drawn close up: its own look (surface, cartoon, sticks, balls) or hidden; "
                              "'as the rest' follows Close up below")
                cb.activated.connect(lambda _j: self.draw_changed()); self.setCellWidget(i, 2, cb); self.draws[c] = cb
            for cb in self.draws.values():
                cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(8)
        hh = self.horizontalHeader()  # (2026-12-17: the columns fit the inspector; the name takes what is left)
        hh.setSectionResizeMode(0, QtW.QHeaderView.ResizeToContents); hh.setSectionResizeMode(1, QtW.QHeaderView.Stretch)
        if cols == 3:
            hh.setSectionResizeMode(2, QtW.QHeaderView.ResizeToContents)
        self.setHorizontalScrollBarPolicy(QtC.Qt.ScrollBarAlwaysOff)
        self.resizeRowsToContents()
        rows = sum(self.rowHeight(i) for i in range(min(6, self.rowCount())))
        self.setFixedHeight(rows + hh.sizeHint().height() + 2 * self.frameWidth())
        self.itemChanged.connect(self.changed)

    def draw_changed(self):
        own = {c: cb.currentData() for c, cb in self.draws.items() if cb.currentData()}
        self.put_look(chain_draw=own or None)

    def changed(self, item):
        if item.column() == 0:
            chosen = [self.item(i, 0).text() for i in range(self.rowCount()) if self.item(i, 0).checkState() == QtC.Qt.Checked]
            self.put_look(chains=chosen or None)
        else:
            names = {self.item(i, 0).text(): self.item(i, 1).text().strip() for i in range(self.rowCount())
                     if self.item(i, 1).text().strip()}
            self.put_look(chain_names=names or None)


def chain_rows(win, form, mid, mf, look, put_look):
    """Chains to highlight, what the others do, names, and the legend listing them (2026-12-15)."""
    from .gui_widgets import flow_row
    if not mf.chains or (mf.kind != "atoms" and not mf.pieces):
        return
    tab = ChainTable(win, mid, mf, look, put_look); win._chain_table = tab
    form.addRow(QtW.QLabel("Pieces" if mf.pieces else "Chains")); form.addRow(tab)  # (2026-12-17: the whole width, no side scrolling)
    if mf.kind == "atoms":  # 2026-12-16: side chains as sticks, residue labels (ChimeraX)
        side = QtW.QLineEdit(M.residues_text((look or {}).get("sticks_for"))); side.setPlaceholderText("e.g. A:40-60, B:12")
        side.setToolTip("Residues drawn as sticks (their side chains) close up, over the rest: chain:first-last, "
                        "separated by commas; no chain = in every chain")
        side.editingFinished.connect(lambda: put_look(sticks_for=M.parse_residues(side.text()) or None)); win._side_le = side
        lab = QtW.QPushButton("Label a residue…")
        lab.setToolTip("Click the model: an arrow points at the residue there, labelled with its name and number")
        lab.clicked.connect(lambda _=False: win.clicks.start(LabelResidue(mid))); win._label_res_btn = lab
        form.addRow("Side chains", flow_row(side, lab))
    oth = QtW.QComboBox()
    for t, d in M.OTHERS:
        oth.addItem(t, d)
    oth.setCurrentIndex(max(0, oth.findData((look or {}).get("others", "grey"))))
    oth.setToolTip("What the chains that are not ticked do: greyed (they stay for context) or hidden")
    oth.activated.connect(lambda j: put_look(others=oth.itemData(j))); win._others_cb = oth
    leg = QtW.QCheckBox(f"List the {'pieces' if mf.pieces else 'chains'} in the legend")
    leg.setChecked(bool((look or {}).get("legend_chains")))
    leg.setEnabled((look or {}).get("colour", "file" if mf.pieces else "one") in (("file", "chain") if mf.pieces else ("chain", "polymer")))
    leg.setToolTip("Coloured by chain or by polymer: the legend shows a row for each chain (or kind of chain) in its "
                   "colour, with the names typed above, instead of one row for the model")
    leg.toggled.connect(lambda on: put_look(legend_chains=bool(on) or None)); win._legend_chains = leg
    lab = QtW.QLabel("Not ticked:")
    form.addRow("", flow_row(lab, oth))
    form.addRow("", leg)


def follow_row(win, form, mid):
    """2026-12-15: "Same place as": the model takes another model's place (a .glb saved from ChimeraX and the PDB it
    shows), with a sentence comparing their sizes. Returns the model followed, or None (its own place)."""
    m = M.find(win.spec, mid); models = M.models_of(win.spec)
    others = [x for x in models if x["id"] != mid and not x.get("follow")]
    lead = M.leader_of(models, m)
    if not others:
        return None
    cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    cb.addItem("its own place", None)
    for x in others:
        cb.addItem(x.get("name") or "model", x["id"])
    cb.setCurrentIndex(max(0, cb.findData(lead["id"])) if lead else 0)
    cb.setToolTip("Put this model where another one is, turned the same way: for a .glb saved from ChimeraX and the "
                  "PDB it shows (both are lined up by their middles). Move or fit the other one; this one follows.")

    def put(j):
        mm = M.find(win.spec, mid); v = cb.itemData(j)
        if mm is None or mm.get("follow") == v:
            return
        if v is None:
            mm.pop("follow", None)
        else:
            mm["follow"] = v
            if any(x.get("follow") == mid for x in M.models_of(win.spec)):  # (a model followed by others can't follow)
                win.say("Other models are in this one's place, so it keeps its own.", "err"); mm.pop("follow", None); return
        win.editor.commit()
    cb.activated.connect(put); win._follow_cb = cb
    form.addRow("Same place as", cb)
    if lead is not None:
        try:
            note = M.size_note(M.read(m["path"]), M.read(lead["path"]))
        except UserError:
            note = ""
        lab = QtW.QLabel(f"In the place of {lead.get('name') or 'the other model'}: move or fit that one. " + note)
        lab.setWordWrap(True); win._follow_note = lab
        form.addRow("", lab)
    return lead


def marker_row(win, form, mid):
    """2026-12-15: what stands for the model in the parts it is left out of (models.MARKERS); one Undo step."""
    m = M.find(win.spec, mid)
    cb = QtW.QComboBox()
    for t, d in M.MARKERS:
        cb.addItem(t, d)
    cb.setCurrentIndex(max(0, cb.findData(M.marker_of(m))))
    cb.setToolTip("What stands for the model in the parts it is left out of, so the segmentation shows where it is: "
                  "a see-through box its size and turn, only the box's edges, a dot at its middle (for a model much "
                  "smaller than the picture), or nothing. It fades as the model fades in.")

    def put(j):
        mm = M.find(win.spec, mid)
        if mm is not None and mm.get("marker") != cb.itemData(j):
            mm["marker"] = cb.itemData(j); win.editor.commit()
    cb.activated.connect(put); win._marker_cb = cb
    form.addRow("Where it is left out", cb)


# ---- fitting into an object (2026-12-14)

def _structure_name(win, k):
    ds = win.st.ds
    return (win.spec["classes"].get(ds.classes[k]["key"]) or {}).get("name", ds.classes[k]["name"])


class FitModel(Mode):
    """Click the object the structure belongs to: it is fitted into that object by its shape (fitting.fit_into).
    Shift-click: its middle just goes there. Esc: it stays where it is."""
    message = "Click the object this structure belongs to: TomoReveal fits it in. Shift-click: just put it there."

    def __init__(self, mid):
        self.mid = mid

    def click(self, win, fx, fy):
        m = M.find(win.spec, self.mid)
        if m is None:
            return False
        ren = win.st.ren; ds = win.st.ds
        shift = bool(QtW.QApplication.keyboardModifiers() & QtC.Qt.ShiftModifier)
        hit = ren.pick(float(fx), float(fy)) if ren is not None else None
        if hit is not None and ds.classes.get(hit[0], {}).get("key") == M.key_of(m):
            hit = None  # (the model itself)
        if shift:
            p, _on = ren.point_under(float(fx), float(fy)) if hit is None else (hit[1], True)
            if p is None:
                win.say("Click on the picture.", "err"); return True
            m["place"] = M.put_at(p, m.get("place")); win.editor.commit(); win.say("Put the structure there.", "ok")
            return False
        if hit is None:
            win.say("Click on a structure: the object the structure belongs to.", "err"); return True
        k, pos = hit
        if ds.pick_component(k, pos) is None:
            win.say("No object there: click on a structure.", "err"); return True
        fit_model(win, self.mid, ds.classes[k]["key"], pos)
        return False


class PlaceNew(FitModel):
    """2026-12-16, right after + Add model…: the model is a box in the scene (it is left out of every part); a click
    puts the box's middle there (Shift-click: fit it into the object clicked). Then the message offers the zoom-in, the
    part in which the model itself appears."""
    message = "Click where the model goes: a box marks it. Shift-click: fit it into the object you click."

    def click(self, win, fx, fy):
        m = M.find(win.spec, self.mid); ren = win.st.ren
        if m is None or ren is None:
            return False
        if QtW.QApplication.keyboardModifiers() & QtC.Qt.ShiftModifier:
            return self._fit(win, fx, fy)
        hit = ren.pick(float(fx), float(fy))
        if hit is not None and win.st.ds.classes.get(hit[0], {}).get("key") == M.key_of(m):
            hit = None  # (the model itself)
        p = hit[1] if hit is not None else ren.point_under(float(fx), float(fy))[0]
        if p is None:
            win.say("Click on the picture.", "err"); return True
        m["place"] = M.put_at(p, m.get("place")); win.editor.commit()
        later_offer(win, self.mid, "The box marks where the model is.")
        return False

    def _fit(self, win, fx, fy):
        ren = win.st.ren; ds = win.st.ds; m = M.find(win.spec, self.mid)
        hit = ren.pick(float(fx), float(fy))
        if hit is not None and ds.classes.get(hit[0], {}).get("key") == M.key_of(m):
            hit = None
        if hit is None or ds.pick_component(hit[0], hit[1]) is None:
            win.say("Shift-click on a structure: the object the model belongs to.", "err"); return True
        fit_model(win, self.mid, ds.classes[hit[0]]["key"], hit[1], done=lambda: later_offer(win, self.mid, ""))
        return False


def later_offer(win, mid, first):
    """offer_zoom once the model is placed again (the job's own message would cover it), or now when nothing runs."""
    if win.worker is not None and win.worker.isRunning():
        win._offer_zoom = (mid, first)
    else:
        offer_zoom(win, mid, first)


def offer_zoom(win, mid, first):
    """The message after a new model is put somewhere: where it shows, and a button for its zoom-in."""
    m = M.find(win.spec, mid)
    if m is None:
        return
    shown = [p for p in win.spec.get("shots") or [] if p.get("on", True) and (p.get("each") or {}).get(M.key_of(m)) != "hide"]
    text = (first + " " if first else "") + ("The model itself shows in a zoom-in: add one to see it." if not shown else
                                              "Move or turn it in its settings (Movie step, Models).")
    win.say(text.strip(), "ok", ("Zoom into it", lambda: win.editor.zoom_to_model(mid, win.editor.anchor())) if not shown else None)


def fit_model(win, mid, structure, point, done=None):
    """Fit model mid into the object of `structure` at `point` (grid voxels), in a thread; then one Undo step. A second
    fit waits for the first."""
    from . import fitting as F
    if M.find(win.spec, mid) is None or win.st.ds is None or win.st.ds.id_of(structure) is None:
        return
    name = _structure_name(win, win.st.ds.id_of(structure)); held = {}

    def gone(ds):
        """No object of the structure at the point (any more)."""
        k = ds.id_of(structure)
        return k is None or ds.pick_component(k, point) is None

    def prepare():
        m, ds = M.find(win.spec, mid), win.st.ds.frozen()
        if m is None:
            return None
        if gone(ds):
            win.say("No object there any more: click the object again (Fit into an object…).", "err"); return None
        k = ds.id_of(structure)
        try:
            mf = M.read(m["path"]); mask, off = F.object_mask(ds, k, ds.pick_component(k, point))
        except UserError as exc:
            win.say(str(exc), "err"); return None
        vox, look = voxel(win), m.get("look"); held["path"] = m["path"]
        return lambda cancelled: F.fit_into(mf, look, mask, off, vox, point=point)

    def then(res):
        if isinstance(res, Exception):
            win.say(str(res) if isinstance(res, UserError) else f"The structure could not be fitted: {res}", "err"); return
        mm = M.find(win.spec, mid)
        if mm is None or mm["path"] != held["path"] or not res["fits"]:
            return
        if gone(win.st.ds):
            win.say(f"The fit was not added: the {name} object is not there any more.", "err"); return
        best = res["fits"][0]
        mm["place"] = dict(centre=best["centre"], rot=best["rot"],
                           fit=dict(structure=structure, point=[round(float(v), 3) for v in point], name=name,
                                    fits=res["fits"], chosen=0, note=res["note"], lengths=res["lengths"],
                                    near=bool(res.get("near"))))
        win.editor.commit()
        win.say(f"Fitted into {name}: {score_words(best, res.get('near'))}." + (f" {res['note']}" if res["note"] else "")
                + " Its settings have the other good fits, End for end, and moving it by hand.", "ok")
        if done is not None:
            done()
    win.background.ask("fit", prepare, then, said="The fit", stops=False, names=(structure,),
                       line=f"Fitting {M.find(win.spec, mid).get('name') or 'the structure'} into the {name} object you clicked ...")


def score_of(f, near):
    """The number shown for a fit: how well it matches the object's shape, or, when only the part near the click was
    used (a long fibre, a membrane), how much of the structure lies inside the object."""
    return float(f.get("inside", f["match"]) if near else f["match"])


def score_words(f, near):
    pct = round(100 * score_of(f, near))
    return f"{pct} % of the structure inside it" if near else f"{pct} % match"


def fit_rows(win, form, mid, place):
    """What the fit found: the match, a size note, the other good fits, End for end and Fit again."""
    from .gui_widgets import flow_row
    fit = place.get("fit")
    if not fit:
        return
    fits = fit.get("fits") or []; ch = int(fit.get("chosen", 0) or 0)
    txt = f"Fitted into {fit.get('name') or 'the object'}" + (f": {score_words(fits[ch], fit.get('near'))}."
                                                             if ch < len(fits) else ".")
    txt += (f" {fit['note']}" if fit.get("note") else "") + (" Moved by hand since." if fit.get("moved") else "")
    if place.get("mirror"):  # (P-16: the volume was flipped since)
        txt = model_flips.mirrored_note((M.find(win.spec, mid) or {}).get("name") or "the model")
    info = QtW.QLabel(txt); info.setWordWrap(True); info.setStyleSheet("color: palette(placeholder-text)")
    form.addRow("", info)

    def choose(i):
        mm = M.find(win.spec, mid)
        if mm is None:
            return
        f = ((mm.get("place") or {}).get("fit") or {})
        if i >= len(f.get("fits") or []):
            return
        mm["place"] = dict(centre=f["fits"][i]["centre"], rot=f["fits"][i]["rot"], fit={**f, "chosen": i, "moved": False})
        win.editor.commit()

    def flip():
        from . import fitting as F
        mm = M.find(win.spec, mid)
        if mm is None:
            return
        try:
            p = F.end_for_end(mm.get("place") or {}, M.read(mm["path"]), mm.get("look"))
        except Exception as exc:  # noqa: BLE001
            win.say(f"Could not turn it: {exc}", "err"); return
        if p.get("fit"):
            p["fit"] = {**p["fit"], "moved": True}
        mm["place"] = p; win.editor.commit()
    btns = []
    for i, f in enumerate(fits):
        b = QtW.QPushButton(f"Fit {i + 1}: {round(100 * score_of(f, fit.get('near')))} %"); b.setCheckable(True); b.setChecked(i == ch and not fit.get("moved"))
        b.setToolTip("Use this fit. The fits are the best different ways the structure fills the object (a blob can "
                     "fit two ways round); the number is how well it matches the object's shape, or, for an object much "
                     "longer than the structure, how much of the structure lies inside it.")
        b.clicked.connect(lambda _=False, i=i: choose(i)); btns.append(b)
    ee = QtW.QPushButton("End for end"); ee.setToolTip("Turn the structure half way round, so its two ends swap "
                                                       "(for example when its anchor should sit in the membrane)")
    ee.clicked.connect(lambda _=False: flip())
    again = QtW.QPushButton("Fit again"); again.setToolTip("Fit it into the same object again (for example after a new "
                                                            "threshold or resolution)")
    again.clicked.connect(lambda _=False: fit_model(win, mid, fit.get("structure"), fit.get("point")))
    form.addRow("Fits", flow_row(*btns, ee, again))


# ---- the Models list (Movie step)

class ModelsBox(QtW.QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 6, 0, 0); v.setSpacing(2)
        head = QtW.QHBoxLayout(); t = QtW.QLabel("<b>Models</b>"); head.addWidget(t); head.addStretch(1)
        self.add_btn = QtW.QPushButton("+ Add model…")
        self.add_btn.setToolTip("Open an atomic model (PDB, mmCIF), a density map (MRC, MAP, CCP4) or a mesh (OBJ, STL, PLY, "
                                "VTK) you have, then click where it goes. It is shown like a structure: legend, eye, close-ups.")
        self.add_btn.clicked.connect(lambda _=False: add(win)); head.addWidget(self.add_btn)
        self.cx_btn = QtW.QPushButton("From ChimeraX…")  # 2026-12-15
        self.cx_btn.setToolTip("How to bring a model from ChimeraX with its look (colours, cartoon, regions, names): the "
                               "command to paste into ChimeraX, then the file it saves")
        self.cx_btn.clicked.connect(lambda _=False: show_guide(win)); head.addWidget(self.cx_btn); v.addLayout(head)
        self.rows = QtW.QVBoxLayout(); self.rows.setContentsMargins(4, 0, 0, 0); v.addLayout(self.rows)
        self._sig = None

    def refresh(self):
        w = self.win; spec = w.spec or {}
        models = M.models_of(spec); notes = getattr(w.st, "model_notes", {}) or {}
        srcs = {mid: got[1] for mid, got in (getattr(w.st, "_model_src", {}) or {}).items()}
        sig = json.dumps([[m["id"], m.get("name"), notes.get(m["id"]), (srcs.get(m["id"]) or {}).get("summary")] for m in models])
        self.setVisible(bool(w.spec))
        if sig == self._sig:
            return
        self._sig = sig
        from .gui_data import clear_layout
        clear_layout(self.rows)
        if not models:
            lbl = QtW.QLabel("None. Add a PDB or mmCIF file, a map or a mesh you have."); lbl.setWordWrap(True)
            lbl.setStyleSheet("color: palette(placeholder-text)"); self.rows.addWidget(lbl); return
        for m in models:
            row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 1, 0, 1)
            txt = (srcs.get(m["id"]) or {}).get("summary") or notes.get(m["id"]) or "placing …"
            b = QtW.QPushButton(f"{m.get('name') or 'model'}"); b.setFlat(True); b.setStyleSheet("text-align: left")
            b.setToolTip(f"{m['path']}\n{txt}\nClick for its settings")
            b.clicked.connect(lambda _=False, m=m: self.open(m))
            info = QtW.QLabel(txt if m["id"] not in notes else f"not shown: {notes[m['id']]}"); info.setWordWrap(True)
            info.setStyleSheet("color: palette(placeholder-text)"); info.setToolTip(m["path"])
            x = QtW.QToolButton(); set_icon(x, "close", 16); x.setAccessibleName("Remove"); x.setAutoRaise(True); x.setToolTip("Remove this model from the project (the file is not touched)")
            x.clicked.connect(lambda _=False, mid=m["id"]: remove(self.win, mid))
            col = QtW.QVBoxLayout(); col.setSpacing(0); col.addWidget(b); col.addWidget(info); h.addLayout(col, 1); h.addWidget(x)
            self.rows.addWidget(row)

    def open(self, m):
        w = self.win
        w.show_step(w.STEP_MOVIE); w.select_structure(M.key_of(m))


# ---- the Model rows of a model's settings (Structures step)

def _angles(place):
    """(X, Y, Z) degrees of a place's rotation (R = Rz Ry Rx)."""
    R = M.rot_of(place)
    y = float(np.degrees(np.arcsin(-np.clip(R[2, 0], -1, 1))))
    if abs(R[2, 0]) < 0.9999:
        x = float(np.degrees(np.arctan2(R[2, 1], R[2, 2]))); z = float(np.degrees(np.arctan2(R[1, 0], R[0, 0])))
    else:
        x = float(np.degrees(np.arctan2(-R[1, 2], R[1, 1]))); z = 0.0
    return x, y, z


def _from_angles(x, y, z):
    from . import orient
    R = orient.rotation("z", z) @ orient.rotation("y", y) @ orient.rotation("x", x)
    return [round(float(v), 6) for v in orient.from_matrix(R)]


def model_rows(win, form, key):
    """The Model section of a model's settings: draw as, resolution or contour, colours, place, position, rotation."""
    from .gui_widgets import flow_row
    mid = key.split(":", 1)[1].split("#")[0]; m = M.find(win.spec, mid)
    if m is None:
        return
    look = m.get("look") or {}

    def put_look(**kw):
        mm = M.find(win.spec, mid)
        if mm is not None:
            lk = {**(mm.get("look") or {}), **kw}
            mm["look"] = {k: v for k, v in lk.items() if v is not None or k not in kw}; win.editor.commit()  # (None: gone)

    def put_place(place):
        mm = M.find(win.spec, mid)
        if mm is not None:
            mm["place"] = place; win.editor.commit()

    if m.get("kind") == "atoms":
        dr = QtW.QComboBox()
        for t, d in M.DRAW:
            dr.addItem(t, d)
        dr.setCurrentIndex(max(0, dr.findData(look.get("draw", "surface"))))
        dr.setToolTip("Molecular surface: the shape of the atoms at a resolution (as a map would show it). Backbone tube: a "
                      "tube through each chain. Atoms as balls: every atom (above 200,000 atoms only some are drawn).")
        dr.activated.connect(lambda j: put_look(draw=dr.itemData(j)))
        res = QtW.QDoubleSpinBox(); res.setRange(2.0, 40.0); res.setSingleStep(1.0); res.setDecimals(0); res.setSuffix(" Å")
        res.setValue(float(look.get("resolution") or M.RESOLUTION))
        res.setToolTip("The resolution of the molecular surface: 8 Å shows domains; 15–20 Å looks like a tomogram's density")
        res.editingFinished.connect(lambda: put_look(resolution=float(res.value())))
        from .gui_paint import PAINTED_RESOLUTION, painted_anywhere
        paint_res = None
        if painted_anywhere(win.spec) and look.get("draw", "surface") == "surface":  # PLAN-looks 8.6
            paint_res = QtW.QPushButton(f"{PAINTED_RESOLUTION:.0f} Å for Painted")
            paint_res.setToolTip("In the Painted look a molecule reads best as a soft shape: a molecular surface at "
                                 f"{PAINTED_RESOLUTION:.0f} Å (10–15 Å keeps its outline without small bumps)")
            paint_res.clicked.connect(lambda: (res.setValue(PAINTED_RESOLUTION), put_look(resolution=PAINTED_RESOLUTION)))
            win._paint_res = paint_res
        form.addRow("Draw as", flow_row(dr, res, *([paint_res] if paint_res is not None else [])))
        cl = QtW.QComboBox()
        for t, d in M.COLOURS:
            cl.addItem(t, d)
        cl.setCurrentIndex(max(0, cl.findData(look.get("colour", "one"))))
        cl.setToolTip("One colour (the legend's); each chain, or each kind of chain (polymer: chains with the same "
                      "sequence), in a colour of its own; a rainbow from each chain's start (blue) to its end (red); "
                      "by element (carbon grey, nitrogen blue, oxygen red, sulphur yellow); by B-factor (blue low, red "
                      "high); or by hydrophobicity (cyan water-loving, gold water-fearing), as in ChimeraX")
        cl.activated.connect(lambda j: put_look(colour=cl.itemData(j)))
        form.addRow("Colours", cl)
        try:
            chain_rows(win, form, mid, M.read(m["path"]), look, put_look)  # 2026-12-15
        except UserError:
            pass
        from . import model_detail as D  # 2026-12-13: more detail once you come close
        how, at = D.close_of(look)
        near = QtW.QComboBox(); near.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        win._close_cb = near
        near.setMinimumContentsLength(14)  # (2026-12-15: without it the box shrank to one letter in the flow row)
        for t, d in D.CLOSE:
            near.addItem(t, d)
        near.setCurrentIndex(max(0, near.findData(how)))
        near.setToolTip("What the model turns into when you come close (zoom in, or a close-up in the movie): the "
                        "molecular surface at 2.5 Å, a cartoon of ribbons (helices and strands), or every atom. It is "
                        "made the first time you come close, then kept.")
        near.activated.connect(lambda j: put_look(close=near.itemData(j)))
        share = QtW.QSpinBox(); share.setRange(5, 100); share.setSuffix(" % of the picture"); share.setPrefix("from ")
        share.setValue(int(round(100 * at))); share.setEnabled(how != "same")
        share.setToolTip("How close: the change happens once the model fills this much of the picture's height")
        share.editingFinished.connect(lambda: put_look(close_at=share.value() / 100.0))
        form.addRow("Close up", flow_row(near, share))
    elif m.get("kind") == "mesh":  # 2026-12-15: a .glb's pieces and full detail close up
        try:
            mf = M.read(m["path"])
        except UserError:
            mf = None
        if mf is not None and mf.pieces:
            win._glb_notes = []; notes_rows(win, form, mf, m)
            cl = QtW.QComboBox()
            for t, d in M.MESH_COLOURS:
                cl.addItem(t, d)
            cl.setCurrentIndex(max(0, cl.findData(look.get("colour", "file"))))
            cl.setToolTip("As in the file: the colours it was saved with (ChimeraX). One colour: the legend's. By "
                          "piece: each piece in a colour of TomoReveal's own")
            cl.activated.connect(lambda j: put_look(colour=cl.itemData(j)))
            form.addRow("Colours", cl)
            chain_rows(win, form, mid, mf, look, put_look)
        if mf is not None and mf.mesh.n_cells > M.FAR_TRIANGLES:
            from . import model_detail as D
            how, at = D.close_of(look, "mesh")
            near = QtW.QComboBox()
            for t, d in D.CLOSE_MESH:
                near.addItem(t, d)
            near.setCurrentIndex(max(0, near.findData(how)))
            near.setToolTip(f"This mesh has {mf.mesh.n_cells:,} triangles: away from its close-up a lighter copy "
                            f"({M.FAR_TRIANGLES:,}) is drawn. Full detail: all of it once you come close")
            near.activated.connect(lambda j: put_look(close=near.itemData(j)))
            share = QtW.QSpinBox(); share.setRange(5, 100); share.setSuffix(" % of the picture"); share.setPrefix("from ")
            share.setValue(int(round(100 * at))); share.setEnabled(how != "same")
            share.setToolTip("How close: the change happens once the model fills this much of the picture's height")
            share.editingFinished.connect(lambda: put_look(close_at=share.value() / 100.0))
            form.addRow("Close up", flow_row(near, share))
    elif m.get("kind") == "map":
        try:
            mf = M.read(m["path"]); a = mf.map[0]; lo, hi = float(np.percentile(a, 50)), float(a.max())
            cur = look.get("contour"); cur = M.default_contour(mf) if cur is None else float(cur)
        except Exception:  # noqa: BLE001 (the note in the Data step says why)
            lo, hi, cur = 0.0, 1.0, 0.5
        sl = QtW.QSlider(QtC.Qt.Horizontal); sl.setRange(0, 1000); span = (hi - lo) or 1.0
        sl.setValue(int(round(1000 * (cur - lo) / span))); val = QtW.QLabel(f"{cur:.4g}"); val.setFixedWidth(64)
        sl.setToolTip("The contour level: the surface is drawn where the map is above it. Lower: more is shown")
        sl.valueChanged.connect(lambda x: val.setText(f"{lo + span * x / 1000:.4g}"))
        sl.sliderReleased.connect(lambda: put_look(contour=round(lo + span * sl.value() / 1000, 6)))
        form.addRow("Contour", flow_row(sl, val))
    lead = follow_row(win, form, mid)  # 2026-12-15: in the place of another model
    if lead is None:
        place = m.get("place") or {}
        fitb = QtW.QPushButton("Fit into an object…")  # 2026-12-14
        fitb.setToolTip("Click the segmented object this structure belongs to (a ribosome, a membrane protein): it is "
                        "turned and moved until it fills that object best. Shift-click: its middle just goes there.")
        fitb.clicked.connect(lambda _=False: win.clicks.start(FitModel(mid)))
        click = QtW.QPushButton("Stand on a surface…")
        click.setToolTip("Click a spot on a structure: the model stands on its surface there. Shift-click: its middle goes there")
        click.clicked.connect(lambda _=False: win.clicks.start(PlaceModel(mid)))
        on = place.get("on") or {}
        ax = QtW.QComboBox()
        for t, d in (("Z up", "z"), ("X up", "x"), ("Y up", "y")):
            ax.addItem(t, d)
        ax.setCurrentIndex(max(0, ax.findData(on.get("axis", "z"))))
        ax.setToolTip("Which axis of the model points away from the surface it stands on (the model file's own X, Y or Z)")

        def restand(axis=None, spin=None):
            mm = M.find(win.spec, mid); o = ((mm or {}).get("place") or {}).get("on")
            if mm is None:  # (gone meanwhile, for example by Undo)
                return
            if not o or o.get("structure") is None:
                mm["place"] = {**(mm.get("place") or {}), "on": {**(o or {}), "axis": axis or (o or {}).get("axis", "z"),
                                                                  "spin": (o or {}).get("spin", 0.0) if spin is None else spin}}
                win.editor.commit(); return
            k = win.st.ds.id_of(o["structure"])
            if k is None or k not in win.st.ds.meshes:
                return
            try:
                mf = M.read(mm["path"]); pos = o["point"]; n = M.normal_at(win.st.ds.meshes[k], pos)
                put_place(M.stand_on(mf, mm.get("look"), pos, n, voxel(win), axis=axis or o.get("axis", "z"),
                                     spin=o.get("spin", 0.0) if spin is None else spin, structure=o["structure"],
                                     scale=M.scale_of(mm.get("place"))))
            except Exception as exc:  # noqa: BLE001
                win.say(f"Could not place the model: {exc}", "err")
        ax.activated.connect(lambda j: restand(axis=ax.itemData(j)))
        spin = QtW.QDoubleSpinBox(); spin.setRange(-180, 180); spin.setDecimals(0); spin.setSingleStep(15); spin.setSuffix(" °"); spin.setPrefix("turn ")
        spin.setValue(float(on.get("spin", 0.0))); spin.setToolTip("Turn the model about the axis it stands on")
        spin.editingFinished.connect(lambda: restand(spin=float(spin.value())))
        along = QtW.QPushButton("Lay along a filament…")
        along.setToolTip("Click a filament (or any long structure): the model's longest direction lies along it there, its "
                         "middle on the filament's middle line. Turn it with Rotation or Turn with the mouse afterwards.")
        along.clicked.connect(lambda _=False: win.clicks.start(PlaceModel(mid, along=True)))
        put = QtW.QPushButton("Put it where I click…")  # 2026-12-15
        put.setToolTip("Click a spot in the picture: the model's middle goes there, turned as it is now. Enough for a "
                       "movie where a box marks the model until its close-up.")
        put.clicked.connect(lambda _=False: win.clicks.start(PutModel(mid))); win._put_btn = put
        form.addRow("Place", flow_row(put, fitb, along))
        fit_rows(win, form, mid, place)
        form.addRow("", flow_row(click, ax, spin))
        c = place.get("centre") or [0.0, 0.0, 0.0]
        pos = []
        for i, n in enumerate("xyz"):
            s = QtW.QDoubleSpinBox(); s.setRange(-100000, 100000); s.setDecimals(1); s.setPrefix(f"{n} "); s.setValue(float(c[i]))
            s.setToolTip(f"Where the model's middle is, along {n.upper()} (voxels of the volume as shown)"); pos.append(s)

        def moved():
            mm = M.find(win.spec, mid)
            if mm is not None:
                p = M.put_at([s.value() for s in pos], mm.get("place"))
                if p.get("fit"):
                    p["fit"] = {**p["fit"], "moved": True}
                put_place(p)
        for s in pos:
            s.editingFinished.connect(moved)
        form.addRow("Position", flow_row(*pos))
        size = QtW.QDoubleSpinBox(); size.setRange(M.SCALE_MIN, M.SCALE_MAX); size.setDecimals(2); size.setSingleStep(0.1)
        size.setSuffix(" × its real size"); size.setValue(M.scale_of(place)); win._model_size = size
        size.setToolTip("How big the model is drawn: 1 = its real size in the tomogram's scale. Also: drag a corner of "
                        "its box in the picture while these settings are open (drag inside the box to move it). Any "
                        "other size is not to scale, and the methods text says so.")

        def resized():
            mm = M.find(win.spec, mid)
            if mm is None or abs(M.scale_of(mm.get("place")) - size.value()) < 1e-6:
                return
            p = dict(mm.get("place") or {}); p.pop("scale", None)
            if abs(size.value() - 1.0) > 1e-6:
                p["scale"] = round(float(size.value()), 4)
            if p.get("centre") is None:
                p["centre"] = [s.value() for s in pos]
            put_place(p)
        size.editingFinished.connect(resized)
        real = QtW.QPushButton("Real size"); real.setEnabled(abs(M.scale_of(place) - 1.0) > 1e-6)
        real.setToolTip("Back to the model's real size (1 ×)")
        real.clicked.connect(lambda _=False: (size.setValue(1.0), resized()))
        form.addRow("Size", flow_row(size, real))
        clip_row(win, form, mid)
        ang = _angles(place); rot = []
        for i, n in enumerate("XYZ"):
            s = QtW.QDoubleSpinBox(); s.setRange(-180, 180); s.setDecimals(0); s.setSingleStep(15); s.setPrefix(f"{n} "); s.setSuffix(" °")
            s.setValue(round(ang[i])); s.setToolTip(f"The model's rotation about the volume's {n} axis"); rot.append(s)

        def turned():
            mm = M.find(win.spec, mid)
            if mm is not None:
                p = dict(mm.get("place") or {}); p["rot"] = _from_angles(*[s.value() for s in rot]); p.pop("on", None)
                if p.get("fit"):
                    p["fit"] = {**p["fit"], "moved": True}
                if p.get("centre") is None:
                    p["centre"] = [s.value() for s in pos]
                put_place(p)
        for s in rot:
            s.editingFinished.connect(turned)
        mouse = QtW.QPushButton("Turn with the mouse"); mouse.setCheckable(True)
        mouse.setChecked(getattr(win, "model_turn", None) == mid)
        mouse.setToolTip("While this is on, a left drag on the picture turns the model itself (not the view), about its "
                         "middle, as in ChimeraX. Right drag and the wheel still move the view. Esc or a second click ends it.")
        mouse.toggled.connect(lambda on: set_mouse_turn(win, mid if on else None)); win._model_turn_btn = mouse
        form.addRow("Rotation", flow_row(*rot))
        by = QtW.QDoubleSpinBox(); by.setRange(-180, 180); by.setDecimals(0); by.setSingleStep(15); by.setValue(90.0)
        by.setSuffix(" °"); by.setToolTip("How far one press turns the model about its own long axis")
        own = QtW.QPushButton("Turn about its own axis")
        own.setToolTip("Turn the model about its own long axis (the line along its longest direction), through its "
                       "middle, by the angle beside it")

        def own_turn():  # 2026-12-19 (the user: "rotate the model through its axis")
            mm = M.find(win.spec, mid)
            if mm is not None:
                try:
                    put_place(M.turned_about_own_axis(mm, by.value(), M.models_of(win.spec)))
                except (M.UserError, OSError) as exc:
                    win.say(f"The model could not be turned: {exc}", "err")
        own.clicked.connect(lambda _=False: own_turn()); win._own_turn_btn = own; win._own_turn_by = by
        spin = QtW.QPushButton("Spin it in this part")
        spin.setToolTip("The selected part spins the model once about its own long axis (change the move in the "
                        "part's settings: turn, rock, how many turns)")

        def own_spin():  # 2026-12-19: the part's object move, about the model's own axis
            from . import objects as ob
            pid = win.selected_part; part = win.parts_panel.part(pid) if pid else None
            if part is None or part.get("type") in ("card", "clip"):
                win.say("Select the part that should spin the model first (on the timeline).", "err")
                return
            win.parts_panel.set(pid, "object_move", ob.new_move([(key, None)], kind="spin", axis="own"), rebuild=True)
            win.say("This part now spins the model about its own axis. Its settings say how.", "ok")
        spin.clicked.connect(lambda _=False: own_spin()); win._own_spin_btn = spin
        form.addRow("Own axis", flow_row(own, by)); form.addRow("", spin); form.addRow("", mouse)
    form.addRow(PartsChecks(win, key))  # 3.13: only some parts of the movie (2026-12-13: a list you can see)
    marker_row(win, form, mid)  # 2026-12-15
    rm = QtW.QPushButton("Remove model"); rm.setToolTip("Remove this model from the project (the file is not touched)")
    rm.clicked.connect(lambda _=False: remove(win, mid))
    form.addRow("", rm)


def shown_parts(spec, key):
    """The parts (that are on) in which a structure is not hidden by the part's own choice (part["each"])."""
    return [p for p in spec.get("shots") or [] if p.get("on", True) and (p.get("each") or {}).get(key) != "hide"]


def parts_text(spec, key):
    on = [p for p in spec.get("shots") or [] if p.get("on", True)]; ids = [p["id"] for p in spec.get("shots") or []]
    shown = shown_parts(spec, key)
    if len(shown) == len(on):
        return "all parts"
    if not shown:
        return "no part"
    return "part" + ("s " if len(shown) > 1 else " ") + ", ".join(str(ids.index(p["id"]) + 1) for p in shown)


def parts_button(win, key):
    """'Shown in: all parts ▾': a menu of the movie's parts, ticked where the model shows (one Undo step a click).
    The same as its eye per part in the Structures and Movie steps."""
    from .gui_theme import part_icon
    from .gui_visibility import set_hidden
    from .storyboard import part_name
    b = QtW.QToolButton(); b.setPopupMode(QtW.QToolButton.InstantPopup); b.setText(parts_text(win.spec, key))
    b.setToolTip("The parts of the movie this model is in. Untick a part to leave the model out of it (it fades out "
                 "and in at the part's edges, like a structure hidden with its eye in that part).")
    m = QtW.QMenu(b); m.setToolTipsVisible(True); b.setMenu(m)

    def fill():
        m.clear()
        a = m.addAction("All parts", lambda: (show_everywhere(win, key), _done()))
        a.setToolTip("Show the model in every part")
        m.addSeparator()
        for i, p in enumerate(win.spec.get("shots") or []):
            if not p.get("on", True):
                continue
            act = m.addAction(part_icon(p), f"{i + 1}  {part_name(p, win.spec, win.st.ds)}")
            act.setCheckable(True); act.setChecked((p.get("each") or {}).get(key) != "hide")
            act.toggled.connect(lambda on, pid=p["id"]: (set_hidden(win, pid, key, not on), _done()))

    def _done():
        b.setText(parts_text(win.spec, key))
    m.aboutToShow.connect(fill); b.fill = fill
    return b


class PartsChecks(QtW.QWidget):
    """2026-12-13 (the drop-down 'Shown in: parts 1, 3' was hard to understand): the movie's parts, each with a tick
    box, ticked where the model shows; buttons for the usual choices (every part, only the selected part, from the
    selected part on), and one sentence saying what that gives. Every click is one Undo step."""

    WHAT = "the model"  # (ColourParts: "its colours")

    def __init__(self, win, key, title="In which parts of the movie"):
        from .gui_widgets import flow_row
        super().__init__(); self.win, self.key = win, key; self.boxes = {}; self.attach()
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 6, 0, 0); v.setSpacing(2)
        head = QtW.QLabel(f"<b>{title}</b>"); v.addWidget(head)
        w = self.WHAT
        self.every = QtW.QPushButton("Every part"); self.every.setToolTip(f"Show {w} in every part of the movie")
        self.only = QtW.QPushButton("Only this part"); self.only.setToolTip(f"Show {w} only in the part selected on the timeline")
        self.after = QtW.QPushButton("From this part on")
        self.after.setToolTip(f"Leave {w} out of the parts before the selected one: it comes in the selected part and stays")
        self.every.clicked.connect(lambda: self.choose("every")); self.only.clicked.connect(lambda: self.choose("only"))
        self.after.clicked.connect(lambda: self.choose("after"))
        v.addWidget(flow_row(self.every, self.only, self.after))
        self.list = QtW.QVBoxLayout(); self.list.setContentsMargins(0, 0, 0, 0); self.list.setSpacing(0); v.addLayout(self.list)
        self.says = QtW.QLabel(); self.says.setWordWrap(True); self.says.setStyleSheet("color: palette(placeholder-text)")
        v.addWidget(self.says)
        self.setToolTip(f"Tick the parts {w} {'are' if w.startswith('its') else 'is'} in. From one part to the next it fades out or in.")
        self.sync()

    # ---- what the list stands for (ColourParts overrides these)
    def attach(self):
        self.win._parts_checks = self

    def shown_in(self, p):
        return (p.get("each") or {}).get(self.key) != "hide"

    def apply(self, show):
        set_parts(self.win, self.key, show)

    def sentence(self):
        return words(self.win.spec, self.key)

    def _parts(self):
        return [p for p in self.win.spec.get("shots") or [] if p.get("on", True)]

    def sync(self):
        """The boxes, the buttons and the sentence as the parts are now (rows made again only when the parts change)."""
        from .gui_theme import part_icon
        from .storyboard import part_name
        w = self.win; parts = self._parts(); ids = [p["id"] for p in w.spec.get("shots") or []]
        if list(self.boxes) != [p["id"] for p in parts]:
            from .gui_data import clear_layout
            clear_layout(self.list); self.boxes = {}
            for p in parts:
                b = QtW.QCheckBox(f"{ids.index(p['id']) + 1}  {part_name(p, w.spec, w.st.ds)}"); b.setIcon(part_icon(p))
                b.setToolTip(f"Ticked: {self.WHAT} in this part. Unticked: left out of it")
                b.toggled.connect(lambda on, pid=p["id"]: self.tick(pid, on)); self.list.addWidget(b); self.boxes[p["id"]] = b
        for p in parts:
            b = self.boxes[p["id"]]; b.blockSignals(True); b.setChecked(self.shown_in(p)); b.blockSignals(False)
        sel = w.parts_panel.part(w.selected_part) if w.selected_part else None
        n = ids.index(sel["id"]) + 1 if sel is not None and sel in parts else None
        self.only.setEnabled(n is not None); self.after.setEnabled(n is not None)
        self.only.setText(f"Only part {n}" if n else "Only this part"); self.after.setText(f"From part {n} on" if n else "From this part on")
        self.says.setText(self.sentence())

    def tick(self, pid, on):
        show = {p["id"] for p in self._parts() if (self.shown_in(p) if p["id"] != pid else on)}
        self.apply(show); self.sync()

    def choose(self, how):
        w = self.win; parts = self._parts(); ids = [p["id"] for p in parts]
        sel = w.selected_part if w.selected_part in ids else None
        if how == "every":
            show = set(ids)
        elif sel is None:
            return
        elif how == "only":
            show = {sel}
        else:
            show = set(ids[ids.index(sel):])
        self.apply(show); self.sync()


def sync_parts_checks(win):
    """The parts lists again (the model's, a structure's colours'; another part selected, parts changed, undo), when on screen."""
    from shiboken6 import isValid
    for name in ("_parts_checks", "_colour_parts"):
        w = getattr(win, name, None)
        if w is not None and isValid(w) and win.spec is not None:
            w.sync()


def words(spec, key):
    """One sentence on where the model is: every part, no part, or the parts by number (runs joined: 'parts 3 to 6')."""
    on = [p for p in spec.get("shots") or [] if p.get("on", True)]; ids = [p["id"] for p in spec.get("shots") or []]
    shown = shown_parts(spec, key)
    if len(shown) == len(on):
        return "The model is in every part."
    mk = M.marker_of(M.find(spec, key.split(":", 1)[1].split("#")[0]) if ":" in key else None)  # 2026-12-15
    if not shown:
        mark = {"box": "a box", "outline": "a box's edges", "dot": "a dot"}.get(mk)
        return (f"The model itself is in no part yet: {mark} marks where it is. Add a zoom-in to show it (+ Add a "
                "part ▸ Zoom into a model)." if mark else "The model is in no part: it is not in the movie.")
    nums = [ids.index(p["id"]) + 1 for p in shown]; runs = []
    for n in nums:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    text = ", ".join(f"{a}" if a == b else f"{a} and {b}" if b == a + 1 else f"{a} to {b}" for a, b in runs)
    elsewhere = {"box": " Elsewhere a box marks where it is.", "outline": " Elsewhere a box's edges mark where it is.",
                 "dot": " Elsewhere a dot marks where it is."}.get(mk, "")
    return (f"The model is in part{'s' if len(nums) > 1 else ''} {text} only. It fades in and out where it starts and "
            "stops." + elsewhere)


def set_parts(win, key, show):
    """The model in the parts with ids in `show` and left out of the others: one Undo step."""
    changed = False
    for p in win.spec.get("shots") or []:
        if not p.get("on", True):
            continue
        each = dict(p.get("each") or {}); hide = p["id"] not in show
        if hide == (each.get(key) == "hide"):
            continue
        changed = True
        if hide:
            each[key] = "hide"
        else:
            each.pop(key, None)
        if each:
            p["each"] = each
        else:
            p.pop("each", None)
    if changed:
        win.editor.commit()


def model_swap_parts(win, key, margin=2.0):
    """The structures whose surfaces lie under a model (inside its box, a little larger), most first: what turns into it."""
    ds = win.st.ds; mk = ds.id_of(key); box = ds.bbox.get(mk) if mk is not None else None
    if box is None:
        return []
    lo = np.array([box[2].start, box[1].start, box[0].start], float) - margin
    hi = np.array([box[2].stop, box[1].stop, box[0].stop], float) + margin
    got = []
    for k, mesh in ds.meshes.items():
        ck = ds.classes[k]["key"]
        if k == mk or ck.startswith("model:") or not (win.spec["classes"].get(ck) or {}).get("show", True):
            continue
        p = np.asarray(mesh.points, float)
        n = int(np.all((p >= lo) & (p <= hi), axis=1).sum()) if len(p) else 0
        if n:
            got.append((n, ck))
    return [ck for n, ck in sorted(got, reverse=True)]


def swap_rows(panel, pid, p, form):
    """A close-up that turns a segmentation into a model (2026-12-13): which structures fade out, and when."""
    from .gui_widgets import flow_row
    from .storyboard import swap_of
    w = swap_of(p); win = panel.win
    if w is None:
        return
    names = [(win.spec["classes"].get(k) or {}).get("name", k) for k in w["out"]] or ["nothing"]
    model = next((m.get("name") for m in M.models_of(win.spec) if M.key_of(m) in w["in"]), "the model")
    lab = QtW.QLabel(f"{', '.join(names)} → {model}"); lab.setWordWrap(True)
    lab.setToolTip("These structures fade out while the model fades in, as the camera flies in")
    a, b = (QtW.QSpinBox() for _ in range(2))
    for s, v, t in ((a, w["at"][0], "starts at "), (b, w["at"][1], "done at ")):
        s.setRange(0, 100); s.setSuffix(" %"); s.setPrefix(t); s.setValue(int(round(v * 100)))
        s.setToolTip("When the change starts and ends, as a share of the part (0 % = its start, 100 % = its end)")

    def put():
        q = win.parts_panel.part(pid)
        if q is None or not isinstance(q.get("swap"), dict):
            return
        lo, hi = sorted((a.value() / 100.0, b.value() / 100.0))
        win.parts_panel.set(pid, "swap", dict(q["swap"], at=[lo, hi]))
    a.editingFinished.connect(put); b.editingFinished.connect(put)
    off = QtW.QPushButton("Keep both"); off.setToolTip("Stop the change: the segmentation and the model both show in this part")
    off.clicked.connect(lambda _=False: win.parts_panel.set(pid, "swap", None, rebuild=True))
    how = QtW.QComboBox(); how.setObjectName("swap_how")
    how.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    for label, key in SWAP_HOW:
        how.addItem(label, key)
    how.setCurrentIndex(max(0, how.findData(w["style"])))
    how.setToolTip("How the segmentation turns into the model: Cross-fade (one fades out as the other fades in), "
                   "Sharpen (the model first looks like the segmentation, blurred, then sharpens), or Ghost (the "
                   "segmentation stays around the model, see-through)")

    def put_how(_i):
        q = win.parts_panel.part(pid)
        if q is None or not isinstance(q.get("swap"), dict) or q["swap"].get("style", "crossfade") == how.currentData():
            return
        win.parts_panel.set(pid, "swap", dict(q["swap"], style=how.currentData()))
    how.currentIndexChanged.connect(put_how)
    from . import storyboard as sb
    when = QtW.QComboBox(); when.setObjectName("swap_when")  # 2026-12-16
    when.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    for label, key in SWAP_WHEN:
        when.addItem(label, key)
    when.setCurrentIndex(max(0, when.findData(sb.zoom_order(p))))
    when.setToolTip("While zooming: the model fades in as the camera flies in. After the zoom: the camera zooms in to "
                    "the box (or the segmentation) first, and only then does the model fade in. Sets the starts at / "
                    "done at shares below.")

    def put_when(_i):
        q = win.parts_panel.part(pid)
        if q is None or not isinstance(q.get("swap"), dict) or sb.zoom_order(q) == when.currentData():
            return
        w2, push = sb.with_zoom_order(q, when.currentData())
        win.parts_panel.set_many(pid, {"swap": w2, "push": push}, rebuild=True)
    when.currentIndexChanged.connect(put_when)
    form.addRow("Turns into", lab); form.addRow("How", how); form.addRow("When", when); form.addRow("", flow_row(a, b, off))


SWAP_HOW = (("Cross-fade", "crossfade"), ("Sharpen", "sharpen"), ("Ghost", "ghost"))
SWAP_WHEN = (("While zooming in", "together"), ("After the zoom", "first"))


def show_everywhere(win, key):
    """The model in every part again: one Undo step."""
    changed = False
    for p in win.spec.get("shots") or []:
        each = p.get("each") or {}
        if each.get(key) == "hide":
            each = {k: v for k, v in each.items() if k != key}; changed = True
            if each:
                p["each"] = each
            else:
                p.pop("each", None)
    if changed:
        win.editor.commit()



# ---- 2026-12-13: close-up meshes made in a thread, and turning a model with the mouse

def make_details(win):
    """Make the close-up meshes the last picture asked for (ren.model_pending) in a thread, then draw again. One that can't
    be made is remembered with its reason (ren.model_failed): it is said once, and tried again only when its file or its
    settings have changed."""
    ren, bg = win.st.ren, win.background
    if ren is None or not getattr(ren, "model_pending", None) or bg.busy("detail"):
        return
    from . import model_detail as D
    jobs = []

    def prepare():
        r = win.st.ren; jobs.extend(getattr(r, "model_pending", None) and r.model_pending.values() or [])
        if not jobs:
            return None
        r.model_pending = {}

        def work(cancelled):
            failed = []
            for m, vox, how in jobs:
                if cancelled():
                    break
                key = D.asked_key(m, vox, how)
                try:
                    D.detail(m, vox, how)
                except Exception as exc:  # noqa: BLE001 (the far view stays; the reason also goes to the log)
                    print(f"  note: the close-up of {m.get('name')} could not be made: {type(exc).__name__}: {exc}", flush=True)
                    failed.append((key, m, _why(exc)))
            return failed
        return work

    def then(failed):
        r = win.st.ren
        for key, m, why in failed if isinstance(failed, list) and r is not None else ():
            said = {(p, w) for p, w in r.model_failed.values()}; r.model_failed[key] = (m["path"], why)
            if (m["path"], why) not in said:
                win.say(f"The close-up view of {m.get('name') or 'the model'} could not be made: {why}. Its usual view is shown.", "err")
        win.schedule(0)
    bg.ask("detail", prepare, then, line="Making the model's close-up view ...", stops=False)


def _why(exc):
    """A failure in a few words, without a full stop."""
    if isinstance(exc, FileNotFoundError):
        return "its file is not there"
    return (str(exc) or type(exc).__name__).rstrip(".")


def set_mouse_turn(win, mid):
    """Turn model mid with left drags (None: the view again)."""
    win.model_turn = mid
    if mid is None:
        if getattr(win, "banner", None) is not None:
            win.banner.show_text("")
        b = getattr(win, "_model_turn_btn", None)
        try:
            if b is not None and b.isChecked():
                b.blockSignals(True); b.setChecked(False); b.blockSignals(False)
        except RuntimeError:  # (its form was made again)
            pass
        return
    win.clicks.end()
    msg = "Drag to turn the model. Esc or Turn with the mouse again ends it."
    if getattr(win, "banner", None) is not None:
        win.banner.show_text(msg)
    else:
        win.say(msg)


def _model_key(win, mid):
    ds = win.st.ds
    return next((k for k, c in (ds.classes.items() if ds is not None else []) if c.get("key") == f"model:{mid}#1"), None)


def turn_drag(win, d, dx, dy):
    """A left drag while turning a model: shown at once (a matrix on its actor), the place written on release."""
    mid = win.model_turn; m = M.find(win.spec, mid); k = _model_key(win, mid); ren = win.st.ren
    if m is None or k is None or ren is None:
        return
    _pos, _foc, right, up, _d = ren.camera_frame()
    from . import orient
    R = orient.rotation(np.asarray(up, float), 0.5 * dx) @ orient.rotation(np.asarray(right, float), 0.5 * dy)
    from .gui_boxdrag import target_place
    c = np.asarray((target_place(win, m)[0] or {}).get("centre") or [0, 0, 0], float)
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = c - R @ c
    d["model_R"] = R; ren.model_live = {k: T}; win.schedule(0, rough=True)


def turn_done(win, d):
    ren = win.st.ren
    if ren is not None:
        ren.model_live = {}
    R = d.get("model_R"); m = M.find(win.spec, win.model_turn) if getattr(win, "model_turn", None) else None
    if R is None or m is None:
        win.schedule(0); return
    from . import orient
    from .gui_boxdrag import target_place
    here_p, step = target_place(win, m)  # (2026-12-17: in a step, the step's own place)
    p = dict(here_p or {}); p["rot"] = [round(float(v), 6) for v in orient.from_matrix(R @ M.rot_of(p))]
    p.pop("on", None)
    if step is not None:
        from . import gui_steps
        gui_steps.put_place(win, step, m, p); return
    if p.get("fit"):
        p["fit"] = {**p["fit"], "moved": True}
    m["place"] = p; win.editor.commit()


# ---- 2026-12-16: clipping a model (like ChimeraX's clip planes) and chains hidden in some parts ----
CLIPS = (("Box", "box", "A box around the model, cutting nothing yet: drag its faces in the picture (or set them on "
          "the right) to cut into the model"),
         ("Front half", "half", "Cut away the half of the model nearest the camera, so its inside shows"),
         ("Thin slab", "slab", "Keep a thin slice through the middle of the model, facing the camera, like a section"))


def model_box(win, key):
    """(lo, hi) of a model's voxels (x y z, inclusive), or None."""
    ds = win.st.ds; kk = ds.id_of(key) if ds is not None else None
    b = ds.bbox.get(kk) if kk is not None else None
    if b is None:
        return None
    return (np.array([b[2].start, b[1].start, b[0].start], float), np.array([b[2].stop - 1, b[1].stop - 1, b[0].stop - 1], float))


def clip_cut(how, key, lo, hi, towards, shape, name):
    """The cut a Clip button adds for the model key (a cut that applies to it alone)."""
    from . import cuts as cm
    if how == "half":
        return cm.open_cut("plane", [key], lo, hi, towards, shape, name=name)
    c = cm.new_cut("box", shape, name=name, applies_to=[key], keep="inside")
    box = {a: [int(np.floor(lo[i])), int(np.ceil(hi[i]))] for i, a in enumerate("xyz")}
    if how == "slab":  # thin across the axis that faces the camera most
        i = int(np.argmax(np.abs(towards))); a = "xyz"[i]; mid = (lo[i] + hi[i]) / 2.0
        half = max(1.0, (hi[i] - lo[i]) / 12.0)
        box[a] = [int(np.floor(mid - half)), int(np.ceil(mid + half))]
    c["box"] = box
    return c


def clip_model(win, mid, how):
    """Add a cut for one model, on in the selected part only (else every part), and show its settings and handles."""
    from . import cuts as cm
    from .gui_cuts import select_cut
    m = M.find(win.spec, mid)
    if m is None or win.st.ds is None or win.st.ren is None:
        return None
    key = M.key_of(m); got = model_box(win, key)
    if got is None:
        win.say("The model has no place in the tomogram yet, so there is nothing to clip.", "warn"); return None
    lo, hi = got; cpos = np.asarray(win.st.ren.camera_frame()[0], float)
    towards = cpos - (lo + hi) / 2.0
    n = len(cm.cuts_of(win.spec)) + 1; word = dict((d, t) for t, d, _ in CLIPS)[how].lower()
    c = clip_cut(how, key, lo, hi, towards, win.st.ds.shape, f"Cut {n} ({m.get('name') or 'model'}: {word})")
    pid = win.selected_part if win.parts_panel.part(win.selected_part) is not None else None
    if pid is not None:
        c["only_in"] = [pid]
    win.spec.setdefault("cuts", []).append(c); win.editor.commit()
    if win.steps.currentIndex() != win.STEP_MOVIE:
        win.show_step(win.STEP_MOVIE)
    select_cut(win, c["id"])
    where = f"in part {win.spec['shots'].index(win.parts_panel.part(pid)) + 1} only" if pid is not None else "in every part"
    win.say(f"Added {c['name']}, {where}. Drag its handles in the picture, or set it on the right; Delete there "
            "removes it.", "ok")
    return c


def clip_row(win, form, mid):
    from .gui_widgets import flow_row
    bs = []
    for text, how, tip in CLIPS:
        b = QtW.QPushButton(text); b.setToolTip(tip + ". It cuts this model only, in the selected part (no part "
                                                       "selected: every part).")
        b.clicked.connect(lambda _=False, how=how: clip_model(win, mid, how)); bs.append(b)
    win._clip_btns = bs
    form.addRow("Clip", flow_row(*bs))


def chains_of_model(m):
    """(model file, [(chain id, name)]) of a model with more than one chain or piece, else (None, [])."""
    try:
        mf = M.read(m["path"])
    except (UserError, OSError, KeyError):
        return None, []
    if len(mf.chains or []) < 2:
        return None, []
    names = M.chain_names(m.get("look"), mf)
    return mf, [(c, names.get(c) or (mf.pieces[i].get("name") if mf.pieces and mf.pieces[i].get("name") else c))
                for i, c in enumerate(mf.chains)]


def set_chains_hidden(win, pid, key, hidden):
    """The chains of model key hidden in part pid (a list; empty = all shown), as one edit."""
    from .parts import chains_hidden_in
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):
        return
    own = chains_hidden_in(p); was = set(own.get(key, []))
    if hidden:
        own[key] = sorted({str(c) for c in hidden})
    else:
        own.pop(key, None)
    if own != chains_hidden_in(p):
        win.parts_panel.set(pid, "chains_hidden", own or None)
        ask_how(win, pid, key, set(own.get(key, [])) ^ was)


def set_chain_look(win, pid, key, c, opacity=None, colour=None):
    """A chain's opacity (0..1) or own colour ("" = none) in part pid only, as one edit."""
    from .chain_moves import chain_look_of
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):
        return
    own = chain_look_of(p); e = dict(own.get(key, {}).get(c, {}))
    if opacity is not None:
        if opacity >= 0.9995:
            e.pop("opacity", None)
        else:
            e["opacity"] = round(float(opacity), 3)
    if colour is not None:
        if colour:
            e["colour"] = colour
        else:
            e.pop("colour", None)
    d = dict(own.get(key, {}))
    if e:
        d[c] = e
    else:
        d.pop(c, None)
    if d:
        own[key] = d
    else:
        own.pop(key, None)
    if own != chain_look_of(p):
        win.parts_panel.set(pid, "chain_look", own or None, rebuild=colour is not None)


def ask_colour(win, start):
    """A colour from the colour dialog ("#rrggbb"), or None. Tests replace this."""
    from PySide6 import QtGui as QtG
    c = QtW.QColorDialog.getColor(QtG.QColor(start or "#ffffff"), win, "Colour of the chain in this part")
    return c.name() if c.isValid() else None


def pick_chain_colour(win, pid, key, c):
    from .chain_moves import chain_look_of
    p = win.parts_panel.part(pid)
    got = ask_colour(win, chain_look_of(p).get(key, {}).get(c, {}).get("colour")) if p is not None else None
    if got:
        set_chain_look(win, pid, key, c, colour=got)


def part_before(win, pid):
    """The part played before part pid (cards and clips left out), or None."""
    on = [p for p in win.spec["shots"] if p.get("on", True) and p.get("type") not in ("card", "clip")]
    ids = [p["id"] for p in on]
    return on[ids.index(pid) - 1] if pid in ids and ids.index(pid) > 0 else None


def changed_chains(win, pid, key):
    """(chains leaving at the start of part pid, chains coming back) compared with the part before."""
    from .parts import chains_hidden_in
    p = win.parts_panel.part(pid); before = part_before(win, pid)
    now = set(chains_hidden_in(p).get(key, [])); then = set(chains_hidden_in(before).get(key, [])) if before else set()
    return sorted(now - then), sorted(then - now)


def set_go(win, pid, key, how):
    from .chain_moves import go_of
    p = win.parts_panel.part(pid)
    if p is None or go_of(p, key) == how or win.editor.is_locked(pid):
        return
    own = dict(p.get("chains_go") or {}); own[key] = how
    if how == "fade":
        own.pop(key)
    win.parts_panel.set(pid, "chains_go", own or None)


def ask_how(win, pid, key, flipped):
    """2026-12-16 (the user's choice): a chain hidden here but shown in the part before (or the other way round) is
    noticed at once, and a message offers how it goes (Fade if nothing is chosen; Chains go in the part changes it)."""
    from .chain_moves import HOWS
    if not flipped or part_before(win, pid) is None:
        return
    going, coming = changed_chains(win, pid, key)
    moving = [c for c in going + coming if c in flipped]
    if not moving:
        return
    m = next((x for x in M.models_of(win.spec) if M.key_of(x) == key), {})
    _mf, chains = chains_of_model(m); names = dict(chains)
    n = win.spec["shots"].index(win.parts_panel.part(pid)) + 1
    who = ", ".join(str(names.get(c, c)) for c in moving)
    verb = "leaves" if moving[0] in going else "comes back"
    if len(moving) > 1:
        verb = "leave" if moving[0] in going else "come back"
    win.say(f"{who} {verb} at the start of part {n}. How?", "ok",
            [(t, lambda how=h: set_go(win, pid, key, how)) for t, h in HOWS])


class AssemblyDialog(QtW.QDialog):
    """Put a model together (or take it apart) chain by chain: the order (drag to change it, untick to leave a chain
    where it is), seconds between two chains, seconds of each chain's flight, and how they come."""

    def __init__(self, win, chains, cur, kind):
        from .chain_moves import ASSEMBLE_EACH, ASSEMBLE_GAP, HOWS
        super().__init__(win); self.setWindowTitle("Put the model together" if kind == "assemble" else "Take the model apart")
        v = QtW.QVBoxLayout(self)
        lab = QtW.QLabel("Drag the chains into the order they come in" if kind == "assemble" else
                         "Drag the chains into the order they leave in"); lab.setWordWrap(True); v.addWidget(lab)
        self.list = QtW.QListWidget(); self.list.setDragDropMode(QtW.QAbstractItemView.InternalMove)
        self.list.setToolTip("Drag a chain up or down to change when it comes; untick a chain to leave it in place")
        order = list((cur or {}).get("order") or []); names = dict(chains)
        ids = order + [c for c, _n in chains if c not in order]
        for c in ids:
            if c not in names:
                continue
            it = QtW.QListWidgetItem(str(names[c])); it.setData(QtC.Qt.UserRole, c)
            it.setFlags(it.flags() | QtC.Qt.ItemIsUserCheckable | QtC.Qt.ItemIsDragEnabled)
            it.setCheckState(QtC.Qt.Checked if (not order or c in order) else QtC.Qt.Unchecked); self.list.addItem(it)
        v.addWidget(self.list)
        f = QtW.QFormLayout(); v.addLayout(f)
        self.gap = QtW.QDoubleSpinBox(); self.gap.setRange(0.0, 20.0); self.gap.setSingleStep(0.1); self.gap.setSuffix(" s")
        self.gap.setValue(float((cur or {}).get("gap", ASSEMBLE_GAP)))
        self.gap.setToolTip("Seconds between one chain starting and the next (0: all at once)")
        self.each = QtW.QDoubleSpinBox(); self.each.setRange(0.1, 20.0); self.each.setSingleStep(0.1); self.each.setSuffix(" s")
        self.each.setValue(float((cur or {}).get("each", ASSEMBLE_EACH))); self.each.setToolTip("Seconds each chain takes")
        self.how = QtW.QComboBox()
        for t, h in HOWS:
            self.how.addItem("Flies in" if h == "fly" and kind == "assemble" else t, h)
        self.how.setCurrentIndex(max(0, self.how.findData((cur or {}).get("how", "fly"))))
        self.how.setToolTip("How each chain comes (or goes): flying along a curve, fading, growing or rising")
        f.addRow("Between chains", self.gap); f.addRow("Each chain", self.each); f.addRow("How", self.how)
        bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
        self.kind = kind

    def result_dict(self):
        order = [self.list.item(i).data(QtC.Qt.UserRole) for i in range(self.list.count())
                 if self.list.item(i).checkState() == QtC.Qt.Checked]
        return dict(kind=self.kind, order=order, gap=round(self.gap.value(), 3), each=round(self.each.value(), 3),
                    how=self.how.currentData())


def ask_assembly(win, chains, cur, kind):
    """The assembly chosen in AssemblyDialog, or None (Cancel). Tests replace this."""
    d = AssemblyDialog(win, chains, cur, kind)
    return d.result_dict() if d.exec() == QtW.QDialog.Accepted else None


def set_assembly(win, pid, key, kind):
    """Put together / Take apart in part pid's settings: asks the order, then one Undo step."""
    from .chain_moves import ASSEMBLE_REST, assembly_of, assembly_seconds
    p = win.parts_panel.part(pid); m = next((x for x in M.models_of(win.spec) if M.key_of(x) == key), None)
    if p is None or m is None or win.editor.is_locked(pid):
        return
    _mf, chains = chains_of_model(m)
    got = ask_assembly(win, chains, assembly_of(p).get(key), kind)
    if not got:
        return
    own = dict(p.get("assemble") or {})
    if got["order"]:
        own[key] = got
    else:
        own.pop(key, None)
    change = {"assemble": own or None}
    a = assembly_of({"assemble": own}).get(key) if got["order"] else None
    need = assembly_seconds(a) + ASSEMBLE_REST if a else 0.0
    secs = float(p.get("seconds", 5))
    if a and need > secs:  # 2026-12-18 (the user): the part lasts as long as its chains take, and a little more
        change["seconds"] = round(need, 2)
    win.parts_panel.set_many(pid, change, rebuild=True)
    if a:
        msg = ("The chains come together" if kind == "assemble" else "The chains leave") + f" over {assembly_seconds(a):.1f} s"
        win.say(msg + (f"; the part is now {need:.1f} s long so all of it shows." if "seconds" in change else "."), "ok")


def set_model_form(win, pid, key, how):
    """How model `key` is drawn in part pid (2026-12-17): None = as set for the model; one undo step."""
    from .frame_passes import MODELS, part_look
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):
        return
    cur = part_look(p); forms = dict(cur.get(MODELS) or {})
    if how is None:
        forms.pop(key, None)
    else:
        forms[key] = how
    if forms:
        cur[MODELS] = forms
    else:
        cur.pop(MODELS, None)
    win.parts_panel.set(pid, "look", cur or None)


def set_model_colour(win, pid, key, colour):
    """The colours of model `key` in part pid (2026-12-17): None = as set for the model; one undo step."""
    from .frame_passes import COLOURS_KEY, part_look
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):
        return
    cur = part_look(p); cols = {k: dict(v) for k, v in (cur.get(COLOURS_KEY) or {}).items()}
    e = cols.get(key, {})
    if colour is None:
        e.pop("colour", None)
    else:
        e["colour"] = colour
    if e:
        cols[key] = e
    else:
        cols.pop(key, None)
    if cols:
        cur[COLOURS_KEY] = cols
    else:
        cur.pop(COLOURS_KEY, None)
    win.parts_panel.set(pid, "look", cur or None)


def part_form_rows(panel, pid, p, form):
    """A part's own form of each model (cartoon, sticks ...): the change between two parts is a smooth dissolve."""
    from .frame_passes import MODEL_FORMS, model_forms_of
    from .storyboard import hidden_in
    win = panel.win; gone = hidden_in(p); own = model_forms_of(p); win._part_form_cbs = {}
    for m in M.models_of(win.spec):
        key = M.key_of(m)
        if key in gone or key in set(win.spec.get("removed") or []) or m.get("kind") == "map":
            continue
        cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        offered = MODEL_FORMS if m.get("kind", "atoms") == "atoms" else (MODEL_FORMS[0], MODEL_FORMS[1], ("full detail", "surface"))
        for t, v in offered:
            cb.addItem(t, v)
        cb.setCurrentIndex(max(0, cb.findData(own.get(key))) if own.get(key) else 0)
        cb.setToolTip(f"How {m.get('name') or 'the model'} is drawn in this part only (cartoon, sticks ...). Between two "
                      "parts drawn differently the picture changes smoothly from one to the other.")
        cb.activated.connect(lambda j, key=key, cb=cb: set_model_form(win, pid, key, cb.itemData(j)))
        win._part_form_cbs[key] = cb
        from .frame_passes import model_colours_of
        cc = QtW.QComboBox(); cc.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        cc.addItem("as set for the model", None)
        for t, v in (M.COLOURS if m.get("kind", "atoms") == "atoms" else M.MESH_COLOURS):
            cc.addItem(t, v)
        mine = model_colours_of(p).get(key, {}).get("colour")
        cc.setCurrentIndex(max(0, cc.findData(mine)) if mine else 0)
        cc.setToolTip(f"The colours of {m.get('name') or 'the model'} in this part only (by chain, by element ...). "
                      "Between two parts coloured differently the colours change smoothly.")
        cc.activated.connect(lambda j, key=key, cc=cc: set_model_colour(win, pid, key, cc.itemData(j)))
        win.__dict__.setdefault("_part_colour_cbs", {})[key] = cc
        from .gui_widgets import flow_row
        form.addRow(f"{m.get('name') or 'Model'} as", flow_row(cb, QtW.QLabel("coloured"), cc))


def part_chain_rows(panel, pid, p, form):
    """A part's own choice of a model's chains: one tick per chain, ticked = shown in this part."""
    from .gui_widgets import flow_row
    from .parts import chains_hidden_in
    from .storyboard import hidden_in
    win = panel.win; gone = hidden_in(p); own = chains_hidden_in(p); win._part_chain_boxes = {}
    for m in M.models_of(win.spec):
        key = M.key_of(m)
        if key in gone or key in set(win.spec.get("removed") or []):
            continue
        mf, chains = chains_of_model(m)
        if mf is None:
            continue
        hid = set(own.get(key, [])); boxes = []; cells = []
        from .chain_moves import chain_look_of
        cl = chain_look_of(p).get(key, {})
        for c, name in chains:
            b = QtW.QCheckBox(str(name)); b.setChecked(c not in hid)
            b.setToolTip(f"Show {name} of {m.get('name') or 'the model'} in this part; untick to hide it here only")
            boxes.append((c, b))
            op = QtW.QSpinBox(); op.setRange(0, 100); op.setSuffix(" %"); op.setValue(int(round(100 * cl.get(c, {}).get("opacity", 1.0))))
            op.setKeyboardTracking(False); op.setToolTip(f"How solid {name} is in this part only (100 % = solid)")
            op.lineEdit().setToolTip(op.toolTip())
            op.valueChanged.connect(lambda v, c=c, key=key: set_chain_look(win, pid, key, c, opacity=v / 100.0))
            sw = QtW.QPushButton(""); sw.setFixedSize(22, 22); col = cl.get(c, {}).get("colour")
            sw.setStyleSheet(f"background:{col}; border:1px solid palette(mid); min-height: 0px; min-width: 0px; padding: 0px" if col else "")
            sw.setText("" if col else "…")
            sw.setToolTip(f"A colour of its own for {name} in this part only (right-click: back to its usual colour)")
            sw.clicked.connect(lambda _=False, c=c, key=key: pick_chain_colour(win, pid, key, c))
            sw.setContextMenuPolicy(QtC.Qt.CustomContextMenu)
            sw.customContextMenuRequested.connect(lambda _pt, c=c, key=key: set_chain_look(win, pid, key, c, colour=""))
            cell = QtW.QWidget(); h = QtW.QHBoxLayout(cell); h.setContentsMargins(0, 0, 6, 0); h.setSpacing(3)
            h.addWidget(b); h.addWidget(op); h.addWidget(sw); cells.append(cell)
            win.__dict__.setdefault("_part_chain_looks", {})[(key, c)] = (op, sw)

        def put(_=False, key=key, boxes=boxes):
            set_chains_hidden(win, pid, key, [c for c, b in boxes if not b.isChecked()])
        for _c, b in boxes:
            b.toggled.connect(put)
        win._part_chain_boxes[key] = boxes
        word = "Pieces" if mf.pieces else "Chains"
        lab = QtW.QLabel(f"{m.get('name') or 'model'}:"); lab.setWordWrap(True); lab.setMaximumWidth(260)
        lab.setToolTip("The model these ticks are for")
        form.addRow(word, flow_row(lab, *cells))
        going, coming = changed_chains(win, pid, key) if part_before(win, pid) is not None else ([], [])
        if going or coming:  # how they leave or come back at the start of this part
            from .chain_moves import HOWS, go_of
            cb = QtW.QComboBox()
            for t, h in HOWS:
                cb.addItem(t, h)
            cb.setCurrentIndex(max(0, cb.findData(go_of(p, key))))
            cb.setToolTip("How the chains hidden here (or shown again here) leave or come back at the start of this part")
            cb.activated.connect(lambda j, key=key, cb=cb: set_go(win, pid, key, cb.itemData(j)))
            win._chains_go_cb = cb
            form.addRow("Chains go", cb)
        from .chain_moves import assembly_of, assembly_seconds
        a = assembly_of(p).get(key)
        # 2026-12-18 (the user): Put together, Take apart and Stop are one Assembly menu
        btn = QtW.QPushButton("Assembly"); menu = QtW.QMenu(btn); btn.setMenu(menu)
        btn.setToolTip("The chains come into place (or leave) one after another in this part, in an order you choose")
        acts = [menu.addAction("Put together…"), menu.addAction("Take apart…")]
        acts[0].setToolTip("The chains come into place one after another in this part (like a suit assembling)")
        acts[1].setToolTip("The chains leave one after another in this part")
        acts[0].triggered.connect(lambda _=False, key=key: set_assembly(win, pid, key, "assemble"))
        acts[1].triggered.connect(lambda _=False, key=key: set_assembly(win, pid, key, "disassemble"))
        if a is not None:
            stop = menu.addAction("Stop"); stop.setToolTip("No assembling in this part: the model is shown whole")
            stop.triggered.connect(lambda _=False, key=key: win.parts_panel.set(
                pid, "assemble", {k: v for k, v in (win.parts_panel.part(pid).get("assemble") or {}).items() if k != key} or None, rebuild=True))
            acts.append(stop)
        win._assembly_btn = btn; win._assembly_acts = acts
        form.addRow("Assembly", btn)
        if a is not None:
            names = dict(chains)
            words = QtW.QLabel(("Put together: " if a["kind"] == "assemble" else "Taken apart: ")
                               + ", ".join(str(names.get(c, c)) for c in a["order"]) + f" ({assembly_seconds(a):.1f} s)")
            words.setWordWrap(True); words.setToolTip("The order the chains come in (or leave in); Assembly ▸ Put together… changes it")
            form.addRow("", words)


def set_morph(win, pid, frm, to):
    """Part pid turns model frm into model to (None: no morph). The first model is hidden in the parts after it and
    the second in the parts before it, so each shows on its own side of the change; one Undo step."""
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):
        return
    if not frm or not to or frm == to:
        p.pop("morph", None); win.editor.commit(); win.parts_panel.fill_details(pid); return
    p["morph"] = dict((p.get("morph") or {}), **{"from": frm, "to": to})
    shots = [q for q in win.spec["shots"] if q.get("on", True)]
    i = shots.index(p) if p in shots else -1
    for j, q in enumerate(shots):
        if edits.part_locked(q):
            continue
        each = dict(q.get("each") or {})
        if j < i:  # (only hides are added: what the user hid elsewhere stays hidden)
            each[to] = "hide"
        elif j > i:
            each[frm] = "hide"
        else:
            each.pop(frm, None); each.pop(to, None)
        if each:
            q["each"] = each
        else:
            q.pop("each", None)
    win.editor.commit(); win.parts_panel.fill_details(pid)
    names = {M.key_of(m): m.get("name") or "model" for m in M.models_of(win.spec)}
    win.say(f"{names.get(frm, 'The model')} turns into {names.get(to, 'the other model')} in this part; before it only "
            "the first shows, after it only the second (change that in each part's eyes).", "ok")


def morph_rows(panel, pid, p, form):
    """Turn one model into another in this part (2026-12-16)."""
    from .gui_widgets import flow_row
    from .morph import morph_of
    win = panel.win; models = [m for m in M.models_of(win.spec) if M.key_of(m) not in set(win.spec.get("removed") or [])]
    if len(models) < 2 or p.get("type") in ("card", "clip", "path"):
        return
    w = morph_of(p) or {}
    a, b = QtW.QComboBox(), QtW.QComboBox()
    a.addItem("nothing", None)
    for m in models:
        a.addItem(m.get("name") or "model", M.key_of(m)); b.addItem(m.get("name") or "model", M.key_of(m))
    for cb in (a, b):
        cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(8)
    a.setCurrentIndex(max(0, a.findData(w.get("from")))); b.setCurrentIndex(max(0, b.findData(w.get("to"))))
    if not w and b.count() > 1:
        b.setCurrentIndex(1)
    b.setEnabled(bool(w))
    a.setToolTip("The model that changes shape in this part (nothing: no morph)")
    b.setToolTip("The model it turns into: its shape flows into this one's, moving from one place to the other")
    def put(_j=0):
        frm, to = a.currentData(), b.currentData()
        if frm == to and frm is not None:
            j = next((k for k in range(b.count()) if b.itemData(k) != frm), None)
            if j is not None:
                b.setCurrentIndex(j); to = b.itemData(j)
        set_morph(win, pid, frm, to)
    a.activated.connect(put); b.activated.connect(put); win._morph_cbs = (a, b)
    into = QtW.QLabel("into")
    form.addRow("Morph", flow_row(a, into, b))
