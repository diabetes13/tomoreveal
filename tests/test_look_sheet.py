"""PLAN-looks Phase 0.2: the hidden look-sheet command (the same view in every look, and turned by 20 degrees)."""
import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import look_sheet as ls


def test_turned_moves_the_camera_by_twenty_degrees():
    s = {"pose": {"tilt": 60.0, "az": 10.0, "dist": 5.0}}
    assert ls.turned(s)["pose"]["az"] == 30.0 and s["pose"]["az"] == 10.0  # (the frame itself is not changed)
    free = {"pose": {"pos": [1.0, 0.0, 0.0], "focal": [0.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0]}}
    p = ls.turned(free)["pose"]
    assert np.allclose(p["pos"], [np.cos(np.radians(20)), np.sin(np.radians(20)), 0]) and np.allclose(p["up"], [0, 0, 1])


def test_the_sheet_has_a_row_per_look_and_two_columns(demo, needs_3d):
    st = tr.Studio(headless=True)
    st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    spec = tr.default_spec(st.ds); ren = st.ensure_renderer()
    sheet, looks = ls.make_sheet(ren, spec, st.ds, (160, 90), ["classic", "soft"], log=lambda *a: None)
    assert looks == ["classic", "soft"] and sheet.size == (320, 2 * (90 + 34))
    a = np.asarray(sheet)
    left, right = a[34:124, :160], a[34:124, 160:]
    assert not np.array_equal(left, right)  # the turned picture differs
    assert "look" not in spec  # each look is drawn on a copy of the settings
    with pytest.raises(tr.UserError):
        ls.make_sheet(ren, spec, st.ds, (160, 90), ["nosuchlook"])

