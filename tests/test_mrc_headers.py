"""What an MRC header says about its numbers (24 Dec 2026): the order of the axes, unsigned bytes of older IMOD files and
voxels that are not the same size in every direction. All three were read without looking, so a volume came out turned, a
map mirrored, the grey values scrambled or the shapes squashed."""
import copy

import mrcfile
import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M
from fake_session import write_session
from test_size_and_flip_keep import job
from test_tidy_panels import window  # noqa: F401 (fixture)
from tomoreveal.volumes import equal_shape, equal_voxels, load_volume, read_volume, to_equal


def quiet(*a):
    pass


def picture(shape=(12, 20, 28)):
    """A volume with a different number in every voxel's neighbourhood: any turn, mirror or wrap is seen."""
    z, y, x = np.indices(shape)
    return (100 * z + 10 * y + x).astype(np.float32)


def write(path, zyx, vox=(10.0, 10.0, 10.0), order=(1, 2, 3)):
    """Write a volume (z, y, x) with its columns, rows and sections along the axes in `order` (1 = x, 2 = y, 3 = z)."""
    dim = {1: 2, 2: 1, 3: 0}  # which numpy axis of (z, y, x) an MRC axis is
    a = np.ascontiguousarray(np.transpose(zyx, [dim[order[2]], dim[order[1]], dim[order[0]]]))
    with mrcfile.new(path, overwrite=True) as m:
        m.set_data(a); h = m.header
        h.mapc, h.mapr, h.maps = order
        h.mx, h.my, h.mz = zyx.shape[::-1]
        h.cella = tuple(np.float32(n * v) for n, v in zip(zyx.shape[::-1], vox))
    return str(path)


@pytest.mark.parametrize("order", [(1, 2, 3), (3, 2, 1), (2, 1, 3), (1, 3, 2), (2, 3, 1), (3, 1, 2)])
def test_every_axis_order_reads_as_the_same_volume(tmp_path, order):
    a = picture(); p = write(tmp_path / "a.mrc", a, (10.0, 10.0, 10.0), order)
    got, vox = load_volume(p)
    assert np.array_equal(got, a) and vox == pytest.approx(10.0) and got.flags["C_CONTIGUOUS"]


@pytest.mark.parametrize("order", [(3, 2, 1), (2, 1, 3), (2, 3, 1)])
def test_a_map_model_is_not_mirrored(tmp_path, order):
    """Swapping two axes without looking makes the mirror image: the wrong hand."""
    a = picture(); p = write(tmp_path / "m.mrc", a, (1.0, 2.0, 3.0), order)
    with mrcfile.open(p, mode="r+") as m:  # the start of the columns, rows and sections, in the file's order
        start = {1: 5, 2: 6, 3: 7}
        m.header.nxstart, m.header.nystart, m.header.nzstart = (start[o] for o in order)
    arr, o, st = M.read(p).map
    assert np.array_equal(arr, a) and np.allclose(st, (1, 2, 3)) and np.allclose(o, (5, 12, 21))


def test_a_header_without_an_axis_order_is_read_as_before(tmp_path):
    a = picture(); p = write(tmp_path / "a.mrc", a)
    for bad in ((0, 0, 0), (1, 1, 3), (7, 2, 3)):
        with mrcfile.open(p, mode="r+") as m:
            m.header.mapc, m.header.mapr, m.header.maps = bad
        assert np.array_equal(load_volume(p)[0], a)


def imod_bytes(path, u, flags, stamp=1146047817, big=False):
    with mrcfile.new(path, overwrite=True) as m:
        m.set_data(u.view(np.int8)); m.voxel_size = 10.0
    raw = bytearray(open(path, "rb").read()); order = "big" if big else "little"
    if big:  # the same file from a big-endian computer
        head = np.frombuffer(bytes(raw[:1024]), "<i4")
        words = head.astype(">i4").tobytes(); raw[:208] = words[:208]; raw[212:216] = b"\x11\x11\x00\x00"; raw[216:220] = words[216:220]
    raw[152:156] = int(stamp).to_bytes(4, order); raw[156:160] = int(flags).to_bytes(4, order)
    open(path, "wb").write(bytes(raw)); return str(path)


