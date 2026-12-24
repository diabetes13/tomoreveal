"""Editing a camera path from above (3.6, R19): the preview looks straight down on the clip box (orthographic, the
view locked) while a path through points is edited; clicks add points at the chosen height, a drag with "Draw the
path" lays out the whole path, and a strip under the preview shows and changes the points' heights. Nothing in the
settings changes when the mode is switched on or off: the top view is drawn instead of the part's own camera."""
import math

import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import drawing
from . import storyboard as sb

POINT_GAP_PX = 30  # a drawn path: at most one point per this many pixels on screen
STRIP_H = 96
AXIS_W = 52  # the height axis on the left of the strip


def active(win, pid=None):
    t = getattr(win, "top_edit", None)
    return t is not None and (pid is None or t["pid"] == pid)


def box(win):
    nz, ny, nx = win.st.ds.shape
    cb = sb.clip_box(win.spec, win.st.ds.shape)
    return (np.asarray(cb[0], float), np.asarray(cb[1], float)) if cb else (np.zeros(3), np.array([nx - 1.0, ny - 1.0, nz - 1.0]))


def top_pose(win, spec, size):
    """Straight down on the clip box, turned like the main view, fitted with a small margin."""
    lo, hi = box(win)
    fr = sb.Framer(win.st.ds.shape, size[0] / size[1], float(spec.get("style", {}).get("fov", 30)), True)
    return fr.fit(lo, hi, 0.0, float((spec.get("view") or {}).get("az", 0.0)), 1.04)


def draw_state(win, spec, frames, i, size):
    """(state, spec) to draw in the top view: the part's frame (the slice and structures as they are there) seen from
    above, orthographic. The settings themselves are not changed."""
    pid = win.top_edit["pid"]
    if frames[i].get("part") != pid or frames[i].get("phase") != "main":
        js = [j for j, f in enumerate(frames) if f.get("part") == pid and f.get("phase") == "main"]
        if not js:  # 2026-12-15: a path with fewer than two points has no frames yet: every structure whole, on the bottom
            from .gui_fresh import DROP  # slice (the part at the playhead could cut their tops away: clicks then fell through)
            s = {k: v for k, v in frames[i].items() if k not in DROP}
            nz = win.st.ds.shape[0]; zr = spec.get("z_range") or [0, nz - 1]
            s.update(k=int(zr[0]), reveal=True, cut="all", e=0.0, target=None, others="keep", caption="", cuts=[],
                     pose=top_pose(win, spec, size))
            s.pop("dr", None)  # (the depth fade's range: this view's own)
            return s, dict(spec, style=dict(spec.get("style") or {}, ortho=True))
        i = js[0]
    s = dict(frames[i], blend=None, lkfrom=None, hand=None, card=None, e=0.0, target=None)
    s["pose"] = top_pose(win, spec, size); s.pop("ann", None); s.pop("dr", None)  # (the depth fade's range: this view's own)
    dspec = dict(spec, style=dict(spec.get("style") or {}, ortho=True))
    return s, dspec


INSET = 0.3  # the camera's picture while editing from above: this share of the preview's width


def frame_at_point(part, frames, pid, i):
    """The main frame of path pid that looks at its point i most closely (from the plan itself, not from markers of an
    earlier picture, which a new point does not have yet)."""
    wps = part.get("waypoints") or []
    if not (0 <= i < len(wps)):
        return None
    w = wps[i]; q = w.get("focal", w.get("point", w.get("pos")))
    if q is None:
        return None
    q = np.asarray(q, float)
    idx = [j for j, f in enumerate(frames) if f.get("part") == pid and f.get("phase") == "main" and f.get("pose")]
    return min(idx, key=lambda j: float(np.linalg.norm(np.asarray(frames[j]["pose"]["c"], float) - q))) if idx else None


