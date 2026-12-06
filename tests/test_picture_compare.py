"""The picture helper every picture test uses (PLAN-3.7, Phase 0.2)."""
import numpy as np
import pytest

from picture_compare import compare


def test_identical_pictures_are_the_same():
    a = np.random.default_rng(0).integers(0, 256, (20, 30, 4), dtype=np.uint8)
    d = compare(a, a.copy())
    assert d.same and d.mean == 0 and d.p999 == 0 and d.changed == 0 and d.pixels == 600


def test_a_small_spot_shows_in_the_percentile_not_the_mean():
    a = np.zeros((100, 100, 3), np.uint8); b = a.copy(); b[:2, :10] = 200   # 20 of 10000 pixels
    d = compare(a, b)
    assert d.mean < 1 and d.p999 == pytest.approx(200) and d.changed == 20 and not d.same


def test_alpha_is_ignored_and_grey_pictures_work():
    a = np.zeros((4, 4, 4), np.uint8); b = a.copy(); b[..., 3] = 255
    assert compare(a, b).same
    assert compare(np.zeros((4, 4)), np.full((4, 4), 3.0)).changed == 0


def test_different_sizes_are_refused():
    with pytest.raises(ValueError):
        compare(np.zeros((4, 4, 3)), np.zeros((4, 5, 3)))
