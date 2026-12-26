"""Steps, stage 2 (2026-12-17, handoff/model-steps-plan.md): a model placed its own way in a part (no Qt).

`part["model_place"]` = {model key: place} (the same keys as a model's own place: centre in voxels as shown, rot
quaternion [w, x, y, z], scale). Parts without one show the model at the movie's own place; a Hold that goes on with
the part before keeps that part's place, and Next step copies it. At the start of a part the model moves, turns and
grows smoothly from where it was (over a step's Change takes, else about a second).

Frames get "mpl" = {model key: 4 x 4 matrix (nested lists) from the movie's place to this frame's}; only when some part
has a place of its own and the model is not at the movie's place. The renderer puts it on the model's actors."""
import copy
import math

import numpy as np

from . import models as M, orient

PLACE_KEY = "model_place"


def _vec(v, n):
    try:
        a = np.asarray(v, float)
    except (TypeError, ValueError):
        return None
    return a if a.shape == (n,) and np.all(np.isfinite(a)) else None


def place_ok(p):
    """A place with a usable centre (rot and scale checked too), else None."""
    if not isinstance(p, dict) or _vec(p.get("centre"), 3) is None:
        return None
    out = {"centre": [float(x) for x in p["centre"]]}
    q = _vec(p.get("rot"), 4)
    if q is not None and np.linalg.norm(q) > 1e-9:
        out["rot"] = [float(x) for x in q / np.linalg.norm(q)]
    if p.get("scale") is not None:
        out["scale"] = M.scale_of(p)
    return out


def places_of(part):
    """{model key: place} of a part, checked (bad entries are left out)."""
    got = (part or {}).get(PLACE_KEY) if isinstance(part, dict) else None
    out = {}
    for k, p in (got.items() if isinstance(got, dict) else ()):
        p = place_ok(p)
        if isinstance(k, str) and p is not None:
            out[k] = p
    return out


def _bare(place):
    """A place without what it was fitted to, stands on or lies along (true of the model placed so, not of a follower)."""
    return {k: copy.deepcopy(v) for k, v in place.items() if k not in ("fit", "on", "along")}


def where_in(spec, part):
    """{model key: place} of a part, as written, with the models that follow another where that one is: two parts with
    the same answer show their models in the same places."""
    d = dict(part.get(PLACE_KEY) or {}) if isinstance(part.get(PLACE_KEY), dict) else {}; mods = M.models_of(spec)
    for m in mods:
        lead = M.leader_of(mods, m)
        if lead is not None:
            d.pop(M.key_of(m), None); got = d.get(M.key_of(lead))
            if isinstance(got, dict):
                d[M.key_of(m)] = _bare(got)
    return d


def hand_over(spec, mid):
    """W-06: before model `mid` goes, every model that follows it gets its place, in the movie and in every step (locked
    ones too: nothing moves there, see edits.locked_changes); a place of its own from before it followed goes."""
    mods = M.models_of(spec); lead = M.find(spec, mid)
    for m in [m for m in mods if lead is not None and M.leader_of(mods, m) is lead]:
        key, own = M.key_of(m), [(p, where_in(spec, p)) for p in spec.get("shots") or [] if isinstance(p.get(PLACE_KEY), dict)]
        m.pop("follow")
        for name in ("place", "mirror"):
            m.pop(name, None)
        if lead.get("place"):
            m["place"] = _bare(lead["place"])
        elif lead.get("mirror"):
            m["mirror"] = copy.deepcopy(lead["mirror"])
        for p, at in own:
            d = {k: v for k, v in p[PLACE_KEY].items() if k != key}
            if key in at:
                d[key] = at[key]
            if d:
                p[PLACE_KEY] = d
            else:
                p.pop(PLACE_KEY)


def movie_place(spec, key, shape):
    """The movie's own place of model `key` (a follower: its leader's), as the Studio places it."""
    mid = key.split(":", 1)[1].split("#")[0] if isinstance(key, str) and key.startswith("model:") else None
    m = M.find(spec, mid) if mid else None
    if m is None:
        return None
    lead = M.leader_of(M.models_of(spec), m)
    p = (lead or m).get("place") or dict(centre=[(n - 1) / 2 for n in shape[::-1]], rot=[1.0, 0.0, 0.0, 0.0])
    return place_ok(p)


def transform(p0, p1):
    """4 x 4 matrix taking the model at place p0 to place p1 (grid voxels)."""
    k = M.scale_of(p1) / M.scale_of(p0); R = M.rot_of(p1) @ M.rot_of(p0).T
    T = np.eye(4); T[:3, :3] = k * R; T[:3, 3] = np.asarray(p1["centre"], float) - k * R @ np.asarray(p0["centre"], float)
    return T


