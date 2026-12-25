"""PLAN-3.7 Phase 16 (R27): make again only the parts of a movie that changed. Pieces per part, keyed by what changes
their pictures; kept pieces are reused and joined without encoding them again; the result matches a fresh movie."""
import copy
import glob
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import movie as mv, pieces as P
from tomoreveal import storyboard as sb
from test_tidy_panels import pump, window  # noqa: F401 (fixture)


@pytest.fixture
def studio(demo, needs_3d):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None); st.ensure_renderer()
    return st


def small(ds):
    spec = tr.default_spec(ds); spec["output"]["size"] = [320, 180]
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0), sb.new_part("overview", motion="spin", seconds=1.5),
                     sb.new_part("hold", seconds=0.5)]
    return spec


def keys(spec, ds):
    fr = sb.build_plan(copy.deepcopy(spec), ds).frames; ctx = P.context(spec, ds, ["mp4"], (320, 180), 30, False, None)
    lay = P.layout(fr)
    return {fr[a]["part"] + f"@{a - min(i for i, f in enumerate(fr) if f['part'] == fr[a]['part'])}": P.piece_key(spec, fr, a, b, ctx)
            for a, b in lay}


def test_layout_cuts_at_parts_and_every_300_frames_of_a_part():
    fr = [dict(part="a")] * 40 + [dict(part="b")] * 650 + [dict(part="c")] * 10
    assert P.layout(fr) == [(0, 40), (40, 340), (340, 640), (640, 690), (690, 700)]


def test_keys_change_only_where_the_pictures_change(studio):
    ds = studio.ds; spec = small(ds); a, b, c = (p["id"] for p in spec["shots"])
    k0 = keys(spec, ds)
    assert keys(copy.deepcopy(spec), ds) == k0  # the same settings: the same keys
    s1 = copy.deepcopy(spec); s1["shots"][1]["look"] = {"outline": "on"}  # one part's look
    k1 = keys(s1, ds)
    assert k1[f"{a}@0"] == k0[f"{a}@0"] and k1[f"{b}@0"] != k0[f"{b}@0"]
    s2 = copy.deepcopy(spec); s2["shots"][0]["caption"] = "first"  # a caption in the first part only
    k2 = keys(s2, ds)
    assert k2[f"{a}@0"] != k0[f"{a}@0"] and k2[f"{c}@0"] == k0[f"{c}@0"]
    s3 = copy.deepcopy(spec); s3["style"]["bg"] = "#202020"  # a movie-wide setting: every piece
    assert all(v != k0[k] for k, v in keys(s3, ds).items())
    # bookkeeping changes no key: other ids (an imported or duplicated movie)
    s4 = copy.deepcopy(spec)
    for p in s4["shots"]:
        p["id"] = p["id"][::-1]
    assert sorted(keys(s4, ds).values()) == sorted(k0.values())


def run(st, spec, out, store, fd=None):
    job = mv.movie_frames(st.ren, spec, out, frames_dir=fd, reuse={"dir": store})
    for _ in job:
        pass
    return job


def test_reused_pieces_give_the_same_frames(studio, tmp_path):
    st = studio; spec = small(st.ds); store = str(tmp_path / "store")
    j1 = run(st, spec, str(tmp_path / "a.mp4"), store, str(tmp_path / "fa"))
    n = len(j1)
    assert j1.made == n and j1.reused == 0
    j2 = run(st, spec, str(tmp_path / "b.mp4"), store)
    assert j2.made == 0 and j2.reused == n and os.path.isfile(j2.paths["mp4"])
    from tomoreveal.clips import probe
    assert probe(j2.paths["mp4"])["frames"] == n
    s2 = copy.deepcopy(spec); s2["shots"][1]["look"] = {"outline": "on"}
    j3 = run(st, s2, str(tmp_path / "c.mp4"), store, str(tmp_path / "fc"))
    first = sum(1 for f in j3.frames if f["part"] == spec["shots"][0]["id"])
    assert j3.reused == first and j3.made == n - first
    j4 = run(st, s2, str(tmp_path / "d.mp4"), str(tmp_path / "fresh"), str(tmp_path / "fd"))
    import imageio.v2 as imageio
    fc, fd = sorted(glob.glob(str(tmp_path / "fc" / "*.png"))), sorted(glob.glob(str(tmp_path / "fd" / "*.png")))
    assert len(fc) == len(fd) == n and j4.made == n
    assert all(np.array_equal(imageio.imread(x), imageio.imread(y)) for x, y in zip(fc, fd))


def test_a_stopped_movie_goes_on_from_its_pieces(studio, tmp_path):
    st = studio; spec = small(st.ds); store = str(tmp_path / "store"); out = str(tmp_path / "m.mp4")
    job = mv.movie_frames(st.ren, spec, out, reuse={"dir": store})
    first = sum(1 for f in job.frames if f["part"] == spec["shots"][0]["id"])
    for i, n, img in job:
        if i >= first + 5:
            break
    job.close()  # Cancel: the finished first piece stays in the store, the half piece goes
    assert not glob.glob(str(tmp_path / "store" / P.STORE / "tmp" / "*"))
    j2 = run(st, spec, out, store)
    assert j2.reused == first and j2.made == len(j2) - first and os.path.isfile(out)


