"""Groups of parts with one speed (2026-12-18, the user: "group parts together and then speed up and slow down the
whole thing"; no Qt).

`spec["part_groups"]` = [{id, name, first, last, speed}]: the parts from `first` to `last` (part ids, in the movie's
order) play at `speed` (1 = as set, 2 = twice as fast, 0.5 = half as fast). Each part keeps its own settings; the plan
is made from a copy in which every length inside a group is divided by its speed (`with_speeds`). Clips play at
their own speed (a video's frames are not stretched). A group whose first or last part is gone is left out."""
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


def _scaled(part, f):
    """A copy of part with every length multiplied by f (f = 1 / speed)."""
    p = copy.deepcopy(part)
    if p.get("type") == "clip":
        return p
    for k in ("seconds", "pause_before", "pause_after"):
        if isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool):
            p[k] = float(p[k]) * f
    if isinstance(p.get("transition"), (int, float)) and not isinstance(p.get("transition"), bool):
        p["transition"] = float(p["transition"]) * f
    t = p.get("transition_in")
    if isinstance(t, dict):
        for k in ("overlap_prev", "overlap_next"):
            if isinstance(t.get(k), (int, float)) and not isinstance(t.get(k), bool):
                t[k] = float(t[k]) * f
    if isinstance(p.get("step"), dict) and isinstance(p["step"].get("change"), (int, float)):
        p["step"]["change"] = float(p["step"]["change"]) * f
    for k in ("fade_in", "fade_out"):  # (cards)
        if isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool):
            p[k] = float(p[k]) * f
    if isinstance(p.get("assemble"), dict):
        for a in p["assemble"].values():
            if isinstance(a, dict):
                for k in ("gap", "each"):
                    if isinstance(a.get(k), (int, float)) and not isinstance(a.get(k), bool):
                        a[k] = float(a[k]) * f
    if isinstance(p.get("speed"), (int, float)) and not isinstance(p.get("speed"), bool) and p.get("type") == "path":
        p["speed"] = float(p["speed"]) / f
    if isinstance(p.get("span"), dict):  # (a piece of a split part: its frames)
        for k in ("of", "from", "to"):
            if isinstance(p["span"].get(k), (int, float)):
                p["span"][k] = int(round(float(p["span"][k]) * f))
    return p


def with_speeds(spec):
    """spec itself when no group changes a speed, else a copy whose grouped parts are scaled (see the module text)."""
    gs = [g for g in groups_of(spec) if abs(g["speed"] - 1.0) > 1e-9]
    if not gs:
        return spec
    f = {pid: 1.0 / g["speed"] for g in gs for pid in g["ids"]}
    out = dict(spec)
    out["shots"] = [_scaled(p, f[p.get("id")]) if p.get("id") in f else p for p in spec.get("shots") or []]
    return out
