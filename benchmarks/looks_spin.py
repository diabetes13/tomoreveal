"""PLAN-looks speed baseline: a 60-frame spin (the first overview's turn) at 1920 x 1080 in each look, movie settings.

    python benchmarks/looks_spin.py <data files> [--headless] [--looks soft,glass] [--frames 60]

Prints one line per look: mean, median and slowest frame. Run once on the graphics card (DISPLAY unset: EGL) and once
with --headless (software rendering, OSMesa), one at a time. Development tool only.
"""
import argparse
import json
import os
import sys
import tempfile
import time


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+"); ap.add_argument("--headless", action="store_true")
    ap.add_argument("--looks", default=None); ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--size", default="1920x1080"); ap.add_argument("--json", default=None)
    a = ap.parse_args()
    os.environ.setdefault("TOMOREVEAL_DATA_DIR", tempfile.mkdtemp(prefix="tomoreveal-spin-"))
    import copy
    import tomoreveal as tr
    from tomoreveal import look as lk
    from tomoreveal.diagnose import renderer_string
    from tomoreveal.storyboard import build_plan
    W, H = (int(x) for x in a.size.split("x"))
    st = tr.Studio(headless=a.headless); t = time.perf_counter()
    st.add_files(a.files, log=lambda *x: None, make_renderer=False)
    ds = st.ds; spec = tr.default_spec(ds); ren = st.ensure_renderer()
    tris = sum(m.n_cells for m in ds.meshes.values() if m is not None)
    print(f"loaded in {time.perf_counter() - t:.1f} s; {len(ds.meshes)} structures, {tris / 1e6:.2f} M triangles", flush=True)
    rows = []
    for name in (a.looks.split(",") if a.looks else [v for _, v in lk.LOOKS]):
        sp = copy.deepcopy(spec); lk.apply_look(sp, name); aa = lk.look_settings(sp)["aa"]["movie"]
        plan = build_plan(sp, ds); ov = next(p for p in sp["shots"] if p["type"] == "overview")
        frames = [f for f in plan.frames if f.get("part") == ov["id"] and f["phase"] == "main"][:a.frames]
        ren.reset_frame_state(); ren.draw(frames[0], sp, (W, H), aa=aa)  # warm (surfaces, shadows) as a movie's first frame
        ts = []
        for s in frames:
            t = time.perf_counter(); ren.draw(s, sp, (W, H), aa=aa); ts.append(time.perf_counter() - t)
        ts.sort(); row = dict(look=name, aa=aa, frames=len(ts), mean_ms=round(1000 * sum(ts) / len(ts), 1),
                              median_ms=round(1000 * ts[len(ts) // 2], 1), worst_ms=round(1000 * ts[-1], 1))
        rows.append(row); print(json.dumps(row), flush=True)
    out = dict(renderer=renderer_string(ren.pl.ren_win), headless=a.headless, size=[W, H], triangles=tris, rows=rows)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}), flush=True)
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)
    sys.stdout.flush(); os._exit(0)


if __name__ == "__main__":
    main()
