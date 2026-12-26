"""Editing the movie: adding, removing, reordering, splitting parts, undo and redo, and the parts list of the Movie step."""
import copy

import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import edits, gui_clicks as clk, moves, orient, storyboard as sb
from .animations import fx_settings
from .common import UserError
from .gui_icons import set_icon
from .gui_widgets import run_menu, when_set
from .gui_data import clear_layout
from .gui_fold import Fold, fold_rows
from .gui_timeline import ElidedLabel
from .gui_theme import DIM, figures, part_colour, restyle, variant
from .transitions import ease_curve, transition_of

TYPE_NAMES = {"slide": "slides", "overview": "overviews", "focus": "close-ups", "hold": "holds", "card": "cards", "path": "camera paths",
              "clip": "video clips"}

# PLAN-3.7 10.2: + Add part ▸ Reveal ▸ ...
REVEAL_ENTRIES = (("Slide back, revealing the segmentation", "reveal"), ("A wall sweeps along X", "reveal_x"),
                  ("A wall sweeps along Y", "reveal_y"), ("Walls close in", "walls_close"), ("A box opens", "box_open"))
REVEAL_TIPS = {"reveal": "The slice slides down through the tomogram and the structures appear above it",
               "reveal_x": "A side section of the tomogram sweeps along X and the structures appear behind it",
               "reveal_y": "A side section of the tomogram sweeps along Y and the structures appear behind it",
               "walls_close": "A new box cut closes in from the edges of the volume to the middle half. Change its box "
                              "under Cuts (Movie step) to choose where the walls stop.",
               "box_open": "A new box cut opens a hole in the middle of everything, growing from nothing. Change its "
                           "box under Cuts (Movie step) to choose how big the hole gets."}
CARD_ENTRIES = (("Title card", "title_card"), ("End card (thank you)", "end_card"), ("Blank card", "card"))


def _mouse_held(win):
    """True while the mouse drags something in the preview (an item, an arrow, the camera, a drawing) or on the
    timeline (the end of a part, a part, a transition): the history timer then waits, so a slow drag is not split
    into several undo steps (3.6, R16; the timeline since N-15)."""
    canvas = getattr(getattr(win, "timeline", None), "canvas", None)
    if canvas is not None and getattr(canvas, "_drag", None) is not None:
        return True
    prev = getattr(win, "prev", None)
    if prev is None:
        return False
    od, nav, pen = getattr(prev, "overlay", None), getattr(prev, "nav", None), getattr(win, "pen", None)
    return bool((od is not None and od.drag is not None) or (nav is not None and nav.drag is not None)
                or (pen is not None and pen.stroke is not None))


def exec_menu(menu, pos):
    """Show a menu (tests replace this so nothing waits for a click)."""
    run_menu(menu, pos)


# Phase 7: settings of a piece of a split part that change its motion (asked: both pieces, or a part of its own)
MOTION_KEYS = ("motion", "move", "angle", "spin_axis", "centre", "steady_zoom", "ease_start", "ease_end", "keep_upright", "zoom",
               "tilt", "wiggle", "push", "highlight", "effect", "target", "view", "from", "to", "structures", "region")


def ask_flythrough(win):
    """The fly-through settings (start, through, end, path, seconds, fade), or None for Cancel. Tests replace this."""
    from . import flythrough as fl
    d = QtW.QDialog(win); d.setWindowTitle("Fly-through"); form = QtW.QFormLayout(d)
    boxes = {}
    for key, label, items, tip in (("start", "Start", fl.STARTS, "Where the camera starts, outside the tomogram"),
                                   ("through", "Through", fl.THROUGH, "The widest gap: TomoReveal finds the line with the most "
                                    "room between the structures. The middle: straight through the middle."),
                                   ("end", "End", fl.ENDS, "Stop inside, at the middle, or fly on and out the other side"),
                                   ("path", "Path", fl.PATHS, "A gentle curve comes down into the tomogram; straight flies in a line")):
        cb = QtW.QComboBox()
        for t, v in items:
            cb.addItem(t, v)
        cb.setToolTip(tip); form.addRow(label, cb); boxes[key] = cb
    secs = QtW.QDoubleSpinBox(); secs.setRange(2, 60); secs.setValue(8); secs.setSuffix(" s"); secs.setDecimals(1)
    secs.setToolTip("How long the flight takes"); form.addRow("Length", secs)
    fade = QtW.QCheckBox("Fade structures the camera passes through"); fade.setChecked(True)
    fade.setToolTip("A structure fades out as the camera comes close to it, and comes back once the camera has passed")
    form.addRow("", fade)
    bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
    bb.button(QtW.QDialogButtonBox.Ok).setText("Add"); form.addRow(bb)
    if d.exec() != QtW.QDialog.Accepted:
        return None
    out = {k: cb.currentData() for k, cb in boxes.items()}
    out.update(seconds=float(secs.value()), fade=fade.isChecked())
    return out


CLICK_OBJECTS = "__click__"  # Peel away: objects clicked in the picture, not a whole structure


def ask_cut_open(win, structures=None, peel=False):
    """PLAN-3.7 10.3: what to cut open (or peel away) and how: {"key", "kind", "opens"} or None for Cancel.
    structures: [(key, name)] to choose from (None: the part's own target, no choice). Tests replace this."""
    from . import cuts as cm
    d = QtW.QDialog(win); d.setWindowTitle("Peel away" if peel else "Cut it open"); form = QtW.QFormLayout(d)
    sc = None
    if structures:
        sc = QtW.QComboBox()
        if peel:  # 2026-12-17: single objects too
            sc.addItem("Objects I click…", CLICK_OBJECTS)
        for k, n in structures:
            sc.addItem(n, k)
        sc.setToolTip("The structure that fades away, leaving what is inside it. Objects I click: after Add, click the "
                      "objects that should fade (Esc when done)" if peel else
                      "The structure to open, for example the outer membrane. Everything else stays whole.")
        form.addRow("Structure", sc)
    kind = opens = None
    if not peel:
        kind = QtW.QComboBox()
        for v, t in cm.OPEN_KINDS:
            kind.addItem(t, v)
        kind.setToolTip("A quarter: a wedge cut away on the side facing the camera. The top quarter: only its upper half "
                        "(an eighth). The near half: everything between the camera and the middle.")
        form.addRow("Cut away", kind)
        opens = QtW.QComboBox(); opens.addItem("while the part plays", "over"); opens.addItem("already open", "already")
        opens.setToolTip("While the part plays: the cut opens from nothing and stays open afterwards. Already open: the "
                         "cut is there from the start of this part, and only in this part.")
        form.addRow("Opens", opens)
    bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
    bb.button(QtW.QDialogButtonBox.Ok).setText("Add"); form.addRow(bb)
    if d.exec() != QtW.QDialog.Accepted:
        return None
    return {"key": sc.currentData() if sc else None, "kind": kind.currentData() if kind else None,
            "opens": opens.currentData() if opens else None}


def ask_split_change(win, part):
    """"both", "own" or None (Cancel). Tests replace this."""
    box = QtW.QMessageBox(win); box.setWindowTitle("A split part"); box.setIcon(QtW.QMessageBox.Question)
    box.setText("This part was split from a longer part.")
    box.setInformativeText("Change both halves, so they still play as one part, or make this one a part of its own "
                           "(it then plays its movement over its own length).")
    both = box.addButton("Change both halves", QtW.QMessageBox.AcceptRole)
    own = box.addButton("Make this a part of its own", QtW.QMessageBox.DestructiveRole)
    box.addButton(QtW.QMessageBox.Cancel); box.setDefaultButton(both); box.exec()
    return "both" if box.clickedButton() is both else "own" if box.clickedButton() is own else None


class StayOpenMenu(QtW.QMenu):
    """A menu of tick boxes that stays open while they are ticked; it closes on a click outside or Esc (the user
    found the "Outline these" list closing at every tick unfriendly). `after` refills the ticks after a change."""
    after = None

    def _tick(self, a):
        """Tick or untick a and stay open; False when a is not a tick box (the menu does what it always does)."""
        if a is None or not a.isEnabled() or not a.isCheckable():
            return False
        a.trigger()
        if self.after is not None:
            QtC.QTimer.singleShot(0, self.after)
        return True

    def mouseReleaseEvent(self, e):  # noqa: N802
        if not self._tick(self.actionAt(e.position().toPoint())):
            super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):  # noqa: N802 (Return / Space tick the item under the keyboard, menu stays open)
        if not (e.key() in (QtC.Qt.Key_Return, QtC.Qt.Key_Enter, QtC.Qt.Key_Space) and self._tick(self.activeAction())):
            super().keyPressEvent(e)


