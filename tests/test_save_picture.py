"""File > Save picture...: the frame at the playhead as PNG, TIFF or SVG, at the size asked for."""
import argparse
import base64
import io
import re
import sys

import pytest

QtCore = pytest.importorskip("PySide6.QtCore")


@pytest.fixture
def win(tmp_path, demo, needs_3d, monkeypatch):
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    from tomoreveal.gui import build_gui
    app, w = build_gui(argparse.Namespace(files=[], outdir=str(tmp_path), headless=True))
    errs = []; old = sys.excepthook; sys.excepthook = lambda t, v, tb: errs.append(v)
    loop = QtCore.QEventLoop(); w.load(paths=[demo["tomogram"], demo["labels"]]); w.worker.finished.connect(loop.quit); loop.exec()
    for _ in range(30):
        app.processEvents()
    yield app, w, errs
    w.close(); sys.excepthook = old


def test_png_tiff_and_svg(win, tmp_path, monkeypatch):
    from PIL import Image
    import tomoreveal.gui_still as gs
    app, w, errs = win
    for ext, size, clear in (("png", (640, 360), True), ("tif", (800, None), False), ("svg", (320, 240), False)):
        path = str(tmp_path / f"pic.{ext}")
        monkeypatch.setattr(gs, "ask_still", lambda win, a=(path, ext, size, clear): a)
        assert gs.save_picture(w) == path
        if ext == "svg":
            text = open(path, encoding="utf-8").read()
            assert '<svg' in text and 'viewBox="0 0 320 240"' in text
            png = base64.b64decode(re.search(r"base64,([A-Za-z0-9+/=]+)", text).group(1))
            assert Image.open(io.BytesIO(png)).size == (320, 240)
        else:
            im = Image.open(path)
            want = size if size[1] else (800, round(800 * w.st._psize(w.spec)[1] / w.st._psize(w.spec)[0]))
            assert im.size == want[:1] + (im.size[1],) and abs(im.size[1] - want[1]) <= 1
            assert (im.mode == "RGBA") == clear
        assert "Picture saved" in w.msg_lbl.text()
    assert not errs, errs


def test_nothing_is_written_when_cancelled(win, tmp_path):
    app, w, errs = win
    import tomoreveal.gui_still as gs
    assert gs.save_picture(w) is None  # (conftest answers Cancel)
    assert not list(tmp_path.glob("*_picture.*"))


def test_big_pictures_and_resolution(win, tmp_path, monkeypatch):
    """8K is drawn whole (no smoothing above 6000 px: best smoothing broke the drawing there); the dpi is in the file;
    the preview draws normally afterwards."""
    import numpy as np
    from PIL import Image
    import tomoreveal.gui_still as gs
    app, w, errs = win
    assert gs.smoothing((6000, 3375)) == "ssaa" and gs.smoothing((7680, 4320)) == "off"
    assert gs.picture_size(w, w.spec, (9000, 9000)) == (8192, 8192)
    path = str(tmp_path / "big.tif")
    monkeypatch.setattr(gs, "ask_still", lambda win: (path, "tif", (7680, 4320), False, 600))
    assert gs.save_picture(w) == path
    im = Image.open(path); assert im.size == (7680, 4320) and round(im.info["dpi"][0]) == 600
    small = np.asarray(im.convert("RGB").resize((192, 108)), float)
    ref_path = str(tmp_path / "ref.png")
    monkeypatch.setattr(gs, "ask_still", lambda win: (ref_path, "png", (1920, 1080), False, 300))
    gs.save_picture(w)
    ref = np.asarray(Image.open(ref_path).convert("RGB").resize((192, 108)), float)
    assert np.abs(small - ref).mean() < 12  # the whole scene, not one corner of it
    assert not errs, errs
