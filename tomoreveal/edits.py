"""Edits of the movie parts (one undo step each in the window, see gui_movie.MovieEditor) and the undo history.
Parts are always found by their id, never by their position in the list."""
import copy

from . import cuts
from .common import UserError
from .parts import span_of
from .storyboard import build_plan, main_range, make_target, merge_settings, migrate_spec, new_id, target_items


def _index(spec, part_id):
    for i, p in enumerate(spec["shots"]):
        if p.get("id") == part_id:
            return i
    raise UserError("That part is no longer in the movie.")


# ---- locks (PLAN-3.7 Phase 6, R9) ----
# A locked part (part["lock"]) keeps its own settings, its timing and length, and its arrows and text (arrows shown only
# in some parts, one of them locked). A locked item: an arrow, text box or shape (a["lock"]) or a label on the picture
# (spec["overlays"][name]["lock"]). Movie-wide settings (structures, the look, the order) still apply to locked parts.
# part["locked"] stays "the view is locked"; a locked part has its view locked too (view_locked).
LABEL_NAMES = {"legend": "The legend", "slice_label": "The slice number", "scale_bar": "The scale bar", "title": "The title",
               "caption": "The caption", "axes": "The orientation marker",
               "colour_key": "The colour key"}


def view_locked(part):
    """The view of this part can't be changed: its view is locked, or the whole part is."""
    return bool(part and (part.get("locked") or part.get("lock")))


def part_locked(part):
    return bool(part and part.get("lock"))


def _parts_of(a):
    ps = (a.get("show") or {}).get("parts", "all")
    return ps if isinstance(ps, list) else []


def ann_locked(spec, a):
    """An arrow, text box or shape is locked itself, or belongs to a locked part (shown in some parts, one locked)."""
    if a.get("lock"):
        return True
    locked = {p.get("id") for p in spec.get("shots") or [] if part_locked(p)}
    return bool(locked) and any(pid in locked for pid in _parts_of(a))


def _labels(spec):
    from .overlays import overlay_settings
    return overlay_settings(spec)


def label_locked(spec, name):
    return bool(((spec.get("overlays") or {}).get(name) or {}).get("lock"))


def locked_things(spec):
    """{("part" | "ann" | "label", id): its settings} for everything locked in spec."""
    out = {}
    for p in spec.get("shots") or []:
        if part_locked(p):
            out[("part", p["id"])] = p
    for a in spec.get("annotations") or []:
        if ann_locked(spec, a):
            out[("ann", a["id"])] = a
    labels = _labels(spec)
    for n in LABEL_NAMES:
        if label_locked(spec, n):
            out[("label", n)] = labels[n]
    return out


def locked_changes(old, new):
    """The things locked both before and after an edit whose settings differ, or that are gone, in the order found:
    [("part" | "ann" | "label", id)]. Locking or unlocking something is not a change of a locked thing."""
    before, after = locked_things(old), locked_things(new)
    ids_new = {("part", p["id"]) for p in new.get("shots") or []} | {("ann", a["id"]) for a in new.get("annotations") or []}
    out = []
    both = {f"model:{m['id']}#1" for m in old.get("models") or [] if isinstance(m, dict)} & \
        {f"model:{m['id']}#1" for m in new.get("models") or [] if isinstance(m, dict)}

    def plain(k, v):  # (2026-12-16: a new model is hidden in every part, locked ones too; a removed one leaves them)
        if k[0] != "part":
            return v
        for name in ("each", "chains_hidden", "chains_go", "assemble", "chain_look"):
            if isinstance(v.get(name), dict):
                d = {key: x for key, x in v[name].items() if not str(key).startswith("model:") or key in both}
                v = {**v, name: d} if d else {a: b for a, b in v.items() if a != name}
        return v
    for k, v in before.items():
        if k in after:
            if plain(k, after[k]) != plain(k, v):
                out.append(k)
        elif k[0] != "label" and k not in ids_new:  # deleted (still locked when it went)
            out.append(k)
    return out


