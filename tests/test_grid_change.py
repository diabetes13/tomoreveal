"""Plan fix3, E-03: another size of the same data (Open smaller) keeps every setting that holds a place. A range never loses a
slice and an end at the edge stays at the edge; points and the pan come back exactly."""
import copy

import pytest

from tomoreveal.parts import bin_spec
from tomoreveal.volumes import binned_shape

SHAPE = (41, 97, 83)  # (z, y, x), odd: half size has no place for the last slice


def settings():
    nz, ny, nx = SHAPE
    return {"classes": {}, "clip": {"x": [7, nx - 1], "y": [0, 53], "z": [3, nz - 1]}, "z_range": [5, nz - 1],
            "view": {"pan": [3.5, -7.25, 1.0]},
            "annotations": [{"id": "a", "anchor": {"xyz": [11.0, 13.0, 17.0]}}],
            "cuts": [{"id": "c", "shape": "box", "box": {"x": [9, 45], "y": None, "z": [1, nz - 1]}, "applies_to": "all"}],
            "fills": [{"id": "f", "source": {"kind": "drawn", "polygon": "all", "z": [3, nz - 1]}}],
            "shots": [{"id": "p", "type": "slide", "from": 5, "to": nz - 1, "slice_region": {"x": [11, 31], "y": [21, ny - 1]}},
                      {"id": "q", "type": "slide", "from": nz - 1, "to": 7}, {"id": "r", "type": "slide", "from": 9, "to": 9},
                      {"id": "s", "type": "slide", "from": "first", "to": 21}]}


def ranges(s):
    b = s["cuts"][0]["box"]; p, q, _r, u = s["shots"]
    return [s["clip"]["x"], s["clip"]["y"], s["clip"]["z"], s["z_range"], b["x"], b["z"], s["fills"][0]["source"]["z"], [p["from"], p["to"]],
            p["slice_region"]["x"], p["slice_region"]["y"], [q["to"], q["from"]], [0, u["to"]]]


def through(s, sizes):
    s = copy.deepcopy(s); now = 1
    for b in sizes:
        bin_spec(s, now / b, binned_shape(SHAPE, b), binned_shape(SHAPE, now)); now = b
    return s


@pytest.mark.parametrize("sizes, longer", [((2, 1), 3), ((4, 1), 9), ((2, 4, 2, 1), 9), ((2, 1) * 10, 3)])
def test_ranges_never_lose_a_slice(sizes, longer):
    old, new = settings(), through(settings(), sizes); n = {SHAPE[0] - 1, SHAPE[1] - 1, SHAPE[2] - 1}
    for a, b in zip(ranges(old), ranges(new)):
        assert b[0] <= a[0] and b[1] >= a[1], (a, b)
        assert (a[0] - b[0]) + (b[1] - a[1]) <= longer and (a[1] not in n or b[1] == a[1]) and (a[0] or not b[0]), (a, b)
    assert new["view"] == old["view"] and new["annotations"] == old["annotations"]
    assert new["shots"][2]["from"] == new["shots"][2]["to"] and new["shots"][3]["from"] == "first", "one slice stays one slice"


from test_background import loaded  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_half_size_and_back_keeps_the_settings_in_the_window(window, monkeypatch):
    app, win, errors = window
    nz, ny, nx = win.st.ds.shape; sp = win.spec
    sp["clip"] = {"x": [7, nx - 1], "y": [5, 73], "z": [0, nz - 1]}; sp["z_range"] = [3, nz - 1]; sp["view"]["pan"] = [3.5, -7.25, 1.0]
    p = next(q for q in sp["shots"] if q["type"] == "slide"); p["from"], p["to"] = nz - 1, 5
    win.editor.commit()
    monkeypatch.setattr(win.st, "set_bin", (lambda real: lambda b, **k: (_ for _ in ()).throw(RuntimeError("no memory")))(win.st.set_bin))
    before = win.spec_key(); win.bin_volume(2); loaded(app, win); assert win.spec_key() == before, "a job that fails changes nothing"
    monkeypatch.undo()
    win.bin_volume(2); loaded(app, win); sp = win.spec; mz = win.st.ds.shape[0]
    assert sp["clip"] is not None and sp["clip"]["x"][1] == win.st.ds.shape[2] - 1 and sp["z_range"] == [1, mz - 1]
    assert sp["view"]["pan"] == [1.75, -3.625, 0.5] and win.editor.history.can_undo
    win.bin_volume(1); loaded(app, win); sp = win.spec; p = next(q for q in sp["shots"] if q["type"] == "slide")
    assert sp["view"]["pan"] == [3.5, -7.25, 1.0] and sp["z_range"] == [3, nz - 1] and [p["from"], p["to"]] == [nz - 1, 5]
    assert sp["clip"]["x"] == [7, nx - 1] and sp["clip"]["y"] == [5, 73]  # (nothing changed at half size: exactly as it was)
    assert not errors, errors


def test_settings_that_could_not_be_scaled_are_reset(window, monkeypatch):
    from tomoreveal import storyboard
    app, win, errors = window
    win.spec["z_range"] = [3, 9]; win.editor.commit()
    monkeypatch.setattr(storyboard, "bin_spec", lambda *a, **k: 1 / 0)
    win.bin_volume(2); loaded(app, win)
    assert win.spec["z_range"] is None and "ZeroDivisionError" in win.msg_lbl.text() and not errors, errors
