"""PLAN-3.7 Phase 15 (R25): clips. A movie file is a part of the movie (it plays at its own speed, fit or fill, this
movie's labels hidden over it by default); a stretch of parts is exported as a clip with a note of where it came from."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import clips as C, edits, methods, project as pj
from tomoreveal import storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

FPS_FILE, N_FILE, W, H = 25, 50, 320, 240


def stripe_width(img):
    """The yellow stripe of the made-up clip: as wide as 6 · frame + 4 (pixels of the file)."""
    row = img[img.shape[0] // 2].astype(int)
    return int(((row[:, 0] > 200) & (row[:, 1] > 200) & (row[:, 2] < 80)).sum())


@pytest.fixture(scope="module")
def movie_file(tmp_path_factory):
    """2 s at 25 fps, 320 × 240: red with a yellow stripe that grows each frame (which frame is shown can be read back)."""
    import imageio_ffmpeg
    path = str(tmp_path_factory.mktemp("clip") / "made_clip.mp4")
    w = imageio_ffmpeg.write_frames(path, (W, H), fps=FPS_FILE, quality=9, macro_block_size=8); w.send(None)
    for i in range(N_FILE):
        a = np.zeros((H, W, 3), np.uint8); a[:, :, 0] = 255; a[:, : 6 * i + 4, 1] = 255; w.send(a)
    w.close()
    return path


def test_probe_and_reading_frames(movie_file, tmp_path):
    info = C.probe(movie_file)
    assert info["size"] == (W, H) and info["fps"] == pytest.approx(FPS_FILE) and info["frames"] == N_FILE
    r = C.Reader(movie_file)
    for i in (0, 1, 2, 30, 5, 49, 80):  # on, ahead, back, past the end
        assert stripe_width(r.frame(i)) == pytest.approx(6 * min(i, N_FILE - 1) + 4, abs=3), i
    r.close()
    bad = tmp_path / "not_a_movie.mp4"; bad.write_bytes(b"nothing")
    with pytest.raises(tr.UserError):
        C.probe(str(bad))
    with pytest.raises(tr.UserError, match="can't be found"):
        C.probe(str(tmp_path / "gone.mp4"))


def test_sound_longer_than_the_pictures(movie_file, tmp_path):
    """Review 2026-12-09: the file's length counts the sound; past the last picture the reader started FFmpeg once per
    missing frame (and hit Python's recursion limit with a few seconds more sound)."""
    import subprocess
    import imageio_ffmpeg
    path = str(tmp_path / "long_sound.mp4")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", movie_file, "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=40", "-c:v", "copy", "-c:a", "aac", path], check=True)
    assert C.probe(path)["duration"] > 30  # (the sound's length)
    r = C.Reader(path); starts = []; real = r._start
    r._start = lambda i: (starts.append(i), real(i))
    for i in (10, 60, 900, 1000, 950):  # past the last picture
        assert stripe_width(r.frame(i)) == pytest.approx(6 * min(i, N_FILE - 1) + 4, abs=3), i
    assert len(starts) <= 4 and r.frames == N_FILE
    r.close()


def test_fit_and_fill():
    img = np.full((240, 320, 3), 200, np.uint8)
    fit = C.placed(img, (640, 360), "fit", (0, 0, 0))
    assert fit.shape == (360, 640, 3)
    assert fit[180, :79].max() == 0 and fit[180, 81:559].min() == 200 and fit[180, 561:].max() == 0  # bands of 80 px
    fill = C.placed(img, (640, 360), "fill", (0, 0, 0))
    assert fill.min() == 200  # no bands: the top and bottom are cut off


@pytest.fixture
def studio(demo, needs_3d):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None); st.ensure_renderer()
    return st


