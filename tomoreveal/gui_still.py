"""File ▸ Save picture...: the frame at the playhead as a PNG, TIFF or SVG picture, drawn like a movie frame (the
movie's look and smoothing, no preview helpers). The SVG holds the drawn picture (a 3D picture has no lines to keep);
it opens in Inkscape and Illustrator, where text and arrows can be added on top."""
import base64
import io
import os

from PySide6 import QtWidgets as QtW

FORMATS = (("PNG picture (.png)", "png"), ("TIFF picture (.tif), for journals", "tif"),
           ("SVG for Illustrator / Inkscape (.svg, the picture inside)", "svg"))
SIZES = (("as the movie", None), ("HD 1920 × 1080", (1920, 1080)), ("4K 3840 × 2160", (3840, 2160)),
         ("print, 6000 px wide", (6000, None)), ("square 2000 × 2000", (2000, 2000)))
DPI = 300


def ask_still(win):
    """(path, format, size, transparent) or None. Tests replace this."""
    d = QtW.QDialog(win); d.setWindowTitle("Save picture")
    f = QtW.QFormLayout(d)
    fmt = QtW.QComboBox()
    for t, v in FORMATS:
        fmt.addItem(t, v)
    fmt.setToolTip("PNG: any program. TIFF: what many journals ask for (300 dpi, no loss). SVG: the picture inside an SVG "
                   "file, to add text and arrows in Illustrator or Inkscape")
    size = QtW.QComboBox()
    for t, v in SIZES:
        size.addItem(t, v)
    size.setToolTip("The size in pixels. 'As the movie' uses the Make movie step's quality; the others keep the "
                    "movie's shape where only the width is given")
    clear = QtW.QCheckBox("Transparent background")
    clear.setToolTip("No background colour: the structures and the slice on a see-through background (PNG, TIFF, SVG)")
    f.addRow("Format", fmt); f.addRow("Size", size); f.addRow("", clear)
    bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Save | QtW.QDialogButtonBox.Cancel)
    bb.button(QtW.QDialogButtonBox.Save).setToolTip("Choose where to save the picture")
    bb.button(QtW.QDialogButtonBox.Cancel).setToolTip("Close without saving")
    bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
    if d.exec() != QtW.QDialog.Accepted:
        return None
    ext = fmt.currentData()
    folder = getattr(win, "outdir", None) or os.path.expanduser("~")
    name = (win.name_le.text().strip() if hasattr(win, "name_le") else "") or "tomoreveal"
    path, _ = QtW.QFileDialog.getSaveFileName(win, "Save picture", os.path.join(folder, f"{name}_picture.{ext}"),
                                              f"{fmt.currentText()} (*.{ext})")
    if not path:
        return None
    if not path.lower().endswith("." + ext) and not (ext == "tif" and path.lower().endswith(".tiff")):
        path += "." + ext
    return path, ext, size.currentData(), clear.isChecked()


def picture_size(win, spec, want):
    """Pixels of the picture: the movie's size, a fixed size, or a width with the movie's shape."""
    if want is None:
        from .estimate import QUALITIES
        i = win.quality_cb.currentIndex() if hasattr(win, "quality_cb") else 1
        return QUALITIES[max(0, min(i, len(QUALITIES) - 1))][1]
    w, h = want
    if h is None:
        from .estimate import QUALITIES
        i = win.quality_cb.currentIndex() if hasattr(win, "quality_cb") else 1
        qw, qh = QUALITIES[max(0, min(i, len(QUALITIES) - 1))][1]
        h = int(round(w * qh / qw))
    return int(w), int(h)


def write(img, path, ext, transparent):
    """Write the picture (an RGB or RGBA array). Only the chosen file is written."""
    import numpy as np
    from PIL import Image
    a = np.ascontiguousarray(img[..., :4] if transparent and img.shape[-1] == 4 else img[..., :3]).astype(np.uint8)
    pic = Image.fromarray(a)
    if ext == "png":
        pic.save(path, dpi=(DPI, DPI))
    elif ext == "tif":
        pic.save(path, dpi=(DPI, DPI), compression="tiff_lzw")
    else:
        buf = io.BytesIO(); pic.save(buf, format="PNG")
        w, h = pic.size; data = base64.b64encode(buf.getvalue()).decode("ascii")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n'
                    f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                    f'width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n'
                    f'  <title>TomoReveal picture</title>\n'
                    f'  <image width="{w}" height="{h}" xlink:href="data:image/png;base64,{data}"/>\n</svg>\n')


def save_picture(win):
    """File ▸ Save picture...: asks, draws the frame at the playhead at that size, writes it, says where."""
    import tomoreveal.gui_still as me
    from .common import UserError
    from .look import look_settings
    if win.spec is None or win.st.ren is None or not win.st.can_show:
        win.say("Load data first: the picture is the frame at the playhead.", "err"); return None
    if win.gen is not None:
        win.say("A movie is being made: save the picture when it is finished.", "err"); return None
    got = me.ask_still(win)
    if got is None:
        return None
    path, ext, want, transparent = got
    spec = win.spec_for(); plan, i = win.st.plan_frame(spec, {"t": win.frame / max(1, win.total - 1)})
    size = picture_size(win, spec, want); ren = win.st.ren
    win.say("Drawing the picture ...")
    try:
        ren.reset_frame_state(); old = ren.text_ref_h; ren.text_ref_h = None
        try:
            img = ren.draw(plan.frames[i], spec, size, aa=look_settings(spec)["aa"]["movie"], transparent=transparent)
        finally:
            ren.text_ref_h = old; ren.reset_frame_state()
        write(img, path, ext, transparent)
    except OSError as exc:
        win.say(f"The picture could not be saved: {exc.strerror or exc}", "err"); return None
    except UserError as exc:
        win.say(str(exc), "err"); return None
    finally:
        win.schedule()
    win.say(f"Picture saved: {os.path.basename(path)} ({size[0]} × {size[1]})", "ok")
    return path
