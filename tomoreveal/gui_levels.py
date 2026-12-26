"""Normal and advanced options (26 Dec 2026, the user's idea, after Scipion's "expert level"): the window shows the options
most movies need; the rest come with Advanced (top right, View ▸ Show advanced options, or the line under each page that
says how many are hidden). The choice is remembered (QSettings "ui/advanced").

Two rules: an advanced option that has been changed is always shown (and stays while its page is open, so it does not vanish
under the mouse when it is set back), so nothing acts on the movie out of sight; and Search finds every option (choosing a hidden one switches Advanced on).

What is advanced is listed here, in one place, by page and by the words beside the option. `Levels.mark(form, page, ...)`
is called by a page after it made its rows; rows that also come and go for other reasons use `show_row`."""
from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW
from shiboken6 import isValid

KEY = "ui/advanced"

# ---- the parts of a movie: words beside the row -> has it been changed? (p: the part, new: a new part of its kind)
# (a scale bar shown in a close-up is the program's own doing: zoom-ins and ready-made tours)
_ov = lambda p, new: any(v not in (None, "default") for k, v in (p.get("overlays") or {}).items() if not (k == "scale_bar" and v == "show" and p.get("type") == "focus"))  # noqa: E731


def _differs(*keys):
    return lambda p, new: any((p.get(k) or None) != (new.get(k) or None) for k in keys)


def _fx(name, key, off):
    return lambda p, new: isinstance(p.get(name), dict) and p[name].get(key, off) != off


def _moves(p):
    from .moves import move_of
    return move_of(p)


def _transition(*keys):
    def fn(p, new):
        from .transitions import transition_of
        a, b = transition_of(p), transition_of({})
        return any(a.get(k) != b.get(k) for k in keys)
    return fn


PART = {
    "Slide along": lambda p, new: p.get("slice_axis") not in (None, "z"),
    "Pause before": _differs("pause_before"), "Pause after": _differs("pause_after"),
    "Slow down at the end": _differs("ease_end"),
    "Slice crop": _differs("slice_crop"), "Slice thickness": _differs("slice_thickness"), "On the picture": _ov,
    "Camera push-in": _fx("push", "on", False), "Highlight": _fx("highlight", "kind", "none"), "Object effect": _fx("effect", "kind", "none"),
    "Vignette": _differs("vignette"),
    "Blur the background": lambda p, new: isinstance(p.get("vignette"), dict) and bool((p["vignette"].get("blur") or {}).get("on")),
    "Axis": lambda p, new: _moves(p).get("axis", "z") != "z", "Centre": lambda p, new: p.get("centre") not in (None, "shown", "middle"),
    "Motion": _differs("steady_zoom", "ease_start"),
    "Move an object": lambda p, new: bool(p.get("object_move")), "Structures leave by": lambda p, new: bool(p.get("go")),
    "Morph": lambda p, new: bool(p.get("morph")), "Chains go": lambda p, new: bool(p.get("chains_go")),
    "Steadiness": lambda p, new: float(p.get("steadiness", 50) or 0) != 50.0, "Ends": _differs("pause_before", "pause_after"),
    "Points go": _differs("place_on", "top_height"),
}
TRANSITION = {"Leave / arrive": _transition("ease_out_prev", "ease_in_next"), "Overlap": _transition("overlap_prev", "overlap_next"),
              "Flight path": _transition("path")}
# ---- a structure
MODEL = ("Side chains", "Same place as", "Close up", "Position", "Rotation", "Own axis")
# ---- the Look step (Levels.pages_made: Normal keeps Membranes, Amount, Outlines, Colour, Depth fade, brightness and strength)
PAINT = ("Paint texture", "Darker at the edges", "Ink wobble", "Cool shadows", "Paper texture", "Texture in movies", "Colour families")
LOOK_COUNT = {"lighting": 7, "vignette": 8, "preview": 1}  # options in each
# ---- the Labels step
ARROW = ("Head", "Heads", "Body", "Edge")
# ---- kinds of part and menu entries (by their text, without the dots)
LEFT = {"left_structures": "Fills", "left_movie": "Cuts"}  # what the line on the left stands for
KINDS = ("section", "clip")
MENUS = ("Merge layer movies", "Send to Blender", "Bring back from Blender", "Import parts", "Remove kept movie pieces",
         "Lock all parts", "Unlock all", "Less motion", "Show rotation axis", "Turning", "Turn around", "Show the box while turning")


