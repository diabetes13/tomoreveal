"""Search (2026-12-13, Edit ▸ Find…, Ctrl+F, and the box in the app bar): type a few words and the matching things come
up: parts, structures, cuts, arrows and text, models, the menus' commands, and the settings of every step (by their
label, their group and their tooltip). Choosing one goes there: the step opens, the thing is selected, or the setting
is shown (its group unfolded, scrolled to, highlighted for a moment) and gets the focus.

Results are made when asked (`results(win, text)`), never kept, so they always match the window as it is."""
import re

from PySide6 import QtCore as QtC
from PySide6 import QtGui as QtG
from PySide6 import QtWidgets as QtW
from shiboken6 import isValid

MAX = 40
INTERACTIVE = (QtW.QAbstractButton, QtW.QComboBox, QtW.QAbstractSpinBox, QtW.QAbstractSlider, QtW.QLineEdit)
FLASH_MS = 1500


class Hit:
    """One result: what it is (kind), its title, a line of detail, and go() that takes the user there."""

    def __init__(self, kind, title, detail, go, words="", off=False):
        self.kind, self.title, self.detail, self.go, self.off = kind, title, detail, go, off  # off: greyed out now
        self.words = f"{title} {detail} {words}".lower()

    def score(self, terms):
        t = self.title.lower()
        if not all(_hits(x, self.words) for x in terms):
            return None
        exact = all(x in self.words for x in terms); near = all(_hits(x, t) for x in terms)
        return (0 if t.startswith(terms[0]) else 1 if all(x in t for x in terms) else 2 if near else 3 if exact else 4, len(t))


# everyday words -> the words the window uses (any of them counts)
WORDS = {"duration": ("length", "seconds", "how long"), "length": ("duration", "seconds"), "longer": ("length", "duration"),
         "shorter": ("length", "duration"), "faster": ("speed", "duration", "length"), "slower": ("speed", "duration", "length"),
         "speed": ("duration", "length"), "rename": ("name",), "reorder": ("move up", "move down", "order"), "sort": ("order",),
         "color": ("colour",), "recolor": ("colour",), "recolour": ("colour",), "transparent": ("opacity", "see-through"),
         "transparency": ("opacity", "see-through"), "fade": ("opacity", "see-through", "transition"), "others": ("other structures",),
         "zoom": ("close-up",), "fly": ("camera path", "fly-through"), "path": ("camera path",), "rotate": ("turn", "spin"),
         "spin": ("turn", "camera movement"), "export": ("save", "make movie"), "render": ("make movie",), "photo": ("picture",),
         "screenshot": ("picture", "photo"), "image": ("picture",), "background": ("behind",), "pdb": ("model",), "protein": ("model",),
         "text": ("label", "title", "caption"), "legend": ("names",), "crop": ("clip box", "cut"), "slice": ("tomogram",),
         "resolution": ("size", "4k", "hd"), "quality": ("make movie", "size"), "hide": ("show", "eye", "hidden")}


def _hits(term, words):
    return term in words or any(w in words for w in WORDS.get(term, ()))


def _clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&\w+;|[▸✂●■]", " ", str(text or ""))).strip(" .:…")