def put_back(old, new, changes):
    """Undo the changes to locked things in new (in place: the window's widgets keep pointing at the same dicts)."""
    for kind, ident in changes:
        if kind == "label":
            from .overlays import ensure
            from .overlays import STYLE_SHOW
            was = _labels(old)[ident]; labels = ensure(new); labels[ident].clear(); labels[ident].update(copy.deepcopy(was))
            if ident in STYLE_SHOW:  # (the legend and slice number are switched on and off in the style)
                new.setdefault("style", {})[STYLE_SHOW[ident]] = bool(was.get("show"))
            continue
        key = "shots" if kind == "part" else "annotations"
        src = [x for x in old.get(key) or [] if x["id"] == ident][0]; dst = new.setdefault(key, [])
        cur = next((x for x in dst if x["id"] == ident), None)
        if cur is not None:
            cur.clear(); cur.update(copy.deepcopy(src))
        else:  # deleted: back where it was (after the thing that was before it)
            ids = [x["id"] for x in old[key]]; i = ids.index(ident)
            before = [x for x in ids[:i] if x in {y["id"] for y in dst}]
            at = [y["id"] for y in dst].index(before[-1]) + 1 if before else 0
            dst.insert(at, copy.deepcopy(src))
    return new


def keep_locked(current, snap):
    """Undo / redo: snap with every thing locked both now and in snap keeping its current settings (an older edit can't
    be taken back from something still locked). The lock itself always comes from snap."""
    now = locked_things(current); then = locked_things(snap)
    for k in now:
        if k in then and now[k] != then[k]:
            put_back(current, snap, [k])
    return snap


def what_is(spec, kind, ident):
    if kind == "part":
        ids = [p["id"] for p in spec.get("shots") or []]
        return f"Part {ids.index(ident) + 1}" if ident in ids else "That part"
    if kind == "label":
        return LABEL_NAMES.get(ident, "That label")
    a = next((x for x in spec.get("annotations") or [] if x["id"] == ident), None)
    if a is not None and not a.get("lock"):  # locked through its part
        pid = next((q for q in _parts_of(a) if part_locked(next((p for p in spec["shots"] if p["id"] == q), None))), None)
        if pid is not None:
            return what_is(spec, "part", pid)
    return {"arrow": "This arrow", "text": "This text box"}.get((a or {}).get("kind"), "This shape")


def locked_message(spec, kind, ident):
    who = what_is(spec, kind, ident)
    if who.startswith("Part") or who == "That part":
        return f"{who} is locked. Click its padlock to change it."
    return f"{who} is locked. Right-click it and choose Unlock to change it."


def ensure_editable(spec, part_id=None, item_id=None):
    """Raise UserError when that part (or arrow / text / shape, or label name) is locked."""
    if part_id is not None:
        p = next((q for q in spec.get("shots") or [] if q.get("id") == part_id), None)
        if part_locked(p):
            raise UserError(locked_message(spec, "part", part_id))
    if item_id is not None:
        if item_id in LABEL_NAMES:
            if label_locked(spec, item_id):
                raise UserError(locked_message(spec, "label", item_id))
            return
        a = next((x for x in spec.get("annotations") or [] if x.get("id") == item_id), None)
        if a is not None and ann_locked(spec, a):
            raise UserError(locked_message(spec, "ann", item_id))


def set_lock(spec, part_id=None, item_id=None, on=True):
    """Lock or unlock a part, an arrow / text / shape, or a label (by name)."""
    if part_id is not None:
        p = spec["shots"][_index(spec, part_id)]
        if on:
            p["lock"] = True
        else:
            p.pop("lock", None)
    elif item_id in LABEL_NAMES:
        from .overlays import ensure
        it = ensure(spec)[item_id]
        if on:
            it["lock"] = True
        else:
            it.pop("lock", None)
    else:
        a = next(x for x in spec.get("annotations") or [] if x["id"] == item_id)
        if on:
            a["lock"] = True
        else:
            a.pop("lock", None)
    return spec


def insert_part(spec, part, after=None):
    """Insert after the part with id `after`; at the end when after is None; at the start when after == "start"."""
    migrate_spec(spec)
    if after is None:
        spec["shots"].append(part)
    elif after == "start":
        spec["shots"].insert(0, part)
    else:
        spec["shots"].insert(_index(spec, after) + 1, part)
    return spec


def remove_part(spec, part_id):
    ensure_editable(spec, part_id)
    del spec["shots"][_index(spec, part_id)]
    return spec


