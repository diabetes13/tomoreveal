"""Light and dark window themes (the window only; the movie keeps its own background). 3.7 phase 5: the palette and
one application style sheet are built from the design's colour tokens (gui_tokens); buttons say what they are with
the property "variant" (filled, tonal) and "hero" (the 56 px button of a screen)."""
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

CHOICES = (("System", "system"), ("Light", "light"), ("Dark", "dark"))
DIM = "color: palette(placeholder-text)"  # grey notes that follow the theme
# colour of each kind of movie part: timeline blocks, the Movie step's stripes and menus that list parts (3.6: one table)
TYPE_COLOURS = {"slide": "#4e79a7", "overview": "#59a14f", "focus": "#d1495b", "hold": "#8a8f98", "card": "#9c6ade", "path": "#e0a030",
                "clip": "#3a9ea5"}


def part_colour(part):
    """The colour of a movie part (by its type), as on the timeline."""
    return TYPE_COLOURS.get((part or {}).get("type", ""), "#888888")


def ink_on(colour):
    """White or near-black, whichever reads better on `colour` (WCAG contrast; white where both do)."""
    def lum(c):
        c = QtG.QColor(c); v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (c.redF(), c.greenF(), c.blueF())]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    L = lum(colour); white, dark = 1.05 / (L + 0.05), (L + 0.05) / (lum("#101418") + 0.05)
    return "#ffffff" if white >= 4.3 or white >= dark else "#101418"


def part_icon(part, size=12):
    """A small square of the part's colour, for menus that list parts."""
    pm = QtG.QPixmap(size, size); pm.fill(QtG.QColor(part_colour(part)))
    return QtG.QIcon(pm)

_MESSAGE = {False: {"err": "#c62828", "ok": "#2a7030"},   # readable on a light window
            True: {"err": "#ff7b72", "ok": "#56d364"}}    # readable on a dark window


def _palette(dark):
    """The window's palette from the design's colour tokens (guide-5-qt: one source for values). Written out in full:
    Fusion's own palette follows the system's colour scheme in Qt 6, so on a Windows in dark mode it was dark grey."""
    from . import gui_tokens as tk
    t = tk.theme(dark); P, c = QtG.QPalette, QtG.QColor
    pal = QtG.QPalette()
    for role, key in ((P.Window, "surface-container"), (P.WindowText, "on-surface"), (P.Base, "surface"),
                      (P.AlternateBase, "surface-container-low"), (P.Text, "on-surface"), (P.Button, "surface-container-highest"),
                      (P.ButtonText, "on-surface"), (P.BrightText, "error"), (P.Highlight, "primary"), (P.HighlightedText, "on-primary"),
                      (P.ToolTipBase, "inverse-surface"), (P.ToolTipText, "surface"), (P.PlaceholderText, "on-surface-variant"),
                      (P.Link, "primary"), (P.LinkVisited, "tertiary"), (P.Accent, "primary"), (P.Light, "surface-container-lowest"),
                      (P.Midlight, "surface-container-high"), (P.Mid, "outline-variant"), (P.Dark, "outline"), (P.Shadow, "scrim")):
        pal.setColor(role, c(t[key]))
    for role, key in ((P.WindowText, "disabled-content"), (P.Text, "disabled-content"), (P.ButtonText, "disabled-content"),
                      (P.Button, "disabled-container"), (P.Highlight, "disabled-container"), (P.HighlightedText, "disabled-content"),
                      (P.Accent, "disabled-content"), (P.Base, "surface-container-low")):
        pal.setColor(P.Disabled, role, c(t[key]))
    return pal


def light_palette():
    return _palette(False)


def dark_palette():
    return _palette(True)


