"""File ▸ Save picture...: the frame at the playhead as a PNG, TIFF or SVG picture, drawn like a movie frame (the
movie's look, the best smoothing, no preview helpers), up to 8192 px, with a resolution (dpi) written in the file. The SVG holds the drawn picture (a 3D picture has no lines to keep);
it opens in Inkscape and Illustrator, where text and arrows can be added on top."""
import base64
import io
import os

from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW

FORMATS = (("PNG picture (.png)", "png"), ("TIFF picture (.tif), for journals", "tif"),
           ("SVG for Illustrator / Inkscape (.svg, the picture inside)", "svg"))
SIZES = (("as the movie", None), ("HD 1920 × 1080", (1920, 1080)), ("4K 3840 × 2160", (3840, 2160)),
         ("print, 6000 px wide", (6000, None)), ("8K 7680 × 4320", (7680, 4320)), ("square 2000 × 2000", (2000, 2000)),
         ("square 4000 × 4000", (4000, 4000)), ("a width I type", "custom"))
DPIS = (150, 300, 600, 1200)
DPI = 300
MAX_PX = 8192     # measured: larger pictures came out as one corner of the scene (the drawing's own limit)
BEST_PX = 6000    # best smoothing up to this side: above it (7680) it broke the drawing until a restart; at 8K
#                   without smoothing the edges are too fine to see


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
    width = QtW.QSpinBox(); width.setRange(500, MAX_PX); width.setSingleStep(500); width.setValue(5000)
    width.setSuffix(" px wide"); width.setEnabled(False)
    width.setToolTip(f"The width in pixels (at most {MAX_PX}); the height keeps the movie's shape")
    size.currentIndexChanged.connect(lambda i: width.setEnabled(size.itemData(i) == "custom"))
    dpi = QtW.QComboBox()
    for v in DPIS:
        dpi.addItem(f"{v} dpi", v)
    dpi.setCurrentIndex(DPIS.index(DPI))
    dpi.setToolTip("The resolution written in the file, for journals and printing: with 300 dpi, 3000 px print 25 cm wide; "
                   "with 600 dpi, 12.7 cm. It does not change the pixels: choose the size for that")
    clear = QtW.QCheckBox("Transparent background")
    clear.setToolTip("No background colour: the structures and the slice on a see-through background (PNG, TIFF, SVG)")
    f.addRow("Format", fmt); f.addRow("Size", size); f.addRow("", width); f.addRow("Resolution", dpi); f.addRow("", clear)
    bb = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Save | QtW.QDialogButtonBox.Cancel)
    bb.button(QtW.QDialogButtonBox.Save).setToolTip("Choose where to save the picture")
    bb.button(QtW.QDialogButtonBox.Cancel).setToolTip("Close without saving")
    bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
    if d.exec() != QtW.QDialog.Accepted:
        return None
    ext = fmt.currentData()
    from .gui_photo import default_folder
    folder = default_folder(win)
    name = picture_name(win)
    path, _ = QtW.QFileDialog.getSaveFileName(win, "Save picture", os.path.join(folder, f"{name}_picture.{ext}"),
                                              f"{fmt.currentText()} (*.{ext})")
    from .gui_project import with_ending
    path = with_ending(win, path, "." + ext, (".tiff",) if ext == "tif" else ())
    if not path:
        return None
    want = (int(width.value()), None) if size.currentData() == "custom" else size.currentData()
    return path, ext, want, clear.isChecked(), int(dpi.currentData())


def picture_name(win):
    """The movie's name as a file name ("tomoreveal" without one): no slashes, not too long (2026-12-24)."""
    typed = win.name_le.text().strip() if hasattr(win, "name_le") else ""
    return os.path.splitext(win.movie_name())[0] if typed else "tomoreveal"


def picture_size(win, spec, want):
    """Pixels of the picture: the movie's size, a fixed size, or a width with the movie's shape."""
    qw, qh = movie_size(win)
    if want is None:
        return qw, qh
    w, h = want
    if h is None:
        h = int(round(w * qh / qw))
    w, h = int(w), int(h)
    if max(w, h) > MAX_PX:  # (a square or a tall movie's shape)
        k = MAX_PX / max(w, h); w, h = int(w * k), int(h * k)
    return w, h


def movie_size(win):
    """The Make movie step's size: the quality box's own value (one place decides it)."""
    wh = win.quality_cb.currentData() if hasattr(win, "quality_cb") else None
    return tuple(int(v) for v in wh) if wh else (1920, 1080)


def smoothing(size):
    """Best smoothing (supersampling) up to BEST_PX, none above it (see BEST_PX)."""
    return "ssaa" if max(size) <= BEST_PX else "off"


