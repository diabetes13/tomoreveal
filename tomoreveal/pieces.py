"""Movie pieces (PLAN-3.7 Phase 16, R27): make again only the parts of a movie whose pictures changed. No Qt.

A movie is cut into pieces at part boundaries (a transition belongs to the part it leads into); a part longer than
MAX_FRAMES frames is cut again every MAX_FRAMES frames counted from its start, so a longer part never shifts the pieces
after it. Each piece is encoded on its own (so it starts on a key frame) and kept in the piece store under a key: a hash
of everything that changes its pictures. A later movie with a piece of the same key reuses the file; the pieces are
joined without encoding them again (encode.join).

The key (piece_key) is made of, for every frame of the piece: the frame state with part ids replaced by a digest of that
part's settings (ids, split_from and the place on the timeline left out: a split or a moved part keeps its keys), the
part before it in a transition, the labels shown (a Hold or a step goes on with those of the parts before it), the arrows and text the frame shows, and the next frame when motion blur is on; and once
per piece, `context`: the movie-wide settings (the spec without its parts and arrows), the output settings, the data's
fingerprint, the files of models and clips (size and time), and the versions of TomoReveal, its pictures, the surfaces,
VTK and FFmpeg, and the renderer (graphics card or processor). No in-memory ids.
"""
import hashlib
import json
import os
import shutil
import time

import numpy as np

MAX_FRAMES = 300
STORE = "movie_pieces"
DEFAULT_GB = 20
BOOKKEEPING = ("id", "split_from")  # a part's keys that change no picture
# frame fields that are only there when some part uses them: empty, they draw exactly as when missing (a first part
# look gives every frame "lk": {}), so the other parts keep their keys
EMPTY_AS_MISSING = ("lk", "lkfrom", "vis", "near", "ann", "om", "om2", "vgo", "cutq", "cuts", "pop", "mch", "mfx", "mor", "mpl")


def _default(o):
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def _h(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=_default).encode()).hexdigest()


def layout(frames, max_frames=MAX_FRAMES):
    """[(start, end)] (end exclusive): a new piece where the part changes, and every max_frames frames of a part."""
    out, a = [], 0
    for i in range(1, len(frames) + 1):
        if i == len(frames) or frames[i].get("part") != frames[a].get("part") or i - a >= max_frames:
            out.append((a, i)); a = i
    return out


def _file_facts(path):
    try:
        st = os.stat(path)
        return [os.path.basename(path), st.st_size, int(st.st_mtime)]
    except OSError:
        return [os.path.basename(path or ""), None, None]


def part_files(part):
    """[[name, size, time]] of the files a part draws: a clip's movie, a card's pictures."""
    from .cards import pictures_of
    return [_file_facts(f) for f in ([part.get("path")] if part.get("type") == "clip" else pictures_of(part) if part.get("type") == "card" else [])]


def files_of_movie(spec):
    """The same for every file a movie draws, its models' too (for Continue, encode.settings_hash)."""
    return [_file_facts(m.get("path")) for m in spec.get("models") or [] if isinstance(m, dict)] + \
        [f for p in spec.get("shots") or [] if isinstance(p, dict) for f in part_files(p)]


def part_digests(spec):
    """{part id: digest of what the part draws}; clips and cards with pictures also by their files' size and time."""
    out = {}
    for p in spec.get("shots") or []:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        body = {k: v for k, v in p.items() if k not in BOOKKEEPING}
        files = part_files(p)
        if files:
            body["_files"] = files
        out[p["id"]] = _h(body)[:24]
    return out


def _renamed(x, names):
    """x with every part id (and "<id>:in") replaced by its part's digest."""
    if isinstance(x, dict):
        return {(names.get(k, k) if isinstance(k, str) else k): _renamed(v, names) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_renamed(v, names) for v in x]
    if isinstance(x, str):
        if x in names:
            return names[x]
        if x.endswith(":in") and x[:-3] in names:
            return names[x[:-3]] + ":in"
    return x