def camera_inset(win, spec, frames, size):
    """2026-12-15: while a path is edited from above, what its camera sees at the selected point (point 1 when none is
    selected), drawn small into win._cam_inset = (QImage, point index) and painted over the corner of the preview. Drawn
    before the view from above, so clicks still refer to that view."""
    win._cam_inset = None
    pid = win.top_edit["pid"]; part = win.parts_panel.part(pid)
    if part is None or len(part.get("waypoints") or []) < 2 or win.st.ren is None:
        return
    i = win.path_point[1] if win.path_point and win.path_point[0] == pid else 0
    j = frame_at_point(part, frames, pid, i)
    if j is None or not (0 <= j < len(frames)):
        return
    w = max(160, int(size[0] * INSET)) // 2 * 2; h = max(90, int(round(w * size[1] / size[0]))) // 2 * 2
    from .gui_widgets import to_qimage
    img = win.st.ren.draw(frames[j], spec, (w, h), aa="off", annotate=False, preview=False)  # (no legend, captions or labels)
    win._cam_inset = (to_qimage(img), i)


def paint_plane(p, prev, win):
    """2026-12-15: while new points go on a flat plane, that plane over the view from above: a faint sheet over the
    tomogram's area with a dashed edge and its height, so it is clear where clicks land."""
    if not active(win) or not prev.image_px() or win.st.ren is None:
        return
    part = win.parts_panel.part(win.top_edit["pid"])
    if part is None or not on_plane(part):
        return
    z = plane_height(win, part); nz, ny, nx = win.st.ds.shape
    from .storyboard import clip_box
    cb = clip_box(win.spec, win.st.ds.shape); (x0, y0, _), (x1, y1, _) = cb if cb else ((0, 0, 0), (nx - 1, ny - 1, 0))
    pts = []
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        got = win.st.ren.project((float(x), float(y), z))
        if got is None or not got[1]:
            return
        (fx, fy), _ = got; pts.append(prev.to_widget(fx, fy))
    poly = QtG.QPolygonF(pts)
    p.save(); p.setRenderHint(QtG.QPainter.Antialiasing)
    p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor(120, 160, 230, 46)); p.drawPolygon(poly)
    pen = QtG.QPen(QtG.QColor(70, 110, 200, 200), 1.5, QtC.Qt.DashLine); p.setPen(pen); p.setBrush(QtC.Qt.NoBrush); p.drawPolygon(poly)
    text = f"Points go on this plane, height {z:g}"
    f = p.font(); f.setBold(True); p.setFont(f); fm = p.fontMetrics()
    top = min(pts, key=lambda q: (q.y(), q.x()))
    t = QtC.QRectF(top.x() + 6, top.y() + 6, fm.horizontalAdvance(text) + 12, fm.height() + 6)
    p.fillRect(t, QtG.QColor(40, 70, 140, 190)); p.setPen(QtG.QColor("#ffffff")); p.drawText(t, QtC.Qt.AlignCenter, text)
    p.restore()


def paint_inset(p, prev, win):
    """The camera's picture of camera_inset in the lower left corner of the picture, with what it shows."""
    got = getattr(win, "_cam_inset", None)
    if got is None or not active(win) or not prev.image_px():
        return
    img, i = got
    a, b = prev.to_widget(0, 0), prev.to_widget(1, 1); W = b.x() - a.x()
    w = W * INSET; h = w * img.height() / max(1, img.width()); m = 10
    r = QtC.QRectF(a.x() + m, b.y() - m - h, w, h)
    marks = ((win.st.ren.shown_path or {}).get("marks") or []) if win.st.ren is not None else []
    pts = [prev.to_widget(q["look"][0], q["look"][1]) for q in marks]
    if any(r.adjusted(-14, -30, 14, 14).contains(q) for q in pts):  # (a point under it: the upper left corner, when free)
        up = QtC.QRectF(a.x() + m, a.y() + m + 30, w, h)
        r = r if any(up.adjusted(-14, -30, 14, 14).contains(q) for q in pts) else up
    p.drawImage(r, img)
    p.setPen(QtG.QPen(QtG.QColor("#ffd23f"), 2)); p.setBrush(QtC.Qt.NoBrush); p.drawRect(r)
    text = f"What the camera sees at point {i + 1}"
    f = p.font(); f.setBold(True); p.setFont(f); fm = p.fontMetrics()
    t = QtC.QRectF(r.x(), r.y() - fm.height() - 6, fm.horizontalAdvance(text) + 12, fm.height() + 6)
    p.fillRect(t, QtG.QColor(0, 0, 0, 170)); p.setPen(QtG.QColor("#ffffff")); p.drawText(t, QtC.Qt.AlignCenter, text)


