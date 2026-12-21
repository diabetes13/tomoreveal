"""Gallery tiles (3.7 phase 3.3): a choice shown as a small picture, a name and one line (design: GalleryTile).

The Movie step's gallery of kinds of part uses the "add" behaviour: a click adds that kind of part after the part
under the playhead and selects it; no tile stays selected, except "Close-up of what I click" while the program waits
for that click. A tile that can't be used now is greyed out and says why on its line ("Needs a segmentation").

The pictures are drawn here with QPainter in the part's timeline colour on a dark stage, so they need no files and
no rendering (phase 5 brings the icons of the design)."""
import math

from PySide6 import QtCore as QtC
from PySide6 import QtGui as QtG
from PySide6 import QtWidgets as QtW

from .gui_theme import TYPE_COLOURS
from .models import models_of as _models_of

PIC_W, PIC_H = 72, 45   # 16:10
DRAW_W, DRAW_H = 86, 54  # the pictures are drawn at this size and scaled
STAGE = "#2f3237"


def kind_picture(kind, w=PIC_W, h=PIC_H, enabled=True):
    """A small picture of a kind of part, in its timeline colour."""
    dpr = 2
    pm = QtG.QPixmap(w * dpr, h * dpr); pm.setDevicePixelRatio(dpr); pm.fill(QtC.Qt.transparent)
    p = QtG.QPainter(pm); p.setRenderHint(QtG.QPainter.Antialiasing)
    p.scale(w / DRAW_W, h / DRAW_H); w, h = DRAW_W, DRAW_H
    path = QtG.QPainterPath(); path.addRoundedRect(QtC.QRectF(0, 0, w, h), 6, 6); p.fillPath(path, QtG.QColor(STAGE))
    colour = {"slide_up": "slide", "reveal": "slide", "slice_close": "slide", "overview": "overview", "view": "overview",
              "closeup": "focus", "pick": "focus", "model": "focus", "peel": "overview", "path": "path", "hold": "hold", "card": "card", "clip": "clip"}.get(kind, "hold")
    c = QtG.QColor(TYPE_COLOURS[colour]); light = QtG.QColor("#d9dce1"); cx, cy = w / 2, h / 2
    pen = QtG.QPen(c, 2); pen.setCapStyle(QtC.Qt.RoundCap); pen.setJoinStyle(QtC.Qt.RoundJoin)

    def slab(x, y, sw, sh, fill):
        poly = QtG.QPolygonF([QtC.QPointF(x + sh, y), QtC.QPointF(x + sw + sh, y), QtC.QPointF(x + sw, y + sh), QtC.QPointF(x, y + sh)])
        p.setPen(QtG.QPen(light, 1)); p.setBrush(fill); p.drawPolygon(poly)

    def blob(x, y, r, col):
        p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor(col)); p.drawEllipse(QtC.QPointF(x, y), r, r)

    def arrow(x0, y0, x1, y1):
        p.setPen(pen); p.drawLine(QtC.QPointF(x0, y0), QtC.QPointF(x1, y1))
        a = math.atan2(y1 - y0, x1 - x0)
        for d in (2.5, -2.5):
            p.drawLine(QtC.QPointF(x1, y1), QtC.QPointF(x1 - 6 * math.cos(a + d * 0.2), y1 - 6 * math.sin(a + d * 0.2)))
    grey = QtG.QColor(120, 124, 130)
    if kind == "slide_up":
        for i, y in enumerate((36, 27, 18)):
            slab(18, y, 40, 10, QtG.QColor(grey.red() + 25 * i, grey.green() + 25 * i, grey.blue() + 25 * i))
        arrow(72, 42, 72, 12)
    elif kind == "reveal":
        slab(16, 32, 48, 12, grey)
        for x, y, r, col in ((30, 24, 6, "#4fb3e8"), (46, 20, 5, "#d1495b"), (58, 26, 4, "#9bd770")):
            blob(x, y, r, col)
        arrow(76, 14, 76, 42)
    elif kind == "slice_close":
        slab(12, 14, 50, 26, grey)
        p.setPen(pen); p.setBrush(QtC.Qt.NoBrush); p.drawRect(QtC.QRectF(30, 20, 18, 12))
        arrow(48, 32, 66, 44)
    elif kind == "overview":
        slab(26, 26, 30, 10, grey); blob(40, 24, 6, "#4fb3e8")
        p.setPen(pen); p.setBrush(QtC.Qt.NoBrush); p.drawArc(QtC.QRectF(12, 10, 62, 34), 200 * 16, 300 * 16)
        arrow(16, 33, 14, 31)
    elif kind == "view":
        p.setPen(pen); p.setBrush(QtC.Qt.NoBrush)
        p.drawRoundedRect(QtC.QRectF(cx - 18, cy - 10, 26, 20), 3, 3)
        p.drawPolygon(QtG.QPolygonF([QtC.QPointF(cx + 8, cy - 4), QtC.QPointF(cx + 20, cy - 10),
                                     QtC.QPointF(cx + 20, cy + 10), QtC.QPointF(cx + 8, cy + 4)]))
    elif kind == "closeup":
        blob(cx - 4, cy - 2, 9, "#4fb3e8")
        p.setPen(QtG.QPen(c, 3)); p.setBrush(QtC.Qt.NoBrush); p.drawEllipse(QtC.QPointF(cx - 4, cy - 2), 15, 15)
        p.drawLine(QtC.QPointF(cx + 7, cy + 9), QtC.QPointF(cx + 17, cy + 19))
    elif kind == "model":  # 2026-12-16: a dashed box giving way to the model, an arrow flying in
        dash = QtG.QPen(light, 1.5, QtC.Qt.DashLine); p.setPen(dash); p.setBrush(QtC.Qt.NoBrush)
        p.drawRect(QtC.QRectF(cx - 2, cy - 14, 26, 26)); blob(cx + 11, cy - 1, 8, "#4fb3e8")
        arrow(cx - 30, cy + 14, cx - 8, cy + 2)
    elif kind == "pick":
        blob(cx - 8, cy - 4, 11, "#4fb3e8")
        pts = [(0, 0), (0, 16), (4, 12), (7, 19), (10, 18), (7, 11), (12, 11)]
        poly = QtG.QPolygonF([QtC.QPointF(cx + 2 + x, cy - 4 + y) for x, y in pts])
        p.setPen(QtG.QPen(QtG.QColor("#111"), 1)); p.setBrush(light); p.drawPolygon(poly)
        p.setPen(QtG.QPen(c, 2)); p.setBrush(QtC.Qt.NoBrush); p.drawEllipse(QtC.QPointF(cx - 8, cy - 4), 15, 15)
    elif kind == "path":
        pp = QtG.QPainterPath(QtC.QPointF(10, 40)); pp.cubicTo(28, 6, 52, 50, 76, 14)
        dash = QtG.QPen(c, 2, QtC.Qt.DashLine); p.setPen(dash); p.setBrush(QtC.Qt.NoBrush); p.drawPath(pp)
        blob(76, 14, 4, TYPE_COLOURS["path"]); blob(10, 40, 3, "#d9dce1")
    elif kind == "hold":
        p.setPen(QtC.Qt.NoPen); p.setBrush(c)
        p.drawRoundedRect(QtC.QRectF(cx - 11, cy - 13, 8, 26), 2, 2); p.drawRoundedRect(QtC.QRectF(cx + 3, cy - 13, 8, 26), 2, 2)
    elif kind == "clip":  # a strip of film
        p.setPen(QtC.Qt.NoPen); p.setBrush(c); p.drawRoundedRect(QtC.QRectF(10, 9, w - 20, h - 18), 3, 3)
        p.setBrush(light)
        for x in range(14, int(w) - 14, 9):
            p.drawRect(QtC.QRectF(x, 11, 4, 3)); p.drawRect(QtC.QRectF(x, h - 14, 4, 3))
        p.setBrush(QtG.QColor(STAGE)); p.drawPolygon(QtG.QPolygonF([QtC.QPointF(cx - 6, cy - 7), QtC.QPointF(cx + 8, cy), QtC.QPointF(cx - 6, cy + 7)]))
    elif kind == "card":
        p.setPen(QtC.Qt.NoPen); p.setBrush(c); p.drawRoundedRect(QtC.QRectF(14, 9, w - 28, h - 18), 3, 3)
        p.setBrush(light); p.drawRoundedRect(QtC.QRectF(24, 19, w - 48, 6), 2, 2); p.drawRoundedRect(QtC.QRectF(30, 30, w - 60, 4), 2, 2)
    p.end()
    if not enabled:
        faded = QtG.QPixmap(pm.size()); faded.setDevicePixelRatio(dpr); faded.fill(QtC.Qt.transparent)
        q = QtG.QPainter(faded); q.setOpacity(0.35); q.drawPixmap(0, 0, pm); q.end()
        return faded
    return pm


