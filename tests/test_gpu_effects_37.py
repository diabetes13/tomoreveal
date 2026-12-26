"""PLAN-3.7 4.6 (R40): the picture effects (outlines, depth fade, background blur, vignette) on the NVIDIA card for
pictures on the screen, with NumPy for movies; and the id pass of the outlines drawn without sending the surfaces to the
graphics card again (found while measuring it)."""
import argparse
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import gpu_effects
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from waiting import wait_for_job

SIZE = (320, 180)


@pytest.fixture(scope="module")
def own(demo, needs_3d, tmp_path_factory):
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", str(tmp_path_factory.mktemp("data")))
    st = tr.Studio(headless=True)
    st.load([demo["tomogram"], demo["labels"]], log=lambda *a: None)
    return st


@pytest.fixture
def card_state():
    """gpu_effects' state is the session's: put back what a test changed."""
    saved = dict(gpu_effects._state)
    yield
    gpu_effects._state.clear(); gpu_effects._state.update(saved)


def frames_of(st, look):
    spec = tr.default_spec(st.ds); lk.apply_look(spec, look)
    for p in spec["shots"]:
        if p["type"] == "focus":  # vignette and background blur too
            p["vignette"] = {"on": True, "blur": {"on": True, "strength": 0.7}}
    plan = sb.build_plan(spec, st.ds); out = []
    for p in spec["shots"]:
        a, c = sb.main_range(plan, p["id"])
        if c:
            out.append(plan.frames[a + c // 2])
    return spec, out


def test_the_id_pass_does_not_touch_the_surfaces_own_mappers(own):
    """Switching each surface's colour array off and on for the id pass made VTK send every surface to the graphics
    card again, twice a picture (about 60 ms each with 9 million triangles). The pass now has mappers of its own."""
    ren = own.ren; spec, frames = frames_of(own, "soft"); f = frames[0]
    ren.draw(f, spec, SIZE)
    acts = [a for a in ren.actors.values() if a.GetVisibility()]
    before = [(a.GetMapper(), a.GetProperty(), a.GetMapper().GetMTime()) for a in acts]
    ren.draw(f, spec, SIZE)
    assert [(a.GetMapper(), a.GetProperty(), a.GetMapper().GetMTime()) for a in acts] == before
    assert all(getattr(a, "_id_mapper", None) is not None for a in acts)
    a = acts[0]
    assert a._id_mapper.GetInput() is a.GetMapper().GetInput()
    assert a._id_mapper.GetClippingPlanes() is a.GetMapper().GetClippingPlanes()


def test_a_movie_never_uses_the_card(own, monkeypatch):
    ren = own.ren; spec, frames = frames_of(own, "glass")
    asked = []; real = gpu_effects.modules
    monkeypatch.setattr(gpu_effects, "modules", lambda gpu: (asked.append(gpu), real(gpu))[1])
    monkeypatch.setattr(gpu_effects, "ready", lambda: True)
    ren.effects_on = "gpu"
    try:
        for f in frames:
            ren.draw(f, spec, SIZE)  # a movie frame (plain draw)
    finally:
        ren.effects_on = "cpu"
    assert asked and not any(asked)


def test_the_card_gives_the_same_pictures(own, needs_cuda):
    ren = own.ren; worst = 0
    try:
        for _, name in lk.LOOKS + lk.OLD_LOOKS:
            spec, frames = frames_of(own, name)
            for f in frames:
                ren.effects_on = "cpu"; a = ren.show(f, spec, SIZE, preview=True)
                ren.effects_on = "gpu"; b = ren.show(f, spec, SIZE, preview=True)
                assert gpu_effects.ready(), f"{name}: the card gave up and the processor drew it"
                worst = max(worst, int(np.abs(a.astype(int) - b.astype(int)).max()))
    finally:
        ren.effects_on = "cpu"
    assert worst <= 2


def test_playback_on_the_screen_uses_the_card(own, needs_cuda, monkeypatch):
    ren = own.ren; spec, frames = frames_of(own, "soft")
    used = []; real = ren._effects_with
    monkeypatch.setattr(ren, "_effects_with", lambda *a: (used.append(ren._fx_gpu), real(*a))[1])
    ren.effects_on = "gpu"
    try:
        ren.show(frames[0], spec, SIZE)  # playback: show() without preview helpers
        ren.draw(frames[0], spec, SIZE)  # a movie frame
    finally:
        ren.effects_on = "cpu"
    assert used == [True, False]


def test_a_failure_on_the_card_falls_back_once(own, card_state, monkeypatch):
    ren = own.ren; spec, frames = frames_of(own, "soft"); f = frames[0]
    plain = ren.show(f, spec, SIZE, preview=True)
    monkeypatch.setattr(gpu_effects, "_state", dict(gpu_effects._state, status="ok", cp=np, nd=__import__("scipy.ndimage").ndimage))
    real = ren._outlines_and_fade

    def broken(*a, **k):
        if ren._fx_gpu:
            raise MemoryError("out of memory on the card")
        return real(*a, **k)
    monkeypatch.setattr(ren, "_outlines_and_fade", broken)
    told = []; ren.effects_failed = told.append; ren.effects_on = "gpu"
    try:
        img = ren.show(f, spec, SIZE, preview=True)
        again = ren.show(f, spec, SIZE, preview=True)
    finally:
        ren.effects_on = "cpu"; ren.effects_failed = None
    assert np.array_equal(img, plain) and np.array_equal(again, plain)
    assert len(told) == 1 and gpu_effects.status()[0] == "failed"


# ---- the window ----

@pytest.fixture
def win(tmp_path, demo, needs_3d, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    from PySide6 import QtCore
    from tomoreveal.gui import build_gui
    app, w = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    w.load(paths=[demo["tomogram"], demo["labels"]]); wait_for_job(w.worker)
    for _ in range(30):
        app.processEvents()
    w.prev_timer.stop()
    yield app, w
    w.close()


def test_software_rendering_keeps_the_effects_on_the_processor(win):
    app, w = win
    w.req = {"frame": 30}; w.do_preview()
    assert w.st.ren.effects_on == "cpu" and not w.card_effects_possible()
    from tomoreveal.gui_prefs import open_preferences
    dlg = open_preferences(w)
    assert dlg.effects is None  # no row without an NVIDIA card
    dlg.close()


def test_the_preference_row_on_an_nvidia_card(win, needs_cuda, monkeypatch):
    app, w = win
    monkeypatch.setattr(w, "card_effects_possible", lambda: True)
    w.req = {"frame": 30}; w.do_preview()
    assert w.st.ren.effects_on == "gpu"
    from tomoreveal.gui_prefs import open_preferences
    dlg = open_preferences(w)
    assert dlg.effects is not None and dlg.effects.currentData() == "gpu" and dlg.effects.toolTip()
    dlg.effects.setCurrentIndex(dlg.effects.findData("cpu")); dlg.effects.activated.emit(dlg.effects.currentIndex())
    w.req = {"frame": 31}; w.do_preview()
    assert w.effects_pref() == "cpu" and w.st.ren.effects_on == "cpu"
    dlg.close(); w.settings.remove("preview/effects")


def test_diagnose_says_where_the_effects_go(card_state, monkeypatch):
    import importlib.util
    from tomoreveal import diagnose
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "cupy" else real(name, *a))
    assert "CuPy is not installed" in diagnose.effects_line()
    monkeypatch.setattr(importlib.util, "find_spec", real)
    monkeypatch.setattr(gpu_effects, "_state", dict(gpu_effects._state, status="failed", why="CUDARuntimeError: no device"))
    line = diagnose.effects_line()
    assert line.startswith("Picture effects: processor") and "no device" in line
