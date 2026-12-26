"""Clip parts (PLAN-3.7 Phase 15, R25): a finished movie file on the timeline. No Qt.

A clip part: type "clip", "path", "from" (seconds into the file), "seconds" (how long it plays, so it ends at
from + seconds), "duration" (of the file, for the limits), "fit" ("fit": the whole picture, bands in the background
colour; "fill": no bands, the edges cut off), "labels" ("hide": this movie's legend, scale bar, slice number and
captions are not drawn over it; "show"), and as a card "fade_in", "fade_out", "transition_to_next" (cut / fade /
dissolve). It plays at its own speed: frame i of the part shows the file at from + i / fps.

Frames are read with FFmpeg (imageio-ffmpeg): one reader per file that goes on frame by frame while a movie is made,
and starts again at the time wanted (-ss) when the next frame is behind it or far ahead. A file is let go when it is not
being read (M-03: Windows can't move, rename or replace an open file): with nobody to `keep` the readers, after each
picture; a movie being made keeps them to its end, the window until a moment after the last picture (gui_clip_files).
"""
import json
import os
import time
import weakref

import numpy as np

from .common import UserError

DIALOG_FILTER = "Movies (*.mp4 *.mov *.m4v *.avi *.mkv *.webm *.mpg *.mpeg)"
FITS = (("fit (whole picture)", "fit"), ("fill (edges cut off)", "fill"))
LABELS = (("hide this movie's labels", "hide"), ("show them over the clip", "show"))
SKIP_AHEAD = 90  # frames: further ahead than this, FFmpeg starts again at the time wanted instead of reading on


def clips_of(spec):
    return [p for p in spec.get("shots") or [] if isinstance(p, dict) and p.get("type") == "clip"]


def start_of(part):
    return max(0.0, float(part.get("from") or 0.0))


def end_of(part):
    return start_of(part) + max(0.0, float(part.get("seconds") or 0.0))


_PROBES = {}


def mark_of(path):
    """What tells this file from a later one with its name (recorded again): path, size and time."""
    try:
        st = os.stat(path)
    except OSError:
        raise UserError(f"the movie file {path} can't be found") from None
    return os.path.abspath(path), st.st_size, st.st_mtime


def probe(path):
    """{size: (w, h), fps, duration, frames} of a movie file (cached by path, size and time)."""
    key = mark_of(path)
    if key in _PROBES:
        return _PROBES[key]
    import imageio_ffmpeg
    try:
        gen = imageio_ffmpeg.read_frames(path)
        meta = next(gen)
        gen.close()
    except Exception as e:  # noqa: BLE001 (FFmpeg's message is the file's)
        raise UserError(f"{os.path.basename(path)} could not be read as a movie: it may be damaged, or not a movie") from None
    w, h = (int(v) for v in meta.get("size") or (0, 0))
    fps = float(meta.get("fps") or 0) or 30.0; dur = float(meta.get("duration") or 0)
    if not (w and h and dur > 0):
        raise UserError(f"{os.path.basename(path)} has no pictures TomoReveal can read")
    out = dict(size=(w, h), fps=fps, duration=dur, frames=max(1, int(round(dur * fps))))
    if len(_PROBES) > 32:
        _PROBES.clear()
    _PROBES[key] = out
    return out


class Reader:
    """Frames of one file, read on in order; starts again at a time (-ss) when the frame wanted is behind or far."""

    def __init__(self, path):
        self.path = path; self.mark = mark_of(path); self.info = probe(path); self.gen = None; self.at = -1; self.last = None
        self.frames = self.info["frames"]  # until the end of the pictures is found (the sound may last longer)

    def _start(self, index):
        import imageio_ffmpeg
        self.close()
        fps = self.info["fps"]; t = index / fps
        # frames at a steady rate, so frame i is the picture at i / fps also in files whose rate changes (screen and phone
        # recordings; review 2026-12-09: they drifted)
        self.gen = imageio_ffmpeg.read_frames(self.path, input_params=["-ss", f"{t:.4f}"] if t > 0 else [],
                                              output_params=["-r", f"{fps:.6f}"])
        next(self.gen)  # (the facts)
        self.at = index - 1; self.last = None

    def _read_to(self, index):
        w, h = self.info["size"]
        while self.at < index:
            try:
                raw = next(self.gen)
            except StopIteration:
                return False
            self.at += 1; self.last = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        return True

    def frame(self, index):
        """The picture (h, w, 3 uint8) of frame `index` of the file (the last one past its end)."""
        index = int(min(max(0, index), self.frames - 1))
        if index == self.at and self.last is not None:
            return self.last
        if self.gen is None or index < self.at or index - self.at > SKIP_AHEAD:
            self._start(index)
        if self._read_to(index):
            return self.last
        # The pictures end before the file says (its length counts the sound too; review 2026-12-09: one FFmpeg start
        # per missing frame, then a RecursionError). Read once from the start to find the last picture, and remember it.
        if self.last is None:
            self._start(0); self._read_to(index)
        if self.last is None:
            w, h = self.info["size"]
            return np.zeros((h, w, 3), np.uint8)
        self.frames = self.at + 1
        return self.last

    def close(self):
        if self.gen is not None:
            try:
                self.gen.close()
            except Exception:  # noqa: BLE001
                pass
        self.gen = None


