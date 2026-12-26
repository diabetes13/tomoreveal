"""Preview frames already drawn, kept in memory (PLAN-3.7 4.4, R39): scrubbing back over frames just seen, or playing
a part again, shows them at once.

The key covers everything a picture shows: the movie-wide settings (the spec without its list of parts), the parts the
frame reads (every part id in the frame's state, and the part whose helpers the preview draws), the frame's own state,
the picture size, anti-aliasing, preview helpers, the dragged overlay item, the text size and the blur cap. The data is
checked by identity, never by id(): the dataset, the tomogram, and every structure surface must be the same objects as
when the frame was drawn. A picture drawn while surfaces or paths were still being made is not kept.
"""
import hashlib
import json
from collections import OrderedDict

from .common import UserError


def _part_ids(state, ids, out):
    if isinstance(state, dict):
        for v in state.values():
            _part_ids(v, ids, out)
    elif isinstance(state, (list, tuple)):
        for v in state:
            _part_ids(v, ids, out)
    elif isinstance(state, str) and state in ids:
        out.add(state)
    return out


def _paint_seed(spec, ren):
    """PLAN-looks 8: which paint texture the picture has (0 unless it flickers on the movie clock)."""
    from .look import style35
    from .paint import flicker_seed
    return flicker_seed(getattr(ren, "clock", None), style35(spec).get("texture_motion", "stuck"))


def part_files(parts):
    """Size and time of the files these parts draw (clips, card pictures)."""
    from .clips import mark_of
    from .project import card_pictures, clip_files
    out = []
    for f in clip_files({"shots": parts}) + card_pictures({"shots": parts}):
        try:
            out.append(mark_of(f))
        except UserError:
            out.append(f)
    return out


def frame_key(spec, state, size, aa, preview, rough, ren, blur_cap=None):
    """A text key of one picture (see the module's note). blur_cap: playback's (renderer.blur_cap while it draws)."""
    shots = spec.get("shots") or []
    ids = {p.get("id") for p in shots}
    used = _part_ids(state, ids, set())
    sel = ren.preview_part if preview else None
    if sel:
        used.add(sel)
    movie = {k: v for k, v in spec.items() if k != "shots"}
    parts = [p for p in shots if p.get("id") in used]
    files = part_files(parts)  # (2026-12-24: a clip or a card's picture saved again under its name)
    text = json.dumps([movie, parts, files, state, [int(size[0]) // 2 * 2, int(size[1]) // 2 * 2], aa, bool(preview), rough, sel,
                       ren.hide_overlay, ren.text_ref_h, blur_cap, _paint_seed(spec, ren)], sort_keys=True, default=repr)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def data_of(ren):
    """The objects a picture was drawn from (compared with `is`)."""
    ds = ren.ds
    return (ren, ds, ds.tomo, getattr(ds, "labels", None), tuple(sorted(ds.meshes.items(), key=lambda kv: str(kv[0]))),
            getattr(ds, "tomo_version", None), getattr(ds, "flip", None))


def _same(a, b):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if isinstance(x, tuple) and isinstance(y, tuple):
            if not _same(x, y):
                return False
        elif x is not y and not (isinstance(x, (str, int, float, type(None))) and x == y):
            return False
    return True


class FrameStore:
    def __init__(self, mb=500):
        self.items = OrderedDict(); self.used = 0; self.limit = int(mb) * 1_000_000; self.hits = 0

    def limit_mb(self, mb):
        self.limit = int(mb) * 1_000_000; self._trim()

    def clear(self):
        self.items.clear(); self.used = 0

    def get(self, key, ren):
        e = self.items.get(key)
        if e is None:
            return None
        if not _same(e["data"], data_of(ren)):
            self._drop(key); return None
        self.items.move_to_end(key); self.hits += 1
        return e

    def put(self, key, img, ren, shown):
        """Keep a picture drawn just now with show(): img and what clicks on it refer to."""
        if self.limit <= 0 or ren.surfaces_pending or ren.pieces_pending or getattr(ren, "shadows_wanted", None) \
                or getattr(ren, "model_pending", None) or getattr(ren, "fills_pending", None) \
                or getattr(ren, "fills_stopped", None):  # (2026-12-13: a model's close-up still being made)
            return
        if key in self.items:
            self._drop(key)
        e = dict(img=img, data=data_of(ren), shown=shown, nbytes=int(getattr(img, "nbytes", 0)))
        self.items[key] = e; self.used += e["nbytes"]; self._trim()

    def _drop(self, key):
        e = self.items.pop(key, None)
        if e is not None:
            self.used -= e["nbytes"]

    def _trim(self):
        while self.items and self.used > self.limit:
            self._drop(next(iter(self.items)))


def shown_state(ren):
    """What the renderer remembers of the picture on screen (picking.show), to put back on a hit."""
    return dict(args=ren._shown_args, rects=dict(ren.shown_rects or {}), path=ren.shown_path, path3d=ren.shown_path3d,
                size=ren.shown_size, layer=ren.last_layer, last_rects=dict(ren.last_rects or {}))


def adopt(ren, shown):
    """A kept picture is on screen: clicks and questions refer to it. Its frame is drawn again before a question
    (picking._on_screen), since the renderer's scene is another frame's."""
    ren._shown_args = shown["args"]; ren._shown_mark = -1
    ren.shown_rects, ren.shown_path, ren.shown_path3d, ren.shown_size = dict(shown["rects"]), shown["path"], shown["path3d"], shown["size"]
    ren.last_layer = shown["layer"]; ren.last_rects = dict(shown["last_rects"])
