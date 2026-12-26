"""A methods paragraph and a settings file with every movie (PLAN-3.7 Phase 8, R29).

Next to `name.mp4` the movie writes `name_settings.json` (the project's settings, the TomoReveal version, the input
files with their size and fingerprint) and `name_methods.txt`, a paragraph for a paper. Every value comes from the
project: a value that is not known is left as a blank (____), never guessed, and a sentence about a feature the movie
does not use is left out. Later phases add their own sentences here (slice averaging, colour by a measurement, models).
"""
import datetime
import json
import os

from .common import UserError, __version__

BLANK = "____"
CODECS = {"h264": "H.264", "h265": "H.265"}
CONTAINERS = {"mp4": "MP4", "mov": "QuickTime (MOV)", "mov-transparent": "QuickTime (MOV)", "mov-prores": "QuickTime (MOV)"}


# ---- the input files ----
def sources(st):
    """[{kind, name, path}] of the files a Studio uses now: the tomogram and the segmentations that are switched on."""
    out = []
    src = getattr(st, "tomo_source", None) or ""
    if src.startswith("file:"):
        out.append(dict(kind="tomogram", path=src[5:]))
    elif src.startswith("session:"):
        path = src[len("session:"):].rsplit(":", 1)[0]
        out.append(dict(kind="tomogram (Dragonfly session)", path=path))
    for s in getattr(st, "seg_sources", None) or []:
        if s.get("enabled") and s.get("usable", True):
            kind = {"dragonfly": "segmentation (Dragonfly session)", "labels": "segmentation (labels)",
                    "scores": "segmentation (scores)"}.get(s.get("kind"), "segmentation")
            if not any(o["path"] == s["path"] and o["kind"] == kind for o in out):
                out.append(dict(kind=kind, path=s["path"]))
    for m in getattr(st, "models", None) or []:  # PLAN-3.7 14
        if m.get("path") and m.get("id") not in (getattr(st, "model_notes", None) or {}):
            out.append(dict(kind="model", path=m["path"]))
    for o in out:
        o["name"] = os.path.basename(o["path"])
    return out


def _with_fingerprints(srcs):
    from .project import fingerprint
    out = []
    for s in srcs or []:
        d = dict(s)
        try:
            d["size"] = os.path.getsize(s["path"]); d["fingerprint"] = fingerprint(s["path"])
        except OSError:
            d["size"] = None; d["fingerprint"] = None  # (moved or gone since it was read)
        out.append(d)
    return out


# ---- the values ----
def _voxel(spec, ds):
    from .overlays import voxel_in_doubt, voxel_size
    v = voxel_size(spec, ds)
    return None if v is None or voxel_in_doubt(spec, ds) else float(v)


def _seen(spec, ds):
    """Keys of the structures and models that show in some frame of the movie, or None when that can't be worked out (then
    the eyes of the whole movie decide). 25 Dec 2026: surfaces were described in a movie of slices alone."""
    import copy
    from .look import closeup_factor
    from .parts import target_items
    from .storyboard import build_plan
    try:
        frames = build_plan(copy.deepcopy(dict(spec, annotations=[])), ds).frames
        left = {c["key"] for c in ds.classes.values()}; out = set()
        for s in frames:
            if not left:
                break
            if s.get("card") or not s.get("reveal"):
                continue
            vis, pop = s.get("vis") or {}, s.get("pop") or {}; focus = {}
            for k, c in target_items(s.get("target")):
                focus.setdefault(k, []).append(c)
            for k in list(left):
                w = max(closeup_factor(s, k, c) for c in focus.get(k) or [None])
                if w * (1.0 - float(vis.get(k, 0.0))) * float(pop.get(k, 1.0)) > 0.02:
                    out.add(k); left.discard(k)
    except (UserError, AttributeError, KeyError, IndexError, TypeError, ValueError, OSError):
        return None
    return out if frames else None


def _num(x):
    return f"{x:.1f}" if abs(x - round(x)) > 1e-9 else f"{int(round(x))}"


def _angstrom(v):
    """10.0, 13.48: at least one decimal, at most two (as a methods section writes a voxel size)."""
    t = f"{v:.2f}".rstrip("0")
    return t + "0" if t.endswith(".") else t


def _on(spec):
    """The parts that play: one switched off is not in the movie, so nothing is said about it (2026-12-24)."""
    return [p for p in spec.get("shots") or [] if isinstance(p, dict) and p.get("on", True)]


