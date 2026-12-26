"""Continue in ChimeraX… (2026-12-18): the picture at the playhead as a ChimeraX scene (chimerax.py), so a movie recorded
there starts where TomoReveal's picture is, and comes back as a clip. 2026-12-23 (the user: "make it better, refined"):
one dialog that also opens ChimeraX, the picture as it is drawn (cuts, colours, forms, the slice), and the recorded clip
offered for the movie as soon as ChimeraX has saved it."""
import os

import numpy as np
from PySide6 import QtCore as QtC, QtWidgets as QtW

from . import camera, chimerax as CX, parts, storyboard as sb
from .common import UserError, short_name
from .gui_theme import DIM
from .overlays import voxel_size

PROGRAM = "chimerax/program"  # QSettings: ChimeraX's own file, when it was found by hand
WATCH_MS = 1500


class Ask(QtW.QDialog):
    """What to bring over, where the files go, and Open in ChimeraX / Save the files only."""

    def __init__(self, win, has, start):
        super().__init__(win); self.win = win; self.setWindowTitle("Continue in ChimeraX"); self.value = None
        self.program = CX.find_program(win.settings.value(PROGRAM, "", type=str))
        v = QtW.QVBoxLayout(self)
        intro = QtW.QLabel("Opens this picture in ChimeraX, seen from the same place. Change and record what you like "
                           "there with the buttons of its TomoReveal panel; TomoReveal then offers to add the clip.")
        intro.setWordWrap(True); intro.setMinimumWidth(420); v.addWidget(intro)
        self.boxes = {}
        for key, text, tip in (("models", "Models", "The models this picture shows, each in its own form and colours"),
                               ("structures", "Segmentation", "The surfaces of the structures this picture shows"),
                               ("slice", "Tomogram slice", "The grey slice this picture shows"),
                               ("cut", "Cut as in the picture", "The structures end where the slice, the clip box and the cuts end "
                                "them here. Off: the whole structures")):
            b = QtW.QCheckBox(text); b.setToolTip(tip); b.setEnabled(bool(has.get(key)))
            b.setChecked(bool(has.get("shown" if key in ("structures", "cut") else key)))  # (as the picture shows it)
            v.addWidget(b); self.boxes[key] = b
        self.boxes["cut"].setEnabled(bool(has.get("shown")))
        self.boxes["structures"].toggled.connect(lambda on: self.boxes["cut"].setEnabled(on and bool(has.get("shown"))))
        row = QtW.QHBoxLayout(); row.addWidget(QtW.QLabel("Save in")); self.folder = QtW.QLineEdit(start or os.path.expanduser("~"))
        self.folder.setToolTip("The folder for the ChimeraX files and the clip you record (a folder of their own is made in it)")
        pick = QtW.QPushButton("Choose..."); pick.setToolTip("Choose another folder"); pick.clicked.connect(self._pick)
        row.addWidget(self.folder, 1); row.addWidget(pick); v.addLayout(row)
        self.note = QtW.QLabel(""); self.note.setWordWrap(True); self.note.setStyleSheet(DIM); v.addWidget(self.note)
        bb = QtW.QDialogButtonBox(); v.addWidget(bb)
        self.open_btn = bb.addButton("Open in ChimeraX", QtW.QDialogButtonBox.AcceptRole)
        self.open_btn.setDefault(True); self.open_btn.clicked.connect(lambda: self._done(True))
        save = bb.addButton("Save the files only", QtW.QDialogButtonBox.ActionRole)
        save.setToolTip("Write the files without opening ChimeraX (for another computer, for example)")
        save.clicked.connect(lambda: self._done(False))
        cancel = bb.addButton(QtW.QDialogButtonBox.Cancel); cancel.setToolTip("Close without writing anything")
        bb.rejected.connect(self.reject); self._show_program()

    def _show_program(self):
        self.open_btn.setText("Open in ChimeraX" if self.program else "Find ChimeraX…")
        self.open_btn.setMinimumWidth(self.open_btn.fontMetrics().horizontalAdvance(self.open_btn.text()) + 56)  # (its bold text was cut)
        self.open_btn.setToolTip(f"Write the files and open them in {self.program}" if self.program else
                                 "ChimeraX was not found on this computer: choose its program file")
        self.note.setText("" if self.program else "ChimeraX was not found on this computer. Choose its program file, or save "
                                                  "the files and open continue.cxc in ChimeraX.")
        self.note.setVisible(not self.program)

    def _pick(self):
        d = QtW.QFileDialog.getExistingDirectory(self, "Save the ChimeraX files in", self.folder.text())
        if d:
            self.folder.setText(d)

    def _done(self, run):
        if run and not self.program:
            p, _ = QtW.QFileDialog.getOpenFileName(self, "Choose the ChimeraX program")
            if p:
                self.program = p; self.win.settings.setValue(PROGRAM, p); self._show_program()
            return
        self.value = dict({k: b.isChecked() for k, b in self.boxes.items()}, folder=self.folder.text().strip(),
                          program=self.program if run else None)
        self.accept()


