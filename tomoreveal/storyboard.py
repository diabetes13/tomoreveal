"""Camera framing, the clip box, and turning the movie settings into per-frame states."""
import json
import math

import numpy as np

from .animations import closeup_animation, fx_settings, steady_framing
from .frame_passes import (  # noqa: F401 (used from here)
    LOOK_BLEND, OUTLINE_ONLY, OVERVIEW, PART_LOOK, caption_fades, depth_ranges, dress_taken_back, part_look, part_looks,
    keep_side_slice, part_opacity, ramp_apart)
from .chain_moves import chain_frames
from .morph import morph_frames
from . import moves, orient
from .common import UserError
from .parts import removed_keys, structure_order  # noqa: F401 (5.1 / 5.3, used from here)
from .parts import (  # most of them are used from here by other modules and tests
    CLOSEUP_TRANSITION, OTHER_TRANSITION, VIEW_TRANSITION, as_legacy, bin_spec, class_spec, closeup_caption,
    closeup_others, default_opacity, default_parts, default_spec, each_of, flip_spec, focus_box, focus_shot,
    hidden_in, image_block, make_target, _mark_label, merge_settings, migrate_spec, new_id, new_part, others_choice,
    others_of, part_name, part_region, set_others_choice, shot_tomogram, slice_axis, slice_crop, slice_region, target_items, text_block, tomogram_setting)
from .parts import plane_range, slice_angle  # (after PLAN-3.7: slides along any angle)
from .parts import carried_frames  # (split parts)
from .parts import span_u, step_camera, step_of  # noqa: F401 (2026-12-17 Steps)
from .paths import PathPending, path_poses
from .transitions import ease_curve, lerp_camera, same_camera_pose, smooth01, transition_of, with_end_ease


def clip_box(spec, shape):
    """Kept region of the tomogram as ((x0, y0, z0), (x1, y1, z1)) inclusive, or None when nothing is clipped."""
    c = spec.get("clip")
    if not c:
        return None
    nz, ny, nx = shape; lo, hi = [], []
    for ax, n in (("x", nx), ("y", ny), ("z", nz)):
        a, b = c.get(ax) or (0, n - 1)
        a = min(max(0, int(a)), n - 1); b = min(max(a, int(b)), n - 1)
        lo.append(a); hi.append(b)
    if lo == [0, 0, 0] and hi == [nx - 1, ny - 1, nz - 1]:
        return None
    return tuple(lo), tuple(hi)


class Framer:
    """Right-handed view from +z; the long in-plane axis runs along the long side of the frame."""
    def __init__(self, shape, aspect, fov=30.0, ortho=False):
        nz, ny, nx = shape
        if (ny > nx) == (aspect >= 1):
            self.u = np.array([-1., 0, 0])
        else:
            self.u = np.array([0., 1, 0])
        self.z = np.array([0., 0, 1]); self.aspect = aspect; self.fov = fov; self.ortho = ortho

    def axes(self, tilt, az):
        t, a = math.radians(tilt), math.radians(az)
        p = math.cos(t) * self.z - math.sin(t) * self.u      # centre -> camera
        up = math.cos(t) * self.u + math.sin(t) * self.z
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        return R @ p, R @ up

    def fit(self, lo, hi, tilt, az, margin=1.07, centre=None):
        """Pose that just frames the box lo..hi (around `centre` when given, 3.6; else around the box's middle)."""
        p, up = self.axes(tilt, az)
        c, dist, scale = self.fit_dir(lo, hi, p, up, margin, centre)
        return dict(c=c, tilt=float(tilt), az=float(az), dist=dist, scale=scale)

    def fit_dir(self, lo, hi, p, up, margin=1.07, centre=None):
        """(centre, distance, scale) that just frame the box lo..hi seen along p (centre -> camera) with this up.
        centre (3.6): the rotation centre to look at; the corners are measured from it, so the box still fits."""
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        hi = np.maximum(hi, lo + 1.0)  # at least one voxel wide: a zero-size box has no distance
        c = (lo + hi) / 2 if centre is None else np.asarray(centre, float)
        corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - c
        th = math.tan(math.radians(self.fov) / 2)
        u0, u1, u2 = (float(v) for v in up); p0, p1, p2 = (float(v) for v in p)
        right = np.array([u1 * p2 - u2 * p1, u2 * p0 - u0 * p2, u0 * p1 - u1 * p0])  # np.cross, without its overhead
        xc, yc, zc = np.abs(corners @ right), np.abs(corners @ up), corners @ p
        dist = float(np.max(zc + np.maximum(yc / th, xc / (th * self.aspect)))) * margin
        scale = float(np.max(np.maximum(yc, xc / self.aspect))) * margin
        return c, dist, scale


def _turn(axis, deg):
    """Rotation matrix of deg degrees around the x, y or z axis of the volume, or around any vector (3.6, Rodrigues)."""
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    if isinstance(axis, str):
        return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
                "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]
    k = np.asarray(axis, float); k = k / (np.linalg.norm(k) or 1.0)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + s * K + (1 - c) * (K @ K)


def axis_turner(fr, p0, axis, angles, lo, hi, centre=None):
    """angle -> the camera pose turned around the volume's x or y axis (through the rotation centre of p0) by it. The
    distance is the one that frames lo..hi at every one of `angles`, so nothing leaves the picture on the way round."""
    from .paths import _pose
    from .orient import pose_axes
    d0, up0 = pose_axes(fr, p0); c = np.asarray(p0["c"], float)  # (a free view's own camera: free rotation)
    if isinstance(axis, str) and axis == "screen":  # the screen's vertical through the centre: turns "around itself" (3.6)
        axis = np.asarray(up0, float)
    zoom = p0["dist"] / max(1e-9, fr.fit_dir(lo, hi, d0, up0, 1.07, centre)[1])  # the view's own zoom (and pan)
    samples = np.linspace(min(angles), max(angles), 25) if len(angles) else [0.0]
    D = max(fr.fit_dir(lo, hi, _turn(axis, a) @ d0, _turn(axis, a) @ up0, 1.07, centre)[1] for a in samples) * zoom

    def at(a):
        R = _turn(axis, a); pos = c + D * (R @ d0)
        q = _pose(fr, pos, c, R @ up0, az_from_up=True)  # a top view keeps its turn (3.6, user's Y-spin report)
        if fr.ortho:
            q["scale"] = p0["scale"] * D / p0["dist"]
        return q
    return at


def view_pan(view):
    """Offset (x, y, z voxels) of the rotation centre of a view from the middle of what it frames, or None."""
    pan = (view or {}).get("pan")
    if pan is None:
        return None
    pan = np.asarray(pan, float)
    return None if pan.shape != (3,) or not np.any(pan) else pan


def main_box(spec, shape):
    """(lo, hi) in voxels (x, y, z) of what the main view frames: the whole volume, or the clip box (unless not fitted)."""
    nz, ny, nx = shape
    lo, hi = np.zeros(3), np.array([nx - 1, ny - 1, nz - 1], float)
    cb = clip_box(spec, shape)
    if cb and (spec.get("clip") or {}).get("fit", True):
        lo, hi = np.array(cb[0], float), np.array(cb[1], float)
    return lo, hi


def view_framing(spec, shape, lo, hi, tilt, az, rot=None):
    """(zoom, pan) of a view at (tilt, az), or with the free orientation rot, that frames the box lo..hi, as the main
    view frames its box at zoom 1."""
    out = spec.get("output", {}); w, h = out.get("size", [1920, 1080]); style = spec.get("style", {})
    fr = Framer(shape, w / h, float(style.get("fov", 30)), bool(style.get("ortho", False)))
    mlo, mhi = main_box(spec, shape)
    if rot is not None:
        from .orient import axes
        b, u = axes(rot)
        (bc, bd, bs), (wc, wd, ws) = fr.fit_dir(mlo, mhi, b, u, 1.07), fr.fit_dir(lo, hi, b, u, 1.07)
        base, want = dict(c=bc, dist=bd, scale=bs), dict(c=wc, dist=wd, scale=ws)
    else:
        base, want = fr.fit(mlo, mhi, tilt, az, 1.07), fr.fit(lo, hi, tilt, az, 1.07)
    z = base["scale"] / want["scale"] if fr.ortho else base["dist"] / want["dist"]
    return float(z), [float(v) for v in want["c"] - base["c"]]


HIDE_FADE = 0.5  # seconds a structure hidden in a part (3.6) takes to fade out and back in


SWAP_AT = (0.35, 0.8)  # 2026-12-13: where in a close-up the segmentation turns into the model (shares of its main phase)
# 2026-12-15 (model close-up plan step 6): how it turns into the model. "crossfade" (also a swap without a style): the
# segmentation fades out while the model fades in; "sharpen": the segmentation fades into the model blurred to the
# tomogram's detail, which then sharpens into the model (frames "swq" = {model key: 0..1 sharp}); "ghost": the
# segmentation stays, see-through (GHOST_HIDE of the way to hidden), around the model.
SWAP_STYLES = ("crossfade", "sharpen", "ghost")
LONGEST = 3600.0  # seconds of one part at most (a damaged file asked for a million: all memory was gone)
GHOST_HIDE = 0.7


ZOOM_OTHERS = 0.12  # 2026-12-23 (the user): in a zoom into a model the other structures fade to this, not only what turns into it
ZOOM_FIRST_AT = (0.55, 0.9)  # 2026-12-16 "zoom first, then it fades in": the swap after the push-in, which ends at
ZOOM_FIRST_PUSH = 0.5       # this share of the main phase (part["push"]["until"])


def zoom_order(part):
    """"first" when a zoom-in to a model flies in before the model fades in, else "together"."""
    w = (part or {}).get("swap")
    return "first" if isinstance(w, dict) and w.get("order") == "first" else "together"


