"""The frame of the window (3.7): app bar, rail of six steps, left panel, stage, inspector, timeline along the bottom.

Layout (PLAN-3.7 phase 1, design guide-1-window):

    app bar:   project name ............ Undo Redo  theme  [Make movie]
    rail | left panel (the step's page) | stage (picture) | inspector
    timeline across the whole width

`Steps` drives the rail and the left panel. It answers the calls the window made on its old QTabWidget (count,
currentIndex, setCurrentIndex, tabText, isTabVisible, setTabVisible, indexOf, currentChanged), so code that opened a
tab opens a step. A step that is not "visible" is shown greyed out on the rail, with the reason in its tooltip."""
from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW

# (key, rail text, what the Next button and the tooltip say)
RAIL_ICONS = ("folder_open", "category", "movie_edit", "palette", "label", "movie")  # design: NavigationRail
STEPS = (("data", "Data", "Load a tomogram, a segmentation, or both"),
         ("structures", "Structures", "Names, colours and surfaces of the structures"),
         ("movie", "Movie", "The parts of the movie, in order"),
         ("look", "Look", "Choose a look, then fine-tune it"),
         ("labels", "Labels", "Legend, scale bar, title, captions, arrows and text"),
         ("make", "Make movie", "Choose what the movie is for, then make it"))
STEP_DATA, STEP_STRUCTURES, STEP_MOVIE, STEP_LOOK, STEP_LABELS, STEP_MAKE = range(6)
RAIL_W = 88    # (with the gap at its left 96, as in the design)
GAP = 8        # between the panes, and round them (design: space-2)
PANEL_W = 360   # left panel and inspector (Q2: 360 px each on the user's screen)
LOAD_FIRST = "Load data first"


class RailButton(QtW.QToolButton):
    """A step on the rail, with a small badge at its top right: a tick (done), "!" (needs attention) or a number
    (things that stop the movie). Design: Badge; a hint only."""

    def __init__(self):
        super().__init__(); self.badge = None

    def set_badge(self, badge):
        if badge != self.badge:
            self.badge = badge; self.update()

    def paintEvent(self, e):  # noqa: N802 (Qt name)
        super().paintEvent(e)
        if self.badge is None:
            return
        from PySide6 import QtGui as QtG
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        text = "✓" if self.badge == "done" else "!" if self.badge == "attention" else str(self.badge)
        from . import gui_tokens as tk
        col = {"done": QtG.QColor(tk.colour("secondary-container", is_dark())), "attention": QtG.QColor("#b8860b")}.get(self.badge, QtG.QColor("#d0453a"))
        f = QtG.QFont(self.font()); f.setPointSizeF(max(6.5, f.pointSizeF() * 0.75)); f.setBold(True); p.setFont(f)
        w = max(16, QtG.QFontMetrics(f).horizontalAdvance(text) + 8); r = QtC.QRectF(self.width() - w - 6, 4, w, 16)
        p.setPen(QtG.QPen(self.palette().window().color(), 2)); p.setBrush(col); p.drawRoundedRect(r, 8, 8)
        p.setPen(QtG.QColor(tk.colour("on-surface-variant", is_dark())) if self.badge == "done" else QtG.QColor("#ffffff")); p.drawText(r, QtC.Qt.AlignCenter, text); p.end()