class MovieEditor(QtC.QObject):
    """Every change to the parts goes through here: one storyboard edit function, then one undo step."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win; self.history = edits.History()
        tl = win.timeline
        self.add_btn = QtW.QPushButton("+ Add part"); self.add_menu = QtW.QMenu(self.add_btn)
        self.add_menu.aboutToShow.connect(lambda: self.fill_add_menu(self.add_menu)); self.add_btn.setMenu(self.add_menu)
        self.add_btn.setToolTip("Add a part after the one under the playhead")
        self.split_btn = self._btn("Split", "Cut the part under the playhead in two (key S): together the two play as the part did", self.split)
        self.dup_btn = self._btn("Duplicate", "Copy the selected part (Ctrl+D)", lambda: self.duplicate())
        self.step_btn = self._btn("Next step", "A step after the selected part (key N): it starts where that part ends; "
                                  "turn, move or zoom the view and change what is shown, and the movie moves there smoothly",
                                  lambda: self.next_step())
        self.del_btn = self._btn("Delete", "Remove the selected part (Delete). Undo brings it back.", lambda: self.delete())
        self.undo_btn = self._btn("Undo", "Undo the last change (Ctrl+Z)", self.undo)
        self.redo_btn = self._btn("Redo", "Redo (Ctrl+Shift+Z)", self.redo)
        for i, b in enumerate((self.add_btn, self.step_btn, self.split_btn, self.dup_btn, self.del_btn, self.undo_btn, self.redo_btn)):
            tl.buttons.insertWidget(i, b)
        for b in (self.undo_btn, self.redo_btn):  # (they are in the bar at the top of the window)
            b.hide()
        tl.resizing.connect(self.resizing); tl.resized.connect(self.resized); tl.moved.connect(self.moved)
        tl.trimming.connect(self.trimming); tl.trimmed.connect(self.trimmed)  # PLAN-3.7 15
        tl.ann_context.connect(self.ann_menu)
        tl.lock_clicked.connect(lambda pid: self.set_lock(pid, on=not edits.part_locked(self.win.parts_panel.part(pid))))
        tl.command.connect(self.command); tl.context_requested.connect(self.context_menu)
        tl.group_context.connect(lambda gid, pos: exec_menu(self.group_menu(gid), pos))  # 2026-12-18
        tl.add_requested.connect(lambda pos: self.fill_add_menu(self.add_menu) or self.add_menu.exec(pos))
        self.hist_timer = QtC.QTimer(self); self.hist_timer.setSingleShot(True); self.hist_timer.setInterval(600)
        self.hist_timer.timeout.connect(self.record)
        self.refresh_buttons()

    def _btn(self, text, tip, fn):
        b = QtW.QPushButton(text); b.setToolTip(tip); b.clicked.connect(lambda _=False: fn())
        return b

    # ---- state ----
    @property
    def spec(self):
        return self.win.spec

    @property
    def plan(self):
        return self.win.timeline.canvas.plan

    def reset_history(self):
        """Another movie, or older steps that no longer fit the data: start a new history."""
        self.history.clear(); self.record()

    def record(self):
        """Store the settings as one undo step (any change: structures, view, clip, look, parts)."""
        if _mouse_held(self.win):  # 3.6: a drag still going on is one step, at its end
            self.hist_timer.start(); return
        if self.spec is not None:
            self._push()
        self.refresh_buttons()

    def changed(self):
        """A setting changed (slider, tick box ...): store it once things settle."""
        self.hist_timer.start()
        if not self.history.can_undo and not self.undo_btn.isEnabled() and self.can_undo:
            self.refresh_buttons()  # (the first change can be taken back at once, not only when it is stored)

    @property
    def can_undo(self):
        """A step to go back to, or a first change that still waits to be stored."""
        h = self.history
        return h.can_undo or (h.current is not None and self.hist_timer.isActive() and self.spec is not None and self.spec != h.current)

    # ---- locks (PLAN-3.7 Phase 6) ----
    MOVIE_WIDE = ("shots", "annotations", "overlays", "view", "output", "view_mode", "pivot_mode")  # (not movie-wide looks)

    def _push(self):
        """One undo step, after the lock guard: what changed in a locked part or item is put back, with a message."""
        old = self.history.current
        if hasattr(self.win, "snack") and (old is None or self.spec != old):  # (25 Dec 2026: also when nothing had changed:
            self.win.snack.drop_undo()  # the Undo was gone after 0.6 s. An older one would undo this change instead)
        if old is not None:
            edits.follow_lengths(old, self.spec)
            from .auto_labels import follow
            follow(old, self.spec)  # (untouched automatic labels: a new name, or their part is gone)
        from .gui_models import keep_inside
        kept = keep_inside(self.win)  # 2026-12-16: a model's box stays inside the volume
        if kept:
            self.win.say(f"Kept {kept[0]} inside the tomogram: a model can't go outside it.")
        if old is not None:
            from .groups import tidy  # 2026-12-18: a group whose end part was deleted keeps the parts left
            tidy(self.spec, old)
            bad = edits.locked_changes(old, self.spec)
            if bad:
                edits.put_back(old, self.spec, bad); self.refused(*bad[0])
                self.win.build_controls(); self.win.schedule(0)
            else:
                self._note_locked(old)
        self.history.push(self.spec); self.win.levels.apply()  # (an advanced option changed elsewhere comes into view)

    def _note_locked(self, old):
        """A movie-wide change (structures, the look, the order ...) changes locked parts too: say so."""
        nums = [i + 1 for i, p in enumerate(self.spec.get("shots") or []) if edits.part_locked(p)]
        if not nums:
            return
        a = {k: v for k, v in old.items() if k not in self.MOVIE_WIDE}; b = {k: v for k, v in self.spec.items() if k not in self.MOVIE_WIDE}
        if a != b:
            which = f"locked part {nums[0]}" if len(nums) == 1 else "locked parts " + ", ".join(map(str, nums[:-1])) + f" and {nums[-1]}"
            self.win.say(f"This also changes {which}.")

    def refused(self, kind, ident):
        """Say that a locked part or item can't be changed, with Unlock."""
        if kind == "part":
            fn = lambda: self.set_lock(ident, on=False)
        else:
            a = next((x for x in self.spec.get("annotations") or [] if x["id"] == ident), None)
            if kind == "ann" and a is not None and not a.get("lock"):  # locked through its part
                pid = next(q for q in edits._parts_of(a) if edits.part_locked(self.win.parts_panel.part(q)))
                fn = lambda: self.set_lock(pid, on=False)
            else:
                fn = lambda: self.set_lock(item=ident, on=False)
        self.win.say(edits.locked_message(self.spec, kind, ident), "err", ("Unlock", fn))

    def is_locked(self, pid=None, item=None, say=True):
        """True (and the message) when that part or item is locked."""
        if self.spec is None:
            return False
        try:
            edits.ensure_editable(self.spec, pid, item)
        except UserError:
            if say:
                if pid is not None and edits.part_locked(self.win.parts_panel.part(pid)):
                    self.refused("part", pid)
                else:
                    self.refused("label" if item in edits.LABEL_NAMES else "ann", item)
            return True
        return False

    def set_lock(self, pid=None, item=None, on=True):
        """Lock or unlock a part (with its view: a part that follows the main view gets it as its own first) or an
        arrow, text box, shape or label. One undo step."""
        if self.spec is None or not self.free():
            return
        self.record_pending()
        if pid is not None:
            p = self.win.parts_panel.part(pid)
            if p is None:
                return
            if on:
                self.win.parts_panel.own_view(p)
            edits.set_lock(self.spec, part_id=pid, on=on); self.commit(select=pid)
            n = [q["id"] for q in self.spec["shots"]].index(pid) + 1
            self.win.say(f"Part {n} is locked: its settings, timing, arrows and text stay as they are." if on
                         else f"Part {n} can be changed again.", "ok")
        else:
            edits.set_lock(self.spec, item_id=item, on=on); self.commit()
            who = edits.what_is(self.spec, "label" if item in edits.LABEL_NAMES else "ann", item)
            self.win.say(f"{who} is locked." if on else f"{who} can be changed again.", "ok")

    def lock_all(self, on=True):
        """Edit ▸ Lock all parts / Unlock all (one undo step)."""
        if self.spec is None or not self.free() or not self.spec["shots"]:
            return
        self.record_pending()
        for p in self.spec["shots"]:
            if on:
                self.win.parts_panel.own_view(p); p["lock"] = True
            else:
                p.pop("lock", None)
        if not on:  # Unlock all: the arrows, text and labels too
            for a in self.spec.get("annotations") or []:
                a.pop("lock", None)
            for it in (self.spec.get("overlays") or {}).values():
                if isinstance(it, dict):
                    it.pop("lock", None)
        self.commit()
        self.win.say("Every part is locked." if on else "Every part can be changed again.", "ok")

    def refresh_buttons(self):
        has = self.spec is not None
        sel = self.target() if has else None
        locked = bool(sel) and edits.part_locked(self.win.parts_panel.part(sel))
        self.add_btn.setEnabled(has); self.dup_btn.setEnabled(bool(sel)); self.del_btn.setEnabled(bool(sel) and not locked)
        free = has and self.free()
        undo, redo = free and self.can_undo, free and self.history.can_redo
        self.undo_btn.setEnabled(undo); self.redo_btn.setEnabled(redo)
        bar = getattr(self.win, "app_bar", None)
        if bar is not None:  # 3.7: the same Undo and Redo in the app bar
            bar.undo.setEnabled(undo); bar.redo.setEnabled(redo)
        self.split_btn.setEnabled(self.can_split()); self.step_btn.setEnabled(self.can_step())
        if hasattr(self.win, "sync_edit_menu"):  # 3.7: the Edit menu and its keys follow
            self.win.sync_edit_menu()

    def can_step(self):
        """Next step: a part to start from (not a card or a clip), and nothing being made or read."""
        p = self.win.parts_panel.part(self.target()) if self.spec is not None else None
        return p is not None and p.get("type") not in ("card", "clip") and p.get("on", True) and self.free()

    def next_step(self, pid=None):
        """2026-12-17 Steps: a step after the part, starting with its last picture (gui_steps.next_step)."""
        if self.spec is None or not self.free():
            return None
        from .gui_steps import next_step
        return next_step(self.win, pid)

    def can_split(self):
        plan = self.plan
        if self.spec is None or plan is None:
            return False
        f = self.win.timeline.frame
        for sg in plan.segments:
            if sg["start"] <= f < sg["start"] + sg["count"]:
                if sg["phase"] == "transition":  # Phase 7: the playhead goes to the nearest end of the flight
                    return bool(sg.get("transition"))
                return (sg["phase"] == "main" and sg["type"] in edits.SPLITTABLE and sg["start"] < f
                        and not edits.part_locked(self.win.parts_panel.part(sg["part"])))
        return False

    def commit(self, select=None, show=None):
        """After an edit: one undo step, rebuild the Movie step, redraw; optionally select a part and show its start."""
        self.win.stop_play()  # 2026-12-23: the parts change: the movie playing is no longer this one
        self.hist_timer.stop(); self._push()
        if select is not None:
            self.win.clicks.end_for(select); self.win.selected_part = select
            from . import gui_topview
            gui_topview.leave(self.win, select)  # (2026-12-23: Next step or Duplicate left the picture on the path from above)
        if show is not None:
            self.win.req = {"at": {"part": show, "u": 0}}
        self.win.build_controls(); self.win.schedule(0); self.refresh_buttons()

    # ---- where new parts go ----
    def anchor(self):
        """Id of the part after which a new part goes: the part under the playhead; in a transition, the one before it;
        "start" when there are no parts."""
        shots = self.spec["shots"] if self.spec else []
        if not shots:
            return "start"
        plan, f = self.plan, self.win.timeline.frame
        if plan is None:
            return shots[-1]["id"]
        ids = [p["id"] for p in shots]; before = "start"
        for sg in plan.segments:
            if sg["start"] <= f < sg["start"] + sg["count"] and sg["part"]:
                if sg["part"] not in ids:  # (2026-12-23: deleted or undone since this plan was made: after the part before it)
                    return before
                pid = sg["part"]; rng = sb.main_range(plan, pid)
                if sg["phase"] == "transition" and rng and f < rng[0]:  # leading into pid: insert before it
                    i = [p["id"] for p in shots].index(pid) if pid in [p["id"] for p in shots] else 0
                    return shots[i - 1]["id"] if i > 0 else "start"
                return pid
            if sg["part"] in ids:
                before = sg["part"]
        return shots[-1]["id"]

    def target(self, pid=None):
        ids = [p["id"] for p in (self.spec or {}).get("shots", [])]
        for cand in (pid, self.win.selected_part):
            if cand in ids:
                return cand
        if self.plan is not None:
            cand = sb.part_at_frame(self.plan, self.win.timeline.frame)
            if cand in ids:
                return cand
        return None

    # ---- edits ----
    def insert(self, part, after=None):
        if self.spec is None:
            return
        if after not in (None, "start") and after not in [p["id"] for p in self.spec["shots"]]:
            after = None  # that part was undone or deleted since: put it at the playhead instead
        after = after or self.anchor()
        from .parts import window_part_defaults
        window_part_defaults(part, bool((self.win.info or {}).get("has_tomogram")))  # (a part made in the window)
        from . import models as M  # 2026-12-16: a model left out of every part (a box marks it) stays out of a new one
        for m in M.models_of(self.spec):
            k = M.key_of(m)
            if k in edits.about(part):
                continue  # (a close-up of the model itself: it was left out of it, and a grey wall was all there was)
            before = next((p for p in self.spec["shots"] if p["id"] == after), None)
            if before is not None and k in edits.about(before) and part.get("type") == "hold" and not part.get("view") and (before.get("each") or {}).get(k) != "hide":
                continue  # (2026-12-24: a step after the zoom into a model: the model vanished from it)
            on = [p for p in self.spec["shots"] if p.get("on", True) and k not in edits.about(p)]
            if on and all((p.get("each") or {}).get(k) == "hide" for p in on) and k not in (part.get("each") or {}):
                part["each"] = {**(part.get("each") or {}), k: "hide"}
        edits.insert_part(self.spec, part, after=after)
        self.commit(select=part["id"], show=part["id"])

    def add(self, kind, after=None):
        if kind == "title_card":  # at the start, with the tomogram's name as the title
            import re as _re
            name = _re.sub(r"\.[^.]+$", "", (self.win.info or {}).get("tomo_name") or "") or "Title"
            self.insert(sb.new_part("title_card", title=name), "start")
        elif kind == "end_card":  # at the end
            self.insert(sb.new_part("end_card"), self.spec["shots"][-1]["id"] if self.spec["shots"] else "start")
        elif kind == "view":  # the camera position of the main view as it is now
            v = self.spec["view"]
            self.insert(sb.new_part("view", view=dict(tilt=float(v["tilt"]), az=float(v["az"]), zoom=float(v["zoom"]), **orient.free_keys(v))), after)
        elif kind == "slice_close":  # one slice zoomed in (2026-12-13: merged with "a region of the slice I draw"):
            # draw the area on the slice, on a fresh view from the top; the part flies in and the area fills the picture
            self.win.clicks.start(clk.SliceRegion(None, after or self.anchor()))
        elif kind in ("reveal_x", "reveal_y"):  # PLAN-3.7 10.2: the reveal along X or Y
            v = self.spec["view"]  # a view of its own, turned a little, so the section is not seen edge on
            view = dict(tilt=float(v.get("tilt", 42)), az=float(v.get("az", 0)) - 40.0, zoom=float(v.get("zoom", 1.0)))
            self.insert(sb.new_part("reveal", slice_axis=kind[-1], view=view), after)
            self.win.say(f"Added a wall sweeping along {kind[-1].upper()}, seen from a little to the side. Drag in the "
                         "preview with this part selected to change its view.", "ok")
        elif kind in ("walls_close", "box_open"):
            self.add_cut_reveal(kind, after)
        else:
            self.insert(sb.new_part(kind), after)

    def fill_reveal_menu(self, menu, after=None):
        """+ Add part ▸ Reveal ▸ ... (PLAN-3.7 10.2)."""
        info = self.win.info or {}; has_s = bool(info.get("has_segmentation"))
        for text, kind in REVEAL_ENTRIES:
            a = menu.addAction(text, lambda kind=kind: self.add(kind, after))
            a.setEnabled(has_s); a.setToolTip(REVEAL_TIPS[kind] if has_s else "needs a segmentation")
        menu.setToolTipsVisible(True)

    def add_cut_reveal(self, kind, after=None):
        """A new box cut and a still part that moves it (one Undo step): walls closing in, or a hole opening."""
        ds = self.win.st.ds
        if self.spec is None or ds is None:
            return
        import tomoreveal.cuts as cm
        n = len(cm.cuts_of(self.spec)) + 1
        if kind == "walls_close":
            c = cm.new_cut("box", ds.shape, name=f"Cut {n} (walls)")
            move = {"kind": "close", "ease": "gentle"}; caption = ""
        else:
            c = cm.new_cut("box", ds.shape, name=f"Cut {n} (hole)", keep="outside")
            move = {"kind": "grow", "ease": "gentle"}; caption = ""
        self.spec.setdefault("cuts", []).append(c); cm.on_everywhere(self.spec, c["id"])
        part = sb.new_part("overview", motion="none", seconds=5.0, caption=caption)
        part["cuts"] = {"move": {c["id"]: move}}
        self.insert(part, after)
        self.win.say(("Added walls that close in. " if kind == "walls_close" else "Added a hole that opens. ")
                     + "The cut waits at its start before this part and stays open after it. Change its box under "
                     "Cuts, in the Movie step.", "ok")

    # ---- PLAN-3.7 10.3: reveal the inside ----
    def _structure_choices(self):
        return [(c["key"], self.win.parts_panel._name(c["key"])) for c in self.win.listed_structures(mesh_only=True)]

    def cut_open(self, pid=None, after=None):
        """+ Add part ▸ Close-up ▸ Cut it open... (pid None: a new still close-up of a structure), or the button in a
        close-up's settings (pid: that part's objects). A cut limited to the objects' box, facing the camera, opening
        while the part plays; one Undo step."""
        import tomoreveal.gui_movie as me
        from . import cuts as cm
        ds = self.win.st.ds
        if self.spec is None or ds is None:
            return
        part = self.part_of(pid) if pid else None
        got = me.ask_cut_open(self.win, None if part else self._structure_choices())
        if not got:
            return
        if part is None:
            key = got.get("key")
            if key is None:
                return
            name = self.win.parts_panel._name(key)
            part = sb.focus_shot({"class": key}, name, motion="none", tilt=55.0)
            new = True
        else:
            new = False; name = part.get("caption") or "the close-up"
        tgt = part.get("target") or {}
        try:
            lo, hi = ds.targets_box(tgt, pad=False)
        except KeyError:
            self.win.say("This close-up has nothing to cut open.", "warn"); return
        keys = list(dict.fromkeys(k for k, _ in sb.target_items(tgt)))
        v = self.spec.get("view", {}); out = self.spec.get("output", {}); w, h = out.get("size", [1920, 1080])
        ft = float(part.get("tilt", max(float(v.get("tilt", 42)), 50)))
        faz = float(part["view"]["az"]) if isinstance(part.get("view"), dict) and part["view"].get("az") is not None else float(v.get("az", 0))
        fr = sb.Framer(ds.shape, w / h, float(self.spec.get("style", {}).get("fov", 30)), bool(self.spec.get("style", {}).get("ortho", False)))
        towards, _up = fr.axes(ft, faz)
        n = len(cm.cuts_of(self.spec)) + 1
        c = cm.open_cut(got["kind"], keys, lo, hi, towards, ds.shape, name=f"Cut {n} (opens {name})")
        own = dict(part.get("cuts") or {}) if isinstance(part.get("cuts"), dict) else {}
        if got.get("opens") == "already":
            c["only_in"] = [part["id"]]
        else:
            own["move"] = dict(own.get("move") or {}, **{c["id"]: {"kind": "grow" if c["shape"] == "wedge" else "sweep", "ease": "gentle"}})
        if isinstance(own.get("on"), list):
            own["on"] = own["on"] + [c["id"]]
        self.spec.setdefault("cuts", []).append(c)
        if new:
            part["cuts"] = own; self.insert(part, after)
        else:
            if self.is_locked(part["id"]):
                self.spec["cuts"].pop(); return
            part["cuts"] = own; self.commit(select=part["id"])
        self.win.say(f"{name} opens here. The cut is in the Cuts list of the Movie step; its angle and where it faces can be changed there.", "ok")

    def peel_away(self, after=None):
        """+ Add part ▸ Peel away...: a still part in which a structure fades away over the whole part."""
        import tomoreveal.gui_movie as me
        if self.spec is None or self.win.st.ds is None:
            return
        got = me.ask_cut_open(self.win, self._structure_choices(), peel=True)
        if not got or got.get("key") is None:
            return
        if got["key"] == me.CLICK_OBJECTS:  # 2026-12-17: the objects clicked fade away, the rest stays
            from . import gui_clicks as clk
            from . import objects as ob
            part = sb.new_part("overview", motion="none", seconds=4.0, caption="")
            part["object_move"] = dict(ob.new_move([], kind="fade"), back=False)
            self.insert(part, after)
            self.win.clicks.start(clk.MoveObjects(part["id"], fade=True)); return
        key = got["key"]; name = self.win.parts_panel._name(key)
        part = sb.new_part("overview", motion="none", seconds=4.0, caption="")
        part["each"] = {key: "hide"}; part["peel"] = True
        self.insert(part, after)
        self.win.say(f"{name} fades away during this part and stays hidden while later parts hide it too.", "ok")

    def add_section(self, after=None):
        """+ Add part ▸ Painted cross-section (PLAN-looks 8.4)."""
        from . import gui_section
        gui_section.add(self, after)

    def part_of(self, pid):
        return next((p for p in self.spec.get("shots", []) if p.get("id") == pid), None)

    def add_closeup(self, key, name, after=None):
        self.insert(sb.focus_shot({"class": key}, name), after)

    def zoom_to_model(self, mid, after=None, order="together"):
        """2026-12-13: a close-up that flies in to a model, the segmentation under it fading out while the model fades
        in (part["swap"]); the model is left out of the other parts, and turns into its close-up look (a cartoon for
        an atomic model whose Close up said "same")."""
        from . import models as M
        from .gui_models import model_swap_parts, set_parts
        m = M.find(self.spec, mid)
        if m is None or self.win.st.ds is None:
            return
        key = M.key_of(m); along = (m.get("place") or {}).get("along")
        outs = [along] if along in (self.spec.get("classes") or {}) else model_swap_parts(self.win, key)
        part = sb.focus_shot({"items": [{"structure": key, "component": None}]}, m.get("name") or "Model",
                             others={"colour": "keep", "opacity": sb.ZOOM_OTHERS}, motion="none", seconds=8.0,
                             push={"on": True, "start": 0.15, "end": 1.6})
        part["swap"] = {"out": outs, "in": [key], "at": list(sb.SWAP_AT)}; part["soft_others"] = True
        if order == "first":  # 2026-12-16: the camera zooms in to the box first, then the model fades in
            part["swap"], part["push"] = sb.with_zoom_order(part, "first")
        part["overlays"] = {**(part.get("overlays") or {}), "scale_bar": "show"}  # (2026-12-16: the model's own scale)
        ds = self.win.st.ds; mk = ds.id_of(key); box = ds.bbox.get(mk) if mk is not None else None
        if box is not None:  # seen from where nothing stands in front of it, as near the main view's angle as can be
            from . import flythrough as fl, gui_turn as gt
            v = self.spec["view"]; c = [(box[2].start + box[2].stop) / 2, (box[1].start + box[1].stop) / 2, (box[0].start + box[0].stop) / 2]
            reach = 0.5 * float(np.linalg.norm(np.array(ds.shape, float)))
            size = 0.5 * float(np.linalg.norm([q.stop - q.start for q in box])) + 2.0 * fl.CLEAR_MAX  # (round the model: its own object)
            t, a, _n = fl.clear_view(self.spec, ds, gt.framer(self.win), c, set(outs) | {key}, (max(float(v.get("tilt", 42)), 50.0), float(v.get("az", 0.0))), reach,
                                     beyond=set(outs), size=size)
            part["tilt"] = t; part["view"] = {"az": a}
        part["tomogram"] = dict(part.get("tomogram") or {}, mode="hidden")
        look = dict(m.get("look") or {})
        if M.kind_of(m["path"]) == "atoms" and look.get("close", "same") == "same":
            m["look"] = dict(look, close="cartoon")
        self.insert(part, after)
        set_parts(self.win, key, {part["id"]})  # (one more Undo step: the model in this part only)
        names = [(self.spec["classes"].get(k) or {}).get("name", k) for k in outs]
        first = " The camera zooms in first, then" if order == "first" else ""
        said = (f"Added a zoom-in to {m.get('name') or 'the model'}:{first} " + (f"{', '.join(names)} fade{'s' if len(names) == 1 else ''} "
                     "out as the model fades in." if names else "no structure lies under the model, so it only fades in.")
                     + " The other structures fade too; Other structures in the part's settings says how much.")
        if self.win.busy:  # (the model is placed again now: said when that is done, or it was gone at once)
            self.win._later_said = said
        else:
            self.win.say(said, "ok")

    def pick_closeup(self, after=None):
        self.win.clicks.start(clk.NewCloseup(after or self.anchor()))

    def delete(self, pid=None):
        pid = self.target(pid)
        if pid is None or self.is_locked(pid):
            return
        ids = [p["id"] for p in self.spec["shots"]]; i = ids.index(pid)
        edits.remove_part(self.spec, pid)
        rest = self.spec["shots"]
        nxt = rest[i]["id"] if i < len(rest) else (rest[-1]["id"] if rest else None)
        self.commit(select=nxt, show=nxt)
        self.win.say(f"Removed part {i + 1}. Undo brings it back." if rest else "The movie has no parts. Add one with + Add part.")

    def duplicate(self, pid=None):
        pid = self.target(pid)
        if pid is None:
            return
        edits.duplicate_part(self.spec, pid)
        new = self.spec["shots"][[p["id"] for p in self.spec["shots"]].index(pid) + 1]["id"]
        self.commit(select=new, show=new)

    def split(self):
        f = self.win.timeline.frame; pid = sb.part_at_frame(self.plan, f) if self.plan else None
        sg = next((g for g in (self.plan.segments if self.plan else []) if g["start"] <= f < g["start"] + g["count"]), None)
        if sg is not None and sg["phase"] == "transition" and sg.get("transition"):  # never inside a camera flight
            nxt = sg["start"] + sg["count"]; to = nxt if nxt - f <= f - sg["start"] + 1 else max(0, sg["start"] - 1)
            n = [p["id"] for p in self.spec["shots"]].index(sg["part"]) + 1 if sg["part"] in [p["id"] for p in self.spec["shots"]] else 0
            self.win.timeline.set_frame(to); self.win.req = {"frame": to}; self.win.frame = to; self.win.schedule(0); self.refresh_buttons()
            where = f"the start of part {n}" if to == nxt else f"the end of part {n - 1}"
            self.win.say(f"Moved to {where}: a part can't be split during a camera flight. Press Split again to split there.")
            return
        try:
            if pid is None:
                raise UserError("Put the playhead inside a part to split it.")
            if self.is_locked(pid):
                return
            edits.split_part(self.spec, self.win.st.ds, pid, f)
        except UserError as exc:
            self.win.say(str(exc), "err"); return
        # the first half stays selected with the playhead at its end, so + Add part goes between the halves
        self.win.req = {"at": {"part": pid, "u": 0.999}}
        self.commit(select=pid)
        self.win.say("Split in two: together the two parts play as before. Use + Add part to put something between them, "
                     "or right-click ▸ Join with the next part to make them one again.", "ok")

    # ---- 2026-12-18 (the user): groups of parts with one speed
    def group(self, pid=None):
        """Group parts…: asks which parts and how fast (one undo step)."""
        from . import groups as G
        pid = self.target(pid)
        if pid is None or self.spec is None:
            return
        got = ask_group(self.win, pid)
        if not got:
            return
        first, last, speed = got
        G.new_group(self.spec, first, last, speed); self.commit()
        g = G.group_of(self.spec, first)
        self.win.say(f"{g['name']}: {len(g['ids'])} {'part plays' if len(g['ids']) == 1 else 'parts play'} at {speed * 100:.0f} %. Right-click its bar over the "
                     "timeline to change the speed.", "ok")

    def group_speed(self, gid, speed):
        from . import groups as G
        if self.spec is None:
            return
        G.set_speed(self.spec, gid, speed); self.commit()

    def ungroup(self, gid):
        from . import groups as G
        if self.spec is None:
            return
        G.remove_group(self.spec, gid); self.commit()
        self.win.say("Ungrouped: the parts play at their own speed again.", "ok")

    def group_menu(self, gid, menu=None):
        """The menu of a group's bar (and of its parts): speeds, Group speed…, Ungroup."""
        from . import groups as G
        g = next((x for x in G.groups_of(self.spec) if x["id"] == gid), None)
        m = menu if menu is not None else QtW.QMenu(self.win)
        if g is None:
            return m
        sub = m.addMenu(f"{g['name']} speed ({g['speed'] * 100:.0f} %)")
        for pc in (25, 50, 75, 100, 125, 150, 200, 300):
            a = sub.addAction(f"{pc} %", lambda pc=pc: self.group_speed(gid, pc / 100.0))
            a.setCheckable(True); a.setChecked(abs(g["speed"] * 100 - pc) < 0.5)
        sub.addAction("Other speed…", lambda: self._ask_speed(g))
        m.addAction(f"Ungroup {g['name']}", lambda: self.ungroup(gid))
        return m

    def _ask_speed(self, g):
        v, ok = QtW.QInputDialog.getInt(self.win, g["name"], "Speed of the whole group (%):", int(round(g["speed"] * 100)), 10, 1000, 5)
        if ok:
            self.group_speed(g["id"], v / 100.0)

    def join(self, pid):
        """Join a piece of a split part with the next piece (one undo step)."""
        if self.spec is None or self.is_locked(pid):
            return
        ids = [p["id"] for p in self.spec["shots"]]
        if pid in ids and ids.index(pid) + 1 < len(ids) and self.is_locked(ids[ids.index(pid) + 1]):
            return
        try:
            edits.join_parts(self.spec, pid)
        except UserError as exc:
            self.win.say(str(exc), "err"); return
        self.commit(select=pid); self.win.say("Joined into one part again.", "ok")

    def ann_menu(self, aid, pid, pos):
        """Right-click on an arrow's or text box's bar: Split here (at the playhead)."""
        m = QtW.QMenu(self.win); plan = self.plan; f = self.win.timeline.frame
        T = plan.frames[f].get("tp") if plan is not None and 0 <= f < len(plan.frames) and plan.frames[f].get("part") == pid else None
        from .annotations import find, show_times
        a = find(self.spec, aid); ok = a is not None and T is not None
        if ok:
            s0, s1 = show_times(a); ok = s0 < T and (s1 is None or T < s1)
        act = m.addAction("Split here", lambda: self.split_bar(aid, T)); act.setEnabled(ok)
        act.setToolTip("Cut this bar at the playhead: the item ends there and a copy goes on (put the playhead inside the bar)")
        m.setToolTipsVisible(True); exec_menu(m, pos)

    def split_bar(self, aid, T):
        try:
            new = edits.split_annotation(self.spec, aid, T)
        except UserError as exc:
            self.win.say(str(exc), "err"); return
        self.commit(); self.win.ann_panel.rebuild(); self.win.say("Split in two at the playhead.", "ok")
        return new

    def split_closeup(self, pid):
        """One close-up per object in focus, in a row (a quick tour); undo brings the single close-up back."""
        if self.is_locked(pid):
            return
        i = [p["id"] for p in self.spec["shots"]].index(pid); p = self.spec["shots"][i]
        items = sb.target_items(p.get("target"))
        if len(items) < 2:
            return
        name = self.win.parts_panel._name; new = []
        for key, comp in items:  # (the first keeps the part's id, and so its cuts, arrows and text; the others get them too)
            q = copy.deepcopy(p); q["id"] = sb.new_id() if new else pid; q["target"] = sb.make_target([(key, comp)])
            q["caption"] = sb.closeup_caption([(key, comp)], name); new.append(q)
        from .groups import replaced
        replaced(self.spec, pid, [q["id"] for q in new])
        self.spec["shots"][i:i + 1] = new
        for q in reversed(new[1:]):
            edits.same_things(self.spec, pid, q["id"])
        self.commit(select=new[0]["id"], show=new[0]["id"])
        self.win.say(f"{len(new)} close-ups, one for each object. Undo brings the single close-up back.", "ok")

    def move_by(self, pid, delta):
        if self.is_locked(pid):
            return
        ids = [p["id"] for p in self.spec["shots"]]; i = ids.index(pid)
        if 0 <= i + delta < len(ids):
            edits.move_part(self.spec, pid, i + delta); self.commit(select=pid)

    def toggle(self, pid):
        if self.is_locked(pid):
            return
        p = self.spec["shots"][[q["id"] for q in self.spec["shots"]].index(pid)]
        p["on"] = not p.get("on", True); self.commit(select=pid)

    def ready_made(self, kind):
        """⋮ ▸ Ready-made movies (ready_made.py): the parts are replaced by a movie made for these data, one Undo step. The
        objects for its close-ups are looked for in a worker: seconds with a large segmentation."""
        from . import ready_made as rm
        import os
        if self.spec is None or self.win.st.ds is None or not self.free():
            return
        if any(edits.part_locked(p) for p in self.spec["shots"]):
            self.win.say("A part is locked. Unlock it first: a ready-made movie replaces every part.", "err"); return
        info = self.win.info or {}; got = {}
        title = os.path.splitext(info.get("tomo_name") or "")[0]

        def put():
            if got.get("shots") and self.spec is not None:
                self.spec["shots"] = got["shots"]; first = got["shots"][0]["id"]
                self.commit(select=first, show=first)
                name = next(n for k, n, _ in rm.KINDS if k == kind)
                n = len(got["shots"]); here = {p["id"] for p in got["shots"]}
                mine = [a for a in self.spec.get("annotations") or [] if isinstance((a.get("show") or {}).get("parts"), list) and not here & set(a["show"]["parts"])]
                self.win.say(f"{name}: {n} part{'s' if n != 1 else ''}, ready to change. " + (
                    f"{len(mine)} of your own arrows and texts belong to the parts it replaced and no longer show. " if mine else "") + (
                    f"No close-up of {', '.join(got['left'])} (the smallest). " if got.get("left") else "") + "Undo brings your own parts back.", "ok",
                             [("Play", lambda: self.win.toggle_play()), ("Undo", lambda: self.undo())], stay=True)

        def job(_log):
            got["shots"] = rm.make(kind, self.spec, self.win.st.ds, title)
            got["left"] = rm.left_out(self.spec, self.win.st.ds) if kind == "tour" else []; return self.win.st.info()

        def then():
            QtC.QTimer.singleShot(0, self, put); return ""
        self.win.run_job(job, "Making a movie for your data ...", then)

    def reset_default(self):
        self.spec["shots"] = sb.default_parts(rock=False); self.commit(select=None)
        self.win.say("The movie is back to the three default parts. Undo brings your parts back.", "ok")

    def free(self):
        """Undo and Redo may change the settings: never while a movie is made or files are read (3.7: every Undo
        button, key and menu ends here, so none of them can change the settings of a movie being made)."""
        can = getattr(self.win, "_can_edit", None)
        return can() if can is not None else True

    def _settle(self):
        """A view still gliding (view cube, Home, F, the wheel) ends first, at its end view, as one undo step of its own
        (review 2026-12-09: a glide that went on after Undo wrote its view into the restored settings)."""
        nav = getattr(self.win, "nav", None)
        if nav is not None and getattr(nav, "_anim", None) is not None:
            nav.finish()
        self.record_pending()

    def undo(self):
        if self.spec is not None and self.free():  # (while nothing is shown, a kept movie keeps its history)
            self._settle(); self._restore(self.history.undo())

    def redo(self):
        if self.spec is not None and self.free():
            self._settle(); self._restore(self.history.redo())

    def record_pending(self):
        """A change still waiting for the history timer is one undo step of its own."""
        if self.hist_timer.isActive():
            self.hist_timer.stop(); self.record()

    def _restore(self, spec):
        if spec is None:
            return
        spec = edits.keep_locked(self.win.spec, spec); self.history.replace_current(spec)  # (still locked: kept as it is)
        pp = getattr(self.win, "parts_panel", None)
        if pp is not None:
            pp.forget_split_answer()  # (after Undo / Redo, a split piece's change asks again)
        self.win.stop_play(); self.hist_timer.stop(); self.win.spec = spec; self.win._sync_thresholds()
        self.win.build_controls(); self.win.schedule(0); self.refresh_buttons()

    # ---- timeline gestures ----
    def resizing(self, pid, secs):
        if self.is_locked(pid, say=False):
            return
        edits.set_part(self.spec, pid, seconds=secs)
        self.win.timeline.set_plan(sb.build_plan(self.spec, self.win.st.ds), self.spec, self.win.st.ds)  # the preview waits for the release

    def resized(self, pid, secs):
        if self.is_locked(pid):
            return
        edits.set_part(self.spec, pid, seconds=secs); self.commit(select=pid)

    def trimming(self, pid, a, secs):
        """A clip's left end dragged: a later (or earlier) start in the file; the timeline redraws, the preview waits."""
        if self.is_locked(pid, say=False):
            return
        edits.set_part(self.spec, pid, **{"from": a, "seconds": secs})
        self.win.timeline.set_plan(sb.build_plan(self.spec, self.win.st.ds), self.spec, self.win.st.ds)

    def trimmed(self, pid, a, secs):
        if self.is_locked(pid):
            return
        edits.set_part(self.spec, pid, **{"from": a, "seconds": secs}); self.commit(select=pid)

    def moved(self, pid, pos):
        shots = self.spec["shots"]; visible = [p["id"] for p in shots if p["id"] in self.win.timeline.canvas.parts]
        if pid not in visible or self.is_locked(pid):
            return
        j = visible.index(pid)
        if pos > j:
            pos -= 1
        if pos == j:
            return
        rest = [v for v in visible if v != pid]; ids = [p["id"] for p in shots if p["id"] != pid]
        new_index = ids.index(rest[pos]) if pos < len(rest) else len(ids)
        edits.move_part(self.spec, pid, new_index); self.commit(select=pid)

    def command(self, cmd):
        {"delete": lambda: self.delete(), "duplicate": lambda: self.duplicate(), "split": self.split, "next_step": lambda: self.next_step(), "undo": self.undo,
         "redo": self.redo, "play": self.win.toggle_play, "delete_annotation": self.win.ann_panel.delete_clicked}[cmd]()

    # ---- menus ----
    def fill_add_menu(self, menu, after=None):
        """+ Add part under the timeline and in a part's right-click menu: the Movie step's menu."""
        from .gui_gallery import fill_part_menu
        fill_part_menu(self.win, menu, after)

    def fill_model_menu(self, menu, after=None):
        """2026-12-16 + Add a part ▸ Zoom into a model: for each model, a zoom-in in which it fades in while the camera
        zooms, or after it."""
        from . import models as _M
        ms = _M.models_of(self.spec or {})
        if not ms:
            a = menu.addAction("No model yet: add one in the Models list (+ Add model…)"); a.setEnabled(False)
            return
        for m in ms:
            name = m.get("name") or "the model"
            if len(ms) > 1:
                menu.addSection(name)
            a = menu.addAction(f"{name}: fades in while zooming" if len(ms) > 1 else "Fades in while zooming",
                               lambda mid=m["id"]: self.zoom_to_model(mid, after or self.anchor()))
            a.setToolTip("The camera flies in to the model; the segmentation under it (or its box) fades out while the "
                         "model fades in, with a scale bar for its size")
            a = menu.addAction(f"{name}: zoom first, then it fades in" if len(ms) > 1 else "Zoom first, then it fades in",
                               lambda mid=m["id"]: self.zoom_to_model(mid, after or self.anchor(), order="first"))
            a.setToolTip("The camera zooms in to the box first; only then does the model fade in, with a scale bar for "
                         "its size")
        menu.setToolTipsVisible(True)

    def fill_path_menu(self, menu, after=None):
        """'Camera path along' (a structure) and 'Camera path through points' (+ Add part and the Movie gallery)."""
        info = self.win.info or {}; has_s = bool(info.get("has_segmentation"))
        sub = menu.addMenu("Camera path along"); sub.setEnabled(has_s)
        sub.setToolTip("The camera glides along a structure, such as a membrane" if has_s else "needs a segmentation")
        for c in self.win.listed_structures(mesh_only=True):
            sub.addAction(self.win.parts_panel._name(c["key"]),
                          lambda key=c["key"]: self.insert(sb.new_part("path", source=dict(kind="follow", items=[{"structure": key, "component": None}])), after))
        a = menu.addAction("Camera path through points", lambda: self.add_points_path(after))
        a.setToolTip("The camera flies through points you set: the tomogram is shown from above, click where it should pass")
        a = menu.addAction("Fly-through...", lambda: self.add_flythrough(after))  # PLAN-3.7 9.4
        a.setToolTip("The camera flies from outside into the tomogram, through the widest gap between the structures. "
                     "It becomes a path through points you can change.")

    def add_points_path(self, after=None):
        """+ Add part ▸ Camera path through points: the new part, then the view from above to click its points in
        (2026-12-15: an overview to click on, each point on the top surface under the mouse)."""
        part = sb.new_part("path", source=dict(kind="points", items=[]))
        self.insert(part, after)
        if self.win.parts_panel.part(part["id"]) is not None:
            from . import gui_topview as tv
            tv.start(self.win, part["id"])

    def add_flythrough(self, after=None):
        """+ Add part ▸ Fly-through...: asks for its settings, then adds a path through points (one Undo step)."""
        if self.spec is None or self.win.st.ds is None:
            return
        import tomoreveal.gui_movie as me
        from . import flythrough as fl
        got = me.ask_flythrough(self.win)
        if not got:
            return
        ds = self.win.st.ds; lo, hi = sb.main_box(self.spec, ds.shape)
        wps = fl.flight_points(self.spec, ds, lo, hi, got["start"], got["through"], got["end"], got["path"])
        part = sb.new_part("path", source=dict(kind="points", items=[]), interp=2, seconds=float(got.get("seconds", 8.0)),
                           waypoints=wps, auto_flight=True,
                           fly={k: got[k] for k in ("start", "through", "end", "path")}, caption="")
        if got.get("fade"):
            part["fade_near"] = True
        self.insert(part, after)
        self.win.say("Added a fly-through. Its points can be changed like any camera path.", "ok")

    def _fill_closeups(self, sub, after):
        structs = self.win.listed_structures(mesh_only=True)
        several = len({c["source"] for c in structs}) > 1; src = None
        for c in structs:
            if several and c["source"] != src:
                src = c["source"]; sub.addSection(c["source_title"])
            name = (self.spec or {}).get("classes", {}).get(c["key"], {}).get("name", c["name"])
            pm = QtG.QPixmap(12, 12); pm.fill(QtG.QColor((self.spec or {}).get("classes", {}).get(c["key"], {}).get("color", c["color"])))
            sub.addAction(QtG.QIcon(pm), name, lambda key=c["key"], name=name: self.add_closeup(key, name, after))
        sub.addSeparator()
        sub.addAction("an object I click in the preview...", lambda: self.pick_closeup(after))
        sub.addAction("a region I draw in the preview...", lambda: self.win.clicks.start(clk.Region(None, after or self.anchor())))
        from . import models as _M
        for m in _M.models_of(self.spec or {}):  # 2026-12-13: the segmentation turns into the model as the camera flies in
            a = sub.addAction(f"zoom in to {m.get('name') or 'the model'}: the segmentation turns into it",
                              lambda mid=m["id"]: self.zoom_to_model(mid, after or self.anchor()))
            a.setToolTip("The camera flies in to the model; the segmentation under it fades out while the model fades in "
                          "(shown in this part only)")
        # (a region of the slice: + Add a part ▸ One slice, zoomed in, since 2026-12-13)
        sub.addSeparator()  # PLAN-3.7 10.3: reveal the inside
        # (Cut it open... is offered no more, 2026-12-15: + Add cut in the Movie step does it; Peel away is a part of
        # its own in + Add a part)
        a = sub.addAction("Turn an object...", lambda: self.win.clicks.start(clk.TurnObject(after or self.anchor())))
        a.setToolTip("Click an object: a close-up in which it turns once while everything else stays still")  # 11.1

    def context_menu(self, pid, pos):
        if self.spec is None:
            return
        m = QtW.QMenu(self.win)
        sub = m.addMenu("Add part after" if pid else "Add part")
        self.fill_add_menu(sub, after=pid or None)
        if pid:
            ids = [p["id"] for p in self.spec["shots"]]; i = ids.index(pid); part = self.spec["shots"][i]
            m.addAction("Duplicate", lambda: self.duplicate(pid))
            sp = m.addAction("Split at the playhead", self.split); sp.setEnabled(self.can_split() and sb.part_at_frame(self.plan, self.win.timeline.frame) == pid)
            jn = m.addAction("Join with the next part", lambda: self.join(pid)); jn.setEnabled(edits.can_join(self.spec, pid))
            ml = m.addAction("Move left", lambda: self.move_by(pid, -1)); ml.setEnabled(i > 0)
            mr = m.addAction("Move right", lambda: self.move_by(pid, 1)); mr.setEnabled(i < len(ids) - 1)
            m.addAction("Switch on" if not part.get("on", True) else "Switch off", lambda: self.toggle(pid))
            from . import groups as G  # 2026-12-18: groups of parts with one speed
            g = G.group_of(self.spec, pid)
            if g is None:
                gp = m.addAction("Group parts…", lambda: self.group(pid))
                gp.setToolTip("Put this part and the parts after it into a group, to speed the whole group up or slow it down")
            else:
                self.group_menu(g["id"], m)
            from . import gui_clips  # PLAN-3.7 15
            ex = m.addAction("Export as a clip\u2026", lambda: gui_clips.export(self.win, pid))
            ex.setToolTip("Save this part (or a stretch of parts) as a movie file, to use as a clip in another movie")
            from . import gui_chimerax  # 2026-12-18: carry on in ChimeraX, bring the movie back as a clip
            cx = m.addAction("Continue in ChimeraX…", lambda: gui_chimerax.continue_in(self.win, pid))
            cx.setToolTip("Write a ChimeraX command file that shows this picture (the playhead's, or this part's end) "
                          "from the same camera, to record a movie there and add it back as a clip")
            cx.setEnabled(part.get("type") not in ("card", "clip"))
            from . import gui_trparts  # PLAN-3.7 15 (.trparts)
            et = m.addAction("Export parts\u2026", lambda: gui_trparts.export(self.win, pid))
            et.setToolTip("Save this part (or a stretch of parts) with its arrows, text and cuts, to import into another project")
            m.addSeparator(); m.addAction("Delete", lambda: self.delete(pid))
        run_menu(m, pos)


