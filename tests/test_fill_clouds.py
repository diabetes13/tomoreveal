"""2026-12-21, the user: fills as easymode shows the cytoplasm: a soft, see-through cloud in 3D, the structures inside
it still readable; every fill this way by default, and no fill called "cytoplasm" (the user's words). A fill of kind
"around" = the space around the structures (a background label when the data has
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


def test_the_space_around_is_the_free_space_without_the_insides_of_vesicles(studio):
    ds = studio.ds; spec = _spec(ds)
    f = F.new_around(spec, ds)
    assert f["source"]["kind"] == "around" and f["in_3d"] == "cloud" and f["name"] == "Space around the structures"
    ves = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    assert ves in f["source"]["leave_out"], "vesicle-like structures: their inside is left out"
    assert f["source"]["from"] is None, "the demo has no background label: the free space"
    m, rep = F.compute(spec, ds, f)
    occ = F.occupied_of(ds)
    lum, _ = F.compute(spec, ds, F.new_fill({"kind": "inside", "structures": [ves], "objects": "all"}))
    assert m.mean() > 0.5 and not (m & occ).any() and not (m & lum).any()
    assert rep["filled"] == int(m.sum()) and F.parents(f) == [] and F.usable(spec, f)


def test_a_background_label_is_taken_as_the_space_around():
    occ = np.zeros((4, 10, 10), bool); occ[:, 4, :] = True
    bg = np.zeros_like(occ); bg[:, :4, :] = True  # (above the wall: the labelled space; below: not)
    lum = np.zeros_like(occ); lum[:, 1, 1] = True
    m = F.around_mask(bg, occ, lum)
    assert m[:, 2, 2].all() and not m[:, 6, 6].any() and not m[:, 1, 1].any() and not (m & occ).any()
    m = F.around_mask(None, occ, lum)
    assert m[:, 6, 6].all() and not m[:, 1, 1].any()


def test_the_cloud_is_see_through_and_leaves_the_structures_readable(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds); fr = _overview(spec, ds)
    a = ren.draw(fr, spec, SIZE).astype(float)
    ia, za, _ = ren._id_pass(SIZE)
    spec["fills"] = [F.new_around(spec, ds)]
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
    spec["fills"] = [F.new_around(spec, ds)]
    spec["fills"][0]["opacity"] = 0.2; b = ren.draw(fr, spec, SIZE).astype(float)
    spec["fills"][0]["opacity"] = 1.0; c = ren.draw(fr, spec, SIZE).astype(float)
    assert np.abs(c - a).mean() > np.abs(b - a).mean() * 1.5


def test_a_fill_of_no_structure_has_its_own_legend_row_at_the_end(studio):
    ds = studio.ds; ren = studio.ren; spec = _spec(ds)
    spec["fills"] = [F.new_around(spec, ds, legend="around")]
    assert F.new_around(spec, ds).get("legend") is None, "no legend row unless a name is typed (as every fill)"
    k = next(iter(ds.classes)); rows = [("membranes", "#ff0000", 1.0)]
    out, keys = ren._fill_legend(spec, rows, [k], with_keys=True)
    assert out[-1][0] == "around (illustration)" and out[-1][1] == F.AROUND_COLOUR and keys[-1] is None
    assert len(out[-1]) == len(rows[0])


def test_methods_say_the_space_around_is_an_illustration(studio):
    ds = studio.ds; spec = _spec(ds)
    spec["fills"] = [F.new_around(spec, ds)]
    text = methods.paragraph(spec, ds, methods.sources(studio))
    assert "cytoplasm" not in text.lower() and "space around the structures" in text
    assert "soft see-through cloud" in text and "illustration" in text and "not part of the segmentation" in text


def test_add_the_space_around_in_the_window(window, monkeypatch, tmp_path):
    from PySide6 import QtWidgets as QtW
    import tomoreveal.gui_fills as gf
    from test_navigate import pump
    monkeypatch.setenv("TOMOREVEAL_DATA_DIR", str(tmp_path / "data"))
    app, win, errors = window
    win.show_step(win.STEP_STRUCTURES); pump(app)
    n0 = win.editor.history.pos
    win.fills_panel.actions["around"].trigger(); pump(app)
    fl = F.fills_of(win.spec); assert len(fl) == 1 and fl[0]["source"]["kind"] == "around"
    assert "cytoplasm" not in win.fills_panel.actions["around"].text().lower()
    assert win.editor.history.pos == n0 + 1 and win.inspector.current() == "fill"
    show = next(c for c in win.fill_settings.findChildren(QtW.QComboBox) if not c.isHidden() and c.findData("cloud") >= 0)
    assert show.currentData() == "cloud" and show.itemData(show.findData("cloud"), 3)  # (its own tooltip)
    for _ in range(6):
        gf.wait(win); pump(app); win.prev_timer.stop(); win.do_preview(); pump(app)
        if not getattr(win.st.ren, "fills_pending", None) and getattr(win, "_fill_thread", None) is None:
            break
    assert any(v.GetVisibility() for v in win.st.ren.fill_clouds.values())
    win.fill_settings.fill(fl[0]["id"], force=True)
    assert "background label" in win.fill_settings.summary.text().lower() or "no structure" in win.fill_settings.summary.text()
    assert "cytoplasm" not in win.fill_settings.summary.text().lower()
    assert win.inspector.pages["fill"]["page"].minimumSizeHint().width() <= 360
    assert not errors



def test_every_new_fill_is_a_soft_cloud():
    for src in ({"kind": "inside", "structures": ["a"], "objects": "all"}, {"kind": "points", "points": [[1, 2, 3]]},
                {"kind": "between", "a": ["a", 1], "b": ["a", 2]}, {"kind": "drawn", "polygon": "all", "z": [0, 3]}):
        f = F.new_fill(src)
        assert f["in_3d"] == "cloud" and f["opacity"] == F.CLOUD_DEFAULT, src["kind"]


def test_small_insides_keep_their_cloud(studio):
    """Vesicle insides are small: the cloud's grid gets finer until most of the fill is kept (a coarse grid lost them)."""
    ds = studio.ds; ren = studio.ren
    m = np.zeros((68, 1166, 708), bool)  # (montage_tomo's size: a coarse grid has 5 voxels a cell)
    for x in range(20, 700, 40):
        m[30:36, 500:506, x:x + 6] = True  # (cubes of 6 voxels)
    g = ren._cloud_grid(m)
    c = np.asarray(g.point_data["cover"])
    sx = g.spacing[0]
    assert sx <= 2 and (c > 0.4).sum() * sx * sx * g.spacing[2] >= 0.5 * m.sum()
    big = np.ones((68, 1166, 708), bool)
    assert ren._cloud_grid(big).n_points <= 16_000_000


def test_a_thin_fill_is_as_strong_as_a_thick_one(studio):
    """Each cloud's density follows its own thickness: vesicle insides (a few voxels deep) show as well as the space
    around (the whole slab deep)."""
    ren = studio.ren
    thin = np.zeros((60, 100, 100), bool); thin[28:34, 20:80, 20:80] = True
    thick = np.zeros((60, 100, 100), bool); thick[:, 20:80, 20:80] = True
    assert ren._cloud_unit(thin) < ren._cloud_unit(thick) / 4
