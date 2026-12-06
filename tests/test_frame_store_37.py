"""PLAN-3.7 4.4 (R39): preview frames already drawn are kept and shown again at once. The key must change whenever
anything the picture shows changes ("walk the spec"), and a kept picture is never shown for other data."""
import argparse
import copy
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import storyboard as sb
from tomoreveal.gui_framestore import FrameStore, frame_key

FAKE = SimpleNamespace(preview_part=None, hide_overlay=None, text_ref_h=None)


def leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from leaves(v, path + (k,))
    elif isinstance(obj, list) and obj and not all(isinstance(x, (int, float)) for x in obj):
        for i, v in enumerate(obj):
            yield from leaves(v, path + (i,))
    else:
        yield path, obj


def changed(v):
    if isinstance(v, bool):
        return not v
    if isinstance(v, (int, float)):
        return v + 1
    if isinstance(v, str):
        return v + "x"
    if isinstance(v, list):
        return v + [1]
    return "x" if v is None else None


def put(spec, path, value):
    for k in path[:-1]:
        spec = spec[k]
    spec[path[-1]] = value


def keys(spec, frames):
    return [frame_key(spec, f, (640, 360), "off", True, None, FAKE) for f in frames]


def test_walk_the_spec(studio):
    """Change every setting in turn: the keys of the frames that read it change, the others stay."""
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"][0]["caption"] = "x"
    spec.setdefault("overlays", {}); spec.setdefault("annotations", [])
    plan = sb.build_plan(spec, ds); frames = plan.frames[::7]
    base = keys(spec, frames)
    n = 0
    for path, v in leaves(spec):
        sp = copy.deepcopy(spec); put(sp, path, changed(v))
        now = keys(sp, frames); n += 1
        if path[0] != "shots":  # a movie-wide setting: every picture may show it
            assert all(a != b for a, b in zip(base, now)), path
        else:
            pid = spec["shots"][path[1]]["id"]
            for f, a, b in zip(frames, base, now):
                reads = pid in str(f)
                assert (a != b) == reads, (path, f.get("part"))
    assert n > 50


def test_size_look_and_helpers_are_in_the_key(studio):
    spec = tr.default_spec(studio.ds); f = sb.build_plan(spec, studio.ds).frames[10]
    k = frame_key(spec, f, (640, 360), "off", True, None, FAKE)
    others = [frame_key(spec, f, (642, 360), "off", True, None, FAKE), frame_key(spec, f, (640, 360), "fxaa", True, None, FAKE),
              frame_key(spec, f, (640, 360), "off", False, None, FAKE), frame_key(spec, f, (640, 360), "off", True, "same", FAKE),
              frame_key(spec, f, (640, 360), "off", True, None, SimpleNamespace(**{**FAKE.__dict__, "hide_overlay": "legend"})),
              frame_key(spec, f, (640, 360), "off", True, None, SimpleNamespace(**{**FAKE.__dict__, "text_ref_h": 540})),
              frame_key(spec, f, (640, 360), "off", False, None, FAKE, blur_cap=0.25)]
    assert len({k, *others}) == len(others) + 1


def test_other_data_or_surfaces_are_never_shown(studio):
    ren = studio.ren; store = FrameStore(10)
    img = np.zeros((4, 4, 3), np.uint8)
    store.put("k", img, ren, {}); assert store.get("k", ren) is not None
    k = next(iter(ren.ds.meshes)); old = ren.ds.meshes[k]
    ren.ds.meshes[k] = old.copy()  # the same surface made again: another object
    try:
        assert store.get("k", ren) is None and "k" not in store.items
    finally:
        ren.ds.meshes[k] = old