STYLE = """
QWidget#app_bar, QWidget#rail { background: %(surface-container)s; }
QWidget#stage { background: %(stage)s; border-radius: 8px; }
Preview { background: %(stage)s; color: %(on-stage)s; }
QWidget#left_panel, QStackedWidget#inspector, QWidget#timeline { background: %(surface)s; border: 1px solid %(outline-variant)s; border-radius: 8px; }
QScrollArea, QScrollArea > QWidget#qt_scrollarea_viewport { background: transparent; }
QSplitter::handle { background: transparent; }
QLabel#step_count { color: %(on-surface-variant)s; }
QToolTip { background: %(inverse-surface)s; color: %(surface)s; border: 0px; padding: 4px 8px; border-radius: 4px; }
QPushButton { color: %(on-surface)s; background: %(surface-container-low)s; border: 1px solid %(outline-variant)s;
              border-radius: 4px; padding: 4px 12px; min-height: 20px; }
QPushButton:hover { background: %(surface-container-hover)s; }
QToolButton#levels_note { color: %(primary)s; background: transparent; border: 0px; padding: 6px 4px; text-align: left; }
QToolButton#levels_note { color: %(on-surface-variant)s; text-decoration: underline; }
QToolButton#levels_note:hover { color: %(on-surface)s; }
QPushButton:pressed { background: %(surface-pressed)s; border-radius: 3px; }
QPushButton:checked { background: %(secondary-container)s; color: %(on-secondary-container)s; border-color: %(primary)s; }
QPushButton:disabled { color: %(disabled-content)s; background: %(disabled-container)s; border-color: %(disabled-container)s; }
QPushButton:flat { background: transparent; border: 0px; color: %(primary)s; }
QPushButton:flat:hover { background: %(surface-hover)s; }
QPushButton:flat:checked { background: %(secondary-container)s; color: %(on-secondary-container)s; }
QPushButton:flat:pressed { background: %(surface-pressed)s; }
QPushButton:flat:disabled { color: %(disabled-content)s; background: transparent; }
QPushButton[variant="filled"] { background: %(primary)s; color: %(on-primary)s; border: 0px; border-radius: 5px;
                                min-height: 28px; padding: 6px 20px; font-weight: 600; }
QPushButton[variant="filled"]:hover { background: %(primary-hover)s; }
QPushButton[variant="filled"]:pressed { background: %(primary-pressed)s; border-radius: 3px; }
QPushButton[variant="filled"]:disabled { background: %(disabled-container)s; color: %(disabled-content)s; }
QPushButton[variant="tonal"] { background: %(secondary-container)s; color: %(on-secondary-container)s; border: 0px;
                               border-radius: 5px; min-height: 28px; padding: 6px 16px; }
QPushButton[variant="tonal"]:hover { background: %(secondary-container-hover)s; }
QPushButton[variant="tonal"]:pressed { background: %(secondary-container-pressed)s; border-radius: 3px; }
QPushButton[variant="tonal"]:disabled { background: %(disabled-container)s; color: %(disabled-content)s; }
QPushButton[hero="true"] { min-height: 44px; border-radius: 6px; padding: 6px 28px; }
QPushButton[hero="true"]:pressed { border-radius: 5px; }
QToolButton { color: %(on-surface)s; background: %(surface-container-low)s; border: 1px solid %(outline-variant)s;
              border-radius: 4px; padding: 2px 6px; }
QToolButton:hover { background: %(surface-container-hover)s; }
QToolButton:pressed { background: %(surface-pressed)s; }
QToolButton:checked { background: %(secondary-container)s; color: %(on-secondary-container)s; border-color: %(primary)s; }
QToolButton:disabled { color: %(disabled-content)s; background: %(disabled-container)s; border-color: %(disabled-container)s; }
QToolButton[autoRaise="true"] { background: transparent; border: 0px; }
QToolButton[autoRaise="true"]:hover { background: %(surface-hover)s; }
QToolButton[autoRaise="true"]:checked { background: %(secondary-container)s; }
QToolButton[autoRaise="true"]:disabled { background: transparent; }
QToolButton[popupMode="2"] { padding-right: 18px; }
QToolButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: center right; right: 5px; }
QToolButton[variant="tonal"] { background: %(secondary-container)s; color: %(on-secondary-container)s; border: 0px;
                               border-radius: 5px; min-height: 28px; padding: 4px 28px 4px 16px; }
QToolButton[variant="tonal"]:hover { background: %(secondary-container-hover)s; }
QToolButton[variant="tonal"]:pressed { background: %(secondary-container-pressed)s; }
QWidget#rail QToolButton { border: 0px; border-radius: 5px; padding: 4px 2px; color: %(on-surface-variant)s; background: transparent; }
QWidget#rail QToolButton:hover { background: %(surface-container-hover)s; }
QWidget#rail QToolButton:checked { background: %(secondary-container)s; color: %(on-surface)s; font-weight: 600; }
QWidget#rail QToolButton:disabled { color: %(disabled-content)s; }
QLineEdit, QTextEdit#words { background: %(surface)s; border: 1px solid %(field-edge)s; border-radius: 4px; padding: 5px 8px;
            selection-background-color: %(primary)s; selection-color: %(on-primary)s; }
QLineEdit:focus { border: 2px solid %(primary)s; padding: 4px 7px; }
QLineEdit[tomoreveal_number="true"] { padding: 3px 5px; }
QLineEdit[tomoreveal_number="true"]:focus { padding: 2px 4px; }
QTextEdit#words { padding: 1px 3px; }
QTextEdit#words:focus { border: 2px solid %(primary)s; padding: 0px 2px; }
QLineEdit:disabled { color: %(disabled-content)s; background: %(surface-container-low)s; }
QComboBox, QAbstractSpinBox { background: %(surface)s; color: %(on-surface)s; border: 1px solid %(field-edge)s; border-radius: 4px;
                              min-height: 24px; selection-background-color: %(primary)s; selection-color: %(on-primary)s; }
QComboBox { padding: 1px 2px 1px 8px; }
QAbstractSpinBox { padding: 0px 0px 0px 6px; }
QComboBox:hover, QAbstractSpinBox:hover { border-color: %(primary)s; }
QComboBox:focus, QAbstractSpinBox:focus { border: 1px solid %(primary)s; }
QComboBox:disabled, QAbstractSpinBox:disabled { color: %(disabled-content)s; background: %(surface-container-low)s;
                                                border-color: %(disabled-container)s; }
QComboBox::drop-down { border: 0px; width: 18px; }
QComboBox::down-arrow { image: url(%(down-image)s); width: 10px; height: 10px; }
QComboBox::down-arrow:disabled { image: url(%(down-off-image)s); }
QComboBox QAbstractItemView { background: %(surface-container)s; color: %(on-surface)s; border: 1px solid %(outline-variant)s;
                              selection-background-color: %(secondary-container)s; selection-color: %(on-secondary-container)s; }
QAbstractSpinBox QLineEdit, QComboBox QLineEdit { border: 0px; padding: 0px; min-height: 0px; background: transparent; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { subcontrol-origin: border; width: 15px; border: 0px; background: transparent; }
QAbstractSpinBox::up-button { subcontrol-position: top right; margin-top: 1px; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; margin-bottom: 1px; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background: %(surface-container-high)s; }
QAbstractSpinBox::up-arrow { image: url(%(up-image)s); width: 8px; height: 8px; }
QAbstractSpinBox::down-arrow { image: url(%(down-image)s); width: 8px; height: 8px; }
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off { image: url(%(up-off-image)s); }
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off { image: url(%(down-off-image)s); }
QScrollBar { background: transparent; border: 0px; }
QScrollBar:vertical { width: 12px; }
QScrollBar:horizontal { height: 12px; }
QScrollBar::handle { background: %(outline-variant)s; border-radius: 4px; margin: 2px; }
QScrollBar::handle:hover, QScrollBar::handle:pressed { background: %(outline)s; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog QPushButton:default { background: %(primary)s; color: %(on-primary)s; border-color: %(primary)s; font-weight: 600; }
QDialog QPushButton:default:hover { background: %(primary-hover)s; }
QDialog QPushButton:default:disabled { background: %(disabled-container)s; color: %(disabled-content)s; border-color: %(disabled-container)s; }
QGroupBox { border: 0px; border-top: 1px solid %(outline-variant)s; margin-top: 14px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 0px; padding: 0px 4px 0px 0px;
                   color: %(on-surface)s; font-weight: 600; }
QMenu { background: %(surface-container)s; border: 1px solid %(outline-variant)s; padding: 4px 0px; }
QMenu::item:selected { background: %(secondary-container)s; color: %(on-secondary-container)s; }
QMenu::item:disabled { color: %(disabled-content)s; }
QFrame#part { background: %(surface-container-low)s; border: 0px; border-radius: 5px; }
QFrame#part:hover { background: %(surface-container-hover)s; }
QFrame#part[selected="true"] { background: %(secondary-container)s; border: 1px solid %(primary)s; }
QWidget[selected="true"] { background: %(secondary-container)s; border-radius: 5px; }
QSlider:horizontal { min-height: 32px; }
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: %(secondary-container)s; }
QSlider::sub-page:horizontal { background: %(secondary)s; border-radius: 2px; margin-right: 3px; }
QSlider::add-page:horizontal { background: %(secondary-container)s; border-radius: 2px; margin-left: 3px; }
QSlider::handle:horizontal { background: %(primary)s; width: 6px; margin: -7px 0px; border-radius: 3px; }
QSlider::handle:horizontal:pressed { background: %(primary-pressed)s; }
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled { background: %(disabled-content)s; }
QSlider::add-page:horizontal:disabled { background: %(disabled-container)s; }
QFrame#snackbar { background: %(inverse-surface)s; border-radius: 8px; }
QFrame#snackbar QLabel { color: %(surface)s; }
QFrame#snackbar QPushButton { background: transparent; border: 0px; color: %(inverse-primary)s; font-weight: 600; }
QFrame#snackbar QToolButton, QFrame#pickbanner QToolButton, QFrame#coachcard QToolButton { background: transparent; border: 0px; }
QFrame#pickbanner { background: %(tertiary-container)s; border-radius: 5px; }
QFrame#pickbanner QLabel { color: %(on-tertiary-container)s; }
QLabel#keycap { border: 1px solid %(on-tertiary-container)s; border-radius: 3px; padding: 0px 4px; }
QFrame#coachcard[tone="tip"] { background: %(primary-container)s; border: 0px; border-radius: 5px; }
QFrame#coachcard[tone="tip"] QLabel, QFrame#coachcard[tone="tip"] QPushButton { color: %(on-primary-container)s; }
QFrame#coachcard[tone="caution"] { background: %(tertiary-container)s; border: 0px; border-radius: 5px; }
QFrame#coachcard[tone="caution"] QLabel, QFrame#coachcard[tone="caution"] QPushButton { color: %(on-tertiary-container)s; }
QFrame#coachcard[tone="error"] { background: %(error-container)s; border: 0px; border-radius: 5px; }
QFrame#coachcard[tone="error"] QLabel, QFrame#coachcard[tone="error"] QPushButton { color: %(on-error-container)s; }
QFrame#coachcard QPushButton { font-weight: 600; }
QCheckBox::indicator, QAbstractItemView::indicator { width: 12px; height: 12px; border: 2px solid %(on-surface-variant)s;
                                                     border-radius: 3px; background: transparent; }
QCheckBox::indicator:checked, QAbstractItemView::indicator:checked { background: %(primary)s; border-color: %(primary)s;
                                                                     image: url(%(check-image)s); }
QCheckBox::indicator:disabled, QAbstractItemView::indicator:disabled { border-color: %(disabled-content)s; }
QCheckBox::indicator:checked:disabled, QAbstractItemView::indicator:checked:disabled { background: %(disabled-content)s; }
QRadioButton::indicator { width: 12px; height: 12px; border: 2px solid %(on-surface-variant)s; border-radius: 8px; background: transparent; }
QRadioButton::indicator:checked { border-color: %(primary)s; background: qradialgradient(cx: 0.5, cy: 0.5, radius: 0.5, fx: 0.5,
                                  fy: 0.5, stop: 0 %(primary)s, stop: 0.55 %(primary)s, stop: 0.6 transparent); }
QRadioButton::indicator:disabled { border-color: %(disabled-content)s; }
"""


