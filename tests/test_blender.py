"""2026-12-24 (the user: "make it blender compatible, where you can take the movie and import into blender and the other
way round"): the movie as a Blender scene, and movies, cameras and objects back. Blender itself is not used: the script
runs in a stand-in (fake_bpy.py)."""
import copy
import json
import math
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import blender as BL, blender_script as BS, camera, look as lk, models as M, parts as P, storyboard as sb
import fake_bpy
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


@pytest.fixture
def made(demo, needs_3d, tmp_path):
    st = tr.Studio(headless=True); st.load([demo["tomogram"], demo["labels"]], log=lambda *a: None); ds = st.ds; s = tr.default_spec(ds)
    lk.apply_look(s, "soft"); s["output"].update(size=[480, 270], fps=10); key = {c["name"]: c["key"] for c in ds.classes.values()}
    turn = sb.new_part("overview", seconds=1); turn.update(motion="spin", angle=200)
    near = sb.new_part("focus", seconds=1, target={"items": [{"structure": key["vesicles"], "component": 1}]},
                       others={"colour": "grey", "opacity": 0.25})
    s["shots"] = [sb.new_part("slide_up", seconds=1), sb.new_part("reveal", seconds=1), turn, near]
    plan = sb.build_plan(copy.deepcopy(s), ds); folder = str(tmp_path / "m_blender")
    path, lost = BL.write(folder, s, ds, plan, st.ren, "m")
    return st, s, plan, folder, path


def run(path, monkeypatch, version=4.2):
    """The written script, run in the stand-in; returns its names and the scene."""
    bpy = fake_bpy.make(version); names = {"__name__": "written", "__file__": path}
    exec(compile(open(path, encoding="utf-8").read(), path, "exec"), names); names["bpy"] = bpy
    return names, bpy, names["main"]()


def seen(T, fov, aspect, p):
    """Where a point (Blender units) is in Blender's picture: cameras look along -z, x right, y up."""
    q = np.linalg.inv(np.asarray(T, float)) @ np.r_[p, 1.0]; t = math.tan(math.radians(fov) / 2)
    return 0.5 + q[0] / -q[2] / (2 * t * aspect), 0.5 - q[1] / -q[2] / (2 * t)


@pytest.mark.parametrize("version", (3.6, 4.2, 5.0))
def test_the_blender_scene_shows_every_point_where_the_movie_does(made, monkeypatch, version):
    st, s, plan, folder, path = made; names, bpy, scene = run(path, monkeypatch, version); ds = st.ds
    unit, mid = BL.units(ds, ds.vox); fr = sb.Framer(ds.shape, 480 / 270, float(s["style"].get("fov", 30)), False)
    assert scene.frame_end == len(plan.frames) and scene.render.fps == 10 and [n for _f, n in scene.marks][0].startswith("Slide")
    for i in range(0, len(plan.frames), 3):
        scene.frame_set(i + 1); f = plan.frames[i]; cam = scene.camera; lens = cam.data.at("lens", i + 1)
        fov = 2 * math.degrees(math.atan(12.0 / lens))
        for p in ((30.0, 40.0, 5.0), (200.0, 90.0, 30.0), (120.0, 250.0, 20.0)):
            a = camera.project(fr, f["pose"], p, 480 / 270); b = seen(cam.matrix_world, fov, 480 / 270, (np.array(p) - mid) * unit)
            assert np.allclose(a[:2], b, atol=2e-3), (i, a, b)
    # surfaces at their true size: 1 unit is 100 nm
    mem = next(o for o in bpy.linked if o.name == "membrane"); pts = mem.data.vertices.d["co"].reshape(-1, 3)
    k = next(k for k, c in ds.classes.items() if c["name"] == "membrane"); want = np.asarray(ds.meshes[k].points)
    assert np.allclose(np.ptp(pts, 0) * 1000.0, np.ptp(want, 0) * ds.vox, rtol=1e-3)
    bpy.registered["TOMOREVEAL_OT_camera"]; bpy.registered["TOMOREVEAL_PT_panel"]


