"""What REVIEW-3.15 left open: fills follow a flip (10), an imported cross-section has its own cut (13), the view narrows
along the flight into a cross-section, older versions are told about the new looks (15), no highlight in steps (5)."""
import copy
import math

import pytest

import tomoreveal as tr
from tomoreveal import fills as F, look as lk, project as pj, section as sec, storyboard as sb, trparts as T

QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def _wait(app, win, act):
    loop = QtCore.QEventLoop(); act(); win.worker.finished.connect(loop.quit)
    if win.worker.isRunning():
        loop.exec()
    pump(app, 40)


def test_fills_keep_their_objects_through_a_flip(window):
    app, win, errors = window; ds = win.st.ds
    key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    box = lambda cid: win.st.ds.target_box({"class": key, "component": cid}, pad=False)  # noqa: E731
    n = len(ds.components(ds.id_of(key))[1])
    assert n >= 3
    a, b = 1, n
    win.spec["fills"] = [F.new_fill({"kind": "between", "a": [key, a], "b": [key, b]}, name="b"),
                         F.new_fill({"kind": "inside", "structures": [key], "objects": [a, b]}, name="i")]
    before = {c: box(c) for c in (a, b)}; nz = ds.shape[0]
    _wait(app, win, lambda: win.flip_volume(("z",)))
    between, inside = (f["source"] for f in win.spec["fills"])
    for side, cid in (("a", a), ("b", b)):
        lo, hi = box(between[side][1]); lo0, hi0 = before[cid]
        assert abs(lo[2] - (nz - 1 - hi0[2])) <= 1 and abs(lo[0] - lo0[0]) <= 1, (side, lo, lo0)
    assert inside["objects"] == sorted([between["a"][1], between["b"][1]])
    _wait(app, win, lambda: win.flip_volume(()))
    assert [s["source"].get("a") for s in win.spec["fills"]][0] == [key, a] and inside["objects"] == [a, b] and not errors


def test_an_imported_cross_section_has_its_own_cut(studio):
    ds = studio.ds; spec = tr.default_spec(ds)
    part, cut = sec.new_section(spec, ds.shape); spec["shots"].append(part)
    data = T.export_data(spec, ds, [part["id"]], look=True)
    here = {c["key"]: {"name": c["name"], "colour": c["color"]} for c in ds.classes.values()}
    new, ids = T.imported(spec, data, T.match(data, here), "same", False, after=part["id"], grid=ds.shape)
    imp = next(p for p in new["shots"] if p["id"] == ids[0]); mine = imp["section"]["cut"]
    assert mine != cut["id"] and mine in [c["id"] for c in new["cuts"]]
    sec.set_depth(new, imp, 10.0)
    width = {c["id"]: c["width"] for c in new["cuts"]}
    assert width[mine] == 10.0 and width[cut["id"]] == cut["width"]


def test_the_view_narrows_along_the_flight(studio):
    ds = studio.ds; spec = tr.default_spec(ds)
    spec["shots"] = [sb.new_part("overview", motion="none", seconds=1.0)]
    part, _ = sec.new_section(spec, ds.shape); spec["shots"] += [part, sb.new_part("overview", motion="none", seconds=1.0)]
    fr = sb.build_plan(copy.deepcopy(spec), ds).frames; base = float(spec["style"].get("fov", 30))
    fov = [f["pose"].get("fov", base) for f in fr]
    assert min(fov) == sec.FOV and fov[0] == fov[-1] == base
    steps = [abs(math.log(b / a)) for a, b in zip(fov, fov[1:])]
    assert max(steps) < 0.25, "never at once"
    assert all(f["pose"]["fov"] == sec.FOV for f in fr if f["part"] == part["id"] and f["phase"] == "main")


@pytest.mark.parametrize("name", ["cel", "cartoon", "clay", "pastel_poster", "shiny", "painted", "warmcool", "wax"])
def test_older_versions_are_told_about_the_new_looks(studio, name):
    spec = tr.default_spec(studio.ds); assert "looks_315" not in pj.requires_of(spec)
    lk.apply_look(spec, "soft"); assert "looks_315" not in pj.requires_of(spec)
    lk.apply_look(spec, name); assert "looks_315" in pj.requires_of(spec)


def test_no_highlight_on_a_structure_drawn_in_steps(studio):
    ds, ren = studio.ds, studio.ren; spec = tr.default_spec(ds)
    k = next(k for k, c in ds.classes.items() if c["name"] == "vesicles")
    f = next(x for x in sb.build_plan(copy.deepcopy(spec), ds).frames if x["reveal"])
    lk.apply_look(spec, "shiny"); ren.draw(f, spec, (320, 180))
    lk.apply_look(spec, "cel"); ren.draw(f, spec, (320, 180))
    assert ren.actors[k].GetProperty().GetSpecular() == 0.0
