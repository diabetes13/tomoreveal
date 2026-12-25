"""File ▸ Send to Blender... and Bring back from Blender... (2026-12-24, blender.py): the movie as a Blender scene, and a
movie, a camera or objects from Blender as parts and models here. While the window is open it looks for what the buttons
in Blender send, and offers to add it."""
import os

from PySide6 import QtCore as QtC, QtWidgets as QtW

from . import blender as BL, blender_script as BS, models as M
from .common import UserError, short_name
from .gui_chimerax import start_program
from .gui_theme import DIM

PROGRAM = "blender/program"  # QSettings: Blender's own file, when it was found by hand
WATCH_MS = 1500


class Ask(QtW.QDialog):
    """Where the files go, whether the slices come along, and Open in Blender / Save the files only."""

    def __init__(self, win, start, has_slice):
        super().__init__(win); self.win = win; self.setWindowTitle("Send to Blender"); self.value = None
        self.program = BL.find_program(win.settings.value(PROGRAM, "", type=str)); v = QtW.QVBoxLayout(self)
        intro = QtW.QLabel("Makes a Blender scene of the whole movie: the surfaces with their colours, the slice, the reveal and "
                           "the camera, moving as they do here. In the 3D view of Blender, press N and open the TomoReveal "
                           "tab to send your work back.")
        intro.setWordWrap(True); intro.setMinimumWidth(440); v.addWidget(intro)
        lost = QtW.QLabel("Not taken along: " + "; ".join(left_out(win)) + "."); lost.setWordWrap(True); lost.setStyleSheet(DIM); v.addWidget(lost); self.lost = lost
        self.slice = QtW.QCheckBox("Tomogram slices"); self.slice.setChecked(has_slice); self.slice.setEnabled(has_slice)
        self.slice.setToolTip("The grey slice, moving through the volume as in the movie"); v.addWidget(self.slice)
        row = QtW.QHBoxLayout(); row.addWidget(QtW.QLabel("Save in")); self.folder = QtW.QLineEdit(start or os.path.expanduser("~"))
        self.folder.setToolTip("A folder of its own for the Blender files is made in here")
        pick = QtW.QPushButton("Choose..."); pick.setToolTip("Choose another folder"); pick.clicked.connect(self._pick)
        row.addWidget(self.folder, 1); row.addWidget(pick); v.addLayout(row)
        self.note = QtW.QLabel(""); self.note.setWordWrap(True); self.note.setStyleSheet(DIM); v.addWidget(self.note)
        bb = QtW.QDialogButtonBox(); v.addWidget(bb)
        self.open_btn = bb.addButton("Open in Blender", QtW.QDialogButtonBox.AcceptRole)
        self.open_btn.setDefault(True); self.open_btn.clicked.connect(lambda: self._done(True))
        save = bb.addButton("Save the files only", QtW.QDialogButtonBox.ActionRole)
        save.setToolTip("Write the files without opening Blender (for another computer, for example)")
        save.clicked.connect(lambda: self._done(False))
        cancel = bb.addButton(QtW.QDialogButtonBox.Cancel); cancel.setToolTip("Close without writing anything")
        bb.rejected.connect(self.reject); self._show_program()

    def _show_program(self):
        self.open_btn.setText("Open in Blender" if self.program else "Find Blender…")
        self.open_btn.setMinimumWidth(self.open_btn.fontMetrics().horizontalAdvance(self.open_btn.text()) + 56)  # (its bold text was cut)
        self.open_btn.setToolTip(f"Write the files and open them in {self.program}" if self.program else
                                 "Blender was not found on this computer: choose its program file")
        self.note.setText("" if self.program else f"Blender was not found on this computer. Choose its program file, or save the files "
                                                  f"and run {BL.SCRIPT} in Blender's Scripting tab.")
        self.note.setVisible(not self.program)

    def _pick(self):
        d = QtW.QFileDialog.getExistingDirectory(self, "Save the Blender files in", self.folder.text())
        if d:
            self.folder.setText(d)

    def _done(self, run):
        if run and not self.program:
            p, _ = QtW.QFileDialog.getOpenFileName(self, "Choose the Blender program")
            if p:
                self.program = p; self.win.settings.setValue(PROGRAM, p); self._show_program()
            return
        self.value = dict(folder=self.folder.text().strip(), slices=self.slice.isChecked(), program=self.program if run else None)
        self.accept()


def left_out(win):
    """What of this movie Blender does not get (blender.left_behind)."""
    spec = win.spec_for()
    return BL.left_behind(spec, win.st.plan_frame(spec, win.here_req())[0])


