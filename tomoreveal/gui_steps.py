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
    step = parts.new_step(base, parts.camera_json(framer(win), fs[-1]["pose"]))
    ed.insert(step, pid)
    show_main(win, step["id"])
    n = [p["id"] for p in win.spec["shots"]].index(step["id"]) + 1
    win.say(f"Step {n}: turn, move or zoom the view, change what is shown, and the movie moves there smoothly from "
            "the part before.", "ok")
    return step["id"]


def show_main(win, pid):
    """The playhead at the first frame of the step's own picture (after its change)."""
    plan = win.editor.plan
    if plan is None:
        return
    for i, f in enumerate(plan.frames):
        if f.get("part") == pid and f.get("phase") == "main":
            win.timeline.set_frame(i); win.frame = i; win.req = {"frame": i}; win.do_preview(quick=True)
            return


def _axes(cam):
    c, pos, up = (np.asarray(cam[k], float) for k in ("c", "pos", "up"))
    d = c - pos; d = d / (np.linalg.norm(d) or 1.0)
    up = up - d * float(up @ d); up = up / (np.linalg.norm(up) or 1.0)
    return c, pos, d, up, np.cross(d, up)


def _rot(axis, deg):
    a = np.asarray(axis, float); a = a / (np.linalg.norm(a) or 1.0); t = np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def turned(cam, dx, dy, per_px=0.4):
    """The camera turned around what it looks at: sideways by dx pixels, up and down by dy."""
    c, pos, d, up, right = _axes(cam)
    R = _rot(right, -dy * per_px) @ _rot(up, -dx * per_px)
    return dict(cam, pos=[float(v) for v in c + R @ (pos - c)], up=[float(v) for v in R @ up])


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
    win.req = {"at": {"part": part["id"], "u": 0.0}}  # (the first drag adds the change before it: the frame numbers
    win.do_preview(quick=True); win.editor.changed()   # move, so the step's own picture is asked for, not a number)


def press(nav, part, kind, pos):
    """Navigator.press: a drag on a step moves its camera (turn / pan / zoom), seen at its own picture."""
    win = nav.win; plan = win.editor.plan
    if plan is not None and 0 <= win.frame < len(plan.frames) and plan.frames[win.frame].get("phase") != "main":
        show_main(win, part["id"])
    nav.drag = dict(kind="step_" + kind, button=None, start=pos, last=pos, f=None, moved=False, depth=None, pushed=True,
                    pid=part["id"], cam0=dict(part["step_camera"]))


def move(nav, d, pos):
    win = nav.win; part = win.parts_panel.part(d["pid"])
    if part is None:
        return
    dx, dy = pos.x() - d["start"].x(), pos.y() - d["start"].y()
    if d["kind"] == "step_turn":
        put(win, part, turned(d["cam0"], dx, dy))
    elif d["kind"] == "step_pan":
        img = win.prev.image_px() or (1, 1); ren = win.st.ren
        dist = float(np.linalg.norm(np.asarray(d["cam0"]["pos"], float) - np.asarray(d["cam0"]["c"], float)))
        W, H = ren.shown_size
        put(win, part, panned(d["cam0"], dx / img[0], dy / img[1], ren.world_per_height(dist), W / H))
    else:
        put(win, part, zoomed(d["cam0"], 1.01 ** (-dy)))


def wheel(win, part, factor):
    put(win, part, zoomed(part["step_camera"], factor)); win.editor.record_pending()
