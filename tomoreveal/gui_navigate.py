"""Moving around in the preview (plan 3.5 phase 1B): rotate, move (pan), zoom towards the mouse, centre on a point,
keys, a right-click menu, and a short history of view changes of its own.

The preview shows a frame of the movie, so moving the view changes the main view (or the view of the selected
"View from here" part), as dragging always did. Moving the view sideways sets the view's `pan`: the offset of the
rotation centre from the middle of what the view frames.
"""
import time

import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import edits, gui_ownview as ow, parts, gui_steps as gs, gui_turn as gt, orient, storyboard as sb

CLICK_PX = 4          # a right press that moves less than this is a click (menu), more is a drag (move the view)
HISTORY = 20          # view changes kept for nav.undo (3.7: the window's Undo is the one history of every change)
GLIDE = 0.4           # seconds of the glide to a new rotation centre
EASE = 0.15           # seconds over which wheel and key moves are applied
MARKER_FADE = 0.5     # seconds the rotation-centre marker stays after a drag
HELP = ("Left drag: rotate · Right drag: move · Wheel: zoom · Right click: menu\n"
        "Left drag near the edge of the picture: roll · While dragging, hold X, Y or Z: turn around that axis only,\n"
        "R: roll only, Ctrl: 15° steps · Middle drag or Shift + left drag: move · Ctrl + right drag: zoom smoothly\n"
        "Double-click a structure: turn around that point (C: the middle of the segmentation again)\n"
        "Keys (click the preview first): arrows move, Shift + arrows turn 15°, Ctrl + Shift + ← / →: roll 15°,\n"
        "+ and − zoom, F fits everything (a close-up: its objects), Home goes back to the main view; on a step or a\nclose-up they change its own view,\n"
        "1 / 3 / 7: front / side / top view, Ctrl + 1 / 3 / 7: back / other side / bottom, 5: from the other side")
HINT = "Left drag: rotate · Right drag: move · Wheel: zoom · Right click: menu"


_NOW = object()  # (the target is taken from the playhead now)


def exec_menu(menu, pos):
    """Show a menu (tests replace this so nothing waits for a click)."""
    from .gui_widgets import run_menu
    run_menu(menu, pos)


def _lerp_view(a, b, u):
    out = dict(b)
    for k in ("tilt", "zoom"):
        if k in a and k in b:
            out[k] = a[k] + (b[k] - a[k]) * u if k == "tilt" else a[k] * (b[k] / a[k]) ** u
    if "az" in a and "az" in b:
        d = ((b["az"] - a["az"] + 180.0) % 360.0) - 180.0; out["az"] = ((a["az"] + d * u + 180.0) % 360.0) - 180.0
    pa, pb = np.asarray(a.get("pan") or [0, 0, 0], float), np.asarray(b.get("pan") or [0, 0, 0], float)
    out["pan"] = [float(v) for v in pa + (pb - pa) * u]
    if a.get("rot") is not None and b.get("rot") is not None:  # free rotation: the short way round
        from .orient import slerp, stored
        out["rot"] = stored(slerp(a["rot"], b["rot"], u))
    return out


