"""Guiding the user (3.7 phase 4; design guide-2 "Guiding the user" and the components Snackbar, PickBanner,
CoachCard, EmptyState and Badge).

- `Snackbar`: what was just done, at the bottom centre of the stage, for 4 s (10 s with an action, 8 s for a
  problem), longer while the mouse is over it. It replaces the message line above the picture (`win.msg_lbl` is its
  text, for one release).
- `PickBanner`: at the top centre of the stage while a click in the preview chooses something (a click mode); Esc,
  its close button or the click it waits for end it.
- `CoachCard`: at most one, at the top of the left panel: the first time a step is opened, one sentence on what the
  step is for (tip), or what makes the movie worse (caution). Closed cards stay closed for the project.
- `EmptyState`: the stage before any data: Add files, Try demo data; dragging files over the window shows where
  to drop them.
- `step_badges`: a tick on the rail for a step that is done, "!" for one that needs attention, a number for things
  that stop the movie. A hint only: nothing is ever blocked by it.

Every floating widget is an opaque child of the stage (nothing translucent over the picture)."""
from PySide6 import QtCore as QtC
from PySide6 import QtGui as QtG
from PySide6 import QtWidgets as QtW

from . import gui_tokens as tk
from .gui_icons import pixmap, set_icon
from .gui_theme import is_dark, restyle, variant

SNACK_MS, SNACK_ACTION_MS, SNACK_PROBLEM_MS = 4000, 10000, 8000
SNACK_OFFER_MS = 120000  # an offer that is the natural next step (Zoom into it): it went away before it was read


def _bold(label, factor=1.0):
    f = label.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * factor); label.setFont(f)


class _Floating(QtW.QFrame):
    """An opaque frame that keeps its place on its parent (the stage) when the parent is resized."""
    where = "bottom"

    def __init__(self, parent):
        super().__init__(parent); self.setFrameShape(QtW.QFrame.NoFrame); self.setAttribute(QtC.Qt.WA_StyledBackground)
        self.setObjectName(type(self).__name__.lower()); parent.installEventFilter(self); self.hide()

    def eventFilter(self, obj, e):  # noqa: N802 (Qt name)
        if obj is self.parentWidget() and e.type() == QtC.QEvent.Resize and self.isVisible():
            self.place()
        return False

    def place(self):
        p = self.parentWidget(); self.adjustSize()
        w = min(self.sizeHint().width(), max(200, p.width() - 32), 560); self.resize(w, self.sizeHint().height())
        x = (p.width() - w) // 2
        y = p.height() - self.height() - 16 if self.where == "bottom" else self.top_y()
        self.move(max(8, x), max(4, y)); self.raise_()

    def top_y(self):
        return 52


