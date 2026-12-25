"""The check list before the movie (3.7 phase 3.6; design: PreflightList in guide-2 "The check list before the movie").

It sits in the Make movie page of the inspector, above the Make movie button. Each row is a tick, an attention mark
(the movie can still be made), a stop (Make movie is greyed out and says why) or a wait (something is still worked out
and the row ticks by itself). When every row has a tick, the list folds to one line: "Ready. 21.2 s, about 41 MB."
"""
import os

from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW

from .gui_theme import DIM

MARKS = {"ok": ("✓", "#2e9d5b"), "warn": ("!", "#c88a12"), "stop": ("✕", "#d0453a"), "wait": ("…", None)}


def human_mb(b):
    return f"{b / 1e6:.0f} MB" if b >= 10e6 else f"{b / 1e6:.1f} MB"


def empty_parts(spec, ds, plan):
    """Ids of the parts whose picture stays empty all the way through: no slice and no structure. (Every tenth
    frame, after the first third: what the part before showed is still fading out there.)"""
    from .storyboard import main_range
    from .parts import class_spec
    shown = [c["key"] for k, c in ds.classes.items() if class_spec(spec, ds, k).get("show", True) and not c.get("background")]
    full, seen, skip = set(), [], {}
    for i, f in list(enumerate(plan.frames))[::10]:
        pid = f.get("part")
        if f.get("phase") != "main" or pid is None:
            continue
        if pid not in skip:
            r = main_range(plan, pid); skip[pid] = r[0] + r[1] // 3 if r is not None and r[1] > 30 else 0
        if i < skip[pid]:
            continue
        if pid not in seen:
            seen.append(pid)
        vis = f.get("vis") or {}
        some = f.get("reveal") and any(float(vis.get(key, 0.0)) < 0.98 for key in shown)
        if f.get("card") is not None or float(f.get("slice", 0.0) or 0.0) > 0.02 or some:
            full.add(pid)
    here = {p.get("id") for p in spec.get("shots") or []}  # (the plan on the timeline may still be another movie's)
    return [pid for pid in seen if pid not in full and pid in here] if not (spec.get("fills") or spec.get("models")) else []


def breakable(text):
    """The text with places where a long file name may go on in the next line (after _ - . /)."""
    import re
    return re.sub(r"(?<=\w)([_\-./])(?=\w)", "\\1\u200b", str(text))


CLOSE = 5.0  # (OKLab x 100) two colours nearer than this are hard to tell apart, also with good colour vision


def _lab(rgb):
    import numpy as np
    c = np.asarray(rgb, float); c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
    k = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])
    return 100.0 * k @ np.cbrt(m @ c)


def close_colours(spec, ds):
    """(name, name) of the two shown structures whose colours come out nearest, when that is too near to tell apart; or
    None. Pale looks bring colours together; Clay means them to be alike."""
    import numpy as np
    from . import look as lk
    from .parts import class_spec
    L = lk.style35(spec)
    if L.get("palette") == "clay":
        return None
    keys = [k for k, c in ds.classes.items() if not c.get("background") and c.get("kind") != "model" and class_spec(spec, ds, k).get("show", True)
            and not lk.is_membrane(spec, c["key"], class_spec(spec, ds, k).get("name", c["name"]))]
    if not 1 < len(keys) <= 40:
        return None
    X = np.array([_lab(lk.look_appearance(spec, ds, L, k)[0]) for k in keys]); D = np.linalg.norm(X[:, None] - X[None], axis=-1); np.fill_diagonal(D, 1e9)
    i, j = np.unravel_index(int(D.argmin()), D.shape)
    return tuple(class_spec(spec, ds, keys[q]).get("name", ds.classes[keys[q]]["name"]) for q in sorted((int(i), int(j)))) if D[i, j] < CLOSE else None


