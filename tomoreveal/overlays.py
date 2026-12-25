"""Text and marks drawn on top of the 3D picture: legend, slice number, scale bar, title and caption.

Settings live in spec["overlays"][name]. Positions are fractions of the frame (x, y) plus the point of the item's box
that sits there (anchor), so a layout looks the same at any size. x = y = None means the item's default place, which
is exactly where TomoReveal 3.3 drew it. Each part may override show / hide: part["overlays"][name], and (PLAN-3.7 5.2)
its place: part["overlay_place"][name] = {x, y, anchor, size (, columns for the legend)}.
"""
import copy
import math

NAMES = ("legend", "slice_label", "scale_bar", "title", "caption", "axes", "colour_key")
LABELS = {"legend": "Legend", "slice_label": "Slice number", "scale_bar": "Scale bar", "title": "Title", "caption": "Captions",
          "axes": "Orientation (X Y Z)", "colour_key": "Colour key"}
AXIS_COLOURS = {"x": (230, 75, 60), "y": (80, 190, 80), "z": (70, 130, 235)}  # red, green, blue
ANCHORS = tuple(f"{v}-{h}" for v in ("top", "middle", "bottom") for h in ("left", "center", "right"))
DEFAULTS = {
    "legend": dict(show=True, x=None, y=None, anchor="top-right", size=1.0, box=True, box_opacity=0.47, columns=1, title="",
                   text_color="auto", fixed=False, empty_rows="keep"),  # fixed (3.6, new projects): every row laid out, rows that leave fade
    # empty_rows (3.7 1.3, R16): "close" (new projects): the rows of hidden structures give up their place smoothly
    "slice_label": dict(show=True, x=None, y=None, anchor="top-left", size=1.0, format="slice {k}/{n}", show_depth=False,
                        edge=False),  # 25 Dec 2026 (new window projects: True; the title too): white words over a light slice
    "scale_bar": dict(show=False, x=0.97, y=0.95, anchor="bottom-right", size=1.0, length_nm="auto", thickness=1.0, color="auto",
                      edge=False,  # 24 Dec 2026 (new window projects: True): a thin edge, dark round light and light round dark
                      label=True, mode="screen"),
    "title": dict(show=True, x=None, y=None, anchor="bottom-left", size=1.0, edge=False),
    "caption": dict(show=True, x=None, y=None, anchor="bottom-center", size=1.4, box="dark", color="auto", bold=False, fade=0.0,
                    fill="#3a6ea5"),  # fill: colour of a "coloured box" (3.6)
    # 3.6: three arrows showing the tomogram's X, Y and Z as the camera sees them; in the preview only unless in_movie
    "axes": dict(show=False, x=None, y=None, anchor="bottom-left", size=1.0, in_movie=False, labels=None),
    # PLAN-3.7 12: a colour bar for each structure coloured by a measurement (drawn only when some structure is)
    "colour_key": dict(show=True, x=None, y=None, anchor="top-right", size=1.0, box=True, box_opacity=0.47),
}
CAPTION_BOXES = (("see-through box", "dark"), ("light box", "light"), ("coloured box", "fill"), ("outline", "outline"),
                 ("no box (text with a shadow)", "none"))
CAPTION_COLOURS = (("automatic", "auto"), ("white", "#ffffff"), ("black", "#000000"), ("yellow", "#ffd23f"), ("cyan", "#45b9e8"))
SIZE_RANGE = (0.5, 3.0)
NICE = (1, 2, 5)


STYLE_SHOW = {"legend": "legend", "slice_label": "slice_label"}  # these two are switched on and off in spec["style"] (3.1)


def overlay_settings(spec):
    """All five items with their defaults filled in. Legend and slice number are shown according to
    style.legend / style.slice_label, as in every earlier version."""
    out = copy.deepcopy(DEFAULTS); st = spec.get("style", {}); own = spec.get("overlays")
    if isinstance(own, dict):
        for n in NAMES:
            out[n].update(own.get(n) or {})
    for n, key in STYLE_SHOW.items():
        if key in st:
            out[n]["show"] = bool(st[key])
    return out


def set_show(spec, name, on):
    """Switch one item on or off for the whole movie."""
    if name in STYLE_SHOW:
        spec.setdefault("style", {})[STYLE_SHOW[name]] = bool(on)
    ensure(spec)[name]["show"] = bool(on)


def set_item(spec, name, **kw):
    ensure(spec)[name].update(kw)


def ensure(spec):
    """spec["overlays"] with every item present (for the window, which edits it in place)."""
    spec["overlays"] = overlay_settings(spec)
    return spec["overlays"]


# ---- 5.2 (R15, user's answer: every label): a part's own place; the legend's own order ----
PLACE_KEYS = ("x", "y", "anchor", "size", "columns")  # what a part may set for itself (columns: the legend only)
PLACE_MARGIN = 0.03
PLACE_NAMES = {"top-left": "Top left", "top-center": "Top centre", "top-right": "Top right", "middle-left": "Middle left",
               "middle-center": "Middle centre", "middle-right": "Middle right", "bottom-left": "Bottom left",
               "bottom-center": "Bottom centre", "bottom-right": "Bottom right"}


def anchor_point(anchor, margin=PLACE_MARGIN):
    """(x, y) fractions of one of the 9 places, a small margin from the edges."""
    v, h = anchor.split("-")
    return ({"left": margin, "center": 0.5, "right": 1.0 - margin}[h], {"top": margin, "middle": 0.5, "bottom": 1.0 - margin}[v])


