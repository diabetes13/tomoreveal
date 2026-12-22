"""Moving and resizing a model's box in the picture (2026-12-16, the user's wish). With a model's settings open, its
box shows over the preview: drag inside it (or its middle ring) to move the model, drag a corner to make it bigger or
smaller (place["scale"], the same in every direction). The model and its marker follow at once (a matrix on their
actors); on release the place is written: one Undo step, and the model is placed again in the background."""
import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG

from . import models as M
from .path_edit import on_plane

GRAB = 9  # px: how near a corner or the middle the mouse must be
EDGES = ((0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7))


def selected(win):
    """(model, structure id) of the model whose box shows: its settings open in the Movie or Structures step, placed
    on its own (not following another model), its box known."""
    if win.spec is None or win.busy or win.gen is not None or win.st.ds is None or win.st.ren is None or getattr(win, "_insp_last", None) != "structure":
        return None
    if win.steps.currentIndex() not in (win.STEP_MOVIE, win.STEP_STRUCTURES) or win.slices_shown():
        return None
    if win.clicks.mode is not None or getattr(win, "model_turn", None) or getattr(win, "top_edit", None):
        return None
    key = getattr(win, "selected_structure", None)
    if not isinstance(key, str) or not key.startswith("model:"):
        return None
    m = M.find(win.spec, key.split(":", 1)[1].split("#")[0])
    if m is None or M.leader_of(M.models_of(win.spec), m) is not None:
        return None
    kk = win.st.ds.id_of(key)
    if kk is None or shape_of(win, kk) is None:
        return None
    return m, kk


def free_view(win):
    """A model's settings open while the picture shows a locked part (2026-12-16, the user: with the parts before it
    locked, the model could not be turned or moved): show the fresh scene, a free view of its own that no part keeps.
    True when it is shown now."""
    from . import gui_fresh
    if gui_fresh.on(win):
        return False
    if selected(win) is None:
        return False
    gui_fresh.start(win, "scene"); win._model_fresh = True
    win.say("This part is locked, so a free view shows while you edit the model: no part changes.")
    return True


def end_free_view(win):
    """The model's settings closed: the movie's frame again."""
    if getattr(win, "_model_fresh", False) and not win.busy and selected(win) is None and win.clicks.mode is None:
        from . import gui_fresh
        win._model_fresh = False; gui_fresh.stop(win)


def shape_of(win, kk):
    """(corners, centre, half) of model kk's box as the frame shows it (2026-12-17: moved by the part's own place)."""
    ren = win.st.ren; got = ren._marker_shape(kk)
    Ml = (getattr(ren, "_mpl_now", None) or {}).get(kk)
    if got is None or Ml is None:
        return got
    corners, centre, half = got
    return live(Ml, corners), live(Ml, [centre])[0], half * float(np.cbrt(abs(np.linalg.det(Ml[:3, :3]))))


def target_place(win, m):
    """(place, step): where a drag writes (the step on screen, else the movie's own place, step None)."""
    from . import gui_steps
    st = gui_steps.model_step(win)
    return (gui_steps.place_in(win, st, m), st) if st is not None else (m.get("place"), None)


def live(T, pts):
    return np.asarray(pts, float) @ T[:3, :3].T + T[:3, 3] if T is not None else np.asarray(pts, float)


def box_now(win):
    """(corners, centre) of the selected model's box as shown now (during a drag: moved / resized)."""
    got = selected(win)
    if got is None:
        return None
    m, kk = got
    corners, centre, _half = shape_of(win, kk)
    T = (win.st.ren.model_live or {}).get(kk)
    return live(T, corners), live(T, [centre])[0]


def shown(win, prev):
    """[(name, widget point, 3D point)] for the 8 corners ("c0".."c7") and the middle ("mid"), in front of the camera."""
    b = box_now(win)
    if b is None or not prev.image_px():
        return []
    corners, centre = b; out = []
    for name, p in [(f"c{i}", c) for i, c in enumerate(corners)] + [("mid", centre)]:
        f, ok = win.st.ren.project(p)
        if ok:
            out.append((name, prev.to_widget(*f), np.asarray(p, float)))
    return out


