"""2026-12-13: cuts for moments of the movie, the clip box for all of it. A cut added while a part is selected is on in
that part only (`only_in`); a part's "Cuts in this part" adds or drops itself; the cut's "In the movie" row; the clip box
is the Cuts list's first entry, Whole movie, with a page of its own."""
import pytest

from tomoreveal import cuts as cm, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from PySide6 import QtWidgets  # noqa: E402
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_switched_keeps_the_two_ways_apart():
    a = dict(id="aaaa0001", shape="box", only_in=["p1"]); b = dict(id="bbbb0002", shape="box")
    spec = dict(cuts=[a, b], shots=[dict(id="p1"), dict(id="p2")])
    assert cm.switched(spec, a, "p2", True) is None and a["only_in"] == ["p1", "p2"]  # limited: its own list grows
    assert cm.switched(spec, a, "p1", False) is None and a["only_in"] == ["p2"]
    assert cm.switched(spec, b, "p1", False) == ["aaaa0001"] and "only_in" not in b  # every part: the part's own list
    spec["shots"][0]["cuts"] = {"on": ["aaaa0001"]}
    assert cm.switched(spec, b, "p1", True) is None
    assert cm.parts_of(a) == ["p2"] and cm.parts_of(b) is None


def test_a_cut_starts_in_the_selected_part_only(window):
    app, win, errors = window
    shots = win.spec["shots"]; pid, other = shots[1]["id"], shots[0]["id"]
    win.select_part(pid); pump(app)
    win.show_step(win.STEP_MOVIE); pump(app)
    win.cuts_panel.add("box"); pump(app)
    c = cm.cuts_of(win.spec)[-1]
    assert c["only_in"] == [pid] and "part 2" in win.cuts_panel.rows[c["id"]].text()
    frames = sb.build_plan(win.spec_for(), win.st.ds).frames
    assert all((c["id"] in f["cuts"]) == (f.get("part") == pid) for f in frames if f.get("part"))
    # the other part switches it on in its settings: the cut's own list grows
    win.select_part(other); pump(app); win.parts_panel.open(other); pump(app)
    box = next(b for b in win.inspector.pages["part"]["page"].findChildren(QtWidgets.QCheckBox) if b.property("cid") == c["id"])
    assert not box.isChecked()
    box.setChecked(True); win.editor.record_pending(); pump(app)
    c = cm.find(win.spec, c["id"]); assert sorted(c["only_in"]) == sorted([pid, other])
    assert c["id"] in cm.on_in(win.spec, shots[0])
    win.editor.undo(); pump(app)
    assert cm.find(win.spec, c["id"])["only_in"] == [pid]
    # In the movie: every part
    from tomoreveal.gui_cuts import select_cut
    win.show_step(win.STEP_MOVIE); select_cut(win, c["id"]); pump(app)
    every = next(b for b in win.inspector.pages["cut"]["page"].findChildren(QtWidgets.QCheckBox) if b.text().startswith("Every part"))
    assert not every.isChecked()
    every.setChecked(True); win.editor.record_pending(); pump(app)
    assert "only_in" not in cm.find(win.spec, c["id"]) and "every part" in win.cuts_panel.rows[c["id"]].text()
    assert win.inspector.pages["cut"]["page"].minimumSizeHint().width() <= 360
    assert not errors, errors


def test_without_a_part_selected_a_cut_is_on_everywhere(window):
    app, win, errors = window
    win.selected_part = None; win.show_step(win.STEP_MOVIE); pump(app)
    win.cuts_panel.add("wedge"); pump(app)
    assert "only_in" not in cm.cuts_of(win.spec)[-1]
    assert not errors, errors


def test_the_clip_box_is_the_whole_movie_cut(window):
    app, win, errors = window
    win.show_step(win.STEP_DATA); pump(app)
    win.clip_link.click(); pump(app)
    assert win.steps.currentIndex() == win.STEP_MOVIE and win.inspector.current() == "clip"
    assert win.cuts_panel.clip_btn.isChecked() and win.clip_s["x"].isVisibleTo(win)
    win.clip_s["x"].changed.emit(10, 50); win.editor.record_pending(); pump(app)  # a commit rebuilds the controls
    assert win.spec["clip"]["x"] == [10, 50] and win.selected_cut == "clip" and win.inspector.current() == "clip"
    win.cuts_panel.add("box"); pump(app)
    assert win.inspector.current() == "cut" and not win.cuts_panel.clip_btn.isChecked()
    win.cuts_panel.clip_btn.click(); pump(app)
    assert win.inspector.current() == "clip"
    assert win.inspector.pages["clip"]["page"].minimumSizeHint().width() <= 360
    assert not errors, errors


