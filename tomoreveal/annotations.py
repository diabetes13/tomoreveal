"""Arrows, pointers and text boxes (plan 3.5 phase 6).

spec["annotations"] is a list; each item:
  {"id", "kind": "arrow" | "text",
   arrows:  "anchor": {"xyz": [x, y, z] voxels, "structure": key or None, "component": int or None},
            "place": "3d" (default: the tip stays on the spot in the volume while the camera moves) | "2d" (the tip
                     stays at "tip2d": [fx, fy], fractions of the picture, whatever the camera does),
            "tail": {"angle": degrees on screen (0 = right, counter-clockwise), "length": fraction of the frame height},
            "label": {"text", "size", "side": "auto"}, "keep_outside": bool,
   text:    "text", "pos": {"x", "y", "anchor"} (fractions of the frame, as overlay items), "pin": anchor or None,
   both:    "style": {"shape", "color", "outline", "width", "head", "size", "box", "align", "bold", "opacity",
                      "fill": "#rrggbb" (box "fill": a box in this colour), "fill_opacity"},
            "more": [anchor, ...] (3.5): more things it points at; an arrow draws a line from its label to each, a text
                    box a thin leader line from the box to each (as in figure callouts),
            "show": {"parts": "all" | [part ids], "start": s or None, "end": s or None (seconds from the start of the
                     part), "fade": s, "appear": "fade" | "grow" | "pop"},
            "behind": "normal" | "faint" | "hide", "hide_when_hidden": bool, "visible": bool}
3.6 (R17): shapes drawn with the mouse, kinds "curve" (a curved arrow), "freehand" (an arrow along a stroke), "line",
"ellipse" and "rect": "points": [[fx, fy], ...] fractions of the picture as drawn (a curve: tail, bend, tip; ellipses
and rectangles: two corners), "place" "2d" | "3d" with "anchor" (as arrows): pinned, the shape is moved so that its
reference point (the tip; the middle of an ellipse or rectangle) stays on the anchor and keeps its shape on screen.
style "heads": "end" | "start" | "both" | "none". Any item may have "layer": "arrows" (default) | "labels" (which
separate transparent movie it goes into, 6.3), and show "appear": "draw" (drawn on over show["draw"] seconds).
An arrow's tip is pinned to a 3D point: each frame it is projected onto the picture; the tail keeps its angle and length
on screen. Everything is drawn with the overlays after the 3D picture, so it stays sharp at any zoom, and goes into
every movie format (opaque pixels in the transparent MOV).
"""
import copy
import math
import uuid

import numpy as np

SHAPES = (("Arrow", "arrow"), ("Thin arrow", "thin"), ("Pointer", "pointer"), ("Ring", "ring"), ("Bracket", "bracket"),
          ("Block arrow", "block"))  # (block: PLAN-3.7 13.1)
# PLAN-3.7 13.1 (R12), style keys with new names (fill, fill_opacity, outline and head already mean other things):
#   head_shape (arrows, lines, curves, freehand), shape_fill + shape_fill_opacity (ellipses, rectangles: the line is
#   "color" and "width" as before), outline_colour + outline_width (the edge of a block arrow or a filled body),
#   body "line" | "filled" (curved and freehand arrows). Missing keys: drawn exactly as before.
# PLAN-3.7 13.2 (R13), text style keys: font (family), italic, underline, strike, text_outline (colour) +
# text_outline_width, shadow, letter_spacing (em), line_spacing (x the size, 1.25 as before), padding, corner (x as
# before); "runs" beside "text" (and label["runs"]): styled pieces (textruns). None of them: drawn exactly as before.
TEXT_KEYS = ("font", "italic", "underline", "strike", "text_outline", "shadow", "letter_spacing", "line_spacing", "padding", "corner")
HEAD_SHAPES = (("triangle", "triangle"), ("open V", "open"), ("concave", "concave"), ("round dot", "dot"), ("bar", "bar"))
BODIES = (("line", "line"), ("filled body", "filled"))
SHAPE_FILL_OPACITY = 0.35
BOXES = (("dark box", "dark"), ("light box", "light"), ("coloured box", "fill"), ("outline", "outline"), ("no box", "none"))
PLACES = (("on the spot in 3D (moves with the camera)", "3d"), ("on the picture in 2D (stays put)", "2d"))
SUPERSAMPLE = 3  # arrows and boxes are drawn this many times larger and scaled down: smooth edges
APPEAR = (("fade in", "fade"), ("grow", "grow"), ("pop", "pop"), ("draw on", "draw"))
DRAWN = ("curve", "freehand", "line", "ellipse", "rect")  # 3.6: shapes drawn with the mouse
KINDS = ("arrow", "text") + DRAWN
HEADS = (("arrowhead at the end", "end"), ("arrowheads at both ends", "both"), ("arrowhead at the start", "start"),
         ("no arrowhead", "none"))
LAYERS = (("Arrows and text", "arrows"), ("Legend and scale bar", "labels"))  # separate transparent movies (6.3)
DRAW_ON = 1.0  # seconds for a shape to draw itself on ("draw on")
GROW = 0.4  # seconds for the shaft to draw from tail to tip


def new_id():
    return "a" + uuid.uuid4().hex[:7]


def new_arrow(xyz, structure=None, component=None, label="", parts="all"):
    return dict(id=new_id(), kind="arrow", visible=True,
                anchor=dict(xyz=[float(v) for v in xyz], structure=structure, component=None if component is None else int(component)),
                tail=dict(angle=135.0, length=0.12), label=dict(text=label, size=1.0, side="auto"), keep_outside=False,
                style=dict(shape="arrow", color="auto", outline=True, width=1.0, head=1.0, opacity=1.0, radius=0.03, label_box=True),
                show=dict(parts=parts, start=None, end=None, fade=0.4, appear="fade"), behind="normal", hide_when_hidden=True)


def new_text(text, x=0.72, y=0.18, parts="all", pin=None):
    return dict(id=new_id(), kind="text", visible=True, text=text, pos=dict(x=float(x), y=float(y), anchor="top-left"), pin=pin,
                style=dict(size=1.0, color="auto", box="dark", align="left", bold=False, opacity=1.0),
                show=dict(parts=parts, start=None, end=None, fade=0.4, appear="fade"), behind="normal", hide_when_hidden=True)


def new_drawn(kind, points, anchor=None, parts="all", heads=None):
    """A shape drawn with the mouse (3.6): points in fractions of the picture; anchor: pinned to that 3D spot."""
    if heads is None:
        heads = "end" if kind in ("curve", "freehand") else "none"
    return dict(id=new_id(), kind=kind, visible=True, points=[[round(float(x), 5), round(float(y), 5)] for x, y in points],
                place="3d" if anchor else "2d", anchor=anchor, label=dict(text="", size=1.0, side="auto"),
                style=dict(color="auto", outline=True, width=1.0, head=1.0, opacity=1.0, heads=heads),
                show=dict(parts=parts, start=None, end=None, fade=0.4, appear="fade"), behind="normal", hide_when_hidden=True)


def is_drawn(a):
    return a.get("kind") in DRAWN


def layer_of(a):
    return a.get("layer") if a.get("layer") in ("arrows", "labels") else "arrows"


def ref_point(a, points=None):
    """The point of a drawn shape that is pinned (its tip; the middle of an ellipse or rectangle), in its own units."""
    P = np.asarray(points if points is not None else a.get("points") or [[0.5, 0.5]], float)
    if a.get("kind") in ("ellipse", "rect") and len(P) >= 2:
        return (P[0] + P[1]) / 2
    return P[-1]


def pointers(a):
    """The extra anchors an item points at (3.5): [{"xyz", "structure", "component"}]."""
    return [m for m in (a.get("more") or []) if isinstance(m, dict) and m.get("xyz") is not None]


def add_pointer(a, xyz, structure=None, component=None):
    a.setdefault("more", []).append(dict(xyz=[float(v) for v in xyz], structure=structure,
                                         component=None if component is None else int(component)))
    return a


def items(spec):
    return [a for a in (spec.get("annotations") or []) if isinstance(a, dict) and a.get("kind") in KINDS
            and (a.get("kind") not in DRAWN or len(a.get("points") or []) >= 2)]


def find(spec, aid):
    return next((a for a in items(spec) if a.get("id") == aid), None)


def duplicate(spec, aid):
    a = find(spec, aid)
    if a is None:
        return None
    b = copy.deepcopy(a); b["id"] = new_id(); b.pop("lock", None)  # (a copy can be changed)
    if b["kind"] == "text":
        b["pos"]["x"] = min(0.97, b["pos"]["x"] + 0.03); b["pos"]["y"] = min(0.97, b["pos"]["y"] + 0.03)
    elif b["kind"] in DRAWN:
        b["points"] = [[min(0.99, x + 0.03), min(0.99, y + 0.03)] for x, y in b["points"]]
    else:
        b["tail"]["angle"] = (b["tail"]["angle"] + 15) % 360
    spec.setdefault("annotations", []).append(b)
    return b


