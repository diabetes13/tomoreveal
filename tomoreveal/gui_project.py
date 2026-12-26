"""Projects in the window: File menu, the window title, unsaved changes, autosave and recovery, the crash log."""
import datetime
import faulthandler
import os
import time
import traceback
from types import SimpleNamespace

from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import map_axes, project as pj
from .common import UserError
from .encode import in_use, read_partial

RECENT = 10
_FAULT_FILE = None


def setup_crash_log():
    """Crashes of the program itself (segfaults) are written to logs/crash-<date>.log; the last 20 logs are kept."""
    global _FAULT_FILE
    if _FAULT_FILE is not None:
        return
    try:
        pj.keep_last_logs(20)
        _FAULT_FILE = open(os.path.join(pj.logs_dir(), f"crash-{datetime.date.today().isoformat()}.log"), "a")
        faulthandler.enable(file=_FAULT_FILE)
    except OSError:
        _FAULT_FILE = None


HANG_SECONDS = 45


def start_hang_watch(parent):
    """If the window stops answering for HANG_SECONDS (a freeze rather than a crash), write where every thread was to
    the crash log, so a window the user had to force quit leaves a trace. A timer on the window's thread re-arms it."""
    if _FAULT_FILE is None:
        return None

    def arm():
        try:
            faulthandler.dump_traceback_later(HANG_SECONDS, repeat=False, file=_FAULT_FILE, exit=False)
        except (OSError, ValueError):
            pass
    t = QtC.QTimer(parent); t.setInterval(5000); t.timeout.connect(arm); t.start(); arm()
    parent.destroyed.connect(lambda *_: faulthandler.cancel_dump_traceback_later())
    return t


def log_exception(exc_type, exc, tb):
    """Write an uncaught error with its traceback to logs/error-<date>.log; returns the log path."""
    path = os.path.join(pj.logs_dir(), f"error-{datetime.date.today().isoformat()}.log")
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n=== {datetime.datetime.now().isoformat(timespec='seconds')}\n")
            f.write("".join(traceback.format_exception(exc_type, exc, tb)))
    except OSError:
        pass
    return path


def with_ending(parent, path, ext, also=()):
    """The path chosen in a Save dialog with its ending; None for no path. The dialog asked about the name as typed: when
    adding the ending meets a file that exists, ask here (2026-12-24: it was replaced without a word)."""
    if not path or path.lower().endswith((ext, *also)):
        return path or None
    path += ext
    from . import gui_widgets as gw
    if os.path.exists(path) and gw.question(parent, "TomoReveal", f"{os.path.basename(path)} already exists. Replace it?",
                                            "Replace") != QtW.QMessageBox.Yes:
        return None
    return path


class RelinkDialog(QtW.QDialog):
    """One list of every data file of a project that is missing or has changed, with Locate / Skip / Remove from project / Use it anyway."""

    def __init__(self, parent, problems):
        super().__init__(parent); self.setWindowTitle("Some data files need your help"); self.problems = problems
        lay = QtW.QVBoxLayout(self)
        lay.addWidget(QtW.QLabel("TomoReveal could not use these files as they were when the project was saved."))
        grid = QtW.QGridLayout(); lay.addLayout(grid)
        for i, r in enumerate(problems):
            r.setdefault("choice", "skip" if r["status"] == "missing" else "use")
            name = QtW.QLabel(f"<b>{os.path.basename(r['entry']['path'])}</b>"); name.setToolTip(r["entry"]["path"])
            why = QtW.QLabel("not found" if r["status"] == "missing" else "The file has changed since the project was saved.")
            state = QtW.QLabel(""); r["_state"] = state
            loc = QtW.QPushButton("Locate..."); loc.clicked.connect(lambda _=False, r=r: self.locate(r))
            skip = QtW.QPushButton("Skip"); skip.clicked.connect(lambda _=False, r=r: self.set(r, "skip"))
            grid.addWidget(name, i, 0); grid.addWidget(why, i, 1); grid.addWidget(state, i, 2); grid.addWidget(loc, i, 3)
            grid.addWidget(skip, i, 4)
            if r["entry"].get("kind") not in pj.EXTRA_KINDS:  # (pictures, models and clips go with the part that uses them)
                gone = QtW.QPushButton("Remove from project"); gone.clicked.connect(lambda _=False, r=r: self.set(r, "remove"))
                gone.setToolTip("Forget this file: you are not asked for it again once you save the project. The file itself is not touched.")
                grid.addWidget(gone, i, 5)
            if r["status"] == "changed":
                use = QtW.QPushButton("Use it anyway"); use.clicked.connect(lambda _=False, r=r: self.set(r, "use")); grid.addWidget(use, i, 6)
            self.set(r, r["choice"])
        lay.addWidget(QtW.QLabel("Skipped files are left out. Their structures and close-ups stay in the project and come back "
                                 "when you locate the file later."))
        if any(r["entry"].get("kind") not in pj.EXTRA_KINDS for r in problems):
            lay.addWidget(QtW.QLabel("A file you remove from the project is not asked for again once you save. "
                                     "The file itself is not touched."))
        bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); lay.addWidget(bb)

    def set(self, r, choice, path=None):
        r["choice"] = choice
        if path:
            r["located"] = path
        r["_state"].setText({"skip": "will be skipped", "remove": "will be removed", "use": "will be used", "located": f"use {os.path.basename(r.get('located', ''))}"}[choice])

    def locate(self, r):
        old = r["entry"]["path"]
        p, _ = QtW.QFileDialog.getOpenFileName(self, f"Where is {os.path.basename(old)}?", os.path.dirname(old))
        if p:
            self.set(r, "located", p)


