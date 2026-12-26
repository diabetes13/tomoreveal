"""The segmentation fault (exit 139) of a 3D window closed on another thread than the one that draws, made on purpose.

    python benchmarks/window_closed_in_thread.py [rounds] [--thread]

Draws with software rendering, closes the window, uses the freed memory for something else, and draws in a new window, over
and over. With --thread the window is closed in a thread, as "Treat the voxels as cubes" did until 26 Dec 2026: Mesa then
still takes the closed window's drawing context for the one in use on the main thread, finishes its work before it switches
to the new one, and reads freed memory (OSMesaMakeCurrent). Without it, it must run to the end."""
import os
import sys
import threading

os.environ["VTK_DEFAULT_OPENGL_WINDOW"] = "vtkOSOpenGLRenderWindow"

import numpy as np  # noqa: E402
import vtk  # noqa: E402


def drawn():
    ball = vtk.vtkSphereSource(); m = vtk.vtkPolyDataMapper(); m.SetInputConnection(ball.GetOutputPort())
    a = vtk.vtkActor(); a.SetMapper(m); r = vtk.vtkRenderer(); r.AddActor(a)
    w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetSize(64, 64); w.AddRenderer(r); w.Render()
    return w


def main(rounds=100, in_thread=False):
    w = drawn(); print(w.GetClassName(), "| closed", "in a thread" if in_thread else "on the thread that draws", flush=True)
    for i in range(rounds):
        if in_thread:
            t = threading.Thread(target=w.Finalize); t.start(); t.join()
        else:
            w.Finalize()
        fill = [np.ones(n, np.float32) for n in (256, 1024, 4096, 8192, 12000, 16384, 24000) for _ in range(40)]
        w = drawn(); del fill
    w.Finalize(); print(f"{rounds} windows closed, no crash")


if __name__ == "__main__":
    nums = [int(a) for a in sys.argv[1:] if not a.startswith("-")]
    main(nums[0] if nums else 100, "--thread" in sys.argv)