def _part_looks(spec):
    return [p["look"] for p in _on(spec) if isinstance(p.get("look"), dict)]


def _shown_structures(spec, ds, seen=None):
    """[(id, name, key)] of the segmented structures the movie draws (a model has a sentence of its own). seen: of _seen."""
    from .parts import class_spec
    out = []
    for k in sorted(getattr(ds, "meshes", {}) or {}):
        c = class_spec(spec, ds, k)
        if c.get("show", True) and ds.classes[k].get("kind") != "model" and (seen is None or ds.classes[k]["key"] in seen):
            out.append((k, c.get("name") or ds.classes[k]["name"], ds.classes[k]["key"]))
    return out


def _tomogram_words(spec, ds):
    """How the tomogram was shown, from the movie's parts; None when there is no tomogram."""
    if getattr(ds, "tomo", None) is None:
        return None
    from .parts import default_opacity, shot_tomogram
    parts = [p for p in _on(spec) if p.get("type") not in ("card", "clip")]; most = default_opacity(spec)
    def shown(p):  # how opaque the slice is in part p (2026-12-24: only the Look step's opacity was read)
        t = shot_tomogram(p)
        return {"shown": 1.0, "hidden": 0.0, "faded": float(t.get("opacity", 0.4))}.get(t["mode"], most)
    ops = {p.get("id"): round(shown(p), 2) for p in parts}; seen = sorted({v for v in ops.values() if v > 0.005}, reverse=True)
    if not seen:
        return "not shown"
    def op_words(v):
        return "opaque" if v >= 0.995 else f"see-through ({round(100 * v)} % opaque)"
    words = f"a single {op_words(seen[0])} slice" if len(seen) == 1 else "a single slice"
    if len(seen) == 1 and seen[0] < 0.995:
        words = f"a single see-through slice ({round(100 * seen[0])} % opaque)"
    from .parts import thickness_of  # 10.6: slices averaged over their neighbours
    n = thickness_of(spec); own = sorted({thickness_of(spec, p) for p in parts if ops.get(p.get("id"), 0) > 0.005} - {n})
    if n > 1 or own:
        vox = _voxel(spec, ds)
        def nm(k):
            return f", {k * vox / 10:.1f} nm" if vox else ""
        if n > 1:
            words = words.replace("a single opaque", "an opaque").replace("a single", "a") + f" averaged over {n} neighbouring slices{nm(n)}"
            if own:
                words += " (" + " or ".join(f"{k} slices" if k > 1 else "one slice" for k in own) + " in some parts)"
        else:
            words += " (averaged over " + " or ".join(f"{k}" for k in own) + " neighbouring slices in some parts)"
    if len(seen) > 1:
        words += f", {op_words(seen[0])} in some parts of the movie and " + " or ".join(op_words(v) for v in seen[1:]) + " in others,"
    if any(p.get("type") == "slide" and ops[p.get("id")] > 0.005 for p in parts):
        words += " moving through the volume"
    words = words.rstrip(",")
    if any(v <= 0.005 for v in ops.values()):
        words += ", faded out in some parts of the movie"
    return words


def _blurred(level):
    from .volumes import SOFTEN_SIGMA, SOFTEN_STEPS
    s = SOFTEN_SIGMA.get(int(level or 0))
    return f"the mask first blurred (Gaussian, σ = {s:g} voxel{'s' if s != 1 else ''}) and {SOFTEN_STEPS[int(level)]} more smoothing steps" if s else "the mask not blurred"


def _speck_words(spec, ds, seen=None):
    """'Objects smaller than 30 voxels (2 080 nm³) were left out of A and B.' for each size, or nothing (2026-12-24)."""
    by = {}
    for k, name, _ in _shown_structures(spec, ds, seen):
        n = int(ds.param(k, "min_object_voxels") or 0)
        if n > 1:
            by.setdefault(n, []).append(name)
    vox = _voxel(spec, ds); out = []
    for n, names in sorted(by.items()):
        nm = f" ({_num(n * (vox / 10.0) ** 3)} nm³)" if vox else ""
        out.append(f"Objects smaller than {n} voxels{nm} were left out of {_and(names)}.")
    return out


