"""Labels that place themselves (25 Dec 2026, no Qt): an arrow with its name to every structure a part shows, as someone
would add them by hand: the tip in the middle of where the structure is seen, the words where the picture is empty.

`label_part` draws one frame (two or more for a part that turns or moves far: the labels change on the way, so none
points at a side that has turned away), finds out which structure is seen at each pixel (the renderer's flat-colour id
pass and its depth), and returns ordinary arrows (annotations.new_arrow), each with "auto" = what it looked like when it
was made. A label changed by hand no longer matches that and is never replaced or removed (`untouched`)."""
import hashlib
import json
import math

import numpy as np

from . import annotations as an
from . import parts as P

MOST = 8             # structures named at once in a part that shows the whole (5 left some bare with room to spare: 25 Dec 2026)
MOST_CLOSEUP = 8     # ... in a close-up, or the proteins of a model
SIZE = 1.2           # of the words
WIDE = 960           # pixels: the width of the picture the places are looked for in
STILL = 40.0         # degrees: a part that turns less than this to either side keeps one set of labels
TURN = 70.0          # ... one that turns further gets a new set about every so many degrees
LEAST = 1.8          # seconds a set stays at least
FEWER = 3            # structures named at once while the view turns
MOVED = 0.6          # a camera that moves this share of its distance counts as one that turns
MARGIN = (0.012, 0.03, 0.988, 0.965)  # the words stay inside this part of the picture
LENGTHS = (0.13, 0.20, 0.29)  # of the lines (shares of the picture's height)
SEEN = 40            # pixels of a structure that must be seen (of 960 x 540) for a label


# ---- which labels are whose
def _digest(a):
    """What a label looks like, without where its tip is pinned: flipping the volume or opening it smaller moves that (a
    tip moved by hand takes "auto" away: gui_annotations.repin)."""
    b = {k: v for k, v in a.items() if k not in ("auto", "id", "anchor")}
    return hashlib.sha256(json.dumps(b, sort_keys=True, default=str).encode()).hexdigest()[:16]


def untouched(a):
    """True for a label made here that nobody has changed since."""
    return isinstance(a, dict) and isinstance(a.get("auto"), str) and a["auto"] == _digest(a) and not a.get("lock")


def was_untouched(a):
    """Whether a is untouched but for a lock: asked before the program itself changes it (split, copied, renamed)."""
    return isinstance(a, dict) and untouched({k: v for k, v in a.items() if k != "lock"})


def renew(a):
    """The program changed an untouched label: it still counts as one nobody has changed."""
    a["auto"] = _digest(a)


def follow(old, spec):
    """After an edit: untouched labels take a structure's new name, and those of parts that are gone go too. Labels in
    locked parts stay as they are."""
    from .edits import ann_locked
    was, now = old.get("classes") or {}, spec.get("classes") or {}
    new = {k: (str(was[k].get("name")), str(c["name"])) for k, c in now.items()
           if isinstance(c, dict) and isinstance(was.get(k), dict) and c.get("name") and was[k].get("name") and was[k]["name"] != c["name"]}
    here = {p.get("id") for p in spec.get("shots") or []}; before = {p.get("id") for p in old.get("shots") or []}
    if not new and not before - here:
        return
    out = []
    for a in spec.get("annotations") or []:
        if untouched(a) and not ann_locked(spec, a):
            parts = (a.get("show") or {}).get("parts")
            if isinstance(parts, list) and parts and not here & set(parts):
                continue
            names = new.get((a.get("anchor") or {}).get("structure"))
            if names and (a.get("label") or {}).get("text") == names[0]:
                a["label"]["text"] = names[1]; renew(a)
        out.append(a)
    if len(out) != len(spec.get("annotations") or []):
        spec["annotations"] = out


def of_part(spec, pid):
    """The untouched automatic labels of a part (None: of every part)."""
    return [a for a in an.items(spec) if untouched(a) and (pid is None or (a.get("show") or {}).get("parts") == [pid])]


