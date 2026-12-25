"""Clip parts in the window (PLAN-3.7 Phase 15, R25): + Add part ▸ Video clip…, a clip's settings rows, and
right-click ▸ Export as a clip… (a stretch of this movie's parts as a high-quality MP4 plus a .clip.json note)."""
import os

from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW

from . import clips as C
from .common import UserError
from .gui_theme import DIM
from .gui_widgets import when_set


def ask_file(win, title="Add a video clip"):
    """The movie file to use (tests replace this)."""
    path, _ = QtW.QFileDialog.getOpenFileName(win, title, os.path.expanduser("~"), C.DIALOG_FILTER + ";;All files (*)")
    return path or None


def add(win, after=None):
    """+ Add part ▸ Video clip…: a movie file, as long as the clip, after the part under the playhead (one Undo step)."""
    if win.spec is None:
        return
    import tomoreveal.gui_clips as me
    path = me.ask_file(win)
    if not path:
        return
    try:
        part = C.new_clip(path)
    except UserError as e:
        win.say(str(e), "err"); return
    win.editor.insert(part, after)
    win.say(f"Added the clip {os.path.basename(path)} ({part['seconds']:.1f} s). It plays at its own speed; "
            "this movie's legend, scale bar and captions are hidden over it (Labels row).", "ok")


def describe(path):
    """'name · 1920 × 1080 · 30 fps · 8.0 s', or why it can't be read."""
    try:
        i = C.probe(path)
    except UserError as e:
        return str(e)[0].upper() + str(e)[1:], False
    w, h = i["size"]
    return f"{os.path.basename(path)} · {w} × {h} · {i['fps']:g} fps · {i['duration']:.1f} s", True


def clip_rows(panel, pid, p, form):
    """The settings of a clip part: file, the stretch used, fit or fill, labels, fades."""
    from .gui_cards import THEN
    from .gui_movie import _combo
    from .gui_widgets import flow_row
    win = panel.win
    text, ok = describe(p.get("path") or "")
    info = QtW.QLabel(text); info.setWordWrap(True)
    info.setStyleSheet(DIM if ok else "color: #c62828;")
    info.setToolTip(p.get("path") or "")
    other = QtW.QPushButton("Choose another…")
    other.setToolTip("Use another movie file for this part (from and to are kept where they fit)")

    def choose():
        import tomoreveal.gui_clips as me
        path = me.ask_file(win, "Choose another video clip")
        if not path:
            return
        try:
            i = C.probe(path)
        except UserError as e:
            win.say(str(e), "err"); return
        q = panel.part(pid); dur = i["duration"]
        a = min(C.start_of(q), max(0.0, dur - 0.1)); s = min(float(q.get("seconds") or dur), dur - a)
        panel.set_many(pid, {"path": os.path.abspath(path), "duration": round(dur, 4), "from": round(a, 4), "seconds": round(s, 4)}, rebuild=True)
    other.clicked.connect(choose)
    form.addRow("File", info); form.addRow("", other)

    dur = float(p.get("duration") or 0) or (C.probe(p["path"])["duration"] if ok else 3600.0)
    a0, b0 = C.start_of(p), C.end_of(p)
    fr = QtW.QDoubleSpinBox(); fr.setRange(0, max(0.0, dur - 0.1)); fr.setDecimals(2); fr.setSingleStep(0.5); fr.setSuffix(" s")
    fr.setPrefix("from "); fr.setValue(a0)
    to = QtW.QDoubleSpinBox(); to.setRange(0.1, dur); to.setDecimals(2); to.setSingleStep(0.5); to.setSuffix(" s")
    to.setPrefix("to "); to.setValue(min(b0, dur))
    fr.setToolTip("Where in the clip this part starts (seconds into the file)")
    to.setToolTip("Where in the clip this part ends (seconds into the file). The part is as long as this stretch.")

    def set_from(v):
        q = panel.part(pid)
        if q is None:
            return
        end = C.end_of(q); v = min(float(v), end - 0.1)
        panel.set_many(pid, {"from": round(v, 4), "seconds": round(end - v, 4)})

    def set_to(v):
        q = panel.part(pid)
        if q is None:
            return
        a = C.start_of(q); panel.set_many(pid, {"seconds": round(max(0.1, float(v) - a), 4)})
    when_set(fr, lambda: set_from(fr.value())); when_set(to, lambda: set_to(to.value()))
    form.addRow("Use", flow_row(fr, to))

    fit = _combo(C.FITS, p.get("fit", "fit"), lambda v: panel.set(pid, "fit", v))
    fit.setToolTip("A clip of another shape than the movie: fit shows the whole clip with bands in the background colour; "
                   "fill leaves no bands and cuts off its edges")
    form.addRow("Fit", fit)
    lab = _combo(C.LABELS, p.get("labels", "hide"), lambda v: panel.set(pid, "labels", v))
    lab.setToolTip("This movie's legend, scale bar, slice number and captions over the clip (it usually has its own). "
                   "Arrows and text you add to this part are always shown.")
    form.addRow("Labels", lab)

    fi = QtW.QDoubleSpinBox(); fi.setRange(0, 10); fi.setSingleStep(0.1); fi.setSuffix(" s"); fi.setValue(float(p.get("fade_in", 0.0)))
    fi.setPrefix("fade in "); fi.valueChanged.connect(lambda val: panel.set(pid, "fade_in", float(val)))
    fi.setToolTip("The clip fades in from the background over this time (0: it starts at once)")
    fo = QtW.QDoubleSpinBox(); fo.setRange(0, 10); fo.setSingleStep(0.1); fo.setSuffix(" s"); fo.setValue(float(p.get("fade_out", 0.0)))
    fo.setPrefix("out "); fo.valueChanged.connect(lambda val: panel.set(pid, "fade_out", float(val)))
    fo.setToolTip("The clip fades out at its end over this time")
    then = QtW.QComboBox()
    for t, d in THEN:
        then.addItem(t, d)
    then.setCurrentIndex(max(0, then.findData(p.get("transition_to_next", "cut"))))
    then.activated.connect(lambda j: panel.set(pid, "transition_to_next", then.itemData(j)))
    then.setToolTip("How the clip goes into the next part: a cut, a dissolve, or a fade through black")
    form.addRow("Fades", flow_row(fi, fo, then))
    note = QtW.QLabel("It plays at its own speed. Drag the block's ends on the timeline to use less of it.")
    note.setStyleSheet(DIM); note.setWordWrap(True); form.addRow("", note)


