"""Turning the view with the mouse and keys (PLAN-free-rotation Phase 2): free turning like a ball, or upright turning
(the tomogram's Z stays up); rolling near the edge of the picture; one axis with X / Y / Z held, 15° steps with Ctrl,
roll only with R; Straighten. Works on view dicts (tilt, az, zoom, pan and, for a free view, rot)."""
import math

import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import orient

FREE_SPEED = 0.4                 # degrees per pixel of a free turn
UPRIGHT_SPEED = (0.35, 0.25)     # degrees per pixel of an upright turn (az, tilt): as before
SNAP = 15.0                      # degrees per step with Ctrl held, and of Shift+arrows
EDGE = 0.4                       # a drag starting further than this (fraction of the picture's height) from the middle rolls
AXES = {QtC.Qt.Key_X: "x", QtC.Qt.Key_Y: "y", QtC.Qt.Key_Z: "z", QtC.Qt.Key_R: "roll"}
MODES = (("free", "Free (like a ball)"), ("upright", "Upright (the tomogram's Z stays up)"))


def mode(spec):
    """"free" or "upright" (a project without the setting: upright, as before)."""
    return "free" if (spec or {}).get("view_mode") == "free" else "upright"


def framer(win):
    spec = win.spec_for()
    return win.st.ren._framer(spec, spec["output"]["size"])


def rot_of(fr, v):
    q = orient.view_rot(v)
    return q if q is not None else orient.from_tilt_az(fr, float(v.get("tilt", 42)), float(v.get("az", 0)))


def snap(deg, on):
    return round(deg / SNAP) * SNAP if on else deg


def free_view(fr, v, q):
    """v with the free orientation q (and its nearest tilt and az); a turntable orientation is stored as plain numbers."""
    t, a = orient.to_tilt_az(fr, q)
    out = dict(v, tilt=t, az=a)
    if 0.0 <= t <= 180.0 and orient.angle_between(q, orient.from_tilt_az(fr, t, a)) < 1e-6:
        out.pop("rot", None)  # (the same view as tilt and az: older readers see exactly it)
    else:
        out["rot"] = orient.stored(q)
    return out


def upright_view(fr, v, dt, da):
    """v turned upright: tilt by dt (0..180: from above to below, no stop at the side) and az by da."""
    t0, a0 = (orient.to_tilt_az(fr, orient.view_rot(v)) if orient.view_rot(v) is not None
              else (float(v.get("tilt", 42)), float(v.get("az", 0))))
    out = dict(v, tilt=min(180.0, max(0.0, t0 + dt)), az=((a0 + da + 180.0) % 360.0) - 180.0)
    out.pop("rot", None)
    return out


def turned(fr, v0, how, dx=0.0, dy=0.0, roll=0.0, ctrl=False, view_mode="free"):
    """The view v0 after a drag of (dx, dy) pixels or a roll of `roll` degrees (the mouse's turn around the middle of
    the picture, counter-clockwise positive). how: None, "x" / "y" / "z" (one axis of the tomogram) or "roll"."""
    if how is None and view_mode == "upright":
        return upright_view(fr, v0, snap(dy * UPRIGHT_SPEED[1], ctrl), snap(-dx * UPRIGHT_SPEED[0], ctrl))
    q0 = rot_of(fr, v0); R0 = orient.matrix(q0); right, up, back = R0[:, 0], R0[:, 1], R0[:, 2]
    if how == "roll":
        M = orient.rotation(back, -snap(roll, ctrl))  # the picture turns with the mouse
    elif how in ("x", "y", "z"):
        a = np.eye(3)[("x", "y", "z").index(how)]; ar, au, ab = float(a @ right), float(a @ up), float(a @ back)
        h = math.hypot(ar, au)
        phi = FREE_SPEED * (dy * ar - dx * au) / h if h > 0.3 else -FREE_SPEED * dx * (1.0 if ab >= 0 else -1.0)
        M = orient.rotation(a, snap(phi, ctrl))
    else:
        M = orient.rotation(up, snap(-FREE_SPEED * dx, ctrl)) @ orient.rotation(right, snap(FREE_SPEED * dy, ctrl))
    return free_view(fr, v0, orient.from_matrix(M @ R0))


