"""Ready-made movies (2026-12-24, no Qt): a whole list of parts made for the data that are loaded, to start from. Every
part is an ordinary one: anything can be changed afterwards.

    tour    title, up through the slices, the segmentation revealed, then a close-up of each structure with its name as
            the caption, and the whole again: for a talk or a supplementary movie
    teaser  the segmentation revealed while the slice goes back, then one slow turn: about 15 s
    loop    one full turn at an even speed that ends exactly where it began: to run behind a slide"""
import numpy as np

from . import parts as P

KINDS = (("tour", "A tour of every structure", "Title, slices, the segmentation revealed, a close-up of each structure with its name, and the whole again"),
         ("teaser", "A short teaser", "The segmentation revealed, then one slow turn: about 15 seconds"),
         ("loop", "A loop for a slide", "One full, even turn that ends where it began, so it can repeat behind a talk"))
MOST = 10          # close-ups in a tour at most: the largest structures
MANY = 6           # more than this: shorter ones
MOST_OBJECTS = 400  # a structure in more pieces than this (or the noise of a segmentation) is shown whole
ONE_OF = 0.6       # a close-up shows one object when the largest is less than this share of its structure
LABEL_MOST = 250_000_000  # voxels: larger boxes are not taken apart into objects (minutes); the structure is shown whole


def shown_structures(spec, ds):
    """[(id, key, name)] of the structures with a surface that the movie shows, in the window's order; models left out."""
    out = []
    for k, c in ds.classes.items():
        s = P.class_spec(spec, ds, k)
        if s.get("show", True) and not c.get("background") and c.get("kind") != "model" and ds.bbox.get(k) is not None \
                and (ds.meshes.get(k) is not None and ds.meshes[k].n_points or k not in ds.meshes and c.get("mesh")):
            out.append((k, c["key"], s.get("name") or c["name"]))
    order = {key: i for i, key in enumerate(spec.get("order") or [])}
    return sorted(out, key=lambda t: order.get(t[1], len(order)))


def best_object(ds, k):
    """The object of structure k a close-up should show: a large one in the middle of the volume rather than one cut off
    at its edge; None for the whole structure (one sheet, or far too many pieces)."""
    box = [s.stop - s.start for s in ds.bbox[k]]
    if float(np.prod(np.array(box, float))) > LABEL_MOST:
        return None
    _, objs, counts = ds.components(k); n = np.asarray(counts[1:], float)
    real = np.flatnonzero(n >= max(8.0, 0.02 * n.max())) if len(n) else []
    if len(real) < 2 or len(real) > MOST_OBJECTS or n.max() > ONE_OF * n.sum():
        return None
    shape = np.array(ds.shape, float); start = np.array([s.start for s in ds.bbox[k]], float); score = np.zeros(len(real))
    for j, i in enumerate(real):
        sl = objs[i]; lo = start + [s.start for s in sl]; hi = start + [s.stop for s in sl]
        cut = float(np.sum((lo[1:] <= 1) | (hi[1:] >= shape[1:] - 1)))  # touching the sides of the tomogram
        off = float(np.max(np.abs((lo + hi)[1:] / 2 - shape[1:] / 2) / shape[1:]))
        score[j] = n[i] / n.max() * (0.35 ** cut) * (1.0 - 0.6 * off)
    return int(real[int(np.argmax(score))]) + 1


def title_card(spec, title):
    """A title in the movie's own background colour that dissolves into the first picture (a black card before a white
    movie ended in a hard jump); the file name's underscores as spaces."""
    from .look import is_dark
    bg = (spec.get("style") or {}).get("bg") or "#000000"; ink = "#ffffff" if is_dark(bg) else "#15181c"
    p = P.new_part("title_card", title=(title or "Title").replace("_", " "), seconds=3, fade_in=0.0, transition_to_next="dissolve")
    p["background"] = dict(p["background"], color=bg)
    for b in p["blocks"]:
        b["color"] = ink
    return p


def _large(ds, k, cid):
    """Whether an object spans much of the tomogram: its close-up is not zoomed out further (it was smaller than in the
    overview)."""
    lo, hi = ds.target_box({"class": ds.classes[k]["key"], "component": cid}, pad=False); nz, ny, nx = ds.shape
    return max((hi[0] - lo[0]) / nx, (hi[1] - lo[1]) / ny) > 0.3


def _apart(ds, a, b):
    """Whether one of two close-ups shows something tiny, far from the other: the flight there, or away from it, would go
    through whatever lies in between, a flicker of grey walls (24 Dec 2026, the user's sele7 tour)."""
    (lo, hi), (lo2, hi2) = ds.target_box(a, pad=False), ds.target_box(b, pad=False)
    size = min(float(np.max(hi - lo)), float(np.max(hi2 - lo2)))
    return size < 0.12 * max(ds.shape) and float(np.linalg.norm((lo + hi) / 2 - (lo2 + hi2) / 2)) > 1.5 * size


def left_out(spec, ds):
    """Names of the shown structures a tour has no close-up for: more than MOST of them (the smallest)."""
    found = shown_structures(spec, ds)
    large = sorted(found, key=lambda t: -float(ds.classes[t[0]].get("voxels") or 0))[:MOST]
    return [name for k, key, name in found if (k, key, name) not in large]


def make(kind, spec, ds, title=""):
    """The parts of a ready-made movie, for spec["shots"]."""
    tomo, seg = ds.tomo is not None, bool(shown_structures(spec, ds))
    out = []
    if kind == "tour":
        out.append(title_card(spec, title))
        if tomo:
            out.append(P.new_part("slide_up", seconds=6))
        if seg:
            out.append(P.new_part("reveal", seconds=6) if tomo else P.new_part("overview", motion="none", seconds=4))
            found = shown_structures(spec, ds)
            large = sorted(found, key=lambda t: -float(ds.classes[t[0]].get("voxels") or 0))[:MOST]; last = None
            for k, key, name in [t for t in found if t in large]:
                cid = best_object(ds, k)
                target = {"class": key} if cid is None else {"class": key, "component": cid}
                out.append(P.focus_shot(target, name, motion="none", seconds=4 if len(large) <= MANY else 3, tilt=45.0, zoom=1.0 if cid is None or _large(ds, k, cid) else 0.8))
                if last is not None and _apart(ds, last, target):
                    out[-1].update(transition=1.0, transition_in={"kind": "dissolve"})
                last = target
        out.append(P.new_part("overview", motion="none", seconds=4))
    elif kind == "teaser":
        if tomo and seg:
            out.append(P.new_part("reveal", seconds=6))
        elif tomo:
            out.append(P.new_part("slide_up", seconds=6))
        out.append(P.new_part("overview", motion="spin", angle=360, seconds=8))
    elif kind == "loop":
        out.append(P.new_part("overview", motion="spin", angle=360, seconds=12, ease_start="sudden", ease_end="sudden", transition=0.0))
    else:
        raise ValueError(kind)
    for p in out:
        P.window_part_defaults(p, tomo)
        if kind == "tour" and p["type"] in ("focus", "overview"):
            p["overlays"] = {**(p.get("overlays") or {}), "scale_bar": "show"}  # (a scientist looks for it)
        if kind == "loop" and tomo:  # (no fade: 25 Dec 2026: the slice faded out at the start, so it flashed at every repeat)
            p["tomogram"] = P.tomogram_setting("hidden" if seg else "shown", fade=0.0)
    return out