def duplicate_part(spec, part_id):
    """A copy of a part right after it, with the cuts, arrows and text made for it (2026-12-24: they stayed behind)."""
    i = _index(spec, part_id)
    p = copy.deepcopy(spec["shots"][i]); p["id"] = new_id(); p.pop("lock", None); p.pop("split_from", None)  # the copy can be changed
    section_was = (p.get("section") or {}).get("cut") if isinstance(p.get("section"), dict) else None
    own = _own_section_cut(spec, p)
    same_things(spec, part_id, p["id"])
    if own is not None:  # (only its own copy of the cross-section's cut is on in it)
        was = cuts.find(spec, section_was); was["only_in"] = [x for x in cuts.parts_of(was) or [part_id] if x != p["id"]]; spec["cuts"].append(own)
    spec["shots"].insert(i + 1, p)
    return spec


def same_things(spec, pid, new):
    """Part `new`, made from part `pid`, has the cuts, arrows and text made for that one."""
    cuts.also_in(spec, pid, new); _duplicate_annotations(spec, pid, new)


def _own_section_cut(spec, p):
    """The cut of a copied cross-section p, copied for it alone (its depth and place change without the original's), or None."""
    from .section import section_of
    s = section_of(p); c = cuts.find(spec, s.get("cut")) if s else None
    if c is None:
        return None
    c = copy.deepcopy(c); was, c["id"], c["only_in"] = c["id"], new_id(), [p["id"]]; c.pop("lock", None)
    names = {x.get("name") for x in cuts.cuts_of(spec)}; n = len(cuts.cuts_of(spec)) + 1
    while f"Cut {n} (cross-section)" in names:
        n += 1
    c["name"] = f"Cut {n} (cross-section)"
    s["cut"] = c["id"]; mine = p.get("cuts")
    if isinstance(mine, dict):
        if isinstance(mine.get("on"), list):
            mine["on"] = [c["id"] if x == was else x for x in mine["on"]]
        if isinstance(mine.get("move"), dict):
            mine["move"] = {c["id"] if k == was else k: v for k, v in mine["move"].items()}
    return c


def _clock(part, was):
    """The function from a moment of a part's clock (pause, main, pause) when it was `was` seconds long to now."""
    pb, now = float(part.get("pause_before") or 0), float(part.get("seconds") or 0)

    def at(t):
        return t if t <= pb else pb + (t - pb) * now / was if t <= pb + was else t + now - was
    return at


def stretch_times(spec, was, only=None):
    """Arrows and text keep their moment of the motion when parts get another length. was: {part id: seconds before};
    only: these items (default: all). An item in several parts follows when they all changed alike; else it stays."""
    from . import annotations as an
    from .auto_labels import _digest, untouched
    parts = {p["id"]: p for p in spec.get("shots") or [] if isinstance(p, dict) and p.get("id")}
    share = {i: float(parts[i].get("seconds") or 0) / s for i, s in was.items() if i in parts and s > 0}
    for a in an.items(spec):
        sh = a.get("show") or {}
        if (only is not None and a["id"] not in only) or (sh.get("start") is None and sh.get("end") is None):
            continue
        every = sh.get("parts", "all") == "all"; ids = list(share) if every else [i for i in sh["parts"] if i in parts]
        if not ids or any(i not in share for i in ids) or max(share[i] for i in ids) > 1.02 * min(share[i] for i in ids) \
                or abs(share[ids[0]] - 1.0) < 1e-9:
            continue
        at = _clock(parts[ids[0]], was[ids[0]]); mine = untouched(a)
        for k in ("start", "end"):
            if sh.get(k) is not None:
                sh[k] = round(at(float(sh[k])), 3)
        if mine:
            a["auto"] = _digest(a)


def follow_lengths(old, spec):
    """After a change of the settings (old: those before): the automatic labels nobody has touched follow a part that was
    made longer or shorter. Those whose times were changed with it (Movie length, Split) are left."""
    from .auto_labels import untouched
    def parts(s):
        return {p.get("id"): p for p in s.get("shots") or [] if isinstance(p, dict)}
    a, b = parts(old), parts(spec)
    if list(a) != list(b):
        return
    was = {i: float(a[i].get("seconds") or 0) for i in b if a[i].get("span") == b[i].get("span")
           and float(a[i].get("seconds") or 0) != float(b[i].get("seconds") or 0)}
    if was:
        before = {x.get("id"): x.get("show") for x in old.get("annotations") or [] if isinstance(x, dict)}
        stretch_times(spec, was, {x["id"] for x in spec.get("annotations") or [] if untouched(x) and before.get(x["id"]) == x.get("show")})