def write(img, path, ext, transparent, dpi=DPI):
    """Write the picture (an RGB or RGBA array). Only the chosen file is written, and an old one of that name stays until
    the new one is whole (2026-12-24: a full disk destroyed it)."""
    import numpy as np
    from PIL import Image

    from .common import replace_file
    buf = io.BytesIO()
    a = np.ascontiguousarray(img[..., :4] if transparent and img.shape[-1] == 4 else img[..., :3]).astype(np.uint8)
    pic = Image.fromarray(a)
    if ext == "png":
        pic.save(buf, format="PNG", dpi=(dpi, dpi)); replace_file(path, buf.getbuffer())
    elif ext == "tif":
        pic.save(buf, format="TIFF", dpi=(dpi, dpi), compression="tiff_lzw"); replace_file(path, buf.getbuffer())
    else:
        pic.save(buf, format="PNG")
        w, h = pic.size; data = base64.b64encode(buf.getvalue()).decode("ascii")
        replace_file(path, (f'<?xml version="1.0" encoding="UTF-8"?>\n'
                    f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                    f'width="{w * 72.0 / dpi:.2f}pt" height="{h * 72.0 / dpi:.2f}pt" viewBox="0 0 {w} {h}">\n'
                    f'  <title>TomoReveal picture</title>\n'
                    f'  <image width="{w}" height="{h}" xlink:href="data:image/png;base64,{data}"/>\n</svg>\n').encode("utf-8"))


def not_now(win):
    """True (and the message) while data are loading: the renderer and the settings belong to different data then."""
    if win.busy:
        win.say("The data are still loading: save the picture when they are shown.", "err")
    return win.busy


def save_picture(win):
    """File ▸ Save picture...: asks, draws the frame at the playhead at that size, writes it, says where."""
    import tomoreveal.gui_still as me
    from .common import UserError
    if not_now(win):
        return None
    if win.spec is None or win.st.ren is None or not win.st.can_show:
        win.say("Load data first: the picture is the frame at the playhead.", "err"); return None
    if win.gen is not None:
        win.say("A movie is being made: save the picture when it is finished.", "err"); return None
    got = me.ask_still(win)
    if got is None or not_now(win):  # (loading may have started while the dialog was open)
        return None
    path, ext, want, transparent, *more = got; dpi = int(more[0]) if more else DPI
    spec = win.spec_for(); plan, i = win.st.plan_frame(spec, win.here_req())
    from .gui_photo import with_arrows
    size = picture_size(win, spec, want); ren = win.st.ren
    win.say("Drawing the picture ...")
    try:
        ren.reset_frame_state(); old = ren.text_ref_h; ren.text_ref_h = None
        try:
            img = ren.draw(with_arrows(plan.frames[i], spec), spec, size, aa=smoothing(size), transparent=transparent)  # (best, whatever the movie)
        finally:
            ren.text_ref_h = old; ren.reset_frame_state()
        write(img, path, ext, transparent, dpi)
    except OSError as exc:
        win.say(f"The picture could not be saved: {exc.strerror or exc}", "err"); return None
    except UserError as exc:
        win.say(str(exc), "err"); return None
    finally:
        win.schedule()
    win.say(f"Picture saved: {os.path.basename(path)} ({size[0]} × {size[1]}, {dpi} dpi)", "ok")
    return path


def ask_sheet(win):
    """Where to save the contact sheet (.png), or None. Tests replace this."""
    from .gui_photo import default_folder
    name = (win.name_le.text().strip() if hasattr(win, "name_le") else "") or "tomoreveal"
    path, _ = QtW.QFileDialog.getSaveFileName(win, "Save contact sheet", os.path.join(default_folder(win), f"{name}_contact_sheet.png"),
                                              "PNG picture (*.png)")
    if path and not path.lower().endswith(".png"):
        path += ".png"
        if os.path.exists(path):  # (the file dialog asked about the name without its ending)
            from . import gui_widgets as gw
            if gw.question(win, "Save contact sheet", f"{os.path.basename(path)} already exists. Replace it?", "Replace") != QtW.QMessageBox.Yes:
                return None
    return path or None


def save_sheet(win):
    """File ▸ Save contact sheet...: a picture of every part on one page."""
    import tomoreveal.gui_still as me
    from . import contact_sheet as cs
    from .common import UserError
    if win.spec is None or win.st.ren is None or not win.st.can_show:
        win.say("Load data first: the sheet shows the parts of the movie.", "err"); return None
    if win.gen is not None:
        win.say("A movie is being made: save the sheet when it is finished.", "err"); return None
    path = me.ask_sheet(win)
    if not path:
        return None
    win.stop_play(); spec = win.spec_for(); plan = win.st.plan_frame(spec, win.here_req())[0]; ren = win.st.ren
    d = QtW.QProgressDialog("Drawing the parts ...", "Cancel", 0, 100, win); d.setWindowTitle("Contact sheet")
    d.setWindowModality(QtC.Qt.WindowModal); d.setMinimumDuration(500)

    def step(i, n):
        d.setMaximum(n); d.setValue(i); d.setLabelText(f"Drawing part {i + 1} of {n} ...")
        if d.wasCanceled():
            raise UserError("Cancelled: no contact sheet was saved.")
    old = ren.text_ref_h; ren.text_ref_h = None
    try:
        img = cs.draw(ren, spec, plan, win.st.ds, step=step); write(img, path, "png", False)
    except OSError as exc:
        win.say(f"The contact sheet could not be saved: {exc.strerror or exc}", "err"); return None
    except UserError as exc:
        win.say(str(exc), None if d.wasCanceled() else "err"); return None
    finally:
        ren.text_ref_h = old; d.reset(); d.deleteLater(); win.schedule(0)
    win.say(f"Contact sheet saved: {path}", "ok")
    return path