def test_memory_limit_and_pending_surfaces():
    ren = SimpleNamespace(ds=SimpleNamespace(tomo=None, meshes={}), surfaces_pending=set(), pieces_pending=set())
    store = FrameStore(1)  # 1 MB
    for i in range(5):
        store.put(i, np.zeros((500, 300, 3), np.uint8), ren, {})  # 0.45 MB each
    assert list(store.items) == [3, 4] and store.used <= 1_000_000
    ren.surfaces_pending = {(1, 2)}; store.put("pending", np.zeros(3, np.uint8), ren, {})
    assert "pending" not in store.items
    store.limit_mb(0); assert not store.items


# ---- the window ----

@pytest.fixture
def win(tmp_path, demo, needs_3d, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    from PySide6 import QtCore
    from tomoreveal.gui import build_gui
    app, w = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    loop = QtCore.QEventLoop(); w.load(paths=[demo["tomogram"], demo["labels"]]); w.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(30):
        app.processEvents()
    w.req = {"frame": 0}; w.do_preview()  # soft shadows are worked out in the background first (4.5b)
    end = time.monotonic() + 30
    while w._shade_worker is not None and w._shade_worker.isRunning() and time.monotonic() < end:
        app.processEvents()
    for _ in range(30):
        app.processEvents()
    w.prev_timer.stop()
    yield app, w, errs
    w.close(); sys.excepthook = old


def test_scrubbing_back_shows_kept_frames_exactly(win):
    app, w, errs = win
    ren = w.st.ren; drawn = []; real = ren.show
    ren.show = lambda *a, **k: (drawn.append(1), real(*a, **k))[1]
    shown = {}
    for f in range(20, 30):
        w.req = {"frame": f}; w.do_preview(); shown[f] = w.prev.image.copy() if hasattr(w.prev, "image") else None
    n = len(drawn); t0 = time.perf_counter()
    for f in range(29, 19, -1):
        w.req = {"frame": f}; w.do_preview()
    assert len(drawn) == n and w.frame_store.hits >= 10  # nothing drawn again
    assert (time.perf_counter() - t0) / 10 < 1 / 30  # 30 frames a second or more
    key_img = {k: e["img"] for k, e in w.frame_store.items.items()}
    w.frame_store.limit_mb(0)
    w.req = {"frame": 25}; w.do_preview(); fresh = None
    from tomoreveal.gui_framestore import frame_key
    plan, i = w.st.plan_frame(w.spec_for(), {"frame": 25})
    w.st.ren.text_ref_h = w.st._psize(w.spec_for())[1]
    try:
        k = frame_key(w.spec_for(), plan.frames[i], w.st._psize(w.spec_for()), "off", True, None, w.st.ren)
    finally:
        w.st.ren.text_ref_h = None
    fresh = real(plan.frames[i], w.spec_for(), w.st._psize(w.spec_for()), aa="off", preview=True)
    assert k in key_img and np.array_equal(key_img[k], fresh)  # the kept picture is exactly the picture
    assert not errs, errs


def test_a_click_after_a_kept_frame_answers_for_that_frame(win):
    app, w, errs = win
    for f in (30, 60, 30):
        w.req = {"frame": f}; w.do_preview()
    ren = w.st.ren
    assert ren._shown_args[0] is w.st.plan_frame(w.spec_for(), {"frame": 30})[0].frames[30] or ren._shown_args[0]["k"] == \
        w.st.plan_frame(w.spec_for(), {"frame": 30})[0].frames[30]["k"]
    assert ren._draws != ren._shown_mark  # a question draws that frame again first
    ren.pick_point(0.5, 0.5)
    assert ren._draws == ren._shown_mark
    assert not errs, errs


def test_a_setting_change_draws_again(win):
    app, w, errs = win
    w.req = {"frame": 40}; w.do_preview(); n = len(w.frame_store.items)
    w.spec["style"]["contrast"] = [5, 95]
    ren = w.st.ren; drawn = []; real = ren.show
    ren.show = lambda *a, **k: (drawn.append(1), real(*a, **k))[1]
    w.req = {"frame": 40}; w.do_preview()
    assert drawn and len(w.frame_store.items) == n + 1
    assert not errs, errs
