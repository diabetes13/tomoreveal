"""Project files (.tomoreveal): where the data files are, what is switched on, and every movie setting.

A project stores paths, never data. It is UTF-8 JSON, indented. `schema` is an integer; `migrate_project` upgrades
older files step by step and refuses newer ones. Unknown keys are kept and written back unchanged.
"""
import copy
import datetime
import hashlib
import json
import os

from . import map_axes
from .common import UserError, __version__, norm_path, pid_alive, still_running, this_process  # noqa: F401 (pid_alive: its old place)
from .surface_styles import used as _styles_used
from .annotations import styles_used as _text_styles_used

FORMAT = "tomoreveal-project"
SCHEMA = 3  # the highest schema this version opens; projects that need no new feature are still written as PLAIN
PLAIN = 2   # 3.6.2 / 3.7 / 3.8.0 open it

# PLAN-3.7 rules ("Older versions must not play a newer project wrongly"): a project lists the features it uses that an
# older version would play wrong (`"requires"`), and gets schema 3 only then. Every version refuses a project that needs
# a feature it doesn't know, and names it. Each entry: name -> (plain words for the message, test on the spec).
# New features add themselves here (their phase says so); names are never reused.
def _new_look(spec):
    """Whether the movie's look, or a part's, uses settings new in 3.15 (missing or default ones draw as before)."""
    from .look import part_style35, style35
    owns = [p["look"] for p in spec.get("shots") or [] if isinstance(p, dict) and isinstance(p.get("look"), dict)]
    for L in [style35(spec)] + [part_style35(spec, o) for o in owns]:
        if L.get("shading", "smooth") != "smooth" or L.get("palette", "own") != "own":
            return True
        if any(float(L.get(k) or 0.0) > 0 for k in ("glow", "granulation", "edge_pool", "paper", "outline_wobble")):
            return True
    return False