# ---- what can be found
def _things(win):
    from .parts import part_name
    out = []; sp = win.spec
    if sp is None:
        return out
    for i, p in enumerate(sp.get("shots") or []):
        name = part_name(p, sp, win.st.ds)
        out.append(Hit("Part", f"Part {i + 1}: {name}", p.get("caption") or p.get("type", ""),
                       lambda pid=p["id"]: (win.show_step(win.STEP_MOVIE), win.select_part(pid)), p.get("type", "")))
    for c in win.listed_structures() if hasattr(win, "listed_structures") else []:
        nm = (sp.get("classes", {}).get(c["key"]) or {}).get("name", c.get("name", ""))
        out.append(Hit("Structure", nm, "its settings: colour, opacity, smoothing, outline",
                       lambda k=c["key"]: (win.show_step(win.STEP_STRUCTURES), win.select_structure(k))))
    from . import cuts as cm
    from .gui_cuts import select_cut
    out.append(Hit("Cut", "Whole movie (clip box)", "keep only a part of the tomogram in every part",
                   lambda: win.cuts_panel.open_clip(), "clip crop keep only a part"))
    for c in cm.cuts_of(sp):
        out.append(Hit("Cut", c.get("name") or "Cut", f"a {c['shape']} cut",
                       lambda cid=c["id"]: (win.show_step(win.STEP_MOVIE), select_cut(win, cid))))
    out.append(Hit("How to", "Change the order of the parts", "Drag a block on the timeline, or right-click a part ▸ Move up",
                   lambda: (win.show_step(win.STEP_MOVIE), win.say("Drag a block on the timeline to another place, or right-click "
                            "a part ▸ Move up or Move down.", "ok", stay=True)), "reorder move up move down sort"))
    first = next(iter(getattr(win, "_grid_rows", None) or {}), None)
    if first is not None:
        def rename():
            from .gui_structures import row_renamed
            win.show_step(win.STEP_STRUCTURES); row_renamed(win, win.selected_structure or first)
        out.append(Hit("How to", "Rename a structure", "Double-click it in the Structures step", lambda: (rename(), win.say(
            "Double-click any structure in the list to type its name.", "ok")), "rename name structure"))
    from .gui_gallery import PART_TILES, PartGallery, add_kind, why_not, SUBMENUS
    for kind, name, line in PART_TILES:  # the kinds of part to add
        why = why_not(win, kind)
        out.append(Hit("Add a part", _clean(name), line + (f" ({why})" if why else ""),
                       (lambda: (win.show_step(win.STEP_MOVIE), win.gallery.button.showMenu())) if kind in SUBMENUS else
                       (lambda kind=kind, why=why: win.say(f"Not now: {why}.", "err") if why else (win.show_step(win.STEP_MOVIE), add_kind(win, kind))), "add part " + PartGallery.TIPS[kind], off=bool(why)))
    from .ready_made import KINDS
    for kind, name, tip in KINDS:
        out.append(Hit("A whole movie", name, tip, lambda kind=kind: win.editor.ready_made(kind), "ready-made movie tour template"))
    for a in sp.get("annotations") or []:
        text = _clean(a.get("text") or (a.get("label") or {}).get("text") or "")
        out.append(Hit("Label", text or a.get("kind", "arrow").capitalize(), f"{a.get('kind', 'arrow')} in the picture",
                       lambda aid=a["id"]: (win.show_step(win.STEP_LABELS), win.select_label(("ann", aid)))))
    for m in sp.get("models") or []:
        out.append(Hit("Model", m.get("name") or "Model", "a model placed in the tomogram",
                       lambda k=f"model:{m['id']}#1": (win.show_step(win.STEP_MOVIE), win.select_structure(k))))
    return out


def _commands(win):
    out = []

    def walk(menu, path):
        for a in menu.actions():
            if a.isSeparator() or not a.text():
                continue
            name = _clean(a.text().replace("&", ""))
            if a.menu() is not None:
                walk(a.menu(), path + [name]); continue
            if not a.isVisible():
                if any(a is x for x in win.levels.actions):  # 25 Dec 2026: "blender" found nothing while Advanced was off
                    out.append(Hit("Command", name, " ▸ ".join([*path, "Advanced"]), lambda a=a: (win.levels.set_on(True), a.trigger()),
                                   _clean(a.toolTip())))
                continue
            out.append(Hit("Command", name, " ▸ ".join(path), lambda a=a: a.trigger(), _clean(a.toolTip())))
    for a in win.menuBar().actions():
        if a.menu() is not None:
            walk(a.menu(), [_clean(a.text().replace("&", ""))])
    return out