def ask(win, has, start):
    """{models, structures, slice, cut (True / False), folder, program (None: only save)} or None (Cancel). has: which
    this picture shows (structures: there are some to bring, even if a slide has not shown them yet; shown: it does). Tests replace this."""
    d = Ask(win, has, start)
    return d.value if d.exec() == QtW.QDialog.Accepted else None


def launch(exe, path):
    """Open the command file in ChimeraX. Tests replace this."""
    return start_program(exe, [path], os.path.dirname(path))


def start_program(exe, args, folder):
    """Start a program of its own (it stays open when TomoReveal closes), without the settings of TomoReveal's own
    Python, which would break the other program's."""
    env = QtC.QProcessEnvironment.systemEnvironment()
    for k in list(env.keys()):
        if k.startswith(("PYTHON", "QT_", "CONDA", "PYVISTA", "VTK")) or k in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "LD_PRELOAD"):
            env.remove(k)
    p = QtC.QProcess(); p.setProcessEnvironment(env); p.setProgram(exe); p.setArguments(list(args))
    p.setWorkingDirectory(folder); p.setStandardOutputFile(QtC.QProcess.nullDevice())
    p.setStandardErrorFile(QtC.QProcess.nullDevice())
    got = p.startDetached()
    return bool(got[0] if isinstance(got, tuple) else got)


def frame_for(win, pid=None):
    """The plan frame to continue from: the playhead's, or (pid outside it) part pid's last picture."""
    plan = win.editor.plan
    if plan is None or not plan.frames:
        return None
    i = min(max(0, win.frame), len(plan.frames) - 1)
    if pid is not None and plan.frames[i].get("part") != pid:
        idx = [j for j, f in enumerate(plan.frames) if f.get("part") == pid and f.get("phase") in ("main", "pause")]
        if idx:
            i = idx[-1]
    return plan.frames[i]