def shown_in(a, pid):
    parts = (a.get("show") or {}).get("parts", "all")
    return parts == "all" or (isinstance(parts, list) and pid in parts)


# ---------------------------------------------------------------------------------------------------------------
# timing: done per frame when the plan is built (frames get "ann": {id: [opacity, grown, tail angle or None]})
# ---------------------------------------------------------------------------------------------------------------
def _ramp(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def project(fr, pose, P, aspect):
    """(fx, fy, in front) of a 3D point for a frame's camera pose (the same camera the renderer sets up)."""
    from .camera import project as _project
    return _project(fr, pose, P, aspect)


def show_times(a):
    """(start, end) in seconds into the part (the clock "tp" of the frames); end None: to the end of the part."""
    sh = a.get("show") or {}
    return (float(sh["start"]) if sh.get("start") is not None else 0.0), (float(sh["end"]) if sh.get("end") is not None else None)


def shown_at(a, f):
    """Whether a frame lies in the time of an annotation (its fades and the edge of the picture aside). Without an end
    time it shows to the end of the part, its pauses included; never in transitions and cards, nor after the flight back
    from a close-up (frames there have no "tp")."""
    t = f.get("tp")
    if t is None or (f.get("card") and f.get("clip_t") is None) or not shown_in(a, f.get("part")):  # (15: on clips too)
        return False
    s0, s1 = show_times(a)
    return s0 - 1e-9 <= t and (s1 is None or t <= s1 + 1e-9)  # (times moved by a split are not rounded)


def plan_annotations(spec, ds, frames, segments, fr, fps, aspect):
    """Opacity, growth and (for "keep outside") the tail angle of every annotation in every frame."""
    anns = [a for a in items(spec) if a.get("visible", True)]
    if not anns:
        return
    from .frame_passes import taken_back
    for frs, stayed in [(frames, None)] + taken_back(frames):  # (the frames a dissolve blends away: on their own)
        by = {}
        for j, f in enumerate(frs):
            by.setdefault(f.get("part"), []).append(j)
        tips = {a["id"]: _plan_one(a, frs, ds, fr, fps, aspect, by) for a in anns}
        _keep_apart(anns, frs, tips, spec, fps, aspect, stayed)


def _plan_one(a, frames, ds, fr, fps, aspect, by=None):
    """One annotation in a run of frames that follow each other. by: {part id: its frames' numbers}. Its tip is worked out
    only where it can show, and as far around that as its fade reaches (25 Dec 2026: in every frame of the movie, and with a
    label on every structure the window stood still for seconds after each change)."""
    sh = a.get("show") or {}; fade = max(0.0, float(sh.get("fade", 0.4) or 0)); how = sh.get("appear", "fade")
    alpha = np.zeros(len(frames)); grown = np.ones(len(frames)); angle = [None] * len(frames)
    s0, s1 = show_times(a)
    parts = (a.get("show") or {}).get("parts", "all"); near = np.zeros(len(frames), bool)
    for j in range(len(frames)) if by is None or not isinstance(parts, list) else sorted(j for p in set(parts) for j in by.get(p, ())):
        f = frames[j]
        if not shown_at(a, f):
            continue
        t = f["tp"]; near[j] = True
        ain = 1.0 if how == "pop" or fade <= 0 else _ramp((t - s0) / fade)
        if how in ("grow", "draw"):
            grown[j] = _ramp((t - s0) / (GROW if how == "grow" else max(0.05, float(sh.get("draw", DRAW_ON) or DRAW_ON))))
            ain = 1.0
        aout = 1.0 if fade <= 0 or s1 is None else _ramp((s1 - t) / fade)
        alpha[j] = min(ain, aout)
    anchor = anchor_xyz(a); tips = None
    if anchor is not None:  # fade out (over the fade time) while the point is outside the picture
        ad = (a.get("pin") or {}) if a["kind"] == "text" else a.get("anchor")
        nf = max(1, int(round(fade * fps))); at = np.flatnonzero(near); near[:] = False
        for i in np.split(at, np.flatnonzero(np.diff(at) > 1) + 1) if len(at) else ():
            near[max(0, i[0] - nf):i[-1] + nf + 1] = True
        tips = [project(fr, f["pose"], _moved(ds, f, ad, anchor), aspect) if q else None for f, q in zip(frames, near)]
        on = np.array([p is None or (p[2] and -0.02 <= p[0] <= 1.02 and -0.02 <= p[1] <= 1.02) for p in tips], bool)
        if not on.all():
            alpha *= np.clip(frames_from_off(on) / nf, 0, 1)
        if a["kind"] == "arrow" and a.get("keep_outside") and a["anchor"].get("structure") is not None:
            centre = _object_centre(ds, a["anchor"])
            if centre is not None:  # point the tail away from the object's middle, smoothed over time
                raw = []
                for f in frames:
                    tip = project(fr, f["pose"], anchor, aspect); c = project(fr, f["pose"], centre, aspect)
                    dx, dy = tip[0] - c[0], -(tip[1] - c[1])
                    raw.append(math.atan2(dy, dx) if (dx * dx + dy * dy) > 1e-8 else None)
                angle = _smooth_angles(raw, int(round(0.5 * fps)))
    for j in range(len(frames)):
        if alpha[j] > 0.002:
            frames[j].setdefault("ann", {})[a["id"]] = [round(float(alpha[j]), 3), round(float(grown[j]), 3),
                                                        None if angle[j] is None else round(angle[j], 2)]
    return tips


APART_H = 1080      # the picture height the words are measured at for this
APART_TIME = 0.35   # seconds a label takes to make room for another, and to come back


def _words(a, aspect):
    """(width, height, top offset) of an item's words in a picture APART_H high; None without any."""
    from .render import get_font
    H = APART_H; px = max(10, round(H * 0.024)); st = a.get("style") or {}
    if a["kind"] == "text":
        text = str(a.get("text") or "")
        if not text:
            return None
        size = float(st.get("size", 1.0)); fp = max(9, round(px * 1.15 * size))
        if rich(st, a.get("runs")):
            blk = block_of(text, a.get("runs"), st, fp, bold=bool(st.get("bold"))); pad = px * 0.5 * float(st.get("padding") or 1.0)
            return blk.width + 2 * pad, blk.height + 1.6 * pad, 0
        f = get_font(fp, bool(st.get("bold"))); lines = text.splitlines() or [text]
        return max(f.getlength(x) for x in lines) + px, round(px * 1.15 * size * 1.25) * len(lines) + 0.8 * px, 0
    lab = a.get("label") or {}
    if not lab.get("text"):
        return None
    fp = max(9, round(px * float(lab.get("size", 1.0))))
    if rich(st, lab.get("runs")):
        blk = block_of(lab["text"], lab.get("runs"), st, fp); return blk.width, blk.height, 0
    l, t, r, b = get_font(fp).getbbox(lab["text"]); return r - l, b - t, t


def _words_at(a, tip, ang, words, W, H, px):
    """(x, y) where an arrow's label or a text box stands before it makes room for others."""
    tw, th, tp = words
    if a["kind"] == "text":
        if tip is not None:
            x, y = tip[0] + px * 0.6, tip[1] - th / 2
        else:
            from .overlays import place
            pos = a.get("pos") or {}
            x, y = place(dict(x=pos.get("x", 0.72), y=pos.get("y", 0.18), anchor=pos.get("anchor", "top-left")), tw, th, W, H, (W * 0.72, H * 0.18))
        return min(max(0, x), W - tw), min(max(0, y), H - th)
    t = a.get("tail") or {}; angle = math.radians(float(ang if ang is not None else t.get("angle", 135))); L = float(t.get("length", 0.12)) * H
    tail = (tip[0] + math.cos(angle) * L, tip[1] - math.sin(angle) * L); gap = px * 0.35
    x = tail[0] + (gap if math.cos(angle) >= 0 else -gap - tw); y = tail[1] - th / 2 - tp
    x = min(max(2, x), W - tw - 2); y = min(max(2, y), H - th - 2)
    if x <= tip[0] <= x + tw and y <= tip[1] <= y + th:  # clamping would cover the tip: the other side
        x = tail[0] - gap - tw if math.cos(angle) >= 0 else tail[0] + gap; x = min(max(2, x), W - tw - 2)
    return x, y


def _keep_apart(anns, frames, tips, spec, fps, aspect, stayed=None):
    """Labels that come close make room for each other: how far each is moved down, worked out for the whole run of frames
    and eased, as the 4th number of its entry in "ann" (a share of the picture's height). 25 Dec 2026: it was decided
    frame by frame, and a label jumped by its whole height when two of them met."""
    if stayed is not None:  # (the pictures a dissolve took back: as in the last one that stayed)
        for f in frames:
            for k, v in (f.get("ann") or {}).items():
                last = (stayed.get("ann") or {}).get(k)
                if last is not None and len(last) > 3 and len(v) == 3:
                    v.append(last[3])
        return
    many = [j for j, f in enumerate(frames) if len(f.get("ann") or ()) > 1]
    if not many:
        return
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    H = APART_H; W = H * aspect; px = max(10, round(H * 0.024)); size = {}; done = []; n = len(frames); w = max(1, int(round(APART_TIME * fps / 2)))
    for a in anns:
        if a["kind"] in DRAWN:
            continue
        if a["id"] not in size:
            size[a["id"]] = _words(a, aspect)
        ws = size[a["id"]]; mine = [j for j in range(n) if a["id"] in (frames[j].get("ann") or ())]
        if ws is None or not mine:
            continue
        pos = np.full((n, 2), np.nan); need = np.zeros(n); push = np.zeros(n)
        for j in mine:
            t = None if tips.get(a["id"]) is None else (tips[a["id"]][j][0] * W, tips[a["id"]][j][1] * H)
            if t is None and a["kind"] == "arrow":
                t = (float(a["tip2d"][0]) * W, float(a["tip2d"][1]) * H) if a.get("tip2d") else (0.0, 0.0)
            pos[j] = _words_at(a, t, frames[j]["ann"][a["id"]][2], ws, W, H, px)
        placed = {j: [(q[j, 0], q[j, 1], q[j, 0] + bw, q[j, 1] + bh) for q, bw, bh in done if q[j, 0] == q[j, 0]] for j in mine}
        for _ in range(6):  # (moved further than it had to at a moment, it may meet the next one below)
            more = False
            for j in mine:
                if placed[j]:
                    y = pos[j, 1] + push[j]; dy = _apart(pos[j, 0], y, ws[0], ws[1] + ws[2], placed[j], H)[1] - y
                    if dy > 0.05:
                        need[j] = push[j] + dy; more = True
            if not more:
                break
            for run in np.split(np.array(mine), np.flatnonzero(np.diff(mine) > 1) + 1):  # (each time it is shown)
                if need[run].any():  # as much as is needed at every moment, and gently there and back
                    v = maximum_filter1d(np.pad(need[run], 4 * w, mode="edge"), 4 * w + 1)
                    v = uniform_filter1d(uniform_filter1d(v, 2 * w + 1), 2 * w + 1)[4 * w:-4 * w]
                    push[run] = np.minimum(v, np.maximum(0.0, H - ws[1] - ws[2] - 2 - pos[run, 1]))
        for j in mine:
            if push[j] > 0.05:
                pos[j, 1] += push[j]; frames[j]["ann"][a["id"]].append(round(float(push[j]) / H, 5))
        done.append((pos, ws[0], ws[1] + ws[2]))


def frames_from_off(on):
    """For each frame, how many frames away the nearest frame is where the point is off the picture (0 there). At least
    one frame must be off."""
    from scipy.ndimage import distance_transform_edt
    return np.rint(distance_transform_edt(np.asarray(on, bool))).astype(int)


def _object_centre(ds, anchor):
    try:
        k = anchor["structure"]; c = anchor.get("component")
        lo, hi = ds.target_box({"class": k, "component": c} if c is not None else {"class": k}, pad=False)
        return (np.asarray(lo) + np.asarray(hi)) / 2
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _smooth_angles(raw, w):
    vals = [r for r in raw if r is not None]
    if not vals:
        return [None] * len(raw)
    filled, last = [], vals[0]
    for r in raw:
        last = r if r is not None else last; filled.append(last)
    un = np.unwrap(np.array(filled)); k = max(1, w)
    sm = np.convolve(np.pad(un, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="valid")
    return [math.degrees(v) % 360 for v in sm]


# ---------------------------------------------------------------------------------------------------------------
# drawing (called by Renderer.annotate, after the 3D picture, before the frame leaves the renderer)
# ---------------------------------------------------------------------------------------------------------------
def _colour(c, dark):
    from .common import hex2rgb
    if c in (None, "auto"):
        return (255, 255, 255) if dark else (20, 20, 20)
    return tuple(int(round(255 * v)) for v in hex2rgb(c))


def _moved(ds, s, anc, xyz):
    """Where a pinned point is in frame s: with its object, also while the objects of its structure move apart (11.5)."""
    from .objects import moved_point, object_centres
    from .objects import moves_in
    key = (anc or {}).get("structure"); cid = (anc or {}).get("component")
    mine = [m for m in moves_in(s) if any(k == key and c in (None, cid) for k, c in m.get("items") or [])]
    om = mine[-1] if mine else {}; ex = om.get("ex")  # (the newest move of this object, also one that ended and is held)
    if ex is not None and xyz is not None and cid is not None:
        oc = object_centres(ds, ds.id_of(key)).get(int(cid)) if ds.id_of(key) is not None else None
        if oc is not None:
            return [float(v) for v in np.asarray(xyz, float) + (oc - np.asarray(om["c"], float)) * float(ex["a"]) * float(ex.get("far", 1.0))]
    return moved_point(s, anc, xyz)


def _still_there(s, key, cid, cuts, at, shape):
    """0..1: how much of the spot `at` (where it stands, before any move) this part leaves: hidden or see-through in this
    part, peeled away, taken away by a cut. (A structure that is only faint is still pointed at.)"""
    w = min(1.0, (1.0 - float((s.get("vis") or {}).get(key, 0.0))) / 0.25) * min(1.0, float((s.get("pop") or {}).get(key, 1.0)) / 0.1)
    from .objects import moves_in
    for om in moves_in(s):
        if om.get("fade") and any(k == key and c in (None, cid) for k, c in om.get("items") or []):
            w *= 1.0 - float(om["fade"])
    if cuts:
        from .cuts import applies, kept_distance
        if any(applies(c, key) and float(kept_distance(c, *at, shape)) < -1.0 for c in cuts):
            return 0.0
    return min(1.0, max(0.0, w))


def _visible_here(a, s, spec, ds, xyz, anc=None, cuts=(), at=None):
    """0..1: hidden while its structure is switched off or fully see-through, cut away by the reveal or the clip box, or
    faded or hidden in a close-up (look.closeup_factor: the others, and this structure's own setting in the close-up).
    Glass is not hiding: the opacity they draw with is not asked. cuts: those of this frame; at: the point before it
    moved with its object (24 Dec 2026: an arrow stayed, pointing at a structure hidden, peeled or cut away)."""
    if not a.get("hide_when_hidden", True) or xyz is None:
        return 1.0
    from .look import closeup_factor
    from .storyboard import class_spec, clip_box
    if anc is None:
        anc = (a.get("pin") or {}) if a["kind"] == "text" else a.get("anchor")
    key = (anc or {}).get("structure")
    x, y, z = xyz
    cb = clip_box(spec, ds.shape)
    if cb and not (cb[0][0] - 1 <= x <= cb[1][0] + 1 and cb[0][1] - 1 <= y <= cb[1][1] + 1 and cb[0][2] - 1 <= z <= cb[1][2] + 1):
        return 0.0
    if key is None:
        return 1.0
    k = ds.id_of(key)
    c = class_spec(spec, ds, k) if k is not None else {}
    if k is None or not c.get("show", True) or float(c.get("opacity", 1.0)) <= 0 or float(spec.get("style", {}).get("structures_opacity", 1.0)) <= 0:
        return 0.0
    cut = s.get("cut") or ("above" if s.get("reveal") else "none")
    if s.get("ax") in ("x", "y"):  # PLAN-3.7 10.2: revealed along X or Y
        z, kk = (x if s["ax"] == "x" else y), float(s["ak"])
    elif s.get("ax") == "any" and s.get("an") is not None:  # (10.2.5: along any angle, measured from the middle)
        n = np.asarray(s["an"], float); n = n / (np.linalg.norm(n) or 1.0)
        z, kk = float((np.asarray(xyz, float) - (np.array(ds.shape[::-1], float) - 1) / 2) @ n), float(s["ak"])
    else:
        kk = float(s["k"])
    if not s.get("reveal") or (cut == "above" and z < kk + 0.5):
        return 0.0  # not yet revealed: the cutting plane has not passed it
    cid = (anc or {}).get("component")
    return closeup_factor(s, key, cid) * _still_there(s, key, cid, cuts, xyz if at is None else at, ds.shape)


def is_2d(a):
    """Placed on the picture (stays put whatever the camera does): 2D arrows and drawn shapes not pinned to anything."""
    if a.get("kind") in DRAWN:
        return a.get("place") != "3d" or not (a.get("anchor") or {}).get("xyz")
    return a.get("kind") == "arrow" and a.get("place") == "2d" and a.get("tip2d") is not None


def anchor_xyz(a):
    """The 3D point an item is pinned to (None: a free text box, or an arrow or shape placed on the picture)."""
    if a.get("kind") == "arrow" or a.get("kind") in DRAWN:
        return None if is_2d(a) else (a.get("anchor") or {}).get("xyz")
    return (a.get("pin") or {}).get("xyz")


class _Draw:
    """Shapes go to a layer SUPERSAMPLE times larger (scaled down afterwards, so edges are smooth); text goes to a
    layer of its own (PIL already smooths text), drawn over the shapes."""
    def __init__(self, size):
        from PIL import Image, ImageDraw
        W, H = size; self.S = S = SUPERSAMPLE; self.size = size
        self.hi = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0)); self.g = ImageDraw.Draw(self.hi)
        self.tl = Image.new("RGBA", (W, H), (0, 0, 0, 0)); self.t = ImageDraw.Draw(self.tl)

    def _p(self, pts):
        S = self.S
        return [(float(x) * S, float(y) * S) for x, y in pts]

    def _w(self, width):
        return max(1, int(round(float(width) * self.S)))

    def line(self, pts, fill=None, width=1, joint=None):
        self.g.line(self._p(pts), fill=fill, width=self._w(width), joint=joint)

    def polygon(self, pts, fill=None, outline=None, width=1):
        self.g.polygon(self._p(pts), fill=fill, outline=outline, width=self._w(width) if outline else 1)

    def ellipse(self, box, fill=None, outline=None, width=0):
        self.g.ellipse([float(v) * self.S for v in box], fill=fill, outline=outline, width=self._w(width) if width else 0)

    def rounded_rectangle(self, box, radius=0, fill=None, outline=None, width=0):
        self.g.rounded_rectangle([float(v) * self.S for v in box], radius=float(radius) * self.S, fill=fill, outline=outline,
                                 width=self._w(width) if width else 0)

    def text(self, *a, **kw):
        return self.t.text(*a, **kw)

    def textbbox(self, *a, **kw):
        return self.t.textbbox(*a, **kw)

    def textlength(self, *a, **kw):
        return self.t.textlength(*a, **kw)

    def onto(self, layer):
        """Scale the shapes down (only the part that has any), then put shapes and text over the layer."""
        from PIL import Image
        W, H = self.size; S = self.S; bb = self.hi.getbbox()
        out = layer.copy()
        if bb:
            x0, y0 = bb[0] // S, bb[1] // S; x1, y1 = min(W, -(-bb[2] // S)), min(H, -(-bb[3] // S))
            part = self.hi.crop((x0 * S, y0 * S, x1 * S, y1 * S)).resize((x1 - x0, y1 - y0), Image.LANCZOS)
            sm = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sm.paste(part, (x0, y0))
            out = Image.alpha_composite(out, sm)
        out = Image.alpha_composite(out, self.tl)
        layer.paste(out)