def key_turn(fr, v, dx=0.0, dy=0.0, roll=0.0, view_mode="free"):
    """Keys: the turn a drag of dx, dy degrees gives (right and down positive), or a roll (counter-clockwise positive)."""
    if view_mode == "upright" and not roll:
        return upright_view(fr, v, dy, -dx)
    q = rot_of(fr, v); R = orient.matrix(q); right, up, back = R[:, 0], R[:, 1], R[:, 2]
    M = orient.rotation(back, -roll) if roll else orient.rotation(up, -dx) @ orient.rotation(right, dy)
    return free_view(fr, v, orient.from_matrix(M @ R))


def half_turn(fr, v, view_mode):
    """5: the view from the other side (half way round the screen's up-down line; upright: around Z)."""
    if view_mode == "upright" and orient.view_rot(v) is None:
        return upright_view(fr, v, 0.0, 180.0)
    q = rot_of(fr, v)
    return free_view(fr, v, orient.turn(q, orient.screen_axis(q, "up"), 180.0))


LOOKS = {"top": (0.0, 0.0), "front": (90.0, 0.0), "side": (90.0, 90.0),
         "bottom": (180.0, 0.0), "back": (90.0, 180.0), "other side": (90.0, -90.0)}


def look_from(v, where):
    t, a = LOOKS[where]
    out = dict(v, tilt=t, az=a); out.pop("rot", None)
    return out


def straightened(fr, v):
    """The nearest view with the tomogram's Z pointing up or down the screen, or straight at or away from the viewer
    (a top or bottom view keeps its turn in the picture); the view direction changes as little as needed."""
    q = rot_of(fr, v); back, up = orient.axes(q); z = np.array([0.0, 0, 1])
    if abs(float(back @ z)) > math.cos(math.radians(30)):  # looking along Z: a top or bottom view
        b = z if back[2] > 0 else -z
        u = up - b * float(up @ b)
        if np.linalg.norm(u) < 1e-6:
            u = orient.screen_axis(q, "right")
        return free_view(fr, v, orient.from_axes(b, u))
    u = orient.upright(back, up)
    if float(up @ u) < 0:
        u = -u  # upside down stays upside down (Z pointing down the screen)
    return free_view(fr, v, orient.from_axes(back, u))


def filled(fr, a, b):
    """Two views to glide between: when one is free, both get rot (the glide takes the short way round)."""
    if orient.view_rot(a) is None and orient.view_rot(b) is None:
        return a, b
    return (dict(a, rot=orient.stored(rot_of(fr, a))), dict(b, rot=orient.stored(rot_of(fr, b))))


def edge_roll(prev, pos):
    """Whether a drag starting at widget point pos rolls (outside the ring), and the ring (centre, radius)."""
    c = prev.to_widget(0.5, 0.5); r = EDGE * abs(prev.to_widget(0.5, 1.0).y() - prev.to_widget(0.5, 0.0).y())
    return math.hypot(pos.x() - c.x(), pos.y() - c.y()) > r, (c, r)


def swept(prev, a, b):
    """Degrees the mouse turned from a to b around the middle of the picture (counter-clockwise positive)."""
    c = prev.to_widget(0.5, 0.5)
    t0 = math.atan2(-(a.y() - c.y()), a.x() - c.x()); t1 = math.atan2(-(b.y() - c.y()), b.x() - c.x())
    return math.degrees(((t1 - t0 + math.pi) % (2 * math.pi)) - math.pi)


