"""Two kinds of VTK window in one process (OSMesa for the shared test renderer, EGL or GLX for a renderer made without
headless). VTK loads the OpenGL functions once for the process, from the window started last: a `tomoreveal preview`
run in the test process (test_cli_values) left the shared renderer drawing a wrong view with random pixels, so
test_cuts and test_drawing_36 failed only in long runs. render.own_gl loads them again before a window draws (first
thing in draw: a new size already calls OpenGL)."""
import copy

import numpy as np

import tomoreveal as tr
from tomoreveal import storyboard as sb
from tomoreveal.render import Renderer


def test_a_window_of_another_kind_leaves_the_shared_renderer_drawing_the_same(studio):
    ds, ren = studio.ds, studio.ren
    spec = tr.default_spec(ds); plan = sb.build_plan(copy.deepcopy(spec), ds)
    f = next(f for f in plan.frames if f["type"] == "overview" and f["phase"] == "main")
    before = ren.draw(f, spec, (320, 180))
    ren.draw(f, spec, (270, 480))  # (the size changes on the next draw: OSMesa then makes its buffer again, with OpenGL)
    other = Renderer(ds, headless=False)  # without a screen: EGL on the card (else GLX, or OSMesa when nothing else works)
    try:
        other.draw(f, spec, (160, 90))
    finally:
        other.close()
    assert np.array_equal(ren.draw(f, spec, (320, 180)), before) and np.array_equal(ren.draw(f, spec, (320, 180)), before)
    other = Renderer(ds, headless=False)  # and the other way round: the second window draws again after the first
    try:
        a = other.draw(f, spec, (160, 90)); ren.draw(f, spec, (320, 180))
        assert np.array_equal(other.draw(f, spec, (160, 90)), a)
    finally:
        other.close()