def draw(layer, P, ren, s, spec, size, zbuf=None, only=None):
    """Draw the annotations visible in frame s onto the PIL layer; their boxes go into P.rects as "ann:<id>" (whole
    item), "anntip:<id>" (an arrow's tip), "anntail:<id>" (its tail / label) and "anncurve:<id>" (a curve's bend).
    only: draw the items of that layer only ("arrows" / "labels", for separate layer movies)."""
    vis = s.get("ann") or {}
    if not vis:
        return
    W, H = size; d = _Draw(size); ds = ren.ds; dark = P.dark; px = P.px
    try:
        _draw_all(d, P, ren, s, spec, W, H, ds, dark, px, vis, zbuf, only)
    finally:
        d.onto(layer)


SIGHT_R = 0.022     # of the picture's height: the size of the area round a tip that is looked at
SIGHT_NEAR = 0.012  # ... and how much nearer than the tip a surface must be to hide it (its own roughness does not)
SIGHT = (0.15, 0.6)  # the share of the area in sight at which a label begins to show, and shows in full


def _in_sight(ren, zbuf, xyz, tip, W, H):
    """0..1: how much a point is in sight, from the share of a small area round it that nothing stands in front of. (25 Dec
    2026: one pixel decided it, and labels on turning structures blinked, 13 times in 81 frames on the user's adhesin.)"""
    r = max(2, int(round(SIGHT_R * H))); cx, cy = int(round(tip[0])), int(round(H - tip[1]))  # (rows from the bottom here)
    x0, x1, y0, y1 = max(0, cx - r), min(zbuf.shape[1], cx + r + 1), max(0, cy - r), min(zbuf.shape[0], cy + r + 1)
    if x0 >= x1 or y0 >= y1:
        return 1.0
    cam = ren.pl.renderer.GetActiveCamera(); near, far = cam.GetClippingRange(); d = np.asarray(cam.GetDirectionOfProjection(), float)
    dist = float((np.asarray(xyz, float) - np.asarray(cam.GetPosition(), float)) @ d); z = np.asarray(zbuf[y0:y1, x0:x1], float)
    if cam.GetParallelProjection():
        eye = near + z * (far - near); high = 2.0 * float(cam.GetParallelScale())
    else:
        eye = near * far / np.maximum(far - z * (far - near), 1e-9); high = 2.0 * dist * math.tan(math.radians(cam.GetViewAngle() / 2))
    yy, xx = np.mgrid[y0:y1, x0:x1]; inside = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    share = float((eye[inside] >= dist - SIGHT_NEAR * high).mean()) if inside.any() else 1.0
    q = min(1.0, max(0.0, (share - SIGHT[0]) / (SIGHT[1] - SIGHT[0]))); return q * q * (3 - 2 * q)


