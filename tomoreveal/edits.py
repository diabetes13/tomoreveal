"""Edits of the movie parts (one undo step each in the window, see gui_movie.MovieEditor) and the undo history.
Parts are always found by their id, never by their position in the list."""
import copy

from .common import UserError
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
               "caption": "The caption", "axes": "The orientation marker"}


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
    for k, v in before.items():
        if k in after:
            if after[k] != v:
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
    i = _index(spec, part_id)
    p = copy.deepcopy(spec["shots"][i]); p["id"] = new_id(); p.pop("lock", None)  # the copy can be changed
    spec["shots"].insert(i + 1, p)
    return spec


def move_part(spec, part_id, new_index):
    ensure_editable(spec, part_id)
    i = _index(spec, part_id); p = spec["shots"].pop(i)
    spec["shots"].insert(int(min(len(spec["shots"]), max(0, new_index))), p)
    return spec


def set_part(spec, part_id, **fields):
    ensure_editable(spec, part_id)
    spec["shots"][_index(spec, part_id)].update(fields)
    return spec


def split_part(spec, ds, part_id, frame):
    """Split a slide or a hold at a frame of its main phase into two parts, joined at that frame. Its arrows and text
    go on in the second half (see _split_annotations)."""
    ensure_editable(spec, part_id)
    i = _index(spec, part_id); p = spec["shots"][i]
    if p.get("type") not in ("slide", "hold"):
        raise UserError("This kind of part cannot be split.")
    plan = build_plan(spec, ds); rng = main_range(plan, part_id)
    if rng is None or not (rng[0] < frame < rng[0] + rng[1]):
        raise UserError("Put the playhead inside the part (not at its very start or end) to split it.")
    start, count = rng; secs = float(p.get("seconds", 5))
    sg = next(sg for sg in plan.segments if sg["part"] == part_id and sg["phase"] == "main")
    n = max(1, round(plan.fps * max(0.1, secs)))  # all its frames: transitions may overlap its start (skip) or end
    f = (frame - start + sg.get("skip", 0)) / n
    first, second = copy.deepcopy(p), copy.deepcopy(p)
    second["id"] = new_id()
    first["seconds"] = secs * f; second["seconds"] = secs * (1 - f)
    first["pause_after"] = 0.0; second["pause_before"] = 0.0; second["transition"] = 0
    if "ease_end" in first:  # the first half carries on into the second without slowing down at the join
        first["ease_end"] = "sudden"
    if p["type"] == "slide":
        k = int(plan.frames[frame]["k"])
        first["to"] = k; second["from"] = "current"
        if second.get("structures") in ("none", "above", "all"):
            second["structures"] = "keep"
    spec["shots"][i:i + 1] = [first, second]
    _split_annotations(spec, part_id, second["id"], plan.frames[frame].get("tp"))
    return spec


def _split_annotations(spec, pid, new, T):
    """The arrows and text of a part split at T seconds into it (its clock "tp"): what shows in the second half gets a
    copy there (it is moved, if it shows nowhere else), its times earlier by T. A start before the join becomes negative,
    so that a fade or growth simply goes on. Items in all parts keep "all" when they have no times; with times, their
    list of parts is written out (the times now belong to these parts)."""
    from . import annotations as an
    if T is None:
        return
    ids = [p.get("id") for p in spec["shots"] if p.get("id") != new]
    its = {id(a) for a in an.items(spec)}; out = []
    for a in spec.get("annotations") or []:
        out.append(a)
        if id(a) not in its or not an.shown_in(a, pid):
            continue
        sh = a.setdefault("show", {}); s0, s1 = an.show_times(a)
        if sh.get("parts", "all") == "all":
            if sh.get("start") is None and sh.get("end") is None:
                continue
            sh["parts"] = list(ids)
        if s1 is not None and s1 < T:  # only in the first half
            continue
        b = copy.deepcopy(a); b["id"] = new_id()
        b["show"].update(parts=[new], start=s0 - T, end=None if s1 is None else s1 - T)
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
