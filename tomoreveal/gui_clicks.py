"""Clicks in the preview that belong to a task: one click mode at a time.

A button or a menu starts a mode; the next click in the preview (or a frame drawn in it) goes to that mode. Starting a
mode ends the one before, whatever it was, and `ClickModes.end` is the only place that puts back the cursor, the frame
drawing, the buttons and the note."""
import numpy as np
from PySide6 import QtCore as QtC

try:
    from shiboken6 import isValid as _alive
except ImportError:  # pragma: no cover
    def _alive(obj):
        return True


class Mode:
    """One way of clicking in the preview. `part`: the part it changes; `after`: where a new part goes (the playhead when
    that part is gone); `arrow`: the arrow or text it changes; `stays`: more clicks follow until Esc; `box`: a frame is
    drawn instead of a click; `main`: the preview shows the main view while it is on; `fresh` (2026-12-13): the
    preview shows a fresh scene of its own instead ("scene" or "slice", gui_fresh), turned and zoomed freely."""
    part = after = arrow = None
    stays = box = False
    main = True
    fresh = None
    message = ""

    def text(self, win):
        return self.message

    def click(self, win, fx, fy):
        """Handle one click. A mode ends itself when its task is done (a miss keeps it on); return False to end it."""

    def boxed(self, win, box):
        pass

    def lined(self, win, line, stroke):
        """box "line": a line drawn from (line[0], line[1]) to (line[2], line[3]); stroke: every point of it."""

    def ended(self, win):
        pass


def _pick(win, fx, fy):
    """The structure under a click, or None (the reason is shown)."""
    try:
        p = win.st.pick_at(win.spec_for(), fx, fy)
    except Exception as exc:
        win.say(f"TomoReveal could not tell what you clicked ({exc}). Click again.", "err"); return None
    if not p.get("found"):
        win.say("Nothing there. Click directly on a coloured structure.", "err"); return None
    return p


class NewCloseup(Mode):
    """'+ Click a structure in the preview': a new close-up of what is clicked, after `after`."""
    needs_segmentation = True; fresh = "scene"
    message = "Click the structure you want a close-up of."

    def __init__(self, after=None):
        self.after = after

    @staticmethod
    def turned(win):
        """The fresh scene's view when the user turned it to find the structure (else None: seen from the top)."""
        import json
        v = (getattr(win, "fresh", None) or {}).get("view"); old = win.spec["view"]
        same = v is None or json.dumps([v.get(k) for k in ("tilt", "az", "rot")]) == json.dumps([old.get(k) for k in ("tilt", "az", "rot")])
        return None if same else v

    def click(self, win, fx, fy):
        p = _pick(win, fx, fy)
        if p is None:
            return True
        extra = f" (one object, {p['voxels']:,} voxels)" if p.get("component") is not None else ""
        target = {"class": p["class"], "component": p["component"]} if p.get("component") is not None else {"class": p["class"]}
        from .parts import focus_shot
        view = self.turned(win); win.clicks.end(); part = focus_shot(target, p["name"])
        if view is not None:
            from .gui_turn import set_closeup_view
            set_closeup_view(part, view)
        win.editor.insert(part, self.after)
        win.say(f"Added a close-up of {p['name']}{extra}.", "ok")


class CloseupObject(Mode):
    """'Pick an object in the preview...' of a close-up: the next click on that structure sets its object."""
    needs_segmentation = True

    def __init__(self, part, key):
        self.part, self.key = part, key

    def text(self, win):
        return f"Click one {win.spec['classes'].get(self.key, {}).get('name', 'structure')} object in the preview."

    def click(self, win, fx, fy):
        p = _pick(win, fx, fy)
        if p is None:
            return True
        if p["class"] != self.key or p.get("component") is None:
            win.say(f"That is not one {win.spec['classes'].get(self.key, {}).get('name', 'such')} object. Click one of them.", "err")
            return True
        win.clicks.end(); part = win.parts_panel.part(self.part)
        if part is not None:
            part["target"] = {"class": self.key, "component": p["component"]}
            win.editor.commit(select=self.part); win.parts_panel.fill_details(self.part)
            win.say(f"The close-up now shows one object ({p['voxels']:,} voxels).", "ok")