def test_size_limit_and_clear(studio, tmp_path):
    st = studio; spec = small(st.ds); store = str(tmp_path / "store")
    run(st, spec, str(tmp_path / "a.mp4"), store)
    used, n = P.usage(store)
    assert used > 0 and n == 3
    assert P.prune(store, used / 2 / 1e9) >= 1 and P.usage(store)[1] < n
    P.clear(store)
    assert P.usage(store) == (0, 0) and os.path.isfile(str(tmp_path / "a.mp4"))


def test_a_chosen_folder_keeps_everything_else(tmp_path):
    """Review 2026-12-09: the folder chosen in Preferences was the store itself, and Clear now deleted all of it."""
    chosen = tmp_path / "data disk"; (chosen / "sub").mkdir(parents=True)
    (chosen / "tomogram.mrc").write_bytes(b"x"); (chosen / "sub" / "movie.mp4").write_bytes(b"y")
    key = "ab" + "0" * 30
    tmp = P.new_piece(str(chosen), key); open(os.path.join(tmp, "piece.mp4"), "wb").write(b"z")
    P.commit(str(chosen), key, tmp, {"mp4": "piece.mp4"}, 1)
    assert P.store_dir(str(chosen)).startswith(str(chosen / P.STORE)) and P.usage(str(chosen))[1] == 1
    assert P.prune(str(chosen), 0) == 1  # (a plain file in the folder no longer stops it)
    P.clear(str(chosen))
    assert (chosen / "tomogram.mrc").read_bytes() == b"x" and (chosen / "sub" / "movie.mp4").read_bytes() == b"y"
    assert not (chosen / P.STORE).exists()


def test_in_the_window(window, tmp_path, monkeypatch):
    app, win, errs = window
    try:
        _window_check(app, win, errs, tmp_path, monkeypatch)
    finally:  # (the settings are shared by the tests that follow)
        for k in ("movie/reuse", "movie/cache_dir", "movie/cache_gb"):
            win.settings.remove(k)


def _window_check(app, win, errs, tmp_path, monkeypatch):
    from tomoreveal import gui_prefs
    store = str(tmp_path / "pieces")
    win.settings.setValue("movie/cache_dir", store)
    assert win.movie_cache_prefs() == (False, store, 20)  # off at first
    dlg = gui_prefs.open_preferences(win); pump(app)
    assert not dlg.reuse.isChecked() and dlg.reuse.toolTip() and dlg.clear_btn.toolTip() and dlg.limit.toolTip()
    dlg.reuse.setChecked(True); dlg.close()
    assert win.movie_cache_prefs()[0] is True
    assert win.project.act_clear_pieces.toolTip()
    monkeypatch.setattr(gui_prefs, "ask_clear", lambda w, used: True)
    win.settings.setValue("movie/cache_gb", 5)
    assert win.movie_cache_prefs()[2] == 5
    os.makedirs(os.path.join(store, "ab", "abcd"), exist_ok=True)
    with open(os.path.join(store, "ab", "abcd", "meta.json"), "w") as f:
        f.write("{}")
    win.project.act_clear_pieces.trigger(); pump(app)
    assert P.usage(store) == (0, 0)
    # Make movie twice: the second time every piece is reused, and the window says so
    from PySide6 import QtWidgets
    from test_movie_output import make, make_short
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a, **k: QtWidgets.QMessageBox.Yes)  # (replace the movie)
    make_short(win)
    for p in win.spec["shots"][3:]:
        p["on"] = False
    make(app, win); first = win.status_lbl.text()
    assert "reused" not in first and P.usage(store)[1] >= 2
    make(app, win)
    assert "0 frames made" in win.status_lbl.text() and "reused" in win.status_lbl.text()
    assert not errs, errs


def test_clear_and_prune_never_follow_a_link(tmp_path):
    """Review 2026-12-10 (A1): a link inside the store led Clear and prune to someone else's folders."""
    import os
    from tomoreveal import pieces as P
    other = tmp_path / "my_work" / "results"; other.mkdir(parents=True); (other / "meta.json").write_text("{}")
    os.utime(other / "meta.json", (1, 1))
    root = P.store_dir(str(tmp_path / "chosen")); os.makedirs(root)
    try:
        os.symlink(tmp_path / "my_work", os.path.join(root, "ab"))
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        import pytest
        pytest.skip("this Windows user may not make links")
    os.makedirs(os.path.join(root, "cd")); os.symlink(other, os.path.join(root, "cd", "linked"))
    P.prune(str(tmp_path / "chosen"), limit_gb=0)
    assert other.is_dir()
    P.clear(str(tmp_path / "chosen"))
    assert other.is_dir() and (other / "meta.json").is_file()
