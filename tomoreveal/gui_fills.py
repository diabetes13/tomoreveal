"""Fills in the window (PLAN-looks 10.6): the Fills list under the structures (Structures step), a fill's settings in
the inspector (page "fill"), "Fill the inside of..." with its count, "Show how each was filled", and the Fill tool:
clicks and closing lines on a fresh scene seen from above. The model and the computations are fills.py; drawing is
render_fills.py. Every change is one Undo step (MovieEditor.commit). Fills are never made on the main thread: missing
masks are made in a thread (`make_pending`, through gui_background) and the picture is drawn again."""
import json
import traceback

import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import fills as F
from .gui_clicks import Mode
from .gui_theme import DIM
from .gui_widgets import flow_row, when_set
from .object_numbers import named, names_in

HOW = (("auto", "Automatic"), ("closed", "Closed shapes (in 3D)"), ("slices", "Holes in each slice"),
       ("bridge", "Small gaps bridged"), ("surrounded", "Mostly surrounded"),
       ("ends", "Open: closed where it ends"))
HOW_TIPS = ("Automatic: for each object, the first way that works, in the order of this list.\n"
            "Closed shapes: the inside of objects closed all round in 3D.\n"
            "Holes in each slice: holes closed in each slice (a vesicle cut open at the top and bottom of the lamella).\n"
            "Small gaps bridged: as each slice, after closing gaps up to the size below.\n"
            "Mostly surrounded: space with the object round it in almost every direction (open C-shapes).\n"
            "Open: closed where it ends: a wall that runs out of the picture (a cell's membrane), closed by straight lines "
            "where the segmentation ends.")
IN_3D = (("cloud", "Soft cloud"), ("cut", "Only where cut open"), ("always", "Always"))
CLOUD_TIP = ("Soft cloud: a see-through cloud in 3D, denser where there is more of it; the structures inside it stay "
             "readable.")
ALWAYS_TIP = "The fill is drawn as a solid shape in 3D. It may hide the structures around it."
CUT_TIP = ("Only where cut open: the fill shows as a flat face where the slice, a cut with faces or a cross-section "
           "crosses it; never as a solid shape.")
# the key of "Show how each was filled": design tokens, never structure colours (and each method named in the key)
METHOD_TOKENS = {"closed": "part-slide", "slices": "part-overview", "bridge": "part-path", "surrounded": "part-closeup",
                 "ends": "part-card",
                 None: "outline-variant"}
LEAK_GAP_NM = 30.0  # "Close gaps up to 30 nm" after a leak
BETWEEN_MSG = "Click the first of the two objects to fill between."


def fill_of(win, fid):
    return F.find(win.spec or {}, fid) if fid else None


def select_fill(win, fid):
    win.selected_fill = fid; win._insp_last = "fill"
    if fid is not None and win.steps.currentIndex() != win.STEP_STRUCTURES:
        win.show_step(win.STEP_STRUCTURES)
    win.inspector.sync(); win.fills_panel.sync(); win.fill_settings.fill(fid, force=True)


def ask_colour(win, start):
    """A colour from the colour dialog ("#rrggbb"), or None. Tests replace this."""
    c = QtW.QColorDialog.getColor(QtG.QColor(start or "#ffffff"), win, "Colour of the fill")
    return c.name() if c.isValid() else None


# ---- making fills in a thread

def clear_layout(lay):
    """Empty a page whose own buttons rebuild it (Delete this fill, a row's colour): the old rows are hidden at once and
    stay in the page until Qt deletes them after the click. setParent(None) handed them to Python, which freed the
    clicked button while its click still ran: the user's crash in the next walk over the widgets (2026-12-21)."""
    while lay.count():
        item = lay.takeAt(0); w = item.widget(); sub = item.layout()
        if w is not None:
            w.hide(); w.deleteLater()
        elif sub is not None:
            clear_layout(sub); sub.deleteLater()


def frozen(win):
    """The data as they are now, for work in the thread (a flip replaces them meanwhile)."""
    return win.st.ds.frozen()


def keep_facts(win, ds):
    """What the work found out about the voxels (what is occupied) is kept for the next fill, while the data are the same."""
    now = win.st.ds
    if now is not None and now.classes is ds.classes and getattr(ds, "_fill_occ", None) is not None:
        now._fill_occ = ds._fill_occ


def wait(win):
    """Tests: wait for the fills being made and deliver them."""
    win.background.wait("fill")


def _sentence(text):
    return text[:1].upper() + text[1:] + "."