def on_plane(part):
    """2026-12-15: new points go on a flat plane (part["place_on"] "plane", or an old typed top_height), not on the
    surface under the mouse ("surface", or nothing chosen in an older project)."""
    return part.get("place_on") == "plane" or (part.get("place_on") is None and part.get("top_height") is not None)


def plane_height(win, part):
    """The plane's height (z): the one typed, else the top of what is shown (the clip box's top, else the tomogram's)."""
    if part.get("top_height") is not None:
        return float(part["top_height"])
    from .storyboard import clip_box
    nz = win.st.ds.shape[0]; cb = clip_box(win.spec, win.st.ds.shape)
    return float(cb[1][2]) if cb else float(nz - 1)


def height_of(win, part, f):
    """The height (z, voxels) of a new point at f: on the plane, else what is under the mouse, else the slice."""
    if on_plane(part):
        return plane_height(win, part)
    p = win.st.ren.pick_point(*f) if win.st.ren is not None else None
    if p is not None:
        return float(p[2])
    plan = win.timeline.canvas.plan
    return float(plan.frames[win.frame]["k"]) if plan is not None and 0 <= win.frame < len(plan.frames) else 0.0


def point_at(win, part, f):
    """The point under f (fractions of the top view) at the height new points get."""
    z = height_of(win, part, f)
    q = win.st.ren.to_plane(f[0], f[1], z)
    return None if q is None else [float(q[0]), float(q[1]), float(z)]


def start(win, pid):
    """Switch the preview to the view from above for part pid (the view is not changed, only drawn differently)."""
    part = win.parts_panel.part(pid)
    if part is None or part.get("type") != "path":
        return
    if (part.get("source") or {}).get("kind") != "points":
        win.parts_panel.set(pid, "source", dict(part.get("source") or {}, kind="points"))
    win.clicks.end_for(pid); win.top_edit = dict(pid=pid, draw=False); win.selected_part = pid
    win.path_edit_paused = None
    if win.parts_panel.open_id == pid:
        win.parts_panel.fill_details(pid)
    strip(win).show(); strip(win).update()
    win.req = {"at": {"part": pid, "u": 0.0}}; win.schedule(0)
    win.say("Seen from above. Click to add points (" + ("on a flat plane" if on_plane(part) else "each on the top "
            "surface under the mouse") + "), drag a point to move it, "
            "or press 'Draw the path' and draw it. Esc or 'Edit from above' again goes back.", "ok")


def stop(win):
    if getattr(win, "top_edit", None) is None:
        return
    pid = win.top_edit["pid"]; win.top_edit = None; win._cam_inset = None; part = win.parts_panel.part(pid)
    if part is not None and win.selected_part == pid and win.req is None and len(part.get("waypoints") or []) > 1:
        win.req = {"at": {"part": pid, "u": 0.0}}  # (the path just laid out, not the end of the movie)
    if getattr(win, "_top_strip", None) is not None:
        win._top_strip.hide()
    if part is not None and win.parts_panel.open_id == pid:  # (2026-12-24: not one that was just deleted)
        win.parts_panel.fill_details(pid)
    win.schedule(0)


def leave(win, pid=None):
    """2026-12-19 (the user: the plane and the camera picture stayed through all the scenes): the view from above
    belongs to its path part; another part selected, the playhead on another part, playback or another step ends it."""
    t = getattr(win, "top_edit", None)
    if t is not None and (pid is None or pid != t["pid"]):
        stop(win)


