"""Additions of 2026-12-24: ready-made movies, the contact sheet, and the check for parts that show nothing."""
import copy
import json

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import contact_sheet as cs, ready_made as rm, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


@pytest.mark.parametrize("kind", [k for k, _, _ in rm.KINDS])
def test_every_ready_made_movie_plays(studio, kind):
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"] = rm.make(kind, spec, ds, "Demo")
    json.dumps(spec); plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert not plan.problems and len({p["id"] for p in spec["shots"]}) == len(spec["shots"])
    assert {f["part"] for f in plan.frames} >= {p["id"] for p in spec["shots"]}
    secs = len(plan.frames) / plan.fps
    assert {"tour": (25, 60), "teaser": (12, 18), "loop": (11, 14)}[kind][0] <= secs <= {"tour": (25, 60), "teaser": (12, 18), "loop": (11, 14)}[kind][1]


def test_the_tour_visits_every_structure_and_picks_one_object(studio):
    ds = studio.ds; spec = tr.default_spec(ds); shots = rm.make("tour", spec, ds, "Demo")
    close = [p for p in shots if p["type"] == "focus"]
    assert [p["caption"] for p in close] == [n for _, _, n in rm.shown_structures(spec, ds)]
    ves = next(p for p in close if p["caption"] == "vesicles"); mem = next(p for p in close if p["caption"] == "membrane")
    assert ves["target"].get("component"), "one vesicle, not all of them"
    lo, hi = ds.target_box(ves["target"], pad=False); assert min(lo[:2]) > 1 and hi[0] < ds.shape[2] - 2
    assert mem["target"]["class"] and all(p["others"]["opacity"] < 1 for p in close)
    hidden = copy.deepcopy(spec); hidden["classes"][ves["target"]["class"]]["show"] = False
    assert "vesicles" not in [p.get("caption") for p in rm.make("tour", hidden, ds)]


def test_the_loop_ends_where_it_began(studio):
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"] = rm.make("loop", spec, ds); spec["return_to_overview"] = False
    fr = sb.build_plan(spec, ds).frames; a, b = fr[0]["pose"], fr[-1]["pose"]
    assert abs((b["az"] - a["az"]) % 360.0) < 1e-6 or abs((b["az"] - a["az"]) % 360.0 - 360.0) < 1e-6
    step = np.diff([f["pose"]["az"] for f in fr]); assert np.allclose(step, step[0], atol=1e-6), "an even speed"


def test_in_the_window(window, tmp_path, monkeypatch):
    import tomoreveal.gui_still as gs
    from PIL import Image
    app, win, errors = window; before = json.dumps(win.spec["shots"])
    loop = QtCore.QEventLoop(); win.ready_acts["tour"].trigger(); win.worker.finished.connect(loop.quit)
    if win.worker.isRunning():
        loop.exec()
    pump(app, 40)
    assert win.spec["shots"][0]["type"] == "card" and len(win.spec["shots"]) >= 7 and win.spec["return_to_overview"] is False
    monkeypatch.setattr(gs, "ask_sheet", lambda w: str(tmp_path / "sheet.png")); win.prev_timer.stop(); win.do_preview()
    assert gs.save_sheet(win) == str(tmp_path / "sheet.png")
    im = Image.open(tmp_path / "sheet.png"); assert im.size[0] == 3000 and np.asarray(im).std() > 10
    win.editor.undo(); pump(app); assert json.dumps(win.spec["shots"]) == before and not errors


def test_a_part_that_shows_nothing_is_named(studio):
    from tomoreveal.gui_preflight import empty_parts
    ds = studio.ds; spec = tr.default_spec(ds); plan = sb.build_plan(copy.deepcopy(spec), ds); assert empty_parts(spec, ds, plan) == []
    p = spec["shots"][2]; p["tomogram"] = dict(mode="hidden", opacity=0.4, fade=0.0)
    p["each"] = {c["key"]: "hide" for c in ds.classes.values()}
    assert empty_parts(spec, ds, sb.build_plan(copy.deepcopy(spec), ds)) == [p["id"]]


def test_the_tours_title_dissolves_into_the_movie(studio):
    from tomoreveal import look as lk
    ds = studio.ds; spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); spec["shots"] = rm.make("tour", spec, ds, "my_cell_01")
    card = spec["shots"][0]; assert card["blocks"][0]["text"] == "my cell 01" and card["background"]["color"] == spec["style"]["bg"]
    fr = sb.build_plan(spec, ds).frames; size = (320, 180)
    means = [float(studio.ren.draw(f, spec, size).mean()) for f in fr[70:100:2]]
    assert max(abs(a - b) for a, b in zip(means, means[1:])) < 25, "no hard jump from the title to the movie"


def test_clear_colours_for_every_structure(window):
    from tomoreveal import gui_structures as gs
    from tomoreveal.common import CLEAR_COLOURS
    app, win, errors = window; before = {k: c["color"] for k, c in win.spec["classes"].items()}
    k = list(win._grid_rows)[0]; next(a for a in gs.menu_for(win, k).actions() if a.text() == "Give all clear colours").trigger(); pump(app)
    now = [win.spec["classes"][c["key"]]["color"] for c in win.listed_structures() if not c.get("background")]
    assert now == CLEAR_COLOURS[:len(now)] and len(set(CLEAR_COLOURS)) == len(CLEAR_COLOURS)
    win.editor.undo(); pump(app); assert {k: c["color"] for k, c in win.spec["classes"].items()} == before and not errors