class Snackbar(_Floating):
    """One message at a time; a new one replaces the old one. It never takes the focus."""

    def __init__(self, parent):
        super().__init__(parent)
        h = QtW.QHBoxLayout(self); h.setContentsMargins(16, 8, 8, 8); h.setSpacing(12)
        self.label = QtW.QLabel(""); self.label.setObjectName("message"); self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(QtC.Qt.NoTextInteraction)
        self.action = QtW.QPushButton(""); self.action.setFlat(True); self.action.setFocusPolicy(QtC.Qt.NoFocus)
        self.action.setToolTip("Do this now"); self.action.hide()
        self.close_btn = QtW.QToolButton(); self.close_btn.setAutoRaise(True); set_icon(self.close_btn, "close", 18, "surface")
        self.close_btn.setFocusPolicy(QtC.Qt.NoFocus); self.close_btn.setToolTip("Close this message")
        self.close_btn.setAccessibleName("Close"); self.close_btn.clicked.connect(self.hide)
        h.addWidget(self.label, 1); h.addWidget(self.action); h.addWidget(self.close_btn)
        self.timer = QtC.QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self._timeout)
        self._fn = None; self.action.clicked.connect(self._act)
        self.more = []  # (2026-12-16: further choices beside the first, e.g. Fade / Fly away / Shrink / Sink)
        self._h = h

    def show_message(self, text, kind=None, action=None, stay=False):
        """text (empty: hide), kind None / "ok" / "err", action (label, function), a list of them, or None."""
        for b in self.more:
            b.hide(); b.setParent(None); b.deleteLater()
        self.more = []
        if isinstance(action, list):
            rest = action[1:]; action = action[0] if action else None
            for label, fn in rest:
                b = QtW.QPushButton(label); b.setFlat(True); b.setFocusPolicy(QtC.Qt.NoFocus); b.setToolTip("Do this now")
                b.clicked.connect(lambda _=False, fn=fn: (self.hide(), fn())); self._h.insertWidget(self._h.count() - 1, b)
                self.more.append(b)
        self.label.setText(text or "")
        if not text:
            self.timer.stop(); self.hide(); return
        if action:
            self.action.setText(action[0]); self._fn = action[1]; self.action.show()
        else:
            self._fn = None; self.action.hide()
        self.show(); self.place()
        self.timer.start(SNACK_OFFER_MS if stay else SNACK_ACTION_MS if action else SNACK_PROBLEM_MS if kind == "err" else SNACK_MS)
        self.setAccessibleName(text)  # read out as a status

    def place(self):
        """One line when the text fits in 560 px beside its buttons; else it wraps in the room the buttons leave
        (a fixed 400 px label once ran under a long action button)."""
        p = self.parentWidget(); h = self._h; m = h.contentsMargins()
        side = [b for b in [self.action, *self.more, self.close_btn] if not b.isHidden()]
        others = sum(b.sizeHint().width() for b in side) + h.spacing() * len(side) + m.left() + m.right()
        room = max(120, min(560, max(200, p.width() - 32)) - others)
        lw = min(self.label.fontMetrics().horizontalAdvance(self.label.text()) + 6, room)
        self.label.setMinimumWidth(lw); self.label.setMaximumWidth(lw)
        tall = max([self.label.heightForWidth(lw)] + [b.sizeHint().height() for b in side]) + m.top() + m.bottom()
        w = lw + others; self.resize(w, tall); h.activate()
        y = p.height() - tall - 16 if self.where == "bottom" else self.top_y()
        self.move(max(8, (p.width() - w) // 2), max(4, y)); self.raise_()

    def drop_undo(self):
        """Another change was made: a message that offers to undo the one before goes."""
        if not self.isHidden() and any(not b.isHidden() and b.text() == "Undo" for b in [self.action, *self.more]):
            self.timer.stop(); self.hide()

    def _act(self):
        fn, self._fn = self._fn, None; self.hide()
        if fn is not None:
            fn()

    def _timeout(self):
        if self.underMouse():  # stays while the mouse is over it
            self.timer.start(1500); return
        self.hide()


class PickBanner(_Floating):
    """The preview waits for a click: what for, and how to stop (Esc, or the close button)."""
    where = "top"

    def __init__(self, parent, on_close):
        super().__init__(parent)
        h = QtW.QHBoxLayout(self); h.setContentsMargins(14, 6, 6, 6); h.setSpacing(10)
        self.icon = QtW.QLabel(""); self.label = QtW.QLabel(""); _bold(self.label)
        self.label.setWordWrap(True)  # a long message goes on in a second line (it was cut off at the banner's width)
        esc = self.esc = QtW.QLabel("Esc"); esc.setObjectName("keycap")
        self.close_btn = QtW.QToolButton(); self.close_btn.setAutoRaise(True); set_icon(self.close_btn, "close", 18, "on-tertiary-container")
        self.close_btn.setToolTip("Stop: a click moves the view again"); self.close_btn.clicked.connect(on_close)
        self.close_btn.setFocusPolicy(QtC.Qt.NoFocus); self.close_btn.setAccessibleName("Stop")
        for w in (self.icon, self.label, esc, self.close_btn):
            h.addWidget(w)
        h.setStretchFactor(self.label, 1); esc.setSizePolicy(QtW.QSizePolicy.Fixed, QtW.QSizePolicy.Fixed)

    def top_y(self):
        return 52

    def place(self):
        """As wide as the text needs up to 560 px; then high enough for the wrapped lines."""
        p = self.parentWidget(); m = self.layout().contentsMargins()
        others = (sum(w.sizeHint().width() for w in (self.icon, self.esc, self.close_btn))
                  + 3 * self.layout().spacing() + m.left() + m.right())
        fm = self.label.fontMetrics(); want = fm.horizontalAdvance(self.label.text()) + others + 8
        w = min(want, max(200, p.width() - 32), 560)
        h = max(self.layout().heightForWidth(w), self.sizeHint().height()) if self.layout().hasHeightForWidth() else self.sizeHint().height()
        self.resize(w, h)
        self.move(max(8, (p.width() - w) // 2), max(4, self.top_y())); self.raise_()

    def show_text(self, text):
        if not text:
            self.hide(); return
        self.label.setText(text); self.icon.setPixmap(pixmap("ads_click", 20, tk.colour("on-tertiary-container", is_dark())))
        self.show(); self.place()
        note = getattr(self.parentWidget().window(), "prev", None)
        if note is not None and note.note.isVisible():  # the hint on how to move around: the banner says what a click does now
            note.set_note("")


class CoachCard(QtW.QFrame):
    """The one piece of advice for the step that is open (tip or caution), with at most two actions and a close button."""

    def __init__(self, on_close):
        super().__init__(); self.setObjectName("coachcard"); self.key = None; self._fns = []
        self.setFrameShape(QtW.QFrame.NoFrame); self.setAttribute(QtC.Qt.WA_StyledBackground)
        g = QtW.QGridLayout(self); g.setContentsMargins(12, 8, 6, 8); g.setHorizontalSpacing(8)
        self.icon = QtW.QLabel(""); self.icon.setAlignment(QtC.Qt.AlignTop)
        self.title = QtW.QLabel(""); _bold(self.title)
        self.text = QtW.QLabel(""); self.text.setWordWrap(True)
        self.close_btn = QtW.QToolButton(); self.close_btn.setAutoRaise(True); self.close_btn.setAccessibleName("Close")
        self.close_btn.setToolTip("Close this card: it does not come back for this project")
        self.close_btn.clicked.connect(lambda: on_close(self.key))
        self.btns = [QtW.QPushButton(""), QtW.QPushButton("")]
        row = QtW.QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
        for i, b in enumerate(self.btns):
            b.setFlat(True); b.clicked.connect(lambda _=False, i=i: self._fns[i]() if i < len(self._fns) else None); row.addWidget(b)
        row.addStretch(1)
        g.addWidget(self.icon, 0, 0, 2, 1); g.addWidget(self.title, 0, 1); g.addWidget(self.close_btn, 0, 2, QtC.Qt.AlignTop)
        g.addWidget(self.text, 1, 1, 1, 2); g.addLayout(row, 2, 1, 1, 2); g.setColumnStretch(1, 1)
        self.hide()

    def show_card(self, card):
        """card: dict(key, tone "tip"/"caution", title, text, actions [(label, fn)]) or None."""
        if card is None:
            self.key = None; self.hide(); return
        self.key = card["key"]; tone = card.get("tone", "tip")
        self.setProperty("tone", tone); restyle(self)
        for w in self.findChildren(QtW.QWidget):
            restyle(w)
        on = tk.colour({"tip": "on-primary-container", "caution": "on-tertiary-container"}.get(tone, "on-error-container"), is_dark())
        self.icon.setPixmap(pixmap({"tip": "lightbulb", "caution": "warning"}.get(tone, "warning"), 20, on))
        self.close_btn.setIcon(QtG.QIcon(pixmap("close", 18, on))); self.close_btn.setIconSize(QtC.QSize(18, 18))
        self.close_btn.setVisible(tone != "error")  # an error card goes when its cause goes
        self.title.setText(card["title"]); self.text.setText(card["text"])
        self._fns = [fn for _t, fn in card.get("actions", [])][:2]
        for i, b in enumerate(self.btns):
            acts = card.get("actions", [])
            b.setVisible(i < len(acts))
            if i < len(acts):
                b.setText(acts[i][0]); b.setToolTip(acts[i][0])
        self.show()


class EmptyState(QtW.QWidget):
    """The stage before any data: one headline, one sentence, Add files and Try demo data."""

    def __init__(self, on_add, on_demo):
        super().__init__(); self.setObjectName("empty_state"); self._drop = False
        v = QtW.QVBoxLayout(self); v.addStretch(2)
        box = QtW.QWidget(); box.setMaximumWidth(440); bv = QtW.QVBoxLayout(box); bv.setSpacing(10)
        shapes = QtW.QLabel(""); shapes.setPixmap(self._shapes()); shapes.setAlignment(QtC.Qt.AlignCenter)
        self.head = QtW.QLabel("Drop your tomogram and segmentation here"); f = self.head.font(); f.setWeight(f.Weight.Light); f.setPointSizeF(f.pointSizeF() * 1.9); self.head.setFont(f)
        self.head.setWordWrap(True); self.head.setAlignment(QtC.Qt.AlignCenter)
        self.text = QtW.QLabel("A tomogram, a segmentation (Dragonfly session, labels or scores), or both. "
                               "Your files are only read, never changed.")
        self.text.setWordWrap(True); self.text.setAlignment(QtC.Qt.AlignCenter)
        self.add_btn = QtW.QPushButton("Add files..."); variant(self.add_btn, "filled", "l"); self.add_btn.clicked.connect(on_add)
        self.add_btn.setToolTip("Open tomograms and segmentations; TomoReveal sees which is which")
        self.demo_btn = QtW.QPushButton("Try demo data"); self.demo_btn.setFlat(True); self.demo_btn.clicked.connect(on_demo)
        self.demo_btn.setToolTip("A small made-up tomogram with a segmentation, to look around first")
        for w in (shapes, self.head, self.text):
            bv.addWidget(w)
        bv.addSpacing(8); bv.addWidget(self.add_btn, 0, QtC.Qt.AlignCenter); bv.addWidget(self.demo_btn, 0, QtC.Qt.AlignCenter)
        h = QtW.QHBoxLayout(); h.addStretch(1); h.addWidget(box); h.addStretch(1); v.addLayout(h); v.addStretch(3)
        self._normal = (self.head.text(), self.text.text())

    @staticmethod
    def _shapes():
        dpr = 2; pm = QtG.QPixmap(150 * dpr, 50 * dpr); pm.setDevicePixelRatio(dpr); pm.fill(QtC.Qt.transparent)
        p = QtG.QPainter(pm); p.setRenderHint(QtG.QPainter.Antialiasing)
        for y, col in ((31, "#8c8c8c"), (22, "#e0a030"), (13, "#8c8c8c"), (4, "#8c8c8c")):  # slices of a tomogram, one marked
            c = QtG.QColor(col); fill = QtG.QColor(c); fill.setAlpha(40); p.setPen(QtG.QPen(c, 1.5)); p.setBrush(fill)
            p.drawPolygon(QtG.QPolygonF([QtC.QPointF(56, y), QtC.QPointF(112, y), QtC.QPointF(94, y + 14), QtC.QPointF(38, y + 14)]))
        p.end()
        return pm

    def set_kept(self, kept):
        """After File > New with a movie kept: say so."""
        if kept:
            self.head.setText("Your movie is kept"); self.text.setText("Add data to see it again, or File ▸ New to start over.")
        else:
            self.head.setText(self._normal[0]); self.text.setText(self._normal[1])

    def set_drop(self, on):
        """Files are dragged over the window: show where they go."""
        if on == self._drop:
            return
        self._drop = on; self.head.setText("Drop to load" if on else self._normal[0]); self.update()

    def paintEvent(self, e):  # noqa: N802 (Qt name)
        super().paintEvent(e)
        if self._drop:
            p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
            p.setPen(QtG.QPen(self.palette().highlight().color(), 2, QtC.Qt.DashLine)); p.setBrush(QtC.Qt.NoBrush)
            p.drawRoundedRect(QtC.QRectF(self.rect()).adjusted(6, 6, -6, -6), 16, 16); p.end()


# ---------------------------------------------------------------------------------------------------------------
# what the window advises (cards) and which steps are done (badges)
# ---------------------------------------------------------------------------------------------------------------
TIPS = {  # first time a step is opened (design guide-2 "One coach card")
    "data": ("Check the data", "TomoReveal chose the files that look final; switch another one on with one click if it "
             "chose wrongly."),
    "structures": ("Names and colours", "These names and colours go into the legend."),
    "movie": ("This is your movie", "Press Play, then change what you don't like."),
    "look": ("Choose a look", "You can come back to this at any time."),
    "labels": ("Drag to move", "Drag anything on the picture to move it."),
}


def voxel_problem(win):
    """The voxel size can't be right (1 Å, the files' default) or is not known: a sentence, or None."""
    from . import overlays as ov
    if win.spec is None or win.st.ds is None:
        return None
    v = ov.voxel_size(win.spec, win.st.ds)
    if not v:
        return "The voxel size is not known, so there is no scale bar and no depth in nm."
    if ov.voxel_in_doubt(win.spec, win.st.ds):
        return "The file says 1 Å per voxel, which is probably wrong. Type the real size, or the scale bar will be wrong."
    return None


def card_for(win, step_key, closed):
    """The card for the step that is open: a caution beats a tip; closed cards stay closed for the project."""
    vp = voxel_problem(win)
    if vp and step_key in ("data", "labels") and f"caution:voxel:{step_key}" not in closed:
        return dict(key=f"caution:voxel:{step_key}", tone="caution", title="Check the voxel size", text=vp,
                    actions=[("Set the voxel size", lambda: win.goto_voxel())])
    if step_key in TIPS and f"tip:{step_key}" not in closed:
        title, text = TIPS[step_key]
        acts = [("Play", win.start_play), ("Ready-made movies", lambda: win.show_ready_made())] if step_key == "movie" else []
        return dict(key=f"tip:{step_key}", tone="tip", title=title, text=text, actions=acts)
    return None


def step_badges(win):
    """{step index: None / "done" / "attention" / number of things that stop the movie} (design guide-2)."""
    out = {}
    if win.spec is None:
        return out
    seen = win.steps_seen
    out[win.STEP_DATA] = "attention" if voxel_problem(win) else "done"
    out[win.STEP_STRUCTURES] = "done" if "structures" in seen else None
    out[win.STEP_MOVIE] = "done" if "movie" in seen else None
    out[win.STEP_LOOK] = "done" if "look" in seen else None
    out[win.STEP_LABELS] = "done" if "labels" in seen else None
    try:
        stops = [r for r in win.preflight.checks() if r[1] == "stop"] if hasattr(win, "preflight") else []
    except Exception:  # (a badge must never stop what called it, such as a project being opened, 2026-12-24)
        import traceback
        traceback.print_exc(); stops = []
    if stops:
        out[win.STEP_MAKE] = len(stops)
    else:
        out[win.STEP_MAKE] = "done" if win.saved_movie_spec is not None and win.saved_movie_spec == win.spec_key() else None
    return out