FEATURES = {
    "part_flat_sheet": ("flat sheets in a part",  # Phase 3: a part's Smoother membranes "flat sheet"
                        lambda spec: any(((p.get("look") or {}).get("soften") == 4) for p in spec.get("shots") or []
                                         if isinstance(p, dict))),
    "span": ("parts split in two",  # PLAN-3.7 Phase 7: an older version would play each piece as the whole part
             lambda spec: any(isinstance(p, dict) and isinstance(p.get("span"), dict) for p in spec.get("shots") or [])),
    "cuts": ("cuts of some structures (boxes, planes, slabs, wedges)",  # PLAN-3.7 10.1: an older version would show
             lambda spec: bool(spec.get("cuts"))),                    # them whole
    "colour_tuning": ("brighter, darker or stronger structure colours",  # 2026-12-13: an older version would draw
                      lambda spec: any(abs(float((((spec.get("look") or {}).get("style35") or {}).get(k, 1.0)) or 1.0) - 1.0) > 1e-6
                                       for k in ("brightness", "colour_strength"))),  # the colours as they are
    "model_closeup": ("models with more detail from close up",  # 2026-12-13: an older version would keep the far view
                      lambda spec: any(isinstance(m, dict) and ((m.get("look") or {}).get("close") or "same") != "same"
                                       for m in spec.get("models") or [])),
    "tilted_boxes": ("cut boxes tilted to an angle",  # 2026-12-13: an older version would cut with a straight box
                     lambda spec: any(isinstance(c, dict) and isinstance(c.get("tilted"), dict) for c in spec.get("cuts") or [])),
    "solid_caps": ("solid cut faces",  # after PLAN-3.7 (10.4.2): an older version would leave the cut open
                   lambda spec: any(isinstance(c, dict) and c.get("cap") == "solid" for c in spec.get("cuts") or [])),
    "fills": ("fills: the inside of structures filled for illustration",  # PLAN-looks 10: an older version would
              lambda spec: any(isinstance(f, dict) and f.get("source") for f in spec.get("fills") or [])),  # drop them
    "section": ("painted cross-sections",  # PLAN-looks 8.4: an older version would show the part as an ordinary still
                lambda spec: any(isinstance(p, dict) and isinstance(p.get("section"), dict) and p["section"].get("on")
                                 for p in spec.get("shots") or [])),
    "looks_315": ("drawn, painted or shiny looks (Cel, Cartoon, Clay, Painted, Wax ...)",  # 3.15: an older version would
                  lambda spec: _new_look(spec)),  # draw them as another look
    "removed_structures": ("structures removed from the project",  # 5.3: an older version would bring them back
                           lambda spec: bool(spec.get("removed"))),
    "structure_order": ("an order of the structures",  # 5.1: the legend would be in another order
                        lambda spec: bool(spec.get("order"))),
    "legend_order": ("a legend order of its own",  # 5.2
                     lambda spec: (((spec.get("overlays") or {}).get("legend") or {}).get("own_order") is not None
                                   or bool(((spec.get("overlays") or {}).get("legend") or {}).get("left_out")))),
    "camera_moves": ("camera moves around other axes (turn, wobble, bank)",  # Phase 9: an older version would play
                     lambda spec: any(isinstance(p, dict) and isinstance(p.get("move"), dict)  # a plain spin or rock instead
                                      for p in spec.get("shots") or [])),
    "turn_centre_point": ("turns around a clicked point",  # Phase 9: an older version would turn around the middle
                          lambda spec: any(isinstance(p, dict) and isinstance(p.get("centre"), list)
                                           for p in spec.get("shots") or [])),
    "fade_near": ("structures that fade while the camera passes them",  # Phase 9.4: an older version would fly
                  lambda spec: any(isinstance(p, dict) and p.get("fade_near")    # straight through them
                                   for p in spec.get("shots") or [])),
    "label_places": ("labels in places of their own in some parts",  # 5.2: an older version would draw them elsewhere
                     lambda spec: any(isinstance(p, dict) and isinstance(p.get("overlay_place"), dict) and p["overlay_place"]
                                      for p in spec.get("shots") or [])),
    "equal_voxels": ("voxels that are not cubes, drawn in their true shape",  # 24 Dec 2026: an older version would show the
                     lambda spec: bool(spec.get("equal_voxels"))),            # volume squashed, with every place beside it
    "part_opacity": ("structures see-through in some parts only",  # 2026-12-13: an older version would draw them
                     lambda spec: any(isinstance(p, dict) and p.get("opacity") for p in spec.get("shots") or [])),  # as in the movie
    "model_chains": ("chains of a model hidden in some parts only",  # 2026-12-16: an older version would show them
                     lambda spec: any(isinstance(p, dict) and p.get("chains_hidden") for p in spec.get("shots") or [])),
    "chain_moves": ("chains of a model flying, shrinking or sinking, or put together one by one",  # 2026-12-16
                    lambda spec: any(isinstance(p, dict) and (p.get("chains_go") or p.get("assemble") or p.get("chain_look"))
                                     for p in spec.get("shots") or [])),
    "model_morph": ("one model turning into another",  # 2026-12-16: an older version would show neither change
                    lambda spec: any(isinstance(p, dict) and isinstance(p.get("morph"), dict) for p in spec.get("shots") or [])),
    "model_swap": ("close-ups where a segmentation turns into a model",  # 2026-12-13: an older version would show both
                   lambda spec: any(isinstance(p, dict) and isinstance(p.get("swap"), dict) for p in spec.get("shots") or [])),
    "path_look_from": ("camera paths through points seen from their own angle",  # 2026-12-15: an older version would
                       lambda spec: any(isinstance(p, dict) and isinstance(p.get("look_from"), dict)  # use the main view's
                                        for p in spec.get("shots") or [])),
    "peel": ("structures that fade away slowly over a part",  # PLAN-3.7 10.3: an older version would hide them at once
             lambda spec: any(isinstance(p, dict) and p.get("peel") for p in spec.get("shots") or [])),
    "slice_region": ("close-ups of a region of the slice",  # PLAN-3.7 10.5: an older version would show the whole slice
                     lambda spec: any(isinstance(p, dict) and isinstance(p.get("slice_region"), dict)
                                      for p in spec.get("shots") or [])),
    "slice_crop": ("the slice cropped in some parts",  # PLAN-3.7 10.5: an older version would show the whole slice
                   lambda spec: any(isinstance(p, dict) and isinstance(p.get("slice_crop"), dict)
                                    for p in spec.get("shots") or [])),
    "any_angle": ("slides along any angle",  # after PLAN-3.7 (10.2.5): an older version would slide along Z
                  lambda spec: any(isinstance(p, dict) and p.get("type") == "slide" and p.get("slice_axis") == "any"
                                   for p in spec.get("shots") or [])),
    "inset": ("a zoomed-in picture of a slice crop",  # after PLAN-3.7 (10.5.2): an older version would leave it out
              lambda spec: any(isinstance(p, dict) and isinstance(p.get("slice_crop"), dict)
                               and isinstance(p["slice_crop"].get("inset"), dict) for p in spec.get("shots") or [])),
    "slice_thickness": ("slices averaged over their neighbours",  # PLAN-3.7 10.6: an older version would show one slice
                        lambda spec: (((spec.get("style") or {}).get("slice_thickness") or 1) != 1
                                      or any(isinstance(p, dict) and p.get("slice_thickness") not in (None, 1)
                                             for p in spec.get("shots") or []))),
    "lift_explode": ("objects lifted out or moved apart",  # after PLAN-3.7 (11.5): an older version would spin them
                     lambda spec: any(isinstance(p, dict) and isinstance(p.get("object_move"), dict)
                                      and ((p["object_move"].get("move") or {}).get("kind") in ("lift", "explode"))
                                      for p in spec.get("shots") or [])),
    "model_forms": ("a model drawn or coloured its own way in some parts (cartoon, sticks, by element ...)",  # 2026-12-17:
                    lambda spec: any(isinstance(p, dict) and isinstance(p.get("look"), dict)  # an older version draws it
                                     and (p["look"].get("models") or p["look"].get("model_colours"))  # as everywhere
                                     for p in spec.get("shots") or [])),
    "model_steps": ("a model moved, turned or resized in some parts",  # 2026-12-17: an older version keeps it in place
                    lambda spec: any(isinstance(p, dict) and p.get("model_place") for p in spec.get("shots") or [])),
    "part_groups": ("groups of parts played faster or slower",  # 2026-12-18: an older version plays them as set
                    lambda spec: any(isinstance(g, dict) and g.get("speed", 1) != 1 for g in spec.get("part_groups") or [])),
    "steps": ("steps that move to a camera of their own",  # 2026-12-17: an older version would hold still
              lambda spec: any(isinstance(p, dict) and p.get("type") == "hold" and p.get("step_camera")
                               for p in spec.get("shots") or [])),
    "object_fade": ("objects that fade away on their own",  # 2026-12-17 (peel away clicked objects): an older version
                    lambda spec: any(isinstance(p, dict) and isinstance(p.get("object_move"), dict)  # would spin them
                                     and ((p["object_move"].get("move") or {}).get("kind") == "fade")
                                     for p in spec.get("shots") or [])),
    "own_axis": ("objects that turn about their own long axis",  # 2026-12-19: an older version would turn them about Z
                 lambda spec: any(isinstance(p, dict) and isinstance(p.get("object_move"), dict)
                                  and (p["object_move"].get("move") or {}).get("axis") == "own"
                                  for p in spec.get("shots") or [])),
    "object_moves": ("objects that turn on their own",  # PLAN-3.7 11.1: an older version would leave them still
                     lambda spec: any(isinstance(p, dict) and isinstance(p.get("object_move"), dict) and p["object_move"].get("items")
                                      for p in spec.get("shots") or [])),
    "go_styles": ("structures that shrink, sink or pop",  # 11.4: an older version would fade them
                  lambda spec: any(isinstance(p, dict) and p.get("go") in ("shrink", "sink", "pop") for p in spec.get("shots") or [])),
    "text_styles": ("fonts, styled words, filled shapes or new arrow shapes",  # PLAN-3.7 13: an older version would
                    lambda spec: _text_styles_used(spec)),  # draw plain text and plain lines
    "surface_styles": ("mesh styles or colours from a measurement",  # PLAN-3.7 12: an older version would draw
                       lambda spec: _styles_used(spec)),  # plain surfaces
    "clips": ("video clips",  # PLAN-3.7 15: an older version would refuse the part
              lambda spec: any(isinstance(p, dict) and p.get("type") == "clip" for p in spec.get("shots") or [])),
    "camera_track": ("a camera made in Blender",  # 2026-12-24: an older version has no points to fly through
                     lambda spec: any(isinstance(p, dict) and isinstance(p.get("source"), dict) and p["source"].get("kind") == "track"
                                      for p in spec.get("shots") or [])),
    "models": ("models (atomic models, maps or meshes)",  # PLAN-3.7 14: an older version would leave them out
               lambda spec: any(isinstance(m, dict) and m.get("id") for m in spec.get("models") or [])),
    "slice_axis": ("slides along X or Y",  # PLAN-3.7 10.2: an older version would slide along Z
                   lambda spec: any(isinstance(p, dict) and p.get("type") == "slide" and p.get("slice_axis") in ("x", "y")
                                    for p in spec.get("shots") or [])),
}


