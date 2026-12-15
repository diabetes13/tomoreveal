"""2026-12-13: clicking or drawing something new (a close-up of a region or an object, a slice region, a box cut) shows
a fresh scene of its own: turning and zooming it changes no part and not the main view (gui_fresh)."""
import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_drawing_a_new_region_uses_a_fresh_scene(window):
    app, win, errors = window
    from tomoreveal import gui_clicks as clk
    from tomoreveal.gui_fresh import FRESH
    win.show_step(win.STEP_MOVIE); pump(app)
    c = win.listed_structures(mesh_only=True)[0]
    win.add_focus({"class": c["key"]}, c["name"], win.spec["shots"][-1]["id"]); pump(app)
    fo = next(p for p in win.spec["shots"] if p["type"] == "focus")  # the playhead on a close-up
    win.select_part(fo["id"]); win.req = {"at": {"part": fo["id"], "u": 0.5}}; win.prev_timer.stop(); win.do_preview(); pump(app)
    import json
    before = json.dumps(win.spec, sort_keys=True); h0 = win.editor.history.pos
    win.clicks.start(clk.Region(None, fo["id"])); pump(app)
    assert win.fresh is not None and win.view_source() is win.fresh and win.view_part() is win.fresh
    assert "fresh view" in win.clicks.mode.message
    win.on_drag(40, 10); win.on_release(); win.on_wheel(240)  # turning and zooming the fresh view
    pump(app); win.editor.record_pending(); pump(app)
    assert win.fresh["view"]["zoom"] > 1.0 and json.dumps(win.spec, sort_keys=True) == before
    assert win.editor.history.pos == h0
    win.clicks.boxed(0.35, 0.35, 0.65, 0.65); pump(app)
    assert win.fresh is None and win.clicks.mode is None
    new = next(p for p in win.spec["shots"] if p["id"] == win.selected_part)
    assert new["type"] == "focus" and new.get("region") and new["id"] != fo["id"]
    assert win.editor.history.pos == h0 + 1
    win.clicks.start(clk.CutRegion()); pump(app); assert win.fresh["kind"] == "scene"
    win.clicks.escape(); pump(app); assert win.fresh is None
    assert not errors, errors


def test_a_slice_region_is_drawn_on_the_slice_from_the_top(window):
    app, win, errors = window
    from tomoreveal import gui_clicks as clk
    win.show_step(win.STEP_MOVIE); pump(app)
    first = win.spec["shots"][0]["id"]; win.req = {"at": {"part": first, "u": 0.5}}; win.prev_timer.stop(); win.do_preview(); pump(app)
    k = win.timeline.canvas.plan.frames[win.frame]["k"]
    win.clicks.start(clk.SliceRegion(None, first)); pump(app)
    assert win.fresh["kind"] == "slice" and win.fresh["k"] == k and win.fresh["view"]["tilt"] == 0.0
    win.clicks.boxed(0.3, 0.3, 0.7, 0.7); pump(app)
    p = next(x for x in win.spec["shots"] if x["id"] == win.selected_part)
    assert p["from"] == k and p["slice_region"]["x"][1] - p["slice_region"]["x"][0] > 10 and win.fresh is None
    assert not errors, errors


def test_path_points_are_clicked_on_a_fresh_scene(window):
    """2026-12-15: the part before a path through points may show nothing to click (a card here); the clicks go to a
    fresh scene with every structure, its view turns freely, and + Point from this view takes that view."""
    app, win, errors = window
    from tomoreveal import gui_clicks as clk, gui_points
    from tomoreveal import storyboard as sb
    import copy, json
    win.show_step(win.STEP_MOVIE); pump(app)
    card = sb.new_part("card", seconds=2)
    pts = sb.new_part("path", seconds=4, source=dict(kind="points", items=[]), waypoints=[], interp=2)
    win.spec["shots"] += [card, pts]; win.editor.commit(select=pts["id"]); pump(app)
    win.req = {"at": {"part": card["id"], "u": 0.5}}; win.prev_timer.stop(); win.do_preview(); pump(app)
    view0 = copy.deepcopy(win.spec["view"])
    win.clicks.start(clk.PathPoints(pts["id"])); pump(app)
    assert win.fresh is not None and win.fresh["kind"] == "scene" and win.view_source() is win.fresh
    win.on_click(0.5, 0.5); pump(app)
    part = win.parts_panel.part(pts["id"])
    assert len(part["waypoints"]) == 1 and win.clicks.mode is not None  # (more clicks follow until Esc)
    win.on_drag(60, 0); win.on_release(); pump(app); win.editor.record_pending(); pump(app)
    assert win.spec["view"] == view0  # turning the fresh view changed no view of the movie
    gui_points.add_from_view(win, pts["id"]); pump(app)
    part = win.parts_panel.part(pts["id"]); assert len(part["waypoints"]) == 2
    from tomoreveal.gui_paths import current_view
    import numpy as np
    C, F = current_view(win)
    assert np.allclose(part["waypoints"][1]["pos"], C, atol=1e-3)  # the fresh view's camera, not the card's
    assert win.st.ren.path_view and len(win.st.ren.path_view["marks"]) == 2  # the path shows on the fresh scene
    win.clicks.escape(); pump(app)
    assert win.fresh is None and win.spec["view"] == view0
    assert not errors, errors
