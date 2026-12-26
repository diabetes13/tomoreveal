"""Export and import parts (PLAN-3.7 Phase 15, the .trparts file; built after 3.14.0). No Qt.

A `.trparts` file (UTF-8 JSON) holds some parts of a movie and what they need: the arrows and text shown in them, the
cuts on in them, the models, the structures they name (name and colour, for matching), and the movie's look when asked:

    {"format": "tomoreveal-parts", "schema": 1, "app": version,
     "source": {"project", "data": [file names], "grid": [nz, ny, nx], "voxel_A", "clip": {...}, "flip": ["z", ...]},
     "structures": {key: {"name", "colour"}}, "parts": [...], "annotations": [...], "cuts": [...], "models": [...],
     "groups": [{"name", "first", "last", "speed"}], "objects": {key: {number: [voxels, [x, y, z]]}} (fix set 5: which single
     objects the parts name, `object_numbers.facts`), "look": {"look": ..., "style": ...} (only when asked)}

Card pictures are copied beside it (`name_files/`, written relative); clips and models keep their paths (large files).
Importing gives every part, arrow and cut a new id, renames the structures as matched (`match`; left out = removed),
moves positions to this tomogram (`place_points`) and puts the parts after a given part."""
import copy
import json
import os
import secrets
import shutil

from .common import UserError, __version__

FORMAT = "tomoreveal-parts"
SCHEMA = 1
POSITIONS = {"same": "Same voxels", "scale": "Scale to this tomogram", "clip": "Relative to the clip box"}