class MoveObjects(Mode):
    """PLAN-3.7 11.1 'Pick objects...' of Move an object: each click adds or removes one object, until Esc."""
    needs_segmentation = True; stays = True
    message = ("Click the objects that should move; click one again to take it out; Shift-click takes the whole "
               "structure. Press Esc when done.")

    def __init__(self, part, fade=False):
        self.part = part
        if fade:  # 2026-12-17 Peel away ▸ Objects I click
            self.message = ("Click the objects that should fade away; click one again to take it out; Shift-click takes "
                            "the whole structure. Press Esc when done.")

    def click(self, win, fx, fy):
        from PySide6 import QtWidgets as QtW
        from . import objects as ob
        p = _pick(win, fx, fy)
        if p is None:
            return True
        part = win.parts_panel.part(self.part)
        if part is None:
            return False
        whole = bool(QtW.QApplication.keyboardModifiers() & QtC.Qt.ShiftModifier) or p.get("component") is None
        it = {"structure": p["class"], "component": None if whole else int(p["component"])}
        om = dict(part.get("object_move") or ob.new_move([]))
        items = [x for x in om.get("items") or [] if x != it]
        items = items if len(items) < len(om.get("items") or []) else items + [it]
        om["items"] = items
        fade = (om.get("move") or {}).get("kind") == "fade"
        win.parts_panel.set(self.part, "object_move", om if items or fade else None, rebuild=True)
        win.say(f"{len(items)} object{'s' if len(items) != 1 else ''} will {'fade away' if fade else 'move'}. Click more, "
                "or press Esc when done.", "ok")
        return True


class TurnObject(Mode):
    """PLAN-3.7 11.1 '+ Add a part ▸ Close-up ▸ Turn an object...': a close-up of the object clicked, turning once."""
    needs_segmentation = True; fresh = "scene"
    message = "Click the object that should turn."

    def __init__(self, after=None):
        self.after = after

    def click(self, win, fx, fy):
        from . import objects as ob
        from .storyboard import focus_shot
        p = _pick(win, fx, fy)
        if p is None:
            return True
        comp = p.get("component")
        tgt = {"items": [{"structure": p["class"], "component": None if comp is None else int(comp)}]}
        part = focus_shot(tgt, p["name"], motion="none", seconds=6.0)
        part["object_move"] = ob.new_move([(p["class"], comp)], kind="spin", axis="z")
        win.clicks.end(); win.editor.insert(part, self.after)
        win.say(f"Added a close-up of {p['name']} turning once. Change how in the part's Move an object.", "ok")


class CloseupObjects(Mode):
    """'+ Click objects in the preview' of a close-up: each click adds or removes one object, until Esc."""
    needs_segmentation = True; stays = True
    message = ("Click objects to add them to the close-up; click one again to take it out; Shift-click adds the whole "
               "structure. Press Esc when done.")

    def __init__(self, part):
        self.part = part

    def click(self, win, fx, fy):
        from PySide6 import QtWidgets as QtW
        from .storyboard import target_items
        p = _pick(win, fx, fy)
        if p is None:
            return True
        part = win.parts_panel.part(self.part)
        if part is None:
            return False
        whole = bool(QtW.QApplication.keyboardModifiers() & QtC.Qt.ShiftModifier) or p.get("component") is None
        it = (p["class"], None if whole else int(p["component"]))
        items = target_items(part.get("target"))
        items = [x for x in items if x != it] if it in items else items + [it]
        win.parts_panel.set_items(self.part, items)
        win.req = win._main_req(); win.schedule(0)
        win.say(f"{len(items)} in focus. Click more, or press Esc when done.", "ok")
        return True

    def ended(self, win):
        win.req = {"at": {"part": self.part, "u": 0.5}}; win.schedule(0)  # the close-up again


class PathObject(Mode):
    """'one object I click in the preview...' of a camera path: the camera follows the object clicked."""
    needs_segmentation = True
    message = "Click the object the camera should follow."

    def __init__(self, part):
        self.part = part

    def click(self, win, fx, fy):
        p = win.st.pick_at(win.spec_for(), fx, fy); part = win.parts_panel.part(self.part)
        if not p.get("found") or part is None:
            win.say("Nothing there. Click directly on a coloured structure.", "err"); return True
        part["source"] = dict(kind="follow", items=[{"structure": p["class"], "component": p.get("component")}])
        win.clicks.end(); win.editor.commit(select=self.part, show=self.part); win.say("The camera now follows that object.", "ok")