def can_label(spec, ds, part):
    """Whether a part shows structures that can be named: no card, no clip, not the slices alone."""
    if not part.get("on", True) or part.get("type") in ("card", "clip"):
        return False
    if part.get("type") == "slide" and part.get("structures") == "none":
        return False
    return bool(names(spec, ds, part))


# ---- what is named
def names(spec, ds, part):
    """[(structure id, key, name)] a part is about: the structures of a close-up; else those shown, the largest first."""
    out = []; hidden = P.hidden_in(part) if part.get("type") != "focus" else {k for k, v in P.each_of(part).items() if v == "hide"}
    want = [k for k, _ in P.target_items(part.get("target"))] if part.get("type") == "focus" else None
    for k in P.structure_order(spec, ds):
        c = ds.classes[k]; s = P.class_spec(spec, ds, k); key = c["key"]
        if c.get("background") or not s.get("show", True) or key in hidden or ds.bbox.get(k) is None or (want is not None and key not in want):
            continue
        out.append((k, key, str(s.get("name") or c["name"])))
    return sorted(out, key=lambda t: (ds.classes[t[0]].get("kind") != "model", -float(ds.classes[t[0]].get("voxels") or 0)))


def _own_arrows(spec, pid):
    """Keys of the structures that already have an arrow with words in this part (made by hand, or changed; also one
    switched off: it was not wanted)."""
    return {(a.get("anchor") or {}).get("structure") for a in an.items(spec) if a["kind"] == "arrow"
            and an.shown_in(a, pid) and (a.get("label") or {}).get("text") and not untouched(a)}


# ---- what is seen where
class Seen:
    """What one drawn frame shows: the structure at each pixel, its point in the volume, and the boxes already taken."""

    def __init__(self, ren, spec, frame, size, only=None):
        f = dict(frame, blend=None, ann=None); self.size = W, H = size
        ren.draw(f, spec, size)
        self.taken = [tuple(v / s for v, s in zip(r["box"], (W, H, W, H))) for n, r in ren.last_rects.items()
                      if r.get("shown") and not n.startswith("ann") and n in ("legend", "slice_label", "scale_bar", "title", "caption", "axes", "colour_key")]
        scene = ren.scene_depth(); scene = None if scene is None else scene.copy()
        skip = () if only is None else [k for k in ren.actors if k not in only]
        img, z, ids = ren._id_pass(size, skip)
        a = np.asarray(img)[..., :3].astype(np.int32); q = a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2]; self.ids = np.full(q.shape, -1, int)
        for c, k in ids.items():
            self.ids[q == int(c[0]) * 65536 + int(c[1]) * 256 + int(c[2])] = k  # (drawn without smoothing: exact)
        self.z = np.asarray(z, float)
        self.busy = self.ids >= 0
        if only is None and scene is not None and scene.shape == self.z.shape:  # under the slice: not seen
            self.ids[(self.ids >= 0) & (scene < self.z - 1e-4)] = -1
        m = ren.pl.renderer.GetActiveCamera().GetCompositeProjectionTransformMatrix(W / H, 0, 1)
        self.back = np.linalg.inv(np.array([[m.GetElement(i, j) for j in range(4)] for i in range(4)]))

    def points(self, px, py):
        """The points of the surfaces at these pixels (n, 3)."""
        px, py = np.atleast_1d(px), np.atleast_1d(py); W, H = self.size
        q = np.stack([2 * (px + 0.5) / W - 1, 1 - 2 * (py + 0.5) / H, self.z[py, px], np.ones(len(px))]); v = self.back @ q
        return (v[:3] / v[3]).T

    def spot(self, mask, away=()):
        """(x, y) of the pixel to point at: well inside a wide stretch of the mask, towards the middle of the picture and
        away from the other tips; None when too little is seen."""
        from scipy import ndimage as nd
        W, H = self.size; m = mask.copy(); e = (int(0.05 * W), int(0.09 * H))
        m[:e[1]] = m[H - e[1]:] = False; m[:, :e[0]] = m[:, W - e[0]:] = False
        for x0, y0, x1, y1 in self.taken:  # (not under the legend)
            m[max(0, int(y0 * H)):int(y1 * H) + 1, max(0, int(x0 * W)):int(x1 * W) + 1] = False
        if m.sum() < SEEN * W * H / (960 * 540):
            return None
        s = np.minimum(nd.distance_transform_edt(m), 14.0) / 14.0; yy, xx = np.mgrid[:H, :W]
        s = s - 0.5 * np.hypot(xx / W - 0.5, (yy / H - 0.5) * H / W)
        for ax, ay in away:
            s = s - 1.2 * np.clip(0.22 - np.hypot(xx / W - ax, (yy / H - ay) * H / W), 0, None) / 0.22
        s[~m] = -9.0; y, x = np.unravel_index(int(np.argmax(s)), s.shape)
        return int(x), int(y)