class ClickableHeader(QtW.QWidget):
    clicked = QtC.Signal()

    def mousePressEvent(self, e):
        if e.button() == QtC.Qt.LeftButton:
            self.clicked.emit()

    def mouseDoubleClickEvent(self, e):
        e.accept()  # (the second click of a double-click closed the settings the first one opened)


def _combo(items, current, on_change):
    """A drop-down list of (text, value); on_change(value) when the user picks one."""
    cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(8)
    for t, d in items:
        cb.addItem(t, d)
    i = cb.findData(current)
    cb.setCurrentIndex(i if i >= 0 else 0)
    cb.activated.connect(lambda j: on_change(cb.itemData(j)))
    return cb


ENDS = (("no (stop as it is)", "sudden"), ("gently", "gentle"), ("very gently", "very_gentle"))
EASE_CHOICES = (("sudden", "sudden"), ("gentle", "gentle"), ("very gentle", "very_gentle"))
TRANSITION_KINDS = (("camera flight", "flight"), ("cut", "cut"), ("cross-dissolve", "dissolve"), ("fade through black", "black"),
                    ("fade through white", "white"))


def _hrow(*ws):
    from .gui_widgets import flow_row
    return flow_row(*ws)


def speed_picture(tin, w=56, h=20):
    """A small picture of the speed over the transition: flat, bell-shaped or one-sided."""
    pm = QtG.QPixmap(w, h); pm.fill(QtC.Qt.transparent); p = QtG.QPainter(pm); p.setRenderHint(QtG.QPainter.Antialiasing)
    us = [i / 40 for i in range(41)]
    ys = [ease_curve(u, tin["ease_out_prev"], tin["ease_in_next"]) for u in us]
    v = [(ys[min(40, i + 1)] - ys[max(0, i - 1)]) for i in range(41)]; top = max(v) or 1.0
    path = QtG.QPainterPath(QtC.QPointF(0, h - 1))
    for i, x in enumerate(v):
        path.lineTo(QtC.QPointF(i / 40 * (w - 1), h - 1 - (h - 3) * x / top))
    path.lineTo(QtC.QPointF(w - 1, h - 1))
    p.setPen(QtG.QPen(QtG.QColor("#ff9f1c"), 1.5)); p.setBrush(QtG.QColor(255, 159, 28, 60)); p.drawPath(path); p.end()
    return pm


