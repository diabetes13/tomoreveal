"""Level 2 of the design (3.7 phase 6): painted controls and a little motion (design guide-4-motion, guide-5-qt).

- `Switch`: on / off at once, the handle slides (small: 40 x 24 for rows of a list; default 52 x 32).
- `WavyProgress`: the progress of making a movie; the done part is a slowly moving wave (a QProgressBar, so code
  that sets its value is unchanged).
- `LoadingIndicator`: a shape that turns and changes while files are read, with one line of text.
- `press_corner(button)`: the corner of a button gets sharper while it is pressed, and rounds again on release.
- `less_motion()`: View ▸ Less motion, or the desktop asking for no animation: every movement is instant, the wave
  is a straight bar and the loading shape stands still.

Nothing here animates over the picture: these widgets sit in the panels, or are opaque children of the stage."""
import math

from PySide6 import QtCore as QtC
from PySide6 import QtGui as QtG
from PySide6 import QtWidgets as QtW

from . import gui_tokens as tk

KEY = "view/less_motion"


def _dark():
    from .gui_theme import is_dark
    return is_dark()


def less_motion():
    """The user chose View ▸ Less motion, or the desktop asks for no animation (the style's animation time is 0)."""
    if QtC.QSettings().value(KEY, False, type=bool):
        return True
    app = QtW.QApplication.instance()
    try:
        return app is not None and app.style().styleHint(QtW.QStyle.SH_Widget_Animation_Duration) == 0
    except Exception:
        return False


def duration(name):
    """A duration of the design in ms (0 with less motion for spatial movement; effects keep the fast one)."""
    if less_motion():
        return 0 if "spatial" in name else tk.DURATION["dur-fast-effects"]
    return tk.DURATION[name]


class Switch(QtW.QAbstractButton):
    """A checkable button drawn as a switch; `small` for rows of a list."""

    def __init__(self, small=True, parent=None):
        super().__init__(parent); self.setCheckable(True); self.small = small; self._pos = 0.0
        self.setCursor(QtC.Qt.PointingHandCursor); self.setFocusPolicy(QtC.Qt.TabFocus)
        self._anim = QtC.QVariantAnimation(self); self._anim.valueChanged.connect(self._moved)
        self._anim.setEasingCurve(QtC.QEasingCurve.OutBack)
        self.toggled.connect(self._slide)

    def sizeHint(self):  # noqa: N802 (Qt name)
        return QtC.QSize(40, 24) if self.small else QtC.QSize(52, 32)

    def minimumSizeHint(self):  # noqa: N802 (Qt name)
        return self.sizeHint()

    def setChecked(self, on):  # noqa: N802 (Qt name): put without sliding when set from code
        was = self.isChecked(); super().setChecked(on)
        if was == bool(on):
            self._pos = 1.0 if on else 0.0; self.update()

    def _slide(self, on):
        end = 1.0 if on else 0.0; ms = duration("dur-fast-spatial")
        if ms <= 0 or not self.isVisible():
            self._anim.stop(); self._pos = end; self.update(); return
        self._anim.stop(); self._anim.setStartValue(self._pos); self._anim.setEndValue(end); self._anim.setDuration(ms)
        self._anim.start()

    def _moved(self, v):
        self._pos = float(v); self.update()

    def paintEvent(self, e):  # noqa: N802 (Qt name)
        t = tk.theme(_dark()); C = QtG.QColor
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        w, h = (40, 24) if self.small else (52, 32)
        r = QtC.QRectF((self.width() - w) / 2 + 1, (self.height() - h) / 2 + 1, w - 2, h - 2)
        on = self.isChecked(); en = self.isEnabled(); f = max(0.0, min(1.0, self._pos))
        if not en:
            track, border, knob = C(t["disabled-container"]), C(t["disabled-content"]), C(t["disabled-content"])
        elif on:
            track, border, knob = C(t["secondary"]), C(t["secondary"]), C(t["on-secondary"])
        else:
            track, border, knob = C(t["surface-container-highest"]), C(t["outline"]), C(t["outline"])
        p.setPen(QtG.QPen(border, 2)); p.setBrush(track); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        small, big = (12, 18) if self.small else (16, 24)
        d = (small + (big - small) * f) + (2 if self.isDown() else 0)
        cx = r.left() + r.height() / 2 + f * (r.width() - r.height())
        p.setPen(QtC.Qt.NoPen); p.setBrush(knob); p.drawEllipse(QtC.QPointF(cx, r.center().y()), d / 2, d / 2)
        if self.hasFocus():
            p.setPen(QtG.QPen(C(t["primary"]), 2)); p.setBrush(QtC.Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), r.height() / 2 + 2, r.height() / 2 + 2)
        p.end()

    def showEvent(self, e):  # noqa: N802 (Qt name)
        self._pos = 1.0 if self.isChecked() else 0.0; super().showEvent(e)


