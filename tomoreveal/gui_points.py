"""PLAN-3.7 Phase 9.3: editing the points of a camera path in the window. The points table (x, y, z, time to the
next point, stop), the selected points' own settings, + Point from this view (P), Update from this view (U), Delete,
Reverse, Even out speeds, Smooth the path, the height of the selected points, several points selected (Ctrl+click),
and the insert-on-the-line click. The maths is in `path_edit.py`; every change is one Undo step."""
import numpy as np
from PySide6 import QtCore as QtC, QtWidgets as QtW

from . import path_edit as pe
from .paths import point_values

COLS = ("#", "x", "y", "z", "to next", "stop")


# ---------------------------------------------------------------------------------------------------------------
# selection: the window's selected point (win._path_sel) and the others selected with it (win._path_more)
# ---------------------------------------------------------------------------------------------------------------
def selected(win, p):
    """Indices of the selected points of path part p (the main one first is not kept: sorted)."""
    if p is None:
        return []
    wps = p.get("waypoints") or []
    out = set()
    sel = win.path_point
    if sel and sel[0] == p["id"]:
        out.add(sel[1])
    for wp in getattr(win, "_path_more", []) or []:
        i = next((i for i, w in enumerate(wps) if w is wp), None)
        if i is not None:
            out.add(i)
    return sorted(out)


def select(win, pid, idx, show=False):
    """Select the points idx of part pid (the first one is the main selection; the panel opens only with show)."""
    p = win.parts_panel.part(pid)
    if p is None:
        return
    wps = p.get("waypoints") or []; idx = [i for i in idx if 0 <= i < len(wps)]
    win._path_more = [wps[i] for i in idx[1:]]
    if idx:
        win.select_path_point(pid, idx[0], show=show)
    else:
        win._path_sel = None; win.point_panel.close_panel()
    sync_table(win, pid)
    win.prev.update()


def toggle(win, pid, i):
    """Ctrl+click on a point: in or out of the selection."""
    p = win.parts_panel.part(pid)
    cur = selected(win, p)
    idx = [j for j in cur if j != i] if i in cur else cur + [i]
    select(win, pid, idx)


# ---------------------------------------------------------------------------------------------------------------
# edits
# ---------------------------------------------------------------------------------------------------------------
def _commit(win, pid, wps, idx=None, say=None):
    p = win.parts_panel.part(pid)
    if p is None or win.editor.is_locked(pid):
        return False
    keep = [p["waypoints"][i] for i in selected(win, p) if i < len(p.get("waypoints") or [])]
    p["waypoints"] = wps
    win.editor.commit(select=pid)
    if idx is not None:
        select(win, pid, idx)
    elif keep:  # (the same points stay selected when they are still there)
        select(win, pid, [i for i, w in enumerate(wps) if any(w is k_ for k_ in keep)])
    if say:
        win.say(say, "ok")
    refill(win, pid)
    return True


def zoom_at(p, i):
    """The zoom the point i has (or would have), for turning a view into a stored camera."""
    if p.get("interp") != 2:
        return 1.0
    zs, _ = point_values(p, "zoom", 1.0)
    return float(zs[min(max(0, i), len(zs) - 1)]) if zs else 1.0


def add_from_view(win, pid):
    """+ Point from this view (P): the camera of the preview becomes a point after the selected one (or at the end)."""
    from .gui_paths import current_view
    p = win.parts_panel.part(pid); v = current_view(win)
    if p is None or v is None:
        return
    wps = list(p.get("waypoints") or []); sel = selected(win, p)
    at = (max(sel) + 1) if sel else len(wps)
    C, F = np.asarray(v[0], float), np.asarray(v[1], float)
    z = zoom_at(p, at - 1) if wps else 1.0
    wps.insert(at, pe.from_view(F + (C - F) * z, F))  # (the point keeps the zoom it inherits: its camera is this view)
    _commit(win, pid, wps, [at], f"Point {at + 1} added from this view.")


