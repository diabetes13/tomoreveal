"""3.6 (PLAN-3.6 phase 4, R18): the Structures step docked on the right of the preview, with an eye per structure that
hides it in the whole movie or in the selected part only (`part["each"][key] = "hide"`, faded by `storyboard.part_visibility`)."""
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from .gui_widgets import swatch_css

from . import edits, storyboard as sb
from .parts import opacity_in
from .gui_theme import DIM, part_colour
from .gui_timeline import ElidedLabel

SCOPES = (("the whole movie", "movie"), ("the selected part only", "part"))


class EyeButton(QtW.QToolButton):
    """Checked = shown. Draws an open or a closed eye, and a small dot when this part differs from the whole movie."""

    def __init__(self):
        super().__init__(); self.setCheckable(True); self.setAutoRaise(True); self.setFixedSize(32, 26)
        self.dot = False

    def set_state(self, shown, dot=False, enabled=True, tip=""):
        self.blockSignals(True); self.setChecked(bool(shown)); self.blockSignals(False)
        self.dot = bool(dot); self.setEnabled(enabled)
        if tip:
            self.setToolTip(tip)
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        pal = self.palette(); col = pal.windowText().color()
        if not self.isEnabled():
            col = pal.placeholderText().color()
        w, h = self.width(), self.height(); cx, cy = w / 2, h / 2; rx, ry = 8.5, 5.0
        path = QtG.QPainterPath(); path.moveTo(cx - rx, cy)
        path.quadTo(cx, cy - 2 * ry, cx + rx, cy); path.quadTo(cx, cy + 2 * ry, cx - rx, cy)
        if self.isChecked():
            p.setPen(QtG.QPen(col, 1.4)); p.setBrush(QtC.Qt.NoBrush); p.drawPath(path)
            p.setBrush(col); p.setPen(QtC.Qt.NoPen); p.drawEllipse(QtC.QPointF(cx, cy), 2.6, 2.6)
        else:  # closed: the lower lid and lashes, faint
            faint = QtG.QColor(col); faint.setAlphaF(0.55)
            p.setPen(QtG.QPen(faint, 1.4)); p.setBrush(QtC.Qt.NoBrush)
            lid = QtG.QPainterPath(); lid.moveTo(cx - rx, cy - 1); lid.quadTo(cx, cy + 2 * ry - 2, cx + rx, cy - 1); p.drawPath(lid)
            for dx in (-5, 0, 5):
                p.drawLine(QtC.QPointF(cx + dx, cy + ry - 1.5), QtC.QPointF(cx + dx * 1.2, cy + ry + 1.5))
        if self.dot:
            p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor("#ff9f1c")); p.drawEllipse(QtC.QPointF(w - 4, 4), 3, 3)
        p.end()


class ScopeRow(QtW.QWidget):
    """'Hide or show in: [the whole movie / the selected part only]' and the selected part's name in its colour."""

    def __init__(self, win):
        super().__init__(); self.win = win
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
        h = QtW.QHBoxLayout(); h.setContentsMargins(0, 0, 0, 0); v.addLayout(h)
        h.addWidget(QtW.QLabel("Eyes hide or show in"))
        self.combo = QtW.QComboBox(); self.combo.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for t, d in SCOPES:
            self.combo.addItem(t, d)
        self.combo.setCurrentIndex(1)
        self.combo.setToolTip("The whole movie: an eye switches the structure off everywhere. The selected part only: it "
                              "is hidden in the part selected on the timeline (it fades out and back in at the part's edges); "
                              "a dot marks eyes that differ from the whole movie.")
        self.combo.activated.connect(lambda _: refresh_eyes(win)); h.addWidget(self.combo, 1)
        self.part_lbl = QtW.QLabel(""); self.part_lbl.setWordWrap(True); v.addWidget(self.part_lbl)

    def scope(self):
        """"part" only when a part is selected; otherwise the whole movie."""
        w = self.win
        if self.combo.currentData() == "part" and w.spec is not None and w.selected_part and w.parts_panel.part(w.selected_part):
            return "part"
        return "movie"


def _part(win):
    return win.parts_panel.part(win.selected_part) if win.spec is not None and win.selected_part else None