class GalleryTile(QtW.QAbstractButton):
    """A picture, a name and one line, as one button. Checkable when it stands for a mode (a click in the preview)."""

    def __init__(self, kind, name, line, parent=None, pic=(PIC_W, PIC_H)):
        super().__init__(parent); self.kind, self.name, self.line, self.why = kind, name, line, ""
        self.pic_w, self.pic_h = pic  # a look's tile shows a picture of the user's data (setIcon); a kind's, a drawing
        self.setCursor(QtC.Qt.PointingHandCursor); self.setAttribute(QtC.Qt.WA_Hover)
        self.setSizePolicy(QtW.QSizePolicy.Expanding, QtW.QSizePolicy.Fixed); self.setAccessibleName(name)
        self._pics = {}

    def set_why(self, why):
        """Greyed out with the reason on its line ("Needs a segmentation"), or usable again (why="")."""
        self.why = why; self.setEnabled(not why); self.update()

    def sizeHint(self):  # noqa: N802 (Qt name)
        fm = self.fontMetrics()
        return QtC.QSize(self.pic_w + 40, 6 + self.pic_h + 4 + fm.height() + 2 * QtG.QFontMetrics(self._small()).height() + 8)

    def minimumSizeHint(self):  # noqa: N802 (Qt name)
        return QtC.QSize(min(self.pic_w, PIC_W) + 12, self.sizeHint().height())

    def _picture(self, en):
        """The tile's picture: the icon given (a look drawn from the data), the stage colour while it is drawn, or the
        drawing of a kind of part."""
        if not self.icon().isNull():
            pm = self.icon().pixmap(QtC.QSize(self.pic_w, self.pic_h), QtG.QIcon.Normal if en else QtG.QIcon.Disabled)
            return pm
        if self.kind is None:
            pm = QtG.QPixmap(self.pic_w, self.pic_h); pm.fill(QtC.Qt.transparent); p = QtG.QPainter(pm)
            p.setRenderHint(QtG.QPainter.Antialiasing); path = QtG.QPainterPath()
            path.addRoundedRect(QtC.QRectF(0, 0, self.pic_w, self.pic_h), 6, 6); p.fillPath(path, QtG.QColor(STAGE)); p.end()
            return pm
        if en not in self._pics:
            self._pics[en] = kind_picture(self.kind, enabled=en)
        return self._pics[en]

    def corner(self):
        """corner-lg (16) at rest; corner-sm (8) while pressed (design: the pressed corner)."""
        return 8 if self.isDown() else 16

    def _small(self):
        f = QtG.QFont(self.font()); f.setPointSizeF(max(7.0, f.pointSizeF() * 0.88)); return f

    def paintEvent(self, e):  # noqa: N802 (Qt name)
        from . import gui_tokens as tk
        from .gui_theme import is_dark
        t = tk.theme(is_dark()); C = QtG.QColor  # (3.7 phase 5: the design's colours, read at paint time)
        p = QtG.QPainter(self); p.setRenderHint(QtG.QPainter.Antialiasing)
        r = QtC.QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isChecked(); hover = self.underMouse() and self.isEnabled(); down = self.isDown()
        bg = C(t["secondary-container"] if on else t["surface-container-high"] if hover else t["surface-container-low"])
        p.setPen(QtG.QPen(C(t["primary"]), 2) if on or self.hasFocus() else QtG.QPen(C(t["outline-variant"]), 1))
        rad = self.corner()
        p.setBrush(bg); p.drawRoundedRect(r, rad, rad)
        en = self.isEnabled(); pic = self._picture(en) if self.pic_h else None
        if pic is None:
            pass  # (a tile without a picture: its name and line only)
        elif self.kind is not None and self.icon().isNull():
            p.drawPixmap(int((self.width() - pic.width() / pic.devicePixelRatio()) / 2), 6, pic)
        else:  # rounded corners on the picture, narrower when the tile is
            pw = min(self.pic_w, self.width() - 12); ph = pw * self.pic_h / self.pic_w; x = (self.width() - pw) / 2
            box = QtC.QRectF(x, 6 + (self.pic_h - ph) / 2, pw, ph)
            clip = QtG.QPainterPath(); clip.addRoundedRect(box, 6, 6)
            p.save(); p.setClipPath(clip); p.drawPixmap(box, pic, QtC.QRectF(pic.rect())); p.restore()
        y = 6 + self.pic_h + (4 if self.pic_h else 0)
        f = QtG.QFont(self.font()); f.setBold(True); p.setFont(f)
        p.setPen(C(t["on-secondary-container"] if on else t["on-surface"] if en else t["disabled-content"]))
        fm = QtG.QFontMetrics(f)
        p.drawText(QtC.QRectF(4, y, self.width() - 8, fm.height()), QtC.Qt.AlignHCenter | QtC.Qt.AlignTop,
                   fm.elidedText(self.name, QtC.Qt.ElideRight, self.width() - 8))
        y += fm.height()
        p.setFont(self._small()); p.setPen(C(t["on-surface-variant"] if en else t["disabled-content"]))
        p.drawText(QtC.QRectF(4, y, self.width() - 8, self.height() - y - 2), QtC.Qt.AlignHCenter | QtC.Qt.AlignTop | QtC.Qt.TextWordWrap,
                   self.why or self.line)
        p.end()