def make_pending(win):
    """Make the masks the last picture asked for (ren.fills_pending), then draw again. One such job waits at most: it takes
    what is wanted when it starts."""
    ren, bg = win.st.ren, win.background; now = bg.now.get("fill")
    if ren is None or not set(getattr(ren, "fills_pending", None) or {}) - set(getattr(now, "keys", None) or ()) \
            or any(j.keys is not None for j in bg.waiting.get("fill", ())):
        return
    jobs = {}; held = {}

    def prepare():
        r = win.st.ren; jobs.update(getattr(r, "fills_pending", None) or {})
        if r is None or not jobs:
            return None
        job.keys = tuple(jobs); spec = json.loads(json.dumps(win.spec)); ds = held["ds"] = frozen(win)
        bg.mark(job, sorted({q for q, _n in named({"fills": list(jobs.values())})}))

        def work(cancelled):
            out = {}  # key -> (mask or None, why not)
            for key, f in jobs.items():
                try:
                    if cancelled():
                        out[key] = (None, F.NOT_MADE); continue
                    m, rep = F.compute(spec, ds, f, cancelled)
                    out[key] = (m, _sentence(rep["skipped"]) if rep.get("skipped") in (F.OBJECT_GONE, F.NONE_THERE) else None)
                except F.UserError as exc:
                    out[key] = (None, F.NOT_MADE if cancelled() else str(exc))
                except MemoryError:
                    out[key] = (None, "The computer ran out of memory. Close other programs, or set 'Open at' to half size (Data step).")
                except Exception as exc:  # noqa: BLE001 (this fill is left out; the others go on)
                    traceback.print_exc()
                    out[key] = (None, f"Something unexpected went wrong ({type(exc).__name__}). Delete it and add it again.")
            return out
        return work

    def dropped():  # (what is still wanted is asked for again by the next picture)
        for key in jobs:
            (getattr(win.st.ren, "fills_pending", None) or {}).pop(key, None)

    def then(res):
        r = win.st.ren
        if isinstance(res, Exception) or r is None:
            return dropped()
        keep_facts(win, held["ds"]); lost, stopped = [], []
        for key, (m, why) in res.items():  # (one that can't be made is kept as None: not asked for again and again)
            r.put_fill(key, m, why)
            if why:
                (stopped if why == F.NOT_MADE else lost).append((jobs[key], why))
        told = names_in(win.spec or {}, getattr(win, "_gone_said", []))  # (the message about this size has named them already)
        lost = [(f, why) for f, why in lost if ("fill", f.get("id")) not in told]
        if lost:
            f, why = lost[0]; more = len(lost) - 1
            win.say(f"\"{f.get('name') or 'Fill'}\" isn't drawn. {why}"
                    + (f" {more} other fill{'s are' if more > 1 else ' is'} left out too (see their settings)." if more else ""), "err")
        elif stopped:
            n = len(stopped)
            win.say((f"\"{stopped[0][0].get('name') or 'Fill'}\" is" if n == 1 else f"{n} fills are")
                    + " not made, so the preview leaves " + ("it" if n == 1 else "them") + " out. A movie still makes "
                    + ("it." if n == 1 else "them."), None, ("Make them", lambda: make_stopped(win)))
        if any(g["id"] == win.selected_fill for g, _w in lost + stopped):
            win.fill_settings.fill(win.selected_fill, force=True)
        win.fills_panel.sync(); win.schedule(0)
    from .gui_background import Job
    job = Job("fill", prepare, then, line="Making the fills ...", dropped=dropped); job.keys = ()
    bg.put(job)


def stopped(win, f):
    """Whether Cancel stopped this fill, so it is not made."""
    r = win.st.ren
    return bool(r is not None and win.st.ds is not None and getattr(r, "fills_stopped", None)
                and F.key_of(win.spec, win.st.ds, f) in r.fills_stopped)


def make_stopped(win):
    """Make the fills that Cancel stopped."""
    if win.st.ren is not None:
        win.st.ren.restart_fills(); win.fills_panel.sync(); win.schedule(0)
        if win.selected_fill is not None:
            win.fill_settings.fill(win.selected_fill, force=True)


def compute_now(win, build, then, line, names=()):
    """Compute the fill that build() gives when its turn comes (settings; None: no longer needed), in the thread. Then
    then(f, mask, report), or then(f, None, exception)."""
    held = {}

    def prepare():
        f = held["f"] = build()
        if f is None:
            return None
        spec = held["spec"] = json.loads(json.dumps(win.spec)); ds = held["ds"] = frozen(win)
        return lambda cancelled: F.compute(spec, ds, f, cancelled)

    def done(res):
        keep_facts(win, held["ds"])
        if win.st.ren is not None and not isinstance(res, Exception) and res[0] is not None:  # (the picture need not make it
            win.st.ren.put_fill(F.key_of(held["spec"], held["ds"], held["f"]), res[0])      # again, which wiped the message)
        then(held["f"], None, res) if isinstance(res, Exception) else then(held["f"], *res)
    return win.background.ask("fill", prepare, done, said="The fill", line=line, names=names)


# ---- adding

def _commit_new(win, f, said):
    win.spec.setdefault("fills", []).append(f)
    win.editor.commit(); select_fill(win, f["id"]); win.say(said, "ok")


def ask_inside(win, choices, start):
    """'Fill the inside of...': {"keys": [...], "method": ...} or None. choices: [(key, name)], start: keys ticked.
    Tests replace this."""
    d = InsideDialog(win, choices, start)
    return d.result_value if d.exec() == QtW.QDialog.Accepted else None


def add_inside(win):
    w = win
    if w.spec is None or w.st.ds is None or not w.st.ds.has_seg():
        w.say("Load a segmentation first (Data step).", "err"); return
    choices = [(c["key"], w.spec["classes"].get(c["key"], {}).get("name", c["name"])) for c in w.st.ds.classes.values()
               if not c.get("background") and c.get("kind") != "model" and c["key"] not in (w.spec.get("removed") or [])]
    start = [k for k, n in choices if F.vesicle_like(n)] or [k for k, _n in choices if k == getattr(w, "selected_structure", None)]
    got = ask_inside(w, choices, start)
    if not got or not got.get("keys"):
        return
    names = dict(choices); made = []
    for k in got["keys"]:
        made.append(F.new_fill({"kind": "inside", "structures": [k], "objects": "all"}, name=f"Inside {names.get(k, k)}",
                               method=got.get("method", "auto"), bridge_nm=float(got.get("bridge_nm", 16.0))))
    w.spec.setdefault("fills", []).extend(made); w.editor.commit(); select_fill(w, made[-1]["id"])
    n = got.get("count")
    w.say((f"Filled {n}." if n else "Filling ...") + " Each is a soft see-through cloud; its opacity, colour and how it shows "
          "are in its settings.", "ok")


def add_one(win, key):
    """Fill inside, on a structure's own menu and page: no questions; how it was filled is said when it is done."""
    if win.spec is None or win.st.ds is None or key not in (win.spec.get("classes") or {}):
        return

    def filled():
        return next((f for f in F.fills_of(win.spec) if f["source"].get("kind") == "inside" and f["source"].get("structures") == [key]), None)
    old = filled()
    if old is not None:
        select_fill(win, old["id"]); win.say("The inside of this structure is filled already: here are its settings.", "ok"); return
    name = win.spec["classes"][key].get("name", key)
    f = F.new_fill({"kind": "inside", "structures": [key], "objects": "all"}, name=f"Inside {name}")

    def then(f, mask, rep):
        if isinstance(rep, Exception):
            win.say(str(rep) if isinstance(rep, F.UserError) else f"The fill could not be made: {rep}", "err"); return
        if mask is None or not mask.any():
            win.say(f"No inside was found in {name}: it has no closed or enclosing shape. Click in the space you want "
                    "filled instead.", "err", ("Click where to fill", lambda: win.clicks.start(FillClick()))); return
        _commit_new(win, f, f"{F.summary(rep)}. Its colour and strength are in its settings.")
    compute_now(win, lambda: f if filled() is None else None, then, f"Filling the inside of {name} ...")


