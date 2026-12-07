"""Picture effects on the NVIDIA card (PLAN-3.7 4.6, R40): the work done on the finished picture (outlines, depth
fade, background blur, vignette) with CuPy instead of NumPy, for the preview only. Movies always use NumPy, so they
stay exactly as they are.

CuPy is optional (conda-forge `cupy-core` + `cuda-nvrtc`, not in environment.yml): without it, or without a working
card, everything stays on the processor. It is loaded and its kernels compiled in a background thread (`warm`), so
the window never waits for it; until then `ready()` is False and pictures use NumPy.
"""
import threading

import numpy as np
from scipy import ndimage

_state = {"status": "unknown", "why": "", "cp": None, "nd": None}  # unknown / warming / ok / none / failed
_lock = threading.Lock()


def _load():
    """Import CuPy and check there is a card; returns (cupy, cupyx.scipy.ndimage) or raises."""
    import cupy as cp
    from cupyx.scipy import ndimage as cnd
    if cp.cuda.runtime.getDeviceCount() < 1:
        raise RuntimeError("no CUDA device")
    return cp, cnd


def _compile(cp, cnd):
    """Run each kind of work once on a small picture, so the kernels are compiled before a picture needs them."""
    a = cp.zeros((32, 48), cp.float32); a[10:20, 10:30] = 1.0
    b = a > 0.5
    cnd.binary_dilation(b, iterations=2, brute_force=True); cnd.binary_erosion(b, iterations=2, brute_force=True)
    cnd.grey_dilation(cp.zeros((32, 48), cp.int64), size=3)
    cnd.gaussian_filter(a, 0.5); cnd.gaussian_filter(a, 4.0)
    cp.isin(cp.arange(10), cp.asarray([3, 4])); cp.log(cp.maximum(a, 1e-6)); cp.clip(cp.round(a * 3), 0, 255).astype(cp.uint8)
    cp.cuda.Stream.null.synchronize()


def check():
    """Load CuPy and compile its kernels now (blocking); True when the card can be used."""
    with _lock:
        if _state["status"] in ("ok", "none", "failed"):
            return _state["status"] == "ok"
        try:
            cp, cnd = _load()
        except Exception as e:  # not installed, no driver, driver and CUDA don't match, ...
            _state.update(status="none", why=f"{type(e).__name__}: {e}")
            return False
        try:
            _compile(cp, cnd)
        except Exception as e:
            _state.update(status="failed", why=f"{type(e).__name__}: {e}")
            return False
        _state.update(status="ok", cp=cp, nd=cnd)
        return True


def warm():
    """Start `check` in a background thread (once)."""
    with _lock:
        if _state["status"] != "unknown":
            return
        _state["status"] = "warming"
    threading.Thread(target=check, name="tomoreveal-cuda", daemon=True).start()


def ready():
    """True when the card can be used now (never waits)."""
    return _state["status"] == "ok"


def status():
    """("unknown" | "warming" | "ok" | "none" | "failed", reason)."""
    return _state["status"], _state["why"]


def fail(why):
    """The card failed while drawing (out of card memory, a driver error): the processor from now on, this session."""
    _state.update(status="failed", why=str(why), cp=None, nd=None)


def modules(gpu):
    """(array module, ndimage module): CuPy's when gpu and ready, else NumPy's and SciPy's."""
    if gpu and _state["status"] == "ok":
        return _state["cp"], _state["nd"]
    return np, ndimage


def to_host(a):
    """A NumPy array of a (from the card, or as it is)."""
    return a if isinstance(a, np.ndarray) else a.get()