def _rolled(view):
    """A view turned freely (view["rot"]) so that it has a roll: older versions play only its tilt and az (the nearest
    upright view), so it would look different there (review 2026-12-09). A free view without a roll plays the same."""
    import numpy as np
    from .orient import axes, view_rot
    q = view_rot(view)
    if q is None:
        return False
    back, up = axes(q); side = np.cross([0.0, 0.0, 1.0], back); n = float(np.linalg.norm(side))
    return n > 1e-6 and abs(float(np.dot(up, side / n))) > 1e-3


def _free_views(spec):
    views = [spec.get("view")] + [p.get("view") for p in spec.get("shots") or [] if isinstance(p, dict)]
    return any(isinstance(v, dict) and _rolled(v) for v in views)


FEATURES["free_views"] = ("views turned freely (with a roll)", _free_views)  # free rotation: an older version would show
# the nearest upright view


OBJECT_NUMBERS = "object_numbers"


def _file_numbers(spec):
    from .object_numbers import named
    return bool((spec.get("flip") or spec.get("bin") in (2, 4) or spec.get("equal_voxels")) and named(spec))


FEATURES["map_axes"] = map_axes.FEATURE
FEATURES[OBJECT_NUMBERS] = ("single objects in a volume shown flipped, smaller or drawn out", _file_numbers)


def requires_of(spec):
    """The features of FEATURES this spec uses, sorted (empty: any version from 3.6.2 plays it as it should)."""
    if not isinstance(spec, dict):
        return []
    return sorted(name for name, (_, used) in FEATURES.items() if used(spec))