# (kind, name, line). "closeup", "path", "card" and "reveal" (10.2) open a short menu; "pick" waits for a click in the preview.
PART_TILES = (("slide_up", "Slide up", "Through the slices"),
              ("reveal", "Reveal", "Slide back, a wall sweeping, a box opening"),
              ("overview", "Overview", "The whole volume, turning"),
              ("closeup", "Close-up", "Of one structure"),
              ("model", "Zoom into a model", "The model fades in as you come close"),
              ("pick", "Close-up of what I click", "Click a structure in the preview"),
              ("peel", "Peel away\u2026", "A structure fades, showing what is inside"),
              ("section", "Painted cross-section", "Cut across, seen face on, painted"),
              ("view", "View from here", "A still view, as the camera is now"),
              ("slice_close", "One slice, zoomed in", "Draw the area on the slice"),
              ("path", "Camera path", "Along a structure, or through points"),
              ("hold", "Hold", "A pause"),
              ("card", "Card", "Title, thank you, or your own text"),
              ("clip", "Video clip\u2026", "A movie file: a clip from another movie"))


class PartGallery(QtW.QWidget):
    """The Movie step's Add a part: one button with a drop-down menu of the kinds of part (the user's wish; it was a
    gallery of tiles), each with its small picture. `entries[kind]` is each entry; close-up, camera path and card open
    a menu of their own; "Close-up of what I click" is the click mode (checkable)."""

    TIPS = {"slide_up": "The slice moves up through the tomogram",
            "reveal": "Show the segmentation: the slice slides back, a wall sweeps along X or Y, walls close in, or a box opens",
            "overview": "The whole volume, turning (spin, rock, or still)",
            "closeup": "The camera moves in to one structure: choose which",
            "model": "The camera flies in to a model you added (Models list): its box gives way to the model itself, "
                     "while zooming or after it, with a scale bar for its size",
            "pick": "Then click a structure, or one object of it, in the preview. Esc cancels.",
            "peel": "A part of its own in which a structure you choose (for example the outer membrane) fades away slowly, "
                    "leaving what is inside it",
            "section": "The volume cut across and seen from above, nearly flat, in the Painted look: each cut structure "
                       "shows as a painted face with an ink outline, and what lies just behind the cut fades away, like a "
                       "textbook cross-section. The cut can sweep through the volume",
            "view": "A still view with its own camera position; drag in the preview to change it. Two in a row make "
                    "the camera fly from one to the other.",
            "slice_close": "One slice on its own, zoomed in: draw a frame around the area on the slice (shown from the "
                           "top) and the camera flies in until it fills the picture. Esc cancels.",
            "path": "The camera glides along a structure, such as a membrane, or flies through points you set",
            "hold": "Nothing moves for a moment",
            "card": "A card with text: a title at the start, a thank you at the end, or one of your own",
            "clip": "A movie file as a part: a clip exported from another TomoReveal movie (right-click a part ▸ Export "
                    "as a clip…), or any video"}

    def __init__(self, win):
        super().__init__(); self.win = win; self.entries = {}; self.subs = {}
        lay = QtW.QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.button = QtW.QToolButton(); self.button.setText("+  Add a part")
        self.button.setPopupMode(QtW.QToolButton.InstantPopup); self.button.setToolButtonStyle(QtC.Qt.ToolButtonTextOnly)
        self.button.setSizePolicy(QtW.QSizePolicy.Expanding, QtW.QSizePolicy.Fixed)
        self.button.setToolTip("Add a part to the movie. It goes after the part under the playhead.")
        from .gui_theme import variant
        variant(self.button, "tonal")
        self.menu = QtW.QMenu(self.button); self.menu.setToolTipsVisible(True); self.button.setMenu(self.menu)
        lay.addWidget(self.button)
        for kind, name, line in PART_TILES:
            tip = self.TIPS[kind] + ". It goes after the part under the playhead."
            if kind in ("closeup", "path", "card", "reveal", "model"):
                sub = self.menu.addMenu(QtG.QIcon(kind_picture(kind, 40, 24)), name); sub.setToolTipsVisible(True)
                sub.aboutToShow.connect(lambda kind=kind, sub=sub: self._fill(kind, sub))
                a = sub.menuAction(); self.subs[kind] = sub
            else:
                a = self.menu.addAction(QtG.QIcon(kind_picture(kind, 40, 24)), name)
                if kind == "pick":
                    a.setCheckable(True)
                else:
                    a.triggered.connect(lambda _=False, kind=kind: self._add(kind))
            a.setToolTip(tip); a.setStatusTip(line); a.name, a.line, a.why = name, line, ""
            self.entries[kind] = a
        self.menu.aboutToShow.connect(self.sync)

    def sync(self):
        """Grey out the kinds that can't be used now, with the reason in the entry."""
        info = self.win.info or {}
        has_t, has_s = bool(info.get("has_tomogram")), bool(info.get("has_segmentation"))
        no_t, no_s = "needs a tomogram", "needs a segmentation"
        need = {"slide_up": no_t if not has_t else "", "reveal": no_s if not has_s else "", "slice_close": no_t if not has_t else "",
                "closeup": no_s if not has_s else "", "pick": no_s if not has_s else "", "path": "",
                "peel": no_s if not has_s else "", "section": no_s if not has_s else "",
                "model": "" if _models_of(self.win.spec or {}) else "add a model first",
                "overview": "", "view": "", "hold": "", "card": "", "clip": ""}
        for kind, a in self.entries.items():
            why = need[kind] if self.win.spec is not None else "load data first"
            a.why = why; a.setEnabled(not why); a.setText(a.name + (f"  ({why})" if why else ""))
        self.button.setEnabled(self.win.spec is not None)

    def _fill(self, kind, m):
        ed = self.win.editor; m.clear()
        if self.win.spec is None:
            return
        if kind == "closeup":
            ed._fill_closeups(m, None)
        elif kind == "path":
            ed.fill_path_menu(m, None)
        elif kind == "reveal":  # PLAN-3.7 10.2
            ed.fill_reveal_menu(m, None)
        elif kind == "model":  # 2026-12-16
            ed.fill_model_menu(m, None)
        else:
            from .gui_movie import CARD_ENTRIES
            for text, k in CARD_ENTRIES:
                m.addAction(text, lambda k=k: ed.add(k))

    def _add(self, kind):
        if self.win.spec is not None and kind == "peel":  # 2026-12-15: a part of its own, no longer under Close-up
            self.win.editor.peel_away()
        elif self.win.spec is not None and kind == "section":  # PLAN-looks 8.4
            self.win.editor.add_section()
        elif self.win.spec is not None and kind == "clip":  # PLAN-3.7 15
            from . import gui_clips
            gui_clips.add(self.win)
        elif self.win.spec is not None:
            self.win.editor.add(kind)


