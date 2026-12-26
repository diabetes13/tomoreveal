"""2026-12-13: photo mode (View ▸ Photo mode): the picture fills the window, Space saves numbered pictures with the photo
settings, a slice of the tomogram behind, and the movie's camera put back on leaving (unless kept)."""
import os

import numpy as np
import pytest
from PIL import Image

from tomoreveal import gui_photo, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtGui  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_next_path_never_overwrites(tmp_path):
    assert gui_photo.next_path(str(tmp_path), "cell", "png").endswith("cell_photo_001.png")
    (tmp_path / "cell_photo_001.png").write_bytes(b"x"); (tmp_path / "cell_photo_007.tif").write_bytes(b"x")
    assert gui_photo.next_path(str(tmp_path), "cell", "png").endswith("cell_photo_008.png")
    assert gui_photo.next_path(str(tmp_path / "missing"), "cell", "png").endswith("cell_photo_001.png")


def test_with_slice_shows_the_slice_behind_everything():
    s = dict(k=3, slice=0.0, cut="none", reveal=False, crop={"x": 1}, ax="x", ak=5)
    z = gui_photo.with_slice(s, {"axis": "z", "k": 40}, (60, 100, 120))
    assert z["k"] == 40 and z["slice"] == 1.0 and z["cut"] == "all" and "ax" not in z and "crop" not in z and z["backdrop"]
    y = gui_photo.with_slice(s, {"axis": "y", "k": 500}, (60, 100, 120))
    assert y["ax"] == "y" and y["ak"] == 99 and y["k"] == 3
    assert gui_photo.with_slice(s, None, (60, 100, 120)) is s and s["slice"] == 0.0  # (never changed in place)


def test_the_slice_is_a_backdrop_every_structure_stays_in_front(studio, needs_3d):
    """The top slice, seen from above, hides every structure when drawn in place; as a backdrop it hides none."""
    import tomoreveal as tr
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); spec["view"].update(tilt=0, az=0)
    f = next(f for f in sb.build_plan(spec, ds).frames if f["type"] == "overview" and f["phase"] == "main")
    f = dict(f, pose=dict(f["pose"], tilt=0.0))
    top = ds.shape[0] - 1
    in_place = gui_photo.with_slice(f, {"axis": "z", "k": top}, ds.shape); in_place.pop("backdrop")
    back = gui_photo.with_slice(f, {"axis": "z", "k": top}, ds.shape)
    only = ren.draw(dict(f, slice=0.0, cut="all"), spec, (320, 180)).astype(int)
    a = ren.draw(in_place, spec, (320, 180)).astype(int); b = ren.draw(back, spec, (320, 180)).astype(int)
    bg = only[0, 0]; struct = np.abs(only - bg).sum(axis=2) > 60  # where the structures are, without the slice
    assert struct.mean() > 0.02
    assert np.abs(b - only)[struct].mean() < 0.25 * np.abs(a - only)[struct].mean()  # the structures, not the slice
    assert np.abs(b - a)[~struct].mean() < 12  # around them: the slice, as drawn in place
    assert sb.state_key(back) != sb.state_key(in_place)
    rgba = ren.draw(back, spec, (320, 180), transparent=True)
    assert rgba.shape[2] == 4 and rgba[..., 3].max() == 255 and np.array_equal(rgba[..., :3][rgba[..., 3] == 255], b.astype(np.uint8)[rgba[..., 3] == 255])


def key(win, k):
    win.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.KeyPress, k, QtCore.Qt.NoModifier))


def test_photo_mode_takes_pictures_and_puts_the_camera_back(window, tmp_path):
    app, win, errors = window
    folder = tmp_path / "photos"
    gui_photo.store(win, dict(gui_photo.DEFAULTS, size=0, folder=str(folder)))  # as the movie's size
    view0 = dict(win.spec["view"])
    win.photo_act.trigger(); pump(app)
    assert win.photo.on and win.photo_act.isChecked() and win.photo.bar.isVisible()
    assert not win.inspector.isVisible() and not win.timeline.isVisible() and not win.steps.rail.isVisible()
    # review 2026-12-13: nothing over the picture that is not in it (the view cube and the bar stay)
    assert not win.prev.help_btn.isVisible() and not win.prev.note.isVisible()
    assert not any(b.isVisible() for b in win.stage_btns.values())
    win.prev.set_note("a note"); assert not win.prev.note.isVisible(); win.prev.set_note("")
    key(win, QtCore.Qt.Key_Space); pump(app)
    shots = sorted(os.listdir(folder)); assert len(shots) == 1 and shots[0].endswith("_photo_001.png")
    first = np.asarray(Image.open(folder / shots[0]))
    assert first.shape[1] == win.quality_cb.currentData()[0]
    # a slice behind
    bar = win.photo.bar; bar.slice_cb.setChecked(True); pump(app)
    assert win.photo.slice is not None and win.photo.slice["axis"] == "z"
    bar.k.setValue(5); pump(app); assert win.photo.slice["k"] == 4
    state, _ = win.screen_state(win.spec_for())
    assert state["k"] == 4 and state["cut"] == "all" and state["slice"] == 1.0
    bar.shutter.click(); pump(app)
    second = np.asarray(Image.open(folder / sorted(os.listdir(folder))[1]))
    assert second.shape == first.shape and not np.array_equal(first, second)
    # turn the view: put back when leaving
    win.set_view(az=view0["az"] + 40, tilt=view0["tilt"]); win.editor.record(); pump(app)
    assert win.spec["view"]["az"] != view0["az"]
    key(win, QtCore.Qt.Key_Escape); pump(app)
    assert not win.photo.on and not win.photo_act.isChecked() and not win.photo.bar.isVisible()
    assert win.timeline.isVisible() and win.steps.rail.isVisible()
    assert win.prev.help_btn.isVisible() and all(b.isVisible() for b in win.stage_btns.values())
    assert win.spec["view"]["az"] == view0["az"]
    plan, i = win.st.plan_frame(win.spec_for(), {"t": win.frame / max(1, win.total - 1)})
    assert sb.state_key(win.screen_state(win.spec_for())[0]) == sb.state_key(win._at_rest(plan, i))  # (the movie's frame again, its fades done: the part was selected)
    assert win.photo.state({"k": 1}) == {"k": 1}
    # kept: the new view stays
    win.photo.enter(); pump(app); win.photo.bar.keep.setChecked(True)
    win.set_view(az=view0["az"] + 30, tilt=view0["tilt"]); win.editor.record(); pump(app)
    win.photo.bar.done.click(); pump(app)
    assert abs(win.spec["view"]["az"] - (((view0["az"] + 30 + 180) % 360) - 180)) < 1e-6
    assert not errors, errors


def test_settings_dialog_answer_is_kept(window, monkeypatch):
    app, win, errors = window
    monkeypatch.setattr(gui_photo, "ask_settings", lambda w, cur: dict(cur, fmt="tif", dpi=600))
    win.photo.enter(); pump(app); win.photo.bar.more.click(); pump(app)
    assert gui_photo.settings(win)["fmt"] == "tif" and gui_photo.settings(win)["dpi"] == 600
    win.photo.leave(); pump(app)
    assert not errors, errors
