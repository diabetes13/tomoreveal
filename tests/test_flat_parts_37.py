"""PLAN-3.7 1.2 (R10): a structure set to flat sheet is drawn flat in every part: parts with their own smoothing,
close-ups of the whole structure and of single objects, see-through close-ups and close-up cuts, and a project
opened again without the window."""
import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import project as pj
from tomoreveal import storyboard as sb
from tomoreveal.volumes import FLAT

SIZE = (320, 180)
FLAT_SETTINGS = [3, 3.0, None]


@pytest.fixture(scope="module")
def flat(demo, needs_3d, tmp_path_factory):
    """A Studio of its own (the membrane is changed), the membrane (two wavy sheets) set to flat sheet."""
    import os
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", str(tmp_path_factory.mktemp("data")))
    st = tr.Studio(headless=True)
    st.load([demo["tomogram"], demo["labels"]], log=lambda *a: None)
    ds = st.ds; k = ds.id_of(ds.key_of(1)); key = ds.key_of(k)
    ds.set_params(k, soften=FLAT, flat=FLAT_SETTINGS)
    spec = tr.default_spec(ds); spec["style"].update(legend=False, slice_label=False)
    spec["classes"][key].update(soften=FLAT, flat=FLAT_SETTINGS)
    assert "thickness" in ds.meshes[k].field_data
    return st, k, key, spec


def is_flat(m):
    return m is not None and "thickness" in m.field_data


def frame_of(spec, ds, part, u=0.5):
    plan = sb.build_plan(spec, ds); start, count = sb.main_range(plan, part["id"])
    return plan.frames[start + int((count - 1) * u)]


def overview(**kw):
    return sb.new_part("overview", motion="none", seconds=1, **kw)


def test_part_with_its_own_smoothing_keeps_the_flat_sheet(flat):
    st, k, key, spec0 = flat; ren = st.ren
    a = overview(); a["look"] = {"soften": 2}; b = overview()
    spec = dict(spec0, shots=[a, b])
    ren.draw(frame_of(spec, st.ds, a), spec, SIZE)
    assert ren.mesh_of(k) is st.ds.meshes[k] and is_flat(ren.mesh_of(k))           # (a)
    ren.draw(frame_of(spec, st.ds, b), spec, SIZE)
    assert ren.mesh_of(k) is st.ds.meshes[k] and is_flat(ren.mesh_of(k))           # (d) the part after it


def test_closeup_of_the_whole_structure(flat):
    st, k, key, spec0 = flat; ren = st.ren
    f = sb.focus_shot({"class": key}, "membrane"); spec = dict(spec0, shots=[f])
    ren.draw(frame_of(spec, st.ds, f), spec, SIZE)
    assert is_flat(ren.mesh_of(k)) and ren.actors[k].GetVisibility()               # (b)


def test_closeup_of_one_object_is_cut_out_of_the_sheet(flat):
    st, k, key, spec0 = flat; ren = st.ren; ds = st.ds
    f = sb.focus_shot({"class": key, "component": 1}, "one membrane"); spec = dict(spec0, shots=[f])
    ren.draw(frame_of(spec, ds, f, 0.9), spec, SIZE)
    act = ren.comp_actors[(k, 1)]; piece = act._shown_mesh
    assert act.GetVisibility() and is_flat(piece) and not act._plain                # (c)
    sheet = np.asarray(ds.meshes[k].points); P = np.asarray(piece.points)
    from scipy.spatial import cKDTree
    d, _ = cKDTree(sheet).query(P)
    assert np.median(d) < 1e-3  # the piece lies on the sheet (the closed cut edges add a few new points)
    other = ds.flat_piece(k, (2,))
    assert other is not None and not np.allclose(np.asarray(other.points).mean(0), P.mean(0), atol=5)  # the other membrane


def test_see_through_closeup_and_its_rest(flat):
    st, k, key, spec0 = flat; ren = st.ren; ds = st.ds
    f = sb.focus_shot({"class": key, "component": 1}, "one membrane"); f["look"] = {"membranes": "glass"}
    spec = dict(spec0, shots=[f])
    ren.draw(frame_of(spec, ds, f, 0.9), spec, SIZE)
    act = ren.actors[k]
    assert act._rest and is_flat(act._shown_mesh)                                  # (e) the sheet without the object
    item = ds.flat_piece(k, (1,)); rest = act._shown_mesh
    assert rest.n_cells < ds.meshes[k].n_cells and rest.n_cells + item.n_cells >= ds.meshes[k].n_cells * 0.9


def test_closeup_cut_of_one_object_has_a_cap(flat):
    st, k, key, spec0 = flat; ren = st.ren; ds = st.ds
    piece = ds.flat_piece(k, (1,)); c = np.asarray(piece.points).mean(0)
    body, cap = ren._clipped(k, 1, (1.0, 0.0, 0.0), c)
    assert body is not None and body.n_cells > 0
    assert cap is not None and cap.n_cells > 0                                     # (g) a closed cap on the cut face


def test_window_draws_the_plain_object_until_the_piece_is_ready(flat):
    st, k, key, spec0 = flat; ren = st.ren; ds = st.ds
    ds._piece_cache.clear()
    f = sb.focus_shot({"class": key, "component": 2}, "the other membrane"); spec = dict(spec0, shots=[f])
    fr = frame_of(spec, ds, f, 0.9)
    ren.show(fr, spec, SIZE)  # for the screen: nothing slow on the main thread
    assert ren.comp_actors[(k, 2)]._plain and (k, (2,), "item", None) in ren.pieces_pending
    for kk, cids, kind, lvl in sorted(ren.pieces_pending, key=str):  # what the window's worker does
        ds.flat_piece(kk, cids, kind, lvl)
    ren.pieces_pending = set()
    ren.show(fr, spec, SIZE)
    assert not ren.comp_actors[(k, 2)]._plain and is_flat(ren.comp_actors[(k, 2)]._shown_mesh)


def test_project_opened_without_the_window_keeps_the_flat_settings(flat, tmp_path):
    st, k, key, spec0 = flat
    data = pj.make_project(pj.source_state(st), spec0)
    path = str(tmp_path / "flat.tomoreveal"); pj.write_atomic(path, data)
    again = pj.read_project(path)
    st2 = tr.Studio(headless=True)
    pj.load_into(st2, again, pj.resolve_sources(again), log=lambda *a: None)
    k2 = st2.ds.id_of(key)
    assert st2.ds.param(k2, "soften") == FLAT and tuple(st2.ds.param(k2, "flat")) == tuple(st.ds.param(k, "flat"))  # (f)
