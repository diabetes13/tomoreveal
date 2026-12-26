"""2026-12-23, the user: "for the filling option see if you can make it more user friendly ... if it's not a closed
segmentation assume the ends of the entire model is where you would finish it"."""
import numpy as np
import pytest

from tomoreveal import fills as F
import tomoreveal.gui_fills as gf
from test_navigate import pump, window  # noqa: F401 (fixture)


def _cell(nz=30, ny=160, nx=200, missing=()):
    """Two bent walls that leave the picture at the left and right: a rod-shaped cell cut by the edges."""
    a = np.zeros((nz, ny, nx), bool); x = np.arange(10, nx - 10)
    for z in range(nz):
        y0 = (45 + 12 * np.sin(x / 60.0)).astype(int); y1 = y0 + 70
        for d in (0, 1, 2):
            if z not in missing:
                a[z, y0 + d, x] = True
            a[z, y1 + d, x] = True
    inside = np.zeros_like(a)
    for i, xx in enumerate(x):
        inside[:, y0[i] + 3:y1[i], xx] = True
    return a, inside


def _iou(a, b):
    return (a & b).sum() / (a | b).sum()


def test_a_cell_wall_that_leaves_the_picture_is_filled_up_to_its_ends():
    a, want = _cell()
    got = F.open_ends(a, 1.0, 16.0)
    assert not (got & a).any() and _iou(got, want) > 0.88
    assert not got[:, :, :6].any() and not got[:, :, -6:].any()  # (not past the ends of the wall)


def test_where_the_wall_was_not_segmented_the_inside_stays_as_it_is():
    a, want = _cell(missing=range(18, 24))
    got = F.open_ends(a, 1.0, 16.0)
    assert _iou(got[18:24], want[18:24]) > 0.8 and _iou(got[:15], want[:15]) > 0.85


def test_a_straight_sheet_or_many_specks_have_no_inside():
    a = np.zeros((10, 100, 100), bool); a[:, 50:53, 5:95] = True
    assert not F.open_ends(a, 1.0, 16.0).any()
    assert not F.open_ends(np.zeros((5, 20, 20), bool), 1.0).any()


def test_a_click_in_an_open_space_is_closed_where_the_walls_end():
    a, want = _cell()
    with pytest.raises(F.Leak):
        F.flood(a, a, [100, 85, 15], 1.0)
    got = F.flood_open(a, a, [100, 85, 15], 1.0, 16.0)
    assert _iou(got, want) > 0.85
    line = [[[100, 30], [100, 150]]]  # (a line ends it there)
    half = F.flood_open(a, a, [60, 85, 15], 1.0, 16.0, line)
    assert half[:, :, 110:].sum() < 0.05 * half.sum() and half[15, 85, 60]
    with pytest.raises(F.Leak):
        F.flood_open(a, a, [100, 4, 15], 1.0, 16.0)  # (outside the walls)


def test_older_fills_stay_as_they_were():
    f = F.new_fill({"kind": "inside", "structures": ["a#1"], "objects": "all"}); assert f["open"] is True
    old = {k: v for k, v in f.items() if k != "open"}
    assert F.compute_key(old, "x") == F.compute_key(dict(old, open=False), "x") != F.compute_key(f, "x")
    c = np.zeros((6, 40, 40), bool); yy, xx = np.mgrid[:40, :40]; r = np.hypot(yy - 20, xx - 20)
    c[:] = (r > 12) & (r < 15) & ~((xx > 20) & (abs(yy - 20) < 11))  # a wide-open C
    assert F.inside_object(c, ~c, 1.0, 4.0, True, "auto", 8)[1] is None
    assert F.inside_object(c, ~c, 1.0, 4.0, True, "auto", 8, ends=True)[1] == "ends"


def test_what_walls_are_called():
    assert all(F.wall_like(n) for n in ("OM", "IM", "Slayer", "S-layer", "cell wall", "PG"))
    assert not any(F.wall_like(n) for n in ("Ribosomes", "actin", "flagella"))
    assert not F._one_open_shape("Flagella", 0, 100) and F._one_open_shape("IM", 10, 100) and not F._one_open_shape("IM", 80, 100)


def test_fill_inside_from_a_structures_menu_and_page(window, tmp_path, monkeypatch):
    app, win, errs = window
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    from tomoreveal.gui_structures import menu_for
    ds = win.st.ds; mem = next(c["key"] for c in ds.classes.values() if c["name"] == "membrane")
    win.show_step(win.STEP_STRUCTURES); pump(app); h = win.editor.history.pos
    next(a for a in menu_for(win, mem).actions() if a.text() == "Fill inside").trigger()
    gf.wait(win); pump(app)
    fs = F.fills_of(win.spec); assert len(fs) == 1 and win.editor.history.pos == h + 1
    assert "closed where the segmentation ends" in win.msg_lbl.text()  # (two sheets: the space between them)
    m, rep = F.compute(win.spec, ds, fs[0]); assert rep["whole"] == 1 and m.mean() > 0.1
    assert win.inspector.pages["fill"]["page"].minimumSizeHint().width() <= 360
    win.select_structure(mem); pump(app); win.sfill_btn.click(); pump(app)
    assert len(F.fills_of(win.spec)) == 1 and "already" in win.msg_lbl.text()  # (its settings, not a second one)
    ves = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    gf.add_one(win, ves); gf.wait(win); pump(app)
    assert "objects filled" in win.msg_lbl.text() and not errs, errs


def test_the_dialog_says_what_it_will_fill(window, tmp_path, monkeypatch):
    app, win, errs = window
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path))
    names = {c["key"]: c["name"] for c in win.st.ds.classes.values() if not c.get("background")}
    mem = next(k for k, n in names.items() if n == "membrane")
    d = gf.InsideDialog(win, list(names.items()), [mem]); d.timer.stop(); d._count(); gf.wait(win); pump(app)
    assert "1 open shape can be filled" in d.summary.text() and d.ok.isEnabled() and d.how.currentData() == "auto"
    d.deleteLater(); assert not errs, errs