def refresh_eyes(win):
    """Set every eye from the settings (after any edit, undo, or a new selection)."""
    if getattr(win, "part_eyes", None) is not None and win.spec is not None:
        win.part_eyes.refresh()  # 3.7: the Movie step's eyes for the selected part
    rows = getattr(win, "_grid_rows", None)
    if not rows or win.spec is None or not hasattr(win, "vis_scope"):
        return
    scope = win.vis_scope.scope(); part = _part(win) if scope == "part" else None
    if part is not None:
        win.vis_scope.part_lbl.setText(f"<span style='color:{part_colour(part)}'>■</span> part "
                                       f"{win.spec['shots'].index(part) + 1}: {sb.part_name(part, win.spec, win.st.ds)}")
        win.vis_scope.part_lbl.setStyleSheet("")
    else:
        win.vis_scope.part_lbl.setText("No part is selected, so the eyes act on the whole movie. Select a part on the timeline to "
                                       "hide structures in that part only."
                                       if win.vis_scope.combo.currentData() == "part" else "")
        win.vis_scope.part_lbl.setStyleSheet(DIM)
    hiding = {p["id"]: sb.hidden_in(p) for p in win.spec["shots"]}
    for k, row in rows.items():
        on = bool(win.spec["classes"].get(k, {}).get("show", True))
        n = sum(1 for h in hiding.values() if k in h)
        if part is None:
            tip = ("Shown in the movie; click to hide it everywhere" if on else "Hidden in the whole movie; click to show it")
            if n:
                tip += f". Hidden in {n} part{'s' if n > 1 else ''} only (orange dot)"
            if row.get("why"):
                tip += f" ({row['why']})"
            row["cb"].set_state(on, dot=bool(n) and on, tip=tip)
        else:
            gone = k in hiding.get(part["id"], set())
            if not on:
                row["cb"].set_state(False, tip="Hidden in the whole movie; click to show it in this part only")
            else:
                row["cb"].set_state(not gone, dot=gone, tip=("Hidden in this part only; click to show it here" if gone else
                                                             "Shown in this part; click to hide it in this part only"))


def eye_toggled(win, c, on):
    """An eye was clicked: one undo step."""
    if win.spec is None:
        return
    part = _part(win) if win.vis_scope.scope() == "part" else None
    if part is None:
        win._show_set(c, on); win.editor.record()
    elif not (win.spec["classes"].get(c["key"]) or {}).get("show", True):
        show_only(win, part["id"], c["key"])
    else:
        set_hidden(win, part["id"], c["key"], not on)
        _say_where(win, part["id"], c["key"], not on)
    refresh_eyes(win)


def _name(win, key):
    return (win.spec["classes"].get(key) or {}).get("name", key)


def _say_where(win, pid, key, hidden):
    """After an eye in the Structures step: in which part, and a button for the whole movie."""
    p = win.parts_panel.part(pid)
    if p is None or not hidden:
        return
    n = win.spec["shots"].index(p) + 1

    def everywhere():
        q = win.parts_panel.part(pid)
        if q is not None and (q.get("each") or {}).get(key) == "hide":
            each = {k: v for k, v in q["each"].items() if k != key}
            if each:
                q["each"] = each
            else:
                q.pop("each")
        win.spec["classes"].setdefault(key, {})["show"] = False; win.editor.commit(); refresh_eyes(win)
    win.say(f"{_name(win, key)} is hidden in part {n} only.", "ok", ("Hide in the whole movie", everywhere))


def show_only(win, pid, key):
    """The structure in part pid and in no other part (2026-12-24): switched on in the movie and hidden in the other
    parts, one Undo step."""
    spec = win.spec; p = win.parts_panel.part(pid)
    if p is None:
        return
    others = [q for q in spec["shots"] if q["id"] != pid and q["type"] not in ("card", "clip")]
    if any(edits.part_locked(q) for q in [p] + others):
        win.say("A part is locked. Unlock it to change what it shows.", "err"); refresh_eyes(win); return
    spec["classes"].setdefault(key, {})["show"] = True
    for q in others:
        q["each"] = {**(q.get("each") or {}), key: "hide"}
    own = {k: v for k, v in (p.get("each") or {}).items() if not (k == key and v == "hide")}
    if own:
        p["each"] = own
    else:
        p.pop("each", None)
    win.editor.commit(); refresh_eyes(win)
    win.say(f"{_name(win, key)} now shows in part {spec['shots'].index(p) + 1} only.", "ok")


def set_hidden(win, pid, key, hide):
    """Hide a structure in one part only (or show it there again), as one edit."""
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):  # (a locked part: the message, not an error in the terminal)
        return
    each = dict(p.get("each") or {})
    if hide:
        each[key] = "hide"
    elif each.get(key) == "hide":
        each.pop(key)
    if each:
        edits.set_part(win.spec, pid, each=each)
    else:
        p.pop("each", None)
    win.editor.commit()


def set_opacity(win, pid, key, share):
    """A structure's opacity in one part only (a share of its opacity in the movie; 1 = as in the movie), as one edit."""
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):
        return
    own = dict(p.get("opacity") or {})
    if share >= 0.9995:
        own.pop(key, None)
    else:
        own[key] = round(float(share), 3)
    if own != (p.get("opacity") or {}):
        win.parts_panel.set(pid, "opacity", own or None)


