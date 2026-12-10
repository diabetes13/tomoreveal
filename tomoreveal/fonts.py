"""Fonts on this computer (PLAN-3.7 13.2, R13): found once (in the window: in the background), cached in TomoReveal's
folder, read with Pillow, grouped per family into regular / bold / italic / bold italic.

`face(family, px, bold, italic)` -> (ImageFont, slant): slant is True when the family has no italic face (the caller
slants the regular one). family None is the font TomoReveal has always used (render.get_font: DejaVu Sans, Arial,
Helvetica, matplotlib's DejaVu Sans, Pillow's own), so texts without a chosen font draw exactly as before. A family
that is not on this computer falls back to that font; `missing()` names such families (the window says so once).
"""
import json
import os
import sys
import threading

COMMON = ("DejaVu Sans", "DejaVu Serif", "Liberation Sans", "Liberation Serif", "Arial", "Helvetica", "Times New Roman",
          "Georgia", "Verdana", "Calibri", "Cambria", "Segoe UI", "Lato", "Noto Sans", "Noto Serif", "Open Sans",
          "Roboto", "Source Sans Pro", "Source Sans 3", "Ubuntu", "Fira Sans", "IBM Plex Sans", "Inter")
EXTS = (".ttf", ".otf", ".ttc", ".otc")
_LOCK = threading.RLock()  # (face() holds it around table(): no gap for the scan to start in)
_TABLE = None
_MISSING = set()
_CACHE = {}


def folders():
    """The usual font folders of this system."""
    home = os.path.expanduser("~")
    if sys.platform.startswith("win"):
        win = os.environ.get("WINDIR", r"C:\Windows")
        return [os.path.join(win, "Fonts"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    if sys.platform == "darwin":
        return ["/System/Library/Fonts", "/Library/Fonts", os.path.join(home, "Library", "Fonts")]
    return ["/usr/share/fonts", "/usr/local/share/fonts", os.path.join(home, ".local", "share", "fonts"), os.path.join(home, ".fonts")]


def _files(dirs):
    out = []
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        for root, _sub, names in os.walk(d):
            for n in names:
                if n.lower().endswith(EXTS):
                    out.append(os.path.join(root, n))
    return sorted(out)


def _kind(style):
    """(key, rank) of a face's style: key regular / bold / italic / bolditalic; a lower rank is a plainer face (Bold
    before Black, Regular before Medium before Light), so each family gets its usual four faces."""
    words = (style or "").lower().replace("-", " ").split()
    italic = any(w in ("italic", "oblique") for w in words)
    rest = [w for w in words if w not in ("italic", "oblique")]
    weight = " ".join(rest)
    if weight in ("bold",):
        return ("bold" + ("italic" if italic else "")), 0
    if weight in ("black", "heavy", "extrabold", "extra bold", "ultrabold"):
        return ("bold" + ("italic" if italic else "")), 3
    rank = {"": 0, "regular": 0, "book": 1, "normal": 1, "roman": 1, "medium": 2}.get(weight, 6)
    return ("italic" if italic else "regular"), rank


def _name_rank(path):
    """A tie-break from the file name, for files whose style name says less than their name (Ubuntu-B.ttf says
    "Regular"): Regular files first, short weight letters (B, L, M, C, LI ...) last."""
    stem = os.path.splitext(os.path.basename(path))[0]; tail = stem.rsplit("-", 1)[1] if "-" in stem else ""
    if tail.lower() in ("regular", "r", "book", "roman"):
        return -0.5
    if tail in ("B", "L", "M", "C", "Th", "BI", "LI", "MI", "RI", "BlackItalic", "Black", "Light", "Thin", "Medium"):
        return 1.0
    return 0.3 if "[" in stem else 0.2


def faces_of(path):
    """[(family, style, index)] of a font file; every face of a .ttc collection (by index)."""
    from PIL import ImageFont
    out = []
    for i in range(64):
        try:
            fam, sty = ImageFont.truetype(path, 10, index=i).getname()
        except (OSError, ValueError):
            break
        out.append((fam, sty, i))
        if not path.lower().endswith((".ttc", ".otc")):
            break
    return out


def scan(dirs=None):
    """{family: {"regular" | "bold" | "italic" | "bolditalic": [path, index]}} of the fonts in dirs."""
    best = {}
    for path in _files(dirs or folders()):
        for fam, sty, i in faces_of(path):
            if not fam:
                continue
            key, rank = _kind(sty); rank += _name_rank(path)
            got = best.setdefault(fam, {}).get(key)
            if got is None or rank < got[0]:
                best[fam][key] = (rank, [path, i])
    table = {}
    for fam, f in best.items():
        t = {k: v[1] for k, v in f.items()}
        if "regular" not in t:
            t["regular"] = t.get("bold") or t.get("italic") or t.get("bolditalic")
        if t.get("regular") is not None:
            table[fam] = t
    return table


def _cache_path():
    from .project import data_dir
    return os.path.join(data_dir(), "fonts.json")


def _signature(dirs):
    """Changes when fonts are added or removed (the folders' modification times and file counts)."""
    sig = []
    for d in dirs:
        if os.path.isdir(d):
            n = 0; t = os.path.getmtime(d)
            for root, sub, names in os.walk(d):
                n += len(names); t = max(t, os.path.getmtime(root))
            sig.append([d, n, round(t, 1)])
    return sig


def table(refresh=False):
    """The fonts of this computer, from the cache in TomoReveal's folder when it is still right (else scanned)."""
    global _TABLE
    with _LOCK:
        if _TABLE is not None and not refresh:
            return _TABLE
        dirs = folders(); sig = _signature(dirs); path = None
        try:
            path = _cache_path()
            with open(path, encoding="utf-8") as f:
                got = json.load(f)
            if not refresh and isinstance(got, dict) and got.get("signature") == sig and isinstance(got.get("fonts"), dict):
                _TABLE = {k: v for k, v in got["fonts"].items() if isinstance(v, dict)}; return _TABLE
        except (OSError, ValueError, ImportError, AttributeError):  # (a damaged cache is scanned again)
            pass
        _TABLE = scan(dirs)
        if path:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"signature": sig, "fonts": _TABLE}, f)
            except OSError:
                pass
        return _TABLE


