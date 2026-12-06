"""Where the time of one preview frame goes, in each look (PLAN-3.7 Phase 0.2 step 6). Not an asv job.

    python benchmarks/frame_steps.py [--size 1920x1080]

Uses diagnose.frame_steps, the code behind Help ▸ Performance ▸ "Time one movie frame". Each look is drawn once to warm
up (shadows, caches), then timed three times; the middle time is shown.
"""
import argparse
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", default="1920x1080")
    a = ap.parse_args(); size = tuple(int(v) for v in a.size.split("x"))
    import tomoreveal as tr
    from tomoreveal import diagnose, look as lk
    from tomoreveal.render import software_rendering_available
    if software_rendering_available():
        os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = "vtkOSOpenGLRenderWindow"
    d = tr.make_demo(tempfile.mkdtemp(prefix="tomoreveal-steps-"))
    st = tr.Studio(headless=True); st.load([d["tomogram"], d["labels"]], log=lambda *x: None)
    print(f"{size[0]} x {size[1]}, overview frame of the demo, no anti-aliasing\n")
    names = None; rows = []
    for name, look in (("Classic", "classic"), ("Soft", "soft"), ("Glass membranes", "glass")):
        spec = tr.default_spec(st.ds); lk.apply_look(spec, look)
        frames, _ = tr.build_timeline(spec, st.ds); f = [x for x in frames if x["type"] == "overview"][0]
        st.ren.draw(f, spec, size, aa=False)
        runs = sorted((diagnose.frame_steps(st.ren, f, spec, size, aa=False) for _ in range(3)), key=lambda r: r[0])
        total, steps = runs[1]; names = [n for n, _ in steps]
        rows.append((name, total, [s for _, s in steps]))
    print("| Step | " + " | ".join(r[0] for r in rows) + " |")
    print("|---|" + "---|" * len(rows))
    for i, n in enumerate(names):
        print(f"| {n} | " + " | ".join(f"{r[2][i]:.3f} s" for r in rows) + " |")
    print("| **whole frame** | " + " | ".join(f"**{r[1]:.3f} s**" for r in rows) + " |")


if __name__ == "__main__":
    main()
