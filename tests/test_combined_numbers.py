"""An object keeps its number also when its volume's unequal voxels are drawn out to cubes (object_numbers with volumes.to_equal)."""
import numpy as np
import pytest
from scipy import ndimage

from tomoreveal.object_numbers import shown_labels
from tomoreveal.volumes import bin_volume, equal_shape, to_equal

AX = {"z": 0, "y": 1, "x": 2}


@pytest.mark.parametrize("seed", range(12))
def test_numbers_are_the_files_in_every_view(seed):
    r = np.random.default_rng(seed); shape = tuple(int(n) for n in r.integers(9, 70, 3))
    a = ndimage.gaussian_filter(r.normal(size=shape), 1.2) > 0.12
    lab, _n = ndimage.label(a, structure=np.ones((3, 3, 3)))
    for stretch in (None, (1.0, 1.0, 1.0), (float(r.uniform(1.1, 4)), 1.0, 1.0), (1.7, 1.0, float(r.uniform(1, 2.4)))):
        for flip in ((), ("z",), ("x", "y"), ("x", "y", "z")):
            for b in (1, 2, 4):
                full = to_equal(np.flip(lab, [AX[q] for q in flip]), stretch, smooth=False) if stretch else np.flip(lab, [AX[q] for q in flip])
                want = bin_volume(full, b) if b > 1 else full
                box = tuple(slice(int(n // 5), max(n // 5 + 1, int(n - n // 6))) for n in want.shape)
                got = shown_labels(lambda z0, z1: a[z0:z1], shape, box, b, flip, stretch)
                assert np.array_equal(got, want[box]), (stretch, flip, b)
                assert tuple(full.shape) == equal_shape(shape, stretch)