def new_like(p):
    """A new part of p's kind, as the window makes it: what its options are compared with."""
    from . import parts as P
    t = p.get("type"); kind = {"slide": "reveal" if p.get("structures") == "above" else "slide_up" if p.get("structures") == "none" else "slide"}.get(t, t)
    try:
        q = P.window_part_defaults(P.new_part(kind), True)
        if t in ("overview", "focus") and P._keeps_going(p):  # (a new spin or rock keeps one speed: parts.new_part)
            q.update({k: "sudden" for k in ("ease_start", "ease_end") if k in q})
        return q
    except ValueError:
        return {}


def _unturned(q):
    return not isinstance(q, (list, tuple)) or len(q) != 4 or abs(abs(float(q[0])) - 1.0) < 1e-6


def part_changed(p, label):
    fn = PART.get(label)
    return bool(fn and fn(p, new_like(p)))


def _item(win, n):
    from .overlays import overlay_settings
    return overlay_settings(win.spec)[n] if win.spec is not None else {}


def _legend_changed(win):
    lg = _item(win, "legend"); own = ((win.spec or {}).get("overlays") or {}).get("legend") or {}
    return bool(lg) and (lg.get("empty_rows") == "keep" and "empty_rows" in own and bool(own.get("fixed")) or not lg.get("box", True)
                         or abs(float(lg.get("box_opacity", 0.47)) - 0.47) > 1e-6 or bool(own.get("order")) or bool(own.get("left_out")))


def _put_away(w):
    """Whether a row's widget (or everything in its layout) was hidden on purpose. (25 Dec 2026: the form was asked, but Qt
    shows a row added to a page in view a little later: Axis, Centre and Motion were taken for hidden and stayed away.)"""
    if isinstance(w, QtW.QWidget):
        return w.isHidden() and w.testAttribute(QtC.Qt.WA_WState_ExplicitShowHide)
    ws = [w.itemAt(i).widget() for i in range(w.count())]; ws = [x for x in ws if x is not None]
    return bool(ws) and all(_put_away(x) for x in ws)


class _Entry:
    """One row of a form, or one widget, that is advanced."""

    def __init__(self, page, widget, form=None, used=None, count=1, label=None):
        self.page, self.widget, self.form, self.used, self.count, self.label = page, widget, form, used, count, label
        self.wanted = True; self.hidden = False; self.levels = None; self.what = None; self.key = (page, label or id(widget))
        if form is not None:
            self.wanted = not _put_away(widget)

    def alive(self):
        """Still on its page (a row taken off waits to be deleted: shown then, it would open as a window of its own)."""
        if not isValid(self.widget) or (self.form is not None and not isValid(self.form)):
            return False
        return not isinstance(self.widget, QtW.QWidget) or self.widget.parentWidget() is not None

    def _row(self):
        f = self.form; got = f.getWidgetPosition(self.widget) if isinstance(self.widget, QtW.QWidget) else f.getLayoutPosition(self.widget)
        return got[0] if isinstance(got, tuple) else -1

    def apply(self, on):
        try:
            changed = bool(self.used and self.used())
        except Exception:  # noqa: BLE001 (damaged settings: rather show it)
            changed = True
        if changed and self.levels is not None:
            self.levels.kept.add(self.key)
        show = on or changed or (self.levels is not None and self.key in self.levels.kept)
        self.hidden = self.wanted and not show
        if self.form is not None:
            r = self._row()
            if r >= 0:
                self.form.setRowVisible(r, self.wanted and show)
        else:
            self.widget.setVisible(self.wanted and show)