def _places(win):
    """(container, step index, how to open it) of every place settings live: the steps' left sides and the
    inspector pages that do not depend on a selection."""
    out = [(page, i, (lambda i=i: win.show_step(i))) for i, page in enumerate(win.pages)]
    ins = win.inspector.pages
    out += [(ins["data"]["page"], win.STEP_DATA, lambda: (win.show_step(win.STEP_DATA), win.data.select(None))),
            (ins["look"]["page"], win.STEP_LOOK, lambda: win.show_step(win.STEP_LOOK)),
            (ins["make"]["page"], win.STEP_MAKE, lambda: win.show_step(win.STEP_MAKE)),
            (ins["clip"]["page"], win.STEP_MOVIE, lambda: win.cuts_panel.open_clip())]
    if win.parts_panel.open_id is not None:  # the selected part's own settings
        pid = win.parts_panel.open_id
        out.append((ins["part"]["page"], win.STEP_MOVIE, lambda pid=pid: (win.show_step(win.STEP_MOVIE), win.select_part(pid))))
    return out


def _label_of(w):
    from .help_texts import _row_label
    lab = _row_label(w)
    t = getattr(w, "text", None)
    own = _clean(t()) if callable(t) and not isinstance(w, QtW.QLineEdit) else ""
    return _clean(lab or ""), own


def _group_of(w, stop):
    from .gui_fold import Section
    names = []; p = w.parentWidget()
    while p is not None and p is not stop:
        t = p.title_text() if isinstance(p, Section) else p.title() if isinstance(p, QtW.QGroupBox) else ""
        if _clean(t):
            names.append(_clean(t))
        p = p.parentWidget()
    return " ▸ ".join(reversed(names))


def _settings(win):
    steps = {i: win.steps.tabText(i) for i in range(win.steps.count())}
    out, seen = [], set()
    for page, i, opener in _places(win):
        for w in page.findChildren(QtW.QWidget):
            if not isinstance(w, INTERACTIVE) or isinstance(w.parentWidget(), QtW.QAbstractSpinBox) or (
                    w.isHidden() and win.levels.entry_of(w) is None):  # (the advanced options are found too)
                continue
            lab, own = _label_of(w)
            title = " – ".join(x for x in (lab, own) if x) or _clean(w.toolTip()).split(". ")[0][:60]
            if not title or len(title) < 2:
                continue
            group = _group_of(w, page); where = " ▸ ".join(x for x in (steps.get(i, ""), group) if x)
            key = (title.lower(), where)
            if key in seen:
                continue
            seen.add(key)
            off = not w.isEnabled()  # (greyed out now: listed after the ones that can be changed, and said so)
            out.append(Hit("Setting", title, where + (" (greyed out now)" if off else ""),
                           lambda w=w, opener=opener, page=page: show_widget(win, w, opener, page), _clean(w.toolTip()), off=off))
    return out


def results(win, text):
    """The hits for `text` (every word must appear), best first: things, then commands, then settings; settings that are
    greyed out now after all the rest."""
    terms = [t for t in re.split(r"\s+", text.lower().strip()) if t]
    if not terms:
        return []
    ranked = []
    for order, hits in enumerate((_things(win), _commands(win), _settings(win))):
        for h in hits:
            sc = h.score(terms)
            if sc is not None:
                ranked.append(((h.off, sc[0], order) + sc[1:], h))
    ranked.sort(key=lambda x: x[0])
    return [h for _, h in ranked[:MAX]]


# ---- going there
def show_widget(win, w, opener, page=None):
    """Open the place of a setting, unfold its groups, scroll to it, give it the focus and highlight it for a moment."""
    from .gui_fold import Fold, Section
    was = (type(w), _label_of(w)); opener()
    if page is not None and not (isValid(w) and page.isAncestorOf(w)):  # (25 Dec 2026: opening a part makes its rows again)
        w = next((x for x in page.findChildren(was[0]) if _label_of(x) == was[1]), None)
        if w is None:
            return
    win.levels.reveal(w)
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, Section) and not p.is_open():
            p.set_open(True)
        elif isinstance(p, Fold) and not p.is_open():
            p.button.setChecked(True)
        p = p.parentWidget()
    QtW.QApplication.processEvents()
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QtW.QScrollArea):
            p.ensureWidgetVisible(w, 40, 40)
        p = p.parentWidget()
    w.setFocus(QtC.Qt.OtherFocusReason); flash(w)