BUSY = "Not while a movie is made or files are read. Try again when that is done."


def used(win):
    """Whether this computer has sent a movie to Blender: the two menu entries then stay in view without Advanced."""
    return win.settings.value("blender/used", False, type=bool)


def ask(win, start, has_slice):
    """{folder, slices, program (None: only save)} or None (Cancel). Tests replace this."""
    d = Ask(win, start, has_slice)
    return d.value if d.exec() == QtW.QDialog.Accepted else None


def ask_file(win, start):
    """The file to bring back (tests replace this)."""
    path, _ = QtW.QFileDialog.getOpenFileName(win, "Bring back from Blender", start,
                                              "From Blender (*.mp4 *.mov *.mkv *.webm *.avi *.png *.json);;All files (*)")
    return path or None


def launch(exe, path):
    """Open the scene's script in Blender. Tests replace this."""
    return start_program(exe, ["--python", path], os.path.dirname(path))


def _start(win):
    return os.path.expanduser(win.folder_le.text().strip()) if hasattr(win, "folder_le") else ""


def send(win):
    """File ▸ Send to Blender...: ask, write the folder, open it; returns the script's path, or None."""
    import tomoreveal.gui_blender as me
    if win.busy or win.gen is not None:
        win.say(BUSY, "err"); return None
    if win.spec is None or win.st.ds is None or not win.st.can_show:
        win.say("Load data first: Blender gets the movie's surfaces and camera.", "err"); return None
    got = me.ask(win, _start(win), win.st.ds.tomo is not None)
    if not got or not got.get("folder"):
        return None
    win.stop_play(); spec = win.spec_for(); plan = win.st.plan_frame(spec, win.here_req())[0]
    stem = (win.name_le.text().strip() if hasattr(win, "name_le") else "") or "movie"
    stem = short_name("".join(c if c.isalnum() or c in "-_." else "_" for c in os.path.splitext(stem)[0])) or "movie"
    folder = os.path.join(os.path.abspath(os.path.expanduser(got["folder"])), f"{stem}_blender")
    d = QtW.QProgressDialog("Writing the Blender files ...", "Cancel", 0, 100, win); d.setWindowTitle("Send to Blender")
    d.setWindowModality(QtC.Qt.WindowModal); d.setMinimumDuration(500)

    def step(what, i, n):
        d.setMaximum(max(1, n)); d.setValue(i); d.setLabelText(f"{what} ({i + 1} of {n}) ...")
        if d.wasCanceled():
            raise UserError("Cancelled: nothing was sent to Blender.")
    try:
        path, lost = BL.write(folder, spec, win.st.ds, plan, win.st.ren, stem, bool(got.get("slices")), step)
    except UserError as exc:
        win.say(str(exc), None if d.wasCanceled() else "err"); return None
    except OSError as exc:
        win.say(f"The Blender files could not be written in {got['folder']}: {exc.strerror or exc}", "err"); return None
    finally:
        d.close(); d.deleteLater()
    watch(win, folder); win.settings.setValue("blender/used", True); win.levels.apply()
    if got.get("program"):
        if me.launch(got["program"], path):
            win.say("Blender is opening with this movie. In its 3D view press N and open the TomoReveal tab to send your work back.", "ok", stay=True)
        else:
            win.settings.remove(PROGRAM)
            win.say(f"Blender could not be started. The files are in {folder}: run {BL.SCRIPT} in Blender's Scripting tab.", "err")
        return path
    win.say(f"Saved in {folder}. In Blender's Scripting tab, open {BL.SCRIPT} and press the Run button (the triangle). "
            "Keep TomoReveal open: it offers what you send back.", "ok", stay=True)
    return path


# ---- back

def bring_back(win):
    """File ▸ Bring back from Blender...: a movie, one of the numbered pictures, or a file its buttons wrote."""
    import tomoreveal.gui_blender as me
    if win.busy or win.gen is not None:
        win.say(BUSY, "err"); return None
    if win.spec is None:
        win.say("Open a project or load data first.", "err"); return None
    path = me.ask_file(win, getattr(win, "_blender_folder", None) or _start(win))
    return take(win, path) if path else None


