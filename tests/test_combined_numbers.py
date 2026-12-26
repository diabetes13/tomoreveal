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


def flat_voxels(tmp_path, scores):
    """A segmentation of five balls (sizes of their own) in voxels three times as high as wide, and a tomogram with it."""
    from tomoreveal.volumes import write_mrc
    nz, ny, nx = 24, 60, 64; z, y, x = np.indices((nz, ny, nx)); a = np.zeros((nz, ny, nx), np.float32)
    for i, (cz, cy, cx) in enumerate([(5, 12, 12), (5, 45, 14), (12, 30, 34), (18, 14, 50), (18, 46, 48)]):
        d = np.sqrt(((z - cz) * 3.0) ** 2 + (y - cy) ** 2 + (x - cx) ** 2); r = 7 + i
        a = np.maximum(a, np.clip(1.0 - 0.5 * d / r, 0, 1) if scores else (d < r).astype(np.float32))
    seg = str(tmp_path / ("balls_scores.mrc" if scores else "balls_labels.mrc")); tomo = str(tmp_path / "t.mrc")
    write_mrc(seg, a.astype(np.float32 if scores else np.int16), 10.0)
    write_mrc(tomo, np.random.default_rng(1).normal(size=a.shape).astype(np.float32), 10.0)
    import mrcfile
    for p in (seg, tomo):
        with mrcfile.open(p, "r+") as m:
            m.voxel_size = (10.0, 10.0, 30.0)
    return tomo, seg


@pytest.mark.parametrize("scores", [False, True])
def test_an_object_keeps_its_number_in_stretched_flipped_and_smaller_data(tmp_path, scores):
    import tomoreveal as tr
    tomo, seg = flat_voxels(tmp_path, scores); st = tr.Studio(headless=True); q = dict(log=lambda *a: None, make_renderer=False)
    st.add_files([tomo, seg], **q)
    assert st.ds.stretch == (3.0, 1.0, 1.0) and st.ds.shape == (72, 60, 64)

    def middles():
        """{number: middle, in voxels of the file} and whether every voxel of the structure has a number."""
        ds = st.ds; k = next(iter(ds.classes)); lab, objs, n = ds.components(k); out = {}
        assert np.array_equal(lab > 0, ds.mask(k, ds.bbox[k]))
        for i, o in enumerate(objs, 1):
            if o is not None:
                p = np.argwhere(lab == i).mean(0) + [s.start for s in ds.bbox[k]]
                f = np.array(ds.stretch or (1, 1, 1)); full = np.array(st.full_shape()); p = p * st.bin
                p = np.array([full[j] - 1 - p[j] if "zyx"[j] in ds.flip else p[j] for j in range(3)])
                out[i] = (p + 0.5) / f - 0.5
        return out
    was = middles(); assert len(was) == 5
    for change in (lambda: st.set_flip(("x", "z"), **q), lambda: st.set_bin(2, **q), lambda: st.set_flip((), **q), lambda: st.set_as_stored(True, **q),
                   lambda: st.set_bin(1, **q), lambda: st.set_as_stored(False, **q)):
        change(); now = middles()
        assert set(now) == set(was) and all(np.abs(now[i] - was[i]).max() < 1.6 for i in was), (st.flip, st.bin, st.ds.stretch)


def test_a_section_at_an_angle_is_black_where_the_tomogram_has_no_number():
    from tomoreveal.slice_place import mean_on_plane, on_volume
    a = np.ones((20, 20, 20), np.float32); a[8:12, 8:12, 8:12] = np.nan
    o, e1, e2, n = np.array([0.0, 0.0, 10.0]), np.eye(3)[0], np.eye(3)[1], np.eye(3)[2]
    v = mean_on_plane(a, o, e1, e2, n, 1.0, 24); on = on_volume(a.shape, o, e1, e2, 1.0, 24)
    assert on[:20, :20].all() and not on[20:].any() and np.isnan(v[9, 9]) and on[9, 9] and v[2, 2] == 1.0 and np.isnan(v[22, 22])