# ---- Export as a clip ----

def ask_export(win, pid):
    """The export dialog: {first, last (part ids), path, quality "movie" / "draft", labels bool} or None (tests replace this)."""
    from .gui_theme import part_icon
    from .parts import part_name
    shots = win.spec["shots"]; ids = [q["id"] for q in shots]
    d = QtW.QDialog(win); d.setWindowTitle("Export as a clip"); form = QtW.QFormLayout(d)
    first, last = QtW.QComboBox(), QtW.QComboBox()
    for i, q in enumerate(shots):
        for cb in (first, last):
            cb.addItem(part_icon(q), f"{i + 1} {part_name(q)}", q["id"])
    i0 = ids.index(pid) if pid in ids else 0
    first.setCurrentIndex(i0); last.setCurrentIndex(i0)
    first.setToolTip("The first part of the clip"); last.setToolTip("The last part of the clip (the parts between are in it too)")
    form.addRow("Parts", _pair(first, QtW.QLabel("to"), last))
    folder = os.path.abspath(os.path.expanduser(win.folder_le.text().strip() or win.st.outdir))
    base = os.path.splitext(win.movie_name())[0] + "_clip.mp4"
    path = QtW.QLineEdit(os.path.join(folder, base)); path.setToolTip("Where the clip is saved (an MP4 file)")
    pick = QtW.QPushButton("Choose..."); pick.setToolTip("Choose the file")

    def choose():
        f, _ = QtW.QFileDialog.getSaveFileName(d, "Export as a clip", path.text(), "MP4 movie (*.mp4)")
        if f:
            path.setText(f if f.lower().endswith(".mp4") else f + ".mp4")
    pick.clicked.connect(choose)
    form.addRow("File", _pair(path, pick))
    qual = QtW.QComboBox(); qual.addItem("as Make movie", "movie"); qual.addItem("draft (fast)", "draft")
    qual.setToolTip("As Make movie: the size and smooth edges chosen there. Draft: half size, quick to make.")
    form.addRow("Quality", qual)
    labels = QtW.QCheckBox("With the labels (legend, scale bar, captions)"); labels.setChecked(True)
    labels.setToolTip("Off: the picture only, with your arrows and text")
    form.addRow("", labels)
    btns = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Cancel); go = btns.addButton("Export", QtW.QDialogButtonBox.AcceptRole)
    go.setToolTip("Make the clip, like a movie (progress and Cancel in the Make movie page)")
    btns.accepted.connect(d.accept); btns.rejected.connect(d.reject); form.addRow(btns)
    if d.exec() != QtW.QDialog.Accepted or not path.text().strip():
        return None
    return dict(first=first.currentData(), last=last.currentData(), path=os.path.abspath(os.path.expanduser(path.text().strip())),
                quality=qual.currentData(), labels=labels.isChecked())


