"""Flat sheets in a helper process (PLAN-3.7 3.1, R19).

A flat sheet of a large membrane can take minutes and several GB. It is made in one helper process (started with
"spawn", kept alive between jobs so NumPy, SciPy and VTK are imported once), never in the window's own process: when
the computer runs out of memory or the work crashes, only the helper dies, the window says so, and the next job starts
a new helper. On Linux the helper asks to be the first process stopped when memory runs out (oom_score_adj 1000).

The mask goes by a temporary .npy file in TomoReveal's own folder (project.data_dir()), never next to the data. The
helper sends progress ("piece 3 of 12") and returns points, faces, normals and the thickness; the PyVista mesh is
built here. A job can be cancelled at once (the helper is ended and a new one started for the next job).

Progress and cancel come from the caller's thread (watch()), so code deep down (Dataset.make_surface) needs no new
arguments: the window's worker thread sets them around its job.
"""
import contextlib
import gc
import math
import multiprocessing as mp
import os
import sys
import threading
import time
import uuid

import numpy as np

from .common import UserError, free_memory  # noqa: F401 (one copy, shared with dragonfly)

BYTES_PER_VOXEL = 66      # measured with flat-bench (Phase 3): the Hessian field of the largest piece's box dominates
BASE_BYTES = 0.6e9        # the helper's own libraries
ASK_SHARE = 0.6           # ask first when the estimate is more than 60 % of the free memory


class FlatFailed(UserError):
    """The helper could not make the sheet (out of memory, or it stopped). The text is for the user."""


class Cancelled(UserError):
    """The user cancelled the flat sheet."""


class FlatStop:
    """Who stopped which flat sheet of one job, and why (review 2026-12-10, T2: this replaced four loose window flags).
    key None = every sheet of the job. Reasons: "user" (Cancel; Surface goes back), "newer" (a newer request replaces
    it), "movie" (a cancelled movie) and "close" (the window closes): those keep the structure's choice."""
    KEEPS_CHOICE = ("newer", "movie", "close")

    def __init__(self):
        self.why = {}

    def stop(self, key=None, why="user"):
        self.why.setdefault(key, why)  # (the first reason counts)

    def stopped(self, key=None):
        return None in self.why or key in self.why

    def reason(self, key):
        return self.why.get(key, self.why.get(None))

    def keeps_choice(self, key):
        """A sheet stopped for another reason than the user's Cancel: Surface stays as chosen."""
        return self.reason(key) in self.KEEPS_CHOICE


def estimate(box_shape, half=False):
    """Bytes a flat sheet of a structure in a box of this shape (z, y, x) needs at most (the largest piece's box is at
    most the structure's box). Half size: 8 times fewer voxels."""
    n = float(np.prod([int(s) for s in box_shape]))
    if half:
        n /= 8.0
    return BASE_BYTES + BYTES_PER_VOXEL * n


def too_big(box_shape):
    """(estimate, free) when the estimate is more than 60 % of the free memory, else None."""
    need, free = estimate(box_shape), free_memory()
    if free is None or need <= ASK_SHARE * free:
        return None
    return need, free


def gb(n):
    return f"{n / 1e9:.0f} GB" if n >= 10e9 else f"{n / 1e9:.1f} GB"


# ---------------------------------------------------------------- the caller's progress and cancel (per thread)

_local = threading.local()


@contextlib.contextmanager
def watch(progress=None, cancelled=None, name=None):
    """Around a job in a worker thread: progress(text) gets "flat sheet: piece 3 of 12"; cancelled() is asked every
    0.1 s; name is the structure's name for messages."""
    old = getattr(_local, "w", None)
    _local.w = dict(progress=progress, cancelled=cancelled, name=name)
    try:
        yield
    finally:
        _local.w = old


def _watching():
    return getattr(_local, "w", None) or {}


# ---------------------------------------------------------------- the helper process