class Steps(QtC.QObject):
    """The six steps: rail buttons on the left, one scrollable page each in the left panel, Next at its foot."""
    currentChanged = QtC.Signal(int)
    reselected = QtC.Signal(int)  # the open step's rail button clicked again

    def __init__(self, parent):
        super().__init__(parent)
        self.rail = QtW.QWidget(); self.rail.setObjectName("rail"); self.rail.setFixedWidth(RAIL_W)
        rl = QtW.QVBoxLayout(self.rail); rl.setContentsMargins(0, 8, GAP, 8); rl.setSpacing(4)
        self.group = QtW.QButtonGroup(self); self.group.setExclusive(True)
        self.buttons, self.texts, self.tips, self._shown = [], [], [], []
        self.panel = QtW.QWidget(); self.panel.setObjectName("left_panel")
        pl = QtW.QVBoxLayout(self.panel); pl.setContentsMargins(4, 10, 4, 10); pl.setSpacing(4)
        head = QtW.QHBoxLayout(); head.setContentsMargins(10, 0, 10, 0)  # the open step's name, as in the design
        self.head = QtW.QLabel(""); self.head.setObjectName("step_title"); self.count_lbl = QtW.QLabel(""); self.count_lbl.setObjectName("step_count")
        f = self.head.font(); f.setWeight(f.Weight.Light); f.setPointSizeF(f.pointSizeF() * 1.9); self.head.setFont(f)  # large and light
        from .gui_theme import figures
        self.count_lbl.setFont(figures(self.count_lbl.font()))
        head.addWidget(self.head, 1); head.addWidget(self.count_lbl); pl.addLayout(head)
        self.stack = QtW.QStackedWidget(); pl.addWidget(self.stack, 1)
        self.next_btn = QtW.QPushButton(""); self.next_btn.setObjectName("next_step"); pl.addWidget(self.next_btn)
        from .gui_theme import variant
        variant(self.next_btn, "tonal")  # the only tonal button of the panel (design guide-2)
        self.next_btn.clicked.connect(self._next)
        for i, (key, text, tip) in enumerate(STEPS):
            b = RailButton(); b.setText(text); b.setCheckable(True); b.setAutoRaise(True)
            b.setToolButtonStyle(QtC.Qt.ToolButtonTextUnderIcon); b.setMinimumHeight(56)
            from .gui_icons import set_icon
            set_icon(b, RAIL_ICONS[i], 24)  # (the step in use shows the filled icon)
            b.setSizePolicy(QtW.QSizePolicy.Expanding, QtW.QSizePolicy.Fixed); b.setAccessibleName(text)
            self.group.addButton(b, i); rl.addWidget(b)
            b.clicked.connect(lambda _=False, i=i: self._clicked(i))
            self.buttons.append(b); self.texts.append(text); self.tips.append(tip); self._shown.append(True)
            b.setToolTip(tip)
        rl.addStretch(1)
        from .gui_icons import set_icon
        b = self.hide_btn = QtW.QToolButton(); b.setText("Hide panel"); b.setAutoRaise(True); b.setToolButtonStyle(QtC.Qt.ToolButtonTextUnderIcon)
        set_icon(b, "side_panel", 20); b.setSizePolicy(QtW.QSizePolicy.Expanding, QtW.QSizePolicy.Fixed)
        b.setToolTip("Hide the panel beside this, so the picture has more room (F9). A step brings it back.")
        b.clicked.connect(lambda: self.panel.window().panel_act.toggle()); rl.addWidget(b)
        self._current = -1

    # ---- pages ----
    def add_pages(self):
        """One scrollable page per step, in order; returns their (page widget, layout) pairs."""
        out = []
        for _ in STEPS:
            scroll = QtW.QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QtW.QFrame.NoFrame)
            page = QtW.QWidget(); lay = QtW.QVBoxLayout(page); scroll.setWidget(page); page.setAutoFillBackground(False)
            lay.setSizeConstraint(QtW.QLayout.SetMinimumSize)  # grow and scroll rather than squash rows together
            self.stack.addWidget(scroll); out.append((page, lay))
        return out

    def widget(self, i):
        return self.stack.widget(i)

    def indexOf(self, w):
        return self.stack.indexOf(w)

    # ---- what a QTabWidget offered ----
    def count(self):
        return len(self.buttons)

    def currentIndex(self):
        return self._current

    def tabText(self, i):
        return self.texts[i] if 0 <= i < len(self.texts) else ""

    def isTabVisible(self, i):
        return self._shown[i]

    def set_badge(self, i, badge):
        """A tick, "!" or a number on step i's rail button (None: none); its meaning is also in the tooltip."""
        b = self.buttons[i]; b.set_badge(badge)
        if self._shown[i]:
            extra = {"done": " (done)", "attention": " (needs attention)"}.get(badge, "") if not isinstance(badge, int) else \
                f" ({badge} thing{'s' if badge > 1 else ''} stop{'s' if badge == 1 else ''} the movie)"
            b.setToolTip(self.tips[i] + extra); b.setAccessibleDescription(f"{self.texts[i]}{extra}")

    def setTabVisible(self, i, on):
        """A step that is not available yet stays on the rail, greyed out, and says why."""
        self._shown[i] = bool(on); b = self.buttons[i]; b.setEnabled(bool(on))
        b.setToolTip(self.tips[i] if on else f"{self.texts[i]}: {LOAD_FIRST}")
        self._sync_next()

    def setCurrentIndex(self, i):
        if not 0 <= i < len(self.buttons):
            return
        self.buttons[i].setChecked(True)
        if i == self._current:
            return
        self._current = i; self.stack.setCurrentIndex(i); self._sync_next()
        self.head.setText(self.texts[i]); self.count_lbl.setText(f"{i + 1} of {len(self.texts)}")
        self.currentChanged.emit(i)

    def _clicked(self, i):
        act = getattr(self.panel.window(), "panel_act", None)
        if act is not None and not act.isChecked():  # the hidden side panel comes back with its step
            act.setChecked(True)
        if i == self._current:
            self.reselected.emit(i)
        else:
            self.setCurrentIndex(i)

    def key(self, i=None):
        return STEPS[self._current if i is None else i][0]

    # ---- Next ----
    def _following(self):
        return next((j for j in range(self._current + 1, len(self.buttons)) if self._shown[j]), None)

    def _sync_next(self):
        j = self._following()
        self.next_btn.setVisible(j is not None)
        if j is not None:
            self.next_btn.setText(f"Next: {self.texts[j]}")
            self.next_btn.setToolTip(f"Go on to step {j + 1}: {self.tips[j].lower()}")

    def _next(self):
        j = self._following()
        if j is not None:
            self.setCurrentIndex(j)