# ---------------------------------------------------------------------------------------------------------------
# what the movie is for (3.7 phase 3.6): the Make movie step's tiles ("choose" behaviour, more than one at once)
# ---------------------------------------------------------------------------------------------------------------
# (kind, name, line, quality index or None, format)
PURPOSES = (("talk", "A talk", "MP4, HD", 1, "mp4"),
            ("paper", "A paper", "MP4, 4K", 2, "mp4"),
            ("slide", "Over a slide", "See-through MOV", None, "mov-transparent"),
            ("editing", "Video editing", "ProRes MOV", None, "mov-prores"),
            ("quick", "A quick look", "Draft, fast", 0, "mp4"))
PURPOSE_TIPS = {"talk": "An MP4 in HD (1920 x 1080): plays everywhere, in PowerPoint, Keynote and on the web",
                "paper": "An MP4 in 4K (3840 x 2160) for a journal's supplementary movie; slower to make",
                "slide": "A .mov with a see-through background, to lay over a coloured slide (Keynote, PowerPoint on a Mac)",
                "editing": "A large, high-quality .mov (ProRes) for video editing programs",
                "quick": "A small, fast draft (960 x 540) to check the movie before making it properly"}


def purpose_picture(kind, w=PIC_W, h=PIC_H):
    """A small drawing of what the movie is for."""
    dpr = 2
    pm = QtG.QPixmap(w * dpr, h * dpr); pm.setDevicePixelRatio(dpr); pm.fill(QtC.Qt.transparent)
    p = QtG.QPainter(pm); p.setRenderHint(QtG.QPainter.Antialiasing)
    p.scale(w / DRAW_W, h / DRAW_H); w, h = DRAW_W, DRAW_H
    path = QtG.QPainterPath(); path.addRoundedRect(QtC.QRectF(0, 0, w, h), 6, 6); p.fillPath(path, QtG.QColor(STAGE))
    light = QtG.QColor("#d9dce1"); accent = QtG.QColor(TYPE_COLOURS["overview"]); blue = QtG.QColor(TYPE_COLOURS["slide"])
    pen = QtG.QPen(light, 2); pen.setCapStyle(QtC.Qt.RoundCap); pen.setJoinStyle(QtC.Qt.RoundJoin)
    if kind == "talk":  # a screen with a play button
        p.setPen(pen); p.setBrush(QtC.Qt.NoBrush); p.drawRoundedRect(QtC.QRectF(16, 9, 54, 32), 3, 3)
        p.drawLine(QtC.QPointF(43, 41), QtC.QPointF(43, 47)); p.drawLine(QtC.QPointF(33, 47), QtC.QPointF(53, 47))
        p.setPen(QtC.Qt.NoPen); p.setBrush(accent)
        p.drawPolygon(QtG.QPolygonF([QtC.QPointF(38, 17), QtC.QPointF(51, 25), QtC.QPointF(38, 33)]))
    elif kind == "paper":  # a page with text and a figure
        p.setPen(QtC.Qt.NoPen); p.setBrush(light); p.drawRect(QtC.QRectF(28, 6, 30, 42))
        p.setBrush(blue); p.drawRect(QtC.QRectF(32, 11, 22, 13))
        p.setPen(QtG.QPen(QtG.QColor("#8a8f98"), 1.5))
        for y in (29, 33, 37, 41):
            p.drawLine(QtC.QPointF(32, y), QtC.QPointF(54 if y != 41 else 45, y))
    elif kind == "slide":  # a slide, see-through where the movie has no structures
        p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor("#3a6ea5")); p.drawRoundedRect(QtC.QRectF(12, 8, 62, 38), 3, 3)
        for i in range(5):
            for j in range(3):
                if (i + j) % 2 == 0:
                    p.setBrush(QtG.QColor(255, 255, 255, 50)); p.drawRect(QtC.QRectF(32 + i * 6, 16 + j * 7, 6, 7))
        p.setBrush(accent); p.drawEllipse(QtC.QPointF(47, 27), 9, 9)
    elif kind == "editing":  # a film strip
        p.setPen(QtC.Qt.NoPen); p.setBrush(light); p.drawRect(QtC.QRectF(10, 13, 66, 28))
        p.setBrush(QtG.QColor(STAGE))
        for x in range(13, 74, 8):
            p.drawRect(QtC.QRectF(x, 15, 4, 3)); p.drawRect(QtC.QRectF(x, 36, 4, 3))
        for i, c in enumerate((blue, accent, QtG.QColor(TYPE_COLOURS["focus"]))):
            p.setBrush(c); p.drawRect(QtC.QRectF(14 + i * 21, 20, 18, 14))
    else:  # a quick look: a stopwatch
        p.setPen(pen); p.setBrush(QtC.Qt.NoBrush); p.drawEllipse(QtC.QPointF(43, 29), 15, 15)
        p.drawLine(QtC.QPointF(43, 10), QtC.QPointF(43, 14)); p.drawLine(QtC.QPointF(39, 9), QtC.QPointF(47, 9))
        p.setPen(QtG.QPen(accent, 2.5, QtC.Qt.SolidLine, QtC.Qt.RoundCap)); p.drawLine(QtC.QPointF(43, 29), QtC.QPointF(51, 22))
    p.end()
    return pm