def with_zoom_order(part, order):
    """(swap, push) of a zoom-in to a model for this order: "first" = the camera zooms in, then the segmentation turns
    into the model; "together" = both at once (SWAP_AT, the push over the whole part)."""
    w = dict(part.get("swap") or {}); push = dict(part.get("push") or {})
    if order == "first":
        w["order"] = "first"; w["at"] = list(ZOOM_FIRST_AT); push["until"] = ZOOM_FIRST_PUSH
    else:
        w.pop("order", None); w["at"] = list(SWAP_AT); push.pop("until", None)
    return w, push


def swap_of(part):
    """{out: [structure keys], in: [model keys], at: (a, b)} of a part that turns a segmentation into a model, or None."""
    w = (part or {}).get("swap")
    if not isinstance(w, dict):
        return None
    out = [k for k in w.get("out") or [] if isinstance(k, str)]; inn = [k for k in w.get("in") or [] if isinstance(k, str)]
    if not inn:
        return None
    try:
        a, b = (float(x) for x in (w.get("at") or SWAP_AT))
    except (TypeError, ValueError):
        a, b = SWAP_AT
    a = min(1.0, max(0.0, a)); b = min(1.0, max(a, b))
    style = w.get("style") if w.get("style") in SWAP_STYLES else "crossfade"
    return {"out": out, "in": inn, "at": (a, b), "style": style}


def same_camera(fr, a, b, tol=1e-3):
    """Whether two poses put the camera in the same place, looking the same way (whatever form they are written in)."""
    from .camera import pose_camera
    pa, fa, ua, va, sa = pose_camera(fr, a); pb, fb, ub, vb, sb_ = pose_camera(fr, b)
    size = max(1.0, float(np.linalg.norm(pa - fa)))
    return (float(np.linalg.norm(pa - pb)) < tol * size and float(np.linalg.norm(fa - fb)) < tol * size
            and float(np.linalg.norm(ua / (np.linalg.norm(ua) or 1) - ub / (np.linalg.norm(ub) or 1))) < tol
            and abs(va - vb) < 1e-6 and abs(float(a["scale"]) - float(b["scale"])) < tol * max(1.0, float(a["scale"])))


def closeup_pan(part):
    """A close-up moved sideways with the mouse (2026-12-17): its view's pan [x, y, z] in voxels, or None."""
    v = part.get("view") if isinstance(part.get("view"), dict) else {}
    p = v.get("pan")
    try:
        p = np.asarray(p, float) if p is not None else None
    except (TypeError, ValueError):
        return None
    return p if p is not None and p.shape == (3,) and np.all(np.isfinite(p)) and np.any(np.abs(p) > 1e-9) else None


def held_after(shots, pid):
    """The Hold parts right after the part `pid` (without a view of their own): they go on showing its last picture."""
    out = []
    for p in shots[[s["id"] for s in shots].index(pid) + 1:] if any(s["id"] == pid for s in shots) else []:
        if p.get("type") != "hold" or (p.get("view") and not p.get("step_camera")):
            break
        out.append(p)
    return out


def part_visibility(spec, frames, fps):
    """3.6: frames get "vis" = {structure key: 0..1 hidden} when some part other than a close-up hides structures.
    Each structure fades over HIDE_FADE s around the change (half before, half after); card frames keep the value
    before them. Plans without such parts are unchanged (no "vis" key)."""
    shots = [p for p in spec.get("shots", []) if p.get("on", True)]
    swaps = {p["id"]: swap_of(p) for p in shots if swap_of(p)}  # 2026-12-13: the segmentation turns into a model
    if not any(hidden_in(p) for p in shots if p.get("type") != "focus") and not swaps:
        return
    own = {p["id"]: hidden_in(p) for p in shots}
    keys = sorted(set().union(*own.values(), *[set(w["out"]) | set(w["in"]) for w in swaps.values()]))
    target = np.zeros((len(frames), len(keys)))
    prev = None
    for i, f in enumerate(frames):
        if f.get("card") and prev is not None:
            target[i] = prev
        else:
            h = own.get(f.get("part"), set())
            target[i] = [1.0 if k in h else 0.0 for k in keys]
        prev = target[i]
    for p in shots:  # PLAN-3.7 10.3 "Peel away": its structures fade out over the part's whole main phase
        if not (p.get("peel") and own.get(p["id"])):
            continue
        idx = [i for i, f in enumerate(frames) if f.get("part") == p["id"]]
        m = [i for i in idx if frames[i].get("phase") == "main"]
        if not m:
            continue
        a, b = m[0], m[-1]; base = target[idx[0] - 1].copy() if idx[0] > 0 else np.zeros(len(keys))
        cols = [j for j, k in enumerate(keys) if k in own[p["id"]]]
        L = len(m); q0, q1 = span_u(p, 0, L), span_u(p, L - 1, L)
        for i in idx:
            q = q0 if i < a else q1 if i >= b else span_u(p, m.index(i), L)
            target[i, cols] = np.maximum(base[cols], q)
    sharp = {}  # frame index -> {model key: 0..1 sharp} (2026-12-15 "sharpen")
    for p in shots:  # 2026-12-13 "Zoom in to a model": between at[0] and at[1] of the main phase the structures in
        w = swaps.get(p["id"])  # "out" fade out and the models in "in" fade in (hidden before, shown after)
        if w is None:
            continue
        idx = [i for i, f in enumerate(frames) if f.get("part") == p["id"]]
        m = [i for i in idx if frames[i].get("phase") == "main"]
        if not m:
            continue
        L = len(m); a0, a1 = w["at"]; mid = (a0 + a1) / 2.0 if w["style"] == "sharpen" else a1
        outs = [keys.index(k) for k in w["out"]]; ins = [keys.index(k) for k in w["in"]]
        most = GHOST_HIDE if w["style"] == "ghost" else 1.0
        for i in idx:
            u = span_u(p, 0, L) if i < m[0] else span_u(p, L - 1, L) if i > m[-1] else span_u(p, m.index(i), L)
            q = min(1.0, max(0.0, (u - a0) / max(1e-6, mid - a0)))  # (sharpen: the blurred model comes in the first half)
            target[i, outs] = np.maximum(target[i, outs], q * most)
            for j, k in zip(ins, w["in"]):
                target[i, j] = 1.0 if k in own[p["id"]] else 1.0 - q  # (hidden by the part itself: stays hidden)
            if w["style"] == "sharpen":
                r = min(1.0, max(0.0, (u - mid) / max(1e-6, a1 - mid)))  # ... and sharpens in the second half
                if r < 1.0:
                    sharp.setdefault(i, {}).update({k: round(float(r * r * (3 - 2 * r)), 4) for k in w["in"]})
        for h in held_after(shots, p["id"]):  # (2026-12-17: a Hold after the zoom-in keeps the model, not the segmentation)
            for i, f in enumerate(frames):
                if f.get("part") == h["id"]:
                    target[i, outs] = np.maximum(target[i, outs], most)
                    for j, k in zip(ins, w["in"]):
                        target[i, j] = 1.0 if k in own[h["id"]] else 0.0
    target = ramp_apart(target, max(1, int(round(HIDE_FADE * fps))), frames)  # a linear ramp of n frames centred on each change
    for i, f in enumerate(frames):
        v = {k: round(float(q * q * (3 - 2 * q)), 4) for k, q in zip(keys, target[i]) if q > 1e-6}
        if v:
            f["vis"] = v
        if i in sharp:
            f["swq"] = sharp[i]


FLIGHT_PER_DEGREE = 0.7 / 90  # 3.6 auto_flight: seconds added per degree the camera turns (90° -> about 1.2 s)
FLIGHT_MAX = 2.0


def auto_flight_seconds(a, b):
    """Seconds of the automatic flight between two poses (3.6): longer when the camera turns more."""
    d_az = abs(((b["az"] - a["az"] + 180.0) % 360.0) - 180.0); d_t = abs(b["tilt"] - a["tilt"])
    return min(FLIGHT_MAX, OTHER_TRANSITION + FLIGHT_PER_DEGREE * math.hypot(d_az, d_t))


CALM_DEG_PER_S = 40.0  # 3.6 path flights: with the gentle ease (peak 1.5 x the mean) this keeps a turn under 2° per frame
CALM_MAX = 4.0


def calm_flight_seconds(fr, a, b, diag):
    """Seconds of the automatic flight into or out of a camera path (3.6, R9): long enough that the view turns less
    than 2° per frame at 30 fps and the camera does not dash across the volume (at most CALM_MAX)."""
    from .camera import pose_camera
    pa, fa, _, _, _ = pose_camera(fr, a); pb, fb, _, _, _ = pose_camera(fr, b)
    da, db = fa - pa, fb - pb
    cosang = float(da @ db) / max(1e-9, float(np.linalg.norm(da) * np.linalg.norm(db)))
    deg = math.degrees(math.acos(min(1.0, max(-1.0, cosang))))
    move = float(np.linalg.norm(pb - pa)) / max(1e-6, diag)
    return min(CALM_MAX, OTHER_TRANSITION + max(deg / CALM_DEG_PER_S, 1.5 * move))


def with_start_ease(fn, part):
    """A part's own motion starting gently (3.6 "ease_start"): speed 0 at its first frame; unchanged without it."""
    how = (part or {}).get("ease_start", "sudden")
    if how not in ("gentle", "very_gentle"):
        return fn
    return lambda u, fn=fn, how=how: fn(ease_curve(u, how, "sudden"))



def _pause_frames(fps, seconds):
    """Frames of a pause; halves round down (0.25 s at 30 fps is 7 frames, as in 3.1)."""
    s = float(seconds or 0)
    return 0 if s <= 0 else max(1, math.ceil(fps * s - 0.5))


class Plan:
    """The movie as frames: frames (one state each), segments (which frames belong to which part), marks, fps,
    problems ({part id: plain-language reason it is skipped})."""
    def __init__(self, frames, segments, marks, fps, problems):
        self.frames, self.segments, self.marks, self.fps, self.problems = frames, segments, marks, fps, problems

    def __len__(self):
        return len(self.frames)


