"""2026-12-24: files, other windows and programs, and work that got lost (the overnight check's list)."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import common, encode
from tomoreveal.common import UserError
from test_movie_output import make, movie_file, problems_of, short_spec, window  # noqa: F401 (fixture)


@pytest.fixture
def other_program():
    """A program that runs for the whole test, standing in for another TomoReveal window."""
    p = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    yield p
    p.stdin.close(); p.wait()


# ---- 1. two windows on one movie name

def claimed_by(out, pid, **kw):
    """A movie's record as another window writes it, with one finished chunk on disk."""
    rec = dict(settings="x", total=600, fps=30, size=[160, 90], chunk_frames=300, formats=["mp4"], chunks_done=1,
               who=dict(common.this_process(pid), **kw))
    json.dump(rec, open(out[:-4] + ".partial.json", "w")); open(out[:-4] + ".partial.000.mp4", "wb").write(b"chunk")


def test_a_process_is_told_from_a_later_one_with_its_number(other_program):
    who = common.this_process(other_program.pid)
    assert common.still_running(who) and common.still_running(common.this_process())
    if who["start"] is not None:
        assert not common.still_running(dict(who, start="another time"))
    assert not common.still_running(dict(who, pid=2 ** 22 + 5)) and not common.still_running(None) and not common.still_running({})


def test_the_name_of_a_movie_another_window_makes_is_refused(studio, tmp_path, other_program):
    out = str(tmp_path / "m.mp4"); claimed_by(out, other_program.pid)
    for resume in (True, False):
        with pytest.raises(UserError, match="being made"):
            tr.movie_frames(studio.ren, short_spec(studio), out, resume=resume)
    assert sorted(os.listdir(tmp_path)) == ["m.partial.000.mp4", "m.partial.json"]  # nothing of it is touched
    claimed_by(out, 2 ** 22 + 5)  # that window is gone: an interrupted movie, as before
    job = tr.movie_frames(studio.ren, short_spec(studio), out); assert job.start == 0
    job.close()


@pytest.mark.parametrize("reuse", [False, True])
def test_two_jobs_of_one_name_in_one_program(studio, tmp_path, reuse):
    kw = dict(reuse=dict(dir=str(tmp_path / "store"), limit_gb=None)) if reuse else {}
    out = str(tmp_path / "m.mp4"); a = tr.movie_frames(studio.ren, short_spec(studio), out, chunk_frames=2, **kw)
    for _ in range(5):
        next(a)
    with pytest.raises(UserError, match="being made"):
        tr.movie_frames(studio.ren, short_spec(studio), out, chunk_frames=2, resume=True, **kw)
    for _ in a:
        pass
    assert encode.count_frames(out) == len(a) and not encode.in_use(out) and not [f for f in os.listdir(tmp_path) if "partial" in f]


def test_a_stopped_movie_can_be_continued_while_its_window_is_open(studio, tmp_path):
    spec = short_spec(studio); out = str(tmp_path / "m.mp4"); a = tr.movie_frames(studio.ren, spec, out, chunk_frames=2)
    for _ in range(5):
        next(a)
    assert encode.in_use(out)
    a.close(keep=True); assert not encode.in_use(out)
    assert "who" not in json.load(open(out[:-4] + ".partial.json"))  # (another window may continue it too)
    b = tr.movie_frames(studio.ren, spec, out, chunk_frames=2, resume=True); assert b.start == 4
    b.close()


def test_the_window_does_not_call_it_interrupted(window, tmp_path, other_program, monkeypatch):
    app, win, errs = window; out = movie_file(win); os.makedirs(os.path.dirname(out), exist_ok=True)
    claimed_by(out, other_program.pid); win.say("")
    monkeypatch.setattr(type(win.project), "loaded", property(lambda self: False))
    win.project.note_partial_movies(); assert "interrupted" not in win.msg_lbl.text()
    monkeypatch.undo()
    monkeypatch.setattr(win, "ask_resume", lambda *a: pytest.fail("it asked to continue"))
    make(app, win)
    assert win.gen is None and "Another TomoReveal window is making" in win.msg_lbl.text()
    assert os.path.exists(out[:-4] + ".partial.000.mp4") and not errs, errs


