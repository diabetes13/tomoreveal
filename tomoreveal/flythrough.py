"""Fly-through camera paths (PLAN-3.7 Phase 9.4, R4): a flight from outside into the volume through the widest gap
between the structures, made as an ordinary path through points (edited like any other, 9.3), and structures that
fade while the camera passes close to or through them (`part["fade_near"]`, frames "vis", the 3.6 / 1.4 fades).

Directions: "front" flies along +Y from the low-Y face, "side" along +X from the low-X face, "top" down along −Z
from above. The gap is the line along that direction that keeps the most room to every shown structure over the
stretch it flies (a distance map of the structures on a coarse grid), in the middle 60 % of the box across it."""
import math

import numpy as np

STARTS = (("outside, in front", "front"), ("outside, at the side", "side"), ("above", "top"))
THROUGH = (("the widest gap", "gap"), ("the middle", "middle"))
ENDS = (("inside, at the middle", "middle"), ("out the other side", "out"))
PATHS = (("gentle curve", "curve"), ("straight", "straight"))
DIRS = {"front": np.array([0.0, 1.0, 0.0]), "side": np.array([1.0, 0.0, 0.0]), "top": np.array([0.0, 0.0, -1.0])}
AXIS = {"front": 1, "side": 0, "top": 2}  # (x, y, z index of the direction)
FADE_FAR = 0.06   # a structure starts to fade this far from the camera (share of the box diagonal) ...
FADE_NEAR = 0.3   # ... and is gone at this share of that distance
FADE_SMOOTH = 0.15  # seconds: the fades are smoothed over time (the coarse distance map made them flicker, 3.13 fix)
FADE_EDGE = 0.6     # seconds: a fade still on where the part starts or ends eases in before it / out after it
GRID_MAX = 2.0e6  # voxels of the coarse grid


def _step(shape):
    nz, ny, nx = shape
    return max(2, int(math.ceil((nz * ny * nx / GRID_MAX) ** (1 / 3))))