def feature_words(name):
    """Plain words for a feature in messages (a feature of a newer version: its own name, underscores as spaces)."""
    return FEATURES[name][0] if name in FEATURES else str(name).replace("_", " ")
EXT = ".tomoreveal"
KEY_PREFIXES = ("file:", "session:", "dragonfly:", "labels:", "scores:")


# ---------------------------------------------------------------------------------------------------------------
# files on disk
# ---------------------------------------------------------------------------------------------------------------
def fingerprint(path, chunk=1 << 20):
    """sha256 of the first and last MiB and the size: quick, and changes when the file is replaced or edited."""
    size = os.path.getsize(path); h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(chunk))
        if size > chunk:
            f.seek(max(chunk, size - chunk)); h.update(f.read(chunk))
    return h.hexdigest()


def file_entry(key, kind, path, project_path=None, fingerprints=True, **extra):
    """One source of a project: the absolute path, the path relative to the project file, size, time and (it reads a part
    of the file) fingerprint.
    A file that is not there now keeps what `extra` (its earlier entry) knows about it."""
    d = dict(key=key, kind=kind, path=path, relpath=None, size=0, mtime=0.0, fingerprint=""); d.update(extra)
    if project_path and (d["relpath"] is None or os.path.exists(path)):
        try:
            d["relpath"] = os.path.relpath(path, os.path.dirname(os.path.abspath(project_path)))
        except ValueError:  # another drive (Windows)
            d["relpath"] = None
    try:
        d.update(size=os.path.getsize(path), mtime=os.path.getmtime(path))
        if fingerprints:
            d["fingerprint"] = fingerprint(path)
    except OSError:
        pass
    return d


def write_atomic(path, data):
    """Write JSON so that a crash never leaves a half-written file: write name.tmp, flush, fsync, replace.
    The previous version is kept as name.bak. Through a link, the file it points to is written (2026-12-24)."""
    path = os.path.realpath(path); text = json.dumps(data, indent=2, ensure_ascii=False, default=float)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:  # 2026-12-24: a data file's name in an old code page; as \\udc.. it is read back as it is
        text = json.dumps(data, indent=2, default=float)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        if os.path.exists(path):
            try:
                with open(path, "rb") as a, open(path + ".bak", "wb") as b:
                    b.write(a.read())
            except OSError:
                pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


XRAY_NOTE = "_xray_removed"  # set by migrate_project when X-ray was replaced; the window says so (never saved)


def damage(data):
    """What is wrong with a project's own structure, in a few words, or "" (2026-12-24: such files raised out of Open)."""
    src = data.get("sources")
    if src is not None and not (isinstance(src, list) and all(isinstance(e, dict) and isinstance(e.get("path"), str) for e in src)):
        return "its list of data files can't be read"
    for key, what in (("spec", "movie settings"), ("ui", "window settings"), ("segmentation_enabled", "segmentations")):
        if data.get(key) is not None and not isinstance(data[key], dict):
            return f"its {what} can't be read"
    spec = data.get("spec") or {}; shots = spec.get("shots", [])
    if not isinstance(shots, list) or not all(isinstance(p, dict) for p in shots):
        return "its list of parts can't be read"
    for key in ("classes", "look", "style", "view", "output"):
        if spec.get(key) is not None and not isinstance(spec[key], dict):
            return f"its settings \"{key}\" can't be read"
    return ""


def previous_path(path):
    """Where write_atomic keeps the version before the last save."""
    return os.path.realpath(path) + ".bak"


def migrate_project(data):
    """Bring a project (or older plain settings) up to the current schema; refuse newer schemas with a plain message."""
    if not isinstance(data, dict):
        raise UserError("This is not a TomoReveal project file.")
    if "schema" not in data:  # schema 0: settings of 3.3 or earlier written as plain JSON (the spec itself, or {"spec": ...})
        spec = data.get("spec") if isinstance(data.get("spec"), dict) else data
        if not isinstance(spec, dict) or not any(k in spec for k in ("shots", "classes", "style")):
            raise UserError("This is not a TomoReveal project file.")
        data = dict(format=FORMAT, schema=1, app_version=data.get("app_version", "3.3"), sources=list(data.get("sources", [])),
                    tomogram_source=data.get("tomogram_source"), segmentation_enabled=dict(data.get("segmentation_enabled", {})),
                    spec=spec, ui=dict(data.get("ui", {})))
    s = data.get("schema")
    if not isinstance(s, int):
        raise UserError("This project file is damaged (no schema number).")
    if s > SCHEMA:
        raise UserError(f"This project was saved by a newer TomoReveal (schema {s}). Please update TomoReveal.")
    need = data.get("requires") or []
    unknown = [str(n) for n in (need if isinstance(need, list) else [need]) if n not in FEATURES]
    if unknown:
        words = [feature_words(n) for n in unknown]
        what = words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
        raise UserError(f"This project uses {what}, which {'needs' if len(words) == 1 else 'need'} a newer TomoReveal. "
                        "Please update TomoReveal.")
    broken = damage(data)
    if broken:
        raise UserError(f"This project file is damaged ({broken}).")
    if s == 1:  # 3.5: say so explicitly: projects saved before 3.5 keep the Classic look (new projects start Soft)
        sp = data.get("spec")
        if isinstance(sp, dict):
            sp.setdefault("look", {}).setdefault("style35", {"preset": "classic"})
        data["schema"] = s = 2
    # future: `if s == 2: ...; s = 3` steps go here
    from .look import without_xray
    if isinstance(data.get("spec"), dict) and without_xray(data["spec"]):  # PLAN-looks 1 (by value; no schema change)
        data[XRAY_NOTE] = True
    data.setdefault("format", FORMAT); data.setdefault("sources", []); data.setdefault("segmentation_enabled", {})
    data.setdefault("tomogram_source", None); data.setdefault("spec", None); data.setdefault("ui", {})
    return data


