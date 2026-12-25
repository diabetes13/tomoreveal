"""The faster graphics card on Windows computers with two (most laptops): the graphics built into the processor and a
graphics card. Windows gives a program the built-in graphics unless told otherwise, and TomoReveal then draws much
more slowly. Windows keeps that choice per program in the user's registry, the same value that Settings ▸ System ▸
Display ▸ Graphics ▸ "High performance" writes: HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences, the program's
path = "GpuPreference=2;". It needs no administrator rights, applies only to TomoReveal's own Python (python.exe and
pythonw.exe of its environment), lasts until it is taken away, and does nothing on a computer with one graphics chip.
No Qt here; gui_performance.offer_faster_card asks the user."""
import os
import re
import sys

from . import diagnose

WINDOWS = sys.platform == "win32"  # (tests set it)
ADAPTER_NAMES = None  # tests: the display adapters' names standing in for the registry's, as a list
PREFERENCES = r"Software\Microsoft\DirectX\UserGpuPreferences"
ADAPTERS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"  # display adapters
HIGH = "GpuPreference=2;"
# a graphics card, not graphics built into the processor (diagnose.built_in) and not a virtual display adapter
# (remote desktop, screen sharing, "Microsoft Basic Display Adapter")
CARD = re.compile(r"nvidia|geforce|quadro|radeon|\barc\b", re.I)


def _registry():
    import winreg  # (Windows only)
    return winreg


def adapters():
    """The names of the display adapters Windows knows, such as ["Intel(R) UHD Graphics", "NVIDIA GeForce RTX 4060
    Laptop GPU"]; [] elsewhere or if they can't be read."""
    if ADAPTER_NAMES is not None:
        return list(ADAPTER_NAMES)
    if not WINDOWS:
        return []
    wr = _registry(); names = []
    try:
        root = wr.OpenKey(wr.HKEY_LOCAL_MACHINE, ADAPTERS)
    except OSError:
        return []
    with root:
        i = 0
        while True:
            try:
                sub = wr.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if not sub.isdigit():  # 0000, 0001, ...: one per adapter ("Properties" is not one)
                continue
            try:
                with wr.OpenKey(root, sub) as k:
                    names.append(str(wr.QueryValueEx(k, "DriverDesc")[0]))
            except OSError:
                pass
    return names


def faster_card(names=None):
    """The name of a graphics card on this computer, or None if it has only built-in or virtual graphics."""
    for name in adapters() if names is None else names:
        if CARD.search(name) and not diagnose.built_in(name):
            return name
    return None


def programs():
    """TomoReveal's own Python programs: python.exe (the command line) and pythonw.exe (the shortcuts), as they exist."""
    folder = os.path.dirname(sys.executable)
    return [p for p in (os.path.join(folder, n) for n in ("python.exe", "pythonw.exe")) if os.path.isfile(p)]


def is_set():
    """True when Windows is told to give TomoReveal's Python the faster graphics card."""
    if not WINDOWS:
        return False
    exes = programs()
    if not exes:
        return False
    wr = _registry()
    try:
        with wr.OpenKey(wr.HKEY_CURRENT_USER, PREFERENCES) as k:
            return all("GpuPreference=2" in str(wr.QueryValueEx(k, p)[0]) for p in exes)
    except OSError:
        return False


def use_faster(on=True):
    """Tell Windows to give TomoReveal's Python the faster card (on) or to choose by itself again (off). It applies
    from the next start of TomoReveal. Returns the programs changed; raises OSError if the registry refuses."""
    wr = _registry(); exes = programs()
    with wr.CreateKey(wr.HKEY_CURRENT_USER, PREFERENCES) as k:
        for p in exes:
            if on:
                wr.SetValueEx(k, p, 0, wr.REG_SZ, HIGH)
            else:
                try:
                    wr.DeleteValue(k, p)
                except FileNotFoundError:
                    pass
    return exes
