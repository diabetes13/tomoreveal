"""PLAN-looks 10.6: fills in the window: the Fills list in the Structures step, + Add fill, a fill's inspector page
(fits 360 px), one Undo step per change, masks made in a thread, and the Fill tool (seen from above: a leak is
refused with its mark; a region drawn)."""
import numpy as np
import pytest

from tomoreveal import fills as F
import tomoreveal.gui_fills as gf

QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def _settle(app, win):
    for _ in range(6):
        gf.wait(win); pump(app)
        win.prev_timer.stop(); win.do_preview(); pump(app)
        if not getattr(win.st.ren, "fills_pending", None) and getattr(win, "_fill_thread", None) is None:
            return


def test_fill_the_inside_in_the_window(window, monkeypatch, tmp_path):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    ves = next(c["key"] for c in win.st.ds.classes.values() if c["name"] == "vesicles")
    asked = {}

    def answer(w, choices, start):
        asked.update(choices=dict(choices), start=list(start))
        return {"keys": [ves], "method": "auto", "bridge_nm": 16.0}
    monkeypatch.setattr(gf, "ask_inside", answer)
    n0 = win.editor.history.pos
    gf.add_inside(win); pump(app)
    assert asked["start"] == [ves], "vesicle-like structures are ticked to begin with"
    assert all(not win.st.ds.classes[win.st.ds.id_of(k)].get("background") for k in asked["choices"])
    fl = F.fills_of(win.spec); assert len(fl) == 1 and fl[0]["source"]["structures"] == [ves]
    assert win.editor.history.pos == n0 + 1 and win.inspector.current() == "fill"
    assert fl[0]["id"] in win.fills_panel.rows and win.fills_panel.rows[fl[0]["id"]].isChecked()
    assert win.inspector.pages["fill"]["page"].minimumSizeHint().width() <= 360
    _settle(app, win)
    assert not win.st.ren.fills_pending, "the mask was made in the thread and handed to the renderer"
    win.fill_settings.fill(fl[0]["id"], force=True)
    assert "objects filled" in win.fill_settings.summary.text()
    # colour, legend: one Undo step each
    monkeypatch.setattr(gf, "ask_colour", lambda w, s: "#ff0000")
    win.fills_panel.pick_colour(fl[0]["id"]); pump(app)
    assert F.fills_of(win.spec)[0]["colour"] == "#ff0000" and win.editor.history.pos == n0 + 2
    win.editor.undo(); pump(app)
    assert F.fills_of(win.spec)[0]["colour"] is None
    win.fill_settings.change(lambda f: f.__setitem__("legend", "lumen"), now=True); pump(app)
    assert F.fills_of(win.spec)[0]["legend"] == "lumen"
    # the method map: every object in its method's colour; clicking one switches it off
    rgb, which, each = gf.method_map(win.spec, win.st.ds, F.fills_of(win.spec)[0])
    assert which.max() == len(each) > 0 and rgb.shape[:2] == win.st.ds.shape[1:]
    cid = next(c for _s, c, how in each if how is not None)
    gf.toggle_object(win, fl[0]["id"], cid); pump(app)
    objs = F.fills_of(win.spec)[0]["source"]["objects"]
    assert objs != "all" and cid not in objs
    gf.toggle_object(win, fl[0]["id"], cid); pump(app)
    assert F.fills_of(win.spec)[0]["source"]["objects"] == "all"
    # the eye, delete, undo
    win.fills_panel.set_on(fl[0]["id"], False); pump(app)
    assert F.fills_of(win.spec)[0]["on"] is False
    gf.select_fill(win, fl[0]["id"]); pump(app); win.fill_settings.delete(); pump(app)
    assert not F.fills_of(win.spec) and win.selected_fill is None and win.inspector.current() != "fill"
    win.editor.undo(); pump(app)
    assert len(F.fills_of(win.spec)) == 1
    assert not errors, errors


def test_the_fill_tool_seen_from_above(window, monkeypatch, tmp_path):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    mode = gf.FillClick(); win.clicks.start(mode); pump(app)
    assert win.fresh is not None and win.fresh["kind"] == "above" and win.prev.box_mode == "line"
    ds = win.st.ds; nz = ds.shape[0]; z = 0.5 * (nz - 1)
    walls = F.wall_mask(win.spec, ds, "membranes").any(0)
    x = ds.shape[2] // 2; ys = np.nonzero(walls[:, x])[0]
    gaps = [(a, b) for a, b in zip(ys, ys[1:]) if b - a > 6]
    assert gaps, "free space between the demo's walls"
    y = int(sum(max(gaps, key=lambda g: g[1] - g[0])) // 2)
    (fx, fy), ok = win.st.ren.project(np.array([x, y, z], float)); assert ok
    n0 = win.editor.history.pos
    win.clicks.click(fx, fy); gf.wait(win); pump(app)
    # 2026-12-23 (the user): an open space ends where the segmentation ends (it was refused)
    assert len(F.fills_of(win.spec)) == 1 and win.editor.history.pos == n0 + 1 and "where the segmentation ends" in win.msg_lbl.text()
    win.editor.undo(); pump(app); assert not F.fills_of(win.spec)
    from scipy import ndimage as nd
    d = nd.distance_transform_edt(~F._hull(walls)); far = np.clip(np.unravel_index(int(d.argmax()), d.shape), 2, np.array(d.shape) - 3); assert d.max() > 3
    (ox, oy), _ = win.st.ren.project(np.array([*far[::-1], z], float))
    win.clicks.click(ox, oy); gf.wait(win); pump(app)
    assert not F.fills_of(win.spec) and "no walls round" in win.msg_lbl.text() and win._fill_leak is None
    gf.show_leak(win, np.ones(ds.shape[1:], bool), F.new_fill({"kind": "points", "points": [[x, y, z]]})); pump(app)
    assert win._fill_leak.any() and "isn't closed" in win.msg_lbl.text()  # (a project's older fill that runs out)
    # a closing line before the first click waits for it
    (ax, ay), _ = win.st.ren.project(np.array([x - 5, y - 3, z], float)); (bx, by), _ = win.st.ren.project(np.array([x + 5, y - 3, z], float))
    win.prev.stroke = [(ax, ay), (bx, by)]; win.clicks.lined(ax, ay, bx, by); pump(app)
    assert len(mode.lines) == 1 and len(mode.lines[0]) == 2
    win.prev.repaint(); pump(app)  # (the marks are painted without errors)
    win.clicks.end(); pump(app)
    assert win.fresh is None and win._fill_leak is None
    # a region drawn from above
    win.clicks.start(gf.FillRegion()); pump(app)
    pts = [np.array(p, float) for p in ([20, 20, z], [120, 20, z], [120, 120, z], [20, 120, z], [20, 22, z])]
    stroke = [tuple(win.st.ren.project(p)[0]) for p in pts]
    win.prev.stroke = stroke; win.clicks.lined(*stroke[0], *stroke[-1]); pump(app)
    fl = F.fills_of(win.spec)
    assert len(fl) == 1 and fl[0]["source"]["kind"] == "drawn" and len(fl[0]["source"]["polygon"]) >= 4
    assert win.clicks.mode is None and win.inspector.current() == "fill"
    assert not errors, errors
