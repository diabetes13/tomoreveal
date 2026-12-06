"""PLAN-3.7 3.3 (R10, second half): a part may draw its membranes as flat sheets ("Smoother membranes: flat sheet").
The sheets are made in the helper process, never while a movie frame is drawn: the preview shows the usual surface
meanwhile, and a movie waits for them (with progress; Cancel stops them)."""
import os

import pytest

import tomoreveal as tr
from tomoreveal import flat_process as fp
from tomoreveal import storyboard as sb
from tomoreveal.volumes import FLAT
from test_movie_output import make, movie_file, problems_of, run_for, window  # noqa: F401 (fixture)

SIZE = (320, 180)


def is_flat(m):
    return m is not None and "thickness" in m.field_data


@pytest.fixture(scope="module")
def plain(demo, needs_3d, tmp_path_factory):
    """A Studio of its own; the membrane keeps its ordinary surface."""
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", str(tmp_path_factory.mktemp("data")))
    st = tr.Studio(headless=True)
    st.load([demo["tomogram"], demo["labels"]], log=lambda *a: None)
    ds = st.ds; k = next(k for k, c in ds.classes.items() if c["name"] == "membrane")
    spec = tr.default_spec(ds); spec["style"].update(legend=False, slice_label=False)
    assert not is_flat(ds.meshes[k])
    return st, k, ds.key_of(k), spec


def frame_of(spec, ds, part, u=0.5):
    plan = sb.build_plan(spec, ds); start, count = sb.main_range(plan, part["id"])
    return plan.frames[start + int((count - 1) * u)]


def two_parts():
    a = sb.new_part("overview", motion="none", seconds=1); a["look"] = {"soften": FLAT}
    return a, sb.new_part("overview", motion="none", seconds=1)


def test_flat_sheet_is_a_choice_per_part():
    assert ("flat sheet", FLAT) in sb.PART_LOOK["soften"]


def test_a_part_draws_its_membranes_flat_and_the_next_part_does_not(plain):
    st, k, key, spec0 = plain; ren = st.ren; ds = st.ds
    a, b = two_parts(); spec = dict(spec0, shots=[a, b])
    try:
        ren.surface_async = True; ren.surfaces_pending = set()
        ren.draw(frame_of(spec, ds, a), spec, SIZE)  # the window: asked for, the usual surface meanwhile
        assert (k, FLAT) in ren.surfaces_pending and ren.mesh_of(k) is ds.meshes[k]
        for kk, lvl in ren.surfaces_pending:  # what the window's worker does (every membrane of the demo)
            ds.make_surface(kk, lvl)
        ren.surfaces_pending = set()
        ren.draw(frame_of(spec, ds, a), spec, SIZE)
        assert is_flat(ren.mesh_of(k)) and not ren.surfaces_pending
        ren.draw(frame_of(spec, ds, b), spec, SIZE)
        assert ren.mesh_of(k) is ds.meshes[k] and not is_flat(ren.mesh_of(k))
        ren.surfaces_failed.add((k, FLAT)); ds._mesh_cache.clear()  # a cancelled sheet is not asked for again and again
        ren.draw(frame_of(spec, ds, a), spec, SIZE)
        assert (k, FLAT) not in ren.surfaces_pending and ren.mesh_of(k) is ds.meshes[k]
    finally:
        ren.surface_async = False; ren.surfaces_pending = set(); ren.surfaces_failed = set()


def test_a_closeup_in_a_flat_part_cuts_its_objects_out_of_the_sheet(plain):
    st, k, key, spec0 = plain; ren = st.ren; ds = st.ds
    f = sb.focus_shot({"class": key, "component": 1}, "one membrane"); f["look"] = {"soften": FLAT}
    spec = dict(spec0, shots=[f]); ds.make_surface(k, FLAT)
    try:
        ren.surface_async = True; ren.pieces_pending = set()
        ren.show(frame_of(spec, ds, f, 0.9), spec, SIZE)
        assert (k, (1,), "item", FLAT) in ren.pieces_pending and ren.comp_actors[(k, 1)]._plain
        for kk, cids, kind, lvl in sorted(ren.pieces_pending, key=str):
            ds.flat_piece(kk, cids, kind, lvl)
        ren.pieces_pending = set()
        ren.show(frame_of(spec, ds, f, 0.9), spec, SIZE)
        assert not ren.comp_actors[(k, 1)]._plain and is_flat(ren.comp_actors[(k, 1)]._shown_mesh)
        assert not ds.piece_ready(k, (1,), "item")  # the structure's own (not flat) pieces are another thing
    finally:
        ren.surface_async = False; ren.pieces_pending = set()