def with_morph_target(part):
    """A close-up whose morph starts from one of its objects frames and shows the model it turns into as well (the
    shape flows from one place to the other, and once there it is the object in focus), no closer than both fit.
    Returns the part itself when nothing changes, else a shallow copy."""
    from .morph import morph_of
    w = morph_of(part) if part.get("type") == "focus" else None
    items = target_items(part.get("target") or {}) if w else []
    if not w or w["from"] not in [k for k, _ in items] or w["to"] in [k for k, _ in items]:
        return part
    out = dict(part, target=make_target(items + [(w["to"], None)]))
    z = part.get("zoom")
    if isinstance(z, (int, float)) and not isinstance(z, bool) and z > 1.0:
        out["zoom"] = 1.0  # (the zoom was chosen for the first model alone: closer would cut both out of the picture)
    return out


def build_plan(spec, ds):
    """Settings -> Plan. Parts may come in any order; each starts where the previous one ended, and a transition is
    inserted when the camera, the slice or the close-up emphasis must change first."""
    migrate_spec(spec)
    from .groups import speeds_of, with_speeds
    from .section import section_frames, section_of
    speeds = speeds_of(spec)
    spec = with_speeds(spec)  # 2026-12-18: groups of parts played faster or slower (a scaled copy; spec itself unchanged)
    from .object_numbers import only_there, why_not_there
    spec = only_there(spec, ds)
    out = spec.get("output", {}); fps = int(out.get("fps", 30)); w, h = out.get("size", [1920, 1080])
    style, v = spec.get("style", {}), spec.get("view", {})
    shape = ds.shape; nz, ny, nx = shape
    has_tomo, has_seg = ds.tomo is not None, ds.has_seg()
    base = default_opacity(spec, has_tomo)  # tomogram slice opacity when no part asks for another
    zr = spec.get("z_range") or [0, nz - 1]
    z0, z1 = max(0, int(zr[0])), min(nz - 1, int(zr[1]))
    if z1 < z0:
        z0, z1 = 0, nz - 1
    fr = Framer(shape, w / h, float(style.get("fov", 30)), bool(style.get("ortho", False)))
    lo, hi = np.zeros(3), np.array([nx - 1, ny - 1, nz - 1], float)
    cb = clip_box(spec, shape)
    if cb:  # slide only through the kept slices and, unless switched off, frame the kept region
        z0, z1 = max(z0, cb[0][2]), min(z1, cb[1][2])
        if z1 < z0:
            z0, z1 = cb[0][2], cb[1][2]
        if spec["clip"].get("fit", True):
            lo, hi = np.array(cb[0], float), np.array(cb[1], float)
    tilt, az, zoom = float(v.get("tilt", 42)), float(v.get("az", 0)), max(0.05, float(v.get("zoom", 1)))

    def zoomed(p, z, deep=False, box=None):
        p = dict(p); zz = min(float(z), DOLLY_MAX) if deep and not fr.ortho else float(z)
        if deep and not fr.ortho and box is not None and zz > 1.0:  # (2026-12-16 stress test: never into the box)
            b = np.asarray(p["wdir"], float) if p.get("wdir") is not None else np.asarray(fr.axes(p["tilt"], p["az"])[0], float)
            lo, hi = np.asarray(box[0], float), np.asarray(box[1], float)
            front = float(((lo + hi) / 2 - np.asarray(p["c"], float)) @ b + 0.5 * np.abs(b) @ (hi - lo))
            zz = max(1.0, min(zz, p["dist"] / (1.15 * max(front, 0.0) + 2.0)))
        p["dist"] /= zz; p["scale"] /= z
        if zz < z:  # 2026-12-16 (deep zoom, up to 50x): past DOLLY_MAX the camera stops coming closer (it would go
            t = math.tan(math.radians(fr.fov) / 2) * zz / float(z)  # into the model) and its view narrows instead
            p["fov"] = 2.0 * math.degrees(math.atan(t))
        return p

    shown_c = (np.array(cb[0], float) + np.array(cb[1], float)) / 2 if cb else None  # middle of the kept part

    main_rot = orient.view_rot(v)

    def free_axes(view, d=0.0, keep_upright=False):
        """(back, up) of a view with a free orientation (free rotation), turned d degrees around the volume's Z
        (keep_upright: with the roll taken out first), or None for a turntable view of tilt and az."""
        q = orient.view_rot(view) if view else None
        if q is None and (not view or ("tilt" not in view and "az" not in view)):
            q = main_rot  # a view without its own angles takes the main view's
        if q is None:
            return None
        b, u = orient.axes(q)
        if keep_upright:
            u = orient.upright(b, u)
        if d:
            R = _turn("z", d); b, u = R @ b, R @ u
        return b, u

    def ov(d=0.0, view=None, centre=None, steady=None, keep_upright=False, box=None):
        """Overview pose. centre (3.6): rotation centre instead of the framing box's middle; steady: (dist, scale)
        kept at every angle of a turn instead of refitting each frame. A view with a free orientation gives a camera
        of its own (pos, up), its tilt and az the nearest turntable view."""
        t, a, zm = (tilt, az, zoom) if not view else (float(view.get("tilt", tilt)), float(view.get("az", az)),
                                                       max(0.05, float(view.get("zoom", zoom))))
        free = free_axes(view, d, keep_upright)
        blo, bhi = box if box is not None else (lo, hi)  # (10.5: a region of the slice instead of the whole volume)
        if free is None:
            p = fr.fit(blo, bhi, t, a + d, 1.07, centre)
        else:
            c, dist, scale = fr.fit_dir(blo, bhi, free[0], free[1], 1.07, centre)
            ft, fa = orient.to_tilt_az(fr, orient.from_axes(*free))
            p = dict(c=c, tilt=ft, az=fa, dist=dist, scale=scale)
        if steady is not None:
            p["dist"], p["scale"] = steady
        p = zoomed(p, zm)
        pan = view_pan(view if view else v)  # the rotation centre moved in the preview (3.5)
        if pan is not None:
            p["c"] = p["c"] + pan
        if free is not None:
            p["pos"], p["up"], p["free"] = p["c"] + p["dist"] * free[0], np.asarray(free[1], float), True
        return p

    def target_of(part):
        if not has_tomo:
            return 0.0
        t = shot_tomogram(part)
        return {"default": base, "shown": 1.0, "hidden": 0.0}.get(t["mode"], float(min(1.0, max(0.0, t["opacity"]))))

    def slice_no(x, cur):
        if x == "first":
            return z0
        if x == "last":
            return z1
        if x == "current" or x is None:
            return cur
        return int(min(nz - 1, max(0, int(x))))

    frames, marks, segments, problems = [], [], [], {}
    st = dict(k=z0, reveal=False, cut=None, slice=base, e=0.0, target=None, others="grey", caption="", card=None)
    pose = [ov()]
    ramp = {}  # the tomogram fade at the start of the current part
    cur = dict(id=None, index=-1, type=None); shown = {}  # shown: the last part that drew frames
    tbase, ended = {}, []  # the first pause or main frame of each part (for "tp"); set once the flight back has begun
    rown = [None]  # whose depth range the frames show now (a part id, or OVERVIEW); see "rng" in emit and depth_ranges
    split = dict(span=None, cont=False, on=False, piece=False)  # PLAN-3.7 Phase 7: the stretch of its original a split part plays (see docs/dev/split.md)
    begun = {}  # per original part: where it began (the slice, a slide's range), for its later pieces

    def owner():
        """Whose depth range a part shows: a piece of a split part shows its original's."""
        return cur.get("owner") or cur["id"]

    def cut_short():
        """The part ends before its motion does: a piece of a split part. What comes next goes on from its last picture (its
        next piece, or, when that was deleted, any other part: it used to jump back to where the motion began, 2026-12-24)."""
        sp = split["span"]
        return sp is not None and int(sp.get("to", 0)) < int(sp.get("of", 1)) - 1

    def start_fade(part, fade=None):
        if split["on"] and split["same_tomo"]:  # the next piece of a split part: the fade begun before carries on
            return
        t = shot_tomogram(part); f = t["fade"] if fade is None else fade
        if fade is None and t.get("whole"):  # fade gently over the whole part (for example while the segmentation is revealed)
            own = carried_frames(shots, cur["index"], split["own"], fps) if split["piece"] else None
            secs = (own / fps) if own is not None else float(part.get("seconds", 5))
            f = secs + float(part.get("pause_before") or 0)
        ramp.clear(); ramp.update(made=0, s0=st["slice"], s1=target_of(part), n=max(1, round(fps * max(0.0, float(f)))))

    last = {}   # pending dissolve / fade, waiting for the next part's first frames

    def emit(n, fn, phase, label=None, seg_phase=None, xb=None):
        n = max(1, int(n)); shown.update(cur)
        if last.get("blend") and phase in ("main", "pause") and xb is None:  # a dissolve or fade into this part (3.5)
            b = last.pop("blend"); nf = max(0, b["n"] - b["m2"])
            if nf > 0:
                emit(nf, lambda u, fn=fn: fn(0.0), "transition", label, xb=dict(b, offset=0)); label = None
            xb = dict(b, offset=nf)
        if label:
            marks.append(dict(frame=len(frames), label=label))
        sg = dict(part=cur["id"], index=cur["index"], type=cur["type"], phase=seg_phase or phase, start=len(frames), count=n)
        if (seg_phase or phase) == "transition" and cur["id"] is not None:
            sg["transition"] = f"{cur['id']}:in"  # selectable on the timeline (3.5)
        segments.append(sg)
        for i in range(n):
            s = dict(st); s["pose"] = pose[0]; s["shot"] = cur["index"]; s["part"] = cur["id"]; s["type"] = cur["type"]; s["phase"] = phase
            d = fn(i / (n - 1) if n > 1 else 1.0)
            if ramp:  # the tomogram fade counts the frames it has made (frames taken back by an overlap are not made)
                ramp["made"] += 1
                if "slice" not in d:
                    q = smooth01(ramp["made"] / ramp["n"])
                    d["slice"] = ramp["s1"] if q >= 1 else ramp["s0"] + (ramp["s1"] - ramp["s0"]) * q
            s.update(d)
            if "rng" not in d:  # (from, to, q): whose depth range the frame shows; a flight glides from one to the other
                s["rng"] = (rown[0], rown[0], 1.0)
            # seconds since the part's first pause or main frame: the clock of arrows and text (None where they never show),
            # in the part's own time: in a faster group it runs faster, and they keep their place in the part (2026-12-23)
            s["tp"] = None if phase not in ("main", "pause") or cur["id"] is None or (s.get("card") and s.get("clip_t") is None) or ended else                 (len(frames) - tbase.setdefault(cur["id"], len(frames))) / fps * speeds.get(cur["id"], 1.0)
            if xb is not None:
                g = xb["offset"] + i
                if g < xb["n"]:
                    src = xb["src"][min(g, len(xb["src"]) - 1)]
                    if src is not None:
                        s["blend"] = dict(src=src, q=round((g + 1) / (xb["n"] + 1), 4), via=xb["via"])
            frames.append(s)
        lastf = frames[-1]
        for key in st:
            st[key] = lastf[key]
        pose[0] = lastf["pose"]

    def own_u(j, n):
        """The original's u of a part's frame j: a later piece of a split part that does not go right on from the one before
        (that one deleted or moved) begins at its own first frame (25 Dec 2026: the flight into it went to the original's
        start, and the picture jumped)."""
        sp = split["span"]
        if sp is None or split["on"] or int(sp.get("from", 0)) <= 0:
            return j / (n - 1) if n > 1 else 1.0
        i0, i1 = int(sp["from"]), int(sp["to"])
        return (i0 + j * (i1 - i0) / max(1, split["own"] - 1)) / max(1, n - 1)

    def emit_main(n, fn, label, skip=0, part=None):
        """A part's own motion: slowed down at its end when asked (3.5), and starting `skip` frames in when the
        transition into it overlapped its start."""
        fn = with_end_ease(fn, part)
        sp = split["span"]
        if sp is not None:  # a split part: frames i0 .. i1 of its original's n (resampled when its length changed)
            m, i0, i1 = split["own"], int(sp["from"]), int(sp["to"])
            skip = int(min(max(0, skip), m - 1)); a = i0 + skip * (i1 - i0) / max(1, m - 1)
            def at(u, fn=fn, a=a, i1=i1):
                x = a + u * (i1 - a); r = round(x)
                return fn((r if abs(x - r) < 1e-6 else x) / (n - 1) if n > 1 else 1.0)  # (whole frames: exactly the original's u)
            emit(m - skip, at, "main", label)
            segments[-1]["skip"] = skip
            return
        skip = int(min(max(0, skip), n - 1))
        if skip:
            emit(n - skip, lambda u, fn=fn: fn((skip + u * (n - skip - 1)) / (n - 1) if n > 1 else 1.0), "main", label)
        else:
            emit(n, fn, "main", label)
        segments[-1]["skip"] = skip  # (edits.split_part counts these frames too)

    def need_structures():
        """Overviews and close-ups show structures: switch them all on if none are shown."""
        if not st["reveal"]:
            st.update(reveal=True, cut="all")

    same_pose = same_camera_pose

    def take_previous(m):
        """Overlap with the previous part: take back its last m frames (they become the start of the transition)."""
        if m <= 0 or not segments or not frames:
            return []
        sg = segments[-1]
        if sg["phase"] not in ("main", "pause") or sg["part"] == cur["id"] or sg["type"] in ("card", "clip"):  # (a card keeps its fade)
            return []
        m = min(m, sg["count"] - 1)
        if m <= 0:
            return []
        out = frames[-m:]; del frames[-m:]; sg["count"] -= m
        return out

    def overlap(tr, seconds):
        """The previous part's last frames that a transition overlaps, taken back. The state goes back to the first of
        them, so that the next part's tomogram fade starts there and its structures are switched on from there."""
        n = round(fps * max(0.0, seconds))
        if n <= 0 or tr["kind"] == "cut":
            return []
        A = take_previous(min(round(fps * tr["overlap_prev"]), n))
        if A:
            side = ("reveal", "cut") if A[0].get("ax") else ()  # (these belong to its own axis: side_slide says what stays shown)
            st.update({k: A[0][k] for k in st if k not in side}); pose[0] = A[0]["pose"]
        return A

    def flight_pose(i, n, q, p0, p1, A, m2, nxt, tr):
        a = A[i]["pose"] if i < len(A) else (A[-1]["pose"] if A else p0)
        a_end = A[-1]["pose"] if A else p0  # where the part we leave stops moving
        b = p1
        if m2 > 1:  # the next part's own motion starts with the flight, slowly, and reaches its own speed as the flight
            k = (n - 1) / (m2 - 1)  # ends: its clock runs as (m2 - 1)·x^k, whose rate grows from 0 to exactly 1 frame per frame
            b = nxt((m2 - 1) * (i / (n - 1)) ** k).get("pose", p1)  # (a slide moves the slice, not the camera)
        # the turn: the shorter way from where we leave to where the next part starts, plus however far that part has
        # turned on its own since (a spin can turn more than half a circle during the overlap)
        p = lerp_camera(fr, a, b, q, (((p1["az"] - a["az"] + 180.0) % 360.0) - 180.0) + (b["az"] - p1["az"]), a_end, p1)
        if tr["path"] == "arc":  # fly a little higher in the middle
            da, ua = orient.pose_axes(fr, a) if a.get("free") else fr.axes(a["tilt"], a["az"])
            db = (orient.pose_axes(fr, b) if b.get("free") else fr.axes(b["tilt"], b["az"]))[0]
            span = float(np.linalg.norm((a["c"] + a["dist"] * da) - (b["c"] + b["dist"] * db)))
            lift = np.asarray(ua) * 0.15 * span * math.sin(math.pi * q)
            p = dict(p, c=p["c"] + lift)
            if p.get("pos") is not None:  # a camera of its own rises with what it looks at
                p["pos"] = p["pos"] + lift
        return p

    def go_to(p1, k1, seconds, slice_to=None, label=None, tr=None, nxt=None, nn=0, A=()):
        """Transition: fly the camera to p1 and glide the slice to k1; the close-up emphasis fades out. tr: the
        transition settings of the part (3.5: easing at each end, overlaps, kind, arc); nxt(j): the next part's main
        frame j (nn frames), for an overlap with its start; A: the frames overlap() took back from the part before.
        Returns the frames of the next part already shown."""
        tr = tr or transition_of({})
        p0, k0, e0, s0 = pose[0], st["k"], st["e"], st["slice"]
        if calm_out[0] and part.get("transition") is None:  # 3.6: out of a camera path, calmly (R9)
            seconds = max(seconds, calm_flight_seconds(fr, p0, p1, diag))
        calm_out[0] = False
        n = round(fps * max(0.0, seconds))
        m1 = round(fps * tr["overlap_prev"]); m2 = min(round(fps * tr["overlap_next"]), n, max(0, nn - 1)) if nxt else 0
        if n <= 0 or tr["kind"] == "cut":  # a hard cut
            st.update(k=k1, e=0.0, target=None, caption=""); pose[0] = p1; rown[0] = owner()
            if slice_to is not None:
                st["slice"] = slice_to
            return 0
        if tr["kind"] in ("dissolve", "black", "white"):  # blended in 2D with the next part's first frames
            src = list(A) if A else ([frames[-1]] if frames else [None])  # the frames themselves: the passes below dress them
            st.update(k=k1, e=0.0, target=None, caption=""); pose[0] = p1; rown[0] = owner()
            if slice_to is not None:
                st["slice"] = slice_to
            last["blend"] = dict(n=n, m2=m2, src=src, via=tr["kind"])
            return 0
        if same_pose(p0, p1) and k0 == k1 and e0 <= 0 and not m1 and not m2:
            rown[0] = owner()
            return 0
        ra = owner() if rown[0] is None else rown[0]

        def fn(u):
            i = int(round(u * (n - 1))) if n > 1 else 0
            q = ease_curve(u, tr["ease_out_prev"], tr["ease_in_next"])
            ka = A[i]["k"] if i < len(A) else (A[-1]["k"] if A else k0)
            kb = nxt((m2 - 1) * (i / (n - 1)) ** ((n - 1) / (m2 - 1))).get("k", k1) if m2 > 1 else k1
            d = dict(pose=flight_pose(i, n, q, p0, p1, A, m2, nxt, tr), k=int(round(ka + (kb - ka) * q)), e=e0 * (1 - q), caption="",
                     rng=(ra, owner(), q))
            if slice_to is not None:
                d["slice"] = s0 + (slice_to - s0) * q
            return d
        emit(n, fn, "transition", label)
        st.update(target=None, e=0.0); pose[0] = p1; rown[0] = owner()
        return m2

    side_now = {}  # PLAN-3.7 10.2: where the last slide along X or Y ended, per axis ("current")

    def side_slide(part, n, tr):
        """A slide along X or Y: frames carry "ax" (the axis) and "ak" (the section's number along it), and their
        reveal / cut follow that axis; the Z slice ("k") stays where it is and is not drawn meanwhile."""
        nrm = slice_angle(part)  # (after PLAN-3.7, 10.2.5: along any angle, "ak" = distance from the middle along "an")
        if nrm is not None:
            ax = "any"; r0, r1 = (round(v, 2) for v in plane_range(nrm, ds.shape, cb))
        else:
            ax = slice_axis(part); i = "xyz".index(ax); m = (nx, ny)[i]
            r0, r1 = (int(cb[0][i]), int(cb[1][i])) if cb else (0, m - 1)
        def no(x, cur):
            if x == "first":
                return r0
            if x == "last":
                return r1
            if x == "current" or x is None:
                return cur
            if nrm is not None:
                return float(min(r1, max(r0, float(x))))
            return int(min(m - 1, max(0, int(x))))
        show = part.get("structures", "keep")
        if (not has_tomo and show == "none") or (not has_seg and show in ("above", "all")):
            return
        here = side_now.get(ax, r0)
        a, b = no(part.get("from"), here), no(part.get("to"), here)
        if split["cont"] and "ab" in org:
            a, b = org["ab"]
        org.setdefault("ab", (a, b))
        before = (st["reveal"], st["cut"])
        rv = {"none": dict(reveal=False, cut=None), "above": dict(reveal=True, cut=None), "all": dict(reveal=True, cut="all")}.get(
            show, dict(reveal=st["reveal"], cut="all" if st["reveal"] else None))
        t = part.get("transition"); back = st["e"] > 0; t = (CLOSEUP_TRANSITION if back else OTHER_TRANSITION) if t is None else float(t)
        A = overlap(tr, t); start_fade(part)
        if nrm is not None:
            an = [round(float(v), 6) for v in nrm]
            slide = (lambda u, a=a, b=b: dict(ax="any", an=an, ak=round(a + u * (b - a), 3), **rv))
        else:
            slide = (lambda u, a=a, b=b: dict(ax=ax, ak=a + int(round(u * (b - a))), **rv))
        pb = _pause_frames(fps, part.get("pause_before"))
        slide_w = with_end_ease(slide, part)
        vw = part.get("view") or None
        skip = go_to(ov(0.0, vw), st["k"], t, slice_to=(target_of(part) if back else None), tr=tr,
                     nxt=None if pb else (lambda j, f=slide_w, n=n: f(own_u(j, n))), nn=n, A=A)
        if back:
            start_fade(part, fade=0)
        st["caption"] = part.get("caption", "")
        label = _mark_label(part)
        if pb:
            emit(pb, lambda u: slide_w(own_u(0, n)), "pause", label); label = None
        emit_main(n, slide, label, skip, part)
        pa = _pause_frames(fps, part.get("pause_after"))
        if pa:
            emit(pa, lambda u: slide(1.0), "pause")
        side_now[ax] = b
        # the parts after it go on with the Z slice: what the reveal showed stays shown
        if show in ("above", "all"):
            st.update(reveal=True, cut="all")
        else:
            st.update(reveal=before[0], cut=before[1])

    calm_out = [False]  # 3.6: the part before was a camera path with calm flights (the flight out of it is calm too)
    diag = float(np.linalg.norm(ds.shape))
    shots = spec.get("shots", [])
    for si, part in enumerate(shots):
        if not part.get("on", True):
            continue
        part = with_morph_target(part)  # (2026-12-16: a close-up's morph frames both models; a copy, never written back)
        typ = part.get("type"); n = max(1, round(fps * min(LONGEST, max(0.1, float(part.get("seconds", 5))))))
        cur.update(id=part.get("id"), index=si, type=typ, owner=part.get("split_from") or part.get("id"))
        turning_step = typ == "hold" and step_of(part) is not None and moves.step_move(part) is not None
        sp = part.get("span") if isinstance(part.get("span"), dict) and (typ in ("slide", "overview", "focus") or turning_step) else None
        split.update(span=sp, cont=bool(sp and int(sp.get("from", 0)) > 0 and part.get("split_from")), own=n)
        piece = part.get("span") if isinstance(part.get("span"), dict) else {}  # (a Hold's too: only its fades use it)
        before = next((q for q in shots if segments and q.get("id") == segments[-1]["part"]), {})
        split.update(piece=bool(piece), on=bool(int(piece.get("from", 0)) > 0 and part.get("split_from")
                                               and (before.get("split_from") or before.get("id")) == cur["owner"]))  # goes right on
        if sp is not None:  # its motion is worked out over the whole original (its frame count and length)
            n = max(1, int(sp.get("of", n))); part = dict(part, seconds=n / fps)
        if split["on"] and split["cont"]:  # the next piece of a split part carries on: no flight, pause or fade into it
            part = dict(part, transition=0.0, auto_flight=False, pause_before=0.0, transition_in=dict(kind="cut"))
        org = begun.setdefault(cur["owner"], {}) if piece else {}
        split["same_tomo"] = org.get("tomo") == shot_tomogram(part); org["tomo"] = shot_tomogram(part)
        tr = transition_of(part)
        if typ in ("slide", "overview") and st["e"] > 0 and segments and segments[-1]["type"] in ("card", "clip"):
            st.update(e=0.0, target=None); pose[0] = ov(); rown[0] = OVERVIEW  # (2026-12-24: after a card the close-up came back)
        if typ == "slide" and (slice_axis(part) != "z" or slice_angle(part) is not None):  # PLAN-3.7 10.2: X, Y or any angle
            side_slide(part, n, tr)
        elif typ == "slide":
            show = part.get("structures", "keep")
            if (not has_tomo and show == "none") or (not has_seg and show in ("above", "all")):
                continue  # nothing to see: no tomogram to slide through, or no segmentation to reveal
            a, b = slice_no(part.get("from"), st["k"]), slice_no(part.get("to"), st["k"])  # (from where the part before ends)
            if split["cont"] and "ab" in org:
                a, b = org["ab"]
            org.setdefault("ab", (a, b))
            t = part.get("transition"); back = st["e"] > 0; t = (CLOSEUP_TRANSITION if back else OTHER_TRANSITION) if t is None else float(t)
            A = overlap(tr, t); start_fade(part)
            slide = (lambda u, a=a, b=b: dict(k=a + int(round(u * (b - a)))))
            pb = _pause_frames(fps, part.get("pause_before"))
            slide_w = with_end_ease(slide, part); k0 = slide_w(own_u(0, n))["k"]
            vw = part.get("view") or None  # a view of its own (3.5): for example one slice from the top, zoomed in
            reg = slice_region(part); box = None
            if reg is not None:  # PLAN-3.7 10.5: a close-up of a region of the slice (framed at the slice it starts on)
                box = (np.array([reg[0][0], reg[0][1], a], float), np.array([reg[1][0], reg[1][1], a], float))
            skip = go_to(ov(0.0, vw, box=box), k0, t, slice_to=(target_of(part) if back else None), tr=tr,
                         nxt=None if pb else (lambda j, f=slide_w, n=n: f(own_u(j, n))), nn=n, A=A)
            if back:
                start_fade(part, fade=0)  # the flight back from the close-up already faded the tomogram
            if show == "none":
                st.update(reveal=False, cut=None)
            elif show == "above":
                st.update(reveal=True, cut=None)
            elif show == "all":
                st.update(reveal=True, cut="all")
            st["k"] = k0; st["caption"] = part.get("caption", "")
            label = _mark_label(part)
            if pb:
                emit(pb, lambda u: {}, "pause", label); label = None
            emit_main(n, slide, label, skip, part)
            pa = _pause_frames(fps, part.get("pause_after"))
            if pa:
                emit(pa, lambda u: {}, "pause")
        elif typ == "overview":
            vw = part.get("view") or None; k1 = st["k"]  # (the slice the part before ends on)
            t = part.get("transition"); t = (CLOSEUP_TRANSITION if st["e"] > 0 else OTHER_TRANSITION) if t is None else float(t)
            back = st["e"] > 0
            auto_t = part.get("transition") is None and part.get("auto_flight") and not back
            mv, new = moves.move_of(part), moves.is_new(part)  # Phase 9: a camera move (older parts: their own keys, as before)
            if new:
                m, ang = mv["kind"], moves.angle_of(part, mv["kind"])
                turn = moves.angle_fn(mv, ang) or (lambda u: 0.0)
                axis = mv["axis"] if m != "none" else "z"
            else:
                m, ang = part.get("motion", "rock"), float(part.get("angle", 25))
                turn = (lambda u, m=m, ang=ang: ang * math.sin(2 * math.pi * u) if m == "rock" else 360.0 * u if m == "spin" else 0.0)
                axis = part.get("spin_axis", "z") if m in ("rock", "spin") else "z"
            # 3.6: turn around the middle of what is shown (also when the view is not fitted to the clip box)
            oc = shown_c if part.get("centre") == "shown" and shown_c is not None else moves.centre_point(part.get("centre"))
            if new and (m == "wobble" or axis != "z"):  # Phase 9: any axis, at one distance for every turn reached
                p0 = ov(0.0, vw, oc)
                rot = moves.rotation_fn(mv, ang, moves.axis_vector(axis, *orient.pose_axes(fr, p0)))
                rr = moves.Rotator(fr, p0, rot, lo, hi, oc)
                main = (lambda u, rr=rr: dict(pose=rr(u)))
                start_pose = rr(0.0)
            elif axis in ("x", "y", "screen"):  # turning around another axis (3.5; the screen's vertical 3.6): one distance
                uu = [i / (n - 1) if n > 1 else 1.0 for i in range(n)]
                tp = axis_turner(fr, ov(0.0, vw, oc), axis, [turn(u) for u in uu], lo, hi, oc)
                main = (lambda u, tp=tp, turn=turn: dict(pose=tp(turn(min(1.0, max(0.0, u))))))  # (at its own angle, not the
                start_pose = tp(turn(uu[0]))  # nearest frame's: a spin that starts gently stood still, then hopped, 2026-12-24)
            else:
                steady = None; ku = bool(part.get("keep_upright"))  # free rotation: a Z spin with the roll taken out
                if part.get("steady_zoom") and m in ("rock", "spin", "turn"):  # 3.6: one size for every angle of the turn
                    if free_axes(vw) is not None:
                        fits = [fr.fit_dir(lo, hi, *free_axes(vw, turn(k / 72), ku), 1.07, oc) for k in range(73)]
                        steady = (max(f[1] for f in fits), max(f[2] for f in fits))
                    else:
                        vt = float((vw or {}).get("tilt", tilt)); va = float((vw or {}).get("az", az))
                        angles = [va + turn(k / 72) for k in range(73)]
                        fits = [fr.fit(lo, hi, vt, a2, 1.07, oc) for a2 in angles]
                        steady = (max(f["dist"] for f in fits), max(f["scale"] for f in fits))
                poses = {}  # by angle: a still overview is one pose, not worked out again for each of its frames

                def main(u, turn=turn, vw=vw, oc=oc, steady=steady, ku=ku, poses=poses):
                    d = turn(u)
                    if d not in poses:
                        poses[d] = ov(d, vw, oc, steady, ku)
                    return dict(pose=dict(poses[d]))
                start_pose = ov(0.0, vw, oc, steady, ku)
            main = with_start_ease(main, part)  # 3.6: a rock or spin starts gently
            ep = part if m in ("spin", "turn") else None  # "slow down at the end" suits a spin, not a rock (it already ends at rest)
            main_w = with_end_ease(main, ep)
            first = main_w(own_u(0, n))["pose"] if own_u(0, n) > 0 and n > 1 else start_pose
            if auto_t:  # 3.6: a larger turn gets a longer flight (it was always 0.5 s)
                t = auto_flight_seconds(pose[0], first)
            A = overlap(tr, t); start_fade(part)  # (once the flight's length is known)
            need_structures()
            skip = go_to(first, k1, t, slice_to=ramp["s1"] if back else None, tr=tr,
                         nxt=lambda j, f=main_w, n=n: f(own_u(j, n)), nn=n, A=A)
            if back:
                start_fade(part, fade=0)  # the flight back from the close-up already faded the tomogram
            st["caption"] = part.get("caption", "")
            emit_main(n, main, _mark_label(part), skip, ep)
            pose[0] = frames[-1]["pose"] if (m == "turn" or cut_short()) and frames else start_pose  # (a Turn stays turned)
        elif typ == "focus":
            tgt = part.get("target") or {}
            try:
                blo, bhi = focus_box(part, ds)
            except (KeyError, IndexError, TypeError, ValueError):
                problems[part.get("id")] = why_not_there(ds, target_items(tgt)) or "choose what to show: objects, or draw a frame"
                continue
            if target_items(tgt) and not any(class_spec(spec, ds, ds.id_of(key)).get("show", True) for key, _ in target_items(tgt)):  # every object is off
                gone = set(spec.get("removed") or [])
                problems[part.get("id")] = ("nothing to show: its structure was removed from this project"
                                            if all(key in gone for key, _ in target_items(tgt)) else
                                            "structure switched off in the Structures step")
                continue
            t = part.get("transition"); t = CLOSEUP_TRANSITION if t is None else float(t)
            nt = round(fps * max(0.0, t)); k0 = org.get("k0", st["k"]) if split["cont"] else st["k"]; org.setdefault("k0", k0)
            A = overlap(tr, t) if tr["kind"] == "flight" else []  # (a close-up flown into goes on from the rewound slice)
            start_fade(part)
            need_structures()
            ft, fz = float(part.get("tilt", max(tilt, 50))), max(0.05, float(part.get("zoom", 1)))
            faz = float(part["view"]["az"]) if isinstance(part.get("view"), dict) and part["view"].get("az") is not None else az

            m, ang = part.get("motion", "orbit"), float(part.get("angle", 30))
            frot = orient.view_rot(part.get("view"))  # free rotation: a close-up starting from a whole orientation
            mv, new = moves.move_of(part), moves.is_new(part)  # Phase 9: a camera move around any axis
            ccen = moves.centre_point(part.get("centre"))  # a clicked turning centre (None: the middle of the objects)
            if new:
                ang = moves.angle_of(part, mv["kind"])

            def faxes(d=0.0, frot=frot):
                b, u = orient.axes(frot)
                if d:
                    R = _turn("z", d); b, u = R @ b, R @ u
                return b, u
            zturn = new and mv["kind"] in ("none", "turn", "spin", "rock") and mv["axis"] == "z"  # (refit per angle, as before)
            if new and zturn and part.get("steady_zoom"):  # every angle the move reaches, around the tomogram's Z
                f_ = moves.angle_fn(mv, ang); ds_ = [f_(k / 72) for k in range(73)]
                if frot is None:
                    fits = [fr.fit(blo, bhi, ft, faz + d_, 1.0, ccen) for d_ in ds_]
                    steady = (max(f["dist"] for f in fits), max(f["scale"] for f in fits))
                else:
                    fits = [fr.fit_dir(blo, bhi, *faxes(d_), 1.0, ccen) for d_ in ds_]
                    steady = (max(f[1] for f in fits), max(f[2] for f in fits))
            elif new:
                steady = None
            elif frot is None:
                steady = steady_framing(part, fr, blo, bhi, ft, faz, m, ang) if part.get("steady_zoom") else None
            elif part.get("steady_zoom"):  # the angles its orbit or rock reaches, around the tomogram's Z
                ds_ = [360.0 * k / 36 if m == "orbit" else ang * math.sin(2 * math.pi * k / 36) if m == "rock" else 0.0 for k in range(36)]
                fits = [fr.fit_dir(blo, bhi, *faxes(d_), 1.0) for d_ in ds_]
                steady = (max(f[1] for f in fits), max(f[2] for f in fits))
            else:
                steady = None

            fpan = closeup_pan(part)  # 2026-12-17: moved sideways with the mouse (missing: centred, as before)

            def fp(d=0.0, blo=blo, bhi=bhi, ft=ft, fz=fz, steady=steady, faz=faz, frot=frot, ccen=ccen, fpan=fpan):
                if frot is None:
                    p = fr.fit(blo, bhi, ft, faz + d, 1.0, ccen)
                else:
                    b, u = faxes(d); c, dist, scale = fr.fit_dir(blo, bhi, b, u, 1.0, ccen)
                    t_, a_ = orient.to_tilt_az(fr, orient.from_axes(b, u))
                    p = dict(c=c, tilt=t_, az=a_, dist=dist, scale=scale, up=u, wdir=b, free=True)
                if steady is not None:  # the same distance at every angle: the object does not grow and shrink (3.5)
                    p["dist"], p["scale"] = steady
                p = zoomed(p, fz, deep=True, box=(blo, bhi))
                if frot is not None:
                    p["pos"] = p["c"] + p["dist"] * p["wdir"]
                if fpan is not None:
                    p["c"] = np.asarray(p["c"], float) + fpan
                    if p.get("pos") is not None:
                        p["pos"] = np.asarray(p["pos"], float) + fpan
                return p

            tpose = None  # Phase 9: u -> pose of the move (None: the older keys, drawn as before)
            if new:
                eu = with_start_ease(lambda u: u, part)
                if zturn:
                    tpose = (lambda u, f_=moves.angle_fn(mv, ang), fp=fp, eu=eu: fp(f_(eu(u))))
                else:  # any other axis, and wobbles: one distance for every turn reached
                    p0_ = fp(); oax = ds.main_axis(tgt) if mv["axis"] == "object" and target_items(tgt) else None
                    rot = moves.rotation_fn(mv, ang, moves.axis_vector(mv["axis"], *orient.pose_axes(fr, p0_), oax))
                    rr = moves.Rotator(fr, p0_, rot, blo, bhi, ccen, margin=1.0, free=True)
                    tpose = (lambda u, rr=rr, eu=eu: rr(eu(u)))
            anim = closeup_animation(part, ds, fr, fp, n, fps, k0=k0, nz=nz, turn=tpose)
            if anim is None and tpose is not None:
                anim = (lambda u, tpose=tpose: dict(pose=tpose(u)))
            elif anim is None:  # orbit / rock / still without effects: exactly as in 3.3
                anim = (lambda u, fp=fp, m=m, ang=ang: dict(pose=fp(360.0 * u if m == "orbit" else ang * math.sin(2 * math.pi * u) if m == "rock" else 0.0)))
            ep = part if (mv["kind"] in ("spin", "turn") if new else m == "orbit") else None  # wiggle and rock have their own calm ends
            anim_w = with_end_ease(anim, ep)
            nxt = (lambda j, f=anim_w, n=n: f(own_u(j, n)))
            m2 = min(round(fps * tr["overlap_next"]), nt, n - 1) if tr["kind"] == "flight" else 0
            p0, p1, e0, old, oldmode, s0 = pose[0], fp() if tpose is None else tpose(0.0), st["e"], st["target"], st["others"], st["slice"]
            if anim is not None and (fx_settings(part)["push"] or {}).get("on"):
                p1 = anim(0.0)["pose"]  # (2026-12-16, the user: the flight went all the way in, then the push-in jumped out)
            if anim is not None and n > 1 and own_u(0, n) > 0:
                p1 = anim_w(own_u(0, n)).get("pose", p1)
            s1 = ramp["s1"]  # the fly-in is this part's tomogram fade
            mode, cap = closeup_others(part), part.get("caption", "")
            ra = owner() if rown[0] is None else rown[0]

            def fly(u, p0=p0, p1=p1, e0=e0, old=old, oldmode=oldmode, s0=s0, s1=s1, tgt=tgt, mode=mode, cap=cap, A=A, m2=m2, nt=nt, nxt=nxt, tr=tr,
                    ra=ra, rb=owner()):
                q = ease_curve(u, tr["ease_out_prev"], tr["ease_in_next"]); i = int(round(u * (nt - 1))) if nt > 1 else 0
                d = dict(pose=flight_pose(i, nt, q, p0, p1, A, m2, nxt, tr), slice=s0 + (s1 - s0) * q, rng=(ra, rb, q))
                if e0 > 0 and old is not None and _soft(oldmode) and _soft(mode):
                    # 2026-12-24: from one close-up to the next the other structures stay as faint as they are: the two
                    # pictures are blended (they came back in full colour for half a second, and went again)
                    d.update(e=e0 + (1.0 - e0) * q, target=tgt, others=mode, caption=cap if u > 0.8 else "",
                             hand=dict(target=old, others=oldmode, q=round(smooth01(u), 4)))
                elif e0 > 0 and old is not None:  # hand over from the previous close-up
                    if u < 0.5:
                        d.update(e=e0 * (1 - smooth01(2 * u)), target=old, others=oldmode, caption="")
                    else:
                        d.update(e=smooth01(2 * u - 1), target=tgt, others=mode, caption=cap if u > 0.8 else "")
                else:
                    d.update(e=q, target=tgt, others=mode, caption=cap if q > 0.6 else "")
                return d

            if (part.get("effect") or {}).get("kind") == "grow":  # the objects disappear on the way in, then grow in
                fly = (lambda u, f0=fly: dict(f0(u), fx={"fade": 1.0 - smooth01(u)}))
            if nt > 0 and tr["kind"] == "flight":
                emit(nt, fly, "transition", cap or "Focus")
                label = None
            else:
                if nt > 0 and tr["kind"] in ("dissolve", "black", "white"):
                    last["blend"] = dict(n=nt, m2=0, src=[frames[-1]] if frames else [None], via=tr["kind"])
                st.update({k: v for k, v in fly(1.0).items() if k in st}); pose[0] = p1; label = cap or "Focus"  # (not "fx", nor the pose)
                m2 = 0
            rown[0] = owner()
            start_fade(part, fade=0)  # the fly-in already faded the tomogram
            emit_main(n, anim, label, m2, ep)
            pose[0] = frames[-1]["pose"] if cut_short() and frames else fp() if tpose is None else \
                frames[-1]["pose"] if mv["kind"] == "turn" and frames else tpose(0.0)
            if frames and frames[-1].get("part") == part["id"] and (fx_settings(part)["push"] or {}).get("on"):
                pose[0] = dict(frames[-1]["pose"])  # (2026-12-17, the user: a Hold after a push-in zoomed back out)
        elif typ == "hold" and step_of(part) is not None and step_camera(part, fr) is not None:
            # 2026-12-17 Steps: the camera moves from where the part before ended to the step's own camera over the
            # step's change (the close-up's greying and the model stay: not go_to, which fades them out), then holds
            start_fade(part)
            cam = step_camera(part, fr); p0 = pose[0]; nc = round(fps * step_of(part)["change"])
            smv = moves.step_move(part); go = None; begin = cam
            if smv is not None:  # 2026-12-18 (the user): a step may rock or spin around what it looks at
                rot = moves.rotation_fn(smv, moves.angle_of(part, smv["kind"]), moves.axis_vector(smv["axis"], cam["wdir"], cam["up"]))
                ez = smooth01 if smv["kind"] == "turn" else (lambda u: u)
                go = (lambda u, cam=cam, rot=rot, ez=ez: moves.turned_step(fr, cam, rot(ez(u))))
                if split["cont"]:  # 2026-12-23: the next piece of a split step goes on turning; no flight when nothing is between
                    begin = go(span_u(part, 0, split["own"]))
                    if (before.get("split_from") or before.get("id")) == cur["owner"] and org.get("cam") == part.get("step_camera"):
                        nc = 0
                org.setdefault("cam", part.get("step_camera"))
            if rown[0] is None:
                rown[0] = owner()
            if nc > 0 and p0 is not None and not same_camera(fr, p0, begin):
                def step_fn(u, p0=p0, cam=begin, nc=nc, tr=tr):
                    i = int(round(u * (nc - 1))) if nc > 1 else 0
                    return dict(pose=flight_pose(i, nc, ease_curve(u, tr["ease_out_prev"], tr["ease_in_next"]), p0, cam, (), 0, None, tr))
                emit(nc, step_fn, "transition", None)
            pose[0] = cam
            st["caption"] = part.get("caption", "")
            if go is None:
                emit(n, lambda u: {}, "main", _mark_label(part))
            else:
                emit_main(n, lambda u, go=go: dict(pose=go(u)), _mark_label(part))
                pose[0] = frames[-1]["pose"] if moves.ends_turned(smv) else cam  # (a Turn stays turned)
        elif typ == "hold":
            vw = part.get("view") or None; A = []
            if vw:  # a view of its own (3.5): the camera flies there first
                t = part.get("transition"); t = (CLOSEUP_TRANSITION if st["e"] > 0 else OTHER_TRANSITION) if t is None else float(t)
                k1 = st["k"]; A = overlap(tr, t)
            start_fade(part)
            if vw:
                go_to(ov(0.0, vw), k1, t, tr=tr, A=A)
            elif rown[0] is None:  # (without a view of its own it shows the depth range of what came before)
                rown[0] = owner()
            if section_of(part):  # (2026-12-24: after a slide without structures the cross-section was an empty picture)
                need_structures()
            st["caption"] = part.get("caption", "")
            emit(n, lambda u: {}, "main", _mark_label(part))
        elif typ == "path":
            try:
                poses = path_poses(part, ds, fr, spec, n, fps, cb)
            except PathPending:
                problems[part.get("id")] = "working out the path ..."
                continue
            except UserError as exc:
                problems[part.get("id")] = str(exc)
                continue
            t = part.get("transition"); t = (CLOSEUP_TRANSITION if st["e"] > 0 else OTHER_TRANSITION) if t is None else float(t)
            if part.get("auto_flight") and part.get("transition") is None:  # 3.6: calm flight into the path (R9)
                t = max(t, calm_flight_seconds(fr, pose[0], poses[0], diag))
            k1 = st["k"]; A = overlap(tr, t); start_fade(part)
            need_structures()
            m = len(poses)
            skip = go_to(poses[0], k1, t, tr=tr, nxt=lambda j, poses=poses: dict(pose=poses[int(round(j))]), nn=m, A=A)
            items = [(it.get("structure"), it.get("component")) for it in (part.get("source") or {}).get("items", [])]
            oc, oo = others_of(part.get("others"))
            if (part.get("source") or {}).get("kind", "follow") == "follow" and items and (oc, oo) != ("keep", 1.0):
                st.update(target=make_target(items), others=dict(colour=oc, opacity=oo), e=1.0)
            st["caption"] = part.get("caption", "")
            label = _mark_label(part); pb = _pause_frames(fps, part.get("pause_before")) if not skip else 0
            if pb:  # 3.6: hold still at the first point (it was ignored for paths)
                emit(pb, lambda u, p0=poses[0]: dict(pose=p0), "pause", label); label = None
            emit_main(m, lambda u, poses=poses, m=m: dict(pose=poses[int(round(u * (m - 1)))]), label, skip, None)
            pa = _pause_frames(fps, part.get("pause_after"))
            if pa:
                emit(pa, lambda u, p1=poses[-1]: dict(pose=p1), "pause")
            pose[0] = poses[-1]; calm_out[0] = bool(part.get("auto_flight"))
            if st["e"] > 0:
                st.update(e=0.0, target=None)
        elif typ in ("card", "clip"):  # PLAN-3.7 15: a clip is a card whose picture is a frame of a movie file
            ramp.clear(); last.pop("blend", None); calm_out[0] = False
            dfi, dto = (0.0, "cut") if typ == "clip" else (0.6, "fade")
            fi = max(0, round(fps * float(part.get("fade_in", dfi) or 0))); fo = max(0, round(fps * float(part.get("fade_out", dfi) or 0)))
            how = part.get("transition_to_next", dto)
            fo = 0 if how == "cut" else fo
            pid = part.get("id"); cap = part.get("caption", "")
            c0 = float(part.get("from") or 0.0) if typ == "clip" else None; hide = typ == "clip" and part.get("labels", "hide") == "hide"

            def card(u, n=n, fi=fi, fo=fo, how=how, pid=pid, cap=cap, c0=c0, hide=hide):
                i = int(round(u * (n - 1))) if n > 1 else 0
                a = 1.0
                if fi and i < fi:
                    a = (i + 1) / (fi + 1)
                d = dict(card=pid, card_fade=1.0, dissolve=0.0, caption=cap)
                if c0 is not None:  # the time in the movie file (its own speed)
                    d["clip_t"] = round(c0 + i / fps, 6)
                    if hide:
                        d["clip_hide"] = True
                if fo and i >= n - fo:
                    q = (i - (n - fo) + 1) / (fo + 1)
                    if how == "dissolve":
                        d["dissolve"] = q
                    else:
                        a = min(a, 1 - q)
                d["card_fade"] = a
                return d
            emit(n, card, "main", _mark_label(part))
            st.update(card=None, card_fade=1.0, dissolve=0.0, caption="")
    if st["e"] > 0 and spec.get("return_to_overview", True) and segments[-1]["type"] not in ("card", "clip"):  # (an end card is last)
        ramp.clear(); cur.update(shown, index=len(shots)); ended.append(True)  # the flight back belongs to the last part shown
        p0, e0, s0, ra = pose[0], st["e"], st["slice"], rown[0]
        emit(round(fps * CLOSEUP_TRANSITION), lambda u: dict(pose=lerp_camera(fr, p0, ov(), smooth01(u)), e=e0 * (1 - smooth01(u)),
                                                               slice=s0 + (base - s0) * smooth01(u), caption="",
                                                               rng=(ra, OVERVIEW, smooth01(u))), "transition")
        st.update(target=None, e=0.0); pose[0] = ov(); rown[0] = OVERVIEW
        emit(max(1, round(fps * 0.5)), lambda u: {}, "pause")
    if not frames:
        cur.update(id=None, index=-1, type=None); rown[0] = OVERVIEW
        if has_seg:
            need_structures()
        emit(1, lambda u: {}, "main")
    for i, f in enumerate(frames):  # a dissolve blends a card with the first frame after it
        if f.get("dissolve"):
            j = i + 1
            while j < len(frames) and frames[j].get("card") == f["card"]:
                j += 1
            f["dissolve_to"] = frames[j] if j < len(frames) else None
    from .overlays import add_bar_lengths
    add_bar_lengths(frames, spec, ds, w, h, fr.fov, fr.ortho, fps)
    from .look import part_style35
    if any(part_style35(spec, part_look(p))["depth_fade"] != "off" for p in shots + [{}]):  # in the movie, or in one part
        depth_ranges(spec, ds, frames, segments, fr, main_box(spec, shape), ov())
    cap_fade = float(((spec.get("overlays") or {}).get("caption") or {}).get("fade") or 0.0)
    if cap_fade > 0:  # captions fade in and out (3.5)
        caption_fades(frames, max(1, int(round(cap_fade * fps))))
    if any(isinstance(p.get("look"), dict) and p["look"] for p in spec.get("shots", [])):
        part_looks(spec, frames, fps)  # effects only in some parts (3.5)
    keep_side_slice(frames)
    part_visibility(spec, frames, fps); part_opacity(spec, frames, fps, HIDE_FADE); chain_frames(spec, frames, fps); morph_frames(spec, frames, fps)
    from .model_steps import model_frames
    model_frames(spec, frames, fps, shape)  # 2026-12-17 Steps stage 2: a model placed its own way in some parts  # hidden (3.6) / see-through in some parts
    from .cuts import frame_cuts
    frame_cuts(spec, frames)  # PLAN-3.7 10.1: the cuts that are on in each part (only when the movie has cuts)
    section_frames(spec, ds, frames, fr)  # PLAN-looks 8.4: painted cross-sections (after the cuts: theirs may move)
    from .parts import thickness_of
    ths = {p.get("id"): thickness_of(spec, p) for p in spec.get("shots") or []}
    if thickness_of(spec) != 1 or any(v != 1 for v in ths.values()):  # PLAN-3.7 10.6: averaged slices somewhere
        for f in frames:
            f["th"] = ths.get(f.get("part"), thickness_of(spec))
    from .parts import slice_crop
    crops = {p.get("id"): slice_crop(p) for p in spec.get("shots") or [] if slice_crop(p)}
    if crops:  # PLAN-3.7 10.5 D2: the slice cropped in some parts (frames of other parts are unchanged)
        for f in frames:
            if f.get("part") in crops:
                f["crop"] = crops[f["part"]]
    from .objects import frame_goes, frame_moves
    frame_moves(spec, ds, frames)  # PLAN-3.7 11.1: objects turning in place (only in plans that have them)
    frame_goes(spec, frames)  # 11.4: how structures come and go (only when some part chooses other than fade)
    if any(p.get("fade_near") for p in shots):  # PLAN-3.7 9.4: structures fade while the camera passes them
        from .flythrough import fade_frames
        fade_frames(spec, ds, frames)
    if any(isinstance(p.get("overlay_place"), dict) and p["overlay_place"] for p in spec.get("shots", [])):
        from .frame_passes import overlay_places
        overlay_places(spec, frames)  # labels in a place of their own in some parts (5.2)
    dress_taken_back(frames)
    if spec.get("annotations"):  # arrows and text boxes (3.5): opacity, growth and tail angle per frame
        from .annotations import plan_annotations
        plan_annotations(spec, ds, frames, segments, fr, fps, w / h)
    return Plan(frames, segments, marks, fps, problems)