def read_project(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise UserError(f"Project file not found: {path}")
    except (OSError, ValueError, RecursionError) as exc:
        raise UserError(f"Cannot read the project file {os.path.basename(path)}: {exc}")
    return migrate_project(data)


def content_mark(path):
    """A fingerprint of a project file's contents, to see whether another window has saved it; None when it can't be read."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


# ---------------------------------------------------------------------------------------------------------------
# what is loaded <-> project
# ---------------------------------------------------------------------------------------------------------------
def source_state(st):
    """What a Studio has loaded (one source per file) and what is switched on, as project data. No file is touched."""
    out = []

    def entry(key, kind, path, **extra):
        return dict(key=key, kind=kind, path=path, **extra)
    for p in st.tomo_files:
        out.append(entry("file:" + p, "tomogram", p))
    for p, ses in st.sessions.items():
        objs = [s["title"] for s in st.seg_sources if s["kind"] == "dragonfly" and s["path"] == p]
        out.append(entry("session:" + p, "dragonfly", p, objects=objs))
    for s in st.seg_sources:
        if s["kind"] == "labels":
            out.append(entry(s["key"], "labels", s["path"]))
        elif s["kind"] == "scores":
            out.append(entry(s["key"], "scores", s["path"], threshold=float(s.get("thr", st.default_thr))))
    return dict(sources=out, tomogram_source=st.tomo_source, tomogram_auto=bool(st._tomo_auto),
                segmentation_enabled={s["key"]: bool(s["enabled"]) for s in st.seg_sources})


def card_pictures(spec):
    """Paths of the pictures used on cards (backgrounds and picture blocks)."""
    out = []
    for p in (spec or {}).get("shots", []):
        if p.get("type") != "card":
            continue
        bg = p.get("background") or {}
        if bg.get("kind") == "image" and bg.get("image"):
            out.append(bg["image"])
        out += [b["path"] for b in p.get("blocks", []) if b.get("kind") == "image" and b.get("path")]
    return list(dict.fromkeys(out))


def model_files(spec):
    """PLAN-3.7 14: the paths of the project's model files (found again like data files; never loaded as data)."""
    return list(dict.fromkeys(m["path"] for m in (spec or {}).get("models") or [] if isinstance(m, dict) and m.get("path")))


def clip_files(spec):
    """PLAN-3.7 15: the movie files of the project's clip parts."""
    return list(dict.fromkeys(p["path"] for p in (spec or {}).get("shots") or [] if isinstance(p, dict) and p.get("type") == "clip" and p.get("path")))


EXTRA_KINDS = ("image", "model", "clip")  # files of a project that are not data sources (card pictures, models)


def make_project(state, spec, ui=None, extra=None):
    """Project data for what is loaded (source_state) plus the movie settings, with plain entries (see with_file_facts).
    `extra`: unknown keys read earlier, kept. The thresholds of score volumes are those of the settings (the data may
    follow a moment later); the entries have them too, for 3.5.0."""
    data = dict(extra or {}); pictures = [dict(key="image:" + p, kind="image", path=p) for p in card_pictures(spec)]
    pictures += [dict(key="modelfile:" + p, kind="model", path=p) for p in model_files(spec)]  # PLAN-3.7 14
    pictures += [dict(key="clipfile:" + p, kind="clip", path=p) for p in clip_files(spec)]  # PLAN-3.7 15
    sources = [dict(e) for e in state["sources"]]
    for e in sources:
        thr = ((spec or {}).get("classes") or {}).get(f"{e['key']}#1", {}).get("threshold") if e["kind"] == "scores" else None
        if isinstance(thr, (int, float)):
            e["threshold"] = float(thr)
    need = requires_of(spec)
    data.pop("requires", None)  # (kept from the file read: worked out again from what the settings use now)
    data.update(state, format=FORMAT, schema=SCHEMA if need else PLAIN, app_version=__version__,
                saved=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), sources=sources + pictures,
                spec=json.loads(json.dumps(spec, default=float)), ui=dict(ui or {}))
    if need:
        data["requires"] = need
    return data


