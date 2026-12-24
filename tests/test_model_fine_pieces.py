"""2026-12-18 (the user: "always have the resolution at 2 Å as a default, obviously only render that where it's seen"):
a new model asks for 2 Å; a long model's whole surface is made only as fine as needed from afar, and the 2 Å surface is
made in pieces, only where the camera is close enough to see it."""
import numpy as np
import pytest

from tomoreveal import model_detail as D, models as M
from test_models import write_pdb


@pytest.fixture
def long_pdb(tmp_path):
    return write_pdb(str(tmp_path / "long.pdb"), chains=3, n=400)  # (600 Å along Z)


def test_new_models_ask_for_2_angstrom_and_far_away_stays_light(long_pdb, tmp_path):
    m = M.new_model(long_pdb)
    assert m["look"]["resolution"] == M.NEW_RESOLUTION == 2.0
    mf = M.read(long_pdb)
    assert M.far_resolution(mf, m["look"]) == M.RESOLUTION  # (600 Å long: from afar no finer than 8 Å)
    small = M.read(write_pdb(str(tmp_path / "small.pdb"), chains=2, n=40))
    assert M.far_resolution(small, m["look"]) == 2.0  # (a small model: 2 Å everywhere)
    assert M.far_resolution(mf, {"resolution": 12.0}) == 12.0 and M.wanted_resolution({}) == M.RESOLUTION  # (older models)


def test_pieces_are_made_only_where_the_camera_is_close(long_pdb):
    mf = M.read(long_pdb); look = {"resolution": 2.0}
    mid = np.median(mf.atoms, 0); d = np.array([0.0, -1.0, 0.0]); up = np.array([0.0, 0.0, 1.0])
    far = D.seen_tiles(mf, look, mid - 4000 * d, d, up, 30.0, None, 1080)
    assert far is None  # (seen whole from afar: the light surface is enough)
    res, tiles = D.seen_tiles(mf, look, mid - 60 * d, d, up, 30.0, None, 1080)
    assert res == 2.0 and 0 < len(tiles) < len(D._bins(mf, res)) / 2  # (only the pieces in view, near the camera)
    assert D.seen_tiles(mf, {"resolution": 8.0}, mid - 60 * d, d, up, 30.0, None, 1080) is None  # (8 Å set: no finer)
    assert D.seen_tiles(mf, {"resolution": 8.0}, mid - 60 * d, d, up, 30.0, None, 1080, fine=True)[0] == 2.0  # ("fine surface")
    lo0, _s, _k, side = D._lattice(mf, res)
    zs = [lo0[2] + (t[2] + 0.5) * side for t in tiles]
    assert max(abs(z - mid[2]) for z in zs) < 200  # (none at the far ends of the 600 Å model)
    whole = D.with_tiles(mf, look, res, tiles); lightm = M.drawn(mf, look)
    assert whole.n_cells > lightm.n_cells and set(np.unique(whole.point_data["chain"])) <= {0, 1, 2}
    # neighbouring pieces meet: their open edges lie on the piece faces, and the same points on both sides
    one = D.tile_mesh(mf, res, tiles[0])
    edges = one.extract_feature_edges(boundary_edges=True, feature_edges=False, manifold_edges=False, non_manifold_edges=False)
    if edges.n_points:
        p = (np.asarray(edges.points) - lo0) / side; frac = np.abs(p - np.rint(p))
        assert np.all(np.min(frac, axis=1) < 1e-3)


def test_a_large_model_is_evenly_fine(long_pdb, monkeypatch):
    """24 Dec 2026, a flagellum of 677 586 atoms: the nearest pieces were fine and the rest coarse, a patch on the model."""
    mf = M.read(long_pdb); look = {"resolution": 2.0}
    mid = np.median(mf.atoms, 0); d = np.array([0.0, -1.0, 0.0]); up = np.array([0.0, 0.0, 1.0])
    seen = lambda: D.seen_tiles(mf, look, mid - 500 * d, d, up, 60.0, None, 1080)
    res, tiles = seen(); n = len(tiles); assert res == 2.0 and n > 4
    monkeypatch.setattr(D, "MAX_TILES", int(n / 1.5)); res, tiles = seen()
    assert res == 2.5 and abs(len(tiles) - n) <= 0.2 * n  # (every piece in view, all a little coarser)
    monkeypatch.setattr(D, "MOST_TILES", 2); assert seen() is None


def test_a_turning_model_keeps_its_pieces(long_pdb):
    """24 Dec 2026: seen whole and turned, a few pieces crossed the limit in every frame and the surface was built again."""
    mf = M.read(long_pdb); look = {"resolution": 2.0}; mid = (mf.atoms.min(0) + mf.atoms.max(0)) / 2; up = np.array([0.0, 0.0, 1.0])
    size = float(np.linalg.norm(np.ptp(mf.atoms, 0))); sets = set()
    for a in np.radians(range(0, 360, 15)):
        d = np.array([np.cos(a), np.sin(a), 0.0]); sets.add(D.seen_tiles(mf, look, mid - 1.15 * size * d, d, up, 60.0, None, 1080))
    assert len(sets) == 1 and len(next(iter(sets))[1]) == len(D._bins(mf, 2.0))


def test_the_renderer_swaps_in_the_pieces_near_its_camera(demo, long_pdb, needs_3d):
    import tomoreveal as tr
    from tomoreveal import storyboard as sb
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; nz, ny, nx = ds.shape
    m = M.new_model(long_pdb); m["place"] = {"centre": [nx / 2, ny / 2, nz / 2], "rot": [1.0, 0, 0, 0]}
    st.set_models([m], ds.vox, log=lambda *a: None)
    k = ds.id_of(M.key_of(m)); far = ds.meshes[k]
    spec = tr.default_spec(ds); spec["models"] = [m]; spec["shots"] = [sb.new_part("overview", seconds=1.0)]
    st.ensure_renderer(); ren = st.ren
    ren.draw(sb.build_plan(spec, ds).frames[-1], spec, (320, 180))
    c = np.array([nx / 2, ny / 2, nz / 2])
    ren._cam_now = (c - [0, 6.0, 0], c, np.array([0, 0, 1.0]), 30.0, None); ren.size = (1920, 1080)
    t = ren._fine_tiles(k, ds.model_info[k][0], ds.model_info[k][1])
    assert t is not None and t[0] == 2.0
    ren.surface_async = True; ren.model_pending = {}
    assert ren._model_close(spec, k) is None and (k, "tiles") in ren.model_pending  # (the window: made in a thread)
    ren.surface_async = False
    near = ren._model_close(spec, k)
    assert near is not None and near.n_cells > far.n_cells
