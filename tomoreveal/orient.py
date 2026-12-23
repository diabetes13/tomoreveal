"""Free orientations of the view (PLAN-free-rotation): unit quaternions [w, x, y, z] that turn the camera's own axes
(right, up, back = centre -> camera) into the volume's. A view may hold one as view["rot"]; a view without it is the
turntable view of tilt and az (Framer.axes), exactly as before. NumPy only."""
import math

import numpy as np


def normalise(q):
    q = np.asarray(q, float); n = float(np.linalg.norm(q))
    if q.shape != (4,) or not np.isfinite(n) or n < 1e-9:
        raise ValueError("not a rotation")
    q = q / n
    return q if q[0] >= 0 else -q  # one of the two equal quaternions, so stored views compare equal


def matrix(q):
    """Rotation matrix whose columns are the camera's right, up and back (centre -> camera) in the volume."""
    w, x, y, z = normalise(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def from_matrix(R):
    R = np.asarray(R, float); t = R[0, 0] + R[1, 1] + R[2, 2]
    if t > 0:
        s = 2 * math.sqrt(t + 1); q = [s / 4, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s]
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = 2 * math.sqrt(1 + R[0, 0] - R[1, 1] - R[2, 2]); q = [(R[2, 1] - R[1, 2]) / s, s / 4, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s]
    elif R[1, 1] > R[2, 2]:
        s = 2 * math.sqrt(1 + R[1, 1] - R[0, 0] - R[2, 2]); q = [(R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, s / 4, (R[1, 2] + R[2, 1]) / s]
    else:
        s = 2 * math.sqrt(1 + R[2, 2] - R[0, 0] - R[1, 1]); q = [(R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, s / 4]
    return normalise(q)


def cross3(a, b):
    """np.cross of two 3-vectors, the same numbers without its overhead (a movie's plan needs thousands)."""
    a0, a1, a2 = (float(v) for v in a); b0, b1, b2 = (float(v) for v in b)
    return np.array([a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0])


def from_axes(back, up):
    """The orientation of a camera looking along -back with this up (up is made square to back)."""
    b = np.asarray(back, float); b = b / (np.linalg.norm(b) or 1.0)
    u = np.asarray(up, float); u = u - b * float(u @ b); n = float(np.linalg.norm(u))
    if n < 1e-9:  # up along the view: any square direction will do
        u = np.cross(b, [1.0, 0, 0] if abs(b[0]) < 0.9 else [0, 1.0, 0]); n = float(np.linalg.norm(u))
    u = u / n
    return from_matrix(np.array([cross3(u, b), u, b]).T)


def axes(q):
    """(back = unit direction centre -> camera, unit up) of an orientation."""
    R = matrix(q)
    return R[:, 2].copy(), R[:, 1].copy()


def from_tilt_az(fr, tilt, az):
    """Exactly the turntable view Framer.axes(tilt, az) gives."""
    return from_axes(*fr.axes(float(tilt), float(az)))


def rotation(axis, deg):
    """Rotation matrix of deg degrees around the volume's "x", "y" or "z" axis, or around any vector."""
    from .storyboard import _turn
    return _turn(axis, deg)


def turn(q, axis, deg):
    """The orientation turned by deg degrees around an axis of the volume ("x", "y", "z" or a vector)."""
    return from_matrix(rotation(axis, deg) @ matrix(q))


def screen_axis(q, which):
    """The screen's "right", "up" or "back" (out of the screen) line, in the volume."""
    return matrix(q)[:, ("right", "up", "back").index(which)].copy()


def slerp(a, b, u):
    """Between a and b, a fraction u of the way, the short way round."""
    a, b = normalise(a), normalise(b); d = float(a @ b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        return normalise(a + (b - a) * u)
    th = math.acos(min(1.0, d)); s = math.sin(th)
    return normalise(a * (math.sin((1 - u) * th) / s) + b * (math.sin(u * th) / s))


def angle_between(a, b):
    """Degrees of the smallest turn from a to b."""
    d = abs(float(normalise(a) @ normalise(b)))
    return math.degrees(2 * math.acos(min(1.0, d)))


def to_tilt_az(fr, q):
    """(tilt, az) of the nearest turntable view (the view direction; a roll is lost), for numbers and older readers."""
    from .paths import tilt_az
    back, up = axes(q)
    t, a = tilt_az(back, fr.u, up)
    return float(t), float(((a + 180.0) % 360.0) - 180.0)


def angles_xyz(fr, q):
    """(X, Y, Z) degrees: the view is the top view turned around the volume's X, then Y, then Z axis."""
    R = matrix(q) @ matrix(from_tilt_az(fr, 0.0, 0.0)).T  # = Rz(c) Ry(b) Rx(a)
    b = math.degrees(math.asin(max(-1.0, min(1.0, -R[2, 0]))))
    if abs(R[2, 0]) < 0.999999:
        a = math.degrees(math.atan2(R[2, 1], R[2, 2])); c = math.degrees(math.atan2(R[1, 0], R[0, 0]))
    else:  # Y at ±90°: X and Z turn about the same line; put it all in Z
        a = 0.0; c = math.degrees(math.atan2(-R[0, 1], R[1, 1]))
    return a, b, c


def from_angles_xyz(fr, ax, ay, az):
    R = rotation("z", az) @ rotation("y", ay) @ rotation("x", ax)
    return from_matrix(R @ matrix(from_tilt_az(fr, 0.0, 0.0)))


def view_rot(view):
    """The free orientation of a view (normalised), or None for a turntable view (or an unreadable one)."""
    r = (view or {}).get("rot") if isinstance(view, dict) else None
    if r is None:
        return None
    try:
        return normalise(r)
    except (TypeError, ValueError):
        return None


def stored(q):
    """A quaternion as plain JSON numbers."""
    return [round(float(v), 12) for v in normalise(q)]


def pose_axes(fr, pose):
    """(back, up) of a frame pose: its own camera when it has one, else its tilt and az."""
    if pose.get("pos") is not None:
        b = np.asarray(pose["pos"], float) - np.asarray(pose["c"], float)
        return b / (np.linalg.norm(b) or 1.0), np.asarray(pose["up"], float)
    d, u = fr.axes(pose["tilt"], pose["az"])
    return np.asarray(d, float), np.asarray(u, float)


def upright(back, up, z=(0.0, 0.0, 1.0)):
    """The up nearest to the volume's Z that is square to back (the roll taken out); up itself looking along Z."""
    b = np.asarray(back, float); zz = np.asarray(z, float) - b * float(np.dot(z, b)); n = float(np.linalg.norm(zz))
    return zz / n if n > 1e-6 else np.asarray(up, float)


def up_from(back, old_back, old_up):
    """The up of a view from direction back, chosen on a view cube: the tomogram's Z up; from the top or the bottom the
    turn the picture had is kept, and coming from the side it tips over (what was in front ends at the lower edge)."""
    b = np.asarray(back, float); b = b / (np.linalg.norm(b) or 1.0)
    if abs(b[2]) <= 0.99:
        return upright(b, [0.0, 0.0, 1.0])
    for u in (np.asarray(old_up, float), -np.asarray(old_back, float) * np.sign(b[2])):
        w = u - b * float(u @ b); n = float(np.linalg.norm(w))
        if n > 1e-3:
            return w / n
    return axes(from_axes(b, [0.0, 1.0, 0.0]))[1]


def view_axes(fr, view, tilt=42.0, az=0.0):
    """(back, up) of a view: its free orientation, else its tilt and az (with these defaults)."""
    q = view_rot(view)
    if q is not None:
        return axes(q)
    v = view or {}
    d, u = fr.axes(float(v.get("tilt", tilt)), float(v.get("az", az)))
    return np.asarray(d, float), np.asarray(u, float)


def free_keys(view):
    """The free-rotation keys of a view to copy with its tilt, az and zoom: its orientation and its turning centre."""
    v = view if isinstance(view, dict) else {}
    out = {}
    if view_rot(v) is not None:
        out["rot"] = stored(view_rot(v))
    p = v.get("pivot")
    if isinstance(p, (list, tuple)) and len(p) == 3:
        out["pivot"] = [float(x) for x in p]
    return out
