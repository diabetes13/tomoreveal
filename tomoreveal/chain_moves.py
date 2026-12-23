"""Chains of a model that come and go (2026-12-16, the user's list; no Qt).

- Hidden in a part (`part["chains_hidden"]`): a chain shown in the part before goes at the start of the part, in the
  way `part["chains_go"][model key]` says (fade / fly / shrink / sink; missing = fade); a chain hidden in the part
  before and shown in this one comes back the same way, run backwards.
- Assemble / disassemble (`part["assemble"][model key]` = {kind "assemble" / "disassemble", order [chain ids],
  gap s (between one chain's start and the next), each s (one chain's flight), how (fly / fade / shrink / sink)}):
  the chains come into place one after another in the order given (or leave). Chains not in the order stay put.

Frames get "mch" = {model key: [chain ids not drawn]} and "mfx" = {model key: {chain id: [how, q]}} where q is 0 in
place and 1 gone. Plans without these settings are unchanged (no keys)."""
import numpy as np

from .parts import chains_hidden_in, span_of

HOWS = (("Fade", "fade"), ("Fly away", "fly"), ("Shrink", "shrink"), ("Sink", "sink"))
HOW_KEYS = tuple(k for _t, k in HOWS)
GO_SECONDS = 1.2          # a chain leaving or coming back at a part change
ASSEMBLE_GAP = 0.6        # s between two chains' starts
ASSEMBLE_EACH = 1.4       # s of one chain's flight
ASSEMBLE_REST = 0.6       # s the whole model stays in view after the last chain (the part is made at least this long)


def _dict(part, name):
    """part[name] when it is a dict, else {} (a damaged project never stops the movie)."""
    d = (part or {}).get(name) if isinstance(part, dict) else None
    return d if isinstance(d, dict) else {}


def go_of(part, key):
    """How the chains of model key leave or come back at the start of this part."""
    h = _dict(part, "chains_go").get(key)
    return h if h in HOW_KEYS else "fade"


def assembly_of(part):
    """{model key: {kind, order, gap, each, how}} of a part, checked (bad entries are left out)."""
    out = {}
    for key, a in _dict(part, "assemble").items():
        if not isinstance(a, dict) or not isinstance(key, str):
            continue
        order = [str(c) for c in (a.get("order") or []) if isinstance(c, (str, int)) and not isinstance(c, bool)]
        if not order:
            continue
        num = lambda v, d: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else d  # noqa: E731
        out[key] = dict(kind="disassemble" if a.get("kind") == "disassemble" else "assemble", order=order,
                        gap=num(a.get("gap"), ASSEMBLE_GAP), each=max(0.05, num(a.get("each"), ASSEMBLE_EACH)),
                        how=a.get("how") if a.get("how") in HOW_KEYS else "fly")
    return out