def _spin(lo, hi, value, on_change, step=0.5, suffix=" s", decimals=2, special=None):
    sp = QtW.QDoubleSpinBox(); sp.setRange(lo, hi); sp.setSingleStep(step); sp.setDecimals(decimals); sp.setSuffix(suffix)
    if special:  # the lowest value stands for "automatic"
        sp.setSpecialValueText(special)
    sp.setValue(value); sp.valueChanged.connect(on_change)
    return sp


SLIDE_ENDS = (("first slice", "first"), ("last slice", "last"), ("where the slice is", "current"), ("a slice number", "number"))
SLIDE_AXES = (("Z (through the slices)", "z"), ("X (a side section)", "x"), ("Y (a side section)", "y"),
              ("any angle", "any"))
STRUCTURES = (("hidden", "none"), ("above the slice", "above"), ("all", "all"), ("leave as they are", "keep"))
# rows of a part's settings that go under "More settings" (3.5), by part type; the unnamed rows after one go with it
SLICE_MORE = ("Slice crop", "Slice thickness")  # PLAN-3.7 10.5 / 10.6
MORE_ROWS = {
    # (26 Dec 2026: the caption, how the slice is shown and a close-up's zoom are always in view; the rest is advanced)
    "focus": ("Camera push-in", "Highlight", "Object effect", "Tilt", "Vignette", "On the picture", "Slow down at the end") + SLICE_MORE,
    "overview": ("On the picture", "Slow down at the end") + SLICE_MORE,
    "slide": ("Pause before", "Pause after", "On the picture", "Slow down at the end") + SLICE_MORE,
    "path": ("Looks", "Other structures", "On the picture") + SLICE_MORE,
    "hold": ("On the picture",) + SLICE_MORE,
    "card": ("On the picture",),
    "clip": ("On the picture",),
}
EACH_CHOICES = (("as above", ""), ("see-through", "glass"), ("hidden", "hide"))
HIGHLIGHTS = (("none", "none"), ("pulse (brighter and back)", "pulse"), ("glowing outline", "glow"))
EFFECTS = (("none", "none"), ("grow in", "grow"))
OLD_SECTION = ("cross-section sweep (old)", "section")  # (2026-12-15: offered no more, a cut does it; old projects keep it)
SECTION_DIRS = (("through the slices, top to bottom", "slices"), ("from the viewer's side", "viewer"), ("along the object's longest axis", "axis"))
GROW_HOW = (("build up from the bottom", "bottom"), ("build up from the slice", "slice"), ("fade in", "fade"))
OTHER_COLOURS = (("grey", "grey"), ("darker", "darken"), ("unchanged colour", "keep"), ("hidden", "hide"))