def warm():
    """Find the fonts in a background thread (the window calls this at start)."""
    threading.Thread(target=table, daemon=True).start()


def families():
    return sorted(table(), key=str.lower)


def common():
    """The common fonts that are on this computer (the short list), TomoReveal's own first."""
    have = table()  # (DejaVu Sans is always offered: TomoReveal falls back to its own copy, from matplotlib)
    return ["DejaVu Sans"] + [f for f in COMMON[1:] if f in have]


def missing():
    return sorted(_MISSING)


def face(family, px, bold=False, italic=False):
    """(ImageFont, slant) of a family at px (may be fractional with Pillow 10.1 or later)."""
    from PIL import ImageFont
    key = (family, px, bool(bold), bool(italic))
    if key in _CACHE:
        return _CACHE[key]
    out = None; keep = True
    if not _new_pillow():  # Pillow before 10.1 takes whole pixel sizes only
        px = max(1, int(round(px)))
    if family not in (None, "", "DejaVu Sans"):
        if not _LOCK.acquire(blocking=False):  # being scanned: never wait for it (the window would freeze); the usual
            keep = False                        # font until it is ready
        else:
            try:
                f = table().get(family)
            finally:
                _LOCK.release()
            if f is None:
                _MISSING.add(family)
            else:
                want = ("bold" if bold else "") + ("italic" if italic else "") or "regular"
                got = f.get(want); slant = False
                if got is None and italic:
                    got = f.get("bold" if bold else "regular") or f.get("regular"); slant = True
                if got is None:
                    got = f.get("regular") or next(iter(f.values()), None)
                try:
                    out = (ImageFont.truetype(got[0], px, index=int(got[1])), slant)
                except (OSError, ValueError, TypeError, IndexError):
                    _MISSING.add(family); out = None
    if out is None:
        out = _default(px, bold, italic)
    if not keep:
        return out
    if len(_CACHE) > 400:
        _CACHE.clear()
    _CACHE[key] = out
    return out


def _new_pillow():
    import PIL
    try:
        return tuple(int(x) for x in PIL.__version__.split(".")[:2]) >= (10, 1)
    except ValueError:
        return True


def _default(px, bold, italic):
    """The font TomoReveal has always used; italic: DejaVu Sans Oblique (also in matplotlib), else slanted."""
    from .render import get_font
    if not italic:
        return get_font(px, bold), False
    from PIL import ImageFont
    name = "DejaVuSans-BoldOblique.ttf" if bold else "DejaVuSans-Oblique.ttf"
    for cand in (name, ):
        try:
            return ImageFont.truetype(cand, px), False
        except OSError:
            pass
    try:
        import matplotlib
        return ImageFont.truetype(os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data/fonts/ttf", name), px), False
    except Exception:
        return get_font(px, bold), True