def chain_look_of(part):
    """{model key: {chain id: {"opacity": 0..1, "colour": "#rrggbb"}}} of a part (2026-12-16: chains see-through or
    in their own colour in this part only), checked."""
    import re
    out = {}
    for key, d in _dict(part, "chain_look").items():
        if not isinstance(d, dict):
            continue
        for c, v in d.items():
            if not isinstance(v, dict):
                continue
            e = {}
            op = v.get("opacity")
            if isinstance(op, (int, float)) and not isinstance(op, bool) and 0.0 <= op < 0.9995:
                e["opacity"] = float(op)
            col = v.get("colour")
            if isinstance(col, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", col):
                e["colour"] = col.lower()
            if e:
                out.setdefault(key, {})[str(c)] = e
    return out


def ease(x):
    """0..1 with a gentle start and a settling end (smootherstep)."""
    x = min(1.0, max(0.0, float(x)))
    return x * x * x * (x * (6 * x - 15) + 10)


def assembly_seconds(a):
    """How long an assembly takes from its first start to its last chain in place."""
    return a["gap"] * (len(a["order"]) - 1) + a["each"]


def change_seconds(part):
    """How long a chain's own look (or a model's place) takes to change at the start of a part: a step's Change takes
    (0: a cut), else GO_SECONDS."""
    st = part.get("step") if isinstance(part.get("step"), dict) else None
    ch = st.get("change") if st else None
    return float(ch) if isinstance(ch, (int, float)) and not isinstance(ch, bool) and ch >= 0 else GO_SECONDS


def part_runs(shots, frames, same):
    """{part id: (first frame, frames to the end of its own picture, the part before)}. The pieces of a split part that
    follow each other count as one while `same(part, the piece before)`: a change begun in one goes on in the next."""
    by_id = {p["id"]: p for p in shots}; seen = []; first, last = {}, {}
    for i, f in enumerate(frames):
        pid = f.get("part")
        if f.get("card") or pid not in by_id or by_id[pid].get("type") in ("card", "clip"):
            continue
        if pid not in first:
            seen.append(pid); first[pid] = i; last[pid] = i
        if f.get("phase") == "main":
            last[pid] = i
    owner = lambda p: p.get("split_from") or p["id"]  # noqa: E731
    out, run = {}, []
    def close():
        for pid in run:
            out[pid] = (first[run[0]], last[run[-1]] - first[run[0]] + 1, prev)
    prev = None
    for pid in seen:
        if run and owner(by_id[pid]) == owner(by_id[run[-1]]) and same(by_id[pid], by_id[run[-1]]) \
                and not any(frames[j].get("part") != run[-1] for j in range(last[run[-1]], first[pid])):
            run.append(pid); continue
        close(); prev = run[-1] if run else None; run = [pid]
    close()
    return out


def change_share(i, part, run, fps):
    """0..1 of the way through the change at the start of a part, in frame i (run: from part_runs). A change longer
    than the part ends with its last frame."""
    dur = min(change_seconds(part), (run[1] - 1) / fps)
    return 1.0 if dur < 0.5 / fps else ease((i - run[0]) / fps / dur)


def _mix_hex(a, b, u):
    from .common import hex2rgb
    x, y = np.asarray(hex2rgb(a)), np.asarray(hex2rgb(b)); m = (1 - u) * x + u * y
    return "#" + "".join(f"{int(round(v * 255)):02x}" for v in m)


def look_entry(before, now, u):
    """The "mfx" entry of a chain whose look goes from `before` to `now` ({opacity, colour}; {} = as usual), u of the way:
    ["fade", 1 - opacity, colour, share of that colour] or None when it is drawn as usual."""
    op = (1 - u) * before.get("opacity", 1.0) + u * now.get("opacity", 1.0)
    cb, cn = before.get("colour"), now.get("colour")
    if cb and cn:
        col, mix = (cn if cb == cn or u >= 1.0 else _mix_hex(cb, cn, u)), 1.0
    elif cn or cb:
        col, mix = cn or cb, (u if cn else 1.0 - u)
    else:
        col, mix = None, 0.0
    if op >= 0.9995 and (col is None or mix <= 1e-4):
        return None
    v = ["fade", round(1.0 - op, 4)]
    if col is not None and mix > 1e-4:
        v.append(col)
        if mix < 0.9999:
            v.append(round(mix, 4))
    return v


def chain_frames(spec, frames, fps):
    """Fill "mch" and "mfx" in frames (see the module's text)."""
    shots = [p for p in spec.get("shots", []) if p.get("on", True)]
    hid = {p["id"]: chains_hidden_in(p) for p in shots}
    asm = {p["id"]: assembly_of(p) for p in shots}
    looks = {p["id"]: chain_look_of(p) for p in shots}
    if not any(hid.values()) and not any(asm.values()) and not any(looks.values()):
        return
    fps = float(fps) or 1.0
    order = [p["id"] for p in shots if p.get("type") not in ("card", "clip")]
    prev_of = {pid: (order[i - 1] if i > 0 else None) for i, pid in enumerate(order)}
    by_id = {p["id"]: p for p in shots}
    runs = part_runs(shots, frames, lambda p, q: looks[p["id"]] == looks[q["id"]])
    first = {}
    main0 = {}
    for i, f in enumerate(frames):
        pid = f.get("part")
        first.setdefault(pid, i)
        if f.get("phase") == "main":
            main0.setdefault(pid, i)
    last = ({}, {})
    for i, f in enumerate(frames):
        pid = f.get("part")
        if f.get("card") or pid not in by_id or by_id[pid].get("type") in ("card", "clip"):
            mch, mfx = last
        else:
            p = by_id[pid]; now = hid.get(pid, {}); before = hid.get(prev_of.get(pid), {}) if prev_of.get(pid) else {}
            t = (i - first[pid]) / fps
            mch = {k: list(v) for k, v in now.items()}; mfx = {}
            for key in (set(now) | set(before)) if prev_of.get(pid) else ():  # (the first part has nothing to leave from)
                h_now, h_before = set(now.get(key, [])), set(before.get(key, []))
                q = ease(t / GO_SECONDS)
                if q < 1.0:
                    how = go_of(p, key)
                    for c in sorted(h_now - h_before):  # leaving: in place -> gone
                        mfx.setdefault(key, {})[c] = [how, round(q, 4)]
                    for c in sorted(h_before - h_now):  # coming back: gone -> in place
                        mfx.setdefault(key, {})[c] = [how, round(1.0 - q, 4)]
            ta = (i - main0.get(pid, first[pid]) + span_of(p, 1)[1]) / fps  # (a split part's second piece goes on)
            for key, a in asm.get(pid, {}).items():
                for j, c in enumerate(a["order"]):
                    if c in set(now.get(key, [])):
                        continue
                    x = ease((ta - j * a["gap"]) / a["each"])
                    q = 1.0 - x if a["kind"] == "assemble" else x
                    mfx.setdefault(key, {})[c] = [a["how"], round(q, 4)]
            was = runs[pid][2]
            lb = looks.get(was, {}) if was else looks.get(pid, {})  # (the first part: no change)
            u = change_share(i, p, runs[pid], fps) if lb != looks.get(pid, {}) else 1.0  # 2026-12-17: blended, not a jump
            ln = looks.get(pid, {})
            for key in set(ln) | (set(lb) if u < 1.0 else set()):  # see-through or own colour (on their own actors)
                for c in set(ln.get(key, {})) | (set(lb.get(key, {})) if u < 1.0 else set()):
                    if c in set(mch.get(key, [])) or c in mfx.get(key, {}):
                        continue
                    v = look_entry(lb.get(key, {}).get(c, {}), ln.get(key, {}).get(c, {}), u)
                    if v is not None:
                        mfx.setdefault(key, {})[c] = v
            for key, d in mfx.items():  # (a chain moving is drawn by itself, not with the model)
                for c in d:
                    if c in mch.get(key, []):
                        mch[key] = [x for x in mch[key] if x != c]
                mch[key] = sorted(set(mch.get(key, [])) | {c for c, v in d.items() if v[1] >= 0.9999})
                mfx[key] = {c: v for c, v in d.items() if (0.0 < v[1] or len(v) > 2) and v[1] < 0.9999}
            mch = {k: v for k, v in mch.items() if v}; mfx = {k: v for k, v in mfx.items() if v}
        if mch:
            f["mch"] = mch
        if mfx:
            f["mfx"] = mfx
        last = (mch, mfx)


def placement(how, q, centre, chain_centre, size):
    """(4x4 matrix, opacity) of a chain q of the way gone (0 = in place) about the model's centre; size: the model's
    longest side (voxels)."""
    q = min(1.0, max(0.0, float(q)))
    M = np.eye(4); op = 1.0
    c = np.asarray(chain_centre, float); m = np.asarray(centre, float)
    if how == "fade":
        op = 1.0 - q
    elif how == "shrink":
        k = max(1e-3, 1.0 - q); M[:3, :3] *= k; M[:3, 3] = c - k * c
    elif how == "sink":
        M[2, 3] = -q * size; op = 1.0 - max(0.0, (q - 0.6) / 0.4)
    else:  # fly: out from the model's middle along a curve, turning a little, gone at the end
        d = c - m; n = float(np.linalg.norm(d))
        d = d / n if n > 1e-6 else np.array([0.0, 0.0, 1.0])
        side = np.cross(d, [0.0, 0.0, 1.0]); side = side / (np.linalg.norm(side) or 1.0)
        off = q * 1.6 * size * d + 0.35 * size * np.sin(np.pi * q) * side + q * q * 0.4 * size * np.array([0.0, 0.0, 1.0])
        a = np.radians(50.0 * q); ax = side
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        R = np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K
        M[:3, :3] = R; M[:3, 3] = c - R @ c + off
        op = 1.0 - max(0.0, (q - 0.75) / 0.25)
    return M, op
