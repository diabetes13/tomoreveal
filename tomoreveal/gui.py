"""The desktop window (Qt)."""
import copy
import json
import os
import re
import sys
import tempfile
import time
import traceback

import numpy as np

from .common import UserError, VIEWS, short_name
from .demo import make_demo
from . import edits, fills as _fills
from .edits import whole_structure
from .movie import poster_path
from .paths import missing_paths, work_out
from .render import software_rendering_available
from .storyboard import clip_box, flip_spec, focus_shot, merge_settings, shot_tomogram
from .studio import Studio
from .webapp import cmd_app


def make_icon(size=256):
    from PIL import Image, ImageDraw
    s = size; im = Image.new("RGBA", (s, s), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=round(s * 0.2), fill=(24, 28, 36, 255))
    d.polygon([(s * .08, s * .80), (s * .26, s * .54), (s * .92, s * .54), (s * .74, s * .80)], fill=(196, 199, 204, 255))
    lw = max(2, round(s * .04))
    for cx, cy, r, col in ((.36, .52, .14, (242, 142, 43)), (.63, .46, .10, (77, 163, 255)), (.78, .60, .07, (225, 87, 89))):
        d.ellipse([s * (cx - r), s * (cy - r * .55), s * (cx + r), s * (cy + r * .55)], outline=col + (255,), width=lw)
    d.line([(s * .14, s * .36), (s * .40, s * .26), (s * .66, s * .23), (s * .88, s * .28)], fill=(176, 122, 161, 255), width=lw)
    return im