def _duplicate_annotations(spec, pid, new):
    """The arrows and text of a duplicated part: those shown only in it are copied for its copy; those shown in several parts
    show in the copy too (locked ones are left as they are: the copy gets one of its own)."""
    from .auto_labels import renew, was_untouched
    out = []
    for a in spec.get("annotations") or []:
        out.append(a); parts = _parts_of(a) if isinstance(a, dict) else []
        if pid not in parts:
            continue
        if len(parts) > 1 and not ann_locked(spec, a):
            a["show"]["parts"] = parts[:parts.index(pid) + 1] + [new] + parts[parts.index(pid) + 1:]
            continue
        b = copy.deepcopy(a); b["id"] = new_id(); b.pop("lock", None); b["show"]["parts"] = [new]
        if was_untouched(a):  # (the copy is as automatic as the label: 25 Dec 2026)
            renew(b)
        out.append(b)
    if spec.get("annotations"):
        spec["annotations"] = out


def move_part(spec, part_id, new_index):
    ensure_editable(spec, part_id)
    i = _index(spec, part_id); p = spec["shots"].pop(i)
    before = [q["id"] for q in spec["shots"]]; before.insert(i, p["id"])
    spec["shots"].insert(int(min(len(spec["shots"]), max(0, new_index))), p)
    from .groups import moved
    moved(spec, part_id, before)
    return spec


def set_part(spec, part_id, **fields):
    ensure_editable(spec, part_id)
    spec["shots"][_index(spec, part_id)].update(fields)
    return spec


TOO_CLOSE = "Too close to the end of the part to split it there. Move the playhead a little further in."
SPLITTABLE = ("slide", "hold", "overview", "focus", "clip")


def piece_of(part):
    """The id of the original part a piece of a split part belongs to (its own id for the first piece), or None."""
    if not part or not (part.get("split_from") or isinstance(part.get("span"), dict)):
        return None
    return part.get("split_from") or part.get("id")


def about(part):
    """The structure keys a close-up is about: its target, and what a swap or a morph turns into."""
    if (part or {}).get("type") != "focus":
        return set()
    from .parts import target_items
    keys = {k for k, _c in target_items(part.get("target"))}
    for w in (part.get("swap"), part.get("morph")):
        if isinstance(w, dict):
            keys |= set(w.get("in") or []) if isinstance(w.get("in"), (list, tuple)) else set()
            keys |= {w[x] for x in ("from", "to") if isinstance(w.get(x), str)}
    return keys


