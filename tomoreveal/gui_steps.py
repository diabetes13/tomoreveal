"""Steps in the window (2026-12-17, handoff/model-steps-plan.md stage 1): Next step adds a step after a part, starting
where that part ends; while a step is on screen the mouse moves the step's own camera (turn, pan, zoom), and the movie
moves there smoothly over the step's change."""
import numpy as np

from . import edits, parts


def here(win):
    """The step on screen whose camera the mouse moves, or None."""
    part = win.view_source() if win.spec is not None else None
    if part is None or parts.step_of(part) is None or not part.get("step_camera") or edits.view_locked(part):
        return None
    from .gui_turn import framer
    return part if parts.step_camera(part, framer(win)) is not None else None  # (a damaged camera: left alone)


def next_step(win, pid=None):
    """+ Next step (key N): a step after the part pid (the selected one, else the one at the playhead) that starts with
    that part's last picture. Returns the new step's id, or None."""
    ed = win.editor; pid = ed.target(pid)
    base = win.parts_panel.part(pid) if pid else None
    plan = ed.plan
    if base is None or plan is None or base.get("type") in ("card", "clip"):
        win.say("Select a part of the movie first (not a card or a clip): the step starts where it ends.", "err")
        return None
    fs = [f for f in plan.frames if f.get("part") == pid and f.get("phase") in ("main", "pause")]
    if not fs:
        win.say("This part is not in the movie (it is switched off or still being worked out).", "err")
        return None
    from .gui_turn import framer
    step = parts.new_step(parts.carried(win.spec["shots"], base), parts.camera_json(framer(win), fs[-1]["pose"]))
    from . import cuts as cm
    from .part_copies import came_from
    ds = win.st.ds  # (S-3: the cuts that are on, standing where they are on the last picture)
    came_from(win.spec, base, [step], "step", {c["id"]: c for c in cm.active(win.spec, fs[-1], ds.shape, cm.reach_of(win.spec, ds, fs[-1]))})
    ed.insert(step, pid)
    show_main(win, step["id"])
    n = [p["id"] for p in win.spec["shots"]].index(step["id"]) + 1
    win.say(f"Step {n}: turn, move or zoom the view, change what is shown, and the movie moves there smoothly from "
            "the part before.", "ok")
    return step["id"]


def settled(win, pid):
    """The share of the step's own picture where its change is over (2026-12-17, stage 2: without a camera flight
    the model's move and the looks change during the step's own picture, so its first frame is not the new one)."""
    part = win.parts_panel.part(pid) if win.spec is not None else None
    st = parts.step_of(part) if part is not None else None
    if st is None:
        return 0.0
    secs = float(part.get("seconds") or parts.STEP_HOLD)
    return min(0.999, (float(st.get("change") or 0.0) + 0.05) / max(secs, 1e-3))


def show_main(win, pid):
    """The playhead at the step's own picture, once its change is over."""
    plan = win.editor.plan
    if plan is None:
        return
    idx = [i for i, f in enumerate(plan.frames) if f.get("part") == pid and f.get("phase") == "main"]
    if idx:
        i = idx[min(len(idx) - 1, int(settled(win, pid) * len(idx)))]
        win.timeline.set_frame(i); win.frame = i; win.req = {"frame": i}; win.do_preview(quick=True)


def _axes(cam):
    c, pos, up = (np.asarray(cam[k], float) for k in ("c", "pos", "up"))
    d = c - pos; d = d / (np.linalg.norm(d) or 1.0)
    up = up - d * float(up @ d); up = up / (np.linalg.norm(up) or 1.0)
    return c, pos, d, up, np.cross(d, up)


def _rot(axis, deg):
    a = np.asarray(axis, float); a = a / (np.linalg.norm(a) or 1.0); t = np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def turned(cam, dx, dy, per_px=0.4, about=None):
    """The camera turned around what it looks at (or the point `about`: then what it looks at turns around it too):
    sideways by dx pixels, up and down by dy."""
    c, pos, d, up, right = _axes(cam)
    R = _rot(right, -dy * per_px) @ _rot(up, -dx * per_px)
    P = c if about is None else np.asarray(about, float)
    out = dict(cam, pos=[float(v) for v in P + R @ (pos - P)], up=[float(v) for v in R @ up])
    if about is not None:
        out["c"] = [float(v) for v in P + R @ (c - P)]
    return out


def panned(cam, dfx, dfy, world_per_height, aspect):
    """The camera and what it looks at moved so the picture follows the mouse by (dfx, dfy) of the frame."""
    c, pos, d, up, right = _axes(cam)
    delta = -right * dfx * aspect * world_per_height + up * dfy * world_per_height
    return dict(cam, c=[float(v) for v in c + delta], pos=[float(v) for v in pos + delta])


def zoomed(cam, factor):
    """Closer by factor (> 1) or further away (< 1)."""
    c, pos, *_ = _axes(cam)
    return dict(cam, pos=[float(v) for v in c + (pos - c) / factor], scale=float(cam["scale"]) / factor)