# ---- where the words go
def _cross(p, q, r, s):
    d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])  # noqa: E731
    return d(p, q, r) * d(p, q, s) < 0 and d(r, s, p) * d(r, s, q) < 0


def _over(a, b):
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def words_size(text, H, size=SIZE):
    """(width, height) of a label in pixels of a picture H high."""
    from .render import get_font
    px = max(10, round(H * 0.024)); f = get_font(max(9, round(px * size))); l, t, r, b = f.getbbox(text)
    return r - l + 0.7 * px, max(b - t, 0.8 * px) + 0.7 * px


def place(tips, words, busy, taken, placed, size):
    """(angle, length) for a label whose tip stands at tips (fractions of the picture, at several moments; busy is the
    picture at the first): the words on empty picture, inside it, over no other words, their line across no other; None when there is no room. taken: boxes;
    placed: [(boxes, tips, tails)] of the labels before it, at the same moments."""
    W, H = size; best = None; tw, th = words[0] / W, words[1] / H
    for L in LENGTHS:
        for ang in range(0, 360, 15):
            c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang)); boxes, tails = [], []; bad = np.zeros(len(tips))
            for i, (x, y) in enumerate(tips):
                tx, ty = x + c * L * H / W, y - s * L; x0 = tx if c >= 0 else tx - tw; b = (x0, ty - th / 2, x0 + tw, ty + th / 2)
                boxes.append(b); tails.append((tx, ty))
                if b[0] < MARGIN[0] or b[1] < MARGIN[1] or b[2] > MARGIN[2] or b[3] > MARGIN[3]:
                    bad[i] += 3.0
                if any(_over(b, t) for t in taken):
                    bad[i] += 3.0
                if b[0] - 0.01 < x < b[2] + 0.01 and b[1] - 0.015 < y < b[3] + 0.015:
                    bad[i] += 3.0
            for bs, ts, ls in placed:
                for i in range(len(tips)):
                    bad[i] += 3.0 * _over(boxes[i], bs[i]) + 1.5 * _cross(tips[i], tails[i], ts[i], ls[i])
            b = boxes[0]
            if b[0] < 0 or b[1] < 0 or b[2] > 1 or b[3] > 1:
                continue
            under = busy[int(b[1] * H):int(b[3] * H) + 1, int(b[0] * W):int(b[2] * W) + 1]
            score = 0.7 * float(bad.max()) + 0.3 * float(bad.mean()) + (float(under.mean()) if under.size else 1.0) + 0.9 * (L - LENGTHS[0]) + 0.1 * (abs(c) < 0.2)
            if best is None or score < best[0]:
                best = (score, float(ang), L, boxes, tails, float(bad.min()))
    if best is None or best[5] >= 3.0:  # (over other words, or out of the picture, all the time)
        return None
    return best[1:5]


