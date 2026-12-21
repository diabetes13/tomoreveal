"""2026-12-21, the user: the cytoplasm as easymode shows it: a soft, see-through cloud in 3D filling the space between
the organelles, the structures inside it still readable. A fill of kind "cytoplasm" (a background label when the data has
one, else the free space; the insides of vesicles and organelles left out) drawn "cloud": a volume, binned and smoothed."""
import copy

import numpy as np

import tomoreveal as tr
from tomoreveal import fills as F, look as lk, storyboard as sb, methods
from test_navigate import window  # noqa: F401 (fixture)

SIZE = (480, 270)


def _spec(ds):
    spec = tr.default_spec(ds); lk.apply_look(spec, "classic")
    spec["style"].update(legend=False, slice_label=False, scale_bar=False, title="", bg="#ffffff")
    return spec


def _overview(spec, ds):
    p = sb.new_part("overview", motion="none", seconds=1.0, tilt=50); spec["shots"] = [p]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[3]; f["slice"] = 0.0
    return f


def test_the_cytoplasm_is_the_free_space_without_the_insides_of_vesicles(studio):
    ds = studio.ds; spec = _spec(ds)
    f = F.new_cytoplasm(spec, ds)
    assert f["source"]["kind"] == "cytoplasm" and f["in_3d"] == "cloud" and f["name"] == "Cytoplasm"
    ves = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    assert ves in f["source"]["leave_out"], "vesicle-like structures: their inside is not cytoplasm"
    assert f["source"]["from"] is None, "the demo has no background label: the free space"
    m, rep = F.compute(spec, ds, f)
    occ = F.occupied_of(ds)
    lum, _ = F.compute(spec, ds, F.new_fill({"kind": "inside", "structures": [ves], "objects": "all"}))
    assert m.mean() > 0.5 and not (m & occ).any() and not (m & lum).any()
    assert rep["filled"] == int(m.sum()) and F.parents(f) == [] and F.usable(spec, f)


def test_a_background_label_is_taken_as_the_cytoplasm():
    occ = np.zeros((4, 10, 10), bool); occ[:, 4, :] = True
    bg = np.zeros_like(occ); bg[:, :4, :] = True  # (above the wall: the labelled cytoplasm; below: not)
    lum = np.zeros_like(occ); lum[:, 1, 1] = True
    m = F.cytoplasm_mask(bg, occ, lum)
    assert m[:, 2, 2].all() and not m[:, 6, 6].any() and not m[:, 1, 1].any() and not (m & occ).any()
    m = F.cytoplasm_mask(None, occ, lum)
    assert m[:, 6, 6].all() and not m[:, 1, 1].any()


def test_the_cloud_is_see_through_and_leaves_the_structures_readable(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds); fr = _overview(spec, ds)
    a = ren.draw(fr, spec, SIZE).astype(float)
    ia, za, _ = ren._id_pass(SIZE)
    spec["fills"] = [F.new_cytoplasm(spec, ds)]
    b = ren.draw(fr, spec, SIZE).astype(float)
    clouds = [v for v in ren.fill_clouds.values() if v.GetVisibility()]
    assert len(clouds) == 1
    ib, zb, _ = ren._id_pass(SIZE)
    assert np.array_equal(np.asarray(ia), np.asarray(ib)), "the cloud never takes part in outlines"
    bg = np.asarray(za) >= 0.99999  # (empty background in front of the cloud's box)
    d = b - a
    assert (d[..., 0] < -8).sum() > 500, "the cloud tints the picture (cyan takes red away from white)"
    fg = ~bg
    assert np.abs(d[fg]).mean() < 60, "structures stay readable through the cloud"
    spec["fills"][0]["on"] = False
    c = ren.draw(fr, spec, SIZE)
    assert np.array_equal(c, a.astype(np.uint8)) and not any(v.GetVisibility() for v in ren.fill_clouds.values())


def test_the_clouds_strength_follows_its_opacity(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds); fr = _overview(spec, ds)
    a = ren.draw(fr, spec, SIZE).astype(float)
    spec["fills"] = [F.new_cytoplasm(spec, ds)]
    spec["fills"][0]["opacity"] = 0.2; b = ren.draw(fr, spec, SIZE).astype(float)
    spec["fills"][0]["opacity"] = 1.0; c = ren.draw(fr, spec, SIZE).astype(float)
    assert np.abs(c - a).mean() > np.abs(b - a).mean() * 1.5


def test_the_cytoplasm_has_its_own_legend_row_at_the_end(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds)
    spec["fills"] = [F.new_cytoplasm(spec, ds)]
    k = next(iter(ds.classes)); rows = [("membranes", "#ff0000", 1.0)]
    out, keys = ren._fill_legend(spec, rows, [k], with_keys=True)
    assert out[-1][0] == "cytoplasm (illustration)" and out[-1][1] == F.CYTOPLASM_COLOUR and keys[-1] is None
    assert len(out[-1]) == len(rows[0])


def test_methods_say_the_cytoplasm_is_an_illustration(studio):
    ds = studio.ds; spec = _spec(ds)
    spec["fills"] = [F.new_cytoplasm(spec, ds)]
    text = methods.paragraph(spec, ds, methods.sources(studio))
    assert "cytoplasm" in text and "illustration" in text and "not part of the segmentation" in text


def test_add_the_cytoplasm_in_the_window(window, monkeypatch, tmp_path):
    from PySide6 import QtWidgets as QtW
    import tomoreveal.gui_fills as gf
    from test_navigate import pump
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    n0 = win.editor.history.pos
    win.fills_panel.actions["cytoplasm"].trigger(); pump(app)
    fl = F.fills_of(win.spec); assert len(fl) == 1 and fl[0]["source"]["kind"] == "cytoplasm"
    assert win.editor.history.pos == n0 + 1 and win.inspector.current() == "fill"
    show = next(c for c in win.fill_settings.findChildren(QtW.QComboBox) if not c.isHidden() and c.findData("cloud") >= 0)
    assert show.currentData() == "cloud" and show.itemData(show.findData("cloud"), 3)  # (its own tooltip)
    for _ in range(6):
        gf.wait(win); pump(app); win.prev_timer.stop(); win.do_preview(); pump(app)
        if not getattr(win.st.ren, "fills_pending", None) and getattr(win, "_fill_thread", None) is None:
            break
    assert any(v.GetVisibility() for v in win.st.ren.fill_clouds.values())
    win.fill_settings.fill(fl[0]["id"], force=True)
    assert "cytoplasm" in win.fill_settings.summary.text().lower()
    assert win.inspector.pages["fill"]["page"].minimumSizeHint().width() <= 360
    assert not errors

