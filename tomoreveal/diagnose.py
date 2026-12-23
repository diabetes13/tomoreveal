"""How TomoReveal uses the computer (3.6, PLAN-3.6 2.1): what draws the pictures, memory, and where a frame's time goes.
Used by Help ▸ Performance in the window and by `tomoreveal --diagnose`."""
import os
import re
import shutil
import subprocess
import sys
import time

SOFTWARE = ("llvmpipe", "softpipe", "swrast", "mesa offscreen", "osmesa")
RESTART = ("Your NVIDIA graphics card can't be used until you restart the computer. Its driver was updated while the "
           "computer was running.")
NVIDIA_SMI = None  # tests: the command standing in for nvidia-smi, as a list ([]: this computer has none)


def renderer_string(ren_win):
    """The OpenGL renderer string of a VTK render window (after it has drawn once), or ""."""
    try:
        for line in ren_win.ReportCapabilities().splitlines():
            if "renderer string" in line:
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return ""


def card_name(renderer):
    """The name in an OpenGL renderer string without the driver's details and the (R) / (TM) marks: 'NVIDIA GeForce
    RTX 4070 SUPER' from '.../PCIe/SSE2', 'AMD Radeon RX 7900 XTX' from '... (radeonsi, navi31, LLVM ...)', and the
    card inside 'D3D12 (...)' (WSL)."""
    head, _, rest = renderer.split("/")[0].strip().partition(" (")
    if rest and " " not in head:  # one word in front, the card in brackets
        head = rest.rsplit(")", 1)[0].partition(" (")[0]
    head = re.sub(r"\((r|tm)\)", "", head, flags=re.I)
    return " ".join(re.sub(r"^mesa\s+", "", head.strip(), flags=re.I).split())


def built_in(renderer):
    """True for graphics built into the processor, slower than a graphics card (3.7). AMD's report the processor's own
    name ('AMD Ryzen 9 9900X 12-Core Processor (radeonsi, raphael_mendocino, ...)'), 'AMD Radeon Graphics', 'AMD Radeon
    Vega 8 Graphics' or 'AMD Radeon 780M'; Intel's are all built in except Arc, its graphics cards."""
    name = card_name(renderer).lower()
    if "processor" in name or re.search(r"\bradeon (vega \d+ |r\d )?(graphics|\d{3}m)\b", name):
        return True
    return "intel" in name and "arc" not in name


def in_plain_words(renderer, window_class=""):
    """'your NVIDIA GeForce RTX 4070 SUPER (fast)', 'the graphics built into your AMD Ryzen 9 9900X 12-Core Processor
    (slower than a graphics card)' or 'software rendering on the processor (slow)'."""
    low = (renderer or "").lower()
    if "osopengl" in window_class.lower() or any(s in low for s in SOFTWARE):
        return "software rendering on the processor (slow)"
    if not renderer:
        return "not known yet (nothing drawn so far)"
    name = card_name(renderer) or renderer.strip()
    if built_in(renderer):  # (until 3.7 these were called fast)
        where = name if "processor" in name.lower() else f"processor, {name}"
        return f"the graphics built into your {where} (slower than a graphics card)"
    return f"your {name} (fast)"


def nvidia_smi():
    """The command that runs nvidia-smi, as a list, or None on a computer without it (no NVIDIA driver)."""
    if NVIDIA_SMI is not None:
        return list(NVIDIA_SMI) or None
    exe = shutil.which("nvidia-smi")
    return [exe] if exe else None


def nvidia_message(text):
    """RESTART when nvidia-smi's output says the NVIDIA driver running is not the one installed, else None (3.7).
    Ubuntu updates the driver in the background; until the computer restarts the old one keeps running and no program
    can use the card. nvidia-smi then says "Failed to initialize NVML: Driver/library version mismatch" (exit 18), VTK
    "Cannot create GLX context", and the pictures are drawn by the processor's graphics (seen on 2026-12-05)."""
    return RESTART if "version mismatch" in (text or "").lower() else None