def test_a_movie_with_missing_frames_is_never_called_finished(studio, tmp_path):
    out = str(tmp_path / "m.mp4"); open(out, "wb").write(b"old movie"); short = str(tmp_path / "short.mp4")
    p = encode.Pipe(short, (160, 90), 10, encode.video_args()); p.write(np.zeros((90, 160, 3), np.uint8)); p.close()
    job = tr.movie_frames(studio.ren, short_spec(studio), out, chunk_frames=4)
    for _ in range(6):
        next(job)
    os.replace(short, out[:-4] + ".partial.000.mp4")  # (what the second window did to a finished chunk)
    with pytest.raises(UserError, match=r"of \d+ frames"):
        for _ in job:
            pass
    assert job.close(keep=True) == 0  # (its chunks can't be trusted: from the beginning next time)
    assert open(out, "rb").read() == b"old movie" and sorted(os.listdir(tmp_path)) == ["m.mp4"]


def test_a_short_piece_is_made_again(studio, tmp_path):
    from tomoreveal import pieces as P
    out = str(tmp_path / "m.mp4"); store = str(tmp_path / "store"); kw = dict(reuse=dict(dir=store, limit_gb=None))
    for _ in tr.movie_frames(studio.ren, short_spec(studio), out, **kw):
        pass
    job = tr.movie_frames(studio.ren, short_spec(studio), out, **kw); key = job.writer.keys[0]; n = len(job)
    f = next(iter(P.files_of(store, key)[0].values()))
    p = encode.Pipe(f, (160, 90), 10, encode.video_args()); p.write(np.zeros((90, 160, 3), np.uint8)); p.close()
    with pytest.raises(UserError, match=r"of \d+ frames"):
        for _ in job:
            pass
    job.close()
    job = tr.movie_frames(studio.ren, short_spec(studio), out, **kw)
    for _ in job:
        pass
    assert encode.count_frames(out) == n and job.made and job.reused


# ---- 2. a clip recorded again

def film(path, size, colour, n=30):
    p = encode.Pipe(path, size, 30, encode.video_args())
    for _ in range(n):
        p.write(np.full((size[1], size[0], 3), colour, np.uint8))
    p.close()


def test_a_clip_recorded_again_shows_the_new_pictures(tmp_path):
    from tomoreveal import clips as C
    path = str(tmp_path / "clip.mp4"); film(path, (320, 240), (200, 0, 0)); part = C.new_clip(path)
    assert C.frame_at(part, 0.5, (320, 240))[120, 160].argmax() == 0
    old = os.stat(path)
    for i, (size, colour) in enumerate((((320, 240), (0, 0, 200)), ((640, 360), (0, 200, 0)))):
        film(path, size, colour); os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns + (i + 1) * 10 ** 9))
        for t in (0.5, 0.7, 0.1, 0.9):
            assert C.frame_at(part, t, (320, 240))[120, 160].argmax() == np.argmax(colour), (size, t)


def test_a_kept_preview_picture_goes_when_its_clip_or_card_picture_changed(studio, tmp_path):
    from tomoreveal.gui_framestore import frame_key
    f = str(tmp_path / "a.mp4"); open(f, "wb").write(b"1")
    for part in (dict(id="aa", type="clip", path=f), dict(id="aa", type="card", background=dict(kind="image", image=f), blocks=[])):
        spec = dict(shots=[part]); s = dict(part="aa"); args = (spec, s, (64, 36), "off", False, None, studio.ren)
        os.utime(f, (1, 1)); a = frame_key(*args); assert a == frame_key(*args)
        os.utime(f, (5, 5)); assert frame_key(*args) != a


# ---- 3. a project whose settings can't be used

@pytest.fixture
def work(demo, tmp_path, needs_3d):
    """A window with the demo data, and what its question boxes were asked (answers: Yes)."""
    from test_project import copy_demo, new_window, wait
    from PySide6 import QtWidgets
    d = copy_demo(demo, str(tmp_path / "data")); errs = []; old = sys.excepthook
    sys.excepthook = lambda t, v, tb: errs.append(v)
    app, win = new_window(tmp_path); wait(app, win, lambda: win.load(paths=[d["tomogram"], d["labels"]]))
    win.asked = []; win.answer = QtWidgets.QMessageBox.Yes
    from tomoreveal import gui_widgets as gw
    real = gw.question; gw.question = lambda parent, title, text, *a, **k: (win.asked.append(text), win.answer)[1]
    yield app, win, d
    gw.question = real; win.gen = None; win.close(); sys.excepthook = old
    assert not errs, errs