def drawn(win, frame):
    """The frame drawn once, small, so that its surfaces can be read back. A surface that takes long to make (a flat
    sheet not made yet) is not waited for: its usual one stands in, as in the preview."""
    ren = win.st.ren; keep = ren.rough
    try:
        ren.rough = None; w, h = win.st._psize(win.spec_for())
        ren.draw(frame, win.spec_for(), (w // 2, h // 2), aa="off", annotate=False)
    finally:
        ren.rough = keep


def cut_mesh(act, mesh):
    """The part of a surface the picture shows: its actor's own clipping planes applied, and where it was moved to."""
    import pyvista as pv
    import vtk
    out = mesh; planes = act.GetMapper().GetClippingPlanes(); M = act.GetUserMatrix()
    if M is not None:
        T = np.array([[M.GetElement(i, j) for j in range(4)] for i in range(4)]); out = mesh.copy()
        out.points = np.asarray(mesh.points, float) @ T[:3, :3].T + T[:3, 3]
    for i in range(planes.GetNumberOfItems() if planes is not None else 0):
        pl = planes.GetItem(i); d = (np.asarray(out.points, float) - pl.GetOrigin()) @ np.asarray(pl.GetNormal())
        if not len(d) or d.min() >= 0:
            continue
        if d.max() <= 0:
            return None
        f = vtk.vtkClipPolyData(); f.SetInputData(out); f.SetClipFunction(pl); f.Update(); out = pv.wrap(f.GetOutput())
    return out if out.n_cells else None


def _hex(c):
    return "#" + "".join(f"{int(round(255 * min(1.0, max(0.0, float(v))))):02x}" for v in c)


def structures_in(win, frame, cut=True):
    """[(name, colour, opacity, surface in grid voxels)] of the structures this frame shows (models are opened from
    their own files), in the colours the look draws them. After drawn(win, frame). cut: as the slice, the clip box and
    the cuts leave them; else whole."""
    spec, ds, ren = win.spec, win.st.ds, win.st.ren; out = []
    for k, mesh in ds.meshes.items():
        c = ds.classes.get(k) or {}; act = ren.actors.get(k)
        if c.get("kind") == "model" or c.get("background") or mesh is None or act is None:
            continue
        cs = parts.class_spec(spec, ds, k); name = cs.get("name") or c.get("name") or "structure"
        op = float(cs.get("opacity", 1.0) if isinstance(cs.get("opacity", 1.0), (int, float)) else 1.0)
        w = CX.share_shown(spec, ds, frame, k)
        if act.GetVisibility():  # (glass membranes, a look's own see-through)
            op = min(1.0, float(act.GetProperty().GetOpacity()) / w) if w else op
        colour = _hex(act.GetProperty().GetColor())

        def seen(a, m):
            return cut_mesh(a, m) if cut and m is not None and m.n_cells else m
        if w:
            out.append((name, colour, op * w, seen(act, getattr(act, "_shown_mesh", None) or mesh if cut else mesh)))
        own, look = [], None  # (its objects in focus, on top of it: one surface together)
        for o in [] if w >= 0.999 else CX.focus_objects(ds, frame, k):
            a = ren.comp_actors.get((k, o))
            m = getattr(a, "_shown_mesh", None) if a is not None and cut else ds.comp_mesh(k, o)
            if m is not None and m.n_cells and CX.share_shown(spec, ds, frame, k, o):
                m = seen(a if a is not None else act, m); look = look or (a if a is not None else act)
                if m is not None and m.n_cells:
                    own.append(m)
        if own:
            import pyvista as pv
            out.append((name, _hex(look.GetProperty().GetColor()), op, own[0] if len(own) == 1 else pv.merge(own)))
    return [x for x in out if x[3] is not None and x[3].n_cells]


def continue_in(win, pid=None):
    """Ask what to bring, write the ChimeraX files for the picture at the playhead (or part pid's last picture), open
    them there and wait for the clip; returns the command file's path, or None."""
    if win.spec is None or win.st.ds is None or win.st.ren is None or not win.nav.ready():
        return None
    f = frame_for(win, pid)
    if f is None or f.get("card"):
        win.say("Put the playhead on a part that shows the tomogram or a model (not a card or a clip) first.", "err")
        return None
    ds = win.st.ds; pid = pid or f.get("part"); out = win.spec.get("output") or {}; w, h = out.get("size", [1920, 1080])
    st = win.spec.get("style") or {}; fr = sb.Framer(ds.shape, w / h, float(st.get("fov", 30)), bool(st.get("ortho", False)))
    cam = camera.pose_camera(fr, f["pose"])
    if voxel_size(win.spec, ds) is None:
        win.say(CX.NO_VOXEL_SIZE, "err"); return None
    QtW.QApplication.setOverrideCursor(QtC.Qt.WaitCursor)
    try:
        drawn(win, f); shown = structures_in(win, f, cut=True); whole = structures_in(win, f, cut=False)
        has = dict(models=bool(CX.scene_of(win.spec, ds, f)[1]), structures=bool(whole), shown=bool(shown),
                   slice=bool(win.st.ren.slice_visible()) and CX.slice_picture(win.spec, ds, f) is not None)
    finally:
        QtW.QApplication.restoreOverrideCursor(); win.schedule(0)
    if not (has["models"] or has["structures"] or has["slice"]):
        win.say("This picture shows no structure or model to bring into ChimeraX. Put the playhead where one shows first.", "err")
        return None
    start = os.path.expanduser(win.folder_le.text().strip()) if hasattr(win, "folder_le") else ""
    got = ask(win, has, start)
    if not got or not got.get("folder"):
        return None
    stem = (win.name_le.text().strip() if hasattr(win, "name_le") else "") or "movie"
    stem = short_name("".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in os.path.splitext(stem)[0])) or "movie"
    sub = os.path.join(os.path.abspath(os.path.expanduser(got["folder"])), f"{stem}_chimerax"); clip = CX.clip_file(sub)
    QtW.QApplication.setOverrideCursor(QtC.Qt.WaitCursor)
    try:
        path = CX.write(sub, win.spec, ds, f, cam, (w, h), (shown if got.get("cut") else whole) if got.get("structures") else [],
                        name=stem, clip=clip, models=bool(got.get("models")), with_slice=bool(got.get("slice")))
    except UserError as exc:
        win.say(str(exc), "err"); return None
    except OSError as exc:
        win.say(f"The ChimeraX files could not be written in {got['folder']}: {exc.strerror or exc}", "err")
        return None
    finally:
        QtW.QApplication.restoreOverrideCursor()
    win._chimerax_last = path; watch(win, clip, pid)
    cmd = f"open {CX._quote(path)}"

    def copy():
        QtW.QApplication.clipboard().setText(cmd); win.say("Copied. Paste it into ChimeraX's command line.", "ok")
    if got.get("program"):
        if launch(got["program"], path):
            win.say("ChimeraX is opening with this picture. Record with the buttons of its TomoReveal panel; the clip is "
                    "then offered here.", "ok")
        else:
            win.settings.remove(PROGRAM)
            win.say(f"ChimeraX could not be started. The files are in {sub}: open {CX.CXC} in ChimeraX.", "err", ("Copy the open command", copy))
        return path
    win.say(f"Saved {CX.CXC} in {sub}. Open it in ChimeraX: the same view, with buttons to record a clip. Keep TomoReveal open: it offers the clip when it is saved.", "ok",
            ("Copy the open command", copy))
    return path


# ---- the clip coming back

def watch(win, clip, pid):
    """Look for the clip ChimeraX saves (while this window is open); when it is whole, offer to add it."""
    t = getattr(win, "_chimerax_timer", None)
    if t is None:
        t = win._chimerax_timer = QtC.QTimer(win); t.setInterval(WATCH_MS); t.timeout.connect(lambda: look(win))
    win._chimerax_clip = dict(path=clip, pid=pid, size=-1, seen=None); t.start()


def look(win):
    """One look at the clip file: offered once it has stopped growing and can be read (again when it is recorded again)."""
    w = getattr(win, "_chimerax_clip", None)
    if w is None:
        return
    try:
        st = os.stat(w["path"]); now = (st.st_size, st.st_mtime)
    except OSError:
        return
    if now == w["seen"] or win.gen is not None or win.busy:
        return
    if now != w["size"]:
        w["size"] = now; return
    from . import clips as C
    try:
        info = C.probe(w["path"])
    except UserError:
        return  # (still being written)
    w["seen"] = now; path, pid = w["path"], w["pid"]
    if any(p.get("type") == "clip" and p.get("path") == path for p in (win.spec or {}).get("shots") or []):
        win.schedule(0); win.say("The clip from ChimeraX was recorded again; the movie uses the new one.", "ok"); return

    def add():
        if win.spec is None:
            return
        try:
            part = C.new_clip(path)
        except UserError as e:
            win.say(str(e), "err"); return
        there = any(p["id"] == pid for p in win.spec["shots"])
        win.editor.insert(part, pid if there else None)
        win.say(f"Added the ChimeraX clip ({part['seconds']:.1f} s)" + (" after the part it was made from." if there else "."), "ok")
    win.say(f"Your ChimeraX clip is ready ({info['duration']:.1f} s).", "ok", ("Add it to the movie", add))