SIGHT_TIME = 0.2  # seconds: how gently a label follows its tip going out of sight and coming back


def _calm(ren, aid, seen):
    """`seen` following on from the frame before in a run of frames (a movie, playback: `Renderer.in_run`): something
    thin that sweeps past the tip does not make the label blink. A picture on its own shows it as it is."""
    now = getattr(ren, "clock", None)
    if now is None or not getattr(ren, "in_run", False):
        return seen
    kept = ren.__dict__.setdefault("_sight", {}); at, value, before = kept.get(aid) or (None, 0.0, None)
    if at is not None and now != at:  # (drawn twice at one moment, a dissolve: both follow on from the frame before)
        before = (at, value)
    if before is not None and 0.0 < now - before[0] <= 0.25:
        seen = before[1] + (seen - before[1]) * (1.0 - math.exp(-(now - before[0]) / SIGHT_TIME))
    kept[aid] = (now, seen, before)
    return seen


def _draw_all(d, P, ren, s, spec, W, H, ds, dark, px, vis, zbuf, only=None):
    placed = []  # label boxes already drawn (to keep labels apart)
    # (in a small picture the words are larger than their share, overlays.Painter: then they are parted where they are)
    planned = P.px <= 1.05 * 0.024 * H and not any(a["id"] in vis and is_drawn(a) and (a.get("label") or {}).get("text") for a in items(spec))  # (_keep_apart)
    for a in items(spec):
        if a["id"] not in vis or not a.get("visible", True) or (only is not None and layer_of(a) != only):
            continue
        v = vis[a["id"]]; alpha, grown, ang = v[:3]  # v[3]: how far it is moved down (_keep_apart; None: not worked out)
        down = 0.0 if planned and len(v) < 4 else None if not planned or v[3] is None else float(v[3]) * H
        st = a.get("style") or {}
        alpha *= float(st.get("opacity", 1.0))
        anc = anchor_xyz(a)
        if anc is not None:  # PLAN-3.7 11.3: pinned to an object that turns: the point turns with it
            at = anc; anc = _moved(ds, s, (a.get("pin") or {}) if a["kind"] == "text" else a.get("anchor"), anc)
        tip = (float(a["tip2d"][0]) * W, float(a["tip2d"][1]) * H) if is_2d(a) and a["kind"] == "arrow" else None
        if anc is not None:
            (fx, fy), front = ren._project(anc)
            if not front:
                continue
            tip = (fx * W, fy * H)
            alpha *= _visible_here(a, s, spec, ds, anc, cuts=getattr(ren, "_cuts_now", None) or (), at=at)
            if zbuf is not None and a.get("behind", "normal") != "normal":
                seen = _calm(ren, a["id"], _in_sight(ren, zbuf, anc, tip, W, H)); alpha *= seen + (1.0 - seen) * (0.5 if a["behind"] == "faint" else 0.0)
        if alpha <= 0.002:
            continue
        col = _colour(st.get("color"), dark); A = int(round(255 * min(1.0, alpha)))
        outline = (0, 0, 0, int(A * 0.7)) if sum(col) > 380 else (255, 255, 255, int(A * 0.7))
        extra = []  # more things it points at: (index, screen point, opacity)
        for j, m in enumerate(pointers(a)):
            mxyz = _moved(ds, s, m, m["xyz"])
            (mx, my), front = ren._project(mxyz)
            aj = _visible_here(a, s, spec, ds, mxyz, m, cuts=getattr(ren, "_cuts_now", None) or (), at=m["xyz"]) if front else 0.0
            if front and -0.02 <= mx <= 1.02 and -0.02 <= my <= 1.02 and aj > 0.002:
                extra.append((j, (mx * W, my * H), aj))
        if a["kind"] in DRAWN:
            box = _drawn(d, a, tip, grown, W, H, px, col, A, outline, st, P, placed)
        elif a["kind"] == "arrow" and tip is not None:
            box = _arrow(d, a, tip, ang, grown, W, H, px, col, A, outline, st, P, placed, extra, down)
        else:
            box = _text(d, a, tip, W, H, px, col, A, st, P, placed, dark, extra, outline, down)
        if box is not None:
            P.rects[f"ann:{a['id']}"] = dict(box=box, shown=True)


