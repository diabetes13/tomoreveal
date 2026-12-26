"""Icons of the window (3.7 phase 5), drawn in code in the manner of Material Symbols Rounded (24-unit grid, 2-unit
round strokes), so no icon files or fonts are needed. Each is tinted with a colour token of the theme and cached;
`set_icon` remembers the widget, and `retint()` draws them again when the theme changes.

Names follow Material Symbols: folder_open, category, movie_edit, palette, label, movie (the rail), undo, redo,
light_mode, dark_mode, play_arrow, pause, close, more_vert, add, check, warning, lightbulb, ads_click, help,
content_copy, content_cut, delete, expand_more, chevron_right, arrow_upward, arrow_downward."""
import math
import weakref

from PySide6 import QtCore as QtC
from PySide6 import QtGui as QtG

from . import gui_tokens as tk

_CACHE = {}
_USERS = []  # (weak widget, name, kwargs) of widgets whose icon follows the theme


def _dark():
    from .gui_theme import is_dark
    return is_dark()


def _P(*pts):
    path = QtG.QPainterPath(QtC.QPointF(*pts[0]))
    for p in pts[1:]:
        path.lineTo(QtC.QPointF(*p))
    return path


def _draw(p, name, col, filled):
    """Draw icon `name` on a 24 x 24 grid with pen colour col."""
    pen = QtG.QPen(col, 2.0, QtC.Qt.SolidLine, QtC.Qt.RoundCap, QtC.Qt.RoundJoin)
    p.setPen(pen); p.setBrush(col if filled else QtC.Qt.NoBrush)
    R = QtC.QRectF
    if name == "folder_open":
        p.drawPath(_P((3, 18), (3, 6), (9, 6), (11, 8), (19, 8), (19, 11)))
        p.setBrush(col if filled else QtC.Qt.NoBrush); p.drawPath(_P((3, 18), (6, 11), (22, 11), (19, 18), (3, 18)))
    elif name == "tune":  # (three sliders)
        for y, x in ((6, 9), (12, 16), (18, 7)):
            p.drawLine(QtC.QPointF(3, y), QtC.QPointF(21, y)); p.setBrush(col); p.drawEllipse(QtC.QPointF(x, y), 2.4, 2.4); p.setBrush(QtC.Qt.NoBrush)
    elif name == "folder":
        path = _P((3, 18), (3, 6), (9, 6), (11, 8), (21, 8), (21, 18)); path.closeSubpath(); p.drawPath(path)
    elif name == "category":
        p.drawPath(_P((12, 3), (17, 10.5), (7, 10.5), (12, 3))); p.drawEllipse(QtC.QPointF(7.5, 17), 3.6, 3.6)
        p.drawRect(R(13.5, 13.5, 7, 7))
    elif name in ("movie_edit", "movie"):
        p.drawRoundedRect(R(3, 8, 18, 12), 2, 2)
        p.drawPath(_P((3, 8), (4.5, 4), (19.5, 4), (21, 8)))
        for x in (8, 13, 18):
            p.drawLine(QtC.QPointF(x - 1.5, 4.5), QtC.QPointF(x - 3, 7.5))
        if name == "movie_edit":
            p.setBrush(QtC.Qt.NoBrush); p.drawLine(QtC.QPointF(10, 17), QtC.QPointF(16, 11))
        else:
            p.setBrush(col); p.setPen(QtC.Qt.NoPen)
            p.drawPolygon(QtG.QPolygonF([QtC.QPointF(10, 11), QtC.QPointF(15.5, 14), QtC.QPointF(10, 17)]))
    elif name == "palette":
        path = QtG.QPainterPath(); path.moveTo(12, 3)
        path.cubicTo(17.5, 3, 21, 6.5, 21, 11); path.cubicTo(21, 14, 18.5, 15, 16.5, 15); path.lineTo(15, 15)
        path.cubicTo(13.5, 15, 13, 16.5, 14, 17.5); path.cubicTo(15, 19, 14, 21, 12, 21)
        path.cubicTo(7, 21, 3, 17, 3, 12); path.cubicTo(3, 7, 7, 3, 12, 3); p.setBrush(QtC.Qt.NoBrush); p.drawPath(path)
        p.setBrush(col); p.setPen(QtC.Qt.NoPen)
        for x, y in ((7.5, 11), (10, 7), (14.5, 7), (17, 10.5)):
            p.drawEllipse(QtC.QPointF(x, y), 1.4, 1.4)
    elif name == "label":
        path = _P((4, 6), (15, 6), (20, 12), (15, 18), (4, 18)); path.closeSubpath(); p.drawPath(path)
    elif name in ("undo", "redo"):
        if name == "redo":
            p.translate(24, 0); p.scale(-1, 1)
        path = QtG.QPainterPath(QtC.QPointF(5, 10)); path.lineTo(14, 10); path.cubicTo(17.5, 10, 20, 12.5, 20, 15)
        path.cubicTo(20, 17.5, 17.5, 19, 14, 19); path.lineTo(9, 19); p.setBrush(QtC.Qt.NoBrush); p.drawPath(path)
        p.drawPath(_P((9, 6), (5, 10), (9, 14)))
    elif name == "light_mode":
        p.drawEllipse(QtC.QPointF(12, 12), 4, 4)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QtC.QPointF(12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), QtC.QPointF(12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))
    elif name == "dark_mode":
        outer = QtG.QPainterPath(); outer.addEllipse(QtC.QPointF(12, 12), 8.5, 8.5)
        cut = QtG.QPainterPath(); cut.addEllipse(QtC.QPointF(16.5, 8), 7, 7)
        p.drawPath(outer.subtracted(cut))
    elif name == "play_arrow":
        p.setBrush(col); p.drawPath(_P((8, 5), (19, 12), (8, 19), (8, 5)))
    elif name == "pause":
        p.setBrush(col); p.drawRoundedRect(R(6.5, 5, 3.5, 14), 1, 1); p.drawRoundedRect(R(14, 5, 3.5, 14), 1, 1)
    elif name == "close":
        p.drawLine(QtC.QPointF(6, 6), QtC.QPointF(18, 18)); p.drawLine(QtC.QPointF(18, 6), QtC.QPointF(6, 18))
    elif name == "more_vert":
        p.setBrush(col); p.setPen(QtC.Qt.NoPen)
        for y in (6, 12, 18):
            p.drawEllipse(QtC.QPointF(12, y), 1.9, 1.9)
    elif name in ("lock", "lock_open"):  # PLAN-3.7 Phase 6: a padlock, closed or open
        p.drawRoundedRect(QtC.QRectF(5, 11, 14, 10), 2, 2)
        if name == "lock":
            p.drawPath(_P((8, 11), (8, 8))); p.drawArc(QtC.QRectF(8, 4, 8, 8), 0, 180 * 16); p.drawPath(_P((16, 8), (16, 11)))
        else:
            p.drawPath(_P((8, 11), (8, 8))); p.drawArc(QtC.QRectF(8, 4, 8, 8), 0, 180 * 16); p.drawPath(_P((16, 8), (16, 9)))
        p.setBrush(col); p.setPen(QtC.Qt.NoPen); p.drawEllipse(QtC.QPointF(12, 16), 1.5, 1.5)
    elif name == "side_panel":
        p.drawRoundedRect(QtC.QRectF(4, 5, 16, 14), 2, 2); p.drawLine(QtC.QPointF(10, 5), QtC.QPointF(10, 19))
    elif name == "add":
        p.drawLine(QtC.QPointF(12, 5), QtC.QPointF(12, 19)); p.drawLine(QtC.QPointF(5, 12), QtC.QPointF(19, 12))
    elif name == "check":
        p.drawPath(_P((5, 12.5), (10, 17.5), (19.5, 7)))
    elif name == "warning":
        path = _P((12, 3.5), (21.5, 20), (2.5, 20)); path.closeSubpath(); p.drawPath(path)
        p.drawLine(QtC.QPointF(12, 9.5), QtC.QPointF(12, 14)); p.setBrush(col); p.setPen(QtC.Qt.NoPen)
        p.drawEllipse(QtC.QPointF(12, 17), 1.2, 1.2)
    elif name == "lightbulb":
        path = QtG.QPainterPath(QtC.QPointF(9, 16)); path.cubicTo(6, 14, 5.5, 11.5, 5.5, 9.5)
        path.cubicTo(5.5, 6, 8.5, 3, 12, 3); path.cubicTo(15.5, 3, 18.5, 6, 18.5, 9.5); path.cubicTo(18.5, 11.5, 18, 14, 15, 16)
        path.closeSubpath(); p.drawPath(path); p.drawLine(QtC.QPointF(9.5, 19.5), QtC.QPointF(14.5, 19.5))
    elif name == "ads_click":
        p.setBrush(QtC.Qt.NoBrush); p.drawEllipse(QtC.QPointF(11, 11), 7.5, 7.5); p.drawEllipse(QtC.QPointF(11, 11), 3.5, 3.5)
        p.setBrush(col); p.drawPath(_P((13, 13), (21, 16), (17.5, 17.5), (16, 21), (13, 13)))
    elif name == "help":
        p.drawEllipse(QtC.QPointF(12, 12), 9, 9)
        path = QtG.QPainterPath(QtC.QPointF(9.3, 9.5)); path.cubicTo(9.3, 7.8, 10.5, 7, 12, 7); path.cubicTo(13.7, 7, 14.8, 8, 14.8, 9.4)
        path.cubicTo(14.8, 11.5, 12, 11.6, 12, 13.8); p.drawPath(path)
        p.setBrush(col); p.setPen(QtC.Qt.NoPen); p.drawEllipse(QtC.QPointF(12, 16.8), 1.2, 1.2)
    elif name == "content_copy":
        p.drawRoundedRect(R(8, 3, 12, 14), 2, 2); p.drawPath(_P((5, 7), (5, 21), (16, 21)))
    elif name == "content_cut":
        p.drawEllipse(QtC.QPointF(6.5, 17.5), 3, 3); p.drawEllipse(QtC.QPointF(17.5, 17.5), 3, 3)
        p.drawLine(QtC.QPointF(8.7, 15.3), QtC.QPointF(18, 4)); p.drawLine(QtC.QPointF(15.3, 15.3), QtC.QPointF(6, 4))
    elif name == "delete":
        p.drawPath(_P((6, 7), (7, 20), (17, 20), (18, 7))); p.drawLine(QtC.QPointF(4, 7), QtC.QPointF(20, 7))
        p.drawPath(_P((9, 7), (9.5, 4), (14.5, 4), (15, 7))); p.drawLine(QtC.QPointF(10.5, 11), QtC.QPointF(10.5, 16))
        p.drawLine(QtC.QPointF(13.5, 11), QtC.QPointF(13.5, 16))
    elif name in ("arrow_upward", "arrow_downward"):
        if name == "arrow_downward":
            p.translate(0, 24); p.scale(1, -1)
        p.drawLine(QtC.QPointF(12, 19.5), QtC.QPointF(12, 5)); p.drawPath(_P((6, 11), (12, 5), (18, 11)))
    elif name == "expand_more":
        p.drawPath(_P((6, 9.5), (12, 15.5), (18, 9.5)))
    elif name == "chevron_right":
        p.drawPath(_P((9.5, 6), (15.5, 12), (9.5, 18)))
    elif name == "photo_camera":  # 2026-12-16: the app bar's Photo button
        p.drawPath(_P((3, 8), (8, 8), (9.5, 5), (14.5, 5), (16, 8), (21, 8), (21, 19), (3, 19), (3, 8)))
        p.setBrush(QtC.Qt.NoBrush); p.drawEllipse(QtC.QPointF(12, 13), 3.6, 3.6)
    else:  # an unknown name: a dot, never a crash
        p.setBrush(col); p.drawEllipse(QtC.QPointF(12, 12), 3, 3)