def part_places(spec, part_id):
    """{name: {place keys}} a part sets for itself (empty for most parts)."""
    for p in spec.get("shots", []):
        if p.get("id") == part_id:
            own = p.get("overlay_place")
            return {n: {k: v for k, v in d.items() if k in PLACE_KEYS} for n, d in own.items()
                    if n in NAMES and isinstance(d, dict)} if isinstance(own, dict) else {}
    return {}


def items_for(spec, s=None, part_id=None):
    """overlay_settings for one frame: the movie's, with its part's own places (5.2). While the frame glides from one
    part's place to the next (frames "ovpfrom" / "ovpq"), an item carries "_from" (where it comes from) and "_q"."""
    items = overlay_settings(spec)
    own = (s.get("ovp") if s is not None and "ovp" in s else part_places(spec, part_id if s is None else s.get("part")))
    out = {n: dict(items[n], **own.get(n, {})) for n in NAMES}
    if s is not None and s.get("ovpfrom") is not None:
        q = float(s.get("ovpq", 1.0)); src = s["ovpfrom"]
        for n in NAMES:
            a = dict(items[n], **src.get(n, {})); b = out[n]
            if any(a.get(k) != b.get(k) for k in PLACE_KEYS):
                b["_from"], b["_q"] = a, q
                b["size"] = float(a.get("size", 1.0)) + (float(b.get("size", 1.0)) - float(a.get("size", 1.0))) * q
                if q < 0.5:
                    b["columns"] = a.get("columns", b.get("columns"))
    return out


def _part(spec, part_id):
    return next((p for p in spec.get("shots", []) if p.get("id") == part_id), None) if part_id else None


def set_place(spec, name, part_id=None, **kw):
    """Change an item (5.2): with a part, its place keys (PLACE_KEYS) go to that part's own place and the rest to the
    movie's settings; without one, everything is the movie's."""
    p = _part(spec, part_id)
    if p is None:
        set_item(spec, name, **kw); return
    mine = {k: v for k, v in kw.items() if k in PLACE_KEYS}; rest = {k: v for k, v in kw.items() if k not in PLACE_KEYS}
    if mine:
        if not isinstance(p.get("overlay_place"), dict):
            p["overlay_place"] = {}
        p["overlay_place"].setdefault(name, {}).update(mine)
    if rest:
        set_item(spec, name, **rest)


def has_place(spec, name, part_id):
    """True when a part has a place of its own for this item."""
    return bool(part_places(spec, part_id).get(name))


def clear_place(spec, name, part_id):
    """The part uses the movie's place for this item again."""
    p = _part(spec, part_id)
    if p is not None and isinstance(p.get("overlay_place"), dict):
        p["overlay_place"].pop(name, None)
        if not p["overlay_place"]:
            del p["overlay_place"]


def reset_place(spec, name, part_id=None):
    """Reset position: the item's first place (for the movie, or as this part's own place)."""
    d = DEFAULTS[name]; set_place(spec, name, part_id, x=d["x"], y=d["y"], anchor=d["anchor"])


def put_at(spec, name, anchor, part_id=None):
    """One of the 9 places (5.2 quick places)."""
    x, y = anchor_point(anchor); set_place(spec, name, part_id, x=x, y=y, anchor=anchor)


def place_of(item):
    """Which of the 9 places an item is at (its anchor at that point), or None (somewhere it was dragged to)."""
    a = item.get("anchor")
    if a not in PLACE_NAMES or item.get("x") is None or item.get("y") is None:
        return None
    x, y = anchor_point(a)
    return a if abs(float(item["x"]) - x) < 1e-6 and abs(float(item["y"]) - y) < 1e-6 else None


def legend_order(spec, ds, ids):
    """Structure ids in the legend's order (5.2): the Structures step's order, or the legend's own (structure keys;
    new structures at the end); structures left out of the legend are dropped (they are still drawn)."""
    from .parts import structure_order
    lg = (spec.get("overlays") or {}).get("legend") or {}
    out = list(structure_order(spec, ds, ids))
    own = lg.get("own_order")
    if isinstance(own, list):
        rank = {kk: i for i, kk in enumerate(own)}
        out.sort(key=lambda k: rank.get(ds.classes[k]["key"], len(rank)))
    leave = set(lg.get("left_out") or [])
    return [k for k in out if ds.classes[k]["key"] not in leave]


def part_choice(spec, part_id, name):
    """"default", "show" or "hide" for one item during one part. Cards (phase 3) hide everything by default."""
    before = "default"  # (2026-12-17: a Hold without its own choice goes on with the part it holds, e.g. a zoom-in's bar)
    for p in spec.get("shots", []):
        v = (p.get("overlays") or {}).get(name, "default")
        if v not in ("show", "hide"):
            v = "default"
        if v == "default" and p.get("type") == "hold" and not p.get("view"):
            v = before
        if p.get("id") == part_id:
            if v == "default" and p.get("type") == "card" and name != "caption":
                return "hide"
            return v
        if p.get("on", True):
            before = v if p.get("type") in ("hold", "focus", "overview", "slide", "path") else "default"
    return "default"


# ---------------------------------------------------------------------------------------------------------------
# scale
# ---------------------------------------------------------------------------------------------------------------
def voxel_size(spec, ds):
    """Voxel size in Å of the grid as shown: the user's value (spec["data"]["voxel_size_nm"], one voxel of the
    tomogram at full size, like the file's) times the Open smaller factor (spec["bin"]), or the file's (ds.vox, already
    scaled by Studio._vox); None when unknown. (2026-12-14: the typed value was not doubled at half size.)"""
    v = (spec.get("data") or {}).get("voxel_size_nm")
    if v:
        return float(v) * 10.0 * shown_bin(spec)
    return float(ds.vox) if ds.vox else None


