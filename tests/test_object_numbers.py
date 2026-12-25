"""Plan fix3, S-4 (E-16, E-19, E-25, E-26): an object keeps the number it has in its file, whatever is shown: flipped, smaller, or
switched off and on again. An older project, with the numbers of the view it was saved in, is converted when it is opened."""
import copy
import json
import os

import numpy as np
import pytest

from tomoreveal import annotations as an, fills as F, objects as ob, project as pj, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from test_background import loaded, until  # noqa: E402
from test_lost_work import background, quiet  # noqa: E402
from test_navigate import pump, show_main, window  # noqa: E402,F401 (fixture)

SHAPE = (40, 90, 80)
BALLS = [(6, 20, 20), (8, 60, 60), (16, 25, 60), (22, 70, 20), (30, 45, 40), (34, 15, 15)]  # z, y, x; numbered 1.. in this order
SPECK = (13, 81, 71)     # one voxel on odd places: number 3 in the file, not there at half size
TOUCH = [(26, 80, 60), (26, 80, 65)]  # two boxes with one empty slice between them: one object at half size


def volume():
    z, y, x = np.indices(SHAPE); a = np.zeros(SHAPE, np.uint8)
    for cz, cy, cx in BALLS:
        a[(z - cz) ** 2 + (y - cy) ** 2 + (x - cx) ** 2 < 20] = 1
    a[SPECK] = 1; a[24:29, 78:83, 60:64] = 1; a[24:29, 78:83, 65:69] = 1
    return a


@pytest.fixture
def files(tmp_path):
    import mrcfile
    rng = np.random.default_rng(0); out = []
    for name, arr in (("tomo.mrc", rng.normal(size=SHAPE).astype(np.float32)), ("things_labels.mrc", volume().astype(np.int8))):
        with mrcfile.new(str(tmp_path / name)) as m:
            m.set_data(arr); m.voxel_size = 10.0
        out.append(str(tmp_path / name))
    return out


@pytest.fixture
def own(window, files):
    app, win, errors = window
    win.start_over(); loaded(app, win); win.load(paths=files); loaded(app, win); show_main(app, win)
    return app, win, errors


def key(win):
    return next(c["key"] for c in win.st.ds.classes.values() if c["kind"] != "score" and not c["background"])


def middle(st, k, n):
    """Where object n is in the file (z, y, x), from what is shown; None: not there."""
    ds = st.ds; i = ds.id_of(k)
    try:
        sl = ds._comp_slices(i, int(n))
    except KeyError:
        return None
    lbl, objs, _ = ds.components(i)
    p = (np.argwhere(lbl[objs[n - 1]] == n) + [s.start for s in sl]).mean(0) * st.bin
    for a in st.flip:
        j = "zyx".index(a); p[j] = SHAPE[j] - 1 - p[j]
    return p


def number(st, k, at):
    """The number of the object that is nearest to a place in the file."""
    n = len(st.ds.components(st.ds.id_of(k))[1]); m = {i: middle(st, k, i) for i in range(1, n + 1)}
    return min((i for i in m if m[i] is not None), key=lambda i: np.abs(m[i] - at).sum())


def places(st, spec):
    """{where in the settings: the middle of the object it names} for every named object."""
    out = {}
    for i, p in enumerate(spec["shots"]):
        for h in ("target", "source", "object_move"):
            for j, it in enumerate((p.get(h) or {}).get("items") or []):
                if it.get("component"):
                    out[i, h, j] = middle(st, it["structure"], it["component"])
    for a in spec.get("annotations") or []:
        out["arrow"] = middle(st, a["anchor"]["structure"], a["anchor"]["component"])
    for f in spec.get("fills") or []:
        s = f["source"]
        if s["kind"] == "between":
            out["a"], out["b"] = middle(st, *s["a"]), middle(st, *s["b"])
        elif isinstance(s["objects"], list):
            out.update({("in", i): middle(st, s["structures"][0], n) for i, n in enumerate(s["objects"])}); out["chosen"] = len(s["objects"])
    return out