def between(a, b, u):
    """A place u of the way from a to b: the centre straight, the turn the short way, the size evenly."""
    u = min(1.0, max(0.0, float(u)))
    qa, qb = a.get("rot") or [1.0, 0, 0, 0], b.get("rot") or [1.0, 0, 0, 0]
    sa, sb = M.scale_of(a), M.scale_of(b)
    return {"centre": [float((1 - u) * x + u * y) for x, y in zip(a["centre"], b["centre"])],
            "rot": [float(v) for v in orient.slerp(qa, qb, u)], "scale": float(math.exp((1 - u) * math.log(sa) + u * math.log(sb)))}


def same(a, b, tol=1e-4):
    return float(np.max(np.abs(transform(a, b) - np.eye(4)))) < tol


def model_frames(spec, frames, fps, shape):
    """Fill "mpl" in frames (see the module's text)."""
    from .chain_moves import change_share, part_runs
    from .parts import goes_on
    shots = [p for p in spec.get("shots", []) if p.get("on", True)]
    own = {p["id"]: places_of(p) for p in shots}
    if not any(own.values()):
        return
    prev = None
    for p in shots:  # a Hold that goes on with the part before keeps its places
        if prev is not None and goes_on(p):
            own[p["id"]] = {**own.get(prev["id"], {}), **own[p["id"]]}
        prev = p
    mods = M.models_of(spec)
    for m in mods:  # a model that follows another goes where that one goes (2026-12-23: it stayed behind)
        lead = M.leader_of(mods, m)
        if lead is not None:
            for d in own.values():
                d.pop(M.key_of(m), None)
                if M.key_of(lead) in d:
                    d[M.key_of(m)] = d[M.key_of(lead)]
    keys = sorted(set().union(*own.values()))
    movie = {k: movie_place(spec, k, shape) for k in keys}
    keys = [k for k in keys if movie[k] is not None]
    by_id = {p["id"]: p for p in shots}
    fps = float(fps) or 1.0
    runs = part_runs(shots, frames, lambda p, q: own[p["id"]] == own[q["id"]])
    shown = dict(movie); start = {}; cur_run = None; last = None
    for i, f in enumerate(frames):
        pid = f.get("part")
        if f.get("card") or pid not in runs:  # (runs has no cards and clips)
            if last:
                f["mpl"] = last
            continue
        if runs[pid][0] != cur_run:
            cur_run = runs[pid][0]; start = {k: dict(shown[k]) for k in keys}
        p = by_id[pid]; u = change_share(i, p, runs[pid], fps); out = {}
        for k in keys:
            goal = own.get(pid, {}).get(k) or movie[k]
            a = start[k]
            place = goal if u >= 1.0 or same(a, goal) else between(a, goal, u)
            shown[k] = place
            if not same(movie[k], place):
                out[k] = [[round(float(x), 6) for x in row] for row in transform(movie[k], place)]
        if out:
            f["mpl"] = out
        last = out or None


def mark_parts(spec, key, show):
    """The model `key` in the parts with ids in `show`, left out of the others (parts that are on). True: that
    changed something."""
    changed = False
    for p in spec.get("shots") or []:
        if not p.get("on", True):
            continue
        each = dict(p.get("each") or {}); hide = p["id"] not in show
        if hide == (each.get(key) == "hide"):
            continue
        changed = True
        if hide:
            each[key] = "hide"
        else:
            each.pop(key, None)
        if each:
            p["each"] = each
        else:
            p.pop("each", None)
    return changed


def models_in_new_part(spec, part, after=None, only=None):
    """Before a new part goes in (after the part with that id). 2026-12-16: a model left out of every part (a box marks it)
    stays out of a new one. only: a model that shows in the new part and leaves the others."""
    from .edits import about
    before = next((p for p in spec["shots"] if p["id"] == after), None)
    for m in M.models_of(spec):
        k = M.key_of(m)
        if k == only or k in about(part):
            continue  # (a close-up of the model itself: it was left out of it, and a grey wall was all there was)
        if before is not None and k in about(before) and part.get("type") == "hold" and not part.get("view") and (before.get("each") or {}).get(k) != "hide":
            continue  # (2026-12-24: a step after the zoom into a model: the model vanished from it)
        on = [p for p in spec["shots"] if p.get("on", True) and k not in about(p)]
        if on and all((p.get("each") or {}).get(k) == "hide" for p in on) and k not in (part.get("each") or {}):
            part["each"] = {**(part.get("each") or {}), k: "hide"}
    if only:
        mark_parts(spec, only, set())