def shown_bin(spec):
    """1, 2 or 4: how much smaller the tomogram is shown (Data step, Open smaller)."""
    try:
        b = int(spec.get("bin") or 1)
    except (TypeError, ValueError):
        return 1
    return b if b in (1, 2, 4) else 1


def suspicious_voxel(vox):
    """MRC headers often say 0 or 1.0 Å by mistake."""
    return not vox or abs(float(vox) - 1.0) < 1e-6


def voxel_in_doubt(spec, ds):
    """True when the file's voxel size is missing or the usual placeholder and nobody typed one. (25 Dec 2026: the size as
    shown was asked, so a placeholder of 1 Å counted as real 2 Å at half size.)"""
    if (spec.get("data") or {}).get("voxel_size_nm"):
        return False
    return suspicious_voxel(float(ds.vox) / shown_bin(spec) if ds.vox else None)


def nice_lengths(lo, hi):
    """'Nice' lengths 1, 2, 5 x 10^n between lo and hi (nm), largest last."""
    out = []
    if hi <= 0:
        return out
    e = math.floor(math.log10(max(lo, 1e-9))) - 1
    while True:
        for m in NICE:
            v = m * 10 ** e
            if v > hi:
                return out
            if v >= lo:
                out.append(v)
        e += 1


def px_per_voxel(pose, frame_h, fov, ortho):
    """Pixels per voxel at the camera's focal point (the centre of what is looked at). fov: the Look's; a point of a
    camera path may have its own (pose["fov"])."""
    if ortho:
        return frame_h / (2.0 * pose["scale"])
    return frame_h / (2.0 * pose["dist"] * math.tan(math.radians(float(pose.get("fov", fov))) / 2.0))


def auto_length(px_per_nm, frame_w):
    """The largest nice length whose bar is 10 % to 25 % of the frame width (nm); a nice length close to that if none."""
    if px_per_nm <= 0:
        return None
    cands = nice_lengths(0.10 * frame_w / px_per_nm, 0.25 * frame_w / px_per_nm)
    if cands:
        return float(cands[-1])
    target = 0.15 * frame_w / px_per_nm
    e = 10 ** math.floor(math.log10(target))
    return float(min((m * e for m in (1, 2, 5, 10)), key=lambda v: abs(v - target)))


def length_text(nm):
    if nm >= 1000:
        v = nm / 1000.0
        return f"{v:g} µm"
    return f"{nm:g} nm"


def add_bar_lengths(frames, spec, ds, w, h, fov, ortho, fps=30):
    """Automatic scale bar length (nm) per part, chosen at the start of each part's main phase: frames["bar_nm"]."""
    vox = voxel_size(spec, ds)
    if not vox:
        return
    first = {}
    for f in frames:
        if f.get("phase") == "main" and f.get("part") not in first:
            first[f.get("part")] = f["pose"]
    for p in spec.get("shots") or []:  # a later piece of a split part keeps the bar its original chose (Phase 7)
        if isinstance(p, dict) and p.get("split_from") in first and p.get("id") in first:
            first[p["id"]] = first[p["split_from"]]
    per_part = {}
    last = None
    for f in frames:
        pid = f.get("part")
        if pid not in per_part:
            pose = first.get(pid, f["pose"])
            per_part[pid] = auto_length(px_per_voxel(pose, h, fov, ortho) * 10.0 / vox, w) if pid in first or last is None else last
        last = per_part[pid]
    # The bar must be true and readable in every frame (24 Dec 2026): a part keeps its length while the bar takes 7-35 %
    # of the width; once it leaves that, another length is chosen there and kept in turn. In a flight: the length of the
    # part it goes to as soon as that fits, before that the one shown last while it fits, between them no bar. A bar whose
    # length changes fades out and in again ("bar_a"). (A 100 nm bar used to span a picture 30 nm wide.)
    from .frame_passes import each_state
    owner = {p.get("id"): p.get("split_from") or p.get("id") for p in spec.get("shots") or [] if isinstance(p, dict)}
    own, shown, seen, held = {}, None, [], {}  # (held: the last length of a split part, for its next piece)

    def fits(L, ppn):
        return L is not None and BAR_LOW * w <= L * ppn <= BAR_HIGH * w
    top = {id(f) for f in frames}
    for f in each_state(frames):  # (also the frames a dissolve blends away)
        pid = f.get("part"); ppn = px_per_voxel(f["pose"], h, fov, ortho) * 10.0 / vox if f.get("pose") else None
        here = f.get("phase") == "main" or pid in own
        if ppn is None or not ppn > 0:
            L = f["bar_nm"] = per_part[pid]
        else:
            L = next((x for x in (own.get(pid, held.get(owner.get(pid), per_part[pid])), None if here else shown) if fits(x, ppn)), None)
            f["bar_nm"] = L or auto_length(ppn, w); L = f["bar_nm"] if here else L
            if here:
                own[pid] = held[owner.get(pid)] = L
        if id(f) in top:
            shown = L or shown; seen.append(L)
    _fade_changes(frames, seen, max(1, round(BAR_FADE * fps)))