def _line(d, a, b, width, fill, outline, ow):
    """A line with round ends (and a thin outline around it)."""
    for col, wd in ((outline, width + 2 * ow), (fill, width)) if outline else ((fill, width),):
        d.line([a, b], fill=col, width=wd); r = wd / 2
        for c in (a, b):
            d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=col)


def _solid_arrow(d, tail, tip, w, hl, hw, fill, oc, ow):
    """The whole arrow as one shape, so its outline runs round it without seams where the head meets the shaft."""
    pts = _arrow_shape(tail, tip, w, hl, hw)
    if oc:
        d.line(pts + [pts[0], pts[1]], fill=oc, width=2 * ow, joint="curve")
    d.polygon(pts, fill=fill)


def _arrow_shape(tail, tip, w, hl, hw):
    """One outline of a whole arrow: a shaft with a round end, and a head swept back a little at its wings."""
    L = max(1e-6, math.hypot(tip[0] - tail[0], tip[1] - tail[1])); ux, uy = (tip[0] - tail[0]) / L, (tip[1] - tail[1]) / L
    nx, ny = -uy, ux; a = w / 2; hl = min(hl, L * 0.9)
    neck = (tip[0] - ux * hl * 0.72, tip[1] - uy * hl * 0.72)  # where the shaft meets the head (the notch)
    wing = (tip[0] - ux * hl, tip[1] - uy * hl)
    pts = [tip, (wing[0] + nx * hw, wing[1] + ny * hw), (neck[0] + nx * a, neck[1] + ny * a)]
    for i in range(9):  # the round end of the shaft, from one side round the back to the other
        f = math.pi * i / 8
        pts.append((tail[0] + a * (nx * math.cos(f) - ux * math.sin(f)), tail[1] + a * (ny * math.cos(f) - uy * math.sin(f))))
    pts += [(neck[0] - nx * a, neck[1] - ny * a), (wing[0] - nx * hw, wing[1] - ny * hw)]
    return pts


def _head(d, shape, tail, tip, grown, w, hl, hw, fill, oc, ow):
    """A shaft from tail to tip (drawn to `grown` of its length) and its head."""
    if shape == "arrow" and grown >= 0.999:
        return _solid_arrow(d, tail, tip, w, hl, hw, fill, oc, ow)
    L = max(1e-6, math.hypot(tip[0] - tail[0], tip[1] - tail[1])); ux, uy = (tip[0] - tail[0]) / L, (tip[1] - tail[1]) / L
    end = (tail[0] + (tip[0] - tail[0]) * grown, tail[1] + (tip[1] - tail[1]) * grown)
    stop = (end[0] - ux * hl * 0.8, end[1] - uy * hl * 0.8) if shape in ("arrow", "thin") and grown >= 0.999 else end
    lw = max(1.0, w * (0.45 if shape == "thin" else 1.0))
    _line(d, tail, stop, lw, fill, oc, ow)
    if grown < 0.999:
        return
    if shape == "arrow":
        headp = [tip, (tip[0] - ux * hl - uy * hw, tip[1] - uy * hl + ux * hw), (tip[0] - ux * hl + uy * hw, tip[1] - uy * hl - ux * hw)]
        if oc:
            d.polygon(headp, fill=fill, outline=oc, width=int(round(ow)))
        else:
            d.polygon(headp, fill=fill)
    elif shape == "thin":
        for sgn in (1, -1):
            _line(d, tip, (tip[0] - ux * hl + sgn * uy * hw, tip[1] - uy * hl - sgn * ux * hw), lw, fill, oc, ow * 0.6)
    else:  # pointer (and the extra lines of rings and brackets): a dot at the tip
        r = max(2.5, w * 1.6)
        d.ellipse([tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r], fill=fill, outline=oc, width=int(round(ow)) if oc else 0)


def _extra(d, st, shape, hk, tail, q, grown, w, hl, hw, fill, oc, ow, outline, A):
    """2026-12-15: a line to one more thing the arrow points at, in the arrow's own shape: a block arrow, another
    arrowhead (head_shape) or, as before, the plain shaft and head (rings and brackets: a dot)."""
    if shape == "block":
        end = (tail[0] + (q[0] - tail[0]) * grown, tail[1] + (q[1] - tail[1]) * grown)
        e, ew = _edge(st, outline, A, w); pts = _block_arrow(tail, end, w, hl, hw)
        if e is not None:
            d.line(pts + [pts[0], pts[1]], fill=e, width=2 * ew, joint="curve")
        d.polygon(pts, fill=fill)
        return
    if shape in ("arrow", "thin") and hk != "triangle":
        L = max(1e-6, math.hypot(q[0] - tail[0], q[1] - tail[1])); ux, uy = (q[0] - tail[0]) / L, (q[1] - tail[1]) / L
        end = (tail[0] + (q[0] - tail[0]) * grown, tail[1] + (q[1] - tail[1]) * grown)
        back = _head_back(hk, hl) if grown >= 0.999 else 0.0; lw = max(1.0, w * (0.45 if shape == "thin" else 1.0))
        _line(d, tail, (end[0] - ux * back, end[1] - uy * back), lw, fill, oc, ow)
        if grown >= 0.999:
            _mark(d, hk, q, (ux, uy), hl, hw, lw, fill, oc, ow)
        return
    _head(d, shape if shape in ("arrow", "thin", "pointer") else "pointer", tail, q, grown, w, hl, hw, fill, oc, ow)


def _edge(st, outline, A, w):
    """13.1: (colour, width) of the edge round a block arrow or a filled body: its own, or the usual thin outline."""
    oc = st.get("outline_colour")
    if oc in (None, "auto"):
        return (outline if st.get("outline", True) else None), (max(1.0, w * 0.45) * float(st.get("outline_width") or 1.0))
    if oc == "none":
        return None, 0
    from .common import hex2rgb
    return tuple(int(round(255 * v)) for v in hex2rgb(oc)) + (A,), max(1.0, w * 0.45) * float(st.get("outline_width") or 1.0)


def _mark(d, kind, tip, u, hl, hw, w, fill, oc, ow):
    """13.1: an arrowhead other than the triangle at tip, pointing along u: open V, concave, round dot or bar."""
    ux, uy = u; nx, ny = -uy, ux
    if kind == "open":
        for sg in (1, -1):
            _line(d, tip, (tip[0] - ux * hl + sg * nx * hw, tip[1] - uy * hl + sg * ny * hw), w, fill, oc, ow * 0.6)
    elif kind == "concave":
        back = (tip[0] - ux * hl * 0.55, tip[1] - uy * hl * 0.55)
        pts = [tuple(tip), (tip[0] - ux * hl * 1.15 + nx * hw, tip[1] - uy * hl * 1.15 + ny * hw), back,
               (tip[0] - ux * hl * 1.15 - nx * hw, tip[1] - uy * hl * 1.15 - ny * hw)]
        d.polygon(pts, fill=fill, outline=oc, width=int(round(ow)) if oc else 1)
    elif kind == "dot":
        r = max(2.5, hw * 0.75)
        d.ellipse([tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r], fill=fill, outline=oc, width=int(round(ow)) if oc else 0)
    elif kind == "bar":
        _line(d, (tip[0] + nx * hw, tip[1] + ny * hw), (tip[0] - nx * hw, tip[1] - ny * hw), w, fill, oc, ow)
    else:
        hp = [tuple(tip), (tip[0] - ux * hl + nx * hw, tip[1] - uy * hl + ny * hw), (tip[0] - ux * hl - nx * hw, tip[1] - uy * hl - ny * hw)]
        d.polygon(hp, fill=fill, outline=oc, width=int(round(ow)) if oc else 1)