def _coarse(mask, b):
    """Block maximum of a (z, y, x) mask with blocks of b voxels."""
    nz, ny, nx = mask.shape
    pz, py, px = -nz % b, -ny % b, -nx % b
    if pz or py or px:
        mask = np.pad(mask, ((0, pz), (0, py), (0, px)))
    Z, Y, X = mask.shape
    return mask.reshape(Z // b, b, Y // b, b, X // b, b).any(axis=(1, 3, 5))


def structure_field(ds, k, b=None):
    """Distance (voxels) from every coarse cell to structure k, cached on the dataset: (field, b)."""
    from scipy import ndimage
    b = b or _step(ds.shape)
    cache = ds.__dict__.setdefault("_fly_fields", {})
    src = ds.scores[k] if k in getattr(ds, "scores", {}) else (getattr(ds, "_labels", {}) or {}).get(k) or \
        (getattr(ds, "_models", {}) or {}).get(k)
    hit = cache.get((k, b))
    if hit is not None and hit[0] is src and hit[1] == ds.bbox.get(k):  # (the same data: not after a flip, a new threshold)
        return hit[2], b
    sl = ds.bbox.get(k)
    occ = np.zeros(tuple(-(-n // b) for n in ds.shape), bool)
    if sl is not None:
        m = ds.mask(k, sl)
        z0, y0, x0 = sl[0].start // b, sl[1].start // b, sl[2].start // b
        # (the box's own start is not on the coarse grid: pad the front so blocks line up)
        fz, fy, fx = sl[0].start - z0 * b, sl[1].start - y0 * b, sl[2].start - x0 * b
        m = np.pad(m, ((fz, 0), (fy, 0), (fx, 0)))
        c = _coarse(m, b)
        occ[z0:z0 + c.shape[0], y0:y0 + c.shape[1], x0:x0 + c.shape[2]] |= c[:occ.shape[0] - z0, :occ.shape[1] - y0, :occ.shape[2] - x0]
    f = ndimage.distance_transform_edt(~occ).astype(np.float32) * b if occ.any() else np.full(occ.shape, 1e6, np.float32)
    cache[(k, b)] = (src, ds.bbox.get(k), f)
    return f, b


def shown_keys(spec, ds):
    from .parts import class_spec
    return [k for k in sorted(ds.meshes) if class_spec(spec, ds, k).get("show", True)]


def distance_at(field, b, P):
    """Distance from point P (x, y, z voxels) to the structure, from its coarse field (outside the grid: plus the
    way to the grid)."""
    nz, ny, nx = field.shape
    q = np.array([P[2], P[1], P[0]], float) / b
    top = np.array([nz - 1, ny - 1, nx - 1], float)
    qc = np.clip(q, 0, top); out = float(np.linalg.norm((q - qc) * b))
    i0 = np.minimum(np.floor(qc).astype(int), np.maximum(0, top.astype(int) - 1)); w = qc - i0  # (between grid points: no steps)
    i1 = np.minimum(i0 + 1, top.astype(int)); val = 0.0
    for dz in (0, 1):
        for dy in (0, 1):
            for dx in (0, 1):
                c = (i1[0] if dz else i0[0], i1[1] if dy else i0[1], i1[2] if dx else i0[2])
                val += float(field[c]) * (w[0] if dz else 1 - w[0]) * (w[1] if dy else 1 - w[1]) * (w[2] if dx else 1 - w[2])
    return val + out


def widest_gap(spec, ds, lo, hi, start="front", end="middle"):
    """(x, y, z) where the flight enters the box on its start face: the line along the direction that keeps the most
    room to the shown structures over the stretch it flies."""
    keys = shown_keys(spec, ds); e = AXIS[start]
    if not keys:
        return (lo + hi) / 2
    b = _step(ds.shape)
    room = None
    for k in keys:
        f, _ = structure_field(ds, k, b)
        room = f if room is None else np.minimum(room, f)
    lo_c = np.floor(np.asarray(lo) / b).astype(int); hi_c = np.ceil(np.asarray(hi) / b).astype(int)
    lo_c = np.maximum(lo_c, 0); hi_c = np.minimum(hi_c, np.array(room.shape[::-1]) - 1)
    sub = room[lo_c[2]:hi_c[2] + 1, lo_c[1]:hi_c[1] + 1, lo_c[0]:hi_c[0] + 1]  # (z, y, x)
    ax = {0: 2, 1: 1, 2: 0}[e]  # the array axis of the direction
    n = sub.shape[ax]
    span = slice(0, max(1, n // 2 + 1)) if end == "middle" else slice(0, n)
    if start == "top":  # from above: the stretch flown is the top half
        span = slice(n - max(1, n // 2 + 1), n) if end == "middle" else slice(0, n)
    taken = np.take(sub, range(n)[span], axis=ax).min(axis=ax)  # the least room along each line
    # keep to the middle 60 % across the flight (the edges of the box are empty, not a gap)
    sh = taken.shape; mask = np.zeros(sh, bool)
    s0, s1 = [slice(int(0.2 * m), max(int(0.2 * m) + 1, int(np.ceil(0.8 * m)))) for m in sh]
    mask[s0, s1] = True
    score = np.where(mask, taken, -1.0)
    i, j = np.unravel_index(int(np.argmax(score)), sh)
    cell = [None, None, None]  # (z, y, x) of the coarse sub-box, without the direction's axis
    others = [a for a in range(3) if a != ax]
    cell[others[0]], cell[others[1]] = i, j
    P = np.zeros(3)
    for a in range(3):
        xyz = {2: 0, 1: 1, 0: 2}[a]
        if a == ax:
            P[xyz] = lo[xyz] if start != "top" else hi[xyz]
        else:
            P[xyz] = min(hi[xyz], max(lo[xyz], (lo_c[xyz] + cell[a] + 0.5) * b))
    return P


def flight_points(spec, ds, lo, hi, start="front", through="gap", end="middle", path="curve"):
    """Waypoints (stored views looking ahead) of a fly-through."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    e = DIRS[start]; a = AXIS[start]; L = float(hi[a] - lo[a]); out = max(40.0, 0.8 * L)
    if through == "gap":
        G = widest_gap(spec, ds, lo, hi, start, end)
    else:
        G = (lo + hi) / 2; G[a] = hi[a] if start == "top" else lo[a]
    up = np.array([0.0, 1.0, 0.0]) if start == "top" else np.array([0.0, 0.0, 1.0])
    S = G - e * out
    if path == "curve":
        S = S + up * 0.35 * out
    cams = [S, G - e * 0.3 * out, G]
    if end == "middle":
        cams.append(G + e * 0.5 * L)
    else:
        cams += [G + e * 0.5 * L, G + e * L, G + e * (L + 0.6 * out)]
    if path == "straight":  # every point on one line
        cams = [G + e * float((c - G) @ e) for c in cams]
    look = 0.35 * max(L, 40.0)
    wps = []
    for i, c in enumerate(cams):
        nxt = cams[i + 1] if i + 1 < len(cams) else c + e * look
        d = nxt - c; d = d / (np.linalg.norm(d) or 1.0)
        F = c + d * look
        wps.append(dict(pos=[round(float(v), 2) for v in c], focal=[round(float(v), 2) for v in F], pause=0.0))
    return wps


def fade_frames(spec, ds, frames):
    """Frames of parts with "fade_near": each shown structure is hidden (frames "vis", 0..1) as the camera comes
    close to it or goes through it, and comes back once it has passed. Nothing for other parts."""
    parts = {p["id"]: p for p in spec.get("shots", []) if p.get("on", True) and p.get("fade_near")}
    if not parts or ds is None or not getattr(ds, "meshes", None):
        return
    keys = shown_keys(spec, ds)
    if not keys:
        return
    shape = ds.shape; diag = float(np.linalg.norm(np.array(shape[::-1], float)))
    far = FADE_FAR * diag; near = FADE_NEAR * far; b = _step(shape)
    fields = {k: structure_field(ds, k, b)[0] for k in keys}
    fps = float(spec.get("output", {}).get("fps") or 30)
    runs, cur = [], None  # stretches of frames of one fading part, in order
    for i, f in enumerate(frames):
        ok = (f.get("part") in parts and f.get("phase") in ("main", "pause", "transition") and not f.get("card")
              and (f.get("pose") or {}).get("pos") is not None)
        if ok and cur is not None and cur[1] == f["part"] and cur[0][-1] == i - 1:
            cur[0].append(i)
        elif ok:
            cur = ([i], f["part"]); runs.append(cur)
    near_of = {}  # frame index -> {key: hidden amount from the fade}
    sig = max(0.5, FADE_SMOOTH * fps); edge = max(1, int(round(FADE_EDGE * fps)))
    for idx, _ in runs:
        H = np.zeros((len(idx), len(keys)))
        for r, i in enumerate(idx):
            P = frames[i]["pose"]["pos"]
            for c, k in enumerate(keys):
                x = min(1.0, max(0.0, (distance_at(fields[k], b, P) - near) / max(1e-6, far - near)))
                H[r, c] = 1.0 - x * x * (3 - 2 * x)
        if len(idx) > 2:  # smoothed over time, the ends held
            from scipy.ndimage import gaussian_filter1d
            H = np.clip(gaussian_filter1d(H, sig, axis=0, mode="nearest"), 0.0, 1.0)
        for r, i in enumerate(idx):
            near_of[i] = {ds.key_of(k): float(H[r, c]) for c, k in enumerate(keys)}
        for side, at, step in (("end", idx[-1], 1), ("start", idx[0], -1)):  # eased out after it / in before it
            last = H[-1] if side == "end" else H[0]
            for n in range(1, edge + 1):
                j = at + step * n
                if not (0 <= j < len(frames)) or frames[j].get("card") or j in near_of:
                    break
                u = n / edge; a = 1.0 - u * u * (3 - 2 * u)
                near_of[j] = {ds.key_of(k): float(last[c] * a) for c, k in enumerate(keys)}
    for i, amounts in near_of.items():
        f = frames[i]; vis = dict(f.get("vis") or {}); near_keys = []
        for key, hide in amounts.items():
            if hide > 1e-4:
                own = float(vis.get(key, 0.0))
                if hide >= own:
                    near_keys.append(key)
                vis[key] = round(max(own, hide), 4)
        if vis:
            f["vis"] = vis
        if near_keys:
            f["near"] = sorted(near_keys)  # (the legend keeps these rows: the structure is only out of the camera's way)


CLEAR_CONE = 0.27  # tan(15°): what stands within this cone round the line of sight hides the object close up ...
CLEAR_MAX = 8.0    # ... up to this many voxels from the line


def clear_view(spec, ds, fr, centre, skip, prefer, reach, beyond=(), size=0.0):
    """2026-12-13 (zoom in to a model): the (tilt, az) closest to `prefer` from which the least stands between the
    camera and `centre` (voxels) over `reach` voxels, leaving out the structures in `skip` (keys: the model and what
    turns into it). Tilts 0..80°, turns every 15°; `prefer` itself when it is as clear as any. Returns (tilt, az, n):
    n = how much still stands in the way (0: nothing). beyond: those of the skipped that do count further than `size`
    voxels from the centre (2026-12-24: a filament's structure holds all the other filaments too, and the camera flew
    through one of them)."""
    b = _step(ds.shape); keys = [k for k in shown_keys(spec, ds) if ds.key_of(k) not in skip or ds.key_of(k) in beyond]
    fields = [(structure_field(ds, k, b)[0], float(size) if ds.key_of(k) in beyond else 0.0) for k in keys]
    C = np.asarray(centre, float); steps = np.arange(3.0, max(4.0, float(reach)), max(1.0, b / 2.0))
    room = np.minimum(1.0 + CLEAR_CONE * steps, CLEAR_MAX)

    def blocked(t, a):
        d = np.asarray(fr.axes(t, a)[0], float)  # (from the object towards the camera)
        return int(sum(1 for s, r in zip(steps, room) for f, near in fields if s >= near and distance_at(f, b, C + d * s) < r))
    t0, a0 = min(80.0, float(prefer[0])), float(prefer[1])
    if not fields:
        return t0, a0, 0
    best = (blocked(t0, a0), 0.0, t0, a0)
    if best[0] == 0:
        return t0, a0, 0
    for t in range(0, 81, 10):
        for a in range(0, 360, 15):
            away = abs(t - t0) + abs(((a - a0 + 180) % 360) - 180) * 0.5
            n = blocked(t, a)
            if (n, away) < best[:2]:
                best = (n, away, float(t), float(a))
    return best[2], best[3], best[0]
