"""Plan fix3, batch 1 (W-01 to W-04, W-08, W-09, W-11): work in the background is never lost, never lands in another project or in
data that have changed, and never fails without a word."""
import os
import threading
import time

import numpy as np
import pytest

from tomoreveal import fills as F, models as M
import tomoreveal.gui_fills as gf
import tomoreveal.gui_models as gmo

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtWidgets as QtW  # noqa: E402
from test_background import loaded, until  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


@pytest.fixture(autouse=True)
def own_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))  # (no fill kept from another test)


def background(win):
    """Something works in the background (either runner: the test must be able to fail on the old one)."""
    bg = getattr(win, "background", None)
    return (any(getattr(win, n, None) is not None for n in ("_fill_thread", "_fit_thread", "_detail_thread"))
            or (bg is not None and any(bg.busy(k) for k in ("fill", "fit", "detail"))))


def quiet(app, win, sec=60):
    """Until nothing works any more and nothing starts by itself."""
    t = time.time(); still = 0
    while still < 10 and time.time() - t < sec:
        app.processEvents(); time.sleep(0.02)
        still = 0 if background(win) or win.busy or win.prev_timer.isActive() else still + 1
    pump(app)


def key_of(win, name):
    return next(c["key"] for c in win.st.ds.classes.values() if c["name"] == name)


def names(win):
    return [f["name"] for f in F.fills_of(win.spec or {})]


@pytest.fixture
def gate(monkeypatch):
    """Every fill waits in its thread until the gate opens (gate.set()); a cancelled one ends at once."""
    g = threading.Event(); real = F.compute; g.started = 0

    def compute(spec, ds, f, cancelled=None):
        g.started += 1
        while cancelled is not None and not g.is_set() and not cancelled():
            time.sleep(0.01)
        if cancelled is not None and cancelled():
            raise F.UserError("Cancelled.")
        return real(spec, ds, f, cancelled)
    monkeypatch.setattr(F, "compute", compute); g.real = real
    yield g
    g.set()


def between(app, win, monkeypatch, cid, name=None):
    """The user clicks two objects: vesicle cid and the membrane."""
    import tomoreveal.gui_clicks as gck
    seq = [dict(component=cid, name=name or f"vesicle {cid}", **{"class": key_of(win, "vesicles")}),
           dict(component=1, name="membrane", **{"class": key_of(win, "membrane")})]
    with monkeypatch.context() as m:
        m.setattr(gck, "_pick", lambda w, fx, fy: seq.pop(0))
        win.clicks.start(gf.FillBetween()); pump(app); win.clicks.click(.4, .5); win.clicks.click(.6, .5)


# ---- W-01 and W-04: fills

@pytest.mark.parametrize("what", ["new", "open", "flip"])
def test_a_fill_never_lands_in_another_project_or_flipped_data(window, monkeypatch, tmp_path, gate, what):
    app, win, errors = window
    other = str(tmp_path / "other.tomoreveal"); win.project.save_to(other); quiet(app, win)
    between(app, win, monkeypatch, 5); assert until(app, lambda: gate.started)
    if what == "new":
        win.start_over()
    elif what == "open":
        win.project.open(other)
    else:
        win.flip_volume(["x"])
    loaded(app, win); gate.set(); quiet(app, win)
    assert names(win) == [] and not errors, (names(win), errors)
    assert "was not added" in win.msg_lbl.text()
    if what == "open":
        assert not win.project.dirty and "Opened other" in win.msg_lbl.text()


def test_a_wider_gap_after_a_leak_stays_in_its_project(window, gate):
    app, win, errors = window
    f = F.new_fill({"kind": "points", "points": [[5, 5, 5]], "walls": "membranes", "lines": []}, name="Fill 1 (clicked)")
    gf.show_leak(win, np.zeros((4, 4), bool), f); wider = win.snack._fn
    win.start_over(); gate.set(); wider(); quiet(app, win)
    assert win.spec is None and not errors, errors
    win.spec = None