def with_file_facts(data, project_path=None, fingerprints=True):
    """The same project data; each source also has what finds its file again and tells whether it is still the same
    (fingerprints=False: size and time only, for autosaves)."""
    out = []
    for e in data["sources"]:
        skipped = e.get("skipped"); e = {k: v for k, v in e.items() if k != "skipped"}
        d = file_entry(project_path=project_path, fingerprints=fingerprints, **e)
        if skipped:  # (what the project knew of the file: a changed one is asked for again, never taken as it is)
            d.update({k: e[k] for k in ("size", "mtime", "fingerprint") if k in e})
        out.append(d)
    return dict(data, sources=out)


def saved_state(data, resolved):
    """The sources and what was switched on as a project file has them (skipped files too), for make_project. Files found
    elsewhere are where they are now."""
    m = path_mapping(resolved)
    state = remap({k: data.get(k) for k in ("sources", "tomogram_source", "tomogram_auto", "segmentation_enabled")}, m)
    state["sources"] = [dict(e, path=m.get(e["path"], e["path"])) for e in state["sources"] if e.get("kind") not in EXTRA_KINDS]
    return state


def skipped_files(data, resolved):
    """What the project file says of the data files that are skipped at opening (E-09): their entries, what was switched on, and the
    tomogram when it is one of them. Not of files the user removes from the project, nor of pictures, models and clips (those are
    listed from the settings)."""
    out = [r["entry"] for r in resolved if not r.get("path") and r.get("choice") != "remove" and r["entry"].get("kind") not in EXTRA_KINDS]
    return dict(sources=out, segmentation_enabled=data.get("segmentation_enabled") or {}, tomogram_source=data.get("tomogram_source"),
                tomogram_auto=bool(data.get("tomogram_auto", False))) if out else None


def with_skipped(state, skipped, known=()):
    """source_state() with the skipped files as they were in the project file. A file that is loaded by now is listed once, also
    when one of the same name came since from another folder (known: the paths that were found at opening: cell1/labels.mrc
    does not replace a missing cell2/labels.mrc)."""
    have = {e["path"] for e in state["sources"]}; more = []
    came = [os.path.basename(e["path"]) for e in state["sources"] if e.get("kind") not in EXTRA_KINDS and e["path"] not in known]
    for e in (skipped or {}).get("sources") or []:
        n = os.path.basename(e["path"])
        if n in came:
            came.remove(n)
        elif e["path"] not in have:
            more.append(dict(e, skipped=True))
    if not more:
        return state

    def of(key):
        rest = str(key).split(":", 1)[-1]
        return any(rest == e["path"] or rest.startswith((e["path"] + "#", e["path"] + ":")) for e in more)
    out = dict(state, sources=list(state["sources"]) + more,
               segmentation_enabled={**{k: v for k, v in skipped["segmentation_enabled"].items() if of(k)}, **state["segmentation_enabled"]})
    if state.get("tomogram_auto") and of(skipped["tomogram_source"]):  # (nobody has chosen another one meanwhile)
        out.update(tomogram_source=skipped["tomogram_source"], tomogram_auto=skipped["tomogram_auto"])
    return out


def core(data):
    """The parts of a project that make it 'changed' (not the time saved or the window state)."""
    srcs = [(s.get("key"), s.get("threshold"), tuple(s.get("objects") or ())) for s in data.get("sources", [])]
    return json.dumps(dict(sources=srcs, t=data.get("tomogram_source"), seg=data.get("segmentation_enabled"), spec=data.get("spec")),
                      sort_keys=True, default=float)


# ---------------------------------------------------------------------------------------------------------------
# finding the files again
# ---------------------------------------------------------------------------------------------------------------
def _search(name, folder, depth=2):
    """A file called `name` in folder and its subfolders (depth levels)."""
    if not folder or not os.path.isdir(folder):
        return None
    cand = os.path.join(folder, name)
    if os.path.isfile(cand):
        return cand
    if depth <= 0:
        return None
    try:
        subs = sorted(e.path for e in os.scandir(folder) if e.is_dir() and not e.name.startswith("."))
    except OSError:
        return None
    for d in subs:
        r = _search(name, d, depth - 1)
        if r:
            return r
    return None


def locate(entry, project_path=None):
    """Where a source is now: (path or None, status) with status "ok", "changed" (size or fingerprint differ) or "missing".
    Tried in order: the absolute path, the path relative to the project file, the same name near the project file."""
    folder = os.path.dirname(os.path.abspath(project_path)) if project_path else None
    cands = [entry.get("path")]
    if folder and entry.get("relpath"):
        cands.append(os.path.normpath(os.path.join(folder, entry["relpath"])))
    found = next((c for c in cands if c and os.path.isfile(c)), None)
    if found is None and folder and entry.get("path"):
        found = _search(os.path.basename(entry["path"]), folder)
        if found and not any(entry.get(k) for k in ("size", "mtime", "fingerprint")):
            return found, "changed"  # only the name is the same: the user decides
    if found is None:
        return None, "missing"
    return found, check(entry, found)


