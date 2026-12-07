"""The jobs of benchmarks/benchmarks.py timed directly, for one checkout of TomoReveal (Release step 7).

asv with "environment_type": "existing" times only the installed copy (it drops PYTHONPATH), so it can't compare two
releases in one environment. This runner can:

    git worktree add ../TomoReveal-before main
    cd /tmp && python -I path/to/TomoReveal/benchmarks/compare_checkouts.py ../TomoReveal-before path/to/TomoReveal/benchmarks
    cd /tmp && python -I path/to/TomoReveal/benchmarks/compare_checkouts.py path/to/TomoReveal path/to/TomoReveal/benchmarks

Run it outside the repository (-I and another folder, so the right copy is imported); the first line says which.
Set QT_QPA_PLATFORM=offscreen, a fresh TOMOREVEAL_DATA_DIR, and unset DISPLAY for software rendering as in the asv jobs.
"""
import os, sys, time, statistics
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, sys.argv[2])
import tomoreveal; print("code:", tomoreveal.__file__, tomoreveal.__version__, flush=True)
import importlib.util as iu; _sp = iu.spec_from_file_location("bench_jobs", sys.argv[2] + "/benchmarks.py"); B = iu.module_from_spec(_sp); _sp.loader.exec_module(B)
def run(cls, meth, param=None, n=5):
    o = cls(); a = () if param is None else (param,)
    ts = []
    for _ in range(n):
        o.setup(*a); t = time.perf_counter(); getattr(o, meth)(*a); ts.append(time.perf_counter() - t)
    print(f"{cls.__name__}.{meth}{'(' + param + ')' if param else ''}: median {statistics.median(ts):.3f} s, min {min(ts):.3f}", flush=True)
run(B.Load, "time_load_with_surfaces"); run(B.Surfaces, "time_build_surfaces"); run(B.FlatSheet, "time_flat_sheet", n=3)
for lk in B.PreviewFrame.params: run(B.PreviewFrame, "time_preview_frame", lk, n=7)
run(B.Movie, "time_movie_60_frames", n=2)
sys.stdout.flush(); os._exit(0)
