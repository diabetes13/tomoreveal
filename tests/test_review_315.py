"""The five important findings of the review of 3.15.0 (REVIEW-3.15.md, 2026-12-23): fills are cut with the structures
(1), a fill that can't be made is tried once and said (2), a fill is made again when what it is worked out from changes (8),
arrows keep their moment in groups played faster or slower (9), one broken fill does not stop the others (11)."""
import copy

import mrcfile
import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, cuts as cm, edits, fills as F, groups as G, look as lk, methods, storyboard as sb

pytest.importorskip("PySide6.QtCore")
import tomoreveal.gui_fills as gf  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)

SIZE = (480, 270)


# ---- 1. fills are cut with the structures
def _scene(ds, **fill):
    spec = tr.default_spec(ds); lk.apply_look(spec, "classic")
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="", bg="#ffffff")
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0, tilt=0)]
    nz = ds.shape[0]
    f = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, nz - 1]}, colour="#ff0000", **fill)
    f["source"]["polygon"] = [[0, 0], [ds.shape[2] - 1, 0], [ds.shape[2] - 1, ds.shape[1] - 1], [0, ds.shape[1] - 1]]
    spec["fills"] = [f]
    return spec


def _tinted(ren, ds, spec, **state):
    """(top, bottom): how many pixels the fill changes above and below the picture's middle (seen from above, x runs down)."""
    fr = sb.build_plan(copy.deepcopy(spec), ds).frames[3]; fr.update(state)
    a = ren.draw(fr, spec, SIZE).astype(int)
    spec = copy.deepcopy(spec); spec["fills"][0]["on"] = False
    d = np.abs(a - ren.draw(fr, spec, SIZE).astype(int)).max(2) > 12
    m = SIZE[1] // 2; gap = 22  # (pixels: the soft edge and the perspective)
    return int(d[:m - gap].sum()), int(d[m + gap:].sum())