def _surface_words(spec, ds, seen=None):
    """', with 15 Taubin smoothing steps' and what else decides the surfaces (+ exceptions per structure) and the flat-sheet clause."""
    from collections import Counter
    from .volumes import FLAT
    shown = _shown_structures(spec, ds, seen)
    if not shown:
        return None, None
    sm = {k: ds.param(k, "smoothing") for k, _, _ in shown}
    so = {k: ds.param(k, "soften") for k, _, _ in shown}
    base_sm = Counter(sm.values()).most_common(1)[0][0]
    plain = [so[k] for k in so if so[k] != FLAT] or [0]
    base_so = Counter(plain).most_common(1)[0][0]
    main = f"with {base_sm} Taubin smoothing step{'s' if base_sm != 1 else ''}" + (f", {_blurred(base_so)}" if base_so else "")
    other = []
    for k, name, _ in shown:
        bits = []
        if sm[k] != base_sm:
            bits.append(f"{sm[k]} steps")
        if ds.param(k, "detail") == 2:
            bits.append("made from every 2nd voxel")
        if so[k] != base_so and so[k] != FLAT:
            bits.append(_blurred(so[k]))
        if bits:
            other.append(f"{name}: " + ", ".join(bits))
    if other:
        main += " (" + "; ".join(other) + ")"
    flats = [(k, name) for k, name, _ in shown if so[k] == FLAT]
    flat = None
    if flats:
        vox = _voxel(spec, ds); th = []
        for k, name in flats:
            m = ds.meshes.get(k); fd = getattr(m, "field_data", None)
            t = float(fd["thickness"][0]) if fd is not None and "thickness" in fd else None
            th.append(BLANK if t is None else _num(t * vox / 10.0 if vox else t))
        names = " and ".join(n for _, n in flats)
        nm = th[0] if len(set(th)) == 1 else ", ".join(th)
        flat = f"{names} {'was' if len(flats) == 1 else 'were'} drawn as flat sheets {nm} {'nm' if vox or BLANK in th else 'voxels'} thick"
    b = int(spec.get("bin") or 1); how = f" on every {b}{'nd' if b == 2 else 'th'} voxel" if b > 1 else ""
    cuts = [(name, ds.classes[k].get("threshold")) for k, name, _ in shown if ds.classes[k].get("kind") == "score"]
    if cuts:  # 2026-12-24: the threshold decides the surface of a score volume more than anything else
        same = len({v for _, v in cuts}) == 1 and len(cuts) == len(shown)
        how += " at a score of " + (f"{cuts[0][1]:g}" if same else _and([f"{v:g} ({name})" for name, v in cuts]))
    return f"{how}, {main}", flat


def _part_surface_words(spec, ds, seen=None):
    """2026-12-24: the membranes a part draws smoother than the movie does, or as flat sheets (a model, not the data)."""
    from .look import is_membrane
    from .volumes import FLAT
    out = []; shown = _shown_structures(spec, ds, seen)
    for level in sorted({lk["soften"] for lk in _part_looks(spec) if isinstance(lk.get("soften"), int)}):
        names = [n for k, n, key in shown if is_membrane(spec, key, n) and ds.param(k, "soften") not in (level, FLAT)]
        if names:
            how = "as flat sheets of even thickness, a model of the membrane" if level == FLAT else f"from {_blurred(level)}"
            out.append(f"In some parts of the movie, {_and(names)} {'was' if len(names) == 1 else 'were'} drawn {how}.")
    return out


def _encoding_words(spec):
    from .encode import output_settings
    o = spec.get("output") or {}
    out = []
    for f in output_settings(o):
        if f == "mov-transparent":
            out.append("ProRes 4444 with transparency (MOV)")
        elif f == "mov-prores":
            out.append("ProRes 422 HQ (MOV)")
        else:
            out.append(f"{CODECS.get(o.get('codec', 'h264'), BLANK)} ({CONTAINERS[f]})")
    return " and ".join(dict.fromkeys(out)) or BLANK


