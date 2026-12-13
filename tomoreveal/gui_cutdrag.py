"""Dragging a cut in the picture (after PLAN-3.7: 10.1.5). With a cut selected, its handles show over the preview:
a box's six faces (each moves along its axis) and its middle (Shift+drag, or a wedge's point: the whole cut, facing the
camera); a plane's or slab's point (along its normal). The typed numbers follow; one drag is one Undo step."""
import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG

from . import cuts as cm
from .path_edit import on_axis, on_plane

GRAB = 9  # px: how near a handle the mouse must be


def selected(win):
    """The cut whose handles show: selected, its settings open, nothing else in the way."""
    if win.spec is None or win.st.ds is None or win.st.ren is None or getattr(win, "_insp_last", None) != "cut":
        return None
    if win.steps.currentIndex() != win.STEP_MOVIE or win.slices_shown():  # (the Cuts list is in the Movie step)
        return None
    return cm.find(win.spec, getattr(win, "selected_cut", None))


def shown_handles(win, prev):
    """[(name, widget point, 3D point, direction)] of the selected cut's handles that are in front of the camera."""
    c = selected(win)
    if c is None or not prev.image_px():
        return []
    out = []
    for name, p, d in cm.handles(c, win.st.ds.shape):
        f, ok = win.st.ren.project(p)
        if ok:
            out.append((name, prev.to_widget(*f), p, d))
    return out


def handle_at(win, prev, pos, mods=None):
    """The handle under widget point pos; Shift turns a box face into the whole box."""
    best = None
    for name, w, p, d in shown_handles(win, prev):
        dist = ((w.x() - pos.x()) ** 2 + (w.y() - pos.y()) ** 2) ** 0.5
        if dist <= GRAB and (best is None or dist < best[0]):
            best = (dist, name, p, d)
    if best is None:
        return None
    _, name, p, d = best
    c = selected(win)
    if mods is not None and (QtC.Qt.KeyboardModifiers(mods) & QtC.Qt.ShiftModifier) and c["shape"] == "box":
        name, d = "all", None
    return name, p, d


class CutDrag:
    """press / move / release of a handle; OverlayDrag calls it first."""

    def __init__(self, win):
        self.win = win; self.drag = None

    def press(self, f, mods):
        w = self.win
        if f is None or selected(w) is None:
            return False
        pos = w.prev.to_widget(*f)
        h = handle_at(w, w.prev, pos, mods)
        if h is None:
            return False
        c = selected(w)
        if c.get("lock"):
            w.say(f"{c.get('name') or 'The cut'} is locked.", "warn"); self.drag = dict(locked=True); return True
        name, p, d = h
        self.drag = dict(name=name, p=np.asarray(p, float), d=d, last=self._target(f, p, d), moved=False)
        return True

    def _target(self, f, p, d):
        ren = self.win.st.ren; o, ray = ren.ray(f[0], f[1])
        if d is not None:
            return on_axis(o, ray, p, d)
        cdir = ren.camera_frame()[4]
        return on_plane(o, ray, p, cdir)

    def move(self, f, mods):
        g = self.drag; w = self.win
        if g is None or g.get("locked") or f is None:
            return
        c = selected(w)
        new = self._target(f, g["p"], g["d"])
        if c is None or new is None or g["last"] is None:
            return
        delta = new - g["last"]
        before = cm.geometry(c)
        cm.dragged(c, g["name"], delta, w.st.ds.shape)
        if cm.geometry(c) != before:  # (boxes move by whole voxels: keep the rest for the next move)
            g["last"] = new; g["moved"] = True
            w.req = {"frame": w.frame}; w.do_preview(quick=True); w.prev.update()

    def release(self):
        g = self.drag; self.drag = None; w = self.win
        if g is None or g.get("locked") or not g["moved"]:
            return
        w.editor.commit(); w.cuts_panel.sync(); w.cut_settings.fill(w.selected_cut, force=True)
        w.schedule(0)


def paint(p, prev, win):
    """The handles: squares on the faces, a ring on the whole cut's handle; the dragged one filled."""
    hs = shown_handles(win, prev)
    if not hs:
        return
    held = getattr(getattr(win, "cut_drag", None), "drag", None) or {}
    for name, pt, _, d in hs:
        active = held.get("name") == name
        fill = QtG.QColor(255, 140, 60) if active else QtG.QColor(255, 255, 255)
        p.setPen(QtG.QPen(QtG.QColor(255, 140, 60), 1.6)); p.setBrush(fill)
        r = 5.0
        if d is None:
            p.drawEllipse(QtC.QPointF(pt), r + 1, r + 1)
        else:
            p.drawRect(QtC.QRectF(pt.x() - r, pt.y() - r, 2 * r, 2 * r))
