"""PLAN-3.7 3.1.1: `tomoreveal flat-bench` times each step of a flat sheet."""
import subprocess
import sys


def test_flat_bench_on_the_demo(demo, tmp_path):
    env = dict(__import__("os").environ, TOMOREVEAL_DATA_DIR=str(tmp_path))
    r = subprocess.run([sys.executable, "-m", "tomoreveal", "flat-bench", demo["tomogram"], demo["labels"], "--structure", "membrane"],
                       capture_output=True, text=True, env=env, timeout=600)
    assert r.returncode == 0, r.stderr
    for step in ("pieces", "field", "surface", "smoothing", "normals", "total"):
        assert step in r.stdout, r.stdout
    bad = subprocess.run([sys.executable, "-m", "tomoreveal", "flat-bench", demo["labels"], "--structure", "nothing"],
                         capture_output=True, text=True, env=env, timeout=300)
    assert bad.returncode != 0 and "no structure called 'nothing'" in bad.stderr