def test_a_fill_deleted_meanwhile_is_not_called_changed(window, gate):
    app, win, errors = window
    f = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, 5]}, name="Region"); gate.set()
    win.spec["fills"] = [f]; win.editor.commit(); quiet(app, win); gate.clear()
    n = gate.started; gf._flood_and_keep(win, dict(f, bridge_nm=30.0), new=False); assert until(app, lambda: gate.started > n)
    win.spec.pop("fills"); win.editor.commit(); win.say("Deleted Region.")
    gate.set(); quiet(app, win)
    assert names(win) == [] and "changed" not in win.msg_lbl.text() and not errors, errors


def test_a_second_fill_waits_for_the_first(window, monkeypatch, gate):
    app, win, errors = window
    between(app, win, monkeypatch, 5); between(app, win, monkeypatch, 4); gate.set(); quiet(app, win)
    assert len(names(win)) == 2 and not errors, (names(win), errors)


def test_a_fill_asked_for_while_masks_are_made(window, monkeypatch, gate):
    app, win, errors = window
    gf.add_whole(win); win.prev_timer.stop(); win.do_preview(); assert until(app, lambda: gate.started)
    between(app, win, monkeypatch, 5); gate.set(); quiet(app, win)
    assert len(names(win)) == 2 and not win.st.ren.fills_pending and not errors, (names(win), errors)


def test_shift_click_before_the_first_fill_is_there_adds_to_it(window, monkeypatch, gate):
    app, win, errors = window
    monkeypatch.setattr(F, "compute", lambda spec, ds, f, cancelled=None: (gate.wait(30), (np.ones(ds.shape, bool), {"filled": 1}))[1])
    monkeypatch.setattr(gf, "_ground", lambda w, fx, fy: [100 * fx, 100 * fy, 10.0])
    win.clicks.start(gf.FillClick()); mode = win.clicks.mode
    mode.click(win, .1, .1)
    monkeypatch.setattr(QtW.QApplication, "keyboardModifiers", staticmethod(lambda: QtCore.Qt.ShiftModifier))
    mode.click(win, .2, .2); mode.lined(win, [.1, .1, .3, .3], [])
    gate.set(); quiet(app, win)
    fs = F.fills_of(win.spec)
    assert len(fs) == 1 and len(fs[0]["source"]["points"]) == 2 and len(fs[0]["source"]["lines"]) == 1 and mode.fid == fs[0]["id"]
    assert not errors, errors


# ---- W-11: Fill pressed while the dialog counts

def test_fill_pressed_while_the_dialog_counts(window, monkeypatch, gate):
    app, win, errors = window
    ves = key_of(win, "vesicles")

    def ask(w, choices, start):
        d = gf.InsideDialog(w, choices, [ves]); d.timer.stop(); d._count(); assert until(app, lambda: gate.started)
        QtCore.QTimer.singleShot(0, d.ok.click); assert d.exec() == QtW.QDialog.Accepted
        gate.asked = gate.started; QtCore.QTimer.singleShot(400, gate.set)
        return d.result_value
    monkeypatch.setattr(gf, "ask_inside", ask)
    gf.add_inside(win); quiet(app, win)
    assert not win.st.ren.fills_pending and "Filling" not in win.msg_lbl.text() and "Making" not in win.msg_lbl.text()
    assert gate.started == gate.asked + 1, "the fill was made once, and nothing goes on asking"
    key = F.key_of(win.spec, win.st.ds, F.fills_of(win.spec)[0]); assert win.st.ren._fill_cache[key][1].any()
    assert not errors, errors


# ---- W-03: Cancel

