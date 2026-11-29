"""The number of the voxels (new_version(), "data" of a structure) is in the surface key in memory only, never in the key
on disk: the same voxels read again, in a new session or after loading them again, find their surfaces on disk (round 3,
the colleague's question on _cache_key and surface_cache)."""
import numpy as np

import tomoreveal as tr
from tomoreveal import surface_cache


def test_the_same_voxels_with_a_new_number_come_from_disk(demo, tmp_path, monkeypatch):
    monkeypatch.setattr(surface_cache, "folder", lambda: str(tmp_path))  # nothing on disk to start with
    a = tr.Studio(headless=True); a.add_files([demo["tomogram"], demo["labels"]], log=lambda *x: None, make_renderer=False)
    assert a.ds.meshes and getattr(a.ds, "built", 0) >= len(a.ds.meshes) and list(tmp_path.glob("*.npz"))
    b = tr.Studio(headless=True); b.add_files([demo["tomogram"], demo["labels"]], log=lambda *x: None, make_renderer=False)
    for k in a.ds.meshes:
        assert a.ds.classes[k]["data"] != b.ds.classes[k]["data"]  # a new number for the same voxels ...
        assert a.ds._cache_key(k) != b.ds._cache_key(k)            # ... so the key in memory differs
    assert getattr(b.ds, "built", 0) == 0 and b.ds.disk_hits >= len(b.ds.meshes)  # and the one on disk does not
    for k, m in a.ds.meshes.items():
        assert np.allclose(m.points, b.ds.meshes[k].points)