@pytest.mark.parametrize("big", [False, True])
def test_unsigned_bytes_of_older_imod_files(tmp_path, big):
    u = (picture() % 256).astype(np.uint8); s = u.view(np.int8)
    assert np.array_equal(load_volume(imod_bytes(tmp_path / "old.mrc", u, 0, big=big))[0], u)         # no flag: 0 to 255
    assert np.array_equal(load_volume(imod_bytes(tmp_path / "new.mrc", u, 1, big=big))[0], s)         # flag 1: signed
    assert np.array_equal(load_volume(imod_bytes(tmp_path / "other.mrc", u, 0, stamp=0, big=big))[0], s)  # not IMOD: the standard
    assert np.array_equal(M.read(imod_bytes(tmp_path / "map.mrc", u, 0, big=big)).map[0], u)


# ---- voxels that are not the same size in every direction --------------------------------------------------------------
def test_which_sizes_count_as_unequal():
    assert equal_voxels(None) is None and equal_voxels((10, 10, 10)) is None
    assert equal_voxels((10.0, 10.0, 10.05)) is None          # rounding in the header
    assert equal_voxels((10, 10, 30)) == (3.0, 1.0, 1.0)      # (z, y, x): how much each direction is drawn out
    assert equal_voxels((20, 10, 10)) == (1.0, 1.0, 2.0)
    assert equal_voxels((10, 10, 4000)) is None               # not a voxel size: a header that is wrong
    assert equal_shape((10, 20, 30), (3.0, 1.0, 1.0)) == (30, 20, 30)


def test_drawn_out_volume_keeps_its_places_and_its_labels():
    z = np.arange(10, dtype=np.float32)[:, None, None] * np.ones((1, 4, 5), np.float32)
    out = to_equal(z, (3.0, 1.0, 1.0), smooth=True)
    assert out.shape == (30, 4, 5) and out.dtype == np.float32
    want = np.clip((np.arange(30) + 0.5) / 3 - 0.5, 0, 9)     # the middle of each new voxel, in the old numbers
    assert np.allclose(out[:, 0, 0], want, atol=1e-5)
    lab = np.zeros((10, 4, 5), np.uint8); lab[2] = 7; lab[3] = 200
    got = to_equal(lab, (3.0, 1.0, 1.0), smooth=False)
    assert set(np.unique(got)) == {0, 7, 200} and (got[6:9] == 7).all() and (got[9:12] == 200).all()
    i8 = np.full((4, 4, 4), -100, np.int8); i8[2:] = 100
    assert to_equal(i8, (1.5, 1.0, 1.0), smooth=True).dtype == np.int8


def ball_files(tmp_path, vox=(10.0, 10.0, 30.0)):
    """A ball of 150 Å radius in 10 x 10 x 30 Å voxels: a tomogram and its labels (without a voxel size of their own)."""
    shape = (20, 60, 60); z, y, x = np.indices(shape)
    r = np.sqrt(((x - 29.5) * 10) ** 2 + ((y - 29.5) * 10) ** 2 + ((z - 9.5) * 30) ** 2)
    rng = np.random.default_rng(0)
    t = write(tmp_path / "tomo.mrc", ((r > 150) * 50 + rng.normal(0, 5, shape)).astype(np.float32), vox)
    lab = str(tmp_path / "labels.mrc")
    with mrcfile.new(lab) as m:
        m.set_data((r <= 150).astype(np.int8))
    return t, lab


def test_a_ball_in_flat_voxels_is_a_ball(tmp_path):
    t, lab = ball_files(tmp_path); st = tr.Studio(headless=True)
    info = st.add_files([t, lab], log=quiet, make_renderer=False)
    assert info["dims"] == [60, 60, 60] and info["voxel"] == pytest.approx(10.0)
    assert "10 × 10 × 30 Å" in info["shape_note"]
    k = next(k for k, c in st.ds.classes.items() if not c["background"])
    lo, hi = np.array(st.ds.meshes[k].bounds).reshape(3, 2).T; size = hi - lo
    assert size.max() - size.min() <= 3.0 and abs(size.mean() - 30) < 2.5, size
    assert np.allclose((lo + hi) / 2, 29.5, atol=0.6)