def test_cancelled_fills_are_not_made_until_asked_and_are_in_the_movie(window, monkeypatch, gate):
    app, win, errors = window
    ves = key_of(win, "vesicles")
    monkeypatch.setattr(gf, "ask_inside", lambda w, ch, st: {"keys": [ves], "method": "auto", "bridge_nm": 16.0})
    gf.add_inside(win); assert until(app, lambda: gate.started)
    cancel = next(b for b in [win.snack.action, *win.snack.more] if b.text() == "Cancel"); cancel.click(); quiet(app, win)
    f = F.fills_of(win.spec)[0]; ren = win.st.ren; n = gate.started
    win.schedule(0); quiet(app, win); assert gate.started == n, "the preview does not ask again by itself"
    assert "not made" in win.fills_panel.rows[f["id"]].text()
    win.fill_settings.fill(f["id"], force=True)
    assert any("Not made" in lab.text() for lab in win.fill_settings.findChildren(QtW.QLabel))
    # a movie makes it at once (Renderer.fill_mask outside the window's own drawing)
    monkeypatch.setattr(F, "compute", gate.real)
    assert ren.fill_mask(win.spec, f) is not None
    win.fills_panel.sync(); assert "not made" not in win.fills_panel.rows[f["id"]].text()


def test_make_them_makes_the_cancelled_fills(window, monkeypatch, gate):
    app, win, errors = window
    gf.add_whole(win); assert until(app, lambda: gate.started)
    next(b for b in [win.snack.action, *win.snack.more] if b.text() == "Cancel").click(); quiet(app, win)
    assert "not made" in win.msg_lbl.text() and win.snack.action.text() == "Make them"
    gate.set(); win.snack.action.click(); quiet(app, win)
    f = F.fills_of(win.spec)[0]
    assert win.st.ren._fill_cache[F.key_of(win.spec, win.st.ds, f)][1].any() and "not made" not in win.fills_panel.rows[f["id"]].text()
    # changing a cancelled fill makes it again
    gate.clear(); n = gate.started; f["source"]["z"] = [0, 3]; win.editor.commit(); assert until(app, lambda: gate.started > n)
    next(b for b in [win.snack.action, *win.snack.more] if b.text() == "Cancel").click(); quiet(app, win); gate.set()
    f = F.fills_of(win.spec)[0]; f["source"]["z"] = [0, 4]; win.editor.commit(); quiet(app, win)
    assert win.st.ren._fill_cache[F.key_of(win.spec, win.st.ds, f)][1].any() and not errors, errors


# ---- W-02: fits