def check(entry, path):
    """"ok" when the file at path is the one the project saw, else "changed". The time counts only without a fingerprint."""
    try:
        if entry.get("size") and os.path.getsize(path) != entry["size"]:
            return "changed"
        if entry.get("fingerprint"):
            return "ok" if fingerprint(path) == entry["fingerprint"] else "changed"
        if entry.get("mtime") and abs(os.path.getmtime(path) - entry["mtime"]) > 0.01:
            return "changed"
    except OSError:
        return "changed"
    return "ok"


def resolve_sources(data, project_path=None):
    """For each source: dict(entry, path (found or None), status). Nothing is loaded here."""
    return [dict(entry=e, path=p, status=s) for e in data.get("sources", []) for p, s in [locate(e, project_path)]]


def path_mapping(resolved):
    """{old path: new path, as in Studio's source keys} for sources that were found somewhere else."""
    return {r["entry"]["path"]: norm_path(r["path"]) for r in resolved
            if r.get("path") and r["entry"].get("path") and norm_path(r["path"]) != r["entry"]["path"]}


def remap(obj, mapping):
    """Rewrite source and structure keys (they contain absolute paths) after files were found elsewhere."""
    if not mapping:
        return obj

    def fix(s):
        if isinstance(s, str) and s.startswith(KEY_PREFIXES):
            pre, rest = s.split(":", 1)
            for old, new in mapping.items():
                if rest == old or rest.startswith(old + ":") or rest.startswith(old + "#"):
                    return f"{pre}:{new}{rest[len(old):]}"
        return s
    if isinstance(obj, dict):
        return {fix(k): remap(v, mapping) for k, v in obj.items()}
    if isinstance(obj, list):
        return [remap(v, mapping) for v in obj]
    return fix(obj)


LOST_OBJECTS = "_lost_objects"
TURNED_MAPS = "_turned_maps"  # (never saved)


def load_into(st, data, resolved, log=print):
    """Load the found sources of a project into an empty Studio and switch on what was switched on.
    resolved: resolve_sources() after the user's choices; entries with path None are skipped. Returns st.info().
    When a file can't be read, the Studio is left empty."""
    with st._rollback():
        return _load_into(st, data, resolved, log)


def _load_into(st, data, resolved, log):
    mapping = path_mapping(resolved)
    use = [r for r in resolved if r.get("path") and r["entry"].get("kind") not in EXTRA_KINDS]
    paths = [st._norm(r["path"]) for r in use]  # the same spelling as Studio's source keys
    kinds = {st._norm(r["path"]): r["entry"].get("kind") for r in use}
    st._register(paths, as_features=[p for p in paths if kinds[p] == "scores"],
                 as_labels=[p for p in paths if kinds[p] == "labels"],  # saved as labels: never guessed again
                 as_tomogram=[p for p in paths if kinds[p] == "tomogram"], log=log)
    for r in use:
        if r["entry"].get("kind") == "scores" and r["entry"].get("threshold") is not None:
            s = st._source("scores:" + st._norm(r["path"]))
            if s is not None:
                s["thr"] = float(r["entry"]["threshold"])
    for key, c in (remap((data.get("spec") or {}).get("classes") or {}, mapping)).items():  # surfaces built as saved
        kw = {n: c[n] for n in ("min_object_voxels", "smoothing", "soften", "detail", "flat") if c.get(n) is not None}  # flat: 3.7 1.2
        if kw:
            st.ds.params = {**st.ds.params, key: kw}
    st.ds.removed = set(remap(list((data.get("spec") or {}).get("removed") or []), mapping))  # 5.3: no surfaces for them
    enabled = remap(data.get("segmentation_enabled") or {}, mapping)
    for s in st.seg_sources:
        if s["key"] in enabled:
            s["enabled"] = bool(enabled[s["key"]])
    st.flip = tuple(a for a in "xyz" if a in ((data.get("spec") or {}).get("flip") or ()))  # shown flipped (3.5)
    b = (data.get("spec") or {}).get("bin")  # shown smaller (3.6 "Open smaller")
    st.bin = int(b) if b in (2, 4) else 1
    if data.get("spec"):  # none: as cubes, or made before unequal voxels were read; its places are on the grid as stored
        st.as_stored = not data["spec"].get("equal_voxels")
    t = remap(data.get("tomogram_source"), mapping)
    if not data.get("tomogram_auto", False) and t in [c["key"] for c in st._tomogram_choices()]:
        st.tomo_source = t; st._tomo_auto = False
    from .object_numbers import convert
    info = st._update(log, make_renderer=False)
    lost = [key.split(":", 1)[-1] for key in convert(st, data, mapping, log)]
    data[LOST_OBJECTS] = [os.path.basename(p) for p in (r["entry"].get("path") for r in resolved if not r.get("path") and r.get("choice") != "remove")
                          if p and any(key.startswith((p + "#", p + ":")) for key in lost)]
    if not st.unequal:  # (nothing to choose here: files added later are read as in a new project)
        st.as_stored = None
    return info


