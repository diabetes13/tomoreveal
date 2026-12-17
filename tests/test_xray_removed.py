"""PLAN-looks Phase 1: the X-ray look is removed. Projects, part looks, saved looks and .trparts files that used it open
in Soft on black (the user's answer 4); a custom look keeps its other settings. Glowing outlines stay."""
import copy
import json

import pytest

import tomoreveal as tr
from tomoreveal import look as lk, project as pj, storyboard as sb, trparts as T
from test_project import copy_demo, errors, new_window, wait  # noqa: F401 (errors is a fixture)


def xray_spec(ds):
    spec = tr.default_spec(ds); lk.apply_look(spec, "soft")
    st = spec["look"]["style35"]; st.clear(); st.update(lk.STYLE35_DEFAULTS)
    st.update(background="black", shadow="none", outline="thin", outline_colour="glow", between=True, depth_fade="medium",
              lighting=True, material="xray", preset="xray")  # what LOOK_PRESETS["xray"] stored
    return spec


def test_xray_is_no_longer_offered():
    assert "xray" not in [v for _, v in lk.LOOKS] and "xray" not in lk.LOOK_PRESETS and "xray" not in lk.LOOK_NOTES
    assert "xray" not in [v for _, v in lk.MATERIALS] and not hasattr(lk, "XRAY_OPACITY")
    assert ("glowing, in each colour", "glow") in lk.OUTLINE_COLOURS  # (answer 4: glowing outlines stay)
    from tomoreveal.frame_passes import PART_LOOK
    assert "xray" not in [v for _, v in PART_LOOK["style"]]


def test_a_project_with_xray_opens_in_soft_on_black(studio, tmp_path):
    ds = studio.ds; spec = xray_spec(ds)
    a = sb.new_part("overview", seconds=1.0); a["look"] = {"style": "xray", "outline": "off"}
    spec["shots"] = [a] + spec["shots"]
    p = tmp_path / "x.tomoreveal"; p.write_text(json.dumps(dict(format=pj.FORMAT, schema=2, spec=spec, sources=[])))
    data = pj.read_project(str(p))
    want = copy.deepcopy(tr.default_spec(ds)); lk.apply_look(want, "dark")
    assert data["spec"]["look"]["style35"] == want["look"]["style35"] and data["spec"]["style"]["bg"] == "#000000"
    assert data["spec"]["shots"][0]["look"] == {"style": "dark", "outline": "off"}  # the part's own look, the rest kept
    assert data.get(pj.XRAY_NOTE) is True
    clean = tr.default_spec(ds); p.write_text(json.dumps(dict(format=pj.FORMAT, schema=2, spec=clean, sources=[])))
    assert pj.XRAY_NOTE not in pj.read_project(str(p))  # nothing to say for other projects


def test_a_custom_look_with_the_xray_material_keeps_its_other_settings(studio):
    spec = xray_spec(studio.ds); lk.set_look(spec, outline="thick", shadow="light", preset="custom")
    before = dict(spec["look"]["style35"])
    assert lk.without_xray(spec) is True
    after = spec["look"]["style35"]
    assert after["material"] == "normal" and {k: v for k, v in after.items() if k != "material"} == \
        {k: v for k, v in before.items() if k != "material"}
    assert lk.without_xray(spec) is False  # once is enough


def test_a_saved_look_with_xray_opens_as_soft_on_black(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from tomoreveal import gui_presets as gp
    sp = {"look": {"style35": dict(lk.STYLE35_DEFAULTS, **lk_xray())}, "style": {"bg": "#000000"}}
    mine = {"look": sp["look"], "bg": "#000000"}
    custom = {"look": {"style35": {**lk.STYLE35_DEFAULTS, **lk_xray(), "preset": "custom", "outline": "thick"}}, "bg": "#000000"}
    gp._store({"Old x-ray": mine, "Mine": custom})
    try:
        got = gp.saved_presets()
        assert got["Old x-ray"]["look"]["style35"]["preset"] == "dark" and got["Old x-ray"]["bg"] == "#000000"
        assert got["Mine"]["look"]["style35"]["material"] == "normal" and got["Mine"]["look"]["style35"]["outline"] == "thick"
    finally:
        gp._store({})


def lk_xray():
    return dict(background="black", shadow="none", outline="thin", outline_colour="glow", between=True, depth_fade="medium",
                lighting=True, material="xray", preset="xray")


def test_a_trparts_file_with_an_xray_part_look_imports_with_the_replacement(studio, tmp_path):
    ds = studio.ds; spec = tr.default_spec(ds)
    a = sb.new_part("hold", seconds=0.5); a["look"] = {"style": "xray"}; spec["shots"] = [a]
    src = xray_spec(ds); src["shots"] = [a]
    data = T.read(T.write(str(tmp_path / "x.trparts"), T.export_data(src, ds, [a["id"]], look=True)))
    m = T.match(data, {c["key"]: {"name": c["name"], "colour": c["color"]} for c in ds.classes.values()})
    new, ids = T.imported(tr.default_spec(ds), data, m, "same", take_look=True, grid=ds.shape)
    part = next(p for p in new["shots"] if p["id"] == ids[0])
    assert part["look"]["style"] == "dark" and new["look"]["style35"]["preset"] == "dark"


def test_the_window_says_so_once_and_offers_the_look_step(demo, tmp_path, errors):  # noqa: F811
    d = copy_demo(demo, str(tmp_path / "data"))
    app, win = new_window(tmp_path)
    wait(app, win, lambda: win.load(paths=[d["tomogram"], d["labels"]]))
    if win.st.ren is None:
        pytest.skip("3D rendering is not available here")
    path = str(tmp_path / "data" / "x.tomoreveal"); assert win.project.save_to(path)
    win.close()
    data = json.load(open(path, encoding="utf-8")); data["spec"]["look"]["style35"] = dict(lk.STYLE35_DEFAULTS, **lk_xray())
    json.dump(data, open(path, "w", encoding="utf-8"))
    app, win = new_window(tmp_path)
    wait(app, win, lambda: win.project.open(path))
    assert lk.style35(win.spec)["preset"] == "dark"
    assert win.snack.label.text().endswith("X-ray has been removed. This project now uses Soft on black. "
                                           "To change it, open the Look step.")
    assert win.snack.action.text() == "Open Look" and win._msg[1] != "err"
    assert win.project.dirty  # the file still says X-ray until it is saved
    win.snack.action.click(); app.processEvents()
    assert win.steps.currentIndex() == win.STEP_LOOK
    assert win.project.save_to(path)
    data = json.load(open(path, encoding="utf-8"))
    assert data["spec"]["look"]["style35"]["preset"] == "dark" and pj.XRAY_NOTE not in data
    win.close()
    assert not errors, errors
