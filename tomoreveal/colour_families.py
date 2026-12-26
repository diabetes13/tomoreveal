"""Colours of the Painted look (PLAN-looks Phase 8): watercolour washes, and colour families, whose structures share a hue
(spec["look"]["style35"]["families"] = {name: {"hue", "structures", "hand"}})."""
import colorsys
import copy
import re

from . import naming
from .parts import class_spec

GREY_SATURATION = 0.12  # (after stage A) colours paler than this count as grey


def watercolour(rgb):
    """PLAN-looks 8: a watercolour wash: the hue kept, saturation 55-70 %, lightness 60-80 % (dark colours lifted); grey
    stays grey."""
    h, l, s = colorsys.rgb_to_hls(*[min(1.0, max(0.0, float(c))) for c in rgb])
    s2 = s if s < GREY_SATURATION else 0.55 + 0.15 * s
    return colorsys.hls_to_rgb(h, 0.60 + 0.20 * l, s2)


FAMILY_PULL = 0.6  # (the Painted look's family_pull) how far a structure's hue moves towards its family's hue


def towards_hue(rgb, deg, pull=FAMILY_PULL):
    """The colour with its hue moved `pull` of the way (the short way round) towards `deg`; grey stays grey."""
    h, l, s = colorsys.rgb_to_hls(*[min(1.0, max(0.0, float(c))) for c in rgb])
    if s < GREY_SATURATION:
        return rgb
    d = ((deg / 360.0 - h + 0.5) % 1.0) - 0.5
    return colorsys.hls_to_rgb((h + pull * d) % 1.0, l, s)


# PLAN-looks 8: colour families. Group automatically by name: (family, hue in degrees, name words / test)
FAMILIES = (("membranes", 40.0), ("filaments", 200.0), ("vesicles and organelles", 290.0), ("models", 130.0))
FILAMENT_WORDS = ("filament", "filaments", "fila", "actin", "microtubule", "microtubules", "mt", "mts", "tubulin", "fibre",
                  "fiber", "flagellum", "flagella", "pilus", "pili")
ORGANELLE_WORDS = ("vesicle", "vesicles", "ves", "granule", "granules", "organelle", "organelles", "mitochondria",
                   "mitochondrion", "endosome", "lysosome", "er", "golgi", "lipid", "droplet", "storage", "capsid",
                   "factory", "factories")


def family_hue(L35, key):
    """The hue (degrees) of the colour family structure `key` is in, or None."""
    for f in (L35.get("families") or {}).values():
        if key in (f.get("structures") or []):
            return float(f.get("hue", 0.0))
    return None


def _style35(spec):
    from .look import style35  # (look.py imports this module)
    return style35(spec)


def family_of(spec, key):
    """The name of the colour family structure `key` is in, or None."""
    for name, f in (_style35(spec).get("families") or {}).items():
        if key in (f.get("structures") or []):
            return name
    return None


def _families(spec):
    return copy.deepcopy(_style35(spec).get("families") or {})


def set_family(spec, key, name, hue=None):
    """Put structure `key` in family `name` by hand (None: in none); a family that does not exist yet is made (hue:
    given, else the Group automatically one, else 0). Group automatically leaves it there afterwards."""
    fams = _families(spec)
    for f in fams.values():
        f["structures"] = [k for k in f.get("structures") or [] if k != key]
        f["hand"] = [k for k in f.get("hand") or [] if k != key]
    if name is not None:
        f = fams.setdefault(name, {"hue": float(hue if hue is not None else dict(FAMILIES).get(name, 0.0)),
                                   "structures": [], "hand": []})
        f["structures"].append(key); f["hand"].append(key)
    _put_families(spec, fams)


def set_family_hue(spec, name, hue):
    fams = _families(spec)
    if name in fams:
        fams[name]["hue"] = float(hue) % 360.0
        _put_families(spec, fams)


def _put_families(spec, fams):
    st = spec.setdefault("look", {}).setdefault("style35", {})
    st["families"] = fams or None  # (a structure's family is not part of a look: the look stays as it is)


def auto_family(spec, ds, k):
    """The family Group automatically gives structure id k by its name, or None."""
    from .look import is_membrane
    key = ds.classes[k]["key"]; name = class_spec(spec, ds, k).get("name", ds.classes[k]["name"])
    if str(key).startswith("model:"):
        return "models"
    if is_membrane(spec, key, name) and not re.search(r"vesic", (name or "").lower()) and not naming.vesicular(name):
        return "membranes"
    words = re.findall(r"[a-z]+", (name or "").lower())
    if any(w in FILAMENT_WORDS for w in words):
        return "filaments"
    if any(w in ORGANELLE_WORDS or w.startswith(("vesic", "vesc")) or w.startswith("granul") for w in words) or naming.encloses(name):
        return "vesicles and organelles"
    return None


def group_families(spec, ds):
    """Group automatically: every shown structure into a family by its name (membranes; filaments; vesicles, granules
    and organelles; models). Structures put in a family by hand stay where they are; families keep their hue."""
    fams = _families(spec)
    hand = {k for f in fams.values() for k in f.get("hand") or []}
    for f in fams.values():
        f["structures"] = [k for k in f.get("structures") or [] if k in hand]
    for k, c in ds.classes.items():
        if c.get("background") or c["key"] in hand:
            continue
        name = auto_family(spec, ds, k)
        if name is not None:
            f = fams.setdefault(name, {"hue": dict(FAMILIES)[name], "structures": [], "hand": []})
            f["structures"].append(c["key"])
    _put_families(spec, {n: f for n, f in fams.items() if f["structures"] or f.get("hand")})
