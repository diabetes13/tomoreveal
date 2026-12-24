"""The crash in VTK's smoothing ("pure virtual method called", exit 134, or a segmentation fault, 139), made on purpose.

    python benchmarks/vtk_abort.py [seconds] [--accelerated]

Contours small noisy balls, smooths them and gives them normals, over and over, with VTK's filters on all cores, as a
model's surface is made. With --accelerated (VTK 9.6's Viskores filters left on, as TomoReveal ran until 24 Dec 2026) the
process is gone within seconds to a minute (24 Dec 2026, a busy computer: 11 aborts and 7 segmentation faults in 24 runs); without it (diagnose.plain_filters) it must run to the end."""
import sys
import time

import numpy as np
import pyvista as pv

from tomoreveal import diagnose


def main(seconds=60.0, accelerated=False):
    if accelerated:
        diagnose.plain_filters = lambda: False
    print("VTK threads:", *diagnose.use_threads(), "| accelerated filters:", "on" if accelerated else "off", flush=True)
    rng = np.random.default_rng(0); balls = []
    for r in (6, 10, 16, 24):
        img = pv.ImageData(dimensions=(2 * r + 8,) * 3); d = np.linalg.norm(img.points - (r + 3.5), axis=1)
        img.point_data["d"] = np.float32(r - d + rng.normal(0, 0.3, len(d))); balls.append(img)
    n = 0; t = time.time()
    while time.time() - t < seconds:
        m = balls[n % 4].contour([0.0], scalars="d").smooth_taubin(n_iter=15, pass_band=0.1)
        m.compute_normals(auto_orient_normals=False, consistent_normals=False, split_vertices=False); n += 1
    print(f"{n} surfaces in {seconds:.0f} s, no abort")


if __name__ == "__main__":
    nums = [float(a) for a in sys.argv[1:] if not a.startswith("-")]
    main(nums[0] if nums else 60.0, "--accelerated" in sys.argv)
