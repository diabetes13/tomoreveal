"""Overlay items in the window: the "On the picture" settings, the quick toolbar above the preview, dragging and
resizing items in the preview, and the voxel size in the Data step."""
import numpy as np
from PySide6 import QtCore as QtC, QtGui as QtG, QtWidgets as QtW

from .gui_widgets import swatch_css

from .gui_numbers import NumberEdit
from . import edits, overlays as ov
from .gui_theme import DIM
from .gui_widgets import run_menu

SNAP = 0.015      # fraction of the frame within which an item snaps to an edge, a corner or a centre line
MARGIN = 0.02     # the edges an item snaps to sit this far inside the frame
HANDLE = 12       # resize handle size in screen pixels
SHORT = {"legend": "Legend", "slice_label": "Slice no.", "scale_bar": "Scale bar", "title": "Title", "caption": "Captions",
         "axes": "Axes", "colour_key": "Colour key"}
PART_ITEMS = (("legend", "legend"), ("slice_label", "slice number"), ("scale_bar", "scale bar"))


def _coloured_note(win):
    """The colour key's note: how many structures are coloured by a measurement (PLAN-3.7 12)."""
    from .surface_styles import colour_of
    from .look import style_of
    n = sum(1 for c in win.listed_structures() if colour_of(style_of(win.spec, c["key"])) is not None)
    return "nothing coloured yet" if n == 0 else ("1 structure" if n == 1 else f"{n} structures")


def label_part(win):
    """The part whose own label places are edited (5.2: Changes apply to: this part), or None (the whole movie)."""
    if getattr(win, "label_scope", "movie") != "part" or win.spec is None:
        return None
    pid = win.selected_part
    return pid if any(p.get("id") == pid for p in win.spec.get("shots", [])) else None


def _slider(lo, hi, value, on_change, fmt):
    w = QtW.QWidget(); h = QtW.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
    s = QtW.QSlider(QtC.Qt.Horizontal); s.setRange(lo, hi); s.setValue(int(value)); lab = NumberEdit(s, fmt, 52)  # type a value (3.6)
    s.valueChanged.connect(lambda v: (lab.show_value(v), on_change(v)))
    h.addWidget(s, 1); h.addWidget(lab); w.slider, w.label, w.fmt = s, lab, fmt
    w.setToolTip = lambda t, s=s, f=w.setToolTip: (f(t), s.setToolTip(t))  # the tooltip goes to the slider too
    return w


def _set_slider(w, v):
    w.slider.blockSignals(True); w.slider.setValue(int(round(v))); w.slider.blockSignals(False); w.label.show_value(v)


def _quiet(widget, fn):
    widget.blockSignals(True)
    try:
        fn()
    finally:
        widget.blockSignals(False)


LONG = {"legend": "Legend", "slice_label": "Slice number", "scale_bar": "Scale bar", "title": "Title", "caption": "Captions",
        "axes": "Orientation marker", "colour_key": "Colour key"}
ROW_TIPS = {"legend": "The names and colours of the structures", "slice_label": "The number of the slice shown",
            "scale_bar": "A bar of a known length in nm", "title": "A line of text, bottom left",
            "caption": "Each part's caption (set in the Movie step)", "axes": "Arrows that show X, Y and Z",
            "colour_key": "A colour bar for each structure coloured by a measurement (Structures step, Style)"}


