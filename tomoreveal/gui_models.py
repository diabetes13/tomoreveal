"""Models in the window (PLAN-3.7 Phase 14, R7): the Models list of the Data step (+ Add model…), placing a model by a
click (it stands on the surface clicked; Shift: just put there), the Model rows of its settings, and keeping the Studio's
models in step with spec["models"] (also after undo and when a project opens)."""
import json
import os

import numpy as np
from PySide6 import QtCore as QtC, QtWidgets as QtW

from . import models as M
from .gui_clicks import Mode


def ask_file(win):
    """The model file to open (tests replace this)."""
    path, _ = QtW.QFileDialog.getOpenFileName(win, "Add a model", os.path.expanduser("~"), M.DIALOG_FILTER + ";;All files (*)")
    return path or None


def voxel(win):
    from .overlays import voxel_size
    return voxel_size(win.spec, win.st.ds) if win.spec and win.st.ds is not None else None


def add(win):
    """+ Add model…: a file, then a click where it goes."""
    if not win.spec or win.busy or win.gen is not None:
        win.say("Open a tomogram or a segmentation first: a model is placed on its grid.", "err"); return
    path = ask_file(win)
    if not path:
        return
    if M.kind_of(path) is None:
        win.say(f"{os.path.basename(path)} is not a model file TomoReveal can open (PDB, mmCIF, a map or a mesh).", "err"); return
    if not voxel(win):
        win.say("Set the voxel size first (Data step, Scale): a model is in Å.", "err"); return
    m = M.new_model(path)
    win.spec.setdefault("models", []).append(m); win._model_place = m["id"]
    win.editor.commit()  # (sync() places it on the grid in the background; then the click comes)


def remove(win, mid):
    win.spec["models"] = [m for m in M.models_of(win.spec) if m["id"] != mid]
    if not win.spec["models"]:
        win.spec.pop("models")
    win.editor.commit()


def _sent(win):
    return json.dumps([M.models_of(win.spec), voxel(win)], sort_keys=True, default=float)


def sync(win):
    """The Studio's models in step with the settings: placed again (in the background) when they changed."""
    st = win.st
    if win.spec is None or st.ds is None or not st.can_show:
        return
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
            QtC.QTimer.singleShot(0, win, lambda: win.clicks.start(PlaceModel(pending)))
        win._model_place = None
        notes = [f"{(M.find(win.spec, mid) or {}).get('name', 'a model')}: {why}" for mid, why in win.st.model_notes.items()]
        return "Model not shown: " + "; ".join(notes) if notes else ""
    win.run_job(lambda log: st.set_models(models, vox, log=log, make_renderer=False), "Placing the model ...", then)


# ---- placing by a click

class PlaceModel(Mode):
    """Click a spot on a structure: the model stands on its surface there (its axis along the outward normal); Shift:
    its middle goes to the spot. Esc: it stays where it is (the middle of the volume when it was just added)."""
    message = "Click a structure: the model stands on it. Shift-click: put it there."

    def __init__(self, mid):
        self.mid = mid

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
        else:
            k, pos = hit
            try:
                mf = M.read(m["path"])
                n = M.normal_at(ds.meshes[k], pos)
                on = (m.get("place") or {}).get("on") or {}
                place = M.stand_on(mf, m.get("look"), pos, n, voxel(win), axis=on.get("axis", "z"), spin=on.get("spin", 0.0),
                                   structure=ds.classes[k]["key"])
            except Exception as exc:  # noqa: BLE001
                win.say(f"Could not place the model: {exc}", "err"); return True
            name = (win.spec["classes"].get(ds.classes[k]["key"]) or {}).get("name", ds.classes[k]["name"])
            what = f"The model stands on {name}."
        m["place"] = place; win.editor.commit(); win.say(what + " Its settings: Structures step.", "ok")
        return False


# ---- the Models list (Data step)