def click(win, f):
    """A click in the top view: a point after the selected one, at the chosen height. True when handled."""
    pid = win.top_edit["pid"]; part = win.parts_panel.part(pid)
    if part is None or win.st.ren is None:
        return False
    q = point_at(win, part, f)
    if q is None:
        return True
    ws = list(part.get("waypoints") or []); at = (win.path_point[1] + 1) if win.path_point and win.path_point[0] == pid else len(ws)
    ws.insert(at, dict(point=q, pause=0.0)); part["waypoints"] = ws
    win.path_point = (pid, at); win.editor.commit(select=pid)  # (first: the table of points marks the new one)
    win.say(f"Point {at + 1} added.", "ok")
    return True


def spaced(px, gap=POINT_GAP_PX):
    """Keep the simplified stroke's points no closer than `gap` pixels (the last point always stays)."""
    kept = [np.asarray(px[0], float)]
    for p in px[1:-1]:
        if np.hypot(*(np.asarray(p, float) - kept[-1])) >= gap:
            kept.append(np.asarray(p, float))
    last = np.asarray(px[-1], float)
    if len(kept) > 1 and np.hypot(*(last - kept[-1])) < gap * 0.5:
        kept[-1] = last
    else:
        kept.append(last)
    return np.array(kept)


def finish_stroke(win, s):
    """A path drawn in the top view: simplified (RDP), at most one point per POINT_GAP_PX, replacing the points."""
    pid = win.top_edit["pid"]; part = win.parts_panel.part(pid)
    px = np.asarray(s["px"], float); fr = np.asarray(s["pts"], float)
    if part is None or len(px) < 2 or drawing.length(px) < POINT_GAP_PX:
        win.say("Draw a longer line for the path.", "err"); return None
    kept = spaced(drawing.simplify(px, 1.5))
    idx = [int(np.argmin(np.hypot(*(px - k).T))) for k in kept]
    ws = []
    for j in idx:
        q = point_at(win, part, tuple(fr[j]))
        if q is not None:
            ws.append(dict(point=q, pause=0.0))
    if len(ws) < 2:
        return None
    part["waypoints"] = ws; win.top_edit["draw"] = False
    win.editor.commit(select=pid); win.path_point = None
    if win.parts_panel.open_id == pid:
        win.parts_panel.fill_details(pid)
    win.say(f"The path now has {len(ws)} points. Drag them to adjust; Play path flies it.", "ok")
    return ws


def strip(win):
    if getattr(win, "_top_strip", None) is None:
        win._top_strip = HeightStrip(win); win.prev_strip_layout.addWidget(win._top_strip); win._top_strip.hide()
    return win._top_strip