class OverlayControls(QtC.QObject):
    """The Labels step's six things on the picture (3.7 phase 3.4: one row each on the left, with a switch; a click
    on a row shows its settings in the inspector: size, position and its own options)."""

    def __init__(self, win, layout, insp=None):
        super().__init__(win); self.win = win
        from .gui_data import FileRow
        self.group = QtW.QWidget(); layout.addWidget(self.group); v = QtW.QVBoxLayout(self.group); v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2); v.addWidget(QtW.QLabel("<b>On the picture</b>"))
        self.group.setToolTip("Drag an item in the preview to move it; drag its corner handle to change its size (hold Shift for "
                              "steps of 0.1). Right-click an item for more.")
        self.cb, self.size, self.rows, self.pages, self.notes = {}, {}, {}, {}, {}
        self.pages_box = QtW.QStackedWidget(); self.pages_box.setSizePolicy(QtW.QSizePolicy.Preferred, QtW.QSizePolicy.Maximum)
        self.cur = "legend"; self._filling = False; self._scope_box()  # 5.2: Changes apply to: the whole movie / this part
        if insp is not None:
            insp.addWidget(self.scope_box); insp.addWidget(self.pages_box)
        self.place = {}; self.font_box = {}
        for n in ov.NAMES:
            row = FileRow(n); row.setToolTip(f"{ROW_TIPS[n]}. Click to see its settings on the right of the picture.")
            h = QtW.QHBoxLayout(row); h.setContentsMargins(4, 3, 4, 3)
            from .gui_motion import Switch
            cb = Switch(); cb.setToolTip(f"Show or hide the {LONG[n].lower()}"); cb.setAccessibleName(LONG[n])  # 3.7: a switch
            cb.toggled.connect(lambda val, n=n: self.set_show(n, val))
            name = QtW.QLabel(LONG[n]); note = QtW.QLabel(""); note.setStyleSheet(DIM)
            h.addWidget(cb); h.addWidget(name); h.addStretch(1); h.addWidget(note)
            row.clicked.connect(lambda n=n: win.select_label(None if win.selected_label == ("item", n) else ("item", n)))
            v.addWidget(row); self.cb[n], self.rows[n], self.notes[n] = cb, row, note
            # its page in the inspector: size and position first, then its own options
            page = QtW.QWidget(); f = QtW.QFormLayout(page); f.setContentsMargins(0, 0, 0, 0)
            sz = _slider(50, 300, 100, lambda val, n=n: self.set(n, size=val / 100), lambda val: f"{val / 100:.1f}x")
            sz.setToolTip(f"Size of the {LONG[n].lower()} (also: drag its corner in the preview)")
            rb = QtW.QPushButton("Reset position"); rb.setToolTip("Put it back where it was at first")
            rb.clicked.connect(lambda _=False, n=n: self.reset(n))
            pl = QtW.QComboBox(); pl.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); pl.setMinimumContentsLength(10)
            pl.addItem("its own place", None)
            for a in ov.ANCHORS:
                pl.addItem(ov.PLACE_NAMES[a], a)
            pl.setToolTip(f"Put the {LONG[n].lower()} in one of nine places (or drag it on the picture)")
            pl.activated.connect(lambda j, n=n, pl=pl: self.put(n, pl.itemData(j)))
            f.addRow("Place", pl); f.addRow("Size", sz)
            if n != "axes":  # PLAN-3.7 13.2: a font of its own
                from .gui_richtext import FontBox
                fb = FontBox(None, tip=f"The font of the {LONG[n].lower()}")
                fb.chosen.connect(lambda fam, n=n: self.set(n, font=fam)); f.addRow("Font", fb); self.font_box[n] = fb
            f.addRow("", rb); self.size[n] = sz; self.place[n] = pl
            self.pages_box.addWidget(page); self.pages[n] = f
        # legend options
        f = self.pages["legend"]
        self.leg_title = QtW.QLineEdit(); self.leg_title.setPlaceholderText("optional")
        self.leg_title.setToolTip("A title over the names of the structures (optional)")
        self.leg_title.textChanged.connect(lambda t: self.set("legend", title=t))
        self.leg_cols = QtW.QComboBox(); self.leg_cols.addItem("one column", 1); self.leg_cols.addItem("two columns", 2)
        self.leg_cols.setToolTip("List the structures in one or two columns")
        self.leg_cols.activated.connect(lambda j: self.set("legend", columns=self.leg_cols.itemData(j)))
        self.leg_box = QtW.QCheckBox("Box behind it"); self.leg_box.setToolTip("A see-through box behind the legend")
        self.leg_box.toggled.connect(lambda val: self.set("legend", box=val))
        self.leg_op = _slider(0, 100, 47, lambda val: self.set("legend", box_opacity=val / 100), lambda val: f"{val} %")
        self.leg_op.setToolTip("How dark (or light) the legend box is")
        self.leg_empty = QtW.QComboBox(); self.leg_empty.addItem("close the gap", "close"); self.leg_empty.addItem("keep the place", "keep")
        self.leg_empty.setToolTip("When a structure is hidden in a part, the rows below it move up (close the gap) or stay where they are")
        self.leg_empty.activated.connect(lambda j: self.set("legend", empty_rows=self.leg_empty.itemData(j)))
        f.addRow("Title", self.leg_title); f.addRow("Columns", self.leg_cols); f.addRow("Empty rows", self.leg_empty)
        f.addRow("", self.leg_box); f.addRow("Box", self.leg_op)
        self._legend_order_rows(f)  # 5.2: the legend's order, and structures left out of it
        # slice number
        self.depth_cb = QtW.QCheckBox("Also show the depth in nm")
        self.depth_cb.setToolTip("Under the slice number, how deep the slice is in nm (needs the voxel size)")
        self.depth_cb.toggled.connect(lambda val: self.set("slice_label", show_depth=val)); self.pages["slice_label"].addRow("", self.depth_cb)
        self.edges = {}
        for n, what in (("slice_label", "the slice number"), ("title", "the title")):  # 25 Dec 2026
            box = QtW.QCheckBox("Thin edge"); box.setToolTip(f"A thin edge round {what}, dark round light words and light round dark ones, so it can be read over the slice")
            box.toggled.connect(lambda val, n=n: self.set(n, edge=val)); self.pages[n].addRow("", box); self.edges[n] = box
        # scale bar
        f = self.pages["scale_bar"]
        self.bar_auto = QtW.QCheckBox("Automatic length"); self.bar_auto.toggled.connect(self._bar_length)
        self.bar_auto.setToolTip("A round length that suits the picture (for example 100 nm)")
        self.bar_len = QtW.QDoubleSpinBox(); self.bar_len.setRange(0.1, 100000); self.bar_len.setDecimals(1); self.bar_len.setSuffix(" nm")
        self.bar_len.setValue(100); self.bar_len.valueChanged.connect(lambda _v: self._bar_length())
        self.bar_len.setToolTip("The length of the bar, when it is not automatic")
        self.bar_mode = QtW.QComboBox(); self.bar_mode.addItem("flat on the picture", "screen"); self.bar_mode.addItem("lying on the slice", "slice")
        self.bar_mode.setToolTip("Flat on the picture: exact at the centre of view. Lying on the slice: exact in every view.")
        self.bar_mode.activated.connect(lambda j: self.set("scale_bar", mode=self.bar_mode.itemData(j)))
        self.bar_label = QtW.QCheckBox("Show the length"); self.bar_label.toggled.connect(lambda val: self.set("scale_bar", label=val))
        self.bar_label.setToolTip("The length in nm under the bar")
        self.bar_edge = QtW.QCheckBox("Thin edge"); self.bar_edge.toggled.connect(lambda val: self.set("scale_bar", edge=val))
        self.bar_edge.setToolTip("A thin edge round the bar and its length, light round dark and dark round light, so they can be read "
                                 "over the structures")
        f.addRow("", self.bar_auto); f.addRow("Length", self.bar_len); f.addRow("Lies", self.bar_mode); f.addRow("", self.bar_label)
        f.addRow("", self.bar_edge)
        self.bar_note = QtW.QLabel(""); self.bar_note.setStyleSheet(DIM); self.bar_note.setWordWrap(True); f.addRow(self.bar_note)
        # title: its text (win.title_le) is added by the window
        # captions (3.5): box, colour, bold, fade
        f = self.pages["caption"]

        def cap_combo(items, key, tip):
            cb = QtW.QComboBox(); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(6)
            for t, d in items:
                cb.addItem(t, d)
            cb.setToolTip(tip); cb.activated.connect(lambda j: self.set("caption", **{key: cb.itemData(j)}))
            return cb
        self.cap_box = cap_combo(ov.CAPTION_BOXES, "box", "Behind the caption: a see-through box, a light box, an outline, or no box")
        self.cap_col = cap_combo(ov.CAPTION_COLOURS, "color", "Colour of the caption text (automatic: white or black, whichever reads best)")
        self.cap_bold = QtW.QCheckBox("Bold"); self.cap_bold.setToolTip("Bold caption text")
        self.cap_bold.toggled.connect(lambda val: self.set("caption", bold=bool(val)))
        self.cap_fade = QtW.QCheckBox("Fade in and out"); self.cap_fade.setToolTip("Each caption fades in at the start of its part and out at its end")
        self.cap_fade.toggled.connect(lambda val: self.set("caption", fade=0.4 if val else 0.0))
        self.cap_fill = QtW.QToolButton(); self.cap_fill.setFixedSize(26, 22)
        self.cap_fill.setToolTip("Colour of the caption's box, from a colour wheel (the text turns black or white, whichever reads)")
        self.cap_fill.clicked.connect(self.pick_caption_fill)
        box = QtW.QWidget(); h = QtW.QHBoxLayout(box); h.setContentsMargins(0, 0, 0, 0); h.addWidget(self.cap_box); h.addWidget(self.cap_fill)
        h.addStretch(1)
        f.addRow("Box", box); f.addRow("Text colour", self.cap_col); f.addRow("", self.cap_bold); f.addRow("", self.cap_fade)
        note = QtW.QLabel("The text of each caption is set with its part (Movie step)."); note.setStyleSheet(DIM); note.setWordWrap(True)
        f.addRow(note)
        # orientation marker (3.6)
        f = self.pages["axes"]
        self.ax_movie = QtW.QCheckBox("Also in the movie")
        self.ax_movie.setToolTip("The orientation arrows show in the preview only, unless this is ticked")
        self.ax_movie.toggled.connect(lambda val: self.set("axes", in_movie=bool(val))); f.addRow("", self.ax_movie)
        self.ax_labels = {}
        for a in "xyz":
            le = QtW.QLineEdit(); le.setPlaceholderText(a.upper())
            le.setToolTip(f"Label of the {a.upper()} arrow, for example 'beam' or 'tilt axis' (empty: {a.upper()})")
            le.textChanged.connect(lambda t, a=a: self.set_axis_label(a, t)); f.addRow(f"{a.upper()} label", le); self.ax_labels[a] = le

    # ---- 5.2: where changes go, the 9 places, the legend's order ----
    def _scope_box(self):
        self.scope_box = QtW.QWidget(); v = QtW.QVBoxLayout(self.scope_box); v.setContentsMargins(0, 0, 0, 6); v.setSpacing(2)
        f = QtW.QFormLayout(); f.setContentsMargins(0, 0, 0, 0); v.addLayout(f)
        self.scope = QtW.QComboBox(); self.scope.addItem("the whole movie", "movie"); self.scope.addItem("this part", "part")
        self.scope.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); self.scope.setMinimumContentsLength(12)
        self.scope.setToolTip("Where moving or resizing a label goes: the whole movie, or only the part selected on the "
                              "timeline (its place, size and the legend's columns; the rest stays the movie's)")
        self.scope.activated.connect(lambda j: self.set_scope(self.scope.itemData(j)))
        f.addRow("Changes apply to", self.scope)
        self.own_row = QtW.QWidget(); h = QtW.QHBoxLayout(self.own_row); h.setContentsMargins(0, 0, 0, 0)
        self.own_lbl = QtW.QLabel(""); self.own_lbl.setWordWrap(True); self.own_lbl.setStyleSheet(DIM); h.addWidget(self.own_lbl, 1)
        self.own_btn = QtW.QPushButton("Use the movie's place")
        self.own_btn.setToolTip("This part shows the label where the rest of the movie has it")
        self.own_btn.clicked.connect(self.use_movie_place); h.addWidget(self.own_btn); v.addWidget(self.own_row)
        self.own_row.setVisible(False)

    def set_scope(self, scope):
        self.win.label_scope = scope; self.sync()

    def put(self, n, anchor):
        if self._ok() and anchor:
            ov.put_at(self.win.spec, n, anchor, label_part(self.win)); self.sync(); self.win.editor.record(); self.win.schedule(0)

    def use_movie_place(self):
        pid = label_part(self.win) or self.win.selected_part
        if self._ok() and pid:
            ov.clear_place(self.win.spec, self.cur, pid); self.sync(); self.win.editor.record(); self.win.schedule(0)

    def _legend_order_rows(self, f):
        self.leg_order = QtW.QComboBox(); self.leg_order.addItem("as the Structures step", "structures")
        self.leg_order.addItem("my own order", "own")
        self.leg_order.setToolTip("The order of the names in the legend: as in the Structures step, or an order of its own")
        self.leg_order.activated.connect(lambda j: self.set_legend_order(self.leg_order.itemData(j)))
        f.addRow("Order", self.leg_order)
        self.leg_list = QtW.QListWidget(); self.leg_list.setMaximumHeight(130)
        self.leg_list.setToolTip("Untick a structure to leave it out of the legend; it is still shown in the picture")
        self.leg_list.itemChanged.connect(self._legend_ticked)
        bx = QtW.QWidget(); bv = QtW.QVBoxLayout(bx); bv.setContentsMargins(0, 0, 0, 0)
        self.leg_up = QtW.QToolButton(); self.leg_up.setArrowType(QtC.Qt.UpArrow); self.leg_up.setToolTip("Move the selected name up in the legend")
        self.leg_down = QtW.QToolButton(); self.leg_down.setArrowType(QtC.Qt.DownArrow); self.leg_down.setToolTip("Move the selected name down in the legend")
        self.leg_up.clicked.connect(lambda: self.move_legend_row(-1)); self.leg_down.clicked.connect(lambda: self.move_legend_row(1))
        bv.addWidget(self.leg_up); bv.addWidget(self.leg_down); bv.addStretch(1)
        row = QtW.QWidget(); h = QtW.QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.addWidget(self.leg_list, 1); h.addWidget(bx)
        f.addRow(row)

    def _legend_keys(self):
        """Structure keys in the legend's order now (also those left out)."""
        w = self.win; ds = w.st.ds; lg = ov.overlay_settings(w.spec)["legend"]
        listed = [c["key"] for c in w.listed_structures(mesh_only=True)]
        own = lg.get("own_order")
        if isinstance(own, list):
            rank = {k: i for i, k in enumerate(own)}; listed.sort(key=lambda k: rank.get(k, len(rank)))
        return listed if ds is not None else []

    def set_legend_order(self, how):
        if not self._ok():
            return
        ov.set_item(self.win.spec, "legend", own_order=self._legend_keys() if how == "own" else None)
        self.sync(); self.win.editor.record(); self.win.schedule(0)

    def move_legend_row(self, step):
        i = self.leg_list.currentRow(); keys = self._legend_keys(); j = i + step
        if not self._ok() or not (0 <= i < len(keys)) or not (0 <= j < len(keys)):
            return
        keys[i], keys[j] = keys[j], keys[i]
        ov.set_item(self.win.spec, "legend", own_order=keys); self.sync(); self.leg_list.setCurrentRow(j)
        self.win.editor.record(); self.win.schedule(0)

    def _legend_ticked(self, it):
        if not self._ok() or self._filling:
            return
        out = [self.leg_list.item(i).data(QtC.Qt.UserRole) for i in range(self.leg_list.count())
               if self.leg_list.item(i).checkState() != QtC.Qt.Checked]
        ov.set_item(self.win.spec, "legend", left_out=out or None); self.win.editor.record(); self.win.schedule(0)

    def _sync_legend_order(self, lg):
        own = isinstance(lg.get("own_order"), list); self.leg_order.setCurrentIndex(1 if own else 0)
        self.leg_up.setEnabled(own); self.leg_down.setEnabled(own)
        keys = self._legend_keys(); out = set(lg.get("left_out") or []); cur = self.leg_list.currentRow()
        self._filling = True
        try:
            self.leg_list.clear()
            for k in keys:
                name = (self.win.spec["classes"].get(k) or {}).get("name", k)
                it = QtW.QListWidgetItem(name); it.setData(QtC.Qt.UserRole, k)
                it.setFlags(it.flags() | QtC.Qt.ItemIsUserCheckable); it.setCheckState(QtC.Qt.Unchecked if k in out else QtC.Qt.Checked)
                self.leg_list.addItem(it)
            self.leg_list.setCurrentRow(min(cur, self.leg_list.count() - 1))
        finally:
            self._filling = False

    def _sync_scope(self, items):
        w = self.win; pid = w.selected_part; part = next((p for p in w.spec.get("shots", []) if p.get("id") == pid), None)
        if part is not None:
            from .parts import part_name
            i = w.spec["shots"].index(part) + 1
            self.scope.setItemText(1, f"this part ({i} {part_name(part, w.spec, w.st.ds)})")
        else:
            self.scope.setItemText(1, "this part (select one on the timeline)")
            if getattr(w, "label_scope", "movie") == "part":
                w.label_scope = "movie"
        self.scope.model().item(1).setEnabled(part is not None)
        self.scope.setCurrentIndex(1 if getattr(w, "label_scope", "movie") == "part" else 0)
        own = part is not None and ov.has_place(w.spec, self.cur, pid)
        if own:
            i = w.spec["shots"].index(part) + 1
            self.own_lbl.setText(f"Part {i} has its own place for the {LONG[self.cur].lower()}.")
        self.own_row.setVisible(own)

    def show_page(self, n):
        """The inspector shows the settings of item n."""
        self.cur = n
        if self._ok():
            self._sync_scope(ov.items_for(self.win.spec, part_id=label_part(self.win)))
        self.pages_box.setCurrentIndex(list(ov.NAMES).index(n))
        for k, r in self.rows.items():
            r.mark(k == n)

    # ---- changes ----
    def _ok(self):
        return self.win.spec is not None

    def set_show(self, n, v):
        if self._ok():
            ov.set_show(self.win.spec, n, v); self.sync(); self.win.toolbar.sync(); self.win.schedule()

    def set(self, n, **kw):
        if self._ok():
            ov.set_place(self.win.spec, n, label_part(self.win), **kw); self.win.schedule()  # (5.2: place keys to the part)

    def set_axis_label(self, a, text):
        if self._ok():
            labels = dict(ov.overlay_settings(self.win.spec)["axes"].get("labels") or {})
            if text.strip():
                labels[a] = text.strip()
            else:
                labels.pop(a, None)
            self.set("axes", labels=labels or None)

    def pick_caption_fill(self):
        if not self._ok():
            return
        cur = ov.overlay_settings(self.win.spec)["caption"].get("fill") or "#3a6ea5"
        c = QtW.QColorDialog.getColor(QtG.QColor(cur), self.win, "Colour of the caption box")
        if c.isValid():
            self.set("caption", fill=c.name(), box="fill"); self.sync(); self.win.editor.record()

    def reset(self, n):
        if self._ok():
            ov.reset_place(self.win.spec, n, label_part(self.win)); self.sync(); self.win.editor.record(); self.win.schedule(0)

    def _bar_length(self):
        auto = self.bar_auto.isChecked(); self.bar_len.setEnabled(not auto)
        self.set("scale_bar", length_nm="auto" if auto else float(self.bar_len.value()))

    # ---- showing the settings ----
    def _notes(self, items):
        """A short note at the right of each row: what it shows now."""
        sp = self.win.spec; b = items["scale_bar"]
        n_struct = sum(1 for c in self.win.listed_structures() if (sp["classes"].get(c["key"]) or {}).get("show", True))
        title = (sp.get("style", {}).get("title") or "").strip()
        n_cap = sum(1 for p in sp.get("shots", []) if (p.get("caption") or "").strip())
        text = {"legend": f"{n_struct} structures" if n_struct != 1 else "1 structure",
                "slice_label": "with depth" if items["slice_label"].get("show_depth") else "",
                "scale_bar": "automatic" if b.get("length_nm", "auto") in ("auto", None) else f"{float(b['length_nm']):g} nm",
                "title": (title[:18] + "…" if len(title) > 19 else title) if title else "no text yet",
                "caption": f"{n_cap} of {len(sp.get('shots', []))} parts" if n_cap else "none written yet",
                "axes": "also in the movie" if items["axes"].get("in_movie") else "preview only",
                "colour_key": _coloured_note(self.win)}
        for n, lab in self.notes.items():
            lab.setText(text.get(n, ""))

    def sync(self):
        if not self._ok():
            return
        items = ov.items_for(self.win.spec, part_id=label_part(self.win))  # (5.2: the part's own place, when it is edited)
        for n in ov.NAMES:
            _quiet(self.cb[n], lambda n=n: self.cb[n].setChecked(bool(items[n]["show"])))
            _set_slider(self.size[n], 100 * float(items[n].get("size", 1.0)))
            at = ov.place_of(items[n]); pl = self.place[n]
            pl.setCurrentIndex(max(0, pl.findData(at)) if at else 0)
            if n in self.font_box:
                self.font_box[n].set_current(items[n].get("font"))
        self._sync_scope(items); self._sync_legend_order(items["legend"])
        lg = items["legend"]
        _quiet(self.leg_title, lambda: self.leg_title.setText(lg.get("title", "")))
        self.leg_cols.setCurrentIndex(1 if int(lg.get("columns", 1)) == 2 else 0)
        self.leg_empty.setCurrentIndex(0 if lg.get("empty_rows") == "close" else 1)
        _quiet(self.leg_box, lambda: self.leg_box.setChecked(bool(lg.get("box", True))))
        _set_slider(self.leg_op, 100 * float(lg.get("box_opacity", 0.47)))
        _quiet(self.depth_cb, lambda: self.depth_cb.setChecked(bool(items["slice_label"].get("show_depth"))))
        b = items["scale_bar"]; auto = b.get("length_nm", "auto") in ("auto", None)
        _quiet(self.bar_auto, lambda: self.bar_auto.setChecked(auto))
        _quiet(self.bar_len, lambda: self.bar_len.setValue(100.0 if auto else float(b["length_nm"]))); self.bar_len.setEnabled(not auto)
        self.bar_mode.setCurrentIndex(1 if b.get("mode") == "slice" else 0)
        _quiet(self.bar_label, lambda: self.bar_label.setChecked(bool(b.get("label", True))))
        _quiet(self.bar_edge, lambda: self.bar_edge.setChecked(bool(b.get("edge"))))
        for n, box in self.edges.items():
            _quiet(box, lambda n=n, box=box: box.setChecked(bool(items[n].get("edge"))))
        c = items["caption"]
        self.cap_box.setCurrentIndex(max(0, self.cap_box.findData(c.get("box", "dark"))))
        self.cap_col.setCurrentIndex(max(0, self.cap_col.findData(c.get("color", "auto"))))
        _quiet(self.cap_bold, lambda: self.cap_bold.setChecked(bool(c.get("bold"))))
        _quiet(self.cap_fade, lambda: self.cap_fade.setChecked(float(c.get("fade") or 0) > 0))
        self.cap_fill.setStyleSheet(swatch_css(c.get('fill') or '#3a6ea5'))
        self._notes(items)
        axi = items["axes"]
        _quiet(self.ax_movie, lambda: self.ax_movie.setChecked(bool(axi.get("in_movie"))))
        for a, le in self.ax_labels.items():
            want = (axi.get("labels") or {}).get(a, "")
            if le.text() != want and not le.hasFocus():
                _quiet(le, lambda le=le, want=want: le.setText(want))
        vox = ov.voxel_size(self.win.spec, self.win.st.ds)
        ortho = bool(self.win.spec.get("style", {}).get("ortho"))
        self.bar_note.setText("" if vox else "The scale bar needs the voxel size (Data step).")
        self.bar_note.setVisible(not vox)  # (3.5: the explanation is the tooltip of the choice)
        self.bar_mode.setToolTip("Lying on the slice, the bar is exact in every view. Flat on the picture, it is exact "
                                 + ("everywhere (orthographic view)." if ortho else "at the centre of view; things nearer or "
                                    "further away look bigger or smaller."))