class Navigator:
    def __init__(self, win):
        self.win = win; self.history, self.future = [], []; self._last_push = 0.0
        self.drag = None; self.marker_until = 0.0; self.marker_on = False
        self.anim = QtC.QTimer(win); self.anim.setInterval(30); self.anim.timeout.connect(self._step); self._anim = None
        self.fade = QtC.QTimer(win); self.fade.setInterval(50); self.fade.timeout.connect(self._fade_step)  # (both end with the window)

    # ---- settings ----
    @property
    def swapped(self):
        return self.win.settings.value("nav/swap_buttons", False, type=bool)

    @property
    def wheel_sign(self):
        return -1.0 if self.win.settings.value("nav/invert_wheel", False, type=bool) else 1.0

    # ---- the view being changed ----
    def ready(self):
        w = self.win
        return bool(w.spec) and w.gen is None and not w.busy and w.st.ren is not None

    def target(self):
        """Whose view a change starts on: the id of the part whose own view is on screen, or None for the main view."""
        part = self.win.view_part()
        return part["id"] if part else None

    def closeup_here(self):
        """The close-up on screen when a zoom would change the main view instead (its own zoom is in its settings)."""
        part = self.win.view_source()
        return part if part is not None and part["type"] == "focus" and self.target() is None else None

    def refuse_zoom(self, factor=None):
        """In a close-up the mouse and keys never zoom the main view (that jumped back to it): 2026-12-16, they zoom
        the close-up itself (its Zoom box) when a factor is given; else say where its zoom is set. True when taken."""
        part = self.closeup_here()
        if part is None:
            return False
        if factor is not None and not edits.view_locked(part):
            gt.zoom_closeup(self.win, part, factor); return True
        w = self.win; n = w.spec["shots"].index(part) + 1; pid = part["id"]

        def open_it():
            w.show_step(w.STEP_MOVIE); w.select_part(pid)
        w.say(f"You can't zoom here: the view of part {n} is locked. Unlock the part in its settings first.", None, ("Open settings", open_it))
        return True

    def _part(self, target):
        """The part of a target, or None when it is gone, locked or has no view of its own (or the target is the main view)."""
        from .gui_fresh import part_of
        p = part_of(self.win, target)
        return p if p is not None and p.get("view") and not edits.view_locked(p) else None

    def view(self, target=_NOW):
        target = self.target() if target is _NOW else target; part = self._part(target)
        v = dict(part["view"] if part else self.win.spec["view"])
        v.setdefault("zoom", 1.0); v["pan"] = list(v.get("pan") or [0.0, 0.0, 0.0])
        return v

    def apply(self, v, quick=True, target=_NOW):
        w = self.win
        if target is _NOW:
            if w.locked_part():  # a part with a locked view (3.5): nothing moves it
                self._anim = None; return
            target = self.target()
        part = self._part(target)
        if target and part is None:  # gone or locked since
            self._anim = None; return
        if target == self.target():  # the view on screen is changed: it is shown itself (not turned by a rock or spin)
            w.hold_view(part)
        pan = [float(x) for x in v.get("pan") or [0, 0, 0]]
        target = part["view"] if part else w.spec["view"]
        if any(abs(x) > 1e-9 for x in pan):
            target["pan"] = pan
        else:
            target.pop("pan", None)
        if gt.set_point(v) is not None:  # free rotation: a turning centre of its own
            target["pivot"] = [float(x) for x in v["pivot"]]
        else:
            target.pop("pivot", None)
        free = v.get("rot")  # free rotation: the orientation itself; its tilt and az are only the nearest numbers
        kw = dict(tilt=float(v["tilt"]) if free else min(180.0, max(0.0, float(v["tilt"]))),
                  az=((float(v["az"]) + 180.0) % 360.0) - 180.0, zoom=min(8.0, max(0.3, float(v["zoom"]))), rot=free)
        if part:
            w.set_part_view(part, quick=quick, **kw)
        else:
            w.set_view(quick=quick, **kw)

    def push(self, force=False):
        """Remember the view before a change, with whose view it is (a burst of wheel steps on one view counts once)."""
        now = time.monotonic(); t = self.target()
        if not force and now - self._last_push < 0.6 and self.history and self.history[-1][0] == t:
            self._last_push = now; return
        self._last_push = now
        e = (t, self.view(t))
        if not self.history or self.history[-1] != e:
            self.history.append(e); del self.history[:-HISTORY]
        self.future.clear()

    def _back(self, src, dst):
        """One step of undo (src = history) or redo: to the view it belongs to, which is then shown. Steps of parts that
        are gone, locked or have no view of their own any more are skipped. Not while a movie is made or data loads."""
        if not self.ready():
            return
        self.finish()
        while src:
            t, v = src.pop()
            if t is None or self._part(t) is not None:
                dst.append((t, self.view(t))); self.apply(v, quick=False, target=t); self._last_push = 0.0
                w = self.win
                if t is not None:
                    w.req = {"at": {"part": t, "u": 0.5}}
                elif w._main_view_hidden():
                    w.req = w._main_req()
                w.schedule(0); return

    def undo(self):
        self._back(self.history, self.future)

    def redo(self):
        self._back(self.future, self.history)

    def forget(self):
        """New or Open: the view history was of another project."""
        self.history.clear(); self.future.clear(); self._anim = None; self.anim.stop()

    # ---- smooth moves ----
    def glide(self, target, seconds=EASE):
        if self._anim is None and self.win.locked_part():  # (2026-12-23: a locked part's cube and keys moved the main view)
            return
        from .gui_motion import less_motion
        if less_motion():  # 3.7 (View > Less motion): the view jumps
            seconds = 0
        who = self.target() if self._anim is None else self._anim["target"]  # the view it started on
        start = self.view(who) if self._anim is None else self._anim["now"]
        P = getattr(self, "_turn_about", None) if self._anim is None else None; self._turn_about = None
        fa, fb = gt.filled(gt.framer(self.win), start, target)  # free rotation: a glide with a free view takes the short way
        self._anim = dict(a=start, b=target, fa=fa, fb=fb, t0=time.monotonic(), T=max(1e-3, seconds), now=start, target=who, about=P)
        if seconds <= 0:
            self._anim = None; self.apply(target, quick=False, target=who); return
        self.anim.start()

    def finish(self):
        """End a running glide at once, at its end view."""
        a, self._anim = self._anim, None
        if a is not None:
            self.anim.stop(); self.apply(a["b"], quick=False, target=a["target"])

    def _step(self):
        a = self._anim
        if a is None:
            self.anim.stop(); return
        u = min(1.0, (time.monotonic() - a["t0"]) / a["T"]); q = u * u * (3 - 2 * u)
        a["now"] = _lerp_view(a.get("fa", a["a"]), a.get("fb", a["b"]), q)
        if a.get("about") is not None:  # (the point turned around stays put on the way too)
            a["now"] = gt.about(self.win, a["a"], a["now"], a["about"])
        if u >= 1.0:
            self.anim.stop(); self._anim = None; self.apply(a["b"], quick=False, target=a["target"])
        else:
            self.apply(a["now"], quick=True, target=a["target"])

    def target_view(self):
        """The view a running glide is heading for (so quick wheel steps add up), else the view now."""
        return dict(self._anim["b"]) if self._anim else self.view()

    # ---- geometry ----
    def pan_by(self, v, dfx, dfy, depth=None):
        """Move the view so the scene follows the mouse by (dfx, dfy) fractions of the frame."""
        ren = self.win.st.ren; pos, foc, right, up, d = ren.camera_frame()
        D = float((foc - pos) @ d) if depth is None else depth
        wph = ren.world_per_height(D); W, H = ren.shown_size
        delta = -right * dfx * (W / H) * wph + up * dfy * wph
        v = dict(v); v["pan"] = [float(a + b) for a, b in zip(v.get("pan") or [0, 0, 0], delta)]
        return v

    def zoom_at(self, v, factor, f=None):
        """Zoom by factor, keeping the point under f (fractions) where it is."""
        ren = self.win.st.ren; v = dict(v)
        z = min(8.0, max(0.3, float(v.get("zoom", 1.0)) * factor)); factor = z / float(v.get("zoom", 1.0)); v["zoom"] = z
        if f is not None and abs(factor - 1) > 1e-9:
            P, _ = ren.point_under(*f, fast=True); _, c, _, _, _ = ren.camera_frame()
            c2 = P + (c - P) / factor
            v["pan"] = [float(a + b) for a, b in zip(v.get("pan") or [0, 0, 0], c2 - c)]
        return v

    def centre_on(self, P):
        _, c, _, _, _ = self.win.st.ren.camera_frame(); v = self.view()
        v["pan"] = [float(a + b) for a, b in zip(v["pan"], np.asarray(P, float) - c)]
        return v

    def fit_box(self, lo, hi):
        v = self.view(); z, pan = sb.view_framing(self.win.spec_for(), self.win.st.ds.shape, lo, hi, v["tilt"], v["az"], rot=orient.view_rot(v))
        v["zoom"], v["pan"] = z, pan
        return v

    # ---- mouse (called by the preview) ----
    def press(self, f, button, mods, pos):
        if not self.ready():
            return False
        if getattr(self.win, "model_turn", None) and button == QtC.Qt.LeftButton:  # 2026-12-13: a drag turns the model
            self.drag = dict(kind="model", button=button, start=pos, last=pos, f=f, moved=False, depth=None, pushed=True)
            return True
        from . import gui_steps
        step = gui_steps.here(self.win)
        rot = button == QtC.Qt.LeftButton and not (mods & QtC.Qt.ShiftModifier)
        if step is not None and button in (QtC.Qt.LeftButton, QtC.Qt.RightButton, QtC.Qt.MiddleButton):  # 2026-12-17: a
            if self.swapped and button != QtC.Qt.MiddleButton and not (mods & QtC.Qt.ShiftModifier):  # step's own camera
                rot = button == QtC.Qt.RightButton
            zoom = button == QtC.Qt.RightButton and bool(mods & QtC.Qt.ControlModifier)
            gui_steps.press(self, step, "zoom" if zoom else "turn" if rot else "pan", pos)
            self.drag["button"] = button; self.drag["f"] = f
            return True
        if self.swapped and button in (QtC.Qt.LeftButton, QtC.Qt.RightButton) and not (mods & QtC.Qt.ShiftModifier):
            rot = button == QtC.Qt.RightButton
        kind = "rotate" if rot else "pan"
        if button == QtC.Qt.RightButton and mods & QtC.Qt.ControlModifier:
            kind = "zoom"
            if self.closeup_here() is not None and not edits.view_locked(self.closeup_here()):
                kind = "closeup_zoom"
            elif self.refuse_zoom():
                return True
        if kind == "pan" and self.closeup_here() is not None:  # 2026-12-17: a pan in a close-up (or a Hold going on
            cu = self.closeup_here()                            # with it) moves the close-up, not the main view
            if edits.view_locked(cu):
                self.win.say("The view of this close-up is locked. Unlock the part in its settings (Movie step) first.", "err")
                return True
            kind = "closeup_pan"
        depth = None
        if kind in ("pan", "closeup_pan") and f is not None:  # pan speed matches the mouse at the depth of the point grabbed
            ren = self.win.st.ren; P, _ = ren.point_under(*f, fast=True); cpos, _, _, _, d = ren.camera_frame(); depth = float((P - cpos) @ d)
        self.drag = dict(kind=kind, button=button, start=pos, last=pos, f=f, moved=False, depth=depth, pushed=False)
        self.last_turn = kind == "rotate"
        if kind == "rotate":  # free rotation: near the edge a drag rolls; X / Y / Z / R held choose one axis
            self.drag["how"] = self.held or ("roll" if gt.edge_roll(self.win.prev, pos)[0] else None)
            self.win.prev.update()
        return True

    def move(self, f, pos):
        d = self.drag
        if d is None:
            return
        if not d["moved"] and (pos - d["start"]).manhattanLength() <= CLICK_PX:
            return
        d["moved"] = True
        if d["kind"].startswith("step_"):
            from .gui_steps import move
            move(self, d, pos); d["last"] = pos
            return
        if d["kind"] == "model":
            from .gui_models import turn_drag
            turn_drag(self.win, d, pos.x() - d["start"].x(), pos.y() - d["start"].y()); d["last"] = pos
            return
        if not d["pushed"]:
            self.push(force=True); d["pushed"] = True; self.marker_on = True
        img = self.win.prev.image_px() or (1, 1)
        if d["kind"] == "rotate":
            how = d.get("how")
            roll = gt.swept(self.win.prev, d["start"], pos) if how == "roll" else 0.0
            self.win.on_drag(pos.x() - d["start"].x(), pos.y() - d["start"].y(), how=how, roll=roll)
        elif d["kind"] == "pan":
            dl = pos - d["last"]
            self.apply(self.pan_by(self.view(), dl.x() / img[0], dl.y() / img[1], d["depth"]))
        elif d["kind"] == "closeup_pan":
            cu = self.closeup_here()
            if cu is not None:
                dl = pos - d["last"]; ren = self.win.st.ren; _, foc, right, up, dd = ren.camera_frame()
                cpos = ren.camera_frame()[0]; D = float((foc - cpos) @ dd) if d["depth"] is None else d["depth"]
                wph = ren.world_per_height(D); W, H = ren.shown_size
                gt.pan_closeup(self.win, cu, -right * dl.x() / img[0] * (W / H) * wph + up * dl.y() / img[1] * wph)
        elif d["kind"] == "closeup_zoom":
            cu = self.closeup_here()
            if cu is not None:
                gt.zoom_closeup(self.win, cu, 1.01 ** (-(pos - d["last"]).y()))
        else:  # Ctrl + right drag: zoom smoothly (up = closer)
            dl = pos - d["last"]
            self.apply(self.zoom_at(self.view(), 1.01 ** (-dl.y())))
        d["last"] = pos

    def release(self, f, global_pos):
        d, self.drag = self.drag, None
        if d is None:
            return
        self.win.prev.update()  # (the roll ring goes)
        if d["kind"] == "model":
            from .gui_models import turn_done
            turn_done(self.win, d); return
        if d["kind"].startswith("step_") and d["moved"]:
            from .gui_steps import settled
            self.win.req = {"at": {"part": d["pid"], "u": settled(self.win, d["pid"])}}; self.win.schedule(0)
            self.win.editor.record_pending()
            return
        self.last_turn = d["kind"] == "rotate" and d["moved"]  # (the box outline fades after a turn only)
        if d["moved"]:
            if d["kind"] == "rotate":
                self.win.on_release()
            else:
                self.win.schedule(0)
            self.win.editor.record_pending()  # one drag = one undo step, at once (a quick next drag is a step of its own)
            self.marker_until = time.monotonic() + MARKER_FADE; self.fade.start()
            return
        if d["button"] == QtC.Qt.RightButton:
            self.menu(f, global_pos)
        elif d["button"] == QtC.Qt.LeftButton and f is not None:
            self.win.on_click(*f)

    def wheel(self, delta, f, mods=QtC.Qt.NoModifier):
        if not self.ready() or not delta:
            return
        pp = self.win.path_point
        if pp and pp[0] == self.win.selected_part and mods & (QtC.Qt.ControlModifier | QtC.Qt.AltModifier):  # the selected path point
            panel = self.win.point_panel
            if mods & QtC.Qt.ControlModifier:
                panel.zoom.setValue(panel.zoom.value() + int(40 * delta / 120))
            else:
                panel.fov.setValue(panel.fov.value() - int(2 * delta / 120))
            panel._commit(); return
        from . import gui_steps
        step = gui_steps.here(self.win)
        if step is not None:  # 2026-12-17: a step's own camera comes closer
            gui_steps.wheel(self.win, step, 1.15 ** (self.wheel_sign * delta / 120.0)); return
        if self.refuse_zoom(1.15 ** (self.wheel_sign * delta / 120.0)):
            return
        self.push()
        self.glide(self.zoom_at(self.target_view(), 1.15 ** (self.wheel_sign * delta / 120.0), f))

    def double(self, f, alt=False):
        """Double-click a structure: turn around that point (it comes to the middle of the picture). The slice never
        sets the centre, unless Alt is held: then the point on the slice, at the middle of the kept slices' height."""
        if not self.ready() or f is None:
            return
        hit = self.win.st.ren.pick(*f)
        if hit is not None:
            self.set_pivot(np.asarray(hit[1], float), centre=True); return
        if alt:
            P = self.win.st.ren.pick_point(*f)
            if P is not None:
                lo, hi = sb.main_box(self.win.spec_for(), self.win.st.ds.shape)
                P = np.asarray(P, float); P[2] = (float(lo[2]) + float(hi[2])) / 2
                self.set_pivot(P, centre=True)

    # ---- the rotation-centre marker (preview only) ----
    def marker(self):
        """(fractions of the frame, opacity 0..1) of the rotation centre while dragging and shortly after, or None."""
        if self.drag is not None and self.drag["moved"]:
            a = 1.0
        else:
            left = self.marker_until - time.monotonic()
            if left <= 0:
                return None
            a = left / MARKER_FADE
        ren = self.win.st.ren
        if ren is None:
            return None
        if gt.pivot_mode(self.win.spec) == "picture":
            return (0.5, 0.5), a  # (the focal point is the middle of the picture)
        f, ok = gt.on_picture(self.win, self.pivot_point())  # free rotation: the turning centre, wherever it is in the picture
        return (f, a) if ok and -0.05 <= f[0] <= 1.05 and -0.05 <= f[1] <= 1.05 else None

    def _fade_step(self):
        self.win.prev.update()
        if time.monotonic() > self.marker_until:
            self.fade.stop()

    # ---- keys ----
    held = None  # free rotation: "x" / "y" / "z" / "roll" while that key is held
    last_turn = False  # the last drag turned the view (the box outline shows while it fades)

    def hold(self, how):
        """X / Y / Z / R pressed or let go: a drag going on starts again from where it is, with the new choice."""
        if how == self.held:
            return
        self.held = how; d = self.drag
        cube = getattr(self.win, "view_cube", None)
        if cube is not None:
            cube.update()  # (the held axis lights up)
        if d is not None and d["kind"] == "rotate":
            d["how"] = how or ("roll" if gt.edge_roll(self.win.prev, d["start"])[0] else None)
            d["start"] = d["last"]; self.win._drag0 = None; self.win.prev.update()

    def key_up(self, e):
        if e.isAutoRepeat() or e.key() not in gt.AXES:
            return False
        if gt.AXES[e.key()] == self.held:
            self.hold(None)
        return self.drag is not None

    def key(self, e):
        if not self.ready():
            return False
        k, mods = e.key(), e.modifiers(); shift = bool(mods & QtC.Qt.ShiftModifier); ctrl = bool(mods & QtC.Qt.ControlModifier)
        from .gui_points import key as point_key
        if point_key(self.win, e):  # PLAN-3.7 9.3: P, U, Delete while a path's points are edited
            return True
        if k in gt.AXES and not (mods & (QtC.Qt.ControlModifier | QtC.Qt.AltModifier | QtC.Qt.MetaModifier)):
            if not e.isAutoRepeat():
                self.hold(gt.AXES[k])
            return self.drag is not None  # (only while dragging: the letters stay free otherwise)
        own = ow.here(self.win)  # 2026-12-23: a step or a close-up on screen: its own view, not the movie's main view
        if own is not None and self._own_key(own, k, shift, ctrl):
            return True
        v = self.target_view()
        arrows = {QtC.Qt.Key_Left: (-1, 0), QtC.Qt.Key_Right: (1, 0), QtC.Qt.Key_Up: (0, -1), QtC.Qt.Key_Down: (0, 1)}
        if k in arrows:
            dx, dy = arrows[k]; self.push()
            fr, vm = gt.framer(self.win), gt.mode(self.win.spec)
            if shift and ctrl:
                if not dx:
                    return False
                v = self.around(v, gt.key_turn(fr, v, roll=-gt.SNAP * dx, view_mode=vm))  # → turns the picture clockwise
            elif shift:
                v = self.around(v, gt.key_turn(fr, v, gt.SNAP * dx, gt.SNAP * dy, view_mode=vm))
            else:
                v = self.pan_by(v, -0.05 * dx * self.win.st.ren.shown_size[1] / self.win.st.ren.shown_size[0], -0.05 * dy)
            self.glide(v); return True
        if k in (QtC.Qt.Key_Plus, QtC.Qt.Key_Equal, QtC.Qt.Key_Minus, QtC.Qt.Key_Underscore):
            if self.refuse_zoom(1.25 if k in (QtC.Qt.Key_Plus, QtC.Qt.Key_Equal) else 0.8):
                return True
            self.push(); self.glide(self.zoom_at(v, 1.25 if k in (QtC.Qt.Key_Plus, QtC.Qt.Key_Equal) else 0.8)); return True
        if k == QtC.Qt.Key_F:
            self.push(force=True); self.glide(self.fit_selected(), GLIDE); return True
        if k == QtC.Qt.Key_Home:
            self.push(force=True); self.glide(self.home(), GLIDE); return True
        if k in (QtC.Qt.Key_1, QtC.Qt.Key_3, QtC.Qt.Key_7):
            i = (QtC.Qt.Key_1, QtC.Qt.Key_3, QtC.Qt.Key_7).index(k)
            where = (("back", "other side", "bottom") if ctrl else ("front", "side", "top"))[i]
            self.push(force=True); self.glide(self.look(where), GLIDE)
            return True
        if k == QtC.Qt.Key_C and not (mods & (QtC.Qt.ControlModifier | QtC.Qt.AltModifier | QtC.Qt.MetaModifier)):
            self.reset_pivot(); return True
        if k == QtC.Qt.Key_5:
            v = self.target_view(); self.push(force=True); self.glide(self.around(v, gt.half_turn(gt.framer(self.win), v, gt.mode(self.win.spec))), GLIDE)
            return True
        return False

    def _own_key(self, part, k, shift, ctrl):
        """The view keys on a step or a close-up (gui_ownview). True when the key was used."""
        arrows = {QtC.Qt.Key_Left: (-1, 0), QtC.Qt.Key_Right: (1, 0), QtC.Qt.Key_Up: (0, -1), QtC.Qt.Key_Down: (0, 1)}
        vm = gt.mode(self.win.spec)
        if k in arrows:
            dx, dy = arrows[k]
            if shift and ctrl:
                if dx:
                    ow.turn(self.win, part, lambda fr, v: gt.key_turn(fr, v, roll=-gt.SNAP * dx, view_mode=vm))
                return bool(dx)
            if shift:
                ow.turn(self.win, part, lambda fr, v: gt.key_turn(fr, v, gt.SNAP * dx, gt.SNAP * dy, view_mode=vm))
            else:
                w, h = self.win.st.ren.shown_size
                ow.shift(self.win, part, self.pan_by({}, -0.05 * dx * h / w, -0.05 * dy)["pan"])
        elif k in (QtC.Qt.Key_Plus, QtC.Qt.Key_Equal, QtC.Qt.Key_Minus, QtC.Qt.Key_Underscore):
            ow.zoom(self.win, part, 1.25 if k in (QtC.Qt.Key_Plus, QtC.Qt.Key_Equal) else 0.8)
        elif k in (QtC.Qt.Key_F, QtC.Qt.Key_Home):
            ow.reset(self.win, part, angle=k == QtC.Qt.Key_Home)
        elif k in (QtC.Qt.Key_1, QtC.Qt.Key_3, QtC.Qt.Key_7):
            i = (QtC.Qt.Key_1, QtC.Qt.Key_3, QtC.Qt.Key_7).index(k)
            self.look_at((("back", "other side", "bottom") if ctrl else ("front", "side", "top"))[i])
        elif k == QtC.Qt.Key_5:
            ow.turn(self.win, part, lambda fr, v: gt.half_turn(fr, v, vm))
        else:
            return False
        return True

    def look_at(self, where):
        """Look from: the view on screen, or the step's or close-up's own."""
        own = ow.here(self.win)
        if own is not None:
            ow.turn(self.win, own, lambda fr, v: gt.look_from(v, where)); return
        self.push(force=True); self.glide(self.look(where), GLIDE)

    def fit_shown(self, lo, hi):
        """The box lo..hi fills the picture (the step's or close-up's own view, when one is on screen)."""
        own = ow.here(self.win)
        if own is not None:
            ow.fit(self.win, own, lo, hi); return
        self.push(force=True); self.glide(self.fit_box(lo, hi), GLIDE)

    def centre_here(self, P):
        own = ow.here(self.win)
        if own is not None:
            ow.centre(self.win, own, P); return
        self.push(force=True); self.glide(self.centre_on(P), GLIDE)

    def look(self, where):
        """The view from the top, front, side, bottom, back or other side (free rotation: exact, 90° side views)."""
        v = self.view()
        return self.around(v, gt.look_from(v, where))

    # ---- the turning centre (free rotation Phase 3) ----
    def around(self, v0, v1):
        """v1 (v0 turned) moved so that the turn goes around the turning centre (the view itself is shown meanwhile)."""
        self.win.hold_view(self._part(self.target()))
        self._turn_about = P = self.turn_point(v0)
        return gt.about(self.win, v0, v1, P)

    def turn_point(self, v):
        """What the keys and the view cube turn around: as a drag does (2026-12-23: zoomed in on a model, they turned
        around the middle of everything, so the model left the picture)."""
        P = gt.pivot_of(self.win, v)
        return P if gt.set_point(v) is not None or self._anim is not None else gt.drag_centre(self.win, P)

    def pivot_point(self, target=_NOW):
        """The point the view on screen turns around (voxels)."""
        return gt.pivot_of(self.win, self.view(target))

    def set_pivot(self, P, centre=False):
        """A point I set: the view turns around P from now on (centre: also glide it to the middle of the picture)."""
        if not self.ready():
            return
        own = ow.here(self.win)
        if own is not None:  # (a step or a close-up turns around the middle of its own picture)
            if P is not None:
                ow.centre(self.win, own, P); self.win.say("This point is in the middle now, and the view turns around it.")
            return
        t = self.target(); part = self._part(t)
        if t and part is None:
            return
        self.finish(); self.win.editor.record_pending()  # (a change still waiting is a step of its own)
        self.push(force=True); v = dict(self.view())
        if P is None:
            v.pop("pivot", None)
        else:
            v["pivot"] = [float(x) for x in P]
        if centre and P is not None:
            _, c, _, _, _ = self.win.st.ren.camera_frame()
            v["pan"] = [float(a + b) for a, b in zip(v["pan"], np.asarray(P, float) - c)]
            self.glide(v, GLIDE)
        else:
            self.apply(v, quick=False)
        self.win.editor.record_pending(); self.win.prev.update()
        cube = getattr(self.win, "view_cube", None)
        if cube is not None:
            cube.place()  # (3.13: shows or hides Back to the middle)
        if P is None:
            self.win.say("The view turns around the middle of the segmentation again.", "ok")
        else:
            self.win.say("The view now turns around this point.", None, ("Back to the middle", self.reset_pivot))

    def turn_by(self, dx=0.0, dy=0.0, roll=0.0):
        """Turn the view on screen as a drag of dx, dy degrees would (or roll, counter-clockwise positive), gliding."""
        if not self.ready() or self._turn_own(lambda fr, v: gt.key_turn(fr, v, dx, dy, roll, view_mode="free" if roll else gt.mode(self.win.spec)),
                                              lambda cam: gs.key_turned(cam, dx, dy, roll)):
            return
        v = self.target_view(); fr = gt.framer(self.win)
        self.push(force=True)
        self.glide(self.around(v, gt.key_turn(fr, v, dx, dy, roll, view_mode="free" if roll else gt.mode(self.win.spec))), GLIDE)

    def _turn_own(self, closeup_turn, step_turn):
        """2026-12-18 (the user: the view cube turned the whole movie): on a step or a close-up the view cube turns
        that part's own view (one Undo step), as a drag does. True when it did."""
        win = self.win
        st = gs.here(win)
        if st is not None:
            gs.at_main(win, st); cam = dict(st["step_camera"]); P = gt.drag_centre(win, None)
            gs.put(win, st, gs.kept_at(cam, step_turn(cam), P)); win.editor.record_pending(); return True
        cu = gt.closeup_part(win) if win.view_part() is None else None
        if cu is not None:
            t = gt.CloseupTurn(win, cu); t.show(closeup_turn(t.fr, t.v0)); win.editor.record_pending()
            win.schedule(0); win.parts_panel.sync(); return True
        return False

    def look_along(self, back):
        """Look from the direction back (centre -> camera); a view from the top or bottom keeps its turn in the picture."""
        from . import orient
        b = np.asarray(back, float); b = b / np.linalg.norm(b)
        def own(fr, v):
            return gt.free_view(fr, v, orient.from_axes(b, orient.up_from(b, *orient.axes(gt.rot_of(fr, v)))))
        if not self.ready() or self._turn_own(own, lambda cam: gs.looking_along(cam, b)):
            return
        v = self.target_view(); fr = gt.framer(self.win)
        up = orient.up_from(b, *orient.axes(gt.rot_of(fr, v)))
        self.push(force=True); self.glide(self.around(v, gt.free_view(fr, v, orient.from_axes(b, up))), GLIDE)

    def reset_pivot(self):
        """C: turn around the middle of the segmentation again."""
        if gt.set_point(self.view()) is not None:
            self.set_pivot(None)

    def straighten(self):
        """View ▸ Straighten: the tomogram's Z up or down the screen again (or straight at the viewer)."""
        own = ow.here(self.win) if self.ready() else None
        if own is not None:
            ow.turn(self.win, own, gt.straightened)
        elif self.ready():
            v = self.view(); self.push(force=True); self.glide(self.around(v, gt.straightened(gt.framer(self.win), v)), GLIDE)

    def home(self):
        """Back to the main view (for a "View from here" part: the main view's values)."""
        part = self.win.view_part(); v = self.view()
        if part:
            m = self.win.spec["view"]
            v.update(tilt=float(m["tilt"]), az=float(m["az"]), zoom=float(m.get("zoom", 1.0)), pan=list(m.get("pan") or [0, 0, 0]))
            v.pop("rot", None)
            if m.get("rot") is not None:
                v["rot"] = list(m["rot"])
        else:
            v.update(zoom=1.0, pan=[0.0, 0.0, 0.0])
        return v

    def fit_selected(self):
        """F: the structures of the selected close-up, or everything."""
        w = self.win; part = w.parts_panel.part(w.selected_part) if w.selected_part else None
        if part and part.get("type") == "focus":
            try:
                lo, hi = sb.focus_box(part, w.st.ds)
                return self.fit_box(lo, hi)
            except (KeyError, IndexError, TypeError, ValueError):
                pass
        v = self.view(); v.update(zoom=1.0, pan=[0.0, 0.0, 0.0])
        return v

    # ---- the right-click menu ----
    def menu(self, f, global_pos):
        w = self.win
        if not self.ready():
            return
        m = QtW.QMenu(w); ren = w.st.ren
        P = ren.pick_point(*f) if f is not None else None
        hit = None
        if f is not None and w.st.has_segmentation:
            try:
                hit = w.st.pick_at(w.spec_for(), f[0], f[1])
            except Exception:
                hit = None
            if hit is not None and not hit.get("found"):
                hit = None

        def act(text, fn, enabled=True, tip=None):
            a = m.addAction(text, fn); a.setEnabled(bool(enabled))
            if tip:
                a.setToolTip(tip)
            return a
        act("Centre here", lambda: self.centre_here(P), P is not None)
        lk = m.addMenu("Look from")
        for t, where in (("above", "top"), ("the side", "side"), ("the front", "front"), ("below", "bottom"),
                         ("the back", "back"), ("the other side", "other side")):
            lk.addAction(t, lambda where=where: self.look_at(where))
        act("Reset the centre\tC", self.reset_pivot, gt.set_point(self.view()) is not None and ow.here(w) is None,
            "Turn around the middle of the segmentation again")
        act("Straighten", self.straighten, True, "Turn the view so the tomogram's Z points up the screen again, "
            "changing the direction you look from as little as needed")
        if ow.here(w) is not None:
            act("Fit everything", lambda: self.fit_shown(*sb.main_box(w.spec_for(), w.st.ds.shape)))
        else:
            act("Fit everything", lambda: (self.push(force=True), self.glide(self.home() if not w.view_part() else dict(self.view(), zoom=1.0, pan=[0, 0, 0]), GLIDE)))
        cb = sb.clip_box(w.spec_for(), w.st.ds.shape)
        act("Fit the clip box", lambda: self.fit_shown(np.array(cb[0], float), np.array(cb[1], float)),
            cb is not None)
        if hit is not None:
            m.addSeparator(); key = hit["class"]; name = hit.get("name", "structure")
            lo_hi = None
            try:
                lo_hi = w.st.ds.target_box({"class": key, "component": hit.get("component")} if hit.get("component") is not None else {"class": key})
            except (KeyError, IndexError, TypeError, ValueError):
                pass
            act(f"Zoom to this {name} object" if hit.get("component") is not None else f"Zoom to {name}",
                lambda: self.fit_shown(*lo_hi), lo_hi is not None)
            act(f"Rotate around this {name}" if hit.get("component") is not None else f"Rotate around {name}",
                lambda: self.set_pivot((np.asarray(lo_hi[0], float) + np.asarray(lo_hi[1], float)) / 2, centre=True),
                lo_hi is not None, "Make the middle of this the turning centre: dragging, spins and rocks then turn around it")
            act("Turn around here", lambda: self.set_pivot(P, centre=False), P is not None,
                "Turn the view around this point of the structure (C goes back to the middle of the segmentation)")
            act(f"Hide {name}", lambda: self.set_shown(key, False))
            selp = w.parts_panel.part(w.selected_part) if w.selected_part else None
            if selp is not None:  # 3.6: hidden in the selected part only, faded at its edges
                from .gui_visibility import set_hidden
                act(f"Hide {name} in this part", lambda: set_hidden(w, selp["id"], key, True), True,
                    "Hide it in the part selected on the timeline only (the eye in the Structures step shows it again)")
            act(f"Show only {name}", lambda: self.show_only(key))
            tgt = {"class": key, "component": hit["component"]} if hit.get("component") is not None else {"class": key}
            act(f"Add a close-up of this {name}" if hit.get("component") is not None else f"Add a close-up of {name}",
                lambda: w.add_focus(tgt, name))
        m.addSeparator()
        sel = w.parts_panel.part(w.selected_part) if w.selected_part else None
        if sel is not None and sel.get("type") == "path" and (sel.get("source") or {}).get("kind") == "points":
            act("Add path point here", lambda: self.add_path_point(sel["id"], P), P is not None)
        act("Use this view for the selected part", lambda: self.use_view(sel), sel is not None and sel.get("type") in ("overview", "slide", "hold", "focus", "path") and not edits.view_locked(sel),
            "Store this camera view in the selected overview, close-up or camera path")
        for extra in getattr(w, "preview_menu_extras", []):  # arrows and text boxes (phase 6) add their entries here
            extra(m, f, P)
        m.addSeparator()
        ed = w.editor  # 3.7: one history (the view's changes are in it): the same Undo and Redo as the Edit menu
        act("Undo", lambda: w._edit("undo"), w._can_edit() and ed.can_undo, "Undo the last change (Ctrl+Z)")
        act("Redo", lambda: w._edit("redo"), w._can_edit() and ed.history.can_redo, "Redo what was undone (Ctrl+Shift+Z)")
        exec_menu(m, global_pos)

    def set_shown(self, key, on):
        w = self.win
        if key in w.spec.get("classes", {}):
            w.spec["classes"][key]["show"] = bool(on); w.build_controls(); w.editor.record(); w.schedule(0)

    def show_only(self, key):
        w = self.win
        for k, c in w.spec.get("classes", {}).items():
            c["show"] = k == key
        w.build_controls(); w.schedule(0)

    def add_path_point(self, pid, P):
        w = self.win; part = w.parts_panel.part(pid)
        if part is None or P is None:
            return
        ws = list(part.get("waypoints") or []); ws.append(dict(point=[float(v) for v in P], pause=0.0))
        part["waypoints"] = ws; w.editor.commit(select=pid)
        w.say(f"Point {len(ws)} added.", "ok")

    def use_view(self, part):
        w = self.win
        if part is None:
            return
        if edits.part_locked(part):
            w.say(edits.locked_message(w.spec, "part", part["id"]), "err", ("Unlock", lambda: w.editor.set_lock(part["id"], False))); return
        if edits.view_locked(part):
            w.say("The view of this part is locked. Untick 'Lock the view of this part' in the Movie step first.", "err"); return
        own = ow.here(w)  # 2026-12-23: what is on screen may be a step's or close-up's own view, not the main view
        angle = own.get("view") if own is not None and isinstance(own.get("view"), dict) else {}
        if own is part and own["type"] == "focus" and angle.get("az") is None and angle.get("rot") is None:
            own = None  # (a close-up that still follows the main view: it gets that view for itself)
        elif own is part:
            w.say("This is the view of the selected part already.", "ok"); return
        v = self.view() if own is None else ow.screen_view(w); pos, foc, _, _, _ = w.st.ren.camera_frame()
        if part.get("step_camera"):  # (a step: the camera as it is on screen)
            fr = gt.framer(w); shown = (getattr(w.st.ren, "_shown_args", None) or [{}])[0].get("pose")
            if shown is None:
                return
            part["step_camera"] = parts.camera_json(fr, shown)
        elif part["type"] in ("overview", "slide", "hold"):
            part["view"] = dict(tilt=float(v["tilt"]), az=float(v["az"]), zoom=float(v["zoom"]),
                                **({"pan": v["pan"]} if any(abs(x) > 1e-9 for x in v["pan"]) else {}), **orient.free_keys(v))
        elif part["type"] == "focus":  # the angle it is seen from (3.5: also the turn, which used to follow the main view)
            part["tilt"] = float(v["tilt"]); part["view"] = dict(az=float(v["az"]))
            if orient.view_rot(v) is not None:  # free rotation: the close-up starts from this whole orientation
                part["view"]["rot"] = orient.stored(orient.view_rot(v))
        elif part["type"] == "path":
            ws = list(part.get("waypoints") or []); ws.append(dict(pos=[float(x) for x in pos], focal=[float(x) for x in foc], pause=0.0))
            part["waypoints"] = ws; part["source"] = dict(part.get("source") or {}, kind="points")
        w.editor.commit(select=part["id"]); w.say("The selected part now uses this view.", "ok")