def versions(ren=None):
    """The program's part of the context: TomoReveal, picture and surface versions, VTK, FFmpeg, the renderer."""
    from . import encode, surface_cache
    from .common import __version__
    out = dict(app=__version__, picture=encode.PICTURE_VERSION, surfaces=surface_cache.VERSION.decode())
    try:
        import vtk
        out["vtk"] = vtk.vtkVersion.GetVTKVersion()
    except Exception:  # noqa: BLE001
        out["vtk"] = None
    out["ffmpeg"] = encode.ffmpeg_version()
    if ren is not None:  # processor (OSMesa) or graphics card (X / EGL) by the kind of window (VTK crashed when asked
        # for the card's name before the first picture, and the answer would then change after it)
        rw = getattr(getattr(ren, "pl", None), "ren_win", None)
        out["renderer"] = type(rw).__name__ if rw is not None else type(ren).__name__
    return out


def context(spec, ds, formats, size, fps, alpha, frames_dir, ren=None):
    """What every piece of this movie shares."""
    wide = {k: v for k, v in spec.items() if k not in ("shots", "annotations", "output")}
    o = dict(spec.get("output") or {}); o.pop("formats", None)
    files = [_file_facts(m.get("path")) for m in spec.get("models") or [] if isinstance(m, dict)]
    data = dict(shape=list(ds.shape), tomo=getattr(ds, "tomo_name", None),
                keys=sorted(c["key"] for c in ds.classes.values()), fp=ds.fingerprint()) if ds is not None else None
    return _h(dict(wide=wide, output=o, formats=formats, size=list(size), fps=fps, alpha=bool(alpha),
                   data=data, files=files, program=versions(ren)))


def _plain(f):
    return {k: v for k, v in f.items() if k != "shot" and not (k in EMPTY_AS_MISSING and not v)}


def piece_key(spec, frames, a, b, ctx, blur=False, digests=None):
    """The key of frames[a:b] (see the module text)."""
    names = digests if digests is not None else part_digests(spec)
    order = [p["id"] for p in spec.get("shots") or [] if p.get("on", True)]
    anns = {x.get("id"): x for x in spec.get("annotations") or [] if isinstance(x, dict)}
    from .overlays import NAMES, part_choice
    body, said = [], {}

    def labels(pid):  # (E-04: also the choices a part goes on with, which its own settings do not show)
        if pid not in said:
            said[pid] = [part_choice(spec, pid, n) for n in NAMES]
        return said[pid]
    for i in range(a, b):
        f = frames[i]; pid = f.get("part")
        before = None; seen = [labels(pid)]
        if f.get("phase") == "transition" and pid in order and order.index(pid) > 0:
            before = names.get(order[order.index(pid) - 1]); seen.append(labels(order[order.index(pid) - 1]))
        for k in ("blend", "dissolve_to"):  # (the frame drawn together with this one)
            o = (f.get(k) or {}).get("src") if k == "blend" else f.get(k)
            if isinstance(o, dict):
                seen.append(labels(o.get("part")))
        shown = sorted((f.get("ann") or {}).keys()) if isinstance(f.get("ann"), dict) else []
        item = dict(f=_renamed(_plain(f), names), before=before, labels=seen,
                    ann=[_renamed(anns.get(x), names) for x in shown])
        if blur and i + 1 < len(frames):
            item["next"] = _renamed(_plain(frames[i + 1]), names)
        body.append(item)
    return _h(dict(ctx=ctx, n=b - a, frames=body))[:32]


# ---- the store ----

def cache_prefs(value):
    """Preferences ▸ Making movies, from a settings getter value(key, default) (QSettings.value): (reuse on, folder or
    None = TomoReveal's own, size limit in GB or None = no limit). The window and `tomoreveal render --reuse` both read
    the settings through here (review 2026-12-10, T4)."""
    on = str(value("movie/reuse", False)).lower() in ("true", "1")
    folder = value("movie/cache_dir", "") or None
    try:
        gb = int(float(value("movie/cache_gb", DEFAULT_GB)))
    except (TypeError, ValueError):
        gb = DEFAULT_GB
    return on, folder, (gb if gb > 0 else None)


def store_dir(base=None):
    """The store: always a folder of its own ("movie_pieces") inside the folder chosen in Preferences (or TomoReveal's own
    folder), never the chosen folder itself: clear() and prune() remove what is in the store."""
    if not base:
        from .project import data_dir
        base = data_dir()
    return os.path.join(base, STORE)