# ---- what parts use
def _walk_strings(obj, out):
    if isinstance(obj, str):
        out.add(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k) if isinstance(k, str) else None
            _walk_strings(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_strings(v, out)
    return out


def structures_named(obj, keys):
    """The structure keys (of `keys`) that appear anywhere in obj, in the order of `keys`."""
    seen = _walk_strings(obj, set())
    return [k for k in keys if k in seen]


def _shown_annotations(spec, ids):
    from .annotations import shown_in
    return [a for a in spec.get("annotations") or [] if isinstance(a, dict) and any(shown_in(a, i) for i in ids)]


def _cuts_used(spec, parts):
    from . import cuts as cm
    on = set()
    for p in parts:
        on.update(cm.on_in(spec, p)); on.update(cm.moves_of(p))
        on.add((p.get("section") or {}).get("cut") if isinstance(p.get("section"), dict) else None)
    return [c for c in cm.cuts_of(spec) if c["id"] in on]


def _model(key):
    return str(key).startswith("model:")


def _structures(data):
    """The file's structures without its models: those bring their own settings and are never asked about (E-07)."""
    return {k: v for k, v in (data.get("structures") or {}).items() if not _model(k)}


def models_shown(piece):
    """The models that these parts show or name, and the ones those follow (E-15)."""
    from . import models as M
    from .parts import hidden_in
    ms = M.models_of(piece); parts = [p for p in piece.get("shots") or [] if p.get("type") not in ("card", "clip")]
    named = _walk_strings([[p.get(k) for k in ("target", "source", "object_move")] for p in parts] + list(piece.get("annotations") or []), set())
    use = {m["id"] for m in ms if M.key_of(m) in named or any(M.key_of(m) not in hidden_in(p) for p in parts)}
    use |= {M.leader_of(ms, m)["id"] for m in ms if m["id"] in use and M.leader_of(ms, m) is not None}
    return [m for m in ms if m["id"] in use]


def standing_cuts(spec, ds, ids):
    """spec, where a cut that stands somewhere else in an exported part because a part that stays behind moves it is that
    part's own copy, standing there (E-06). One that still waits at its start stands at the volume's edge, not around the
    structures of this project. A copy of spec when something changed."""
    from . import cuts as cm
    from .part_copies import own_cut
    by = {p["id"]: p for p in spec.get("shots") or []}; ids = set(ids)
    if not any(cm.moves_of(p) for i, p in by.items() if i not in ids and p.get("on", True)):
        return spec
    from .storyboard import build_plan
    spec = copy.deepcopy(spec); by = {p["id"]: p for p in spec["shots"]}; first = {}
    for f in build_plan(copy.deepcopy(spec), ds).frames:
        if f.get("phase") == "main" and f.get("part") in by:
            first.setdefault(f["part"], f)
    order = [i for i in by if i in first]; found = []
    for at, pid in enumerate(order):
        for cid in cm.on_in(spec, by[pid]) if pid in ids else ():
            movers = [i for i in order if cid in cm.moves_of(by[i])]; mine = [i for i in movers if i in ids]
            if mine == movers:
                continue
            before = [i for i in order[:at + 1] if i in movers]; left = [i for i in before if i in ids]
            here = before[-1] if before else movers[0]; there = left[-1] if left else mine[0] if mine else None
            f = first[pid]
            if here == there or (there is None and cid not in (f.get("cutq") or {})):
                continue
            reach = cm.reach_of(spec, ds, f) if before else None
            found.append((pid, cid, next(c for c in cm.active(spec, f, ds.shape, reach) if c["id"] == cid)))
    for pid, cid, c in found:
        own_cut(spec, by[pid], cid, at=c)
    return spec


def export_notes(spec, ds, ids):
    """What the file does not hold, in words (E-17): fills shown in these parts, and what a part takes over from earlier ones."""
    from . import cuts as cm, fills as F
    from .parts import hidden_in
    ids = set(ids); shots = [p for p in spec.get("shots") or [] if p.get("on", True)]; out = []
    parts = [p for p in shots if p["id"] in ids and p.get("type") not in ("card", "clip")]
    fills = [f for f in F.fills_of(spec) if f.get("on", True) and F.usable(spec, f)]
    if fills and parts:
        from .storyboard import build_plan
        slices = {f.get("part") for f in build_plan(copy.deepcopy(spec), ds).frames if float(f.get("slice", 1.0) or 0.0) > 0}
        if any((not F.parents(f) or set(F.parents(f)) - hidden_in(p)) and (f.get("in_3d", "cut") != "cut" or p["id"] in slices or cm.on_in(spec, p))
               for p in parts for f in fills):
            out.append("Fills are not exported. Make them again after importing.")
    last = max((i for i, p in enumerate(shots) if p["id"] in ids), default=0)
    if any(p["id"] not in ids for p in shots[:last]):
        out.append("A part can take over its slice, labels and turned objects from earlier parts. To keep them, export those parts too.")
    return out


# ---- export
def export_data(spec, ds, ids, look=False, project=None, data_files=()):
    """The .trparts contents for the parts with these ids (in movie order)."""
    from . import cuts as cm, groups as G
    from .object_numbers import facts, named
    from .overlays import voxel_size
    spec = standing_cuts(spec, ds, ids)
    parts = [copy.deepcopy(p) for p in spec.get("shots") or [] if p.get("id") in set(ids)]
    if not parts:
        raise UserError("Select at least one part to export.")
    anns = copy.deepcopy(_shown_annotations(spec, [p["id"] for p in parts]))
    for a in anns:  # (only the exported parts are named)
        sh = a.get("show")
        if isinstance(sh, dict) and isinstance(sh.get("parts"), list):
            sh["parts"] = [i for i in sh["parts"] if i in set(ids)]
    cuts = copy.deepcopy(_cuts_used(spec, parts))
    for c in cuts:  # (E-06: only the exported parts it is on in)
        c["only_in"] = [p["id"] for p in parts if c["id"] in cm.on_in(spec, p)]
    models = copy.deepcopy(models_shown({"shots": parts, "annotations": anns, "models": spec.get("models")}))
    groups = []
    for g in G.groups_of(spec):  # (E-12)
        inside = [p["id"] for p in parts if p["id"] in g["ids"]]
        if inside:
            groups.append({"name": g["name"], "first": inside[0], "last": inside[-1], "speed": g["speed"]})
    objects = {}
    for key, n in named({"shots": parts, "annotations": anns}):  # (E-10)
        objects.setdefault(key, set()).add(n)
    objects = {k: {str(n): f for n, f in facts(ds, k, ns).items()} for k, ns in sorted(objects.items())}
    keys = [c["key"] for c in ds.classes.values() if not _model(c["key"])]
    used = structures_named([parts, anns, cuts], keys)
    names = {c["key"]: c for c in ds.classes.values()}
    structs = {k: {"name": (spec.get("classes") or {}).get(k, {}).get("name") or names[k]["name"],
                   "colour": (spec.get("classes") or {}).get(k, {}).get("color") or names[k].get("color")} for k in used}
    out = {"format": FORMAT, "schema": SCHEMA, "app": __version__,
           "source": {"project": project, "data": [os.path.basename(f) for f in data_files], "grid": list(ds.shape),
                      "voxel_A": voxel_size(spec, ds), "clip": copy.deepcopy(spec.get("clip")), "flip": sorted(ds.flip)},
           "structures": structs, "parts": parts, "annotations": anns, "cuts": cuts, "models": models, "groups": groups, "objects": objects}
    if look:
        out["look"] = {"look": copy.deepcopy(spec.get("look")), "style": copy.deepcopy(spec.get("style"))}
    return out


def write(path, data, left=None):
    """Writes the file, with the card pictures copied into name_files/ beside it. Only what
    opens as a picture is copied: a project from someone else may name any file of this computer; the others are added to the list left."""
    from .cards import is_picture
    from .project import card_pictures, write_atomic
    data = copy.deepcopy(data)
    pics = card_pictures({"shots": data["parts"]})
    if any(is_picture(p) for p in pics if os.path.isfile(p)):
        folder = os.path.splitext(path)[0] + "_files"; os.makedirs(folder, exist_ok=True)
        rel = {}
        for i, pic in enumerate(pics):
            if os.path.isfile(pic) and not is_picture(pic):
                left.append(pic) if left is not None else None
            elif os.path.isfile(pic):
                name = f"{i + 1:02d}_{os.path.basename(pic)}"; shutil.copy2(pic, os.path.join(folder, name))
                rel[pic] = os.path.join(os.path.basename(folder), name)
        _card_paths(data["parts"], rel)
    write_atomic(path, data)
    return path


def _card_paths(parts, mapping):
    for p in parts:
        if p.get("type") != "card":
            continue
        bg = p.get("background") or {}
        if bg.get("image") in mapping:
            bg["image"] = mapping[bg["image"]]
        for b in p.get("blocks") or []:
            if b.get("path") in mapping:
                b["path"] = mapping[b["path"]]


def damage(data):
    """What is wrong with the contents, in a few words, or "" (2026-12-24: such files raised while they were imported)."""
    def named(v):
        return isinstance(v, list) and all(isinstance(x, dict) and isinstance(x.get("id"), str) and x["id"] for x in v)
    if not named(data["parts"]):
        return "a part without an id"
    if not all(isinstance(p.get("type"), str) for p in data["parts"]):
        return "a part without a type"
    for key, what in (("cuts", "cuts"), ("annotations", "arrows and text"), ("models", "models")):
        if data.get(key) and not named(data[key]):
            return f"its {what} can't be read"
    s = data.get("structures")
    if s and not (isinstance(s, dict) and all(isinstance(v, dict) for v in s.values())):
        return "its structures can't be read"
    if data.get("look") and not (isinstance(data["look"], dict) and all(v is None or isinstance(v, dict) for v in data["look"].values())):
        return "its look can't be read"

    def numbers(v, n):
        return isinstance(v, (list, tuple)) and len(v) == n and all(isinstance(x, (int, float)) for x in v)
    grid, clip = data["source"].get("grid"), data["source"].get("clip")
    if grid and not numbers(grid, 3) or clip and not (isinstance(clip, dict) and all(not v or numbers(v, 2) for a, v in clip.items() if a in ("x", "y", "z"))):
        return "the size of its tomogram can't be read"
    return ""


def read(path):
    """The contents of a .trparts file (card pictures as full paths again), or a UserError in plain words."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError) as e:
        print(f"  note: {os.path.basename(path)}: {type(e).__name__}: {e}")  # (the details, for a bug report)
        raise UserError(f"{os.path.basename(path)} can't be read as a parts file.")
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("parts"), list):
        raise UserError(f"{os.path.basename(path)} is not a TomoReveal parts file.")
    try:
        schema = int(data.get("schema", 0))
    except (TypeError, ValueError):
        raise UserError(f"{os.path.basename(path)} is damaged (its schema is not a number).") from None
    if not isinstance(data.get("source"), dict):
        data["source"] = {}
    if schema > SCHEMA:
        raise UserError(f"{os.path.basename(path)} was written by a newer TomoReveal ({data.get('app')}). Update TomoReveal to import it.")
    broken = damage(data)
    if broken:
        raise UserError(f"{os.path.basename(path)} is damaged ({broken}).")
    from .parts import PART_TYPES
    new = next((p["type"] for p in data["parts"] if p["type"] not in PART_TYPES), None)
    if new is not None:
        raise UserError(f"{os.path.basename(path)} has a kind of part this TomoReveal does not know ({new}). Update TomoReveal to import it.")
    data["structures"] = _structures(data)
    base = os.path.dirname(os.path.abspath(path))
    from .project import card_pictures
    _card_paths(data["parts"], {p: os.path.join(base, p) for p in card_pictures({"shots": data["parts"]}) if not os.path.isabs(p)})
    return data


# ---- matching
def _colour_distance(a, b):
    try:
        a, b = a.lstrip("#"), b.lstrip("#")
        return sum(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) for i in (0, 2, 4))
    except (AttributeError, ValueError):
        return 999


def match(data, here):
    """{file key: key here or None} for the structures of the file. here: {key: {"name", "colour"}}. By key, then by
    name (ignoring case), then by the nearest colour (close colours only); each structure here is used once."""
    out, taken = {}, set()
    structs = _structures(data); here = {k: v for k, v in here.items() if not _model(k)}
    for k in structs:
        if k in here:
            out[k] = k; taken.add(k)
    for k, s in structs.items():
        if k in out:
            continue
        nm = (s.get("name") or "").strip().lower()
        hit = next((h for h, v in here.items() if h not in taken and (v.get("name") or "").strip().lower() == nm and nm), None)
        if hit is not None:
            out[k] = hit; taken.add(hit)
    for k, s in structs.items():
        if k in out:
            continue
        best = min(((_colour_distance(s.get("colour"), v.get("colour")), h) for h, v in here.items() if h not in taken),
                   default=None)
        out[k] = best[1] if best is not None and best[0] <= 60 else None
        if out[k] is not None:
            taken.add(out[k])
    return out


def all_matched(data, mapping, grid):
    """Whether nothing needs asking: every structure found under its own key, the same grid, and no look in the file."""
    return (all(mapping.get(k) == k for k in _structures(data)) and list((data.get("source") or {}).get("grid") or []) == list(grid)
            and not data.get("look"))


def flip_question(data, ds):
    """The question before importing parts that were made with the volume flipped another way (E-10, D20), or ""."""
    was = (data.get("source") or {}).get("flip")
    if not isinstance(was, list) or sorted(was) == sorted(ds.flip):
        return ""  # (an older file does not say)
    say = lambda axes: "flipped in " + " and ".join(sorted(axes)) if axes else "not flipped"
    return (f"These parts were made with the volume {say(was)}. Here it is {say(ds.flip)}. If this is the same tomogram, set the "
            "same flip in the Data step first, import, and flip back.")


def _gone(v, mapping):
    """A structure left out (matched to None): its key itself, or an item naming it ({"structure": key, ...})."""
    if isinstance(v, str):
        return v in mapping and mapping[v] is None
    return isinstance(v, dict) and isinstance(v.get("structure"), str) and mapping.get(v["structure"], "") is None


def _renamed(obj, mapping):
    """obj with structure keys renamed (strings and dict keys); keys left out (None) are dropped from lists and dicts,
    also where they are a value ({"class": key}, review 2026-12-09: they stayed as the other project's key)."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, str) and k in mapping:
                if mapping[k] is None:
                    continue
                k = mapping[k]
            if isinstance(v, str) and _gone(v, mapping):
                continue
            out[k] = _renamed(v, mapping)
        return out
    if isinstance(obj, list):
        return [_renamed(v, mapping) for v in obj if not _gone(v, mapping)]
    if isinstance(obj, str) and obj in mapping and mapping[obj] is not None:
        return mapping[obj]
    return obj


# ---- positions
def place_points(spec_part, how, grid_from, grid_to, clip_from=None, clip_to=None):
    """Moves the positions of a settings piece (parts, arrows, cuts, models) from the file's tomogram to this one:
    "same" leaves them, "scale" stretches them with the tomogram (each axis), "clip" keeps them where they are in the
    clip box."""
    import numpy as np
    from .parts import rescale_spec
    if how == "same" or grid_from is None:
        return spec_part
    nz, ny, nx = grid_from; mz, my, mx = grid_to

    def box(clip, n):
        b = clip if isinstance(clip, dict) else {}
        return [list(map(float, b[a])) if b.get(a) else [0.0, n[i] - 1.0] for i, a in enumerate("xyz")]
    if how == "clip":
        lo0, lo1 = box(clip_from, (nx, ny, nz)), box(clip_to, (mx, my, mz))
    else:
        lo0, lo1 = [[0.0, nx - 1.0], [0.0, ny - 1.0], [0.0, nz - 1.0]], [[0.0, mx - 1.0], [0.0, my - 1.0], [0.0, mz - 1.0]]
    s = np.array([(b[1] - b[0]) / max(1e-9, a[1] - a[0]) for a, b in zip(lo0, lo1)])
    a0 = np.array([a[0] for a in lo0]); b0 = np.array([b[0] for b in lo1]); ax = {"x": 0, "y": 1, "z": 2}
    mean = float(np.exp(np.mean(np.log(np.maximum(s, 1e-9)))))
    rescale_spec(spec_part, lambda p: [float(v) for v in (np.asarray(p, float) - a0) * s + b0],
                 lambda d: float(d) * mean, lambda v, a: (float(v) - a0[ax[a]]) * s[ax[a]] + b0[ax[a]], tuple(grid_to))
    return spec_part


# ---- import
def _check_objects(piece, data, mapping, ds, report):
    """E-10: an object keeps its number when the one with that number here has the same voxels and centre in its file;
    else it gets number 0 (not there): a guess could show something unrelated. Models are one object: always number 1."""
    from .object_numbers import facts, named, same_object, slots
    wanted = {}
    for key, n in named(piece):
        to = mapping.get(key, key)
        if to is not None and ds.id_of(to) is not None:
            wanted.setdefault(key, set()).add(n)
    if wanted and not isinstance(data.get("objects"), dict):
        report["check"] = [at[:2] for at, key, _ns, _put in slots(piece) if key in wanted]; return  # (an older file)
    good = set()
    for key, ns in wanted.items():
        was = data["objects"].get(key) or {}; now = facts(ds, mapping.get(key, key), ns)
        good |= {(key, n) for n in ns if same_object(was.get(str(n)), now.get(n))}
    for at, key, ns, put in list(slots(piece)):
        if key in wanted and ns[0] > 0 and (key, ns[0]) not in good:
            put([0]); report.setdefault("lost", []).append(at[:2])
            report["score"] = report.get("score", False) or ds.id_of(mapping.get(key, key)) in ds.scores


def _own_cuts(piece, was, cut_ids, old):
    """E-06: a cut of the file is on in the imported parts it was on in, and each imported part lists its own cuts, so
    cuts of the whole movie here do not cut it as well. was: the file's cuts; old: {new part id: its id in the file}."""
    from . import cuts as cm
    for p in piece["shots"]:
        p["cuts"] = {**(p["cuts"] if isinstance(p.get("cuts"), dict) else {}),
                     "on": [cut_ids[i] for i in cm.on_in({"cuts": was}, {**p, "id": old[p["id"]]})]}
        if isinstance(p["cuts"].get("move"), dict):
            p["cuts"]["move"] = {cut_ids.get(k, k): v for k, v in p["cuts"]["move"].items()}
        if isinstance(p.get("section"), dict) and p["section"].get("cut") in cut_ids:
            p["section"]["cut"] = cut_ids[p["section"]["cut"]]
    for c in piece["cuts"]:
        c["id"] = cut_ids[c["id"]]; c["only_in"] = [p["id"] for p in piece["shots"] if c["id"] in p["cuts"]["on"]]


def _hide(part, key, hide=True):
    each = {k: v for k, v in (part.get("each") or {}).items() if k != key or (v != "hide" and not hide)}
    if hide:
        each[key] = "hide"
    if each:
        part["each"] = each
    else:
        part.pop("each", None)


def _models_apart(spec, piece, new, at):
    """E-15: the file's new models are hidden in the parts that were here, and the models here that the file does not show
    in the imported parts. A plain Hold or a step right at the front goes on from the part before it, and shows what it shows."""
    from . import models as M
    from .parts import goes_on, hidden_in, step_of
    shots = spec.get("shots") or []; theirs = {M.key_of(m) for m in piece["models"]}
    mine = [M.key_of(m) for m in M.models_of(spec) if M.key_of(m) not in theirs]
    before = next((p for p in reversed(shots[:at]) if p.get("on", True)), None)
    for p in piece["shots"]:
        if before is not None and p.get("on", True) and not (goes_on(p) or step_of(p) is not None):
            before = None
        for k in mine:
            _hide(p, k, before is None or k in hidden_in(before))
    for p in shots:
        for m in new:
            _hide(p, M.key_of(m))


def _add_groups(spec, data, ids, report):
    """E-12: the file's groups with numbers of their own. Inside another group the parts play at that one's speed (D7)."""
    from . import groups as G
    here = G.group_of(spec, next(iter(ids.values()))) if ids else None; speeds = set()
    for g in data.get("groups") or []:
        a, b = (ids.get(g.get(k)) for k in ("first", "last")) if isinstance(g, dict) else (None, None)
        if a and b:
            speeds.add(G._speed(g.get("speed", 1.0)))
            if here is None:
                names = {q["name"] for q in G.groups_of(spec)}; name = str(g.get("name") or "Group 1"); n = len(names)
                while name in names:
                    n += 1; name = f"Group {n}"
                G.new_group(spec, a, b, g.get("speed", 1.0), name)
    if here is not None and (speeds or {1.0}) != {here["speed"]}:
        report["group"] = here


def imported(spec, data, mapping, positions="scale", take_look=False, after=None, grid=None, ds=None, report=None):
    """The settings with the file's parts put in after part `after` (an id; None = at the end): new ids everywhere,
    structures renamed, positions moved, arrows, cuts, models and groups added. ds: the data here, to see whether the single
    objects are the same ones. report (a dict) gets what the window says about it. Returns (spec, new part ids)."""
    spec = copy.deepcopy(spec); report = {} if report is None else report
    piece = {"shots": copy.deepcopy(data["parts"]), "annotations": copy.deepcopy(data.get("annotations") or []),
             "cuts": copy.deepcopy([c for c in data.get("cuts") or [] if isinstance(c, dict) and c.get("id")]),
             "models": copy.deepcopy(data.get("models") or [])}
    piece["models"] = models_shown(piece); mapping = {k: v for k, v in mapping.items() if not _model(k)}
    if ds is not None:
        _check_objects(piece, data, mapping, ds, report)
    piece = _renamed(piece, {k: v for k, v in mapping.items() if v != k})
    have_model = {(m.get("path"), m.get("id")) for m in spec.get("models") or [] if isinstance(m, dict)}
    ids_here = {m.get("id") for m in spec.get("models") or [] if isinstance(m, dict)}
    for m in piece["models"]:  # the same id for another file: a new id, and its structure key renamed with it
        if m.get("id") in ids_here and (m.get("path"), m.get("id")) not in have_model:
            from .models import new_id  # (review 2026-12-09: two models shared one structure key)
            old = m["id"]; m["id"] = new_id()
            for q in piece["models"]:  # (E-18: the ones that follow it)
                if q.get("follow") == old:
                    q["follow"] = m["id"]
            rn = {f"model:{old}#1": f"model:{m['id']}#1"}
            for k in ("shots", "annotations", "cuts"):
                piece[k] = _renamed(piece[k], rn)
    src = data.get("source") or {}
    if grid is not None and positions != "same":
        place_points(piece, positions, src.get("grid"), grid, src.get("clip"), spec.get("clip"))
    ids = {}
    for p in piece["shots"]:
        ids[p["id"]] = secrets.token_hex(4)
    for p in piece["shots"]:
        p["id"] = ids[p["id"]]
        if p.get("split_from") in ids:
            p["split_from"] = ids[p["split_from"]]
        elif p.get("split_from"):
            p.pop("split_from")
    have_cut = {c["id"] for c in spec.get("cuts") or [] if isinstance(c, dict)}
    cut_ids = {c["id"]: (secrets.token_hex(4) if c["id"] in have_cut else c["id"]) for c in piece["cuts"]}
    _own_cuts(piece, copy.deepcopy(piece["cuts"]), cut_ids, {v: k for k, v in ids.items()})
    for_all = lambda a: isinstance(a.get("show"), dict) and a["show"].get("parts", "all") == "all"
    have_ann = {a.get("id"): a for a in spec.get("annotations") or [] if isinstance(a, dict)}; ann_ids = {}
    piece["annotations"] = [a for a in piece["annotations"]  # (E-06: one for all parts that is here, and for all parts, shows already)
                            if not (a.get("id") in have_ann and for_all(a) and for_all(have_ann[a["id"]]))]
    for a in piece["annotations"]:
        old = a.get("id")
        if a.get("id") in have_ann:
            a["id"] = secrets.token_hex(4)
        ann_ids[old] = a.get("id"); sh = a.get("show")
        if isinstance(sh, dict) and isinstance(sh.get("parts"), list):
            sh["parts"] = [ids[i] for i in sh["parts"] if i in ids]
        elif for_all(a):  # ("all" in the old movie: these parts here)
            sh["parts"] = list(ids.values())
        elif not isinstance(sh, dict):
            a["show"] = {"parts": list(ids.values())}
    shots = spec.setdefault("shots", [])
    at = next((i + 1 for i, p in enumerate(shots) if p.get("id") == after), len(shots))
    new_models = [m for m in piece["models"] if (m.get("path"), m.get("id")) not in have_model]
    _models_apart(spec, piece, new_models, at)
    shots[at:at] = piece["shots"]
    _add_groups(spec, data, ids, report)
    if piece["annotations"]:
        spec.setdefault("annotations", []).extend(piece["annotations"])
    if piece["cuts"]:
        spec.setdefault("cuts", []).extend(piece["cuts"])
    for m in new_models:  # (P-06: whether these are the data a model was fitted in is not known)
        for name in ("fit", "mirror"):
            (m.get("place") or {}).pop(name, None)
    if new_models:
        spec.setdefault("models", []).extend(new_models)
    if take_look and data.get("look"):
        for k in ("look", "style"):
            if data["look"].get(k) is not None:
                spec[k] = copy.deepcopy(data["look"][k])
    from .look import without_xray
    without_xray(spec)  # PLAN-looks 1: an X-ray look or part look from an older file becomes Soft on black
    for k in ("lost", "check"):  # (which parts and arrows, by their new ids)
        got = [(kind, (ids if kind == "part" else ann_ids).get(i)) for kind, i in report.get(k) or []]
        report[k] = [q for q in dict.fromkeys(got) if q[1]]
    return spec, list(ids.values())