def opened(app, win, path):
    from test_project import wait
    wait(app, win, lambda: win.project.open(path, ask=False)); wait(app, win)


def typed(win, monkeypatch, path):
    """The file dialog's answer."""
    from PySide6 import QtWidgets
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (path, "")))


DAMAGE = {
    "unknown part": lambda d: d["spec"]["shots"][1].update(type="orbit_of_4_0"),
    "no type": lambda d: d["spec"]["shots"][0].pop("type"),
    "no list of parts": lambda d: d["spec"].update(shots=None),
    "a part that is text": lambda d: d["spec"]["shots"].append("x"),
    "settings that are a list": lambda d: d.update(spec=[1]),
    "sources that are text": lambda d: d.update(sources=["x"]),
    "a source without a path": lambda d: d["sources"][0].pop("path"),
    "seconds that are text": lambda d: d["spec"]["shots"][0].update(seconds="x"),
}


def test_a_damaged_project_leaves_the_open_one_and_its_file_alone(work, tmp_path):
    app, win, d = work; good, bad = str(tmp_path / "good.tomoreveal"), str(tmp_path / "bad.tomoreveal")
    win.spec["style"]["title"] = "three evenings of work"; win.editor.commit(); assert win.project.save_to(good)
    for what, damage in DAMAGE.items():
        x = json.load(open(good)); damage(x); text = json.dumps(x); open(bad, "w").write(text); win.say("")
        opened(app, win, bad)
        assert "bad.tomoreveal could not be opened" in win.msg_lbl.text() or "damaged" in win.msg_lbl.text(), (what, win.msg_lbl.text())
        assert win.project.path == good or win.spec is None and win.project.path is None, what
        if win.spec is None:
            opened(app, win, good)
        assert win.spec["style"]["title"] == "three evenings of work" and open(bad).read() == text, what


def test_settings_that_fail_late_empty_the_window_and_the_project_is_not_saved_over(work, tmp_path, monkeypatch):
    app, win, d = work; p = str(tmp_path / "p.tomoreveal"); assert win.project.save_to(p); text = open(p).read()
    with monkeypatch.context() as m:
        m.setattr(win.project, "restore_step", lambda ui: (_ for _ in ()).throw(KeyError("a new bug")))
        opened(app, win, p)
    assert "p.tomoreveal could not be opened" in win.msg_lbl.text() and win.project.path is None and win.spec is None
    assert not win.project.act_save.isEnabled() and open(p).read() == text
    opened(app, win, p); assert win.project.path == p and win.spec is not None


def test_numbers_where_names_belong_do_not_stop_a_project(work, tmp_path):
    app, win, d = work; p = str(tmp_path / "p.tomoreveal"); assert win.project.save_to(p)
    x = json.load(open(p)); x["ui"].update(movie_name=5, playhead_frame="x", coach_closed=3); json.dump(x, open(p, "w"))
    opened(app, win, p); assert win.project.path == p and win.name_le.text() == "5"


def test_the_version_before_comes_back(work, tmp_path):
    app, win, d = work; p = str(tmp_path / "p.tomoreveal")
    for title in ("first", "second"):
        win.spec["style"]["title"] = title; win.editor.commit(); assert win.project.save_to(p)
    assert win.project.act_previous.isEnabled()
    from test_project import wait
    wait(app, win, win.project.act_previous.trigger); wait(app, win)
    assert win.spec["style"]["title"] == "first" and win.project.path == p and win.project.dirty
    assert json.load(open(p))["spec"]["style"]["title"] == "second"  # (until it is saved)
    assert win.project.save() and json.load(open(p + ".bak"))["spec"]["style"]["title"] == "second"  # and back again
    # a project that can't be opened offers it
    open(p, "w").write("{ half a file"); opened(app, win, p)
    assert "could not be opened" in win.msg_lbl.text() and win.snack.action.text() == "Open the earlier version"
    wait(app, win, win.snack.action.click); wait(app, win)
    assert win.project.path == p and win.spec["style"]["title"] == "second"


# ---- 4. names and paths in ChimeraX's command file

