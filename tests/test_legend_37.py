"""PLAN-3.7 1.3 (R16): a structure hidden in a part gives up its legend row; the rows below close the gap smoothly
over the fade. Older projects ("keep the place") keep their layout."""
import pytest

import tomoreveal as tr
from tomoreveal import look as lk
from tomoreveal import storyboard as sb
from tomoreveal.overlays import set_item
from tomoreveal.render import Renderer

SIZE = (640, 360)


def legend_heights(ds, empty_rows):
    spec = tr.default_spec(ds); lk.apply_look(spec, "soft"); spec["style"].update(slice_label=False)
    set_item(spec, "legend", fixed=True, **({"empty_rows": empty_rows} if empty_rows else {}))
    ves = next(k for k, c in ds.classes.items() if c["name"] == "vesicles")
    a = sb.new_part("overview", motion="none", seconds=1); b = sb.new_part("overview", motion="none", seconds=1)
    b["each"] = {ds.key_of(ves): "hide"}; spec["shots"] = [a, b]
    plan = sb.build_plan(spec, ds); key = ds.key_of(ves)
    idx = [i for i, f in enumerate(plan.frames) if 0 < (f.get("vis") or {}).get(key, 0) < 1]
    ren = Renderer(ds, headless=True); out = []
    for i in range(idx[0] - 1, idx[-1] + 2):
        ren.draw(plan.frames[i], spec, SIZE)
        x0, y0, x1, y1 = ren.last_rects["legend"]["box"]; out.append(y1 - y0)
    st, n = sb.main_range(plan, b["id"]); ren.draw(plan.frames[st + n // 2], spec, SIZE)
    x0, y0, x1, y1 = ren.last_rects["legend"]["box"]
    return out, y1 - y0


def test_rows_close_the_gap_smoothly(studio):
    hs, middle = legend_heights(studio.ds, "close")
    rows = len([k for k in studio.ren.actors])
    step = (hs[0] - middle)  # one row's place
    assert step > 5 and middle == pytest.approx(hs[-1])  # in the part's middle the gap is closed
    steps = [a - b for a, b in zip(hs, hs[1:])]
    assert all(s >= -1e-6 for s in steps) and max(steps) < 0.35 * step  # shrinks a little each frame, never in one jump
    assert rows >= 3


@pytest.mark.parametrize("empty_rows", [None, "keep"])
def test_older_projects_keep_the_place(studio, empty_rows):
    hs, middle = legend_heights(studio.ds, empty_rows)
    assert len(set(round(h, 6) for h in hs)) == 1 and middle == pytest.approx(hs[0])


def test_new_projects_close_the_gap_and_the_setting_changes_it(tmp_path, demo, needs_3d):
    import argparse
    from PySide6 import QtCore
    from tomoreveal.gui import build_gui
    app, win = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    try:
        loop = QtCore.QEventLoop(); win.load(paths=[demo["tomogram"], demo["labels"]]); win.worker.finished.connect(loop.quit); loop.exec()
        for _ in range(30):
            app.processEvents()
        assert win.spec["overlays"]["legend"]["empty_rows"] == "close"
        panel = win.overlay_panel if hasattr(win, "overlay_panel") else next(
            o for o in win.findChildren(QtCore.QObject) if hasattr(o, "leg_empty"))
        combo = panel.leg_empty; combo.setCurrentIndex(combo.findData("keep")); combo.activated.emit(combo.currentIndex())
        assert win.spec["overlays"]["legend"]["empty_rows"] == "keep"
    finally:
        win.close()
