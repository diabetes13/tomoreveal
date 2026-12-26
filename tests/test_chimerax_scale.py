"""Plan fix3, P-04 and P-14: ChimeraX gets the voxel size the user typed, and an unplaced model where it is drawn."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import chimerax as CX, models as M, storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


def scene(demo, tmp_path, **more):
    """(settings, volume, a frame): a box model that nothing placed, one that follows it, and one that is placed."""
    import pyvista as pv
    p = str(tmp_path / "box.stl"); pv.Cube(x_length=300, y_length=200, z_length=100, center=(40, 5, -70)).triangulate().subdivide(2).save(p)
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    s = tr.default_spec(st.ds); s.update(more); a, b, c = (M.new_model(p, n) for n in ("free", "follower", "placed"))
    b["follow"] = a["id"]; c["place"] = dict(centre=[30.0, 40.0, 12.0], rot=[0.8, 0.6, 0.0, 0.0]); s["models"] = [a, b, c]
    from tomoreveal.overlays import voxel_size
    st.set_models(s["models"], voxel_size(s, st.ds), log=lambda *a: None, make_renderer=False)
    s["shots"] = [sb.new_part("overview", motion="none", seconds=1.0)]; return s, st.ds, sb.build_plan(copy.deepcopy(s), st.ds).frames[3]


@pytest.mark.parametrize("typed", [None, 0.8])
def test_models_go_where_they_are_drawn(demo, tmp_path, typed):
    s, ds, f = scene(demo, tmp_path, **({"data": {"voxel_size_nm": typed}} if typed else {}))
    S, mods = CX.scene_of(s, ds, f); assert [m["name"] for m, *_ in mods] == ["free", "follower", "placed"]
    vox = typed * 10 if typed else ds.vox; assert np.linalg.norm(S[:3, 0]) == pytest.approx(vox)
    for m, mf, T, key in mods:
        P = np.asarray(ds.meshes[ds.id_of(key)].points, float); q = CX._apply(np.linalg.inv(T) @ S, P)  # grid -> the model file's own Å
        lo, hi = np.asarray(mf.mesh.bounds).reshape(3, 2).T
        assert np.allclose(q.min(0), lo, atol=0.5) and np.allclose(q.max(0), hi, atol=0.5), m["name"]


def test_structures_alone_get_the_typed_size(demo, tmp_path):
    s, ds, f = scene(demo, tmp_path, data={"voxel_size_nm": 0.8}); s["models"] = []
    assert np.allclose(np.diag(CX.scene_of(s, ds, f)[0])[:3], 8.0)
    s["bin"] = 2; assert np.allclose(np.diag(CX.scene_of(s, ds, f)[0])[:3], 16.0)  # shown at half size


def test_no_voxel_size_is_asked_for_before_the_folder(window, monkeypatch, tmp_path):
    from tomoreveal import gui_chimerax as gcx
    app, win, errs = window; said, asked = [], []; monkeypatch.setattr(win, "say", lambda t, *a, **k: said.append(t))
    monkeypatch.setattr(gcx, "ask", lambda w, has, start: (asked.append(1), dict(folder=str(tmp_path)))[1])
    monkeypatch.setattr(win.st.ds, "vox", None); pump(app)
    assert gcx.continue_in(win) is None and said[-1] == "Type the voxel size in the Data step first." and not asked
    win.spec.setdefault("data", {})["voxel_size_nm"] = 0.8
    assert gcx.continue_in(win) and asked and not errs