class Levels(QtC.QObject):
    changed = QtC.Signal(bool)

    def __init__(self, win):
        super().__init__(win); self.win = win; self.entries = []; self.notes = {}; self.actions = []
        self.kept = set()  # the options in view because they were changed: they stay until another step is opened
        self.on = QtC.QSettings().value(KEY, False, type=bool)
        self.what = None  # whose settings are being marked (a part's id, a structure's key): its rows are made again and again

    # ---- marking
    def begin(self, page, what):
        """The settings of `what` (a part's id, a structure's key, an arrow's id) are made again: the old rows are forgotten."""
        self.what = what; self.entries = [e for e in self.entries if e.alive() and (e.page, e.what) != (page, what)]

    def shown(self, page):
        """Whose settings a page shows now (None: a page with one content)."""
        w = self.win; sel = getattr(w, "selected_label", None)
        return {"part": lambda: getattr(getattr(w, "parts_panel", None), "open_id", None),
                "structure": lambda: getattr(w, "selected_structure", None),
                "label": lambda: None if sel is None else sel[1]}.get(page, lambda: None)()

    def mark(self, form, page, labels=(), widgets=(), used=None, follow=True):
        """The rows of `form` with these words beside them (each with the unnamed rows after it), or with these widgets,
        are advanced. used: fn(label) -> changed? Returns how many rows."""
        from .gui_fold import _row_label
        take, n = None, 0; labels = set(labels); found = []
        for i in range(form.rowCount()):
            lab = _row_label(form, i); it = form.itemAt(i, QtW.QFormLayout.FieldRole) or form.itemAt(i, QtW.QFormLayout.SpanningRole)
            w = None if it is None else (it.widget() or it.layout())
            if lab:
                take = lab if lab in labels else None
            elif lab is None or not follow:
                take = None
            if w is not None and (take is not None or any(w is x for x in widgets)):
                found.append((w, take))
        reg = getattr(form, "_levels", None)
        if reg is None:
            reg = {}; form._levels = reg
        for w, lab in found:
            e = _Entry(page, w, form, (lambda lab=lab: used(lab)) if used is not None else None, label=lab)
            e.levels = self; e.what = self.what; e.key = (page, self.what, lab or f"{len(reg)}"); self.entries.append(e); reg[id(w)] = e; e.apply(self.on); n += 1
        self.sync_note(page)
        return n

    def mark_widget(self, w, page, used=None, count=1):
        """A whole section, fold, panel or button is advanced (count: the options in it)."""
        e = _Entry(page, w, None, used, count); e.levels = self; e.what = self.what; e.key = (page, self.what, getattr(w, "key", None) or id(w)); self.entries.append(e); e.apply(self.on); self.sync_note(page)
        return e

    def mark_action(self, a):
        """A menu entry is advanced (not one with a shortcut: a hidden entry's shortcut does not work)."""
        if a.shortcut().isEmpty():
            self.actions.append(a); a.setVisible(self._in_view(a))

    def _in_view(self, a):
        """Advanced is on, or it is one of the Blender entries and this computer uses Blender (its offer can be missed)."""
        if self.on or "Blender" not in a.text():
            return self.on
        from .gui_blender import used
        return used(self.win)

    # ---- the pages
    def pages_made(self, details):
        """The pages that are made once: the Look step, the labels, Make movie, the data, and what is on the left."""
        w = self.win; secs = w.look_secs; L = w.look35
        page = "look"
        for key, names in (("lighting", "lighting"), ("vignette", "vignette"), ("preview", "aa")):
            self.mark_widget(secs[key][0], page, lambda n=names: look_part_changed(w, n), LOOK_COUNT[key])
        f = secs["shadows"][1]; c = w.look_controls
        shadows = lambda *k: (lambda _l: look_changed(w, *k))  # noqa: E731
        self.mark(f, page, ("Reach",), used=shadows("reach"), follow=False); self.mark(f, page, widgets=(L.shadow_steps,), used=shadows("shadow_steps"))
        at = f.getWidgetPosition(c.ssao)[0]  # (the shadows on the slice and between structures, with their headings)
        rows = [f.itemAt(i, r).widget() for i in range(at, f.rowCount()) for r in (QtW.QFormLayout.FieldRole, QtW.QFormLayout.SpanningRole) if f.itemAt(i, r)]
        self.mark(f, page, widgets=rows, used=lambda _l: look_part_changed(w, "shadows"))
        f = secs["outlines"][1]
        for x, k in ((L.outer, "outline_outer"), (L.between, "between"), (L.outline_small, "outline_small")):
            self.mark(f, page, widgets=(x,), used=shadows(k))
        f = secs["depth"][1]; S = L.shading
        for x, k in ((L.material, "material"), (L.pastel, "pastel"), (L.richer, "richer"), (L.fit_bg, "fit_background"), (L.matte, "lighting"),
                     (S.kind, "shading"), (S.material, "matcap"), (S.glow, "glow"), (S.palette, "palette"), (S.grey, "grey_colours"), (S.keep, "in_colour"),
                     (S.paleness, "paleness"), (S.paper, "paper_colour"), (S.steps, "bands"), (S.softness, "band_edge"), (S.darkest, "band_dark"),
                     (S.light_from, "light_from"), (S.highlight, "highlight"), (S.round_off, "outline")):
            self.mark(f, page, widgets=(x,), used=shadows(k))
        self.mark(f, page, PAINT, used=lambda _l: look_changed(w, "texture_motion", "family_pull", "granulation", "edge_pool", "outline_wobble", "paper", "band_hue"))
        self.mark(secs["tomogram"][1], page, ("In this look",), used=shadows("slice_tone"))
        self.mark(secs["tomogram"][1], page, ("Slice thickness",), used=lambda _l: int((w.spec["style"].get("slice_thickness") or 1)) != 1)
        oc = w.overlay_controls; page = "label"
        item = lambda n, key, usual: (lambda _l=None: _item(w, n).get(key, usual) not in (usual, None))  # noqa: E731
        for n, form in oc.pages.items():
            self.what = n; self.mark(form, page, ("Font",), used=item(n, "font", None), follow=False)
        self.what = "legend"
        self.mark(oc.pages["legend"], page, ("Empty rows", "Box"), (oc.leg_box, oc.leg_list.parentWidget()), lambda _l: _legend_changed(w), follow=False)
        self.mark(oc.pages["legend"], page, ("Order",), used=lambda _l: _legend_changed(w), follow=False)
        self.what = "scale_bar"; self.mark(oc.pages["scale_bar"], page, ("Lies",), used=item("scale_bar", "mode", "screen"), follow=False)
        self.mark(oc.pages["scale_bar"], page, widgets=(oc.bar_label,), used=item("scale_bar", "label", True))
        self.mark(oc.pages["scale_bar"], page, widgets=(oc.bar_edge,), used=lambda _l: ((w.spec or {}).get("overlays") or {}).get("scale_bar", {}).get("edge") is False)
        for n, box in oc.edges.items():
            self.what = n; self.mark(oc.pages[n], page, widgets=(box,), used=lambda _l, n=n: ((w.spec or {}).get("overlays") or {}).get(n, {}).get("edge") is False)
        self.what = "caption"; self.mark(oc.pages["caption"], page, widgets=(oc.cap_fade,), used=lambda _l: float(_item(w, "caption").get("fade") or 0) > 0)
        self.what = None; page = "make"; out = lambda k, usual: (lambda _l=None: w.spec is not None and (w.spec["output"].get(k) or usual) != usual)  # noqa: E731
        form = w.quality_cb.parentWidget().layout()
        for lab, fn in (("File size", out("file_size", "balanced")), ("Codec", out("codec", "h264")), ("Arrows and text", out("layers", "in")),
                        ("Smooth edges in the movie", lambda _l=None: w.spec is not None and (((w.spec.get("look") or {}).get("aa") or {}).get("movie") or "ssaa") != "ssaa"),
                        ("Frames per second", lambda _l=None: w.spec is not None and (int(w.spec["output"].get("fps", 30)) != 30 or bool(w.spec["output"].get("motion_blur"))))):
            self.mark(form, page, (lab,), used=fn)
        self.mark_widget(w.flip_group, "data", lambda: bool((w.spec or {}).get("flip")), 3)
        self.mark_widget(w.clip_link_group, "data", lambda: any(v for v in ((w.spec or {}).get("clip") or {}).values()) if isinstance((w.spec or {}).get("clip"), dict) else False)
        self.mark_widget(w.fills_panel, "left_structures", lambda: bool((w.spec or {}).get("fills")))
        self.mark_widget(w.cuts_panel, "left_movie", lambda: bool((w.spec or {}).get("cuts")) or bool((w.spec or {}).get("clip")))
        self.changed.connect(lambda _on: w._sync_stage_bars())
        b = self.notes["left_labels"]; self.changed.connect(lambda on: self._draw_note(b)); self._draw_note(b)

    def _draw_note(self, b):
        """The Labels step: the Draw tools over the picture are advanced."""
        if hasattr(self.win, "ann_panel"):
            self.win.ann_panel.sync_note()
        b.setText("Show fewer options" if self.on else "Draw tools and more (Advanced)")
        b.setToolTip("Curved and freehand arrows, lines, ellipses and rectangles drawn on the picture, and the boxes of the layout")

    def part_more(self, panel, fold, labels):
        """A part's More settings: in Normal only what has been changed in it."""
        pid = panel.open_id; p = panel.part(pid)
        if p is not None:
            self.mark(fold.form, "part", labels, used=lambda lab: part_changed(panel.part(pid) or p, lab))
            self.mark_widget(fold, "part", lambda: any(part_changed(panel.part(pid) or p, x) for x in labels), 0)

    def part_rows(self, panel, pid):
        """The settings of a part, made again: which rows are advanced."""
        from .gui_fold import Fold
        r = panel.rows.get(pid); p = panel.part(pid)
        if r is None or p is None:
            return
        now = lambda: panel.part(pid) or p  # noqa: E731
        form = r["form"]; labels = [x for x in PART if x not in ("Slice crop", "Slice thickness")]
        self.mark(form, "part", labels, used=lambda lab: part_changed(now(), lab))
        for fd in form.parentWidget().findChildren(Fold):
            if fd.key == "part_effects":
                self.mark_widget(fd, "part", lambda: bool(now().get("look")), fd.form.rowCount())
            elif fd.key == "part_each":
                self.mark_widget(fd, "part", lambda: any(v in ("glass", "hide") for v in (now().get("each") or {}).values()))
            elif fd.key == "exact_angles":
                self.mark_widget(fd, "part")
            elif fd is r.get("transition_fold"):
                self.mark(fd.form, "part", TRANSITION, used=lambda lab: TRANSITION[lab](now(), None))
        self.sync_note("part")

    def structure_rows(self, key, groups, forms):
        """The settings of a structure or a model."""
        w = self.win; self.begin("structure", key); sc = lambda: (w.spec["classes"].get(key) or {}) if w.spec else {}  # noqa: E731
        style = lambda: any(v not in (None, "normal", "own", {}) and k in ("kind", "colour_by") for k, v in (sc().get("style") or {}).items())  # noqa: E731
        self.mark_widget(groups["struct_style"], "structure", style, 2)
        if "struct_surface" in forms:
            from .gui_fold import Fold
            f = forms["struct_surface"]; self.mark(f, "structure", ("Detail",), used=lambda _l: sc().get("detail") == 2)
            for fd in groups["struct_surface"].findChildren(Fold):
                if fd.key == "struct_smoothing":
                    self.mark_widget(fd, "structure", lambda: sc().get("smoothing") not in (None, w.st.ds.smooth))
        if "struct_model" in forms:
            from . import models as M
            def used(lab):
                m = next((q for q in M.models_of(w.spec) if M.key_of(q) == key), {}); look = m.get("look") or {}
                return {"Side chains": any(look.get(x) for x in ("sticks_for", "chains", "legend_chains")),  # (with what the other chains do)
                        "Close up": look.get("close", "same") not in (None, "same"),
                        "Rotation": not _unturned((m.get("place") or {}).get("rot")), "Position": not _unturned((m.get("place") or {}).get("rot")),
                        "Same place as": bool(m.get("follow"))}.get(lab, False)
            self.mark(forms["struct_model"], "structure", MODEL, used=used)
        box = groups["struct_look"]; ticks = {b.text(): b for b in box.findChildren(QtW.QCheckBox)}
        for text, flag in (("soft shadows", "no_shadow"), ("outline", "no_outline")):
            if text in ticks:
                self.mark_widget(ticks[text], "structure", lambda flag=flag: bool(sc().get(flag)))
        self.mark(forms["struct_look"], "structure", ("Colour family",))
        self.sync_note("structure")

    def arrow_rows(self, form, a, fine, words, plate):
        """The settings of an arrow, a shape or a text box."""
        from . import annotations as an
        w = self.win; aid = a["id"]; self.begin("label", aid)
        st = lambda: ((an.find(w.spec, aid) or a).get("style") or {}) if w.spec else {}  # noqa: E731
        self.mark(form, "label", widgets=(words,), used=lambda _l: any(st().get(k) for k in ("underline", "strike", "text_outline", "shadow", "italic")))
        self.mark(form, "label", ARROW, used=lambda lab: {"Head": st().get("head_shape") not in (None, "triangle") or float(st().get("head", 1) or 1) != 1,
                  "Heads": False, "Body": st().get("body") == "filled", "Edge": bool(st().get("outline_colour"))}.get(lab, False), follow=False)
        self.mark_widget(fine, "label", lambda: any(st().get(k) is not None for k in ("letter_spacing", "line_spacing", "padding", "corner")), 2 if a["kind"] != "text" else 4)
        if plate is not None:
            self.mark(form, "label", widgets=(plate,), used=lambda _l: st().get("label_box") is False)
        self.sync_note("label")

    def menus_made(self):
        """The menus: entries most movies never need."""
        for top in self.win.menuBar().actions():
            for a in top.menu().actions() if top.menu() else ():
                if a.text().replace("&", "").rstrip(".\u2026 ") in MENUS:
                    self.mark_action(a)
            if top.text().replace("&", "") == "View":
                from PySide6 import QtGui as QtG
                m = top.menu(); act = QtG.QAction("Show advanced options", self.win, checkable=True); act.setChecked(self.on)
                act.setToolTip("Show every option of the window. Off: the options most movies need, and those you changed"); act.setStatusTip(act.toolTip())
                act.toggled.connect(self.set_on); self.changed.connect(act.setChecked); m.insertAction(m.actions()[1] if len(m.actions()) > 1 else None, act)
                self.act = act

    def tell_once(self):
        """The first time data are open: where the rest of the options are."""
        s = QtC.QSettings()
        w = self.win
        if not self.on and not s.value("ui/levels_told", False, type=bool):
            if w.spec is None:
                return
            if not w.snack.isHidden() or w.clicks.mode is not None or w.busy or w.gen is not None:  # (something else is being read)
                QtC.QTimer.singleShot(5000, self, self.tell_once); return
            s.setValue("ui/levels_told", True)
            self.win.say("You see the options most movies need. All the others are under Advanced, top right.", "ok",
                         ("Show them", lambda: self.set_on(True)))

    # ---- showing
    def fresh(self):
        """Another step or project: what was set back to the usual leaves the page now."""
        self.kept.clear(); self.apply()

    def set_on(self, on, say=False):
        on = bool(on)
        if on == self.on:
            return
        self.on = on; self.kept.clear(); QtC.QSettings().setValue(KEY, on); self.apply(); self.changed.emit(on)
        if say:
            self.win.say("Every option is shown now. Click Advanced, top right, to see fewer again." if on else
                         "The options most movies need are shown. Those you changed stay in view.", "ok")

    def apply(self, page=None):
        """Show and hide by the choice now, and by what has been changed (after an undo, another look ...)."""
        self.entries = [e for e in self.entries if e.alive()]
        for e in self.entries:
            if page is None or e.page == page:
                e.apply(self.on)
        if page is None:
            for a in self.actions:
                a.setVisible(self._in_view(a))
        for k in list(self.notes) if page is None else [page]:
            self.sync_note(k)

    def entry_of(self, w):
        """The hidden entry a widget belongs to, or None."""
        while w is not None:
            for e in self.entries:
                if e.hidden and e.alive() and e.widget is w:
                    return e
            w = w.parentWidget() if isinstance(w, QtW.QWidget) else None
        return None

    def reveal(self, w):
        """Before a search result is shown: Advanced comes on when it is one of the hidden options."""
        if self.entry_of(w) is not None:
            self.set_on(True, say=True)

    # ---- the line under each page
    def note(self, page):
        """The line under a page: how many options are hidden; a click shows them all."""
        b = QtW.QToolButton(); b.setAutoRaise(True); b.setObjectName("levels_note"); b.setCursor(QtC.Qt.PointingHandCursor)
        b.clicked.connect(lambda: (self.set_on(not self.on), page == "make" and self.on and self.win.quality_sec.set_open(True))); self.notes[page] = b; self.sync_note(page)
        return b

    def hidden(self, page):
        """How many options of a page are hidden now."""
        what = self.shown(page)
        return sum(e.count for e in self.entries if e.page == page and e.what == what and e.alive() and e.hidden)

    def sync_note(self, page):
        b = self.notes.get(page)
        if b is None or not isValid(b):
            return
        if page == "left_labels":  # (the Draw tools are over the picture, not on this page)
            self._draw_note(b); b.setVisible(True); return
        n = self.hidden(page); what = self.shown(page); have = any(e.page == page and e.what == what and e.alive() and e.wanted for e in self.entries)
        more = LEFT.get(page) or f"{n} more option{'s' if n != 1 else ''}"
        b.setText(f"{more} (Advanced)" if not self.on else "Show fewer options")
        b.setToolTip("Show every option of the window. Advanced, top right, does the same" if not self.on else
                     "Show only the options most movies need, and those you changed")
        b.setVisible(bool(n) if not self.on else have)


