"""Small widgets and helpers of the main window: the preview, the worker thread, the wheel filter, the range slider."""
import traceback

import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from .common import UserError


def to_qimage(a):
    a = np.ascontiguousarray(a); h, w = a.shape[:2]; ch = a.shape[2] if a.ndim == 3 else 1
    fmt = QtG.QImage.Format_RGBA8888 if ch == 4 else QtG.QImage.Format_RGB888
    return QtG.QImage(a.tobytes(), w, h, ch * w, fmt).copy()


def question(parent, title, text, yes="Yes", no="Cancel"):
    """A question whose buttons say what they do; QMessageBox.Yes or .No (also for Esc). (Tests replace this.)"""
    box = QtW.QMessageBox(QtW.QMessageBox.Question, title, text, QtW.QMessageBox.NoButton, parent)
    b = box.addButton(yes, QtW.QMessageBox.AcceptRole); c = box.addButton(no, QtW.QMessageBox.RejectRole)
    box.setDefaultButton(c); box.setEscapeButton(c); box.exec()
    return QtW.QMessageBox.Yes if box.clickedButton() is b else QtW.QMessageBox.No


def swatch_css(colour):
    """The style of a small button showing a colour; the zeros undo the application's least sizes, which cut it off."""
    return f"background:{colour}; border:1px solid palette(mid); border-radius:3px; min-height: 0px; min-width: 0px; padding: 0px"


def fmt_time(t):
    t = int(round(t))
    return f"{t // 60} min {t % 60:02d} s" if t >= 90 else f"{t} s"


def run_menu(menu, pos):
    """Show a menu made for this one click, and delete it afterwards (2026-12-24: every right-click left its menu in the
    window)."""
    menu.exec(pos); menu.deleteLater()


SETTLE = 350  # ms after the last click on a number box's arrows before it counts


def when_set(box, fn):
    """fn() when the number in a spin box was changed: at Return or on leaving the box, and (2026-12-23) a moment after its
    arrows were clicked; they used to change the number and nothing else until Return. For changes too heavy for every
    single step of the arrows."""
    box.setKeyboardTracking(False); seen = box.seen = [box.value()]  # (box.seen: whoever sets the box itself says so there)
    timer = QtC.QTimer(box); timer.setSingleShot(True); timer.setInterval(SETTLE)

    def go():
        if QtW.QApplication.mouseButtons() != QtC.Qt.NoButton:  # (an arrow still held)
            timer.start(); return
        timer.stop()
        if box.value() != seen[0]:
            seen[0] = box.value(); fn()
    box.valueChanged.connect(lambda _v: timer.start()); timer.timeout.connect(go); box.editingFinished.connect(go)


def when_slid(slider, fn):
    """fn() when a slider was moved: at the release of a drag, and (2026-12-23) a moment after a click on its bar or an
    arrow key, which moved it and nothing else."""
    timer = QtC.QTimer(slider); timer.setSingleShot(True); timer.setInterval(SETTLE); timer.timeout.connect(fn)
    slider.valueChanged.connect(lambda _v: None if slider.isSliderDown() else timer.start())
    slider.sliderReleased.connect(lambda: (timer.stop(), fn()))


WHEEL_PROOF = (QtW.QComboBox, QtW.QAbstractSpinBox, QtW.QAbstractSlider)


def _number_keys(box, t, e):
    """2026-12-24: Ctrl+Z (and Redo) in a number box undoes the movie's last change once the number was given with Return;
    the box kept the keys to itself and nothing seemed to happen. While a number is being typed they are the box's own."""
    if t == QtC.QEvent.KeyPress:
        if e.key() in (QtC.Qt.Key_Return, QtC.Qt.Key_Enter):
            box.setProperty("tomoreveal_given", True)
        elif e.text() and not e.modifiers() & (QtC.Qt.ControlModifier | QtC.Qt.MetaModifier):
            box.setProperty("tomoreveal_given", False)
        return False
    if box.property("tomoreveal_given") and (e.matches(QtG.QKeySequence.Undo) or e.matches(QtG.QKeySequence.Redo)):
        e.ignore(); return True  # (the window's own Undo takes it)
    return False