def _inside(pts, pos):
    """Is widget point pos inside the outline of the projected corners (their convex hull)?"""
    P = np.array([(q.x(), q.y()) for q in pts], float)
    try:
        from scipy.spatial import ConvexHull
        H = P[ConvexHull(P).vertices]  # (counter-clockwise)
    except Exception:  # noqa: BLE001 (flat on the screen: no outline to grab)
        return False
    x, y = pos.x(), pos.y()
    for (x0, y0), (x1, y1) in zip(H, np.roll(H, -1, axis=0)):
        if (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0) < 0:
            return False
    return True


def handle_at(win, prev, pos):
    """("corner"|"move", 3D point) under widget point pos, or None."""
    hs = shown(win, prev)
    if not hs:
        return None
    best = None
    for name, w, p in hs:
        d = ((w.x() - pos.x()) ** 2 + (w.y() - pos.y()) ** 2) ** 0.5
        if d <= GRAB and (best is None or d < best[0] or (name == "mid" and d <= best[0] + 1)):
            best = (d, name, p)
    if best is not None:
        return ("move" if best[1] == "mid" else "corner"), best[2]
    corners = [w for n, w, _ in hs if n != "mid"]
    if len(corners) == 8 and _inside(corners, pos):
        return "move", next(p for n, _, p in hs if n == "mid")
    return None


