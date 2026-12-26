"""PLAN-3.7 Phase 2 (R26): quick speed fixes. MRC files are read without an extra copy, ordinary surfaces skip the
consistent-normals pass (same faces), VTK's filters run on all cores."""
import os
import subprocess
import sys

import numpy as np
import pytest

from tomoreveal import diagnose
from tomoreveal.common import UserError
from tomoreveal.volumes import load_volume, surface, write_mrc


def test_mrc_read_once_and_read_only(tmp_path):
    pytest.importorskip("resource", reason="measures memory with the resource module (Linux, macOS)")
    a = np.random.default_rng(0).normal(size=(40, 300, 300)).astype(np.float32)
    p = str(tmp_path / "t.mrc"); write_mrc(p, a, 10.0)
    code = ("import resource, sys; from tomoreveal.volumes import load_volume; r0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss;"
            "a, v = load_volume(sys.argv[1]); print(a.nbytes, (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - r0) * 1024)")
    out = subprocess.run([sys.executable, "-c", code, p], capture_output=True, text=True, check=True).stdout.split()
    size, grew = int(out[-2]), int(out[-1])
    assert grew < 1.4 * size, (grew, size)  # about the file's size (it was twice that)
    b, vox = load_volume(p)
    assert np.array_equal(a, b) and vox == pytest.approx(10.0) and not b.flags.writeable


def test_big_endian_mrc_is_native(tmp_path):
    import mrcfile
    a = np.arange(4 * 5 * 6, dtype=">f4").reshape(4, 5, 6)
    p = str(tmp_path / "be.mrc")
    with mrcfile.new(p) as m:
        m.set_data(a)
    b, _ = load_volume(p)
    assert b.dtype.isnative and np.array_equal(b, a.astype("<f4"))


def test_truncated_mrc_gets_a_clear_message(tmp_path):
    p = str(tmp_path / "cut.mrc"); write_mrc(p, np.zeros((20, 30, 30), np.float32), 1.0)
    with open(p, "r+b") as f:
        f.truncate(1024 + 500)
    with pytest.raises(UserError, match="cut off|expected a 3D volume"):
        load_volume(p)


def _old_surface(mask):
    pd = surface(mask, (0, 0, 0), 10, 1)
    return pd, pd.compute_normals(auto_orient_normals=False, consistent_normals=True, split_vertices=False)


@pytest.mark.parametrize("kind", ["sphere", "shell", "sheet", "rods"])
def test_surfaces_without_the_normals_pass_are_the_same(kind):
    z, y, x = np.mgrid[0:40, 0:60, 0:60]
    r = np.sqrt((z - 20) ** 2 + (y - 30) ** 2 + (x - 30) ** 2)
    mask = {"sphere": r < 12, "shell": (r < 14) & (r > 10), "sheet": np.abs(z - 20 - 4 * np.sin(x / 9)) < 2,
            "rods": ((y % 15) < 3) & ((x % 15) < 3) & (z > 5) & (z < 35)}[kind]
    new, old = _old_surface(mask)
    assert np.array_equal(np.asarray(new.faces), np.asarray(old.faces))
    assert np.allclose(np.asarray(new.point_data["Normals"]), np.asarray(old.point_data["Normals"]), atol=1e-6)


def test_the_demo_surfaces_are_the_same(studio):
    ds = studio.ds
    for k in ds.meshes:
        sl = ds.bbox[k]; m = ds.kept_mask(k, sl)
        pd = surface(m, [s.start for s in sl], ds.param(k, "smoothing"), ds.step, 0, ds.shape)
        old = pd.compute_normals(auto_orient_normals=False, consistent_normals=True, split_vertices=False)
        assert np.array_equal(np.asarray(pd.faces), np.asarray(old.faces)), ds.classes[k]["name"]


def test_vtk_threads():
    backend, n = diagnose.use_threads()
    if not os.environ.get("VTK_SMP_BACKEND_IN_USE"):
        assert backend in ("STDThread", "TBB", "OpenMP") and n >= 1
    assert "VTK threads:" in diagnose.threads_line()