def cx_file(studio, folder, names, **spec_kw):
    """continue.cxc for structures with these names (each a small sphere)."""
    import copy
    import pyvista as pv
    from tomoreveal import camera, chimerax as CX, storyboard as sb
    spec = tr.default_spec(studio.ds); spec["shots"] = [sb.new_part("overview", seconds=1.0)]; spec.update(spec_kw)
    f = sb.build_plan(copy.deepcopy(spec), studio.ds).frames[0]
    cam = camera.pose_camera(sb.Framer(studio.ds.shape, 16 / 9, 30.0, False), f["pose"])
    p = CX.write(str(folder), spec, studio.ds, f, cam, (320, 180), [(n, "#ff0000", 1.0, pv.Sphere()) for n in names], with_slice=False)
    return open(p, encoding="utf-8").read()


def test_a_name_never_becomes_a_command_in_chimerax(studio, tmp_path):
    names = ["x' ; runscript \"/tmp/e.py\" ; info # ' \" y", 'x"\nrunscript "/tmp/e.py"\n#', "a\u2028b\x85runscript c", "Golgi 5' end"]
    text = cx_file(studio, tmp_path / "cx", names)
    lines = [x for x in text.split("\n") if "rename" in x]
    assert len(lines) == 4 and not [x for x in text.splitlines() if x.lstrip().startswith("runscript")]
    for x in lines:  # one quoted name to the end of the line
        head, name = x.split(' "', 1)
        assert head.startswith("rename #") and name.endswith('"') and not set(name[:-1]) & set("\"';\u2028\x85")
    assert "Golgi 5\u2019 end" in text


def test_a_path_chimerax_can_not_read_is_refused(studio, tmp_path):
    from tomoreveal import chimerax as CX
    for bad in ("/a\nrunscript b", "/a' b/c\" d"):
        with pytest.raises(UserError, match="ChimeraX"):
            CX._quote(bad)
    assert CX._quote('/a "b" c') == "'/a \"b\" c'" and CX._quote("/a b's") == '"/a b\'s"'


def test_colours_of_a_project_never_become_a_command(studio, tmp_path):
    style = dict(tr.default_spec(studio.ds)["style"], bg="#000000; runscript x")
    assert "runscript" not in cx_file(studio, tmp_path / "cx", [], style=style)


def test_a_very_long_name_still_goes_to_chimerax(studio, tmp_path):  # (16)
    names = ["膜" * 300, "膜" * 300, "m" * 400]
    cx_file(studio, tmp_path / "cx", names)
    assert len([f for f in os.listdir(tmp_path / "cx") if f.endswith(".stl")]) == 3


def test_a_surface_that_was_not_written_is_said(studio, tmp_path, monkeypatch):
    import pyvista as pv
    monkeypatch.setattr(pv.PolyData, "save", lambda self, path, **k: open(path, "wb").write(b"half"))  # (a full disk: VTK only prints)
    with pytest.raises(OSError, match="could not be written"):
        cx_file(studio, tmp_path / "cx", ["m"])


# ---- 5, 13, 14. saving over something

def test_save_as_asks_again_when_the_ending_was_left_out(work, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    app, win, d = work; there = tmp_path / "figure.tomoreveal"; there.write_text("last week"); typed(win, monkeypatch, str(tmp_path / "figure"))
    win.answer = QtWidgets.QMessageBox.No
    assert win.project.save_as() is False and there.read_text() == "last week" and "figure.tomoreveal" in win.asked[0]
    win.answer = QtWidgets.QMessageBox.Yes; assert win.project.save_as() and win.project.path == str(there)


def dialog_ok(monkeypatch):
    from PySide6 import QtWidgets
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: QtWidgets.QDialog.Accepted)


def test_save_picture_asks_again_when_the_ending_was_left_out(work, tmp_path, monkeypatch):
    import importlib
    from PySide6 import QtWidgets
    from tomoreveal import gui_still
    app, win, d = work; fresh = importlib.util.spec_from_file_location("tomoreveal.still_fresh", gui_still.__file__)
    S = importlib.util.module_from_spec(fresh); fresh.loader.exec_module(S)  # (conftest.py replaced ask_still)
    (tmp_path / "fig.png").write_bytes(b"old"); typed(win, monkeypatch, str(tmp_path / "fig")); dialog_ok(monkeypatch)
    win.answer = QtWidgets.QMessageBox.No; assert S.ask_still(win) is None and "fig.png" in win.asked[0]
    win.answer = QtWidgets.QMessageBox.Yes; assert S.ask_still(win)[0] == str(tmp_path / "fig.png")