def cmd_icon(args):
    im = make_icon(256)
    if args.path.lower().endswith(".ico"):
        im.save(args.path, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    else:
        im.save(args.path)
    print(f"wrote {args.path}")


SKIP_NOTE = "The preview skips frames; the movie will be smooth"
PLAY_BLUR = 0.25  # playback shows the background blur at the light level (3.6)



_KEEP_ROT = object()


def keep_free(v, tilt, az, rot):
    """Free rotation: store a view's free orientation (rot given), or end it when a new tilt or az is set without one
    (a slider or an upright turn): the view is then the turntable view of those numbers."""
    if rot is not _KEEP_ROT:
        if rot is None:
            v.pop("rot", None)
        else:
            v["rot"] = [float(x) for x in rot]
    elif "rot" in v and ((tilt is not None and abs(float(tilt) - float(v.get("tilt", 42))) > 1e-6)
                         or (az is not None and abs(float(az) - float(v.get("az", 0))) > 1e-6)):
        v.pop("rot")

_LIBRARIES = None


def libraries():
    """The thread that loads the 3D and image libraries (once per program): started when the window is there, so that the
    first files do not wait for it and the window does not stand still while its renderer is made (0.4 s)."""
    global _LIBRARIES
    if _LIBRARIES is None:
        import importlib
        import threading

        def load():
            for name in ("pyvista", "pyvista.plotting", "scipy.ndimage", "skimage.measure"):
                try:
                    importlib.import_module(name)
                except Exception:  # (said where it is needed)
                    traceback.print_exc()
        _LIBRARIES = threading.Thread(target=load, daemon=True); _LIBRARIES.start()
    return _LIBRARIES


def build_gui(args):
    from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW
    from .gui_data import DataPanel, clear_layout
    from .gui_explore import ExplorePanel
    from .gui_timeline import Timeline
    from .gui_movie import MovieEditor, PartsPanel
    from .gui_theme import CHOICES as THEMES, DIM, apply_theme, message_color, variant
    from .gui_project import ProjectManager, log_exception, setup_crash_log, start_hang_watch
    from .encode import in_use, read_partial
    from .gui_overlays import OverlayControls, OverlayDrag, OverlayToolbar, VoxelRow
    from .gui_clicks import ClickModes, CloseupObject, NewCloseup
    from .look import look_settings, AA_MOVIE, aa_mode, ensure as ensure_look
    from .gui_look import LookControls, style_rows
    from .gui_numbers import ClipNumbers, NumberEdit
    from .gui_visibility import EyeButton, eye_toggled, refresh_eyes
    from .gui_export import ExportControls
    from .gui_render import movie_steps, start_surfaces, surfaces_wanted
    from .encode import output_paths
    from . import gui_widgets as gw
    from .gui_widgets import Preview, RangeSlider, TipFilter, Worker, fmt_time, to_qimage, while_alive
    QUALITY = [("Draft 960 x 540 (fast)", (960, 540)), ("HD 1920 x 1080", (1920, 1080)), ("4K 3840 x 2160 (slow)", (3840, 2160)),
               ("Square 1080 x 1080", (1080, 1080)), ("Portrait 1080 x 1920", (1080, 1920))]

    class Main(QtW.QMainWindow):
        def __init__(self):
            super().__init__()
            self.settings = QtC.QSettings()  # organisation and application names are set in build_gui (tests: the default format)
            outdir = args.outdir or self.settings.value("outdir", "") or os.path.join(os.path.expanduser("~"), "TomoReveal movies")
            self.st = Studio(headless=args.headless, outdir=outdir)
            self.spec = self.info = None; self.frame, self.total, self.cur_shot, self.cur_type = 0, 1, 0, None; self.req = None
            self.selected_part = None  # id of the part selected on the timeline
            self._path_worker = None
            self.busy = False; self.gen = self.job = None; self.worker = None; self._drag0 = None
            self._thr_reset = 0; self.vox_lbl = {}; self.last_movie = None
            self.selected_structure = None  # 3.7: the structure whose settings the inspector shows (its ⚙ in the Structures step)
            self.sel_structs = set()  # PLAN-3.7 5.3: the structures selected in the Structures step (Ctrl- and Shift-click: several)
            self.selected_cut = None  # PLAN-3.7 10.1: the cut whose settings are shown
            self._insp_last = "part"; self.selected_file = None  # what was selected last: the inspector shows it ("part" or "structure")
            self._at_size = {}  # {size: (settings there, the same moved along)} of Size: half / quarter (_bin_settings)
            self._param_pending = {}; self._soften_cb = {}; self._surf_worker = None; self._shadow_worker = None; self._shade_worker = None
            from .flat_process import FlatStop
            self.flat_stop = FlatStop()  # who stopped which flat sheet of the running job (a new one per job)
            self._surf_failed = {}  # structure key -> (the settings (a cache key) whose surface could not be made, why)
            self.setWindowTitle("TomoReveal"); self.setAcceptDrops(True)
            free = QtW.QApplication.primaryScreen().availableGeometry()  # never larger than the screen's free area
            self.resize(min(1480, free.width()), min(940, free.height()))
            self.prev_timer = QtC.QTimer(self); self.prev_timer.setSingleShot(True); self.prev_timer.timeout.connect(self.do_preview)
            # 3.7 4.1 / 4.2: while something moves, one quick picture per turn of the event loop (only the newest request)
            self.move_timer = QtC.QTimer(self); self.move_timer.setSingleShot(True); self.move_timer.timeout.connect(self._move_tick)
            self._move_rough = False
            from .gui_framestore import FrameStore
            self.frame_store = FrameStore(self.preview_prefs()[2])  # 3.7 4.4: frames already drawn
            self.thr_timer = QtC.QTimer(self); self.thr_timer.setSingleShot(True); self.thr_timer.setInterval(400)
            self.thr_timer.timeout.connect(self._thr_settled)
            self.param_timer = QtC.QTimer(self); self.param_timer.setSingleShot(True); self.param_timer.setInterval(500)
            self.param_timer.timeout.connect(self.apply_params)
            self.render_timer = QtC.QTimer(self); self.render_timer.setInterval(0); self.render_timer.timeout.connect(self._render_step)
            from .gui_levels import Levels
            self.levels = Levels(self)  # 26 Dec 2026: normal and advanced options (before the pages are made)
            self._build(); self._menus(); self.editor = MovieEditor(self); self.show_empty()
            from .gui_search import install as install_search
            install_search(self)  # 2026-12-13: Edit ▸ Find… (Ctrl+F) and the search field in the app bar
            from .gui_structures import install as structure_keys
            structure_keys(self)  # 5.1: Alt+↑ / Alt+↓ move the selected structures
            self.project = ProjectManager(self, getattr(args, "files", None) or ())
            self._help_menu(); self.levels.menus_made(); self.apply_help()
            QtC.QTimer.singleShot(500, self, self._test_real_shadows)
            # playback in the preview (real time: frames are skipped when drawing is slower than the frame rate)
            self.play_btn = QtW.QPushButton("Play"); self.play_btn.setToolTip("Play the movie in the preview from the playhead (Space)")
            self.play_btn.clicked.connect(self.toggle_play); variant(self.play_btn, "tonal")
            self.timeline.info_row.insertWidget(0, self.play_btn)  # beside the time, where a player has it
            self.play_timer = QtC.QTimer(self); self.play_timer.setInterval(5); self.play_timer.timeout.connect(self._play_step)
            self._show_playing(False)
            self.playing = None  # dict(t0, f0, spec, frames, size, drawn) while playing
            self.timeline.part_selected.connect(lambda _p: self.stop_play())
            self._sync_theme()
            hints = QtW.QApplication.instance().styleHints()
            if hasattr(hints, "colorSchemeChanged"):  # follow the desktop while "System" is chosen
                hints.colorSchemeChanged.connect(lambda *_: self.theme == "system" and self.set_theme("system"))

        # ---------- layout ----------
        def _group(self, title, parent, key=None, open=True, tip=None):
            """A settings group; with a key it folds (click its title) and remembers whether it is open (3.5)."""
            from .gui_fold import Section
            g = Section(title, key, open, tip); lay = QtW.QVBoxLayout(g.body); parent.addWidget(g)
            return g, lay

        def _note(self, text, parent):
            lab = QtW.QLabel(text); lab.setWordWrap(True); lab.setStyleSheet(DIM); parent.addWidget(lab)
            return lab

        def _slider(self, parent, label, lo, hi, on_change, fmt):
            row = QtW.QHBoxLayout(); lab = QtW.QLabel(label); lab.setFixedWidth(52)
            s = QtW.QSlider(QtC.Qt.Horizontal); s.setRange(lo, hi); val = NumberEdit(s, fmt, 52)  # type a value (3.6)
            s.valueChanged.connect(lambda v: (val.show_value(v), on_change(v)))
            row.addWidget(lab); row.addWidget(s, 1); row.addWidget(val); parent.addLayout(row)
            s._val, s._fmt = val, fmt
            return s

        def _setv(self, s, v):  # set a control without triggering its handler
            s.blockSignals(True)
            if isinstance(s, QtW.QAbstractButton):
                s.setChecked(bool(v))
            else:
                s.setValue(v if isinstance(s, QtW.QDoubleSpinBox) else int(round(v)))
            s.blockSignals(False)
            if hasattr(s, "_val"):
                s._val.show_value(v) if hasattr(s._val, "show_value") else s._val.setText(s._fmt(int(round(v))))

        def _menus(self):
            # 3.7 phase 4: one history for every change (movie, structures, look, labels, view): Edit > Undo / Redo, and
            # Ctrl+Z wherever the focus is, except in a text field (which undoes its own typing)
            em = self.menuBar().addMenu("Edit"); self.edit_menu = em
            self.act_undo = em.addAction("Undo", lambda: self._edit("undo")); self.act_undo.setShortcut(QtG.QKeySequence.Undo)
            self.act_redo = em.addAction("Redo", lambda: self._edit("redo"))
            self.act_redo.setShortcuts([QtG.QKeySequence("Ctrl+Shift+Z"), QtG.QKeySequence("Ctrl+Y")])
            em.addSeparator()
            self.act_split = em.addAction("Split the part at the playhead", lambda: self._edit("split"))
            self.act_dup = em.addAction("Duplicate the selected part", lambda: self._edit("duplicate"))
            self.act_dup.setShortcut(QtG.QKeySequence("Ctrl+D"))
            self.act_del = em.addAction("Delete the selected part", lambda: self._edit("delete"))
            self.act_step = em.addAction("Next step from the selected part", lambda: self._edit("next_step"))  # 2026-12-17
            em.addSeparator()  # Phase 6
            self.act_lock_all = em.addAction("Lock all parts", lambda: self.editor.lock_all(True))
            self.act_unlock_all = em.addAction("Unlock all", lambda: self.editor.lock_all(False))
            em.addSeparator()
            from .gui_prefs import open_preferences
            self.act_prefs = em.addAction("Preferences…", lambda: open_preferences(self))
            for a, tip in ((self.act_prefs, "Settings of this computer: the picture while you move things"), (self.act_undo, "Undo the last change: a part, a structure, the look, a label or the view"),
                           (self.act_redo, "Redo what was undone"), (self.act_split, "Cut the part under the playhead in two: together the two play as the part did"),
                           (self.act_dup, "Copy the selected part"), (self.act_del, "Remove the selected part (Undo brings it back)"),
                           (self.act_lock_all, "Lock every part, so nothing in them changes by accident (movie-wide settings still apply)"),
                           (self.act_unlock_all, "Unlock every part and everything locked in the picture")):
                a.setToolTip(tip); a.setStatusTip(tip)
            em.setToolTipsVisible(True); em.aboutToShow.connect(self.sync_edit_menu)
            view = self.menuBar().addMenu("View"); tm = view.addMenu("Theme")
            self.theme_group = QtG.QActionGroup(self); self.theme_group.setExclusive(True); self.theme_acts = {}
            for t, d in THEMES:
                a = QtG.QAction(t, self, checkable=True); a.triggered.connect(lambda _=False, d=d: self.set_theme(d))
                self.theme_group.addAction(a); tm.addAction(a); self.theme_acts[d] = a
            a = QtG.QAction("Side panel", self, checkable=True); a.setChecked(True); a.setShortcut(QtG.QKeySequence("F9"))
            a.setToolTip("Show or hide the panel on the left, so the picture has more room (F9). A step at the left edge brings it back.")
            a.setStatusTip(a.toolTip()); a.toggled.connect(self.show_side_panel); view.addAction(a); self.panel_act = a
            nm = view.addMenu("Moving around in the preview")
            for key, text in (("nav/swap_buttons", "Swap left and right drag (rotate with the right button)"),
                              ("nav/invert_wheel", "Turn the mouse wheel the other way to zoom in")):
                a = QtG.QAction(text, self, checkable=True); a.setChecked(self.settings.value(key, False, type=bool))
                a.toggled.connect(lambda on, key=key: self.settings.setValue(key, bool(on))); nm.addAction(a)
            from .gui_motion import KEY as MOTION_KEY
            lm = QtG.QAction("Less motion", self, checkable=True); lm.setChecked(self.settings.value(MOTION_KEY, False, type=bool))
            lm.setToolTip("Movements in the window are instant: switches, view glides, the progress wave and the loading shape "
                          "stand still. The movie does not change."); lm.setStatusTip(lm.toolTip())
            lm.toggled.connect(lambda on: self.settings.setValue(MOTION_KEY, bool(on))); view.addAction(lm); self.less_motion_act = lm
            a = QtG.QAction("Show rotation axis", self, checkable=True); a.setChecked(self.settings.value("nav/show_axis", False, type=bool))
            a.setToolTip("Draw the axis the camera turns around in the part shown or selected (overviews and close-ups: turn, spin, rock, wobble, bank), in the preview only, never in the movie. Along the line of sight it shows as a ring.")
            a.toggled.connect(lambda on: (self.settings.setValue("nav/show_axis", bool(on)), self.prev.update())); view.addAction(a)
            self.axis_act = a
            from .gui_turn import MODES
            tu = view.addMenu("Turning"); self.turn_group = QtG.QActionGroup(self); self.turn_group.setExclusive(True); self.turn_acts = {}
            tips = {"free": "A left drag turns the tomogram freely, like a ball in your hand: from below, upside down, rolled",
                    "upright": "A left drag turns around the tomogram's Z axis and tips it; Z stays up on the screen"}
            for key, text in MODES:
                a = QtG.QAction(text, self, checkable=True); a.setToolTip(tips[key]); a.setStatusTip(tips[key])
                a.triggered.connect(lambda _=False, key=key: self.set_turning(key)); self.turn_group.addAction(a); tu.addAction(a)
                self.turn_acts[key] = a
            tu.setToolTipsVisible(True)
            from .gui_turn import PIVOTS
            pv = view.addMenu("Turn around"); self.pivot_group = QtG.QActionGroup(self); self.pivot_group.setExclusive(True); self.pivot_acts = {}
            ptips = {"shown": "The view turns around the middle of the structures shown (inside the clip box). Zooming and "
                              "moving the picture do not change it.",
                     "point": "The view turns around a point you chose: double-click a structure, or right-click it ▸ "
                              "Turn around here. C goes back to the middle of the segmentation.",
                     "picture": "The view turns around the point in the middle of the picture, which follows when you "
                                "move or zoom."}
            for key, text in PIVOTS:
                a = QtG.QAction(text, self, checkable=True); a.setToolTip(ptips[key]); a.setStatusTip(ptips[key])
                a.triggered.connect(lambda _=False, key=key: self.set_pivot_choice(key)); self.pivot_group.addAction(a); pv.addAction(a)
                self.pivot_acts[key] = a
            pv.setToolTipsVisible(True)
            a = QtG.QAction("Photo mode", self, checkable=True); a.setShortcut(QtG.QKeySequence("Ctrl+Shift+P"))
            a.setToolTip("The picture fills the window: turn and zoom, then Space saves a picture at once (numbered, in "
                         "one folder), with a slice of the tomogram behind if you like. Esc leaves.")
            a.setStatusTip(a.toolTip()); a.toggled.connect(lambda on: self.photo.toggle(on)); view.addAction(a); self.photo_act = a
            a = QtG.QAction("Straighten", self); a.setToolTip("Turn the view so the tomogram's Z points up the screen again, "
                                                              "changing the direction you look from as little as needed")
            a.setStatusTip(a.toolTip()); a.triggered.connect(lambda: self.nav.straighten()); view.addAction(a); self.straighten_act = a
            from .gui_viewcube import KEY as CUBE_KEY
            for key, text, tip, fn in ((CUBE_KEY, "View cube", "A small cube in a corner of the preview: click a face to look "
                                        "from that side, drag it to turn the view (never in the movie)", lambda: self.view_cube.place()),
                                       ("nav/axes_marker", "XYZ axes", "The tomogram's X, Y and Z arrows beside the view cube, "
                                        "turning with the view (never in the movie)", lambda: (self.view_cube.place(), self.view_cube.update())),
                                       ("nav/box_turning", "Show the box while turning", "A thin outline of the tomogram (or "
                                        "the clip box) while you turn the view, so you see which way it lies (never in the movie)",
                                        lambda: self.prev.update())):
                a = QtG.QAction(text, self, checkable=True); a.setChecked(self.settings.value(key, True, type=bool))
                a.setToolTip(tip); a.setStatusTip(tip)
                a.toggled.connect(lambda on, key=key, fn=fn: (self.settings.setValue(key, bool(on)), fn())); view.addAction(a)
                if key == CUBE_KEY:
                    self.cube_act = a
                elif key == "nav/axes_marker":
                    self.axes_act = a
            view.setToolTipsVisible(True); view.aboutToShow.connect(self.sync_turning)

        @property
        def theme(self):
            t = self.settings.value("theme", "system")
            return t if t in ("system", "light", "dark") else "system"

        def _sync_theme(self):
            self.theme_acts[self.theme].setChecked(True)

        def sync_turning(self):
            from .gui_turn import mode, pivot_mode, set_point
            self.turn_acts[mode(self.spec)].setChecked(True)
            pm = pivot_mode(self.spec)
            if pm == "shown" and self.spec and set_point(self.nav.view()) is not None:
                pm = "point"
            self.pivot_acts[pm].setChecked(True)
            for a in list(self.turn_acts.values()) + list(self.pivot_acts.values()) + [self.straighten_act]:
                a.setEnabled(bool(self.spec))

        def set_pivot_choice(self, key):
            """View ▸ Turn around: the middle of the segmentation, a point I set, or the middle of the picture."""
            from .gui_turn import set_point
            if not self.spec:
                return
            if key == "picture":
                self.spec["pivot_mode"] = "picture"; self.editor.record()
            else:
                self.spec.pop("pivot_mode", None)
                if key == "shown":
                    self.nav.reset_pivot()
                elif set_point(self.nav.view()) is None:
                    self.say("Double-click a structure to choose the point the view turns around.")
                self.editor.record()
            self.sync_turning(); self.prev.update()

        def _length_typed(self):
            """Movie length: every part longer or shorter (lengths.fit_length), one Undo step."""
            from . import lengths as L
            from .storyboard import build_plan
            want = float(self.length_sb.value()); plan = self.timeline.canvas.plan
            if self.spec is None or plan is None or abs(L.seconds_of(plan) - want) < 0.06:
                return
            if not self.editor.free() or not L.scalable(self.spec):
                self.say("No part can change its length: they are locked, split, cards or video clips.", "err")
                self.sync_length(); return
            got = L.fit_length(self.spec, lambda sp: build_plan(dict(sp, annotations=[]), self.st.ds), want)
            self.editor.commit()
            self.say(f"The movie is now {got:.1f} s long." + ("" if abs(got - want) < 0.15 else
                     " The parts can't get shorter than half a second." if got > want else ""), "ok", ("Undo", lambda: self.editor.undo()))

        def sync_length(self):
            from .lengths import seconds_of
            plan = self.timeline.canvas.plan
            if plan is not None and not self.length_sb.hasFocus():
                self._setv(self.length_sb, round(seconds_of(plan), 1)); self.length_sb.seen[0] = self.length_sb.value()

        def show_ready_made(self):
            """The tip card's button: the menu of ready-made movies, under the mouse."""
            from .gui_gallery import fill_ready_made
            from . import gui_movie as gm
            m = QtW.QMenu(self); fill_ready_made(self, m); gm.exec_menu(m, QtG.QCursor.pos())  # (deleted after the click)

        def show_side_panel(self, on):
            """View ▸ Side panel (F9): the step's own panel, or its room for the picture (2026-12-24, small windows)."""
            self.steps.hide_btn.setText("Hide panel" if on else "Show panel"); sizes = self.hsplit.sizes()
            if on == (not self.steps.panel.isHidden()):
                return
            if on:
                w = getattr(self, "_panel_w", self.steps.panel.minimumWidth())
                self.steps.panel.setVisible(True); self.hsplit.setSizes([w, max(200, sizes[1] - w), sizes[2]])
            else:
                self._panel_w = sizes[0]
                self.steps.panel.setVisible(False); self.hsplit.setSizes([0, sizes[0] + sizes[1], sizes[2]])
            self.schedule(0)

        def set_turning(self, key):
            """View ▸ Turning: free or upright, stored in the project (one undo step)."""
            if not self.spec:
                return
            if key == "free":
                self.spec["view_mode"] = "free"
            else:
                self.spec.pop("view_mode", None)  # (upright is what a project without the setting does)
            self.editor.record(); self.sync_turning()

        def set_theme(self, choice):
            """Change the window theme now and remember it (QSettings key "theme")."""
            self.settings.setValue("theme", choice)
            apply_theme(QtW.QApplication.instance(), choice); self._sync_theme(); self.app_bar.sync_theme()
            self._style_message()  # (the message is not shown again)
            if self.spec is not None and self.info is not None:
                self.build_controls()  # colour swatches and grey notes
            for w in (self.timeline.canvas, *self.clip_s.values()):
                w.update()

        def _build(self):
            # 3.7: app bar, a rail of six steps with a page each in the left panel, the stage, the inspector, and the
            # timeline across the bottom (gui_shell). self.tabs is the old name of self.steps (it offers the same calls).
            from .gui_shell import PANEL_W, Steps, build_frame
            self.steps = self.tabs = Steps(self)
            made = self.steps.add_pages(); self.pages = [p for p, _ in made]; lays = [lay for _, lay in made]
            # 3.7 phase 4: messages float at the bottom of the stage (Snackbar; msg_lbl is its text), a click mode shows
            # the PickBanner at its top; both are opaque children of the stage and never move the picture
            from .gui_guide import CoachCard, EmptyState, PickBanner, Snackbar
            self.stage_w = QtW.QWidget(); self.stage_w.setObjectName("stage")
            self.snack = Snackbar(self.stage_w); self.msg_lbl = self.snack.label
            self.banner = PickBanner(self.stage_w, lambda: self.clicks.escape() or self.clicks.end())
            self.banner.top_y = lambda: self.right.geometry().top() + 8 if hasattr(self, "right") else 52
            self.coach = CoachCard(self.close_card); self.steps.panel.layout().insertWidget(1, self.coach)  # under the step's name
            self.coach_closed, self.steps_seen, self.saved_movie_spec = set(), set(), None
            # data
            lay = lays[self.STEP_DATA]
            win = self

            class Names:  # names the user gave to files, kept in the project (spec["data"]["names"])
                @staticmethod
                def available():
                    return win.spec is not None

                @staticmethod
                def get(key):
                    return ((win.spec or {}).get("data") or {}).get("names", {}).get(key)

                @staticmethod
                def set(key, name):
                    if win.spec is None:
                        return
                    names = win.spec.setdefault("data", {}).setdefault("names", {})
                    if name:
                        names[key] = name
                    else:
                        names.pop(key, None)
                    win.editor.record(); win.schedule()
            self.data = DataPanel(self.st, self.run_job, self.settings, self.load_demo, names=Names()); lay.addWidget(self.data)
            from .gui_models import ModelsBox  # PLAN-3.7 14: + Add model… and the list of models
            self.models_box = ModelsBox(self); self.models_box.setVisible(False)  # (2026-12-13: in the Movie step, under the parts)
            self._model_place = None; self._models_sent = None
            self.data.on_select = self.select_file
            # 3.7: the settings of the data are in the inspector (Data step, no file selected): Scale, Orientation,
            # Size, Keep only a part; a clicked file has a page of its own
            from .gui_inspector import Inspector  # 3.7: the settings of what is selected, right of the picture
            self.inspector = Inspector(self)
            dbox = QtW.QWidget(); dpl = QtW.QVBoxLayout(dbox); dpl.setContentsMargins(0, 0, 0, 0); self.inspector.put("data", dbox)
            self.inspector.put("file", self.data.file_box)
            g, gl = self._group("Scale", dpl, "insp_scale", True)
            self.voxel_row = VoxelRow(self); gl.addWidget(self.voxel_row); self.voxel_row.setVisible(False)
            g, gl = self._group("Orientation", dpl, "insp_orientation", True); gl.addWidget(self.data.flip_w); self.flip_group = g
            g, gl = self._group("Size", dpl, "insp_size", True); gl.addWidget(self.data.size_w)
            # structures (3.6: a panel docked on the right, with an eye per structure; 3.7: the Structures step)
            from .gui_visibility import ScopeRow
            lay = lays[self.STEP_STRUCTURES]
            self.vis_scope = ScopeRow(self)  # (added under the All structures slider)
            # 3.7: "All structures" above the list (was in the Look step), then one row per structure
            g = QtW.QWidget(); al = QtW.QVBoxLayout(g); al.setContentsMargins(0, 0, 0, 0); lay.addWidget(g)
            al.addWidget(QtW.QLabel("<b>All structures</b>"))
            self.allop_s = self._slider(al, "Opacity", 0, 100, lambda v: self._style_set("structures_opacity", v / 100), lambda v: f"{v} %")
            self.allop_s.setToolTip("Fades all structures together, for a 'ghost' look. Each structure's own opacity is on the "
                                    "right when you click it.")
            self.allop_row = g; lay.addWidget(self.vis_scope)
            self.struct_group = QtW.QWidget(); sl = QtW.QVBoxLayout(self.struct_group); sl.setContentsMargins(0, 0, 0, 0); lay.addWidget(self.struct_group)
            self.struct_box = QtW.QWidget(); self.struct_list = QtW.QVBoxLayout(self.struct_box); self.struct_list.setContentsMargins(0, 0, 0, 0)
            self.struct_list.setSpacing(0); sl.addWidget(self.struct_box)
            self.struct_note = QtW.QLabel("No segmentation loaded. Add one in the Data step."); sl.addWidget(self.struct_note)
            from .gui_cuts import CutsPanel, CutSettings  # PLAN-3.7 10.1: cuts of some structures
            self.cuts_panel = CutsPanel(self)  # (2026-12-13: in the Movie step, under the parts)
            self.struct_group.setToolTip("Click a structure to see its settings on the right of the picture. Click an eye to "
                                         "hide a structure, and the colour to change it.")
            from .gui_fills import FillsPanel, FillSettings  # PLAN-looks 10.6: fills, under the structures
            self.selected_fill = None
            self.fills_panel = FillsPanel(self); lay.addWidget(self.fills_panel); lay.addWidget(self.levels.note("left_structures"))
            lay.addStretch(1)
            # explore (3.7: the Slices view of the stage; its settings are in the inspector while it is shown)
            self.explore = ExplorePanel(self.st, lambda: self.spec, self.spec_for, self._set_z_range,
                                        lambda key, name: self.add_focus({"class": key}, name), self.say)
            self.inspector.put("slices", self.explore)
            sbox = QtW.QWidget(); sbl = QtW.QVBoxLayout(sbox); sbl.setContentsMargins(0, 0, 0, 0)
            self.struct_head = self._struct_head(); sbl.addWidget(self.struct_head)
            self.struct_settings = QtW.QVBoxLayout(); self.struct_settings.setContentsMargins(0, 0, 0, 0); sbl.addLayout(self.struct_settings)
            self.inspector.put("structure", sbox)
            self.cut_settings = CutSettings(self); self.inspector.put("cut", self.cut_settings)
            self.fill_settings = FillSettings(self); self.inspector.put("fill", self.fill_settings)
            # view
            lay = lays[self.STEP_MOVIE]; self.movie_lay = lay
            self._movie_page(lay)  # 3.7: the gallery of kinds of part, the outline; Main view folded under them
            self.movie_tools.addWidget(self.cuts_panel); self.movie_tools.addWidget(self.models_box); self.movie_tools.addWidget(self.levels.note("left_movie"))  # 2026-12-13: cuts and models are made for the movie
            self.view_group, vl = self._group("Main view", lay, "main_view", False,
                                              "The camera of the overview and of parts without a view of their own. "
                                              "Drag in the preview to rotate, scroll to zoom.")
            pg = QtW.QGridLayout()
            for i, (name, (tilt, az)) in enumerate(VIEWS.items()):
                b = QtW.QPushButton(name); b.setToolTip(f"Look from {'straight above' if not tilt else f'{tilt}° away from straight above'}" + (f", turned {az}°" if az else "")); b.clicked.connect(lambda _=False, t=tilt, a=az: self.set_view(tilt=t, az=a)); pg.addWidget(b, i // 4, i % 4)
            vl.addLayout(pg)
            self.tilt_s = self._slider(vl, "Tilt", 0, 180, lambda v: self.set_view(tilt=v), lambda v: f"{v}\u00b0")
            self.az_s = self._slider(vl, "Rotate", -180, 180, lambda v: self.set_view(az=v), lambda v: f"{v}\u00b0")
            self.zoom_s = self._slider(vl, "Zoom", 30, 800, lambda v: self.set_view(zoom=v / 100), lambda v: f"{v / 100:.2f}x")
            from .gui_viewcube import AngleRow
            self.angle_row = AngleRow(self); vl.addWidget(self.angle_row)  # typed angles (free rotation Phase 4)
            # clip (2026-12-13: the clip box is the first entry of the Cuts list, "Whole movie", with a page of its own;
            # the Data step points to it)
            clip_page = QtW.QWidget(); cpl = QtW.QVBoxLayout(clip_page); cpl.setContentsMargins(0, 0, 0, 0)
            self.inspector.put("clip", clip_page)
            g, gl = self._group("Keep only a part", dpl, "insp_clip_link", True); self.clip_link_group = g
            self.clip_link = QtW.QPushButton("✂ Open the clip box (Movie ▸ Cuts)")
            self.clip_link.setToolTip("Keeping only a part of the tomogram is the first cut in the Movie step's Cuts "
                                      "list: Whole movie (clip box)")
            self.clip_link.clicked.connect(lambda: self.cuts_panel.open_clip()); gl.addWidget(self.clip_link)
            self.clip_group, cl = self._group("Keep only a part", cpl, "clip", True,
                                              "Like the clip box in Dragonfly: drag the two handles of a bar to keep only that range. "
                                              "Everything outside is left out of the preview and the movie.")
            self.clip_s = {}
            for ax, text in (("x", "X"), ("y", "Y"), ("z", "Z (slices)")):
                row = QtW.QHBoxLayout(); lab = QtW.QLabel(text); lab.setFixedWidth(64)
                bar = RangeSlider()
                val = ClipNumbers(lambda lo, hi, ax=ax: self._clip_typed(ax, lo, hi), self._nm_per_voxel); bar._val = val  # typed (3.6)
                bar.changed.connect(lambda lo, hi, ax=ax: self._clip_changed(ax, lo, hi))
                row.addWidget(lab); row.addWidget(bar, 1); row.addWidget(val); cl.addLayout(row); self.clip_s[ax] = bar
            row = QtW.QHBoxLayout(); self.clipfit_cb = QtW.QCheckBox("Fit the view to the kept part")
            self.clipfit_cb.toggled.connect(self._clipfit_changed)
            b = QtW.QPushButton("Reset"); b.clicked.connect(self.reset_clip); row.addWidget(self.clipfit_cb, 1); row.addWidget(b); cl.addLayout(row)
            g, zl = self._group("Slices in the movie", dpl, "insp_slices_range", True)  # 3.7: the slice sweep's range
            row = QtW.QHBoxLayout(); self.zr_s = RangeSlider(); self.zr_lbl = QtW.QLabel(""); self.zr_lbl.setMinimumWidth(80)
            self.zr_s.setToolTip("The first and last slice of the slide (the slide parts that go from the "
                                 "first to the last slice). The Slices view has buttons to set them at the slice shown.")
            self.zr_s.changed.connect(self._zr_changed); row.addWidget(self.zr_s, 1); row.addWidget(self.zr_lbl); zl.addLayout(row)
            # look
            lay.addStretch(1)
            mk = lays[self.STEP_MAKE]  # the Make the movie box
            lay = lays[self.STEP_LOOK]
            # 3.7 phase 3.4: left, the gallery of looks and the background; right (inspector), the look's settings
            self._presets_lay = lay
            from .gui_look import Look35Controls, look_sections
            self.look_page = QtW.QWidget(); lpl = QtW.QVBoxLayout(self.look_page); lpl.setContentsMargins(0, 0, 0, 0)
            self.look_secs = secs = look_sections(lpl)
            self.look35 = Look35Controls(self, secs)
            self.look_controls = LookControls(self, secs)
            self.tslice_group, tf = secs["tomogram"]
            self.tshow_cb = QtW.QCheckBox("Show the tomogram slice"); self.tshow_cb.toggled.connect(lambda v: self._tomo_style("show", v))
            tf.addRow(self.tshow_cb)
            tl = QtW.QVBoxLayout(); tf.addRow(tl)
            self.topac_s = self._slider(tl, "Opacity", 0, 100, lambda v: self._tomo_style("opacity", v / 100), lambda v: f"{v} %")
            self.contrast_s = self._slider(tl, "Contrast", 0, 20, lambda v: self._style_set("contrast", [v / 2, 100 - v / 2]),
                                           lambda v: f"{v / 2:g} %")
            self.contrast_s.setToolTip("Stretches the grey values: the darkest and lightest few per cent become black and white")
            self.invert_cb = QtW.QCheckBox("Invert contrast")
            self.invert_cb.toggled.connect(lambda v: self._style_set("invert", v)); tf.addRow(self.invert_cb)
            self.thick_cb = QtW.QComboBox()  # PLAN-3.7 10.6: the mean of neighbouring slices
            for n in (1, 3, 5, 7, 9):
                self.thick_cb.addItem("1 slice (as it is)" if n == 1 else f"{n} slices averaged", n)
            self.thick_cb.setToolTip("Shows the mean of this many neighbouring slices: less noise, but detail across the "
                                     "slice blurs over that thickness. Say the thickness in figure legends (the methods "
                                     "text written beside each movie does).")
            self.thick_cb.activated.connect(lambda i: self._style_set("slice_thickness", self.thick_cb.itemData(i)))
            self.thick_lbl = QtW.QLabel(""); self.thick_lbl.setStyleSheet(DIM)
            tf.addRow("Slice thickness", self.thick_cb); tf.addRow("", self.thick_lbl)
            self.inspector.put("look", self.look_page)
            # 3.7 phase 3.5: left, the six things on the picture and the arrows and text; right, the one selected
            self.selected_label = None  # ("item", overlay name) or ("ann", arrow or text id)
            self.label_page = QtW.QWidget(); lbl = QtW.QVBoxLayout(self.label_page); lbl.setContentsMargins(0, 0, 0, 0)
            self.overlay_controls = OverlayControls(self, lays[self.STEP_LABELS], lbl)
            from .gui_richtext import RichText
            self.title_le = RichText(single=True); self.title_le.setPlaceholderText("for example the name of the sample")
            self.title_le.setToolTip("The text of the title, bottom left of the picture (switch Title on to show it). Select "
                                     "words and use B, I, x² or x₂ to style them, for example a species name in italic")
            self.title_le.textChanged.connect(lambda t: (self._style_set("title", t), self.overlay_controls.sync()))
            self.title_le.finished.connect(lambda: self._runs_set(self.spec.get("style") if self.spec else None, "title_runs",
                                                                  self.title_le.runs()))
            self.overlay_controls.pages["title"].insertRow(0, "Text", self.title_le)
            from .gui_annotations import AnnotationMouse, AnnotationPanel, preview_menu
            self.ann_panel = AnnotationPanel(self, lays[self.STEP_LABELS], lbl); self.ann_mouse = AnnotationMouse(self)
            self.inspector.put("label", self.label_page)
            lays[self.STEP_LABELS].addWidget(self.levels.note("left_labels")); lays[self.STEP_LABELS].addStretch(1)
            self.label_editor = None; self.preview_menu_extras = [preview_menu(self)]
            self.legend_cb, self.slabel_cb = self.overlay_controls.cb["legend"], self.overlay_controls.cb["slice_label"]
            from .gui_presets import PresetsPanel
            self.presets = PresetsPanel(self, lay)  # 3.7: the looks to choose from (also sets win.bg_row)
            lay.addStretch(1)
            # preview side
            self.right = QtW.QStackedWidget()
            right = QtW.QWidget(); rl = QtW.QVBoxLayout(right); rl.setContentsMargins(0, 0, 0, 0)
            self.right.addWidget(right); self.right.addWidget(self.explore.page)
            self.tabs.currentChanged.connect(self._tab_changed); self.steps.reselected.connect(self._step_reselected)
            self.prev = Preview()
            self.toolbar = OverlayToolbar(self); rl.addWidget(self.toolbar)
            from .gui_drawing import DrawBar, Pen  # 3.6: drawing arrows and shapes (R17)
            self.drawbar = DrawBar(self); rl.addWidget(self.drawbar); self.pen = Pen(self); self.prev.pen = self.pen
            self.prev.overlay = OverlayDrag(self)
            from .gui_cutdrag import CutDrag
            self.cut_drag = CutDrag(self)  # (after PLAN-3.7: a cut's faces dragged in the picture)
            from .gui_boxdrag import BoxDrag
            self.box_drag = BoxDrag(self)  # (2026-12-16: a model's box moved and resized in the picture)
            self.prev.clicked.connect(self.on_click); self.prev.dragged.connect(self.on_drag)
            self.prev.released.connect(self.on_release); self.prev.wheel.connect(self.on_wheel)
            self.clicks = ClickModes(self); self.prev.boxed.connect(self.clicks.boxed); self.prev.lined.connect(self.clicks.lined)  # the click mode in the preview, if any
            self.clicks.follow(self.pick_btn, lambda m: isinstance(m, (NewCloseup, CloseupObject)))
            from .gui_navigate import Navigator
            from .gui_paths import PointPanel
            self.nav = Navigator(self); self.prev.nav = self.nav
            from .gui_viewcube import ViewCube
            self.view_cube = ViewCube(self.prev, self); self.prev.cube = self.view_cube  # (free rotation Phase 4)
            from .gui_photo import Photo
            self.photo = Photo(self)  # 2026-12-13: View ▸ Photo mode
            from .gui_viewcube import CentreChip
            self.centre_chip = CentreChip(self.prev, self)  # 3.13: back from a double-clicked turning centre
            self._path_sel = None; self.path_edit_paused = None; self.point_panel = PointPanel(self)
            self._path_more = []; self._line_hover = None; self.points_table = None  # PLAN-3.7 9.3
            rl.addWidget(self.prev, 1)
            self.fresh = None  # 2026-12-13: the fresh scene of a click mode for something new (gui_fresh)
            self.top_edit = None; self.prev_strip_layout = rl  # 3.6: editing a camera path from above (gui_topview)
            from .gui_topview import strip as _top_strip
            _top_strip(self)
            self.timeline = Timeline()  # (3.7: across the whole window, under the panes: build_frame)
            self.timeline.frame_changed.connect(self.on_scrub); self.timeline.released.connect(lambda: self.schedule(0))
            self.timeline.part_selected.connect(self.select_part); self.timeline.part_activated.connect(self.open_part)
            self.timeline.transition_changed.connect(self.set_transition)
            self.timeline.annotation_changed.connect(self.set_annotation_time)
            self.timeline.annotation_selected.connect(lambda aid: (setattr(self.ann_mouse, "selected", [aid]), self.prev.update()))
            # 3.7 phase 3.6: left, what the movie is for and its name and folder; right (inspector), the check list,
            # the estimate, Make movie, and the quality details (folded); the stage shows the finished movie
            self.quality_cb = QtW.QComboBox()
            for t, wh in QUALITY:
                self.quality_cb.addItem(t, wh)
            self.quality_cb.setCurrentIndex(1); self.quality_cb.currentIndexChanged.connect(lambda _: (self.schedule(), self.purposes.sync()))
            self.quality_cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); self.quality_cb.setMinimumContentsLength(16)
            self.quality_cb.setToolTip("The size of the movie in pixels. Draft is quick for checking; 4K is slow to make.")
            from .gui_gallery import PurposeGallery
            mk.addWidget(QtW.QLabel("<b>What is the movie for?</b>"))
            self._note("Choose one or more. The settings they make are on the right, under Quality details.", mk)
            self.purposes = PurposeGallery(self); mk.addWidget(self.purposes)
            mk.addSpacing(8); mk.addWidget(QtW.QLabel("<b>Name and folder</b>"))
            nf = QtW.QFormLayout(); mk.addLayout(nf)
            self.name_le = QtW.QLineEdit("tomogram_reveal"); self.name_le.setToolTip("The name of the movie file (.mp4 or .mov is added)")
            self.folder_le = QtW.QLineEdit(self.st.outdir); self.folder_le.setMinimumWidth(120)
            self.folder_le.setToolTip("The folder the movie is saved in. Your data folders are never written to.")
            fb = QtW.QPushButton("Choose..."); fb.setToolTip("Choose the folder to save the movie in"); fb.clicked.connect(self.choose_folder)
            row = QtW.QHBoxLayout(); row.addWidget(self.folder_le, 1); row.addWidget(fb)
            nf.addRow("Name", self.name_le); nf.addRow("Save in", row)
            mk.addStretch(1)
            from .gui_fold import Section
            from .gui_preflight import Preflight
            self.make_page = QtW.QWidget(); mv = QtW.QVBoxLayout(self.make_page); mv.setContentsMargins(0, 0, 0, 0); self.make_group = self.make_page
            self.preflight = Preflight(self); mv.addWidget(self.preflight)
            for w in (self.name_le, self.folder_le):
                w.textChanged.connect(lambda _t: self.preflight.refresh())
            det = Section("Quality details", "quality_details", False, "Size, kinds of file, file size and codec, smooth edges, "
                          "frames per second, motion blur, and arrows and text as separate movies")
            self.quality_sec = det; df = QtW.QFormLayout(det.body); df.setRowWrapPolicy(QtW.QFormLayout.WrapLongRows)
            df.addRow("Quality", self.quality_cb)
            self.export = ExportControls(self, df)  # save as, file size and codec, notes (the estimates go above the button)
            mv.addWidget(QtW.QLabel("<b>Estimated file sizes</b>")); mv.addWidget(self.export.est_lbl)
            self.aa_movie = QtW.QComboBox()
            for t, d in AA_MOVIE:
                self.aa_movie.addItem(t, d)
            self.aa_movie.setToolTip("Smooth edges in the movie. Best (the default) looks cleanest; Off is fastest.")
            self.aa_movie.activated.connect(lambda j: self.spec is not None and (ensure_look(self.spec)["aa"].__setitem__("movie", self.aa_movie.itemData(j)), self.schedule()))
            df.addRow("Smooth edges in the movie", self.aa_movie)
            self.fps_cb = QtW.QComboBox()  # 3.5: smoother motion
            for t, d in (("30 frames/s", 30), ("60 frames/s", 60)):
                self.fps_cb.addItem(t, d)
            self.fps_cb.setToolTip("60 frames/s gives smoother motion. Files are about 1.6 times larger and rendering takes twice as long.")
            self.fps_cb.activated.connect(lambda j: self.spec is not None and (self.spec["output"].__setitem__("fps", int(self.fps_cb.itemData(j))),
                                                                           self.schedule()))
            self.blur_cb = QtW.QCheckBox("Motion blur")
            self.blur_cb.setToolTip("Blur fast-moving detail a little, as a camera would, so fine membranes do not look stepped while the "
                                    "camera moves. Renders 4 pictures per frame (4 times slower); used for the movie only, not the preview.")
            self.blur_cb.toggled.connect(lambda on: self.spec is not None and (self.spec["output"].__setitem__("motion_blur", bool(on)),
                                                                              self.schedule()))
            df.addRow("Frames per second", self.fps_cb); df.addRow("", self.blur_cb)
            self.export.add_layers_row(df)  # 3.6: arrows and text in the movie, or as separate transparent movies
            self.go_btn = QtW.QPushButton("Make movie"); variant(self.go_btn, "filled", "l"); self.go_btn.clicked.connect(self.make_movie)
            self.cancel_btn = QtW.QPushButton("Cancel"); self.cancel_btn.setToolTip("Stop making the movie; its unfinished files are deleted."); self.cancel_btn.clicked.connect(self.cancel_render)
            self.cancel_btn.setToolTip("Stop making the movie (the files made so far are deleted; an older movie stays)")
            mv.addSpacing(6); mv.addWidget(self.go_btn)
            from .gui_motion import WavyProgress, press_corner
            row = QtW.QHBoxLayout(); self.progress = WavyProgress(); row.addWidget(self.progress, 1); row.addWidget(self.cancel_btn)
            mv.addLayout(row)
            self.status_lbl = QtW.QLabel(""); self.status_lbl.setStyleSheet(DIM); self.status_lbl.setWordWrap(True); mv.addWidget(self.status_lbl)
            self.last_btn = QtW.QPushButton("The last movie..."); self.last_btn.setFlat(True); self.last_btn.setVisible(False)
            self.last_btn.setToolTip("Show the movie made last: play it, or open its folder")
            self.last_btn.clicked.connect(lambda: self.show_done(True)); mv.addWidget(self.last_btn, 0, QtC.Qt.AlignLeft)
            mv.addSpacing(6); mv.addWidget(det)
            self.inspector.put("make", self.make_page)
            # the finished movie, on the stage (design: the hero moment)
            self.done_page = QtW.QWidget(); self.done_page.setObjectName("done_page"); dv = QtW.QVBoxLayout(self.done_page)
            dv.addStretch(1)
            self.done_title = QtW.QLabel("Your movie is saved"); f = self.done_title.font(); f.setPointSizeF(f.pointSizeF() * 1.8)
            f.setBold(True); self.done_title.setFont(f); self.done_title.setAlignment(QtC.Qt.AlignCenter)
            self.done_file = QtW.QLabel(""); self.done_file.setAlignment(QtC.Qt.AlignCenter); self.done_file.setWordWrap(True)
            self.open_btn = QtW.QPushButton("Play movie"); self.open_btn.clicked.connect(lambda: self._open(self.last_movie))
            variant(self.open_btn, "filled", "l")
            self.open_btn.setToolTip("Open the movie in your video player")
            self.dir_btn = QtW.QPushButton("Show folder"); variant(self.dir_btn, "tonal", "l")
            self.dir_btn.clicked.connect(lambda: self._open(os.path.dirname(self.last_movie or self.folder_le.text())))
            self.dir_btn.setToolTip("Open the folder the movie was saved in")
            self.back_btn = QtW.QPushButton("Back to the picture"); self.back_btn.setFlat(True)
            self.back_btn.setToolTip("Show the preview again"); self.back_btn.clicked.connect(lambda: self.show_done(False))
            for w in (self.done_title, self.done_file):
                dv.addWidget(w)
            row = QtW.QHBoxLayout(); row.addStretch(1); row.addWidget(self.open_btn); row.addWidget(self.dir_btn); row.addStretch(1)
            dv.addSpacing(12); dv.addLayout(row); dv.addWidget(self.back_btn, 0, QtC.Qt.AlignCenter); dv.addStretch(2)
            # the stage: Movie / Slices switch and the message line above the picture
            stage = self.stage_w; sv = QtW.QVBoxLayout(stage); sv.setContentsMargins(8, 8, 8, 12)
            bar = QtW.QHBoxLayout(); bar.setSpacing(2); self.stage_btns = {}
            grp = QtW.QButtonGroup(self); grp.setExclusive(True)
            for key, text, tip in (("movie", "Movie", "The 3D preview of the movie at the playhead"),
                                   ("slices", "Slices", "Go through the tomogram slice by slice, with the segmentation over it")):
                b = QtW.QPushButton(text); b.setCheckable(True); b.setToolTip(tip); grp.addButton(b); bar.addWidget(b)
                b.clicked.connect(lambda _=False, key=key: self.show_slices(key == "slices")); self.stage_btns[key] = b
            self.stage_btns["movie"].setChecked(True); bar.addStretch(1); sv.addLayout(bar)
            self.right.addWidget(self.done_page)  # index 2: the finished movie (3.7)
            from .gui_motion import LoadingIndicator, press_corner
            self.loading = LoadingIndicator(self.stage_w)  # 3.7 phase 6: while files are read
            for b in (self.go_btn, self.open_btn, self.dir_btn, self.steps.next_btn):
                press_corner(b)
            self.empty = EmptyState(lambda: self.data.add_files(), self.load_demo); self.right.addWidget(self.empty)  # index 3
            sv.addWidget(self.right, 1)
            build_frame(self, self.steps, stage, self.inspector, self.timeline); self.levels.pages_made(det)
            press_corner(self.app_bar.make); press_corner(self.empty.add_btn)
            self.steps.panel.setMinimumWidth(PANEL_W); self.inspector.setMinimumWidth(PANEL_W)
            self.hsplit.setSizes([PANEL_W + 60, 900, PANEL_W])  # (phase 1: some pages are still laid out for about 400 px)
            self.steps.blockSignals(True); self.steps.setCurrentIndex(self.STEP_DATA); self.steps.blockSignals(False)
            self.cancel_btn.hide(); self.progress.hide(); self.open_btn.setEnabled(False)
            self.last_movie = None

        # ---------- messages and state ----------
        def say(self, text, kind=None, action=None, stay=False):
            """A message at the bottom of the stage (3.7: the Snackbar; one place, no status bar). kind None, "ok" or
            "err"; action: (label, function) for one natural next thing, such as Play."""
            self._msg = (text, kind); self._style_message()
            self.snack.show_message(text or "", kind, action, stay)

        def _style_message(self):
            col = message_color(getattr(self, "_msg", ("", None))[1], on_snackbar=True)
            self.msg_lbl.setStyleSheet(f"color:{col}" if col else "")

        @property
        def selected_part(self):
            return getattr(self, "_selected_part", None)

        @selected_part.setter
        def selected_part(self, pid):
            """The part selected on the timeline; the Structures step's eyes follow it (3.6)."""
            old = getattr(self, "_selected_part", None); self._selected_part = pid
            if pid != old and hasattr(self, "vis_scope"):
                refresh_eyes(self)

        # 3.7: six steps (gui_shell.STEPS). TAB_* are the old tab names, kept for one release: Presets is part of Look,
        # and Explore is the Slices view of the stage (show_slices), not a step.
        STEP_DATA, STEP_STRUCTURES, STEP_MOVIE, STEP_LOOK, STEP_LABELS, STEP_MAKE = range(6)
        TAB_DATA, TAB_MOVIE, TAB_LOOK, TAB_PRESETS = STEP_DATA, STEP_MOVIE, STEP_LOOK, STEP_LOOK

        # ---------- playback ----------
        def toggle_play(self):
            self.stop_play() if self.playing else self.start_play()

        def start_play(self):
            if self.playing or self.spec is None or self.busy or self.gen is not None or self.st.ren is None or not self.st.can_show:
                return
            if self.right.currentIndex() == 2:  # the finished movie was shown: back to the picture
                self.right.setCurrentIndex(0)
            self.steps_seen.add("movie")
            from . import gui_topview
            gui_topview.leave(self)  # (2026-12-19: the movie plays, not the view from above)
            spec = self.spec_for(); plan = self.st.plan_frame(spec, {"frame": self.timeline.frame})[0]
            if len(plan.frames) < 2:
                return
            f0 = self.timeline.frame if self.timeline.frame < len(plan.frames) - 1 else 0  # at the end: from the start
            w, h = self.st._psize(spec)
            self.playing = dict(t0=time.monotonic(), f0=f0, spec=spec, frames=plan.frames, fps=plan.fps,
                                size=(w * 2 // 3, h * 2 // 3), drawn=0, last=None)
            self.playing.update(full=self.playing["size"], small=(w // 2, h // 2))
            self._show_playing(True); self.prev_timer.stop(); self.play_timer.start()

        def _show_playing(self, on):
            """The Play button says what a click does now."""
            from .gui_icons import set_icon
            self.play_btn.setText("Stop" if on else "Play"); set_icon(self.play_btn, "pause" if on else "play_arrow", 20, "on-secondary-container")

        def play_part(self, pid):
            """Play only one part in the preview (from its start to its end)."""
            plan = self.timeline.canvas.plan
            rng = None
            if plan is not None:
                from .storyboard import main_range
                rng = main_range(plan, pid)
            if rng is None:
                return
            self.stop_play(); self.timeline.set_frame(rng[0]); self.toggle_play()
            if self.playing:
                self.playing["stop_at"] = rng[0] + rng[1] - 1

        def stop_play(self):
            if not self.playing:
                return
            last = self.playing["last"]; self.playing = None; self.play_timer.stop(); self._show_playing(False)
            if self.prev.note.text() == SKIP_NOTE:
                self.prev.set_note("")
            if last is not None:  # leave the preview on the frame it stopped at, at full quality
                self.req = {"frame": last}; self.schedule(0)
            self.presets.resume()

        def _play_step(self):
            p = self.playing
            if p is None:
                return
            f = p["f0"] + int((time.monotonic() - p["t0"]) * p["fps"])
            last = min(len(p["frames"]) - 1, p.get("stop_at", len(p["frames"]) - 1))
            end = f >= last
            # Frames that take longer to draw than the movie gives them: show every n-th frame, evenly spaced, rather
            # than whichever frame the clock reached (that skipped 1, then 4, then 2 ... and looked jittery).
            step = p.get("step", 1); base = p.get("base", p["f0"])  # (lined up from where the step last changed)
            f = min(base + (f - base) // step * step, last) if not end else last
            if f != p["last"]:
                t0 = time.monotonic(); self.st.ren.text_ref_h = self.st._psize(p["spec"])[1]
                self.st.ren.in_run = True; self.st.ren.clock = f / float(p["fps"])  # PLAN-looks 8: paint that flickers, as in the movie
                self.st.ren.blur_cap = PLAY_BLUR  # 3.6: playback shows the background blur at the light level
                try:
                    from .gui_framestore import adopt, frame_key, shown_state
                    ren = self.st.ren; aa = look_settings(p["spec"])["aa"]["preview"]
                    key = frame_key(p["spec"], p["frames"][f], p["size"], aa, False, None, ren, PLAY_BLUR)
                    hit = self.frame_store.get(key, ren) if self.frame_store.limit > 0 else None
                    if hit is not None:  # 3.7 4.4: played before
                        img = hit["img"]; adopt(ren, hit["shown"])
                    else:
                        ren.shadows_async = True; self.sync_effects()
                        img = ren.show(p["frames"][f], p["spec"], p["size"], aa=aa)
                        self.frame_store.put(key, img, ren, shown_state(ren))
                except Exception as exc:
                    traceback.print_exc(); self.stop_play(); self.say(f"Playback stopped: {exc}", "err"); return
                finally:
                    self.st.ren.text_ref_h = None; self.st.ren.blur_cap = None; self.st.ren.shadows_async = False
                    self.st.ren.in_run = False; self.st.ren.clock = None
                self._make_part_surfaces()
                from .gui_fills import make_pending
                make_pending(self)
                dt = time.monotonic() - t0
                p["avg"] = dt if p.get("avg") is None else 0.7 * p["avg"] + 0.3 * dt
                if p["drawn"] >= 2:
                    if p["avg"] * p["fps"] > 2.5 and p["size"] == p["full"]:  # slow: a smaller picture (scaled up to fit)
                        p["size"] = p["small"]; p["avg"] = None
                    else:  # grows at once; shrinks only when clearly faster, and not onto a border (it flipped there)
                        need = p["avg"] * p["fps"] * 1.1
                        new = step if step - 1.5 <= need <= step else int(np.ceil(need if need > step else need + 0.5))
                        new = max(1, min(10, new))
                        if new != step:
                            p["step"], p["base"] = new, f
                skipped = p["last"] is not None and f - p["last"] > 1
                p["last"] = f; p["drawn"] += 1
                if skipped and not p.get("noted"):  # 3.5: judge smoothness from the movie, not from the preview
                    p["noted"] = True; self.prev.set_note(SKIP_NOTE)
                self.prev.set_image(to_qimage(img)); self.frame = f
                self.timeline.set_frame(f)
            if end:
                self.stop_play()

        def _test_real_shadows(self):
            """Find out once, off the window's thread, whether VTK shadow maps work here (never with software rendering)."""
            from .shadows import real_shadows_available
            if self.st.headless:
                self.st.real_shadows_ok, self.st.real_shadows_note = real_shadows_available(True)
                self.look_controls.sync(); return
            self._shadow_worker = Worker(lambda log: real_shadows_available(False))

            def done(r):
                self.st.real_shadows_ok, self.st.real_shadows_note = r
                if self.st.ren is not None:
                    self.st.ren.real_shadows_ok = r[0]
                self.look_controls.sync()
            self._shadow_worker.done.connect(while_alive(self, done)); self._shadow_worker.start()

        def apply_help(self):
            """Tooltips for every control (texts in help_texts.py); called after lists are rebuilt."""
            from .help_texts import apply
            apply(self)
            for page in self.pages:  # drop-down lists may shrink (long entries end in "..."), so rows fit the left side
                for cb in page.findChildren(QtW.QComboBox):
                    if cb.sizeAdjustPolicy() != QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon:
                        cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(6)

        def _help_menu(self):
            h = self.project.help_menu; h.addSeparator()
            self.tips_act = h.addAction("Show tips on hover"); self.tips_act.setCheckable(True)
            self.tips_act.setChecked(self.settings.value("tips", True, type=bool))
            app = QtW.QApplication.instance()
            self.tips_act.toggled.connect(lambda on: (self.settings.setValue("tips", bool(on)), app.setProperty("tomoreveal_tips", bool(on))))
            app.setProperty("tomoreveal_tips", self.tips_act.isChecked())
            if not hasattr(app, "_tip_filter"):  # one filter for the whole program (a filter per window slows every event)
                app._tip_filter = TipFilter(app); app.installEventFilter(app._tip_filter)
            h.addAction("What is this?", lambda: QtW.QWhatsThis.enterWhatsThisMode())

        def _scroll_to(self, w):
            """Scroll the tab page that holds w so that w is visible."""
            p = w.parentWidget()
            while p is not None and not isinstance(p, QtW.QScrollArea):
                p = p.parentWidget()
            if p is not None:
                p.ensureWidgetVisible(w, 0, 20); p.horizontalScrollBar().setValue(0)

        def _tab_changed(self, i):
            """Another step was opened (3.7: the rail)."""
            from .gui_annotations import end_label
            end_label(self)
            if i != self.STEP_MOVIE and getattr(self, "top_edit", None) is not None:  # (2026-12-19)
                from . import gui_topview
                gui_topview.leave(self)
            self.show_done(False); self.stop_play(); self._sync_stage_bars(); self.schedule(0); self.levels.fresh(); self.sync_app_bar()
            if i == self.STEP_MAKE:  # the check list follows what happens (surfaces, paths, files) once a second
                self.purposes.sync(); self.preflight.refresh(); self.preflight.timer.start()
            else:
                self.preflight.timer.stop()
            if self.spec is not None and self.steps.key(i) in ("structures", "look", "labels"):
                self.steps_seen.add(self.steps.key(i))  # done once opened (design guide-2: a hint, never a gate)
            self.sync_guide()
            if i == self.STEP_DATA:  # opening Data shows the settings of the data (or of the file selected there)
                self._insp_last = "file" if self.data.selected else "data"
            elif i == self.STEP_MOVIE and self._insp_last in ("cut", "clip") and self.selected_cut is not None:
                pass  # (the cut clicked there before, PLAN-3.7 10.1; Movie step since 2026-12-13)
            elif i == self.STEP_STRUCTURES and self.selected_structure is not None:  # the structure clicked there before
                self._insp_last = "structure"
            elif i == self.STEP_LOOK:  # the settings of the look
                self._insp_last = "look"
            elif i == self.STEP_LABELS and self.selected_label is not None:  # the label clicked there before
                self._insp_last = "label"
            self.inspector.sync()
            if i == self.STEP_LOOK:
                QtC.QTimer.singleShot(300, self, self.presets.refresh)  # the pictures of the looks, after the preview

        # ---------- one history (3.7 phase 4) ----------
        def _can_edit(self):
            return getattr(self, "spec", None) is not None and getattr(self, "gen", None) is None and not getattr(self, "busy", False)

        def _edit(self, what):
            """Edit menu and its keys: never while a movie is made or files are read."""
            if not self._can_edit():
                return
            ed = self.editor
            {"undo": ed.undo, "redo": ed.redo, "split": ed.split, "duplicate": lambda: ed.duplicate(),
             "delete": lambda: ed.delete(), "next_step": lambda: ed.next_step()}[what]()

        def sync_edit_menu(self):
            ed = getattr(self, "editor", None)
            if ed is None or not hasattr(self, "act_undo"):  # (while the window is built)
                return
            ok = self._can_edit(); sel = ed.target() if ok else None
            self.act_undo.setEnabled(ok and ed.can_undo); self.act_redo.setEnabled(ok and ed.history.can_redo)
            self.act_split.setEnabled(ok and ed.can_split()); self.act_dup.setEnabled(bool(sel))
            self.act_del.setEnabled(bool(sel) and not edits.part_locked(self.parts_panel.part(sel)))
            self.act_step.setEnabled(ed.can_step())
            shots = (self.spec or {}).get("shots") or []
            self.act_lock_all.setEnabled(ok and any(not edits.part_locked(p) for p in shots))
            self.act_unlock_all.setEnabled(ok and bool(edits.locked_things(self.spec or {})))

        # ---------- guidance (3.7 phase 4) ----------
        def spec_key(self):
            """The settings as text: a movie saved with these settings is up to date (the Make movie step is done)."""
            return json.dumps(self.spec, sort_keys=True, default=str) if self.spec is not None else None

        def sync_guide(self):
            """The coach card of the open step, and the badges on the rail."""
            from .gui_guide import card_for, step_badges
            if self.spec is None or self.busy:
                self.coach.show_card(None)
                for i in range(self.steps.count()):
                    self.steps.set_badge(i, None)
                return
            self.coach.show_card(card_for(self, self.steps.key(), self.coach_closed))
            for i, b in step_badges(self).items():
                self.steps.set_badge(i, b)

        def close_card(self, key):
            """A closed card does not come back for this project (stored with it)."""
            if key:
                self.coach_closed.add(key)
            self.sync_guide()

        def goto_voxel(self):
            """Set the voxel size: the Data step's settings of the data, Scale first."""
            self.show_step(self.STEP_DATA); self.data.select(None); self._insp_last = "data"; self.inspector.sync()
            self.voxel_row.setFocus()

        def select_label(self, sel):
            """Select one of the six things on the picture (("item", name)), an arrow or text (("ann", id)), or none:
            its settings show in the inspector (3.7 phase 3.5)."""
            from .gui_overlays import LONG
            from .gui_annotations import show_title
            from . import annotations as an_
            a = an_.find(self.spec, sel[1]) if (sel and sel[0] == "ann" and self.spec is not None) else None
            if sel and sel[0] == "ann" and a is None:
                sel = None
            self.selected_label = sel
            oc, ap = self.overlay_controls, self.ann_panel
            item = sel[1] if sel and sel[0] == "item" else None
            for k, r in oc.rows.items():
                r.mark(k == item)
            oc.pages_box.setVisible(item is not None); ap.det_box.setVisible(a is not None)
            if item is not None:
                oc.show_page(item)
                self.inspector.title("label", LONG[item], "Drag it on the picture to move it, or its corner to change its size.")
            if a is not None:
                show_title(self, a)
            ap.show_details(a["id"] if a is not None else None)
            am = self.ann_mouse  # the arrows selected in the preview follow (one selection)
            if a is not None and a["id"] not in am.selected:
                am.selected = [a["id"]]; self.prev.update()
            elif a is None and am.selected:
                am.selected = []; self.prev.update()
            if sel is not None:
                self._insp_last = "label"
            self.inspector.sync()

        def _step_reselected(self, i):
            """The open step's rail button clicked again: its own settings come back on the right."""
            if i == self.STEP_DATA:
                self.data.select(None); self._insp_last = "data"; self.inspector.sync()
            elif i == self.STEP_STRUCTURES:
                self.select_structure(None)
            elif i == self.STEP_LOOK:
                self._insp_last = "look"; self.inspector.sync()
            elif i == self.STEP_LABELS:
                self.select_label(None)

        def _sync_stage_bars(self):
            """What is on the picture and the Draw tools sit over the picture in the Labels step only (3.7)."""
            on = self.spec is not None and self.steps.currentIndex() == self.STEP_LABELS and not (
                getattr(self, "photo", None) is not None and self.photo.on)
            self.toolbar.setVisible(on and self.levels.on); self.drawbar.setVisible(on and self.levels.on)  # (26 Dec 2026: advanced)

        def show_step(self, i):
            """Open step i (STEP_DATA ... STEP_MAKE) when it is available."""
            if self.steps.isTabVisible(i):
                self.steps.setCurrentIndex(i)

        def slices_shown(self):
            return self.right.currentIndex() == 1

        def show_slices(self, on):
            """The stage shows the tomogram slice by slice (on; this was the Explore tab) or the movie preview. The
            settings of the slices are in the inspector while they are shown."""
            on = bool(on) and self.spec is not None
            self.stage_btns["slices" if on else "movie"].setChecked(True)
            if on == self.slices_shown():
                return
            from .gui_annotations import end_label
            end_label(self); self.stop_play(); self.right.setCurrentIndex(1 if on else 0); self.inspector.sync()
            if on:
                self.explore.view.setFocus()
            self.schedule(0)

        def _set_z_range(self, zr):
            if self.spec:
                self.spec["z_range"] = zr; self._sync_zr(); self.schedule()

        def _sync_zr(self):
            """The Slices in the movie bar (inspector of the Data step) from spec["z_range"]."""
            nz = self.info["dims"][2]; lo, hi = self.spec.get("z_range") or (0, nz - 1)
            self.zr_s.set_range(0, nz - 1, lo, hi); self.zr_lbl.setText(f"{self.zr_s.lo + 1} – {self.zr_s.hi + 1}")

        def _zr_changed(self, lo, hi):
            if not self.spec:
                return
            nz = self.info["dims"][2]
            self.spec["z_range"] = None if (lo, hi) == (0, nz - 1) else [int(lo), int(hi)]
            self.zr_lbl.setText(f"{lo + 1} – {hi + 1}")
            self.explore._range_text(); self.explore._cache.clear()
            if self.slices_shown():
                self.explore.refresh()
            self.schedule()

        def select_file(self, key, chosen=True):
            """A file was clicked in the Data step (None: put away): its page in the inspector (3.7)."""
            self.selected_file = key
            if key is not None:
                name, kind = self.data.file_title(); self.inspector.title("file", name, kind)
            if chosen:
                self._insp_last = "file" if key is not None else "data"
            self.inspector.sync()

        def sync_app_bar(self):
            """Make movie and Photo at the top need data."""
            on = self.spec is not None; bar = self.app_bar
            for b, tip in ((bar.make, bar.make_tip), (bar.photo, bar.photo_tip)):
                b.setEnabled(on); b.setToolTip(tip if on else "Add a tomogram or a segmentation first")
            if on and self.steps.currentIndex() == self.STEP_MAKE:  # (it leads here; the large button on the right makes the movie)
                bar.make.setEnabled(False); bar.make.setToolTip("You are there: press Make movie on the right of the picture")

        def show_empty(self):
            for i in range(self.STEP_STRUCTURES, self.STEP_MAKE + 1):
                self.steps.setTabVisible(i, False)
            self.show_slices(False); self.stage_btns["slices"].setEnabled(False)
            self.steps.setCurrentIndex(self.STEP_DATA)
            self.timeline.setVisible(False); self.go_btn.setEnabled(False); self._sync_stage_bars(); self.voxel_row.setVisible(False)
            self.inspector.sync()
            kept = hasattr(self, "project") and self.project.kept is not None
            self.prev.clear_image("Your movie is kept. Add data, or File ▸ New to start over." if kept else
                                  "Drop files to begin.\n\nA tomogram, a segmentation, or both: the preview appears here.")
            self.sync_app_bar(); self.empty.set_kept(kept); self.right.setCurrentIndex(3); self.banner.show_text(""); self.sync_guide()
            if hasattr(self, "editor"):
                self.editor.refresh_buttons()  # (nothing to undo here)

        def set_busy(self, flag, msg=None):
            """While files are read: the Data step shows a progress line and the other tabs are disabled."""
            self.busy = flag; self.go_btn.setEnabled(not flag and self.st.can_show)
            for w in [p for i, p in enumerate(self.pages) if i != self.STEP_DATA] + [self.timeline, self.play_btn, self.explore.page,
                                                                                     self.explore, *self.steps.buttons[1:]]:
                w.setEnabled(not flag)  # nothing may use Studio or the renderer while the worker replaces them
            self.data.set_busy(flag, msg or ""); self.editor.refresh_buttons()  # (Undo buttons and the Edit menu)
            self.loading.start(msg, self.cancel_job) if flag else self.loading.stop()
            if flag:
                self.stop_play(); self.clicks.end(); self.export.stop()  # it starts again after a change
                QtW.QApplication.setOverrideCursor(QtC.Qt.BusyCursor); self.say(msg)
            else:
                QtW.QApplication.restoreOverrideCursor(); self.presets.resume()

        def mouse_down(self):
            """A drag in the preview (moving around, or an overlay item, an arrow or a path point)."""
            od = self.prev.overlay
            return self.nav.drag is not None or (od is not None and od.drag is not None)

        # ---------- loading ----------
        def dragEnterEvent(self, e):
            if e.mimeData().hasUrls():
                e.acceptProposedAction(); self.empty.set_drop(True)

        def dragLeaveEvent(self, e):
            self.empty.set_drop(False)

        def dropEvent(self, e):
            self.empty.set_drop(False)
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            projects = [p for p in paths if p.lower().endswith(".tomoreveal")]
            parts = [p for p in paths if p.lower().endswith(".trparts")]
            if parts and not projects:  # PLAN-3.7 15: exported parts
                from .gui_trparts import import_file
                e.acceptProposedAction(); import_file(self, parts[0]); return
            if projects:
                e.acceptProposedAction(); self.project.open(projects[0])
            elif paths:
                e.acceptProposedAction(); self.load(paths=paths)

        def run_job(self, fn, msg="Reading the files and building 3D surfaces. This can take a minute for large tomograms ...", then=None, back=None):
            """Run a Studio call that returns info() in the Worker thread; the renderer is made afterwards on this thread.
            then: what has to change together with the data, done here first, only if the job succeeds; returns a problem or "".
            back: for a job whose settings were changed before it: puts them back when it is cancelled or fails (returns a
            message instead of the usual one, or None)."""
            if self.busy or self.gen is not None:
                return
            self.editor.record_pending(); self.project.hold(); self._job_cancel = False; self.set_busy(True, msg)
            st = self.st

            def job(log):  # 3.7 3.2.2: Cancel stops at the next step and puts everything back as it was
                def checked(m):
                    if self._job_cancel:
                        raise UserError("Cancelled: nothing was changed.")
                    log(m)
                checked.cancelled = lambda: self._job_cancel  # flat sheets made during a load check it (3.7 3.2.2)
                libraries().join()  # (never two threads loading them at once)
                with st._rollback():
                    got = fn(checked); self._find_objects(st)
                    return got
            self.worker = Worker(job); self._then, self._back = then, back
            self.worker.log.connect(while_alive(self, lambda m: (self.say(m), self.data.log(m), self.loading.label.setText(m))))
            self.worker.done.connect(self._loaded); self.worker.failed.connect(self._load_failed)
            self.worker.start()

        def _find_objects(self, st):
            """At the end of a job, still in its thread: the structures of which the movie names single objects are taken
            apart into them (2026-12-24: done on the window's thread it stood still for 1.4 to 3.7 s with real sessions)."""
            from .parts import object_structures
            pend = getattr(self.project, "pending", None); spec = (pend.data.get("spec") if pend is not None else None) or self.spec
            for key in object_structures(spec) if st.ds is not None else ():
                k = st.ds.id_of(key)
                if k is not None and st.ds.bbox.get(k) is not None:
                    try:
                        st.ds.components(k)
                    except Exception:  # (said where it is needed)
                        traceback.print_exc()

        def load(self, paths=(), roi=None, image=None, features=()):
            if self.busy or self.gen is not None:
                self.not_now(); return
            st, paths, features = self.st, list(paths), list(features)
            self.run_job(lambda log: st.load(paths, roi=roi, image=image, log=log, as_features=features, make_renderer=False))

        def set_tomogram(self, key):
            self.data.choose_tomogram(key or None)

        def set_segmentation(self, key, on):
            self.data.switch(key, on)

        def remove_source(self, key):
            self.data.remove(key)

        def _object_refs(self, spec=None):
            """Every place the settings name one object of a structure: dicts holding a structure key and a component."""
            out = []; spec = spec or self.spec
            for p in spec.get("shots", []):
                tgt = p.get("target") or {}
                if tgt.get("class") is not None and tgt.get("component") is not None:
                    out.append((tgt, "class"))
                for it in tgt.get("items") or []:
                    if it.get("component") is not None:
                        out.append((it, "structure"))
                for it in (p.get("source") or {}).get("items") or []:
                    if it.get("component") is not None:
                        out.append((it, "structure"))
                for it in (p.get("object_move") or {}).get("items") or [] if isinstance(p.get("object_move"), dict) else []:
                    if isinstance(it, dict) and it.get("component") is not None:  # PLAN-3.7 Phase 11
                        out.append((it, "structure"))
            for a in spec.get("annotations") or []:
                for anc in [a.get("anchor"), a.get("pin")] + list(a.get("more") or []):
                    if isinstance(anc, dict) and anc.get("structure") is not None and anc.get("component") is not None:
                        out.append((anc, "structure"))
            return out + _fills.object_refs(spec)

        def flip_volume(self, axes):
            """Show the volume flipped (Data step, 3.5). The settings change when the data have."""
            axes = tuple(a for a in "xyz" if a in axes)
            if self.busy or self.gen is not None or not self.spec or not self.info:
                self.data.refresh(self.st.info()); return
            toggled = set(self.st.flip) ^ set(axes)
            if not toggled:
                return
            self.editor.record_pending(); before = self.st.ds.frozen(); self._at_size = {}  # (kept places are of the other side)
            self.run_job(lambda log: self.st.set_flip(axes, log=log, make_renderer=False),
                         "Flipping the volume and building 3D surfaces ...", lambda: self._flip_settings(before, toggled, axes))

        def _flip_settings(self, before, toggled, axes):
            """After a flip: the settings' points move along, and the objects in focus are found again by one of their
            voxels, as their numbers change. before: the dataset before the flip. Returns a message if some are lost."""
            n = dict(zip("zyx", before.shape))

            def moved(p):
                for a in toggled:
                    p[a] = n[a] - 1 - p[a]
                return p
            states = [self.spec, *self.editor.history.states]  # (2026-12-24: the Undo steps move along, so Undo goes on)
            fixes = [self._object_points(moved, before, s, seen) for seen in [{}] for s in states]
            for s in states:
                flip_spec(s, before.shape, toggled); s.pop("flip", None)
                if axes:
                    s["flip"] = list(axes)
            self._grid_kept = True; lost = [self._refind(fix, "flip") for fix in fixes][0]
            if len(toggled) % 2 and self.spec.get("models"):  # 25 Dec 2026: a fitted model was left out of its density without a word
                self._mirrored = ("The volume is now a mirror image of what it was. Models keep their hand, so they no longer fit: "
                                  "check them, and place them again.")  # (said again after the models are placed: gui_models.sync)
                lost = " ".join(t for t in (lost, self._mirrored) if t)
            return lost

        def _object_points(self, move, ds=None, spec=None, seen=None):
            """(ref, field, new xyz) of every object in focus: one of its voxels, moved by move({"x","y","z"}). ds: the
            dataset the objects are in (a frozen() one from before a change); the current one when left out. seen: the
            voxels found already ({(structure, object): xyz}), for many settings of the same data (the Undo steps)."""
            ds = ds or self.st.ds; fix = []; seen = {} if seen is None else seen
            for ref, field in self._object_refs(spec):
                k, cid = ds.id_of(ref.get(field)), ref.get("component")
                try:
                    if (k, int(cid)) not in seen:
                        sl = ds._comp_slices(k, int(cid)); lbl, objs, _ = ds.components(k)
                        vox = np.argwhere(lbl[objs[int(cid) - 1]] == int(cid))
                        seen[(k, int(cid))] = vox[len(vox) // 2] + np.array([s.start for s in sl])
                    z, y, x = seen[(k, int(cid))]
                except (KeyError, IndexError, TypeError, ValueError):
                    continue  # it was not there before either
                p = move({"x": float(x), "y": float(y), "z": float(z)})
                fix.append((ref, field, (p["x"], p["y"], p["z"])))
            return fix

        def bin_volume(self, b):
            """Open smaller (Data step, 3.6): show everything at full, half or quarter size. The settings' points, slice
            numbers and object sizes are scaled along; the objects in focus are found again by one of their voxels."""
            b = int(b)
            if self.busy or self.gen is not None or not self.spec or not self.info:
                self.data.refresh(self.st.info()); return
            old = self.st.bin
            if b == old:
                return
            from .volumes import binned_shape
            self.editor.record_pending(); r = old / b; ds = self.st.ds
            native = self.st.full_shape()
            # the settings, every Undo step, and the settings kept as they were at other sizes: all of them move along
            states = [self.spec, *self.editor.history.states, *(then for _was, then in self._at_size.values())]; seen = {}
            kept = {**self._at_size, old: (copy.deepcopy(self.spec), copy.deepcopy(self.spec))}
            states.append(kept[old][1])
            fixes = [self._object_points(lambda p: {a: v * r for a, v in p.items()}, spec=s, seen=seen) for s in states]
            # (read only: nothing changes before the job)
            what = "full size" if b == 1 else f"1/{b} size"
            self.run_job(lambda log: self.st.set_bin(b, log=log, make_renderer=False), f"Making the volume {what} and building 3D surfaces ...",
                         lambda: self._bin_settings(r, binned_shape(native, b), b, states, fixes, kept))

        def reshape_volume(self, as_cubes):
            """Treat the voxels as cubes, or draw them out to their true shape (Data step): the volume gets another height,
            and every place in the settings and the Undo steps moves along (25 Dec 2026: arrows and camera points stayed
            behind, cuts and the clip box were thrown away)."""
            if self.busy or self.gen is not None or not self.spec or not self.info:
                self.data.refresh(self.st.info()); return
            self.editor.record_pending(); self._at_size = {}; old = self.st.ds.shape; seen = {}
            states = [self.spec, *self.editor.history.states]
            fixes = [self._object_points(lambda p: p, spec=s, seen=seen) for s in states]  # (moved once the new size is known)
            self.run_job(lambda log: self.st.set_as_stored(as_cubes, log=log, make_renderer=False), "Changing the shape of the voxels ...",
                         lambda: self._reshape_settings(old, states, fixes))

        def _reshape_settings(self, old, states, fixes):
            from .parts import rescale_spec
            ds = self.st.ds; f = {a: n / o for a, n, o in zip("zyx", ds.shape, old)}

            def pt(p):  # (the middle of a voxel stays the middle: volumes.to_equal)
                return [(float(v) + 0.5) * f[a] - 0.5 for v, a in zip(p, "xyz")]
            for s in states:
                rescale_spec(s, pt, lambda d: float(d) * f["x"], lambda v, a: (int(v) + 0.5) * f[a] - 0.5, ds.shape)
                if ds.stretch:
                    s["equal_voxels"] = list(ds.stretch)
                else:
                    s.pop("equal_voxels", None)
            self._grid_kept = True
            return [self._refind([(ref, field, pt(xyz)) for ref, field, xyz in fix], "change") for fix in fixes][0]

        def _bin_settings(self, r, shape, b, states, fixes, kept):
            """After Open smaller has worked (N-26: before, the settings were scaled first and stayed scaled when it failed):
            points, slice numbers and object sizes scaled by r, and the objects in focus found again by a voxel of each, in
            the settings and in every Undo step (states). kept: {size: (the settings there, the same moved along since)}: back
            at that size, everything not changed meanwhile is exactly as it was (rounding lost 1 voxel in 2)."""
            from .edits import put_back_size
            from .storyboard import bin_spec
            for s in states:
                bin_spec(s, r, shape)
                if b > 1:
                    s["bin"] = b
                else:
                    s.pop("bin", None)
            problems = [self._refind(fix, "change") for fix in fixes]
            was = kept.pop(b, None); self._at_size = kept; self._grid_kept = True
            def cut(s):  # (another threshold makes other objects: their old numbers would name the wrong ones)
                return {k: (c or {}).get("threshold") for k, c in (s.get("classes") or {}).items()}
            if was is not None and cut(self.spec) == cut(was[1]):
                for s in [self.spec, *self.editor.history.states]:
                    new = put_back_size(s, was[1], was[0]); s.clear(); s.update(new)
            return problems[0]

        def _refind(self, fix, what):
            """Find each object in focus again by a voxel of it (ref, field, xyz) in the current data; a message if some are lost."""
            ds = self.st.ds; lost = 0
            for ref, field, xyz in fix:
                k = ds.id_of(ref.get(field)); cid = None
                try:
                    cid = ds.pick_component(k, xyz, r=2) if k is not None else None
                except (KeyError, IndexError, TypeError, ValueError):
                    cid = None
                if cid:
                    ref["component"] = int(cid)
                else:
                    lost += 1
                    if ref.get("fill") is not None:
                        ref["lost"] = True
            _fills.put_refs([ref for ref, _, _ in fix])
            return f"{lost} object{'s' if lost != 1 else ''} in focus could not be found again after the {what}; " \
                   "choose them again in their close-up." if lost else ""

        def _loaded(self, info):
            then, self._then = self._then, None; self._back = None
            self.frame_store.clear()  # (2026-12-24: kept pictures hold the data they were drawn from: every tomogram stayed in memory)
            try:
                problem = then() if then is not None else ""
            except Exception as exc:  # the data are there all the same
                traceback.print_exc(); problem = f"Something unexpected went wrong ({type(exc).__name__}: {exc}). The details are in the log (Help ▸ Show log folder)."
            try:
                self.st.ensure_renderer()
            except Exception as exc:
                traceback.print_exc(); self.set_busy(False); self.say(f"Could not start the 3D renderer: {exc}", "err"); return
            self.set_busy(False); kept, self._grid_kept = getattr(self, "_grid_kept", False), False
            self.apply_info(info, grid_kept=kept)
            if not self.busy:
                self._mirrored = None  # (no model was placed again)
            if problem:
                self.say(problem, "err")

        def cancel_job(self):
            """Cancel reading files or changing the size (3.7 3.2.2): the job stops at its next step and puts back what it
            changed."""
            self._job_cancel = True; self.loading.cancel_btn.setEnabled(False); self.loading.label.setText("Cancelling ...")

        def _load_failed(self, msg):
            cancelled = getattr(self, "_job_cancel", False); self._job_cancel = False
            self._then = None; self.set_busy(False); msg = ("" if cancelled else self.project.load_failed()) + msg
            back, self._back = getattr(self, "_back", None), None
            if back is not None and self.spec is not None:
                said = back(); msg = said if cancelled and said else msg
                self.editor.history.called_off(self.spec)
            try:
                self.st.ensure_renderer()
                self.apply_info(self.st.info(), keep_message=True)
            except Exception:
                traceback.print_exc()
            self.say(msg, None if cancelled else "err")

        def not_now(self):
            """Opening, loading or starting over while a movie is made or files are read."""
            self.say("Not while a movie is made or files are read. Press Cancel first, or wait until that is done.", "err")

        def start_over(self):
            """Unload everything: a new, empty project (File > New)."""
            if self.busy or self.gen is not None:
                self.not_now(); return
            if not self.project.confirm_discard("starting over"):
                return
            self.unload(); self.project.autosave.remove(); self.say("")

        def unload(self):
            """Leave the current work (whoever calls this has asked): end everything that would go on using its settings
            or its renderer, then empty the window."""
            if self.photo.on:  # 2026-12-23: the steps and the app bar stayed away in the empty window
                self.photo.leave()
            self.stop_play(); self.clicks.end()
            from .gui_fills import forget_jobs
            forget_jobs(self); self.frame_store.clear()
            self.point_panel.close_panel()
            le, self.label_editor = self.label_editor, None
            if le is not None:
                le.hide(); le.deleteLater()
            self.nav.forget()
            for t in (self.thr_timer, self.param_timer, self.prev_timer, self.editor.hist_timer, self.nav.anim):
                t.stop()
            self._thr_reset = 0; self._param_pending = {}; self.nav._anim = None
            self.coach_closed, self.steps_seen, self.saved_movie_spec = set(), set(), None  # (3.7: they belong to the project)
            self.st.reset(); self.info = self.spec = None; self.timeline.canvas.ds = None  # (it kept the old volume in memory)
            self.editor.reset_history(); self.data.refresh(self.st.info()); self.project.forget(); self.show_empty()
            self._models_sent = None; self.models_box.refresh()

        def apply_info(self, info, keep_message=False, grid_kept=False):
            """Show what is loaded now. grid_kept: the volume was only flipped or made smaller, and the settings and Undo
            steps moved along (_flip_settings, _bin_settings)."""
            prev = self.info; odd = " ".join(info[n] for n in ("shape_note", "data_note")
                                             if info.get(n) and not (prev and prev.get(n) == info[n]))  # (said once per tomogram)
            self.info = info; self.data.refresh(info)
            self.st.ds.path_async = True  # the window plans without waiting for paths (it may be a new dataset)
            if not info.get("can_show"):
                if not keep_message:
                    self.say(info.get("message", ""))
                self.thr_timer.stop(); self.spec = None; self.project.nothing_shown(); self.show_empty(); return
            kept, note = self.project.take_kept(info)
            if kept is not None:
                self.spec, prev = kept.spec, kept.info
            same = bool(prev and prev.get("can_show") and self.spec)
            if not same:
                self._at_size = {}; self.spec = info["spec"]; self.req = self._main_req()
                if self.project.pending is None:  # a new project (not one being opened): the Soft look (3.5, the user's choice)
                    from .look import apply_look
                    from .overlays import set_item
                    from .parts import tomogram_setting
                    apply_look(self.spec, "soft")
                    set_item(self.spec, "legend", fixed=True, empty_rows="close")  # 3.6: one box size; rows that leave fade (legend_fixed); 3.7: hidden rows close up
                    for item in ("scale_bar", "slice_label", "title"):
                        set_item(self.spec, item, edge=True)  # 24 Dec 2026: readable over dark structures and a light slice
                    self.spec["view_mode"] = "free"  # free rotation: new projects turn like a ball (the user's answer)
                    from .look import mark_membranes  # OM, IM, S-layer ...: ticked as membranes from the start
                    mark_membranes(self.spec["classes"])  # (kept with it: another name does not change what it is)
                    self.spec["return_to_overview"] = False  # the movie ends on its last part (the user's choice)
                    for part in self.spec.get("shots", []):  # and still overviews (3.5: the user's choice)
                        if part.get("type") == "overview" and part.get("motion") == "rock" and part.get("view") is None:
                            part["motion"] = "none"
                            part.update(steady_zoom=True, centre="shown", ease_start="gentle", auto_flight=True)
                            # (2026-12-24: as an overview added by hand; without them a spin of this part moved the camera
                            # in and out by 60 % and washed the colours out)
                    if info.get("has_tomogram"):  # after slide up and slide back, only the segmentation (the user's choice)
                        for part in self.spec.get("shots", [])[2:]:
                            if part.get("type") in ("slide", "overview", "focus", "hold", "path"):
                                part["tomogram"] = tomogram_setting("hidden")
            else:  # keep the user's settings of every structure that is still there
                # (2026-12-24: Size: half threw away the clip box, cuts, models, pans and slice numbers it had just scaled)
                same_grid = grid_kept or prev.get("dims") == info.get("dims")
                there = set(self.spec.get("classes") or {}); merge_settings(self.spec, info["spec"], same_grid=same_grid)
                if self.project.pending is None:  # (a segmentation added now: its membranes too)
                    from .look import mark_membranes
                    mark_membranes(self.spec["classes"], [k for k in self.spec["classes"] if k not in there])
                if not same_grid:
                    self._at_size = {}  # (what was kept from other sizes is of the old data)
                if not same_grid and not note:
                    note = ("This data has another size, so places set before (clip box, cuts, models, slice numbers) start "
                            "again, and so does Undo.")
            if not same or not self.name_le.text().strip():
                self.name_le.setText(re.sub(r"\.[^.]+$", "", info.get("tomo_name") or "tomogram")[:60] + "_reveal")
            for i in range(self.STEP_STRUCTURES, self.STEP_MAKE + 1):
                self.steps.setTabVisible(i, True)
            self.sync_app_bar()
            self.stage_btns["slices"].setEnabled(True)
            self._sync_thresholds(); self.explore.set_data(info)
            self.timeline.setVisible(True); self.go_btn.setEnabled(True); self._sync_stage_bars()
            if self.right.currentIndex() == 3:  # the empty stage: the picture comes
                self.right.setCurrentIndex(0)
            self.build_controls()
            if odd and not note:
                self.say(odd, "warn")
            elif not keep_message and (note or not same):
                self.say(note or "Your movie is ready to play.", "ok", None if note else ("Play", self.start_play))
                QtC.QTimer.singleShot(12000, self, self.levels.tell_once)
            elif not keep_message:  # (2026-12-17: adding a model or a flip said "ready to play" again: only the job's progress line goes)
                self.say("")
            if same and (grid_kept or prev.get("dims") == info.get("dims") and prev.get("flip") == info.get("flip")):
                self.editor.history.merge(info["spec"]); self.editor.refresh_buttons()
            else:  # older steps belong to another movie, another grid, or name objects whose numbers have changed
                self.editor.reset_history()
            self.schedule(0)
            self.project.after_apply(fresh=not same)
            if self.spec is None:  # (a project whose settings could not be used: the window is empty again)
                return
            self.data.refresh(self.info); self.apply_help()  # names the user gave the files, from the settings
            self.inspector.sync()  # 3.7: in the Data step, the settings of the data

        # ---------- controls ----------
        def _struct_details(self, c, sc):
            """The settings of one structure, in the inspector (3.7: sections Appearance, Surface, Style, In the look)."""
            w = QtW.QWidget(); v = QtW.QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 6); k = c["key"]; groups, forms = {}, {}

            def section(title, key):
                g, gl = self._group(title, v, key, True); groups[key] = g; f = QtW.QFormLayout(); f.setContentsMargins(0, 0, 0, 0)
                f.setRowWrapPolicy(QtW.QFormLayout.WrapLongRows); gl.addLayout(f)  # about 360 px wide
                forms[key] = f; return f

            def slider(lo, hi, val0, fmt, fn):
                row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
                s = QtW.QSlider(QtC.Qt.Horizontal); s.setRange(lo, hi); s.setValue(int(round(val0))); val = QtW.QLabel(fmt(s.value())); val.setFixedWidth(44)
                s.valueChanged.connect(lambda x: (val.setText(fmt(x)), fn(x))); h.addWidget(s, 1); h.addWidget(val)
                return row
            f = section("Appearance", "struct_appearance")
            f.addRow("Opacity", slider(0, 100, 100 * float(sc.get("opacity", 1.0)), lambda x: f"{x} %",
                                       lambda x, k=k: self._class_set(k, "opacity", x / 100)))
            if c["kind"] == "score":
                f.addRow("Threshold", slider(1, 19, (sc.get("threshold") or c["threshold"] or 0.5) * 20, lambda x: f"{x / 20:.2f}",
                                             lambda x, k=k: self._thr_changed(k, x / 20)))
            if c["kind"] == "model":  # PLAN-3.7 14: how it is drawn and where it is, instead of the surface settings
                from .gui_models import model_rows
                model_rows(self, section("Model", "struct_model"), k)
            else:
                f = section("Surface", "struct_surface")
                from .volumes import FLAT, SURFACES
                so = QtW.QComboBox(); so.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
                for t, _ in SURFACES:
                    so.addItem(t)
                so.setCurrentIndex(next((i for i, (_, d) in enumerate(SURFACES) if d == int(sc.get("soften", 0) or 0)), 0))
                so.setToolTip("Smoother surface: takes away the bumps and ridges a segmentation leaves, for example on membranes. "
                              "'Much' can lose parts thinner than 2 voxels. 'Flat sheet': a smooth model of a membrane with "
                              "even thickness; gaps are filled. Use the other levels to show the segmentation as it is.")

                def chose(i, k=k):
                    flat_box.setVisible(SURFACES[i][1] == FLAT); self._param_changed(k, "soften", SURFACES[i][1])
                so.activated.connect(chose); self._soften_cb[k] = so
                f.addRow("Smoother surface", so)
                from .gui_fold import Fold
                fine = Fold("Smoothing steps", "struct_smoothing", tip="The number of smoothing steps after the surface is made "
                            "(fine-tuning of the smoother surface)")
                sm = QtW.QSpinBox(); sm.setRange(0, 200); sm.setValue(int(sc.get("smoothing", self.st.ds.smooth) if sc.get("smoothing") is not None else self.st.ds.smooth))
                sm.setToolTip("Surface smoothing steps; 0 shows the raw voxel steps")
                sm.valueChanged.connect(lambda val, k=k: self._param_changed(k, "smoothing", int(val)))
                fine.form.addRow("Steps", sm); f.addRow(fine)
                from .gui_flat import flat_rows
                flat_box = flat_rows(self, k, sc, f); flat_box.setVisible(int(sc.get("soften", 0) or 0) == FLAT)
                if not hasattr(self, "_flat_box"):
                    self._flat_box = {}
                self._flat_box[k] = flat_box
                if getattr(self, "_flat_busy", {}).get(k):  # rebuilt while its flat sheet is being made (3.7 3.1.5)
                    flat_box.show_progress(self._flat_busy[k])
                sp = QtW.QSpinBox(); sp.setRange(0, 10_000_000); sp.setSingleStep(10); sp.setSuffix(" voxels"); sp.setSpecialValueText("keep all")
                sp.setValue(int(sc.get("min_object_voxels", 0) or 0))
                sp.setToolTip("Leave out separate bits smaller than this. Helps with noisy segmentations.")
                sp.valueChanged.connect(lambda val, k=k: self._param_changed(k, "min_object_voxels", int(val)))
                f.addRow("Remove specks smaller than", sp)
                de = QtW.QComboBox(); de.addItem("full", 1); de.addItem("half (faster)", 2)
                de.setCurrentIndex(1 if sc.get("detail") == 2 else 0)
                kk = self.st.ds.id_of(k); m = self.st.ds.meshes.get(kk) if kk is not None else None
                tri = f" It has {m.n_cells / 1e6:.1f} million triangles now." if m is not None else ""
                de.setToolTip("Surface detail: 'half' makes the surface on every second voxel, with about 4 times fewer "
                              "triangles, so large structures draw much faster; small details get rounder." + tri)
                de.activated.connect(lambda i, k=k, de=de: self._param_changed(k, "detail", 2 if de.itemData(i) == 2 else None))
                f.addRow("Detail", de)
            style_rows(self, section("Style", "struct_style"), k)
            from .gui_look import membrane_row
            inlook = section("In the look", "struct_look")
            membrane_row(self, inlook, k, self.spec["classes"].get(k, {}).get("name", c.get("name", "")), label="")
            from .gui_paint import family_row
            family_row(self, inlook, k)  # PLAN-looks 8: colour family (Painted)
            self.levels.structure_rows(k, groups, forms)
            return w

        def flat_progress(self, key, text):
            """A flat sheet's progress in its structure's settings (3.7 3.1.5); None: finished."""
            fb = getattr(self, "_flat_box", {}).get(key)
            if fb is not None:
                try:
                    fb.show_progress(text)
                except RuntimeError:  # rebuilt meanwhile
                    pass
            self._flat_busy = dict(getattr(self, "_flat_busy", {}))
            if text:
                self._flat_busy[key] = text
            else:
                self._flat_busy.pop(key, None)

        def cancel_flat(self, key=None):
            """Cancel: the helper is ended at once; Surface goes back to what it was (3.7 3.1.5). With a key: that
            structure's sheet only; the others in the same job are still made."""
            self.flat_stop.stop(key, "user")

        def _param_changed(self, key, name, v):
            self.spec["classes"][key][name] = v; self._param_pending[key] = True; self.param_timer.start(); self.schedule()

        def _wanted_params(self, c, spec):
            from .prepare import surface_params  # (PLAN-3.7 17.1: shared with tomoreveal render)
            return surface_params(spec, self.st.ds, c["key"])

        def apply_params(self):
            """Rebuild the surfaces whose speck size or smoothing changed (after the controls settle). New surfaces are
            made in a worker thread, so the window keeps answering; they are swapped in when they are ready."""
            if self.busy or self.gen is not None or (self._surf_worker is not None and self._surf_worker.isRunning()):
                running = getattr(self, "_surf_todo", None) or []
                newer = {key for key, want, _ in running if want.get("flat") and self.spec  # 3.7 3.2.3: a newer request
                         for c in (self.info or {}).get("structures", [])  # replaces an older flat sheet still being made
                         if c["key"] == key and self._wanted_params(c, self.spec) != want}
                for key in newer:  # only those sheets stop; the others in the job are still made
                    self.flat_stop.stop(key, "newer")
                self.param_timer.start(); return
            if not self.spec or not self.info:
                return
            todo = [t for t in surfaces_wanted(self, self.spec) if self._surf_failed.get(t[0], (None,))[0] != t[2]]
            if not todo:
                return self._params_ready()
            self._param_pending = {}; start_surfaces(self, todo)

        def _params_ready(self):
            if self.busy or self.gen is not None:
                self.param_timer.start(); return
            if self.spec is not None:
                self.swap_surfaces(self.spec)

        def swap_surfaces(self, spec):
            """Swap in the surfaces of these settings (made already: quick) and bring the controls in line."""
            self._param_pending = {}
            if self._sync_params(ready_only=True, spec=spec):
                self.sync_surface_controls()
            if hasattr(self, "look35"):
                self.look35.sync()
            self.schedule(0)

        def sync_surface_controls(self):
            """The "Smoother surface" choice of each structure, after it was changed elsewhere (Look step, undo)."""
            from .volumes import SURFACES
            for key, so in list(self._soften_cb.items()):
                try:
                    v = int((self.spec["classes"].get(key) or {}).get("soften", 0) or 0)
                    so.blockSignals(True); so.setCurrentIndex(next((i for i, (_, d) in enumerate(SURFACES) if d == v), 0))
                    fb = getattr(self, "_flat_box", {}).get(key)
                    if fb is not None:
                        from .volumes import FLAT
                        fb.setVisible(v == FLAT)
                        if v == FLAT:
                            fb.refresh()
                    so.blockSignals(False)
                except RuntimeError:  # rebuilt meanwhile
                    self._soften_cb.pop(key, None)

        def _sync_params(self, ready_only=False, spec=None):
            """Bring the surfaces in line with the settings (after a change, undo, or opening a project). ready_only:
            only those whose new surface is made already; the others are made in a worker thread (apply_params)."""
            if not self.spec or not self.info:
                return False
            changed = False; later = False; ds = self.st.ds; gone = set((spec or self.spec).get("removed") or [])
            for c in self.info.get("structures", []):
                if c["key"] in gone:  # 5.3: removed structures get no surface
                    continue
                k = c["id"]; want = self._wanted_params(c, spec or self.spec)
                if not any(ds.param(k, n) != v for n, v in want.items()):
                    self._surf_failed.pop(c["key"], None)
                else:
                    if ready_only and ds.needs_surface(k, want):  # made in the worker thread first (apply_params)
                        later |= self._surf_failed.get(c["key"], (None,))[0] != ds._cache_key(k, params=want); continue
                    try:
                        r = self.st.set_structure_params(c["key"], **want)
                    except UserError as exc:
                        self.say(str(exc), "err"); continue
                    c.update(mesh=r["mesh"]); changed = True
            if later:
                QtC.QTimer.singleShot(0, self, self.apply_params)  # (the timer keeps its pause)
            return changed

        # ---- the Structures list (3.6: built again only when the list of structures changes) ----
        def _grid_sig(self):
            structs = self.info.get("structures", []) if self.info else []
            sp = self.spec or {}  # 5.1 / 5.3: a new order or removed structures build the list again
            return (id(self.info), tuple(sp.get("order") or ()), tuple(sp.get("removed") or ())) + tuple((c["key"], c["source"], bool(c["mesh"]), c["background"], c["hidden"], c["named"], c["kind"])
                         for c in structs)

        def _class_snap(self, k):
            import json
            return json.dumps(self.spec["classes"].get(k, {}), sort_keys=True, default=str)

        def _watch(self, k, root):
            """After any control of structure k's row changes the settings, remember them: those controls already show
            the new values, so the next build_controls leaves them alone."""
            def mark(*_):
                if self.spec is not None and k in self.spec["classes"]:
                    self._grid_snap[k] = self._class_snap(k)
            ws = [root] + root.findChildren(QtW.QWidget) if isinstance(root, QtW.QWidget) else list(root)
            for w in ws:
                for sig in ("toggled", "valueChanged", "activated", "textChanged", "clicked"):
                    if hasattr(w, sig) and not (sig == "clicked" and isinstance(w, QtW.QAbstractButton) and w.isCheckable()):
                        try:
                            getattr(w, sig).connect(mark)
                        except (TypeError, RuntimeError, AttributeError):
                            pass

        def _struct_rows(self):
            sig = self._grid_sig()
            if sig != getattr(self, "_grid_built", None) or not getattr(self, "_grid_rows", None) and sig:
                self._grid_built = sig; self._build_struct_grid(); return
            for c in self.info.get("structures", []):
                k = c["key"]; row = self._grid_rows.get(k)
                if row is None or self._grid_snap.get(k) == self._class_snap(k):
                    continue
                self._sync_struct_row(c, row)

        def _sync_struct_row(self, c, row):
            """Settings of one structure changed outside its row (undo, a preset, the Look step): set the row's controls
            in place and remake only its settings panel (one panel, not the whole list)."""
            k = c["key"]; sc = self.spec["classes"][k]
            self._paint(row["colb"], sc["color"]); row["name"].setText(sc["name"])
            if row.get("lab") is not None:
                row["lab"].setText(f"{row['why']}, so not drawn at first" if not sc["show"] else row["why"])
            old = row["det"]; det = self._struct_details(c, sc); det.hide()
            self.struct_settings.insertWidget(self.struct_settings.indexOf(old), det); det.setVisible(k == self.selected_structure); old.hide(); old.setParent(None); old.deleteLater(); row["det"] = det
            self._watch(k, det); self._grid_snap[k] = self._class_snap(k)
            if k == self.selected_structure:
                self.select_structure(k)  # its name or colour in the inspector's heading

        def _movie_page(self, lay):
            """3.7 phase 3.3, the Movie step: Add a part (a gallery of tiles), then the outline of the parts with
            "Return to the overview at the end" and the eyes of the selected part. Reset is in the ⋮ menu."""
            from .gui_gallery import PartGallery
            from .gui_visibility import PartEyes
            self.movie_group = QtW.QWidget(); ml = QtW.QVBoxLayout(self.movie_group); ml.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(self.movie_group)
            self.gallery = PartGallery(self)  # (Add a part: a drop-down menu, the user's wish)
            row = QtW.QHBoxLayout(); row.addWidget(self.gallery, 1)
            self.movie_more = QtW.QToolButton(); self.movie_more.setAutoRaise(True); self.movie_more.setAccessibleName("More")
            from .gui_icons import set_icon
            set_icon(self.movie_more, "more_vert", 20)
            self.movie_more.setPopupMode(QtW.QToolButton.InstantPopup); self.movie_more.setStyleSheet("QToolButton::menu-indicator { image: none; }"); self.movie_more.setToolTip("More: ready-made movies for your data, or start again from the default parts")
            m = QtW.QMenu(self.movie_more); self.movie_more.setMenu(m); m.setToolTipsVisible(True)
            from .ready_made import KINDS as READY
            rm = m.addMenu("Ready-made movies"); rm.setToolTipsVisible(True); self.ready_acts, self.ready_menu = {}, rm
            for kind, name, tip in READY:
                a = rm.addAction(name, lambda kind=kind: self.editor.ready_made(kind)); self.ready_acts[kind] = a
                a.setToolTip(tip + ". It replaces the parts you have; Undo brings them back.")
            self.reset_parts_act = m.addAction("Reset to the default movie", lambda: self.editor.reset_default())
            self.reset_parts_act.setToolTip("Slide up, slide back revealing the segmentation, overview. Undo brings your parts back.")
            row.addWidget(self.movie_more); ml.addLayout(row)
            self.pick_btn = self.gallery.entries["pick"]; self.pick_btn.toggled.connect(self.set_pick)
            ml.addSpacing(6); hr = QtW.QHBoxLayout(); hr.addWidget(QtW.QLabel("<b>Parts of the movie</b>")); hr.addStretch(1)
            self.length_sb = QtW.QDoubleSpinBox(); self.length_sb.setRange(1.0, 3600.0); self.length_sb.setDecimals(1)
            self.length_sb.setSuffix(" s"); self.length_sb.setSingleStep(1.0)
            self.length_sb.setToolTip("The length of the whole movie. Type another one and the parts get longer or shorter "
                                      "together; the camera's flights between parts, cards, video clips, split parts and "
                                      "locked parts keep theirs.")
            lab = QtW.QLabel("Movie length"); lab.setToolTip(self.length_sb.toolTip()); hr.addWidget(lab); hr.addWidget(self.length_sb)
            gw.when_set(self.length_sb, self._length_typed); ml.addLayout(hr)
            self.parts_panel = PartsPanel(self); ml.addWidget(self.parts_panel)
            self.rto_cb = QtW.QCheckBox("Return to the overview at the end"); self.rto_cb.toggled.connect(lambda v: self._spec_set("return_to_overview", v))
            ml.addWidget(self.rto_cb)
            self.part_eyes = PartEyes(self); ml.addWidget(self.part_eyes)  # 3.7 (Q3): hide structures in the selected part
            self.movie_tools = QtW.QVBoxLayout(); self.movie_tools.setContentsMargins(0, 6, 0, 0); ml.addLayout(self.movie_tools)  # (cuts, models)
            self.sweep_hint = self._note("A slide-up shows only the moving slice, and the tomogram is hidden in it, so it shows nothing. Click the part and set Tomogram to show it.", ml)
            self.sweep_hint.setVisible(False)
            self.movie_group.setToolTip("Add, remove, split and reorder parts on the timeline under the preview, or with its right-click menu.")

        def _struct_head(self):
            """3.7: the top of a structure's page in the inspector: its name, colour and Add close-up."""
            w = QtW.QWidget(); f = QtW.QFormLayout(w); f.setContentsMargins(0, 0, 0, 4)
            row = QtW.QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
            from .gui_richtext import RichText
            self.sname_le = RichText(single=True)
            self.sname_le.setToolTip("The name shown in the legend. Select words and use B, I, x² or x₂ to style them, "
                                     "for example a species name in italic (the legend and the colour key follow)")
            self.sname_le.textChanged.connect(self._sname_changed)
            self.sname_le.finished.connect(lambda: self.selected_structure is not None and self.spec is not None and
                                           self._runs_set(self.spec["classes"].get(self.selected_structure), "name_runs",
                                                          self.sname_le.runs()))
            self.scol_btn = QtW.QPushButton(); self.scol_btn.setFixedSize(32, 26); self.scol_btn.setToolTip("Choose the colour of this structure"); self.scol_btn.setAccessibleName("Colour of the structure")
            self.scol_btn.clicked.connect(lambda: self.selected_structure is not None and self.pick_color(self.selected_structure))
            row.addWidget(self.sname_le, 1); row.addWidget(self.scol_btn); f.addRow("Name", row)
            self.sclose_btn = QtW.QPushButton("Add close-up")
            self.sclose_btn.setToolTip("Add a close-up of this structure to the movie (after the selected part)")
            self.sclose_btn.clicked.connect(lambda: self._struct_closeup()); f.addRow(self.sclose_btn)
            self.sfill_btn = QtW.QPushButton("Fill inside")  # 2026-12-23
            self.sfill_btn.setToolTip("Fill the space inside this structure with a soft see-through colour, for illustration. "
                                      "An open shape is closed where the segmentation ends.")
            from . import gui_fills as _gf
            self.sfill_btn.clicked.connect(lambda: _gf.add_one(self, self.selected_structure)); f.addRow(self.sfill_btn)
            return w

        def font_note(self):
            """13.2: a font this project uses but this computer lacks: said once per font (TomoReveal's own font is used)."""
            from . import fonts
            # (fonts.missing() is for the whole program: only the fonts this project uses are named here)
            used = json.dumps(self.spec, default=str) if self.spec is not None else ""
            new = [f for f in fonts.missing() if f not in getattr(self, "_fonts_said", set()) and json.dumps(f) in used]
            if new:
                self._fonts_said = getattr(self, "_fonts_said", set()) | set(new)
                self.say(f"The font {', '.join(new)} is not on this computer: TomoReveal's own font is used instead.", "warn")

        def _runs_set(self, holder, key, runs):
            """PLAN-3.7 13.2: a text's styled words (None: plain text), then the picture again (one undo step)."""
            if holder is None:
                return
            if runs:
                holder[key] = runs
            elif key in holder:
                holder.pop(key)
            else:
                return
            self.schedule()

        def _sname_changed(self, t):
            k = self.selected_structure
            if k is None or self.spec is None or k not in self.spec["classes"]:
                return
            self._class_set(k, "name", t)
            row = self._grid_rows.get(k)
            if row is not None:
                row["name"].setText(t)
            self._grid_snap[k] = self._class_snap(k)
            self.inspector.title("structure", f"Structure: {t}", "", self.spec["classes"][k].get("color"))

        def _struct_closeup(self, k=None):
            k = self.selected_structure if k is None else k
            if k is not None and str(k).startswith("model:"):  # a model: the zoom-in made for models
                self.editor.zoom_to_model(k[6:].split("#")[0], self.selected_part or self.editor.anchor()); return
            if k is not None and self.spec is not None and k in self.spec["classes"]:
                self.add_focus({"class": k}, self.spec["classes"][k]["name"], self.selected_part)

        def _struct_menu(self, k, pos):  # 5.1 / 5.3: Move, Sort, Remove (gui_structures.menu_for)
            from . import gui_structures
            gui_structures.show_menu(self, k, pos)

        def listed_structures(self, mesh_only=False):
            """The structures in the window's lists, in their order, without the removed ones (PLAN-3.7 5.1 / 5.3)."""
            from . import gui_structures
            return gui_structures.listed(self, mesh_only)

        def _build_struct_grid(self):
            from . import gui_structures
            sp = self.spec; self._grid_rows = {}; self._grid_snap = {}
            clear_layout(self.struct_list); clear_layout(self.struct_settings)  # 3.7: their settings are in the inspector
            structs = self.listed_structures()  # 5.1: in their order; 5.3: without the removed ones
            self.struct_note.setVisible(not structs); self.gallery.sync(); self.allop_row.setVisible(bool(structs))
            several = len({c["source"] for c in structs}) > 1 and not sp.get("order"); src = None  # (an order of their own: no groups)
            from .gui_data import FileRow
            for c in structs:
                k = c["key"]; sc = sp["classes"][k]
                if several and c["source"] != src:
                    src = c["source"]; head = QtW.QLabel(f"<b>{c['source_title']}</b>"); self.struct_list.addWidget(head)
                rw = FileRow(k); rw.setToolTip("Click to see the settings of this structure on the right of the picture")
                h = QtW.QHBoxLayout(rw); h.setContentsMargins(2, 3, 4, 3); h.setSpacing(6)
                cb = EyeButton(); cb.setChecked(bool(sc["show"])); cb.toggled.connect(lambda val, c=c: eye_toggled(self, c, val))
                colb = QtW.QPushButton(); colb.setFixedSize(28, 24); self._paint(colb, sc["color"])
                cb.setAccessibleName(f"Show {sc['name']}"); colb.setAccessibleName(f"Colour of {sc['name']}")
                colb.clicked.connect(lambda _=False, k=k: self.pick_color(k))
                why = ("background" if c["background"] else "hidden in Dragonfly" if c["hidden"] else
                       "no name in the session" if not c["named"] else "")
                txt = QtW.QWidget(); tv = QtW.QVBoxLayout(txt); tv.setContentsMargins(0, 0, 0, 0); tv.setSpacing(0)
                name = QtW.QLabel(sc["name"]); name.setMinimumWidth(40); tv.addWidget(name)
                count = QtW.QLabel(f"{c['voxels']:,}"); count.setStyleSheet(DIM); count.setAlignment(QtC.Qt.AlignRight | QtC.Qt.AlignVCenter)
                count.setToolTip("Voxels in this structure")
                cb.setToolTip("Show or hide this structure in the preview and the movie")
                colb.setToolTip("Choose the colour of this structure")
                lab = None
                if why:  # listed in grey, switched off at first; click its eye to show it anyway
                    name.setStyleSheet(DIM); rw.setToolTip(f"{why}; click the eye to show it anyway")
                    if why != "no name in the session":
                        lab = QtW.QLabel(f"{why}, so not drawn at first" if not sc["show"] else why); lab.setStyleSheet(DIM); tv.addWidget(lab)
                for x in (cb, colb):
                    h.addWidget(x)
                h.addWidget(txt, 1); h.addWidget(count)
                rw.clicked.connect(lambda k=k: gui_structures.row_clicked(self, k)); rw.renamed.connect(lambda k=k: gui_structures.row_renamed(self, k))  # (Ctrl / Shift: several, 5.3)
                rw.setContextMenuPolicy(QtC.Qt.CustomContextMenu)
                rw.customContextMenuRequested.connect(lambda pos, k=k: self._struct_menu(k, pos))
                self.struct_list.addWidget(rw)
                det = self._struct_details(c, sc); det.hide(); self.struct_settings.addWidget(det); det.setVisible(k == self.selected_structure)
                row = dict(w=rw, cb=cb, colb=colb, name=name, det=det, why=why, lab=lab, mesh=bool(c["mesh"])); self._grid_rows[k] = row
                self._watch(k, [cb, colb]); self._watch(k, det); self._grid_snap[k] = self._class_snap(k)
            box = gui_structures.removed_box(self)  # 5.3: "Removed (n)" with Bring back
            if box is not None:
                self.struct_list.addWidget(box)
            self.sel_structs &= set(self._grid_rows)
            refresh_eyes(self); self.select_structure(self.selected_structure, keep=True)

        def select_structure(self, k, sync=True, keep=False):
            """Show the settings of structure k in the inspector (None: no structure). The part selected on the timeline
            stays selected (the eyes may act on it); the inspector shows what was chosen last. keep: leave the other
            selected rows selected (5.3: Ctrl- and Shift-click), else k alone is selected."""
            rows = getattr(self, "_grid_rows", {}) or {}
            k = k if k in rows else None
            if k is not None and k != self.selected_structure == self.sname_le.property("key"):
                self.sname_le._done()  # (its styled words are stored before the field shows another name)
            self.selected_structure = k
            if not keep:
                self.sel_structs = {k} if k is not None else set()
            if k is not None:
                self._insp_last = "structure"
                sc = self.spec["classes"].get(k, {})
                self.inspector.title("structure", f"Structure: {sc.get('name', '')}", "", sc.get("color"))
                if self.sname_le.text() != sc.get("name", "") and not self.sname_le.hasFocus() or self.sname_le.property("key") != k:
                    self.sname_le.blockSignals(True); self.sname_le.set_content(sc.get("name", ""), sc.get("name_runs")); self.sname_le.blockSignals(False)
                self.sname_le.setProperty("key", k); self._paint(self.scol_btn, sc.get("color", "#888888"))
                self.sclose_btn.setEnabled(rows[k]["mesh"]); model = str(k).startswith("model:")
                self.sclose_btn.setText("Zoom into it" if model else "Add close-up"); self.sfill_btn.setVisible(not model)
                self.sclose_btn.setToolTip("Add a zoom-in: the camera flies in, and what lies under the model fades into it" if model else
                                           "Add a close-up of this structure to the movie (after the selected part)")
            for key, row in rows.items():
                row["w"].mark(key == k or key in self.sel_structs); row["det"].setVisible(key == k)
            if hasattr(self, "cuts_panel"):
                self.cuts_panel.sync()  # (a cut's row is no longer the selected one)
            if sync:
                self.inspector.sync()

        def build_controls(self):
            sp = self.spec
            self._sync_params(ready_only=True)
            from .gui_structures import sync_removed
            sync_removed(self)  # 5.3: surfaces in step with the removed structures (also after undo)
            from .gui_models import sync as sync_models, sync_parts_checks
            self.models_box.refresh(); sync_parts_checks(self)
            self._struct_rows(); refresh_eyes(self)
            from .cuts import find as _find_cut  # PLAN-3.7 10.1 (also after undo: a cut may be gone or back)
            if self.selected_cut not in (None, "clip") and _find_cut(self.spec, self.selected_cut) is None:
                self.selected_cut = None
            self.cuts_panel.sync(); self.cut_settings.fill(self.selected_cut)
            from .fills import find as _find_fill  # PLAN-looks 10.6 (also after undo)
            if self.selected_fill is not None and _find_fill(self.spec, self.selected_fill) is None:
                self.selected_fill = None
            self.fills_panel.sync(); self.fill_settings.fill(self.selected_fill)
            v = sp["view"]
            self._setv(self.tilt_s, v["tilt"]); self._setv(self.az_s, v["az"]); self._setv(self.zoom_s, v["zoom"] * 100)
            self._sync_clip()
            has_t, has_s = self.info.get("has_tomogram"), self.info.get("has_segmentation")
            pass  # (3.5: the help text is the group's tooltip)
            self.parts_panel.sync(); self.gallery.sync()
            tst = sp["style"].get("tomogram") or {}
            self._setv(self.tshow_cb, tst.get("show", True)); self._setv(self.topac_s, 100 * float(tst.get("opacity", 1.0)))
            self.tslice_group.setEnabled(bool(has_t)); self.tslice_group.setToolTip("" if has_t else "needs a tomogram")
            self._sweep_hint()
            self._setv(self.rto_cb, sp.get("return_to_overview", True))
            st = sp["style"]
            from .parts import thickness_of  # 10.6
            n = thickness_of(self.spec); self.thick_cb.blockSignals(True)
            self.thick_cb.setCurrentIndex(max(0, self.thick_cb.findData(n))); self.thick_cb.blockSignals(False)
            vox = getattr(self.st.ds, "vox", None) if self.st.ds is not None else None
            self.thick_lbl.setText(f"{n} slices = {n * vox / 10:.1f} nm here" if n > 1 and vox else "")
            self._setv(self.invert_cb, st.get("invert", False)); self._setv(self.allop_s, 100 * float(st.get("structures_opacity", 1.0)))
            self.overlay_controls.sync(); self.toolbar.sync(); self.voxel_row.sync(); self.look_controls.sync(); self.export.sync()
            if self.steps.currentIndex() == self.STEP_MAKE:
                self.preflight.refresh()
            self.sync_guide()
            self.ann_panel.rebuild(); self.clicks.check()  # (a part or arrow of the click mode may be gone)
            self.aa_movie.setCurrentIndex(max(0, self.aa_movie.findData(aa_mode(look_settings(sp)["aa"]["movie"]))))
            self.fps_cb.setCurrentIndex(max(0, self.fps_cb.findData(int(sp.get("output", {}).get("fps", 30)))))
            self.blur_cb.blockSignals(True); self.blur_cb.setChecked(bool(sp.get("output", {}).get("motion_blur", False))); self.blur_cb.blockSignals(False)
            self.apply_help()
            from .look import BG_COLOURS, style35
            kind = style35(self.spec)["background"]
            if kind not in BG_COLOURS:
                kind = next((k for k, c in BG_COLOURS.items() if c == st.get("bg", "#000000").lower() and k not in ("gradient", "tomogram")), "black")
            self.bg_row.show_kind(kind); self.look35.sync(); self.presets.sync()
            self._setv(self.contrast_s, st.get("contrast", [1, 99])[0] * 2)
            self.title_le.blockSignals(True); self.title_le.set_content(st.get("title", ""), st.get("title_runs")); self.title_le.blockSignals(False)
            self.levels.apply()
            # PLAN-3.7 14: models placed as the settings say (also after undo). Last: the placing runs in a worker thread,
            # and nothing above may run beside it (2026-12-16: the panels filled while it ran, and the window crashed in VTK).
            sync_models(self)

        def _paint(self, b, hexc):
            b.setStyleSheet(gw.swatch_css(hexc))

        def pick_color(self, k, b=None):
            c = QtW.QColorDialog.getColor(QtG.QColor(self.spec["classes"][k]["color"]), self, "Colour")
            if c.isValid():
                self.set_struct_colour(k, c.name())

        def set_struct_colour(self, k, hexc):
            """A structure's colour, from its row or its page in the inspector (one undo step)."""
            self.spec["classes"][k]["color"] = hexc
            row = getattr(self, "_grid_rows", {}).get(k)
            if row is not None:
                self._paint(row["colb"], hexc); self._grid_snap[k] = self._class_snap(k)
            if k == self.selected_structure:
                self.select_structure(k, sync=False)
            self.schedule()

        def _show_set(self, c, v):
            self._class_set(c["key"], "show", v)
            if v and not c["mesh"]:  # e.g. a background structure: its surface is built only when asked for
                self.run_job(lambda log: self.st.build_structure(c["key"], log=log, make_renderer=False),
                             f"Building the surface of {self.spec['classes'][c['key']]['name']} ...",
                             back=lambda: self.spec["classes"][c["key"]].__setitem__("show", False))

        def _class_set(self, k, key, v):
            self.spec["classes"][k][key] = v; self.schedule()

        def _tomo_row(self, sh, index=None):
            """A part's tomogram: 'as in the Look step (…) / shown / faded / hidden' with the faded opacity; then how the
            change at its start goes (over the first … s, or over the whole part) and one plain line saying what really
            happens, greyed out when it can't act (3.13, the user's wish: the fade looked active when it was not)."""
            from .parts import default_opacity, tomo_change, tomo_level_words
            t = shot_tomogram(sh); pid = sh.get("id")
            has_t = bool(self.info and self.info.get("has_tomogram"))
            from .gui_widgets import FlowLayout
            w = QtW.QWidget(); col = QtW.QVBoxLayout(w); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(4)
            top = QtW.QWidget(); row = FlowLayout(top)  # (3.7: goes on in a second line in the narrow inspector)
            row.addWidget(QtW.QLabel("Tomogram"))
            cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(20)  # (2026-12-15: it was squeezed to one letter)
            look = tomo_level_words(default_opacity(self.spec or {}, has_t))
            for text, mode in ((f"as in the Look step ({look})", "default"), ("shown", "shown"), ("faded", "faded"), ("hidden", "hidden")):
                cb.addItem(text, mode)
            cb.setCurrentIndex(max(0, cb.findData(t["mode"])))
            cb.setToolTip("How this part shows the tomogram slice. 'As in the Look step' follows the Look step's Tomogram "
                          "settings, which hold for the whole movie.")
            op = QtW.QSpinBox(); op.setRange(0, 100); op.setSuffix(" %"); op.setValue(int(round(100 * t["opacity"])))
            op.setToolTip("Opacity of the faded tomogram"); op.setHidden(True) if t["mode"] != "faded" else None
            row.addWidget(cb); row.addWidget(op)
            low = QtW.QWidget(); row2 = FlowLayout(low)
            row2.addWidget(QtW.QLabel("It changes"))  # 2026-12-13: said as a sentence ("over the first" was unclear)
            how = QtW.QComboBox(); how.addItem("quickly, at the start, in", "start")
            how.addItem("slowly, across the whole part", "whole")
            how.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); how.setMinimumContentsLength(24)
            how.setCurrentIndex(1 if t.get("whole") else 0)
            how.setToolTip("How the tomogram goes from what the part before showed to what this part shows. Quickly: "
                           "in the first seconds of this part (you choose how many). Slowly: the change takes the whole "
                           "part, for example a slide that reveals the segmentation while the tomogram fades away.")
            fade = QtW.QDoubleSpinBox(); fade.setRange(0, 10); fade.setSingleStep(0.25); fade.setSuffix(" s")
            fade.setValue(float(t["fade"]))
            fade.setToolTip("How many seconds the change takes at the start of this part (0: at once)")
            row2.addWidget(how); row2.addWidget(fade)
            if t.get("whole"):  # (never shown before it sits in the row:
                fade.hide()  # it opened for a moment as a window of its own and took the focus away)
            line = QtW.QLabel(); line.setWordWrap(True); line.setStyleSheet(DIM)
            line.setToolTip("What happens to the tomogram at the start of this part, worked out from the movie")
            col.addWidget(top); col.addWidget(low); col.addWidget(line)

            def sync_line():
                q = self.parts_panel.part(pid) if pid else sh
                text, acts = tomo_change(self.spec or {}, self.timeline.canvas.plan, pid, has_t) if q is not None else ("", True)
                line.setText(text); line.setVisible(bool(text)); low.setEnabled(acts); low.setVisible(bool(acts))  # (26 Dec 2026: greyed-out rows took room)

            def put(**kw):
                sh["tomogram"] = dict(shot_tomogram(sh), **kw); sh.pop("slice", None); self.schedule(); sync_line()

            def mode_changed(j):
                put(mode=cb.itemData(j)); op.setVisible(cb.itemData(j) == "faded"); self._sweep_hint()
            cb.activated.connect(mode_changed)
            op.valueChanged.connect(lambda v: put(opacity=v / 100))
            fade.valueChanged.connect(lambda v: put(fade=float(v)))

            def how_changed(j):
                whole = how.itemData(j) == "whole"; fade.setVisible(not whole); put(whole=whole)
            how.activated.connect(how_changed)
            sync_line(); w.sync_line = sync_line
            w.setEnabled(has_t); w.setToolTip("" if has_t else "needs a tomogram")
            return w

        def _sweep_hint(self):
            if self.spec:
                st = self.spec["style"].get("tomogram", {})

                def hidden(p):
                    t = shot_tomogram(p)
                    return t["mode"] == "hidden" or (t["mode"] == "faded" and t["opacity"] == 0) or \
                        (t["mode"] == "default" and (not st.get("show", True) or float(st.get("opacity", 1)) == 0))
                bare = [p for p in self.spec["shots"] if p.get("on", True) and p["type"] == "slide" and p.get("structures") == "none" and hidden(p)]
                self.sweep_hint.setVisible(bool(bare and self.info.get("has_tomogram")))

        def _tomo_style(self, key, v):
            if self.spec:
                self.spec["style"].setdefault("tomogram", dict(show=True, opacity=1.0))[key] = v
                self._sweep_hint(); self.schedule()

        def _style_set(self, key, v):
            if self.spec:
                self.spec["style"][key] = v; self.schedule()

        def _spec_set(self, key, v):
            if self.spec:
                self.spec[key] = v; self.schedule()

        def add_focus(self, target, name, after=None):
            self.editor.insert(focus_shot(target, name), after)

        # ---------- clip box ----------
        def _sync_clip(self):
            dims = dict(zip("xyz", self.info["dims"])); c = self.spec.get("clip") or {}
            for a in "xyz":
                lo, hi = c.get(a) or (0, dims[a] - 1)
                self.clip_s[a].set_range(0, dims[a] - 1, lo, hi); self.clip_s[a]._val.setText(f"{self.clip_s[a].lo} - {self.clip_s[a].hi}")
            self._setv(self.clipfit_cb, c.get("fit", True)); self._sync_zr()

        def _nm_per_voxel(self):
            from .overlays import voxel_size
            v = voxel_size(self.spec, self.st.ds) if self.spec is not None and self.st.ds is not None else None
            return v / 10.0 if v else None

        def _clip_typed(self, ax, lo, hi):
            """From and to typed beside a clip bar (3.6): clamped to the volume, then as if the bar was dragged."""
            bar = self.clip_s[ax]; lo = max(bar.mn, min(bar.mx, int(lo))); hi = max(bar.mn, min(bar.mx, int(hi)))
            if hi <= lo:
                hi = min(bar.mx, lo + 1); lo = hi - 1
            bar.set_range(bar.mn, bar.mx, lo, hi); self._clip_changed(ax, lo, hi)

        def _clip_changed(self, ax, lo, hi):
            if not self.spec:
                return
            self.clip_s[ax]._val.setText(f"{lo} - {hi}")
            dims = dict(zip("xyz", self.info["dims"]))
            c = dict(self.spec.get("clip") or {a: [0, dims[a] - 1] for a in "xyz"}); c[ax] = [int(lo), int(hi)]
            c["fit"] = self.clipfit_cb.isChecked()
            self.spec["clip"] = None if all(c[a] == [0, dims[a] - 1] for a in "xyz") else c
            if self._main_view_hidden() and self.req is None:
                self.req = self._main_req()
            self.schedule(40)

        def _clipfit_changed(self, v):
            if self.spec and self.spec.get("clip"):
                self.spec["clip"]["fit"] = bool(v); self.schedule()

        def reset_clip(self):
            if self.spec:
                self.spec["clip"] = None; self._sync_clip(); self.schedule(0)

        def load_demo(self):
            if self.busy or self.gen is not None:
                return
            try:
                p = make_demo(os.path.join(tempfile.gettempdir(), "tomoreveal_demo"))
            except Exception as exc:
                self.say(f"Could not write the demo data: {exc}", "err"); return
            self.load(paths=[p["tomogram"], p["labels"]])

        def _thr_changed(self, key, v):
            """The threshold slider: the settings change at once, the data when the slider rests (thr_timer). Object numbers
            change with the threshold: close-ups of single objects show the whole structure again."""
            self.spec["classes"][key]["threshold"] = v; self._thr_reset += whole_structure(self.spec, key)
            self.thr_timer.start(); self.schedule()

        def _thr_settled(self):
            if self._sync_thresholds():
                self.thresholds_set()
            elif not self.thr_timer.isActive():  # not put off
                self._thr_reset = 0

        def thresholds_set(self):
            """After the threshold slider: say what changed and show the new numbers."""
            n, self._thr_reset = self._thr_reset, 0
            self.say("Threshold updated." + (f" {n} close-up{'s' if n > 1 else ''} of one object now show{'' if n > 1 else 's'} "
                                             "the whole structure, because the objects changed." if n else ""), "ok")
            self.build_controls(); self.schedule(0)

        def thresholds_wanted(self, spec):
            """(structure key, threshold) of the score structures whose threshold in the settings is not the data's."""
            from .prepare import thresholds_wanted  # (PLAN-3.7 17.1: shared with tomoreveal render)
            return thresholds_wanted(spec, self.st.ds)

        def _sync_thresholds(self):
            """Bring the data in line with the thresholds in the settings, which go back with undo and come back with a
            project or a file. Put off while a job or a movie needs the data as they are. True when something changed."""
            todo = self.thresholds_wanted(self.spec)
            if not todo:
                return False
            if self.busy or self.gen is not None:
                self.thr_timer.start(); return False
            return self.set_thresholds(todo)

        def set_thresholds(self, todo):
            QtW.QApplication.setOverrideCursor(QtC.Qt.WaitCursor)
            try:
                for key, v in todo:
                    r = self.st.set_threshold(key, v)
                    for c in self.info["structures"]:
                        if c["key"] == key:
                            c.update(threshold=r["threshold"], voxels=r["voxels"], mesh=r["mesh"])
            finally:
                QtW.QApplication.restoreOverrideCursor()
            return True

        # ---------- view and preview ----------
        def _main_req(self):
            """The frame that shows the main view best: the start of the first overview, else the end of a reveal."""
            on = [p for p in self.spec["shots"] if p.get("on", True)]
            ov = next((p for p in on if p["type"] == "overview" and not p.get("view")), None)
            if ov:
                return {"at": {"part": ov["id"], "u": 0}}
            rv = next((p for p in on if p["type"] == "slide" and p.get("structures") in ("above", "all")), None)
            if rv:
                return {"at": {"part": rv["id"], "u": 0.999}}
            return {"t": 0.5}

        def _main_view_hidden(self):
            """The main view is not on screen: a close-up, a camera path, a card, or a part with its own view (and a hold
            after one of them). Changing it then shows it (the overview)."""
            p = self.view_source()
            return self.spec is not None and (self.cur_type == "focus" or p is not None and (p["type"] in ("focus", "path", "card") or bool(p.get("view"))))

        def set_view(self, tilt=None, az=None, zoom=None, quick=False, rot=_KEEP_ROT):
            """rot (free rotation): the view's free orientation (None: none); left out, a new tilt or az ends it."""
            if not self.spec:
                return
            v = self.spec["view"]
            keep_free(v, tilt, az, rot)
            if tilt is not None:
                v["tilt"] = float(tilt)
            if az is not None:
                v["az"] = float(az)
            if zoom is not None:
                v["zoom"] = float(zoom)
            self._setv(self.tilt_s, v["tilt"]); self._setv(self.az_s, v["az"]); self._setv(self.zoom_s, v["zoom"] * 100)
            if getattr(self, "angle_row", None) is not None:
                self.angle_row.sync()
            if self._main_view_hidden() and self.req is None:
                self.req = self._main_req()  # the main view is not visible during a close-up: jump to the overview
            if quick:
                self.do_preview(quick=True)
            else:
                self.schedule(rough=True)  # the camera's sliders: a rough picture while they move

        def movie_cache_prefs(self):
            """Preferences ▸ Making movies (PLAN-3.7 16): (reuse unchanged parts, folder or None = TomoReveal's own,
            size limit in GB or None = no limit)."""
            from .pieces import cache_prefs
            return cache_prefs(self.settings.value)

        def preview_prefs(self):
            """Preferences ▸ the picture while you move things (3.7 4.1): (while moving: "same" / "classic" / "full",
            full picture after (ms), frames kept (MB))."""
            s = self.settings

            def num(name, default, lo, hi):
                try:
                    return max(lo, min(hi, int(float(s.value(name, default)))))
                except (TypeError, ValueError):
                    return default
            mode = str(s.value("preview/while_moving", "same"))
            return (mode if mode in ("same", "classic", "full") else "same", num("preview/full_after_ms", 150, 0, 5000),
                    num("preview/frames_mb", 500, 0, 64000))

        def effects_pref(self):
            """Preferences ▸ Picture effects (3.7 4.6): "gpu" (the NVIDIA card, when there is one) or "cpu"."""
            v = str(self.settings.value("preview/effects", "gpu"))
            return v if v in ("gpu", "cpu") else "gpu"

        def card_effects_possible(self):
            """True when the window draws on an NVIDIA card, so the picture effects may use it too (3.7 4.6)."""
            ren = self.st.ren
            if ren is None or self.st.headless:
                return False
            if getattr(ren, "_nvidia", None) is None:
                from .diagnose import renderer_string
                rs = renderer_string(ren.pl.ren_win)
                if not rs:  # (known once the window has drawn)
                    return False
                ren._nvidia = "nvidia" in rs.lower()
            return ren._nvidia

        def sync_effects(self):
            """Before a picture for the screen: the effects on the card or the processor, as Preferences says. The
            card is made ready in the background the first time (CuPy loads, its kernels compile); the processor
            draws them until then."""
            ren = self.st.ren
            if ren is None:
                return
            on = self.effects_pref() == "gpu" and self.card_effects_possible()
            if on:
                from . import gpu_effects
                gpu_effects.warm()
            ren.effects_on = "gpu" if on else "cpu"; ren.effects_failed = self._effects_failed

        def _effects_failed(self, why):
            print("Picture effects on the graphics card failed:", why, file=sys.stderr)
            self.say("The graphics card could not draw the outlines and blur, so the processor draws them now. "
                     "Restart TomoReveal to use the card again.", "err")

        def moving(self):
            """True while a mouse button is held (a drag on the picture, the timeline or a slider)."""
            from .gui_movie import _mouse_held
            return QtW.QApplication.mouseButtons() != QtC.Qt.NoButton or _mouse_held(self)

        def _move_tick(self):
            """The quick picture of the newest request while something moves; the full one follows after a pause."""
            r = self.req; self.do_preview(quick=True, rough=self._move_rough); self._move_rough = False
            if r is not None and self.req is None and self.prev_timer.isActive():
                self.req = r  # the full picture is of the same frame

        def schedule(self, delay=120, rough=False):
            """The full picture after `delay` ms (a newer request restarts the wait). While something moves (3.7 4.1):
            a quick picture at once as well, rough (rough=True: the camera, the playhead) or in the full look (a setting
            of the look being dragged), and the full picture after the Preferences' pause."""
            self.prev_timer.start(delay)
            if self.moving():  # (also a picture asked for at once, such as new soft shadows: not in the middle of a drag)
                self._move_rough = self._move_rough or bool(rough)
                self.prev_timer.start(max(delay, self.preview_prefs()[1])); self.move_timer.start(0)
            if hasattr(self, "export") and not (self.export.est_gen is not None and delay == 0 and self.export.tick.isActive()):
                self.export.changed()
            if hasattr(self, "project"):
                self.project.touch()
            if self.spec is not None and hasattr(self, "editor"):
                self.editor.changed()  # one undo step once things settle

        def ask_software(self, exc):
            """After drawing failed twice with the graphics card: draw on the processor for this session? (tests replace it)"""
            box = QtW.QMessageBox(self); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Warning)
            box.setText("The graphics card could not draw the preview, also after a second try.")
            box.setInformativeText(f"{type(exc).__name__}: {exc}\n\nDraw on the processor instead (software rendering, "
                                   "slower) for the rest of this session? The error is in the log (Help ▸ Show log folder).")
            yes = box.addButton("Use software rendering", QtW.QMessageBox.AcceptRole); box.addButton("Not now", QtW.QMessageBox.RejectRole)
            box.exec()
            return box.clickedButton() is yes

        def check_nvidia(self):
            """3.7: the pictures are not drawn by an NVIDIA card. Ask nvidia-smi whether the computer has one that can't
            be used until it restarts (Ubuntu updates the driver in the background) and say so once, in plain words.
            nvidia-smi runs as a QProcess, so the window never waits for it (stopped after 5 s)."""
            from . import diagnose
            cmd = diagnose.nvidia_smi()
            if not cmd:
                return
            p = QtC.QProcess(self); p.setProcessChannelMode(QtC.QProcess.ProcessChannelMode.MergedChannels)
            stop = QtC.QTimer(p); stop.setSingleShot(True); stop.timeout.connect(p.kill)

            def done(*_):
                stop.stop(); msg = diagnose.nvidia_message(p.readAll().data().decode("utf-8", "replace")); p.deleteLater()
                if msg:
                    self.nvidia_note = msg; print(msg, flush=True)
                    self.say(msg + " Until then, pictures are drawn more slowly.", "err")

            def failed(err):
                if err == QtC.QProcess.ProcessError.FailedToStart:  # (no finished signal follows)
                    p.deleteLater()
            p.finished.connect(done); p.errorOccurred.connect(failed)
            p.start(cmd[0], cmd[1:] + ["-L"]); stop.start(5000)

        def spec_for(self):
            sp = json.loads(json.dumps(self.spec)); sp["output"]["size"] = list(self.quality_cb.currentData())
            return sp

        def _held(self, state, i):
            """Frame i's state as the preview shows it: the view being turned shown itself (free rotation), and photo
            mode's slice behind (2026-12-13)."""
            hold = getattr(self, "_view_hold", None)
            if hold is not None:
                if hold[0] != i:
                    self._view_hold = None  # (the playhead moved: the movie's frame again)
                else:
                    from . import gui_turn
                    part = self.parts_panel.part(hold[1]) if hold[1] else None
                    v = part.get("view") if part is not None else (self.spec["view"] if hold[1] is None else None)
                    if v:
                        state = gui_turn.as_view(self, state, v)
            return self.photo.state(state) if getattr(self, "photo", None) is not None else state

        def _turned_plan(self):
            """(plan, frame) for the quick pictures of a drag that turns the view, or None: the plan on screen. The
            picture shows the turned view itself (`_held`), so the movie need not be planned again for every move of the
            mouse (70 ms with 15 parts); the full picture after the drag plans it."""
            hold = getattr(self, "_view_hold", None); plan = self.timeline.canvas.plan
            if self._drag0 is None or self._drag0[0] == "closeup" or hold is None or plan is None or \
                    self.fresh is not None or self.top_edit is not None or not hold[0] == self.shown_frame() == self.frame or \
                    self.req not in (None, {"frame": hold[0]}) or not 0 <= hold[0] < len(plan.frames) or \
                    plan.frames[hold[0]].get("card"):
                return None
            self.req = None
            return plan, hold[0]

        def screen_state(self, spec):
            """(state, spec) of the frame at the playhead as the preview shows it (photo mode saves exactly that)."""
            plan, i = self.st.plan_frame(spec, self.here_req())
            return self._held(self._at_rest(plan, i), i), spec

        def _at_rest(self, plan, i):
            """Frame i for the picture: right after a part was selected (or got an arrow), as the part looks once its fades
            are done (storyboard.settled); as in the movie as soon as the playhead is moved by hand."""
            from .storyboard import settled
            pid = getattr(self, "_settle", None)
            return settled(plan, i) if pid is not None and plan.frames[i].get("part") == pid and not self.playing else plan.frames[i]

        def here_req(self):
            """The place on screen, for a picture of the changed movie: the same moment of the same part (2026-12-24; it was
            the same share of the whole movie, so a new length put another part in the picture and the next edit seemed to
            do nothing)."""
            from .storyboard import place_in
            return {"place": place_in(self.timeline.canvas.plan, self.frame)}

        def do_preview(self, quick=False, rough=None):
            """Draw the picture at the playhead (or self.req). quick: 2/3 size while something moves, and with rough
            (None = True for quick pictures) the rough look of Preferences ▸ While moving (3.7 4.1); the full picture
            follows after the Preferences' pause."""
            if self.spec is None or self.busy or self.gen is not None or not self.st.can_show or self.st.ren is None or self.playing:
                return
            QtC.QTimer.singleShot(0, self.font_note)  # (13.2: after this picture, which may have asked for a missing font)
            if self.slices_shown():
                self.explore._range_text(); self.explore.refresh()
                req = self.req or self.here_req(); self.req = None  # 2026-12-23: the timeline follows
                spec = self.spec_for(); plan, i = self.st.plan_frame(spec, req)  # too (it kept showing parts already deleted)
                self.frame, self.total = i, len(plan.frames)
                if self.selected_part not in {p["id"] for p in self.spec["shots"]}:
                    self.selected_part = None
                self.timeline.set_plan(plan, self.spec, self.st.ds); self.timeline.set_frame(i); self.timeline.set_selected(self.selected_part)
                self.parts_panel.refresh_lines(); self.go_btn.setEnabled(any(p.get("on", True) for p in self.spec["shots"]))
                return
            spec = self.spec_for(); turned = self._turned_plan() if quick else None
            if turned is not None:
                plan, i = turned
            else:
                asked = self.req is not None; req = self.req or self.here_req(); self.req = None
                at = req.get("at") or {}
                if at.get("part") and at["part"] == self.selected_part and float(at.get("u", 0.5) or 0.0) == 0.0:
                    self._settle = at["part"]
                plan, i = self.st.plan_frame(spec, req); hold = getattr(self, "_view_hold", None)
                if hold is not None and not asked and hold[0] == self.shown_frame() == self.frame:  # the same place, with another number: flights
                    self._view_hold = (i, hold[1])  # before it got longer (the turned view was let go, and the picture jumped)
            frames = plan.frames
            w, h = self.st._psize(spec); size = (w * 2 // 3, h * 2 // 3) if quick else (w, h)
            self.st.ren.preview_part = self.selected_part
            state, dspec = self._held(self._at_rest(plan, i), i), spec; self._shown_i = i
            if turned is not None:
                from .gui_turn import with_depth_range
                state = with_depth_range(self, state)
            from . import cuts as _cuts
            self._shown_cuts = _cuts.active(dspec, state, self.st.ds.shape, _cuts.reach_of(dspec, self.st.ds, state))  # (the cut outlines drawn over this frame)
            if self.top_edit is not None:  # 3.6: the path being edited, seen from above (the settings are unchanged)
                from . import gui_topview
                if self.parts_panel.part(self.top_edit["pid"]) is None:
                    gui_topview.stop(self)
                else:
                    try:  # 2026-12-15: what the camera sees at the selected point, drawn first (clicks refer to the top view)
                        gui_topview.camera_inset(self, spec, frames, size)
                    except Exception:  # (a picture that can't be drawn leaves the corner empty, never the view from above)
                        traceback.print_exc(); self._cam_inset = None
                    state, dspec = gui_topview.draw_state(self, spec, frames, i, size)
            if self.fresh is not None:  # 2026-12-13: drawing something new on a fresh scene, not on the part shown
                from . import gui_fresh
                state = gui_fresh.state(self, dspec, frames[i]); self._shown_cuts = _cuts.active(dspec, state, self.st.ds.shape, _cuts.reach_of(dspec, self.st.ds, state))
            mode, after, _ = self.preview_prefs()
            look = mode if quick and (rough is None or rough) and mode != "full" else None
            from .gui_framestore import adopt, frame_key, shown_state
            ren = self.st.ren; aa_full = look_settings(spec)["aa"]["preview"]; store = self.frame_store; full_key = None
            try:
                ren.text_ref_h = h  # quick (2/3) frames: text as in the full one
                ren.clock = i / float((spec.get("output") or {}).get("fps", 30) or 30)  # PLAN-looks 8 (flickering paint)
                hit = None
                if self.top_edit is None and store.limit > 0:  # 3.7 4.4: a frame drawn before is shown at once
                    full_key = frame_key(dspec, state, (w, h), aa_full, True, None, ren)
                    hit = store.get(full_key, ren)
                    if hit is None and quick:  # while something moves, a frame seen in playback will do too
                        hit = store.get(frame_key(dspec, state, (w, h), aa_full, False, None, ren, PLAY_BLUR), ren)
                if hit is not None:
                    img = hit["img"]; adopt(ren, hit["shown"])
                else:
                    ren.rough = look; ren.shadows_async = True; self.sync_effects()
                    img = ren.show(state, dspec, size, aa="off" if look else aa_full, preview=True)
                    if full_key is not None and not quick:
                        store.put(full_key, img, ren, shown_state(ren))
            except Exception as exc:
                traceback.print_exc(); soft = software_rendering_available()  # OSMesa hard-crashes where it is missing
                log_exception(type(exc), exc, exc.__traceback__)
                if not self.st.headless and not getattr(self, "_gpu_retried", False):
                    # 3.6: first try the graphics card once more with a fresh window (it used to switch to software
                    # rendering for the rest of the session at the first error, with only a short message)
                    self._gpu_retried = True; self.st._stale = True; self.st.ensure_renderer(); self.req = req
                    return self.do_preview(quick)
                if not self.st.headless and soft and self.ask_software(exc):
                    self.software_reason = f"{type(exc).__name__}: {exc}"
                    self.st.headless = True; self.st._stale = True; self.st.ensure_renderer(); self.req = req
                    self.say("Drawing on the processor (software rendering, slower) for this session.", "err")
                    return self.do_preview(quick)
                self.say(f"Preview failed: {exc}" + ("" if soft else " (software rendering is not available on this computer)"), "err"); return
            finally:
                if self.st.ren is not None:
                    self.st.ren.text_ref_h = None; self.st.ren.rough = None; self.st.ren.shadows_async = False
                    self.st.ren.clock = None
            self._gpu_retried = False  # drawn: a later error gets its own retry
            if not getattr(self, "_renderer_logged", False):  # 3.6: what draws the pictures, once, in the log
                from .diagnose import in_plain_words, renderer_string
                rs = renderer_string(self.st.ren.pl.ren_win); self._renderer_logged = True
                print(f"Drawing with: {in_plain_words(rs, type(self.st.ren.pl.ren_win).__name__)} [{rs}]", flush=True)
                if "nvidia" not in rs.lower():
                    self.check_nvidia()  # 3.7: an NVIDIA card that can't be used until the computer restarts
            self._make_part_surfaces()
            from .gui_models import make_details
            make_details(self)  # 2026-12-13: models' close-up meshes, made in a thread
            from .gui_fills import make_pending
            make_pending(self)  # PLAN-looks 10.6: fills the picture asked for, made in a thread
            if quick:
                self.prev_timer.start(after)  # the full picture once the mouse pauses (3.7 4.1)
            self.frame, self.total, self.cur_shot, self.cur_type = i, len(frames), frames[i]["shot"], frames[i].get("type")
            self.prev.set_image(to_qimage(img))
            if self.selected_part not in {p["id"] for p in self.spec["shots"]}:
                self.selected_part = None
            self.timeline.set_plan(plan, self.spec, self.st.ds); self.timeline.set_frame(i); self.timeline.set_selected(self.selected_part)
            self.sync_length(); pp = self.parts_panel; r = pp.rows.get(pp.open_id) or {}
            if getattr(r.get("tomo"), "sync_line", None) is not None:
                try:
                    r["tomo"].sync_line()  # (3.13: the line follows changes to the parts before it)
                except RuntimeError:  # (its widget was replaced meanwhile)
                    pass
            self.parts_panel.refresh_lines()  # the notes come from this plan
            vp = self.view_part(); ep = self.editing_path()
            from .gui_fresh import FRESH, note as fresh_note
            vp = None if vp is not None and vp.get("id") == FRESH else vp
            from .gui_steps import here as step_here
            sp = step_here(self)
            note = fresh_note(self) or (f"Changing step {self.spec['shots'].index(sp) + 1}: your changes move smoothly from the part before" if sp else
                    f"Changing the view of part {self.spec['shots'].index(vp) + 1}" if vp else
                    f"Editing the camera path of part {self.spec['shots'].index(ep) + 1} – click to add points, drag to move, Esc to finish"
                    if ep else "")
            cur_note = self.prev.note.text()
            if note or cur_note.startswith(("Changing the view of part", "Editing the camera path", "A fresh view", "Changing step")):
                self.prev.set_note(note)  # other notes (the first-time hint, skipped frames) stay
            if self.point_panel.isVisible():  # (it hides when its point is gone)
                self.point_panel.refresh(); self.point_panel.place()
            empty = not any(p.get("on", True) for p in self.spec["shots"])
            self.go_btn.setEnabled(not empty)
            self.go_btn.setToolTip("The movie has no parts. Add one with + Add part." if empty else
                                   "Render the movie and save it. You can keep looking at the window while it runs.")
            if empty:
                self.say("The movie has no parts. Add one with + Add part under the timeline.")
            self.editor.refresh_buttons()
            if any(v == "working out the path ..." for v in plan.problems.values()):
                self._compute_paths(spec)

        def _make_part_surfaces(self):
            """Smoother membranes of a part (its own level) are made in a worker thread the first time; the preview
            shows the usual surfaces meanwhile and is drawn again when they are ready."""
            ren = self.st.ren
            if ren is not None and ren.shadows_wanted is not None and not (self._shade_worker is not None and self._shade_worker.isRunning()):
                self._warm_shadows(ren)
            if ren is None or not (ren.surfaces_pending or ren.pieces_pending) or (self._surf_worker is not None and self._surf_worker.isRunning()):
                return
            from . import flat_process as fp
            from .volumes import FLAT
            ds = self.st.ds; todo = [(k, ds.key_of(k), lvl) for k, lvl in sorted(ren.surfaces_pending) if k in ds.classes]
            pieces = [p for p in sorted(ren.pieces_pending, key=str) if p[0] in ds.classes]  # 3.7 1.2
            ren.surfaces_pending = set(); ren.pieces_pending = set()
            flats = [k for k, _, lvl in todo if lvl == FLAT]; self.flat_stop = stop = fp.FlatStop()

            def work(log):  # 3.7 3.3: a part's flat sheets are made in the helper process, with progress and Cancel
                failed, made = [], []
                for k, key, lvl in todo:
                    t0 = time.monotonic()
                    try:
                        name = ds.classes[k]["name"]
                        with fp.watch(progress=(lambda t, name=name: log(f"Flat sheet for {name}: "
                                                                          + t.replace("Making the flat sheet: ", "")))
                                      if lvl == FLAT else None, cancelled=stop.stopped, name=name):
                            ds.make_surface(key, lvl)
                        if lvl == FLAT:
                            made.append((name, time.monotonic() - t0))
                    except (fp.Cancelled, fp.FlatFailed) as exc:  # the usual surface stays until the part's look changes
                        failed.append(((k, lvl), str(exc)))
                for k, cids, kind, lvl in pieces:  # objects of a flat sheet, cut out of it
                    ds.flat_piece(k, cids, kind, lvl)
                return failed, made

            def done(res):
                failed, made = res; self._clear_surface_note()
                for item, _ in failed:
                    ren.surfaces_failed.add(item)
                if failed:
                    self.say(failed[0][1], "err")
                elif made:
                    self.say("; ".join(f"Flat sheet for {n} ready ({t:.0f} s)" for n, t in made), "ok")
                self.schedule(0, rough=True)
            self.prev.set_note("Making the flat sheets for this part ..." if flats else "Making smoother membranes for this part ..."
                               if todo else "Cutting the objects out of the flat sheet ..." if pieces else "")
            if flats:
                self.say("Making the flat sheets for this part. You can keep working.", None, ("Cancel", self.cancel_flat))
            self._surf_worker = Worker(work)
            self._surf_worker.log.connect(while_alive(self, self.prev.set_note))
            self._surf_worker.done.connect(while_alive(self, done))
            self._surf_worker.failed.connect(while_alive(self, lambda msg: (self._clear_surface_note(), self.say(msg, "err"))))
            self._surf_worker.start()

        def _warm_shadows(self, ren):
            """Soft shadows of the picture on screen, worked out in a worker of their own (3.7 4.5b); the picture is
            drawn again with them when they are ready."""
            sh, ren.shadows_wanted = ren.shadows_wanted, None
            ds = self.st.ds

            def work(log):
                if sh[0] is ds and hasattr(ren, "_ao"):
                    ren._ao.warm(*sh)
                return True
            self._shade_worker = Worker(work)
            self._shade_worker.done.connect(while_alive(self, lambda _r: self.schedule(0, rough=True)))  # (rough mid-drag)
            self._shade_worker.failed.connect(while_alive(self, lambda msg: self.say(msg, "err")))
            self._shade_worker.start()

        def _clear_surface_note(self):
            if self.prev.note.text().startswith(("Making smoother membranes", "Cutting the objects out", "Making the flat sheets",
                                                 "Flat sheet for ")):
                self.prev.set_note("")

        def _compute_paths(self, spec):
            """Centre lines of camera paths are worked out in a worker thread (a large membrane can take seconds)."""
            if self._path_worker is not None and self._path_worker.isRunning():
                return
            ds = self.st.ds.frozen(); cb = clip_box(spec, ds.shape); todo = missing_paths(spec, ds)  # a late line never reaches newer data

            def work(log):
                for items in todo:
                    log("working out the camera path ..."); work_out(ds, items, cb)
                return True
            self._path_worker = Worker(work); self._path_worker.log.connect(self.say)
            self._path_worker.done.connect(while_alive(self, lambda _r: (self.say(""), self.parts_panel.sync(force=True), self.schedule(0))))
            self._path_worker.start()

        def select_part(self, pid):
            """A block clicked on the timeline: its line opens in the Movie step."""
            self.clicks.end_for(pid)  # clicks in the preview must never go on adding to a part that is not selected
            from . import gui_topview
            gui_topview.leave(self, pid)  # (2026-12-19: the view from above is the path part's only)
            if self.path_point and self.path_point[0] != pid:
                self.point_panel.close_panel()
            if self.path_edit_paused != pid:
                self.path_edit_paused = None
            self.selected_part = pid; self.parts_panel.open(pid, select=False); self.editor.refresh_buttons()
            self.ann_panel.rebuild()
            from .gui_models import sync_parts_checks
            sync_parts_checks(self)  # (2026-12-13: its Only part N / From part N on)

        def editing_path(self):
            """The selected camera path through points, while it is being edited in the preview (3.5)."""
            p = self.parts_panel.part(self.selected_part) if self.spec and self.selected_part else None
            if p is None or p.get("type") != "path" or (p.get("source") or {}).get("kind") != "points" or self.path_edit_paused == p["id"]:
                return None
            return p

        @property
        def path_point(self):
            """(part id, number) of the selected point of a camera path, found by the point itself; None when it is gone."""
            pid, wp = self._path_sel or (None, None); p = self.parts_panel.part(pid) if pid and self.spec else None
            i = next((i for i, w in enumerate(p.get("waypoints") or []) if w is wp), None) if p else None
            return None if i is None else (pid, i)

        @path_point.setter
        def path_point(self, sel):
            """Select (part id, number) without opening anything (Edit from above, 3.6), or None; kept as the point itself."""
            pid, i = sel or (None, None); p = self.parts_panel.part(pid) if pid and self.spec else None
            wps = (p.get("waypoints") or []) if p else []
            self._path_sel = (pid, wps[i]) if i is not None and 0 <= i < len(wps) else None

        def select_path_point(self, pid, i, show=True):
            p = self.parts_panel.part(pid); self._path_sel = (pid, p["waypoints"][i]) if p else None
            if show and self.parts_panel.open_id != pid:
                self.parts_panel.open(pid)
            if show:
                self.point_panel.show_for()
            self.prev.update()

        def point_frame(self, pid, i):
            """The frame where the camera of a path is at point i."""
            plan = self.timeline.canvas.plan; ren = self.st.ren
            marks = (ren.shown_path3d or {}).get("marks") if ren is not None else None
            if plan is None or not marks or i >= len(marks):
                return None
            target = np.asarray(marks[i][1], float)
            idx = [j for j, f in enumerate(plan.frames) if f.get("part") == pid and f["phase"] == "main" and f["pose"].get("pos") is not None]
            return min(idx, key=lambda j: float(np.linalg.norm(np.asarray(plan.frames[j]["pose"]["pos"]) - target))) if idx else None

        def look_from_point(self, pid, i):
            j = self.point_frame(pid, i)
            if j is not None:
                self.req = {"frame": j}; self.schedule(0)

        def preview_point(self, pid, i):
            """While a point's zoom or field of view slider moves: show the view from that point."""
            self.editor.changed(); j = self.point_frame(pid, i)
            self.req = {"frame": j} if j is not None else {"frame": self.frame}; self.do_preview(quick=True)

        def set_annotation_time(self, aid, pid, start, end):
            """An arrow's or text box's bar moved on the timeline: one undo step."""
            from .annotations import find
            a = find(self.spec, aid)
            if a is None:
                return
            if (a.get("show") or {}).get("parts", "all") == "all" and len([p for p in self.spec["shots"] if p.get("on", True)]) > 1:
                a["show"]["parts"] = [pid]  # its timing is now for this part
            a["show"].update(start=float(start), end=float(end))  # (rounded by the timeline; what was not dragged is kept as it is)
            self.editor.commit(); self.ann_panel.rebuild()

        def set_transition(self, pid, key, value):
            """A transition's end dragged on the timeline: one undo step."""
            from .transitions import transition_of
            part = self.parts_panel.part(pid)
            if part is None:
                return
            cur = transition_of(part); cur[key] = float(value); part["transition_in"] = cur
            self.editor.commit(select=pid)
            what = "starts before the previous part ends" if key == "overlap_prev" else "runs into this part"
            self.say(f"The transition now {what} by {value:.1f} s.", "ok")

        def open_part(self, pid):
            """Double-click on a block: show the part's settings in the Movie step."""
            self.show_step(self.STEP_MOVIE); self.select_part(pid)

        def set_pick(self, on):
            """'+ Click a structure in the preview': a new close-up of what is clicked, where the playhead is."""
            self.clicks.start(NewCloseup(self.editor.anchor())) if on and self.spec else self.clicks.end()

        def keyPressEvent(self, e):
            if getattr(self, "photo", None) is not None and self.photo.key(e):  # photo mode: Space takes, Esc leaves
                return
            if e.key() == QtC.Qt.Key_Escape and self.clicks.escape():  # Esc ends exactly the click mode that is on
                return
            if e.key() == QtC.Qt.Key_Escape and getattr(self, "model_turn", None):  # 2026-12-13: turning a model by mouse
                from .gui_models import set_mouse_turn
                set_mouse_turn(self, None); self.say("The mouse turns the view again.", "ok"); return
            if e.key() == QtC.Qt.Key_Escape and getattr(self, "top_edit", None) is not None:
                from .gui_topview import stop
                self.pen.cancel(); stop(self); self.say("Back to the camera's own view.", "ok"); return
            if e.key() == QtC.Qt.Key_Escape and getattr(self, "drawbar", None) is not None and self.drawbar.tool() != "select":
                self.pen.cancel(); self.drawbar.set_tool("select"); self.say("Select.", "ok"); return
            if e.key() == QtC.Qt.Key_Escape and self.editing_path() is not None:
                self.path_edit_paused = self.selected_part; self.point_panel.close_panel(); self.prev.set_note(""); self.say("Done editing the path.")
                return
            super().keyPressEvent(e)

        def on_click(self, fx, fy):
            if self.busy or self.clicks.click(fx, fy):  # (busy: the worker is replacing the data and the renderer)
                return
            if self.top_edit is not None and self.gen is None and not self.top_edit.get("draw"):  # 3.6: editing from above
                from .gui_topview import click
                if click(self, (fx, fy)):
                    return
            ep = self.editing_path() if self.gen is None else None
            if ep is not None and self.st.ren is not None:  # path editor: a click adds a point after the selected one
                from .gui_points import insert_on_line
                if insert_on_line(self, (fx, fy)):  # PLAN-3.7 9.3: on the line between two points: there
                    return
                pt = self.st.ren.pick_point(fx, fy)
                if pt is None:
                    self.say("Click on a structure or on the slice to add a point.", "err"); return
                ws = list(ep.get("waypoints") or []); at = (self.path_point[1] + 1) if self.path_point and self.path_point[0] == ep["id"] else len(ws)
                ws.insert(at, dict(point=[float(v) for v in pt], pause=0.0)); ep["waypoints"] = ws
                self.editor.commit(select=ep["id"]); self.select_path_point(ep["id"], at, show=False)
                self.say(f"Point {at + 1} added.", "ok")

        def on_scrub(self, v):
            if self.right.currentIndex() == 2:  # the finished movie was shown: back to the picture
                self.right.setCurrentIndex(0)
            self.stop_play()  # any click or key on the timeline stops playback, first: then the frame it points at counts
            self._settle = None  # (the movie's own frames from here on)
            self.nav.finish()  # a glide ends at its end view, on the view it started on
            if getattr(self, "top_edit", None) is not None:  # (2026-12-19: the playhead left the path seen from above)
                from . import gui_topview, storyboard as sb
                gui_topview.leave(self, sb.part_at_frame(self.editor.plan, int(v)) if self.editor.plan is not None else None)
            self.req = {"frame": int(v)}; self.schedule(40, rough=True)

        def view_source(self):
            """The part whose camera the preview shows at the playhead (a transition counts to the part it leads into; a
            hold without a view of its own: the part whose camera it keeps), or None."""
            if getattr(self, "fresh", None) is not None:  # (2026-12-13: the fresh scene's own view is on screen)
                return self.fresh
            plan = self.timeline.canvas.plan if hasattr(self, "timeline") else None
            if not (self.spec and plan) or not (0 <= self.frame < len(plan.frames)):
                return None
            on = [p for p in self.spec["shots"] if p.get("on", True)]; part = self.parts_panel.part(plan.frames[self.frame].get("part"))
            while part is not None and part["type"] == "hold" and not part.get("view") and not part.get("step_camera") and part in on:
                i = on.index(part); part = on[i - 1] if i > 0 else None
            return part

        def view_part(self):
            """The part whose own view is on screen, selected or not (6-D1): dragging, the wheel and keys change it."""
            part = self.view_source()
            return part if part and part["type"] in ("overview", "slide", "hold") and part.get("view") and not edits.view_locked(part) else None

        def locked_part(self, say=True):
            """The part at the playhead when its view is locked (3.5): moving around in the preview leaves it alone."""
            if getattr(self, "top_edit", None) is not None:  # 3.6: the view from above stays put while a path is edited
                part = self.parts_panel.part(self.top_edit["pid"])
                if part is not None:
                    if say:
                        self.prev.set_note("Seen from above while the path is edited. Press Esc or click 'Edit from above' to move the camera again.")
                    return part
            part = self.view_source()
            if part is None or not edits.view_locked(part):
                return None
            from . import gui_boxdrag
            if say and gui_boxdrag.free_view(self):  # 2026-12-16: editing a model over a locked part: a free view
                return None
            if say:
                n = self.spec["shots"].index(part) + 1
                if edits.part_locked(part):
                    self.prev.set_note(edits.locked_message(self.spec, "part", part["id"])); return part
                self.prev.set_note(f"Part {n} has a locked view. Untick 'Lock the view of this part' (Movie step) to change it.")
            return part

        def set_part_view(self, part, quick=False, rot=_KEEP_ROT, **kw):
            vw = dict(part["view"]); keep_free(vw, kw.get("tilt"), kw.get("az"), rot)
            vw.update({k: float(v) for k, v in kw.items() if v is not None}); part["view"] = vw
            if part is not self.fresh:  # (the fresh scene's view is in no list)
                self.parts_panel.show_view(part["id"]); self.parts_panel.refresh_line(part["id"])
            if quick:
                self.req = {"frame": self.frame}; self.do_preview(quick=True)
            else:
                self.schedule(rough=True)

        def on_drag(self, dx, dy, how=None, roll=0.0):
            """A left drag of (dx, dy) pixels from where it started: turns the view freely or upright (View ▸
            Turning); how: "x" / "y" / "z" (one axis), "roll" (roll degrees, the mouse's turn around the middle)."""
            if isinstance(self.clicks.mode, (NewCloseup, CloseupObject)) and self.fresh is None or not self.spec or self.gen is not None or self.busy or self.locked_part():
                return
            from . import gui_turn as gt
            if self._drag0 is None and self.view_part() is None and gt.closeup_part(self) is not None:
                self._drag0 = ("closeup", gt.CloseupTurn(self, gt.closeup_part(self)))
            if self._drag0 is not None and self._drag0[0] == "closeup":  # 2026-12-16: a close-up turns its own angle
                t = self._drag0[1]
                t.show(gt.turned(t.fr, t.v0, how, dx, dy, roll, gt.ctrl_held(), gt.mode(self.spec))); return
            if self._drag0 is None:  # the view it changes is taken when it starts, and the point it turns around
                part = self.view_part(); v0 = dict(part["view"] if part else self.spec["view"]); self.hold_view(part)
                P = gt.pivot_of(self, v0)  # (2026-12-18: zoomed in, around the surface at the middle, like ChimeraX)
                self._drag0 = (part["id"] if part else None, v0, P if gt.set_point(v0) is not None else gt.drag_centre(self, P))
            from .gui_fresh import part_of
            pid, v0, P = self._drag0; part = part_of(self, pid)
            if pid and part is None:
                return
            v = gt.about(self, v0, gt.turned(gt.framer(self), v0, how, dx, dy, roll, gt.ctrl_held(), gt.mode(self.spec)), P)
            target = part["view"] if part else self.spec["view"]  # (the look-at point moves so the turn goes around P)
            if any(abs(x) > 1e-9 for x in v["pan"]):
                target["pan"] = v["pan"]
            else:
                target.pop("pan", None)
            if part:
                self.set_part_view(part, quick=True, tilt=v["tilt"], az=v["az"], zoom=v["zoom"], rot=v.get("rot"))
            else:
                self.set_view(tilt=v["tilt"], az=v["az"], zoom=v["zoom"], quick=True, rot=v.get("rot"))

        def hold_view(self, part=None):
            """While a view turns, the preview shows that view itself (not turned by the rock or spin of the part at the
            playhead), until the playhead moves."""
            if self.spec is not None:
                self._view_hold = (self.shown_frame(), part["id"] if part else None)

        def shown_frame(self):
            """The plan frame the preview drew last (the playhead, or where a request took it)."""
            return getattr(self, "_shown_i", self.frame)

        def on_release(self):
            was = self._drag0; self._drag0 = None; self.schedule(0)
            if was is not None and was[0] == "closeup":
                self.parts_panel.sync()  # (its Tilt box follows)

        def on_wheel(self, delta):
            if self.spec and self.gen is None and not self.locked_part():
                part = self.view_part()
                z = (part["view"] if part else self.spec["view"]).get("zoom", 1.0)
                z = min(8.0, max(0.3, float(z) * 1.1 ** (delta / 120.0)))  # (one zoom range: 0.3-8, as the wheel over the picture)
                self.set_part_view(part, zoom=z) if part else self.set_view(zoom=z)

        # ---------- making the movie ----------
        def movie_name(self):
            """The movie's file name from the Name box (.mp4; the other kinds of file take their own ending)."""
            name = re.sub(r"[^\w\-. ]+", "_", self.name_le.text().strip()).strip() or "tomogram_reveal"
            return (short_name(re.sub(r"\.(mp4|mov)$", "", name, flags=re.I)) or "tomogram_reveal") + ".mp4"  # (255 bytes at most, endings too)

        def show_done(self, on):
            """The finished state on the stage: Your movie is saved, Play movie, Show folder (3.7 phase 3.6)."""
            if on and self.last_movie:
                self.stop_play(); self.right.setCurrentIndex(2); self.stage_btns["movie"].setChecked(True); self.inspector.sync()
            elif not on and self.right.currentIndex() == 2:
                self.right.setCurrentIndex(0); self.schedule(0)

        def choose_folder(self):
            d = QtW.QFileDialog.getExistingDirectory(self, "Save movies in", self.folder_le.text() or os.path.expanduser("~"))
            if d:
                self.folder_le.setText(d)

        def make_movie(self):
            self.project.take_typing()
            if not self.st.can_show or self.gen is not None or self.busy:
                if self.gen is None:
                    self.say("The files are still being read. Try again in a moment." if self.busy else
                             "There is nothing to make a movie of yet. Add a tomogram or a segmentation first.", "err")
                return
            if not any(p.get("on", True) for p in self.spec["shots"]):
                self.say("The movie has no parts. Add one with + Add part under the timeline.", "err"); return
            folder = os.path.abspath(os.path.expanduser(self.folder_le.text().strip() or self.st.outdir))
            path = os.path.join(folder, self.movie_name()); self.show_done(False)
            spec = self.spec_for(); resume = False; outs = output_paths(path, spec["output"].get("formats") or ["mp4"])
            if spec["output"].get("layers") == "separate":  # 3.6: the layer movies and their list are replaced too
                from . import layers as _lay
                outs.update(output_paths(path, [_lay.FORMAT_OF[n] for n in _lay.wanted(spec)])); outs["layers.json"] = _lay.info_path(path)
            from .clips import refuse_over_clip
            try:
                refuse_over_clip(spec, outs.values())
            except UserError as exc:
                self.say(str(exc), "err"); return
            if in_use(path):  # 2026-12-24
                self.say(f"Another TomoReveal window is making {os.path.basename(path)}. Wait until it is finished, or give this movie another name.", "err"); return
            part = read_partial(path)
            if part and part.get("chunks_done"):
                from .encode import settings_hash
                same = part.get("settings") == settings_hash(spec, self.st.ds)
                resume = self.ask_resume(part, same)
                if resume is None:
                    return
            from .methods import paths_for
            there = [os.path.basename(p) for p in list(outs.values()) + [poster_path(path), *paths_for(next(iter(outs.values())))]
                     if os.path.exists(p)]  # the poster, the settings and the methods paragraph are replaced too
            if there and not resume:  # asked once for all of them
                r = gw.question(self, "TomoReveal", f"{', '.join(there)} already exist{'s' if len(there) == 1 else ''} in that "
                                             f"folder. Replace {'it' if len(there) == 1 else 'them'}?", "Replace")
                if r != QtW.QMessageBox.Yes:
                    return
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as exc:
                self.say(f"TomoReveal can't use the folder {folder} ({exc.strerror or exc}). Choose another folder.", "err"); return
            self.settings.setValue("outdir", folder)
            self.stop_play(); self.project.autosave_now(); self.export.stop()
            self.job = None; self.gen = movie_steps(self, spec, path, resume); self._rendering(True)
            self._render_step()  # at once; the timer only after it, so that a question in it can't lead back into the generator
            if self.gen is not None:
                self.render_timer.start()

        def ask_left_out(self, text, yes="Make movie"):
            return gw.question(self, "TomoReveal", text, yes) == QtW.QMessageBox.Yes

        def ask_resume(self, part, same):
            """An interrupted movie of this name: True = continue, False = start again, None = do nothing."""
            if not same:
                r = gw.question(self, "TomoReveal", "A movie of this name was interrupted, but the settings, the data or the "
                                             "program have changed since. Start it again from the beginning?", "Start again")
                return False if r == QtW.QMessageBox.Yes else None
            box = QtW.QMessageBox(self); box.setWindowTitle("TomoReveal")
            box.setText(f"A movie was interrupted after {part['frames_done']} of {part['total']} frames. Continue it or start again?")
            b_c = box.addButton("Continue", QtW.QMessageBox.AcceptRole); b_s = box.addButton("Start again", QtW.QMessageBox.DestructiveRole)
            box.addButton("Cancel", QtW.QMessageBox.RejectRole); box.exec()
            return True if box.clickedButton() is b_c else False if box.clickedButton() is b_s else None

        def _rendering(self, on):
            # everything is locked while the movie is made, except Cancel (3.7: in the Make movie page of the inspector)
            for page in self.pages:  # every step's left side (they stay readable)
                page.setEnabled(not on)
            for g in (self.view_group, self.clip_group, self.movie_group):
                g.setEnabled(not on)
            for key, pg in self.inspector.pages.items():
                if key != "make":
                    pg["page"].setEnabled(not on)
            self.timeline.setEnabled(not on); self.play_btn.setEnabled(not on)
            for w in (self.quality_cb, self.name_le, self.folder_le, self.aa_movie, self.fps_cb, self.blur_cb, *self.export.fmt.values(),
                      self.export.size_cb, self.export.codec_cb, self.export.layers_cb, self.last_btn):
                w.setEnabled(not on)
            self.go_btn.setVisible(not on); self.cancel_btn.setVisible(on); self.progress.setVisible(on)
            self.preflight.setVisible(not on); self.editor.refresh_buttons()  # (Undo buttons and the Edit menu)
            if on:
                self.progress.setValue(0); self.clicks.end()
            else:
                self.export.sync()  # the size and codec of ProRes files can't be chosen
                self.presets.resume()
                QtC.QTimer.singleShot(0, self, self._place_models)

        def _place_models(self):
            """A model moved while a movie was made (a fit that ended) is placed now."""
            if self.spec is not None and not self.project.closed:
                from .gui_models import sync
                sync(self)

        def _render_step(self):
            try:
                step = next(self.gen)
            except StopIteration:
                return self._render_done()
            except Exception as exc:
                text = str(exc)
                if not isinstance(exc, UserError):
                    traceback.print_exc(); text = f"Making the movie failed: {exc}"
                self._render_stop(); self.say(text, "err"); self.status_lbl.setText(""); self.schedule(0); return
            self.render_timer.setInterval(50 if step is None else 0)
            if step is None:  # waiting
                return
            i, n, img = step
            self.progress.setMaximum(n); self.progress.setValue(i)
            el = time.time() - self.t0; done = max(1, i - self.job.start - getattr(self.job, "reused", 0))  # (16: drawn ones only)
            self.status_lbl.setText(f"frame {i} of {n} \u00b7 about {fmt_time(el / done * (n - i))} left")
            if i % 6 == 1 or i == n:
                self.prev.set_image(to_qimage(img))

        def _render_stop(self):
            self.render_timer.stop()
            gen, self.gen, self.job = self.gen, None, None
            try:
                if gen is not None: gen.close()
            finally:  # the window is unlocked, also when the files can't be tidied up
                self._rendering(False)

        def cancel_render(self):
            self._render_stop()  # deletes the partial files and the new poster; the old movie and poster are left alone
            self.status_lbl.setText("Cancelled."); self.schedule(0)

        def _render_done(self):
            job = self.job
            if job is None:  # a question was answered with No
                return self.cancel_render()
            self.render_timer.stop(); self.gen = self.job = None; self._rendering(False)
            el = time.time() - self.t0; outs = job.paths
            self.last_movie = next(iter(outs.values())); self.open_btn.setEnabled(True); self.last_btn.setVisible(True)
            n = len(job); secs = n / job.fps
            sizes = self.export.log_true_size(self.quality_cb.currentIndex(), outs)
            where = (f"saved as {os.path.basename(self.last_movie)} in " if job.note else "saved in ") + os.path.dirname(self.last_movie)
            reused = getattr(job, "reused", 0)  # PLAN-3.7 16
            made = f" \u00b7 {job.made} frames made, {reused} reused" if reused else ""
            self.status_lbl.setText(f"Finished in {fmt_time(el)} \u00b7 {secs:.1f} s movie{made} \u00b7 {sizes} \u00b7 {where}")
            self.say(job.note or "Movie saved.", None if job.note else "ok"); self.schedule(0)
            extra = (f"\nSettings and a methods paragraph for your paper: {os.path.basename(job.methods[1])}"
                     if getattr(job, "methods", None) else "")  # (PLAN-3.7 Phase 8)
            self.done_file.setText(f"{os.path.basename(self.last_movie)} \u00b7 {secs:.1f} s \u00b7 {sizes}\n{os.path.dirname(self.last_movie)}{extra}")
            self.done_title.setText("Your movie is saved")
            self.saved_movie_spec = self.spec_key(); self.sync_guide(); self.show_done(True)

        def _open(self, path):
            if path and os.path.exists(path):
                QtG.QDesktopServices.openUrl(QtC.QUrl.fromLocalFile(path))

        def changeEvent(self, e):  # noqa: N802
            """X / Y / Z / R let go in another window never reach this one: leaving the window lets them go."""
            if e.type() == QtC.QEvent.ActivationChange and not self.isActiveWindow():
                nav = getattr(self, "nav", None)
                if nav is not None and nav.held is not None:
                    nav.hold(None)
            super().changeEvent(e)

        def closeEvent(self, e):
            if self.gen is not None:
                r = gw.question(self, "TomoReveal", "A movie is still being made. Stop it and quit?", "Stop and quit", "Keep making it")
                if r != QtW.QMessageBox.Yes:
                    e.ignore(); return
            if not self.project.confirm_discard("closing TomoReveal"):
                e.ignore(); return
            if self.gen is not None:  # it went on while the questions were open, so it may have ended
                self.cancel_render()
            self.playing = None; self.play_timer.stop(); self.prev_timer.stop(); self.thr_timer.stop()  # nothing draws after this
            if getattr(self, "_hang_watch", None) is not None:  # closing may wait for a load: not a freeze
                import faulthandler
                self._hang_watch.stop(); faulthandler.cancel_dump_traceback_later()
            self._job_cancel = True; self.flat_stop.stop(None, "close")  # a long load or a flat sheet stops at its next check
            if self.worker is not None and self.worker.isRunning():  # let the load end, but never make a renderer for it
                self.worker.let_go(); self.hide(); self.worker.wait()
            self.param_timer.stop()
            # surfaces and camera paths being worked out, and the shadow test of the first seconds: let them end
            for wk in (self._surf_worker, self._path_worker, self._shadow_worker, self._shade_worker):
                if wk is not None and wk.isRunning():
                    wk.let_go(); self.hide(); wk.wait()
            self.project.clean_exit(); self.st._drop_renderer(); e.accept()

    app = QtW.QApplication.instance() or QtW.QApplication(sys.argv[:1])
    app.setApplicationName("TomoReveal"); app.setOrganizationName("TomoReveal")
    app.setWindowIcon(QtG.QIcon(QtG.QPixmap.fromImage(to_qimage(np.asarray(make_icon(256))))))
    apply_theme(app, QtC.QSettings().value("theme", "system"))  # before the window is made
    setup_crash_log()
    from . import fonts
    fonts.warm()  # PLAN-3.7 13.2: the fonts of this computer, found in the background (cached in TomoReveal's folder)
    win = Main(); win.show(); QtC.QTimer.singleShot(300, win, libraries)
    if not getattr(args, "headless", False):
        win._hang_watch = start_hang_watch(win)

    def excepthook(t, v, tb):  # never fail silently: log it, autosave, and say so in the window
        path = log_exception(t, v, tb); traceback.print_exception(t, v, tb)
        try:
            win.project.autosave_now()
            win.say(f"Something went wrong. Your work was autosaved. Details: {path}", "err")
        except Exception:
            pass
    sys.excepthook = excepthook
    return app, win


def cmd_demo(args):
    paths = make_demo(args.folder or os.path.join(tempfile.gettempdir(), "tomoreveal_demo"))
    print("demo files:", paths["tomogram"], paths["labels"])
    if not args.no_gui:
        args.files = [paths["tomogram"], paths["labels"]]
        cmd_gui(args)


def cmd_gui(args):
    try:
        import PySide6  # noqa: F401
    except ImportError:
        print("tomoreveal: the desktop window needs PySide6 (conda install -c conda-forge pyside6); opening the browser version instead.")
        args.port, args.no_browser, args.outdir = 8765, False, args.outdir or "tomoreveal_output"
        return cmd_app(args)
    app, _win = build_gui(args)
    sys.exit(app.exec())