class Region(Mode):
    """'Frame a region...': a frame drawn in the preview; the close-up `part` (or a new one after `after`) shows what is inside."""
    box = True; main = False; fresh = "scene"
    message = "Draw a frame around what the close-up should show: press the mouse button and drag. Esc cancels."

    def __init__(self, part=None, after=None):
        self.part, self.after = part, (after if part is None else None)

    def boxed(self, win, box):
        win.clicks.end()
        if win.st.ren is None or win.gen is not None:
            return
        box = win.st.ren.region_box(*box)  # in the picture on screen
        if box is None:
            win.say("There is nothing inside that frame. Draw it around structures or the slice.", "err"); return
        region = dict(lo=[round(float(v), 2) for v in box[0]], hi=[round(float(v), 2) for v in box[1]])
        if self.part is None:
            from .storyboard import make_target, new_part
            part = new_part("focus", target=make_target([]), others=dict(colour="keep", opacity=1.0), region=region,
                            motion="wiggle", caption="")
            win.editor.insert(part, self.after)
            win.say("Added a close-up of the frame you drew.", "ok")
        else:
            part = win.parts_panel.part(self.part)
            if part is None:
                return
            part["region"] = region; win.editor.commit(select=self.part, show=self.part)
            win.say("The close-up now shows the frame you drew.", "ok")


class CutRegion(Mode):
    """2026-12-13 (+ Add cut ▸ Draw a box on the picture): a frame drawn in the preview becomes a box cut around what
    is seen inside it (the structures and the slice there, from the depth of the picture), cutting that spot away."""
    box = True; main = False; fresh = "scene"
    message = "Draw a frame around the spot to cut away: press the mouse button and drag. Esc cancels."
    MARGIN = 2  # voxels around what is seen

    def boxed(self, win, box):
        win.clicks.end()
        if win.st.ren is None or win.gen is not None or win.st.ds is None:
            return
        got = win.st.ren.region_box(*box)  # in the picture on screen
        if got is None:
            win.say("There is nothing inside that frame. Draw it around structures or the slice.", "err"); return
        nz, ny, nx = win.st.ds.shape; top = {"x": nx - 1, "y": ny - 1, "z": nz - 1}; out = {}
        for i, a in enumerate("xyz"):
            lo = max(0, int(np.floor(float(got[0][i]))) - self.MARGIN); hi = min(top[a], int(np.ceil(float(got[1][i]))) + self.MARGIN)
            out[a] = None if lo <= 0 and hi >= top[a] else [lo, max(lo + 1, hi)]
        if all(v is None for v in out.values()):
            win.say("That frame takes in the whole tomogram. Draw a smaller one.", "err"); return
        c = win.cuts_panel.add_box(out)
        from .gui_cuts import where_words
        win.say(f"Added {c['name']}: it cuts away what you framed, in {where_words(win, c)}. To keep only that spot "
                "instead, choose Keep on the right.", "ok")


def slice_rect(win, box):
    """PLAN-3.7 10.5: ({"x": [a, b], "y": [a, b]}, slice number) of a frame drawn on the Z slice of the preview, or
    None (the reason is shown)."""
    ren, ds = win.st.ren, win.st.ds
    if win.gen is not None:
        win.say("A movie is being made: draw the frame when it is finished.", "err"); return None
    if ren is None or ds is None:
        win.say("Load a tomogram first: the frame is drawn on its slice.", "err"); return None
    plan = win.timeline.canvas.plan; f = win.frame
    fr = plan.frames[f] if plan is not None and 0 <= f < len(plan.frames) else None
    sc = getattr(win, "fresh", None)
    if sc is not None and sc.get("kind") == "slice":  # (2026-12-13: drawn on the fresh scene's slice)
        fr = {"k": sc["k"]}
    if fr is None or fr.get("ax"):
        win.say("Show a frame with the slice along Z in the preview first.", "err"); return None
    k = int(fr["k"]); nz, ny, nx = ds.shape
    pts = [ren.to_plane(fx, fy, float(k)) for fx, fy in ((box[0], box[1]), (box[2], box[3]), (box[0], box[3]), (box[2], box[1]))]
    pts = [p for p in pts if p is not None]
    if len(pts) < 2:
        win.say("That frame does not lie on the slice. Draw it on the slice, seen from above.", "err"); return None
    xs = [min(nx - 1.0, max(0.0, float(p[0]))) for p in pts]; ys = [min(ny - 1.0, max(0.0, float(p[1]))) for p in pts]
    if max(xs) - min(xs) < 4 or max(ys) - min(ys) < 4:
        win.say("That frame is too small, or not on the slice. Draw a larger one on the slice.", "err"); return None
    return {"x": [round(min(xs)), round(max(xs))], "y": [round(min(ys)), round(max(ys))]}, k