def paint_marker(p, prev, nav):
    """Draw the rotation-centre marker (a small cross, 12 px) on the preview."""
    m = nav.marker() if nav is not None else None
    if m is None or not prev.image_px():
        return
    (fx, fy), a = m
    c = prev.to_widget(fx, fy); r = 6
    for col, wd in ((QtG.QColor(0, 0, 0, int(140 * a)), 3.5), (QtG.QColor(255, 255, 255, int(200 * a)), 1.5)):
        p.setPen(QtG.QPen(col, wd)); p.drawLine(QtC.QPointF(c.x() - r, c.y()), QtC.QPointF(c.x() + r, c.y()))
        p.drawLine(QtC.QPointF(c.x(), c.y() - r), QtC.QPointF(c.x(), c.y() + r))


def rotation_axis(win):
    """(centre, unit axis, part) of the turn of the part shown in the preview, or else of the selected part: every
    kind and axis of overviews and close-ups (PLAN-3.7 9.5; 3.6: overview spins and rocks only), or None."""
    from . import moves
    ren, plan = win.st.ren, win.timeline.canvas.plan
    if ren is None or plan is None or win.spec is None or win.st.ds is None:
        return None
    out = win.spec.get("output", {}); w, h = out.get("size", [1920, 1080]); style = win.spec.get("style", {})
    fr = sb.Framer(win.st.ds.shape, w / h, float(style.get("fov", 30)), bool(style.get("ortho", False)))

    def found(part):
        if part is None:
            return None
        try:
            a, n = sb.main_range(plan, part["id"])
        except (KeyError, ValueError, TypeError):
            return None
        if not n:
            return None
        got = moves.part_axis(fr, part, plan.frames[a]["pose"], win.st.ds)
        return None if got is None else (got[0], got[1], part)
    pid = sb.part_at_frame(plan, win.frame)
    return found(win.parts_panel.part(pid) if pid else None) or \
        found(win.parts_panel.part(win.selected_part) if win.selected_part else None)


