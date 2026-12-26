"""PLAN-looks Phase 8: the painted looks' textures and picture passes (no Qt).

Rules (PLAN-looks): noise is made once, with NumPy (NumPy and CuPy give other random numbers for the same seed), and
copied to the graphics card when the preview needs it; never `xp.random`. Picture passes take `xp` / `nd` (NumPy and
SciPy for movies, CuPy for the screen) and must give the same picture with both.

- `speckle`: paint texture per surface point, from the surface's own points (voxels), so it stays on the structures
  while the camera turns and moves with them when they move (object moves move the actor, not the points).
- `flicker_seed`: the texture renewed 8 times a second on the movie clock ("flickers like hand-drawn animation").
- `wet_edge`: darker paint pooled along the inside of each shape's edge (from the id picture).
- `ink_field`, `wobble`: ink outlines of uneven width; the thick and thin stretches are fixed to the structures too.
- `paper_grain`: a faint grain fixed to the picture, like the paper it is painted on.
"""
import math

import numpy as np

SPECKLE_SCALES = ((1.5, 0.6), (6.0, 0.4))  # (size in voxels, share)
SPECKLE_DEPTH = 0.25                       # the darkest speckle: 1 - granulation x this
FLICKER_RATE = 8                           # new paint texture per second of movie with "flicker"
WET_WIDTH = 3.0                            # px at 1080 lines: how far the darker paint reaches in from the edge
WET_DARK = 0.3                             # darkest, at the edge, with "Darker paint at the edges" 100 %
INK_SIZE = 30.0                            # px at 1080 lines: about the length of a thick or thin stretch of an ink outline
INK_SPREAD = 0.125                         # standard deviation of the ink's noise (around 0.5) ...
NOISE_SPREAD = 0.185                       # ... and of value_noise as it comes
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


def value_noise(points, size, seed=0, xp=np):
    """Smooth noise in 0..1 at 3D points (n, 3), features about `size` apart: values at the corners of a lattice,
    blended with a smooth step. (A table looked up, not a hash per point: 2.5 times faster on 4.5 M points.)"""
    T = xp.asarray(_table(seed)); m = NOISE_N - 1
    p = xp.asarray(points, xp.float32) / xp.float32(size)
    i = xp.floor(p); f = p - i; f = f * f * (3.0 - 2.0 * f)
    i = i.astype(xp.int64); out = xp.zeros(len(p), xp.float32)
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


INK_SEED = 90001  # (a noise of its own for each size of the ink's features)


def ink_noise(points, size, xp=np):
    """Smooth noise around 0.5 (spread INK_SPREAD) at surface points (n, 3) in voxels, its features about `size` voxels
    long. It is made of noises whose sizes are powers of two, the two next to `size` blended: so it is fixed to the
    surface, and a zoom changes one size over into the next without a jump."""
    at = math.log2(max(1e-3, float(size))); o = math.floor(at); u = at - o
    v = 0.0
    for k, w in ((o, 1.0 - u), (o + 1, u)):
        if w > 0:
            v = v + w * (value_noise(points, 2.0 ** k, INK_SEED + k, xp) - 0.5)
    return 0.5 + v * (INK_SPREAD / (NOISE_SPREAD * math.sqrt((1.0 - u) ** 2 + u ** 2)))


def _rows_times(q, M, xp):
    """q @ M.T for rows q (n, m) and a small NumPy matrix M, written out: CuPy's own product needs cuBLAS, which the
    `cupy-core` package comes without (the card's effects then switched themselves off)."""
    return xp.stack([sum(q[:, j] * float(v) for j, v in enumerate(row)) for row in np.asarray(M)], -1)


def own_points(p, back, xp=np):
    """World points (n, 3) as points of the surface itself; back: the actor's own matrix undone (4 x 4; None: it stands
    where its surface is), so ink and texture go along when an object or model is moved."""
    return p if back is None else _rows_times(p, back[:3, :3], xp) + xp.asarray(back[:3, 3])


def ink_field(edge, bg, zb, code, place, grown, W, H, y0, xp, nd):
    """How thick the ink is wanted at each pixel beside the outlines (float32, around 0.5; 0 away from them): ink_noise at
    the points of the structures next to them. edge: the outlines; bg, zb, code: where nothing is, the depth and the
    structure (its id colour as one number) of each pixel, rows y0 on of a picture W x H; grown: pixels the outlines
    reach out over the background. place: `Renderer._ink_places`.

    At its edge a surface turns away from the camera and its depth changes fast from pixel to pixel, so the noise is
    averaged over a few pixels inside; that also carries it out to the ink over the background."""
    from .picture_looks import square
    sig = max(1.0, 1.5 * H / 1080.0, (grown + 3) / 3.0); r = int(math.ceil(3 * sig))
    near = ~bg & square(edge, r, xp.logical_or)
    ys, xs = xp.nonzero(near)
    if not len(ys):
        return xp.zeros(edge.shape, xp.float32)
    q = _rows_times(xp.stack([(xs + 0.5) / W * 2 - 1, 1 - (ys + y0 + 0.5) / H * 2, zb[ys, xs].astype(xp.float64) * 2 - 1,
                              xp.ones(len(ys))], -1), place.inv, xp)
    p = q[:, :3] / q[:, 3:4]; c = code[ys, xs]
    for own, back in place.moved.items():
        m = c == own
        p[m] = own_points(p[m], back, xp)
    v = xp.zeros(edge.shape, xp.float32); v[ys, xs] = ink_noise(p, INK_SIZE * H / 1080.0 * place.voxels, xp)
    n = nd.gaussian_filter(near.astype(xp.float32), sig, truncate=3.0); v = nd.gaussian_filter(v, sig, truncate=3.0)
    return xp.where(n > 1e-4, v / xp.maximum(n, 1e-4), 0.0)


def wobble(edge, amount, field):
    """Ink outlines of uneven width: `edge` (bool) grown by a pixel where `field` (ink_field) is high, more of it with
    more `amount`."""
    from .picture_looks import plus
    return edge | (plus(edge) & (field > 1.0 - 0.7 * float(amount)))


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