def _fade_changes(frames, seen, n):
    """"bar_a" (0..1) of the frames near a change of the bar's length (seen: per frame, None: no bar) that happens while
    the camera moves on, n frames to each side; not at a hard cut, where the whole picture changes."""
    a = [0.0 if L is None else 1.0 for L in seen]
    for i in range(1, len(seen)):
        f, g = frames[i - 1], frames[i]
        if seen[i] == seen[i - 1] or f.get("card") or g.get("card") or \
                (f.get("part") != g.get("part") and "transition" not in (f.get("phase"), g.get("phase"))):
            continue
        for d in range(n):
            for j in (i + d, i - 1 - d):
                if 0 <= j < len(a) and (j >= i or seen[j] == seen[i - 1]) and (j < i or seen[j] == seen[i]):
                    a[j] = min(a[j], (d + 0.5) / n)
    for f, x in zip(frames, a):
        if x < 1.0:
            f["bar_a"] = round(x, 3)


BAR_FADE = 0.25  # seconds a bar takes to fade out before its length changes, and in again after
BAR_LOW, BAR_HIGH = 0.07, 0.35
BAR_MOST, BAR_LEAST = 0.9, 0.004  # a typed length: drawn while the bar takes between these shares of the picture's width


def bar_fits(px, W):
    """Whether a bar px pixels long can be drawn true to its label in a picture W wide. (A typed length too long for the
    picture was cut to its width and still said "200 nm".)"""
    return BAR_LEAST * W <= px <= BAR_MOST * W


def typed_bar_misfits(plan, spec, ds, size):
    """Ids of the parts, in movie order, in which the scale bar with a typed length is left out of some frames because it
    is longer than the picture is wide (or a mere speck)."""
    vox = voxel_size(spec, ds); W, H = size; out = []
    if not vox:
        return out
    style = spec.get("style") or {}; fov, ortho = float(style.get("fov", 30)), bool(style.get("ortho", False)); its = {}
    for f in plan.frames:
        pid = f.get("part")
        if pid in out or f.get("card") or f.get("clip_t") is not None or not f.get("pose"):
            continue
        if pid not in its:
            it = items_for(spec, f)["scale_bar"]; c = part_choice(spec, pid, "scale_bar"); L = it.get("length_nm")
            its[pid] = float(L) if L not in (None, "auto") and it.get("mode") != "slice" and (it["show"] if c == "default" else c == "show") else None
        if its[pid] is not None and not bar_fits(px_per_voxel(f["pose"], H, fov, ortho) * its[pid] * 10.0 / vox, W):
            out.append(pid)
    return out


# ---------------------------------------------------------------------------------------------------------------
# layout and drawing
# ---------------------------------------------------------------------------------------------------------------
def place(item, bw, bh, W, H, default_xy):
    """Top-left corner of an item's box (bw x bh) in pixels, kept inside the frame. An item gliding from another part's
    place (5.2: "_from", "_q") is that far between the two."""
    if item.get("_from") is not None:
        q = float(item.get("_q", 1.0)); here = {k: v for k, v in item.items() if k not in ("_from", "_q")}
        (ax, ay), (bx, by) = place(item["_from"], bw, bh, W, H, default_xy), place(here, bw, bh, W, H, default_xy)
        return ax + (bx - ax) * q, ay + (by - ay) * q
    if item.get("x") is None or item.get("y") is None:
        x0, y0 = default_xy
    else:
        v, hz = (item.get("anchor") or "top-left").split("-")
        fx = {"left": 0.0, "center": 0.5, "right": 1.0}.get(hz, 0.0); fy = {"top": 0.0, "middle": 0.5, "bottom": 1.0}.get(v, 0.0)
        x0, y0 = float(item["x"]) * W - fx * bw, float(item["y"]) * H - fy * bh
    x0 = min(max(0.0, x0), max(0.0, W - bw)); y0 = min(max(0.0, y0), max(0.0, H - bh))
    return x0, y0


def anchor_for(box, W, H):
    """After a drag: the anchor from the nearest side, and its point as fractions. box = (x0, y0, x1, y1) pixels."""
    x0, y0, x1, y1 = box; cx, cy = (x0 + x1) / 2 / W, (y0 + y1) / 2 / H
    hz = "left" if cx < 1 / 3 else "right" if cx > 2 / 3 else "center"
    v = "top" if cy < 1 / 3 else "bottom" if cy > 2 / 3 else "middle"
    ax = {"left": x0, "center": (x0 + x1) / 2, "right": x1}[hz] / W
    ay = {"top": y0, "middle": (y0 + y1) / 2, "bottom": y1}[v] / H
    return f"{v}-{hz}", ax, ay


def _short(v):
    """A number for the colour key: 3 significant figures, no trailing zeros."""
    v = float(v); a = abs(v)
    return f"{v:.0f}" if a >= 100 else f"{v:.3g}"


def one_line(text):
    """A name on one line: a line break pasted into it can't be measured, and stopped the picture (2026-12-24)."""
    return " ".join(str(text).split("\n")).strip() if "\n" in str(text or "") else text


def _size(item):
    return min(SIZE_RANGE[1], max(SIZE_RANGE[0], float(item.get("size", 1.0))))