def paint_axis(p, prev, nav):
    """The axis a spin or rock turns around (View ▸ Show rotation axis, and briefly after the centre moves): a dashed
    line through the centre with a dot. Preview only, never in a movie (3.6)."""
    if nav is None or not prev.image_px():
        return
    w = nav.win
    show = w.settings.value("nav/show_axis", False, type=bool) or nav.marker() is not None
    found = rotation_axis(w) if show else None
    if found is None:
        return
    c, axis, _ = found
    ren = w.st.ren; L = 0.6 * float(np.linalg.norm(np.asarray(w.st.ds.shape, float)))
    (fc, okc) = ren.project(c)
    if not okc:
        return
    for _ in range(6):  # (shorter until both ends are in front of the camera)
        (fa, oka), (fb, okb) = ren.project(c - L * axis), ren.project(c + L * axis)
        if oka and okb:
            break
        L *= 0.5
    A, B, C = prev.to_widget(*fa), prev.to_widget(*fb), prev.to_widget(*fc)
    if oka and okb and ((A.x() - B.x()) ** 2 + (A.y() - B.y()) ** 2) < 36:  # along the line of sight: a ring (9.5)
        for col, wd in ((QtG.QColor(0, 0, 0, 150), 3.5), (QtG.QColor(255, 210, 63, 230), 1.6)):
            p.setPen(QtG.QPen(col, wd)); p.drawEllipse(C, 10, 10)
        p.setPen(QtG.QPen(QtG.QColor(0, 0, 0, 160), 1.5)); p.setBrush(QtG.QColor(255, 210, 63))
        p.drawEllipse(C, 4.5, 4.5); p.setBrush(QtC.Qt.NoBrush)
        return
    for col, wd, style in ((QtG.QColor(0, 0, 0, 150), 3.5, QtC.Qt.SolidLine), (QtG.QColor(255, 210, 63, 230), 1.6, QtC.Qt.DashLine)):
        p.setPen(QtG.QPen(col, wd, style))
        if oka and okb:
            p.drawLine(A, B)
    p.setPen(QtG.QPen(QtG.QColor(0, 0, 0, 160), 1.5)); p.setBrush(QtG.QColor(255, 210, 63))
    p.drawEllipse(C, 4.5, 4.5); p.setBrush(QtC.Qt.NoBrush)