def left_out(spec, plan):
    """[(part number, reason)] of the parts that are switched on but can't be drawn."""
    return [(i, plan.problems[p["id"]]) for i, p in enumerate(spec.get("shots", []), 1) if p.get("id") in plan.problems]


def build_timeline(spec, ds):
    """Settings -> (list of per-frame states, (frame, label) marks for the scrubber). See build_plan."""
    plan = build_plan(spec, ds)
    return plan.frames, plan.marks


def part_at_frame(plan, frame):
    """Id of the part that owns a frame (a transition belongs to the part it leads into)."""
    for sg in plan.segments:
        if sg["start"] <= frame < sg["start"] + sg["count"]:
            return sg["part"]
    return None


def _soft(others):
    """Close-ups made since 2026-12-24 (parts' "soft_others"): what is around fades, outlines and all."""
    return isinstance(others, dict) and others.get("lines") == "fade"


def place_in(plan, f):
    """Where frame f is, in words that outlive an edit: {"part", "phase", "k" frames into that phase, "t" share of the movie}."""
    if plan is None or not 0 <= f < len(plan.frames):
        return {"t": 0.5}
    pid, phase = plan.frames[f].get("part"), plan.frames[f].get("phase")
    k = sum(1 for s in plan.frames[:f] if s.get("part") == pid and s.get("phase") == phase)  # (a part may pause twice)
    return {"part": pid, "phase": phase, "k": k, "t": f / max(1, len(plan.frames) - 1)}