def _head_back(kind, hl):
    """How far back from the tip the shaft stops under a head of this kind."""
    return {"open": 0.0, "dot": 0.0, "bar": 0.0, "concave": hl * 0.5}.get(kind, hl * 0.8)


def _block_arrow(tail, tip, w, hl, hw):
    """13.1: a block arrow: a wide body (as wide as 2.4 x the line) and a big head."""
    L = max(1e-6, math.hypot(tip[0] - tail[0], tip[1] - tail[1])); ux, uy = (tip[0] - tail[0]) / L, (tip[1] - tail[1]) / L
    nx, ny = -uy, ux; b = w * 2.4; hl = min(hl * 1.8, L * 0.6); hw = max(hw * 1.8, b * 1.9)
    base = (tip[0] - ux * hl, tip[1] - uy * hl)
    return [(tail[0] + nx * b, tail[1] + ny * b), (base[0] + nx * b, base[1] + ny * b), (base[0] + nx * hw, base[1] + ny * hw),
            tuple(tip), (base[0] - nx * hw, base[1] - ny * hw), (base[0] - nx * b, base[1] - ny * b), (tail[0] - nx * b, tail[1] - ny * b)]


def _filled_body(line, w, hl, hw, head):
    """13.1: a curved or freehand arrow as one filled shape, tapering from the tail (thin) to a big head."""
    from . import drawing
    L = np.asarray(line, float); total = drawing.length(L)
    hlen = min(hl * 1.6, total * 0.5) if head else 0.0
    body = drawing.cut(L, max(0.05, 1 - hlen / max(1e-6, total))) if head else L
    if len(body) < 2:
        return None
    seg = np.diff(body, axis=0); seg = np.vstack([seg, seg[-1:]]); n = seg / np.maximum(np.linalg.norm(seg, axis=1, keepdims=True), 1e-9)
    nrm = np.column_stack([-n[:, 1], n[:, 0]]); t = np.linspace(0, 1, len(body))[:, None]
    half = (w * 0.35 + t * w * 1.0)
    left, right = body + nrm * half, body - nrm * half
    pts = [tuple(p) for p in left]
    if head:
        u = drawing.end_direction(L, hl); tip = L[-1]; ux, uy = u; nx, ny = -uy, ux; hw2 = max(hw * 1.6, float(half[-1, 0]) * 2.2)
        base = body[-1]
        pts += [(base[0] + nx * hw2, base[1] + ny * hw2), tuple(tip), (base[0] - nx * hw2, base[1] - ny * hw2)]
    pts += [tuple(p) for p in right[::-1]]
    return pts


def _arrow(d, a, tip, ang, grown, W, H, px, col, A, outline, st, P, placed, extra=(), down=None):
    t = a.get("tail") or {}; shape = st.get("shape", "arrow")
    angle = math.radians(float(ang if ang is not None else t.get("angle", 135)))
    L = float(t.get("length", 0.12)) * H
    tail = (tip[0] + math.cos(angle) * L, tip[1] - math.sin(angle) * L)
    w = max(1.5, H * 0.005 * float(st.get("width", 1.0))); ow = max(1.0, w * 0.45) if st.get("outline", True) else 0
    fill = col + (A,); oc = outline if st.get("outline", True) else None
    ux, uy = (tip[0] - tail[0]) / max(1e-6, L), (tip[1] - tail[1]) / max(1e-6, L)
    end = (tail[0] + (tip[0] - tail[0]) * grown, tail[1] + (tip[1] - tail[1]) * grown)
    hl = H * 0.024 * float(st.get("head", 1.0)); hw = max(hl * 0.5, w * 1.7)
    hk = st.get("head_shape") or "triangle"  # 13.1: another arrowhead (the triangle is drawn as before)
    if shape == "block":
        e, ew = _edge(st, outline, A, w); pts = _block_arrow(tail, end, w, hl, hw)
        if e is not None:
            d.line(pts + [pts[0], pts[1]], fill=e, width=2 * ew, joint="curve")
        d.polygon(pts, fill=fill)
    elif shape in ("arrow", "thin") and hk != "triangle":
        back = _head_back(hk, hl) if grown >= 0.999 else 0.0
        _line(d, tail, (end[0] - ux * back, end[1] - uy * back), max(1.0, w * (0.45 if shape == "thin" else 1.0)), fill, oc, ow)
        if grown >= 0.999:
            _mark(d, hk, tip, (ux, uy), hl, hw, max(1.0, w * (0.45 if shape == "thin" else 1.0)), fill, oc, ow)
    elif shape == "ring":
        r = float(st.get("radius", 0.03)) * H
        if oc:
            d.ellipse([tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r], outline=oc, width=int(round(w + 2 * ow)))
        d.ellipse([tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r], outline=fill, width=int(round(w)))
        if (a.get("label") or {}).get("text"):
            s0 = (tip[0] - ux * r, tip[1] - uy * r); _line(d, tail, s0, max(1.0, w * 0.6), fill, oc, ow)
    elif shape == "bracket":
        nx, ny = -uy, ux; r = float(st.get("radius", 0.03)) * H; c = (tip[0] - ux * hl * 0.6, tip[1] - uy * hl * 0.6)
        pts = [(c[0] + nx * r - ux * hl * 0.5, c[1] + ny * r - uy * hl * 0.5), (c[0] + nx * r, c[1] + ny * r),
               (c[0] - nx * r, c[1] - ny * r), (c[0] - nx * r - ux * hl * 0.5, c[1] - ny * r - uy * hl * 0.5)]
        if oc:
            d.line(pts, fill=oc, width=int(round(w + 2 * ow)), joint="curve")
        d.line(pts, fill=fill, width=int(round(w)), joint="curve")
    elif shape == "arrow" and grown >= 0.999:
        _solid_arrow(d, tail, tip, w, hl, hw, fill, oc, ow)
    else:
        stop = (end[0] - ux * hl * 0.8, end[1] - uy * hl * 0.8) if shape in ("arrow", "thin") and grown >= 0.999 else end
        lw = max(1.0, w * (0.45 if shape == "thin" else 1.0))
        _line(d, tail, stop, lw, fill, oc, ow)
        if grown >= 0.999:
            if shape == "arrow":
                headp = [tip, (tip[0] - ux * hl - uy * hw, tip[1] - uy * hl + ux * hw), (tip[0] - ux * hl + uy * hw, tip[1] - uy * hl - ux * hw)]
                if oc:
                    d.polygon(headp, fill=fill, outline=oc, width=int(round(ow)))
                else:
                    d.polygon(headp, fill=fill)
            elif shape == "thin":
                for sgn in (1, -1):
                    _line(d, tip, (tip[0] - ux * hl + sgn * uy * hw, tip[1] - uy * hl - sgn * ux * hw), lw, fill, oc, ow * 0.6)
            elif shape == "pointer":
                r = max(2.5, w * 1.6)
                d.ellipse([tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r], fill=fill, outline=oc, width=int(round(ow)) if oc else 0)
    box = [min(tip[0], tail[0]) - 8, min(tip[1], tail[1]) - 8, max(tip[0], tail[0]) + 8, max(tip[1], tail[1]) + 8]
    P.rects[f"anntip:{a['id']}"] = dict(box=(tip[0] - 9, tip[1] - 9, tip[0] + 9, tip[1] + 9), shown=True)
    for j, q, aj in extra:  # more things it points at: from the same tail (the label), with the same head
        Aj = int(round(A * aj)); fj = col + (Aj,); oj = (oc[:3] + (int(oc[3] * aj),)) if oc else None
        _extra(d, st, shape, hk, tail, q, grown, w, hl, hw, fj, oj, ow, outline, Aj)
        P.rects[f"anntip:{a['id']}:{j}"] = dict(box=(q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9), shown=True)
        box = [min(box[0], q[0] - 8), min(box[1], q[1] - 8), max(box[2], q[0] + 8), max(box[3], q[1] + 8)]
    lab = a.get("label") or {}
    if lab.get("text"):
        rl = _label(d, lab, st, px, col, A, outline)  # 13.2: a font or styled words
        if rl is None:
            f = P.font(max(9, round(px * float(lab.get("size", 1.0))))); l, tp, r, b = d.textbbox((0, 0), lab["text"], font=f)
            tw, th = r - l, b - tp
        else:
            tw, th, tp, paint = rl
        gap = px * 0.35
        x = tail[0] + (gap if math.cos(angle) >= 0 else -gap - tw); y = tail[1] - th / 2 - tp
        x = min(max(2, x), W - tw - 2); y = min(max(2, y), H - th - 2)
        if x <= tip[0] <= x + tw and y <= tip[1] <= y + th:  # clamping would cover the tip: the other side
            x = tail[0] - gap - tw if math.cos(angle) >= 0 else tail[0] + gap; x = min(max(2, x), W - tw - 2)
        x, y = _apart(x, y, tw, th, placed, H) if down is None else (x, min(y + down, H - th - 2))
        _label_back(d, st, outline, x, y + tp, tw, th, px, A)
        if rl is None:
            d.text((x, y), lab["text"], font=f, fill=col + (A,), stroke_width=max(1, round(px * 0.09)), stroke_fill=outline)
        else:
            paint(x, y)
        placed.append((x, y, x + tw, y + th + tp))
        box = [min(box[0], x - 4), min(box[1], y - 4), max(box[2], x + tw + 4), max(box[3], y + th + tp + 4)]
        P.rects[f"anntail:{a['id']}"] = dict(box=(x - 4, y - 4, x + tw + 4, y + th + tp + 4), shown=True)
    else:
        P.rects[f"anntail:{a['id']}"] = dict(box=(tail[0] - 9, tail[1] - 9, tail[0] + 9, tail[1] + 9), shown=True)
    return tuple(box)


