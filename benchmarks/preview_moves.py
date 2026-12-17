"""How the preview keeps up while the user moves things (PLAN-3.7 Phase 4, "First: measure"). Not an asv job.

    python benchmarks/preview_moves.py              # demo data, window off-screen (software rendering)
    python benchmarks/preview_moves.py --size 2     # the demo at twice the size along each axis

For each look: the time of one preview frame (full, the 2/3-size "quick" frame drawn while dragging today, and the
draft Phase 4 would draw: Classic, no anti-aliasing, quick size); then three moves of one second each, driven by a
16 ms timer the way the mouse is (the timer can't fire while a frame draws, as mouse moves are merged):
- drag: rotating the view with the left button (Navigator.press / move / release),
- scrub: the timeline's playhead over 30 frames,
- slider: the zoom slider of the main view.
"frames" is how many pictures were drawn during the move, "worst gap" the longest time the window did not answer,
"trail" the average age of the mouse position a picture shows when it appears, and "settle" the time from letting go
to the last picture.
"""
import argparse
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

LOOKS = ("classic", "soft", "glass", "ceramic", "ceramic_glass")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", type=int, default=1)
    ap.add_argument("--looks", default=",".join(LOOKS))
    ap.add_argument("--gpu", action="store_true", help="draw with the graphics card (needs a display); default: software")
    ap.add_argument("--window", default="1500x950", help="window size, for example 1900x1060 (a 960 x 540 preview)")
    ap.add_argument("--files", nargs="*", help="data files instead of the demo (for example a Dragonfly session)")
    a = ap.parse_args()
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", tempfile.mkdtemp(prefix="tomoreveal-moves-"))
    from argparse import Namespace
    from PySide6 import QtCore
    from tomoreveal import look as lk
    from tomoreveal.gui import build_gui
    from window_stalls import bigger_demo
    paths = a.files or list(bigger_demo(tempfile.mkdtemp(), a.size).values())
    W, H = (int(x) for x in a.window.lower().split("x"))
    app, win = build_gui(Namespace(files=[], outdir=tempfile.mkdtemp(), headless=not a.gpu)); win.resize(W, H); win.show()

    def pump(n=20):
        for _ in range(n):
            app.processEvents()
    loop = QtCore.QEventLoop(); win.load(paths=paths); win.worker.finished.connect(loop.quit); loop.exec()
    pump(60)
    if win.st.ren is None:
        print("Not drawn after loading:", win.msg_lbl.text(), "| data:", win.st.ds is not None, "| busy:", win.busy, flush=True)
        sys.stdout.flush(); os._exit(1)
    from tomoreveal.diagnose import renderer_string
    print("Drawing with:", renderer_string(win.st.ren.pl.ren_win), flush=True)
    ov = next(p for p in win.spec["shots"] if p["type"] == "overview")
    plan = win.timeline.canvas.plan
    f0 = next(i for i, f in enumerate(plan.frames) if f.get("part") == ov["id"] and f["phase"] == "main")
    win.timeline.canvas._move_playhead(f0); win.req = {"frame": f0}; win.prev_timer.stop(); win.do_preview(); pump()
    print(f"Preview {win.prev.image_px()} px, {win.st.ren.pl.ren_win.ReportCapabilities().splitlines()[1].strip() if False else ''}"
          f"{'files' if a.files else f'demo x{a.size}'}", flush=True)
    post = {"t": 0.0}  # time in the NumPy work after VTK draws (outlines, depth fade, blur, vignette)
    for name in ("_outlines_and_fade", "_background_blur", "_apply_vignette"):
        real = getattr(win.st.ren, name)

        def timed(*x, real=real, **k):
            t = time.perf_counter(); out = real(*x, **k); post["t"] += time.perf_counter() - t; return out
        setattr(win.st.ren, name, timed)

    drawn = []; real_show = win.st.ren.show

    def show(*args, **kw):
        out = real_show(*args, **kw); drawn.append(time.perf_counter()); return out
    win.st.ren.show = show

    def frame_time(quick=False, n=4):
        """Median time of one picture, drawn each time (kept frames off); also the NumPy share of it."""
        mb = win.frame_store.limit; win.frame_store.limit_mb(0); ts, ps = [], []
        for _ in range(n):
            post["t"] = 0.0
            win.req = {"frame": f0}; t0 = time.perf_counter(); win.do_preview(quick=quick); ts.append(time.perf_counter() - t0)
            ps.append(post["t"])
        win.frame_store.limit = mb
        frame_time.post = sorted(ps)[len(ps) // 2]
        return sorted(ts)[len(ts) // 2]

    def move(step, seconds=1.0, end=None):
        """step(i) once per 16 ms timer tick (the mouse, its button held); returns frames, worst gap, trail, settle."""
        pump(); drawn.clear(); asked = []; state = {"i": 0, "last": time.perf_counter(), "worst": 0.0}
        held = hasattr(win, "moving")
        if held:  # off-screen there is no real mouse: the window is told a button is held
            win.moving = lambda: True

        def tick():
            now = time.perf_counter(); state["worst"] = max(state["worst"], now - state["last"]); state["last"] = now
            if now - t0 < seconds:
                asked.append(now); step(state["i"]); state["i"] += 1
        t = QtCore.QTimer(); t.setInterval(16); t.timeout.connect(tick); t0 = time.perf_counter(); t.start()
        while time.perf_counter() - t0 < seconds:
            app.processEvents()
        if held:
            del win.moving
        if end is not None:
            end()
        let_go = time.perf_counter()
        while time.perf_counter() - let_go < 1.5:
            app.processEvents(); time.sleep(0.002)
        t.stop()
        during = [x for x in drawn if x <= let_go]
        trail = [x - max([q for q in asked if q <= x] or [x]) for x in during]
        settle = (max(drawn) - let_go) if drawn and max(drawn) > let_go else 0.0
        return len(during), state["worst"], (sum(trail) / len(trail) if trail else float("nan")), settle

    rows = []
    for name in a.looks.split(","):
        lk.apply_look(win.spec, name); win.build_controls(); win.prev_timer.stop(); pump()
        full = frame_time(); full_post = frame_time.post; quick = frame_time(True)
        saved = {k: (dict(v) if isinstance(v, dict) else v) for k, v in win.spec["look"].items()}
        saved_style = dict(win.spec.get("style", {}))
        lk.apply_look(win.spec, "classic"); lk.ensure(win.spec)["aa"]["preview"] = "off"
        draft = frame_time(True)
        win.spec["look"] = saved; win.spec["style"] = saved_style; lk.apply_look(win.spec, name); win.build_controls(); pump()

        from PySide6.QtCore import QPoint, Qt
        win.timeline.canvas._move_playhead(f0, emit=False); win.req = {"frame": f0}; win.do_preview(); pump()
        win.nav.press((0.5, 0.5), Qt.LeftButton, Qt.NoModifier, QPoint(400, 300))
        drag = move(lambda i: win.nav.move((0.5, 0.5), QPoint(400 + 6 * (i + 1), 300 + (i % 7))),
                    end=lambda: win.nav.release((0.5, 0.5), QPoint(0, 0)))
        scrub = move(lambda i: win.timeline.canvas._move_playhead(f0 + (i % 30)), end=lambda: win.timeline.released.emit())
        z0 = win.zoom_s.value()
        slider = move(lambda i: win.zoom_s.setValue(z0 + (i % 40)))
        win.zoom_s.setValue(z0); pump()
        rows.append((name, full, full_post, quick, draft, drag, scrub, slider))
        print(f"{name}: frame {full:.3f} s, quick {quick:.3f} s, draft {draft:.3f} s; drag {drag}; scrub {scrub}; slider {slider}",
              flush=True)

    print("\n| Look | Frame (full) | of it NumPy | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle "
          "| Scrub | Zoom slider |")
    print("|---|---|---|---|---|---|---|---|")
    for name, full, full_post, quick, draft, *moves in rows:
        cells = [f"{n} / {w:.2f} / {t:.2f} / {s:.2f} s" for n, w, t, s in moves]
        print(f"| {name} | {full:.3f} s | {full_post:.3f} s | {quick:.3f} s | {draft:.3f} s | " + " | ".join(cells) + " |")
    sys.stdout.flush(); os._exit(0)


if __name__ == "__main__":
    main()