class PartEyes(QtW.QWidget):
    """3.7 (Q3): the Movie step's own eyes, under the outline of parts: one per structure, acting on the part selected
    on the timeline only (the Structures step's eyes can still act on the whole movie)."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.eyes = {}; self._sig = None
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 4, 0, 0); v.setSpacing(2)
        self.head = QtW.QLabel(""); self.head.setWordWrap(True); v.addWidget(self.head)
        self.grid = QtW.QGridLayout(); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setHorizontalSpacing(6); v.addLayout(self.grid)

    def _rebuild(self, structs):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()  # stored before setParent(None)
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()
        self.eyes = {}
        for r, c in enumerate(structs):
            k = c["key"]; eye = EyeButton(); eye.toggled.connect(lambda on, k=k: self._toggled(k, on))
            eye.setToolTip("Shown in the selected part; click to hide it in this part only")
            eye.setAccessibleName(f"Show {(self.win.spec['classes'].get(k) or {}).get('name', c.get('name', ''))} in the selected part")
            eye.setContextMenuPolicy(QtC.Qt.CustomContextMenu)
            eye.customContextMenuRequested.connect(lambda pos, k=k, eye=eye: self._menu(k, eye.mapToGlobal(pos)))
            sw = QtW.QLabel(""); sw.setFixedSize(12, 12); name = ElidedLabel("")
            op = QtW.QSpinBox(); op.setRange(0, 100); op.setSuffix(" %"); op.setValue(100); op.setKeyboardTracking(False)
            op.setToolTip("Opacity of this structure in the selected part only, as a share of its opacity in the movie "
                          "(100 % = as in the rest of the movie). It fades in and out at the part's edges.")
            op.lineEdit().setToolTip(op.toolTip()); op.valueChanged.connect(lambda v, k=k: self._opacity(k, v))
            for j, w in enumerate((eye, sw, name, op)):
                self.grid.addWidget(w, r, j)
            self.eyes[k] = dict(eye=eye, sw=sw, name=name, op=op)
        self.grid.setColumnStretch(2, 1)

    def refresh(self):
        w = self.win
        structs = w.listed_structures(mesh_only=True) if w.spec is not None else []  # (5.1 order, 5.3 without removed)
        sig = tuple(c["key"] for c in structs)
        if sig != self._sig:
            self._sig = sig; self._rebuild(structs)
        self.setVisible(bool(structs))
        part = _part(w)
        if part is None:
            self.head.setText("Select a part on the timeline to hide structures, or make them see-through, in that part "
                              "only."); self.head.setStyleSheet(DIM)
        else:
            n = w.spec["shots"].index(part) + 1
            self.head.setText(f"<b>Shown in part {n}</b>"); self.head.setStyleSheet("")
        hidden = sb.hidden_in(part) if part is not None else set()
        for k, e in self.eyes.items():
            sc = w.spec["classes"].get(k, {}); on = bool(sc.get("show", True))
            e["sw"].setStyleSheet(swatch_css(sc.get('color', '#888')))
            e["name"].setText(sc.get("name", k)); e["name"].setStyleSheet("" if on else DIM)
            share = opacity_in(part).get(k, 1.0) if part is not None else 1.0
            e["op"].blockSignals(True); e["op"].setValue(int(round(100 * share))); e["op"].blockSignals(False)
            e["op"].setEnabled(part is not None and on and k not in hidden)
            e["op"].setStyleSheet("" if share >= 0.9995 else "font-weight: bold")
            if part is None:
                e["eye"].set_state(on, enabled=False, tip="Select a part on the timeline first")
            elif not on:
                e["eye"].set_state(False, tip="Hidden in the whole movie; click to show it in this part only")
            else:
                gone = k in hidden
                e["eye"].set_state(not gone, dot=gone, tip=("Hidden in this part only; click to show it here" if gone else
                                                            "Shown in this part; click to hide it in this part only"))

    def _opacity(self, k, v):
        part = _part(self.win)
        if part is not None:
            set_opacity(self.win, part["id"], k, v / 100.0)

    def _toggled(self, k, on):
        part = _part(self.win)
        if part is not None and not (self.win.spec["classes"].get(k) or {}).get("show", True):
            show_only(self.win, part["id"], k)
        elif part is not None:
            set_hidden(self.win, part["id"], k, not on)
        refresh_eyes(self.win)

    def _menu(self, k, pos):
        part = _part(self.win)
        if part is None:
            return
        m = QtW.QMenu(self)
        m.addAction("Show only in this part", lambda: show_only(self.win, part["id"], k))
        from .gui_widgets import run_menu
        run_menu(m, pos)