class PartsPanel(QtW.QWidget):
    """The parts of the movie in the Movie step: one line each that opens to show its settings (one open at a time).
    The open line is the part selected on the timeline. Widgets look parts up by id, never by position."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.rows = {}; self.open_id = None; self._sig = None; self._filled = None
        self.lay = QtW.QVBoxLayout(self); self.lay.setContentsMargins(0, 0, 0, 0); self.lay.setSpacing(3)
        # 3.7: one form for the settings of the selected part, in the inspector right of the picture (was inside its line)
        # Phase 6: the padlock of the selected part, above its settings
        self.lock_btn = QtW.QPushButton("Lock this part"); self.lock_btn.setCheckable(True); self.lock_btn.setVisible(False)
        self.lock_btn.setToolTip("Lock this part: its settings, timing and length, and its own arrows and text can't be "
                                 "changed by accident. Settings for the whole movie (structure colours, the look) still apply.")
        self.lock_btn.clicked.connect(lambda on: self.open_id and self.win.editor.set_lock(self.open_id, on=bool(on)))
        win.inspector.put("part", self.lock_btn)
        self.details = QtW.QWidget(); self.details.setVisible(False); self.form = QtW.QFormLayout(self.details)
        self.form.setContentsMargins(0, 0, 0, 0); self.form.setRowWrapPolicy(QtW.QFormLayout.WrapLongRows)
        win.inspector.put("part", self.details)

    # ---- helpers ----
    def part(self, pid):
        return next((p for p in (self.win.spec or {}).get("shots", []) if p["id"] == pid), None)

    def _problems(self):
        plan = self.win.timeline.canvas.plan
        return plan.problems if plan is not None else {}

    def _reason(self, p):
        info = self.win.info or {}
        if not p.get("on", True):
            return "switched off"
        if p["type"] == "slide" and p.get("structures") == "none" and not info.get("has_tomogram"):
            return "needs a tomogram, so it is left out"
        if p["type"] == "slide" and p.get("structures") in ("above", "all") and not info.get("has_segmentation"):
            return "needs a segmentation, so it is left out"
        why = self._problems().get(p["id"])
        if why == "structure not loaded":
            return "structure not loaded, so it is left out; choose another structure or load it again"
        if why:  # (2026-12-17: a problem written as a sentence read "...should follow., so it is left out")
            why = str(why).strip()
            return f"{why[:-1]}, so it is left out" if why.endswith(".") and why.count(".") == 1 else (
                f"{why} It is left out." if why.endswith((".", "!", "?")) else f"{why}, so it is left out")
        return ""

    # ---- building ----
    def sync(self, force=False):
        """Rebuild when the list of parts changed (ids or order, or other data); otherwise update the lines in place."""
        spec, info = self.win.spec, self.win.info or {}
        if spec is None:  # e.g. a worker that ended after everything was unloaded
            return
        sig = (id(spec), tuple(p["id"] for p in spec["shots"]), bool(info.get("has_tomogram")), bool(info.get("has_segmentation")),
               tuple(c["key"] for c in self.win.listed_structures()))  # (5.1 / 5.3: their order, the removed ones)
        if force or sig != self._sig:
            self._sig = sig; self.rebuild(keep_rows=not force)
        else:
            self.refresh_lines()
            # its boxes may show values that a timeline drag, undo or threshold changed; 3.6: made again only then, so
            # an edit elsewhere (ticking another part, an arrow) does not empty and refill them
            if self.open_id in self.rows and self._filled != (self.open_id, self._detail_key(self.open_id)):
                self.fill_details(self.open_id)
        sel = self.win.selected_part
        if sel in self.rows and sel != self.open_id:
            self.open(sel, select=False)
        elif sel not in self.rows and self.open_id is not None:
            self.close_open()

    def _detail_key(self, pid):
        """What the open part's settings show: the part, the structures' names and settings, the main view."""
        import json
        w = self.win; info = w.info or {}
        return json.dumps([self.part(pid), w.spec.get("classes"), w.spec.get("view"), [p["id"] for p in w.spec["shots"]],
                           [(c.get("id"), c.get("name")) for c in (w.spec.get("cuts") or []) if isinstance(c, dict)],
                           bool(info.get("has_tomogram")), getattr(w, "multi_pick", None)], sort_keys=True, default=str)

    def rebuild(self, keep_rows=False):
        """The list of lines. keep_rows: the lines of parts still there stay as they are (a movie of 70 parts made every
        line again for one new part); a line finds its part by its id, so also after Undo, which brings new dicts)."""
        if self.open_id is not None and self.open_id not in [p["id"] for p in self.win.spec["shots"]]:
            self.close_open()  # (2026-12-23: its settings stayed open after Undo or Delete, and did nothing)
        keep = self.open_id; self.close_open(sync=False)
        types = {p["id"]: p["type"] for p in self.win.spec["shots"]}
        if keep_rows and self.rows and types:
            for pid in [i for i, r in self.rows.items() if types.get(i) != r["type"]]:
                box = self.rows.pop(pid)["box"]; self.lay.removeWidget(box); box.hide(); box.setParent(None); box.deleteLater()
        else:
            clear_layout(self.lay); self.rows = {}
        for i, p in enumerate(self.win.spec["shots"]):
            r = self.rows.get(p["id"])
            if r is None:
                r = self.rows[p["id"]] = self._new_row(p); self.lay.insertWidget(i, r["box"])
            elif self.lay.indexOf(r["box"]) != i:
                self.lay.removeWidget(r["box"]); self.lay.insertWidget(i, r["box"])
            r["num"].setText(f"{i + 1}")
            self.refresh_line(p["id"])
        self.rows = {p["id"]: self.rows[p["id"]] for p in self.win.spec["shots"]}  # (in the movie's order)
        if not self.win.spec["shots"]:
            lab = QtW.QLabel("The movie has no parts. Add one with + Add part."); lab.setStyleSheet(DIM); self.lay.addWidget(lab)
        if keep in self.rows:
            self.open(keep, select=False, front=False)
        self.win.apply_help()

    def _new_row(self, p):
        """One part's line: its colour, number, name, padlock, length and switch, and the reason when it is left out."""
        from .gui_icons import pixmap
        from .gui_motion import Switch
        pid = p["id"]
        box = QtW.QFrame(); box.setFrameShape(QtW.QFrame.StyledPanel); box.setObjectName("part")
        v = QtW.QVBoxLayout(box); v.setContentsMargins(4, 2, 4, 2); v.setSpacing(2)
        head = ClickableHeader(); h = QtW.QHBoxLayout(head); h.setContentsMargins(4, 2, 4, 2); h.setSpacing(8)
        head.setToolTip("Click to see the settings of this part on the right of the picture; right-click to duplicate, "
                        "move or delete it")
        head.setCursor(QtC.Qt.PointingHandCursor)
        tick = Switch(); tick.setToolTip("Switch off to leave this part out of the movie without deleting it")
        tick.setAccessibleName(f"Use part {[q['id'] for q in self.win.spec['shots']].index(pid) + 1}")
        num = QtW.QLabel(""); num.setFixedWidth(18)
        name = ElidedLabel(""); dur = QtW.QLabel(""); dur.setStyleSheet(DIM); dur.setFont(figures(dur.font()))
        head.setContextMenuPolicy(QtC.Qt.CustomContextMenu)  # 3.7: the ⋮ menu is the right-click menu
        head.customContextMenuRequested.connect(lambda pos: run_menu(self.row_menu(pid), head.mapToGlobal(pos)))
        stripe = QtW.QFrame(); stripe.setFixedWidth(5); stripe.setObjectName("stripe")  # 3.6: as on the timeline
        stripe.setStyleSheet(f"QFrame#stripe {{ background: {part_colour(p)}; border-radius: 2px }}")
        stripe.setToolTip(f"All {TYPE_NAMES.get(p['type'], 'parts of this kind')} have this colour, here and on the timeline")
        pad = QtW.QLabel(); pad.setToolTip("This part is locked. Select it and click its padlock to change it.")
        pad.setPixmap(pixmap("lock", 16)); pad.setVisible(False)
        for w, stretch in ((stripe, 0), (num, 0), (name, 1), (pad, 0), (dur, 0), (tick, 0)):
            h.addWidget(w, stretch)
        head.clicked.connect(lambda: self.toggle(pid))
        tick.toggled.connect(lambda on: self.set_on(pid, on))
        note = QtW.QLabel(""); note.setStyleSheet(DIM); note.setWordWrap(True); note.setContentsMargins(28, 0, 0, 0)
        v.addWidget(head); v.addWidget(note)
        return dict(box=box, head=head, stripe=stripe, on=tick, num=num, name=name, dur=dur, note=note, pad=pad,
                    details=self.details, form=self.form, type=p["type"])

    def row_menu(self, pid):
        """Duplicate, move or delete one part (the outline's right-click menu)."""
        ids = [q["id"] for q in self.win.spec["shots"]]; i = ids.index(pid); p = self.part(pid)
        menu = QtW.QMenu(self); locked = edits.part_locked(p)
        menu.addAction("Unlock" if locked else "Lock", lambda: self.win.editor.set_lock(pid, on=not locked))
        menu.addAction("Duplicate", lambda: self.win.editor.duplicate(pid))
        if edits.can_join(self.win.spec, pid):  # Phase 7
            menu.addAction("Join with the next part", lambda: self.win.editor.join(pid)).setEnabled(not locked)
        menu.addAction("Move up", lambda: self.win.editor.move_by(pid, -1)).setEnabled(i > 0 and not locked)
        menu.addAction("Move down", lambda: self.win.editor.move_by(pid, 1)).setEnabled(i < len(ids) - 1 and not locked)
        if p["type"] == "focus" and len(sb.target_items(p.get("target"))) > 1:
            menu.addAction("Make a close-up for each", lambda: self.win.editor.split_closeup(pid))
        from . import groups as G  # 2026-12-18
        if p["type"] not in ("card", "clip"):
            from . import gui_chimerax
            menu.addAction("Continue in ChimeraX…", lambda: gui_chimerax.continue_in(self.win, pid))
        g = G.group_of(self.win.spec, pid)
        if g is None:
            menu.addAction("Group parts…", lambda: self.win.editor.group(pid))
        else:
            self.win.editor.group_menu(g["id"], menu)
        menu.addSeparator(); menu.addAction("Delete", lambda: self.win.editor.delete(pid)).setEnabled(not locked)
        return menu

    def refresh_lines(self):
        """Every line's name, length and note, without touching any box (also after each new plan)."""
        for pid in self.rows:
            self.refresh_line(pid)

    def refresh_line(self, pid):
        r, p = self.rows[pid], self.part(pid)
        if p is None:
            return
        r["on"].blockSignals(True); r["on"].setChecked(bool(p.get("on", True))); r["on"].blockSignals(False)
        r["pad"].setVisible(edits.part_locked(p)); r["on"].setEnabled(not edits.part_locked(p))
        r["name"].setText(sb.part_name(p, self.win.spec, self.win.st.ds)); r["dur"].setText(f"{self._played(p):.1f} s")
        why = self._reason(p)
        r["note"].setText(why); r["note"].setVisible(bool(why))
        r["name"].setStyleSheet(DIM if why else ""); r["on"].setToolTip(why or "Untick to leave this part out of the movie without deleting it")
        if pid == self.open_id:
            self._title(pid)

    def _played(self, p):
        """Seconds of the movie a part takes: its own length, by the speed of its group."""
        from .groups import speed_of
        return float(p.get("seconds", 5)) / speed_of(self.win.spec, p["id"])

    def _title(self, pid):
        """The inspector's heading for the selected part: its number, name, kind and length, in its timeline colour."""
        p = self.part(pid); n = [q["id"] for q in self.win.spec["shots"]].index(pid) + 1
        why = self._reason(p)
        sub = f"{TYPE_NAMES.get(p['type'], p['type'] + 's')[:-1].capitalize()} · {float(p.get('seconds', 5)):.1f} s" + (
            f", played in {self._played(p):.1f} s" if abs(self._played(p) - float(p.get("seconds", 5))) > 1e-6 else "") + (f" · {why}" if why else "")
        self.win.inspector.title("part", f"Part {n}: {sb.part_name(p, self.win.spec, self.win.st.ds)}", sub, part_colour(p))
        self.sync_lock(pid)

    def sync_lock(self, pid):
        """The padlock above the settings, and the settings greyed out while the part is locked."""
        from .gui_icons import set_icon
        p = self.part(pid); on = edits.part_locked(p); b = self.lock_btn
        b.blockSignals(True); b.setChecked(on); b.blockSignals(False); b.setVisible(p is not None)
        b.setText("Locked: click to unlock" if on else "Lock this part"); set_icon(b, "lock" if on else "lock_open", 18)
        self.details.setEnabled(not on)

    # ---- opening and closing ----
    def toggle(self, pid):
        plan = self.win.timeline.canvas.plan
        if self.open_id == pid and plan is not None and sb.part_at_frame(plan, self.win.timeline.frame) != pid \
                and sb.main_range(plan, pid) is not None:  # (selected, but the picture shows another part: go to it)
            self.win.req = {"at": {"part": pid, "u": 0}}; self.win.schedule(0)
        elif self.open_id == pid:
            self.win.clicks.end_for(None); self.close_open(); self.win.selected_part = None; self.win.timeline.set_selected(None)
        else:
            self.open(pid)

    def close_open(self, sync=True):
        self._filled = None
        r = self.rows.get(self.open_id)
        if r:
            clear_layout(r["form"]); r["details"].setVisible(False)
            r["box"].setProperty("selected", False); restyle(r["box"])
        self.open_id = None; self.lock_btn.setVisible(False)
        if sync:
            self.win.inspector.sync()

    def open(self, pid, select=True, front=True):
        """Open one line (closing the others); select=True also selects the part on the timeline and shows it. front=False
        (the lines were made again, e.g. by Undo): what the inspector shows, a structure or the look, stays (2026-12-23)."""
        if pid not in self.rows:
            return
        self.win.clicks.end_for(pid)
        self.close_open(sync=False); self.open_id = pid; r = self.rows[pid]
        self.fill_details(pid); r["details"].setVisible(True)
        if front and getattr(self.win, "selected_structure", None) is not None:
            self.win.select_structure(None, sync=False)  # one thing in the inspector: the part chosen now
        self._title(pid)
        if front:
            self.win._insp_last = "part"
        self.win.inspector.sync()
        r["box"].setProperty("selected", True); restyle(r["box"])  # (the design's selected row)
        if select:
            self.win.selected_part = pid; self.win.timeline.set_selected(pid)
            if self.win.timeline.canvas.parts.get(pid):
                self.win.req = {"at": {"part": pid, "u": 0}}; self.win.schedule(0)
            self.win.editor.refresh_buttons()
        QtC.QTimer.singleShot(0, self, lambda: self.scroll_to(pid))

    def scroll_to(self, pid):
        r = self.rows.get(pid); w = self.parentWidget()
        while w is not None and not isinstance(w, QtW.QScrollArea):
            w = w.parentWidget()
        if r and w is not None:
            w.ensureWidgetVisible(r["box"], 0, 20); w.horizontalScrollBar().setValue(0)

    # ---- settings ----
    def set_on(self, pid, on):
        if self.win.editor.is_locked(pid):
            self.refresh_line(pid); return
        # 3.6: ticking a part no longer opens it (the open part's settings stayed put only when it was that part)
        edits.set_part(self.win.spec, pid, on=bool(on)); self.win.editor.commit()

    def set(self, pid, key, value, rebuild=False):
        self.set_many(pid, {key: value}, rebuild)

    def set_many(self, pid, changes, rebuild=False):
        """Set several keys of a part at once (None removes one): one Undo step (Phase 9: a camera move)."""
        p = self.part(pid)
        if p is None or self.win.editor.is_locked(pid):
            return
        targets = [p]
        if (edits.piece_of(p) is not None
                and any(k in MOTION_KEYS and p.get(k) != v for k, v in changes.items())):  # Phase 7: a piece of a split part
            import tomoreveal.gui_movie as me
            org = edits.piece_of(p)
            asked_for = (pid, org, tuple(sorted(changes)))
            if getattr(self, "_both_for", None) == asked_for:  # the same setting again (a slider step, a keystroke):
                how = "both"                                   # asked once while the part stays open
            else:
                how = me.ask_split_change(self.win, p)
                self._both_for = asked_for if how == "both" else None
            if how is None:
                self.fill_details(pid); return  # (the box shows the old value again)
            org = edits.piece_of(p)
            if how == "both":
                targets = [q for q in self.win.spec["shots"] if edits.piece_of(q) == org and not edits.part_locked(q)]
            else:
                p.pop("span", None); p.pop("split_from", None); rebuild = True  # (the other pieces keep their stretches)
        for q in targets:
            for key, value in changes.items():
                if value is None:
                    q.pop(key, None)
                else:
                    q[key] = copy.deepcopy(value)
        self.refresh_line(pid); self.win.editor.changed(); self.win._sweep_hint(); self.win.schedule()
        if rebuild:
            self.fill_details(pid)
        elif self._filled is not None and self._filled[0] == pid:
            self._filled = (pid, self._detail_key(pid))  # the box that changed already shows the new value

    def forget_split_answer(self):
        """'Change both halves' is asked again at the next change of a split piece."""
        self._both_for = None

    def fill_details(self, pid):
        """Make the settings of one part (again)."""
        if getattr(self, "_both_for", None) and self._both_for[0] != pid:
            self._both_for = None
        self._fill_details(pid); self.win.levels.part_rows(self, pid)
        if self.part(pid) is not None:
            self._filled = (pid, self._detail_key(pid))  # after the rows: making them may tidy the part

    def _fill_details(self, pid):
        r, p = self.rows[pid], self.part(pid)
        form = r["form"]; clear_layout(form); self.win.levels.begin("part", pid)
        QtC.QTimer.singleShot(0, self.win, self.win.apply_help)  # tooltips for the new rows
        add = form.addRow
        t = p["type"]
        if t == "slide":
            self._slide_rows(pid, p, form)
            self._view_rows(pid, p, form)
        elif t == "overview":
            from .gui_moves import move_rows
            move_rows(self, pid, p, form)
            kind = moves.move_of(p)["kind"]
            if kind not in ("none",):
                steady = QtW.QCheckBox("Keep the size steady during the turn"); steady.setChecked(bool(p.get("steady_zoom")))
                steady.setToolTip("The camera keeps one distance for the whole turn, so the tomogram does not swing closer "
                                  "and further away (it is a little smaller, so no corner leaves the picture). Turns "
                                  "around any axis but Z always keep one distance.")
                steady.toggled.connect(lambda on: self.set(pid, "steady_zoom", bool(on) or None))
                gentle = QtW.QCheckBox("Start gently"); gentle.setChecked(p.get("ease_start") in ("gentle", "very_gentle"))
                gentle.setToolTip("The turn starts slowly instead of at full speed")
                gentle.toggled.connect(lambda on: self.set(pid, "ease_start", "gentle" if on else None))
                add("Motion", _hrow(steady, gentle))
                own = p.get("view") or {}
                free = orient.view_rot(own) if ("rot" in own or "tilt" in own or "az" in own) else orient.view_rot(self.win.spec.get("view"))
                if free is not None and moves.move_of(p)["axis"] == "z" and kind in ("turn", "spin", "rock"):  # free rotation: only a rolled or tipped view needs it
                    up = QtW.QCheckBox("Keep the tomogram upright while it turns"); up.setChecked(bool(p.get("keep_upright")))
                    up.setToolTip("This view is turned freely. Ticked, the turn first sets the tomogram's Z axis "
                                  "upright on the screen (the roll is taken out); left empty, the view turns as it is")
                    up.toggled.connect(lambda on: self.set(pid, "keep_upright", bool(on) or None))
                    add("", up)
            self._view_rows(pid, p, form)
        elif t == "hold" and p.get("step_camera"):  # 2026-12-17 Steps: its camera is moved in the picture
            ch = _spin(0.0, 30.0, sb.step_of(p)["change"], lambda v: self.set(pid, "step", {"change": float(v)}), step=0.5,
                       suffix=" s", decimals=1)
            ch.setToolTip("How long the change from the part before takes (gently); the step then holds still for its "
                          "Duration. 0: a cut.")
            add("Change takes", ch)
            how = QtW.QLabel("Turn, move or zoom the view in the picture to set where this step looks from.")
            how.setWordWrap(True); how.setStyleSheet(DIM); form.addRow(how)
            from .gui_moves import move_rows  # 2026-12-18 (the user): then rock, spin or turn around what it looks at
            move_rows(self, pid, p, form)
        elif t == "hold":
            self._view_rows(pid, p, form)
        elif t == "focus":
            self._focus_rows(pid, p, form)
            self._lock_row(pid, p, form)
        elif t == "card":
            from .gui_cards import card_rows
            card_rows(self, pid, p, form)
        elif t == "clip":  # PLAN-3.7 15
            from .gui_clips import clip_rows
            clip_rows(self, pid, p, form)
        elif t == "path":
            from .gui_paths import path_rows
            path_rows(self, pid, p, form)
            self._lock_row(pid, p, form)
        if t == "focus" and isinstance(p.get("swap"), dict):  # 2026-12-13: the segmentation turns into a model
            from .gui_models import swap_rows
            swap_rows(self, pid, p, form)
        if t not in ("card", "clip"):  # 2026-12-16: chains of a model hidden in this part only; one model into another
            from .gui_models import morph_rows, part_chain_rows, part_form_rows
            part_form_rows(self, pid, p, form)
            part_chain_rows(self, pid, p, form)
            morph_rows(self, pid, p, form)
        if t == "hold":  # PLAN-looks 8.4: a painted cross-section's depth
            from .gui_section import section_rows
            section_rows(self, pid, p, form)
        from . import groups as G  # 2026-12-18: the group this part is in, and its speed
        g = G.group_of(self.win.spec, pid)
        if g is not None:
            sp = QtW.QSpinBox(); sp.setRange(int(G.SPEED_RANGE[0] * 100), int(G.SPEED_RANGE[1] * 100)); sp.setSingleStep(25)
            sp.setSuffix(" %"); sp.setValue(int(round(g["speed"] * 100))); sp.setKeyboardTracking(False)
            sp.setToolTip(f"How fast every part of {g['name']} plays ({len(g['ids'])} parts): 200 % is twice as fast")
            sp.valueChanged.connect(lambda v, gid=g["id"]: self.win.editor.group_speed(gid, v / 100.0))
            ug = QtW.QPushButton("Ungroup"); ug.setToolTip(f"The parts of {g['name']} play at their own speed again")
            ug.clicked.connect(lambda _=False, gid=g["id"]: self.win.editor.ungroup(gid))
            lab = QtW.QLabel(f"{g['name']}, speed"); lab.setToolTip("This part is in a group played faster or slower")
            self.win._group_speed = sp
            add("Group", _hrow(lab, sp, ug))
        if t in ("focus", "overview", "hold") and not (t == "hold" and p.get("step_camera")):  # PLAN-3.7 Phase 11
            # (2026-12-18, the user: a step needs no Move objects; models are moved in the picture, Steps stage 2)
            from .gui_objects import object_rows
            object_rows(self, pid, p, form)
        if t == "clip":  # a video: no structures, slice or camera of this movie
            add("Duration", _spin(0.1, 36000, float(p.get("seconds", 5)), lambda v: self._clip_length(pid, v)))
            from .gui_richtext import RichText
            cap = RichText(p.get("caption", ""), p.get("caption_runs"), single=True,
                           placeholder="text shown at the bottom while this part plays",
                           tip="The caption of this part, shown at the bottom while it plays (with Labels: show them over the clip)")
            cap.textChanged.connect(lambda txt: self.set(pid, "caption", txt))
            cap.finished.connect(lambda: self.set(pid, "caption_runs", cap.runs())); add("Caption", cap); r["caption"] = cap
            from .gui_overlays import part_overlay_row
            ovr = part_overlay_row(self.win, pid, p); r["overlays"] = ovr; add("On the picture", ovr)
            self._fold_more(t, form); return
        from .gui_objects import go_row
        go_row(self, pid, p, form)
        from .gui_cuts import part_rows as cut_rows  # PLAN-3.7 10.1
        cut_rows(self, pid, p, form)
        if t != "card" and bool((self.win.info or {}).get("has_tomogram")) and sb.slice_region(p) is None:
            self._crop_rows(pid, p, form)  # PLAN-3.7 10.5 D2
        if t != "card" and bool((self.win.info or {}).get("has_tomogram")):  # 10.6
            th = _combo((("as the movie", None),) + tuple(("1 slice" if n == 1 else f"{n} slices averaged", n) for n in (1, 3, 5, 7, 9)),
                        p.get("slice_thickness"), lambda v: self.set(pid, "slice_thickness", v))
            th.setToolTip("How many neighbouring slices this part averages (the movie's choice is in the Look step). "
                          "More: less noise, but detail across the slice blurs.")
            form.addRow("Slice thickness", th)
        add("Duration", _spin(0.2, 120, float(p.get("seconds", 5)), lambda v: self.set(pid, "seconds", v)))
        from .gui_richtext import RichText
        cap = RichText(p.get("caption", ""), p.get("caption_runs"), single=True,
                       placeholder="text shown at the bottom while this part plays",
                       tip="The caption of this part, shown at the bottom while it plays. Select words and use B, I, x² or x₂ "
                           "to style them")
        cap.textChanged.connect(lambda txt: self.set(pid, "caption", txt))
        cap.finished.connect(lambda: self.set(pid, "caption_runs", cap.runs())); add("Caption", cap); r["caption"] = cap
        from .gui_overlays import part_overlay_row
        ovr = part_overlay_row(self.win, pid, p); r["overlays"] = ovr
        if t == "card":
            add("On the picture", ovr); self._fold_more(t, form); return
        tomo = self.win._tomo_row(p); add("", tomo); r["tomo"] = tomo
        add("On the picture", ovr)
        if t in ("slide", "overview", "focus"):
            ee = _combo(ENDS, p.get("ease_end", "sudden"), lambda v: self.set(pid, "ease_end", v))
            ee.setToolTip("Whether this part's own motion (a slide, a turn) slows down gently before it ends, or stops as it is")
            add("Slow down at the end", ee)
        self._fold_more(t, form)
        self._effects_rows(pid, p, form)
        self._transition_rows(pid, p, form)

    EFFECT_ROWS = (("Look", "style"), ("Soft shadows", "shadow"), ("Outlines", "outline"), ("Depth fade", "depth_fade"), ("Membranes", "membranes"),
                   ("Smoother membranes", "soften"), ("Shadows on the slice", "tomo_shadow"), ("In colour here", "in_colour"))

    def _effects_rows(self, pid, p, form):
        """Effects in this part only (3.5): shadows, outlines, depth fade, membranes. "As in the Look step" = the whole movie."""
        from .look import OLD_LOOKS
        own = sb.part_look(p); n = len(own)
        fd = Fold(f"Look and effects in this part ({n} changed)" if n else "Look and effects in this part", key="part_effects",
                  tip="A look of its own for this part (for example Ceramic in the overview and see-through membranes in a "
                      "close-up), or effects on or off in this part only. 'As in the Look step' follows the Look step, which "
                      "sets them for the whole movie. Changes blend in smoothly at the start of the part.")

        combos = {}

        def choose(name, v, also=None):
            q = self.part(pid)
            if q is None:
                return
            cur = sb.part_look(q)
            for k, val in [(name, v)] + list((also or {}).items()):
                if val is None:
                    cur.pop(k, None)
                else:
                    cur[k] = val
                if k in combos:  # keep a combo that changed along in step
                    ch = sb.PART_LOOK[k]
                    combos[k].setCurrentIndex(next((i for i, (_, d) in enumerate(ch) if d == val and (val is not None or i == 0)), 0))
            self.set(pid, "look", cur or None)
            if name == "soften" and self.win.st.ren is not None:  # a cancelled flat sheet may be asked for again (3.7 3.3)
                self.win.st.ren.surfaces_failed.clear()
            m = len(cur); fd._text = f"Look and effects in this part ({m} changed)" if m else "Look and effects in this part"
            fd.button.setText(fd._text)
        for label, name in self.EFFECT_ROWS:
            cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(8)
            choices = sb.PART_LOOK[name]; cur = own.get(name)
            if name == "style":  # a look no longer offered stays in the list only where the part uses it
                old = {d for _, d in OLD_LOOKS}; choices = tuple(c for c in choices if c[1] not in old or c[1] == cur)
            for t, d in choices:
                cb.addItem(t)
            cb.setCurrentIndex(next((i for i, (_, d) in enumerate(choices) if d == cur and (cur is not None or i == 0)), 0))
            cb.activated.connect(lambda j, name=name, choices=choices: choose(name, choices[j][1])); combos[name] = cb
            cb.setToolTip("A whole look for this part only (the background stays the movie's); the rows below can still "
                          "change single effects" if name == "style" else
                          "Smoother surfaces of the membranes (structures ticked 'Treat as membrane') in this part only. "
                          "Thin parts are kept. The first time, the smoother surfaces take a few seconds to make. 'Flat sheet' "
                          "draws each membrane as a sheet of even thickness (its own flat settings in the Structures step); "
                          "on large data this can take a minute or more, and the movie waits for it" if name == "soften" else
                          "With the look Clay with colour: what keeps its colour in this part: the structures the close-up "
                          "is about, the structures ticked 'Keep in colour' in the Look step, or both" if name == "in_colour" else
                          f"{label} in this part: as in the Look step (the whole movie), or its own choice")
            fd.form.addRow(label, cb)
            if name == "outline":
                fd.form.addRow("Outline these", self._outline_only_button(pid, choose))
        fd.form.addRow("Style of", self._part_style_row(pid, choose))  # PLAN-3.7 12
        form.addRow(fd)

    def _part_style_row(self, pid, choose):
        """PLAN-3.7 12: one structure's style and colours in this part: [structure] [style] [colour by]. Its other
        settings (line width, ramp, the structure measured to) are the structure's own, in the Structures step."""
        from . import surface_styles as ss
        from .gui_widgets import flow_row
        from .look import STYLES
        own = sb.part_look(self.part(pid) or {}).get("styles") or {}
        which = QtW.QComboBox(); which.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); which.setMinimumContentsLength(8)
        for c in self.win.listed_structures(mesh_only=True):
            which.addItem(self._name(c["key"]) + (" *" if c["key"] in own else ""), c["key"])
        which.setToolTip("The structure whose style changes in this part (* : changed here)")
        kind = QtW.QComboBox(); kind.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); kind.setMinimumContentsLength(8)
        kind.addItem("as in the Structures step", None)
        for t, d in STYLES:
            kind.addItem(t, d)
        kind.setToolTip("Its style in this part only, for example a mesh in a close-up (the change blends in at the part's start)")
        by = QtW.QComboBox(); by.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); by.setMinimumContentsLength(8)
        by.addItem("its usual colours", None)  # (2026-12-17: "colours as in the Structures step" was wider than the line)
        for t, d in ss.BY:
            by.addItem(t, d)
        by.setToolTip("Its colours in this part only: its own colour or a measurement (the measurement's settings are the "
                      "structure's own, in the Structures step)")

        def show():
            k = which.currentData(); mine = (sb.part_look(self.part(pid) or {}).get("styles") or {}).get(k) or {}
            kind.setCurrentIndex(max(0, kind.findData(mine.get("kind"))) if mine.get("kind") else 0)
            b = (mine.get("colour_by") or {}).get("by")
            by.setCurrentIndex(max(0, by.findData(b)) if b else 0)

        def put(field, v):
            k = which.currentData(); q = self.part(pid)
            if k is None or q is None:
                return
            styles = dict(sb.part_look(q).get("styles") or {}); mine = dict(styles.get(k) or {})
            if field == "kind":
                mine.pop("kind", None) if v is None else mine.__setitem__("kind", v)
            else:
                mine.pop("colour_by", None) if v is None else mine.__setitem__("colour_by", {"by": v})
            if mine:
                styles[k] = mine
            else:
                styles.pop(k, None)
            choose("styles", styles or None)
            i = which.currentIndex(); which.setItemText(i, self._name(k) + (" *" if mine else ""))
        which.activated.connect(lambda _j: show())
        kind.activated.connect(lambda j: put("kind", kind.itemData(j)))
        by.activated.connect(lambda j: put("colour_by", by.itemData(j)))
        show()
        self._part_style = dict(which=which, kind=kind, by=by)  # (tests)
        return flow_row(which, kind, by)

    def _outline_only_button(self, pid, choose):
        """Which structures get an outline in this part: every one (as in the Structures step) or the ticked ones only."""
        b = QtW.QToolButton(); b.setPopupMode(QtW.QToolButton.InstantPopup)
        b.setToolButtonStyle(QtC.Qt.ToolButtonTextOnly); menu = StayOpenMenu(b); b.setMenu(menu)
        b.setToolTip("Outlines on some structures only, in this part: tick the ones to outline. 'Every structure' follows the "
                     "outline boxes in the Structures step. If outlines are off, picking structures turns them on (medium) "
                     "in this part.")

        def structures():
            return self.win.listed_structures(mesh_only=True)

        def label():
            only = sb.part_look(self.part(pid) or {}).get(sb.OUTLINE_ONLY)
            if only is None:
                text = "every structure"
            elif not only:
                text = "none"
            else:
                names = [self._name(k) for k in only]
                text = ", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2 else "")
            b.setText(text)

        def outlines_off(own):
            from .look import LOOK_PRESETS, style35
            if own.get("outline"):
                return own["outline"] == "off"
            if own.get("style") in LOOK_PRESETS:
                return LOOK_PRESETS[own["style"]].get("outline", "off") == "off"
            return style35(self.win.spec).get("outline", "off") == "off"

        def put(only):
            q = self.part(pid)
            if q is None:
                return
            own = sb.part_look(q)
            also = {"outline": "medium"} if only is not None and outlines_off(own) else None  # picked structures should show
            choose(sb.OUTLINE_ONLY, only, also)
            label()

        def toggle(key, on):
            own = sb.part_look(self.part(pid) or {}); only = own.get(sb.OUTLINE_ONLY)
            if only is None:  # start from what the Structures step outlines
                only = [c["key"] for c in structures() if not (self.win.spec.get("classes", {}).get(c["key"]) or {}).get("no_outline")]
            only = [k for k in only if k != key] + ([key] if on else [])
            put(only)

        def fill():
            menu.clear(); only = sb.part_look(self.part(pid) or {}).get(sb.OUTLINE_ONLY)
            a = menu.addAction("Every structure (as in the Structures step)"); a.setCheckable(True); a.setChecked(only is None)
            a.triggered.connect(lambda _=False: put(None))
            menu.addSeparator()
            for c in structures():
                on = (c["key"] in only) if only is not None else not (self.win.spec.get("classes", {}).get(c["key"]) or {}).get("no_outline")
                a = menu.addAction(self._name(c["key"])); a.setCheckable(True); a.setChecked(on)
                a.toggled.connect(lambda v, key=c["key"]: toggle(key, v))
        menu.aboutToShow.connect(fill); menu.after = fill; label()
        return b

    def _clip_length(self, pid, v):
        """A clip's Duration: the stretch used ends later or earlier (never past the file's end)."""
        p = self.part(pid)
        if p is None:
            return
        from .clips import start_of
        dur = float(p.get("duration") or 0) or None
        v = float(v) if dur is None else min(float(v), max(0.1, dur - start_of(p)))
        self.set(pid, "seconds", round(v, 4))

    def _fold_more(self, t, form):
        """Put the less used rows of a part under "More settings" (closed unless the user opened it before)."""
        fd = Fold("More settings", key=f"part_more_{t}", tip="What is shown on the picture, and finer settings of this part")
        if fold_rows(form, MORE_ROWS.get(t, ()), fd):
            form.addRow(fd); self.win.levels.part_more(self, fd, MORE_ROWS[t])
        else:
            fd.deleteLater()

    def transition_heading(self, pid):
        """"Transition from part 3 to part 4" (positions among all parts, as numbered on the timeline)."""
        shots = self.win.spec["shots"]; ids = [q["id"] for q in shots]
        if pid not in ids:
            return "Transition"
        i = ids.index(pid); prev = next((j for j in range(i - 1, -1, -1) if shots[j].get("on", True)), None)
        return f"Transition from part {prev + 1} to part {i + 1}" if prev is not None else f"Transition into part {i + 1} (from the start)"

    def _transition_rows(self, pid, p, form):
        """The transition into this part (3.5): kind, length, how it leaves and arrives, overlaps, straight or arc."""
        r = self.rows[pid]; tin = transition_of(p)

        def set_tr(**kw):
            q = self.part(pid)
            if q is not None:
                cur = transition_of(q); cur.update(kw)
                self.set(pid, "transition_in", cur); pic.setPixmap(speed_picture(cur))
        head = QtW.QLabel(f"<b>{self.transition_heading(pid)}</b>"); r["transition_head"] = head
        fd = Fold("", key="part_transition", header=head, tip="How the movie gets from the previous part to this one")
        form.addRow(fd); form = fd.form; r["transition_fold"] = fd
        trs = p.get("transition")
        secs = _spin(-0.1, 10, -0.1 if trs is None else float(trs), lambda v: self.set(pid, "transition", None if v < 0 else v),
                     step=0.1, special="automatic")
        secs.setToolTip("Seconds of the transition into this part; 0 cuts straight to it")
        kind = _combo(TRANSITION_KINDS, tin["kind"], lambda v: set_tr(kind=v))
        kind.setToolTip("Camera flight, a cut, a cross-dissolve, or a fade through black or white")
        step = sb.step_of(p) is not None and bool(p.get("step_camera"))
        if not step:  # (2026-12-23: a step flies over its own Change time: kind, seconds and overlap did nothing there)
            form.addRow("Kind", _hrow(kind, secs))
        pic = QtW.QLabel(); pic.setPixmap(speed_picture(tin)); pic.setToolTip("Speed during the transition: high where the curve is high")
        leave = _combo(EASE_CHOICES, tin["ease_out_prev"], lambda v: set_tr(ease_out_prev=v)); leave.setToolTip("How gently the camera leaves the previous part")
        arrive = _combo(EASE_CHOICES, tin["ease_in_next"], lambda v: set_tr(ease_in_next=v)); arrive.setToolTip("How gently the camera arrives at this part")
        form.addRow("Leave / arrive", _hrow(leave, arrive, pic))
        op = _spin(0, 10, tin["overlap_prev"], lambda v: set_tr(overlap_prev=v), step=0.1)
        op.setPrefix("before "); op.setToolTip("Start the transition this many seconds before the previous part ends (its motion goes on meanwhile)")
        on = _spin(0, 10, tin["overlap_next"], lambda v: set_tr(overlap_next=v), step=0.1)
        on.setPrefix("into "); on.setToolTip("This part's own motion already starts this many seconds before the transition ends")
        if not step:
            form.addRow("Overlap", _hrow(op, on))
        path = _combo((("straight", "straight"), ("arc (a little higher in the middle)", "arc")), tin["path"], lambda v: set_tr(path=v))
        path.setToolTip("Fly straight, or a little higher in the middle (for long moves)")
        form.addRow("Flight path", path)
        r["transition_rows"] = (head, kind, secs, leave, arrive, op, on, path)

    def _lock_row(self, pid, p, form):
        """Lock the view of this part: it keeps its camera however the preview is moved, and the preview cannot move it.
        Shown only for a part locked this way before (older projects), so it can be unticked: 'Lock this part' at the
        top of the settings does the same and more (the user found two locks confusing)."""
        if not p.get("locked"):
            return
        cb = QtW.QCheckBox("Lock the view of this part"); cb.setChecked(bool(p.get("locked")))
        cb.setToolTip("The part keeps the camera position it has now, whatever happens to the main view, and moving around in "
                      "the preview cannot change it by accident while the playhead is in this part. Untick to change it again.")
        cb.toggled.connect(lambda on: self.lock(pid, on))
        form.addRow("", cb)

    def lock(self, pid, on):
        """Lock: a part that follows the main view gets that view as its own first, so it stays as it looks now."""
        p = self.part(pid)
        if p is None:
            return
        if self.win.editor.is_locked(pid):
            return
        if on:
            self.own_view(p); p["locked"] = True
        else:
            p.pop("locked", None)
        self.win.editor.commit(select=pid)  # (its settings are made again by sync: the part changed)
        self.win.say("The view of this part is locked." if on else "The view of this part can be changed again.", "ok")

    def own_view(self, p):
        """A part that follows the main view gets that view as its own (locking keeps it as it looks now)."""
        main = self.win.spec["view"]
        if p["type"] in ("overview", "slide", "hold") and not p.get("view"):
            p["view"] = dict(tilt=float(main["tilt"]), az=float(main["az"]), zoom=float(main.get("zoom", 1.0)),
                             **({"pan": list(main["pan"])} if main.get("pan") else {}), **orient.free_keys(main))
        elif p["type"] == "focus":
            v = p.get("view") if isinstance(p.get("view"), dict) else {}
            p["view"] = dict(v, az=float(v.get("az", main["az"])))  # the angle it is seen from stays
            if p.get("tilt") is None:
                p["tilt"] = float(max(float(main.get("tilt", 42)), 50))

    def _view_rows(self, pid, p, form):
        """View: the main view, or this part's own camera position (Tilt, Rotate, Zoom), and the lock."""
        own = bool(p.get("view")); locked = edits.view_locked(p)
        main = self.win.spec["view"]

        def choose(v):
            self.set(pid, "view", dict(tilt=float(main["tilt"]), az=float(main["az"]), zoom=float(main["zoom"]), **orient.free_keys(main))
                     if v == "own" else None,
                     rebuild=True)
        vc = _combo((("main view", "main"), ("own view", "own")), "own" if own else "main", choose)
        vc.setToolTip("The main view, or a camera position of this part's own (for example one slice seen from the top and "
                      "zoomed in). With its own view, dragging, scrolling and right-dragging in the preview change it while "
                      "this part is selected and the playhead is in it.")
        vc.setEnabled(not locked)
        form.addRow("View", vc)
        self._lock_row(pid, p, form)
        if not own:
            return
        vw = p["view"]; self.view_sliders = {}

        def slider(key, lo, hi, scale, fmt):
            row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
            s = QtW.QSlider(QtC.Qt.Horizontal); s.setRange(lo, hi); s.setValue(int(round(float(vw.get(key, 0)) * scale)))
            val = QtW.QLabel(fmt(s.value())); val.setFixedWidth(52)

            def moved(x, key=key):
                val.setText(fmt(x)); cur = dict(self.part(pid).get("view") or {}); cur[key] = x / scale
                if key in ("tilt", "az"):
                    cur.pop("rot", None)  # (a new tilt or turn: the plain turntable view of those numbers)
                self.set(pid, "view", cur)
                if getattr(self, "angle_row", None) is not None:
                    self.angle_row.sync()
            s.valueChanged.connect(moved); h.addWidget(s, 1); h.addWidget(val)
            self.view_sliders[key] = (s, val, scale, fmt)
            return row
        form.addRow("Tilt", slider("tilt", 0, 180, 1, lambda x: f"{x}\u00b0"))
        form.addRow("Rotate", slider("az", -180, 180, 1, lambda x: f"{x}\u00b0"))
        form.addRow("Zoom", slider("zoom", 30, 800, 100, lambda x: f"{x / 100:.2f}x"))
        from .gui_viewcube import AngleRow
        self.angle_row = AngleRow(self.win, pid); self.angle_row.setEnabled(not locked)
        fine = Fold("Exact angles", "exact_angles", tip="The same view as typed turns around X, Y and Z")
        fine.form.addRow(self.angle_row); form.addRow(fine)  # typed angles (free rotation Phase 4)
        for s, val, _, _ in self.view_sliders.values():
            s.setEnabled(not locked)

    def show_view(self, pid):
        """The part's view was changed by dragging in the preview: move its sliders along (without changing it again)."""
        if pid != self.open_id or not getattr(self, "view_sliders", None):
            return
        vw = (self.part(pid) or {}).get("view") or {}
        try:
            if getattr(self, "angle_row", None) is not None and self.angle_row.pid == pid:
                self.angle_row.sync()
        except RuntimeError:  # rebuilt meanwhile
            pass
        for key, (s, val, scale, fmt) in self.view_sliders.items():
            try:
                s.blockSignals(True); s.setValue(int(round(float(vw.get(key, 0)) * scale))); val.setText(fmt(s.value()))
            except RuntimeError:  # the sliders were rebuilt meanwhile
                pass
            finally:
                try:
                    s.blockSignals(False)
                except RuntimeError:
                    pass

    def _slide_rows(self, pid, p, form):
        from .parts import slice_angle, slice_axis
        dims = (self.win.info or {}).get("dims", [1, 1, 1]); ax = slice_axis(p)
        tilted = slice_angle(p) is not None  # (after PLAN-3.7, 10.2.5)
        nz = dims["xyz".index(ax)] if len(dims) == 3 else 1
        # PLAN-3.7 10.2: along Z (through the slices, as always), or a side section moving along X or Y
        along = _combo(SLIDE_AXES, "any" if tilted else ax, lambda v: self.set_many(pid, {
            "slice_axis": None if v == "z" else v,
            "slice_angle": (p.get("slice_angle") or {"tilt": 30.0, "turn": 0.0}) if v == "any" else None,
            **{k: ("first" if k == "from" else "last") for k in ("from", "to") if isinstance(p.get(k), (int, float))
               and not isinstance(p.get(k), bool)}}, rebuild=True))
        along.setToolTip("Z: the slice moves up or down through the tomogram, as always. X or Y: a side section of the "
                         "tomogram moves across it, and the structures show beyond it. Any angle: a plane tilted as you "
                         "choose sweeps through it. The 2D slices view stays on Z.")
        reg = sb.slice_region(p)
        if reg is not None:  # PLAN-3.7 10.5: a close-up of a region of the slice (along Z only)
            self._region_rows(pid, p, form, reg); return
        form.addRow("Slide along", along)
        if tilted:
            self._angle_rows(pid, p, form)
        for key, label, choices in (("from", "From", SLIDE_ENDS), ("to", "To", SLIDE_ENDS[:2] + SLIDE_ENDS[3:])):
            if tilted:  # (the plane's own first and last place; no numbers)
                choices = tuple((t.replace("slice", "place").replace("where the place is", "where it is"), d)
                                for t, d in choices if d != "number")
            val = p.get(key); mode = "number" if isinstance(val, int) else val
            row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
            num = QtW.QSpinBox(); num.setRange(1, nz); num.setPrefix("slice " if ax == "z" else f"{ax} ")
            num.setValue((val + 1) if isinstance(val, int) else 1)
            num.valueChanged.connect(lambda v, key=key: self.set(pid, key, int(v) - 1))

            def pick(v, key=key, num=num):
                if v == "number" and num.isHidden():  # 2026-12-23: from the slice it is at now (it jumped to slice 1)
                    fs = [f for f in (self.win.editor.plan.frames if self.win.editor.plan else []) if f.get("part") == pid and f.get("phase") == "main"]
                    k = fs[0 if key == "from" else -1].get("k" if ax == "z" else "ak") if fs else None
                    num.blockSignals(True); num.setValue(int(round(k)) + 1 if k is not None else 1); num.blockSignals(False)
                num.setVisible(v == "number"); self.set(pid, key, int(num.value()) - 1 if v == "number" else v)
            cb = _combo(choices, mode, pick)
            h.addWidget(cb, 1); h.addWidget(num); num.setVisible(mode == "number"); form.addRow(label, row)
        items = STRUCTURES if ax == "z" else tuple(("beyond the section", d) if d == "above" else (t, d) for t, d in STRUCTURES)
        form.addRow("Structures", _combo(items, p.get("structures", "keep"), lambda v: self.set(pid, "structures", v)))
        form.addRow("Pause before", _spin(0, 10, float(p.get("pause_before", 0)), lambda v: self.set(pid, "pause_before", v), step=0.25))
        form.addRow("Pause after", _spin(0, 10, float(p.get("pause_after", 0)), lambda v: self.set(pid, "pause_after", v), step=0.25))

    CROP_OUTLINES = (("no outline", None), ("white outline", "#ffffff"), ("amber outline", "#f0b41e"), ("black outline", "#000000"))

    def _angle_rows(self, pid, p, form):
        """10.2.5: the plane's direction, typed (tilt from Z, turn around Z) or taken from the camera."""
        a = p.get("slice_angle") or {}
        tilt = QtW.QDoubleSpinBox(); tilt.setRange(0.0, 180.0); tilt.setDecimals(0); tilt.setSuffix("° tilt")
        tilt.setValue(float(a.get("tilt", 30.0))); tilt.setToolTip("How far the plane leans from a flat Z slice (0°: flat, 90°: upright)")
        turn = QtW.QDoubleSpinBox(); turn.setRange(0.0, 359.0); turn.setDecimals(0); turn.setSuffix("° turn"); turn.setWrapping(True)
        turn.setValue(float(a.get("turn", 0.0)) % 360.0); turn.setToolTip("Which way it leans, turned around Z from X")

        def put():
            self.set(pid, "slice_angle", {"tilt": float(tilt.value()), "turn": float(turn.value())})
        when_set(tilt, put); when_set(turn, put)
        cam = QtW.QPushButton("Use the camera's direction")
        cam.setToolTip("The plane faces you as the preview shows the tomogram now (the slide moves towards you)")
        cam.clicked.connect(lambda: self._angle_from_camera(pid))
        form.addRow("Angle", _hrow(tilt, turn)); form.addRow("", _hrow(cam))

    def _angle_from_camera(self, pid):
        from .parts import angle_of
        ren = self.win.st.ren
        if ren is None:
            return
        c = ren.pl.camera; d = np.asarray(c.position, float) - np.asarray(c.focal_point, float)
        self.set(pid, "slice_angle", angle_of(d), rebuild=True)

    def _crop_rows(self, pid, p, form):
        """Slice crop (10.5 D2): the slice only inside a frame drawn on it; outside hidden, dimmed or blurred."""
        from .parts import CROP_OUTSIDE
        c = sb.slice_crop(p)
        def choose(v):
            self._set_crop(pid, v)
            if c is None:  # (2026-12-23: no frame drawn yet: Esc left the box saying "dimmed")
                cb.setCurrentIndex(0)
        cb = _combo((("whole slice", "none"),) + tuple((f"outside {t}", v) for t, v in CROP_OUTSIDE), c["outside"] if c else "none", choose)
        cb.setToolTip("Show only part of the slice in this part: draw a frame on it; outside the frame the slice is hidden, "
                      "dimmed or blurred. The camera does not move.")
        if c is None:
            form.addRow("Slice crop", cb); return
        again = QtW.QPushButton("Draw it again..."); again.setToolTip("Draw a new frame on the slice in the preview")
        again.clicked.connect(lambda: self.win.clicks.start(clk.SliceCrop(pid, c["outside"])))
        form.addRow("Slice crop", _hrow(cb, again))
        line = _combo(self.CROP_OUTLINES, c.get("outline"), lambda v: self._set_crop(pid, outline=v))
        line.setToolTip("A line around the crop, in the movie too")
        ws = [line]
        if c["outside"] == "dim":
            dim = QtW.QSpinBox(); dim.setRange(0, 100); dim.setSuffix(" % shown"); dim.setValue(int(round(100 * float(c.get("dim", 0.3)))))
            dim.setToolTip("How much of the slice shows outside the frame (0 %: only the background)")
            when_set(dim, lambda: self._set_crop(pid, dim=dim.value() / 100.0)); ws.append(dim)
        form.addRow("", _hrow(*ws))
        ins = c.get("inset") if isinstance(c.get("inset"), dict) else None  # 10.5.2: a zoomed-in picture in a corner
        on = QtW.QCheckBox("Inset"); on.setChecked(ins is not None)
        on.setToolTip("A zoomed-in picture of the crop in a corner box, with lines to it (each frame is drawn twice while it shows)")
        on.toggled.connect(lambda v: self._set_crop(pid, inset=({"corner": "br", "size": 0.3, "lines": True} if v else None)))
        if ins is None:
            form.addRow("", _hrow(on)); return
        corner = _combo((("top right", "tr"), ("top left", "tl"), ("bottom right", "br"), ("bottom left", "bl")),
                        ins.get("corner", "br"), lambda v: self._set_crop(pid, inset=dict(ins, corner=v)))
        corner.setToolTip("The corner of the picture the inset sits in")
        size = QtW.QSpinBox(); size.setRange(10, 60); size.setSuffix(" % wide"); size.setValue(int(round(100 * float(ins.get("size", 0.3)))))
        size.setToolTip("How wide the inset is, as a share of the picture's width")
        when_set(size, lambda: self._set_crop(pid, inset=dict(ins, size=size.value() / 100.0)))
        lines = QtW.QCheckBox("Lines"); lines.setChecked(bool(ins.get("lines", True)))
        lines.setToolTip("Two lines from the crop to the inset, and a line around the crop")
        lines.toggled.connect(lambda v: self._set_crop(pid, inset=dict(ins, lines=bool(v))))
        form.addRow("", _hrow(on, corner, size, lines))

    def _set_crop(self, pid, outside=None, **kw):
        p = self.part(pid)
        if p is None:
            return
        c = dict(p.get("slice_crop") or {})
        if outside == "none":
            self.set(pid, "slice_crop", None, rebuild=True); return
        if outside is not None:
            c["outside"] = outside
        c.update(kw)
        if not c.get("x"):  # no frame yet: draw it
            self.win.clicks.start(clk.SliceCrop(pid, c.get("outside", "dim"))); return
        self.set(pid, "slice_crop", c, rebuild=True)

    def _region_rows(self, pid, p, form, reg):
        """A close-up of a region of the slice: which slice, the region (typed or drawn again), what else shows."""
        dims = (self.win.info or {}).get("dims", [1, 1, 1])
        k = QtW.QSpinBox(); k.setRange(1, int(dims[2])); k.setPrefix("slice "); k.setValue(int(p["from"]) + 1 if isinstance(p.get("from"), int) else 1)
        k.setToolTip("The slice shown close up")
        k.valueChanged.connect(lambda v: self.set_many(pid, {"from": int(v) - 1, "to": int(v) - 1}))
        form.addRow("Slice", k)
        (x0, y0), (x1, y1) = reg; boxes = []
        for a, (lo, hi), n in (("x", (x0, x1), dims[0]), ("y", (y0, y1), dims[1])):
            for j, v in enumerate((lo, hi)):
                b = QtW.QSpinBox(); b.setRange(1, int(n)); b.setValue(int(round(v)) + 1); b.setPrefix(f"{a} ")
                b.setToolTip(f"{'Left' if a == 'x' and j == 0 else 'Right' if a == 'x' else 'Top' if j == 0 else 'Bottom'} edge of the region, in voxels")
                boxes.append((a, j, b))

        def put(_v=0):
            r = {"x": [0, 0], "y": [0, 0]}
            for a, j, b in boxes:
                r[a][j] = int(b.value()) - 1
            if r["x"][1] - r["x"][0] >= 2 and r["y"][1] - r["y"][0] >= 2:
                self.set(pid, "slice_region", r)
        for _a, _j, b in boxes:
            when_set(b, put)
        form.addRow("Region", _hrow(*[b for _a, _j, b in boxes]))
        again = QtW.QPushButton("Draw it again..."); again.setToolTip("Draw a new frame on the slice in the preview")
        again.clicked.connect(lambda: self.win.clicks.start(clk.SliceRegion(pid)))
        whole = QtW.QPushButton("Show the whole slice"); whole.setToolTip("Forget the region: the part shows the whole slice")
        whole.clicked.connect(lambda: self.set(pid, "slice_region", None, rebuild=True))
        form.addRow("", _hrow(again, whole))
        form.addRow("Structures", _combo(STRUCTURES, p.get("structures", "keep"), lambda v: self.set(pid, "structures", v)))

    def structure_combo(self, pid, p):
        """Drop-down of the loaded structures with their colours, grouped under the source when there are several."""
        win, spec = self.win, self.win.spec
        structs = win.listed_structures(mesh_only=True)
        cb = QtW.QComboBox(); model = QtG.QStandardItemModel(); cb.setModel(model)
        several = len({c["source"] for c in structs}) > 1; src = None
        for c in structs:
            if several and c["source"] != src:
                src = c["source"]; head = QtG.QStandardItem(c["source_title"]); head.setEnabled(False); model.appendRow(head)
            cs = spec["classes"].get(c["key"], {})
            pm = QtG.QPixmap(12, 12); pm.fill(QtG.QColor(cs.get("color", c["color"])))
            it = QtG.QStandardItem(QtG.QIcon(pm), cs.get("name", c["name"])); it.setData(c["key"], QtC.Qt.UserRole); model.appendRow(it)
        cur = (p.get("target") or {}).get("class")
        k = win.st.ds.id_of(cur) if cur is not None else None
        key = win.st.ds.key_of(k) if k is not None else None
        i = cb.findData(key)
        if i < 0:
            cb.insertItem(0, "(structure not loaded)", None); i = 0
        cb.setCurrentIndex(i)
        cb.activated.connect(lambda j: self.retarget(pid, cb.itemData(j)))
        return cb

    def retarget(self, pid, key):
        """Another structure for a close-up: whole structure, and the caption follows unless the user wrote their own."""
        p = self.part(pid)
        if p is None or key is None:
            return
        ds, spec = self.win.st.ds, self.win.spec
        old = (p.get("target") or {}).get("class"); k_old = ds.id_of(old) if old is not None else None
        old_name = spec["classes"].get(ds.key_of(k_old), {}).get("name") if k_old is not None else None
        new_name = spec["classes"].get(key, {}).get("name", ds.classes[ds.id_of(key)]["name"])
        p["target"] = {"class": key}
        if not p.get("caption") or p.get("caption") == old_name:
            p["caption"] = new_name
        self.win.editor.commit(select=pid)  # (its settings are made again by sync: the part changed)

    def _focus_rows(self, pid, p, form):
        win = self.win; ds = win.st.ds
        tgt = p.get("target") or {}; items = sb.target_items(tgt)
        if "items" not in tgt and len(items) <= 1:  # one structure or one object, as before
            self._single_target_rows(pid, p, form)
        else:
            form.addRow("Objects in focus", self._items_list(pid, p))
        form.addRow("", self._focus_buttons(pid, p))
        oc, oo = sb.others_choice(p.get("others", "grey"))
        orow = QtW.QWidget(); h = QtW.QHBoxLayout(orow); h.setContentsMargins(0, 0, 0, 0)
        op = QtW.QSpinBox(); op.setRange(0, 100); op.setSuffix(" %"); op.setPrefix("opacity "); op.setValue(round(100 * oo))
        op.setToolTip("How visible the other structures stay; 0 % hides them"); op.setEnabled(oc != "hide")

        def colour(v):
            op.setEnabled(v != "hide"); self.set(pid, "others", sb.set_others_choice(self.part(pid).get("others"), colour=v))
        col = _combo(OTHER_COLOURS, oc, colour); col.setMinimumContentsLength(14)  # ("unchanged colour" was cut short)
        col.setToolTip("The structures that are not in focus: grey, darker, in their own colour, or hidden")
        op.valueChanged.connect(lambda v: self.set(pid, "others", sb.set_others_choice(self.part(pid).get("others"), opacity=v / 100)))
        h.addWidget(col); h.addWidget(op); h.addStretch(1)
        form.addRow("Other structures", orow)
        each = self._each_rows(pid, p)
        if each is not None:
            form.addRow(each)
        from .gui_moves import move_rows
        move_rows(self, pid, p, form)
        self._animation_rows(pid, p, form)
        form.addRow("Zoom", _spin(0.3, sb.CLOSEUP_ZOOM_MAX, float(p.get("zoom", 1)), lambda v: self.set(pid, "zoom", v), step=0.1, suffix=" x"))
        form.addRow("Tilt", _spin(-1, 85, float(p["tilt"]) if p.get("tilt") is not None else -1,
                                  lambda v: self.set(pid, "tilt", None if v < 0 else v), step=5, suffix="\u00b0", decimals=0,
                                  special="automatic"))
        steady = QtW.QCheckBox("Keep zoom steady"); steady.setChecked(bool(p.get("steady_zoom")))
        steady.setToolTip("The camera keeps the same distance while it moves, so the object does not grow and shrink")
        steady.toggled.connect(lambda on: self.set(pid, "steady_zoom", bool(on) or None))
        if moves.move_of(p)["kind"] in ("turn", "spin", "rock", "wobble", "bank"):  # Phase 9: a move may start gently
            gentle = QtW.QCheckBox("Start gently"); gentle.setChecked(p.get("ease_start") in ("gentle", "very_gentle"))
            gentle.setToolTip("The camera movement starts slowly instead of at full speed")
            gentle.toggled.connect(lambda on: self.set(pid, "ease_start", "gentle" if on else None))
            form.addRow("", _hrow(steady, gentle))
        else:
            form.addRow("", steady)
        form.addRow("Blur the background", self._blur_row(pid, p))
        form.addRow("Vignette", self._vignette_row(pid, p))

    def _fx(self, pid, key, rebuild=False, **kw):
        q = self.part(pid)
        if q is not None:
            cur = dict(fx_settings(q)[key]); cur.update(kw); self.set(pid, key, cur, rebuild=rebuild)

    def _animation_rows(self, pid, p, form):
        """Wiggle amounts, push-in, highlight and object effect of a close-up (they can be combined)."""
        S = fx_settings(p)

        def row(*ws):  # (2026-12-17: goes on in a second line; push-in's "1.00 x →  1.60 x" widened the page to 397 px)
            from .gui_widgets import flow_row
            return flow_row(*ws)
        if p.get("motion") == "wiggle":
            w = S["wiggle"]
            amp = _spin(1, 30, float(w["amplitude"]), lambda v: self._fx(pid, "wiggle", amplitude=v), step=1, suffix="\u00b0", decimals=0)
            amp.setToolTip("How far the camera swings around the object")
            if w.get("smooth"):  # 3.5: speed as Slow - Fast; whole cycles are fitted to the close-up
                fq = QtW.QSlider(QtC.Qt.Horizontal); fq.setRange(15, 80); fq.setFixedWidth(90); fq.setValue(round(100 * float(w["frequency"])))
                fq.setToolTip("Slow (left) to fast (right). The speed is adjusted so the camera ends where it began.")
                fq.valueChanged.connect(lambda v: self._fx(pid, "wiggle", frequency=v / 100))
                speed = row(QtW.QLabel("slow"), fq, QtW.QLabel("fast"))
                shapes = (("circle", "circle"), ("figure eight", "eight"), ("drift (slow, never repeats)", "drift"))
            else:  # a close-up from an older project: as it was
                speed = _spin(0.1, 2, float(w["frequency"]), lambda v: self._fx(pid, "wiggle", frequency=v), step=0.1, suffix=" per second", decimals=1)
                shapes = (("circle", "circle"), ("figure eight", "eight"))
            shp = _combo(shapes, w.get("shape", "circle"), lambda v: self._fx(pid, "wiggle", shape=v))
            form.addRow("Wiggle", row(amp, shp)); form.addRow("Wiggle speed", speed)
        pu = S["push"]
        on = QtW.QCheckBox("push in"); on.setChecked(bool(pu["on"])); on.setToolTip("The camera moves slowly closer during the close-up")
        on.toggled.connect(lambda v: self._fx(pid, "push", rebuild=True, on=bool(v)))
        ws = [on]
        if pu["on"]:
            ws += [_spin(0.1, 3, float(pu["start"]), lambda v: self._fx(pid, "push", start=v), step=0.05, suffix=" x \u2192", decimals=2),
                   _spin(0.1, 3, float(pu["end"]), lambda v: self._fx(pid, "push", end=v), step=0.05, suffix=" x", decimals=2)]
        form.addRow("Camera push-in", row(*ws))
        hl = S["highlight"]
        hk = _combo(HIGHLIGHTS, hl["kind"], lambda v: self._fx(pid, "highlight", rebuild=True, kind=v))
        ws = [hk]
        if hl["kind"] != "none":
            n = QtW.QSpinBox(); n.setRange(1, 10); n.setValue(int(hl.get("pulses", 2))); n.setSuffix(" times")
            n.valueChanged.connect(lambda v: self._fx(pid, "highlight", pulses=int(v))); ws.append(n)
        form.addRow("Highlight", row(*ws))
        ef = S["effect"]
        ek = _combo(EFFECTS + ((OLD_SECTION,) if ef["kind"] == "section" else ()), ef["kind"],
                    lambda v: self._fx(pid, "effect", rebuild=True, kind=v))
        ek.setToolTip("Grow in: the objects appear gradually. To show an object's inside, add a cut that moves through it "
                      "(Movie step, Cuts).")
        ws = [ek]
        if ef["kind"] == "section":
            ws.append(_combo(SECTION_DIRS, ef.get("direction", "slices"), lambda v: self._fx(pid, "effect", rebuild=True, direction=v)))
            ws.append(_combo((("whole close-up", "whole"), ("halfway, then hold", "half")), ef.get("sweep", "whole"),
                             lambda v: self._fx(pid, "effect", sweep=v)))
        elif ef["kind"] == "grow":
            ws.append(_combo(GROW_HOW, ef.get("how", "bottom"), lambda v: self._fx(pid, "effect", how=v)))
        form.addRow("Object effect", row(*ws))
        if ef["kind"] == "section" and ef.get("direction", "slices") == "slices":
            mv = QtW.QCheckBox("move the tomogram slice with the cut"); mv.setChecked(bool(ef.get("move_slice", True)))
            mv.setToolTip("The slice follows the cut, so you see the density inside the object exactly where it is cut")
            mv.toggled.connect(lambda v: self._fx(pid, "effect", move_slice=bool(v))); form.addRow("", mv)

    def _vignette_row(self, pid, p):
        """As in the Look step, or this close-up's own vignette (strength) and background blur."""
        from .gui_widgets import FlowLayout
        v = p.get("vignette") if isinstance(p.get("vignette"), dict) else None
        w = QtW.QWidget(); h = FlowLayout(w)  # (2026-12-17: "as in the Look step" was cut to "as in the Lo")

        def vmode(m):
            own = dict(self.part(pid).get("vignette") or {})
            if m == "default":  # the Look step's vignette; this close-up's own blur (3.6 row) stays
                own = dict(on="default", blur=own["blur"]) if "blur" in own else None
            else:
                own["on"] = m == "on"
            self.set(pid, "vignette", own, rebuild=True)
        mode = _combo((("as in the Look step", "default"), ("on", "on"), ("off", "off")),
                      "default" if v is None or v.get("on") == "default" else ("on" if v.get("on", True) else "off"), vmode)
        mode.setToolTip("Darkens the edges of the picture around the objects in focus")
        h.addWidget(mode)
        if v is not None and v.get("on", True) and v.get("on") != "default":
            st = QtW.QSpinBox(); st.setRange(0, 100); st.setSuffix(" %"); st.setPrefix("strength "); st.setValue(round(100 * float(v.get("strength", 0.6))))
            st.valueChanged.connect(lambda x: self.set(pid, "vignette", dict(self.part(pid)["vignette"], strength=x / 100)))
            h.addWidget(st)
        return w

    def _blur_row(self, pid, p):
        """3.6 (R13): Blur the background: as in the Look step / off / light / medium / strong. Sets the close-up's own
        part["vignette"]["blur"] (the same values as before); the vignette itself is not changed."""
        from .look import BLUR_LEVELS
        v = p.get("vignette") if isinstance(p.get("vignette"), dict) else None
        b = (v or {}).get("blur") if v is not None and "blur" in v else None
        items = [("as in the Look step", "default"), ("off", "off")] + [(t, t) for t, _ in BLUR_LEVELS]
        if b is None:
            cur = "default"
        elif not b.get("on"):
            cur = "off"
        else:
            x = float(b.get("strength", 0.5)); cur = next((t for t, val in BLUR_LEVELS if abs(val - x) < 0.01), None)
            if cur is None:
                cur = "own"; items.append((f"own ({round(100 * x)} %)", "own"))

        def chose(m):
            if m == "own":
                return
            own = dict(self.part(pid).get("vignette") or {})
            if m == "default":
                own.pop("blur", None)
                own = None if own.get("on") == "default" or not own else own
            else:
                if not own:
                    own = dict(on="default")  # the vignette stays as in the Look step
                own["blur"] = dict(on=False) if m == "off" else dict(on=True, strength=dict(BLUR_LEVELS)[m])
            self.set(pid, "vignette", own, rebuild=True)
        cb = _combo(items, cur, chose)
        cb.setToolTip("The objects in focus stay sharp; the tomogram and the other structures in front of them and behind them "
                      "are blurred, more the further away they are. While the preview plays it is shown at the light level "
                      "(the movie uses the level chosen here).")
        return cb

    def _each_rows(self, pid, p):
        """Each structure in this close-up (3.5): as set above, see-through or hidden, for this part only."""
        structs = self.win.listed_structures(mesh_only=True)
        if not structs:
            return None
        each = sb.each_of(p); n = len(each)
        fd = Fold(f"Each structure ({n} changed)" if n else "Each structure", key="part_each",
                  tip="Make single structures see-through or hide them in this close-up only, for example to see inside a "
                      "membrane or to clear what is in the way. The rest follow 'Other structures'.")
        spec = self.win.spec

        def choose(key, v):
            q = self.part(pid)
            if q is None:
                return
            cur = sb.each_of(q)
            if v:
                cur[key] = v
            else:
                cur.pop(key, None)
            self.set(pid, "each", cur or None)
            m = len(cur); fd._text = f"Each structure ({m} changed)" if m else "Each structure"; fd.button.setText(fd._text)
        for c in structs:
            cs = spec["classes"].get(c["key"], {})
            pm = QtG.QPixmap(12, 12); pm.fill(QtG.QColor(cs.get("color", c["color"])))
            lab = QtW.QLabel(); lab.setPixmap(pm)
            name = QtW.QLabel(cs.get("name", c["name"])); name.setToolTip(c.get("source_title", "") or name.text())
            cb = _combo(EACH_CHOICES, each.get(c["key"], ""), lambda v, key=c["key"]: choose(key, v))
            cb.setToolTip("As set above, see-through, or hidden, in this close-up only")
            fd.form.addRow(_hrow(lab, name), cb)
        return fd

    def _name(self, key):
        ds, spec = self.win.st.ds, self.win.spec; k = ds.id_of(key)
        return spec["classes"].get(key, {}).get("name") or (ds.classes[k]["name"] if k is not None else "structure")

    def set_items(self, pid, items):
        """New objects in focus; the caption follows unless the user wrote their own."""
        p = self.part(pid)
        if p is None:
            return
        old = sb.closeup_caption(sb.target_items(p.get("target")), self._name)
        p["target"] = sb.make_target(items)
        if not p.get("caption") or p.get("caption") == old:
            p["caption"] = sb.closeup_caption(items, self._name)
        self.win.editor.commit(select=pid)

    def _items_list(self, pid, p):
        ds = self.win.st.ds; w = QtW.QWidget(); v = QtW.QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(1)
        items = sb.target_items(p.get("target"))
        for i, (key, comp) in enumerate(items):
            k = ds.id_of(key); row = QtW.QHBoxLayout()
            pm = QtG.QPixmap(12, 12); pm.fill(QtG.QColor(self.win.spec["classes"].get(key, {}).get("color", "#888888")))
            sw = QtW.QLabel(); sw.setPixmap(pm); row.addWidget(sw)
            if k is None:
                text = f"{self._name(key)} (structure not loaded)"
            elif comp is None:
                text = f"{self._name(key)} (whole structure)"
            else:
                try:
                    n = int(ds.components(k)[2][int(comp)])
                except (IndexError, KeyError, TypeError):
                    n = 0
                text = f"one object of {self._name(key)}, {n:,} voxels"
            lab = QtW.QLabel(text); row.addWidget(lab, 1)
            rm = QtW.QToolButton(); set_icon(rm, "close", 16); rm.setAccessibleName("Remove"); rm.setAutoRaise(True); rm.setToolTip("Take this out of the close-up")
            rm.clicked.connect(lambda _=False, i=i: self.set_items(pid, [it for j, it in enumerate(sb.target_items(self.part(pid)["target"])) if j != i]))
            row.addWidget(rm); v.addLayout(row)
        if not items:
            lab = QtW.QLabel("nothing yet: tick structures or click objects in the preview"); lab.setStyleSheet(DIM); v.addWidget(lab)
        return w

    def _focus_buttons(self, pid, p):
        """'Objects in focus' check list of whole structures, and picking objects in the preview."""
        from .gui_widgets import FlowLayout
        w = QtW.QWidget(); h = FlowLayout(w)  # (2026-12-17: two lines in the narrow inspector)
        b = QtW.QToolButton(); b.setText("Structures in focus"); b.setPopupMode(QtW.QToolButton.InstantPopup)
        b.setToolTip("Tick whole structures to show them together in this close-up")
        menu = QtW.QMenu(b); b.setMenu(menu)

        def fill():
            menu.clear(); items = sb.target_items(self.part(pid).get("target"))
            for c in self.win.listed_structures(mesh_only=True):
                if not c.get("mesh"):
                    continue
                a = menu.addAction(self._name(c["key"])); a.setCheckable(True); a.setChecked((c["key"], None) in items)
                a.toggled.connect(lambda on, key=c["key"]: self.set_items(pid, [it for it in sb.target_items(self.part(pid)["target"])
                                                                                if it != (key, None)] + ([(key, None)] if on else [])))
        menu.aboutToShow.connect(fill)
        pick = QtW.QPushButton("+ Click objects in the preview"); pick.setCheckable(True); self.win.clicks.follow(pick, lambda m: isinstance(m, clk.CloseupObjects) and m.part == pid)
        pick.setToolTip("Click objects to add them; click again to take one out; Shift-click adds the whole structure. Esc ends.")
        pick.toggled.connect(lambda on: self.win.clicks.start(clk.CloseupObjects(pid)) if on else self.win.clicks.end())
        frame = QtW.QPushButton("Frame a region..."); frame.setToolTip(
            "Draw a frame in the preview: the close-up shows only what is inside it, for example where two objects touch.")
        frame.clicked.connect(lambda: self.win.clicks.start(clk.Region(pid)))
        h.addWidget(b); h.addWidget(pick)
        out = QtW.QWidget(); v = QtW.QVBoxLayout(out); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2); v.addWidget(w)
        h2 = QtW.QHBoxLayout(); h2.addWidget(frame)
        if sb.part_region(p) is not None:
            lab = QtW.QLabel("shows the frame you drew"); lab.setStyleSheet(DIM); h2.addWidget(lab)
            clr = QtW.QToolButton(); set_icon(clr, "close", 16); clr.setAccessibleName("Forget the frame"); clr.setAutoRaise(True); clr.setToolTip("Forget the drawn frame: frame the objects in focus again")
            clr.clicked.connect(lambda: self.set(pid, "region", None, rebuild=True)); h2.addWidget(clr)
        h2.addStretch(1); v.addLayout(h2)
        return out

    def _single_target_rows(self, pid, p, form):
        win = self.win; ds = win.st.ds
        form.addRow("Structure", self.structure_combo(pid, p))
        tgt = p.get("target") or {}; k = ds.id_of(tgt.get("class")) if tgt.get("class") is not None else None
        obj = QtW.QComboBox(); obj.addItem("whole structure", "whole")
        if tgt.get("component") is not None and k is not None:
            try:
                n = int(ds.components(k)[2][int(tgt["component"])])
            except (IndexError, KeyError, TypeError):
                n = 0
            obj.addItem(f"one object (picked in the preview), {n:,} voxels", "one")
            obj.setCurrentIndex(1)
        obj.addItem("pick an object in the preview...", "pick"); obj.setEnabled(k is not None)

        def chose(j):
            v = obj.itemData(j)
            if v == "whole":
                t = dict(p.get("target") or {}); t.pop("component", None); p["target"] = t
                self.win.editor.commit(select=pid)  # (its settings are made again by sync: the part changed)
            elif v == "pick":
                obj.setCurrentIndex(1 if tgt.get("component") is not None else 0)
                win.clicks.start(clk.CloseupObject(pid, ds.key_of(k)))
        obj.activated.connect(chose)
        form.addRow("Object", obj)