def add_whole(win):
    w = win
    if w.spec is None or w.st.ds is None:
        return
    nz = w.st.ds.shape[0]; zr = w.spec.get("z_range") or [0, nz - 1]
    f = F.new_fill({"kind": "drawn", "polygon": "all", "z": [int(zr[0]), int(zr[1])]}, name="Whole segmented area",
                   colour="#ece6da")
    _commit_new(w, f, "Added the whole segmented area, as a soft see-through cloud.")


def add_around(win):
    """The space around the structures as a soft cloud (2026-12-21, like easymode): a background label when there is one, else the free
    space; the insides of vesicles and organelles left out."""
    w = win
    if w.spec is None or w.st.ds is None:
        return
    if not w.st.ds.has_seg():
        w.say("Load a segmentation first (Data step).", "err"); return
    f = F.new_around(w.spec, w.st.ds)
    frm = f["source"]["from"]
    where = (f"from the label \"{(w.spec['classes'].get(frm) or {}).get('name', frm)}\"" if frm
             else "from the space no structure takes")
    _commit_new(w, f, f"Added the space around the structures {where}, as a soft cloud. Its opacity and colour are in "
                      "its settings.")


class InsideDialog(QtW.QDialog):
    """Tick structures, choose how to fill, see how many objects can be filled; Fill n objects / Cancel."""

    def __init__(self, win, choices, start):
        super().__init__(win); self.win = win; self.result_value = None; self._job = None
        self.setWindowTitle("Fill the inside of ...")
        v = QtW.QVBoxLayout(self)
        intro = QtW.QLabel("Fills are an illustration: a soft see-through colour in the space inside each object, "
                           "never on a structure. They are not part of the segmentation. An open shape, such as a cell "
                           "wall that runs out of the picture, is closed where the segmentation ends.")
        intro.setWordWrap(True); intro.setStyleSheet(DIM); v.addWidget(intro)
        self.ticks = {}
        box = QtW.QWidget(); bl = QtW.QVBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0)
        for k, name in choices:
            cb = QtW.QCheckBox(name); cb.setChecked(k in start); cb.setToolTip(f"Fill the inside of each object of {name}")
            cb.toggled.connect(self.recount); bl.addWidget(cb); self.ticks[k] = cb
        sc = QtW.QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(box); sc.setMaximumHeight(260); v.addWidget(sc)
        from .gui_fold import Fold
        self.more = Fold("More settings", "fills/inside", tip="How each object is filled (Automatic suits most)")
        v.addWidget(self.more); f = self.more.form
        self.how = QtW.QComboBox(); self.how.setToolTip(HOW_TIPS)
        for val, text in HOW:
            self.how.addItem(text, val)
        self.how.currentIndexChanged.connect(self.recount); f.addRow("How to fill", self.how)
        self.gap = QtW.QDoubleSpinBox(); self.gap.setRange(0, 200); self.gap.setValue(16.0); self.gap.setSuffix(" nm")
        self.gap.setToolTip("Gaps in a wall up to this size are closed before filling (Small gaps bridged)")
        self.gap.valueChanged.connect(self.recount); f.addRow("Close gaps up to", self.gap)
        self.summary = QtW.QLabel(""); self.summary.setWordWrap(True); v.addWidget(self.summary)
        bb = QtW.QDialogButtonBox(); self.ok = bb.addButton("Fill", QtW.QDialogButtonBox.AcceptRole)
        self.ok.setToolTip("Add one fill per ticked structure (Edit ▸ Undo takes them away)")
        cancel = bb.addButton(QtW.QDialogButtonBox.Cancel); cancel.setToolTip("Close without filling")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
        self.timer = QtC.QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(250)
        self.timer.timeout.connect(self._count); self.recount()

    def chosen(self):
        return dict(keys=[k for k, cb in self.ticks.items() if cb.isChecked()], method=self.how.currentData(),
                    bridge_nm=float(self.gap.value()))

    def recount(self, *_):
        c = self.chosen(); self.ok.setEnabled(bool(c["keys"]))
        self.summary.setText("Counting ..." if c["keys"] else "Tick the structures whose inside you want filled.")
        self.timer.start()

    def _count(self):
        c = self.chosen()
        if not c["keys"]:
            return
        self._stop(); sig = json.dumps(c, sort_keys=True); held = {}
        fs = [F.new_fill({"kind": "inside", "structures": [k], "objects": "all"}, method=c["method"], bridge_nm=c["bridge_nm"])
              for k in c["keys"]]

        def prepare():
            spec = json.loads(json.dumps(self.win.spec)); ds = held["ds"] = frozen(self.win)

            def work(cancelled):
                rep = {}
                for f in fs:
                    _, r = F.compute(spec, ds, f, cancelled)
                    for m in list(F.METHODS) + ["none", "whole"]:
                        rep[m] = rep.get(m, 0) + int(r.get(m, 0))
                return rep
            return work

        def then(res):
            keep_facts(self.win, held["ds"])
            if job.cancelled or sig != json.dumps(self.chosen(), sort_keys=True):
                return  # (closed, or changed meanwhile: counted again)
            if isinstance(res, Exception):
                self.summary.setText(str(res)); return
            n = sum(res.get(m, 0) for m in F.METHODS); none = res.get("none", 0)
            whole = res.get("whole", 0)
            if whole:  # (the many specks of a cell wall that "cannot be filled" say nothing)
                self.summary.setText(f"{whole} open shape{'s' if whole != 1 else ''} can be filled, closed where the segmentation "
                                     f"ends" + (f", and {n - whole} closed object{'s' if n - whole != 1 else ''}." if n > whole else "."))
            else:
                self.summary.setText(f"{n} object{'s' if n != 1 else ''} can be filled, {none} cannot."
                                 + ("" if not n else "  " + ", ".join(f"{F.METHOD_WORDS[m]}: {res[m]}" for m in F.METHODS if res.get(m))))
            self.ok.setText(f"Fill {n} object{'s' if n != 1 else ''}"); self.ok.setEnabled(n > 0)
            self._count_n = n
        job = self._job = self.win.background.ask("fill", prepare, then)

    def _stop(self):
        """Nobody needs the count any more: the fill itself does not wait for it."""
        if self._job is not None:
            self._job.cancel()

    def done(self, r):
        """Closed, with Fill or Cancel."""
        self.timer.stop(); self._stop(); super().done(r)

    def accept(self):
        self.result_value = dict(self.chosen(), count=(f"{self._count_n} objects" if getattr(self, "_count_n", None) else None))
        super().accept()