def flash(w):
    """A highlight round the widget for FLASH_MS (its own look comes back)."""
    old = w.styleSheet()
    w.setStyleSheet(old + "; border: 2px solid #f0a020; border-radius: 4px;")
    w.setProperty("tomoreveal_flash", True)

    def back():
        try:
            w.setStyleSheet(old); w.setProperty("tomoreveal_flash", False)
        except RuntimeError:  # (the widget is gone)
            pass
    QtC.QTimer.singleShot(FLASH_MS, back)


# ---- the box
class SearchBox(QtW.QLineEdit):
    """The search field of the app bar; its results drop down below it."""

    def __init__(self, win):
        super().__init__(); self.win = win; self.hits = []
        self.setPlaceholderText("Search (Ctrl+F)"); self.setClearButtonEnabled(True); self.setMinimumWidth(220)
        self.setToolTip("Find a part, a structure, a cut, a label, a command or a setting: type a few words, then choose")
        self.list = QtW.QListWidget(win); self.list.setWindowFlags(QtC.Qt.ToolTip); self.list.hide()
        self.list.setToolTip("Click a result (or press Enter) to go there")
        self.list.itemActivated.connect(self.choose); self.list.itemClicked.connect(self.choose)
        self.timer = QtC.QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(150)
        self.timer.timeout.connect(self.refresh); self.textEdited.connect(lambda _t: self.timer.start())

    def refresh(self):
        self.list.clear(); self.hits = results(self.win, self.text()) if self.win.spec is not None or self.text() else []
        if not self.text().strip():
            self.list.hide(); return
        if not self.hits:
            it = QtW.QListWidgetItem("Nothing found. Try another word."); it.setFlags(QtC.Qt.NoItemFlags); self.list.addItem(it)
        for h in self.hits:
            it = QtW.QListWidgetItem(f"{h.title}\n    {h.kind}" + (f" · {h.detail}" if h.detail else ""))
            it.setToolTip(h.detail or h.title); self.list.addItem(it)
        g = self.mapToGlobal(QtC.QPoint(0, self.height()))
        w = max(self.width(), 420); h = min(400, 8 + sum(self.list.sizeHintForRow(i) for i in range(self.list.count())))
        self.list.setGeometry(g.x() + self.width() - w, g.y(), w, max(40, h)); self.list.show(); self.list.raise_()
        if self.hits:
            self.list.setCurrentRow(0)

    def choose(self, item=None):
        row = self.list.row(item) if item is not None else self.list.currentRow()
        if not 0 <= row < len(self.hits):
            return
        h = self.hits[row]; self.list.hide(); self.clear()
        h.go()
        if h.kind not in ("How to", "Add a part", "A whole movie"):  # (those say something themselves)
            self.win.say(f"{h.kind}: {h.title}", "ok")

    def keyPressEvent(self, e):
        k = e.key()
        if k in (QtC.Qt.Key_Down, QtC.Qt.Key_Up) and self.list.isVisible():
            r = self.list.currentRow() + (1 if k == QtC.Qt.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, r))); return
        if k in (QtC.Qt.Key_Return, QtC.Qt.Key_Enter):
            self.timer.stop(); self.refresh(); self.choose(); return
        if k == QtC.Qt.Key_Escape:
            self.list.hide(); self.clear(); self.win.prev.setFocus(); return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        QtC.QTimer.singleShot(200, self, lambda: (None if self.list.underMouse() else self.list.hide()))
        super().focusOutEvent(e)

    def open(self):
        self.setFocus(QtC.Qt.ShortcutFocusReason); self.selectAll()


def install(win):
    """The search field in the app bar and Edit ▸ Find… (Ctrl+F)."""
    win.search = SearchBox(win)
    lay = win.app_bar.layout(); lay.insertWidget(1, win.search)
    a = QtG.QAction("Find...", win); a.setShortcut(QtG.QKeySequence("Ctrl+F"))
    a.setToolTip("Search for a part, a structure, a cut, a label, a command or a setting"); a.setStatusTip(a.toolTip())
    a.triggered.connect(win.search.open)
    edit = next((m.menu() for m in win.menuBar().actions() if m.menu() is not None and m.text().replace("&", "") == "Edit"), None)
    (edit.addAction(a) if edit is not None else win.addAction(a)); win.find_act = a
    return win.search