def style_sheet(dark):
    """The one application style sheet (design guide-5: level 1), from the colour tokens of the theme."""
    from . import gui_tokens as tk
    t = tk.theme(dark); arrow, off = t["on-surface-variant"], t["disabled-content"]
    return STYLE % {**t, "field-edge": t["outline"], "check-image": check_image(t["on-primary"]),
                    "up-image": check_image(arrow, "up"), "down-image": check_image(arrow, "down"),
                    "up-off-image": check_image(off, "up"), "down-off-image": check_image(off, "down")}


MARKS = {"tick": ((10, 25), (20, 35), (38, 14)), "up": ((8, 33), (24, 16), (40, 33)), "down": ((8, 15), (24, 32), (40, 15))}


def check_image(colour, mark="tick"):
    """A tick drawn in `colour`, as a picture file the style sheet can name (2026-12-17: Fusion's tick boxes were
    near-black on the dark window, so unticked boxes could not be seen; the boxes are now drawn by the style sheet,
    which takes the tick only as a file). Kept in TomoReveal's own folder; "" when it cannot be written."""
    import os
    from .project import data_dir
    try:
        folder = os.path.join(data_dir(), "theme"); os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{mark}-{colour.lstrip('#')}.png")
        if not os.path.exists(path):
            img = QtG.QImage(48, 48, QtG.QImage.Format_ARGB32); img.fill(QtC.Qt.transparent)
            p = QtG.QPainter(img); p.setRenderHint(QtG.QPainter.Antialiasing)
            pen = QtG.QPen(QtG.QColor(colour), 7); pen.setCapStyle(QtC.Qt.RoundCap); pen.setJoinStyle(QtC.Qt.RoundJoin); p.setPen(pen)
            p.drawPolyline([QtC.QPointF(*q) for q in MARKS[mark]]); p.end()
            tmp = path + ".tmp.png"
            if not img.save(tmp, "PNG"):
                return ""
            os.replace(tmp, path)
        return path.replace(os.sep, "/")
    except OSError:
        return ""


