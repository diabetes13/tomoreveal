"""2026-12-18 (the user: "after zooming into the segmentation and manipulation ... I will just do it in ChimeraX and add
that clip here"): Continue in ChimeraX… writes a ChimeraX command file that shows TomoReveal's picture (same camera,
models, structures, window size), so a movie recorded there starts on TomoReveal's picture."""
import copy
import os
import re

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import camera, chimerax as CX, models as M
from tomoreveal import storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

pytest.importorskip("gemmi")


def _camera_of(text):
    """(position, camera x, y, back) from the file's `view matrix camera` line."""
    nums = [float(v) for v in re.search(r"view matrix camera (\S+)", text).group(1).split(",")]
    R = np.array([nums[0:3], nums[4:7], nums[8:11]]); p = np.array([nums[3], nums[7], nums[11]])
    return p, R[:, 0], R[:, 1], R[:, 2]


def test_the_script_shows_the_same_picture(studio_with_model, tmp_path):
    st, m = studio_with_model; ds = st.ds
    spec = tr.default_spec(ds); spec["models"] = [m]; spec["output"]["size"] = [1280, 720]
    spec["shots"] = [sb.new_part("overview", seconds=1.0)]
    plan = sb.build_plan(copy.deepcopy(spec), ds); f = plan.frames[len(plan.frames) // 2]
    fr = sb.Framer(ds.shape, 1280 / 720, 30.0, False); cam = camera.pose_camera(fr, f["pose"])
    mem = next(k for k in ds.classes if ds.classes[k]["name"] == "membrane")
    path = CX.write(str(tmp_path / "cx"), spec, ds, f, cam, (1280, 720),
                    [("membrane", "#ff8800", 0.5, ds.meshes[mem]), ("membrane", "#00ff00", 1.0, ds.meshes[mem])])
    text = open(path, encoding="utf-8").read()
    assert "windowsize 1280 720" in text and f'open "{m["path"]}"' in text
    assert os.path.exists(tmp_path / "cx" / "membrane.stl") and os.path.exists(tmp_path / "cx" / "membrane_2.stl")
    assert "transparency #2 50" in text and "color #3 #00ff00" in text
    # ChimeraX's scene is the model file's own coordinates: the camera maps back to the grid camera
    p, x, y, back = _camera_of(text)
    mf = M.read(m["path"]); k = ds.id_of(M.key_of(m)); vox = ds.model_info[k][1] if k in ds.model_info else ds.vox
    G = CX.grid_to_model(mf, m["place"], vox); Gi = np.linalg.inv(G)
    pos, foc, up = cam[0], cam[1], cam[2]
    assert np.allclose(Gi[:3, :3] @ p + Gi[:3, 3], pos, atol=1e-3 * np.linalg.norm(pos - foc))
    d = (foc - pos) / np.linalg.norm(foc - pos)
    look = -(Gi[:3, :3] @ back); look /= np.linalg.norm(look)
    assert np.allclose(look, d, atol=1e-4)
    assert np.allclose([x @ y, x @ back, y @ back], 0, atol=1e-5) and np.allclose(np.cross(x, y), back, atol=1e-5)
    # the grid -> model map is models.from_grid
    q = np.array([30.0, 40.0, 12.0])
    assert np.allclose(G[:3, :3] @ q + G[:3, 3], M.from_grid(q[None], mf, m["place"], vox)[0], atol=1e-4)
    # ChimeraX's field of view is horizontal
    hfov = float(re.search(r"camera mono fieldOfView (\S+)", text).group(1))
    v = cam[3]
    assert hfov == pytest.approx(2 * np.degrees(np.arctan(np.tan(np.radians(v) / 2) * 16 / 9)), rel=1e-4) and hfov > v
    # the structure's surface sits where the grid puts it, in the model's coordinates
    import pyvista as pv
    stl = pv.read(str(tmp_path / "cx" / "membrane.stl"))
    a = np.asarray(ds.meshes[mem].points)[0]
    assert np.min(np.linalg.norm(np.asarray(stl.points) - (G[:3, :3] @ a + G[:3, 3]), axis=1)) < 1e-2


def test_without_a_model_the_scene_is_the_voxels_in_angstrom(demo, needs_3d, tmp_path):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds); spec["shots"] = [sb.new_part("overview", seconds=1.0)]
    spec["style"]["ortho"] = True
    plan = sb.build_plan(copy.deepcopy(spec), ds); f = plan.frames[0]
    fr = sb.Framer(ds.shape, 16 / 9, 30.0, True); cam = camera.pose_camera(fr, f["pose"])
    S, mods = CX.scene_of(spec, ds, f)
    assert not mods and np.allclose(S[:3, :3], np.eye(3) * ds.vox)
    text = open(CX.write(str(tmp_path / "cx"), spec, ds, f, cam, (1920, 1080), []), encoding="utf-8").read()
    width = float(re.search(r"camera ortho fieldWidth (\S+)", text).group(1))
    assert width == pytest.approx(2 * cam[4] * 16 / 9 * ds.vox, rel=1e-4)
    p, *_ = _camera_of(text)
    assert np.allclose(p, cam[0] * ds.vox, rtol=1e-4)
    assert "movie record size 1920,1080" in text and CX.CLIP in text


def test_the_menu_writes_the_files(window, tmp_path, monkeypatch):
    app, win, errs = window
    from tomoreveal import gui_chimerax as gcx
    monkeypatch.setattr(gcx, "ask_folder", lambda w, start: str(tmp_path))
    win.show_step(win.STEP_MOVIE); pump(app)
    pid = next(p["id"] for p in win.spec["shots"] if p["type"] not in ("card", "clip"))
    act = next(a for a in win.parts_panel.row_menu(pid).actions() if a.text() == "Continue in ChimeraX…")
    act.trigger()
    pump(app)
    name = (win.name_le.text().strip() or "movie")
    path = os.path.join(str(tmp_path), f"{name}_chimerax", CX.CXC)
    assert os.path.exists(path)
    text = open(path, encoding="utf-8").read()
    w, h = win.spec["output"]["size"]
    assert f"windowsize {w} {h}" in text and "view matrix camera" in text and ".stl" in text
    assert "ChimeraX" in win.msg_lbl.text() and win._chimerax_last == path
    # Cancel writes nothing
    monkeypatch.setattr(gcx, "ask_folder", lambda w, start: None)
    assert gcx.continue_in(win, pid) is None
    assert not errs, errs


def a_map(tmp_path):
    import mrcfile
    z, y, x = np.mgrid[:20, :20, :20]; p = str(tmp_path / "m.mrc")
    with mrcfile.new(p) as f:
        f.set_data(np.exp(-((z - 10) ** 2 + (y - 10) ** 2 + (x - 10) ** 2) / 30.0).astype(np.float32)); f.voxel_size = 4.0
    return p


def test_a_map_goes_to_chimerax_with_its_contour_and_colour(tmp_path):
    m = M.new_model(a_map(tmp_path)); m["look"]["contour"] = 0.25
    assert CX._form_commands(2, m, "#ff8800") == ["volume #2 style surface level 0.25 color #ff8800"]
    m["look"]["contour"] = None; got = CX._form_commands(1, m, None)
    assert got == [f"volume #1 style surface level {M.default_contour(M.read(m['path'])):.6g}"]
    os.remove(m["path"]); assert CX._form_commands(1, m, "#ff8800") == ["color #1 #ff8800"]