def test_a_clip_part_plays_at_its_own_speed(studio, movie_file):
    st = studio; ds = st.ds
    spec = tr.default_spec(ds); c = C.new_clip(movie_file)
    assert c["type"] == "clip" and c["seconds"] == pytest.approx(2.0) and c["fit"] == "fit" and c["labels"] == "hide"
    o = sb.new_part("overview", motion="none", seconds=1.0); spec["shots"] = [o, c]
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    cf = [f for f in plan.frames if f.get("part") == c["id"]]
    assert len(cf) == round(2.0 * plan.fps)
    assert cf[0]["clip_t"] == 0 and cf[-1]["clip_t"] == pytest.approx((len(cf) - 1) / plan.fps)
    assert all(f["card"] == c["id"] and f.get("clip_hide") for f in cf)
    size = (640, 360)
    for i in (0, 30, 59):  # the file's frame at that moment: its own speed, 25 fps shown at the movie's rate
        img = st.ren.draw(cf[i], spec, size)
        j = int(np.floor(cf[i]["clip_t"] * FPS_FILE + 1e-6))
        assert stripe_width(img) == pytest.approx((6 * j + 4) * 1.5, abs=5), i  # (× 1.5: 240 → 360 lines)
    # a later start in the file: the part's first frame is that one
    c2 = copy.deepcopy(c); c2["from"] = 1.0; c2["seconds"] = 0.5; spec["shots"] = [o, c2]
    f0 = next(f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") == c["id"])
    assert f0["clip_t"] == pytest.approx(1.0) and stripe_width(st.ren.draw(f0, spec, size)) == pytest.approx((6 * 25 + 4) * 1.5, abs=5)


def test_labels_hidden_unless_asked_and_arrows_stay(studio, movie_file):
    st = studio; ds = st.ds
    spec = tr.default_spec(ds); c = C.new_clip(movie_file); spec["shots"] = [c]
    spec["style"]["slice_label"] = True; spec.setdefault("overlays", {})["scale_bar"] = {"show": True}

    def shown():
        return {k for k, v in st.ren.last_rects.items() if k in ("slice_label", "scale_bar", "legend") and v["shown"]}
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[10]
    st.ren.draw(f, spec, (640, 360))
    assert not shown()
    spec["shots"][0]["labels"] = "show"
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[10]
    st.ren.draw(f, spec, (640, 360))
    assert shown()
    # arrows and text of this movie show on a clip (frames carry the part's clock)
    assert f.get("tp") is not None
    from tomoreveal import annotations as an
    a = an.new_text("look here", parts=[c["id"]])
    assert an.shown_at(a, f)


def test_split_and_join(studio, movie_file):
    ds = studio.ds; spec = tr.default_spec(ds); c = C.new_clip(movie_file); spec["shots"] = [c]
    plan = sb.build_plan(copy.deepcopy(spec), ds); start, n = sb.main_range(plan, c["id"])
    edits.split_part(spec, ds, c["id"], start + 15)
    a, b = spec["shots"]
    assert a["type"] == b["type"] == "clip" and a["seconds"] == pytest.approx(0.5) and b["from"] == pytest.approx(0.5)
    assert b["seconds"] == pytest.approx(1.5) and b["split_from"] == c["id"] and a["transition_to_next"] == "cut"
    fr = [f for f in sb.build_plan(copy.deepcopy(spec), ds).frames if f.get("part") in (a["id"], b["id"])]
    ts = [f["clip_t"] for f in fr]
    assert ts == sorted(ts) and np.allclose(np.diff(ts), 1 / plan.fps, atol=1e-5)  # the two play on without a jump
    assert edits.can_join(spec, a["id"])
    edits.join_parts(spec, a["id"])
    assert len(spec["shots"]) == 1 and spec["shots"][0]["seconds"] == pytest.approx(2.0)


def test_project_feature_and_methods(studio, movie_file, tmp_path):
    st = studio; ds = st.ds
    spec = tr.default_spec(ds); assert "clips" not in pj.requires_of(spec)
    c = C.new_clip(movie_file); spec["shots"] = [sb.new_part("overview", motion="none", seconds=3.0), c]
    assert "clips" in pj.requires_of(spec)
    data = pj.make_project(pj.source_state(st), spec)
    ent = [e for e in data["sources"] if e["kind"] == "clip"]
    assert [e["path"] for e in ent] == [movie_file]
    assert all(e["kind"] != "clip" for e in pj.saved_state(data, pj.resolve_sources(data))["sources"])
    proj = str(tmp_path / "p.tomoreveal"); saved = json.loads(json.dumps(pj.with_file_facts(data, proj)))
    moved = str(tmp_path / "moved"); os.makedirs(moved); new = os.path.join(moved, "made_clip.mp4")
    import shutil
    shutil.copy(movie_file, new); os.rename(movie_file, movie_file + ".away")
    try:
        res = pj.resolve_sources(saved, proj)
        r = next(r for r in res if r["entry"]["kind"] == "clip")
        assert r["status"] == "ok" and r["path"] == new
        assert pj.project_spec(saved, res)["shots"][1]["path"] == new
    finally:
        os.rename(movie_file + ".away", movie_file)
    # the methods paragraph names the clip and, from its note, where it came from
    C.write_note(movie_file, dict(app="3.12.0", project="cell_A.tomoreveal", parts=["Overview"]))
    try:
        text = methods.paragraph(spec, ds, methods.sources(st))
        assert "About seconds 3–5 of the movie are a clip from made_clip.mp4, made with TomoReveal 3.12.0 from the project cell_A.tomoreveal." in text
    finally:
        os.remove(C.note_path(movie_file))


def test_in_the_window_add_trim_undo_export(window, movie_file, monkeypatch, tmp_path):
    app, win, errs = window
    from PySide6 import QtCore as QC
    from PySide6.QtTest import QTest
    from tomoreveal import gui_clips as gc, gui_timeline as gt
    monkeypatch.setattr(gc, "ask_file", lambda w, title="": movie_file)
    win.show_step(win.STEP_MOVIE); pump(app)
    n0 = len(win.spec["shots"]); h0 = win.editor.history.pos
    from tomoreveal.gui_gallery import PartGallery
    g = win.findChildren(PartGallery)[0]
    assert "clip" in g.entries and g.entries["clip"].toolTip()
    g.entries["clip"].trigger(); pump(app, 30)
    clip = [p for p in win.spec["shots"] if p["type"] == "clip"]
    assert len(win.spec["shots"]) == n0 + 1 and len(clip) == 1
    pid = clip[0]["id"]
    win.select_part(pid); pump(app, 30)
    page = win.inspector.pages["part"]["page"]
    assert page.minimumSizeHint().width() <= 360
    from PySide6 import QtWidgets as QtW
    rows = [w for t in (QtW.QComboBox, QtW.QAbstractSpinBox, QtW.QPushButton) for w in page.findChildren(t)
            if w.isVisibleTo(page) and not isinstance(w.parent(), QtW.QAbstractSpinBox)]
    assert rows and all(w.toolTip() for w in rows), [type(w).__name__ for w in rows if not w.toolTip()]
    # drag the block's left end: a later start in the file, the end kept (one Undo step)
    c = win.timeline.canvas; c.zoom_to_part(pid); pump(app, 10)
    d = c.parts[pid]; x0 = c.x_of(d["main"][0]); y = int(gt.ROW_TOP + c.row_h / 2); dx = c.ppf * c.plan.fps * 0.5
    QTest.mousePress(c, QC.Qt.LeftButton, QC.Qt.NoModifier, QC.QPoint(int(x0 + 2), y))
    QTest.mouseMove(c, QC.QPoint(int(x0 + 2 + dx), y))
    QTest.mouseRelease(c, QC.Qt.LeftButton, QC.Qt.NoModifier, QC.QPoint(int(x0 + 2 + dx), y)); pump(app, 10)
    q = next(p for p in win.spec["shots"] if p["id"] == pid)
    assert q["from"] == pytest.approx(0.5, abs=0.11) and q["from"] + q["seconds"] == pytest.approx(2.0, abs=1e-3)
    win.editor.undo(); pump(app, 10)
    q = next(p for p in win.spec["shots"] if p["id"] == pid)
    assert q["from"] == 0.0 and q["seconds"] == pytest.approx(2.0)
    win.editor.undo(); pump(app, 10)
    assert not any(p["type"] == "clip" for p in win.spec["shots"]) and win.editor.history.pos == h0
    # Export as a clip: the first part, made like a movie, with its note
    first = win.spec["shots"][0]["id"]; target = str(tmp_path / "out" / "exported.mp4")
    monkeypatch.setattr(gc, "ask_export", lambda w, pid: dict(first=first, last=first, path=target, quality="draft", labels=False))
    spec, parts = gc.clip_spec(win, dict(first=first, last=first, path=target, quality="draft", labels=False))
    assert [p["id"] for p in spec["shots"] if p.get("on", True)] == [first]
    assert spec["output"]["formats"] == ["mp4"] and spec["output"]["crf"] == 12
    assert all(v == "hide" for v in parts[0]["overlays"].values())
    gc.export(win, first)
    while win.gen is not None:
        app.processEvents()
    pump(app, 10)
    assert os.path.exists(target)
    note = C.read_note(target)
    assert note["parts"] and note["labels"] is False and note["app"] == tr.__version__
    assert C.probe(target)["size"] == tuple(spec["output"]["size"])
    assert not errs, errs
