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


def ctrl_held():
    return bool(QtW.QApplication.keyboardModifiers() & QtC.Qt.ControlModifier)
