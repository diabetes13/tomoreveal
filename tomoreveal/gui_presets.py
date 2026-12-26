"""The looks on the left of the Look step (3.5; 3.7 phase 3.4: one gallery): every look as a small picture of the
user's own data, then **My looks** (saved ones) with **Save this look**, then the background as one row of swatches.
The settings of the look are in the inspector, right of the picture.

Built-in looks come from `look.LOOKS`; saved ones are kept in QSettings ("presets/looks", JSON {name: preset}), so they
are offered in every project. A saved preset holds the whole Look (style, lighting, shadows, vignette and blur, but not
the anti-aliasing) and the background colour."""
import copy
import json

from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from . import look as lk
from .gui_gallery import GalleryTile
from .gui_theme import DIM

THUMB = (224, 140)  # drawn at this size (16:10), shown smaller
PIC = (140, 88)
KEY = "presets/looks"

# short names and one line for the tiles (the whole note is the tooltip)
TILE_NAMES = {}
TILE_LINES = {"classic": "Lit colours on black", "soft": "White, soft shadows", "dark": "Soft shadows on black",
              "ceramic": "Matte, like porcelain", "glass": "Pale see-through membranes",
              "cel": "Light in flat steps, dark outlines", "cartoon": "Bright and flat, bold outlines",
              "clay": "Grey clay, your pick in colour", "pastel_poster": "Pastels, soft outlines, paper",
              "shiny": "Glossy, like plastic or jelly", "painted": "Watercolour, ink lines, paper",
              "warmcool": "Warm towards the light, cool away", "wax": "Translucent, light glows through"}
BACKGROUNDS = (("Black", "black"), ("White", "white"), ("Light grey", "lightgrey"), ("Dark grey", "darkgrey"),
               ("Gradient (light grey to white)", "gradient"), ("The tomogram slice", "tomogram"), ("Sky blue", "sky"),
               ("Cream paper", "paper"), ("Warm paper", "paper_warm"), ("Warm grey", "clay"))


def saved_presets():
    try:
        out = json.loads(QtC.QSettings().value(KEY, "{}") or "{}")
    except (TypeError, ValueError):
        return {}
    if not isinstance(out, dict):
        return {}
    from .look import without_xray
    for p in out.values():  # PLAN-looks 1: looks saved with X-ray open in Soft on black (the background goes with it)
        if isinstance(p, dict) and isinstance(p.get("look"), dict):
            sp = {"look": p["look"], "style": {"bg": p.get("bg", "#000000")}}
            if without_xray(sp):
                p["bg"] = sp["style"]["bg"]
    return out


def _store(presets):
    QtC.QSettings().setValue(KEY, json.dumps(presets))


def preset_of(spec):
    """What a saved preset keeps of a project's settings (PLAN-3.7 12: and the structures' styles, by name)."""
    own = copy.deepcopy(spec.get("look") or {}); own.pop("aa", None)
    out = {"look": own, "bg": spec.get("style", {}).get("bg", "#000000")}
    names = {k: (c or {}).get("name") for k, c in (spec.get("classes") or {}).items()}
    styles = {}
    for k, c in (spec.get("classes") or {}).items():
        st = (c or {}).get("style")
        if isinstance(st, dict) and st and names.get(k):
            st = copy.deepcopy(st); cb = st.get("colour_by")
            if isinstance(cb, dict) and cb.get("to") is not None:
                cb["to"] = names.get(cb["to"])  # (the other structure by its name: keys hold file paths)
            styles[names[k]] = st
    if styles:
        out["styles"] = styles
    return out


def apply_preset(spec, p):
    """Put a saved preset into a project's settings (its anti-aliasing choice is kept)."""
    aa = (spec.get("look") or {}).get("aa")
    spec["look"] = copy.deepcopy(p.get("look") or {})
    if aa is not None:
        spec["look"]["aa"] = aa
    spec.setdefault("style", {})["bg"] = p.get("bg", "#000000")
    by_name = {(c or {}).get("name"): k for k, c in (spec.get("classes") or {}).items()}
    for name, st in (p.get("styles") or {}).items():  # PLAN-3.7 12: structures with the same names take their styles
        k = by_name.get(name)
        if k is None or not isinstance(st, dict):
            continue
        st = copy.deepcopy(st); cb = st.get("colour_by")
        if isinstance(cb, dict) and cb.get("to") is not None:
            cb["to"] = by_name.get(cb["to"])
        spec["classes"][k]["style"] = st
    return spec


