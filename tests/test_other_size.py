"""Plan fix3, E-13 (D8): a tomogram of another size takes the place of the old one. The same tomogram binned: everything is scaled
along. Any other size: what belonged to the old grid is reset, the rest is kept, and the message says both."""
import copy

import numpy as np
import pytest

from tomoreveal import annotations as an, storyboard as sb
from tomoreveal.grid_change import same_factor

QtCore = pytest.importorskip("PySide6.QtCore")
from test_background import loaded  # noqa: E402
from test_lost_work import key_of, quiet  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_one_factor_on_all_sides():
    assert same_factor((48, 256, 200), (24, 128, 100)) == 0.5 and same_factor((49, 255, 201), (24, 127, 100)) == 0.5
    assert same_factor((49, 255, 201), (25, 128, 101)) == 0.5 and same_factor((24, 127, 100), (49, 255, 201)) == 2
    assert same_factor((48, 256, 200), (16, 85, 66)) == pytest.approx(1 / 3) and same_factor((40, 100, 80), (60, 150, 120)) == 1.5
    assert same_factor((48, 256, 256), (58, 276, 276)) is None and same_factor((48, 256, 256), (48, 256, 256)) is None
    assert same_factor((48, 256, 256), (48, 128, 128)) is None and same_factor((48, 256, 256), (49, 257, 257)) is None


def settings(app, win, typed):
    s = win.spec; nz, ny, nx = win.st.ds.shape
    s["annotations"] = [an.new_arrow([10.0, 20.0, 5.0], label="x")]; s["clip"] = {"x": [6, 51], "y": None, "z": None}
    ov = next(p for p in s["shots"] if p["type"] == "overview"); ov["region"] = {"lo": [5.0, 5.0, 5.0], "hi": [20.0, 20.0, 20.0]}
    path = sb.new_part("path"); path["waypoints"] = [dict(point=[10.0, 10.0, 10.0]), dict(point=[30.0, 30.0, 10.0])]; s["shots"].append(path)
    one = sb.new_part("focus", seconds=1); one["target"] = {"class": key_of(win, "vesicles"), "component": 3}; s["shots"].append(one)
    if typed:
        s.setdefault("data", {})["voxel_size_nm"] = typed
    win.editor.commit(); quiet(app, win); return ov["id"], path["id"], one["id"]


def other(win, tmp_path, how):
    from tomoreveal.volumes import write_mrc
    a = np.asarray(win.st.ds.tomo, np.float32)
    a = a[::2, ::2, ::2] if how == "binned" else np.pad(a, ((0, 10), (0, 20), (0, 20)))
    p = str(tmp_path / f"{how}.mrc"); write_mrc(p, np.ascontiguousarray(a), 20.0 if how == "binned" else 10.0); return p


def width(win):
    from tomoreveal.overlays import voxel_size
    return voxel_size(win.spec, win.st.ds) * win.st.ds.shape[2]


@pytest.mark.parametrize("typed", [None, 0.85])
def test_a_binned_copy_takes_everything_along(window, tmp_path, typed):
    app, win, errors = window
    ov, path, one = settings(app, win, typed); first = next(iter(win.st.tomo_files)); before = copy.deepcopy(win.spec); wide = width(win)
    win.load(paths=[other(win, tmp_path, "binned")]); loaded(app, win); quiet(app, win)
    part = {p["id"]: p for p in win.spec["shots"]}; text = win.msg_lbl.text(); number = [p["id"] for p in win.spec["shots"]].index(one) + 1
    assert win.st.ds.shape == tuple((n + 1) // 2 for n in tuple(before_shape(win, first)))
    assert win.spec["annotations"][0]["anchor"]["xyz"] == [5.0, 10.0, 2.5] and win.spec["clip"]["x"] == [3, 25]
    assert part[ov]["region"]["lo"] == [2.5] * 3 and part[path]["waypoints"][1]["point"] == [15.0, 15.0, 5.0]
    assert width(win) == pytest.approx(wide, rel=0.02)
    assert "half as large" in text and "scaled along" in text and f"Part {number}" in text and ("you typed" in text) == bool(typed), text
    # the old file again: everything is where it was
    win.data.choose_tomogram("file:" + first if not first.startswith("file:") else first); loaded(app, win); quiet(app, win)
    assert win.spec["annotations"][0]["anchor"]["xyz"] == [10.0, 20.0, 5.0] and width(win) == pytest.approx(wide)
    assert "2 times as large" in win.msg_lbl.text() and not errors


def before_shape(win, first):
    return win.st.tomo_files[first]["arr"].shape if "arr" in win.st.tomo_files[first] else (48, 256, 256)


def test_a_padded_copy_says_what_was_reset_and_what_to_check(window, tmp_path):
    app, win, errors = window
    ov, path, one = settings(app, win, 0.85); ids = [p["id"] for p in win.spec["shots"]]
    win.load(paths=[other(win, tmp_path, "padded")]); loaded(app, win); quiet(app, win); text = win.msg_lbl.text()
    assert win.spec["clip"] is None and win.spec["annotations"][0]["anchor"]["xyz"] == [10.0, 20.0, 5.0] and win.spec["data"]["voxel_size_nm"] == 0.85
    assert "another size" in text and "Reset: the clip box" in text and "an arrow" in text, text
    assert all(f"Part {ids.index(i) + 1}" in text for i in (ov, path, one)) and not errors, text


def test_a_binned_copy_while_half_size_is_shown(window, tmp_path):
    """The factor is that of the files: Open smaller is counted already."""
    app, win, errors = window
    settings(app, win, 0.85); p = other(win, tmp_path, "binned"); wide = width(win); win.bin_volume(2); loaded(app, win); quiet(app, win)
    win.load(paths=[p]); loaded(app, win); quiet(app, win)
    assert win.spec["annotations"][0]["anchor"]["xyz"] == [2.5, 5.0, 1.25] and width(win) == pytest.approx(wide, rel=0.03) and not errors
