"""The faster graphics card on Windows laptops (gpu_choice, gui_performance.offer_faster_card): which adapters are a
graphics card, the per-program setting Windows keeps, and asking the user once. A fake registry stands in for
Windows' everywhere, so these tests change nothing on the computer and also run on Linux and macOS."""
import sys

import pytest

from tomoreveal import gpu_choice

CARD = "NVIDIA GeForce RTX 4060 Laptop GPU"


class FakeRegistry:
    """The few winreg calls gpu_choice makes, on dictionaries: {(hive, path): {name: value}}."""
    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, REG_SZ = "HKCU", "HKLM", 1

    def __init__(self, adapters=()):
        self.keys = {("HKLM", gpu_choice.ADAPTERS): {}}
        for i, name in enumerate(adapters):
            self.keys[("HKLM", gpu_choice.ADAPTERS + f"\\{i:04d}")] = {"DriverDesc": name}
        self.keys[("HKLM", gpu_choice.ADAPTERS + "\\Properties")] = {}  # not an adapter

    class Key:
        def __init__(self, hive, path):
            self.hive, self.path = hive, path

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def OpenKey(self, hive, path):  # noqa: N802 (winreg's names)
        if isinstance(hive, self.Key):  # a subkey of an open key, as winreg allows
            hive, path = hive.hive, hive.path + "\\" + path
        if (hive, path) not in self.keys:
            raise FileNotFoundError(path)
        return self.Key(hive, path)

    def CreateKey(self, hive, path):  # noqa: N802
        self.keys.setdefault((hive, path), {})
        return self.Key(hive, path)

    def EnumKey(self, key, i):  # noqa: N802
        subs = sorted(p[len(key.path) + 1:] for h, p in self.keys if h == key.hive and p.startswith(key.path + "\\"))
        if i >= len(subs):
            raise OSError("no more")
        return subs[i]

    def QueryValueEx(self, key, name):  # noqa: N802
        values = self.keys[(key.hive, key.path)]
        if name not in values:
            raise FileNotFoundError(name)
        return values[name], self.REG_SZ

    def SetValueEx(self, key, name, _reserved, _kind, value):  # noqa: N802
        self.keys[(key.hive, key.path)][name] = value

    def DeleteValue(self, key, name):  # noqa: N802
        if self.keys[(key.hive, key.path)].pop(name, None) is None:
            raise FileNotFoundError(name)  # (as winreg)

    def preferences(self):
        return self.keys.get(("HKCU", gpu_choice.PREFERENCES), {})


@pytest.fixture
def windows(monkeypatch, tmp_path):
    """A Windows laptop with built-in graphics and a graphics card; TomoReveal's Python in tmp_path."""
    reg = FakeRegistry(["Intel(R) UHD Graphics", CARD, "Trigger 6 External Graphics"])
    for name in ("python.exe", "pythonw.exe"):
        (tmp_path / name).write_text("")
    monkeypatch.setattr(gpu_choice, "WINDOWS", True)
    monkeypatch.setattr(gpu_choice, "ADAPTER_NAMES", None)  # (conftest: [] for every other test)
    monkeypatch.setattr(gpu_choice, "_registry", lambda: reg)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    return reg, tmp_path


@pytest.mark.parametrize("name, card", [
    ("Intel(R) UHD Graphics", False), ("Intel(R) Iris(R) Xe Graphics", False), ("AMD Radeon 780M Graphics", False),
    ("AMD Radeon(TM) Graphics", False), ("Microsoft Basic Display Adapter", False),
    ("Parsec Virtual Display Adapter", False), ("Trigger 6 External Graphics", False),
    (CARD, True), ("NVIDIA RTX A2000 Laptop GPU", True), ("AMD Radeon RX 7600M XT", True),
    ("Intel(R) Arc(TM) A370M Graphics", True)])
def test_which_adapters_are_a_graphics_card(name, card):
    assert (gpu_choice.faster_card([name]) == name) == card


def test_the_adapters_are_read_and_the_setting_is_written_for_both_programs(windows):
    reg, folder = windows
    assert gpu_choice.adapters() == ["Intel(R) UHD Graphics", CARD, "Trigger 6 External Graphics"]
    assert gpu_choice.faster_card() == CARD and not gpu_choice.is_set()
    gpu_choice.use_faster(True)
    exes = [str(folder / "python.exe"), str(folder / "pythonw.exe")]
    assert reg.preferences() == {p: "GpuPreference=2;" for p in exes}  # as Windows Settings writes it
    assert gpu_choice.is_set()
    gpu_choice.use_faster(False); gpu_choice.use_faster(False)  # Windows chooses again (twice: no error)
    assert reg.preferences() == {} and not gpu_choice.is_set()


def test_nothing_on_other_systems_or_without_a_card(monkeypatch):
    monkeypatch.setattr(gpu_choice, "ADAPTER_NAMES", None)
    monkeypatch.setattr(gpu_choice, "WINDOWS", False)
    assert gpu_choice.adapters() == [] and gpu_choice.faster_card() is None and not gpu_choice.is_set()
    monkeypatch.setattr(gpu_choice, "ADAPTER_NAMES", ["Intel(R) UHD Graphics"])
    assert gpu_choice.faster_card() is None


def test_asked_once_and_not_now_is_remembered(windows, monkeypatch):
    from PySide6 import QtCore, QtWidgets
    from tomoreveal import gui_performance as gp
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    reg, _ = windows
    monkeypatch.setattr(gp, "OFFER_AFTER_MS", 0)

    class Win(QtCore.QObject):
        def __init__(self):
            super().__init__(); self.settings = QtCore.QSettings(); self.said = []
            self.settings.remove(gp.DECLINED_KEY)

        def say(self, text, kind=None, action=None):
            self.said.append((text, kind, action))

    def offered(win, renderer):
        win.said.clear(); card = gp.offer_faster_card(win, renderer)
        for _ in range(5):
            app.processEvents()
        return card, win.said

    win = Win()
    assert offered(win, CARD + "/PCIe/SSE2") == (None, [])  # already drawn by the card
    assert offered(win, "Mesa llvmpipe (LLVM 15.0.7, 256 bits)") == (None, [])  # software rendering
    card, said = offered(win, "Intel(R) UHD Graphics")
    assert card == CARD and CARD in said[0][0]
    (use_label, use), (later_label, not_now) = said[0][2]
    assert (use_label, later_label) == ("Use the faster card", "Not now")
    use()
    assert gpu_choice.is_set() and "Restart TomoReveal" in win.said[-1][0]
    assert offered(win, "Intel(R) UHD Graphics") == (None, [])  # set already: not asked again
    gpu_choice.use_faster(False)
    not_now()
    assert offered(win, "Intel(R) UHD Graphics") == (None, [])  # "Not now" is remembered
    win.settings.remove(gp.DECLINED_KEY)