class Preflight(QtW.QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; self._shown = None; self.rows = []
        self.lay = QtW.QVBoxLayout(self); self.lay.setContentsMargins(0, 0, 0, 0); self.lay.setSpacing(4)
        self.ready = QtW.QLabel(""); self.ready.setWordWrap(True); self.lay.addWidget(self.ready)
        self.box = QtW.QWidget(); self.box_lay = QtW.QVBoxLayout(self.box); self.box_lay.setContentsMargins(0, 0, 0, 0)
        self.box_lay.setSpacing(4); self.lay.addWidget(self.box)
        self.timer = QtC.QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self.refresh)

    # ---- the checks ----
    def checks(self):
        """[(key, state, text, action label or None, action)]"""
        w = self.win; sp = w.spec; out = []
        if sp is None or w.st.ds is None:
            return [("data", "stop", "Load a tomogram or a segmentation first.", "Go to Data", lambda: w.show_step(w.STEP_DATA))]
        on = [p for p in sp.get("shots", []) if p.get("on", True)]
        plan = w.timeline.canvas.plan; problems = dict(plan.problems) if plan is not None else {}
        bad = [(i, p, problems[p["id"]]) for i, p in enumerate(sp.get("shots", []), 1) if p.get("id") in problems
               and problems[p["id"]] != "working out the path ..."]
        if not on:
            out.append(("parts", "stop", "The movie has no parts.", "Go to Movie", lambda: w.show_step(w.STEP_MOVIE)))
        elif bad:
            i, p, why = bad[0]; more = f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""
            out.append(("parts", "warn", f"Part {i} can't be drawn and is left out: {why}{more}.", "Go to part",
                        lambda pid=p["id"]: (w.show_step(w.STEP_MOVIE), w.select_part(pid))))
        elif plan is not None and empty_parts(sp, w.st.ds, plan):
            pid = empty_parts(sp, w.st.ds, plan)[0]; i = [p.get("id") for p in sp["shots"]].index(pid) + 1
            out.append(("parts", "warn", f"Part {i} shows nothing: the tomogram is hidden in it and so is every structure.", "Go to part",
                        lambda: (w.show_step(w.STEP_MOVIE), w.select_part(pid))))
        else:
            out.append(("parts", "ok", "All parts can be drawn.", None, None))
        from . import overlays as ov
        if ov.voxel_size(sp, w.st.ds) and ov.voxel_in_doubt(sp, w.st.ds):  # 25 Dec 2026: it said "known"
            out.append(("voxel", "warn", "The file says 1 Å per voxel, which is probably wrong. The scale bar would be wrong too.",
                        "Set the voxel size", self._voxel))
        elif ov.voxel_size(sp, w.st.ds):
            out.append(("voxel", "ok", "The voxel size is known (scale bar, depth).", None, None))
        else:
            out.append(("voxel", "warn", "The voxel size is not known: no scale bar and no depth in nm.", "Set the voxel size",
                        self._voxel))
        from . import auto_labels as al  # 25 Dec 2026: a part added after Label automatically has no labels
        with_ = {q for a in al.of_part(sp, None) for q in ((a.get("show") or {}).get("parts") or []) if isinstance(q, str)}
        if len(with_) > 1:
            bare = [(i, p["id"]) for i, p in enumerate(sp.get("shots", []), 1) if p.get("on", True) and p["id"] not in with_ and al.can_label(sp, w.st.ds, p)
                    and not al._own_arrows(sp, p["id"])]
            if bare:
                i, pid = bare[0]; more = f" (and {len(bare) - 1} more)" if len(bare) > 1 else ""
                out.append(("labels", "warn", f"Part {i}{more} has no labels, other parts do.", "Go to part",
                            lambda: (w.show_step(w.STEP_LABELS), w.select_part(pid))))
        close = close_colours(sp, w.st.ds)
        if close:
            out.append(("colours", "warn", f"{close[0]} and {close[1]} have nearly the same colour in this look.", "Go to Structures",
                        lambda: w.show_step(w.STEP_STRUCTURES)))
        size = sp["output"].get("size") or [1920, 1080]
        misfit = ov.typed_bar_misfits(plan, sp, w.st.ds, size) if plan is not None else []
        if misfit:
            nos = [i for i, p in enumerate(sp.get("shots", []), 1) if p.get("id") in misfit]
            L = ov.length_text(float(ov.overlay_settings(sp)["scale_bar"]["length_nm"]))
            out.append(("scale_bar", "warn", f"The scale bar ({L}) does not fit the picture in part{'s' if len(nos) > 1 else ''} "
                        f"{', '.join(map(str, nos))}: it is left out while the picture is too close or too far.",
                        "Choose the length automatically", self._auto_bar))
        if plan is not None and w.st.ren is not None:  # 3.7 3.3: a part that draws membranes as flat sheets
            from .gui_render import part_flats_wanted
            n = len(part_flats_wanted(w.st.ren, sp, plan))
            if n:
                out.append(("flat", "warn", f"The movie first makes {n} flat sheet{'s' if n > 1 else ''} for its parts "
                            "(on large data, a minute or more each).", None, None))
        busy = []
        sw, pw = getattr(w, "_surf_worker", None), getattr(w, "_path_worker", None)
        if (sw is not None and sw.isRunning()) or (w.st.ren is not None and (w.st.ren.surfaces_pending or w.st.ren.pieces_pending)):
            busy.append("smoothing surfaces")
        if any(v == "working out the path ..." for v in problems.values()) or (pw is not None and pw.isRunning()):
            busy.append("working out camera paths")
        out.append(("ready", "wait", busy[0][:1].upper() + busy[0][1:] + (" and " + busy[1] if len(busy) > 1 else "") + " ...", None, None)
                   if busy else ("ready", "ok", "Surfaces and camera paths are ready.", None, None))
        folder = os.path.abspath(os.path.expanduser(w.folder_le.text().strip() or w.st.outdir))
        name = w.movie_name()
        probe = folder
        while probe and not os.path.exists(probe):
            parent = os.path.dirname(probe)
            if parent == probe:
                break
            probe = parent
        from .encode import output_paths
        formats = sp["output"].get("formats") or ["mp4"]
        there = [os.path.basename(x) for x in output_paths(os.path.join(folder, name), formats).values() if os.path.exists(x)]
        if not os.access(probe or "/", os.W_OK):
            out.append(("file", "stop", f"TomoReveal can't write in {folder}.", "Choose another folder", w.choose_folder))
        elif there:
            out.append(("file", "warn", f"{there[0]} is already in that folder: it will be replaced (you are asked first).",
                        "Choose another name", lambda: (w.name_le.setFocus(), w.name_le.selectAll())))
        else:
            out.append(("file", "ok", f"The movie can be saved as {name}.", None, None))
        return out

    def _auto_bar(self):
        from .overlays import set_item
        set_item(self.win.spec, "scale_bar", length_nm="auto"); self.win.editor.commit(); self.refresh()

    def _voxel(self):
        w = self.win; w.show_step(w.STEP_DATA); w.data.select(None); w._insp_last = "data"; w.inspector.sync()

    # ---- showing them ----
    def refresh(self):
        w = self.win; rows = self.checks(); self.rows = rows
        stop = [r for r in rows if r[1] == "stop"]
        if w.gen is None and not w.busy:
            w.go_btn.setEnabled(not stop and w.st.can_show)
            w.go_btn.setToolTip(stop[0][2] if stop else "Make the movie with these settings (one frame after another; the "
                                "window stays usable)")
        sig = tuple((k, s, t, a) for k, s, t, a, _f in rows)
        all_ok = all(r[1] == "ok" for r in rows)
        self.ready.setVisible(all_ok); self.box.setVisible(not all_ok)
        if all_ok:
            self.ready.setText(self._ready_text())
        if sig == self._shown:
            return
        self._shown = sig
        from .gui_data import clear_layout
        clear_layout(self.box_lay)
        for key, state, text, action, fn in rows:
            r = QtW.QWidget(); h = QtW.QHBoxLayout(r); h.setContentsMargins(0, 0, 0, 0)
            mark, col = MARKS[state]
            m = QtW.QLabel(mark); m.setFixedWidth(16); m.setAlignment(QtC.Qt.AlignTop | QtC.Qt.AlignHCenter)
            m.setStyleSheet(f"color:{col}; font-weight:bold" if col else DIM)
            lab = QtW.QLabel(breakable(text)); lab.setWordWrap(True); h.addWidget(m, 0, QtC.Qt.AlignTop)
            col_ = QtW.QVBoxLayout(); col_.setSpacing(4); h.addLayout(col_, 1); col_.addWidget(lab)
            if action:  # under its text: beside it, a long file name pushed the page wider than the panel
                b = QtW.QPushButton(action); b.setToolTip(text); b.clicked.connect(fn); col_.addWidget(b, 0, QtC.Qt.AlignLeft)
            r.setObjectName(f"check_{key}"); r.setProperty("state", state); self.box_lay.addWidget(r)

    def _ready_text(self):
        w = self.win; plan = w.timeline.canvas.plan
        secs = len(plan.frames) / plan.fps if plan is not None and plan.fps else 0
        fmts = (w.spec["output"].get("formats") or ["mp4"]) if w.spec is not None else ["mp4"]
        est = w.export.estimate_for(w.quality_cb.currentIndex(), fmts[0])
        return f"<span style='color:{MARKS['ok'][1]}'>✓</span> Ready. {secs:.1f} s" + (f", about {human_mb(est)}." if est else ".")

    def state(self):
        """{key: state} of the rows (tests)."""
        return {k: s for k, s, *_ in self.rows}