def _is_piece(d):
    """A folder that the store made: it holds a meta.json (only these are ever removed). Never a link: a link inside the
    store leads to someone else's files (review 2026-12-10: Clear and prune deleted folders outside the store)."""
    return not os.path.islink(d) and os.path.isdir(d) and os.path.isfile(os.path.join(d, "meta.json"))


def _subfolders(root):
    """The store's two-letter folders, never through a link."""
    try:
        names = os.listdir(root)
    except OSError:
        return []
    return [n for n in names if n != "tmp" and not os.path.islink(os.path.join(root, n)) and os.path.isdir(os.path.join(root, n))]


def piece_dir(base, key):
    return os.path.join(store_dir(base), key[:2], key)


def has(base, key, formats, pictures=False):
    """The piece is there, complete, with a file for every format (and its pictures when asked)."""
    d = piece_dir(base, key)
    try:
        meta = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not all(os.path.isfile(os.path.join(d, meta.get("files", {}).get(f, "-"))) for f in formats):
        return False
    return not pictures or bool(meta.get("pictures"))


def files_of(base, key):
    d = piece_dir(base, key)
    meta = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
    return {f: os.path.join(d, name) for f, name in meta["files"].items()}, meta


def touch(base, key):
    try:
        os.utime(os.path.join(piece_dir(base, key), "meta.json"))
    except OSError:
        pass


def new_piece(base, key):
    """A fresh folder to write a piece into (put in place by commit)."""
    tmp = os.path.join(store_dir(base), "tmp", f"{key}.{os.getpid()}.{int(time.time() * 1000)}")
    os.makedirs(tmp, exist_ok=True)
    return tmp


def commit(base, key, tmp, files, n, pictures=False):
    """Put a finished piece in the store (files: {format: name in tmp})."""
    with open(os.path.join(tmp, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(dict(files=files, frames=n, pictures=pictures, made=time.time()), f)
    d = piece_dir(base, key)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    if os.path.isdir(d):  # (made by another window meanwhile)
        shutil.rmtree(d, ignore_errors=True)
    os.replace(tmp, d)


def discard(tmp):
    shutil.rmtree(tmp, ignore_errors=True)


def usage(base=None):
    """(bytes, pieces) in the store."""
    root = store_dir(base); total = n = 0
    for dirpath, _, names in os.walk(root):
        for nm in names:
            try:
                total += os.path.getsize(os.path.join(dirpath, nm))
            except OSError:
                pass
            n += nm == "meta.json"
    return total, n


def prune(base=None, limit_gb=DEFAULT_GB, keep=()):
    """Remove the pieces used longest ago until the store is under limit_gb (None: no limit); never those in keep."""
    if limit_gb is None:
        return 0
    root = store_dir(base); items = []
    for sub in _subfolders(root):
        for key in os.listdir(os.path.join(root, sub)):
            d = os.path.join(root, sub, key)
            if not _is_piece(d):  # (anything else in the folder is left alone)
                continue
            try:
                t = os.path.getmtime(os.path.join(d, "meta.json"))
            except OSError:
                t = 0
            size = sum(os.path.getsize(os.path.join(dp, nm)) for dp, _, ns in os.walk(d) for nm in ns
                       if not os.path.islink(os.path.join(dp, nm)))
            items.append((t, size, key, d))
    total = sum(s for _, s, _, _ in items); limit = float(limit_gb) * 1e9; removed = 0
    for t, size, key, d in sorted(items):
        if total <= limit:
            break
        if key in keep:
            continue
        shutil.rmtree(d, ignore_errors=True); total -= size; removed += 1
    return removed


def clear(base=None):
    """Remove every kept piece (the movies themselves are elsewhere and are not touched)."""
    root = store_dir(base)
    if not os.path.isdir(root):
        return
    t = os.path.join(root, "tmp")
    if os.path.isdir(t) and not os.path.islink(t):
        shutil.rmtree(t, ignore_errors=True)
    for sub in _subfolders(root):
        d = os.path.join(root, sub)
        for key in os.listdir(d):
            if _is_piece(os.path.join(d, key)):
                shutil.rmtree(os.path.join(d, key), ignore_errors=True)
        try:
            os.rmdir(d)  # (only when nothing else is in it)
        except OSError:
            pass
    try:
        os.rmdir(root)
    except OSError:
        pass
