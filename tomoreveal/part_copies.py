"""A part made from another part (fix set 5, S-3; no Qt): Split, Duplicate, Next step and one close-up per object all call
`came_from`, so the new part has the cuts, arrows and speed of the one it comes from.

- **Cuts** limited to some parts (`only_in`) take in the new part. The cut of a painted cross-section is shared by the two
  halves of a split only; every other new part gets a copy of its own (`own_cut`), or moving one would move both.
- **Arrows and texts** of the old part: a duplicate and the close-ups per object get copies of their own (a locked part
  keeps its arrow, which is locked too); those shown through several parts show in the new ones as well. Split shares out their times itself; a next step is a new view and takes none.
- **Groups**: a duplicate stays in the group of its original, also behind the group's last part."""
import copy
import re
import secrets

HOW = ("split", "duplicate", "each", "step")
PLACE = ("box", "plane", "width", "angle", "start")  # the keys of a cut that say where it is


def own_cut(spec, part, cid, on=True, at=None):
    """Give `part` a copy of cut `cid` of its own, on in that part only (on False: in none), and use its number
    everywhere the part names the cut: its cross-section, its list of cuts that are on, and its moves. at: a cut-like
    dict, where the copy stands (default: where the cut stands). Returns the copy, or None (no such cut)."""
    from . import cuts as cm
    cut = cm.find(spec, cid)
    if cut is None:
        return None
    new = copy.deepcopy(cut); new.pop("lock", None); new["id"] = secrets.token_hex(4); new["only_in"] = [part["id"]] if on else []
    new.update({k: copy.deepcopy(at[k]) for k in PLACE if at is not None and at.get(k) is not None})
    name = cut.get("name") or "Cut"; n = len(cm.cuts_of(spec)) + 1; names = {c.get("name") for c in cm.cuts_of(spec)}
    numbered = re.match(r"^Cut \d+\b", name)
    while numbered and re.sub(r"^Cut \d+\b", f"Cut {n}", name) in names:
        n += 1
    new["name"] = re.sub(r"^Cut \d+\b", f"Cut {n}", name) if numbered else f"{name} (copy)"
    own = part["cuts"] if isinstance(part.get("cuts"), dict) else {}
    if isinstance(cut.get("only_in"), list):
        cut["only_in"] = [i for i in cut["only_in"] if i != part["id"]]
        if isinstance(own.get("on"), list):
            own["on"] = [new["id"] if i == cid else i for i in own["on"]]
    else:  # (a cut of the whole movie: the part uses its copy instead)
        ids = own["on"] if isinstance(own.get("on"), list) else [c["id"] for c in cm.cuts_of(spec)]
        own["on"] = [i for i in ids if i != cid]; part["cuts"] = own
    if isinstance(own.get("move"), dict) and cid in own["move"]:
        own["move"] = {new["id"] if k == cid else k: v for k, v in own["move"].items()}
    if isinstance(part.get("section"), dict) and part["section"].get("cut") == cid:
        part["section"]["cut"] = new["id"]
    spec["cuts"].insert(next(i for i, c in enumerate(spec["cuts"]) if c is cut) + 1, new)
    return new


def came_from(spec, old, new, how, at=None):
    """The parts `new` (in order) were made from part `old` (both the parts themselves). how: "split" (new: the second
    half), "duplicate", "each" (one close-up per object: they replace old) or "step". at (a step): {cut id: the cut as it
    stands on the old part's last picture}."""
    from . import cuts as cm
    from .section import section_of
    ids = [p["id"] for p in new]; mine = (section_of(old) or {}).get("cut") if how != "split" else None
    on = cm.on_in(spec, old)
    for c in cm.cuts_of(spec):
        lst = c.get("only_in")
        if isinstance(lst, list) and old["id"] in lst:
            i = lst.index(old["id"])
            c["only_in"] = lst[:i] + ([] if how == "each" else [old["id"]]) + ([] if c["id"] == mine else ids) + lst[i + 1:]
    for p in new if mine else ():
        own_cut(spec, p, mine, on=mine in on, at=(at or {}).get(mine))
    if how in ("duplicate", "each"):
        _arrows(spec, old["id"], ids, gone=how == "each")
    if how != "step":
        from .groups import replaced
        replaced(spec, old["id"], ids if how == "each" else [old["id"], *ids])


def _arrows(spec, pid, new, gone):
    """Copies of the arrows and texts that name part pid, one for each new part; gone: pid is replaced, so its name goes
    (an arrow of that part only goes with it). A locked one stays as it is. A copy of an automatic label is one too."""
    from .auto_labels import renew, was_untouched
    from .edits import ann_locked
    from .parts import new_id
    out = []
    for a in spec.get("annotations") or []:
        parts = (a.get("show") or {}).get("parts") if isinstance(a, dict) else None
        if not isinstance(parts, list) or pid not in parts:
            out.append(a); continue
        auto = was_untouched(a)
        if len(parts) > 1 and not ann_locked(spec, a):  # (shown through several parts: it goes on through the new ones too)
            i = parts.index(pid); a["show"]["parts"] = parts[:i] + ([] if gone else [pid]) + list(new) + parts[i + 1:]; out.append(a)
            if auto:
                renew(a)
            continue
        copies = [copy.deepcopy(a) for _ in new]
        if gone and not ann_locked(spec, a):
            a["show"]["parts"] = [i for i in parts if i != pid]
        if a["show"]["parts"]:
            out.append(a)
        for q, b in zip(new, copies):
            b["id"] = new_id(); b["show"]["parts"] = [q]; b.pop("lock", None); out.append(b)
            if auto:
                renew(b)
    if out:
        spec["annotations"] = out
    else:
        spec.pop("annotations", None)


def joined(spec, pid, qid):
    """Part qid was joined into part pid: no cut names it any more."""
    from . import cuts as cm
    for c in cm.cuts_of(spec):
        if isinstance(c.get("only_in"), list) and qid in c["only_in"]:
            c["only_in"] = [i for i in c["only_in"] if i != qid]


def closeup_each(spec, pid, name):
    """The close-up pid replaced by one for each of its objects (name: structure key -> its name, for the captions).
    Returns the new parts' ids, or None when it has fewer than two objects."""
    from .parts import closeup_caption, make_target, new_id, target_items
    i = [p["id"] for p in spec["shots"]].index(pid); p = spec["shots"][i]; items = target_items(p.get("target"))
    if len(items) < 2:
        return None
    if p.get("split_from"):  # (E-30: a later piece of a split one carries on without a flight; these are parts of their
        first = next((q for q in spec["shots"] if q["id"] == p["split_from"]), {})  # own, flown into as the first piece is)
        p = {k: v for k, v in p.items() if k not in ("split_from", "span", "transition", "pause_before")}
        p.update({k: first[k] for k in ("transition", "pause_before") if k in first})
    new = []
    for key, comp in items:
        q = copy.deepcopy(p); q["id"] = new_id(); q["target"] = make_target([(key, comp)])
        q["caption"] = closeup_caption([(key, comp)], name); new.append(q)
    came_from(spec, p, new, "each"); spec["shots"][i:i + 1] = new
    return [q["id"] for q in new]