def split_part(spec, ds, part_id, frame):
    """Split a part at a frame of its main phase into two pieces joined at that frame (PLAN-3.7 Phase 7,
    docs/dev/split.md). Slides, overviews and close-ups: each piece plays its stretch of the original's frames
    (part["span"]), so the two play exactly as the whole did; holds simply share the length. The second piece carries
    on (no flight or pause) and keeps the original's id in "split_from". Arrows and text go on in the second piece."""
    ensure_editable(spec, part_id)
    i = _index(spec, part_id); p = spec["shots"][i]
    if p.get("type") not in SPLITTABLE:
        raise UserError("This kind of part can't be split yet.")
    plan = build_plan(spec, ds); rng = main_range(plan, part_id)
    if rng is None or not (rng[0] < frame < rng[0] + rng[1]):
        raise UserError("Put the playhead inside the part (not at its very start or end) to split it.")
    start, count = rng; secs = float(p.get("seconds", 5))
    sg = next(sg for sg in plan.segments if sg["part"] == part_id and sg["phase"] == "main")
    m = max(1, round(plan.fps * max(0.1, secs)))  # its own frames: transitions may overlap its start (skip) or end
    j = frame - start + sg.get("skip", 0)
    from .groups import replaced, speed_of
    speed = speed_of(spec, part_id)
    if abs(speed - 1.0) > 1e-9:  # 2026-12-23: in a faster or slower group the plan's frames are not the part's own
        if m < 2:
            raise UserError("This part is too short to split.")
        j = min(m - 1, max(1, int(round(j * m / max(1, round(plan.fps * max(0.1, secs / speed)))))))
    if p["type"] == "clip":  # PLAN-3.7 15: two clips of the same file, each with its own from and length
        from .clips import split_at
        first, second = split_at(p, j / plan.fps)
        second["id"] = new_id(); second["split_from"] = p.get("split_from") or p["id"]
        replaced(spec, part_id, [part_id, second["id"]])
        spec["shots"][i:i + 1] = [first, second]; cuts.also_in(spec, part_id, second["id"])
        _split_annotations(spec, part_id, second["id"], plan.frames[frame].get("tp"))
        return spec
    least = max(1, round(plan.fps * 0.1))
    first, second = copy.deepcopy(p), copy.deepcopy(p)
    second["id"] = new_id(); second["split_from"] = p.get("split_from") or p["id"]
    first["pause_after"] = 0.0; second["pause_before"] = 0.0; second["transition"] = 0
    if p["type"] == "hold":  # the camera holds still: the length is shared; the span is kept for what moves in it (objects
        # turning, structures peeling: review 2026-12-09), the plan's camera ignores it
        if j < least or m - j < least:  # (a shorter piece is stretched to 0.1 s: the movie would grow)
            raise UserError(TOO_CLOSE)
        f = j / m; first["seconds"] = secs * f; second["seconds"] = secs * (1 - f)
        of, i0, i1 = span_of(p, m)
        cut = min(i1, max(i0 + 1, int(round(i0 + j * (i1 - i0) / max(1, m - 1)))))
        first["span"] = dict(of=of, **{"from": i0, "to": cut - 1}); second["span"] = dict(of=of, **{"from": cut, "to": i1})
    else:
        of, i0, i1 = span_of(p, m)
        cut = int(round(i0 + j * (i1 - i0) / max(1, m - 1)))  # the original's frame the second piece starts on
        cut = min(i1, max(i0 + 1, cut))
        first["span"] = dict(of=of, **{"from": i0, "to": cut - 1}); second["span"] = dict(of=of, **{"from": cut, "to": i1})
        whole = i1 - i0 + 1
        # whole frames that add up to the part's own (review 2026-12-09: lengths in seconds could round one frame off,
        # and a piece under 0.1 s was stretched to 3 frames)
        n1 = int(round(m * (cut - i0) / whole)); n2 = m - n1
        if n1 < least or n2 < least:
            raise UserError(TOO_CLOSE)
        first["seconds"] = n1 / plan.fps; second["seconds"] = n2 / plan.fps
    replaced(spec, part_id, [part_id, second["id"]])
    spec["shots"][i:i + 1] = [first, second]; cuts.also_in(spec, part_id, second["id"])
    _split_annotations(spec, part_id, second["id"], plan.frames[frame].get("tp"))
    return spec


def can_join(spec, part_id):
    """The part after this one is its next piece (same original, the stretch right after), with nothing between."""
    ids = [q.get("id") for q in spec.get("shots") or []]
    if part_id not in ids or ids.index(part_id) + 1 >= len(ids):
        return False
    p, q = spec["shots"][ids.index(part_id)], spec["shots"][ids.index(part_id) + 1]
    if q.get("split_from") is None or q.get("split_from") != (p.get("split_from") or p.get("id")) or p.get("type") != q.get("type"):
        return False
    if p.get("type") == "hold":
        return True
    if p.get("type") == "clip":  # the second plays on where the first stops, in the same file
        return p.get("path") == q.get("path") and abs(float(p.get("from") or 0) + float(p.get("seconds") or 0) - float(q.get("from") or 0)) < 0.01
    a, b = p.get("span"), q.get("span")
    return isinstance(a, dict) and isinstance(b, dict) and a.get("of") == b.get("of") and int(a["to"]) + 1 == int(b["from"])


