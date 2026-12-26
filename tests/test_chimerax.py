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
    monkeypatch.setattr(gcx, "ask", _ask(tmp_path, []))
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
    assert f"windowsize {w} {h}" in text and "view matrix camera" in text
    assert "ChimeraX" in win.msg_lbl.text() and win._chimerax_last == path
    # Cancel writes nothing
    monkeypatch.setattr(gcx, "ask", lambda w, has, start: None)
    assert gcx.continue_in(win, pid) is None
    assert not errs, errs


# ---- 2026-12-23, the user: "the continue in chimera bit has to be made better, refined"

def _ask(tmp_path, seen, **kw):
    def ask(win, has, start):
        seen.append(has)
        return dict(dict(models=has["models"], structures=has["shown"], cut=has["shown"], slice=has["slice"],
                         folder=str(tmp_path), program=None), **kw)
    return ask


def _at(win, part, phase="main", u=0.5):
    idx = [i for i, f in enumerate(win.editor.plan.frames) if f.get("part") == part["id"] and f.get("phase") == phase]
    i = idx[int(u * (len(idx) - 1))]; win.timeline.set_frame(i); win.frame = i
    return i


def test_a_model_not_placed_yet_is_looked_at(studio_with_model):
    st, m = studio_with_model; ds = st.ds
    spec = tr.default_spec(ds); m = dict(m, place=None); spec["models"] = [m]
    S, mods = CX.scene_of(spec, ds, {"k": 0, "e": 0.0, "others": "keep", "target": None})
    mid = np.array([(n - 1) / 2 for n in ds.shape[::-1]])
    assert np.allclose(S[:3, :3] @ mid + S[:3, 3], M.read(m["path"]).centre(), atol=1e-3)  # (the camera looked elsewhere)


def test_the_scene_is_the_picture(window, pdb, tmp_path, monkeypatch):
    """The model in its close-up form, the others see-through, the look's outlines; a slide brings its slice only."""
    from test_model_box_drag_and_zoom import _model_window, _wait
    from tomoreveal import gui_chimerax as gcx
    app, win, errs = window; seen = []
    mid, key = _model_window(app, win, pdb, monkeypatch); win.editor.zoom_to_model(mid); _wait(app, win)
    monkeypatch.setattr(gcx, "ask", _ask(tmp_path, seen))
    z = next(p for p in win.spec["shots"] if p.get("swap")); _at(win, z, u=1.0)
    text = open(gcx.continue_in(win), encoding="utf-8").read()
    assert seen[-1]["models"] and seen[-1]["shown"] and not seen[-1]["slice"]
    assert "cartoon #1" in text and "surface #1" not in text  # (the zoom shows a cartoon; a surface was opened)
    assert "transparency #2 88" in text and "graphics silhouettes true" in text and "view name tomoreveal" in text
    s = next(p for p in win.spec["shots"] if p["type"] == "slide"); _at(win, s, u=0.3)
    text = open(gcx.continue_in(win), encoding="utf-8").read()
    assert seen[-1]["slice"] and seen[-1]["structures"] and not seen[-1]["shown"]
    assert ".stl" not in text and "style image" in text
    import mrcfile
    with mrcfile.open(os.path.join(os.path.dirname(win._chimerax_last), CX.SLICE)) as f:
        assert f.data.shape[1:] == win.st.ds.shape[1:]
    assert not errs, errs


