"""A methods paragraph and a settings file with every movie (PLAN-3.7 Phase 8, R29).

Next to `name.mp4` the movie writes `name_settings.json` (the project's settings, the TomoReveal version, the input
files with their size and fingerprint) and `name_methods.txt`, a paragraph for a paper. Every value comes from the
project: a value that is not known is left as a blank (____), never guessed, and a sentence about a feature the movie
does not use is left out. Later phases add their own sentences here (slice averaging, colour by a measurement, models).
"""
import datetime
import json
import os

from .common import __version__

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
    from .overlays import voxel_size, suspicious_voxel
    v = voxel_size(spec, ds)
    return None if (v is None or ((spec.get("data") or {}).get("voxel_size_nm") is None and suspicious_voxel(v))) else float(v)


def _num(x):
    return f"{x:.1f}" if abs(x - round(x)) > 1e-9 else f"{int(round(x))}"


def _angstrom(v):
    """10.0, 13.48: at least one decimal, at most two (as a methods section writes a voxel size)."""
    t = f"{v:.2f}".rstrip("0")
    return t + "0" if t.endswith(".") else t


def _shown_structures(spec, ds):
    """[(id, name, key)] of the structures the movie draws."""
    from .parts import class_spec
    out = []
    for k in sorted(getattr(ds, "meshes", {}) or {}):
        c = class_spec(spec, ds, k)
        if c.get("show", True):
            out.append((k, c.get("name") or ds.classes[k]["name"], ds.classes[k]["key"]))
    return out


def _tomogram_words(spec, ds):
    """How the tomogram was shown, from the movie's parts; None when there is no tomogram."""
    if getattr(ds, "tomo", None) is None:
        return None
    from .parts import shot_tomogram
    st = (spec.get("style") or {}).get("tomogram") or {}
    if not st.get("show", True):
        return "not shown"
    op = float(st.get("opacity", 1.0))
    words = "a single opaque slice" if op >= 0.999 else f"a single see-through slice ({round(100 * op)} % opaque)"
    parts = [p for p in spec.get("shots") or [] if p.get("on", True)]
    from .parts import thickness_of  # 10.6: slices averaged over their neighbours
    n = thickness_of(spec); own = sorted({thickness_of(spec, p) for p in parts if p.get("type") != "card"} - {n})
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
    if any(p.get("type") == "slide" for p in parts):
        words += " moving through the volume"
    modes = {shot_tomogram(p)["mode"] for p in parts if p.get("type") != "card"}
    if "hidden" in modes and len(modes) > 1:
        words += ", faded out in some parts of the movie"
    elif modes == {"hidden"}:
        return "not shown"
    return words


