"""PLAN-3.7 Phase 2 (R26): quick speed fixes. MRC files are read without an extra copy, ordinary surfaces skip the
consistent-normals pass (same faces), VTK's filters run on all cores."""
import os
import subprocess
import sys

import numpy as np
import pytest

from tomoreveal.common import UserError
from tomoreveal.volumes import load_volume, surface, write_mrc


def test_mrc_read_once_and_read_only(tmp_path):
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