def _right_half(ds, how):
    """A cut that keeps the half with large x, in each way a cut is drawn."""
    if how == "half":
        return cm.new_cut("half", ds.shape)  # (planes on the card)
    if how == "outside":  # a box taken away (cut on the processor)
        c = cm.new_cut("box", ds.shape, keep="outside"); c["box"] = {"x": [0, ds.shape[2] // 2], "y": None, "z": None}; return c
    if how == "tilted":
        c = cm.new_cut("half", ds.shape); c["tilted"] = {"tilt": 0.0, "turn": 0.02}; return c
    if how == "plane":
        c = cm.new_cut("plane", ds.shape); c["plane"]["normal"] = [1.0, 0.001, 0.0]; return c
    if how == "wedge":  # 180 degrees taken away: from +y round to -y
        c = cm.new_cut("wedge", ds.shape); c.update(angle=180.0, start=90.0); return c
    c = cm.new_cut("slab", ds.shape); c["width"] = ds.shape[2] / 2.0
    c["plane"]["point"] = [ds.shape[2] * 0.75, ds.shape[1] / 2.0, ds.shape[0] / 2.0]; return c


@pytest.mark.parametrize("how", ["half", "outside", "tilted", "plane", "wedge", "slab"])
@pytest.mark.parametrize("in_3d", ["cloud", "always"])
def test_a_fill_is_cut_with_the_structures(studio, how, in_3d):
    ds, ren = studio.ds, studio.ren
    spec = _scene(ds, in_3d=in_3d); whole = _tinted(ren, ds, spec, slice=0.0)
    assert min(whole) > 2000, "without a cut the fill shows on both sides"
    spec["cuts"] = [_right_half(ds, how)]
    top, bottom = _tinted(ren, ds, spec, slice=0.0)
    assert top < 0.02 * whole[0] and bottom > 0.7 * whole[1], (how, top, bottom, whole)
    spec["cuts"] = []
    again = _tinted(ren, ds, spec, slice=0.0)
    assert again == pytest.approx(whole, abs=5), "without the cut the whole fill is back"


def test_a_tint_goes_with_the_cut_slice(studio):
    ds, ren = studio.ds, studio.ren
    k = ds.shape[0] // 2; st = dict(slice=1.0, k=k, reveal=True)
    spec = _scene(ds, in_3d="cut"); whole = _tinted(ren, ds, spec, **st)
    assert min(whole) > 2000
    spec["cuts"] = [_right_half(ds, "half")]
    top, bottom = _tinted(ren, ds, spec, **st)
    assert top < 0.02 * whole[0] and bottom > 0.7 * whole[1]


def test_a_cut_of_one_structure_cuts_only_its_own_fills():
    ves, mem = "f#1", "f#2"
    c = cm.new_cut("half", (10, 20, 20), applies_to=[ves])
    inside = lambda k: F.new_fill({"kind": "inside", "structures": [k], "objects": "all"})  # noqa: E731
    around = F.new_fill({"kind": "around", "from": None, "leave_out": []})
    assert F.cut_by(c, inside(ves), [ves, mem]) and not F.cut_by(c, inside(mem), [ves, mem])
    assert not F.cut_by(c, around, [ves, mem]), "the space around stays while one of two structures is cut"
    assert F.cut_by(dict(c, applies_to=[ves, mem]), around, [ves, mem]) and F.cut_by(dict(c, applies_to="all"), around, [ves, mem])
    assert not F.cut_by(dict(c, applies_to=["slice"]), around, [ves, mem])


# ---- 2 and 11. a fill that can't be made
def _settle(app, win, n=8):
    for _ in range(n):
        gf.wait(win); pump(app); win.prev_timer.stop(); win.do_preview(); pump(app)
        if not getattr(win.st.ren, "fills_pending", None) and getattr(win, "_fill_thread", None) is None:
            return


def _two_fills(win):
    ds = win.st.ds; k = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    good = F.new_fill({"kind": "drawn", "polygon": "all", "z": [0, ds.shape[0] - 1]}, name="Good")
    bad = F.new_fill({"kind": "inside", "structures": [k], "objects": "all"}, name="Bad")
    return bad, good


def test_a_failing_fill_is_tried_once_and_said_and_the_others_are_made(window, monkeypatch, tmp_path):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    bad, good = _two_fills(win); tried = []; real = F.compute

    def compute(spec, ds, f, cancelled=None):
        if f["id"] == bad["id"]:
            tried.append(1); raise MemoryError()
        return real(spec, ds, f, cancelled)
    monkeypatch.setattr(F, "compute", compute)
    said = []; say = win.say
    monkeypatch.setattr(win, "say", lambda text, *a, **kw: (said.append(text), say(text, *a, **kw))[1])
    win.spec["fills"] = [bad, good]; win.do_preview(); pump(app); _settle(app, win)
    for _ in range(4):
        win.prev_timer.stop(); win.do_preview(); pump(app); gf.wait(win); pump(app)
    assert len(tried) == 1, "not tried again and again"
    about = [t for t in said if "Bad" in t]
    assert len(about) == 1 and "memory" in about[0], said
    assert any(v.GetVisibility() for v in win.st.ren.fill_clouds.values()), "the good fill is made"
    assert not errors, errors


@pytest.mark.parametrize("why", ["object gone", "file off", "damaged"])
def test_a_between_fill_that_lost_its_objects_is_left_out(studio, why):
    ds = studio.ds; spec = tr.default_spec(ds); key = next(iter(ds.classes.values()))["key"]
    b = {"object gone": [key, 99999], "file off": ["elsewhere#1", 1], "damaged": None}[why]
    spec["classes"].setdefault("elsewhere#1", dict(spec["classes"][key]))  # (switched off in Data: its settings stay)
    f = F.new_fill({"kind": "between", "a": [key, 1], "b": b})
    m, rep = F.compute(spec, ds, f)
    assert m is None and rep["skipped"]
    assert isinstance(methods.paragraph(dict(spec, fills=[f]), ds, methods.sources(studio)), str)


def test_a_between_fill_that_lost_its_object_is_said_in_its_settings(window, monkeypatch, tmp_path):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    key = next(iter(win.st.ds.classes.values()))["key"]; _bad, good = _two_fills(win)
    lost = F.new_fill({"kind": "between", "a": [key, 1], "b": [key, 99999]}, name="Lost")
    win.spec["fills"] = [lost, good]; win.do_preview(); pump(app); _settle(app, win)
    assert not win.st.ren.fills_pending and any(v.GetVisibility() for v in win.st.ren.fill_clouds.values())
    win.show_step(win.STEP_STRUCTURES); gf.select_fill(win, lost["id"]); pump(app)
    from PySide6 import QtWidgets as QtW
    text = " ".join(x.text() for x in win.fill_settings.findChildren(QtW.QLabel) if not x.isHidden())
    assert "no longer there" in text
    assert win.inspector.pages["fill"]["page"].minimumSizeHint().width() <= 360
    assert not errors, errors


# ---- 8. what a fill is worked out from
def test_a_fill_follows_a_new_threshold_voxel_size_and_name(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    z, y, x = np.ogrid[:30, :60, :60]; r = np.sqrt((z - 15) ** 2 + (y - 30) ** 2 + (x - 30) ** 2)
    a = np.zeros((30, 60, 60), np.float32); a[(r > 10) & (r < 12)] = 0.6; a[(r > 4) & (r < 6)] = 0.3
    p = str(tmp_path / "scores.mrc")
    with mrcfile.new(p) as m:
        m.set_data(a); m.voxel_size = 10.0
    st = tr.Studio(headless=True); st.add_files([p], as_features=[p], log=lambda *a: None, make_renderer=False)
    ds = st.ds; key = ds.key_of(1); spec = {"classes": {key: {"name": "thing"}}}
    f = F.new_fill({"kind": "inside", "structures": [key], "objects": "all"})
    st.set_threshold(key, 0.5); one, _ = F.compute(spec, ds, f)
    st.set_threshold(key, 0.2); two, _ = F.compute(spec, ds, f)
    assert not (two & F.occupied_of(ds)).any() and two.sum() < one.sum(), "made again for the new threshold"
    k0 = F.key_of(spec, ds, f)
    assert F.key_of(spec, ds, f) == k0
    assert F.key_of(dict(spec, data={"voxel_size_nm": 0.1}), ds, f) != k0, "bridged gaps are in nm"
    assert F.key_of({"classes": {key: {"name": "vesicle"}}}, ds, f) != k0, "vesicles are also filled when mostly surrounded"
    assert F.key_of({"classes": {key: {"name": "stuff"}}}, ds, f) == k0, "a name that changes nothing: the same fill"
    st.set_threshold(key, 0.5); assert F.key_of(spec, ds, f) != k0


# ---- 9. arrows in groups
def _arrow_movie(ds, speed):
    spec = tr.default_spec(ds); a = sb.new_part("overview", motion="none", seconds=6.0); b = sb.new_part("overview", motion="none", seconds=2.0)
    spec["shots"] = [a, b]
    arrow = _arrow(a["id"])
    spec["annotations"] = [arrow]
    if speed != 1.0:
        G.new_group(spec, a["id"], a["id"], speed)
    return spec, a, arrow


def _arrow(pid):
    a = an.new_text("Here", parts=[pid]); a["id"] = "arrow1"
    a["show"].update(start=4.0, end=5.5, fade=0.4, appear="fade")
    return a


def _share(plan, pid):
    """The stretch of the part an arrow shows in, as shares of its main frames."""
    fr = [f for f in plan.frames if f["part"] == pid and f["phase"] == "main"]
    on = [i for i, f in enumerate(fr) if "arrow1" in f.get("ann", {})]
    return (on[0] / len(fr), on[-1] / len(fr)) if on else None


@pytest.mark.parametrize("speed", [2.0, 0.5, 3.0])
def test_an_arrow_shows_at_the_same_moment_of_its_part_at_any_speed(studio, speed):
    ds = studio.ds; spec, a, _ = _arrow_movie(ds, 1.0); plain = _share(sb.build_plan(copy.deepcopy(spec), ds), a["id"])
    spec, a, _ = _arrow_movie(ds, speed); got = _share(sb.build_plan(copy.deepcopy(spec), ds), a["id"])
    assert plain is not None and got == pytest.approx(plain, abs=0.03)


def test_a_part_in_a_faster_group_is_split_at_the_playhead_with_its_arrows(studio):
    ds = studio.ds; spec, a, _ = _arrow_movie(ds, 2.0); plan = sb.build_plan(copy.deepcopy(spec), ds)
    s0, n = sb.main_range(plan, a["id"]); at = s0 + n // 2
    before = [(f.get("ann") or {}).get("arrow1") for f in plan.frames]
    edits.split_part(spec, ds, a["id"], at)
    assert [p["seconds"] for p in spec["shots"][:2]] == pytest.approx([3.0, 3.0], abs=0.1), "at the playhead"
    after = sb.build_plan(copy.deepcopy(spec), ds).frames
    n_after = sum(1 for f in after if f.get("ann")); assert abs(n_after - sum(1 for x in before if x)) <= 1


def test_the_timeline_of_a_faster_part_shows_and_moves_an_arrow_where_the_mouse_is(window):
    app, win, errors = window
    win.show(); win.show_step(win.STEP_MOVIE); pump(app)
    p = next(q for q in win.spec["shots"] if q["type"] == "overview"); p["seconds"] = 6.0
    win.spec["annotations"] = [_arrow(p["id"])]; G.new_group(win.spec, p["id"], p["id"], 2.0); win.editor.commit(); pump(app)
    assert win.parts_panel.rows[p["id"]]["dur"].text() == "3.0 s", "the list says how long it takes in the movie"
    cv = win.timeline.canvas; bar = next(b for b in cv.ann_bars() if b[0] == "arrow1")
    assert (bar[3] - bar[2]) == pytest.approx(0.75 * cv.plan.fps * cv.ppf, abs=2.5 * cv.ppf), "1.5 s of the part, played in 0.75 s"
    from PySide6 import QtCore as QtC
    from PySide6.QtTest import QTest
    y = int(cv.lanes_top() + 5); x = int((bar[2] + bar[3]) / 2); dx = -int(0.5 * cv.plan.fps * cv.ppf)
    QTest.mousePress(cv, QtC.Qt.LeftButton, QtC.Qt.NoModifier, QtC.QPoint(x, y))
    QTest.mouseMove(cv, QtC.QPoint(x + dx, y)); QTest.mouseRelease(cv, QtC.Qt.LeftButton, QtC.Qt.NoModifier, QtC.QPoint(x + dx, y)); pump(app)
    sh = an.find(win.spec, "arrow1")["show"]
    assert sh["start"] == pytest.approx(3.0, abs=0.16), "half a second of the movie is a second of the part"
    assert not errors, errors


def test_the_methods_say_where_a_clip_after_a_faster_group_is():
    a, b = sb.new_part("hold", seconds=10.0), sb.new_part("hold", seconds=4.0)
    clip = dict(id="c1", type="clip", path="/x/film.mp4", seconds=3.0, on=True)
    spec = {"shots": [a, b, clip]}; G.new_group(spec, a["id"], a["id"], 2.0)
    assert "seconds 9–12" in methods._clip_words(spec)[0]
