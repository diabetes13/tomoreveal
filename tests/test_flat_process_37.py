"""PLAN-3.7 3.1 (R19): flat sheets are made in a helper process. Its death (killed, out of memory) never takes the
caller down, gives a plain message, and the next job works; a job can be cancelled; half size needs less."""
import os
import signal
import sys
import threading
import time

import numpy as np
import pytest

from tomoreveal import flat_membrane as fm
from tomoreveal import flat_process as fp


def sheet(shape=(40, 120, 120)):
    z, y, x = np.mgrid[0:shape[0], 0:shape[1], 0:shape[2]]
    return (np.abs(z - 20 - 6 * np.sin(x / 25.0)) < 1.5) & (y > 8) & (y < 112) & (x > 8) & (x < 112)


@pytest.fixture
def helper(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    h = fp.FlatHelper()
    yield h
    h.stop()


def test_same_sheet_as_in_this_process(helper):
    m = sheet(); here = fm.flat_surface(m, (0, 0, 0), m.shape, dict(gaps=3))
    there = helper.make(m, (0, 0, 0), m.shape, dict(gaps=3), 20, 1)
    assert there.n_cells == here.n_cells and np.allclose(there.points, here.points)
    assert float(there.field_data["thickness"][0]) == pytest.approx(float(here.field_data["thickness"][0]))
    assert not os.listdir(os.path.join(os.environ["TOMOREVEAL_DATA_DIR"], "tmp"))  # the mask file is gone


def test_a_killed_helper_leaves_the_caller_working(helper):
    if not hasattr(signal, "SIGKILL"):
        pytest.skip("needs SIGKILL (Linux, macOS)")
    m = sheet(); got = {}

    def run():
        try:
            helper.make(m, (0, 0, 0), m.shape, None, 20, 1, sleep=30)
        except fp.FlatFailed as exc:
            got["msg"] = str(exc)
    with fp.watch(name="membrane"):
        t = threading.Thread(target=run); t.start()
        for _ in range(100):
            if helper.proc is not None and helper.proc.is_alive():
                break
            time.sleep(0.1)
        time.sleep(1.0); os.kill(helper.proc.pid, signal.SIGKILL); t.join(30)
    assert "ran out of memory" in got.get("msg", "") or "stopped unexpectedly" in got.get("msg", "")
    first = helper.started
    assert helper.make(m, (0, 0, 0), m.shape, None, 20, 1) is not None and helper.started == first + 1  # a new helper


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="memory limits of a process: Linux only")
def test_a_small_memory_limit_fails_with_the_message(helper):
    m = sheet((60, 300, 300))
    with fp.watch(name="membrane"), pytest.raises(fp.FlatFailed, match="ran out of memory"):
        helper.make(m, (0, 0, 0), m.shape, None, 20, 1, limit=1_500_000_000)
    assert helper.make(sheet(), (0, 0, 0), (40, 120, 120), None, 20, 1) is not None


def test_cancel_ends_it_at_once(helper):
    m = sheet(); t0 = time.time(); flag = {"stop": False}
    threading.Timer(1.5, lambda: flag.update(stop=True)).start()
    with fp.watch(cancelled=lambda: flag["stop"], name="membrane"), pytest.raises(fp.Cancelled):
        helper.make(m, (0, 0, 0), m.shape, None, 20, 1, sleep=60)
    assert time.time() - t0 < 10 and helper.proc is None


def test_progress_and_half_size(helper):
    m = sheet(); seen = []
    with fp.watch(progress=seen.append):
        full = helper.make(m, (0, 0, 0), m.shape, None, 20, 1)
        half = helper.make(m, (0, 0, 0), m.shape, None, 20, 1, half=True)
    assert any("piece 1 of" in s for s in seen)
    assert half.n_cells < full.n_cells
    lo, hi = np.asarray(half.points).min(0), np.asarray(half.points).max(0)
    flo, fhi = np.asarray(full.points).min(0), np.asarray(full.points).max(0)
    assert np.allclose(lo, flo, atol=2.5) and np.allclose(hi, fhi, atol=2.5)  # drawn at full size
    assert fm.key(dict(half=True))[-1] == "half" and fm.key(None) == (3, 3.0, None)