def system_is_dark(app):
    """The desktop's colour scheme (Qt 6.5+); Light where Qt cannot tell."""
    hints = app.styleHints()
    scheme = getattr(hints, "colorScheme", None)
    try:
        return scheme is not None and scheme() == QtC.Qt.ColorScheme.Dark
    except Exception:
        return False


def resolve(choice, app):
    return system_is_dark(app) if choice == "system" else choice == "dark"


def qt_color_scheme(choice):
    """The colour scheme Qt is told: Light or Dark, or Unknown for System (the desktop decides)."""
    S = QtC.Qt.ColorScheme
    return {"light": S.Light, "dark": S.Dark}.get(choice, S.Unknown)


def _tell_qt(app, choice):
    """Qt 6.8+: the title bar and Qt's own dialogs follow the theme too. Older Qt can't; the palette is enough there."""
    try:
        app.styleHints().setColorScheme(qt_color_scheme(choice))
    except (AttributeError, RuntimeError):
        pass


def apply_theme(app, choice):
    """Fusion style with a light or dark palette; returns True when dark."""
    choice = choice if choice in ("system", "light", "dark") else "system"
    _tell_qt(app, choice)  # first: for System, the desktop's own scheme is read after this
    dark = resolve(choice, app)
    base = QtW.QStyleFactory.create("Fusion"); app.setStyle(base)
    app.setPalette(dark_palette() if dark else light_palette())
    app.setProperty("tomoreveal_dark", dark)
    app.setProperty("tomoreveal_base_style", base.name().lower())  # (the style sheet wraps it in a style of its own)
    app.setStyleSheet(style_sheet(dark))  # 3.7 phase 5: the design's colours, corners and variants
    from .gui_icons import retint
    retint()  # icons in the colours of the theme
    for w in app.allWidgets():  # style sheets that use palette(...) are resolved again
        if w.styleSheet():
            w.setStyleSheet(w.styleSheet())
        w.update()
    return dark