def project_spec(data, resolved):
    """The project's movie settings with keys rewritten for files found elsewhere. The threshold in the entry of a score
    file wins over the one in the settings: 3.5.0 changes only the entry."""
    if not data.get("spec"):
        return None
    sp = copy.deepcopy(data["spec"])
    for e in data.get("sources") or []:
        c = (sp.get("classes") or {}).get(f"{e.get('key')}#1") if e.get("kind") == "scores" else None
        if c is not None and e.get("threshold") is not None:
            c["threshold"] = float(e["threshold"])
    m = path_mapping(resolved); sp = remap(sp, m)
    for p in sp.get("shots", []):  # pictures on cards that were found somewhere else
        if p.get("type") == "card":
            bg = p.get("background") or {}
            if bg.get("image") in m:
                bg["image"] = m[bg["image"]]
            for b in p.get("blocks", []):
                if b.get("path") in m:
                    b["path"] = m[b["path"]]
    for p in sp.get("shots", []):  # PLAN-3.7 15: clips found somewhere else
        if p.get("type") == "clip" and p.get("path") in m:
            p["path"] = m[p["path"]]
    for mo in sp.get("models") or []:  # PLAN-3.7 14: model files found somewhere else
        if isinstance(mo, dict) and mo.get("path") in m:
            mo["path"] = m[mo["path"]]
    turned = map_axes.check(sp)  # P-03: maps drawn mirrored or turned before; the window and the command say so
    if turned:
        data[TURNED_MAPS] = turned
    return sp


# ---------------------------------------------------------------------------------------------------------------
# autosave, logs
# ---------------------------------------------------------------------------------------------------------------
def data_dir():
    """TomoReveal's own folder for autosaves and logs (~/.local/share/TomoReveal on Linux).
    TOMOREVEAL_DATA_DIR overrides it (the tests use a temporary folder)."""
    env = os.environ.get("TOMOREVEAL_DATA_DIR")
    if env:
        return env
    try:
        from PySide6 import QtCore
        A = QtCore.QCoreApplication
        if A.organizationName() != "TomoReveal" or A.applicationName() != "TomoReveal":
            # 3.6 fix: without the window (command line, scripts) the names were not set, and the folder was the
            # user's whole ~/.local/share (surfaces went to ~/.local/share/surfaces). Use the window's folder.
            A.setOrganizationName("TomoReveal"); A.setApplicationName("TomoReveal")
        p = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppDataLocation)
        if p and os.path.basename(os.path.normpath(p)) == "TomoReveal":
            return p
    except ImportError:
        pass
    return os.path.join(os.path.expanduser("~"), ".local", "share", "TomoReveal")


def autosave_dir():
    d = os.path.join(data_dir(), "autosave"); os.makedirs(d, exist_ok=True)
    return d


def logs_dir():
    d = os.path.join(data_dir(), "logs"); os.makedirs(d, exist_ok=True)
    return d


class Autosave:
    """The autosave of one window: autosave/<name>.tomoreveal and its lock file <name>.lock (holding the process id)."""

    def __init__(self, name=None):
        self.pid = os.getpid(); name = str(name or self.pid); d = autosave_dir()
        self.path = os.path.join(d, f"{name}{EXT}"); self.lock = os.path.join(d, f"{name}.lock")
        with open(self.lock, "w") as f:
            json.dump(dict(this_process(self.pid), started=datetime.datetime.now().astimezone().isoformat(timespec="seconds")), f)

    def write(self, data, project_path=None):
        d = dict(data); d["autosave_of"] = project_path
        write_atomic(self.path, d)

    def remove(self):
        """Nothing to keep (everything was unloaded): the autosave goes, the lock stays while the window is open."""
        for p in (self.path, self.path + ".bak"):
            try:
                os.remove(p)
            except OSError:
                pass

    def clear(self):
        """A clean exit: the autosave and the lock go."""
        for p in (self.path, self.path + ".bak", self.lock):
            try:
                os.remove(p)
            except OSError:
                pass


def orphaned_autosaves():
    """Autosaves left by a TomoReveal that did not close cleanly (its process is gone): [(path, time saved)], newest first."""
    d = autosave_dir(); out = []
    for f in os.listdir(d):
        if not f.endswith(EXT):
            continue
        p = os.path.join(d, f); lock = p[:-len(EXT)] + ".lock"
        try:
            alive = still_running(json.load(open(lock))) is not False  # (its number alone may be another program's now)
        except (OSError, ValueError, AttributeError):
            alive = False
        if not alive:
            out.append((p, os.path.getmtime(p)))
    return sorted(out, key=lambda x: -x[1])


def discard_autosave(path):
    base = path[:-len(EXT)]
    for p in (path, path + ".bak", base + ".lock"):
        try:
            os.remove(p)
        except OSError:
            pass


def keep_last_logs(n=20):
    try:
        logs = sorted((os.path.join(logs_dir(), f) for f in os.listdir(logs_dir()) if f.endswith(".log")), key=os.path.getmtime)
        for p in logs[:-n]:
            os.remove(p)
    except OSError:
        pass