def test_exported_parts_get_a_free_name_and_ask_before_replacing(work, tmp_path, monkeypatch):
    import importlib
    from PySide6 import QtWidgets
    from tomoreveal import gui_trparts as GT, trparts as T
    app, win, d = work; fresh = importlib.util.spec_from_file_location("tomoreveal.trparts_fresh", GT.__file__)
    F = importlib.util.module_from_spec(fresh); fresh.loader.exec_module(F); dialog_ok(monkeypatch)
    monkeypatch.setattr(GT, "ask_export", F.ask_export); ids = [p["id"] for p in win.spec["shots"]]
    os.makedirs(win.folder_le.text() or win.st.outdir, exist_ok=True)
    a, b = GT.export(win, ids[0]), GT.export(win, ids[1])
    assert a != b and [T.read(p)["parts"][0]["id"] for p in (a, b)] == ids[:2] and not win.asked
    monkeypatch.setattr(GT, "ask_export", lambda w, pid: dict(first=pid, last=pid, path=a, look=False))
    win.answer = QtWidgets.QMessageBox.No; assert GT.export(win, ids[2]) is None and T.read(a)["parts"][0]["id"] == ids[0]
    assert os.path.basename(a) in win.asked[0]


def test_a_movie_is_never_saved_over_a_clip_in_it(work, tmp_path):
    from tomoreveal import clips as C
    from test_project import pause
    app, win, d = work; out = win.st.outdir; os.makedirs(out, exist_ok=True); rec = os.path.join(out, "rec.mp4"); film(rec, (160, 90), (9, 9, 9))
    old = open(rec, "rb").read(); win.spec["shots"].append(C.new_clip(rec)); win.editor.commit(); pause(app, 100)
    win.folder_le.setText(out); win.name_le.setText("rec"); win.make_movie()
    assert win.gen is None and not win.asked and "rec.mp4" in win.msg_lbl.text() and "clip" in win.msg_lbl.text()
    with pytest.raises(UserError, match="clip"):  # (the command line)
        tr.movie_frames(win.st.ren, win.spec, rec)
    assert open(rec, "rb").read() == old


def test_long_and_odd_movie_names(work, tmp_path):
    app, win, d = work
    for text in ("a" * 260, "膜" * 200):
        win.name_le.setText(text); n = win.movie_name()
        assert n.endswith(".mp4") and len(os.fsencode(n)) < 200 and text.startswith(n[:-4])
    win.name_le.setText("TS_01/lamella 2"); win.folder_le.setText(str(tmp_path / "pics")); assert win.movie_name() == "TS_01_lamella 2.mp4"
    win.photo.enter(); path = win.photo.take(); win.photo.leave()
    assert path and os.path.basename(path).startswith("TS_01_lamella 2_photo_")


# ---- 6, 7, 8, 12, 15. projects

def test_save_asks_when_the_file_was_changed_outside(work, tmp_path, monkeypatch):
    app, win, d = work; p = str(tmp_path / "p.tomoreveal"); seen = []; answer = ["cancel"]
    monkeypatch.setattr(type(win.project), "ask_changed", lambda self: seen.append(1) or answer[0])
    assert win.project.save_to(p) and win.project.save() and not seen
    os.utime(p, (1, 1)); assert win.project.save() and not seen  # (only its time)
    x = json.load(open(p)); x["spec"]["style"]["title"] = "the other window's"; json.dump(x, open(p, "w")); text = open(p).read()
    win.spec["style"]["title"] = "mine"
    assert win.project.save() is False and seen == [1] and open(p).read() == text
    answer[0] = "save_as"; typed(win, monkeypatch, str(tmp_path / "mine.tomoreveal"))
    assert win.project.save() and open(p).read() == text and win.project.path == str(tmp_path / "mine.tomoreveal")
    opened(app, win, p); json.dump(dict(x, note=1), open(p, "w")); answer[0] = "replace"
    assert win.project.save() and len(seen) == 3 and "note" in json.load(open(p + ".bak"))
    assert win.project.save() and len(seen) == 3


