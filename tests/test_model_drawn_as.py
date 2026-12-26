"""Fix set 5, batch 4 (P-01, P-15, P-11): a model drawn as a tube or balls stays one close up unless the user asks for
something else; changing "Draw as" makes the close-up again; the legend's chains have the colours of the part on screen."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import model_detail as D, models as M, parts, storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)


@pytest.fixture
def near(demo, tmp_path, needs_3d):
    """near(look, share, form, H) -> (mesh drawn, the model's own mesh): a long model filling `share` of the picture."""
    path = write_pdb(str(tmp_path / "long.pdb"), chains=3, n=400)  # (600 Å: from afar 8 Å, 2 Å where it is seen)
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; nz, ny, nx = ds.shape; c = np.array([nx / 2, ny / 2, nz / 2]); D._KEPT.clear()

    def draw(look, dist, form=None, H=1080):
        m = M.new_model(path); m["id"] = "same"; m["look"].update(look); m["place"] = {"centre": list(c), "rot": [1.0, 0, 0, 0]}
        st.set_models([m], ds.vox, log=lambda *a: None); st.ensure_renderer(); ren = st.ren; k = st.ds.id_of(M.key_of(m))
        spec = tr.default_spec(st.ds); spec["models"] = [m]; spec["shots"] = [sb.new_part("overview", seconds=1.0)]
        ren.draw(sb.build_plan(copy.deepcopy(spec), st.ds).frames[-1], spec, (320, 180))
        ren._cam_now = (c - [0, dist, 0], c, np.array([0, 0, 1.0]), 30.0, None); ren.size = (H * 16 // 9, H); ren.surface_async = False
        got = ren._model_close(spec, k, form)
        return (st.ds.meshes[k] if got is None else got), st.ds.meshes[k]
    return draw


CLOSE, MIDDLE, FAR = 40.0, 150.0, 2500.0  # voxels from the camera


def points(m):
    return {tuple(p) for p in np.round(np.asarray(m.points), 3).tolist()}


@pytest.mark.parametrize("draw", ["tube", "balls"])
@pytest.mark.parametrize("dist", [CLOSE, MIDDLE, FAR])
def test_as_from_afar_stays_a_tube_or_balls(near, draw, dist):
    got, far = near({"draw": draw}, dist); assert got is far


def test_a_surface_gets_its_fine_pieces_as_before(near):
    got, far = near({"draw": "surface"}, CLOSE); assert got is not far and got.n_cells > far.n_cells


@pytest.mark.parametrize("draw", ["tube", "balls"])
@pytest.mark.parametrize("form", [None, "surface"], ids=["the model's own", "a part's"])
def test_fine_surface_is_a_surface_all_over(near, draw, form):
    look = {"draw": draw} if form else {"draw": draw, "close": "surface"}
    got, far = near(look, CLOSE, form); assert got is not far
    assert len(points(got) & points(far)) < 0.01 * len(points(far))  # (no tube, no ball in it)
    surf, _ = near({"draw": "surface", "close": "surface"}, CLOSE, form); assert points(got) == points(surf)


def test_fine_surface_starts_at_the_share_set_whatever_the_size_of_the_movie(near):
    for dist, on in ((FAR, False), (CLOSE, True)):
        kinds = []
        for H in (720, 1080, 2160):
            got, far = near({"draw": "tube", "close": "surface", "close_at": 0.9}, dist, H=H); kinds.append(got is not far)
        assert kinds == [on] * 3
    # between them: fine pieces are wanted already, the share isn't reached yet
    got, far = near({"draw": "tube", "close": "surface", "close_at": 1.0}, 420.0, H=2160); assert got is far


def test_changing_draw_as_makes_the_close_up_again(near):
    own = {"chain_draw": {"A": "sticks"}}  # (a chain with its own form: the others as "Draw as" says)
    tube, _ = near({"draw": "tube", **own}, CLOSE); balls, _ = near({"draw": "balls", **own}, CLOSE); surf, _ = near({"draw": "surface", **own}, CLOSE)
    assert len({tube.n_points, balls.n_points, surf.n_points}) == 3
    again, _ = near({"draw": "tube", **own}, CLOSE); assert again.n_points == tube.n_points
    _, whole = near({"draw": "tube"}, FAR); chain = np.asarray(whole.point_data["chain"]); rest = {tuple(p) for p in np.round(np.asarray(whole.points)[chain > 0], 3).tolist()}
    assert rest <= points(tube)  # (the chains without a form of their own are the tube itself)


def test_the_kept_close_up_goes_by_draw_as_and_the_level(pdb):
    m = M.new_model(pdb); keys = set()
    for look in ({"draw": "surface"}, {"draw": "tube"}, {"draw": "surface", "contour": 1.0}, {"draw": "surface", "contour": 2.0}):
        q = copy.deepcopy(m); q["look"].update(look); keys.add(D.key_of(q, 10.0, "mix"))
    assert len(keys) == 4


def test_the_legend_has_the_colours_of_the_part_on_screen(studio_with_model):
    st, m = studio_with_model; key = M.key_of(m)
    m = copy.deepcopy(m); m["look"].update(colour="chain", legend_chains=True); st.set_models([m], st.ds.vox, log=lambda *a: None)
    st.ensure_renderer(); ren, k = st.ren, st.ds.id_of(key)
    spec = tr.default_spec(st.ds); spec["models"] = [m]
    a = sb.new_part("overview", motion="none", seconds=1.0); b = sb.new_part("overview", motion="none", seconds=1.0); c = sb.new_part("overview", motion="none", seconds=1.0)
    b["look"] = {"model_colours": {key: {"colour": "chain", "chains": ["B"]}}}; c["look"] = {"model_colours": {key: {"colour": "polymer"}}}
    for p in (b, c):
        p.update(transition_in={"kind": "dissolve"}, transition=0.5)
    spec["shots"] = [a, b, c]; frames = sb.build_plan(copy.deepcopy(spec), st.ds).frames
    A, B = M.CHAIN_COLOURS[:2]
    want = {a["id"]: [("chain A", A, 1.0), ("chain B", B, 1.0)], b["id"]: [("chain B", B, 1.0)], c["id"]: [("chains A, B", A, 1.0)]}
    seen = set()
    for f in frames[::3]:
        ren.draw(f, spec, (160, 90)); rows = ren._model_legend(spec, [("helices", "#ffffff", 1.0)], [k])
        assert rows in want.values()
        if f["phase"] == "main" and not f.get("lkfrom"):
            assert rows == want[f["part"]]; seen.add(f["part"])
        cols = (f.get("lk") or {}).get("model_colours") or {}  # (during a change too: as the chains are drawn)
        assert (rows == want[b["id"]]) == (cols.get(key) == {"colour": "chain", "chains": ["B"]})
    assert seen == set(want)
