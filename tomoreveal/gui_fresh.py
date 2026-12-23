"""A fresh scene (2026-12-13) for clicking or drawing something new: a close-up of an object or of a region you draw,
a close-up of a region of the slice, a box cut drawn on the picture.

Before, those click modes drew on the part at the playhead (with its own hiding, close-up, cuts and camera), and turning
or zooming to find the spot changed that part's view. While such a mode is on, the preview now shows a plain scene of
its own: every structure shown, no part's effects, with a view that starts as the main view (from the top for a slice
region). Dragging, the wheel and keys turn and zoom that view only (it acts like a part with a view of its own, id
`FRESH`); no part and not the main view change, and nothing goes into the undo history. The mode ending puts the
movie's frame back. The modes ask for it with their `fresh` attribute ("scene" or "slice")."""
import copy

FRESH = "__fresh__"
# what a part adds to its frames: none of it shows in the fresh scene
DROP = ("blend", "hand", "lkfrom", "lkq", "lk", "card", "card_fade", "dissolve", "dissolve_to", "clip_t", "clip_hide", "fx", "vis",
        "pop", "om", "om2", "vgo", "ann", "cap_a", "crop", "an", "ax", "ak", "cutq", "cutfrom", "cutm", "ovp", "ovpfrom", "ovpq", "backdrop",
        "each", "mch", "mfx", "mor", "mpl")


def on(win):
    return getattr(win, "fresh", None) is not None


def part_of(win, pid):
    """The part with id pid, or the fresh scene's own view-part for FRESH."""
    if pid == FRESH:
        return getattr(win, "fresh", None)
    return win.parts_panel.part(pid) if pid else None


def _slice_now(win):
    """The slice along Z at the playhead, or the middle of the movie's slices."""
    plan = win.timeline.canvas.plan; f = win.frame
    fr = plan.frames[f] if plan is not None and 0 <= f < len(plan.frames) else None
    if fr is not None and not fr.get("ax") and fr.get("k") is not None:
        return int(fr["k"])
    lo, hi = _z_range(win)
    return (lo + hi) // 2


def _z_range(win):
    nz = win.st.ds.shape[0]; zr = win.spec.get("z_range") or [0, nz - 1]
    return int(zr[0]), int(zr[1])


def start(win, kind, k=None):
    """Show the fresh scene: kind "scene" (every structure on the bottom slice, the main view), "above" (the same,
    straight from above) or "slice" (slice k, or the one at the playhead, alone and from the top)."""
    if win.spec is None or win.st.ds is None:
        return
    v = copy.deepcopy(win.spec["view"])
    if kind == "slice":
        k = _slice_now(win) if k is None else int(k)
        v = dict(tilt=0.0, az=float(v.get("az", 0.0)), zoom=1.0)
    elif kind == "above":  # PLAN-looks 10.4: fills are clicked and drawn seen straight from above
        k = _z_range(win)[0]
        v = dict(tilt=0.0, az=float(v.get("az", 0.0)), zoom=1.0)
    else:
        k = _z_range(win)[0]
    win.fresh = {"id": FRESH, "type": "overview", "view": v, "kind": kind, "k": int(k)}
    win.nav.finish(); win._view_hold = None
    win.req = None; win.prev_timer.stop(); win.do_preview()  # (at once: a frame drawn next is drawn on this picture)


def stop(win):
    if getattr(win, "fresh", None) is None:
        return
    win.fresh = None; win._view_hold = None
    if win.spec is not None:
        win.req = {"frame": win.frame}; win.schedule(0)


def state(win, spec, base):
    """The frame state of the fresh scene, from frame `base` (its size, scale bar and other settings), with no part's
    effects, the scene's slice and the fresh view's camera."""
    from . import cuts as cm
    from .gui_turn import view_pose
    sc = win.fresh
    s = {k: v for k, v in base.items() if k not in DROP}
    s.update(k=sc["k"], reveal=True, slice=1.0, e=0.0, target=None, others="keep", caption="", cut="none" if sc["kind"] == "slice" else "above",
             pose=view_pose(win, sc["view"]))
    s["cuts"] = [c["id"] for c in cm.cuts_of(spec) if not c.get("only_in")]  # (cuts of the whole movie only)
    return s


def note(win):
    return ("A fresh view for drawing: turn and zoom it freely, no part changes. Esc cancels." if on(win) else "")

