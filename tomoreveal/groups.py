"""Groups of parts with one speed (2026-12-18, the user: "group parts together and then speed up and slow down the
whole thing"; no Qt).

`spec["part_groups"]` = [{id, name, first, last, speed}]: the parts from `first` to `last` (part ids, in the movie's
order) play at `speed` (1 = as set, 2 = twice as fast, 0.5 = half as fast). Each part keeps its own settings; the plan
is made from a copy in which every length inside a group is divided by its speed (`with_speeds`); the lengths the app
chooses itself, such as an automatic flight, are divided in `build_plan`. Clips play at their own speed (a video's
frames are not stretched). A group whose first or last part is gone is left out."""
import copy
import uuid

KEY = "part_groups"
SPEED_RANGE = (0.1, 10.0)
COLOURS = ("#3aa6a0", "#c27ad6", "#d6a13a", "#5b8fd6")  # (the timeline bars, one per group in turn)


def _speed(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 1.0
    return min(SPEED_RANGE[1], max(SPEED_RANGE[0], v)) if v == v else 1.0


def groups_of(spec):
    """[{id, name, first, last, speed, ids}] of the movie's groups (ids: the parts inside, in order), checked: bad
    entries, groups whose ends are gone and groups overlapping an earlier one are left out."""
    order = [p.get("id") for p in (spec or {}).get("shots") or []]
    out, taken = [], set()
    for i, g in enumerate((spec or {}).get(KEY) or []):
        if not isinstance(g, dict) or g.get("first") not in order or g.get("last") not in order:
            continue
        a, b = order.index(g["first"]), order.index(g["last"])
        a, b = min(a, b), max(a, b); ids = order[a:b + 1]
        if taken & set(ids):
            continue
        taken |= set(ids)
        out.append(dict(id=str(g.get("id") or i), name=str(g.get("name") or f"Group {len(out) + 1}"),
                        first=order[a], last=order[b], speed=_speed(g.get("speed", 1.0)), ids=ids))
    return out


def group_of(spec, pid):
    """The group part pid is in, or None."""
    return next((g for g in groups_of(spec) if pid in g["ids"]), None)


def speed_of(spec, pid):
    """The speed part pid plays at: its group's, or 1 (no group, or a clip: it plays at its own speed)."""
    p = next((q for q in (spec or {}).get("shots") or [] if q.get("id") == pid), None)
    g = group_of(spec, pid) if p is not None and p.get("type") != "clip" and (spec or {}).get(KEY) else None
    return g["speed"] if g else 1.0


def speeds_of(spec):
    """{part id: speed} of the parts that do not play at their own speed (clips left out)."""
    clips = {p.get("id") for p in (spec or {}).get("shots") or [] if p.get("type") == "clip"}
    return {pid: g["speed"] for g in groups_of(spec) if abs(g["speed"] - 1.0) > 1e-9 for pid in g["ids"] if pid not in clips}


def moved(spec, pid, before):
    """After part pid was moved (before: the part ids in their old order): the group it was in keeps the other parts
    it had; pid stays in it only when it still lies among them or right beside them. (2026-12-23: a group ran from its
    first part to its last wherever they went, and took in every part between.)"""
    order = [p.get("id") for p in spec.get("shots") or []]
    for g in spec.get(KEY) or []:
        ids = _ids_of(before, g) if isinstance(g, dict) else []
        rest = [i for i in order if i in ids and i != pid]
        if pid not in ids or not rest:
            continue
        a, b, at = order.index(rest[0]), order.index(rest[-1]), order.index(pid)
        if a - 1 <= at <= b + 1:
            a, b = min(a, at), max(b, at)
        g["first"], g["last"] = order[a], order[b]


def replaced(spec, pid, new):
    """Part pid is replaced by the parts new (ids, in order): a group that starts or ends with it goes on with them."""
    for g in spec.get(KEY) or []:
        if isinstance(g, dict):
            order = [p.get("id") for p in spec.get("shots") or []]
            back = g.get("first") in order and g.get("last") in order and order.index(g["first"]) > order.index(g["last"])
            first, last = (new[-1], new[0]) if back else (new[0], new[-1])
            g["first"] = first if g.get("first") == pid else g.get("first")
            g["last"] = last if g.get("last") == pid else g.get("last")


def new_group(spec, first, last, speed=1.0, name=None):
    """A group from part first to part last (added to the spec; parts already grouped leave their old group)."""
    order = [p.get("id") for p in spec.get("shots") or []]
    a, b = sorted((order.index(first), order.index(last)))
    ids = set(order[a:b + 1])
    keep = [g for g in spec.get(KEY) or [] if isinstance(g, dict) and not (ids & set(_ids_of(order, g)))]
    n = len(keep) + 1
    g = dict(id=uuid.uuid4().hex[:8], name=name or f"Group {n}", first=order[a], last=order[b], speed=_speed(speed))
    spec[KEY] = keep + [g]
    return g


def _ids_of(order, g):
    if g.get("first") not in order or g.get("last") not in order:
        return []
    a, b = sorted((order.index(g["first"]), order.index(g["last"])))
    return order[a:b + 1]


def remove_group(spec, gid):
    spec[KEY] = [g for g in spec.get(KEY) or [] if str(g.get("id")) != str(gid)]
    if not spec[KEY]:
        spec.pop(KEY, None)


def set_speed(spec, gid, speed):
    for g in spec.get(KEY) or []:
        if str(g.get("id")) == str(gid):
            g["speed"] = round(_speed(speed), 4)


def tidy(spec, before):
    """After parts were deleted or moved (before: the spec as it was): a group whose first or last part is gone takes
    the nearest part still in it; a group left with no part is removed. Returns True when something changed."""
    if not spec.get(KEY):
        return False
    order = [p.get("id") for p in spec.get("shots") or []]
    old_order = [p.get("id") for p in (before or {}).get("shots") or []]
    changed = False
    for g in list(spec[KEY]):
        if g.get("first") in order and g.get("last") in order:
            continue
        left = [i for i in _ids_of(old_order, g) if i in order]
        if not left:
            spec[KEY].remove(g)
        else:
            g["first"], g["last"] = left[0], left[-1]
        changed = True
    if not spec[KEY]:
        spec.pop(KEY)
    return changed


def put_back(old, new, pid):
    """W-13: the groups of old in new (in place), and when part pid still plays at another speed, also the parts' order."""
    spec_groups = copy.deepcopy(old.get(KEY))
    new.pop(KEY, None)
    if spec_groups:
        new[KEY] = spec_groups; tidy(new, old)
    if speeds_of(new).get(pid, 1.0) != speeds_of(old).get(pid, 1.0):
        at = {p.get("id"): i for i, p in enumerate(old.get("shots") or [])}; place = -1; keys = {}
        for p in new.get("shots") or []:  # (a part that is new stays behind the one before it)
            place = at.get(p.get("id"), place); keys[p.get("id")] = (place, p.get("id") not in at)
        new["shots"].sort(key=lambda p: keys[p.get("id")])


def _scaled(part, f, fps=30):
    """A copy of part with every length multiplied by f (f = 1 / speed)."""
    p = copy.deepcopy(part)
    if p.get("type") == "clip":
        return p
    for k in ("seconds", "pause_before", "pause_after"):
        if isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool):
            p[k] = float(p[k]) * f
    if isinstance(p.get("transition"), (int, float)) and not isinstance(p.get("transition"), bool):
        p["transition"] = float(p["transition"]) * f
    from .parts import shot_tomogram, step_of
    tomo = shot_tomogram(p); p["tomogram"] = dict(tomo, fade=float(tomo["fade"]) * f)  # (E-11: with the usual 0.5 s too)
    t = p.get("transition_in")
    if isinstance(t, dict):
        for k in ("overlap_prev", "overlap_next"):
            if isinstance(t.get(k), (int, float)) and not isinstance(t.get(k), bool):
                t[k] = float(t[k]) * f
    if step_of(p) is not None:
        p["step"]["change"] = step_of(p)["change"] * f
    for k in ("fade_in", "fade_out"):  # (cards)
        if isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool):
            p[k] = float(p[k]) * f
    if isinstance(p.get("assemble"), dict):
        for a in p["assemble"].values():
            if isinstance(a, dict):
                for k in ("gap", "each"):
                    if isinstance(a.get(k), (int, float)) and not isinstance(a.get(k), bool):
                        a[k] = float(a[k]) * f
    for d, keys in [(w, ("pause", "seconds")) for w in p.get("waypoints") or []] + [(p.get("effect"), ("seconds",))]:
        for k in keys if isinstance(d, dict) else ():  # (2026-12-24, E-11: stops at path points and the time set for a stretch, growing in)
            if isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool):
                d[k] = float(d[k]) * f
    if isinstance(p.get("speed"), (int, float)) and not isinstance(p.get("speed"), bool) and p.get("type") == "path":
        p["speed"] = float(p["speed"]) / f
    if isinstance(p.get("span"), dict):  # (a piece of a split part: its frames)
        sp = p["span"]
        if all(isinstance(sp.get(k), (int, float)) for k in ("of", "from", "to")):
            # its first frame and the one after its last, so that the next piece starts where this one stops
            a, b = int(round(float(sp["from"]) * f)), int(round((float(sp["to"]) + 1) * f))
            whole = abs(float(part.get("seconds", 5)) * fps - (float(sp["to"]) + 1 - float(sp["from"]))) < 1e-6
            sp.update({"of": max(1, int(round(float(sp["of"]) * f))), "from": a, "to": max(a, b - 1)})
            if whole:  # (as long as its stretch: exactly its frames, or the join has a frame twice or a gap)
                p["seconds"] = max(1, b - a) / fps
    return p


def with_speeds(spec):
    """spec itself when no group changes a speed, else a copy whose grouped parts are scaled (see the module text)."""
    gs = [g for g in groups_of(spec) if abs(g["speed"] - 1.0) > 1e-9]
    if not gs:
        return spec
    f = {pid: 1.0 / g["speed"] for g in gs for pid in g["ids"]}
    out = dict(spec); fps = int((spec.get("output") or {}).get("fps", 30))
    out["shots"] = [_scaled(p, f[p.get("id")], fps) if p.get("id") in f else p for p in spec.get("shots") or []]
    return out