def take(win, path, fps=None):
    """Add what `path` holds to the movie (one Undo step); returns the new part's or models' ids."""
    from . import gui_models
    try:
        if os.path.basename(path) == BS.INBOX:
            return take(win, *_named(path))
        end = os.path.splitext(path)[1].lower()
        if os.path.isdir(path) or end == ".png":
            folder = path if os.path.isdir(path) else os.path.dirname(path)
            QtW.QApplication.setOverrideCursor(QtC.Qt.WaitCursor)
            try:
                path = BL.pictures_to_movie(folder, fps or (win.spec.get("output") or {}).get("fps", 30))
            finally:
                QtW.QApplication.restoreOverrideCursor()
        elif end == ".json":
            d = BL.read_back(path)
            if d["what"] == "camera":
                part = BL.camera_part(d, win.st.ds.shape); win.editor.insert(part)
                win.say(f"Added the camera from Blender ({part['seconds']:.1f} s).", "ok"); return part["id"]
            if not gui_models.voxel(win):
                raise UserError("Set the voxel size first (Data step, Scale): objects from Blender come in their true size.")
            made = BL.models_of_back(d, os.path.dirname(os.path.abspath(path)), win.st.ds.shape,
                                      gui_models.voxel(win))
            for m, colour in made:
                win.spec.setdefault("models", []).append(m)
                win.spec.setdefault("classes", {})[M.key_of(m)] = dict(show=True, color=colour, opacity=1.0, name=m["name"])
            win.editor.commit(); n = len(made)
            names = {m["name"] for m, _c in made}; whole = [k for k, c in win.spec["classes"].items() if not k.startswith("model:") and c.get("show", True) and c.get("name") in names]
            win.say(f"Added {n} object{'s' if n != 1 else ''} from Blender. They are in the Models list (Movie step)." + (
                " The original still stands in the same place." if whole else ""), "ok", ("Hide the original", lambda: hide(win, whole)) if whole else None, stay=bool(whole))
            return [m["id"] for m, _c in made]
        from . import clips as C
        part = C.new_clip(path)
    except UserError as exc:
        win.say(str(exc), "err"); return None
    except OSError as exc:
        win.say(f"{os.path.basename(path)} could not be read: {exc.strerror or exc}", "err"); return None
    win.editor.insert(part); win.say(f"Added the movie from Blender ({part['seconds']:.1f} s).", "ok")
    return part["id"]


def hide(win, keys):
    """The structures an object from Blender replaces go out of the movie (their eyes in the Structures step)."""
    for k in keys:
        if win.spec is not None and k in win.spec["classes"]:
            win.spec["classes"][k]["show"] = False
    win.editor.commit(); win.build_controls(); win.schedule(0)


def _named(inbox):
    """(the file or folder the note names, its frames per second)."""
    from .common import read_json
    try:
        d = read_json(inbox); fn = str(d["file"]); fps = float(d.get("fps") or 0) or None
        if os.path.basename(fn) == BS.INBOX:  # (it names itself)
            raise ValueError(fn)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise UserError("What Blender sent could not be read. Send it again from Blender.") from None
    path = os.path.join(os.path.dirname(os.path.abspath(inbox)), os.path.basename(fn))
    if not os.path.exists(path):
        raise UserError(f"{os.path.basename(fn)} is missing. Send it from Blender again.")
    return path, fps


def watch(win, folder):
    """Look for what Blender's buttons send into this folder, while the window is open."""
    t = getattr(win, "_blender_timer", None)
    if t is None:
        t = win._blender_timer = QtC.QTimer(win); t.setInterval(WATCH_MS); t.timeout.connect(lambda: look(win))
    win._blender_folder = folder; win._blender_seen = _mark(folder); t.start()


def _mark(folder):
    try:
        st = os.stat(os.path.join(folder, BS.INBOX)); return st.st_size, st.st_mtime_ns
    except OSError:
        return None


OFFER = {"camera": ("The camera from Blender is ready.", "Add it to the movie"), "objects": ("The objects from Blender are ready.", "Add them"),
         "movie": ("Your movie from Blender is ready.", "Add it to the movie"), "pictures": ("The pictures from Blender are ready.", "Add them as a movie")}


def look(win):
    """Offer what was sent since the last look."""
    folder = getattr(win, "_blender_folder", None); now = _mark(folder) if folder else None
    if now is None or now == win._blender_seen or win.gen is not None or win.busy or win.spec is None:
        return
    win._blender_seen = now; inbox = os.path.join(folder, BS.INBOX)
    from .common import read_json
    try:
        what = str(read_json(inbox).get("what")); path, fps = _named(inbox)
    except (OSError, ValueError, AttributeError, RecursionError):
        win.say("What Blender sent could not be read. Send it again from Blender.", "err"); return
    except UserError as exc:
        win.say(str(exc), "err"); return
    text, button = OFFER.get(what, OFFER["movie"])  # (the file itself is remembered: the next note replaces this one)
    win.say(text, "ok", (button, lambda: take(win, path, fps) if win.spec is not None else None), stay=True)  # (the user still looks at Blender)