def join_parts(spec, part_id):
    """Join a piece with the next piece of the same split part (one part again; arrows and text merged back)."""
    if not can_join(spec, part_id):
        raise UserError("Only two pieces of the same split part that follow each other can be joined.")
    i = _index(spec, part_id); p, q = spec["shots"][i], spec["shots"][i + 1]
    ensure_editable(spec, part_id); ensure_editable(spec, q["id"])
    T = float(p.get("pause_before") or 0) + float(p.get("seconds", 5))  # q's clock starts this late in p's
    p["seconds"] = float(p.get("seconds", 5)) + float(q.get("seconds", 5)); p["pause_after"] = q.get("pause_after", 0.0)
    if p.get("type") == "clip":
        p["transition_to_next"] = q.get("transition_to_next", "cut"); p["fade_out"] = q.get("fade_out", 0.0)
    elif isinstance(p.get("span"), dict) and isinstance(q.get("span"), dict):  # (holds split before 3.14 have none)
        p["span"] = dict(p["span"], to=q["span"]["to"])
        if int(p["span"]["from"]) == 0 and int(p["span"]["to"]) == int(p["span"]["of"]) - 1:
            p.pop("span")  # the whole part again
    if not p.get("span") and not any(x.get("split_from") == (p.get("split_from") or p["id"]) for x in spec["shots"] if x is not q):
        p.pop("split_from", None)
    del spec["shots"][i + 1]; cuts.not_in(spec, q["id"])
    _join_annotations(spec, p["id"], q["id"], T)
    return spec


def _join_annotations(spec, pid, qid, T):
    """The arrows and text of the second piece go back into the first, their times later by T; a copy made by the split
    (the same item in both) is dropped."""
    from .auto_labels import renew, was_untouched
    out = []
    for a in spec.get("annotations") or []:
        sh = a.get("show") or {}; parts = sh.get("parts", "all")
        if isinstance(parts, list) and qid in parts:
            parts = [x for x in parts if x != qid]
            if not parts:  # only in the second piece: into the first, on its clock
                b = copy.deepcopy(a); b["show"]["parts"] = [pid]
                for key in ("start", "end"):
                    if b["show"].get(key) is not None:
                        b["show"][key] = round(float(b["show"][key]) + T, 4)
                if was_untouched(a):
                    renew(b)
                twin = [x for x in out if pid in ((x.get("show") or {}).get("parts") or []) and _same_but_show(x, b)]
                if twin:  # the copy of an item that went on across the join
                    for t in twin:
                        if t["show"].get("end") is not None and b["show"].get("end") is None:
                            auto = was_untouched(t); t["show"]["end"] = None
                            if auto:
                                renew(t)
                    continue
                out.append(b); continue
            a = copy.deepcopy(a); a["show"]["parts"] = parts
        out.append(a)
    spec["annotations"] = out


def _same_but_show(a, b):
    strip = lambda x: {k: v for k, v in x.items() if k not in ("id", "show", "auto")}
    return strip(a) == strip(b)


def split_annotation(spec, aid, T):
    """Cut an arrow or text bar at T seconds of its part's clock: it ends there and a copy starts there."""
    ensure_editable(spec, item_id=aid)
    from . import annotations as an
    a = next(x for x in spec.get("annotations") or [] if x["id"] == aid)
    s0, s1 = an.show_times(a)
    if not (s0 < T and (s1 is None or T < s1)):
        raise UserError("Put the playhead inside the bar to split it there.")
    b = copy.deepcopy(a); b["id"] = new_id(); b.pop("lock", None)
    a.setdefault("show", {})["end"] = round(T, 4); b["show"]["start"] = round(T, 4)
    i = spec["annotations"].index(a); spec["annotations"].insert(i + 1, b)
    return b["id"]


def _split_annotations(spec, pid, new, T):
    """The arrows and text of a part split at T seconds into it (its clock "tp"): what shows in the second half gets a
    copy there (it is moved, if it shows nowhere else), its times earlier by T. A start before the join becomes negative,
    so that a fade or growth simply goes on. Items in all parts keep "all" when they have no times; with times, their
    list of parts is written out (the times now belong to these parts)."""
    from . import annotations as an
    from .auto_labels import renew, was_untouched
    if T is None:
        return
    ids = [p.get("id") for p in spec["shots"] if p.get("id") != new]
    its = {id(a) for a in an.items(spec)}; out = []
    for a in spec.get("annotations") or []:
        out.append(a)
        if id(a) not in its or not an.shown_in(a, pid):
            continue
        auto = was_untouched(a); sh = a.setdefault("show", {}); s0, s1 = an.show_times(a)
        if sh.get("parts", "all") == "all":
            if sh.get("start") is None and sh.get("end") is None:
                continue
            sh["parts"] = list(ids)
        if s1 is not None and s1 < T:  # only in the first half
            continue
        b = copy.deepcopy(a); b["id"] = new_id()
        b["show"].update(parts=[new], start=s0 - T, end=None if s1 is None else s1 - T)
        if auto:
            renew(b)
        if s0 >= T:  # only in the second half
            sh["parts"] = [q for q in sh["parts"] if q != pid]
            if not sh["parts"]:
                b["id"] = a["id"]; out[-1] = b; continue
        out.append(b)
    spec["annotations"] = out