def test_estimate_and_free_memory():
    assert fp.free_memory() is None or fp.free_memory() > 0
    assert fp.estimate((100, 100, 100), half=True) < fp.estimate((100, 100, 100))
    assert fp.too_big((10, 10, 10)) is None
    assert fp.too_big((4000, 4000, 4000)) is not None or fp.free_memory() is None


def test_merged_points_drop_the_unused_ones():
    import numpy as np
    from tomoreveal.flat_membrane import _merge_points
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1e-6], [5, 5, 5]], float)
    f = np.array([[0, 1, 2], [0, 3, 4]])  # the second face loses a corner (3 = 0): point 4 is no longer used
    v2, f2 = _merge_points(v, f)
    assert len(f2) == 1 and len(v2) == 3 and f2.max() == 2


def test_progress_runs_once(monkeypatch):
    assert "measuring piece 2 of 5" in fp.progress_text("field", 2, 5)
    assert "drawing piece 2 of 5" in fp.progress_text("surface", 2, 5)


def test_left_over_masks_are_removed(tmp_path):
    import os
    dead = tmp_path / "flat-mask-999999999-abcd1234.npy"; dead.write_bytes(b"x")
    mine = tmp_path / f"flat-mask-{os.getpid()}-abcd1234.npy"; mine.write_bytes(b"x")
    other = tmp_path / "notes.txt"; other.write_text("x")
    fp.clear_stale(str(tmp_path))
    assert not dead.exists() and mine.exists() and other.exists()


def test_the_helper_does_not_load_the_renderer():
    import subprocess
    import sys
    code = ("import sys, tomoreveal.flat_process, tomoreveal.flat_membrane; "
            "print(any(m in sys.modules for m in ('vtk', 'tomoreveal.render', 'tomoreveal.studio')))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False"


def test_flat_sheets_while_loading(demo, tmp_path, monkeypatch):
    """Review 2026-12-10: during a load, out of memory gives the usual surface; the job's Cancel stops the helper."""
    import time
    from tomoreveal import volumes
    from tomoreveal.studio import Studio
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "d"))
    st = Studio(headless=True); st.load([demo["tomogram"], demo["labels"]], log=lambda m: None, make_renderer=False)
    ds = st.ds; k = next(k for k, c in ds.classes.items() if c["name"] == "membrane"); key = ds.classes[k]["key"]
    ds.params.setdefault(key, {})["soften"] = volumes.FLAT; ds.meshes.pop(k, None)

    def oom(self, *a, **kw):
        raise fp.FlatFailed('The flat sheet for "membrane" could not be made: the computer ran out of memory.')
    monkeypatch.setattr(fp.FlatHelper, "make", oom)
    said = []; ds.build_meshes(said.append)
    assert k in ds.meshes and any("usual surface" in m for m in said)
    real = fp.helper  # (the real helper, slowed down)
    monkeypatch.undo(); monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "d"))
    slow = fp.FlatHelper.make
    monkeypatch.setattr(fp.FlatHelper, "make", lambda self, *a, **kw: slow(self, *a, **dict(kw, sleep=30)))
    ds.meshes.pop(k, None); t0 = time.time()

    def log(m):
        pass
    log.cancelled = lambda: time.time() - t0 > 1
    with pytest.raises(fp.Cancelled):
        ds.build_meshes(log)
    assert time.time() - t0 < 10 and real is fp.helper


def test_odd_mask_names_are_handled(tmp_path):
    """Review 2026-12-10 (A2): a huge number in a leftover's name stopped every flat sheet."""
    names = ["flat-mask-4194304999-a.npy", "flat-mask-0-a.npy", "flat-mask--5-a.npy", "flat-mask-x-a.npy"]
    for n in names:
        (tmp_path / n).write_bytes(b"x")
    fp.clear_stale(str(tmp_path))
    left = sorted(p.name for p in tmp_path.iterdir())
    assert "flat-mask-4194304999-a.npy" not in left and "flat-mask-0-a.npy" in left


def test_flat_stop_reasons():
    """Review 2026-12-10 (T2): only the user's Cancel puts Surface back; the first reason counts."""
    s = fp.FlatStop()
    assert not s.stopped("a")
    s.stop("a"); s.stop("b", "newer"); s.stop("b", "user")
    assert s.stopped("a") and not s.keeps_choice("a") and s.keeps_choice("b") and not s.stopped("c")
    s.stop(None, "movie")
    assert s.stopped("c") and s.keeps_choice("c") and not s.keeps_choice("a")