def paint_ring(p, prev, nav):
    """The faint roll ring while the left button turns the view (preview only)."""
    d = nav.drag
    if d is None or d["kind"] != "rotate":
        return
    _, (c, r) = edge_roll(prev, c0 := prev.to_widget(0.5, 0.5))
    col = QtG.QColor(prev.palette().color(QtG.QPalette.Text)); col.setAlpha(110 if d.get("how") == "roll" else 45)
    pen = QtG.QPen(col, 1.5); pen.setStyle(QtC.Qt.DashLine); p.setPen(pen); p.setBrush(QtC.Qt.NoBrush)
    p.drawEllipse(c0, r, r)
    how, ren = d.get("how"), nav.win.st.ren
    if how in ("x", "y", "z") and ren is not None:  # the axis it turns around, through the turning centre
        P = nav.pivot_point(); L = 0.6 * max(nav.win.st.ds.shape); a = np.eye(3)[("x", "y", "z").index(how)]
        (fa, oa), (fb, ob) = on_picture(nav.win, P - L * a), on_picture(nav.win, P + L * a)
        if oa and ob:
            col.setAlpha(150); pen = QtG.QPen(col, 1.5); pen.setStyle(QtC.Qt.DashDotLine); p.setPen(pen)
            p.drawLine(prev.to_widget(*fa), prev.to_widget(*fb))


def ctrl_held():
    return bool(QtW.QApplication.keyboardModifiers() & QtC.Qt.ControlModifier)


# ---- the turning centre (Phase 3): the middle of the segmentation, a point you set, or the middle of the picture ----
PIVOTS = (("shown", "The middle of the segmentation"), ("point", "A point I set (double-click a structure)"),
          ("picture", "The middle of the picture"))


def pivot_mode(spec):
    """"picture" (the old way: the point in the middle of the picture) or "shown" (the default)."""
    return "picture" if (spec or {}).get("pivot_mode") == "picture" else "shown"


def box_middle(win):
    """The middle of what the view frames (the clip box when the view is fitted to it, else the whole tomogram)."""
    from .storyboard import main_box
    lo, hi = main_box(win.spec_for(), win.st.ds.shape)
    return (np.asarray(lo, float) + np.asarray(hi, float)) / 2


def look_at(win, v):
    """The point the camera looks at (the middle of the picture): the box's middle plus the view's pan."""
    return box_middle(win) + np.asarray(v.get("pan") or [0.0, 0.0, 0.0], float)


def shown_middle(win):
    """The middle of the structures drawn now (inside the clip box), or of the clip box / tomogram without any."""
    lo, hi = shown_box(win)
    return (lo + hi) / 2