def _pair(*ws):
    from .gui_widgets import flow_row
    return flow_row(*ws)


def clip_spec(win, got):
    """The settings of the clip: only the chosen parts switched on, one MP4 of high quality (near lossless)."""
    from .overlays import NAMES
    spec = win.spec_for(); ids = [q["id"] for q in spec["shots"]]
    a, b = sorted((ids.index(got["first"]), ids.index(got["last"])))
    keep = set(ids[a:b + 1])
    for q in spec["shots"]:
        if q["id"] not in keep:
            q["on"] = False
        elif not got.get("labels", True):
            q["overlays"] = {**(q.get("overlays") or {}), **{n: "hide" for n in NAMES}}
    o = spec["output"]; o["formats"] = ["mp4"]; o["codec"] = "h264"; o["crf"] = 12; o.pop("layers", None)
    if got.get("quality") == "draft":
        w, h = o.get("size") or (1920, 1080); o["size"] = [max(2, int(w) // 4 * 2), max(2, int(h) // 4 * 2)]
    return spec, [q for q in spec["shots"] if q["id"] in keep]


def export(win, pid=None):
    """Right-click ▸ Export as a clip…: made like a movie (progress, Cancel), then the .clip.json note beside it."""
    import tomoreveal.gui_clips as me
    from .gui_render import movie_steps
    win.project.take_typing()
    if win.spec is None or not win.st.can_show or win.gen is not None or win.busy:
        return
    got = me.ask_export(win, pid)
    if not got:
        return
    spec, parts = clip_spec(win, got)
    if not any(q.get("on", True) for q in parts):
        win.say("Those parts are switched off: switch one on to export it.", "err"); return
    path = got["path"]
    if os.path.exists(path) and not win.ask_left_out(f"{os.path.basename(path)} already exists. Replace it?", "Replace"):
        return
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except OSError as exc:
        win.say(f"TomoReveal can't use the folder {os.path.dirname(path)} ({exc.strerror or exc}). Choose another folder.", "err"); return
    from .common import __version__
    from .overlays import voxel_size
    from .parts import part_name
    info = dict(app=__version__, project=os.path.basename(getattr(win.project, "path", None) or "") or "(not saved)",
                parts=[part_name(q) for q in parts], size=list(spec["output"]["size"]), fps=spec["output"].get("fps"),
                voxel_size_A=voxel_size(spec, win.st.ds), labels=bool(got.get("labels", True)))

    made = win.saved_movie_spec

    def saved():  # (a clip is not the movie: Make movie is not done, 2026-12-24)
        win.saved_movie_spec = made; win.sync_guide(); win.done_title.setText("Your clip is saved")
        win.say(f"Clip saved: {os.path.basename(path)}. To use it in another movie, open that one and choose + Add part ▸ Video clip… (Advanced).", "ok")

    def steps():
        yield from movie_steps(win, spec, path)
        if win.job is not None:
            C.write_note(path, info)
            QtC.QTimer.singleShot(0, win, saved)
    win.stop_play(); win.project.autosave_now(); win.export.stop(); win.show_done(False)
    win.show_step(win.STEP_MAKE)
    win.job = None; win.gen = steps(); win._rendering(True)
    win._render_step()
    if win.gen is not None:
        win.render_timer.start()