def nvidia_problem(timeout=5):
    """RESTART when the NVIDIA card can't be used until the computer restarts, else None (also without nvidia-smi)."""
    cmd = nvidia_smi()
    if not cmd:
        return None
    try:
        r = subprocess.run(cmd + ["-L"], capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return nvidia_message(r.stdout + r.stderr)


def gpu_load():
    """(load %, memory used MB, memory total MB) of the first NVIDIA card from nvidia-smi, or None."""
    cmd = nvidia_smi()
    if not cmd:
        return None
    try:
        out = subprocess.run(cmd + ["--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=3).stdout.strip().splitlines()
        a, b, c = (float(x) for x in out[0].split(","))
        return a, b, c
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def data_memory(ds):
    """{name: bytes} of what the loaded data holds in memory: tomogram, segmentations, surfaces."""
    if ds is None:
        return {}
    out = {}
    if ds.tomo is not None:
        out["tomogram"] = int(ds.tomo.nbytes)
    seen, lab = set(), 0
    for arr, _ in ds._labels.values():
        if id(arr) not in seen:
            seen.add(id(arr)); lab += int(arr.nbytes)
    for f in ds.scores.values():
        if id(f["arr"]) not in seen:
            seen.add(id(f["arr"])); lab += int(f["arr"].nbytes)
    out["segmentation"] = lab
    out["surfaces"] = int(sum(m.points.nbytes + m.faces.nbytes for m in ds.meshes.values() if m is not None))
    return out


def triangles(ds):
    return int(sum(m.n_cells for m in ds.meshes.values() if m is not None)) if ds is not None else 0


def frame_steps(ren, state, spec, size, aa=None):
    """Seconds of one frame, split: [(step, seconds)], measured by timing the renderer's parts (cProfile)."""
    import cProfile
    import pstats
    pr = cProfile.Profile(); t0 = time.perf_counter(); pr.enable()
    ren.draw(state, spec, size, aa=aa)
    pr.disable(); total = time.perf_counter() - t0
    st = pstats.Stats(pr).stats

    def cum(name, file_part=""):
        return sum(v[3] for (f, _, fn), v in st.items() if fn == name and file_part in f)
    render = cum("Render")
    ids = cum("_id_pass")
    looks = cum("_outlines_and_fade") - ids
    overlays = cum("annotate", "render.py")
    readback = cum("screenshot")
    other = max(0.0, total - render - looks - overlays - readback)
    steps = [("drawing the 3D scene (graphics card)", max(0.0, render - ids)), ("object outlines pass", ids),
             ("reading the picture back", readback), ("outlines, depth fade, blur (processor)", max(0.0, looks)),
             ("legend, arrows and text", overlays), ("everything else", other)]
    return total, steps


_THREADS = None


def plain_filters():
    """VTK's own filters instead of the "accelerated" Viskores ones that VTK 9.6 puts in their place where it was built
    with them (contours, thresholds, clips). The triangles a Viskores contour gives are turned into ordinary ones by the
    first thread that reads them; the next filter (smoothing, normals) reads them with 24 threads at once, and one of
    them found the array half made: "pure virtual method called", and the whole program was gone (exit 134, or a segmentation fault, 139; now and
    then, for weeks, until 24 Dec 2026; benchmarks/vtk_abort.py). True when they were there and are off now."""
    try:
        from vtkmodules.vtkAcceleratorsVTKmFilters import vtkmFilterOverrides
    except ImportError:  # (a VTK without them)
        return False
    vtkmFilterOverrides.EnabledOff()
    return True


def use_threads():
    """VTK's filters on all cores (3.7 2.3, R26): the VTK builds from pip and conda-forge start "Sequential". STDThread
    needs no extra library. Returns (backend, threads). Called where VTK is first used (a surface, a renderer), so
    importing TomoReveal does not load VTK; cheap after the first call."""
    global _THREADS
    if _THREADS is not None:
        return _THREADS
    try:
        import vtk
    except ImportError:
        return None, 0
    plain_filters()
    s = vtk.vtkSMPTools()
    if s.GetBackend() == "Sequential" and not os.environ.get("VTK_SMP_BACKEND_IN_USE"):  # the user's own choice wins
        s.SetBackend("STDThread")
    _THREADS = (s.GetBackend(), int(s.GetEstimatedNumberOfThreads()))
    return _THREADS


def threads_line():
    backend, n = use_threads()
    return f"VTK threads: {n} ({backend})" if backend else ""


def effects_line(wait=False):
    """Where the preview's picture effects can be worked out (3.7 4.6): the NVIDIA card with CuPy, or the processor.
    wait: load CuPy now if needed (the command line); the window only reports what it knows."""
    import importlib.util
    from . import gpu_effects
    if importlib.util.find_spec("cupy") is None:
        return "Picture effects: processor (CuPy is not installed; optional, for NVIDIA cards)"
    if wait:
        gpu_effects.check()
    status, why = gpu_effects.status()
    if status == "ok":
        import cupy
        return f"Picture effects: the graphics card can work them out (CuPy {cupy.__version__})"
    if status in ("unknown", "warming"):
        return "Picture effects: processor for now (the graphics card is being prepared)"
    return f"Picture effects: processor (the graphics card can't be used: {why.splitlines()[0][:120] if why else 'unknown reason'})"


def report(st=None):
    """Plain-text report for `tomoreveal --diagnose` (and the window's log)."""
    from .common import __version__
    lines = [f"TomoReveal {__version__}, Python {sys.version.split()[0]}, {sys.platform}"]
    try:
        import vtk
        lines.append(f"VTK {vtk.vtkVersion.GetVTKVersion()}"); lines.append(threads_line())
    except ImportError:
        lines.append("VTK is not installed")
    win_class, rs = "", ""
    if st is not None and st.ren is not None:
        win_class = type(st.ren.pl.ren_win).__name__; rs = renderer_string(st.ren.pl.ren_win)
    else:
        try:
            import pyvista as pv
            from .render import own_gl
            pl = pv.Plotter(off_screen=True, window_size=[64, 64]); pl.add_mesh(pv.Sphere()); own_gl(pl.ren_win)
            pl.screenshot(return_img=True)
            win_class, rs = type(pl.ren_win).__name__, renderer_string(pl.ren_win); pl.close()
        except Exception as exc:
            lines.append(f"3D drawing could not start: {exc}")
    lines.append(f"Drawing with: {in_plain_words(rs, win_class)}" + (f"  [{rs}; {win_class}]" if rs else ""))
    if "nvidia" not in rs.lower():  # 3.7: an NVIDIA card that can't be used until the computer restarts
        problem = nvidia_problem()
        if problem:
            lines.append(problem)
    g = gpu_load()
    if g:
        lines.append(f"Graphics card: {g[0]:.0f} % busy, {g[1]:.0f} of {g[2]:.0f} MB memory used")
    lines.append(effects_line(wait=st is None))
    enc = shutil.which("ffmpeg")
    lines.append("Video encoder: processor (x264)" + ("" if enc else " — ffmpeg not found"))
    if st is not None and st.ds is not None:
        mem = data_memory(st.ds)
        lines.append("Memory: " + ", ".join(f"{k} {v / 1e9:.2f} GB" for k, v in mem.items()) + f"; {triangles(st.ds):,} triangles")
    return "\n".join(lines)


def main():
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
