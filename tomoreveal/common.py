"""Shared constants and small helpers."""
import os

__version__ = "3.15.0"


ZMAGIC = b"\x28\xb5\x2f\xfd"


PALETTE = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#ff9da7",
           "#9c755f", "#bab0ac", "#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#17becf", "#bcbd22"]


# Easy to tell apart, also for colour-blind readers (Okabe and Ito's set, then Paul Tol's muted one)
CLEAR_COLOURS = ["#0072b2", "#e69f00", "#009e73", "#cc79a7", "#56b4e9", "#d55e00", "#f0e442", "#332288", "#882255", "#44aa99",
                 "#999933", "#117733", "#aa4499", "#88ccee", "#ddcc77", "#661100"]


VIEWS = {  # name: (tilt from the top view in degrees, azimuth about z in degrees)
    "top": (0, 0), "steep": (25, 0), "oblique": (42, 0), "low": (62, 0),
    "oblique-left": (42, 35), "oblique-right": (42, -35), "end-on": (55, 90), "corner": (50, 135),
}


class UserError(Exception):
    """A problem the user can fix; shown as a plain message."""


def label_dtype(max_label):
    """The smallest signed integer type that holds label numbers up to max_label (int8, int16 or int32)."""
    import numpy as np
    return np.int8 if max_label <= 127 else np.int16 if max_label <= 32767 else np.int32


def norm_path(p):
    """The absolute path, with the letter case on disk (but mapped and subst drives kept as typed). Source keys hold it."""
    a = os.path.abspath(os.path.expanduser(str(p).strip().strip('"'))); r = os.path.realpath(a)
    return r if os.path.normcase(r) == os.path.normcase(a) else a


def read_json(path):
    """A JSON file as UTF-8, with or without a byte-order mark (never the Windows code page)."""
    import json
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def hex2rgb(c):
    from PIL import ImageColor
    return tuple(v / 255.0 for v in ImageColor.getrgb(c)[:3])


def free_memory():
    """Bytes of memory free for a new job now (Linux MemAvailable, Windows and macOS through their own calls); None
    when it can't be told (the one copy: flat sheets, sessions and models use it)."""
    import sys
    try:
        if sys.platform.startswith("linux"):
            with open("/proc/meminfo", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) * 1024
        elif sys.platform == "win32":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS(); m.dwLength = ctypes.sizeof(MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return int(m.ullAvailPhys)
        elif sys.platform == "darwin":
            import subprocess
            out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
            page = int(out.split("page size of")[1].split()[0]) if "page size of" in out else 4096
            n = sum(int(line.split(":")[1].strip().rstrip(".")) for line in out.splitlines()
                    if line.startswith(("Pages free", "Pages inactive", "Pages speculative")))
            return n * page
    except Exception:
        return None
    return None