class GroupDialog(QtW.QDialog):
    """Group parts… (2026-12-18): from which part to which, and how fast the whole group plays."""

    def __init__(self, win, pid):
        from . import groups as G
        super().__init__(win); self.setWindowTitle("Group parts")
        shots = win.spec["shots"]; ids = [p["id"] for p in shots]; i = ids.index(pid)
        lay = QtW.QFormLayout(self)
        self.first, self.last = QtW.QComboBox(), QtW.QComboBox()
        for j, p in enumerate(shots):
            name = f"{j + 1}  {sb.part_name(p, win.spec, win.st.ds)}"
            self.first.addItem(name, p["id"]); self.last.addItem(name, p["id"])
        self.first.setCurrentIndex(i); self.last.setCurrentIndex(min(len(ids) - 1, i + 1))
        self.first.setToolTip("The first part of the group"); self.last.setToolTip("The last part of the group")
        self.speed = QtW.QSpinBox(); self.speed.setRange(int(G.SPEED_RANGE[0] * 100), int(G.SPEED_RANGE[1] * 100))
        self.speed.setSingleStep(25); self.speed.setValue(100); self.speed.setSuffix(" %")
        self.speed.setToolTip("How fast the whole group plays: 200 % is twice as fast (half as long), 50 % half as fast")
        lay.addRow("From", self.first); lay.addRow("To", self.last); lay.addRow("Speed", self.speed)
        bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); lay.addRow(bb)

    def result_tuple(self):
        return self.first.currentData(), self.last.currentData(), self.speed.value() / 100.0


def ask_group(win, pid):
    """(first part id, last part id, speed) or None (Cancel). Tests replace this."""
    d = GroupDialog(win, pid)
    return d.result_tuple() if d.exec() == QtW.QDialog.Accepted else None