def same(a, b, tol=2.5):
    return a.keys() == b.keys() and all(np.all(np.abs(np.subtract(a[k], b[k])) <= tol) for k in a if a[k] is not None and b[k] is not None) \
        and all((a[k] is None) == (b[k] is None) for k in a)


def fill_in(win, at=BALLS):
    """Six kinds of settings that name objects, by the places of the objects."""
    k = key(win); n = [number(win.st, k, p) for p in at]
    a = sb.new_part("focus", seconds=1); a["target"] = {"items": [{"structure": k, "component": n[1]}, {"structure": k, "component": n[4]}]}
    b = sb.new_part("path", source=dict(kind="follow", items=[{"structure": k, "component": n[3]}]))
    c = sb.new_part("overview", seconds=1); c["object_move"] = ob.new_move([(k, n[2])], kind="spin")
    win.spec["shots"] = [a, b, c]
    win.spec["annotations"] = [an.new_arrow([1.0, 1, 1], structure=k, component=n[5], label="x")]
    win.spec["fills"] = [F.new_fill({"kind": "between", "a": [k, n[0]], "b": [k, n[4]]}),
                         F.new_fill({"kind": "inside", "structures": [k], "objects": [n[0], n[2], n[5]]})]
    win.editor.commit(); return k


def test_the_numbers_are_those_of_the_whole_file():
    """In slabs, for any box, size and flip: the labels that ndimage gives for the whole file."""
    from scipy import ndimage as nd
    from tomoreveal.object_numbers import shown_labels
    rng = np.random.default_rng(1); n = 0
    for i in range(8):
        a = nd.gaussian_filter(rng.random((70, 40, 33)), rng.uniform(.6, 2)) > rng.uniform(.49, .56)
        whole, _ = nd.label(a, structure=np.ones((3, 3, 3)))
        for flip in ((), ("z",), ("x", "y"), ("x", "y", "z")):
            for b in (1, 2, 4):
                v = np.flip(whole, ["zyx".index(q) for q in flip])[::b, ::b, ::b]
                for box in nd.find_objects((v > 0).astype(int)):
                    n += 1; got = shown_labels(lambda p, q: a[p:q], a.shape, box, b, flip)
                    assert np.array_equal(got, v[box])
    assert n > 60


STEPS = {"flip": lambda w: w.flip_volume(["x", "z"]), "half": lambda w: w.bin_volume(2), "half, flipped": lambda w: w.flip_volume(["y"]),
         "full": lambda w: w.bin_volume(1), "back": lambda w: w.flip_volume([])}


def test_every_setting_keeps_its_object_through_flips_and_sizes(own):
    """E-16, E-19: close-up, path, move, arrow, both kinds of fill."""
    app, win, errors = own
    fill_in(win); quiet(app, win); want = places(win.st, win.spec); before = copy.deepcopy(win.spec)
    assert len(want) == 11 and want["chosen"] == 3 and all(v is not None for v in want.values())
    for name, step in STEPS.items():
        step(win); loaded(app, win); quiet(app, win)
        assert same(places(win.st, win.spec), want), name
    for part in ("target", "source", "object_move"):
        assert [(p.get(part) or {}).get("items") for p in win.spec["shots"]] == [(p.get(part) or {}).get("items") for p in before["shots"]]
    assert not errors


def test_two_objects_that_touch_at_half_size_stay_two(own):
    app, win, errors = own
    k = key(win); n = [number(win.st, k, p) for p in TOUCH]; assert n[0] != n[1]
    win.bin_volume(2); loaded(app, win); a, b = (middle(win.st, k, i) for i in n)
    assert a is not None and b is not None and a[2] < 64 < b[2] + 2 and not errors