# ---- the Fill tool: clicks and closing lines seen from above, regions drawn, two objects clicked

def _ground(win, fx, fy):
    """(x, y, z) under a click in the view from above, at the middle of the movie's slices."""
    ren = win.st.ren
    if ren is None:
        return None
    nz = win.st.ds.shape[0]; zr = win.spec.get("z_range") or [0, nz - 1]; z = 0.5 * (zr[0] + zr[1])
    q = ren.to_plane(fx, fy, z)
    if q is None:
        return None
    ny, nx = win.st.ds.shape[1:]
    if not (0 <= q[0] < nx and 0 <= q[1] < ny):
        return None
    return [float(q[0]), float(q[1]), float(z)]


def show_leak(win, region, fill):
    """The "look here" mark where a clicked fill ran out, and one Snackbar with "Close gaps up to 30 nm"."""
    win._fill_leak = region; win.prev.update(); project = win.background.project

    def wider():
        if win.background.project != project:  # (another project, or the data have been flipped)
            return
        win._fill_leak = None
        f = dict(fill, bridge_nm=max(float(fill.get("bridge_nm", 16.0)), LEAK_GAP_NM))
        mode = win.clicks.mode
        if isinstance(mode, FillClick):  # (Shift-click goes on with this fill)
            mode.fid = f["id"]; mode.asked[f["id"]] = f
        _flood_and_keep(win, f, new=fill_of(win, f["id"]) is None)
    win.say(F.Leak().args[0], "err", ("Close gaps up to 30 nm", wider))


def _flood_and_keep(win, f, new, build=None, failed=None):
    """Compute clicked fill f; keep it (new, or replacing the one with its id) when it closes; else the leak mark. build():
    f as it is when its turn comes (None: f itself); it may turn out to be a new one, or None. failed(): it was not kept."""
    def ready():
        g = build() if build is not None else f
        return None if g is None or not (new or fill_of(win, g["id"]) is not None) else g

    def then(f, mask, rep):
        if isinstance(rep, Exception):
            if failed is not None:
                failed()
            if isinstance(rep, F.Leak) and rep.outside:
                win._fill_leak = None; win.prev.update(); win.say(str(rep), "err"); return
            if isinstance(rep, F.Leak):
                return show_leak(win, rep.region, f)
            win.say(str(rep) if isinstance(rep, F.UserError) else f"The fill could not be made: {rep}", "err"); return
        win._fill_leak = None; old = fill_of(win, f["id"])
        if old is not None:  # (only what a click changes: its name or colour may have been changed meanwhile)
            old["source"] = f["source"]; old["bridge_nm"] = f.get("bridge_nm", 16.0)
            win.editor.commit(); win.fill_settings.fill(f["id"], force=True); win.say("Fill changed.", "ok")
        elif new:
            _commit_new(win, f, "Filled up to where the segmentation ends (this space is open). Drag a line to end it somewhere "
                                "else; Shift-click adds more space." if (rep or {}).get("open") else
                        "Filled. Shift-click to add more space to this fill; drag across an opening to close it.")
        if isinstance(win.clicks.mode, FillClick):
            win.clicks.mode.asked.pop(f["id"], None)
    compute_now(win, ready, then, "Filling ...")


class FillClick(Mode):
    """The Fill tool: a click fills the empty space round it (seen from above); Shift-click adds a point to the same
    fill; a line drawn across an opening closes it for this fill. Esc ends."""
    box = "line"; main = False; fresh = "above"; stays = True
    message = ("Click in the empty space you want filled. Shift-click adds more to the same fill; drag across an opening "
               "to close it. Esc ends.")

    def __init__(self, fid=None):
        self.fid = fid; self.lines = []
        self.asked = {}  # id -> the fill as clicked so far, while its first click is still being worked out

    def _add(self, win, change):
        """Change the fill of the last click, also when it is not there yet. False: there is none."""
        fid = self.fid; old = fill_of(win, fid)
        if fid not in self.asked and (old is None or old["source"].get("kind") != "points"):
            return False

        def build():
            now = fill_of(win, fid)
            if now is None:
                return None
            f = json.loads(json.dumps(now)); change(f["source"]); return f
        _flood_and_keep(win, old or self.asked[fid], new=False, build=build)
        return True

    def click(self, win, fx, fy):
        q = _ground(win, fx, fy)
        if q is None:
            win.say("Click inside the tomogram.", "err"); return True
        win._fill_leak = None
        if QtW.QApplication.keyboardModifiers() & QtC.Qt.ShiftModifier and self._add(win, lambda s: s["points"].append(q)):
            return True
        f = F.new_fill({"kind": "points", "points": [q], "walls": "membranes", "lines": list(self.lines)}, name="")
        self.lines = []; before, self.fid = self.fid, f["id"]; self.asked[f["id"]] = f

        def build():
            n = sum(1 for x in F.fills_of(win.spec) if x["source"].get("kind") == "points") + 1
            f["name"] = f"Fill {n} (clicked)"; return f

        def failed():
            self.asked.pop(f["id"], None)
            if self.fid == f["id"]:
                self.fid = before
        _flood_and_keep(win, f, new=True, build=build, failed=failed)
        return True

    def lined(self, win, line, stroke):
        a = _ground(win, line[0], line[1]); b = _ground(win, line[2], line[3])
        if a is None or b is None:
            win.say("Draw the line inside the tomogram.", "err"); return True
        seg = [[a[0], a[1]], [b[0], b[1]]]
        if not self._add(win, lambda s: s.setdefault("lines", []).append(seg)):  # (before the first click: kept for the next fill)
            self.lines.append(seg); win.prev.update()
            win.say("Closing line drawn. Now click in the space it closes.", "ok")
        return True

    def ended(self, win):
        win._fill_leak = None; win.prev.update()