def test_smaller_and_flipped_with_flat_voxels(tmp_path):
    t, lab = ball_files(tmp_path); st = tr.Studio(headless=True)
    st.add_files([t, lab], log=quiet, make_renderer=False)
    info = st.set_bin(2, log=quiet, make_renderer=False)
    assert info["dims"] == [30, 30, 30] and info["voxel"] == pytest.approx(20.0)
    info = st.set_flip(("z",), log=quiet, make_renderer=False)
    assert info["dims"] == [30, 30, 30] and st.has_segmentation


def test_the_header_can_be_ignored(tmp_path):
    t, lab = ball_files(tmp_path); st = tr.Studio(headless=True)
    st.add_files([t, lab], log=quiet, make_renderer=False)
    info = st.set_as_stored(True, log=quiet, make_renderer=False)
    assert info["dims"] == [60, 60, 20] and info["as_stored"] and "10 × 10 × 30 Å" in info["shape_note"]
    info = st.set_as_stored(False, log=quiet, make_renderer=False)
    assert info["dims"] == [60, 60, 60] and not info["as_stored"]


def test_labels_alone_in_flat_voxels(tmp_path):
    _t, lab = ball_files(tmp_path)
    with mrcfile.open(lab, mode="r+") as m:
        m.voxel_size = (10.0, 10.0, 30.0)
    st = tr.Studio(headless=True); info = st.add_files([lab], log=quiet, make_renderer=False)
    assert info["dims"] == [60, 60, 60] and info["voxel"] == pytest.approx(10.0)


def test_ordinary_files_are_not_touched(demo):
    a, vox, sizes = read_volume(demo["tomogram"])
    st = tr.Studio(headless=True); info = st.add_files([demo["tomogram"]], log=quiet, make_renderer=False)
    assert equal_voxels(sizes) is None and st.stretch is None and info["shape_note"] == "" and not info["unequal"]
    assert info["dims"] == list(a.shape[::-1]) and np.shares_memory(st.ds.tomo, next(iter(st.tomo_files.values()))["arr"])


def test_projects(tmp_path):
    """A project keeps how its data were shown; one made before this keeps its places (as stored, with a note)."""
    from tomoreveal import project as P
    t, lab = ball_files(tmp_path); st = tr.Studio(headless=True)
    info = st.add_files([t, lab], log=quiet, make_renderer=False); spec = copy.deepcopy(info["spec"])
    assert spec["equal_voxels"] == [3.0, 1.0, 1.0] and "equal_voxels" in P.requires_of(spec)
    data = P.make_project(P.source_state(st), spec)
    old = copy.deepcopy(data); old["spec"].pop("equal_voxels")
    for d, dims in ((data, [60, 60, 60]), (old, [60, 60, 20])):
        st2 = tr.Studio(headless=True)
        assert P.load_into(st2, d, P.resolve_sources(d, str(tmp_path)), quiet)["dims"] == dims


def test_a_session_with_flat_voxels(tmp_path, monkeypatch):
    lab = np.zeros((6, 24, 24), int); lab[2:4, 6:12, 6:12] = 1
    p = str(tmp_path / "s.ORSSession"); write_session(p, dims=(24, 24, 6), labels=lab, names=("Box",), colors=(255,), visible=(1,),
                                                      image=np.random.default_rng(0).normal(size=(6, 24, 24)).astype(np.float32), spacing=(1, 1, 3))
    st = tr.Studio(headless=True); info = st.add_files([p], log=quiet, make_renderer=False)
    assert info["dims"] == [24, 24, 18] and info["voxel"] == pytest.approx(10.0) and "10 × 10 × 30 Å" in info["shape_note"]
    out = tmp_path / "out"
    from tomoreveal import cli
    monkeypatch.setattr("sys.argv", ["tomoreveal", "extract", p, "-o", str(out)]); cli.main()
    with mrcfile.open(out / "labels.mrc") as m:  # written with the sizes the session has
        assert [round(float(v), 3) for v in m.voxel_size.tolist()] == [10.0, 10.0, 30.0]