def test_ready_made_movies_can_be_asked_for_again_and_again(window, monkeypatch):
    from tomoreveal import gui_movie as gm, gui_search as gs
    app, win, errors = window; seen = []
    monkeypatch.setattr(gm, "exec_menu", lambda menu, pos: (seen.append([a.text() for a in menu.actions()]), menu.deleteLater()))
    for _ in range(2):
        win.show_ready_made(); pump(app)
    assert seen == [[n for _, n, _ in rm.KINDS]] * 2 and [a.text() for a in win.ready_menu.actions()] == [n for _, n, _ in rm.KINDS]
    sub = [a for a in win.gallery.menu.actions() if a.menu() is not None][-1].menu(); assert [a.text() for a in sub.actions()] == [n for _, n, _ in rm.KINDS]
    assert gs.results(win, "tour")[0].kind == "A whole movie" and not errors


def test_the_tour_says_what_it_leaves_out(studio, monkeypatch):
    ds = studio.ds; spec = tr.default_spec(ds); assert rm.left_out(spec, ds) == []
    monkeypatch.setattr(rm, "MOST", 2); left = rm.left_out(spec, ds)
    close = [p["caption"] for p in rm.make("tour", spec, ds) if p["type"] == "focus"]
    assert len(close) == 2 and sorted(left + close) == sorted(n for _, _, n in rm.shown_structures(spec, ds))


def test_opening_a_project_while_an_empty_part_is_on_screen(window, tmp_path):
    from tomoreveal import project as pj
    app, win, errors = window; path = tmp_path / "mine.tomoreveal"; win.editor.add("hold"); pump(app); win.do_preview(); pump(app)
    ids = [p["id"] for p in win.spec["shots"]]; assert win.project.save_to(str(path))
    win.spec["shots"].insert(0, sb.new_part("slide_up", tomogram=dict(mode="hidden", opacity=0.4, fade=0.0))); win.editor.commit(); win.prev_timer.stop(); win.do_preview(); pump(app)
    assert win.preflight.state()["parts"] == "warn" or any(r[0] == "parts" and "shows nothing" in r[2] for r in win.preflight.checks())
    loop = QtCore.QEventLoop(); win.project.open(str(path), ask=False); win.worker.finished.connect(loop.quit)
    if win.worker.isRunning():
        loop.exec()
    pump(app, 40)
    assert [p["id"] for p in win.spec["shots"]] == ids and win.project.path == str(path) and win.project.pending is None and not errors
    assert [p["id"] for p in pj.read_project(str(path))["spec"]["shots"]] == ids


def test_specks_go_from_every_structure_at_once(window, monkeypatch):
    from tomoreveal import gui_structures as gs
    app, win, errors = window; ds = win.st.ds; keys = [c["key"] for c in win.listed_structures()]; seen = []
    k = next(k for k, c in ds.classes.items() if c["name"] == "particles"); before = json.dumps(win.spec["classes"]); n = np.sort(ds.components(k)[2][1:])
    assert gs.speck_size(ds, keys) >= 30
    monkeypatch.setattr(gs, "ask_specks", lambda w, start, note: seen.append((start, note)) or int(n[len(n) // 2]))
    next(a for a in gs.menu_for(win, keys[0]).actions() if a.text() == "Remove specks everywhere...").trigger()
    for _ in range(200):
        pump(app, 5)
        if win._surf_worker is None or not win._surf_worker.isRunning():
            break
    pump(app, 30); assert seen and all(win.spec["classes"][x]["min_object_voxels"] == int(n[len(n) // 2]) for x in keys)
    assert int(win.st.ds.param(k, "min_object_voxels")) == int(n[len(n) // 2])
    win.editor.undo(); pump(app); assert json.dumps(win.spec["classes"]) == before and not errors


def test_a_tour_dissolves_to_and_from_tiny_objects_far_away(tmp_path):
    """Two dots at opposite ends: the camera does not fly from one to the other through what lies between them."""
    import numpy as np
    import tomoreveal as tr
    from tomoreveal import ready_made as rm
    from tomoreveal.volumes import write_mrc
    lab = np.zeros((20, 120, 120), np.int8); lab[8:12, 10:16, 10:16] = 1; lab[8:12, 100:106, 100:106] = 2; lab[4:16, 5:115, 55:60] = 3; lab[4:16, 5:115, 65:70] = 4
    p = str(tmp_path / "labels.mrc"); write_mrc(p, lab, 10.0); st = tr.Studio(headless=True); st.add_files([p], log=lambda *a: None, make_renderer=False)
    ps = [q for q in rm.make("tour", tr.default_spec(st.ds), st.ds, "x") if q["type"] == "focus"]
    assert [(q.get("transition_in") or {}).get("kind") for q in ps] == [None, "dissolve", "dissolve", None]  # (to the long walls and between them)