def test_the_reveal_the_slice_and_the_colours_follow_the_movie(made, monkeypatch):
    from PIL import Image
    import imageio.v3 as iio
    st, s, plan, folder, path = made; names, bpy, scene = run(path, monkeypatch); ds = st.ds; unit, mid = BL.units(ds, ds.vox)
    by = {o.name: o for o in bpy.linked}; plane, sheet = by["Reveal plane"], by["Tomogram slice"]
    movie = iio.imread(os.path.join(folder, "slice.mp4")); assert len(movie) == len(plan.frames)
    from tomoreveal.chimerax import slice_picture
    n = 0
    for i, f in enumerate(plan.frames):
        scene.frame_set(i + 1); T = np.array(plane.matrix_world); q, d = BL.reveal_plane(f, ds.shape)
        for z in (3.0, 20.0, 44.0):  # (shown above the plane, as in the movie)
            p = (np.array([100.0, 100.0, z]) - mid) * unit
            assert (np.linalg.inv(T) @ np.r_[p, 1])[2] * ((np.array([100.0, 100.0, z]) - q) @ d) > 0
        if f["slice"] > 0.05:
            T = np.array(sheet.matrix_world); a, o, u, v = slice_picture(s, ds, f); h, w = a.shape; n += 1
            assert np.allclose((T @ [0, 0, 0, 1])[:3], (np.array([-0.5, -0.5, f["k"]]) - mid) * unit, atol=1e-5)
            assert np.allclose((T @ [1, 1, 0, 1])[:3], (np.array([w - 0.5, h - 0.5, f["k"]]) - mid) * unit, atol=1e-5)
            got = movie[i][..., 0].astype(float); real = np.asarray(Image.fromarray(a).resize(got.shape[::-1])).astype(float)
            assert np.corrcoef(got.ravel(), real.ravel())[0, 1] > 0.95 and abs(got.mean() - real.mean()) < 1
    assert n > 10
    uv = sheet.data.uv_layers[0].d["uv"].reshape(-1, 2); at = sheet.data.vertices.d["co"].reshape(-1, 3)[sheet.data.loops.d["vertex_index"]]
    assert np.allclose(uv[:, 0], at[:, 0]) and np.allclose(uv[:, 1], 1 - at[:, 1])  # (the picture's first row is y = 0)
    d = json.load(open(os.path.join(folder, "scene.json"), encoding="utf-8")); o = {x["name"]: x for x in d["objects"]}
    assert "vesicles, object 1" in o and o["vesicles, object 1"]["opacity"][-1][1] > 0.99 and min(v for _f, v in o["membrane"]["opacity"]) < 0.3


def test_the_camera_comes_back_and_the_picture_is_the_same(made, monkeypatch):
    st, s, plan, folder, path = made; names, bpy, scene = run(path, monkeypatch)
    names["send_camera"](bpy.context); note = json.load(open(os.path.join(folder, BS.INBOX))); assert note["what"] == "camera"
    part = BL.camera_part(BL.read_back(os.path.join(folder, note["file"])), st.ds.shape)
    assert part["seconds"] == pytest.approx(len(plan.frames) / 10)
    t = copy.deepcopy(s); part["transition"] = 0; t["shots"] = [part]; new = sb.build_plan(copy.deepcopy(t), st.ds)
    mine = [f for f in new.frames if f["phase"] == "main"]; assert len(mine) == len(plan.frames) and P.part_name(part, t, st.ds) == "Camera from Blender"
    for i in (12, 25, len(plan.frames) - 1):
        a = st.ren.draw(plan.frames[i], s, (480, 270), annotate=False).astype(int)
        b = st.ren.draw(dict(plan.frames[i], pose=mine[i]["pose"]), s, (480, 270), annotate=False).astype(int)
        assert np.abs(a - b).mean() < 0.6 and a.std() > 5
    # flipped there and back, and at half size and back: the same camera
    u = P.flip_spec(P.flip_spec(copy.deepcopy(t), st.ds.shape, ["x"]), st.ds.shape, ["x"]); assert np.allclose(u["shots"][0]["track"], part["track"], atol=1e-4)
    h = P.bin_spec(copy.deepcopy(t), 0.5); assert np.allclose(np.array(h["shots"][0]["track"])[:, :6] * 2, np.array(part["track"])[:, :6], atol=1e-4)
    from tomoreveal.project import requires_of
    assert "camera_track" in requires_of(t)


def test_any_blender_camera_is_understood():
    # an ordinary Blender camera (36 mm wide sensor, 50 mm): 39.6 degrees across, 22.9 up and down at 16:9
    fov, tall = BS.vertical_view("PERSP", 50, 36, 24, "AUTO", 6, 1920, 1080)
    assert fov == pytest.approx(2 * math.degrees(math.atan(18 / 50 * 9 / 16))) and tall is None
    assert BS.vertical_view("PERSP", 50, 36, 24, "AUTO", 6, 1080, 1920)[0] == pytest.approx(39.598, abs=1e-2)  # (upright picture)
    assert BS.vertical_view("ORTHO", 50, 36, 24, "AUTO", 6, 1920, 1080)[1] == pytest.approx(6 * 9 / 16)
    assert BS.vertical_view("PERSP", BS.lens_of(30), 36, BS.SENSOR, "VERTICAL", 6, 1920, 1080)[0] == pytest.approx(30)