class BoxDrag:
    """press / move / release on a model's box; OverlayDrag calls it after a cut's handles."""

    def __init__(self, win):
        self.win = win; self.drag = None

    def press(self, f, mods):
        w = self.win
        if f is None or selected(w) is None:
            return False
        h = handle_at(w, w.prev, w.prev.to_widget(*f))
        if h is None:
            return False
        m, kk = selected(w); kind, p = h
        _corners, centre, _half = shape_of(w, kk)
        c = np.asarray(centre, float)
        n = np.asarray(w.st.ren.camera_frame()[4], float); P = np.asarray(p, float)
        cp = c - float((c - P) @ n) * n  # (the middle seen on the plane the corner is dragged on: sizes as on screen)
        self.drag = dict(kind=kind, mid=m["id"], kk=kk, c=c, cp=cp, p=P, start=self._target(f, p), T=None, moved=False)
        return True

    def _target(self, f, p):
        ren = self.win.st.ren; o, ray = ren.ray(f[0], f[1])
        return on_plane(o, ray, np.asarray(p, float), ren.camera_frame()[4])

    def matrix(self, g, now):
        """The 4x4 matrix of the drag so far (move: a shift; corner: a scale about the box's middle)."""
        T = np.eye(4)
        if g["kind"] == "move":
            T[:3, 3] = now - g["start"]
            return T, None
        r0 = float(np.linalg.norm(g["start"] - g["cp"])); r1 = float(np.linalg.norm(now - g["cp"]))
        if r0 < 1e-6:
            return None, None
        old = M.scale_of(target_place(self.win, M.find(self.win.spec, g["mid"]) or {})[0])
        k = min(M.SCALE_MAX / old, max(M.SCALE_MIN / old, r1 / r0))
        T[:3, :3] *= k; T[:3, 3] = g["c"] - k * g["c"]
        return T, k

    def inside(self, g, T, k):
        """The drag's matrix limited so the box stays inside the volume (2026-12-16): no bigger than the volume, and
        stopped at its faces."""
        ren = self.win.st.ren; shape = self.win.st.ds.shape
        corners = np.asarray(shape_of(self.win, g["kk"])[0], float)
        C = live(T, corners)
        if k is not None:
            size = C.max(0) - C.min(0); lo, hi = M.grid_limits(shape)
            f = float(np.min(np.where(size > 1e-9, (hi - lo) / np.maximum(size, 1e-9), np.inf)))
            if f < 1.0:
                k = k * f; T = np.eye(4); T[:3, :3] *= k; T[:3, 3] = g["c"] - k * g["c"]; C = live(T, corners)
        d = M.shift_inside(C, shape)
        if np.any(np.abs(d) > 1e-9):
            T = T.copy(); T[:3, 3] += d
        return T, k

    def move(self, f, mods):
        g = self.drag; w = self.win
        if g is None or f is None:
            return
        now = self._target(f, g["p"])
        if now is None or g["start"] is None:
            return
        T, k = self.matrix(g, now)
        if T is None:
            return
        T, k = self.inside(g, T, k)
        g["T"], g["k"], g["moved"] = T, k, True
        w.st.ren.model_live = {g["kk"]: T}
        w.req = {"frame": w.frame}; w.schedule(0, rough=True); w.prev.update()
        if k is not None:
            sc = M.scale_of(target_place(w, M.find(w.spec, g["mid"]) or {})[0]) * k
            w.banner.show_text(f"{sc:.2f} × its real size") if getattr(w, "banner", None) is not None else None

    def release(self):
        g = self.drag; self.drag = None; w = self.win
        if w.st.ren is not None:
            w.st.ren.model_live = {}
        if getattr(w, "banner", None) is not None:
            w.banner.show_text("")
        m = M.find(w.spec, g["mid"]) if g is not None else None
        if g is None or not g["moved"] or g["T"] is None or m is None:
            w.schedule(0); return
        here_p, step = target_place(w, m)  # (2026-12-17: in a step, the step's own place)
        p = dict(here_p or {}); c = np.asarray(p.get("centre") or g["c"], float)
        p["centre"] = [round(float(v), 3) for v in live(g["T"], [c])[0]]
        if g["kind"] == "corner":
            sc = round(M.scale_of(p) * float(g["k"]), 4)
            if abs(sc - 1.0) < 0.005:
                p.pop("scale", None)  # (back at its real size)
            else:
                p["scale"] = sc
        p.pop("on", None); p.pop("along", None)
        if step is not None:
            from . import gui_steps
            gui_steps.put_place(w, step, m, p)
            w.say("Moved the model in this step: the movie moves it there smoothly." if g["kind"] == "move" else
                  f"The model is {M.scale_of(p):.2f} times its real size in this step.", "ok")
            return
        if p.get("fit"):
            p["fit"] = {**p["fit"], "moved": True}
        m["place"] = p; w.editor.commit(); w.schedule(0)
        sc = M.scale_of(p)
        w.say("Moved the model." if g["kind"] == "move" else
              ("The model is at its real size." if sc == 1.0 else
               f"The model is shown at {sc:.2f} times its real size: not to scale with the tomogram (Size, in its settings)."),
              "ok" if g["kind"] == "move" or sc == 1.0 else "warn")


def paint(p, prev, win):
    """The box's edges (dashed), squares on its corners and a ring at its middle; while a drag goes, in orange."""
    if getattr(win, "_model_fresh", False) and selected(win) is None:
        QtC.QTimer.singleShot(0, win, lambda: end_free_view(win))
    hs = shown(win, prev)
    if len(hs) < 9:
        return
    pts = {n: w for n, w, _ in hs}
    held = getattr(getattr(win, "box_drag", None), "drag", None)
    col = QtG.QColor(255, 140, 60) if held else QtG.QColor(255, 255, 255)
    pen = QtG.QPen(col, 1.4); pen.setStyle(QtC.Qt.DashLine); p.setPen(pen); p.setBrush(QtC.Qt.NoBrush)
    for a, b in EDGES:
        p.drawLine(QtC.QPointF(pts[f"c{a}"]), QtC.QPointF(pts[f"c{b}"]))
    p.setPen(QtG.QPen(QtG.QColor(255, 140, 60), 1.6)); p.setBrush(QtG.QColor(255, 255, 255))
    r = 4.5
    for i in range(8):
        q = pts[f"c{i}"]; p.drawRect(QtC.QRectF(q.x() - r, q.y() - r, 2 * r, 2 * r))
    q = pts["mid"]; p.setBrush(QtC.Qt.NoBrush); p.drawEllipse(QtC.QPointF(q), r + 2, r + 2)