def test_the_command_line_movie_makes_the_sheet_at_once(plain, tmp_path):
    st, k, key, spec0 = plain; ds = st.ds
    a, b = two_parts(); spec = dict(spec0, shots=[a, b]); spec["output"] = dict(spec0["output"], fps=4)
    for p in (a, b):
        p["seconds"] = 0.5
    tr.render_movie(st.ren, spec, str(tmp_path / "m.mp4"))
    assert os.path.isfile(tmp_path / "m.mp4") and ds.surface_ready(k, FLAT)


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    """Surfaces kept on disk by earlier tests would make the sheet at once."""
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "fresh-data"))


def flat_first_part(win):
    """The first part draws membranes as flat sheets; structure 1 (the demo's two wavy sheets) is ticked as a membrane."""
    ds = win.st.ds; k = ds.id_of(ds.key_of(1))
    for kk in ds.classes:
        win.spec["classes"][ds.key_of(kk)]["membrane"] = kk == k
    win.spec["shots"][0]["look"] = {"soften": FLAT}
    ds._mesh_cache.clear()
    return k


def test_make_movie_waits_for_the_parts_flat_sheets(fresh, window):
    app, win, errs = window
    k = flat_first_part(win); statuses = []
    real = win.status_lbl.setText
    win.status_lbl.setText = lambda t: (statuses.append(t), real(t))[1]
    said = make(app, win)
    assert os.path.isfile(movie_file(win)) and not problems_of(said), said
    assert any(t.startswith("Flat sheet for") for t in statuses), statuses[:20]
    assert win.st.ds.surface_ready(k, FLAT) and not errs, errs


def test_cancel_while_the_movie_waits_for_a_flat_sheet(fresh, window, monkeypatch):
    app, win, errs = window
    real = fp.FlatHelper.make
    monkeypatch.setattr(fp.FlatHelper, "make", lambda self, *a, **kw: real(self, *a, **dict(kw, sleep=30)))
    flat_first_part(win); win.make_movie()
    import time
    end = time.monotonic() + 60
    while "Flat sheet" not in win.status_lbl.text() and time.monotonic() < end:
        app.processEvents()
    assert "Flat sheet" in win.status_lbl.text() and win.job is None
    t0 = time.monotonic(); win.cancel_render()
    assert win.gen is None and time.monotonic() - t0 < 5  # the helper is ended at once
    run_for(app, 0.5)
    assert win.job is None and not os.path.exists(movie_file(win)) and not errs, errs


def test_the_preview_shows_progress_then_the_sheet(fresh, window):
    app, win, errs = window
    k = flat_first_part(win); pid = win.spec["shots"][0]["id"]; win.select_part(pid)

    def show_flat_part():  # a frame in the middle of that part
        plan = sb.build_plan(win.spec_for(), win.st.ds); start, count = sb.main_range(plan, pid)
        win.req = {"t": (start + count // 2) / max(1, len(plan.frames) - 1)}; win.prev_timer.stop(); win.do_preview()
    show_flat_part(); run_for(app, 0.2)
    notes = [win.prev.note.text()]
    import time
    end = time.monotonic() + 120
    while not win.st.ds.surface_ready(k, FLAT) and time.monotonic() < end:
        app.processEvents(); notes.append(win.prev.note.text())
    run_for(app, 1.0)
    assert any("flat sheet" in n.lower() for n in notes), set(notes)
    assert "Flat sheet for" in win.msg_lbl.text() and "ready" in win.msg_lbl.text()
    show_flat_part()
    assert is_flat(win.st.ren.mesh_of(k)) and not errs, errs