class WavyProgress(QtW.QProgressBar):
    """Making the movie: the done part is a wave (amplitude 3, wavelength 40, stroke 4) that moves slowly towards the
    end; the rest is a flat track with a stop dot. With less motion the wave is a straight bar."""

    def __init__(self):
        super().__init__(); self.setTextVisible(False); self.setMinimumHeight(16); self.setMaximumHeight(16)
        self._phase = 0.0
        self.timer = QtC.QTimer(self); self.timer.setInterval(40); self.timer.timeout.connect(self._tick)

    def showEvent(self, e):  # noqa: N802 (Qt name)
        if not less_motion():
            self.timer.start()
        super().showEvent(e)

    def hideEvent(self, e):  # noqa: N802 (Qt name)
        self.timer.stop(); super().hideEvent(e)

    def _tick(self):
        self._phase = (self._phase + 2.0) % 40.0; self.update()

    def fraction(self):
        span = self.maximum() - self.minimum()
        return 0.0 if span <= 0 else max(0.0, min(1.0, (self.value() - self.minimum()) / span))

    def paintEvent(self, e):  # noqa: N802 (Qt name)
        t = tk.theme(_dark()); C = QtG.QColor
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        w, cy = self.width() - 4, self.height() / 2; x0 = 2; f = self.fraction(); xe = x0 + w * f
        pen = QtG.QPen(C(t["primary"]), 4, QtC.Qt.SolidLine, QtC.Qt.RoundCap); p.setPen(pen)
        if xe > x0 + 2:
            if less_motion():
                p.drawLine(QtC.QPointF(x0 + 2, cy), QtC.QPointF(xe, cy))
            else:
                path = QtG.QPainterPath(QtC.QPointF(x0 + 2, cy + 3 * math.sin((x0 + 2 - self._phase) * 2 * math.pi / 40)))
                x = x0 + 2
                while x < xe:
                    x = min(xe, x + 2)
                    path.lineTo(x, cy + 3 * math.sin((x - self._phase) * 2 * math.pi / 40))
                p.setBrush(QtC.Qt.NoBrush); p.drawPath(path)
        if xe + 8 < x0 + w:
            p.setPen(QtG.QPen(C(t["secondary-container"]), 4, QtC.Qt.SolidLine, QtC.Qt.RoundCap))
            p.drawLine(QtC.QPointF(xe + 8, cy), QtC.QPointF(x0 + w - 2, cy))
            p.setPen(QtC.Qt.NoPen); p.setBrush(C(t["primary"])); p.drawEllipse(QtC.QPointF(x0 + w - 2, cy), 2, 2)
        p.end()


