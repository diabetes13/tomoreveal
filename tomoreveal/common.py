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


def short_name(text, most=150):
    """text cut to at most `most` bytes, as file systems count a name (255 at most, endings included)."""
    text = str(text); raw = text.encode("utf-8", "surrogateescape")
    return text if len(raw) <= most else raw[:most].decode("utf-8", "ignore").rstrip()


def replace_file(path, data):
    """Write bytes beside a file, then put them in its place: a full disk leaves the old file whole."""
    path = os.path.realpath(path); tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def check_room(name, need, hint="Close other programs, or make a smaller copy of the file (binned by 2) and open that.", free=None):
    """A plain error when `need` bytes are more than the memory free now (free: that number; None: it can't be told)."""
    if free is not None and need > free:
        raise UserError(f"{name} needs {need / 1e9:.1f} GB of memory, but only {free / 1e9:.1f} GB is free. {hint}")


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


def pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32; h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        code = ctypes.c_ulong(); ok = k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h)
        return bool(ok) and code.value == 259
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def process_start(pid):
    """When process pid started, as a text that only this run of it has (after a restart its number may belong to another
    program); None when it can't be told."""
    import sys
    try:
        if sys.platform.startswith("linux"):
            with open(f"/proc/{int(pid)}/stat", encoding="utf-8", errors="replace") as f:
                ticks = f.read().rsplit(")", 1)[1].split()[19]
            with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as f:
                return f"{f.read().strip()} {ticks}"
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32; h = k.OpenProcess(0x1000, False, int(pid))
            if not h:
                return None
            t = [ctypes.c_ulonglong() for _ in range(4)]
            ok = k.GetProcessTimes(h, *(ctypes.byref(v) for v in t)); k.CloseHandle(h)
            return str(t[0].value) if ok else None
        if sys.platform == "darwin":
            import subprocess
            return subprocess.run(["ps", "-o", "lstart=", "-p", str(int(pid))], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None
    return None


def this_process(pid=None):
    """{pid, host, start}: who is using a file, for still_running (movies being made, autosaves)."""
    import platform
    pid = os.getpid() if pid is None else pid
    return dict(pid=pid, host=platform.node(), start=process_start(pid))


def still_running(who):
    """Whether the process this_process described still runs: False when it ended, or its number is another program's now;
    None when it ran on another computer (a shared folder), where nobody here can tell."""
    import platform
    if not isinstance(who, dict) or not who.get("pid"):
        return False
    if who.get("host") not in (None, platform.node()):
        return None
    if not pid_alive(who["pid"]):
        return False
    now = process_start(who["pid"]) if who.get("start") else None
    return now is None or now == who["start"]