def put(win, part, cam):
    """The step's camera changed (a drag or the wheel): drawn at once; one Undo step per drag (Navigator.release)."""
    part["step_camera"] = {k: ([round(float(x), 4) for x in v] if isinstance(v, list) else v) for k, v in cam.items()}
    win.req = {"at": {"part": part["id"], "u": settled(win, part["id"])}}  # (the first drag adds the change before it: the frame numbers
    win.do_preview(quick=True); win.editor.changed()   # move, so the step's own picture is asked for, not a number)


def press(nav, part, kind, pos):
    """Navigator.press: a drag on a step moves its camera (turn / pan / zoom), seen at its own picture."""
    win = nav.win
    at_main(win, part)
    from .gui_turn import drag_centre
    nav.drag = dict(kind="step_" + kind, button=None, start=pos, last=pos, f=None, moved=False, depth=None, pushed=True,
                    pid=part["id"], cam0=dict(part["step_camera"]),
                    about=drag_centre(win, None) if kind == "turn" else None)  # (2026-12-18: like ChimeraX, zoomed in)


def move(nav, d, pos):
    win = nav.win; part = win.parts_panel.part(d["pid"])
    if part is None:
        return
    dx, dy = pos.x() - d["start"].x(), pos.y() - d["start"].y()
    if d["kind"] == "step_turn":
        put(win, part, turned(d["cam0"], dx, dy, about=d.get("about")))
    elif d["kind"] == "step_pan":
        img = win.prev.image_px() or (1, 1); ren = win.st.ren
        dist = float(np.linalg.norm(np.asarray(d["cam0"]["pos"], float) - np.asarray(d["cam0"]["c"], float)))
        W, H = ren.shown_size
        put(win, part, panned(d["cam0"], dx / img[0], dy / img[1], ren.world_per_height(dist), W / H))
    else:
        put(win, part, zoomed(d["cam0"], 1.01 ** (-dy)))


def key_turned(cam, dx=0.0, dy=0.0, roll=0.0):
    """The view cube's arrows (2026-12-18): the step's camera turned as gui_turn.key_turn turns a view (dx, dy
    degrees, right and down positive; or roll, counter-clockwise positive), around what it looks at."""
    from . import orient
    c, pos, d, up, right = _axes(cam); back = -d
    M = orient.rotation(back, -roll) if roll else orient.rotation(up, -dx) @ orient.rotation(right, dy)
    dist = float(np.linalg.norm(pos - c))
    return dict(cam, pos=[float(v) for v in c + dist * (M @ back)], up=[float(v) for v in M @ up])


def looking_along(cam, back):
    """The view cube's faces (2026-12-18): the step's camera looking from direction back (what it looks at -> camera)."""
    from . import orient
    c, pos, d, up, _right = _axes(cam); b = np.asarray(back, float); b = b / (np.linalg.norm(b) or 1.0)
    new_up = orient.up_from(b, -d, up)  # (2026-12-23: Top after Front left no up at all, and the movie broke)
    return dict(cam, pos=[float(v) for v in c + float(np.linalg.norm(pos - c)) * b], up=[float(v) for v in new_up])


def kept_at(cam0, cam1, P):
    """cam1 (cam0 turned around what it looks at) moved so that the turn goes around the point P (None: as it is)."""
    if P is None:
        return cam1
    a, b = (np.column_stack([r, u, -d]) for _c, _p, d, u, r in (_axes(cam0), _axes(cam1)))
    c0 = np.asarray(cam0["c"], float); shift = (np.eye(3) - b @ a.T) @ (np.asarray(P, float) - c0)
    return dict(cam1, c=[float(v) for v in np.asarray(cam1["c"], float) + shift],
                pos=[float(v) for v in np.asarray(cam1["pos"], float) + shift])


def at_main(win, part):
    """A turn starts from the step's own picture (not from the flight to it)."""
    plan = win.editor.plan
    if plan is not None and 0 <= win.frame < len(plan.frames) and plan.frames[win.frame].get("phase") != "main":
        show_main(win, part["id"])


def wheel(win, part, factor):
    put(win, part, zoomed(part["step_camera"], factor)); win.editor.record_pending()


# ---- stage 2 (2026-12-17): the model moved, turned or resized in the step on screen

def model_step(win):
    """The step on screen whose model place the box drag and turning write into, or None (then the movie's place)."""
    from .edits import part_locked
    st = here(win)
    return st if st is not None and not part_locked(st) else None


def place_in(win, step, m):
    """Model m's place in the step (its own, else the movie's)."""
    from . import models as M, model_steps as ms
    return ms.places_of(step).get(M.key_of(m)) or ms.movie_place(win.spec, M.key_of(m), win.st.ds.shape)


def put_place(win, step, m, place):
    """Model m's place in the step, as one edit."""
    from . import models as M, model_steps as ms
    p = ms.place_ok(place)
    if p is None:
        return
    d = dict(step.get("model_place") or {}); d[M.key_of(m)] = p
    win.parts_panel.set(step["id"], "model_place", d)
    win.req = {"at": {"part": step["id"], "u": settled(win, step["id"])}}; win.schedule(0)