def show_row(form, w, on):
    """form.setRowVisible(w, on) for a row that may also be advanced: it shows when both say so."""
    e = getattr(form, "_levels", {}).get(id(w))
    if e is None or not e.alive():
        form.setRowVisible(w, bool(on)); return
    e.wanted = bool(on); e.apply(e.levels.on); e.levels.sync_note(e.page)


def look_changed(win, *keys):
    """Whether these settings of the look differ from what the chosen look gives them."""
    from . import look as lk
    if win.spec is None:
        return False
    L = lk.style35(win.spec); base = _look_base(lk, L)
    return any(L.get(k) != base.get(k) for k in keys)


def _look_base(lk, L):
    """The settings of the chosen look; of a look of one's own, those of the look it is nearest to."""
    full = lambda n: {**lk.STYLE35_DEFAULTS, "fit_background": n != "classic", **lk.LOOK_PRESETS[n]}  # noqa: E731
    if L.get("preset") in lk.LOOK_PRESETS:
        return full(L["preset"])
    return min((full(n) for n in lk.LOOK_PRESETS), key=lambda b: sum(L.get(k) != v for k, v in b.items()))


def look_part_changed(win, name):
    """Whether the lighting, shadows, vignette or preview quality differ from the usual."""
    from . import look as lk
    if win.spec is None:
        return False
    a, b = lk.look_settings(win.spec)[name], lk.DEFAULTS[name]
    return a["preview"] != b["preview"] if name == "aa" else a != b