class ModelsBox(QtW.QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 6, 0, 0); v.setSpacing(2)
        head = QtW.QHBoxLayout(); t = QtW.QLabel("<b>Models</b>"); head.addWidget(t); head.addStretch(1)
        self.add_btn = QtW.QPushButton("+ Add model…")
        self.add_btn.setToolTip("Open an atomic model (PDB, mmCIF), a density map (MRC, MAP, CCP4) or a mesh (OBJ, STL, PLY, "
                                "VTK) you have, then click where it goes. It is shown like a structure: legend, eye, close-ups.")
        self.add_btn.clicked.connect(lambda _=False: add(win)); head.addWidget(self.add_btn); v.addLayout(head)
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
            b.setToolTip(f"{m['path']}\n{txt}\nClick for its settings (Structures step)")
            b.clicked.connect(lambda _=False, m=m: self.open(m))
            info = QtW.QLabel(txt if m["id"] not in notes else f"not shown: {notes[m['id']]}"); info.setWordWrap(True)
            info.setStyleSheet("color: palette(placeholder-text)"); info.setToolTip(m["path"])
            x = QtW.QToolButton(); x.setText("✕"); x.setAutoRaise(True); x.setToolTip("Remove this model from the project (the file is not touched)")
            x.clicked.connect(lambda _=False, mid=m["id"]: remove(self.win, mid))
            col = QtW.QVBoxLayout(); col.setSpacing(0); col.addWidget(b); col.addWidget(info); h.addLayout(col, 1); h.addWidget(x)
            self.rows.addWidget(row)

    def open(self, m):
        w = self.win
        w.show_step(w.STEP_STRUCTURES); w.select_structure(M.key_of(m))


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
            mm["look"] = {**(mm.get("look") or {}), **kw}; win.editor.commit()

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
        form.addRow("Draw as", flow_row(dr, res))
        cl = QtW.QComboBox()
        for t, d in M.COLOURS:
            cl.addItem(t, d)
        cl.setCurrentIndex(max(0, cl.findData(look.get("colour", "one"))))
        cl.setToolTip("One colour (the legend's), or each chain in a colour of its own")
        cl.activated.connect(lambda j: put_look(colour=cl.itemData(j)))
        form.addRow("Colours", cl)
        from . import model_detail as D  # 2026-12-13: more detail once you come close
        how, at = D.close_of(look)
        near = QtW.QComboBox(); near.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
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
    place = m.get("place") or {}
    click = QtW.QPushButton("Place by a click…")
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
                                 spin=o.get("spin", 0.0) if spin is None else spin, structure=o["structure"]))
        except Exception as exc:  # noqa: BLE001
            win.say(f"Could not place the model: {exc}", "err")
    ax.activated.connect(lambda j: restand(axis=ax.itemData(j)))
    spin = QtW.QDoubleSpinBox(); spin.setRange(-180, 180); spin.setDecimals(0); spin.setSingleStep(15); spin.setSuffix(" °"); spin.setPrefix("turn ")
    spin.setValue(float(on.get("spin", 0.0))); spin.setToolTip("Turn the model about the axis it stands on")
    spin.editingFinished.connect(lambda: restand(spin=float(spin.value())))
    form.addRow("Place", flow_row(click, ax, spin))
    c = place.get("centre") or [0.0, 0.0, 0.0]
    pos = []
    for i, n in enumerate("xyz"):
        s = QtW.QDoubleSpinBox(); s.setRange(-100000, 100000); s.setDecimals(1); s.setPrefix(f"{n} "); s.setValue(float(c[i]))
        s.setToolTip(f"Where the model's middle is, along {n.upper()} (voxels of the volume as shown)"); pos.append(s)

    def moved():
        mm = M.find(win.spec, mid)
        if mm is not None:
            put_place(M.put_at([s.value() for s in pos], mm.get("place")))
    for s in pos:
        s.editingFinished.connect(moved)
    form.addRow("Position", flow_row(*pos))
    ang = _angles(place); rot = []
    for i, n in enumerate("XYZ"):
        s = QtW.QDoubleSpinBox(); s.setRange(-180, 180); s.setDecimals(0); s.setSingleStep(15); s.setPrefix(f"{n} "); s.setSuffix(" °")
        s.setValue(round(ang[i])); s.setToolTip(f"The model's rotation about the volume's {n} axis"); rot.append(s)

    def turned():
        mm = M.find(win.spec, mid)
        if mm is not None:
            p = dict(mm.get("place") or {}); p["rot"] = _from_angles(*[s.value() for s in rot]); p.pop("on", None)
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
    form.addRow("Rotation", flow_row(*rot)); form.addRow("", mouse)
    form.addRow("Shown in", parts_button(win, key))  # 3.13 (the user's question): only some parts of the movie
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
    b = QtW.QToolButton(); b.setPopupMode(QtW.QToolButton.InstantPopup); b.setText(parts_text(win.spec, key) + "  ")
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
        b.setText(parts_text(win.spec, key) + "  ")
    m.aboutToShow.connect(fill); b.fill = fill
    return b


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

class _Done(QtC.QObject):
    finished = QtC.Signal()


def make_details(win):
    """Make the close-up meshes the last picture asked for (ren.model_pending) in a thread, then draw again."""
    ren = win.st.ren
    if ren is None or not getattr(ren, "model_pending", None) or getattr(win, "_detail_thread", None) is not None:
        return
    jobs = list(ren.model_pending.values()); ren.model_pending = {}
    from . import model_detail as D
    done = _Done(win); done.finished.connect(lambda: (setattr(win, "_detail_thread", None), win.schedule(0)))
    win.say("Making the model's close-up view ...")

    def run():
        try:
            for m, vox, how in jobs:
                try:
                    D.detail(m, vox, how)
                except Exception as exc:  # noqa: BLE001 (the far view stays; the reason goes to the log)
                    print(f"  note: the close-up of {m.get('name')} could not be made: {type(exc).__name__}: {exc}", flush=True)
        finally:
            done.finished.emit()
    import threading
    win._detail_thread = threading.Thread(target=run, daemon=True); win._detail_thread.start()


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
    c = np.asarray((m.get("place") or {}).get("centre") or [0, 0, 0], float)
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
    p = dict(m.get("place") or {}); p["rot"] = [round(float(v), 6) for v in orient.from_matrix(R @ M.rot_of(p))]
    p.pop("on", None); m["place"] = p; win.editor.commit()