def _same(a, b):
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def swatch(kind, size=22, colour=None):
    """A small square of a background (colour: the paper's own colour)."""
    pm = QtG.QPixmap(size, size); pm.fill(QtC.Qt.transparent); p = QtG.QPainter(pm); p.setRenderHint(QtG.QPainter.Antialiasing)
    r = QtC.QRectF(0.5, 0.5, size - 1, size - 1)
    if kind == "gradient":
        g = QtG.QLinearGradient(0, 0, 0, size); g.setColorAt(0, QtG.QColor(lk.GRADIENT_TOP)); g.setColorAt(1, QtG.QColor("#ffffff"))
        brush = QtG.QBrush(g)
    elif kind == "tomogram":  # grey speckles, like a slice
        img = QtG.QImage(size, size, QtG.QImage.Format_RGB32)
        for y in range(size):
            for x in range(size):
                v = 120 + ((x * 73 + y * 151 + (x * y) % 17 * 29) % 70)
                img.setPixel(x, y, QtG.qRgb(v, v, v))
        brush = QtG.QBrush(img)
    else:
        brush = QtG.QBrush(QtG.QColor(colour or lk.BG_COLOURS[kind]))
    p.setBrush(brush); p.setPen(QtG.QPen(QtG.QColor("#8a8f98"), 1)); p.drawRoundedRect(r, 4, 4); p.end()
    return pm


