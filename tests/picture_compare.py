"""Compare two pictures the same way in every picture test (PLAN-3.7 rules, Phase 0.2).

    from picture_compare import compare
    d = compare(got, want)
    assert d.mean < 2.0 and d.p999 < 40, d        # the report says which number failed

Expect exact equality (d.same) only where the step is pure NumPy, with the same inputs on the same machine. Never
expect identical pixels across computers or graphics drivers. VTK draws later frames slightly differently after an
anti-aliased (SSAA) frame, so draw the pictures you compare with the same anti-aliasing and in the same order.
"""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Difference:
    mean: float       # mean absolute difference, 0-255 scale, over all pixels and channels
    p999: float       # 99.9th percentile of the per-pixel difference (largest channel): catches small spots the mean hides
    changed: int      # pixels where any channel differs by more than `threshold`
    pixels: int       # pixels compared
    threshold: int

    @property
    def same(self):
        return self.mean == 0.0 and self.changed == 0

    @property
    def changed_share(self):
        return self.changed / self.pixels if self.pixels else 0.0

    def __str__(self):
        return (f"mean difference {self.mean:.3f}, 99.9th percentile {self.p999:.1f}, "
                f"{self.changed} of {self.pixels} pixels changed by more than {self.threshold} ({100 * self.changed_share:.2f}%)")


def compare(a, b, threshold=8, channels=3):
    """Difference between two pictures of the same size (H x W or H x W x C, any integer or float 0-255 type).
    Only the first `channels` channels are compared (3: alpha is ignored)."""
    a, b = np.asarray(a), np.asarray(b)
    if a.shape[:2] != b.shape[:2]:
        raise ValueError(f"pictures of different sizes: {a.shape} and {b.shape}")
    if a.ndim == 3:
        a, b = a[..., :channels], b[..., :channels]
    d = np.abs(a.astype(np.float32) - b.astype(np.float32))
    per_pixel = d.max(axis=-1) if d.ndim == 3 else d
    return Difference(mean=float(d.mean()), p999=float(np.percentile(per_pixel, 99.9)),
                      changed=int((per_pixel > threshold).sum()), pixels=int(per_pixel.size), threshold=int(threshold))
