"""The view of the step or close-up on screen, changed by the keys and the right-click menu (2026-12-23, button test: the
arrow keys, 1 / 3 / 7, F, a double-click and Look from changed the whole movie's main view instead, and the picture jumped
to it). A step has a camera of its own (gui_steps), a close-up an angle, a zoom and a shift (gui_turn)."""
import numpy as np

from . import gui_steps as gs
from . import gui_turn as gt
from . import orient
from . import storyboard as sb


def here(win):
    """The step or close-up on screen whose own view a change goes to, or None (the main view or a part's own view)."""
    if win.spec is None or getattr(win, "top_edit", None) is not None:
        return None
    st = gs.here(win)
    if st is not None:
        return st
    return gt.closeup_part(win) if win.view_part() is None else None


def is_step(part):
    return part.get("type") != "focus"


def _as_view(fr, cam):
    _c, _pos, d, up, _right = gs._axes(cam)
    return gt.free_view(fr, {"tilt": 42.0, "az": 0.0, "zoom": 1.0}, orient.from_axes(-d, up))


def _looking(cam, back, up):
    c, pos = (np.asarray(cam[k], float) for k in ("c", "pos"))
    return dict(cam, pos=[float(x) for x in c + float(np.linalg.norm(pos - c)) * back], up=[float(x) for x in up])


def turn(win, part, fn):
    """The part's view turned: fn(framer, view) -> view, around what the picture is about. One Undo step."""
    if is_step(part):
        gs.at_main(win, part); cam = dict(part["step_camera"]); fr = gt.framer(win)
        cam1 = _looking(cam, *orient.axes(gt.rot_of(fr, fn(fr, _as_view(fr, cam)))))
        gs.put(win, part, gs.kept_at(cam, cam1, gt.drag_centre(win, None)))
    else:
        t = gt.CloseupTurn(win, part); t.show(fn(t.fr, t.v0))
    done(win)


def done(win):
    win.editor.record_pending(); win.schedule(0); win.parts_panel.sync()


def shift(win, part, delta):
    """The camera and what it looks at moved by delta (voxels)."""
    delta = [float(x) for x in delta]
    if is_step(part):
        gs.at_main(win, part); cam = part["step_camera"]
        gs.put(win, part, dict(cam, c=[a + b for a, b in zip(cam["c"], delta)], pos=[a + b for a, b in zip(cam["pos"], delta)]))
    else:
        gt.pan_closeup(win, part, delta)


def zoom(win, part, factor):
    if is_step(part):
        gs.at_main(win, part); gs.wheel(win, part, factor)
    else:
        gt.zoom_closeup(win, part, factor)


def centre(win, part, P):
    """The point P comes to the middle of the picture."""
    if is_step(part):
        gs.at_main(win, part); c = np.asarray(part["step_camera"]["c"], float)
    else:
        c = win.st.ren.camera_frame()[1]
    shift(win, part, np.asarray(P, float) - c); done(win)


def fit(win, part, lo, hi):
    """The box lo..hi fills the picture, seen from the same direction."""
    fr = gt.framer(win)
    if is_step(part):
        gs.at_main(win, part); cam = part["step_camera"]; _c, _pos, d, up, _r = gs._axes(cam)
        c, dist, scale = fr.fit_dir(lo, hi, -d, up)
        cam = {k: v for k, v in cam.items() if k != "fov"}  # (a deep zoom's narrow field of view goes)
        gs.put(win, part, dict(cam, c=[float(x) for x in c], pos=[float(x) for x in c - d * dist], scale=float(scale)))
    else:
        ren = win.st.ren; pos, foc, _right, up, d = ren.camera_frame()
        c, dist, scale = fr.fit_dir(lo, hi, -np.asarray(d, float), up)
        want = 2.0 * scale if fr.ortho else 2.0 * dist * np.tan(np.radians(fr.fov) / 2)
        now = ren.world_per_height(float(np.linalg.norm(np.asarray(foc, float) - pos)))
        gt.pan_closeup(win, part, c - np.asarray(foc, float)); gt.zoom_closeup(win, part, now / max(1e-9, want))
    done(win)


def reset(win, part, angle=False):
    """F: a close-up frames its objects again, a step what it is about (else everything). angle (Home): seen from the
    main view's direction too."""
    if is_step(part):
        if angle:
            turn(win, part, lambda fr, v: dict(win.spec["view"], zoom=1.0))
        box = gt.looked_at(win)
        fit(win, part, *(box if box is not None else sb.main_box(win.spec_for(), win.st.ds.shape))); return
    vw = dict(part.get("view") or {}); vw.pop("pan", None)
    if angle:
        vw.pop("az", None); vw.pop("rot", None); part.pop("tilt", None)
    if vw:
        part["view"] = vw
    else:
        part.pop("view", None)
    part["zoom"] = 1.0; win.req = {"frame": win.frame}; win.editor.changed(); done(win)


def screen_view(win):
    """What the picture shows as a view of the whole tomogram {tilt, az, zoom, pan, rot}, from the camera itself."""
    fr = gt.framer(win); ren = win.st.ren; pos, foc, _right, up, d = ren.camera_frame()
    back = -np.asarray(d, float); foc = np.asarray(foc, float); up = np.asarray(up, float)
    lo, hi = sb.main_box(win.spec_for(), win.st.ds.shape); c, dist, scale = fr.fit_dir(lo, hi, back, up)
    want = 2.0 * scale if fr.ortho else 2.0 * dist * np.tan(np.radians(fr.fov) / 2)
    z = want / max(1e-9, ren.world_per_height(float(np.linalg.norm(foc - pos))))
    v = gt.free_view(fr, {"tilt": 42.0, "az": 0.0, "zoom": float(min(8.0, max(0.3, z)))}, orient.from_axes(back, up))
    v["pan"] = [float(x) for x in foc - c]
    return v