def test_a_clip_box_cuts_the_structures(window, tmp_path, monkeypatch):
    from tomoreveal import gui_chimerax as gcx
    app, win, errs = window
    nz, ny, nx = win.st.ds.shape
    win.spec["clip"] = {"x": [0, nx // 2]}; win.editor.commit(); pump(app)
    from tomoreveal.storyboard import clip_box
    hi = float(clip_box(win.spec, win.st.ds.shape)[1][0]); assert hi < nx - 1
    f = win.editor.plan.frames[_at(win, next(p for p in win.spec["shots"] if p["type"] == "overview"))]
    gcx.drawn(win, f)
    cut, whole = (gcx.structures_in(win, f, cut=c) for c in (True, False))
    assert cut and max(np.asarray(x[3].points)[:, 0].max() for x in cut) <= hi + 1.0
    assert max(np.asarray(x[3].points)[:, 0].max() for x in whole) > hi + 5
    assert not errs, errs


def test_the_clip_comes_back(window, tmp_path, monkeypatch):
    from tomoreveal import gui_chimerax as gcx
    app, win, errs = window; ran = []
    monkeypatch.setattr(gcx, "launch", lambda exe, path: ran.append((exe, path)) or True)
    monkeypatch.setattr(gcx, "ask", _ask(tmp_path, [], program="/usr/bin/chimerax"))
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview"); _at(win, ov)
    path = gcx.continue_in(win); assert ran == [("/usr/bin/chimerax", path)]
    clip = win._chimerax_clip["path"]; text = open(path, encoding="utf-8").read()
    assert os.path.basename(clip) in text and "movie record size" in text and "movie encode" in text
    gcx.look(win); assert "ready" not in win.msg_lbl.text()
    import imageio
    w = imageio.get_writer(clip, fps=30, codec="libx264", macro_block_size=2)
    for i in range(20):
        w.append_data(np.full((64, 96, 3), i * 10, np.uint8))
    w.close()
    gcx.look(win); assert "ready" not in win.msg_lbl.text()  # (seen once: it may still grow)
    gcx.look(win); assert "ready" in win.msg_lbl.text()
    win.snack._act(); pump(app)
    ids = [p["type"] for p in win.spec["shots"]]; i = [p["id"] for p in win.spec["shots"]].index(ov["id"])
    assert ids[i + 1] == "clip" and win.spec["shots"][i + 1]["path"] == clip
    gcx.continue_in(win, ov["id"]); assert win._chimerax_clip["path"] != clip  # (a clip in the movie is never written over)
    win._chimerax_timer.stop(); assert not errs, errs


def test_chains_keep_tomoreveals_colours():
    class F:
        chains = ["A", "B", "C"]; entity = [0, 0, 1]
    m = {"kind": "atoms", "look": {"colour": "chain", "chains": ["A"], "others": "hide"}}
    got = CX._form_commands(1, m, "#112233", F, "cartoon", None, ["C"])
    assert "color #1/B %s target acs" % M.CHAIN_COLOURS[1] in got and "hide #1/B,C atoms,cartoons,surfaces" in got
    assert got[-1] == "hide #1/C atoms,cartoons,surfaces"
    got = CX._form_commands(1, dict(m, look={"colour": "polymer"}), None, F, "sticks")
    assert "color #1/A,B %s target acs" % M.CHAIN_COLOURS[0] in got and "style #1 stick" in got
    assert CX._chain_spec(["a b"]) == ""


def test_folders_with_quotes_in_their_names():
    """As ChimeraX 1.10 reads them: open takes a path as it is, a button's command is read with escapes."""
    assert CX._quote("/a/two of cats' movies/x.stl") == "\"/a/two of cats' movies/x.stl\""
    got = CX.panel_commands((640, 360), "/a/two of cats' movies/c.mp4", 30)[-1]
    assert "encode \\x22/a/two of cats' movies/c.mp4\\x22 format" in got and got.count('"') == 6


def a_map(tmp_path):
    import mrcfile
    z, y, x = np.mgrid[:20, :20, :20]; p = str(tmp_path / "m.mrc")
    with mrcfile.new(p) as f:
        f.set_data(np.exp(-((z - 10) ** 2 + (y - 10) ** 2 + (x - 10) ** 2) / 30.0).astype(np.float32)); f.voxel_size = 4.0
    return p


def test_a_map_goes_to_chimerax_with_its_contour_and_colour(tmp_path):
    m = M.new_model(a_map(tmp_path)); m["look"]["contour"] = 0.25
    assert CX._form_commands(2, m, "#ff8800") == ["volume #2 style surface step 1 level 0.25 color #ff8800"]
    m["look"]["contour"] = None; mf = M.read(m["path"]); got = CX._form_commands(1, m, None, mf)
    assert got == [f"volume #1 style surface step 1 level {M.default_contour(mf):.6g}"]
