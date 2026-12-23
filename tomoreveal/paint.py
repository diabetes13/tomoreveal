"""PLAN-looks Phase 8: the painted looks' textures and picture passes (no Qt).

Rules (PLAN-looks): noise is made once, with NumPy (NumPy and CuPy give other random numbers for the same seed), and
copied to the graphics card when the preview needs it; never `xp.random`. Picture passes take `xp` / `nd` (NumPy and
SciPy for movies, CuPy for the screen) and must give the same picture with both.

- `speckle`: paint texture per surface point, from the surface's own points (voxels), so it stays on the structures
  while the camera turns and moves with them when they move (object moves move the actor, not the points).
- `flicker_seed`: the texture renewed 8 times a second on the movie clock ("flickers like hand-drawn animation").
- `wet_edge`: darker paint pooled along the inside of each shape's edge (from the id picture).
- `wobble`: ink outlines of uneven width.
- `paper_grain`: a faint grain fixed to the picture, like the paper it is painted on.
"""
import math

import numpy as np

SPECKLE_SCALES = ((1.5, 0.6), (6.0, 0.4))  # (size in voxels, share)
SPECKLE_DEPTH = 0.25                       # the darkest speckle: 1 - granulation x this
FLICKER_RATE = 8                           # new paint texture per second of movie with "flicker"
WET_WIDTH = 3.0                            # px at 1080 lines: how far the darker paint reaches in from the edge
WET_DARK = 0.3                             # darkest, at the edge, with "Darker paint at the edges" 100 %
WOBBLE_PERIOD = 40.0                       # px at 1080 lines between thick and thin stretches of an ink outline
PAPER_DARK = 0.12                          # strongest grain, with "Paper texture" 100 %


NOISE_N = 64  # the noise repeats every NOISE_N features (96 voxels for the fine texture, 384 for the coarse one)
_TABLES = {}


def _table(seed):
    """Random values in 0..1 at the corners of a NOISE_N^3 lattice that wraps round, made once per seed with NumPy."""
    seed = int(seed)
    if seed not in _TABLES:
        if len(_TABLES) > 32:
            _TABLES.clear()
        _TABLES[seed] = np.random.default_rng(seed & 0xFFFFFFFF).random(NOISE_N ** 3).astype(np.float32)
    return _TABLES[seed]


def value_noise(points, size, seed=0):
    """Smooth noise in 0..1 at 3D points (n, 3), features about `size` apart: values at the corners of a lattice,
    blended with a smooth step. (A table looked up, not a hash per point: 2.5 times faster on 4.5 M points.)"""
    T = _table(seed); m = NOISE_N - 1
    p = np.asarray(points, np.float32) / np.float32(size)
    i = np.floor(p); f = p - i; f = f * f * (3.0 - 2.0 * f)
    i = i.astype(np.int64); out = np.zeros(len(p), np.float32)
    for dx in (0, 1):
        wx = f[:, 0] if dx else 1.0 - f[:, 0]; ix = ((i[:, 0] + dx) & m) * (NOISE_N * NOISE_N)
        for dy in (0, 1):
            wy = wx * (f[:, 1] if dy else 1.0 - f[:, 1]); iy = ix + ((i[:, 1] + dy) & m) * NOISE_N
            for dz in (0, 1):
                out += wy * (f[:, 2] if dz else 1.0 - f[:, 2]) * T[iy + ((i[:, 2] + dz) & m)]
    return out


def speckle(points, amount, seed=0):
    """Paint texture per surface point: brightness factors in 1 - amount x SPECKLE_DEPTH .. 1 (float32)."""
    n = len(points)
    if amount <= 0 or n == 0:
        return np.ones(n, np.float32)
    v = sum(w * value_noise(points, s, seed * 7919 + j) for j, (s, w) in enumerate(SPECKLE_SCALES))
    v = np.clip((v - 0.5) * np.float32(2.2) + 0.5, 0.0, 1.0)  # (more contrast: the blend of two scales sits near the middle)
    return (1.0 - float(amount) * SPECKLE_DEPTH * v).astype(np.float32)


def flicker_seed(t, motion):
    """The texture's seed at movie time t (seconds): 0 when it stays; else renewed FLICKER_RATE times a second."""
    if motion != "flicker" or t is None:
        return 0
    return int(math.floor(float(t) * FLICKER_RATE + 1e-9))