def test_a_file_switched_off_and_on_after_a_flip_has_the_same_objects(own):
    """E-25: nobody could look for the objects while the segmentation was off."""
    app, win, errors = own
    fill_in(win); quiet(app, win); want = places(win.st, win.spec); src = win.st.seg_sources[0]["key"]
    win.set_segmentation(src, False); loaded(app, win); win.flip_volume(["x"]); loaded(app, win)
    win.set_segmentation(src, True); loaded(app, win); quiet(app, win)
    assert same(places(win.st, win.spec), want) and not errors


def frames(plan, pid):
    fr = [f for f in plan.frames if f.get("part") == pid]
    return fr, {len((f.get("target") or {}).get("items") or []) for f in fr if f.get("e")}, sum("om" in f for f in fr)


def test_a_part_goes_on_with_the_objects_that_are_there(own):
    """E-26: three objects of which one is too small at half size; and parts of which none is left."""
    app, win, errors = own
    k = key(win); speck = number(win.st, k, SPECK); two = [number(win.st, k, p) for p in BALLS[:2]]; ids = {}
    for name, ns in (("some", two + [speck]), ("none", [speck])):
        items = [{"structure": k, "component": n} for n in ns]
        a = sb.new_part("focus", seconds=1); a["target"] = {"items": copy.deepcopy(items)}
        b = sb.new_part("overview", seconds=1); b["object_move"] = ob.new_move([(k, n) for n in ns], kind="spin")
        c = sb.new_part("path", source=dict(kind="follow", items=copy.deepcopy(items)))
        for what, p in (("close-up", a), ("move", b), ("path", c)):
            win.spec["shots"].append(p); ids[name, what] = p["id"]
    win.spec["fills"] = [F.new_fill({"kind": "inside", "structures": [k], "objects": [speck]}, name="Speck")]
    win.editor.commit(); quiet(app, win)
    assert frames(sb.build_plan(win.spec, win.st.ds), ids["some", "close-up"])[1] == {3}
    win.bin_volume(2); loaded(app, win); quiet(app, win)
    text = win.msg_lbl.text(); assert "Too small to be shown at this size" in text and "Speck" in text and "back at full size" in text, text
    pl = sb.build_plan(win.spec, win.st.ds)
    fr, n, _ = frames(pl, ids["some", "close-up"]); assert fr and n == {2}
    fr, _, moved = frames(pl, ids["some", "move"]); assert fr and moved
    from tomoreveal.paths import missing_paths
    assert until(app, lambda: not missing_paths(win.spec, win.st.ds) or not win.prev_timer.isActive())
    assert pl.problems[ids["none", "close-up"]] == "none of its objects is there at this size"
    win.st.ren.draw(fr[len(fr) // 2], win.spec, (320, 180), aa=False)  # (it can be drawn)
    m, rep = F.compute(win.spec, win.st.ds, win.spec["fills"][0]); assert m is None and rep["skipped"] == F.NONE_THERE
    saved = copy.deepcopy([p.get("target") for p in win.spec["shots"]])
    win.bin_volume(1); loaded(app, win); quiet(app, win)
    assert [p.get("target") for p in win.spec["shots"]] == saved
    pl = sb.build_plan(win.spec, win.st.ds); assert frames(pl, ids["some", "close-up"])[1] == {3} and frames(pl, ids["none", "close-up"])[0]
    assert not errors


def test_a_flipped_project_says_that_it_needs_the_new_numbers(own, tmp_path):
    """D19: an older version refuses it; saved and opened, every object is the same."""
    app, win, errors = own
    fill_in(win); win.editor.commit(); plain = str(tmp_path / "plain.tomoreveal"); win.project.save_to(plain)
    assert pj.OBJECT_NUMBERS not in (json.load(open(plain, encoding="utf-8")).get("requires") or [])
    want = places(win.st, win.spec); win.flip_volume(["y"]); loaded(app, win); win.bin_volume(2); loaded(app, win); quiet(app, win)
    path = str(tmp_path / "flipped.tomoreveal"); win.project.save_to(path)
    assert pj.OBJECT_NUMBERS in json.load(open(path, encoding="utf-8"))["requires"]
    win.project.open(path); loaded(app, win); quiet(app, win)
    assert win.st.flip == ("y",) and win.st.bin == 2 and same(places(win.st, win.spec), want) and not win.project.dirty and not errors


def older(win, path):
    """The same project as an older version wrote it: with the numbers of the data as shown, and without the mark."""
    from scipy import ndimage as nd
    k = key(win); st = win.st; v = np.flip(volume(), ["zyx".index(a) for a in st.flip])[::st.bin, ::st.bin, ::st.bin]
    lab, _ = nd.label(v, structure=np.ones((3, 3, 3))); i = st.ds.id_of(k); box = st.ds.bbox[i]; now = st.ds.components(i)[0]
    win.project.save_to(path); d = json.load(open(path, encoding="utf-8"))
    from tomoreveal.object_numbers import each
    each(d["spec"], lambda _k, n: int(np.bincount(lab[box][now == n]).argmax()))
    d["requires"] = [r for r in d.get("requires") or [] if r != pj.OBJECT_NUMBERS]
    json.dump(d, open(path, "w", encoding="utf-8")); return d


@pytest.mark.parametrize("way", ["open", "switched off", "autosave", "render"])
def test_an_older_flipped_project_shows_the_same_objects(own, tmp_path, way):
    app, win, errors = own
    fill_in(win); quiet(app, win); want = places(win.st, win.spec)
    win.flip_volume(["x", "z"]); loaded(app, win); win.bin_volume(2); loaded(app, win); quiet(app, win)
    path = str(tmp_path / "old.tomoreveal"); d = older(win, path); src = win.st.seg_sources[0]["key"]
    old = {q for q in _numbers(d["spec"])}; assert old != set(_numbers(win.spec))  # (the test would prove nothing)
    if way == "switched off":
        d["segmentation_enabled"] = {src: False}; json.dump(d, open(path, "w", encoding="utf-8"))
    if way == "render":
        from tomoreveal.prepare import open_project
        st, spec, _ = open_project(path, log=lambda *a: None); assert same(places(st, spec), want); return
    if way == "autosave":
        auto = str(tmp_path / "auto.json"); json.dump(d, open(auto, "w", encoding="utf-8")); win.project.restore(auto)
    else:
        win.project.open(path)
    loaded(app, win); quiet(app, win)
    if way == "switched off":
        assert win.st.ds.id_of(src + "#1") is None; win.set_segmentation(src, True); loaded(app, win); quiet(app, win)
    assert same(places(win.st, win.spec), want) and not errors


def _numbers(spec):
    from tomoreveal.object_numbers import named
    return sorted(named(spec))


def test_an_older_project_without_its_file_is_not_saved_over(own, tmp_path, monkeypatch):
    app, win, errors = own
    fill_in(win); quiet(app, win); win.flip_volume(["x"]); loaded(app, win); quiet(app, win)
    path = str(tmp_path / "old.tomoreveal"); older(win, path); before = open(path, "rb").read()
    lab = win.st.seg_sources[0]["path"]; win.start_over(); loaded(app, win); os.rename(lab, lab + ".away")

    def skip(problems):
        for r in problems:
            r["choice"] = "skip"
        return True
    monkeypatch.setattr(win.project, "ask_relink", skip); win.project.open(path); loaded(app, win); quiet(app, win)
    text = win.msg_lbl.text(); assert "Your old project is not changed" in text and "things_labels.mrc" in text, text
    asked = []
    from PySide6 import QtWidgets as QtW
    monkeypatch.setattr(QtW.QFileDialog, "getSaveFileName", lambda *a, **k: (asked.append(a[2]), ("", ""))[1])
    win.project.save(); assert win.project.path is None and os.path.basename(asked[0]) == "old without things_labels.mrc.tomoreveal"
    assert open(path, "rb").read() == before and not _numbers(win.spec) and not errors