_READERS = {}
_USED = {}  # when each was asked for last
_KEEPERS = weakref.WeakSet()


def reader(path, use="movie"):
    """The reader of a file for one use: the movie (and the preview) reads on frame by frame; the timeline's pictures
    ("timeline") jump about, so they have their own (review 2026-12-09: they made the movie's reader start again).
    2026-12-24: a file replaced on disk gets a new reader (the old one went on with its old pictures)."""
    key = (path, use); r = _READERS.get(key); _USED[key] = time.monotonic()
    if r is not None and r.mark != mark_of(path):
        _READERS.pop(key).close(); r = None
    if r is None:
        if len(_READERS) >= 6:
            for p in list(_READERS)[:len(_READERS) - 5]:
                _READERS.pop(p).close()
        r = _READERS[key] = Reader(path)
    return r


def keep(who):
    """Readers stay open between pictures as long as `who` (a movie being made, the window) doesn't leave."""
    _KEEPERS.add(who)


def leave(who):
    _KEEPERS.discard(who)
    if not _KEEPERS:
        close_all()


def let_go(idle=0.0, paths=None):
    """Close the readers not asked for since `idle` seconds, and those of files not in `paths`. With its last picture, so
    that a replaced file is read afresh."""
    now = time.monotonic()
    for key in [k for k in _READERS if now - _USED.get(k, 0.0) >= idle or (paths is not None and k[0] not in paths)]:
        _READERS.pop(key).close(); _USED.pop(key, None)
        if key[1] == "movie":
            _LAST.clear()


def close_all():
    let_go(); _LAST.clear()


def stamp(path):
    """(size, time) of a file: another one when it was replaced; None when it is not there."""
    try:
        st = os.stat(path)
    except (OSError, TypeError):
        return None
    return st.st_size, st.st_mtime


def placed(img, size, fit="fit", bg=(0, 0, 0)):
    """The clip's picture in a frame of `size` (w, h): fit (the whole picture, bands of bg) or fill (edges cut off)."""
    from PIL import Image
    W, H = (int(v) for v in size); h, w = img.shape[:2]
    s = (min if fit != "fill" else max)(W / w, H / h)
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    im = Image.fromarray(img).resize((nw, nh), Image.LANCZOS if s < 1 else Image.BICUBIC)
    out = Image.new("RGB", (W, H), tuple(int(round(c)) for c in bg))
    out.paste(im, ((W - nw) // 2, (H - nh) // 2))
    return np.asarray(out)


_LAST = {}


def frame_at(part, t, size, bg=(0, 0, 0)):
    """The picture (H, W, 3) of a clip part at t seconds into the file, placed in size."""
    path = part.get("path") or ""
    r = reader(path); i = int(np.floor(float(t) * r.info["fps"] + 1e-6))
    key = (r.mark, i, tuple(size), part.get("fit", "fit"), tuple(bg))
    if _LAST.get("key") == key:
        return _LAST["img"]
    img = placed(r.frame(i), size, part.get("fit", "fit"), bg)
    if _KEEPERS:
        _LAST.update(key=key, img=img)
    else:
        close_all()
    return img


def refuse_over_clip(spec, paths, on_only=False):
    """2026-12-24: a movie is never saved over a recording that is in it (on_only: parts that are switched off don't count)."""
    here = {os.path.normcase(os.path.realpath(p)) for p in paths}
    for p in spec.get("shots") or []:
        f = p.get("path") if p.get("type") == "clip" and (p.get("on", True) or not on_only) else None
        if f and os.path.normcase(os.path.realpath(f)) in here:
            raise UserError(f"{os.path.basename(f)} is a video clip in this movie, so the movie can't be saved over it. "
                            "Give the movie another name.")


def new_clip(path):
    """A clip part of the whole file."""
    from .parts import new_part
    info = probe(path)
    return new_part("clip", path=os.path.abspath(path), duration=round(info["duration"], 4), seconds=round(info["duration"], 4))


def split_at(part, seconds_in):
    """Two clip parts: the first plays `seconds_in` seconds, the second the rest (each with its own from)."""
    import copy
    a, b = copy.deepcopy(part), copy.deepcopy(part)
    s = float(part.get("seconds") or 0)
    seconds_in = min(max(0.05, float(seconds_in)), s - 0.05)
    a["seconds"] = round(seconds_in, 4); b["from"] = round(start_of(part) + seconds_in, 4); b["seconds"] = round(s - seconds_in, 4)
    a["transition_to_next"] = "cut"; a["fade_out"] = 0.0; b["fade_in"] = 0.0
    return a, b


def note_path(movie_path):
    return os.path.splitext(movie_path)[0] + ".clip.json"


def write_note(movie_path, info):
    """The small file beside an exported clip: where it came from (for the methods file of the movie that uses it)."""
    with open(note_path(movie_path), "w", encoding="utf-8") as f:
        json.dump(dict(format="tomoreveal-clip", schema=1, **info), f, indent=1)


def read_note(movie_path):
    try:
        with open(note_path(movie_path), encoding="utf-8") as f:
            d = json.load(f)
        return d if d.get("format") == "tomoreveal-clip" else None
    except (OSError, ValueError):
        return None