class SliceCrop(Mode):
    """PLAN-3.7 10.5 D2 'Slice crop ▸ Draw...': a frame drawn on the slice; part `part` shows the slice only inside it."""
    box = True; main = False
    message = "Draw a frame on the slice: outside it the slice is hidden, dimmed or blurred in this part. Esc cancels."

    def __init__(self, part, outside="dim"):
        self.part, self.outside = part, outside

    def boxed(self, win, box):
        win.clicks.end()
        got = slice_rect(win, box)
        part = win.parts_panel.part(self.part) if got else None
        if part is None:
            return
        old = part.get("slice_crop") if isinstance(part.get("slice_crop"), dict) else {}
        part["slice_crop"] = {"outside": self.outside, "dim": 0.3, "outline": None, **old, **got[0]}  # (not dict(..., **old, **new): both hold x, y)
        win.editor.commit(select=self.part, show=self.part)
        win.say("The slice is cropped to the frame you drew in this part.", "ok")


class SliceRegion(Mode):
    """PLAN-3.7 10.5 'a region of the slice I draw...': a frame drawn on the slice in the preview; a new part (after
    `after`) shows that region of the slice close up, or the slide `part` shows it from now on."""
    box = True; main = False; fresh = "slice"
    message = "Draw a frame on the slice around what to show close up: press the mouse button and drag. Esc cancels."

    def __init__(self, part=None, after=None):
        self.part, self.after = part, (after if part is None else None)

    def boxed(self, win, box):
        got = slice_rect(win, box)  # (before the end: the fresh scene's slice)
        win.clicks.end()
        if got is None:
            return
        reg, k = got
        if self.part is None:
            from .storyboard import new_part
            v = win.spec["view"]
            p = new_part("slide_up", seconds=4, pause_before=0.0, pause_after=0.0, structures="none", caption="",
                         view=dict(tilt=0.0, az=float(v.get("az", 0.0)), zoom=1.0))
            p["from"] = p["to"] = k; p["tomogram"] = dict(p["tomogram"], mode="shown")
            p["slice_region"] = reg; p["overlays"] = {"scale_bar": "show"}
            win.editor.insert(p, self.after)
            win.say("Added a close-up of the slice region you drew. Change it in the part's settings.", "ok")
        else:
            part = win.parts_panel.part(self.part)
            if part is None:
                return
            part["slice_region"] = reg; win.editor.commit(select=self.part, show=self.part)
            win.say("The part now shows the region you drew.", "ok")


class NewArrow(Mode):
    """'+ Add arrow': the next click is where the new arrow points."""
    main = False
    message = "Click the spot the arrow should point to."

    def click(self, win, fx, fy):
        from .gui_annotations import add_arrow_at
        win.clicks.end(); add_arrow_at(win, (fx, fy))


class MorePointers(Mode):
    """'Point at more things': each click adds one more thing an arrow or text points at, until a click on empty space."""
    stays = True; main = False
    message = "Click each thing it should also point at. Click on empty space when done."

    def __init__(self, arrow):
        self.arrow = arrow

    def click(self, win, fx, fy):
        from .gui_annotations import add_pointer_at
        if add_pointer_at(win, self.arrow, (fx, fy)):
            return True
        win.clicks.end(); win.say("Done.", "ok")
        return True


class MoveTip(Mode):
    """'Move tip...' (3.6): the next click is where the tip of an arrow goes (pinned to what is there, or on the picture)."""
    main = False
    message = "Click where the tip should point. Esc cancels."

    def __init__(self, arrow):
        self.arrow = arrow

    def click(self, win, fx, fy):
        from .gui_annotations import move_tip_to
        win.clicks.end(); move_tip_to(win, self.arrow, (fx, fy))


