"""The view cube (PLAN-free-rotation Phase 4): a small cube in a corner of the preview (never in a movie) that turns
with the view. Click a face, edge or corner to glide to that view (26 views), drag it to turn the view, and use the
buttons around it to roll by 90° (↺ ↻) or turn by 90° around the screen's lines (◀ ▶ ▲ ▼). Also the typed angles of
a view (Turn around X / Y / Z, Roll)."""
import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import edits, gui_steps as gs, gui_turn as gt
from . import gui_tokens as tk

SIZE = 128          # the widget (pixels); the cube is drawn about half of it
MARGIN = 8
KEY = "nav/view_cube"
AXES_KEY = "nav/axes_marker"  # 2026-12-13: the X / Y / Z marker, a widget of its own beside the cube
AXES_SIZE = 84
CUBE_ROOM, AXES_ROOM = (320, 190), (460, 250)  # px: the smallest picture they are shown over
EDGE = 0.55         # a click further than this from a face's middle (in half-widths) picks its edge or corner
AXIS_COLOURS = {"x": "#d64545", "y": "#2e9a46", "z": "#3b6fd6"}  # X red, Y green, Z blue, as in most 3D programs
BUTTONS = {"up": ("▲", "Turn the view 90° so the top comes towards you"),
           "down": ("▼", "Turn the view 90° so the bottom comes towards you"),
           "left": ("◀", "Turn the view 90° to the left"), "right": ("▶", "Turn the view 90° to the right"),
           "ccw": ("↺", "Roll the picture 90° anticlockwise"), "cw": ("↻", "Roll the picture 90° clockwise")}


def faces(fr):
    """{name: (normal, tangent 1, tangent 2)}: Top / Bottom along Z; Front, Back, Right, Left as the 1 / 3 keys and
    Ctrl+1 / 3 look from (Right = key 3's side)."""
    out = {"Top": np.array([0, 0, 1.0]), "Bottom": np.array([0, 0, -1.0])}
    for name, where in (("Front", "front"), ("Back", "back"), ("Right", "side"), ("Left", "other side")):
        out[name] = np.round(np.asarray(fr.axes(*gt.LOOKS[where])[0], float), 6)
    res = {}
    for name, n in out.items():
        i = int(np.argmax(np.abs(n))); others = [j for j in range(3) if j != i]
        res[name] = (n, np.eye(3)[others[0]], np.eye(3)[others[1]])
    return res


def corner(win):
    """The corner of the picture the legend, the orientation marker and the scale bar leave free (bottom-right first)."""
    from .overlays import overlay_settings
    try:
        ov = overlay_settings(win.spec_for())
    except Exception:
        ov = {}
    parts_ = [p.get("overlays") or {} for p in (win.spec or {}).get("shots") or []]  # (2026-12-23: a zoom-in shows its
    used = {(ov.get(n) or {}).get("anchor") for n in ("legend", "axes", "scale_bar")  # scale bar itself; one place for all parts)
            if (ov.get(n) or {}).get("show") or any(o.get(n) == "show" for o in parts_)}
    for c in ("bottom-right", "top-left", "bottom-left", "top-right"):
        if c not in used:
            return c
    return "bottom-right"


