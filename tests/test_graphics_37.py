"""3.7: what draws the pictures, in plain words. Graphics built into the processor are called that instead of "fast",
and an NVIDIA card whose driver was updated while the computer was running (Ubuntu does this in the background; until
a restart no program can use the card) is reported with "restart the computer": in a message in the window, in
Help ▸ Performance and in tomoreveal --diagnose."""
import sys
import time

from PySide6 import QtCore

from tomoreveal import diagnose
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

AMD_IGPU = "AMD Ryzen 9 9900X 12-Core Processor (radeonsi, raphael_mendocino, LLVM 20.1.2, DRM 3.64, 7.0.0-38-generic)"
MISMATCH = "Failed to initialize NVML: Driver/library version mismatch\nNVML library version: 595.112\n"  # 2026-12-05


def smi(out, code=0):
    """A stand-in for nvidia-smi that prints out and exits with code."""
    return [sys.executable, "-c", f"import sys; sys.stdout.write({out!r}); sys.exit({code})"]


def test_plain_words_for_what_draws():
    words = diagnose.in_plain_words
    assert words("NVIDIA GeForce RTX 4070 SUPER/PCIe/SSE2", "vtkXOpenGLRenderWindow") == "your NVIDIA GeForce RTX 4070 SUPER (fast)"
    assert words(AMD_IGPU, "vtkEGLRenderWindow") == \
        "the graphics built into your AMD Ryzen 9 9900X 12-Core Processor (slower than a graphics card)"
    assert words("Mesa Intel(R) UHD Graphics 770 (ADL-S GT1)") == \
        "the graphics built into your processor, Intel UHD Graphics 770 (slower than a graphics card)"
    for built_in in ("AMD Radeon 780M (radeonsi, phoenix, LLVM 17.0.6, DRM 3.57)", "AMD Radeon(TM) Graphics",
                     "AMD Radeon Vega 8 Graphics (raven, LLVM 15)", "D3D12 (Intel(R) UHD Graphics)"):
        assert words(built_in).startswith("the graphics built into your processor, "), built_in
    assert words("AMD Radeon RX 7900 XTX (radeonsi, navi31, LLVM 17.0.6, DRM 3.57)") == "your AMD Radeon RX 7900 XTX (fast)"
    assert words("Intel(R) Arc(TM) A770 Graphics (DG2)") == "your Intel Arc A770 Graphics (fast)"  # Intel's graphics card
    assert words("D3D12 (NVIDIA GeForce RTX 4070 SUPER)") == "your NVIDIA GeForce RTX 4070 SUPER (fast)"  # WSL
    assert words("llvmpipe (LLVM 20.1.2, 256 bits)") == "software rendering on the processor (slow)"
    assert words("") == "not known yet (nothing drawn so far)"


def test_an_nvidia_driver_updated_without_a_restart(monkeypatch):
    monkeypatch.setattr(diagnose, "NVIDIA_SMI", smi(MISMATCH, 18))
    assert diagnose.nvidia_problem() == diagnose.RESTART and "restart the computer" in diagnose.RESTART
    assert diagnose.gpu_load() is None
    monkeypatch.setattr(diagnose, "NVIDIA_SMI", smi("GPU 0: NVIDIA GeForce RTX 4070 SUPER (UUID: GPU-0)\n"))
    assert diagnose.nvidia_problem() is None  # the card works
    monkeypatch.setattr(diagnose, "NVIDIA_SMI", smi("12, 900, 12282\n"))
    assert diagnose.gpu_load() == (12.0, 900.0, 12282.0)
    monkeypatch.setattr(diagnose, "NVIDIA_SMI", [])  # no NVIDIA driver on this computer
    assert diagnose.nvidia_problem() is None and diagnose.gpu_load() is None


def test_the_window_says_restart(window, monkeypatch):
    from tomoreveal.gui_performance import PerformanceDialog
    app, win, errs = window
    monkeypatch.setattr(diagnose, "NVIDIA_SMI", smi(MISMATCH, 18))
    asked = len(win.findChildren(QtCore.QProcess))
    monkeypatch.setattr(diagnose, "renderer_string", lambda rw: "NVIDIA GeForce RTX 4070 SUPER/PCIe/SSE2")
    win._renderer_logged = False; win.do_preview(); pump(app)
    assert len(win.findChildren(QtCore.QProcess)) == asked  # drawn by the NVIDIA card: nvidia-smi is not asked
    monkeypatch.undo(); monkeypatch.setattr(diagnose, "NVIDIA_SMI", smi(MISMATCH, 18))
    win._renderer_logged = False; win.do_preview()  # the tests draw with software rendering, not with an NVIDIA card
    t0 = time.monotonic()
    while getattr(win, "nvidia_note", None) is None and time.monotonic() - t0 < 20:
        app.processEvents(); time.sleep(0.01)
    assert win.nvidia_note == diagnose.RESTART
    text = win.msg_lbl.text(); assert "restart the computer" in text and "more slowly" in text and win.snack.isVisibleTo(win)
    d = PerformanceDialog(win); assert "restart the computer" in d.text.text(); d.close()
    assert diagnose.RESTART in diagnose.report(win.st)
    assert not errs, errs