class TipFilter(QtC.QObject):
    """The one application-wide filter: swallows tooltips while Help > Show tips on hover is off, and keeps the mouse
    wheel from changing drop-down lists, number boxes and sliders (3.5): the wheel scrolls the panel instead."""
    def eventFilter(self, obj, e):
        t = e.type()
        if t == QtC.QEvent.Wheel:
            return wheel_to_panel(obj, e)
        if t == QtC.QEvent.Show and isinstance(obj, QtW.QAbstractSpinBox) and not obj.lineEdit().textMargins().left():
            obj.lineEdit().setTextMargins(6, 0, 0, 0)  # room before the number (Qt ignores a style sheet's padding here)
        if t in (QtC.QEvent.KeyPress, QtC.QEvent.ShortcutOverride) and isinstance(obj, QtW.QAbstractSpinBox):
            return _number_keys(obj, t, e)
        return t == QtC.QEvent.ToolTip and QtW.QApplication.instance().property("tomoreveal_tips") is False


def wheel_to_panel(obj, e):
    """A wheel turn over a setting scrolls the panel around it; the setting itself never changes. True = handled."""
    if not isinstance(obj, WHEEL_PROOF) or isinstance(obj, QtW.QScrollBar) or obj.property("tomoreveal_wheel"):
        return False
    w = obj.parentWidget()
    while w is not None and not isinstance(w, QtW.QAbstractScrollArea):
        w = w.parentWidget()
    if w is not None:
        bar = w.verticalScrollBar()
        if bar is not None and bar.maximum() > bar.minimum():
            bar.setValue(bar.value() - round(e.angleDelta().y() / 120 * bar.singleStep() * 3))
    e.accept(); return True