def update_from_view(win, pid):
    """Update from this view (U): the selected point takes the camera of the preview."""
    from .gui_paths import current_view
    p = win.parts_panel.part(pid); v = current_view(win); sel = selected(win, p)
    if p is None or v is None or not sel:
        win.say("Select a point first (click it in the picture or in the table).", "err"); return
    i = sel[0]; wps = [dict(w) for w in p["waypoints"]]
    C, F = np.asarray(v[0], float), np.asarray(v[1], float); z = zoom_at(p, i)
    w = wps[i]; w.pop("point", None); w["pos"] = [float(x) for x in F + (C - F) * z]; w["focal"] = [float(x) for x in F]
    _commit(win, pid, wps, [i], f"Point {i + 1} now uses this view.")


def delete_selected(win, pid):
    p = win.parts_panel.part(pid); sel = selected(win, p)
    if p is None or not sel:
        return False
    if len(p.get("waypoints") or []) - len(sel) < 0:
        return False
    n = len(sel)
    _commit(win, pid, pe.deleted(p["waypoints"], sel), [], f"Deleted {n} point{'s' if n > 1 else ''}. Undo brings {'them' if n > 1 else 'it'} back.")
    win.point_panel.close_panel()
    return True


def key(win, e):
    """P, U, Delete and Backspace in the picture while a path through points is being edited. True when used."""
    mods = e.modifiers() & (QtC.Qt.ControlModifier | QtC.Qt.AltModifier | QtC.Qt.MetaModifier | QtC.Qt.ShiftModifier)
    if mods or e.isAutoRepeat() or not hasattr(win, "editing_path"):
        return False
    p = win.editing_path()
    if p is None:
        return False
    k = e.key()
    if k == QtC.Qt.Key_P:
        add_from_view(win, p["id"]); return True
    if k == QtC.Qt.Key_U:
        update_from_view(win, p["id"]); return True
    if k in (QtC.Qt.Key_Delete, QtC.Qt.Key_Backspace):
        return delete_selected(win, p["id"])
    return False