def is_dark(app=None):
    app = app or QtW.QApplication.instance()
    return bool(app and app.property("tomoreveal_dark"))


def message_color(kind, on_snackbar=False):
    """Colour of a message: on the window, or on the snackbar (3.7), whose background is the inverse of the window's."""
    if not on_snackbar:
        return _MESSAGE[is_dark()].get(kind)
    from . import gui_tokens as tk
    dark = is_dark()
    return {"err": tk.colour("error", not dark), "ok": tk.colour("surface", dark)}.get(kind)


def figures(font):
    """The same font size with digits of one width, for times, lengths and counts that change."""
    f = QtG.QFont(font); f.setFamilies(["JetBrains Mono", "Roboto Mono", "Noto Sans Mono", "Cascadia Mono", "Menlo", "DejaVu Sans Mono"]); f.setStyleHint(QtG.QFont.Monospace); f.setPointSizeF(font.pointSizeF() * 0.94)
    return f


def restyle(w):
    """A property that the style sheet selects on changed (variant, selected, tone): draw the widget again."""
    st = w.style(); st.unpolish(w); st.polish(w); w.update()


def variant(w, kind, size=None):
    """Mark a button as filled / tonal (design guide-5: variants as properties); size "l" makes it the 56 px hero of a
    screen (property "hero": QWidget already has a property called "size")."""
    w.setProperty("variant", kind)
    if size == "l":
        w.setProperty("hero", True)
    restyle(w)
    return w