class FillRegion(Mode):
    """Draw a region seen from above: the space inside it, through the movie's slices, minus every structure."""
    box = "line"; main = False; fresh = "above"
    message = "Draw round the region to fill, seen from above: press the mouse button and drag. Esc cancels."

    def click(self, win, fx, fy):
        win.say("Drag round the region: press the mouse button and draw.", "err"); return True

    def lined(self, win, line, stroke):
        pts = [_ground(win, *p) for p in stroke[:: max(1, len(stroke) // 200)]]
        poly = [[q[0], q[1]] for q in pts if q is not None]
        if len(poly) < 3:
            win.say("Draw a bigger region, inside the tomogram.", "err"); return True
        nz = win.st.ds.shape[0]; zr = win.spec.get("z_range") or [0, nz - 1]
        n = sum(1 for x in F.fills_of(win.spec) if x["source"].get("kind") == "drawn") + 1
        f = F.new_fill({"kind": "drawn", "polygon": poly, "z": [int(zr[0]), int(zr[1])]}, name=f"Region {n}", colour="#ece6da")
        win.clicks.end(); _commit_new(win, f, "Region filled, as a soft see-through cloud.")
        return False


class FillBetween(Mode):
    """Click two objects: the space between them is filled (as seen from above, in the slices where both are)."""
    needs_segmentation = True; fresh = "scene"; stays = True
    message = BETWEEN_MSG

    def __init__(self):
        self.first = None

    def click(self, win, fx, fy):
        from .gui_clicks import _pick
        p = _pick(win, fx, fy)
        if p is None:
            return True
        if p.get("component") is None:
            win.say("Click one object (a connected piece) of a structure.", "err"); return True
        item = [p["class"], int(p["component"])]
        if self.first is None:
            self.first = (item, p["name"])
            if hasattr(win, "banner"):
                win.banner.show_text("Now click the second object.")
            return True
        (a, na), b = self.first, item
        if a == b:
            win.say("Click a different object for the other side.", "err"); return True
        f = F.new_fill({"kind": "between", "a": a, "b": b}, name=f"Between {na} and {p['name']}")
        win.clicks.end()

        def then(f, mask, rep):
            if isinstance(rep, Exception):
                win.say(str(rep), "err"); return
            if mask is None or not mask.any():
                win.say("There is no space between those two objects seen from above.", "err"); return
            _commit_new(win, f, "Filled the space between the two objects.")
        compute_now(win, lambda: f, then, "Filling ...", names={q for q, _n in named({"fills": [f]})})
        return False


def paint(p, prev, win):
    """The Fill tool's marks in the preview (never in the movie): the leak's outline (tertiary-container, still), the
    closing lines of the fill being made (tertiary) and its points."""
    mode = win.clicks.mode if getattr(win, "clicks", None) is not None else None
    leak = getattr(win, "_fill_leak", None)
    if not isinstance(mode, FillClick) or win.st.ren is None or win.st.ds is None or not prev.image_px():
        return
    from . import gui_tokens as tk
    from .gui_theme import is_dark
    ren = win.st.ren; dark = is_dark(); nz = win.st.ds.shape[0]; zr = win.spec.get("z_range") or [0, nz - 1]
    z = 0.5 * (zr[0] + zr[1])

    def at(x, y):
        (f, ok) = ren.project(np.array([x, y, z], float))
        return prev.to_widget(*f) if ok else None
    p.save(); p.setRenderHint(QtG.QPainter.Antialiasing)
    if leak is not None and np.any(leak):
        from scipy import ndimage as nd
        edge = leak & ~nd.binary_erosion(leak)
        ys, xs = np.nonzero(edge); step = max(1, len(ys) // 4000)
        p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor(tk.colour("tertiary-container", dark)))
        for y, x in zip(ys[::step], xs[::step]):
            q = at(x, y)
            if q is not None:
                p.drawEllipse(q, 1.6, 1.6)
    f = fill_of(win, mode.fid)
    lines = list(mode.lines) + (list((f or {}).get("source", {}).get("lines") or []) if f else [])
    pen = QtG.QPen(QtG.QColor(tk.colour("tertiary", dark)), 2.2)
    for a, b in lines:
        A, B = at(*a), at(*b)
        if A is not None and B is not None:
            p.setPen(QtG.QPen(QtG.QColor(0, 0, 0, 140), 4)); p.drawLine(A, B); p.setPen(pen); p.drawLine(A, B)
    if f is not None:
        p.setPen(QtG.QPen(QtG.QColor(0, 0, 0, 160), 1.2)); p.setBrush(QtG.QColor(tk.colour("tertiary", dark)))
        for q in f["source"].get("points") or []:
            w = at(q[0], q[1])
            if w is not None:
                p.drawEllipse(w, 4, 4)
    p.restore()


# ---- the list (Structures step)

class FillsPanel(QtW.QWidget):
    """The Fills list under the structures: one row per fill (eye, colour, name); + Add fill."""

    def __init__(self, win):
        super().__init__(); self.win = win; self._sig = None; self.rows = {}
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 8, 0, 0); v.setSpacing(2)
        head = QtW.QHBoxLayout(); head.addWidget(QtW.QLabel("<b>Fills</b>")); head.addStretch(1)
        self.add_btn = QtW.QToolButton(); self.add_btn.setText("+ Add fill"); self.add_btn.setPopupMode(QtW.QToolButton.InstantPopup)
        self.add_btn.setToolTip("Fill the space inside or between structures with a soft see-through colour, for illustration. A fill "
                                "never covers a structure and is not part of the segmentation.")
        menu = QtW.QMenu(self.add_btn); self.actions = {}
        menu.setToolTipsVisible(True)
        for key, text, tip, fn in (
                ("click", "Click where to fill", "Seen from above: click in an empty space and it is filled up to the walls round "
                 "it, or up to where the segmentation ends", lambda: self.win.clicks.start(FillClick())),
                ("inside", "Inside structures…", "The inside of every object of the structures you tick (vesicles, a cell wall)",
                 lambda: add_inside(self.win)),
                ("between", "Between two objects", "Click two objects: the space between them",
                 lambda: self.win.clicks.start(FillBetween())),
                ("region", "Draw a region", "Seen from above: draw round the space to fill", lambda: self.win.clicks.start(FillRegion())),
                ("whole", "Everything segmented", "The whole area with structures in it", lambda: add_whole(self.win)),
                ("around", "Space around the structures", "", lambda: add_around(self.win))):
            a = self.actions[key] = menu.addAction(text, fn); a.setToolTip(tip)
        self.actions["around"].setToolTip("The space around the structures, as a see-through cloud in 3D; the insides "
                                             "of vesicles and organelles left out")
        self.add_btn.setMenu(menu); head.addWidget(self.add_btn); v.addLayout(head)
        self.note = QtW.QLabel("Fills are soft see-through clouds; each can instead show only where the volume is "
                               "cut open (its Show in 3D).")
        self.note.setWordWrap(True); self.note.setStyleSheet(DIM); v.addWidget(self.note)
        self.box = QtW.QWidget(); self.lay = QtW.QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 0, 0); self.lay.setSpacing(0)
        v.addWidget(self.box)

    def sync(self):
        w = self.win; fs = F.fills_of(w.spec or {})
        sig = json.dumps([[f["id"], f.get("name"), F.colour_of(w.spec, f), bool(f.get("on", True)), F.usable(w.spec, f), stopped(w, f)]
                          for f in fs], default=str)
        if sig != self._sig:
            self._sig = sig; clear_layout(self.lay); self.rows = {}
            from .gui_visibility import EyeButton
            for f in fs:
                row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
                eye = EyeButton(); eye.set_state(f.get("on", True), tip="Show or hide this fill in the whole movie")
                eye.toggled.connect(lambda on, fid=f["id"]: self.set_on(fid, on)); h.addWidget(eye)
                sw = QtW.QPushButton(); sw.setFixedSize(16, 16); sw.setToolTip("The fill's colour: click to change it")
                w._paint(sw, F.colour_of(w.spec, f)); sw.clicked.connect(lambda _=False, fid=f["id"]: self.pick_colour(fid))
                h.addWidget(sw)
                nm = QtW.QPushButton((f.get("name") or "Fill") + ("  (its structure was removed)" if not F.usable(w.spec, f) else
                                                                       "  (not made)" if stopped(w, f) else ""))
                nm.setFlat(True); nm.setCheckable(True); nm.setStyleSheet("text-align: left; padding: 3px 6px;")
                nm.setToolTip("Click to see this fill's settings on the right of the picture")
                nm.clicked.connect(lambda _=False, fid=f["id"]: select_fill(self.win, fid)); h.addWidget(nm, 1)
                self.lay.addWidget(row); self.rows[f["id"]] = nm
        sel = getattr(w, "selected_fill", None)
        for fid, b in self.rows.items():
            b.setChecked(fid == sel and getattr(w, "_insp_last", None) == "fill")
        ok = w.spec is not None and w.st.ds is not None
        self.add_btn.setEnabled(ok); self.note.setVisible(bool(fs))
        for k in ("inside", "between"):
            self.actions[k].setEnabled(ok and w.st.ds.has_seg())

    def set_on(self, fid, on):
        f = fill_of(self.win, fid)
        if f is not None:
            f["on"] = bool(on); self.win.editor.commit()

    def pick_colour(self, fid):
        f = fill_of(self.win, fid)
        if f is None:
            return
        got = ask_colour(self.win, F.colour_of(self.win.spec, f))
        if got:
            f["colour"] = got; self.win.editor.commit()


# ---- the inspector page

class FillSettings(QtW.QWidget):
    """The inspector page of a fill."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.fid = None; self._sig = None
        self.form = QtW.QFormLayout(self); self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setFieldGrowthPolicy(QtW.QFormLayout.AllNonFixedFieldsGrow)

    def fill_(self):
        return fill_of(self.win, self.fid)

    def change(self, fn, now=False):
        f = self.fill_()
        if f is None:
            return
        fn(f)
        if now:
            self.win.editor.commit()
        else:  # (W-05: what the boxes show now, so that Undo fills them again; "Not made" is still to be shown)
            self._sig = (self._now(f), self._sig[1] if self._sig else None)
            self.win.editor.changed(); self.win.schedule(0)
        self.win.fills_panel.sync()

    def delete(self):
        w = self.win; f = self.fill_()
        if f is None:
            return
        w.spec["fills"] = [x for x in F.fills_of(w.spec) if x["id"] != f["id"]]
        if not w.spec["fills"]:
            w.spec.pop("fills")
        w.selected_fill = None; w._insp_last = "structure"; w.editor.commit(); w.inspector.sync()
        w.say(f"Deleted {f.get('name') or 'the fill'}.", None)

    def _now(self, f):
        return json.dumps([f, sorted((self.win.spec or {}).get("classes", {}))], default=str)

    def fill(self, fid, force=False):
        self.fid = fid; f = self.fill_(); w = self.win; sig = (self._now(f), f is not None and stopped(w, f))
        if not force and sig == self._sig:
            return
        self._sig = sig; clear_layout(self.form)
        if f is None or w.st.ds is None:
            return
        kind = f["source"].get("kind")
        w.inspector.title("fill", f"Fill: {f.get('name') or 'Fill'}",
                          "An illustration: a see-through colour in empty space, never on a structure. It is not part "
                          "of the segmentation.", F.colour_of(w.spec, f))
        name = QtW.QLineEdit(f.get("name", "")); name.setToolTip("The fill's name, as the list shows it")
        name.textEdited.connect(lambda t: self.change(lambda f: f.__setitem__("name", t)))
        self.form.addRow("Name", name)
        col = QtW.QPushButton(); col.setFixedSize(28, 20); w._paint(col, F.colour_of(w.spec, f))
        col.setToolTip("Change the fill's colour"); col.clicked.connect(lambda: w.fills_panel.pick_colour(f["id"]))
        same = QtW.QPushButton("Structure's colour"); same.setEnabled(bool(f.get("colour")) and bool(F.parents(f)))
        same.setToolTip("Back to the structure's colour, paler (it follows the structure's colour)")
        same.clicked.connect(lambda: self.change(lambda f: f.__setitem__("colour", None), now=True))
        self.form.addRow("Colour", flow_row(col, same))
        op = QtW.QSpinBox(); op.setRange(0, 100); op.setSuffix(" %"); op.setValue(int(round(100 * float(f.get("opacity", 1.0)))))
        op.setToolTip("How solid the fill is: 100 % hides what is behind it")
        op.valueChanged.connect(lambda v: self.change(lambda f: f.__setitem__("opacity", v / 100.0)))
        tex = QtW.QSpinBox(); tex.setRange(0, 100); tex.setSuffix(" %"); tex.setValue(int(round(100 * float(f.get("texture", 0.0) or 0.0))))
        tex.setToolTip("Paint texture: an uneven, painted surface instead of a flat colour")
        tex.valueChanged.connect(lambda v: self.change(lambda f: f.__setitem__("texture", v / 100.0)))
        self.form.addRow("Opacity", op); self.form.addRow("Paint texture", tex)
        leg = QtW.QLineEdit(f.get("legend") or ""); leg.setPlaceholderText("No row in the legend")
        leg.setToolTip("Type a name to give the fill a row in the legend, under its structure. It ends in "
                       "\"(illustration)\".")
        leg.textEdited.connect(lambda t: self.change(lambda f: f.__setitem__("legend", t.strip() or None)))
        self.form.addRow("Legend", leg)
        show = QtW.QComboBox(); show.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for val, text in IN_3D:
            show.addItem(text, val)
        for val, tip in (("cut", CUT_TIP), ("always", ALWAYS_TIP), ("cloud", CLOUD_TIP)):
            show.setItemData(show.findData(val), tip, QtC.Qt.ToolTipRole)
        show.setCurrentIndex(max(0, show.findData(f.get("in_3d", "cut"))))
        show.setToolTip(CLOUD_TIP + "\n" + CUT_TIP + "\n" + "Always: " + ALWAYS_TIP)
        show.activated.connect(lambda i: self.change(lambda f: f.__setitem__("in_3d", show.itemData(i)), now=True))
        self.form.addRow("Show in 3D", show)
        if kind == "inside":
            how = QtW.QComboBox(); how.setToolTip(HOW_TIPS); how.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            for val, text in HOW:
                how.addItem(text, val)
            how.setCurrentIndex(max(0, how.findData(f.get("method", "auto"))))
            how.activated.connect(lambda i: self.change(lambda f: f.__setitem__("method", how.itemData(i)), now=True))
            self.form.addRow("How to fill", how)
            ves = QtW.QCheckBox("Leave out the vesicles inside it"); ves.setChecked(bool(f.get("vesicles_out")))
            ves.setToolTip("The inside of closed things within it, such as the small vesicles of a multivesicular body, stays empty")
            ves.toggled.connect(lambda on: self.change(lambda f: f.__setitem__("vesicles_out", bool(on)), now=True)); self.form.addRow("", ves)
        if kind in ("inside", "points"):
            gap = QtW.QDoubleSpinBox(); gap.setRange(0, 200); gap.setSuffix(" nm"); gap.setValue(float(f.get("bridge_nm", 16.0)))
            gap.setToolTip("Gaps in a wall up to this size are closed before filling")
            when_set(gap, lambda: self.change(lambda f: f.__setitem__("bridge_nm", float(gap.value())), now=True))
            self.form.addRow("Close gaps up to", gap)
        if kind == "points":
            n = len(f["source"].get("points") or []); m = len(f["source"].get("lines") or [])
            edit = QtW.QPushButton("Click or draw in the picture"); edit.setToolTip(FillClick.message)
            edit.clicked.connect(lambda: (w.clicks.start(FillClick(f["id"]))))
            last = QtW.QPushButton("Remove the last point"); last.setEnabled(n > 1)
            last.setToolTip("Take away the space filled from the last point clicked")
            last.clicked.connect(lambda: self._drop(f["id"], "points"))
            lines = QtW.QPushButton("Remove closing lines"); lines.setEnabled(m > 0)
            lines.setToolTip("Take away the lines drawn across openings for this fill")
            lines.clicked.connect(lambda: self._drop(f["id"], "lines"))
            self.form.addRow(QtW.QLabel(f"{n} point{'s' if n != 1 else ''} clicked, {m} closing line{'s' if m != 1 else ''}."))
            self.form.addRow(flow_row(edit, last, lines))
            rep = self._report()
            if rep is not None and rep.get("open"):
                op_ = QtW.QLabel("This space is open, so it ends where the segmentation ends. Press the button above, then drag a line "
                                 "to end it somewhere else."); op_.setWordWrap(True); op_.setStyleSheet(DIM); self.form.addRow(op_)
        if kind == "around":
            self.summary = QtW.QLabel(""); self.summary.setWordWrap(True); self.form.addRow(self.summary)
            rep = self._report()
            self.summary.setText(F.summary(rep) + "." if rep is not None else "Being worked out ...")
        if kind == "inside":
            self.summary = QtW.QLabel(""); self.summary.setWordWrap(True); self.form.addRow(self.summary)
            rep = self._report()
            if rep is not None:
                self.summary.setText(F.summary(rep) + ("." if F.summary(rep) else ""))
            mapb = QtW.QPushButton("Show how each was filled")
            mapb.setToolTip("A view from above with each object coloured by the way it was filled; click an object to "
                            "switch its fill on or off")
            mapb.clicked.connect(lambda: show_methods(w, f["id"])); self.form.addRow("", mapb)
        if not F.usable(w.spec, f):
            gone = QtW.QLabel("Its structure was removed, so the fill is skipped. Bring the structure back to see it.")
            gone.setWordWrap(True); gone.setStyleSheet(DIM); self.form.addRow(gone)
        elif w.st.ren is not None and w.st.ds is not None:
            why = getattr(w.st.ren, "fill_notes", {}).get(F.key_of(w.spec, w.st.ds, f))
            if stopped(w, f):
                note = QtW.QLabel("Not made: it was cancelled. A movie still makes it."); note.setWordWrap(True); note.setStyleSheet(DIM)
                go = QtW.QPushButton("Make them"); go.setToolTip("Make the fills that were cancelled, and show them in the preview")
                go.clicked.connect(lambda: make_stopped(w)); self.form.addRow(note); self.form.addRow("", go)
            elif why:
                note = QtW.QLabel("Not drawn. " + why); note.setWordWrap(True); note.setStyleSheet(DIM); self.form.addRow(note)
        rm = QtW.QPushButton("Delete this fill"); rm.setToolTip("Delete the fill (Edit ▸ Undo brings it back)")
        rm.clicked.connect(self.delete); self.form.addRow("", rm)

    def _report(self):
        f = self.fill_(); w = self.win
        key = F.key_of(w.spec, w.st.ds, f)
        hit = F.load_cached(key, w.st.ds.shape)
        return hit[1] if hit is not None else None

    def _drop(self, fid, what):
        f = fill_of(self.win, fid)
        if f is None:
            return
        g = json.loads(json.dumps(f))
        if what == "points":
            g["source"]["points"] = g["source"]["points"][:-1]
        else:
            g["source"]["lines"] = []
        _flood_and_keep(self.win, g, new=False)


# ---- "Show how each was filled"

def method_map(spec, ds, f):
    """(rgb (y, x, 3) uint8, which (y, x) int: the object number + 1 under each pixel, 0 none, entries [(skey, cid,
    how)]) of an inside fill, seen from above, every object in its method's colour (design tokens)."""
    from . import gui_tokens as tk
    from .gui_theme import is_dark
    _, rep = F.compute(spec, ds, dict(f, source=dict(f["source"], objects="all")))
    each = rep.get("each") or []; ny, nx = ds.shape[1:]
    rgb = np.full((ny, nx, 3), 255 if not is_dark() else 30, np.uint8); which = np.zeros((ny, nx), np.int32)
    chosen = f["source"].get("objects", "all")
    for i, (skey, cid, how) in enumerate(each):
        k = ds.id_of(skey)
        if k is None:
            continue
        obj, box = F.object_mask(ds, k, int(cid))
        top = obj.any(0); sl = (box[1], box[2])
        on = chosen == "all" or int(cid) in chosen
        c = np.array(QtG.QColor(tk.colour(METHOD_TOKENS.get(how), is_dark())).getRgb()[:3], np.uint8)
        if not on:
            c = (0.35 * c + 0.65 * rgb[0, 0]).astype(np.uint8)
        rgb[sl][top] = c; which[sl][top] = i + 1
    return rgb, which, each


def toggle_object(win, fid, cid):
    """Switch one object's fill on or off (one Undo step)."""
    f = fill_of(win, fid)
    if f is None:
        return
    each = [int(c) for _s, c, how in (_cached_each(win, f) or []) if how is not None]
    cur = f["source"].get("objects", "all")
    cur = list(each) if cur == "all" else [int(c) for c in cur]
    cur = [c for c in cur if c != int(cid)] if int(cid) in cur else sorted(cur + [int(cid)])
    f["source"]["objects"] = "all" if sorted(cur) == sorted(each) else cur
    win.editor.commit(); win.fill_settings.fill(fid, force=True)


def _cached_each(win, f):
    _, rep = F.compute(json.loads(json.dumps(win.spec)), win.st.ds, dict(f, source=dict(f["source"], objects="all")))
    return rep.get("each")


def show_methods(win, fid):
    f = fill_of(win, fid)
    if f is None or win.st.ds is None:
        return
    MethodsDialog(win, fid).exec()


class MethodsDialog(QtW.QDialog):
    def __init__(self, win, fid):
        super().__init__(win); self.win = win; self.fid = fid
        self.setWindowTitle("How each object was filled")
        v = QtW.QVBoxLayout(self)
        self.pic = QtW.QLabel(); self.pic.setToolTip("Seen from above. Click an object to switch its fill on or off.")
        self.pic.mousePressEvent = self._clicked; v.addWidget(self.pic, 1)
        key = QtW.QHBoxLayout(); v.addLayout(key)
        from . import gui_tokens as tk
        from .gui_theme import is_dark
        for how in list(F.METHODS) + [None]:
            sw = QtW.QLabel(); sw.setFixedSize(14, 14)
            sw.setStyleSheet(f"background:{tk.colour(METHOD_TOKENS[how], is_dark())}; border:1px solid palette(mid)")
            key.addWidget(sw); key.addWidget(QtW.QLabel(F.METHOD_WORDS[how])); key.addSpacing(8)
        key.addStretch(1)
        note = QtW.QLabel("Faint objects are switched off."); note.setStyleSheet(DIM); v.addWidget(note)
        bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Close); bb.rejected.connect(self.reject); v.addWidget(bb)
        bb.button(QtW.QDialogButtonBox.Close).setToolTip("Close this view")
        self.redraw()

    def redraw(self):
        f = fill_of(self.win, self.fid)
        self.rgb, self.which, self.each = method_map(json.loads(json.dumps(self.win.spec)), self.win.st.ds, f)
        h, w = self.rgb.shape[:2]; img = QtG.QImage(np.ascontiguousarray(self.rgb).data, w, h, 3 * w, QtG.QImage.Format_RGB888).copy()
        self.scale = min(1.0, 900.0 / max(w, h), 650.0 / h) if max(w, h) else 1.0
        self.pic.setPixmap(QtG.QPixmap.fromImage(img).scaled(int(w * self.scale), int(h * self.scale), QtC.Qt.KeepAspectRatio,
                                                             QtC.Qt.SmoothTransformation))

    def _clicked(self, e):
        p = e.position(); x, y = int(p.x() / self.scale), int(p.y() / self.scale)
        if not (0 <= y < self.which.shape[0] and 0 <= x < self.which.shape[1]):
            return
        i = int(self.which[y, x])
        if i <= 0 or self.each[i - 1][2] is None:
            return
        toggle_object(self.win, self.fid, self.each[i - 1][1]); self.redraw()