class HeightStrip(QtW.QWidget):
    """The heights of the path's points while editing from above: drag a point up or down to change its height."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.setFixedHeight(STRIP_H); self.drag = None
        self.setToolTip("Height of each point above the bottom of the tomogram (left: first point). Drag a point up or down "
                        "to change its height.")
        self.setMouseTracking(True)

    def _part(self):
        t = getattr(self.win, "top_edit", None)
        return self.win.parts_panel.part(t["pid"]) if t else None

    def _geom(self):
        nz = self.win.st.ds.shape[0]; m = 14
        return AXIS_W, self.width() - m, 18, self.height() - 16, max(1.0, nz - 1.0)

    def _xy(self, i, n, z):
        x0, x1, y0, y1, top = self._geom()
        x = x0 + (x1 - x0) * (i / (n - 1) if n > 1 else 0.5)
        return QtC.QPointF(x, y1 - (y1 - y0) * min(1.0, max(0.0, z / top)))

    def heights(self):
        p = self._part()
        out = []
        for w in (p.get("waypoints") or []) if p else []:
            q = w.get("point") if w.get("point") is not None else w.get("pos")
            out.append(float(q[2]) if q is not None else 0.0)
        return out

    def paintEvent(self, e):
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing); pal = self.palette()
        p.fillRect(self.rect(), pal.alternateBase())
        zs = self.heights(); n = len(zs); x0, x1, y0, y1, top = self._geom()
        dim, ink = pal.placeholderText().color(), pal.text().color()
        f = p.font(); f.setPointSizeF(max(7.0, f.pointSizeF() * 0.85)); p.setFont(f)
        # 2026-12-15: the height axis on the left (slices, and nm when the voxel size is known), with grid lines
        from .overlays import voxel_size
        vox = voxel_size(self.win.spec, self.win.st.ds) if self.win.spec is not None else None
        p.setPen(QtG.QPen(dim, 1)); p.drawLine(QtC.QPointF(x0 - 4, y0), QtC.QPointF(x0 - 4, y1))
        for z in (0.0, top / 2, top):
            y = y1 - (y1 - y0) * z / top
            p.setPen(QtG.QPen(dim, 1, QtC.Qt.DotLine)); p.drawLine(QtC.QPointF(x0 - 4, y), QtC.QPointF(x1, y))
            p.setPen(dim); p.drawText(QtC.QRectF(0, y - 7, x0 - 8, 14), QtC.Qt.AlignRight | QtC.Qt.AlignVCenter, f"z {int(round(z))}")
        p.setPen(dim)
        unit = f", {top * vox / 10:.0f} nm thick" if vox else ""
        left, right = "height of each point, in slices (drag up or down)", f"bottom 0, top {int(top)}{unit}"
        p.drawText(QtC.QRectF(x0, y1 + 1, x1 - x0, 14), QtC.Qt.AlignLeft, left)
        if p.fontMetrics().horizontalAdvance(left + "   " + right) <= x1 - x0:  # (in a narrow window they lay over each other)
            p.drawText(QtC.QRectF(x0, y1 + 1, x1 - x0, 14), QtC.Qt.AlignRight, right)
        if not n:
            p.end(); return
        pts = [self._xy(i, n, z) for i, z in enumerate(zs)]
        p.setPen(QtG.QPen(QtG.QColor("#3a6fd8"), 2))
        for a, b in zip(pts, pts[1:]):
            p.drawLine(a, b)
        sel = self.win.path_point[1] if self.win.path_point and self.win.path_point[0] == self.win.top_edit["pid"] else None
        for i, q in enumerate(pts):
            p.setPen(QtG.QPen(QtG.QColor(0, 0, 0), 1))
            p.setBrush(QtG.QColor("#ffd23f" if i == sel else "#2e9e44" if i == 0 else "#d1495b" if i == n - 1 else "#3a6fd8"))
            p.drawEllipse(q, 6, 6)
            p.setPen(ink)  # (the theme's text colour: black was lost on the dark theme)
            label = f"{i + 1}: z {zs[i]:.0f}" if i == sel or i == self.drag else str(i + 1)
            p.drawText(QtC.QRectF(q.x() - 40, q.y() - 19, 80, 12), QtC.Qt.AlignCenter, label)
        p.end()

    def _hit(self, pos):
        zs = self.heights()
        for i, z in enumerate(zs):
            q = self._xy(i, len(zs), z)
            if math.hypot(q.x() - pos.x(), q.y() - pos.y()) <= 9:
                return i
        return None

    def mousePressEvent(self, e):
        i = self._hit(e.position())
        if i is not None:
            self.drag = i; self.win.path_point = (self.win.top_edit["pid"], i); self.update()

    def mouseMoveEvent(self, e):
        if self.drag is None:
            self.setCursor(QtC.Qt.SizeVerCursor if self._hit(e.position()) is not None else QtC.Qt.ArrowCursor); return
        x0, x1, y0, y1, top = self._geom()
        z = round(min(top, max(0.0, (y1 - e.position().y()) / max(1.0, y1 - y0) * top)), 1)
        set_height(self.win, self.drag, z, commit=False); self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None; self.win.editor.commit(select=self.win.top_edit["pid"])


def set_height(win, i, z, commit=True):
    """Point i of the path being edited at height z (its look-at point, or a stored view's camera)."""
    t = getattr(win, "top_edit", None); pid = t["pid"] if t else win.selected_part
    part = win.parts_panel.part(pid) if pid else None
    if part is None or not (0 <= i < len(part.get("waypoints") or [])):
        return
    w = part["waypoints"][i]; key = "point" if w.get("point") is not None else "pos"
    q = list(w[key]); q[2] = float(z); w[key] = q
    if commit:
        win.editor.commit(select=pid)
    else:
        win.schedule(0)