def _surface_words(spec, ds):
    """'with 15 smoothing steps and softening level 0' (+ exceptions per structure) and the flat-sheet clause."""
    from collections import Counter
    from .volumes import FLAT
    shown = [q for q in _shown_structures(spec, ds) if ds.classes[q[0]].get("kind") != "model"]  # (those have their own)
    if not shown:
        return None, None
    sm = {k: ds.param(k, "smoothing") for k, _, _ in shown}
    so = {k: ds.param(k, "soften") for k, _, _ in shown}
    base_sm = Counter(sm.values()).most_common(1)[0][0]
    plain = [so[k] for k in so if so[k] != FLAT] or [0]
    base_so = Counter(plain).most_common(1)[0][0]
    main = f"with {base_sm} smoothing step{'s' if base_sm != 1 else ''} and softening level {base_so}"
    other = []
    for k, name, _ in shown:
        bits = []
        if sm[k] != base_sm:
            bits.append(f"{sm[k]} steps")
        if so[k] != base_so and so[k] != FLAT:
            bits.append(f"softening level {so[k]}")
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
    return main, flat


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
    s = [f"Movies were made with TomoReveal {__version__}."]
    if getattr(ds, "shape", None) is not None:
        nz, ny, nx = ds.shape; vox = _voxel(spec, ds)
        grid = f"{nx} × {ny} × {nz} voxels, {(_angstrom(vox) if vox else BLANK)} Å per voxel"
        tw = _tomogram_words(spec, ds)
        if tw is not None:
            s.append(f"The tomogram ({grid}) was shown as {tw}." if tw != "not shown" else f"The tomogram ({grid}) was not shown.")
    main, flat = _surface_words(spec, ds)
    if main is not None:
        segs = [x["name"] for x in srcs or [] if x["kind"].startswith("segmentation")]
        files = " and ".join(segs) if segs else BLANK
        s.append(f"Surfaces were made from {files} by marching cubes, {main}" + (f"; {flat}." if flat else "."))
    s += _colour_words(spec, ds)  # PLAN-3.7 12
    s += _model_words(spec, ds)  # PLAN-3.7 14
    s += _clip_words(spec, ds)  # PLAN-3.7 15
    s += _motion_words(spec)  # 2026-12-16
    s += _look_words(spec, ds)  # PLAN-looks 12
    s += _fill_words(spec, ds)  # PLAN-looks 10.7
    o = spec.get("output") or {}; size = o.get("size") or [None, None]
    w, h = (int(size[0]) // 2 * 2, int(size[1]) // 2 * 2) if size[0] and size[1] else (BLANK, BLANK)
    s.append(f"Movies were rendered at {w} × {h} pixels and {o.get('fps', BLANK)} frames per second and encoded as "
             f"{_encoding_words(spec)}.")
    return " ".join(s)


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


def _clip_times(spec, ds):
    """{clip part id: (start, end) in seconds} in the finished movie, with pauses and flights ({} when it can't be planned)."""
    import copy
    from .storyboard import build_plan
    try:
        plan = build_plan(copy.deepcopy(spec), ds)
    except Exception:  # noqa: BLE001 (then the times come from the parts' lengths)
        return {}
    out = {}
    for i, f in enumerate(plan.frames):
        if f.get("clip_t") is not None and f.get("card") is not None:
            out.setdefault(f["card"], [i, i])[1] = i + 1
    return {k: (a / plan.fps, b / plan.fps) for k, (a, b) in out.items()}


def _clip_words(spec, ds=None):
    """PLAN-3.7 15: one sentence per clip part: where it is in the movie and which file (and project) it came from."""
    from .clips import read_note
    from .storyboard import build_timeline  # noqa: F401 (the times come from the parts' lengths)
    from .groups import with_speeds
    out, t = [], 0.0
    clips = any(isinstance(p, dict) and p.get("type") == "clip" and p.get("on", True) for p in spec.get("shots") or [])
    times = _clip_times(spec, ds) if clips and ds is not None else {}
    for p in with_speeds(spec).get("shots") or []:  # (groups played faster or slower)
        if not isinstance(p, dict) or not p.get("on", True):
            continue
        secs = float(p.get("seconds") or 0)
        if p.get("type") == "clip":
            name = os.path.basename(p.get("path") or "") or BLANK; note = read_note(p.get("path") or "") or {}
            src = f", made with TomoReveal {note['app']} from the project {note['project']}" if note.get("app") and note.get("project") else ""
            a, b = times.get(p.get("id"), (t, t + secs))
            out.append(f"About seconds {a:.0f}–{b:.0f} of the movie are a clip from {name}{src}.")
        t += secs
    return out


FORMS = {"surface": "a finer molecular surface", "cartoon": "a cartoon (ribbons)", "sticks": "atoms as sticks", "balls": "atoms as balls"}


def _form_words(spec, m, parts):
    """The other forms an atomic model takes: close up, and in some parts (", and as ... in some parts"), or ""."""
    from . import models as M
    from .frame_passes import model_forms_of
    from .model_detail import close_of
    draw = (m.get("look") or {}).get("draw") or "surface"; close = close_of(m.get("look"), m.get("kind"))[0]
    own = list(dict.fromkeys(model_forms_of(p).get(M.key_of(m)) for p in parts))
    out = [f"as {FORMS[close]} where it is seen close up"] if close in FORMS and close != draw else []
    named = [FORMS[f] for f in own if f in FORMS and f != draw]
    if named:
        out.append(f"as {' or '.join(named)} in some parts")
    return ", and " + " and ".join(out) if out else ""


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


def _model_words(spec, ds):
    """PLAN-3.7 14: one sentence per model shown: its file, how it was drawn, how it was placed."""
    from . import models as M
    from .model_flips import fitted
    parts = [p for p in spec.get("shots") or [] if isinstance(p, dict) and p.get("on", True)]
    def named(key, other=None):
        return ((spec.get("classes") or {}).get(key) or {}).get("name") or other or str(key).split("#")[-1]
    shown = {c["key"] for c in (getattr(ds, "classes", None) or {}).values() if c.get("kind") == "model"}
    out = []
    for m in M.models_of(spec):
        if M.key_of(m) not in shown:
            continue
        name = os.path.basename(m.get("path") or "") or BLANK; lk = m.get("look") or {}
        if m.get("kind") == "atoms":
            how = {"tube": "a tube through the backbone (Cα atoms)", "balls": "atoms as balls"}.get(
                lk.get("draw"), f"a molecular surface at {float(lk.get('resolution') or M.RESOLUTION):g} Å resolution "
                                "(the sum of a Gaussian for each atom)")
            what = f"The atomic model {name} was drawn as {how}" + _form_words(spec, m, parts)
        elif m.get("kind") == "map":
            c = lk.get("contour")
            what = f"The density map {name} was drawn as a surface at contour level {('%.4g' % c) if c is not None else 'the 96th percentile of its values'}"
        else:
            what = f"The mesh {name} was drawn as it is"
        on = (m.get("place") or {}).get("on")
        where = ""
        if isinstance(on, dict) and on.get("structure"):
            where = f", placed by hand standing on the surface of {named(on['structure'])}"
        elif m.get("place"):  # (no mark of a fit: how it was placed is not known; a mirror image: the fit no longer holds)
            fit = fitted(m["place"])
            where = ", placed" if not fit else (f", fitted into {named(fit.get('structure'), fit.get('name'))}"
                                                + (", then moved by hand" if fit.get("moved") else ""))
        out.append(what + where + _size_words(spec, ds, m, parts) + ".")
    return out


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
    elif any(lk.part_style35(spec, (p.get("look") or {})).get("palette") == "clay"
             for p in spec.get("shots") or [] if isinstance(p, dict) and isinstance(p.get("look"), dict)):
        out.append("In some parts, structures other than the ones chosen were drawn in one grey.")
    if float(L.get("glow", 0.0) or 0.0) > 0:  # PLAN-looks 9.5 (Wax)
        out.append("Thin parts of the structures were drawn lighter, as if light shone through them; this is for "
                   "illustration and does not show density.")
    return out


FILL_HOW = {"closed": "closed shapes filled in 3D", "slices": "filled holes in each slice",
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
        n = len([k for k in src.get("leave_out") or [] if not hasattr(ds, "id_of") or ds.id_of(k) is not None])
        left = f", without the insides of {n} vesicle and organelle structure{'s' if n != 1 else ''}" if n else ""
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


def _colour_words(spec, ds):
    """PLAN-3.7 12: one sentence per structure coloured by a measurement (in the whole movie or in some part), with the
    range its colour ramp spans (as the colour key shows it)."""
    from . import surface_styles as ss
    from .look import style_of
    from .parts import class_spec
    classes = getattr(ds, "classes", None) or {}
    styles = [None] + [((p.get("look") or {}).get("styles")) for p in spec.get("shots") or [] if isinstance(p, dict)]
    vox = _voxel(spec, ds); nm = vox / 10.0 if vox else None
    names = {c["key"]: c.get("name", c["key"]) for c in classes.values()}
    out, seen = [], set()
    for kk, c in classes.items():
        for own in styles:
            cb = ss.colour_of(style_of(spec, c["key"], own))
            if cb is None:
                continue
            sig = (c["key"], tuple(sorted((k, str(v)) for k, v in cb.items())))
            if sig in seen:
                continue
            seen.add(sig)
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