def paragraph(spec, ds, srcs=None):
    """The methods paragraph for this movie (plain text, one paragraph)."""
    s = [f"Movies were made with TomoReveal {__version__}."]; seen = _seen(spec, ds)
    if getattr(ds, "shape", None) is not None:
        nz, ny, nx = ds.shape; vox = _voxel(spec, ds)
        grid = f"{nx} × {ny} × {nz} voxels, {(_angstrom(vox) if vox else BLANK)} Å per voxel"
        b = int(spec.get("bin") or 1)
        if getattr(ds, "stretch", None):  # 24 Dec 2026
            grid += f", interpolated from voxels of {' × '.join(f'{v * _typed_by(spec, ds, vox):.4g}' for v in ds.file_sizes)} Å"
        if b > 1 and getattr(ds, "tomo", None) is not None:  # Size: half / quarter
            grid += f", the mean of {b} × {b} × {b} voxels of the file"
        tw = _tomogram_words(spec, ds)
        if tw is not None:
            s.append(f"The tomogram ({grid}) was shown as {tw}." if tw != "not shown" else f"The tomogram ({grid}) was not shown.")
        s += _flip_words(spec)
    main, flat = _surface_words(spec, ds, seen)
    if main is not None:
        segs = [x["name"] for x in srcs or [] if x["kind"].startswith("segmentation")]
        files = " and ".join(segs) if segs else BLANK
        s.append(f"Surfaces were made from {files} by marching cubes{main}" + (f"; {flat}." if flat else "."))
        s += _speck_words(spec, ds, seen); s += _part_surface_words(spec, ds, seen)
    s += _colour_words(spec, ds, seen)  # PLAN-3.7 12
    s += _model_words(spec, ds, seen)  # PLAN-3.7 14
    s += _clip_words(spec, ds)  # PLAN-3.7 15
    s += _motion_words(spec)  # 2026-12-16
    s += _moved_words(spec, ds, seen)  # 25 Dec 2026
    s += _look_words(spec, ds)  # PLAN-looks 12
    s += _fill_words(spec, ds)  # PLAN-looks 10.7
    o = spec.get("output") or {}; size = o.get("size") or [None, None]
    w, h = (int(size[0]) // 2 * 2, int(size[1]) // 2 * 2) if size[0] and size[1] else (BLANK, BLANK)
    s.append(f"Movies were rendered at {w} × {h} pixels and {o.get('fps', BLANK)} frames per second"
             f"{' with motion blur' if o.get('motion_blur') else ''} and encoded as "
             f"{_encoding_words(spec)}.")
    return " ".join(s)


def _typed_by(spec, ds, vox):
    """How much larger the typed voxel size is than the file's (1: nothing typed): the file's three sizes go with it."""
    if not vox or not (spec.get("data") or {}).get("voxel_size_nm"):
        return 1.0
    return vox / (int(spec.get("bin") or 1) * min(ds.file_sizes))


def _flip_words(spec):
    """25 Dec 2026: a volume shown flipped: along one or three axes it is a mirror image, along two only turned."""
    axes = [a.upper() for a in "xyz" if a in (spec.get("flip") or ())]
    if not axes:
        return []
    along = f"along {_and(axes)}"
    return [f"The volume was shown mirrored {along} compared with the files, which reverses its handedness." if len(axes) % 2 else
            f"The volume was shown turned by 180° compared with the files (flipped {along}; its handedness is unchanged)."]


def _moved_words(spec, ds, seen=None):
    """25 Dec 2026: objects and models drawn away from their places in the data, said so nobody takes them for data."""
    from . import models as M
    from .model_steps import movie_place, places_of
    from .objects import move_of
    from .parts import class_spec
    classes = {c["key"]: class_spec(spec, ds, k).get("name", c.get("name", c["key"])) for k, c in (getattr(ds, "classes", None) or {}).items()}
    names = {M.key_of(m): os.path.basename(m.get("path") or "") or BLANK for m in M.models_of(spec)}; out, objs = [], []
    for p in _on(spec):
        mv = move_of(p)
        if mv is not None and mv["move"]["kind"] != "fade":
            objs += [k for k, _c in mv["items"] if k not in objs and (seen is None or k in seen)]
    if objs:
        out.append(f"Objects of {_and([classes.get(k, names.get(k, BLANK)) for k in objs])} were turned or moved away from their places for the "
                   "movie only; their places there are not those in the data.")
    if getattr(ds, "shape", None) is None:
        return out
    for key, name in names.items():
        if seen is not None and key not in seen:
            continue
        own = [q[key] for q in map(places_of, _on(spec)) if key in q]; base = movie_place(spec, key, ds.shape) if own else None
        if not own or base is None:
            continue
        def far(q):
            return any(abs(float(a) - float(b)) > 1e-3 for f in ("centre", "rot") for a, b in zip(q.get(f) or (), base.get(f) or ()))
        sizes = sorted({round(M.scale_of(q), 3) for q in own} - {round(M.scale_of(base), 3)})
        if any(far(q) for q in own) or sizes:
            out.append(f"The model {name} was moved or turned in parts of the movie for illustration" +
                       (f", and shown there at {_and([f'{v:.3g}' for v in sizes])} times its real size (not to scale)" if sizes else "") + ".")
    return out


def _motion_words(spec):
    """2026-12-16: chains moved for the movie and morphs, said plainly so nobody takes them for data."""
    from . import models as M
    from .chain_moves import assembly_of, chain_look_of
    from .morph import morph_of
    from .parts import chains_hidden_in
    names = {M.key_of(m): os.path.basename(m.get("path") or "") or BLANK for m in M.models_of(spec)}
    shots = [p for p in spec.get("shots") or [] if isinstance(p, dict) and p.get("on", True)]
    out = []
    moved = sorted({names.get(k, BLANK) for p in shots for k in list(chains_hidden_in(p)) + list(assembly_of(p))})
    if moved:
        out.append(f"Chains of {' and '.join(moved)} were moved apart, together or out of view for the movie only; "
                   "these motions are illustrations, not measured or simulated movements.")
    if any(chain_look_of(p) for p in shots):
        out.append("Some chains were drawn see-through or in their own colour in parts of the movie.")
    for p in shots:
        w = morph_of(p)
        if w:
            out.append(f"The change from {names.get(w['from'], BLANK)} to {names.get(w['to'], BLANK)} is a shape "
                       "interpolation (blended distance fields) for illustration, not a computed conformational change.")
    return out


def _clip_seconds(spec, ds):
    """{clip part id: (first, last second)} in the movie as it plays: with pauses, camera flights and groups (2026-12-24:
    the parts' own lengths were added up, a few seconds short in a movie of many parts)."""
    if ds is not None:
        import copy
        from .storyboard import build_plan
        try:
            plan = build_plan(copy.deepcopy(spec), ds); at = {}
            for i, f in enumerate(plan.frames):
                if f.get("clip_t") is not None:
                    a, _b = at.get(f.get("part"), (i, i)); at[f.get("part")] = (a, i + 1)
            return {k: (a / plan.fps, b / plan.fps) for k, (a, b) in at.items()}
        except (UserError, KeyError, ValueError, IndexError, OSError):
            pass
    from .groups import with_speeds
    out, t = {}, 0.0
    for p in _on(with_speeds(spec)):  # (groups played faster or slower)
        secs = float(p.get("seconds") or 0); out[p.get("id")] = (t, t + secs); t += secs
    return out


def _clip_words(spec, ds=None):
    """PLAN-3.7 15: one sentence per clip part: where it is in the movie and which file (and project) it came from."""
    from .clips import read_note
    clips = [p for p in _on(spec) if p.get("type") == "clip"]; at = _clip_seconds(spec, ds) if clips else {}
    out = []
    for p in clips:
        if p.get("id") not in at:
            continue  # (left out of the movie: its file is gone)
        name = os.path.basename(p.get("path") or "") or BLANK; note = read_note(p.get("path") or "") or {}
        src = f", made with TomoReveal {note['app']} from the project {note['project']}" if note.get("app") and note.get("project") else ""
        a, b = at[p["id"]]
        out.append(f"About seconds {_num(round(a, 1))}–{_num(round(b, 1))} of the movie are a clip from {name}{src}.")
    return out


def _fit_words(spec, fit):
    """2026-12-24: how a model was fitted into an object ("placed by hand" was said of these too)."""
    key = fit.get("structure") or ""; sname = ((spec.get("classes") or {}).get(key) or {}).get("name") or fit.get("name") or "an object"
    try:
        f = fit["fits"][int(fit.get("chosen") or 0)]
    except (IndexError, TypeError, ValueError):
        f = {}
    if isinstance(f.get("inside"), (int, float)):
        how = f"; {100 * f['inside']:.0f} % of the model lies inside it"
    elif isinstance(f.get("match"), (int, float)):
        how = f"; overlap (Dice) {f['match']:.2f}"
    else:
        how = ""
    return f", fitted into one object of {sname} by the overlap of their shapes{how}" + (", then moved by hand" if fit.get("moved") else "")


def _resolution_words(spec, m):
    """'2 Å resolution', or for a long model '8 Å resolution, and at 2 Å where seen close up' (25 Dec 2026: its surface
    from afar is coarser than the one chosen: models.far_resolution)."""
    from . import models as M
    from .frame_passes import model_forms_of
    lk = m.get("look") or {}; near = float(lk.get("resolution") or M.RESOLUTION)
    try:
        far = float(M.far_resolution(M.read(m["path"]), lk))
    except (UserError, OSError, KeyError, ValueError):
        return f"{near:g} Å resolution"
    if far <= near * 1.02:
        return f"{near:g} Å resolution"
    shots = [p for p in _on(spec) if p.get("type") not in ("card", "clip")]
    if shots and all(model_forms_of(p).get(M.key_of(m)) == "far" for p in shots):
        return f"{far:.3g} Å resolution"
    return f"{far:.3g} Å resolution, and at {near:g} Å where seen close up"


FORMS = {"surface": "a finer molecular surface", "cartoon": "a cartoon (ribbons)", "sticks": "sticks", "balls": "balls"}


def _form_words(spec, m, parts):
    """The other forms an atomic model takes: close up, and in some parts, or ""."""
    from . import models as M
    from .frame_passes import model_forms_of
    from .model_detail import close_of
    draw = (m.get("look") or {}).get("draw") or "surface"; close = close_of(m.get("look"), m.get("kind"))[0]
    own = {model_forms_of(p).get(M.key_of(m)) for p in parts} & set(FORMS) - {draw}
    out = f", and from close up as {FORMS[close]}" if close in FORMS and close != draw else ""
    return out + (f", and in some parts as {_and([FORMS[v] for v in sorted(own)])}" if own else "")


def _size_words(spec, ds, m, parts):
    """"not to scale", with how much, for a model enlarged in the movie, in some parts or by the one it follows; or ""."""
    from . import models as M
    from .model_steps import movie_place, places_of
    key = M.key_of(m); lead = M.leader_of(M.models_of(spec), m) or m
    sc = M.scale_of(movie_place(spec, key, ds.shape) or {}); out = ""
    if abs(sc - 1.0) > 1e-6:  # 2026-12-16: resized on its box
        out = f", and shown at {sc:.3g} times its real size (not to scale)"
    own = sorted({round(M.scale_of(q), 4) for p in parts if (p.get("each") or {}).get(key) != "hide"
                  for q in [places_of(p).get(M.key_of(lead))] if q is not None and abs(M.scale_of(q) - sc) > 1e-6})
    if own:
        out += f", and shown at {' or '.join(f'{v:.3g}' for v in own)} times its real size in some parts"
        out += "" if own == [1.0] else " (not to scale)"
    return out


def _model_words(spec, ds, seen=None):
    """PLAN-3.7 14: one sentence per model shown: its file, how it was drawn, how it was placed."""
    from . import models as M
    from .model_flips import fitted
    from .parts import class_spec
    parts = _on(spec)
    shown = {c["key"] for k, c in (getattr(ds, "classes", None) or {}).items()
             if c.get("kind") == "model" and class_spec(spec, ds, k).get("show", True) and (seen is None or c["key"] in seen)}
    out = []
    for m in M.models_of(spec):
        if M.key_of(m) not in shown:
            continue
        name = os.path.basename(m.get("path") or "") or BLANK; lk = m.get("look") or {}
        if m.get("kind") == "atoms":
            how = {"tube": "a tube through the backbone (Cα atoms)", "balls": "atoms as balls"}.get(
                lk.get("draw"), f"a molecular surface at {_resolution_words(spec, m)} (the sum of a Gaussian for each atom)")
            what = f"The atomic model {name} was drawn as {how}" + _form_words(spec, m, parts)
        elif m.get("kind") == "map":
            c = lk.get("contour")
            what = f"The density map {name} was drawn as a surface at contour level {('%.4g' % c) if c is not None else 'the 96th percentile of its values'}"
        else:
            what = f"The mesh {name} was drawn as it is"
        on = (m.get("place") or {}).get("on")
        where = ""
        if isinstance(on, dict) and on.get("structure"):
            sname = ((spec.get("classes") or {}).get(on["structure"]) or {}).get("name") or on["structure"].split("#")[-1]
            where = f", placed by hand standing on the surface of {sname}"
        elif m.get("place"):  # (no mark of a fit: how it was placed is not known; a mirror image: the fit no longer holds)
            fit = fitted(m["place"]); where = _fit_words(spec, fit) if fit else ", placed"
        out.append(what + where + _size_words(spec, ds, m, parts) + ".")
    return out


def _and(names):
    """'A', 'A and B', 'A, B and C'."""
    names = [str(n) for n in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def _look_words(spec, ds):
    """PLAN-looks 12: a sentence when the look changes what the picture shows: Clay with colour draws every structure
    but the chosen ones in one grey (in the whole movie, or in some parts)."""
    from . import look as lk
    from .parts import class_spec
    L = lk.style35(spec); out = []
    names = {c["key"]: class_spec(spec, ds, kk).get("name", c["name"]) for kk, c in (getattr(ds, "classes", None) or {}).items()}
    if L.get("palette") == "clay":
        chosen = [k for k in (L.get("in_colour") or []) if k not in ("focus", "auto")]
        if not chosen and "auto" in (L.get("in_colour") or []) and getattr(ds, "classes", None):  # (after stage A)
            auto = lk.clay_auto(spec, ds); chosen = [c["key"] for c in ds.classes.values() if c["key"] in auto]
        kept = [names.get(k, k) for k in chosen]
        s = ("All structures except " + " and ".join(kept) + " were drawn in one grey" if kept
             else "All structures were drawn in one grey")
        s += "; in close-ups, the structures in focus came into their own colour" if "focus" in (L.get("in_colour") or []) else ""
        out.append(s + ".")
    elif any(lk.part_style35(spec, own).get("palette") == "clay" for own in _part_looks(spec)):
        out.append("In some parts, structures other than the ones chosen were drawn in one grey.")
    painted = [float(x.get(k, 0.0) or 0.0) > 0 for x in [L] + [lk.part_style35(spec, own) for own in _part_looks(spec)]
               for k in ("granulation", "edge_pool", "paper")]
    if any(painted):  # PLAN-looks 12 (Painted)
        out.append("Surfaces were drawn in a painted style: their texture and darker edges are for illustration and do not "
                   "show density.")
    if any(float(x.get("glow", 0.0) or 0.0) > 0 for x in [L] + [lk.part_style35(spec, own) for own in _part_looks(spec)]):  # 9.5 (Wax)
        out.append("Thin parts of the structures were drawn lighter, as if light shone through them; this is for "
                   "illustration and does not show density.")
    return out


FILL_HOW = {"ends": "open shapes closed by straight lines where the segmentation ends",
            "closed": "closed shapes filled in 3D", "slices": "filled holes in each slice",
            "bridge": "gaps up to {nm} bridged", "surrounded": "space mostly surrounded by the structure filled"}


def _fill_words(spec, ds):
    """PLAN-looks 10.7: one sentence when fills are shown: how many objects' insides, by which ways, and that fills
    are an illustration, not part of the segmentation."""
    from . import fills as F
    from .parts import class_spec
    fl = [f for f in F.fills_of(spec) if f.get("on", True) and F.usable(spec, f) and not (hasattr(ds, "id_of") and F.objects_gone(ds, f))]
    if not fl:
        return []
    cyto = [f for f in fl if f["source"].get("kind") == "around"]
    fl = [f for f in fl if f not in cyto]
    out = []
    for f in cyto[:1]:  # 2026-12-21: the space around the structures (never called "cytoplasm": the user)
        src = f["source"]; frm = src.get("from"); kk = ds.id_of(frm) if frm and hasattr(ds, "id_of") else None
        where = (f"the label \"{class_spec(spec, ds, kk).get('name', frm)}\"" if kk is not None
                 else "the space not taken by any structure")
        gone = [ds.id_of(k) for k in src.get("leave_out") or []] if hasattr(ds, "id_of") else []
        gone = [str(class_spec(spec, ds, kk).get("name")) for kk in gone if kk is not None]
        left = f", without the inside of {_and(gone)}" if gone else ""
        shown = "a soft see-through cloud" if f.get("in_3d") == "cloud" else "a flat colour"
        out.append(f"The space around the structures ({where}{left}) was shown as {shown} for illustration; it is not part of the "
                   "segmentation.")
    inside = [f for f in fl if f["source"].get("kind") == "inside"]
    n = 0; used = {}; parents = []
    for f in inside:
        try:
            _, rep = F.compute(spec, ds, f)
        except F.UserError:
            continue
        for m in F.METHODS:
            if rep.get(m):
                n += rep[m]; used.setdefault(m, float(f.get("bridge_nm", 16.0)))
        for k in F.parents(f):
            kk = ds.id_of(k) if hasattr(ds, "id_of") else None
            name = class_spec(spec, ds, kk).get("name", k) if kk is not None else k
            if name not in parents:
                parents.append(name)
    end = "; fills are not part of the segmentation."
    other = len(fl) > len(inside)
    if not n:
        rest = [f for f in fl if f not in inside]
        return out + ([f"Empty space was {_fill_shown(rest)} for illustration by hand" + end] if other else [])
    gap = (lambda v: f"{_num(v)} nm") if _voxel(spec, ds) else (lambda v: f"{_num(v / F._vox_nm(spec, ds))} voxels")
    how = "; ".join(FILL_HOW[m].format(nm=gap(used[m])) for m in F.METHODS if m in used)
    s = (f"The inside of {n} object{'s' if n != 1 else ''} of {' and '.join(parents)} was {_fill_shown(inside)} for "
         f"illustration ({how})")
    return out + [s + (", and other empty space was filled by hand" if other else "") + end]


def _fill_shown(fl):
    """How fills were drawn, in words: all as soft clouds (the default since 2026-12-21), all flat, or in colour."""
    kinds = {"cloud" if f.get("in_3d", "cut") == "cloud" else "flat" if f.get("blend", "tint") == "paint"
             and f.get("in_3d", "cut") == "cut" else "colour" for f in fl}
    return {"cloud": "shown as a soft see-through cloud", "flat": "filled with a flat colour"}.get(
        kinds.pop() if len(kinds) == 1 else "", "filled with colour")


def _colour_words(spec, ds, seen=None):
    """PLAN-3.7 12: one sentence per structure coloured by a measurement (in the whole movie or in some part), with the
    range its colour ramp spans (as the colour key shows it)."""
    from . import surface_styles as ss
    from .look import style_of
    from .parts import class_spec
    classes = getattr(ds, "classes", None) or {}
    styles = [None] + [own.get("styles") for own in _part_looks(spec)]
    vox = _voxel(spec, ds); nm = vox / 10.0 if vox else None
    names = {c["key"]: class_spec(spec, ds, kk).get("name", c.get("name", c["key"])) for kk, c in classes.items()}
    out, done = [], set()
    for kk, c in classes.items():
        if not class_spec(spec, ds, kk).get("show", True) or (seen is not None and c["key"] not in seen):
            continue  # (25 Dec 2026: a structure that never shows)
        for own in styles:
            cb = ss.colour_of(style_of(spec, c["key"], own))
            if cb is None:
                continue
            sig = (c["key"], tuple(sorted((k, str(v)) for k, v in cb.items())))
            if sig in done:
                continue
            done.add(sig)
            mesh = (getattr(ds, "meshes", None) or {}).get(kk)
            if mesh is None:
                continue
            other = None
            if cb["by"] == "distance" and cb.get("to"):
                oid = ds.id_of(cb["to"]); other = ds.meshes.get(oid) if oid is not None else None
            try:
                _, lo, hi = ss.values(ds, kk, mesh, cb, nm, other_mesh=other)
            except (KeyError, ValueError, IndexError, MemoryError):
                continue
            name = class_spec(spec, ds, kk).get("name", c["name"])
            out.append(ss.methods_words(cb, name, lo, hi, names, nm) + ".")
    return out


def settings_record(spec, ds, srcs=None, movies=None):
    """What goes into name_settings.json."""
    vox = _voxel(spec, ds)
    return dict(tomoreveal=__version__, made=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                movies=[os.path.basename(p) for p in (movies or [])],
                data=dict(grid_xyz=list(ds.shape[::-1]) if getattr(ds, "shape", None) is not None else None, voxel_size_A=vox),
                inputs=_with_fingerprints(srcs),
                fingerprint="SHA-256 of the file size and its first and last MiB (as TomoReveal projects use to find files)",
                settings=spec)


def paths_for(movie):
    base = os.path.splitext(movie)[0]
    return base + "_settings.json", base + "_methods.txt"


def write(movie, spec, ds, srcs=None, movies=None):
    """Write name_settings.json and name_methods.txt next to the movie. Returns their paths (UTF-8, read by other
    programs: 3.6.2 Windows rule)."""
    js, txt = paths_for(movie)
    with open(js, "w", encoding="utf-8") as f:
        json.dump(settings_record(spec, ds, srcs, movies or [movie]), f, indent=1, default=str)
    with open(txt, "w", encoding="utf-8") as f:
        f.write(paragraph(spec, ds, srcs) + "\n")
    return js, txt