def whole_structure(spec, key):
    """Close-ups of single objects of this structure show all of it (its object numbers are about to change). Returns how
    many there were."""
    n = 0
    for p in spec["shots"]:
        tgt = p.get("target") or {}
        if p["type"] == "focus" and tgt.get("class") == key and tgt.get("component") is not None:
            p["target"] = {"class": key}; n += 1
        elif p["type"] == "focus" and "items" in tgt:
            items = target_items(tgt)
            if any(k == key and c is not None for k, c in items):
                p["target"] = make_target(list(dict.fromkeys((k, None if k == key else c) for k, c in items))); n += 1
    return n


def put_back_size(now, then, was):
    """The settings `now` with everything that did not change since `then` put back as it is in `was`: back at a size the
    volume was shown at before (Open smaller), `then` = the settings of that time moved along through every size since."""
    if now == then:
        return copy.deepcopy(was)
    if isinstance(now, dict) and isinstance(then, dict) and isinstance(was, dict):
        out = {k: put_back_size(v, then[k], was[k]) if k in then and k in was else v for k, v in now.items()
               if k not in then or k in was or v != then[k]}  # (what only the other size had, like "bin", goes)
        out.update({k: copy.deepcopy(v) for k, v in was.items() if k not in now and k not in then})
        return out
    if isinstance(now, list) and isinstance(then, list) and isinstance(was, list):
        if all(isinstance(v, dict) and v.get("id") for v in now + then + was):
            t, w = ({v["id"]: v for v in q} for q in (then, was))
            return [put_back_size(v, t[v["id"]], w[v["id"]]) if v["id"] in t and v["id"] in w else v for v in now]
        if len(now) == len(then) == len(was):
            return [put_back_size(*q) for q in zip(now, then, was)]
    return now


class History:
    """Undo and redo for the movie settings: deep copies of the whole spec, the last `limit` kept."""
    def __init__(self, limit=100):
        self.limit, self.states, self.pos = limit, [], -1

    def clear(self):
        self.states, self.pos = [], -1

    def push(self, spec):
        """Record the settings after a change (or the starting point)."""
        snap = copy.deepcopy(spec)
        if self.pos >= 0 and self.states[self.pos] == snap:
            return
        del self.states[self.pos + 1:]
        self.states.append(snap)
        if len(self.states) > self.limit:
            del self.states[0]
        self.pos = len(self.states) - 1

    def replace_current(self, spec):
        """The state shown now differs from the stored one (locked parts kept their settings over an undo): store that."""
        if self.pos >= 0:
            self.states[self.pos] = copy.deepcopy(spec)

    def called_off(self, spec):
        """The newest change was taken back because its job was cancelled or failed: spec is what holds now, and a step
        that then changes nothing goes."""
        self.replace_current(spec)
        if self.pos > 0 and self.states[self.pos - 1] == self.states[self.pos]:
            del self.states[self.pos]; self.pos -= 1

    @property
    def current(self):
        return self.states[self.pos] if self.pos >= 0 else None

    def merge(self, new):
        """What is loaded has changed (new: default_spec() of it): every stored state knows the structures that came, as
        the settings do, so each step can still be shown."""
        for s in self.states:
            merge_settings(s, copy.deepcopy(new))

    @property
    def can_undo(self):
        return self.pos > 0

    @property
    def can_redo(self):
        return 0 <= self.pos < len(self.states) - 1

    def undo(self):
        if not self.can_undo:
            return None
        self.pos -= 1
        return copy.deepcopy(self.states[self.pos])

    def redo(self):
        if not self.can_redo:
            return None
        self.pos += 1
        return copy.deepcopy(self.states[self.pos])