def shown_points(a, W, H, ref=None):
    """A drawn shape's points in pixels of a W x H picture; ref: where its pinned point is now (pixels), or None."""
    P = np.asarray(a.get("points"), float) * [W, H]
    if ref is not None:
        P = P + (np.asarray(ref, float) - ref_point(a, P))
    return P


def outline_of(a, P):
    """The line a drawn shape is drawn along (pixels)."""
    from . import drawing
    k = a["kind"]
    if k == "curve" and len(P) >= 3:
        return drawing.bezier(P[0], P[1], P[2])
    if k == "freehand":
        return drawing.smooth(P)
    if k == "ellipse":
        return drawing.ellipse(P[0], P[1])
    if k == "rect":
        return drawing.rect(P[0], P[1])
    return np.asarray([P[0], P[-1]], float)


def _drawn(d, a, ref, grown, W, H, px, col, A, outline, st, P, placed):
    """A curve, freehand stroke, line, ellipse or rectangle (3.6), drawn on to `grown` of its length."""
    from . import drawing
    pts = shown_points(a, W, H, ref if not is_2d(a) else None)
    line = outline_of(a, pts); L = drawing.length(line)
    if L < 1.0:
        return None
    w = max(1.5, H * 0.005 * float(st.get("width", 1.0))); ow = max(1.0, w * 0.45) if st.get("outline", True) else 0
    fill = col + (A,); oc = outline if st.get("outline", True) else None
    hl = H * 0.024 * float(st.get("head", 1.0)); hw = max(hl * 0.5, w * 1.7)
    heads = st.get("heads", "end") if a["kind"] in ("curve", "freehand", "line") else "none"
    shown = drawing.cut(line, grown)
    at_end = heads in ("end", "both") and grown >= 0.999; at_start = heads in ("start", "both")
    body = shown
    if at_end:  # the shaft stops under the head, so its round end does not poke through the point
        body = drawing.cut(body, max(0.0, 1 - hl * 0.8 / max(1e-6, drawing.length(body))))
    if at_start and len(body) >= 2:
        rev = body[::-1]; body = drawing.cut(rev, max(0.0, 1 - hl * 0.8 / max(1e-6, drawing.length(rev))))[::-1]
    closed = a["kind"] in ("ellipse", "rect") and grown >= 0.999
    pl = [tuple(p) for p in body]
    hk = st.get("head_shape") or "triangle"  # 13.1
    if closed and st.get("shape_fill") not in (None, "none"):  # 13.1: a filled ellipse or rectangle, under its line
        from .common import hex2rgb
        fc = tuple(int(round(255 * v)) for v in hex2rgb(st["shape_fill"]))
        op = float(st.get("shape_fill_opacity") if st.get("shape_fill_opacity") is not None else SHAPE_FILL_OPACITY)
        d.polygon([tuple(p) for p in line], fill=fc + (int(round(A * op)),))
    if a["kind"] in ("curve", "freehand") and st.get("body") == "filled":  # 13.1: one filled shape, tapering
        poly = _filled_body(shown, w, hl, hw, at_end)
        if poly is not None:
            e, ew = _edge(st, outline, A, w)
            if e is not None:
                d.line(poly + [poly[0], poly[1]], fill=e, width=2 * ew, joint="curve")
            d.polygon(poly, fill=fill)
        pl = []; at_end = False
    elif hk != "triangle" and (at_end or at_start):  # the shaft stops where this head needs it
        body = drawing.cut(shown, max(0.0, 1 - _head_back(hk, hl) / max(1e-6, drawing.length(shown)))) if at_end else shown
        if at_start and len(body) >= 2:
            rev = body[::-1]; body = drawing.cut(rev, max(0.0, 1 - _head_back(hk, hl) / max(1e-6, drawing.length(rev))))[::-1]
        pl = [tuple(p) for p in body]
    for c, wd in ((oc, w + 2 * ow), (fill, w)) if oc else ((fill, w),):
        if len(pl) >= 2:
            d.line(pl + ([pl[1]] if closed else []), fill=c, width=wd, joint="curve")
            if not closed:
                r = wd / 2
                for q in (pl[0], pl[-1]):
                    d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=c)
    for on, tip, seq in ((at_end, line[-1], line), (at_start and grown > 0.05, line[0], line[::-1])):
        if on and hk != "triangle":
            _mark(d, hk, tip, drawing.end_direction(seq, hl), hl, hw, w, fill, oc, ow)
        elif on:
            u = drawing.end_direction(seq, hl); hp = drawing.head(tip, u, hl, hw)
            if oc:
                d.polygon(hp, fill=fill, outline=oc, width=int(round(ow)))
            else:
                d.polygon(hp, fill=fill)
    xs, ys = line[:, 0], line[:, 1]
    box = [float(xs.min()) - 8, float(ys.min()) - 8, float(xs.max()) + 8, float(ys.max()) + 8]
    i0, i1 = (0, 1) if a["kind"] in ("ellipse", "rect") else (0, len(pts) - 1)
    for name, q in (("anntip", pts[i1]), ("anntail", pts[i0])):
        P.rects[f"{name}:{a['id']}"] = dict(box=(q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9), shown=True)
    if a["kind"] == "curve" and len(pts) >= 3:
        m = drawing.bezier_middle(pts[0], pts[1], pts[2])
        P.rects[f"anncurve:{a['id']}"] = dict(box=(m[0] - 9, m[1] - 9, m[0] + 9, m[1] + 9), shown=True)
    lab = a.get("label") or {}
    if lab.get("text"):  # beside the start of the line (the top left corner of an ellipse or rectangle)
        rl = _label(d, lab, st, px, col, A, outline)  # 13.2
        if rl is None:
            f = P.font(max(9, round(px * float(lab.get("size", 1.0))))); l, tp, r, b = d.textbbox((0, 0), lab["text"], font=f)
            tw, th = r - l, b - tp
        else:
            tw, th, tp, paint = rl
        gap = px * 0.35; q = pts[0]
        back = line[min(len(line) - 1, 3)] - line[0] if a["kind"] not in ("ellipse", "rect") else np.array([1.0, 1.0])
        x = q[0] - gap - tw if back[0] > 0 else q[0] + gap; y = q[1] - th / 2 - tp
        x = min(max(2, x), W - tw - 2); y = min(max(2, y), H - th - 2); x, y = _apart(x, y, tw, th, placed, H)
        _label_back(d, st, outline, x, y + tp, tw, th, px, A)
        if rl is None:
            d.text((x, y), lab["text"], font=f, fill=col + (A,), stroke_width=max(1, round(px * 0.09)), stroke_fill=outline)
        else:
            paint(x, y)
        placed.append((x, y, x + tw, y + th + tp))
        box = [min(box[0], x - 4), min(box[1], y - 4), max(box[2], x + tw + 4), max(box[3], y + th + tp + 4)]
    return tuple(box)