def test_an_object_comes_back_as_a_model_at_its_place_and_size(made, monkeypatch):
    st, s, plan, folder, path = made; names, bpy, scene = run(path, monkeypatch); ds = st.ds
    ves = next(o for o in bpy.linked if o.name == "vesicles, object 1"); bpy.context.selected_objects = [ves]
    names["send_objects"](bpy.context); note = json.load(open(os.path.join(folder, BS.INBOX)))
    (m, colour), = BL.models_of_back(BL.read_back(os.path.join(folder, note["file"])), folder, ds.shape)
    k = next(k for k, c in ds.classes.items() if c["name"] == "vesicles"); real = np.asarray(ds.comp_mesh(k, 1).points)
    mf = M.read(m["path"]); got = M.to_grid(mf.mesh.points, mf, m["place"], ds.vox)
    assert np.allclose([got.min(0), got.max(0)], [real.min(0), real.max(0)], atol=0.05) and colour.startswith("#")


def test_pictures_become_a_movie_and_a_gap_is_said(tmp_path):
    from PIL import Image
    d = tmp_path / "from_blender_pictures"; d.mkdir()
    for i in range(1, 13):
        Image.new("RGB", (64, 48), (20 * i, 40, 90)).save(d / f"{i:04d}.png")
    out = BL.pictures_to_movie(str(d), 12); from tomoreveal import clips as C
    assert C.probe(out)["duration"] == pytest.approx(1.0, abs=0.1)
    os.remove(d / "0005.png")
    with pytest.raises(tr.UserError, match="Picture 5 is missing"):
        BL.pictures_to_movie(str(d), 12)


def test_a_file_for_another_tomogram_or_a_damaged_one_is_refused(tmp_path):
    p = tmp_path / "x.json"; p.write_text("{not json", encoding="utf-8")
    with pytest.raises(tr.UserError):
        BL.read_back(str(p))
    row = dict(matrix=[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 5]], fov=30, height=None)
    d = dict(what="camera", fps=25, frames=[row, row], unit=0.01, centre=[50, 50, 20], shape=[40, 100, 100])
    assert BL.camera_part(d, (40, 100, 100))["seconds"] == pytest.approx(0.08)
    with pytest.raises(tr.UserError, match="another tomogram"):
        BL.camera_part(d, (90, 100, 100))
    with pytest.raises(tr.UserError):
        BL.camera_part(dict(d, frames=[dict(row, fov=float("nan")), row]), (40, 100, 100))
    with pytest.raises(tr.UserError):
        BL.models_of_back(dict(what="objects", shape=[40, 100, 100], objects=[dict(file="../../etc/passwd", middle=[0, 0, 0])]), str(tmp_path), (40, 100, 100))


def test_the_window_sends_and_takes_back(window, monkeypatch, tmp_path):
    from tomoreveal import gui_blender as gb
    app, win, errors = window; started = []
    monkeypatch.setattr(gb, "ask", lambda w, start, has: dict(folder=str(tmp_path), slices=True, program="blender"))
    monkeypatch.setattr(gb, "launch", lambda exe, path: started.append((exe, path)) or True)
    for p in win.spec["shots"]:
        p["seconds"] = 1
    win.spec["output"]["fps"] = 10; win.project.act_blender.trigger(); pump(app)
    assert started and os.path.isfile(started[0][1]) and not errors; folder = os.path.dirname(started[0][1])
    assert not [f for f in os.listdir(folder) if f.startswith(".") or f.endswith((".tmp", ".log"))]
    names, bpy, scene = run(started[0][1], monkeypatch); names["send_camera"](bpy.context); n = len(win.spec["shots"])
    gb.look(win); assert "camera from Blender" in win.msg_lbl.text(); assert len(win.spec["shots"]) == n  # (offered, not done)
    pid = gb.take(win, os.path.join(folder, BS.INBOX)); pump(app)
    assert len(win.spec["shots"]) == n + 1 and next(p for p in win.spec["shots"] if p["id"] == pid)["type"] == "path"
    win.select_part(pid); pump(app); assert not win.editor.plan.problems.get(pid)
    bpy.context.selected_objects = [next(o for o in bpy.linked if o.type == "MESH" and o.name != "Tomogram slice")]
    names["send_objects"](bpy.context); ids = gb.take(win, os.path.join(folder, BS.INBOX))
    def rest():
        import time
        end = time.monotonic() + 30; app.processEvents()
        while time.monotonic() < end and (win.busy or win.editor.hist_timer.isActive()):
            app.processEvents(); time.sleep(0.01)
    rest(); assert ids and [m["id"] for m in win.spec["models"]] == ids and not win.st.model_notes and not errors
    k = win.st.ds.id_of(M.key_of(win.spec["models"][0])); assert win.st.ds.meshes[k].n_cells > 10
    win.editor.undo(); rest(); win.editor.undo(); rest(); assert len(win.spec["shots"]) == n and not win.spec.get("models")