def drag_centre(win, default):
    """What a mouse turn goes around (2026-12-18, the user: hard to turn when zoomed in; like ChimeraX's "front
    centre"): while what is shown fits in the picture, default (its middle); once zoomed in so it does not, the
    point on the surface at the middle of the picture (else default)."""
    ren = getattr(win.st, "ren", None)
    if ren is None:
        return default
    try:
        lo, hi = shown_box(win)
        corners = [np.array([(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]]) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
        seen = [ren.project(c) for c in corners]
        if all(ok and -0.02 <= x <= 1.02 and -0.02 <= y <= 1.02 for (x, y), ok in seen):
            return default
        p = ren.pick_point(0.5, 0.5, fast=True)
        box = looked_at(win)  # 2026-12-23 (the user: the cube acts weird on a model): around the model, not around a
        if box is not None:   # faded structure that happens to lie in front of it
            lo, hi = box; pad = 0.05 * (hi - lo) + 1.0
            if p is None or np.any(np.asarray(p, float) < lo - pad) or np.any(np.asarray(p, float) > hi + pad):
                p = (lo + hi) / 2
    except Exception:  # (no frame drawn yet: the usual centre)
        return default
    return default if p is None else np.asarray(p, float)


def looked_at(win):
    """(lo, hi) voxels of what the picture is about: the objects in focus of a close-up (or of a step or hold that goes
    on with it), else the model selected in the list while its middle is in the picture; None for neither."""
    ren = win.st.ren; ds = win.st.ds; s = (getattr(ren, "_shown_args", None) or [{}])[0]
    from .parts import make_target, target_items
    items = target_items(s.get("target")) if float(s.get("e") or 0.0) > 0 else []
    focus = bool(items)
    if not items:
        key = getattr(win, "selected_structure", None)
        if not (isinstance(key, str) and key.startswith("model:")) or ds.id_of(key) is None:
            return None
        items = [(key, None)]
    try:
        lo, hi = (np.asarray(v, float) for v in ds.targets_box(make_target(items), pad=False))
    except (KeyError, IndexError, TypeError, ValueError):  # (an object that is no longer there)
        return None
    M = ren.model_matrix(ds.id_of(items[0][0])) if len(items) == 1 else None
    if M is not None:  # (a step moved the model)
        P = np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
        P = P @ M[:3, :3].T + M[:3, 3]; lo, hi = P.min(0), P.max(0)
    (x, y), ok = ren.project((lo + hi) / 2)
    return (lo, hi) if ok and (focus or (0 <= x <= 1 and 0 <= y <= 1)) and -0.5 <= x <= 1.5 and -0.5 <= y <= 1.5 else None


class CloseupTurn:
    """2026-12-23: one turn of a close-up (or of a hold that goes on with it), a drag or a click on the view cube. It is
    worked out from the picture on screen: a close-up that spins or rocks turns from where it is now, and what it is
    about keeps its place in the picture."""

    def __init__(self, win, part):
        from . import moves
        self.win, self.pid = win, part["id"]
        frames = win.timeline.canvas.plan.frames; here = frames[win.frame].get("part")
        idx = [i for i, f in enumerate(frames) if f.get("part") == here and f.get("phase") == "main"]
        if idx and win.frame < idx[0]:  # in the camera flight the picture is between two views: at the part's own one
            win.timeline.set_frame(idx[0]); win.frame = idx[0]; win.req = {"frame": idx[0]}; win.do_preview(quick=True)
        u = (win.frame - idx[0] + 0.5) / len(idx) if idx else 0.0
        self.at = {"part": here, "u": min(0.9999, max(0.0, u))}  # (a new angle may change the flight's length)
        self.fr = framer(win); self.v0 = closeup_view(win, part)
        pos, self.foc, right, up, d = win.st.ren.camera_frame()
        shown = np.column_stack([right, up, -np.asarray(d, float)]); base = orient.matrix(rot_of(self.fr, self.v0))
        mv = moves.move_of(part); self.pre = self.post = np.eye(3)  # shown = pre @ base @ post
        if mv["kind"] not in ("none", "wiggle"):
            if mv["axis"] in ("screen", "screen_side", "view"):
                self.post = base.T @ shown
            else:
                self.pre = shown @ base.T
            self.v0 = free_view(self.fr, self.v0, orient.from_matrix(shown))
        self.moving = mv["kind"] not in ("none", "wiggle")
        self.P = drag_centre(win, None)
        self.pan0 = np.asarray((part.get("view") or {}).get("pan") or [0.0, 0.0, 0.0], float)

    def show(self, v):
        """The close-up seen as view v (v0 turned)."""
        win = self.win; part = win.parts_panel.part(self.pid)
        if part is None:
            return
        R1 = orient.matrix(rot_of(self.fr, v)); base = v
        if self.moving:
            base = free_view(self.fr, v, orient.from_matrix(self.pre.T @ R1 @ self.post.T))
        set_closeup_view(part, base)
        if self.P is not None:
            R = R1 @ orient.matrix(rot_of(self.fr, self.v0)).T
            part["view"]["pan"] = [round(float(a), 4) for a in self.pan0 + (np.eye(3) - R) @ (self.P - self.foc)]
        win.parts_panel.refresh_line(part["id"]); win.editor.changed()
        win.req = {"at": dict(self.at)}; win.do_preview(quick=True)


def shown_box(win):
    """(lo, hi) voxels x y z of what shown_middle takes the middle of."""
    from .storyboard import class_spec, clip_box
    ds, spec = win.st.ds, win.spec_for(); nz, ny, nx = ds.shape
    cb = clip_box(spec, ds.shape)
    blo, bhi = (np.array(cb[0], float), np.array(cb[1], float)) if cb else (np.zeros(3), np.array([nx - 1, ny - 1, nz - 1], float))
    los, his = [], []
    for k in list(ds.meshes):
        sl = ds.bbox.get(k)
        if sl is None or not class_spec(spec, ds, k).get("show", True):
            continue
        los.append([sl[2].start, sl[1].start, sl[0].start]); his.append([sl[2].stop - 1, sl[1].stop - 1, sl[0].stop - 1])
    if los:
        lo, hi = np.maximum(np.min(los, 0), blo), np.minimum(np.max(his, 0), bhi)
        if np.all(hi >= lo):
            return lo.astype(float), hi.astype(float)
    return blo, bhi


def set_point(v):
    p = (v or {}).get("pivot")
    try:
        p = np.asarray(p, float)
    except (TypeError, ValueError):
        return None
    return p if p.shape == (3,) and np.all(np.isfinite(p)) else None


def pivot_of(win, v):
    """The point a view turns around."""
    if pivot_mode(win.spec) == "picture":
        return look_at(win, v)
    p = set_point(v)
    return p if p is not None else shown_middle(win)


def closeup_part(win):
    """2026-12-16 (the user: in a zoom into a model the view could not be turned): the close-up on screen whose own
    angle a drag turns (not a view-locked one, not while the fresh scene shows), or None."""
    from .edits import view_locked
    if getattr(win, "fresh", None) is not None or win.spec is None:
        return None
    part = win.view_source()
    if part is None or part["type"] != "focus" or view_locked(part):
        return None
    plan = win.timeline.canvas.plan if hasattr(win, "timeline") else None  # (the close-up itself at the playhead, not a
    if plan is None or not (0 <= win.frame < len(plan.frames)):           # hold after it: that turns the main view)
        return None
    here = plan.frames[win.frame].get("part")
    if here == part["id"]:
        return part
    held = next((p for p in win.spec["shots"] if p["id"] == here), None)  # 2026-12-17: a Hold that goes on with the
    from .storyboard import held_after                                    # close-up's picture turns the close-up
    return part if held is not None and held["type"] == "hold" and here in held_after(win.spec["shots"], part["id"]) \
        and not held.get("step_camera") else None


def closeup_view(win, part):
    """A close-up's angle as a view {tilt, az, rot}: its own tilt (else the main view's, at least 50 degrees, as the
    movie frames it), its own az (else the main view's) and its free orientation, if any."""
    main = win.spec.get("view") or {}; v = part.get("view") if isinstance(part.get("view"), dict) else {}
    out = {"tilt": float(part.get("tilt", max(float(main.get("tilt", 42)), 50.0))),
           "az": float(v["az"] if v.get("az") is not None else main.get("az", 0.0)), "zoom": 1.0}
    if v.get("rot") is not None:
        out["rot"] = v["rot"]
    return out


def set_closeup_view(part, v):
    """Write a turned angle back into the close-up (tilt in the part, az and the free orientation in its view)."""
    part["tilt"] = round(float(v["tilt"]), 4)
    vw = dict(part.get("view") or {}); vw["az"] = round(float(v["az"]), 4)
    if v.get("rot") is not None:
        vw["rot"] = v["rot"]
    else:
        vw.pop("rot", None)
    part["view"] = vw


CLOSEUP_ZOOM = (0.3, 50.0)  # (the range of a close-up's Zoom box; 2026-12-16: deep zoom)


def zoom_closeup(win, part, factor):
    """The wheel, + / - or Ctrl + right drag in a close-up: its own zoom (it used to be refused)."""
    z = min(CLOSEUP_ZOOM[1], max(CLOSEUP_ZOOM[0], float(part.get("zoom", 1.0)) * float(factor)))
    if abs(z - float(part.get("zoom", 1.0))) < 1e-6:
        return
    part["zoom"] = round(z, 4); win.parts_panel.refresh_line(part["id"])
    win.req = {"frame": win.frame}; win.do_preview(quick=True); win.editor.changed()


def pan_closeup(win, part, delta):
    """A pan (middle or right drag) in a close-up, or in a Hold that goes on with it (2026-12-17): the close-up itself
    moves sideways by delta (voxels); the main view, which the picture used to jump back to, is left alone."""
    vw = dict(part.get("view") or {})
    vw["pan"] = [round(float(a + b), 4) for a, b in zip(vw.get("pan") or [0.0, 0.0, 0.0], delta)]
    part["view"] = vw
    win.req = {"frame": win.frame}; win.do_preview(quick=True); win.editor.changed()


def about(win, v0, v1, P):
    """v1 (turned from v0) moved so that the point P stays where it was in the picture: the turn goes around P. The
    camera keeps its distance (the zoom makes up for the framing of the box changing with the angle), so the
    tomogram does not grow and shrink while it turns."""
    from .storyboard import main_box
    fr = framer(win); q0, q1 = rot_of(fr, v0), rot_of(fr, v1)
    M = orient.matrix(q1) @ orient.matrix(q0).T
    pan0 = np.asarray(v0.get("pan") or [0.0, 0.0, 0.0], float)
    P = np.asarray(P, float); c0 = box_middle(win) + pan0
    pan1 = pan0 + (np.eye(3) - M) @ (P - c0)
    lo, hi = main_box(win.spec_for(), win.st.ds.shape); i = 2 if fr.ortho else 1
    f0, f1 = fr.fit_dir(lo, hi, *orient.axes(q0), 1.07)[i], fr.fit_dir(lo, hi, *orient.axes(q1), 1.07)[i]
    z = float(v0.get("zoom", 1.0)) * f1 / max(1e-9, f0)
    return dict(v1, pan=[float(x) for x in pan1], zoom=min(8.0, max(0.3, z)))


def on_picture(win, P):
    """(fractions of the picture, in front) of a 3D point in the picture on screen, worked out with NumPy from that
    frame's camera: painting must never draw (a question to VTK would draw the picture again after other drawing)."""
    from .camera import project
    ren = win.st.ren; a = getattr(ren, "_shown_args", None) if ren is not None else None
    if a is None or a[0].get("card") or a[0].get("pose") is None:
        return (0.5, 0.5), False
    s, spec, size = a[0], a[1], a[2]
    fx, fy, ok = project(ren._framer(spec, size), s["pose"], P, size[0] / size[1])
    return (fx, fy), ok


# ---- typed angles (Phase 4) ----
def angles_of(fr, v):
    """(X, Y, Z, roll) degrees of a view: the top view turned around the tomogram's X, then Y, then Z (a turntable
    view: its tilt and turn), and how far the picture is turned clockwise from the tomogram's Z pointing up."""
    q = rot_of(fr, v); x, y, z = orient.angles_xyz(fr, q)
    back, up = orient.axes(q); u0 = orient.upright(back, up)
    if float(np.linalg.norm(u0 - up)) < 1e-12 or abs(float(back[2])) > 0.999999:
        roll = 0.0
    else:
        r0 = np.cross(u0, back)
        roll = math.degrees(math.atan2(-float(up @ r0), float(up @ u0)))
    return x, y, z, roll


def with_angles(fr, v, x=None, y=None, z=None, roll=None):
    """v with typed angles (None: kept). X / Y / Z set the whole orientation; Roll then turns the picture to that roll."""
    cx, cy, cz, cr = angles_of(fr, v)
    q = rot_of(fr, v)
    if any(a is not None for a in (x, y, z)):
        q = orient.from_angles_xyz(fr, cx if x is None else x, cy if y is None else y, cz if z is None else z)
    if roll is not None:
        now = angles_of(fr, dict(v, rot=orient.stored(q)))[3]
        q = orient.from_matrix(orient.rotation(orient.axes(q)[0], float(roll) - now) @ orient.matrix(q))
    return free_view(fr, v, q)


def write_view(win, part, v):
    """Store a turned view (pan, zoom, angles; its own turning centre kept) in the main view or a part's own view."""
    target = part["view"] if part else win.spec["view"]
    if any(abs(x) > 1e-9 for x in v.get("pan") or [0, 0, 0]):
        target["pan"] = [float(x) for x in v["pan"]]
    else:
        target.pop("pan", None)
    kw = dict(tilt=v["tilt"], az=v["az"], zoom=v.get("zoom", target.get("zoom", 1.0)), rot=v.get("rot"))
    if part:
        win.set_part_view(part, quick=False, **kw)
    else:
        win.set_view(quick=False, **kw)


def box_edges(win):
    """The 12 edges (pairs of corners, voxels) of the clip box, or of the whole tomogram."""
    from .storyboard import clip_box
    nz, ny, nx = win.st.ds.shape; cb = clip_box(win.spec_for(), win.st.ds.shape)
    lo, hi = (np.array(cb[0], float), np.array(cb[1], float)) if cb else (np.zeros(3), np.array([nx - 1, ny - 1, nz - 1], float))
    c = [np.array([(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]]) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    return [(c[a], c[b]) for a in range(8) for b in range(a + 1, 8) if bin(a ^ b).count("1") == 1]


def paint_box(p, prev, nav):
    """A thin outline of the tomogram (or clip box) while the view turns and half a second after (preview only)."""
    if not nav.win.settings.value("nav/box_turning", True, type=bool) or not getattr(nav, "last_turn", False):
        return
    m = nav.marker()
    if m is None or nav.win.st.ds is None:
        return
    col = QtG.QColor(prev.palette().color(QtG.QPalette.Text)); col.setAlpha(int(150 * min(1.0, m[1])))
    p.setPen(QtG.QPen(col, 1.2)); p.setBrush(QtC.Qt.NoBrush)
    for a, b in box_edges(nav.win):
        (fa, oa), (fb, ob) = on_picture(nav.win, a), on_picture(nav.win, b)
        if oa and ob:
            p.drawLine(prev.to_widget(*fa), prev.to_widget(*fb))


# ---- showing the view itself while it turns (the user's report: the centre drifted with the playhead in a rock) ----
def view_pose(win, v):
    """The pose of a view itself, as the movie's overview draws it at the start of its motion (build_plan's ov)."""
    from .storyboard import main_box
    fr = framer(win); lo, hi = main_box(win.spec_for(), win.st.ds.shape)
    zoom = max(0.05, float(v.get("zoom", 1.0)))
    q = orient.view_rot(v)
    if q is None:
        p = fr.fit(lo, hi, float(v.get("tilt", 42)), float(v.get("az", 0)), 1.07)
    else:
        b, u = orient.axes(q); c, dist, scale = fr.fit_dir(lo, hi, b, u, 1.07)
        t, a = orient.to_tilt_az(fr, q); p = dict(c=c, tilt=t, az=a, dist=dist, scale=scale)
    p["dist"] /= zoom; p["scale"] /= zoom
    pan = v.get("pan")
    if pan is not None and len(pan) == 3:
        p["c"] = p["c"] + np.asarray(pan, float)
    if q is not None:
        p["pos"], p["up"], p["free"] = p["c"] + p["dist"] * b, np.asarray(u, float), True
    return p


def with_depth_range(win, state):
    """state with the range of the depth fade of its own camera (the plan's is the view's before it was turned)."""
    from .frame_passes import _range_of
    from .storyboard import main_box
    if not state.get("dr") or state.get("pose") is None or float(state.get("e", 0) or 0) > 0:
        return state
    return dict(state, dr=_range_of(framer(win), state["pose"], *main_box(win.spec_for(), win.st.ds.shape)))


def as_view(win, state, v):
    """state drawn with the camera of the view v itself, when its own camera differs (a rock, a spin, a flight, a
    steady zoom): a turn then goes around the turning centre on screen, as it does in the view."""
    from .camera import pose_camera
    pose = state.get("pose")
    if pose is None or state.get("card"):
        return state
    fr = framer(win); want = view_pose(win, v)
    a, b = pose_camera(fr, pose), pose_camera(fr, want)
    same = all((x is None and y is None) or np.allclose(x, y, atol=1e-6) for x, y in zip(a, b))
    return state if same else dict(state, pose=want)