class OverlayToolbar(QtW.QWidget):
    """Over the picture in the Labels step: "Layout boxes". (3.7: the switches of the items are the rows of the Labels
    step; `btn` stays, hidden, for one release.)"""

    def __init__(self, win):
        super().__init__(); self.win = win; h = QtW.QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 2); h.setSpacing(3)
        self.btn = {}
        for n in ov.NAMES:
            b = QtW.QToolButton(self); b.setText(SHORT[n]); b.setCheckable(True); b.setToolTip(f"Show or hide the {ov.LABELS[n].lower()}")
            b.toggled.connect(lambda v, n=n: win.overlay_controls.set_show(n, v)); b.setVisible(False); self.btn[n] = b
        h.addStretch(1)
        self.boxes = QtW.QToolButton(); self.boxes.setText("Layout boxes"); self.boxes.setCheckable(True)
        self.boxes.setToolTip("Draw dashed boxes around every item, also hidden ones (grey), so you can find and move them")
        self.boxes.toggled.connect(lambda _v: win.prev.update()); h.addWidget(self.boxes)

    def sync(self):
        if self.win.spec is None:
            return
        items = ov.overlay_settings(self.win.spec)
        for n, b in self.btn.items():
            _quiet(b, lambda b=b, n=n: b.setChecked(bool(items[n]["show"])))