class PurposeGallery(QtW.QWidget):
    """What the movie is for: A talk, A paper, A quick look (one size at a time: HD, 4K or Draft), Over a slide and
    Video editing (files of their own); more than one can be chosen. The tiles show the output settings, and set them."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.tiles = {}; self._cols = 0
        self.grid = QtW.QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(6)
        for kind, name, line, _q, _f in PURPOSES:
            t = GalleryTile("purpose", name, line, pic=(PIC_W, 0)); t.setCheckable(True)  # (2026-12-16: no pictures, the user's wish)
            t.setToolTip(PURPOSE_TIPS[kind] + (". A talk, a paper and a quick look differ in size: one of them at a time."
                                               if _q is not None else ". It can go with any of the others."))
            t.clicked.connect(lambda _=False, kind=kind: self.toggle(kind)); self.tiles[kind] = t
        self._place(2)

    def _place(self, cols):
        if cols == self._cols:
            return
        self._cols = cols
        for t in self.tiles.values():
            self.grid.removeWidget(t)
        for i, t in enumerate(self.tiles.values()):
            self.grid.addWidget(t, i // cols, i % cols)
        for c in range(3):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e):  # noqa: N802 (Qt name)
        self._place(3 if e.size().width() >= 440 else 2); super().resizeEvent(e)

    def chosen(self):
        """The purposes the output settings match now."""
        w = self.win
        if w.spec is None:
            return set()
        formats = w.spec["output"].get("formats") or ["mp4"]; q = w.quality_cb.currentIndex()
        return {k for k, _n, _l, qi, f in PURPOSES if f in formats and (qi is None or qi == q)}

    def toggle(self, kind):
        w = self.win
        if w.spec is None:
            return self.sync()
        _k, name, _l, qi, f = next(x for x in PURPOSES if x[0] == kind)
        formats = list(w.spec["output"].get("formats") or ["mp4"]); on = kind in self.chosen()
        if on:
            rest = [x for x in formats if x != f]
            if not rest:
                w.say("A movie needs at least one kind of file: choose another one first.", "err"); return self.sync()
            formats = rest
        else:
            if f not in formats:
                formats.append(f)
            if qi is not None:
                w.quality_cb.setCurrentIndex(qi)
        w.export.set_output(formats=[x for x in ("mp4", "mov", "mov-transparent", "mov-prores") if x in formats])
        self.sync()

    def sync(self):
        on = self.chosen()
        for k, t in self.tiles.items():
            if t.isChecked() != (k in on):
                t.setChecked(k in on)