def test_a_box_cut_drawn_on_the_picture(window):
    app, win, errors = window
    from tomoreveal import gui_clicks as clk
    pid = win.spec["shots"][0]["id"]; win.select_part(pid); pump(app)
    win.req = win._main_req(); win.prev_timer.stop(); win.do_preview(); pump(app)
    seen = win.st.ren.region_box(0.4, 0.4, 0.6, 0.6); assert seen is not None
    win.cuts_panel.actions["draw"].trigger(); pump(app)
    assert isinstance(win.clicks.mode, clk.CutRegion) and win.prev.box_mode
    n = len(cm.cuts_of(win.spec))
    win.clicks.boxed(0.4, 0.4, 0.6, 0.6); pump(app)
    assert not win.prev.box_mode and len(cm.cuts_of(win.spec)) == n + 1
    c = cm.cuts_of(win.spec)[-1]
    assert c["shape"] == "box" and c["keep"] == "outside" and c["only_in"] == [pid] and "(drawn)" in c["name"]
    rng = cm.box_range(c, win.st.ds.shape)
    for i in range(3):
        assert rng[i][0] <= seen[0][i] + 1e-6 and rng[i][1] >= seen[1][i] - 1e-6  # around what is seen
    assert win.steps.currentIndex() == win.STEP_MOVIE and win.inspector.current() == "cut" and win.selected_cut == c["id"]
    win.editor.undo(); pump(app); assert len(cm.cuts_of(win.spec)) == n
    # a frame around nothing: no cut, a message
    win.req = win._main_req(); win.prev_timer.stop(); win.do_preview(); pump(app)
    win.cuts_panel.draw(); win.clicks.boxed(0.0, 0.0, 0.03, 0.03); pump(app)
    assert len(cm.cuts_of(win.spec)) == n and "nothing inside" in win._msg[0]
    assert not errors, errors


class _Lines:
    """A painter stand-in that counts the outline lines drawn and keeps the clip."""

    def __init__(self):
        self.lines, self.clip = [], None

    def drawLine(self, a, b):
        self.lines.append((a, b))

    def setClipRect(self, r):
        self.clip = r

    def __getattr__(self, name):
        return lambda *a, **k: None


def test_outlines_only_where_the_cut_is_on(window):
    """Review 2026-12-13: a cut of part 2 has no outline over part 3 (unless it is the one selected), the outline
    never goes past the picture, and photo mode draws none."""
    from tomoreveal import gui_cuts
    app, win, errors = window
    shots = win.spec["shots"]; p2, p3 = shots[1]["id"], shots[2]["id"]
    win.select_part(p2); pump(app); win.cuts_panel.add("box"); pump(app)

    def drawn(pid):
        plan, _i = win.st.plan_frame(win.spec_for(), {"t": 0.0}); a, n = sb.main_range(plan, pid)
        win.req = {"t": (a + n // 2) / max(1, len(plan.frames) - 1)}  # (the playhead in the middle of that part)
        win.prev_timer.stop(); win.do_preview(); pump(app)
        p = _Lines(); gui_cuts.paint_frames(p, win.prev, win); return p

    win.show_step(win.STEP_MOVIE); win.select_part(p2); pump(app)
    here = drawn(p2); assert here.lines and here.clip is not None
    r = here.clip; assert r.width() > 0 and r.height() > 0
    a, b = win.prev.to_widget(0, 0), win.prev.to_widget(1, 1)
    assert (r.left(), r.top(), r.right(), r.bottom()) == pytest.approx((a.x(), a.y(), b.x(), b.y()))
    win.select_part(p3); pump(app)
    assert not drawn(p3).lines  # (part 3: the cut is off)
    win.show_step(win.STEP_MOVIE); gui_cuts.select_cut(win, cm.cuts_of(win.spec)[-1]["id"]); pump(app)
    assert drawn(p3).lines  # (selected: shown wherever the playhead is)
    win.photo.enter(); pump(app)
    assert not drawn(p2).lines
    win.photo.leave(); pump(app)
    assert not errors, errors