def _shape(kind, n=64):
    """Outline points of a shape of the design's shape library, around (0, 0) with radius about 1."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        if kind == "clover":
            r = 0.82 + 0.18 * math.cos(4 * a)
        elif kind == "cookie":
            r = 0.9 + 0.1 * math.cos(9 * a)
        elif kind == "pentagon":
            k = 2 * math.pi / 5; r = math.cos(math.pi / 5) / math.cos((a % k) - k / 2); r = 0.75 + 0.25 * r
        else:  # circle
            r = 0.92
        pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


SHAPES = [_shape(k) for k in ("cookie", "pentagon", "clover", "circle")]


class LoadingIndicator(QtW.QFrame):
    """A 38 px shape in a 48 px round that turns and changes between shapes, with one line of text under it (shown on
    the stage while files are read, after 300 ms). With less motion it is a still shape."""

    def __init__(self, parent):
        super().__init__(parent); self.setObjectName("loading"); self.setAttribute(QtC.Qt.WA_StyledBackground)
        v = QtW.QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(8)
        self.shape = QtW.QWidget(); self.shape.setFixedSize(48, 48); self.shape.paintEvent = self._paint_shape
        self.label = QtW.QLabel(""); self.label.setWordWrap(True); self.label.setAlignment(QtC.Qt.AlignCenter)
        self.label.setMaximumWidth(360)
        v.addWidget(self.shape, 0, QtC.Qt.AlignHCenter); v.addWidget(self.label)
        self.cancel_btn = QtW.QPushButton("Cancel"); self.cancel_btn.hide()  # 3.7 3.2.2: stop reading; nothing changes
        self.cancel_btn.setToolTip("Stop this job (reading files, flipping, changing the size): everything stays as it was before")
        self.cancel_btn.clicked.connect(lambda: self._cancel() if self._cancel else None); self._cancel = None
        v.addWidget(self.cancel_btn, 0, QtC.Qt.AlignHCenter)
        self._t = 0.0; self.timer = QtC.QTimer(self); self.timer.setInterval(33); self.timer.timeout.connect(self._tick)
        self.delay = QtC.QTimer(self); self.delay.setSingleShot(True); self.delay.setInterval(300); self.delay.timeout.connect(self._appear)
        self.hide()

    def start(self, text, cancel=None):
        """Show after 300 ms (a shorter wait shows nothing). cancel: called by its Cancel button (none: no button)."""
        self.label.setText(text or "Reading the files ..."); self._cancel = cancel
        self.cancel_btn.setVisible(cancel is not None); self.cancel_btn.setEnabled(True)
        if not self.isVisible():
            self.delay.start()

    def stop(self):
        self.delay.stop(); self.timer.stop(); self.hide()

    def _appear(self):
        self.adjustSize(); p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, (p.height() - self.height()) // 2); self.show(); self.raise_()
        if not less_motion():
            self.timer.start()

    def _tick(self):
        self._t += 0.033; self.shape.update()

    def _paint_shape(self, e):
        t = tk.theme(_dark()); p = QtG.QPainter(self.shape); p.setRenderHint(QtG.QPainter.Antialiasing)
        p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor(t["primary-container"])); p.drawEllipse(QtC.QRectF(0, 0, 48, 48))
        k = self._t / 0.65  # one shape every 650 ms (dur-slow-spatial)
        i = int(k) % len(SHAPES); f = k - int(k); f = f * f * (3 - 2 * f)
        a, b = SHAPES[i], SHAPES[(i + 1) % len(SHAPES)]; turn = self._t * 1.6
        poly = QtG.QPolygonF()
        for (ax, ay), (bx, by) in zip(a, b):
            x, y = ax + (bx - ax) * f, ay + (by - ay) * f
            c, s = math.cos(turn), math.sin(turn)
            poly.append(QtC.QPointF(24 + 19 * (c * x - s * y), 24 + 19 * (s * x + c * y)))
        p.setBrush(QtG.QColor(t["on-primary-container"])); p.drawPolygon(poly); p.end()


class _Corner(QtC.QObject):
    """The pressed corner: a button's corner goes from round to corner-sm while it is held, and back on release."""

    def __init__(self, button, rest, pressed):
        super().__init__(button); self.b, self.rest, self.pressed = button, rest, pressed
        self.anim = QtC.QVariantAnimation(self); self.anim.valueChanged.connect(self._set)
        self.anim.setEasingCurve(QtC.QEasingCurve.OutCubic); self.radius = rest
        button.installEventFilter(self)

    def eventFilter(self, obj, e):  # noqa: N802 (Qt name)
        if e.type() == QtC.QEvent.MouseButtonPress and e.button() == QtC.Qt.LeftButton and obj.isEnabled():
            self._go(self.pressed)
        elif e.type() == QtC.QEvent.MouseButtonRelease and e.button() == QtC.Qt.LeftButton:
            self._go(self.rest)
        return False

    def _go(self, target):
        ms = duration("dur-fast-spatial")
        self.anim.stop()
        if ms <= 0:
            self._set(target); return
        self.anim.setStartValue(float(self.radius)); self.anim.setEndValue(float(target)); self.anim.setDuration(ms // 2)
        self.anim.start()

    def _set(self, v):
        self.radius = int(round(float(v)))
        self.b.setStyleSheet(f"border-radius: {self.radius}px;")  # (the widget's own sheet wins over the application's)


def press_corner(button, rest=None, pressed=3):
    """Give a filled or tonal button the pressed-corner motion of the design."""
    rest = rest if rest is not None else (6 if button.property("hero") else 5)
    button._corner = _Corner(button, rest, pressed)
    return button._corner