@pytest.fixture
def fitting(window, monkeypatch, tmp_path):
    """A window with a mesh model, and fits that wait for a gate."""
    import pyvista as pv
    from tomoreveal import fitting as FT
    app, win, errors = window
    stl = str(tmp_path / "thing.stl"); pv.Cube(x_length=120, y_length=60, z_length=30).triangulate().subdivide(2).save(stl)
    m = M.new_model(stl); m["place"] = M.put_at([(n - 1) / 2 for n in win.st.ds.shape[::-1]])
    win.spec["models"] = [m]; win.editor.commit(); loaded(app, win); quiet(app, win)
    g = threading.Event(); g.started = 0

    def fit_into(*a, **k):
        g.started += 1; g.wait(30)
        return dict(fits=[dict(centre=[10.0, 11.0, 12.0], rot=[1, 0, 0, 0], match=0.5, inside=0.9)], note="", lengths=[1, 1])
    monkeypatch.setattr(FT, "fit_into", fit_into)

    def go():
        k = win.st.ds.id_of(key_of(win, "vesicles")); P = np.asarray(win.st.ds.comp_mesh(k, 1).points)
        gmo.fit_model(win, m["id"], key_of(win, "vesicles"), tuple(P[len(P) // 3]))
    yield app, win, errors, g, go, m["id"]
    g.set()


def fitted(win, mid):
    return bool(((M.find(win.spec, mid) or {}).get("place") or {}).get("fit")) if win.spec else False


@pytest.mark.parametrize("what", ["new", "flip", "movie", "no files", "model removed"])
def test_a_fit_and_what_happens_meanwhile(fitting, demo, what):
    app, win, errors, g, go, mid = fitting
    go(); assert until(app, lambda: g.started)
    if what == "new":
        win.start_over(); g.set(); quiet(app, win); assert win.spec is None
    elif what == "flip":
        win.flip_volume(["x"]); loaded(app, win); g.set(); quiet(app, win)
        assert not fitted(win, mid) and "The fit was not added" in win.msg_lbl.text()
    elif what == "movie":
        win.gen = object(); g.set(); t = time.time()
        while time.time() - t < 0.5:
            pump(app)
        assert not fitted(win, mid), "the settings do not change while a movie is made"
        win.gen = None; win._rendering(False); quiet(app, win); assert fitted(win, mid)
    elif what == "no files":
        for _ in range(6):
            i = win.st.info(); keys = [s["key"] for s in i["segmentation_sources"]] + ["file:" + f for f in win.st.tomo_files]
            if not keys:
                break
            win.remove_source(keys[0]); loaded(app, win)
        g.set(); t = time.time()
        while time.time() - t < 0.5:
            pump(app)
        assert not errors, errors
        win.load(paths=[demo["tomogram"], demo["labels"]]); loaded(app, win); quiet(app, win); assert fitted(win, mid)
    else:
        win.spec["models"] = []; win.editor.commit(); loaded(app, win); g.set(); quiet(app, win)
    assert not errors, errors


# ---- W-09: a close-up mesh that can't be made

def test_a_close_up_that_fails_is_tried_once_and_again_when_the_file_is_back(fitting, monkeypatch):
    from tomoreveal import model_detail as D
    app, win, errors, _g, _go, mid = fitting
    path = M.find(win.spec, mid)["path"]; made = []; real = D.detail
    monkeypatch.setattr(D, "detail", lambda m, vox, how: (made.append(1), real(m, vox, how))[1])
    monkeypatch.setattr(D, "share_of_picture", lambda *a: 9.0); said = []
    say = win.say; monkeypatch.setattr(win, "say", lambda text, *a, **k: (said.append(text), say(text, *a, **k))[1])
    win.frame_store.limit_mb(0); M.find(win.spec, mid)["look"]["close"] = "full"; win.editor.commit(); loaded(app, win); quiet(app, win)
    D._KEPT.clear(); made.clear(); said.clear(); os.rename(path, path + ".moved"); win.schedule(0)
    t = time.time()
    while time.time() - t < 3:
        app.processEvents(); time.sleep(0.01)
    assert len(made) == 1, f"tried {len(made)} times"
    assert sum("close-up" in (s or "") and "could not" in s for s in said) == 1
    os.rename(path + ".moved", path); win.schedule(0); quiet(app, win)
    assert len(made) == 2 and not win.st.ren.model_pending and not errors, (made, errors)


# ---- W-08: pictures while data are loading

def test_no_picture_while_data_are_loading(window, monkeypatch, tmp_path):
    import tomoreveal.gui_still as gs
    app, win, errors = window
    path = str(tmp_path / "pic.png"); asked = []

    def ask(w):
        asked.append(1); return path, "png", (320, 180), False, 300
    monkeypatch.setattr(gs, "ask_still", ask)
    win.photo.enter(); win.bin_volume(2); assert win.busy
    assert gs.save_picture(win) is None and not asked and "still loading" in win.msg_lbl.text()
    win.say(""); monkeypatch.setattr("tomoreveal.gui_photo.default_folder", lambda w: str(tmp_path / "photos"))
    assert win.photo.take() is None and "still loading" in win.msg_lbl.text() and not os.path.exists(tmp_path / "photos")
    loaded(app, win); win.photo.leave()
    # loading starts while the dialog is open
    monkeypatch.setattr(gs, "ask_still", lambda w: (w.bin_volume(1), ask(w))[1])
    assert gs.save_picture(win) is None and "still loading" in win.msg_lbl.text() and not os.path.exists(path)
    win.photo.enter(); assert not win.photo.on and "still loading" in win.msg_lbl.text()
    loaded(app, win); assert not errors, errors