class ClickModes(QtC.QObject):
    """The window's click mode: `mode` is the active one, or None."""
    changed = QtC.Signal()

    def __init__(self, win):
        super().__init__(win); self.win = win; self.mode = None; self._buttons = []

    def start(self, mode):
        """Start `mode`, ending the one before."""
        self.end()
        if self.win.slices_shown():  # 2026-12-23: the click is on the movie's picture; on the slices nothing happened
            self.win.show_slices(False)
        w = self.win; bar = getattr(w, "drawbar", None)
        if bar is not None and bar.tool() != "select":  # (3.6) one at a time: a drawing tool or a click mode
            w.pen.cancel(); bar.set_tool("select")
        self._was = None  # (the picture before a mode that goes to the main view)
        self.mode = mode; mode.message = mode.text(w); mode.selected = w.selected_part
        w.prev.setCursor(QtC.Qt.CrossCursor); w.prev.box_mode = mode.box; w.prev._box = None
        self._sync()
        if mode.fresh and w.spec and w.st.ds is not None:  # 2026-12-13: a fresh scene, not the part shown
            from . import gui_fresh
            k = None
            if mode.fresh == "slice" and mode.part is not None:
                p = w.parts_panel.part(mode.part)
                k = p.get("from") if p is not None and isinstance(p.get("from"), int) else None
            gui_fresh.start(w, mode.fresh, k)
            mode.message = mode.message + " You can turn and zoom this fresh view; no part changes."
        elif mode.main and w.spec:
            self._was = (w.req,); w.req = w._main_req(); w.schedule(0)
        if hasattr(w, "banner"):  # 3.7: the PickBanner says what the click is for, until Esc
            w.banner.show_text(mode.message)
        else:
            w.say(mode.message)

    def end(self):
        """End the active mode, if any: the cursor, the frame drawing, the buttons and the note go back."""
        m, self.mode = self.mode, None
        if m is None:
            self._sync(); return  # (a button pressed when no mode could start goes back)
        w = self.win
        if m.fresh:  # (the movie's frame again)
            from . import gui_fresh
            gui_fresh.stop(w)
        w.prev.setCursor(QtC.Qt.ArrowCursor); w.prev.box_mode = False; w.prev._box = None; w.prev.update()
        if hasattr(w, "banner"):
            w.banner.show_text("")
        self._sync()
        if m.stays or getattr(w, "_msg", (None,))[0] == m.message:  # its instructions are no longer true
            w.say("")
        m.ended(w)

    def end_for(self, keep=None):
        """Part `keep` (or none) is selected or opened: a mode for another part ends, and a mode for an arrow ends when
        another part than the one selected at its start is chosen. Modes for something new stay."""
        m = self.mode
        if m is not None and (m.part is not None and m.part != keep or m.arrow is not None and keep != m.selected):
            self.end()

    def check(self):
        """After a change, undo or redo: a mode whose part or arrow is gone ends."""
        m, w = self.mode, self.win
        if m is None or w.spec is None:
            return
        if m.part is not None:
            p = w.parts_panel.part(m.part)
            if p is None:
                self.end()
        elif m.arrow is not None and not any(a["id"] == m.arrow for a in w.spec.get("annotations") or []):
            self.end()

    def escape(self):
        """Esc: end the active mode. False when there was none."""
        if self.mode is None:
            return False
        was, self._was = getattr(self, "_was", None), None; self.end()
        if was is not None:  # (25 Dec 2026: the picture stayed on the main view, beside the settings of the part selected)
            self.win.req = was[0]; self.win.schedule(0)
        return True

    def click(self, fx, fy):
        """A click in the preview. True when a mode took it."""
        m, w = self.mode, self.win
        if m is None:
            return False
        if m.box is True:  # (a frame is drawn, not clicked; box "line": clicks and drawn lines)
            return True
        if w.gen is not None or (getattr(m, "needs_segmentation", False) and not w.st.has_segmentation):
            return True
        if m.click(w, fx, fy) is False and self.mode is m:
            self.end()
        return True

    def lined(self, fx0, fy0, fx1, fy1):
        """A line drawn in a mode with box "line" (PLAN-looks 10.4: a fill's closing line, a drawn region)."""
        m = self.mode
        if m is None or m.box != "line" or self.win.gen is not None:
            return
        if m.lined(self.win, (fx0, fy0, fx1, fy1), list(self.win.prev.stroke)) is False and self.mode is m:
            self.end()

    def boxed(self, fx0, fy0, fx1, fy1):
        m = self.mode
        if m is None or not m.box:
            self.end(); return
        m.boxed(self.win, (fx0, fy0, fx1, fy1))
        if self.mode is m:
            self.end()

    # ---- buttons that show a mode ----
    def follow(self, button, test):
        """A checkable button shows whether `test(mode)` holds; it is set with its signals blocked."""
        self._buttons.append((button, test)); self._set(button, test)

    def _set(self, button, test):
        button.blockSignals(True); button.setChecked(bool(self.mode is not None and test(self.mode))); button.blockSignals(False)

    def _sync(self):
        self._buttons = [(b, t) for b, t in self._buttons if _alive(b)]
        for b, t in self._buttons:
            self._set(b, t)
        self.changed.emit()