class CentreChip(QtW.QPushButton):
    """3.13 (the user's wish): while the view turns around a point set by a double-click, a button on the preview takes
    it back to turning around the middle (as C and the right-click menu do). Next to the view cube; never in a movie."""

    def __init__(self, prev, win):
        super().__init__("\u2299  Back to the middle", prev); self.prev, self.win = prev, win
        self.setToolTip("The view turns around the point you double-clicked. Click to turn around the middle of the "
                        "segmentation again (key C).")
        self.setCursor(QtC.Qt.PointingHandCursor); self.setVisible(False)
        self.clicked.connect(lambda: self.win.nav.reset_pivot() if self.win.nav is not None else None)

    def wanted(self):
        w = self.win
        if not (bool(w.spec) and w.nav is not None and w.gen is None and self.prev.image_px() is not None):
            return False
        try:
            return gt.set_point(w.nav.view()) is not None
        except Exception:  # noqa: BLE001 (no view yet)
            return False

    def place(self, c, x, y, cube_on):
        """Beside the view cube in corner c (x, y = the cube's place), or in that corner when the cube is hidden."""
        on = self.wanted(); self.setVisible(on)
        if not on:
            return
        self.adjustSize(); a, b = self.prev.to_widget(0, 0), self.prev.to_widget(1, 1)
        if cube_on:
            px = x + SIZE - self.width() if c.endswith("right") else x
            py = y - self.height() - 2 if c.startswith("bottom") else y + SIZE + 2
        else:
            px = a.x() + MARGIN if c.endswith("left") else b.x() - self.width() - MARGIN
            py = a.y() + MARGIN if c.startswith("top") else b.y() - self.height() - MARGIN
        self.move(int(px), int(py)); self.raise_()