def _sheet(job, conn):
    """One job in the helper: the answer to send. Everything that holds the mask's file open ends with this function
    (M-02: Windows can't remove a file that is open)."""
    from . import flat_membrane as fm
    mask = np.load(job["mask"], mmap_mode="r")
    if job.get("limit") and sys.platform != "win32":  # tests: a small memory limit, set after the imports
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (int(job["limit"]), int(job["limit"])))
    if job.get("sleep"):  # tests: a job that lasts, to be cancelled or killed
        time.sleep(float(job["sleep"]))

    def mark(name, i=None, n=None):
        conn.send(("progress", name, i, n))
    off, shape, flat = job["off"], job["full_shape"], dict(job["flat"])
    if job.get("half"):  # every second voxel (a voxel of the half grid is set when any of its 8 is)
        m = np.asarray(mask)
        m = np.pad(m, [(0, s % 2) for s in m.shape])
        m = m.reshape(m.shape[0] // 2, 2, m.shape[1] // 2, 2, m.shape[2] // 2, 2).any(axis=(1, 3, 5))
        off = [o / 2.0 for o in off]; shape = None if shape is None else [math.ceil(s / 2) for s in shape]
        if flat.get("thickness"):
            flat["thickness"] = float(flat["thickness"]) / 2.0
        if flat.get("gaps"):  # gaps and the smallest piece are in full voxels too
            flat["gaps"] = max(1, int(round(int(flat["gaps"]) / 2.0)))
        mask = m
    pd = fm.flat_surface(np.asarray(mask), off, shape, flat, job["smooth"], job["step"], info={}, mark=mark,
                         min_piece=max(1, fm.MIN_PIECE // 8) if job.get("half") else fm.MIN_PIECE)
    if pd is None:
        return ("none",)
    pts = np.asarray(pd.points, np.float32)
    fd = {k: np.array(pd.field_data[k]) for k in pd.field_data.keys()}
    if job.get("half"):
        pts = pts * 2.0 + 0.5
        fd = {k: (v * 2.0 if k in ("thickness", "measured") else v) for k, v in fd.items()}
    return ("done", pts, np.asarray(pd.faces), np.asarray(pd.point_data["Normals"], np.float32), fd)


def _child(conn):
    """The helper's loop: one job at a time; None ends it."""
    if sys.platform.startswith("linux"):
        try:  # when memory runs out, the system stops this process, not the window
            with open("/proc/self/oom_score_adj", "w") as f:
                f.write("1000")
        except OSError:
            pass
    from . import flat_membrane  # noqa: F401
    import mmap  # noqa: F401 (loaded now: under a memory limit even loading a module can fail)
    from scipy import ndimage, spatial  # noqa: F401
    from skimage import measure  # noqa: F401
    import pyvista  # noqa: F401
    while True:
        try:
            job = conn.recv()
        except (EOFError, OSError):
            return
        if job is None:
            return
        try:
            answer = _sheet(job, conn)
        except MemoryError:
            answer = ("error", "memory", "")
        except Exception as exc:  # a bug: the message goes to the log (allocation failures inside libraries: memory)
            text = str(exc).lower()
            if any(w in text for w in ("cannot allocate", "failed to map", "out of memory", "bad_alloc", "unable to allocate",
                                       "can't start new thread")):
                answer = ("error", "memory", "")
            else:
                import traceback
                answer = ("error", "bug", "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
        gc.collect()  # (an error can leave the file held in a circle of references)
        try:
            conn.send(answer)
        except MemoryError:
            conn.send(("error", "memory", ""))
        answer = None


class FlatHelper:
    """The one helper process (started when first needed)."""

    def __init__(self):
        self.proc = self.conn = None; self.lock = threading.Lock(); self.started = 0

    def _ensure(self):
        if self.proc is not None and self.proc.is_alive():
            return
        ctx = mp.get_context("spawn")
        a, b = ctx.Pipe()
        self.proc = ctx.Process(target=_child, args=(b,), daemon=True, name="TomoReveal flat sheets")
        # "spawn" runs the starting program's main file again in the new process unless that file is hidden for the
        # moment of the start: a script or a shortcut without a __main__ guard would then start a second TomoReveal
        main = sys.modules.get("__main__"); saved = {}
        for n in ("__spec__", "__file__"):
            if main is not None and hasattr(main, n):
                saved[n] = getattr(main, n)
        try:
            if main is not None:
                main.__spec__ = None
                if "__file__" in saved:
                    del main.__file__
            self.proc.start()
        finally:
            for n, v in saved.items():
                setattr(main, n, v)
        b.close(); self.conn = a; self.started += 1

    def stop(self):
        """End the helper at once (a cancelled or stuck job); the next job starts a new one."""
        p = self.proc; self.proc = None
        if p is not None:
            try:
                p.terminate(); p.join(5)
                if p.is_alive():
                    p.kill(); p.join(5)
            except Exception:
                pass
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
            self.conn = None

    def make(self, mask, off_zyx, full_shape, flat, smooth, step, half=False, limit=None, sleep=None):
        """The flat sheet of a boolean mask, made in the helper: a pyvista PolyData, or None. Raises FlatFailed (the
        helper ran out of memory or stopped) or Cancelled."""
        import pyvista as pv
        from .project import data_dir
        w = _watching(); progress, cancelled = w.get("progress"), w.get("cancelled")
        name = w.get("name") or "this structure"
        folder = os.path.join(data_dir(), "tmp"); os.makedirs(folder, exist_ok=True); clear_stale(folder)
        path = os.path.join(folder, f"flat-mask-{os.getpid()}-{uuid.uuid4().hex[:8]}.npy")
        np.save(path, np.ascontiguousarray(mask, bool))
        from .flat_membrane import settings
        job = dict(mask=path, off=[float(o) for o in off_zyx], full_shape=None if full_shape is None else [int(s) for s in full_shape],
                   flat=settings(flat), smooth=int(smooth), step=int(step), half=bool(half), limit=limit, sleep=sleep)
        try:
            with self.lock:
                self._ensure(); self.conn.send(job)
                while True:
                    if cancelled is not None and cancelled():
                        self.stop(); raise Cancelled(f"The flat sheet for \"{name}\" was cancelled.")
                    try:
                        ready = self.conn.poll(0.1)
                    except (EOFError, OSError):
                        ready = None
                    if ready is None or (not ready and not self.proc.is_alive()):
                        code = self.proc.exitcode if self.proc is not None else None
                        self.stop(); raise FlatFailed(died_message(name, code))
                    if not ready:
                        continue
                    try:
                        msg = self.conn.recv()
                    except (EOFError, OSError):
                        code = self.proc.exitcode if self.proc is not None else None
                        self.stop(); raise FlatFailed(died_message(name, code))
                    if msg[0] == "progress":
                        if progress is not None:
                            progress(progress_text(*msg[1:]))
                        continue
                    if msg[0] == "none":
                        return None
                    if msg[0] == "error":
                        if msg[1] == "memory":
                            raise FlatFailed(died_message(name, "memory"))
                        print(msg[2], file=sys.stderr, flush=True)
                        raise FlatFailed(f"The flat sheet for \"{name}\" could not be made (an error in TomoReveal; "
                                         "the details are in the log).")
                    _, pts, faces, normals, fd = msg
                    pd = pv.PolyData(pts, faces); pd.point_data["Normals"] = normals
                    for k, v in fd.items():
                        pd.field_data[k] = v
                    return pd
        except BaseException as exc:  # a progress or cancel callback raised (a load's Cancel): the helper is still
            if not isinstance(exc, (Cancelled, FlatFailed)):  # busy with this job, so its answer must never reach the next
                self.stop()
            raise
        finally:
            if limit:  # the limit stays on the helper's process: the next job gets a new helper
                self.stop()
            try:
                os.remove(path)
            except OSError:
                pass


def progress_text(name, i=None, n=None):
    words = {"pieces": "finding the pieces", "field": "measuring the membrane", "surface": "drawing the surface",
             "smoothing": "smoothing", "decimation": "simplifying", "small pieces": "small pieces", "normals": "finishing",
             "done": "finishing"}
    if i is not None and n:
        verb = "drawing" if name == "surface" else "measuring"
        return f"Making the flat sheet: {verb} piece {int(i)} of {int(n)}"
    return f"Making the flat sheet: {words.get(name, name)}"


def _alive(pid):
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        return None  # not told cheaply: the file's age decides
    if pid <= 0:
        return True  # (0 and below name process groups: such a file is left alone)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OverflowError:  # (no process can have that number: a stray file, review 2026-12-10)
        return False
    except OSError:
        return True
    return True


def clear_stale(folder):
    """Masks left by a window that was killed during a flat sheet (its process is gone, or the file is a day old)."""
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for n in names:
        if not (n.startswith("flat-mask-") and n.endswith(".npy")):
            continue
        p = os.path.join(folder, n)
        try:
            pid = int(n.split("-")[2])
            alive = _alive(pid)
            if alive is False or (alive is None and time.time() - os.path.getmtime(p) > 86400):
                os.remove(p)
        except (ValueError, IndexError, OSError):
            continue


def died_message(name, code):
    if code == "memory" or code in (-9, 137) or (isinstance(code, int) and code < 0 and abs(code) == 9):
        return (f"The flat sheet for \"{name}\" could not be made: the computer ran out of memory. "
                "Set 'Fill gaps up to' to small, close other programs, or set 'Open at' to half size in the Data step.")
    return f"The flat sheet for \"{name}\" could not be made: its helper stopped unexpectedly. Try again."


_helper = None
_helper_lock = threading.Lock()


def helper():
    global _helper
    with _helper_lock:
        if _helper is None:
            _helper = FlatHelper()
        return _helper


def make(mask, off_zyx, full_shape, flat, smooth, step, half=False):
    return helper().make(mask, off_zyx, full_shape, flat, smooth, step, half=half)