def _line_hit(win, f):
    """(sample of the 3D line, segment, fraction along it, the sample in the picture) of a position on the drawn
    path between two points, or None (off the line, or on a point itself)."""
    p = win.editing_path() if hasattr(win, "editing_path") else None; ren = win.st.ren
    if p is None or ren is None or f is None:
        return None
    view, p3 = ren.shown_path, ren.shown_path3d
    if not view or not p3 or not view.get("lines") or not p3.get("lines"):
        return None
    wps = p.get("waypoints") or []
    if len(wps) < 2:
        return None
    line2d = next((ln for ln in view["lines"] if ln["kind"] == "path"), None)
    line3d = next((pts for kind, pts in p3["lines"] if kind == "path"), None)
    if line2d is None or line3d is None:
        return None
    W, H = ren.shown_size if getattr(ren, "shown_size", None) else (1, 1)
    for i, _P, _F in p3.get("marks") or []:  # (on a point itself: that is a click on the point)
        r = (ren.shown_rects or {}).get(f"marker:{i}")
        if r is not None:
            x0, y0, x1, y1 = r["box"]
            if x0 <= f[0] * W <= x1 and y0 <= f[1] * H <= y1:
                return None
    pts = [(x, y) for x, y, _vis, ok in line2d["pts"]]
    hit = pe.nearest_on_line(f, pts, (W, H))
    if hit is None:
        return None
    step = max(1, len(line3d) // 400)
    j = min(len(line3d) - 1, hit[0] * step) if hit[0] < len(pts) - 1 else len(line3d) - 1
    seg = pe.segment_of_sample(j, len(wps)); frac = min(1.0, max(0.0, (j - seg * pe.SAMPLES) / pe.SAMPLES))
    if frac < 0.05 or frac > 0.95:
        return None
    return j, seg, frac, pts[hit[0]]


def line_spot(win, f):
    """Where on the picture a click would insert a point (fractions), or None."""
    h = _line_hit(win, f)
    return None if h is None else h[3]


def insert_on_line(win, f):
    """A click on the drawn path between two points: a new point there (True), or False when the click is not on
    the line."""
    h = _line_hit(win, f)
    if h is None:
        return False
    j, seg, frac, _ = h
    p = win.editing_path(); wps = p.get("waypoints") or []; line3d = next(pts for kind, pts in win.st.ren.shown_path3d["lines"] if kind == "path")
    new = pe.inserted(wps, seg, frac, line3d[j], zoom_at(p, seg))
    out = [dict(w) for w in wps]; at = pe.insert_index(wps, seg); out.insert(at, new)
    win._line_hover = None
    return _commit(win, p["id"], out, [at], f"Point {at + 1} added between points {seg + 1} and {seg + 2}.")


# ---------------------------------------------------------------------------------------------------------------
# the rows of the part's settings
# ---------------------------------------------------------------------------------------------------------------
def _nm(win):
    from .overlays import voxel_size
    v = voxel_size(win.spec, win.st.ds) if win.st.ds is not None else None
    return (v / 10.0) if v else None


def refill(win, pid):
    pp = win.parts_panel
    if pp._filled is not None and pp._filled[0] == pid:
        pp.fill_details(pid)


def sync_table(win, pid):
    """The table's selected rows follow the points selected in the picture."""
    t = getattr(win, "points_table", None)
    if t is None or getattr(t, "_pid", None) != pid:
        return
    try:
        p = win.parts_panel.part(pid)
        t._busy = True; t.clearSelection()
        for i in selected(win, p):
            if i < t.rowCount():
                t.selectionModel().select(t.model().index(i, 0), QtC.QItemSelectionModel.Select | QtC.QItemSelectionModel.Rows)
        t._busy = False
    except RuntimeError:  # (the table was replaced)
        win.points_table = None


def points_rows(panel, pid, p, form):
    """Points of a path through points: the table, the selected point, the buttons and the shape of the path."""
    from .gui_paths import _row, _spin, _combo
    win = panel.win; wps = p.get("waypoints") or []; new_interp = p.get("interp") == 2
    nm = _nm(win); units = str(QtC.QSettings().value("paths/point_units", "voxels")) if nm else "voxels"
    k = nm if units == "nm" else 1.0
    t = QtW.QTableWidget(len(wps), len(COLS)); t._pid = pid; t._busy = True
    t.setHorizontalHeaderLabels(COLS); t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QtW.QAbstractItemView.SelectRows); t.setSelectionMode(QtW.QAbstractItemView.ExtendedSelection)
    t.setToolTip("The points of the path. Type x, y or z (the camera of a stored view, or the point the camera passes), "
                 "the time to the next point in seconds (empty: by the length of the way), and tick 'stop' to stop "
                 "gently there. Click a row to select the point; Ctrl or Shift selects several.")
    for c, wd in enumerate((30, 56, 56, 56, 62, 40)):
        t.setColumnWidth(c, wd)
    for i, w in enumerate(wps):
        q = pe.where(w) or [0.0, 0.0, 0.0]
        it = QtW.QTableWidgetItem(str(i + 1)); it.setFlags(it.flags() & ~QtC.Qt.ItemIsEditable); t.setItem(i, 0, it)
        for c in range(3):
            t.setItem(i, 1 + c, QtW.QTableWidgetItem(f"{q[c] * k:.1f}"))
        s = w.get("seconds")
        it = QtW.QTableWidgetItem("" if s is None or i == len(wps) - 1 else f"{float(s):g}")
        if i == len(wps) - 1:
            it.setFlags(it.flags() & ~QtC.Qt.ItemIsEditable)
        t.setItem(i, 4, it)
        it = QtW.QTableWidgetItem(""); it.setFlags((it.flags() | QtC.Qt.ItemIsUserCheckable) & ~QtC.Qt.ItemIsEditable)
        it.setCheckState(QtC.Qt.Checked if w.get("stop_gently") or float(w.get("pause", 0) or 0) > 0 else QtC.Qt.Unchecked)
        t.setItem(i, 5, it)
    t.verticalHeader().setDefaultSectionSize(24); t.verticalHeader().setMinimumSectionSize(20)
    t.setFixedHeight(min(8, max(2, len(wps))) * 24 + t.horizontalHeader().sizeHint().height() + 6)

    def changed(item):
        if t._busy:
            return
        i, c = item.row(), item.column(); q = panel.part(pid)
        if q is None or i >= len(q.get("waypoints") or []):
            return
        out = [dict(w) for w in q["waypoints"]]; w = out[i]
        if c in (1, 2, 3):
            try:
                v = float(item.text().replace(",", ".").replace("nm", "").strip()) / k
            except ValueError:
                refill(win, pid); return
            xyz = pe.where(w) or [0.0, 0.0, 0.0]; xyz[c - 1] = v; pe.set_where(w, xyz)
        elif c == 4:
            txt = item.text().replace("s", "").replace(",", ".").strip()
            if not txt:
                w.pop("seconds", None)
            else:
                try:
                    w["seconds"] = max(0.1, float(txt))
                except ValueError:
                    refill(win, pid); return
        elif c == 5:
            on = item.checkState() == QtC.Qt.Checked
            if on:
                w["stop_gently"] = True
            else:
                w.pop("stop_gently", None); w["pause"] = 0.0
        else:
            return
        _commit(win, pid, out)
    t.itemChanged.connect(changed)

    def rows_picked():
        if t._busy:
            return
        idx = sorted({ix.row() for ix in t.selectionModel().selectedRows()})
        if idx:
            select(win, pid, idx)
    t.itemSelectionChanged.connect(rows_picked)
    t._busy = False; win.points_table = t
    head = "Points"
    if nm:
        un = _combo((("voxels", "voxels"), ("nm", "nm")), units, lambda v: (QtC.QSettings().setValue("paths/point_units", v), refill(win, pid)))
        un.setToolTip("Show and type the positions in voxels or in nanometres")
        form.addRow(head, _row(QtW.QLabel(f"{len(wps)} points"), un))
    else:
        form.addRow(head, QtW.QLabel(f"{len(wps)} points"))
    form.addRow(t)
    sync_table(win, pid)
    # the selected point(s)
    sel = selected(win, p)
    if len(sel) == 1 and sel[0] < len(wps):
        i = sel[0]; w = wps[i]
        lab = QtW.QLabel(f"Point {i + 1}" + (f" · {w['note']}" if w.get("note") else ""))
        pause = _spin(0, 30, float(w.get("pause", 0) or 0), lambda v: _set_point(win, pid, i, pause=float(v)), step=0.5, decimals=1, prefix="stop for ", suffix=" s")
        pause.setToolTip("The camera stops here for this long")
        extra = [lab, pause]
        if i < len(wps) - 1:
            sp = _combo((("slow", "slow"), ("normal", "normal"), ("fast", "fast")), w.get("speed", "normal"), lambda v: _set_point(win, pid, i, speed=v))
            sp.setToolTip("Speed to the next point (when no time is typed in the table)")
            extra += [_pair(QtW.QLabel("to next"), sp)]
        form.addRow("Selected", _row(*extra))
        if new_interp:
            zs, _ = point_values(p, "zoom", 1.0); fs, _ = point_values(p, "fov", float(win.spec.get("style", {}).get("fov", 30)))
            z = _spin(0.3, 4, zs[i], lambda v: _set_point(win, pid, i, zoom=round(float(v), 4)), step=0.1, suffix=" x", prefix="zoom ")
            z.setToolTip("How close the camera is to where it looks, at this point (the next points keep it)")
            fv = _spin(10, 60, fs[i], lambda v: _set_point(win, pid, i, fov=float(v)), step=1, decimals=0, suffix="°", prefix="field of view ")
            fv.setToolTip("Field of view at this point: small is telephoto, large is wide")
            look = QtW.QPushButton("Look from here"); look.setToolTip("Show the preview from this point")
            look.clicked.connect(lambda: win.look_from_point(pid, i))
            form.addRow("", _row(z, fv, look))
        note = QtW.QLineEdit(w.get("note", "")); note.setPlaceholderText("a short description")
        note.setToolTip("A short description, for example 'above the vesicle cluster'")
        note.editingFinished.connect(lambda: _set_point(win, pid, i, note=note.text().strip() or None))
        form.addRow("", note)
    elif len(sel) > 1:
        form.addRow("Selected", QtW.QLabel(f"{len(sel)} points: drag one to move them together"))
    # buttons
    add = QtW.QPushButton("+ Point from this view"); add.setToolTip("Move around in the preview until the view is right, "
                                                                    "then press this (or P): the view becomes a point after the selected one.")
    add.clicked.connect(lambda: add_from_view(win, pid))
    upd = QtW.QPushButton("Update from this view"); upd.setToolTip("The selected point takes the view of the preview (or press U)")
    upd.setEnabled(bool(sel)); upd.clicked.connect(lambda: update_from_view(win, pid))
    dele = QtW.QPushButton("Delete"); dele.setToolTip("Delete the selected points (or press Delete with the picture selected)")
    dele.setEnabled(bool(sel)); dele.clicked.connect(lambda: delete_selected(win, pid))
    form.addRow("", _row(add, upd, dele))
    # shape and timing
    rev = QtW.QPushButton("Reverse"); rev.setToolTip("The camera goes the other way: the last point becomes the first")
    rev.clicked.connect(lambda: _whole(win, pid, pe.reversed_points, "The path now goes the other way.", flip=True))
    even = QtW.QPushButton("Even out speeds"); even.setToolTip("Every stretch at the same speed: typed times and slow / fast are taken out")
    even.clicked.connect(lambda: _whole(win, pid, pe.even_speeds, "Every stretch now has the same speed."))
    sm = QtW.QSlider(QtC.Qt.Horizontal); sm.setRange(10, 100); sm.setValue(50); sm.setFixedWidth(80)
    sm.setToolTip("How much Smooth the path rounds off the corners: less (left) or more (right)")
    smb = QtW.QPushButton("Smooth the path"); smb.setToolTip("Rounds off sharp corners: the inner points move towards their "
                                                            "neighbours (the first and last stay). Press again for more.")
    smb.clicked.connect(lambda: _whole(win, pid, lambda ws: pe.smoothed(ws, sm.value() / 100), "The path is smoother."))
    flat = QtW.QPushButton("All the same height")
    flat.setToolTip("Every point at one height: that of the selected point (the average of the selected points when there "
                    "are several), or the average of all points when none is selected. "
                    "The camera then flies level; change the height afterwards with the selected points' Height.")
    flat.setEnabled(len(wps) > 1); flat.clicked.connect(lambda: level(win, pid))
    form.addRow("Shape", _row(rev, even, smb, _pair(QtW.QLabel("less"), sm, QtW.QLabel("more")), flat))
    if sel:
        nz = win.st.ds.shape[0] if win.st.ds is not None else 100
        zs = [(pe.where(wps[i]) or [0, 0, 0])[2] for i in sel if i < len(wps)]
        hz = _spin(-200, nz + 200, float(np.mean(zs)) if zs else 0.0, lambda v: _whole(win, pid, lambda ws: pe.with_height(ws, sel, v)),
                   step=1, decimals=0, prefix="z ")
        hz.setKeyboardTracking(False)
        hz.setToolTip("Height (slice number) of the selected points: lifts or lowers them together (the camera of a stored view)")
        form.addRow("Height", hz)