def test_the_window_says_so_and_can_switch(window, tmp_path):
    """The note, the box in the Data step's settings, half size, and the settings that follow."""
    app, win, errs = window; t, lab = ball_files(tmp_path); box = win.data.cubes_cb
    assert box.isHidden() and win.data.shape_lbl.isHidden()
    for key in [s["key"] for s in win.st.seg_sources] + ["file:" + p for p in win.st.tomo_files]:
        job(app, win, lambda key=key: win.data.run(lambda log: win.st.remove_source(key, log=log, make_renderer=False)))
    job(app, win, lambda: win.data.add_files([t, lab]))
    assert win.info["dims"] == [60, 60, 60] and win.spec["equal_voxels"] == [3.0, 1.0, 1.0]
    assert not box.isHidden() and not box.isChecked() and "true shapes" in win.data.shape_lbl.text() and box.toolTip()
    job(app, win, lambda: win.bin_volume(2)); assert win.info["dims"] == [30, 30, 30]
    job(app, win, lambda: win.bin_volume(1)); assert win.info["dims"] == [60, 60, 60]
    job(app, win, box.click)
    assert win.info["dims"] == [60, 60, 20] and "equal_voxels" not in win.spec and box.isChecked() and not box.isHidden()
    job(app, win, box.click)
    assert win.info["dims"] == [60, 60, 60] and win.spec["equal_voxels"] == [3.0, 1.0, 1.0] and not errs


def test_the_shape_changes_without_closing_the_renderer_in_the_worker(window, tmp_path, monkeypatch):
    """26 Dec 2026: "Treat the voxels as cubes" closed the 3D window in the worker thread. Its drawing context was still in
    use on the window's thread, and about one run in ten of the test above ended in a segmentation fault."""
    import threading
    from tomoreveal.render import Renderer
    app, win, errs = window; t, lab = ball_files(tmp_path)
    for key in [s["key"] for s in win.st.seg_sources] + ["file:" + p for p in win.st.tomo_files]:
        job(app, win, lambda key=key: win.data.run(lambda log: win.st.remove_source(key, log=log, make_renderer=False)))
    job(app, win, lambda: win.data.add_files([t, lab])); closed, draws = [], []; close, draw = Renderer.close, Renderer.draw
    monkeypatch.setattr(Renderer, "close", lambda self: (closed.append(threading.current_thread() is threading.main_thread()), close(self))[1])
    monkeypatch.setattr(Renderer, "draw", lambda self, *a, **k: (draws.append(win.busy), draw(self, *a, **k))[1])
    for shape in ((20, 60, 60), (60, 60, 60)):
        old = win.st.ren; job(app, win, win.data.cubes_cb.click)
        assert win.st.ren is not old and win.st.ren.shape == shape  # made again, for the new shape
    assert closed == [True, True] and draws and not any(draws) and not errs


def test_the_methods_text_says_so(tmp_path):
    from tomoreveal import methods
    t, lab = ball_files(tmp_path); st = tr.Studio(headless=True); info = st.add_files([t, lab], log=quiet, make_renderer=False)
    assert "60 × 60 × 60 voxels, 10.0 Å per voxel, interpolated from voxels of 10 × 10 × 30 Å" in methods.paragraph(info["spec"], st.ds)


def test_a_tilt_series_is_not_enlarged(tmp_path):
    """IMOD's tilt series keep the size in z of the pictures before binning: 13.6 x 13.6 x 3.4 Å for 35 pictures. Taken as
    voxels, the pictures would be enlarged 4 times in x and y."""
    t, lab = ball_files(tmp_path, vox=(13.6, 13.6, 3.4)); st = tr.Studio(headless=True)
    info = st.add_files([t, lab], log=quiet, make_renderer=False)
    assert info["dims"] == [60, 60, 20] and info["as_stored"] and info["unequal"] and "tilt series" in info["shape_note"]
    assert info["voxel"] == pytest.approx(13.6, abs=1e-3)
    info = st.set_as_stored(False, log=quiet, make_renderer=False)
    assert info["dims"] == [240, 240, 20] and not info["as_stored"] and info["voxel"] == pytest.approx(3.4, abs=1e-3)
    info = st.set_as_stored(True, log=quiet, make_renderer=False)
    assert info["dims"] == [60, 60, 20] and "tilt series" not in info["shape_note"]