def part_overlay_row(win, pid, p):
    """'On the picture during this part': as default / show / hide for legend, slice number and scale bar."""
    from .gui_widgets import FlowLayout
    w = QtW.QWidget(); h = FlowLayout(w)  # (3.7: goes on in a second line in the narrow inspector)
    cur = p.get("overlays") or {}
    for name, text in PART_ITEMS:
        cb = QtW.QComboBox(); cb.setToolTip(f"The {text} during this part"); cb.setSizeAdjustPolicy(QtW.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(8)
        for t, d in (("as default", "default"), ("show", "show"), ("hide", "hide")):
            cb.addItem(t, d)
        lab = QtW.QLabel(text); lab.setToolTip(cb.toolTip())
        lab.setMinimumWidth(max(lab.fontMetrics().horizontalAdvance(t) for _, t in PART_ITEMS) + 4)  # (the choices line up)
        # 2026-12-15: the name beside its choice ("legend: as def" was cut off in the narrow inspector)
        pair = QtW.QWidget(); ph = QtW.QHBoxLayout(pair); ph.setContentsMargins(0, 0, 0, 0); ph.setSpacing(4)
        ph.addWidget(lab); ph.addWidget(cb)
        cb.setCurrentIndex(max(0, cb.findData(cur.get(name, "default"))))

        def chose(j, name=name, cb=cb):
            part = win.parts_panel.part(pid)
            if part is not None:
                o = dict(part.get("overlays") or {}); o[name] = cb.itemData(j)
                win.parts_panel.set(pid, "overlays", {k: v for k, v in o.items() if v != "default"} or None)
        cb.activated.connect(chose); h.addWidget(pair)
    return w


class OverlayDrag(QtC.QObject):
    """Moving and resizing overlay items with the mouse in the preview. The preview calls press / move / release /
    hover / context / double and paints what `paint` draws."""

    def __init__(self, win):
        super().__init__(win); self.win = win; self.drag = None; self.hover_name = None; self.guides = []
        self.ghost = None  # 3.6: (QImage, box fractions) of the item being moved, drawn over the preview during the drag

    # ---- items: overlay items, and the text / picture blocks of the card under the playhead ----
    def card(self):
        w = self.win; plan = w.timeline.canvas.plan
        if w.spec is None or plan is None or not (0 <= w.frame < len(plan.frames)):
            return None
        pid = plan.frames[w.frame].get("card")
        return next((p for p in w.spec["shots"] if p["id"] == pid), None) if pid else None

    def path_part(self):
        """The selected camera path part through points, when the preview shows its markers."""
        w = self.win; pid = w.selected_part
        p = next((q for q in (w.spec or {}).get("shots", []) if q["id"] == pid), None)
        return p if p and p.get("type") == "path" and (p.get("source") or {}).get("kind") == "points" else None

    def item(self, name):
        if name.startswith(("marker:", "look:")):
            return None
        if name.startswith("block:"):
            c = self.card(); i = int(name[6:])
            return c["blocks"][i] if c and i < len(c.get("blocks", [])) else None
        return ov.items_for(self.win.spec, part_id=label_part(self.win)).get(name)  # None for arrows and text boxes ("ann..."): they move on their own

    def update(self, name, **kw):
        if name.startswith("block:"):
            it = self.item(name)
            if it is not None:
                it.update(kw)
        else:
            ov.set_place(self.win.spec, name, label_part(self.win), **kw)  # (5.2: this part's own place, when chosen)

    @staticmethod
    def size_field(item):
        return "height" if item.get("kind") == "image" else "size"

    # ---- geometry ----
    def image_size(self):
        img = self.win.prev._img
        return (img.width(), img.height()) if img is not None else None

    def rects(self):
        """{name: (box as fractions of the frame, shown)} of the last drawn preview frame."""
        ren, sz = self.win.st.ren, self.image_size()
        if ren is None or sz is None or self.win.spec is None:
            return {}
        W, H = sz
        return {n: ((r["box"][0] / W, r["box"][1] / H, r["box"][2] / W, r["box"][3] / H), r["shown"])
                for n, r in (getattr(ren, "shown_rects", None) or {}).items()}

    def hit(self, f):
        if f is None:
            return None
        show_all = self.win.toolbar.boxes.isChecked(); rects = self.rects()
        blocks = sorted((n for n in rects if n.startswith("block:")), key=lambda n: -int(n[6:])) if self.card() else []
        markers = [n for n in rects if n.startswith(("marker:", "look:"))] if self.path_part() else []
        for n in markers + blocks + ["caption", "scale_bar", "title", "slice_label", "legend", "axes", "colour_key"]:
            r = rects.get(n)
            if r and (r[1] or show_all):
                x0, y0, x1, y1 = r[0]
                if x0 <= f[0] <= x1 and y0 <= f[1] <= y1:
                    return n
        return None

    def handle_point(self, name):
        """The resize handle: the corner of the box furthest from its anchor (fractions)."""
        r = self.rects().get(name)
        if not r:
            return None
        it = self.item(name)
        if it is None:
            return None
        x0, y0, x1, y1 = r[0]; a = it.get("anchor") or "top-left"
        v, hz = a.split("-")
        return (x0 if hz == "right" else x1, y0 if v == "bottom" else y1)

    def on_handle(self, name, f):
        hp, sz = self.handle_point(name), self.win.prev.image_px()
        if hp is None or f is None or sz is None:
            return False
        return abs(hp[0] - f[0]) * sz[0] <= HANDLE and abs(hp[1] - f[1]) * sz[1] <= HANDLE

    # ---- mouse ----
    def press(self, f, mods):
        """True when the press starts moving or resizing an item (the camera does not move then)."""
        w = self.win
        if w.spec is None or w.gen is not None or w.busy or f is None:
            return False
        m = w.clicks.mode
        if m is not None:
            return False  # a click mode is on: the click is for it
        cd = getattr(w, "cut_drag", None)
        if m is None and cd is not None and cd.press(f, mods):  # a selected cut's faces (after PLAN-3.7)
            self.drag = dict(name="cut", mode="cut"); return True
        bd = getattr(w, "box_drag", None)
        if bd is not None and bd.press(f, mods):  # 2026-12-16: the box of a model whose settings are open
            self.drag = dict(name="box", mode="box"); return True
        am = getattr(w, "ann_mouse", None)
        if am is not None and am.press(self, f, mods):  # arrows and text boxes (3.5) are on top
            self.drag = dict(name="ann", mode="ann"); return True
        name = self.hit(f)
        if name and name.startswith(("marker:", "look:")):  # a point of a camera path, or where it looks
            self.drag = dict(name=name, mode="marker", f0=f, moved=False, y0=f[1], ctrl=bool(QtC.Qt.KeyboardModifiers(mods) & QtC.Qt.ControlModifier) if mods else False); return True
        hs = [n for n in self.rects() if not n.startswith("ann") and (not n.startswith(("block:", "marker:", "look:")) or self.card())
              and self.on_handle(n, f)
              and (self.rects()[n][1] or w.toolbar.boxes.isChecked())]
        if hs:
            name = hs[0]; mode = "resize"
        elif name:
            mode = "move"
        else:
            return False
        box = self.rects()[name][0]; item = self.item(name)
        if item is None:
            return False
        if name in edits.LABEL_NAMES and edits.label_locked(w.spec, name):  # Phase 6: selected, not moved
            self.drag = dict(name=name, mode="locked", f0=f, said=False); return True
        x, y, place = item.get("x"), item.get("y"), {}
        if mode == "resize" and (x is None or y is None):  # at its default place: the first move gives it an explicit one
            sz = self.image_size()
            anchor = item.get("anchor") or ov.anchor_for([box[0] * sz[0], box[1] * sz[1], box[2] * sz[0], box[3] * sz[1]], *sz)[0]
            v, hz = anchor.split("-")  # keep the anchor where it is, so the box grows away from it
            x = {"left": box[0], "center": (box[0] + box[2]) / 2, "right": box[2]}[hz]
            y = {"top": box[1], "middle": (box[1] + box[3]) / 2, "bottom": box[3]}[v]; place = dict(x=x, y=y, anchor=anchor)
        fld = self.size_field(item)
        self.drag = dict(name=name, mode=mode, f0=f, box0=box, size0=float(item.get(fld, 1.0)), field=fld, anchor_pt=(x, y), place=place)
        if mode == "move" and name in ov.NAMES:
            self._start_ghost(name, box)
        return True

    def _start_ghost(self, name, box):
        """3.6: moving the legend, caption, title, slice number or scale bar moves a picture of it over the preview; the
        frame is drawn once without it now and once more on release (not on every mouse move, which made it jump)."""
        ren = self.win.st.ren; layer = getattr(ren, "last_layer", None) if ren is not None else None
        if layer is None:
            return
        W, H = layer.size
        x0, y0, x1, y1 = (int(round(box[0] * W)), int(round(box[1] * H)), int(round(box[2] * W)), int(round(box[3] * H)))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        pad = 2  # anti-aliased edges and outlines just outside the box
        x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
        crop = layer.crop((x0, y0, x1, y1)).convert("RGBA")
        img = QtG.QImage(crop.tobytes("raw", "RGBA"), crop.width, crop.height, 4 * crop.width, QtG.QImage.Format_RGBA8888).copy()
        self.ghost = dict(img=img, off=((x0 / W) - box[0], (y0 / H) - box[1]), size=(crop.width / W, crop.height / H),
                          at=(box[0], box[1]))
        ren.hide_overlay = name
        w = self.win; w.req = {"frame": w.frame}; w.do_preview(quick=True); w.prev.update()

    def _end_ghost(self):
        ren = self.win.st.ren
        if ren is not None:
            ren.hide_overlay = None
        had = self.ghost is not None; self.ghost = None
        return had

    def move(self, f, mods):
        d = self.drag; w = self.win
        if d is None or f is None:
            return
        if d["mode"] == "ann":
            w.ann_mouse.move(self, f, mods); return
        if d["mode"] == "cut":
            w.cut_drag.move(f, mods); return
        if d["mode"] == "box":
            w.box_drag.move(f, mods); return
        if d["mode"] == "locked":
            if not d["said"]:
                d["said"] = True; w.editor.is_locked(item=d["name"])
            return
        if d["mode"] == "marker":
            p = self.path_part(); look = d["name"].startswith("look:"); i = int(d["name"].split(":")[1])
            if p is None or i >= len(p.get("waypoints") or []):
                return
            d["moved"] = True
            from . import path_edit as pe
            from .gui_points import selected as psel
            wps = p["waypoints"]; ren = w.st.ren; info = ren.shown_path3d or {}
            marks = info.get("marks") or []
            if i >= len(marks):
                return
            shown = np.asarray(marks[i][2] if look else marks[i][1], float)  # where the point is drawn now
            o, ray = ren.ray(f[0], f[1]); cpos, _, _, _, cdir = ren.camera_frame()
            held = getattr(w.nav, "held", None) if getattr(w, "nav", None) is not None else None
            held = held if held in pe.AXES else None
            if mods & QtC.Qt.AltModifier:  # PLAN-3.7 9.3: nearer or further (along the line of sight)
                wph = ren.world_per_height(float((shown - cpos) @ cdir))
                delta = cdir * ((f[1] - d["y0"]) * wph); d["y0"] = f[1]; d.pop("last", None); d["fprev"] = f
            else:  # facing the camera, or along X / Y / Z while that key is held
                if d.get("held", "-") != held or d.get("last") is None:  # (from where the mouse was before this move)
                    fp = d.get("fprev", d["f0"]); o0, r0 = ren.ray(fp[0], fp[1])
                    d["held"] = held; d["last"] = pe.drag_target(o0, r0, shown, cdir, held)
                new = pe.drag_target(o, ray, shown, cdir, held)
                if new is None or d.get("last") is None:
                    return
                delta = new - d["last"]; d["last"] = new; d["y0"] = f[1]
            d["fprev"] = f
            idx = [j for j in psel(w, p) if j < len(wps)] if i in psel(w, p) else [i]  # several selected: all move
            for j in idx:
                pe.moved(wps[j], delta, look=look)
            w.req = {"frame": w.frame}; w.do_preview(quick=True); w.prev.update()
            return
        if d["mode"] == "move":
            dx, dy = f[0] - d["f0"][0], f[1] - d["f0"][1]
            x0, y0, x1, y1 = d["box0"]; bw, bh = x1 - x0, y1 - y0
            nx0, ny0 = min(max(0.0, x0 + dx), 1 - bw), min(max(0.0, y0 + dy), 1 - bh)
            nx0, ny0, self.guides = self.snap(nx0, ny0, bw, bh)
            sz = self.image_size()
            anchor, ax, ay = ov.anchor_for([nx0 * sz[0], ny0 * sz[1], (nx0 + bw) * sz[0], (ny0 + bh) * sz[1]], *sz)
            self.update(d["name"], x=ax, y=ay, anchor=anchor)
            if self.ghost is not None:  # only the picture moves: 1:1 with the mouse, no new frame
                self.ghost["at"] = (nx0, ny0); w.prev.update(); return
        else:
            ax, ay = d["anchor_pt"]; sz = self.image_size()
            d0 = max(1e-6, ((d["f0"][0] - ax) * sz[0]) ** 2 + ((d["f0"][1] - ay) * sz[1]) ** 2) ** 0.5
            d1 = (((f[0] - ax) * sz[0]) ** 2 + ((f[1] - ay) * sz[1]) ** 2) ** 0.5
            lo, hi = {"size": ov.SIZE_RANGE if not d["name"].startswith("block:") else (0.3, 3.3), "height": (0.02, 1.0)}[d["field"]]
            s = min(hi, max(lo, d["size0"] * d1 / d0))
            if mods & QtC.Qt.ShiftModifier:
                s = round(s * (10 if d["field"] == "size" else 100)) / (10 if d["field"] == "size" else 100)
            self.update(d["name"], **d["place"], **{d["field"]: s})
        w.req = {"frame": w.frame}; w.do_preview(quick=True); w.prev.update()

    def snap(self, x0, y0, bw, bh):
        """Snap a box (fractions) to the frame edges (with a small margin), corners and centre lines."""
        guides = []
        for axis, lo, size in (("x", x0, bw), ("y", y0, bh)):
            best = None
            for edge, pos in ((lo, MARGIN), (lo + size, 1 - MARGIN), (lo + size / 2, 0.5)):
                if abs(edge - pos) <= SNAP and (best is None or abs(edge - pos) < best[0]):
                    best = (abs(edge - pos), pos - edge, pos)
            if best:
                lo += best[1]; guides.append((axis, best[2]))
            if axis == "x":
                x0 = lo
            else:
                y0 = lo
        return x0, y0, guides

    def release(self):
        if self.drag is None:
            return
        d = self.drag; name = d["name"]; self.drag = None; self.guides = []
        if d["mode"] == "locked":
            return
        if self._end_ghost():
            w = self.win; w.req = {"frame": w.frame}; w.do_preview(); w.prev.update()  # drawn in its new place, at once
        if d["mode"] == "ann":
            self.win.ann_mouse.release(self); return
        if d["mode"] == "cut":
            self.win.cut_drag.release(); return
        if d["mode"] == "box":
            self.win.box_drag.release(); return
        if name.startswith(("marker:", "look:")):
            p = self.path_part()
            if p is not None:
                from .gui_points import select as pselect, selected as psel, toggle
                i = int(name.split(":")[1]); before = psel(self.win, p)
                if d.get("moved"):
                    self.win.editor.commit(select=p["id"])  # one Undo step for the whole drag
                if d.get("ctrl") and not d.get("moved"):
                    toggle(self.win, p["id"], i)  # Ctrl+click: several points (9.3)
                elif d.get("moved") and i in before and len(before) > 1:
                    pselect(self.win, p["id"], [i] + [j for j in before if j != i])
                else:
                    self.win._path_more = []
                    self.win.select_path_point(p["id"], i)  # a click (or a drag) selects the point
                    from .gui_points import sync_table
                    sync_table(self.win, p["id"])
            return
        w = self.win; w.overlay_controls.sync(); w.editor.record(); w.schedule(0); w.prev.update()
        if name in ov.NAMES and hasattr(w, "select_label"):  # 3.7: its settings in the inspector
            w.select_label(("item", name))
        c = self.card() if name.startswith("block:") else None
        if c is not None and w.parts_panel.open_id == c["id"]:
            w.parts_panel.fill_details(c["id"])

    def hover(self, f):
        name = self.hit(f) if self.drag is None else self.drag["name"]
        lh = None  # PLAN-3.7 9.3: over the path line between two points, a "+" shows where a click inserts one
        if name is None and self.drag is None and f is not None and hasattr(self.win, "editing_path") and self.win.editing_path() is not None:
            from .gui_points import line_spot
            lh = line_spot(self.win, f)
        if lh != getattr(self.win, "_line_hover", None):
            self.win._line_hover = lh; self.win.prev.update()
        on_h = name is not None and self.on_handle(name, f)
        if name != self.hover_name:
            self.hover_name = name; self.win.prev.update()
        if self.win.clicks.mode is not None:  # it keeps its cross
            return
        if name is None and f is not None and getattr(self.win, "cut_drag", None) is not None:  # a cut's handle
            from .gui_cutdrag import handle_at
            if handle_at(self.win, self.win.prev, self.win.prev.to_widget(*f)) is not None:
                self.win.prev.setCursor(QtC.Qt.SizeAllCursor); return
        if name is None and f is not None and getattr(self.win, "box_drag", None) is not None:  # a model's box (2026-12-16)
            from .gui_boxdrag import handle_at as box_at
            h = box_at(self.win, self.win.prev, self.win.prev.to_widget(*f))
            if h is not None:
                self.win.prev.setCursor(QtC.Qt.SizeFDiagCursor if h[0] == "corner" else QtC.Qt.SizeAllCursor); return
        self.win.prev.setCursor(QtC.Qt.SizeFDiagCursor if on_h else QtC.Qt.SizeAllCursor if name else QtC.Qt.ArrowCursor)

    def context(self, f, gpos):
        am = getattr(self.win, "ann_mouse", None)
        if am is not None and self.win.spec is not None and am.context(self, f, gpos):
            return True
        name = self.hit(f); w = self.win
        if name is None or w.spec is None:
            return False
        if name.startswith(("marker:", "look:")):
            p = self.path_part(); i = int(name.split(":")[1]); m = QtW.QMenu(w)

            def delete():
                del p["waypoints"][i]; w.editor.commit(select=p["id"])
            m.addAction(f"Delete point {i + 1}", delete); run_menu(m, gpos)
            return True
        m = QtW.QMenu(w); item = self.item(name)

        def act(fn):
            fn(); w.overlay_controls.sync(); w.toolbar.sync(); w.editor.record(); w.schedule(0)
        if name.startswith("block:"):
            c = self.card(); i = int(name[6:]); fld = self.size_field(item); val = float(item.get(fld, 1.0))
            hi = 1.0 if fld == "height" else 3.3
            m.addAction("Bigger", lambda: act(lambda: item.update({fld: min(hi, val * 1.2)})))
            m.addAction("Smaller", lambda: act(lambda: item.update({fld: val / 1.2})))
            m.addSeparator(); m.addAction("Delete", lambda: act(lambda: c["blocks"].pop(i)))
            run_menu(m, gpos)
            if w.parts_panel.open_id == c["id"]:
                w.parts_panel.fill_details(c["id"])
            return True
        if name in edits.LABEL_NAMES:  # Phase 6
            locked = edits.label_locked(w.spec, name)
            m.addAction("Unlock" if locked else "Lock", lambda: w.editor.set_lock(item=name, on=not locked))
            if locked:
                run_menu(m, gpos); return True
            m.addSeparator()
        pid = label_part(w)  # 5.2: the part's own place, when Changes apply to: this part
        m.addAction("Hide", lambda: act(lambda: ov.set_show(w.spec, name, False)))
        m.addAction("Reset position", lambda: act(lambda: ov.reset_place(w.spec, name, pid)))
        sub = m.addMenu("Place")
        for a in ov.ANCHORS:
            sub.addAction(ov.PLACE_NAMES[a], lambda a=a: act(lambda: ov.put_at(w.spec, name, a, pid)))
        m.addAction("Bigger", lambda: act(lambda: ov.set_place(w.spec, name, pid, size=min(3.0, float(item.get("size", 1)) * 1.2))))
        m.addAction("Smaller", lambda: act(lambda: ov.set_place(w.spec, name, pid, size=max(0.5, float(item.get("size", 1)) / 1.2))))
        if name == "legend":
            m.addSeparator()
            m.addAction("One column", lambda: act(lambda: ov.set_place(w.spec, name, pid, columns=1)))
            m.addAction("Two columns", lambda: act(lambda: ov.set_place(w.spec, name, pid, columns=2)))
            m.addAction("Box off" if item.get("box", True) else "Box on",
                        lambda: act(lambda: ov.set_item(w.spec, name, box=not item.get("box", True))))
        run_menu(m, gpos)
        return True

    def double(self, f):
        am = getattr(self.win, "ann_mouse", None)
        if am is not None and self.win.spec is not None and am.double(self, f):
            return True
        name = self.hit(f)
        if name is None:
            return False
        w = self.win
        if name.startswith(("marker:", "look:")):  # look from this point
            p = self.path_part()
            if p is not None:
                i = int(name.split(":")[1]); w.select_path_point(p["id"], i); w.look_from_point(p["id"], i)
            return True
        if name.startswith("block:"):
            w.open_part(self.card()["id"]); return True
        w.show_step(w.STEP_LABELS)  # (3.7: the Labels step)
        QtC.QTimer.singleShot(0, w, lambda: w._scroll_to(w.overlay_controls.group))
        return True

    # ---- painting on the preview ----
    def paint_locks(self, p, to_widget, rects):
        """Phase 6: a small padlock on every locked label, arrow, text box and shape (in the preview only)."""
        spec = self.win.spec
        if spec is None:
            return
        from .gui_icons import pixmap
        boxes = []
        for n in edits.LABEL_NAMES:
            if edits.label_locked(spec, n) and n in rects and rects[n][1]:
                boxes.append(rects[n][0])
        for a in spec.get("annotations") or []:
            if edits.ann_locked(spec, a):
                for key in (f"ann:{a['id']}", f"anntail:{a['id']}", f"anntip:{a['id']}"):
                    if key in rects and rects[key][1]:
                        boxes.append(rects[key][0]); break
        pm = pixmap("lock", 14, "#2b2f36")
        for box in boxes:
            c, a = to_widget(box[2], box[1]), to_widget(box[0], box[1])  # beside the box: right, or left at the picture's edge
            x = c.x() + 2 if c.x() + 20 <= to_widget(1, 0).x() else a.x() - 20
            r = QtC.QRectF(x, c.y(), 18, 18)
            p.setPen(QtC.Qt.NoPen); p.setBrush(QtG.QColor(255, 255, 255, 215)); p.drawRoundedRect(r, 4, 4)
            p.drawPixmap(r.adjusted(2, 2, -2, -2).toRect(), pm)

    def paint(self, p, to_widget):
        """Dashed boxes (hovered item, or all items with Layout boxes), the resize handle and snap guides."""
        rects = self.rects(); show_all = self.win.toolbar.boxes.isChecked()
        pal = self.win.prev.palette()
        g = self.ghost
        if g is not None:
            a = to_widget(g["at"][0] + g["off"][0], g["at"][1] + g["off"][1])
            b = to_widget(g["at"][0] + g["off"][0] + g["size"][0], g["at"][1] + g["off"][1] + g["size"][1])
            p.setRenderHint(QtG.QPainter.SmoothPixmapTransform); p.drawImage(QtC.QRectF(a, b), g["img"])
            x0, y0, x1, y1 = self.drag["box0"] if self.drag else (0, 0, 0, 0)
            rects = dict(rects); rects[self.drag["name"] if self.drag else ""] = ((g["at"][0], g["at"][1], g["at"][0] + x1 - x0, g["at"][1] + y1 - y0), True)
        for n, (box, shown) in rects.items():
            if n.startswith(("marker:", "look:", "ann:", "anntip:", "anntail:")):
                continue  # path points and arrows draw their own marks
            if not (show_all or n == self.hover_name or (self.drag and self.drag["name"] == n)):
                continue
            if not shown and not show_all:
                continue
            a, b = to_widget(box[0], box[1]), to_widget(box[2], box[3])
            pen = QtG.QPen(pal.highlight().color() if shown else QtG.QColor(150, 150, 150), 1, QtC.Qt.DashLine)
            p.setPen(pen); p.setBrush(QtC.Qt.NoBrush); p.drawRect(QtC.QRectF(a, b))
            if shown and (n == self.hover_name or (self.drag and self.drag["name"] == n)):
                hp = self.handle_point(n)
                if hp:
                    c = to_widget(*hp); p.setBrush(pal.highlight()); p.setPen(QtC.Qt.NoPen)
                    p.drawRect(QtC.QRectF(c.x() - 4, c.y() - 4, 8, 8))
        self.paint_locks(p, to_widget, rects)
        for axis, pos in self.guides:
            p.setPen(QtG.QPen(QtG.QColor(255, 80, 200), 1))
            if axis == "x":
                p.drawLine(to_widget(pos, 0), to_widget(pos, 1))
            else:
                p.drawLine(to_widget(0, pos), to_widget(1, pos))


class VoxelRow(QtW.QWidget):
    """Data step: the voxel size (from the file, or the user's value) with a warning when the header looks wrong.
    2026-12-14: the value is one voxel of the tomogram at full size (Open smaller scales it, `ov.voxel_size`); "Binned
    after import" buttons multiply the file's value; a line says how big the tomogram comes out, to catch a wrong value."""
    BINS = (1, 2, 4, 8)
    THIN_NM, THICK_NM = 60.0, 1000.0  # thinner or thicker than this: probably a wrong voxel size

    def __init__(self, win):
        super().__init__(); self.win = win
        from .gui_widgets import flow_row
        v = QtW.QVBoxLayout(self); v.setContentsMargins(0, 6, 0, 0)
        h = QtW.QHBoxLayout(); v.addLayout(h)
        h.addWidget(QtW.QLabel("<b>Voxel size</b>"))
        self.spin = QtW.QDoubleSpinBox(); self.spin.setRange(0.0, 1000.0); self.spin.setDecimals(3); self.spin.setSuffix(" nm")
        self.spin.setSpecialValueText("unknown")
        self.spin.setToolTip("Size of one voxel of the tomogram at full size, in nanometres; used by the scale bar and "
                             "to size models")
        self.spin.setKeyboardTracking(False)  # the value counts after Enter or leaving the box, not at every key
        self.spin.valueChanged.connect(self.changed); h.addWidget(self.spin)
        self.reset_btn = QtW.QPushButton("Use the file's value"); self.reset_btn.clicked.connect(self.reset); h.addWidget(self.reset_btn)
        h.addStretch(1)
        self.bin_lbl = QtW.QLabel("Binned after import:")
        self.bin_btns = {}
        for n in self.BINS:
            bt = QtW.QPushButton(f"{n}×"); bt.setCheckable(True)
            bt.setToolTip("The tomogram was not binned after the file's voxel size was written" if n == 1 else
                          f"The tomogram was binned by {n} after the file's voxel size was written: its voxels are "
                          f"{n} times larger than the file says")
            bt.clicked.connect(lambda _c=False, n=n: self.set_binned(n)); self.bin_btns[n] = bt
        self.bin_row = flow_row(self.bin_lbl, *self.bin_btns.values()); v.addWidget(self.bin_row)
        self.note = QtW.QLabel(""); self.note.setWordWrap(True); v.addWidget(self.note)
        self.size_note = QtW.QLabel(""); self.size_note.setWordWrap(True); v.addWidget(self.size_note)

    def file_nm(self):
        """The file's voxel size (nm) for the tomogram at full size, or None."""
        w = self.win; ds = w.st.ds; fv = ds.vox if ds is not None else None
        return float(fv) / 10.0 / ov.shown_bin(w.spec or {}) if fv else None

    def binned_by(self):
        """Which of BINS the voxel size is (the file's value times n), or None."""
        own = ((self.win.spec or {}).get("data") or {}).get("voxel_size_nm"); f = self.file_nm()
        if not f or ov.suspicious_voxel(f * 10.0):
            return None
        if not own:
            return 1
        return next((n for n in self.BINS if abs(float(own) - f * n) <= 1e-3 * f * n), None)

    def sync(self):
        w = self.win
        if w.spec is None:
            self.setVisible(False); return
        self.setVisible(True)
        own = (w.spec.get("data") or {}).get("voxel_size_nm"); f = self.file_nm()
        file_v = f * 10.0 if f else None
        val = float(own) if own else (f or 0.0)
        _quiet(self.spin, lambda: self.spin.setValue(val))
        self.reset_btn.setVisible(bool(own))
        from .gui_theme import message_color
        usable = bool(f) and not ov.suspicious_voxel(file_v)
        self.bin_row.setVisible(usable)
        n = self.binned_by()
        for k, bt in self.bin_btns.items():
            _quiet(bt, lambda bt=bt, k=k: bt.setChecked(k == n))
        if own and n and n > 1:
            self.note.setText(f"The file says {f:g} nm, binned {n}× after import: {val:g} nm per voxel.")
            self.note.setStyleSheet(DIM)
        elif own:
            self.note.setText(f"{val:g} nm per voxel (your value; the file says {f:g} nm)." if f else
                              f"{val:g} nm per voxel (your value; the file says nothing).")
            self.note.setStyleSheet(DIM)
        elif not usable:
            self.note.setText(f"The file says {'0' if not file_v else f'{file_v:g} Å'} per voxel, which is probably wrong. "
                              "Type the real voxel size above, or the scale bar will be wrong.")
            self.note.setStyleSheet(f"color:{message_color('err')}")
        else:
            self.note.setText(f"{val:.3g} nm per voxel, from the file. If the tomogram was binned after that, "
                              "choose by how much."); self.note.setStyleSheet(DIM)
        self.sync_size(val)

    def sync_size(self, val):
        """How big the tomogram is at this voxel size, with a warning when its thickness is unlikely."""
        from .gui_theme import message_color
        w = self.win; ds = w.st.ds; shape = getattr(ds, "shape", None) if ds is not None else None
        if not val or not shape or len(shape) != 3:
            self.size_note.setVisible(False); return
        b = ov.shown_bin(w.spec)
        z, y, x = (float(n) * val * b for n in shape)  # nm (the shape is the grid as shown)

        def ln(nm):
            return f"{nm / 1000.0:.1f} µm" if nm >= 1000.0 else f"{nm:.0f} nm"
        txt = f"At {val:g} nm per voxel the tomogram is {ln(x)} × {ln(y)} and {ln(z)} thick."
        if b > 1:
            txt += f" Shown at {'half' if b == 2 else 'a quarter of the'} size: {val * b:g} nm per voxel on screen."
        odd = z <= min(x, y) and (z < self.THIN_NM or z > self.THICK_NM)
        if odd:
            txt += (" That is thin for a tomogram: right for a crop or a very thin sample, else check the voxel size and the binning." if z < self.THIN_NM
                    else " Tomograms are usually 100 to 800 nm thick: check the voxel size and the binning.")
        self.size_note.setText(txt); self.size_note.setVisible(True)
        self.size_note.setStyleSheet(f"color:{message_color('err')}" if z > self.THICK_NM and odd else DIM)

    def set_binned(self, n):
        f = self.file_nm()
        if not f or self.win.spec is None:
            self.sync(); return
        self.win.spec.setdefault("data", {})["voxel_size_nm"] = None if n == 1 else round(f * n, 6)
        self.after()

    def after(self):
        """A new voxel size: this row, the scale bar settings and the models (sized in Å) follow."""
        w = self.win
        self.sync(); w.overlay_controls.sync()
        from . import models as M
        if M.models_of(w.spec):  # (models are sized in Å: placed again)
            from .gui_models import sync as sync_models
            sync_models(w)
        w.schedule()

    def changed(self, v):
        w = self.win
        if w.spec is not None:
            w.spec.setdefault("data", {})["voxel_size_nm"] = float(v) if v > 0 else None
            self.after()

    def reset(self):
        if self.win.spec is not None:
            self.win.spec.setdefault("data", {})["voxel_size_nm"] = None; self.after()