def test_an_autosave_is_offered_when_its_number_is_another_programs_now(other_program):
    from tomoreveal import project as pj
    for name, change, offered in (("lives", {}, False), ("gone", dict(start="before the restart"), True)):
        a = pj.Autosave(name); a.write({"x": 1}); rec = dict(common.this_process(other_program.pid), **change)
        if rec["start"] is None:
            pytest.skip("this system does not tell when a process started")
        json.dump(rec, open(a.lock, "w"))
        assert (a.path in [p for p, _ in pj.orphaned_autosaves()]) == offered
        a.clear()


def test_a_file_name_in_an_old_code_page_does_not_stop_saving(work, tmp_path):
    import shutil
    from test_project import wait
    app, win, d = work; odd = os.path.join(str(tmp_path), os.fsdecode(b"Donn\xe9es.mrc"))
    try:
        shutil.copy(d["tomogram"], odd)
    except (OSError, UnicodeError):
        pytest.skip("this system has no such names")
    p = str(tmp_path / "p.tomoreveal"); wait(app, win, lambda: win.load(paths=[odd]))
    assert win.project.save_to(p) and win.project.autosave_now()
    opened(app, win, p); assert odd in win.st.tomo_files and win.project.path == p


def test_an_error_while_saving_is_said(work, tmp_path, monkeypatch):
    app, win, d = work
    monkeypatch.setattr(tr.project, "write_atomic", lambda *a: (_ for _ in ()).throw(ValueError("odd")))
    assert win.project.save_to(str(tmp_path / "p.tomoreveal")) is False and "could not be saved" in win.msg_lbl.text()