def pixmap(name, size=20, colour=None, filled=False, dark=None):
    dark = _dark() if dark is None else dark
    col = colour or tk.colour("on-surface-variant", dark)
    key = (name, size, col, filled)
    pm = _CACHE.get(key)
    if pm is None:
        dpr = 2; pm = QtG.QPixmap(size * dpr, size * dpr); pm.setDevicePixelRatio(dpr); pm.fill(QtC.Qt.transparent)
        p = QtG.QPainter(pm); p.setRenderHint(QtG.QPainter.Antialiasing); p.scale(size / 24.0, size / 24.0)
        _draw(p, name, QtG.QColor(col), filled); p.end(); _CACHE[key] = pm
    return pm


def icon(name, size=20, role="on-surface-variant", filled=False):
    """A QIcon tinted with a colour token of the current theme (greyed with disabled-content)."""
    dark = _dark()
    ic = QtG.QIcon()
    ic.addPixmap(pixmap(name, size, tk.colour(role, dark), filled, dark), QtG.QIcon.Normal)
    ic.addPixmap(pixmap(name, size, tk.colour("disabled-content", dark), filled, dark), QtG.QIcon.Disabled)
    if filled is False and name in RAIL_NAMES:  # the current step of the rail shows the filled icon (design)
        ic.addPixmap(pixmap(name, size, tk.colour("on-secondary-container", dark), name in FILLS, dark), QtG.QIcon.Normal, QtG.QIcon.On)
    return ic


RAIL_NAMES = ("folder_open", "category", "movie_edit", "palette", "label", "movie")
FILLS = ("folder_open", "category", "label")  # icons that read well filled (the clapperboards and the palette do not)


def set_icon(widget, name, size=20, role="on-surface-variant", filled=False):
    """Give a button an icon that follows the theme."""
    widget.setIcon(icon(name, size, role, filled)); widget.setIconSize(QtC.QSize(size, size))
    _USERS[:] = [u for u in _USERS if u[0]() is not None and u[0]() is not widget]  # (one entry per button)
    _USERS.append((weakref.ref(widget), name, dict(size=size, role=role, filled=filled)))


def retint():
    """The theme changed: every remembered icon is drawn again in its new colours."""
    from shiboken6 import isValid
    keep = []
    for ref, name, kw in _USERS:
        w = ref()
        if w is not None and isValid(w):
            w.setIcon(icon(name, **kw)); keep.append((ref, name, kw))
    _USERS[:] = keep