def level(win, pid):
    """All the same height (2026-12-15): every point at the height of the selected points (their average when there are
    several), or at the average of all points when none is selected."""
    p = win.parts_panel.part(pid)
    if p is None or len(p.get("waypoints") or []) < 2:
        return
    wps = p["waypoints"]; sel = [i for i in selected(win, p) if i < len(wps)]
    zs = [(pe.where(wps[i]) or [0, 0, 0])[2] for i in (sel or range(len(wps)))]
    z = round(float(np.mean(zs)), 1) if zs else 0.0
    _whole(win, pid, lambda ws: pe.with_height(ws, range(len(ws)), z), f"Every point is now at height {z:g}.")


def _pair(*ws):
    """Widgets that stay together on one line when a row wraps (a label with its control)."""
    w = QtW.QWidget(); h = QtW.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
    for x in ws:
        h.addWidget(x)
    return w


def _set_point(win, pid, i, **kw):
    p = win.parts_panel.part(pid)
    if p is None or i >= len(p.get("waypoints") or []):
        return
    out = [dict(w) for w in p["waypoints"]]
    for key_, v in kw.items():
        if v is None:
            out[i].pop(key_, None)
        else:
            out[i][key_] = v
    if win.editor.is_locked(pid):
        return
    p["waypoints"] = out; win.editor.changed(); win.schedule()
    win._path_sel = (pid, out[i]); win._path_more = []


def _whole(win, pid, fn, say=None, flip=False):
    """A change of the whole path; the same points stay selected (flip: their order was reversed)."""
    p = win.parts_panel.part(pid)
    if p is None:
        return
    K = len(p.get("waypoints") or []); sel = selected(win, p)
    _commit(win, pid, fn(p.get("waypoints") or []), [K - 1 - i for i in sel][::-1] if flip else sel, say=say)