class AppBar(QtW.QWidget):
    """Project name and saved state, Undo, Redo, the theme button and Make movie (which opens the last step)."""

    def __init__(self, win):
        super().__init__(); self.setObjectName("app_bar")
        lay = QtW.QHBoxLayout(self); lay.setContentsMargins(8, 4, 8, 4); lay.setSpacing(6)
        self.title = QtW.QLabel("TomoReveal"); self.title.setObjectName("app_title")
        f = self.title.font(); f.setPointSizeF(f.pointSizeF() * 1.15); f.setBold(True); self.title.setFont(f)
        self.title.setToolTip("The project. A * means it has changes that are not saved (File ▸ Save).")
        lay.addWidget(self.title, 1)
        from .gui_icons import set_icon
        from .gui_theme import variant
        self.undo = QtW.QPushButton(""); self.undo.setToolTip("Undo the last change (Ctrl+Z)"); self.undo.setAccessibleName("Undo")
        self.redo = QtW.QPushButton(""); self.redo.setToolTip("Redo (Ctrl+Shift+Z)"); self.redo.setAccessibleName("Redo")
        for b, name in ((self.undo, "undo"), (self.redo, "redo")):
            b.setFlat(True); set_icon(b, name, 22); b.setFixedWidth(44)
        self.theme = QtW.QPushButton(""); self.theme.setToolTip("Switch the window between light and dark (the movie does not change)")
        self.theme.setFlat(True)
        self.levels = QtW.QPushButton("Advanced"); self.levels.setCheckable(True); self.levels.setFlat(True); set_icon(self.levels, "tune", 20)
        self.levels.setToolTip("Show every option of the window. Off: the options most movies need, and those you changed")
        self.photo = QtW.QPushButton("Photo"); self.photo.setCheckable(True); self.photo.setFlat(True)
        set_icon(self.photo, "photo_camera", 20)
        self.photo.setToolTip("Photo mode: the picture fills the window; turn and zoom, then Space saves a picture "
                              "(Ctrl+Shift+P). Click again or press Esc to leave.")
        self.make = QtW.QPushButton("Make movie"); self.make.setObjectName("app_make"); variant(self.make, "filled")
        self.make.setToolTip("Go to the last step: choose what the movie is for and make it")
        self.make_tip, self.photo_tip = self.make.toolTip(), self.photo.toolTip()
        for b in (self.undo, self.redo, self.levels, self.theme, self.photo, self.make):
            b.setFocusPolicy(QtC.Qt.TabFocus); lay.addWidget(b)
        self.undo.clicked.connect(lambda: win.editor.undo()); self.redo.clicked.connect(lambda: win.editor.redo())
        self.theme.clicked.connect(lambda: win.set_theme("light" if is_dark() else "dark"))
        self.make.clicked.connect(lambda: win.show_step(STEP_MAKE))
        self.levels.setChecked(win.levels.on); self.levels.clicked.connect(lambda on: win.levels.set_on(on))
        win.levels.changed.connect(self.levels.setChecked)
        self.photo.clicked.connect(lambda on: win.photo_act.setChecked(on))
        win.windowTitleChanged.connect(lambda t: self.title.setText(t.replace("TomoReveal – ", "") if "–" in t else t))
        self.sync_theme()

    def sync_theme(self):
        from .gui_icons import icon
        dark = is_dark(); self.theme.setText("Light window" if dark else "Dark window")
        self.theme.setIcon(icon("light_mode" if dark else "dark_mode", 20, "primary")); self.theme.setIconSize(QtC.QSize(20, 20))


def is_dark():
    app = QtW.QApplication.instance()
    return app is not None and app.palette().window().color().lightness() < 128


def build_frame(win, steps, stage, inspector, timeline):
    """The central widget: app bar on top, then rail | left panel | stage | inspector, and the timeline across the
    whole width (Q1). Splitters between the panes and above the timeline."""
    central = QtW.QWidget(); v = QtW.QVBoxLayout(central); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
    win.app_bar = AppBar(win); v.addWidget(win.app_bar)
    vsplit = QtW.QSplitter(QtC.Qt.Vertical); vsplit.setChildrenCollapsible(False)
    room = QtW.QVBoxLayout(); room.setContentsMargins(GAP, 0, GAP, GAP); room.addWidget(vsplit); v.addLayout(room, 1)
    top = QtW.QWidget(); h = QtW.QHBoxLayout(top); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
    h.addWidget(steps.rail)
    hsplit = QtW.QSplitter(QtC.Qt.Horizontal); hsplit.setChildrenCollapsible(False); h.addWidget(hsplit, 1)
    hsplit.addWidget(steps.panel); hsplit.addWidget(stage); hsplit.addWidget(inspector)
    hsplit.setStretchFactor(0, 0); hsplit.setStretchFactor(1, 1); hsplit.setStretchFactor(2, 0)
    vsplit.addWidget(top); vsplit.addWidget(timeline); vsplit.setStretchFactor(0, 1); vsplit.setStretchFactor(1, 0)
    for sp in (hsplit, vsplit):
        sp.setHandleWidth(GAP)
    win.setCentralWidget(central); win.hsplit, win.vsplit = hsplit, vsplit
    return central