def frame_of_place(frames, place):
    """The frame at a place (`place_in`) in a movie that may have changed: the same moment of the same part, its last one
    when it became shorter; where the part is gone, the same share of the movie."""
    n = len(frames); pid = place.get("part")
    if pid is not None:
        idx = [i for i, s in enumerate(frames) if s.get("part") == pid and s.get("phase") == place.get("phase")] \
            or [i for i, s in enumerate(frames) if s.get("part") == pid and s.get("phase") == "main"][:1]
        if idx:
            return idx[min(len(idx) - 1, int(place.get("k", 0)))]
    return max(0, min(n - 1, int(round(float(place.get("t", 0.5)) * (n - 1)))))


SETTLE_S = 0.75  # seconds after a part's start by when what the part before showed has faded


def settled(plan, i):
    """Frame i, near the start of its part, as the part looks once its fades are done: structures shown or hidden here, the
    tomogram's opacity, arrows and text. For the picture of a part that was just selected, and photos of it (2026-12-24:
    its first frame is half-way through every fade, so an edit seemed to have worked by halves). The camera, the slice and
    everything that moves are the frame's own; the movie does not change."""
    f = plan.frames[i]; r = main_range(plan, f.get("part")); n = int(round(SETTLE_S * plan.fps))
    if r is None or not r[0] <= i < r[0] + min(n, r[1] // 2) or f.get("card"):
        return f
    g = plan.frames[r[0] + min(n, r[1] // 2)]; out = dict(f)
    for k in ("vis", "pop") + (() if f.get("type") == "slide" else ("slice",)):
        if g.get(k) is not None:
            out[k] = g[k]
        else:
            out.pop(k, None)
    ann = {**(f.get("ann") or {}), **(g.get("ann") or {})}
    if ann:
        out["ann"] = {k: [max((f.get("ann") or {}).get(k, [0])[0], v[0]), *v[1:]] for k, v in ann.items()}
    return out


def main_range(plan, part_id):
    """(first frame, number of frames) of a part's main phase, or None when it is not in the movie."""
    for sg in plan.segments:
        if sg["part"] == part_id and sg["phase"] == "main":
            return sg["start"], sg["count"]
    return None


DOLLY_MAX = 4.0  # 2026-12-16: a zoom above this narrows the field of view instead of moving the camera closer
CLOSEUP_ZOOM_MAX = 50.0

JSON_KEYS = ("hand", "om", "om2", "vgo", "crop", "cutq", "vis", "pop", "swq", "mch", "mfx", "mor", "mpl")


def state_key(s):
    p = s["pose"]
    oth = s["others"] if not isinstance(s["others"], dict) else json.dumps(s["others"], sort_keys=True)
    extra = (json.dumps(s["fx"], sort_keys=True, default=float),) if s.get("fx") else ()  # close-up animations (3.4)
    if s.get("ann"):  # arrows and text boxes (3.5)
        extra += (json.dumps(s["ann"], sort_keys=True),)
    if s.get("blend"):  # dissolves and fades between parts (3.5)
        extra += (s["blend"]["via"], s["blend"]["q"], state_key(dict(s["blend"]["src"], blend=None)))  # (drawn without its own)
    if s.get("dr"):  # the depth range of the depth fade, where it changes (a flight from one part to the next)
        extra += (round(float(s["dr"][0]), 2), round(float(s["dr"][1]), 2))
    if s.get("cap_a") is not None:  # a caption fading in or out (3.5)
        extra += (s["cap_a"],)
    if s.get("ovp") or s.get("ovpfrom"):  # labels in places of their own, gliding between parts (5.2)
        extra += (json.dumps(s.get("ovp"), sort_keys=True), json.dumps(s.get("ovpfrom"), sort_keys=True), s.get("ovpq"))
    if s.get("cuts") is not None:  # PLAN-3.7 10.1: the cuts on in this part
        extra += (tuple(s["cuts"]),)
    if s.get("cutfrom") is not None:  # ... and dissolving into them (2026-12-24)
        extra += (tuple(s["cutfrom"]), s["cutm"])
    if s.get("th"):  # 10.6: averaged slices
        extra += (int(s["th"]),)
    for name in JSON_KEYS:  # objects turning (11.1) / going (11.4), the slice cropped (10.5), cuts moving (10.2.2),
        if s.get(name):     # structures hidden (3.6) or see-through (2026-12-13) in some parts
            extra += (json.dumps(s[name], sort_keys=True),)
    if s.get("backdrop"):  # photo mode: the slice behind everything (2026-12-13)
        extra += ("backdrop",)
    if s.get("lk") or s.get("lkfrom"):  # effects in some parts only (3.5)
        extra += (json.dumps(s.get("lk"), sort_keys=True), json.dumps(s.get("lkfrom"), sort_keys=True), s.get("lkq"))
    if p.get("fov") is not None:  # field of view per point of a camera path (3.5)
        extra += (round(float(p["fov"]), 3),)
    if p.get("pos") is not None:  # camera paths and the 3.5 wiggle give the camera position and up direction themselves
        extra += (tuple(np.round(np.asarray(p["pos"], float), 2)), tuple(np.round(np.asarray(p["up"], float), 4)))
    if s.get("ax"):  # PLAN-3.7 10.2: a section along X or Y (or any angle: its direction too)
        extra += (s["ax"], s["ak"]) + ((tuple(s["an"]),) if s.get("an") else ())
    return extra + (s["k"], s["reveal"], s.get("cut"), round(s["slice"], 3), round(s["e"], 3), json.dumps(s["target"], sort_keys=True), oth,
            s["caption"], tuple(np.round(p["c"], 2)), round(p["tilt"], 3), round(p["az"] % 360.0, 3), round(p["dist"], 2))