def test_a_failing_autosave_is_said_once(work, monkeypatch):
    app, win, d = work
    with monkeypatch.context() as m:
        m.setattr(tr.project, "write_atomic", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device")))
        win.say(""); assert not win.project.autosave_now() and "No space left on device" in win.msg_lbl.text()
        win.say(""); assert not win.project.autosave_now() and win.msg_lbl.text() == ""
    assert win.project.autosave_now()


def test_saving_through_a_link_keeps_the_link(tmp_path):
    from tomoreveal import project as pj
    real, link = tmp_path / "real.tomoreveal", tmp_path / "link.tomoreveal"; real.write_text("{}")
    try:
        os.symlink(real, link)
    except OSError:
        pytest.skip("no links here")
    pj.write_atomic(str(link), {"new": 1})
    assert link.is_symlink() and json.loads(real.read_text()) == {"new": 1} and os.path.exists(pj.previous_path(str(link)))


# ---- 9. more than the memory

def test_a_volume_larger_than_the_free_memory_is_refused_before_it_is_read(demo, tmp_path, monkeypatch):
    import tifffile
    from tomoreveal import volumes as V
    tif = str(tmp_path / "v.tif"); tifffile.imwrite(tif, np.zeros((20, 40, 50), np.uint8), compression="zlib")
    monkeypatch.setattr(V, "free_memory", lambda: 30_000)
    for f in (tif, demo["tomogram"]):
        with pytest.raises(UserError, match="of memory, but only"):
            V.load_volume(f)
    monkeypatch.setattr(V, "free_memory", lambda: None); assert V.load_volume(tif)[0].shape == (20, 40, 50)


def far_apart(path, gap):
    import gemmi
    s = gemmi.Structure(); m = gemmi.Model("1")
    for c, o in (("A", 0), ("B", gap)):
        ch = gemmi.Chain(c)
        for r in range(30):
            R = gemmi.Residue(); R.name = "ALA"; R.seqid = gemmi.SeqId(str(r + 1)); a = gemmi.Atom(); a.name = "CA"
            a.element = gemmi.Element("C"); a.pos = gemmi.Position(o + 3 * r, o, o); R.add_atom(a); ch.add_residue(R)
        m.add_chain(ch)
    s.add_model(m); s.make_mmcif_document().write_file(path)
    return path


def test_a_very_large_model_is_made_on_a_coarser_grid(tmp_path, monkeypatch):
    pytest.importorskip("gemmi")
    from tomoreveal import models as M
    monkeypatch.setattr(M, "MOST_CELLS", 2_000_000)  # (the real one: 0.5 GB of grid; the same rule)
    small = M.read(far_apart(str(tmp_path / "small.cif"), 100)); assert M.far_resolution(small, {}) == M.RESOLUTION
    mf = M.read(far_apart(str(tmp_path / "far.cif"), 9000)); g, lo, step, level = M.field(mf, {})
    assert g.size <= 2_100_000 and np.ptp(mf.atoms, 0).max() <= (max(g.shape) - 1) * step[0]
    assert M.drawn(mf, {}).n_points > 0  # (both ends are there, coarsely)
    monkeypatch.setattr(M, "free_memory", lambda: 1000); M._FIELDS.clear()
    with pytest.raises(UserError, match="memory"):
        M.field(mf, {})


def test_a_model_that_needs_too_much_memory_is_left_out_with_a_note(demo, tmp_path, monkeypatch):
    pytest.importorskip("gemmi")
    from tomoreveal import models as M
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"]], log=lambda *a: None, make_renderer=False)
    m = M.new_model(far_apart(str(tmp_path / "m.cif"), 50))
    monkeypatch.setattr(M, "drawn", lambda *a: (_ for _ in ()).throw(MemoryError()))
    st.set_models([m], 10.0, log=lambda *a: None, make_renderer=False)
    assert "memory" in st.model_notes[m["id"]] and st.can_show


# ---- 10, 11, 18

def test_a_card_picture_saved_again_is_noticed(studio, tmp_path):
    from tomoreveal import pieces
    logo = str(tmp_path / "logo.png"); open(logo, "wb").write(b"1")
    spec = dict(shots=[dict(id="aa", type="card", background=dict(kind="image", image=logo), blocks=[])])
    d1, h1 = pieces.part_digests(spec), encode.settings_hash(spec, studio.ds); open(logo, "wb").write(b"22222")
    assert pieces.part_digests(spec) != d1 and encode.settings_hash(spec, studio.ds) != h1
    for spec in (dict(shots=[dict(id="b", type="clip", path=logo)]), dict(shots=[], models=[dict(id="m", path=logo)])):
        open(logo, "wb").write(b"1"); h1 = encode.settings_hash(spec, studio.ds); open(logo, "wb").write(b"22222")
        assert encode.settings_hash(spec, studio.ds) != h1


@pytest.mark.parametrize("ext", ["png", "tif", "svg"])
def test_a_picture_that_can_not_be_written_leaves_the_old_one(tmp_path, monkeypatch, ext):
    from tomoreveal import gui_still as S
    p = str(tmp_path / f"fig.{ext}"); img = np.zeros((9, 16, 3), np.uint8); S.write(img, p, ext, False); old = open(p, "rb").read()
    monkeypatch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(OSError):
        S.write(img + 200, p, ext, False)
    assert open(p, "rb").read() == old and os.listdir(tmp_path) == [f"fig.{ext}"]


def test_damaged_parts_files_are_refused_in_plain_words(tmp_path):
    from tomoreveal import trparts as T
    good = dict(format=T.FORMAT, schema=1, parts=[dict(id="a", type="hold", seconds=2)])
    p = str(tmp_path / "x.trparts"); json.dump(good, open(p, "w")); assert T.read(p)["parts"]
    for bad in (dict(cuts=["x"]), dict(cuts=[{}]), dict(structures=["a"]), dict(structures=dict(a=None)), dict(source=dict(grid=[1])),
                dict(models=["x"]), dict(annotations=["x"]), dict(parts=[dict(id="a", type="zzz")]), dict(parts=[dict(id="a")]),
                dict(parts=[dict(id=["a"], type="hold")]), dict(look=[1]), dict(source=dict(clip=dict(x=5)))):
        json.dump({**good, **bad}, open(p, "w"))
        with pytest.raises(UserError, match="damaged|does not know"):
            T.read(p)


def test_the_browser_version_keeps_an_older_movie(studio, tmp_path, monkeypatch):  # (17: its page can't ask)
    monkeypatch.setattr(studio, "outdir", str(tmp_path)); monkeypatch.setattr(studio, "job", dict(state="idle"))
    monkeypatch.setattr(studio, "q", type("Q", (), {"put": lambda self, x: None})())
    (tmp_path / "fig.mp4").write_bytes(b"last week")
    assert studio.start_render(short_spec(studio), "fig")["file"] == "fig (new).mp4"
