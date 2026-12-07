"""Editing the points of a camera path (PLAN-3.7 Phase 9.3), without Qt: where a click on the path line inserts a
point, where a dragged point goes (facing the camera, along X / Y / Z, in depth), and the whole-path buttons
(reverse, even out speeds, smooth, height). The window (`gui_points.py`) calls these and records one Undo step.

A waypoint is either a stored view ({"pos", "focal"}: the camera and where it looks) or a clicked point ({"point"}:
the camera passes it at the path's distance, looking at it). `seconds` on point i is the time from i to i + 1,
`speed` (slow / normal / fast) its speed when no time is given, `stop_gently` / `pause` a stop at i."""
import copy

import numpy as np

SAMPLES = 40  # paths.catmull_rom's samples per segment (the line drawn in the preview)


def where(w):
    """The point's place shown in the table: the camera of a stored view, else the clicked point."""
    q = w.get("pos") if w.get("pos") is not None else w.get("point")
    return None if q is None else [float(v) for v in q]


def set_where(w, xyz):
    """Typed x, y, z: a stored view's camera moves (it keeps looking where it looked), or the clicked point moves."""
    key = "pos" if w.get("pos") is not None else "point"
    w[key] = [float(v) for v in xyz]


def look_of(w):
    q = w.get("focal") or w.get("point") or w.get("pos")
    return None if q is None else np.asarray(q, float)


def segment_of_sample(j, n_points, samples=SAMPLES):
    """The segment (from point i to i + 1) a sample of the drawn line belongs to."""
    return int(min(max(0, n_points - 2), max(0, j) // samples))


def nearest_on_line(click, pts2d, size, limit_px=10.0):
    """(index of the nearest sample, its distance in pixels) of a click (fractions) to the drawn line (fractions),
    or None when farther than limit_px."""
    if not pts2d:
        return None
    W, H = size
    P = np.array([[x * W, y * H] for x, y in pts2d], float); c = np.array([click[0] * W, click[1] * H])
    d = np.linalg.norm(P - c, axis=1); j = int(np.argmin(d))
    return (j, float(d[j])) if d[j] <= limit_px else None


def inserted(wps, seg, frac, cam3d, zoom=1.0):
    """A new point between seg and seg + 1 at fraction frac along that segment; cam3d = the camera there as drawn
    (zoomed). Stored views give a stored view (looking between the two looks), clicked points a clicked point."""
    a, b = wps[seg], wps[seg + 1]
    F = (1 - frac) * look_of(a) + frac * look_of(b)
    if a.get("pos") is not None and b.get("pos") is not None:
        C = np.asarray(cam3d, float); P = F + (C - F) * max(1e-3, float(zoom))  # (the raw camera before the zoom)
        return dict(pos=[float(v) for v in P], focal=[float(v) for v in F], pause=0.0)
    return dict(point=[float(v) for v in F], pause=0.0)


def insert_index(wps, seg):
    return seg + 1


# ---- dragging ----
def on_plane(o, d, through, normal):
    """Where the line of sight (o, d) meets the plane through `through` with this normal, or None."""
    den = float(np.dot(d, normal))
    if abs(den) < 1e-9:
        return None
    t = float(np.dot(np.asarray(through, float) - o, normal)) / den
    return np.asarray(o, float) + np.asarray(d, float) * t


def on_axis(o, d, through, axis):
    """The point of the line through `through` along `axis` nearest to the line of sight (o, d), or None when the
    two are parallel."""
    a = np.asarray(axis, float); a = a / (np.linalg.norm(a) or 1.0); d = np.asarray(d, float)
    w0 = np.asarray(through, float) - np.asarray(o, float)
    b = float(a @ d); den = 1.0 - b * b
    if den < 1e-6:
        return None
    s = (b * float(d @ w0) - float(a @ w0)) / den
    return np.asarray(through, float) + a * s


AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}


def drag_target(o, d, through, cam_dir, held=None):
    """Where the mouse's line of sight puts a dragged point: on the plane facing the camera (no jump in depth), or
    along the tomogram's X, Y or Z while that key is held."""
    if held in AXES:
        return on_axis(o, d, through, AXES[held])
    return on_plane(o, d, through, cam_dir)


def moved(w, delta, look=False):
    """The point moved by delta: its camera (a clicked point becomes a stored view), or where it looks."""
    delta = np.asarray(delta, float)
    if look:
        if w.get("pos") is None:
            w["point"] = [float(v) for v in np.asarray(w["point"], float) + delta]
        else:
            w["focal"] = [float(v) for v in look_of(w) + delta]
        return w
    F = look_of(w)
    P = np.asarray(w["pos"], float) if w.get("pos") is not None else None
    if P is None:  # a clicked point: the point itself moves (the camera follows it)
        w["point"] = [float(v) for v in F + delta]
    else:
        w["pos"] = [float(v) for v in P + delta]
    return w


# ---- the whole path ----
def reversed_points(wps):
    """The points the other way round; each segment keeps its own time and speed."""
    w = copy.deepcopy(list(wps))[::-1]; K = len(w)
    seg = [(wps[i].get("seconds"), wps[i].get("speed")) for i in range(K - 1)][::-1]  # (segment i of the reversed path)
    for i, q in enumerate(w):
        q.pop("seconds", None); q.pop("speed", None)
        if i < K - 1:
            s, sp = seg[i]
            if s is not None:
                q["seconds"] = s
            if sp is not None:
                q["speed"] = sp
    return w


def even_speeds(wps):
    """Every segment at the same speed (by its length): typed times and slow / fast taken out."""
    w = copy.deepcopy(list(wps))
    for q in w:
        q.pop("seconds", None); q.pop("speed", None)
    return w


def smoothed(wps, strength=0.5, keep=()):
    """Each inner point moved towards the middle of its neighbours by strength (0..1); the first, the last and the
    points in `keep` stay. Cameras and looks are smoothed alike."""
    w = copy.deepcopy(list(wps)); K = len(w); s = float(min(1.0, max(0.0, strength)))
    if K < 3 or s <= 0:
        return w
    cams = [np.asarray(where(q), float) for q in wps]; looks = [look_of(q) for q in wps]
    for i in range(1, K - 1):
        if i in keep:
            continue
        c = cams[i] + s * ((cams[i - 1] + cams[i + 1]) / 2 - cams[i])
        set_where(w[i], c)
        if w[i].get("pos") is not None:
            f = looks[i] + s * ((looks[i - 1] + looks[i + 1]) / 2 - looks[i])
            w[i]["focal"] = [float(v) for v in f]
    return w


def with_height(wps, idx, z):
    """The points in idx lifted or lowered to height z (slices): their camera, or the clicked point."""
    w = copy.deepcopy(list(wps))
    for i in idx:
        if 0 <= i < len(w):
            q = where(w[i])
            if q is not None:
                q[2] = float(z); set_where(w[i], q)
    return w


def from_view(pos, focal):
    """A stored view from the camera of the preview."""
    return dict(pos=[float(v) for v in pos], focal=[float(v) for v in focal], pause=0.0)


def deleted(wps, idx):
    keep = set(int(i) for i in idx)
    return [copy.deepcopy(q) for i, q in enumerate(wps) if i not in keep]