class BackgroundRow(QtW.QWidget):
    """Behind the structures, with any look: one row of swatches and the name of the one chosen."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.btns = {}
        h = QtW.QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
        self.group = QtW.QButtonGroup(self); self.group.setExclusive(True)
        for name, kind in BACKGROUNDS:
            b = QtW.QToolButton(); b.setCheckable(True); b.setAutoRaise(True); b.setIcon(QtG.QIcon(swatch(kind)))
            b.setIconSize(QtC.QSize(22, 22)); b.setFixedSize(30, 30); b.setCursor(QtC.Qt.PointingHandCursor)
            b.setToolTip(f"Background: {name.lower()}" + (". White suits figures." if kind == "white" else
                                                          ". The slice shows behind the structures." if kind == "tomogram" else ""))
            b.setAccessibleName(name); b.clicked.connect(lambda _=False, kind=kind: self.choose(kind))
            self.group.addButton(b); h.addWidget(b); self.btns[kind] = b
        self.name = QtW.QLabel(""); self.name.setStyleSheet(DIM); h.addSpacing(6); h.addWidget(self.name, 1)

    def current(self):
        return next((k for k, b in self.btns.items() if b.isChecked()), None)

    def show_kind(self, kind):
        b = self.btns.get(kind)
        if b is not None:
            b.setChecked(True)
        self.name.setText(dict((k, n) for n, k in BACKGROUNDS).get(kind, "").split(" (")[0])

    def choose(self, kind):
        w = self.win
        if w.spec is None:
            return
        lk.set_look(w.spec, background=kind); self.show_kind(kind); w.look35.sync(); w.presets.sync(); w.schedule()


def looks_frame(frames, i):
    """The frame the pictures of the looks are drawn from: the one shown, or, on a title card, a clip or in a fade, the
    nearest that shows the scene (25 Dec 2026: after a ready-made tour every look was a picture of the title card)."""
    ok = lambda f: f.get("card") is None and not f.get("blend") and f.get("pose") is not None  # noqa: E731
    full = lambda f: ok(f) and (f.get("reveal") or f.get("cut") == "all")  # noqa: E731
    if ok(frames[i]):
        return i
    for want in (full, ok):
        near = [j for j, f in enumerate(frames) if want(f)]
        if near:
            return min(near, key=lambda j: abs(j - i))
    return i


class PresetsPanel(QtC.QObject):
    """The gallery of looks (attribute names kept from the Presets tab: `cards`, `save_btn`, `redo`)."""

    def __init__(self, win, layout):
        super().__init__(win); self.win = win; self.cards = {}; self._todo = []; self._key = None; self._cols = 2
        head = QtW.QLabel("<b>Choose a look</b>"); layout.addWidget(head)
        self.now_lbl = QtW.QLabel(""); self.now_lbl.setStyleSheet(DIM); self.now_lbl.setWordWrap(True); layout.addWidget(self.now_lbl)
        self.box = QtW.QWidget(); self.grid = QtW.QGridLayout(self.box); self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6); layout.addWidget(self.box)
        self.heads = {}  # PLAN-looks 11: a short heading over each group of looks
        for g, _keys in lk.LOOK_GROUPS:
            hl = QtW.QLabel(g); hl.setStyleSheet(DIM); self.heads[g] = hl
        for name, key in lk.LOOKS:
            t = self._card(TILE_NAMES.get(key, name), TILE_LINES.get(key, ""), f"{name}: {lk.LOOK_NOTES.get(key, '')}",
                           lambda _=False, key=key: self.use_builtin(key))
            self.cards[("look", key)] = t
        row = QtW.QHBoxLayout(); row.addWidget(QtW.QLabel("<b>My looks</b>")); row.addStretch(1)
        self.save_btn = QtW.QPushButton("Save this look...")
        self.save_btn.setToolTip("Keep the current look (style, lighting, shadows, vignette, blur and background) under a name, "
                                 "to use it again in any project")
        self.save_btn.clicked.connect(self._ask_save); row.addWidget(self.save_btn); layout.addSpacing(8); layout.addLayout(row)
        self.mine_box = QtW.QWidget(); self.mine = QtW.QGridLayout(self.mine_box); self.mine.setContentsMargins(0, 0, 0, 0)
        self.mine.setSpacing(6); layout.addWidget(self.mine_box)
        self.none_lbl = QtW.QLabel("None yet. Change a look until you like it, then save it here: it is offered in every project.")
        self.none_lbl.setStyleSheet(DIM); self.none_lbl.setWordWrap(True); layout.addWidget(self.none_lbl)
        layout.addSpacing(8); layout.addWidget(QtW.QLabel("<b>Background</b>"))
        win.bg_row = self.bg_row = BackgroundRow(win); layout.addWidget(self.bg_row)
        self.redo = QtW.QPushButton("Make the pictures again"); self.redo.setFlat(True)
        self.redo.setToolTip("Draw the pictures of the looks again from the frame in the preview")
        self.redo.clicked.connect(lambda: self.refresh(force=True)); layout.addSpacing(8); layout.addWidget(self.redo, 0, QtC.Qt.AlignLeft)
        self.timer = QtC.QTimer(self); self.timer.setInterval(0); self.timer.timeout.connect(self._draw_next)
        self.box.installEventFilter(self)
        self.rebuild_mine()

    # ---------- tiles ----------
    def _card(self, name, line, tip, fn):
        t = GalleryTile(None, name, line, pic=PIC); t.setCheckable(True); t.setToolTip(tip)
        t.clicked.connect(fn)
        return t

    def _place(self, grid, tiles):
        for t in tiles:
            grid.removeWidget(t)
        for i, t in enumerate(tiles):
            grid.addWidget(t, i // self._cols, i % self._cols)
        for c in range(3):
            grid.setColumnStretch(c, 1 if c < self._cols else 0)

    def _place_looks(self):
        """The built-in looks in their groups, each under its heading (lk.LOOK_GROUPS); a look in no group goes last."""
        g = self.grid
        for w in list(self.heads.values()) + [t for k, t in self.cards.items() if k[0] == "look"]:
            g.removeWidget(w)
        row = 0; placed = set()
        groups = list(lk.LOOK_GROUPS) + [("", tuple(k for _, k in lk.LOOKS if not any(k in ks for _, ks in lk.LOOK_GROUPS)))]
        for name, keys in groups:
            tiles = [self.cards[("look", k)] for k in keys if ("look", k) in self.cards and k not in placed]
            if not tiles:
                continue
            if name:
                g.addWidget(self.heads[name], row, 0, 1, self._cols); row += 1
            for i, t in enumerate(tiles):
                g.addWidget(t, row + i // self._cols, i % self._cols)
            row += (len(tiles) + self._cols - 1) // self._cols; placed |= set(keys)
        for c in range(3):
            g.setColumnStretch(c, 1 if c < self._cols else 0)

    def _place_all(self):
        self._place_looks()
        self._place(self.mine, [t for k, t in self.cards.items() if k[0] == "mine"])

    def eventFilter(self, obj, e):  # noqa: N802 (Qt name): two columns, three when the panel is 440 px or wider
        if obj is self.box and e.type() == QtC.QEvent.Resize:
            cols = 3 if e.size().width() >= 440 else 2
            if cols != self._cols:
                self._cols = cols; self._place_all()
        return False

    def rebuild_mine(self):
        while self.mine.count():
            it = self.mine.takeAt(0); w = it.widget()  # store it first: after setParent(None), it.widget() is None
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()
        for k in [k for k in self.cards if k[0] == "mine"]:
            self.cards.pop(k)
        presets = saved_presets()
        for name in sorted(presets, key=str.lower):
            t = self._card(name, "Your look", f"Your look '{name}'. Right-click to delete it.", lambda _=False, n=name: self.use_saved(n))
            t.setContextMenuPolicy(QtC.Qt.CustomContextMenu)
            t.customContextMenuRequested.connect(lambda pos, n=name, t=t: self._menu(n, t.mapToGlobal(pos)))
            self.cards[("mine", name)] = t
        self._place_all()
        self.none_lbl.setVisible(not presets); self.mine_box.setVisible(bool(presets))
        self._key = None; self.sync()

    def _menu(self, name, at):
        from .gui_widgets import run_menu
        run_menu(self.menu_for(name), at)

    def menu_for(self, name):
        """The right-click menu of a saved look."""
        m = QtW.QMenu(self.win); a = m.addAction(f"Delete '{name}'...")
        a.triggered.connect(lambda: self.ask_delete(name) and self.delete(name))
        return m

    def ask_delete(self, name):
        """Deleting a saved look asks first: it is gone from every project."""
        from . import gui_widgets as gw
        return gw.question(self.win, "Delete the look", f"Delete your look '{name}'? It is gone from every project.", "Delete") == QtW.QMessageBox.Yes

    def sync(self):
        """Mark the look in use (none when it was changed), and the background."""
        w = self.win
        if w.spec is None:
            return
        L = lk.style35(w.spec); cur = None
        if L["preset"] in lk.LOOK_PRESETS:
            cur = ("look", L["preset"])
        else:
            mine = preset_of(w.spec)
            cur = next((("mine", n) for n, p in saved_presets().items() if _same(p, mine)), None)
        for k, t in self.cards.items():
            if t.isChecked() != (k == cur):
                t.setChecked(k == cur)
        old = next((t for t, d in lk.OLD_LOOKS if d == L["preset"]), None)  # (2026-12-23: opened from an older project)
        self.now_lbl.setText(f"This movie uses the look {old}, which is no longer in the list. It is drawn as before; save it "
                             "under My looks to use it again." if old else
                             "" if cur is not None else "You changed the look. Save it under My looks to use it again.")
        self.now_lbl.setVisible(cur is None or old is not None)
        kind = L["background"]
        if kind not in lk.BG_COLOURS:
            bg = w.spec.get("style", {}).get("bg", "#000000").lower()
            kind = next((k for k, c in lk.BG_COLOURS.items() if c == bg and k not in ("gradient", "tomogram")), "black")
        self.bg_row.show_kind(kind)
        paper = L.get("paper_colour") or None  # PLAN-looks 6: the paper swatch shows the paper's own colour
        if getattr(self.bg_row, "_paper", None) != paper:
            self.bg_row._paper = paper
            for k in lk.PAPERS:
                if k in self.bg_row.btns:
                    self.bg_row.btns[k].setIcon(QtG.QIcon(swatch(k, colour=paper)))

    # ---------- actions ----------
    def use_builtin(self, key):
        w = self.win
        if w.spec is None:
            return
        w.look35.choose(key); self.sync(); w.say(f"Look: {dict((d, t) for t, d in lk.LOOKS)[key]}.")

    def use_saved(self, name):
        w = self.win; p = saved_presets().get(name)
        if w.spec is None or p is None:
            return
        apply_preset(w.spec, p); w.build_controls(); w.schedule(); self.sync(); w.say(f"Look: your look '{name}'.")

    def save(self, name):
        name = (name or "").strip()
        if not name or self.win.spec is None:
            return False
        presets = saved_presets(); presets[name] = preset_of(self.win.spec); _store(presets)
        self.rebuild_mine(); self.refresh()
        return True

    def delete(self, name):
        presets = saved_presets()
        if presets.pop(name, None) is not None:
            _store(presets); self.rebuild_mine()

    def _ask_save(self):
        from . import gui_widgets as gw
        name, ok = QtW.QInputDialog.getText(self.win, "Save this look", "Name of the look:")
        if ok and name.strip():
            if name.strip() in saved_presets() and gw.question(
                    self.win, "Save this look", f"Replace your look '{name.strip()}'?", "Replace") != QtW.QMessageBox.Yes:
                return
            self.save(name)

    # ---------- pictures ----------
    def refresh(self, force=False):
        """Draw the pictures from the preview's frame (one per timer tick, so the window stays responsive)."""
        w = self.win
        if w.spec is None or w.st.ren is None or not w.st.can_show:
            return
        key = (json.dumps(w.spec.get("classes"), sort_keys=True, default=str), w.frame, tuple(sorted(saved_presets())))
        if key == self._key and not force:
            return
        self._key = key; self._todo = list(self.cards); self.resume()

    def resume(self):
        """Go on with the pictures that are left, unless files are read, a movie is made or the preview plays (the
        window calls this when each of those ends)."""
        w = self.win
        if self._todo and not w.busy and w.gen is None and not w.playing:
            self.timer.start()

    def _draw_next(self):
        w = self.win
        if w.busy or w.gen is not None or w.playing:
            self.timer.stop(); return  # the rest waits for resume()
        held = w.mouse_down()  # a drag: this picture waits (not on a 0 ms timer, which would keep a core busy)
        self.timer.setInterval(50 if held else 0)
        if held:
            return
        if not self._todo or w.spec is None or w.st.ren is None:
            self.timer.stop(); return
        # (PLAN-looks 11: tiles you can see first, the rest after)
        seen = next((k for k in self._todo if self.cards.get(k) is not None and not self.cards[k].visibleRegion().isEmpty()), None)
        which = seen if seen is not None else self._todo[0]
        self._todo.remove(which); b = self.cards.get(which)
        if b is None:
            return
        sp = w.spec_for(); sp["style"].update(legend=False, slice_label=False, title="")
        if which[0] == "look":
            lk.apply_look(sp, which[1])
        else:
            p = saved_presets().get(which[1])
            if p is None:
                return
            apply_preset(sp, p)
        lk.set_look(sp, glow=0.0)  # (light through thin parts, Wax: not seen at this size, and 4 s of work on a large session)
        try:
            plan, i = w.st.plan_frame(sp, w.here_req()); i = looks_frame(plan.frames, i)
            img = w.st.ren.draw(plan.frames[i], sp, THUMB, aa="fxaa", annotate=False)  # no smoothing setting here: Fast
        except Exception:  # a picture is a nicety: never stop the window for it
            return
        import numpy as np
        a = np.ascontiguousarray(img[..., :3]); h, wd = a.shape[:2]
        q = QtG.QImage(a.tobytes(), wd, h, 3 * wd, QtG.QImage.Format_RGB888).copy()
        b.setIcon(QtG.QIcon(QtG.QPixmap.fromImage(q))); b.update()
        if not self._todo:
            self.timer.stop()