def shape_edges(idimg, bg, xp):
    """Pixels of a shape that touch another shape or the background (bool), from the id picture."""
    ids = idimg.astype(xp.int32)
    code = ids[..., 0] * 65536 + ids[..., 1] * 256 + ids[..., 2]
    code = xp.where(bg, -1, code)
    e = xp.zeros(code.shape, bool)
    d0 = code[:-1] != code[1:]; d1 = code[:, :-1] != code[:, 1:]
    e[:-1] |= d0; e[1:] |= d0; e[:, :-1] |= d1; e[:, 1:] |= d1
    return e & ~bg


def wet_edge(out, idimg, bg, amount, H, xp, nd):
    """Darker paint pooled along the inside of each shape's edge: out (H, W, 3+) float, darkened by up to
    amount x WET_DARK at the edge, fading over about WET_WIDTH px inwards, inside shapes only. The edges are blurred at
    half size (a distance map cost 26 ms a frame at 1080 lines; this about a third)."""
    if amount <= 0:
        return out
    e = shape_edges(idimg, bg, xp)
    h, w = e.shape; q = 2
    sig = max(0.6, WET_WIDTH * H / 1080.0 / q)
    small = nd.gaussian_filter(e[::q, ::q].astype(xp.float32), sig, mode="nearest", truncate=3.0)
    small *= float(math.sqrt(2.0 * math.pi) * sig)  # (about 1 on an edge one small pixel wide)
    k = xp.repeat(xp.repeat(xp.minimum(small, 1.0), q, axis=0), q, axis=1)[:h, :w]
    k = xp.where(bg, 0.0, k * (float(amount) * WET_DARK)).astype(xp.float32)
    out[..., :3] *= (1.0 - k)[..., None]
    return out


_FIELDS = {}


def wobble_field(W, H):
    """A smooth noise picture (2H, 2W) in 0..1, made once per size with NumPy (it is cut at the scene's place)."""
    key = (W, H)
    if key not in _FIELDS:
        from scipy import ndimage as snd
        rng = np.random.default_rng(1234)
        sig = max(1.0, WOBBLE_PERIOD * H / 1080.0 / 4.0)
        f = snd.gaussian_filter(rng.random((2 * H, 2 * W)).astype(np.float32), sig, mode="wrap")
        f = (f - f.min()) / max(1e-6, float(f.max() - f.min()))
        if len(_FIELDS) > 8:
            _FIELDS.clear()
        _FIELDS[key] = f
    return _FIELDS[key]


def wobble(edge, amount, at, xp, rows=None):
    """Ink outlines of uneven width: `edge` (bool) grown by a pixel where a smooth noise field is high, more of it
    with more `amount`. at: (x, y) pixels the field is anchored to (the scene's middle on screen), so the thick and thin
    stretches move with the scene, not with the picture's frame. rows: (first row, height of the whole picture) when
    edge is a band of rows of it."""
    if amount <= 0:
        return edge
    from .picture_looks import plus
    h, W = edge.shape; y0, H = rows or (0, h)
    F = wobble_field(W, H)
    ox = int(round(at[0])) % W; oy = int(round(at[1])) % H + y0
    f = xp.asarray(F[oy:oy + h, ox:ox + W])
    return edge | (plus(edge) & (f > 1.0 - 0.7 * float(amount)))


_GRAIN = {}


def paper_grain(W, H):
    """Paper grain (H, W) float32 around 0 (two sizes of noise, blurred), made once per picture size with NumPy."""
    key = (W, H)
    if key not in _GRAIN:
        from scipy import ndimage as snd
        rng = np.random.default_rng(4321)
        fine = snd.gaussian_filter(rng.standard_normal((H, W)).astype(np.float32), 0.7 * H / 1080.0 + 0.3)
        coarse = snd.gaussian_filter(rng.standard_normal((H, W)).astype(np.float32), 3.0 * H / 1080.0 + 0.5)
        g = fine / max(1e-6, float(fine.std())) * 0.6 + coarse / max(1e-6, float(coarse.std())) * 0.4
        if len(_GRAIN) > 8:
            _GRAIN.clear()
        _GRAIN[key] = np.clip(g, -3.0, 3.0).astype(np.float32)
    return _GRAIN[key]


def apply_paper(out, amount, xp, rows=None):
    """The paper grain multiplied faintly over the whole picture (fixed to the picture, as on real paper). rows: (first
    row, height of the whole picture) when out is a band of rows of it."""
    if amount <= 0:
        return out
    h, W = out.shape[:2]; y0, H = rows or (0, h)
    g = xp.asarray(paper_grain(W, H)[y0:y0 + h])
    out[..., :3] = out[..., :3] * (1.0 + float(amount) * PAPER_DARK * 0.5 * g)[..., None]
    return out