class ProjectManager(QtC.QObject):
    """Owns the project of a window: path, saved state, autosave. Hooked into Main by gui.build_gui."""

    def __init__(self, win, files=()):
        super().__init__(win)
        self.win, self.path, self.saved_core, self.extra = win, None, None, {}
        self.disk = None             # the project file's contents as this window opened or saved them (pj.content_mark)
        self._auto_told = False      # that autosaving fails has been said
        self.files = list(files)     # from the command line: loaded once the question about a crash is answered
        self.pending = None          # data, resolved, dirty, autosave (restored from) while a project is being loaded
        self.skipped = None          # data files of the project that were skipped at opening (pj.skipped_files): saved again (E-09)
        self.found_then = ()         # the paths of the files found when it was opened
        self.new_name = None         # the file name to offer when the project must not be saved over its own file
        self.kept = None             # state, spec, info: the project as last shown, while a job runs or nothing can be shown
        self.closed = False          # after a clean exit nothing is autosaved any more
        self.autosave = pj.Autosave(f"{os.getpid()}_{id(self) % 100000}")
        self.last_autosave, self.autosaved_core = 0.0, None
        self.timer = QtC.QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(400); self.timer.timeout.connect(self.refresh)
        self.auto_timer = QtC.QTimer(self); self.auto_timer.setSingleShot(True); self.auto_timer.timeout.connect(self.autosave_now)
        self._menus()
        self.refresh()
        QtC.QTimer.singleShot(0, self, self.startup_checks)

    # ---- menus ----
    def _menus(self):
        mb = self.win.menuBar(); first = mb.actions()[0] if mb.actions() else None
        m = QtW.QMenu("File", mb); mb.insertMenu(first, m) if first else mb.addMenu(m); self.file_menu = m
        self.act_new = m.addAction("New", self.new); self.act_new.setToolTip("Unload everything and start a new project")
        self.act_open = m.addAction("Open project...", self.open_dialog, QtG.QKeySequence.Open)
        self.recent_menu = m.addMenu("Open recent"); self.recent_menu.aboutToShow.connect(self.fill_recent)
        m.addSeparator()
        self.act_save = m.addAction("Save", self.save, QtG.QKeySequence("Ctrl+S"))
        self.act_save_as = m.addAction("Save as...", self.save_as, QtG.QKeySequence("Ctrl+Shift+S"))
        self.act_revert = m.addAction("Revert to saved", self.revert)
        self.act_previous = m.addAction("Go back to the version before...", self.open_previous)  # 2026-12-24
        self.act_previous.setToolTip("Open this project as it was before it was last saved. The file changes only when you save")
        m.addSeparator()
        from . import gui_still
        self.act_picture = m.addAction("Save picture...", lambda: gui_still.save_picture(self.win))
        self.act_sheet = m.addAction("Save contact sheet...", lambda: gui_still.save_sheet(self.win))
        self.act_sheet.setToolTip("One page with a numbered picture of every part, its name and its time: for a supplementary "
                                  "figure or to show someone the movie at a glance")
        self.act_picture.setToolTip("Save the frame at the playhead as a PNG, TIFF or SVG picture, drawn like the movie")
        self.act_merge = m.addAction("Merge layer movies...", lambda: self.win.export.merge_dialog())
        self.act_merge.setToolTip("Lay separate arrow and label movies back over their 3D movie, into one MP4 (no drawing again)")
        from . import gui_blender  # 2026-12-24
        m.addSeparator()
        self.act_blender = m.addAction("Send to Blender...", lambda: gui_blender.send(self.win))
        self.act_blender.setToolTip("The whole movie as a Blender scene: the surfaces, the slices and the camera, moving as they do here")
        self.act_from_blender = m.addAction("Bring back from Blender...", lambda: gui_blender.bring_back(self.win))
        self.act_from_blender.setToolTip("Add a movie, numbered pictures, a camera or objects from Blender to this movie")
        m.addSeparator()
        from . import gui_trparts  # PLAN-3.7 15
        self.act_import_parts = m.addAction("Import parts...", lambda: gui_trparts.import_file(self.win))
        self.act_import_parts.setToolTip("Bring in parts exported from another project (.trparts), after the part under "
                                         "the playhead")
        from .gui_prefs import clear_cache
        self.act_clear_pieces = m.addAction("Remove kept movie pieces...", lambda: clear_cache(self.win))
        self.act_clear_pieces.setToolTip("Remove the kept pieces of earlier movies (Edit ▸ Preferences ▸ Reuse unchanged parts "
                                         "of a movie); your movies are not touched")
        h = mb.addMenu("Help"); self.help_menu = h
        h.addAction("Show log folder", lambda: QtG.QDesktopServices.openUrl(QtC.QUrl.fromLocalFile(pj.logs_dir())))
        a = h.addAction("Performance...", self.show_performance)
        a.setToolTip("Whether the graphics card draws the pictures, memory used, and where the time of a frame goes")

    def show_performance(self):
        from .gui_performance import PerformanceDialog
        d = getattr(self, "_perf", None)
        if d is None:
            d = self._perf = PerformanceDialog(self.win)
        d.refresh(); d.show(); d.raise_()

    def fill_recent(self):
        self.recent_menu.clear()
        for p in self.recent():
            self.recent_menu.addAction(os.path.basename(p), lambda p=p: self.open(p)).setToolTip(p)
        if not self.recent():
            self.recent_menu.addAction("(none yet)").setEnabled(False)

    def recent(self):
        v = self.win.settings.value("recent_projects", []) or []
        return [p for p in ([v] if isinstance(v, str) else list(v)) if p]

    def _add_recent(self, path):
        lst = [path] + [p for p in self.recent() if p != path]
        self.win.settings.setValue("recent_projects", lst[:RECENT])

    # ---- state ----
    @property
    def loaded(self):
        return self.win.spec is not None or self.kept is not None

    def data(self):
        """The project as it is now. While a job changes what is loaded, and while nothing is shown: as last shown."""
        w = self.win; k = self.kept if w.busy or w.spec is None else None
        state = pj.with_skipped(k.state if k is not None else pj.source_state(w.st), self.skipped, self.found_then)
        return pj.make_project(state, w.spec if w.spec is not None else k.spec, self.ui_state(), self.extra)

    def hold(self):
        """A job is about to change what is loaded: keep the project as it is shown now."""
        w = self.win
        if w.spec is not None:
            self.kept = SimpleNamespace(state=pj.source_state(w.st), spec=w.spec, info=w.info)

    def nothing_shown(self):
        """Called by the window when nothing that is loaded can be shown. The movie stays until there is data again, if
        there is work to lose; so does a project that was just opened."""
        p = self.pending
        if p is not None and self.kept is None:
            self.kept = SimpleNamespace(state=pj.saved_state(p.data, p.resolved), spec=pj.project_spec(p.data, p.resolved), info=None)
            self.saved_core = None if p.dirty else self.current_core()
        elif p is None and not self.path and not self.dirty:
            self.kept = self.saved_core = None
        self.refresh()

    def take_kept(self, info):
        """(The kept movie, a note) now that data can be shown again; (None, "") when there is none to go on with."""
        k, self.kept = self.kept, None
        if k is None or self.win.spec is not None or self.pending is not None:
            return None, ""
        if k.info["dims"] == info["dims"] or set(k.spec["classes"]) & set(info["spec"]["classes"]) or not self.path:
            return k, ""
        name = os.path.basename(self.path); self.path = self.saved_core = None  # Save must not replace that project
        return k, f"The new data has nothing in common with {name}. Your movie settings were kept; save them as a new project."

    def restore_step(self, ui):
        """The step that was open, and the Slices view (3.7). Projects before 3.7 name a tab: Presets is in Look, and
        Explore is the Slices view."""
        w = self.win; tab = {"Presets": "Look", "Explore": "Data"}.get(ui.get("tab"), ui.get("tab"))
        for i in range(w.steps.count()):
            if w.steps.tabText(i) == tab and w.steps.isTabVisible(i):
                w.steps.setCurrentIndex(i)
        w.show_slices(bool(ui.get("tab") == "Explore" or ui.get("slices")))

    def ui_state(self):
        w = self.win
        return dict(tab=w.steps.tabText(w.steps.currentIndex()), slices=w.slices_shown(), playhead_frame=int(w.timeline.frame), selected_part=w.selected_part,
                    quality=w.quality_cb.currentIndex(), movie_name=w.name_le.text(), movie_folder=w.folder_le.text(),
                    timeline=w.timeline.canvas.view_state(), coach_closed=sorted(w.coach_closed), steps_seen=sorted(w.steps_seen))

    def current_core(self):
        return pj.core(self.data()) if self.loaded else None

    @property
    def dirty(self):
        return self.loaded and self.current_core() != self.saved_core

    def touch(self):
        """Something may have changed: refresh the title soon and schedule an autosave."""
        self.timer.start()

    def refresh(self):
        name = os.path.basename(self.path) if self.path else "Untitled"
        dirty = self.dirty
        self.win.setWindowTitle("TomoReveal" if not self.loaded and not self.path else f"TomoReveal – {name}{' *' if dirty else ''}")
        self.act_save.setEnabled(self.loaded); self.act_save_as.setEnabled(self.loaded)
        self.act_revert.setEnabled(bool(self.path) and dirty)
        self.act_previous.setEnabled(bool(self.path) and os.path.isfile(pj.previous_path(self.path)))
        if self.loaded and not self.closed:
            c = self.current_core()
            if c != self.autosaved_core and not self.auto_timer.isActive():
                self.auto_timer.start(int(1000 * max(3.0, 30.0 - (time.monotonic() - self.last_autosave))))

    def forget(self):
        """No project: what the window shows next is a new one."""
        self.path, self.extra, self.saved_core, self.pending, self.kept, self.disk = None, {}, None, None, None, None
        self.new_name = self.skipped = None; self.found_then = (); self.refresh()

    def mark_saved(self):
        if self.pending is not None:
            self.pending.dirty = False
        self.saved_core = self.current_core(); self.refresh()

    # ---- autosave ----
    def autosave_now(self):
        """Write the autosave (small JSON, on this thread). Skipped when nothing is loaded. True when it was written."""
        self.auto_timer.stop()
        if not self.loaded or self.closed:
            return False
        try:
            d = self.data(); d["unsaved"] = self.dirty
            self.autosave.write(pj.with_file_facts(d, self.path, fingerprints=False), self.path)
            self.last_autosave, self.autosaved_core = time.monotonic(), pj.core(d); self._auto_told = False
            return True
        except Exception as exc:
            traceback.print_exc()
            if not self._auto_told:  # 2026-12-24: it was only printed; said once, until it works again
                self._auto_told = True
                self.win.say("TomoReveal can't keep its safety copy of your work (" + (getattr(exc, "strerror", None) or str(exc)) +
                             "). Save the project often until this is solved: after a crash there is nothing to restore.", "err")
            return False

    def clean_exit(self):
        self.closed = True; self.auto_timer.stop(); self.timer.stop(); self.autosave.clear()

    def startup_checks(self):
        """Offer to restore work after a crash, mention movies that were interrupted, then load the files of the command line."""
        found = pj.orphaned_autosaves(); choice = None
        if found:
            path, t = found[0]
            when = datetime.datetime.fromtimestamp(t).strftime("%H:%M" if time.time() - t < 20 * 3600 else "%d %B, %H:%M")
            choice = self.ask_restore(when)
            if choice == "restore":
                self.restore(path)
            elif choice == "discard":
                pj.discard_autosave(path)
        self.note_partial_movies()
        if self.files and choice != "restore":
            self.win.load(paths=self.files)

    def note_partial_movies(self):
        folder = self.win.folder_le.text().strip()
        try:
            names = sorted(f[:-len(".partial.json")] for f in os.listdir(folder) if f.endswith(".partial.json"))
        except OSError:
            return
        names = [n for n in names if (read_partial(os.path.join(folder, n + ".mp4")) or {}).get("chunks_done")
                 and not in_use(os.path.join(folder, n + ".mp4"))]  # (another window is making it: not interrupted)
        if names and not self.loaded:
            self.win.say(f"A movie was interrupted: {names[0]}. Load the same data (or restore the project) and press "
                         "Make movie with that name to continue it.")

    def restore(self, path):
        try:
            data = pj.read_project(path)
        except UserError as exc:
            self.win.say(str(exc), "err"); return
        of = data.get("autosave_of")
        if self.open_data(data, of, dirty=True, autosave=path):
            self.disk = pj.content_mark(of) if of else None

    # ---- asking (replaced in tests) ----
    def ask_save(self, what):
        """Save / Don't save / Cancel before `what` ("opening another project", ...): "save", "discard" or "cancel"."""
        box = QtW.QMessageBox(self.win); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Question)
        box.setText(f"Save the changes to {os.path.basename(self.path) if self.path else 'this project'} before {what}?")
        b_save = box.addButton("Save", QtW.QMessageBox.AcceptRole); b_dis = box.addButton("Don't save", QtW.QMessageBox.DestructiveRole)
        box.addButton("Cancel", QtW.QMessageBox.RejectRole); box.exec()
        return "save" if box.clickedButton() is b_save else "discard" if box.clickedButton() is b_dis else "cancel"

    def ask_revert(self):
        """True to go back to the saved version. Saving is not offered: it would overwrite what one goes back to."""
        box = QtW.QMessageBox(self.win); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Question)
        box.setText("Revert to the saved version? Your changes since then are lost.")
        b_back = box.addButton("Revert", QtW.QMessageBox.DestructiveRole); b_no = box.addButton("Cancel", QtW.QMessageBox.RejectRole)
        box.setDefaultButton(b_no); box.setEscapeButton(b_no); box.exec()
        return box.clickedButton() is b_back

    def ask_changed(self):
        """Before Save, when the file is not as this window opened or saved it: "replace", "save_as" or "cancel"."""
        box = QtW.QMessageBox(self.win); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Question)
        box.setText(f"{os.path.basename(self.path)} was changed outside this window since you opened it. Replace those changes with yours?")
        box.setInformativeText("Another TomoReveal window or another person may have saved it. The version there now is kept beside it "
                               "as the one before (File ▸ Go back to the version before...).")
        b_rep = box.addButton("Replace", QtW.QMessageBox.DestructiveRole); b_as = box.addButton("Save as...", QtW.QMessageBox.AcceptRole)
        b_no = box.addButton("Cancel", QtW.QMessageBox.RejectRole)
        box.setDefaultButton(b_as); box.setEscapeButton(b_no); box.exec()
        return "replace" if box.clickedButton() is b_rep else "save_as" if box.clickedButton() is b_as else "cancel"

    def ask_restore(self, when):
        box = QtW.QMessageBox(self.win); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Question)
        box.setText(f"TomoReveal closed unexpectedly at {when}. Restore your work?")
        b_r = box.addButton("Restore", QtW.QMessageBox.AcceptRole); b_d = box.addButton("Discard", QtW.QMessageBox.DestructiveRole)
        box.addButton("Decide later", QtW.QMessageBox.RejectRole); box.exec()
        return "restore" if box.clickedButton() is b_r else "discard" if box.clickedButton() is b_d else "later"

    def ask_flat_size(self, name, need, free, half):
        """Before a flat sheet that may not fit in memory (3.7 3.1.3): "half", "anyway" or "cancel"."""
        from .flat_process import gb
        box = QtW.QMessageBox(self.win); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Question)
        box.setText(f"Make the flat sheet for \"{name}\"?")
        box.setInformativeText(f"It needs about {gb(need)} of memory; {gb(free)} is free now.\n\nAt half size it needs about "
                               f"{gb(half)}: it is made from every second voxel and drawn at full size, so it looks a little coarser.")
        b_half = box.addButton("Make it at half size", QtW.QMessageBox.AcceptRole)
        b_any = box.addButton("Make it anyway", QtW.QMessageBox.DestructiveRole)
        b_no = box.addButton("Cancel", QtW.QMessageBox.RejectRole)
        box.setDefaultButton(b_half); box.setEscapeButton(b_no); box.exec()
        return "half" if box.clickedButton() is b_half else "anyway" if box.clickedButton() is b_any else "cancel"

    def ask_smoother_paths(self, n):
        """True: use the calmer camera path method for the n older path parts (asked once per project)."""
        box = QtW.QMessageBox(self.win); box.setWindowTitle("TomoReveal"); box.setIcon(QtW.QMessageBox.Question)
        box.setText(f"This project has {n} camera path{'s' if n > 1 else ''} made with an older version. Make "
                    f"{'them' if n > 1 else 'it'} smoother?")
        box.setInformativeText("Even speed, gentle starts and stops, and calm flights into and out of the path. The movie "
                               "changes a little; Undo brings back the old path.")
        yes = box.addButton("Make smoother", QtW.QMessageBox.AcceptRole); box.addButton("Keep as it is", QtW.QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is yes

    def ask_relink(self, problems):
        """problems: resolved entries that are missing or changed. Sets r["choice"] (skip / use / located) on each;
        returns False when the user cancels opening."""
        dlg = RelinkDialog(self.win, problems)
        return dlg.exec() == QtW.QDialog.Accepted

    def take_typing(self):
        """What is still being typed (no Enter yet) counts: the focused number box or text field takes its text now."""
        from .gui_numbers import NumberEdit
        from .gui_richtext import RichText
        w = QtW.QApplication.focusWidget(); a = w
        while a is not None and not isinstance(a, RichText):
            a = a.parentWidget()
        if a is not None:  # 2026-12-23: a text box's words (Save said Saved, but the file had the old ones)
            a._done()
        elif isinstance(w, NumberEdit):
            w.apply()
        elif w is not None and w is getattr(self.win, "label_editor", None):  # (typed on the picture itself)
            w.editingFinished.emit()
        while w is not None and not isinstance(w, QtW.QAbstractSpinBox):
            w = w.parentWidget()
        if w is not None:
            w.interpretText()
        self.win.threshold.settle()  # (so does a threshold slider that does not rest yet)

    def confirm_discard(self, what):
        """True when it is fine to drop the current work (saved, or the user chose)."""
        self.take_typing()
        if not self.dirty:
            return True
        c = self.ask_save(what)
        if c == "save":
            return self.save()
        return c == "discard"

    def free(self, what):
        """True when the data may change now. Else it says why not (W-16; ask it before any file window opens)."""
        w = self.win
        if w.gen is None and not w.busy:
            return True
        w.say(f"{'A movie is being made' if w.gen is not None else 'Files are being read'}: {what} when that is finished.", "err")
        return False

    # ---- commands ----
    def new(self):
        self.win.start_over()  # asks about unsaved changes first

    def default_folder(self):
        d = self.win.settings.value("project_dir", "")
        if d and os.path.isdir(d):
            return d
        st = self.win.st
        first = next(iter(list(st.tomo_files) + list(st.sessions) + [s["path"] for s in st.seg_sources]), None)
        return os.path.dirname(first) if first else os.path.expanduser("~")

    def open_dialog(self):
        if not self.free("open a project"):
            return
        p, _ = QtW.QFileDialog.getOpenFileName(self.win, "Open project", self.default_folder(), f"TomoReveal projects (*{pj.EXT});;All files (*)")
        if p:
            self.open(p)

    def save(self):
        self.take_typing()
        if not self.loaded:
            return False
        if not self.path:
            return self.save_as()
        if self.disk is not None and pj.content_mark(self.path) not in (None, self.disk):  # 2026-12-24: the last Save won
            c = self.ask_changed()
            if c != "replace":
                return self.save_as() if c == "save_as" else False
        return self.save_to(self.path)

    def save_as(self):
        self.take_typing()
        if not self.loaded:
            return False
        name = self.new_name or (self.win.name_le.text().strip() or "project").removesuffix("_reveal") + pj.EXT
        p, _ = QtW.QFileDialog.getSaveFileName(self.win, "Save project", os.path.join(self.default_folder(), name),
                                               f"TomoReveal projects (*{pj.EXT})")
        p = with_ending(self.win, p, pj.EXT)
        return self.save_to(p) if p else False

    def save_to(self, path):
        path = os.path.abspath(path); self.win.threshold.settle()
        if self.pending is not None and self.win.spec is not None:  # (2026-12-24: a project still being opened: what the window shows is not it yet)
            self.win.say("The project is still being opened, so it can't be saved yet. Open it again if this stays.", "err"); return False
        try:
            pj.write_atomic(path, pj.with_file_facts(self.data(), path))
        except OSError as exc:
            self.win.say(f"Could not save the project in {os.path.dirname(path)} ({exc.strerror or exc}). Use File ▸ Save as... to save it in another folder.", "err"); return False
        except Exception as exc:  # 2026-12-24: never without a word
            traceback.print_exc()
            self.win.say(f"The project could not be saved ({type(exc).__name__}: {exc}). The details are in the log (Help ▸ Show log folder).", "err"); return False
        self.path, self.disk, self.new_name = path, pj.content_mark(path), None
        self.win.settings.setValue("project_dir", os.path.dirname(path)); self._add_recent(path)
        self.mark_saved(); self.win.say(f"Saved {os.path.basename(path)}.", "ok")
        return True

    def revert(self):
        if self.path and self.free("go back to the saved project") and (not self.dirty or self.ask_revert()):
            self.open(self.path, ask=False)

    def open(self, path, ask=True):
        """Open a project file: ask about unsaved changes, find the data files, then load them."""
        if not self.free("open a project"):
            return False
        if ask and not self.confirm_discard("opening another project"):
            return False
        path = os.path.abspath(path); mark = pj.content_mark(path)
        try:
            data = pj.read_project(path)
        except UserError as exc:
            return self.not_opened(path, str(exc))
        self._add_recent(path)
        if not self.open_data(data, path):
            return False
        self.disk = mark
        return True

    def not_opened(self, path, why):
        """Say that a project can't be opened, and offer the version before its last save (2026-12-24)."""
        name = os.path.basename(path) if path else "The project"
        text = why if name in why and "could not be opened" in why else f"{name} could not be opened: {why}"
        there = bool(path) and os.path.isfile(pj.previous_path(path))
        self.win.say(text + (" An earlier version of it was kept." if there else ""), "err",
                     ("Open the earlier version", lambda: self.open_previous(path)) if there else None, stay=there)
        return False

    def open_previous(self, path=None):
        """The project as it was before its last save (name.tomoreveal.bak), as unsaved work: the file stays until Save,
        which then keeps the version of now as the one before."""
        path = path or self.path
        if not path or self.win.busy or self.win.gen is not None:
            return False
        try:  # (read first: saving now, when asked, puts the version of now in its place)
            data = pj.read_project(pj.previous_path(path))
        except UserError as exc:
            self.win.say(f"The earlier version could not be opened: {exc}", "err"); return False
        if not self.confirm_discard("going back to the version before"):
            return False
        when = str(data.get("saved") or "")[:16].replace("T", " ")
        mark = pj.content_mark(path)
        if not self.open_data(data, path, dirty=True, note=f"This is the earlier version of {os.path.basename(path)}" +
                              (f", saved {when}" if when else "") + ". Save it to keep it."):
            return False
        self.disk = mark
        return True

    def open_data(self, data, path, dirty=False, autosave=None, note=None):
        """Load a project's data. autosave: where it was restored from; that file goes only when ours has taken its place.
        note: what to say once it is shown."""
        if self.win.busy or self.win.gen is not None:
            return False
        try:  # 2026-12-24: settings that can't be used are found out before what is open goes
            from .parts import migrate_spec
            migrate_spec(pj.project_spec(dict(data), []) or {})  # (a copy: what it notes is said once the project is shown)
        except Exception as exc:
            if not isinstance(exc, UserError):
                traceback.print_exc()
            return self.not_opened(path, f"its settings are damaged ({exc})." if isinstance(exc, UserError) else "its settings are damaged.")
        resolved = pj.resolve_sources(data, path)
        problems = [r for r in resolved if r["status"] != "ok"]
        if problems:
            if not self.ask_relink(problems):
                return False
            for r in problems:
                c = r.get("choice", "skip")
                r["path"] = r.get("located") if c == "located" else (r["path"] if c == "use" else None)
        known = {"format", "schema", "app_version", "saved", "sources", "tomogram_source", "tomogram_auto", "segmentation_enabled",
                 "spec", "ui", "autosave_of", "unsaved"}
        w = self.win
        if not any(r.get("path") for r in resolved if r["entry"].get("kind") not in ("image", "model", "clip")):
            w.say("None of the project's data files could be used." if resolved else "The project has no data files.", "err")
            return False
        w.unload()
        self.new_name = None
        xray = bool(data.pop(pj.XRAY_NOTE, False))  # PLAN-looks 1: said once the project is shown
        self.path, self.extra = path, {k: v for k, v in data.items() if k not in known}
        self.pending = SimpleNamespace(data=data, resolved=resolved, dirty=dirty, autosave=autosave, xray=xray, note=note)
        self.found_then = {r["path"] for r in resolved if r.get("path")}
        self.skipped = pj.skipped_files(data, resolved); gone = [r for r in resolved if not r.get("path")]
        self._skipped, self._removed = ([os.path.basename(r["entry"]["path"]) for r in gone if (r.get("choice") == "remove") == yes]
                                        for yes in (False, True))
        w.run_job(lambda log: pj.load_into(w.st, data, resolved, log), "Opening the project: reading the files ...")
        return True

    def after_apply(self, fresh):
        """Called by the window after new data was shown: put the project's settings in place. fresh: a new movie started."""
        if self.skipped is not None:  # (a skipped file that was added again is an ordinary one from now on)
            have = {e["path"] for e in pj.source_state(self.win.st)["sources"]}
            self.skipped["sources"] = [e for e in self.skipped["sources"] if e["path"] not in have]
        if self.pending is None:
            if fresh:
                self.saved_core = self.current_core()  # nothing to save yet
            self.refresh(); return
        p, path = self.pending, self.path
        try:
            self._put_in_place(p)
        except Exception as exc:  # 2026-12-24: a new default movie stood there under the project's name, and Save replaced it
            traceback.print_exc(); log_exception(type(exc), exc, exc.__traceback__)
            self.win.unload()  # (and no project: nothing can be saved over the file)
            self.not_opened(path, "its settings could not be used. The file was not changed; the details are in the log "
                                  "(Help ▸ Show log folder).")

    def _put_in_place(self, p):
        self.pending = None; data = p.data
        w = self.win; sp = pj.project_spec(data, p.resolved)
        if sp:
            from .storyboard import merge_settings
            w.spec = merge_settings(sp, w.info["spec"], same_grid=True); w._sync_thresholds()
        ui = data.get("ui") or {}
        for key, le in (("movie_name", w.name_le), ("movie_folder", w.folder_le)):
            if ui.get(key):
                le.setText(str(ui[key]))
        if isinstance(ui.get("quality"), int) and 0 <= ui["quality"] < w.quality_cb.count():
            w.quality_cb.setCurrentIndex(ui["quality"])
        w.selected_part = ui.get("selected_part") if any(p["id"] == ui.get("selected_part") for p in w.spec["shots"]) else None
        w.coach_closed, w.steps_seen = (set(v) if isinstance(v, list) else set() for v in (ui.get("coach_closed"), ui.get("steps_seen")))
        w.editor.reset_history(); w.build_controls()
        self.restore_step(ui)
        if isinstance(ui.get("playhead_frame"), (int, float)):
            w.req = {"frame": int(ui["playhead_frame"])}
        w.timeline.canvas.pending_view = ui.get("timeline") if isinstance(ui.get("timeline"), dict) else None
        w.schedule(0)
        turned = data.pop(pj.TURNED_MAPS, None)  # P-03
        self.saved_core = None if (p.dirty or p.xray or self._removed or turned) else self.current_core()  # (X-ray replaced: the file differs)
        self.refresh()
        if p.autosave and self.autosave_now():
            pj.discard_autosave(p.autosave)
        name = os.path.basename(self.path) if self.path else "the project"
        msg = p.note or f"Opened {name}." if not p.dirty or p.note else "Your work was restored. Save it to keep it."
        lost = data.pop(pj.LOST_OBJECTS, None)
        if lost:  # (Save must not replace the only file that still has these objects)
            old = os.path.splitext(name)[0]; self.new_name = f"{old} without {', '.join(lost)}{pj.EXT}"
            self.path = self.saved_core = self.disk = None; self.refresh()
        if self._skipped:
            msg += f" Left out: {', '.join(self._skipped)}."
        if self._removed:
            msg += f" Removed from the project: {', '.join(self._removed)}. Save to keep it that way."
        if p.xray:  # not red: nothing failed
            w.say(msg + " X-ray has been removed. This project now uses Soft on black. To change it, open the Look step.",
                  None, ("Open Look", lambda: w.show_step(w.STEP_LOOK)))
        else:
            w.say(msg, "ok")
        if turned:
            w.working.add(map_axes.turned_note(turned))
        if lost:
            w.working.add(f"An older version of TomoReveal made this project, and its single objects in {' and '.join(lost)} can't be found "
                          f"without the file{'s' if len(lost) > 1 else ''}. Your old project is not changed. To get these objects back, "
                          f"open it again when the file{'s are' if len(lost) > 1 else ' is'} there.")
        self.offer_smoother_paths()

    def offer_smoother_paths(self):
        """3.6 (R9): once per project, offer the calmer camera path method for paths made with older versions."""
        from .gui_paths import make_paths_smoother, old_path_parts
        w = self.win; n = len(old_path_parts(w.spec)) if w.spec else 0
        key = "offers/smoother_paths/" + (os.path.abspath(self.path) if self.path else "unsaved").replace("/", "|")
        if not n or w.settings.value(key, False, type=bool):
            return
        w.settings.setValue(key, True)
        if self.ask_smoother_paths(n):
            make_paths_smoother(w.spec); w.editor.commit()
            w.say(f"Made {n} camera path{'s' if n > 1 else ''} smoother. Undo puts {'them' if n > 1 else 'it'} back as before.", "ok")

    def load_failed(self):
        """Reading files failed. A project that was being opened is forgotten, so nothing is saved over it; returns the
        start of the message that says so."""
        if self.pending is None or self.kept is not None:
            return ""
        name = os.path.basename(self.path) if self.path else "The project"
        self.forget()
        return f"{name} could not be opened: "