def styles_used(spec):
    """PLAN-3.7 13: True when the project uses the new arrow, shape or text styles (project feature "text_styles")."""
    from .textruns import styled
    for a in spec.get("annotations") or []:
        if not isinstance(a, dict):
            continue
        st = a.get("style") or {}
        if st.get("shape") == "block" or st.get("head_shape") not in (None, "triangle") or st.get("shape_fill") not in (None, "none") \
                or st.get("body") == "filled" or st.get("outline_colour") not in (None, "auto") or rich(st, a.get("runs")) \
                or styled((a.get("label") or {}).get("runs")):
            return True
    if any(isinstance(it, dict) and (it.get("font") or it.get("italic") or styled(it.get("title_runs")))
           for it in (spec.get("overlays") or {}).values()):
        return True
    if styled((spec.get("style") or {}).get("title_runs")) or \
            any(isinstance(c, dict) and styled(c.get("name_runs")) for c in (spec.get("classes") or {}).values()):
        return True
    for p in spec.get("shots") or []:
        if isinstance(p, dict) and (styled(p.get("caption_runs")) or
                                    any(isinstance(b, dict) and rich(b, b.get("runs")) for b in p.get("blocks") or [])):
            return True
    return False


def rich(st, runs=None):
    """13.2: True when a text needs the new drawing (a font, styled words or a new option); else the old code draws it."""
    from .textruns import styled
    return styled(runs) or any(st.get(k) not in (None, False, "", 0, 0.0, "none") for k in TEXT_KEYS
                               if k not in ("line_spacing", "padding", "corner")) or \
        any(st.get(k) not in (None, 1.0, 1) for k in ("line_spacing", "padding", "corner"))


def block_of(text, runs, st, px, bold=False):
    from .textruns import Block
    return Block(text, runs, st.get("font"), px, bold=bold, italic=bool(st.get("italic")),
                 letter=float(st.get("letter_spacing") or 0.0), line=1.25 * float(st.get("line_spacing") or 1.0),
                 underline=bool(st.get("underline")), strike=bool(st.get("strike")))


def text_effects(st, px, A, outline=None):
    """(stroke px, stroke colour, shadow) of a rich text: its own outline colour, else the given one."""
    oc = st.get("text_outline")
    if oc not in (None, "", "none"):
        from .common import hex2rgb
        sc = tuple(int(round(255 * v)) for v in hex2rgb(oc)) + (A,); sw = max(1, round(px * 0.08 * float(st.get("text_outline_width") or 1.0)))
    elif outline is not None:
        sc, sw = outline, max(1, round(px * 0.09))
    else:
        sc, sw = None, 0
    return sw, sc, ((0.55 * A / 255, max(1.0, px * 0.22)) if st.get("shadow") else None)


def _label_back(d, st, outline, x, y, tw, th, px, A):
    """A see-through plate behind a label, in the colour of its thin edge (style "label_box", new arrows, 2026-12-24:
    over a dark structure the words could not be read)."""
    if st.get("label_box") and outline is not None:
        m = px * 0.3
        d.rounded_rectangle([x - m, y - m, x + tw + m, y + th + m], radius=px * 0.35, fill=tuple(outline[:3]) + (int(A * 0.6),))


def _label(d, lab, st, px, col, A, outline):
    """An arrow's or shape's label: (width, height, top offset, draw(x, y))."""
    size = max(9, round(px * float(lab.get("size", 1.0))))
    if rich(st, lab.get("runs")):
        blk = block_of(lab["text"], lab.get("runs"), st, size); sw, sc, sh = text_effects(st, size, A, outline)
        return blk.width, blk.height, 0, (lambda x, y: blk.draw(d.tl, x, y, col + (A,), stroke=sw, stroke_fill=sc, shadow=sh))
    return None


def _apart(x, y, tw, th, placed, H, gap=4):
    """Keep labels apart: push this one down below any label it would overlap (never out of the frame)."""
    for _ in range(len(placed) + 1):
        hit = next((p for p in placed if not (x + tw < p[0] or x > p[2] or y + th < p[1] or y > p[3])), None)
        if hit is None:
            break
        y = hit[3] + gap
    return x, min(y, H - th - 2)


def _text(d, a, tip, W, H, px, col, A, st, P, placed, dark, extra=(), outline=None, down=None):
    from .overlays import place
    text = str(a.get("text") or "")
    if not text:
        return None
    size = float(st.get("size", 1.0)); new = rich(st, a.get("runs"))  # 13.2: a font, styled words or new options
    if new:
        blk = block_of(text, a.get("runs"), st, max(9, round(px * 1.15 * size)), bold=bool(st.get("bold")))
        pad = px * 0.5 * float(st.get("padding") or 1.0); bw, bh = blk.width + 2 * pad, blk.height + 2 * pad * 0.8
    else:
        f = P.font(max(9, round(px * 1.15 * size)), bool(st.get("bold")))
        lines = text.splitlines() or [text]
        widths = [d.textlength(ln, font=f) for ln in lines]; lh = round(px * 1.15 * size * 1.25)
        pad = px * 0.5; bw, bh = max(widths) + 2 * pad, lh * len(lines) + 2 * pad * 0.8
    rad = px * 0.4 * float(st.get("corner") if st.get("corner") is not None else 1.0)
    if tip is not None:  # pinned to a structure: the box sits next to it
        x0, y0 = tip[0] + px * 0.6, tip[1] - bh / 2
    else:
        pos = a.get("pos") or {}
        x0, y0 = place(dict(x=pos.get("x", 0.72), y=pos.get("y", 0.18), anchor=pos.get("anchor", "top-left")), bw, bh, W, H, (W * 0.72, H * 0.18))
    x0, y0 = min(max(0, x0), W - bw), min(max(0, y0), H - bh)
    x0, y0 = _apart(x0, y0, bw, bh, placed, H) if down is None else (x0, min(y0 + down, H - bh - 2))
    box = st.get("box", "dark")
    back = {"dark": (0, 0, 0, int(A * 0.6)), "light": (255, 255, 255, int(A * 0.75))}.get(box)
    if box == "fill":  # a box in a colour chosen from the colour wheel; automatic text: black or white, whichever reads
        fc = _colour(st.get("fill") or "#3a6ea5", dark)
        back = fc + (int(A * float(st.get("fill_opacity", 0.9))),)
        if st.get("color", "auto") in (None, "auto"):
            col = (20, 20, 20) if 0.299 * fc[0] + 0.587 * fc[1] + 0.114 * fc[2] > 150 else (255, 255, 255)
    if box == "light" and st.get("color", "auto") in (None, "auto"):
        col = (20, 20, 20)
    elif box == "dark" and st.get("color", "auto") in (None, "auto"):
        col = (255, 255, 255)
    if back:
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=rad, fill=back)
    elif box == "outline":
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=rad, outline=col + (A,), width=max(1, round(px * 0.12)))
    al = st.get("align", "left")
    if new:
        sw, sc, sh = text_effects(st, px * 1.15 * size, A)
        blk.draw(d.tl, x0 + pad, y0 + pad * 0.8, col + (A,), align=al, box_w=bw - 2 * pad, stroke=sw, stroke_fill=sc, shadow=sh)
    else:
        for i, (ln, w) in enumerate(zip(lines, widths)):
            x = x0 + pad + ((bw - 2 * pad - w) / 2 if al == "center" else (bw - 2 * pad - w) if al == "right" else 0)
            d.text((x, y0 + pad * 0.8 + i * lh), ln, font=f, fill=col + (A,))
    placed.append((x0, y0, x0 + bw, y0 + bh))
    lc = _colour(st.get("color"), dark)  # the leaders run over the picture: white on dark, black on light backgrounds
    lw = max(1.0, H * 0.0022 * float(st.get("width", 1.0)))
    if extra:  # leader lines all start at the middle of the side of the box that faces the things they point at
        mx = sum(q[0] for _, q, _ in extra) / len(extra); my = sum(q[1] for _, q, _ in extra) / len(extra)
        gap = px * 0.3
        if mx > x0 + bw:
            sx, sy = x0 + bw + gap, y0 + bh / 2
        elif mx < x0:
            sx, sy = x0 - gap, y0 + bh / 2
        else:
            sx, sy = x0 + bw / 2, (y0 + bh + gap if my > y0 + bh / 2 else y0 - gap)
    for j, q, aj in extra:  # leader lines from the box to more things it points at, with a small dot at each
        Aj = int(round(A * aj))
        if x0 < q[0] < x0 + bw and y0 < q[1] < y0 + bh:
            continue
        if outline is not None:
            d.line([(sx, sy), q], fill=outline[:3] + (int(outline[3] * aj),), width=int(round(lw + 2)))
        d.line([(sx, sy), q], fill=lc + (Aj,), width=int(round(lw)))
        r = max(2.0, lw * 1.6); d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=lc + (Aj,))
        P.rects[f"anntip:{a['id']}:{j}"] = dict(box=(q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9), shown=True)
    return (x0, y0, x0 + bw, y0 + bh)  # the box only (moving and aligning use it)