class Painter:
    """Draws the overlay items of one frame onto a PIL RGBA layer and records each item's box (pixels):
    rects[name] = dict(box=(x0, y0, x1, y1), shown=bool)."""

    def __init__(self, layer, font_fn, size, bg_rgb, ref_h=None):
        from PIL import ImageDraw
        self.layer, self.d, self.font = layer, ImageDraw.Draw(layer), font_fn
        self.W, self.H = size; self.px = max(10, round(self.H * 0.024))
        self.exact = bool(ref_h and ref_h != self.H)  # window playback frames: text measured exactly (never in movies)
        if self.exact:  # a smaller copy of a picture ref_h high (preview playback, 3.6): text in proportion
            self.px = max(10, round(ref_h * 0.024)) * self.H / ref_h  # (the 10 px floor made it up to half as big again)
        dark = sum(bg_rgb) < 1.5; self.dark = dark
        self.fg = (255, 255, 255, 255) if dark else (0, 0, 0, 255)
        self.rects = {}

    def _back(self, opacity):
        a = float(opacity)
        return (0, 0, 0, round(255 * a)) if self.dark else (255, 255, 255, round(255 * min(1.0, a * 1.25)))

    def _record(self, name, x0, y0, bw, bh, shown):
        self.rects[name] = dict(box=(x0, y0, x0 + bw, y0 + bh), shown=bool(shown))

    def text_item(self, name, item, text, default_fn, shown, runs=None):
        """Plain text (slice label, title). default_fn(px) -> draw origin of the 3.3 layout. PLAN-3.7 13.2: a font of
        its own (item "font", "bold", "italic") or styled words (runs)."""
        px = round(self.px * _size(item)) if _size(item) != 1.0 else round(self.px)
        blk = self._block(item, text or " ", runs, px)
        if blk is not None:
            r, b = blk.width, blk.height
        else:
            f = self.font(px); l, t, r, b = self.d.textbbox((0, 0), text or " ", font=f)
        x0, y0 = place(item, r, b, self.W, self.H, default_fn(px))
        if shown and text:
            e = max(1, round(px * 0.09)) if item.get("edge") else 0; ec = (0, 0, 0, 255) if sum(self.fg[:3]) > 380 else (255, 255, 255, 255)
            if blk is not None:
                blk.draw(self.layer, x0, y0, self.fg, **(dict(stroke=e, stroke_fill=ec) if e else {}))
            else:
                self.d.text((x0, y0), text, fill=self.fg, font=f, **(dict(stroke_width=e, stroke_fill=ec) if e else {}))
        self._record(name, x0, y0, r, b, shown and bool(text))

    def _block(self, item, text, runs, px):
        """13.2: a laid-out text when the item has a font of its own or the text styled words; None: the old drawing."""
        from .textruns import Block, styled
        if not (item.get("font") or item.get("italic") or styled(runs)):
            return None
        return Block(text, runs, item.get("font"), px, italic=bool(item.get("italic")))

    def caption(self, item, text, shown, alpha=1.0, runs=None):
        """The part's caption. Options (3.5): box dark (see-through, as before) / light / outline / none, colour, bold;
        alpha < 1 while it fades in or out."""
        s = _size(item); px = self.px * s / 1.4; bold = bool(item.get("bold"))
        if not (item.get("font") or item.get("italic") or runs):  # (those draw several lines)
            text = one_line(text)

        def font(size):
            try:
                return self.font(size, bold)
            except TypeError:
                return self.font(size)
        if self.exact:  # window playback frames: a quarter-pixel font, width measured at 48 px (hinting, as in the legend)
            q = round(self.px * s * 4) / 4
            try:
                big = font(q if q != int(q) else int(q))
            except ValueError:  # Pillow before 10.1: whole pixels only
                big = font(round(self.px * s))
            wt = self.d.textlength(text or " ", font=font(48)) * self.px * s / 48
        else:
            big = font(round(self.px * s))
            wt = self.d.textlength(text or " ", font=big)
        from .textruns import Block, styled
        blk = None
        if item.get("font") or item.get("italic") or styled(runs):  # 13.2: its own font or styled words
            blk = Block(text or " ", runs, item.get("font"), self.px * s if self.exact else round(self.px * s), bold=bold,
                        italic=bool(item.get("italic"))); wt = blk.width
        bw, bh = wt + 2 * px, 2.4 * px
        default = ((self.W - wt) / 2 - px, self.H - round(self.px * 3.4) - px * 0.4)
        x0, y0 = place(item, bw, bh, self.W, self.H, default)
        if shown and text and alpha > 0.002:
            box = item.get("box", "dark"); A = max(0.0, min(1.0, float(alpha)))
            light = box == "light" or (box == "dark" and not self.dark)  # the box is light: dark text
            if box == "fill":  # a box in any colour (3.6): black or white text, whichever reads
                from .common import hex2rgb
                fc = tuple(int(round(255 * v)) for v in hex2rgb(item.get("fill") or "#3a6ea5"))
                light = 0.299 * fc[0] + 0.587 * fc[1] + 0.114 * fc[2] > 150
            if item.get("color", "auto") in (None, "auto"):
                fg = (0, 0, 0) if (light if box in ("dark", "light", "fill") else not self.dark) else (255, 255, 255)
            else:
                from .common import hex2rgb
                fg = tuple(int(round(255 * v)) for v in hex2rgb(item["color"]))
            if box == "dark":
                b = self._back(0.47); self.d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=px * 0.5, fill=b[:3] + (round(b[3] * A),))
            elif box == "light":
                self.d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=px * 0.5, fill=(255, 255, 255, round(220 * A)))
            elif box == "fill":
                self.d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=px * 0.5, fill=fc + (round(235 * A),))
            elif box == "outline":
                self.d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=px * 0.5, outline=fg + (round(255 * A),),
                                         width=max(1, round(px * 0.12)))
            kw = {}
            if box == "none":  # a soft shadow keeps the text readable over anything
                kw = dict(stroke_width=max(1, round(px * 0.1)), stroke_fill=((0, 0, 0) if sum(fg) > 380 else (255, 255, 255)) + (round(160 * A),))
            if blk is not None:
                blk.draw(self.layer, x0 + px, y0 + px * 0.4, fg + (round(255 * A),), stroke=kw.get("stroke_width", 0),
                         stroke_fill=kw.get("stroke_fill"))
            else:
                self.d.text((x0 + px, y0 + px * 0.4), text, fill=fg + (round(255 * A),), font=big, **kw)
        self._record("caption", x0, y0, bw, bh, shown and bool(text))

    def _font_exact(self, px):
        """3.6: a font of a fractional size (to 1/4 px), so text keeps its proportion in smaller quick frames."""
        q = round(px * 4) / 4
        try:
            return self.font(q if q != int(q) else int(q))
        except (TypeError, ValueError):  # Pillow before 10.1: whole pixels only
            return self.font(int(round(px)))

    def legend(self, item, rows, shown):
        """rows: [(name, colour)], [(name, colour, alpha)] (3.6 'fixed': every row keeps its place, leaving rows fade) or
        [(name, colour, alpha, height)] (3.7 1.3: height 0..1 of the row's place; a hidden row's place closes smoothly)."""
        rows = [(one_line(r[0]), *r[1:]) for r in rows]
        s = _size(item); fixed = bool(item.get("fixed")) or self.exact  # exact: whole-pixel fonts made it 10 % narrower on Windows
        if fixed:
            px = self.px * s; f = self._font_exact(px)
        else:
            px = round(self.px * s) if s != 1.0 else round(self.px); f = self.font(px)
        heights = [float(r[3]) if len(r) > 3 else 1.0 for r in rows]
        rows = [(r[0], r[1], r[2] if len(r) > 2 else 1.0) for r in rows]
        title = (item.get("title") or "").strip(); step = px * 1.45 if fixed else round(px * 1.45)
        cols = 2 if int(item.get("columns", 1)) == 2 and len(rows) > 1 else 1
        per = math.ceil(len(rows) / cols) if rows else 0
        groups = [rows[i * per:(i + 1) * per] for i in range(cols)] if rows else [[]]
        hgroups = [heights[i * per:(i + 1) * per] for i in range(cols)] if rows else [[]]
        tall = max(sum(h) for h in hgroups) if any(h < 1.0 for h in heights) else per  # rows' places, some closing
        if fixed:  # measured at 48 px and scaled: small fonts are hinted to whole pixels, which changes the width
            big = self._font_exact(48.0); k = px / 48.0

            def tl(t):
                return self.d.textlength(t, font=big) * k
        else:
            def tl(t):
                return self.d.textlength(t, font=f)
        runs_of = getattr(self, "name_runs", None) or {}  # 13.2: styled names (the structures' Name fields)
        blocks = {}
        from .textruns import Block, styled
        if item.get("font") or any(styled(r) for r in runs_of.values()):
            for n, _, _ in rows:
                blocks[n] = Block(n, runs_of.get(n), item.get("font"), px)
            if title:
                blocks[("title", title)] = Block(title, item.get("title_runs"), item.get("font"), px)
            old_tl = tl

            def tl(t, old_tl=old_tl):
                return blocks[t].width if t in blocks else blocks[("title", t)].width if ("title", t) in blocks else old_tl(t)
        widths = [max([tl(n) for n, _, _ in g] or [px * 4]) + px * 1.5 for g in groups]
        tw = tl(title) if title else 0
        gap = px * 1.6
        inner_w = max(sum(widths) + gap * (cols - 1), tw)
        bw = inner_w + px * 1.9; bh = step * (tall + (1 if title else 0)) + px * 0.7
        x0, y0 = place(item, bw, bh, self.W, self.H, (self.W - px * 0.6 - bw, round(self.px * 1.1) - self.px * 0.5)
                       if s == 1.0 else (self.W - px * 0.6 - bw, px * 0.6))
        fg = self.fg
        if item.get("text_color", "auto") not in ("auto", None, ""):
            from PIL import ImageColor
            fg = ImageColor.getrgb(item["text_color"])[:3] + (255,)
        if shown and rows and any(a > 0.002 for _, _, a in rows):
            box = bool(item.get("box", True))
            if box:
                self.d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=px * 0.5, fill=self._back(item.get("box_opacity", 0.47)))
            light = sum(fg[:3]) > 380
            kw = {} if box else dict(stroke_width=1, stroke_fill=(0, 0, 0, 255) if light else (255, 255, 255, 255))
            x, y = x0 + px * 0.6, y0 + px * 0.5
            if title:
                if ("title", title) in blocks:
                    blocks[("title", title)].draw(self.layer, x, y, fg, stroke=kw.get("stroke_width", 0), stroke_fill=kw.get("stroke_fill"))
                else:
                    self.d.text((x, y), title, fill=fg, font=f, **kw)
                y += step
            for g, gw, hs in zip(groups, widths, hgroups):
                yy = y
                for (n, c, a), hh in zip(g, hs):
                    if a >= 0.999:
                        self._swatch(self.d, x, yy, px, c, None if box else ((0, 0, 0) if light else (255, 255, 255)))
                        if n in blocks:
                            blocks[n].draw(self.layer, x + px * 1.5, yy, fg, stroke=kw.get("stroke_width", 0), stroke_fill=kw.get("stroke_fill"))
                        else:
                            self.d.text((x + px * 1.5, yy), n, fill=fg, font=f, **kw)
                    elif a > 0.002:  # fading: drawn on a layer of its own, then blended in
                        self._faded_row(x, yy, px, n, c, a, fg, f, box, light, kw, blocks.get(n))
                    yy += step * hh
                x += gw + gap
        self._record("legend", x0, y0, bw, bh, shown and bool(rows))

    @staticmethod
    def _swatch(d, x, y, px, colour, edge):
        """A legend row's square; a list of colours (a structure coloured by a measurement) as a piece of its ramp."""
        box = [x, y + px * 0.15, x + px * 0.95, y + px * 1.1]
        if isinstance(colour, list):
            n = len(colour); w = (box[2] - box[0]) / n
            for i, c in enumerate(colour):
                d.rectangle([x + i * w, box[1], x + (i + 1) * w, box[3]], fill=c)
            if edge is not None:
                d.rectangle(box, outline=edge)
            return
        d.rectangle(box, fill=colour, outline=edge)

    def _faded_row(self, x, y, px, name, colour, a, fg, f, box, light, kw, blk=None):
        from PIL import Image, ImageDraw
        X, Y = int(math.floor(x)) - 2, int(math.floor(y)) - 2; dx, dy = x - X, y - Y  # same sub-pixel place as a full row
        w = int(dx + px * 1.5 + (blk.width if blk is not None else self.d.textlength(name, font=f)) + px + 4); h = int(dy + px * 1.6 + 4)
        sub = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(sub)
        self._swatch(d, dx, dy, px, colour, None if box else ((0, 0, 0) if light else (255, 255, 255)))
        if blk is not None:  # (13.2: styled words or a font of its own stay so while the row fades)
            blk.draw(sub, dx + px * 1.5, dy, fg, stroke=kw.get("stroke_width", 0), stroke_fill=kw.get("stroke_fill"))
        else:
            d.text((dx + px * 1.5, dy), name, fill=fg, font=f, **kw)
        al = sub.getchannel("A").point(lambda v: int(round(v * a))); sub.putalpha(al)
        region = self.layer.crop((X, Y, X + w, Y + h)); self.layer.paste(Image.alpha_composite(region, sub), (X, Y))

    def colour_key(self, item, entries, shown, below=None):
        """PLAN-3.7 12: entries = [(title, lo, hi, colour_at(t) -> rgb 0..1, there)]: one bar per structure coloured by a
        measurement (there 0..1: how far its structure is in this part; its bar fades, then its place closes), its name and units above, its lowest and highest value under the ends. Its own place is under the
        legend (below: the legend's lower edge, when the legend is shown at its own place)."""
        entries = [(one_line(e[0]), *e[1:4], float(e[4]) if len(e) > 4 else 1.0) for e in entries]
        entries = [e for e in entries if e[4] > 0.002]
        s = _size(item); px = self.px * s; f = self._font_exact(px * 0.9); fs = self._font_exact(px * 0.8)
        if item.get("font"):  # 13.2: a font of its own
            from .fonts import face
            f, fs = face(item["font"], round(px * 0.9))[0], face(item["font"], round(px * 0.8))[0]
        bar_w, bar_h = px * 9.0, px * 0.7; step = px * 3.3
        tw = max([self.d.textlength(e[0], font=f) for e in entries] or [0])
        bw = max(bar_w, tw) + px * 1.2; bh = step * sum(min(1.0, 2.0 * e[4]) for e in entries) + px * 0.4
        x0, y0 = place(item, bw, bh, self.W, self.H, (self.W - px * 0.6 - bw, (below + px * 0.5) if below is not None else px * 0.6))
        if shown and entries:
            if item.get("box", True):
                self.d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=px * 0.5, fill=self._back(item.get("box_opacity", 0.47)))
            y = y0 + px * 0.3
            for title, lo, hi, at, there in entries:
                x = x0 + px * 0.6
                if there < 0.999:  # leaving or coming: first its picture, then its place
                    self._faded_key(x, y, px, title, lo, hi, at, max(0.0, 2.0 * there - 1.0), f, fs, bar_w, bar_h)
                    y += step * min(1.0, 2.0 * there); continue
                self._key_bar(self.d, x, y, px, title, lo, hi, at, f, fs, bar_w, bar_h); y += step
        self._record("colour_key", x0, y0, bw, bh, shown and bool(entries))

    def _faded_key(self, x, y, px, title, lo, hi, at, a, f, fs, bar_w, bar_h):
        from PIL import Image, ImageDraw
        if a <= 0.002:
            return
        X, Y = int(math.floor(x)) - 2, int(math.floor(y)) - 2
        w = int(max(bar_w, self.d.textlength(title, font=f)) + px + 6); h = int(px * 3.3 + 6)
        sub = Image.new("RGBA", (w, h), (0, 0, 0, 0)); self._key_bar(ImageDraw.Draw(sub), x - X, y - Y, px, title, lo, hi, at, f, fs, bar_w, bar_h)
        sub.putalpha(sub.getchannel("A").point(lambda v: int(round(v * a))))
        region = self.layer.crop((X, Y, X + w, Y + h)); self.layer.paste(Image.alpha_composite(region, sub), (X, Y))

    def _key_bar(self, d, x, y, px, title, lo, hi, at, f, fs, bar_w, bar_h):
        d.text((x, y), title, fill=self.fg, font=f)
        yb = y + px * 1.25; n = max(2, int(bar_w))
        for i in range(n):
            r, g, b = at(i / (n - 1))
            d.line([(x + bar_w * i / (n - 1), yb), (x + bar_w * i / (n - 1), yb + bar_h)],
                   fill=(int(r * 255), int(g * 255), int(b * 255), 255), width=max(1, int(math.ceil(bar_w / n)) + 1))
        lt, ht = _short(lo), _short(hi)
        d.text((x, yb + bar_h + px * 0.1), lt, fill=self.fg, font=fs)
        d.text((x + bar_w - d.textlength(ht, font=fs), yb + bar_h + px * 0.1), ht, fill=self.fg, font=fs)

    def axes(self, item, dirs, shown):
        """The orientation marker (3.6): dirs = {"x"|"y"|"z": (right, up, towards the viewer)} of the tomogram's axes as
        the camera sees them (unit vectors). Arrows from one origin, the nearest drawn last, each with its label."""
        import math as _m
        s = _size(item); px = self.px * s; L = px * 2.6; f = self._font_exact(px * 0.95)
        pad = px * 1.1; bw = bh = 2 * (L + pad)
        x0, y0 = place(item, bw, bh, self.W, self.H, (px * 1.2, self.H - bh - px * 1.2))
        cx, cy = x0 + bw / 2, y0 + bh / 2
        labels = item.get("labels") or {}
        if shown:
            fg = self.fg
            for ax in sorted(dirs, key=lambda a: dirs[a][2]):  # far ones first
                r, u, _ = dirs[ax]; col = AXIS_COLOURS[ax] + (255,)
                ex, ey = cx + r * L, cy - u * L; n = _m.hypot(ex - cx, ey - cy)
                w = max(2, round(px * 0.16))
                self.d.line([(cx, cy), (ex, ey)], fill=col, width=w)
                if n > px * 0.4:  # a head, unless it points straight at the viewer
                    ux, uy = (ex - cx) / n, (ey - cy) / n; hl = min(px * 0.7, n * 0.5); hw = hl * 0.55
                    bx, by = ex - ux * hl, ey - uy * hl
                    self.d.polygon([(ex + ux * w * 0.5, ey + uy * w * 0.5), (bx - uy * hw, by + ux * hw), (bx + uy * hw, by - ux * hw)], fill=col)
                text = str(labels.get(ax) or ax.upper())
                tw = self.d.textlength(text, font=f); k = 1.0 + (px * 0.7) / max(n, 1e-6)
                lx, ly = cx + (ex - cx) * k, cy + (ey - cy) * k
                if n < 1e-6:
                    lx, ly = cx + px * 0.5, cy - px * 0.5
                self.d.text((lx - tw / 2, ly - px * 0.55), text, fill=col, font=f,
                            stroke_width=max(1, round(px * 0.08)), stroke_fill=(0, 0, 0, 200) if fg[0] > 128 else (255, 255, 255, 220))
            self.d.ellipse([cx - px * 0.18, cy - px * 0.18, cx + px * 0.18, cy + px * 0.18], fill=self.fg)
        self._record("axes", x0, y0, bw, bh, shown)

    def scale_bar(self, item, length_px, text, shown, color=None, at=None, alpha=1.0):
        """A bar of length_px pixels with its label above. at: (x, y) centre of an on-slice bar's label instead of
        a flat bar (the bar itself is drawn in 3D). alpha < 1: while its length changes."""
        s = _size(item); px = round(self.px * s); f = self.font(px)
        if item.get("font"):  # 13.2: a font of its own
            from .fonts import face
            f = face(item["font"], px)[0]
        col = color or (self.fg if item.get("color", "auto") == "auto" else None)
        if col is None:
            from PIL import ImageColor
            col = ImageColor.getrgb(item["color"])[:3] + (255,)
        th = max(2, round(px * 0.35 * float(item.get("thickness", 1.0))))
        label = bool(item.get("label", True)) and bool(text)
        l, t, r, b = self.d.textbbox((0, 0), text or " ", font=f)
        if at is not None:  # label of a bar lying on the slice
            bw, bh = r, b; x0, y0 = at[0] - r / 2, at[1] - b - th
            if shown and label:
                self.d.text((x0, y0), text, fill=col, font=f, stroke_width=1, stroke_fill=(0, 0, 0, 255) if sum(col[:3]) > 380 else (255, 255, 255, 255))
            self._record("scale_bar", x0, y0, bw, bh, shown)
            return
        L = max(1.0, float(length_px or 0))
        bw = max(L, r); bh = th + ((b + px * 0.3) if label else 0)
        x0, y0 = place(item, bw, bh, self.W, self.H, (self.W - bw - px * 1.5, self.H - bh - px * 1.1))
        if shown and length_px and alpha > 0.002:
            from PIL import Image, ImageDraw
            sub = Image.new("RGBA", self.layer.size, (0, 0, 0, 0)) if alpha < 0.999 else None
            d = self.d if sub is None else ImageDraw.Draw(sub); bx = x0 + (bw - L) / 2; kw = {}
            if item.get("edge"):  # readable over structures and over the slice, light or dark
                ec = (0, 0, 0, 255) if sum(col[:3]) > 380 else (255, 255, 255, 255); e = max(1, round(px * 0.09))
                kw = dict(stroke_width=e, stroke_fill=ec)
                d.rectangle([bx - e, y0 + bh - th - e, bx + L + e, y0 + bh + e], fill=ec)
            if label:
                d.text((x0 + (bw - r) / 2, y0), text, fill=col, font=f, **kw)
            d.rectangle([bx, y0 + bh - th, bx + L, y0 + bh], fill=col)
            if sub is not None:
                sub.putalpha(sub.getchannel("A").point(lambda v: int(round(v * alpha)))); self.layer.alpha_composite(sub)
        self._record("scale_bar", x0, y0, bw, bh, shown and bool(length_px))