# ---- when
def moments(plan, pid):
    """The frames of a part's own time: [(frame, seconds on the part's clock)]."""
    return [(f, float(f["tp"])) for f in plan.frames if f.get("part") == pid and f.get("phase") == "main" and f.get("tp") is not None]


def windows(fr, frames, turning=TURN):
    """[(first, last index)] of a part's frames: one stretch for a view that (nearly) stands still, several for one that
    turns or travels, each short enough for its labels to stay on what they point at."""
    from .camera import pose_camera
    ix = np.unique(np.linspace(0, len(frames) - 1, min(len(frames), 73)).astype(int)); pos, foc = [], []
    for i in ix:
        p, c, *_ = pose_camera(fr, frames[i][0]["pose"]); pos.append(np.asarray(p, float)); foc.append(np.asarray(c, float))
    pos, foc = np.array(pos), np.array(foc); d = foc - pos; dist = np.linalg.norm(d, axis=1); d = d / np.maximum(dist, 1e-9)[:, None]
    ang = lambda a, b: np.degrees(np.arccos(np.clip((a * b).sum(-1), -1, 1)))  # noqa: E731
    mid = len(ix) // 2; far = np.linalg.norm(foc - foc[mid], axis=1) / max(1e-9, float(dist.mean()))
    if len(ix) < 3 or (ang(d, d[mid]).max() <= STILL and far.max() <= MOVED / 2):
        return [(0, len(frames) - 1)]
    step = ang(d[1:], d[:-1]) + turning * np.linalg.norm(np.diff(foc, axis=0), axis=1) / max(1e-9, float(dist.mean())) / MOVED
    way = np.concatenate([[0.0], np.cumsum(step)]); secs = frames[-1][1] - frames[0][1]
    n = int(max(1, min(round(way[-1] / turning), secs // LEAST)))
    cut = [0] + [int(ix[min(len(ix) - 1, int(np.searchsorted(way, way[-1] * j / n)))]) for j in range(1, n)] + [len(frames) - 1]
    return [(a, b) for a, b in zip(cut, cut[1:]) if b > a]


# ---- the objects and chains the tips are on
def _object_at(ds, k, xyz, cids, reach=3):
    """The object of structure k nearest to a point (of those in cids), or None."""
    lab, _, _ = ds.components(k); bb = ds.bbox[k]; c = [int(round(v)) for v in xyz[::-1]]
    sl = tuple(slice(max(0, c[i] - bb[i].start - reach), max(0, c[i] - bb[i].start + reach + 1)) for i in range(3))
    got = lab[sl]; got = got[np.isin(got, list(cids))]
    return int(np.bincount(got.ravel()).argmax()) if got.size else None


def _proteins(ren, spec, kk, seen, mask):
    """[(name, mask of its pixels)] of a model coloured by chain or polymer, one per row of the legend; [] otherwise."""
    from . import models as M
    info = (getattr(ren.ds, "model_info", None) or {}).get(kk); m = next((q for q in M.models_of(spec) if ren.ds.id_of(M.key_of(q)) == kk), None)
    if info is None or m is None or not mask.any():
        return []
    try:
        mf = M.read(m["path"])
    except (M.UserError, OSError):
        return []
    look = m.get("look") or {}; how = look.get("colour")
    if mf.kind != "atoms" or how not in ("chain", "polymer") or len(mf.chains) < 2:
        return []
    if how == "chain" and len(mf.chains) > MOST_CLOSEUP or how == "polymer" and len(set(mf.entity)) > MOST_CLOSEUP:
        return []
    yy, xx = np.nonzero(mask); X = seen.points(xx, yy); Mm = ren.model_matrix(kk)
    if Mm is not None:
        X = (np.c_[X, np.ones(len(X))] @ np.linalg.inv(np.asarray(Mm, float)).T)[:, :3]
    at = M.atom_of(mf, M.from_grid(X, mf, info[0].get("place") or {}, info[1])); chosen, _o = M.highlight_of(look, mf)
    chain = np.asarray(mf.chain)[at]; group = chain if how == "chain" else np.asarray(mf.entity, int)[chain]; given = M.chain_names(look, mf); out = []
    for g in np.unique(group):
        mine = [i for i in range(len(mf.chains)) if (i if how == "chain" else mf.entity[i]) == g and (chosen is None or i in chosen)]
        if not mine:  # (a chain drawn grey, or left out: it has no row in the legend either)
            continue
        name = next((given[mf.chains[i]] for i in mine if given.get(mf.chains[i])), None)
        if name is None:
            if how == "polymer" and len(mine) > 1:
                continue  # (nothing to call it: "chains A, B, C ..." is no name)
            name = f"chain {mf.chains[mine[0]]}"  # (as in the legend)
        q = np.zeros_like(mask); q[yy[group == g], xx[group == g]] = True; out.append((str(name), q))
    return out


def _at_rest(ds, frame, anchor, xyz):
    """The point to pin so that it stands at xyz in this frame, when its object is being moved; None when that is not known."""
    now = np.asarray(an._moved(ds, frame, anchor, [0.0, 0.0, 0.0]), float)
    R = np.array([np.asarray(an._moved(ds, frame, anchor, e), float) - now for e in np.eye(3).tolist()]).T
    try:
        p = np.linalg.solve(R, np.asarray(xyz, float) - now)
    except np.linalg.LinAlgError:
        return None
    return [float(v) for v in p]


# ---- one part
def label_part(ren, spec, plan, part, most=None):
    """(the new labels of a part, the names that found no room or are not seen). The labels are not yet in the spec."""
    ds = ren.ds; pid = part["id"]; fs = moments(plan, pid); w, h = (spec.get("output") or {}).get("size", (1920, 1080))
    size = (WIDE, int(round(WIDE * h / w / 2)) * 2) if w >= h else (int(round(WIDE * w / h / 2)) * 2, WIDE)
    own = _own_arrows(spec, pid); todo = [t for t in names(spec, ds, part) if t[1] not in own]
    if not fs or not todo:
        return [], []
    fr = ren._framer(spec, size); aspect = size[0] / size[1]; closeup = part.get("type") == "focus"; swap = _swap(part)
    slide = part.get("type") == "slide"; wins = windows(fr, fs) if not (slide or swap) else [(0, len(fs) - 1)]
    from .chain_moves import assembly_of
    if most is None:
        most = MOST_CLOSEUP if closeup else MOST
    if slide:                                 # (the structures are only all there at its end)
        wins = [(int(0.55 * (len(fs) - 1)), len(fs) - 1)]
    elif swap:                                # (a zoom into a model: the model, once it has come)
        a1 = float(swap["at"][1]); wins = [(int(min(0.85, a1) * (len(fs) - 1)), len(fs) - 1)]
        todo = [t for t in todo if t[1] in swap["in"]] or todo
    elif any(q["kind"] == "assemble" for q in assembly_of(part).values()):  # (a model put together: when it is whole)
        wins = [(int(0.8 * (len(fs) - 1)), len(fs) - 1)]; slide = True
    targets = {}
    for key, cid in P.target_items(part.get("target")) if closeup else ():
        targets.setdefault(key, []).append(cid)
    turning = len(wins) > 1; out, named = [], set(); models = [t for t in todo if ds.classes[t[0]].get("kind") == "model"]
    for n, (a, b) in enumerate(wins):
        look_at = b if slide or swap else (a + b) // 2
        if slide:
            look_at = int(a + 0.93 * (b - a))
        seen = Seen(ren, spec, fs[look_at][0], size, only={t[0] for t in todo} if closeup else None)
        times = [look_at] + sorted({a, a + (b - a) // 4, (a + b) // 2, b - (b - a) // 4, b} - {look_at}); placed, tips0 = [], []  # (the frame looked at first: `place`; a rock turns back at its quarters)
        cand = []
        for k, key, name in todo:
            mask = seen.ids == k; prot = _proteins(ren, spec, k, seen, mask) if ds.classes[k].get("kind") == "model" and not swap else []
            alone = len(models) == 1 and mask.sum() > 0.5 * max(1, (seen.ids >= 0).sum())
            cand += [(k, key, q, m) for q, m in prot] if len(prot) > 1 and alone else [(k, key, name, mask)]
        limit = max(most, MOST_CLOSEUP) if any(c[2] != t[2] for c in cand for t in todo if t[0] == c[0]) else FEWER if turning else most
        if turning and len(cand) > limit:  # each in its turn, the largest most often
            cand = [cand[0]] + [cand[1:][(n * (limit - 1) + j) % (len(cand) - 1)] for j in range(limit - 1)]
        t0, t1 = fs[a][1], fs[b][1]
        for k, key, name, mask in cand:
            if len(placed) >= limit:
                break
            cids = [c for c in targets.get(key, []) if c is not None]; m = mask.copy(); at = None
            for _ in range(40):
                at = seen.spot(m, tips0)
                if at is None:
                    break
                now = seen.points(*at)[0]; cid = None; xyz = _at_rest(ds, fs[look_at][0], {"structure": key, "component": None}, now)
                for c in cids:  # (which of the objects in focus: where each of them stood before it was moved)
                    q = _at_rest(ds, fs[look_at][0], {"structure": key, "component": c}, now)
                    if q is not None and _object_at(ds, k, q, [c]) is not None:
                        cid, xyz = c, q; break
                if not cids or cid is not None:
                    break
                m[max(0, at[1] - 25):at[1] + 25, max(0, at[0] - 25):at[0] + 25] = False  # (another object of the structure)
            if at is None or cids and cid is None or xyz is None:
                continue
            tips = [an.project(fr, fs[i][0]["pose"], an._moved(ds, fs[i][0], {"structure": key, "component": cid}, xyz), aspect)[:2] for i in times]
            got = place(tips, words_size(name, size[1]), seen.busy, seen.taken, placed, size)
            if got is None:
                continue
            ang, L, boxes, tails = got; placed.append((boxes, tips, tails)); tips0.append(tips[0]); named.add((key, name))
            lab = an.new_arrow(xyz, key, cid, name, parts=[pid]); lab["tail"] = dict(angle=ang, length=round(L, 3)); lab["label"]["size"] = SIZE
            lab["style"].update(shape="pointer", width=0.9); lab["behind"] = "normal" if closeup else "hide"
            begin = t0 + 0.2 + min(0.3, 0.3 * (t1 - t0) / max(1, limit)) * (len(placed) - 1)  # (one after another)
            lab["show"].update(start=round(begin, 2), end=round(t1 - 0.15, 2) if turning and n < len(wins) - 1 else None, fade=0.4, appear="grow")
            lab["auto"] = _digest(lab); out.append(lab)
    asked = {(key, name) for _, key, name in todo}; found = {key for key, _ in named}
    return out, [name for key, name in sorted(asked) if key not in found]


def _swap(part):
    from .storyboard import swap_of
    return swap_of(part) if part.get("type") == "focus" else None


def label(ren, spec, plan, pids, step=None):
    """The labels of these parts, one after another: ({part id: labels}, [(part, names left out)]). step(i, n): before
    each part (a message; it may raise to stop)."""
    shots = [p for p in spec.get("shots", []) if p["id"] in set(pids) and can_label(spec, ren.ds, p)]; out, left = {}, []
    bare = dict(spec, annotations=[a for a in an.items(spec) if not untouched(a)])  # (the old ones do not stand in the way)
    ren.reset_frame_state()
    try:
        for i, p in enumerate(shots):
            if step is not None:
                step(i, len(shots))
            out[p["id"]], no = label_part(ren, bare, plan, p)
            if no:
                left.append((p, no))
    finally:
        ren.reset_frame_state()
    return out, left