class ViewCube(QtW.QWidget):
    def __init__(self, prev, win):
        super().__init__(prev); self.prev, self.win = prev, win
        self.setFixedSize(SIZE, SIZE); self.setMouseTracking(True); self.setAttribute(QtC.Qt.WA_TranslucentBackground)
        self.setToolTip("View cube: click a face, edge or corner to look from there; drag it to turn the view; the arrows "
                        "turn by 90°, ↺ ↻ roll. The coloured arrows beside it (or in it, when View ▸ XYZ axes is off) are the "
                        "tomogram's X (red), Y (green) and Z (blue): hold that letter while dragging the picture to turn around it. Only in the preview, never in "
                        "the movie (View ▸ View cube hides it).")
        self._press = None; self._drag = False; self._step = None; self._hover = None; self.setVisible(False)
        self.axes = AxesMarker(prev, win, self)  # 2026-12-13: the X / Y / Z marker apart from the cube

    # ---- where it is and what it shows ----
    def wanted(self):
        w = self.win
        return (w.settings.value(KEY, True, type=bool) and bool(w.spec) and w.nav is not None and w.gen is None
                and self.prev.image_px() is not None and self.camera() is not None)

    def update(self, *a):
        super().update(*a)
        if getattr(self, "axes", None) is not None:
            self.axes.update()  # (the held axis lights up there)

    def room(self, w, h):
        """Is the picture on screen at least w x h pixels? (2026-12-23: in a small window the cube and the axes covered half of it)"""
        if self.prev.image_px() is None:
            return False
        a, b = self.prev.to_widget(0, 0), self.prev.to_widget(1, 1)
        return b.x() - a.x() >= w and b.y() - a.y() >= h

    def place(self):
        on = self.wanted() and self.room(*CUBE_ROOM); self.setVisible(on)
        chip = getattr(self.win, "centre_chip", None)
        if not on and (chip is None or self.win.spec is None or self.prev.image_px() is None):
            if chip is not None:
                chip.setVisible(False)
            self.axes.place(corner(self.win), 0, 0, False)
            return
        c = corner(self.win); a, b = self.prev.to_widget(0, 0), self.prev.to_widget(1, 1)
        x = a.x() + MARGIN if c.endswith("left") else b.x() - SIZE - MARGIN
        y = a.y() + MARGIN if c.startswith("top") else b.y() - SIZE - MARGIN
        if c == "top-right":  # (the ? button sits there)
            y += 24
        if chip is not None:  # 3.13: Back to the middle, beside the cube
            chip.place(c, x, y, on)
        self.axes.place(c, x, y, on)
        if not on:
            return
        self.move(int(x), int(y)); self.raise_(); self.update()

    def camera(self):
        """(right, up, back) of the picture on screen, or None (no picture, a card)."""
        from .camera import frame_axes
        ren = getattr(self.win.st, "ren", None); a = getattr(ren, "_shown_args", None) if ren is not None else None
        if a is None or a[0].get("card") or a[0].get("pose") is None:
            return None
        _, d, up, right = frame_axes(ren._framer(a[1], a[2]), a[0]["pose"])
        return right, up, -d

    def geometry_now(self):
        """(centre, scale, right, up, back, faces) of the drawing."""
        right, up, back = self.camera()
        return QtC.QPointF(SIZE / 2, SIZE / 2), SIZE * 0.22, right, up, back, faces(gt.framer(self.win))

    def to2d(self, g, v):
        c, s, right, up = g[0], g[1], g[2], g[3]
        return QtC.QPointF(c.x() + s * float(v @ right), c.y() - s * float(v @ up))

    def visible_faces(self, g):
        back = g[4]
        return sorted(((name, f) for name, f in g[5].items() if float(f[0] @ back) > 1e-6), key=lambda x: -float(x[1][0] @ back))

    def buttons(self):
        m, b = 14, 18
        return {"up": QtC.QRectF(SIZE / 2 - b / 2, 2, b, b), "down": QtC.QRectF(SIZE / 2 - b / 2, SIZE - b - 2, b, b),
                "left": QtC.QRectF(2, SIZE / 2 - b / 2, b, b), "right": QtC.QRectF(SIZE - b - 2, SIZE / 2 - b / 2, b, b),
                "ccw": QtC.QRectF(2 + m * 0, 2, b, b), "cw": QtC.QRectF(SIZE - b - 2, 2, b, b)}

    # ---- clicks ----
    def hit(self, pos):
        """("button", name) or ("dir", unit direction of the view) under a point, or None."""
        for name, r in self.buttons().items():
            if r.contains(pos):
                return ("button", name)
        if self.camera() is None:
            return None
        g = self.geometry_now()
        for name, (n, e1, e2) in self.visible_faces(g):
            c2, a2, b2 = self.to2d(g, n), self.to2d(g, n + e1), self.to2d(g, n + e2)
            A = np.array([[a2.x() - c2.x(), b2.x() - c2.x()], [a2.y() - c2.y(), b2.y() - c2.y()]])
            try:
                s, t = np.linalg.solve(A, [pos.x() - c2.x(), pos.y() - c2.y()])
            except np.linalg.LinAlgError:
                continue
            if abs(s) <= 1 and abs(t) <= 1:
                d = n + (np.sign(s) * e1 if abs(s) > EDGE else 0) + (np.sign(t) * e2 if abs(t) > EDGE else 0)
                return ("dir", d / np.linalg.norm(d), name)
        return None

    def mousePressEvent(self, e):
        if e.button() == QtC.Qt.LeftButton:
            self._press = e.position(); self._drag = False
        e.accept()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._press is not None:
            d = pos - self._press
            if not self._drag and abs(d.x()) + abs(d.y()) > 3:
                self._drag = True; nav = self.win.nav; nav.finish(); self._step = None
                step = gs.here(self.win) if nav.ready() else None
                if step is not None:  # (2026-12-23: the cube on a step turned the movie's main view instead)
                    gs.press(nav, step, "turn", self._press); self._step = nav.drag; nav.drag = None
                else:
                    nav.push(force=True); self.win._drag0 = None
            if self._drag and self._step is not None:
                gs.move(self.win.nav, self._step, pos); self.update()
            elif self._drag:
                self.win.on_drag(d.x(), d.y()); self.update()
            return
        h = self.hit(pos); hv = None if h is None else (h[1] if h[0] == "button" else tuple(np.round(h[1], 3)))
        if hv != self._hover:
            self._hover = hv; self.update()

    def mouseReleaseEvent(self, e):
        if self._press is None:
            return
        press, drag, self._press, self._drag = self._press, self._drag, None, False
        if drag:
            self.win.on_release(); self.win.editor.record_pending(); return
        h = self.hit(press)
        if h is None:
            return
        nav = self.win.nav
        if h[0] == "button":
            dx, dy, roll = {"up": (0, -90, 0), "down": (0, 90, 0), "left": (-90, 0, 0), "right": (90, 0, 0),
                            "ccw": (0, 0, 90), "cw": (0, 0, -90)}[h[1]]
            nav.turn_by(dx, dy, roll)
        else:
            nav.look_along(h[1])

    def leaveEvent(self, e):
        self._hover = None; self.update()

    # ---- drawing ----
    def paintEvent(self, e):
        if self.camera() is None:
            return
        from .gui_theme import is_dark
        dark = is_dark(); p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        g = self.geometry_now()
        panel = QtG.QColor(tk.colour("surface-container", dark)); panel.setAlpha(225)  # readable over any picture
        p.setPen(QtC.Qt.NoPen); p.setBrush(panel); p.drawRoundedRect(QtC.QRectF(0.5, 0.5, SIZE - 1, SIZE - 1), 14, 14)
        face_col = QtG.QColor(tk.colour("surface-container-high", dark)); face_col.setAlpha(225)
        line = QtG.QColor(tk.colour("outline", dark)); text = QtG.QColor(tk.colour("on-surface", dark))
        hl = QtG.QColor(tk.colour("primary", dark)); hl.setAlpha(110)
        f = p.font(); f.setPointSizeF(7.5); f.setBold(True); p.setFont(f)
        for name, (n, e1, e2) in reversed(self.visible_faces(g)):  # far faces first
            pts = [self.to2d(g, n + a * e1 + b * e2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            p.setPen(QtG.QPen(line, 1)); p.setBrush(face_col); p.drawPolygon(QtG.QPolygonF(pts))
            shade = float(n @ g[4])  # faces seen at a slant are darker labels
            if shade > 0.35:
                c = self.to2d(g, n); tc = QtG.QColor(text); tc.setAlpha(int(255 * min(1.0, shade * 1.4)))
                p.setPen(tc); p.drawText(QtC.QRectF(c.x() - 30, c.y() - 8, 60, 16), QtC.Qt.AlignCenter, name)
        if getattr(self, "axes", None) is None or not self.axes.isVisible() and self.room(*AXES_ROOM):  # (2026-12-13: drawn here only when the
            self.paint_axes(p, g)                                          # separate marker is switched off)
        if self._hover is not None and not isinstance(self._hover, str):  # the spot a click goes to
            h = np.asarray(self._hover, float); spot = h / np.max(np.abs(h))
            if float(h @ g[4]) > 0:
                p.setPen(QtC.Qt.NoPen); hl.setAlpha(200); p.setBrush(hl); p.drawEllipse(self.to2d(g, spot), 5, 5)
        f.setPointSizeF(10); f.setBold(False); p.setFont(f)
        for name, r in self.buttons().items():
            col = QtG.QColor(text); col.setAlpha(230 if self._hover == name else 140); p.setPen(col)
            p.drawText(r, QtC.Qt.AlignCenter, BUTTONS[name][0])
        p.end()

    def paint_axes(self, p, g, o=None, L=17.0, big=1.0):
        """The tomogram's X, Y and Z as a small coloured marker in the panel's free corner (bottom left), turning with
        the view; the axis held while dragging lights up. (o, L, big: where, how long, text size; AxesMarker.)"""
        paint_axes(p, self.win, g[2], g[3], g[4], QtC.QPointF(24, SIZE - 24) if o is None else o, L, big)

    def event(self, e):
        if e.type() == QtC.QEvent.ToolTip:  # each button says what it does
            h = self.hit(e.position() if hasattr(e, "position") else QtC.QPointF(e.pos()))
            if h is not None and h[0] == "button":
                QtW.QToolTip.showText(e.globalPos(), BUTTONS[h[1]][1], self); return True
            if h is not None:
                QtW.QToolTip.showText(e.globalPos(), "Click to look from here", self); return True
        return super().event(e)


def paint_axes(p, win, right, up, back, o, L=17.0, big=1.0):
    """The tomogram's X (red), Y (green) and Z (blue) from origin o, arrows L pixels long, as the view turns them; the
    axis held while dragging lights up."""
    held = getattr(win.nav, "held", None) if win.nav is not None else None
    order = sorted("xyz", key=lambda a: float(np.eye(3)["xyz".index(a)] @ back))  # far arrows first
    f = p.font(); f.setBold(True)
    for a in order:
        e = np.eye(3)["xyz".index(a)]; d = np.array([float(e @ right), -float(e @ up)])
        on = held == a; col = QtG.QColor(AXIS_COLOURS[a]); col.setAlpha(255 if on or float(e @ back) > -0.3 else 150)
        tip = o + QtC.QPointF(*(d * L)); pen = QtG.QPen(col, (3.0 if on else 2.0) * big); pen.setCapStyle(QtC.Qt.RoundCap)
        p.setPen(pen); p.drawLine(o, tip)
        n = float(np.hypot(*d))
        if n > 0.25:  # an arrowhead, when the axis is not pointing at the viewer
            u = d / n; w = np.array([-u[1], u[0]]); s = (5.0 if on else 4.0) * big
            pts = [tip + QtC.QPointF(*(u * s)), tip + QtC.QPointF(*(w * s * 0.6)), tip - QtC.QPointF(*(w * s * 0.6))]
            p.setPen(QtC.Qt.NoPen); p.setBrush(col); p.drawPolygon(QtG.QPolygonF(pts))
        lab = o + QtC.QPointF(*(d * (L + 9 * big))) if n > 0.25 else o + QtC.QPointF(7, -7)
        f.setPointSizeF((10.0 if on else 8.0) * big); p.setFont(f); p.setPen(col)
        p.drawText(QtC.QRectF(lab.x() - 10, lab.y() - 10, 20, 20), QtC.Qt.AlignCenter, a.upper())
    p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor(120, 120, 120)); p.drawEllipse(o, 2, 2)


class AxesMarker(QtW.QWidget):
    """2026-12-13 (the user's wish): the tomogram's X, Y and Z as a marker of its own beside the view cube (or alone in
    its corner when the cube is hidden), larger than the one inside the cube; View ▸ XYZ axes shows or hides it. Only
    in the preview, never in the movie (the picture's own orientation marker is Labels ▸ Axes)."""

    def __init__(self, prev, win, cube):
        super().__init__(prev); self.prev, self.win, self.cube = prev, win, cube
        self.setFixedSize(AXES_SIZE, AXES_SIZE); self.setAttribute(QtC.Qt.WA_TranslucentBackground)
        self.setAttribute(QtC.Qt.WA_TransparentForMouseEvents, False)
        self.setToolTip("The tomogram's X (red), Y (green) and Z (blue) as the view shows them. Hold X, Y or Z while "
                        "dragging the picture to turn around that axis. Only in the preview (View ▸ XYZ axes hides it).")
        self.setVisible(False)

    def wanted(self):
        w = self.win
        return (w.settings.value(AXES_KEY, True, type=bool) and bool(w.spec) and w.nav is not None and w.gen is None
                and self.prev.image_px() is not None and self.cube.camera() is not None)

    def place(self, c, x, y, cube_on):
        """Beside the cube in corner c (x, y = the cube's place), towards the middle of the picture; in the corner when
        the cube is hidden."""
        on = self.wanted() and self.cube.room(*AXES_ROOM); self.setVisible(on)
        if not on:
            return
        a, b = self.prev.to_widget(0, 0), self.prev.to_widget(1, 1)
        if cube_on:
            px = x - AXES_SIZE - 4 if c.endswith("right") else x + SIZE + 4
            py = y + SIZE - AXES_SIZE if c.startswith("bottom") else y
        else:
            px = a.x() + MARGIN if c.endswith("left") else b.x() - AXES_SIZE - MARGIN
            py = a.y() + MARGIN + (24 if c == "top-right" else 0) if c.startswith("top") else b.y() - AXES_SIZE - MARGIN
        self.move(int(px), int(py)); self.raise_(); self.update()

    def paintEvent(self, e):
        cam = self.cube.camera()
        if cam is None:
            return
        from .gui_theme import is_dark
        dark = is_dark(); p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        panel = QtG.QColor(tk.colour("surface-container", dark)); panel.setAlpha(225)
        p.setPen(QtC.Qt.NoPen); p.setBrush(panel); p.drawRoundedRect(QtC.QRectF(0.5, 0.5, AXES_SIZE - 1, AXES_SIZE - 1), 12, 12)
        paint_axes(p, self.win, *cam, QtC.QPointF(AXES_SIZE / 2, AXES_SIZE / 2), AXES_SIZE * 0.3, 1.25)
        p.end()


class AngleRow(QtW.QWidget):
    """Turn around X / Y / Z and Roll (degrees), typed: for the main view (part None) or a part's own view."""
    def __init__(self, win, part_id=None):
        super().__init__(); self.win, self.pid = win, part_id
        from .gui_widgets import FlowLayout
        lay = FlowLayout(self); self.boxes = {}
        tips = {"x": "Turn around the tomogram's X axis (degrees). X, Y and Z are applied in that order to the view from the top.",
                "y": "Turn around the tomogram's Y axis (degrees), after X",
                "z": "Turn around the tomogram's Z axis (degrees), after X and Y. For an upright view this is its turn.",
                "roll": "How far the picture is turned clockwise from the tomogram's Z pointing up (degrees)"}
        for key, text in (("x", "X"), ("y", "Y"), ("z", "Z"), ("roll", "Roll")):
            w = QtW.QWidget(); h = QtW.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
            b = AngleBox(); b.setRange(-180.0, 180.0); b.setDecimals(1); b.setSuffix("°"); b.setKeyboardTracking(False)
            b.setToolTip(tips[key]); b.valueChanged.connect(lambda val, key=key: self.typed(key, val))
            lab = QtW.QLabel(text); lab.setToolTip(tips[key]); h.addWidget(lab); h.addWidget(b)
            lay.addWidget(w); self.boxes[key] = b
        self.sync()

    def view(self):
        if self.pid:
            p = self.win.parts_panel.part(self.pid)
            return (p, p.get("view")) if p is not None and p.get("view") else (None, None)
        return None, self.win.spec.get("view") if self.win.spec else None

    def sync(self):
        part, v = self.view()
        if v is None:
            return
        vals = gt.angles_of(gt.framer(self.win), v) if self.win.st.ren is not None else (0.0, 0.0, 0.0, 0.0)
        for key, val in zip(("x", "y", "z", "roll"), vals):
            b = self.boxes[key]
            if not b.hasFocus():
                b.blockSignals(True); b.setValue(round(((val + 180.0) % 360.0) - 180.0, 1)); b.blockSignals(False)
            b.kept = b.value()

    def typed(self, key, val):
        part, v = self.view()
        if v is None or self.win.st.ren is None or (part is not None and edits.view_locked(part)):
            return
        if self.pid is None and self.win.locked_part() is not None:
            return
        fr = gt.framer(self.win); v0 = dict(v)
        if self.pid is None or self.win.view_part() is part:
            self.win.hold_view(part)
        v1 = gt.with_angles(fr, v0, **{key: float(val)})
        gt.write_view(self.win, part, gt.about(self.win, v0, v1, gt.pivot_of(self.win, v0)))
        self.boxes[key].kept = float(val)


class AngleBox(QtW.QDoubleSpinBox):
    """A number box that gives back what it showed on Esc, as the other number boxes do."""
    kept = 0.0

    def keyPressEvent(self, e):
        if e.key() == QtC.Qt.Key_Escape:
            self.blockSignals(True); self.setValue(self.kept); self.blockSignals(False); self.clearFocus(); return
        super().keyPressEvent(e)