class FlowLayout(QtW.QLayout):
    """Widgets side by side, going on in a second line when the panel is too narrow (3.7: the inspector is 360 px
    wide). Its minimum width is that of the widest widget, so a row of settings never widens its page."""
    def __init__(self, parent=None, spacing=6):
        super().__init__(parent); self._items = []; self._gap = spacing; self.setContentsMargins(0, 0, 0, 0)
        self._w = 0; self._h = None  # (the width last given, and the height asked for at it)

    def addItem(self, item):  # noqa: N802 (Qt names)
        self._items.append(item)
        w = item.widget()
        if isinstance(w, QtW.QComboBox):  # (its wish follows the chosen text: place the row again)
            w.currentIndexChanged.connect(lambda _i: self._grow())

    def count(self):
        return len(self._items)

    def itemAt(self, i):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return QtC.Qt.Orientations(0)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, w):  # noqa: N802
        return self._place(QtC.QRect(0, 0, w, 0), move=False)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect); h = self._place(rect, move=True); self._w = rect.width()
        if self._h is not None and h != self._h:  # 2026-12-15: wrapped to more (or fewer) lines: ask for that height
            self._h = h; QtC.QTimer.singleShot(0, self._grow)
        self._h = h

    def _grow(self):
        try:
            self.invalidate(); w = self.parentWidget()
            if w is not None:
                w.updateGeometry()
        except RuntimeError:  # (the row was deleted meanwhile)
            pass

    def sizeHint(self):  # noqa: N802
        shown = [it for it in self._items if not it.isEmpty()]
        m = self.contentsMargins()
        w = sum(it.sizeHint().width() for it in shown) + self._gap * max(0, len(shown) - 1)
        h = max((it.sizeHint().height() for it in shown), default=0)
        return QtC.QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def minimumSize(self):  # noqa: N802
        size = QtC.QSize()
        for it in self._items:
            if not it.isEmpty():
                size = size.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        size = size + QtC.QSize(m.left() + m.right(), m.top() + m.bottom())
        if self._w > 0:  # 2026-12-15: a row that wrapped needs its lines' height (forms in a scroll area cut it in half)
            size.setHeight(max(size.height(), self.heightForWidth(self._w)))
        return size

    @staticmethod
    def _hint(it, room):
        """An item's width in the row: a drop-down kept short (AdjustToMinimumContentsLength) gets the width its chosen
        text needs, up to the whole line (2026-12-17: "as in the Structures step" showed as "as in the Struc")."""
        hint = it.sizeHint(); w = it.widget()
        if isinstance(w, QtW.QComboBox) and w.sizeAdjustPolicy() == QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon:
            need = w.fontMetrics().horizontalAdvance(w.currentText()) + 40
            if not w.itemIcon(w.currentIndex()).isNull():
                need += w.iconSize().width() + 4
            hint = QtC.QSize(max(hint.width(), min(need, room)), hint.height())
        return hint

    def _place(self, rect, move):
        m = self.contentsMargins(); r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line = r.x(), r.y(), 0; row = []

        def put():  # everything on a line around its middle (labels sat above the boxes beside them)
            for it, x0, hint in row if move else ():
                it.setGeometry(QtC.QRect(QtC.QPoint(x0, y + (line - hint.height()) // 2), hint))
            row.clear()
        for it in self._items:
            if it.isEmpty():
                continue
            hint = self._hint(it, r.width())
            if hint.width() > r.width() > 0:  # (never past the panel's edge)
                hint = QtC.QSize(max(r.width(), it.minimumSize().width() if it.widget() is None else 0), hint.height())
            if x > r.x() and x + hint.width() > r.right() + 1:  # no room left on this line: start the next one
                put(); x = r.x(); y += line + self._gap; line = 0
            row.append((it, x, hint))
            x += hint.width() + self._gap; line = max(line, hint.height())
        put()
        return y + line - r.y() + m.top() + m.bottom()


def flow_row(*widgets):
    """A row of settings that goes on in a second line when there is no room (FlowLayout)."""
    w = QtW.QWidget(); lay = FlowLayout(w)
    for x in widgets:
        lay.addWidget(x)
    return w


class Worker(QtC.QThread):
    """Runs file reading and surface building off the window's thread. error: the exception it ended with."""
    done = QtC.Signal(object); failed = QtC.Signal(str); log = QtC.Signal(str)

    def __init__(self, fn):
        super().__init__(); self.fn = fn; self.error = None

    def run(self):
        fn, self.fn = self.fn, None  # (a finished job let go of nothing: the old volume stayed in memory after File > New)
        try:
            got = fn(self.log.emit); del fn; self.done.emit(got)
        except UserError as exc:
            self.error = exc; self.failed.emit(str(exc))
        except Exception as exc:
            self.error = exc; traceback.print_exc(); self.failed.emit(f"Something unexpected went wrong ({type(exc).__name__}: {exc}). The details are in the log (Help ▸ Show log folder).")

    def let_go(self):
        """Nothing hears its signals any more (the window closes). Only those with something connected: PySide warns
        about the others ("Failed to disconnect"), and a warning can't be caught."""
        for sig in (self.done, self.failed, self.log):
            if self.isSignalConnected(QtC.QMetaMethod.fromSignal(sig)):
                sig.disconnect()


def while_alive(owner, fn):
    """fn for a worker's signal: does nothing once owner (the window) was deleted. A worker can end after its window
    is gone, and an answer that was already on its way is still delivered after let_go()."""
    from shiboken6 import isValid

    def call(*a):
        if isValid(owner):
            return fn(*a)
    return call


class Preview(QtW.QLabel):
    clicked = QtC.Signal(float, float); dragged = QtC.Signal(int, int); released = QtC.Signal(); wheel = QtC.Signal(int)
    boxed = QtC.Signal(float, float, float, float)  # a frame drawn with the mouse (fractions of the image)
    lined = QtC.Signal(float, float, float, float)  # box_mode "line" (PLAN-looks 10.4): a line drawn (start, end); the
    # whole stroke is kept in `stroke`; a press without a drag is a click (clicked)

    def __init__(self):
        super().__init__(); self.setAlignment(QtC.Qt.AlignCenter); self.setWordWrap(True)
        self.setMinimumSize(320, 180); self.setSizePolicy(QtW.QSizePolicy.Ignored, QtW.QSizePolicy.Ignored)
        # (its ground is the design's neutral "stage" grey, from the application style sheet: never a tint beside the picture)
        self._img = None; self._press = None; self._moved = False; self.overlay = None; self._ov = False
        self.box_mode = False; self._box = None  # drawing a frame for a close-up of a region
        self.stroke = []
        self.nav = None; self._nav = False  # gui_navigate.Navigator: rotate, move, zoom, menu (3.5)
        self.cube = None  # gui_viewcube.ViewCube (free rotation Phase 4)
        self.pen = None; self._pen = False  # gui_drawing.Pen: drawing an arrow or shape (3.6)
        self.setMouseTracking(True); self.setFocusPolicy(QtC.Qt.ClickFocus)
        self.help_btn = QtW.QToolButton(self); self.help_btn.setText("?"); self.help_btn.setAutoRaise(True)
        self.help_btn.setToolTip("How to move around in the preview")
        self.help_btn.setStyleSheet("QToolButton { background: rgba(0, 0, 0, 140); color: #ffffff; border-radius: 9px; "
                                    "min-width: 18px; min-height: 18px; font-weight: bold }")
        self.help_btn.clicked.connect(self.show_help)
        self.note = QtW.QLabel(self); self.note.setStyleSheet(
            "background: rgba(0, 0, 0, 160); color: #ffffff; border-radius: 4px; padding: 3px 8px")
        self.note.move(10, 10); self.note.setVisible(False)

    def set_note(self, text):
        """A line in the preview corner, e.g. which part's view dragging changes."""
        photo = getattr(getattr(self.nav, "win", None), "photo", None) if self.nav is not None else None
        self.note.setText(text or ""); self._fit_note(); self.note.setVisible(bool(text) and not getattr(photo, "on", False))

    def set_image(self, qimg):
        self._img = qimg; self._rescale()
        if self.nav is not None and not getattr(self, "_hinted", False):  # once: how to move around (3.5)
            self._hinted = True; st = self.nav.win.settings
            if not st.value("nav/hint_shown", False, type=bool):
                from .gui_navigate import HINT
                st.setValue("nav/hint_shown", True); self.set_note(HINT)
                QtC.QTimer.singleShot(10000, self.note, lambda: self.set_note("") if self.note.text() == HINT else None)  # (ends with the window)

    def clear_image(self, text):
        self._img = None; self.clear(); self.setText(text)
        if self.cube is not None:
            self.cube.place()

    def _rescale(self):
        if self._img is not None:
            self.setPixmap(QtG.QPixmap.fromImage(self._img).scaled(self.size(), QtC.Qt.KeepAspectRatio, QtC.Qt.SmoothTransformation))
        if self.cube is not None:
            self.cube.place()

    def resizeEvent(self, e):
        super().resizeEvent(e); self._rescale(); self.help_btn.adjustSize()
        self.help_btn.move(self.width() - self.help_btn.width() - 8, 8); self._fit_note()

    def _fit_note(self):
        """The line in the corner in as many lines as it needs, left of the "?"."""
        room = max(120, self.help_btn.x() - 20); self.note.setWordWrap(False); self.note.setMaximumWidth(16777215); self.note.adjustSize()
        if self.note.width() > room:
            self.note.setWordWrap(True); self.note.setFixedWidth(room); self.note.adjustSize()
            self.note.setMinimumWidth(0)

    def show_help(self):
        from .gui_navigate import HELP
        QtW.QToolTip.showText(self.help_btn.mapToGlobal(QtC.QPoint(-380, 24)), HELP, self.help_btn)

    def frac(self, pos, free=False):
        """Position as fractions of the shown image (None outside it unless free)."""
        pm = self.pixmap()
        if pm is None or pm.isNull():
            return None
        w, h = pm.width(), pm.height(); x0, y0 = (self.width() - w) / 2, (self.height() - h) / 2
        fx, fy = (pos.x() - x0) / w, (pos.y() - y0) / h
        return (fx, fy) if free or (0 <= fx <= 1 and 0 <= fy <= 1) else None

    def image_px(self):
        """Size of the shown image on screen (pixels)."""
        pm = self.pixmap()
        return None if pm is None or pm.isNull() else (pm.width(), pm.height())

    def to_widget(self, fx, fy):
        pm = self.pixmap(); w, h = pm.width(), pm.height()
        return QtC.QPointF((self.width() - w) / 2 + fx * w, (self.height() - h) / 2 + fy * h)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.image_px():  # 3.7 (design): a 1 px outline-variant line round the picture
            from . import gui_tokens as tk
            from .gui_theme import is_dark
            p = QtG.QPainter(self); p.setPen(QtG.QPen(QtG.QColor(tk.colour("outline-variant", is_dark())), 1))
            a, b = self.to_widget(0, 0), self.to_widget(1, 1); p.drawRect(QtC.QRectF(a, b).adjusted(-0.5, -0.5, 0.5, 0.5)); p.end()
        if self.overlay is not None and self.image_px():
            p = QtG.QPainter(self); self.overlay.paint(p, self.to_widget); p.end()
        if self._box is not None and self.image_px() and self.box_mode == "line":
            p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
            pts = [self.to_widget(*q) for q in self.stroke]
            for col, wd in ((QtG.QColor(0, 0, 0, 150), 3.5), (QtG.QColor(tk.colour("tertiary", is_dark())), 2.0)):
                p.setPen(QtG.QPen(col, wd)); p.drawPolyline(pts)
            p.end()
        elif self._box is not None and self.image_px():
            p = QtG.QPainter(self); r = QtC.QRectF(self.to_widget(*self._box[0]), self.to_widget(*self._box[1])).normalized()
            p.fillRect(r, QtG.QColor(255, 210, 63, 50))
            for col, dash in ((QtG.QColor(0, 0, 0), QtC.Qt.SolidLine), (QtG.QColor(255, 210, 63), QtC.Qt.DashLine)):
                pen = QtG.QPen(col, 2 if dash == QtC.Qt.SolidLine else 1.5, dash); p.setPen(pen); p.drawRect(r)
            p.end()
        if self.nav is not None and self.image_px() and getattr(self.nav.win, "gen", None) is not None:
            return  # a movie is being made: its own picture, without the path, cut frames and handles of the selected part
        if self.nav is not None and self.image_px():
            w = self.nav.win; ren = w.st.ren
            from .gui_topview import paint_plane  # 2026-12-15: the plane new path points go on, under the path
            p = QtG.QPainter(self); paint_plane(p, self, w); p.end()
            if ren is not None and getattr(ren, "shown_path", None) and w.selected_part:
                from .gui_paths import paint_path
                sel = w.path_point[1] if w.path_point and w.path_point[0] == w.selected_part else None
                hn = getattr(self.overlay, "hover_name", None) if self.overlay is not None else None
                hov = int(hn.split(":")[1]) if hn and hn.startswith("marker:") else None
                from .gui_points import selected as _psel
                more = [i for i in _psel(w, w.parts_panel.part(w.selected_part)) if i != sel] if hasattr(w, "_path_more") else []
                p = QtG.QPainter(self); paint_path(p, self, ren.shown_path, sel, hov, more=more, insert_at=getattr(w, "_line_hover", None), above=getattr(w, "top_edit", None) is not None); p.end()
            from .gui_topview import paint_inset  # 2026-12-15: the camera's picture while editing a path from above
            p = QtG.QPainter(self); paint_inset(p, self, w); p.end()
            from .gui_annotations import paint_selection
            p = QtG.QPainter(self); paint_selection(p, self, w); p.end()
            if self.pen is not None and self.pen.stroke is not None:
                p = QtG.QPainter(self); self.pen.paint(p, self); p.end()
            from .gui_navigate import paint_axis, paint_marker
            from .gui_turn import paint_box, paint_ring
            p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing); paint_box(p, self, self.nav); paint_axis(p, self, self.nav)
            if self.nav is not None:  # PLAN-3.7 10.1: outlines of the cuts
                from .gui_cuts import paint_frames
                paint_frames(p, self, self.nav.win)
                from .gui_cutdrag import paint as paint_cut_handles
                paint_cut_handles(p, self, self.nav.win)
                from .gui_boxdrag import paint as paint_model_box
                paint_model_box(p, self, self.nav.win)
                from .gui_fills import paint as paint_fill_marks  # PLAN-looks 10.4: the Fill tool's marks
                paint_fill_marks(p, self, self.nav.win)
            paint_marker(p, self, self.nav); paint_ring(p, self, self.nav); p.end()

    def mousePressEvent(self, e):
        if self.box_mode and e.button() == QtC.Qt.LeftButton:
            f = self.frac(e.position().toPoint())
            if f:
                self._box = [f, f]; self.stroke = [f]; self.update()
            return
        pos = e.position().toPoint()
        if e.button() == QtC.Qt.LeftButton and self.pen is not None and self.pen.press(self.frac(pos), pos, e.modifiers()):
            self._pen = True; return
        if e.button() == QtC.Qt.LeftButton:
            self._ov = bool(self.overlay and self.overlay.press(self.frac(pos), e.modifiers()))
            self._press = pos; self._moved = False
            if self._ov:
                return
        if self.nav is not None and e.button() in (QtC.Qt.LeftButton, QtC.Qt.RightButton, QtC.Qt.MiddleButton):
            self._nav = self.nav.press(self.frac(pos), e.button(), e.modifiers(), pos)
            if self._nav:
                self._press = None

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._box is not None:
            f = self.frac(pos, free=True); self._box[1] = (min(max(f[0], 0.0), 1.0), min(max(f[1], 0.0), 1.0)); self.update()
            if self.box_mode == "line":
                self.stroke.append(self._box[1])
            return
        if self._nav:
            self.nav.move(self.frac(pos, free=True), pos); self.update(); return
        if self._pen:
            f = self.frac(pos, free=True)
            self.pen.move((min(max(f[0], 0.0), 1.0), min(max(f[1], 0.0), 1.0)) if f else None, pos, e.modifiers()); return
        if self._press is None:
            if self.overlay is not None:
                self.overlay.hover(self.frac(pos))
            return
        d = pos - self._press
        if self._moved or abs(d.x()) + abs(d.y()) > 4:
            self._moved = True
            if self._ov:
                self.overlay.move(self.frac(pos, free=True), e.modifiers())
            else:
                self.dragged.emit(d.x(), d.y())

    def contextMenuEvent(self, e):
        """Mouse: the menu opens on release of a right click that did not move (a right drag moves the view)."""
        if e.reason() == QtG.QContextMenuEvent.Keyboard and self.nav is not None:
            self.nav.menu((0.5, 0.5), e.globalPos())

    def open_menu(self, f, gpos):
        if self.overlay is not None and f is not None and self.overlay.context(f, gpos):
            return  # a legend, caption, path point ...: its own menu
        if self.nav is not None:
            self.nav.menu(f, gpos)

    def mouseDoubleClickEvent(self, e):
        f = self.frac(e.position().toPoint())
        if self.overlay is not None and f is not None and self.overlay.double(f):
            return
        if self.nav is not None and e.button() == QtC.Qt.LeftButton:
            self.nav.double(f, alt=bool(e.modifiers() & QtC.Qt.AltModifier))

    def keyPressEvent(self, e):
        if self.nav is not None and self.nav.key(e):
            return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if self.nav is not None and self.nav.key_up(e):
            return
        super().keyReleaseEvent(e)

    def mouseReleaseEvent(self, e):
        if self._pen:
            self._pen = False; pos = e.position().toPoint(); f = self.frac(pos, free=True)
            self.pen.release((min(max(f[0], 0.0), 1.0), min(max(f[1], 0.0), 1.0)) if f else None, pos, e.modifiers()); return
        if self._nav:
            self._nav = False; pos = e.position().toPoint()
            d = self.nav.drag
            if d is not None and not d["moved"] and d["button"] == QtC.Qt.RightButton:
                self.nav.drag = None; self.open_menu(self.frac(pos), e.globalPosition().toPoint()); return
            self.nav.release(self.frac(pos), e.globalPosition().toPoint()); self.update(); return
        if self._box is not None:
            (a, b), (c, d) = self._box; self._box = None; self.update()
            if self.box_mode == "line":
                long = sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(self.stroke, self.stroke[1:])) > 0.015
                self.lined.emit(a, b, c, d) if long else self.clicked.emit(a, b)
                return
            if abs(c - a) > 0.01 and abs(d - b) > 0.01:
                self.boxed.emit(min(a, c), min(b, d), max(a, c), max(b, d))
            return
        if self._press is None:
            return
        if self._ov:
            self._ov = False; self._press = None
            self.overlay.release()
            return
        if self._moved:
            self.released.emit()
        else:
            f = self.frac(e.position().toPoint())
            if f:
                self.clicked.emit(*f)
        self._press = None

    def wheelEvent(self, e):
        if self.nav is not None:
            self.nav.wheel(e.angleDelta().y(), self.frac(e.position().toPoint()), e.modifiers())
        else:
            self.wheel.emit(e.angleDelta().y())


class RangeSlider(QtW.QWidget):
    """A bar with two handles: the kept range along one axis."""
    changed = QtC.Signal(int, int)

    def __init__(self):
        super().__init__(); self.setMinimumHeight(32); self.setSizePolicy(QtW.QSizePolicy.Expanding, QtW.QSizePolicy.Fixed)
        self.mn, self.mx, self.lo, self.hi = 0, 1, 0, 1; self._grab = None

    def set_range(self, mn, mx, lo=None, hi=None):
        self.mn, self.mx = int(mn), max(int(mn) + 1, int(mx))
        self.lo = self.mn if lo is None else max(self.mn, int(lo)); self.hi = self.mx if hi is None else min(self.mx, int(hi)); self.update()

    def _x(self, v):
        return 9 + (self.width() - 18) * (v - self.mn) / (self.mx - self.mn)

    def _v(self, x):
        return int(round(self.mn + (self.mx - self.mn) * min(1.0, max(0.0, (x - 9) / max(1, self.width() - 18)))))

    def paintEvent(self, e):
        from . import gui_tokens as tk  # a thin track with two handles, as the sliders of the style sheet
        from .gui_theme import is_dark
        t = tk.theme(is_dark()); C = QtG.QColor; en = self.isEnabled()
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing); h = self.height(); cy = h / 2
        p.setPen(QtC.Qt.NoPen); p.setBrush(C(t["secondary-container"] if en else t["disabled-container"]))
        p.drawRoundedRect(QtC.QRectF(9, cy - 2, self.width() - 18, 4), 2, 2)
        x0, x1 = self._x(self.lo), self._x(self.hi)
        if x1 - x0 > 8:
            p.setBrush(C(t["secondary"] if en else t["disabled-content"])); p.drawRoundedRect(QtC.QRectF(x0 + 4, cy - 2, x1 - x0 - 8, 4), 2, 2)
        p.setBrush(C(t["primary"] if en else t["disabled-content"]))
        for x in (x0, x1):
            p.drawRoundedRect(QtC.QRectF(x - 3, cy - 9, 6, 18), 3, 3)

    def mousePressEvent(self, e):
        x = e.position().x(); dl, dh = abs(x - self._x(self.lo)), abs(x - self._x(self.hi))
        self._grab = "lo" if (dl < dh or (dl == dh and x < self._x(self.lo))) else "hi"
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if self._grab is None:
            return
        v = self._v(e.position().x())
        if self._grab == "lo":
            self.lo = max(self.mn, min(v, self.hi - 1))
        else:
            self.hi = min(self.mx, max(v, self.lo + 1))
        self.update(); self.changed.emit(self.lo, self.hi)

    def mouseReleaseEvent(self, e):
        self._grab = None
