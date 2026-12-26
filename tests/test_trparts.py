"""PLAN-3.7 Phase 15 (built after 3.14.0): export parts to a .trparts file and import them into another project."""
import copy
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, cuts as cm, storyboard as sb, trparts as T
from tomoreveal.common import UserError


def movie(ds):
    spec = tr.default_spec(ds); keys = [c["key"] for c in ds.classes.values()]
    ves = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles")
    a, b, c = (sb.new_part("overview", motion="spin", seconds=1.0), sb.new_part("focus", seconds=1.5),
               sb.new_part("hold", seconds=0.5))
    b["target"] = {"items": [{"structure": ves, "component": 1}]}; b["each"] = {keys[0]: "hide"}
    b["future_field"] = {"kept": True}  # (a key this version does not know survives the trip)
    spec["shots"] = [a, b, c]
    arrow = an.new_arrow([100.0, 150.0, 20.0], structure=ves, label="vesicle", parts=[b["id"]])
    other = an.new_arrow([10.0, 10.0, 10.0], parts=[a["id"]])
    spec["annotations"] = [arrow, other]
    cut = cm.new_cut("box", ds.shape, applies_to=[ves]); spec["cuts"] = [cut]; b["cuts"] = {"on": [cut["id"]]}
    a["cuts"] = {"on": []}
    return spec, a, b, c, ves


def test_export_then_import_into_the_same_project(studio, tmp_path):
    ds = studio.ds; spec, a, b, c, ves = movie(ds)
    data = T.export_data(spec, ds, [b["id"]], look=True)
    assert [p["id"] for p in data["parts"]] == [b["id"]] and len(data["annotations"]) == 1  # only what b shows
    assert [x["id"] for x in data["cuts"]] == [spec["cuts"][0]["id"]] and ves in data["structures"]
    path = T.write(str(tmp_path / "x.trparts"), data); back = T.read(path)
    assert json.loads(open(path, encoding="utf-8").read())["format"] == "tomoreveal-parts"
    here = {k: {"name": v["name"], "colour": v["color"]} for k, v in ((c["key"], c) for c in ds.classes.values())}
    m = T.match(back, here); assert all(m[k] == k for k in back["structures"]) and T.all_matched(back, m, ds.shape) is False  # (a look)
    new, ids = T.imported(spec, back, m, "same", False, after=c["id"], grid=ds.shape)
    assert [p["id"] for p in new["shots"]][:3] == [a["id"], b["id"], c["id"]] and new["shots"][3]["id"] == ids[0] != b["id"]
    imp = new["shots"][3]; assert imp["future_field"] == {"kept": True}
    assert len(new["cuts"]) == 2 and imp["cuts"]["on"] == [new["cuts"][1]["id"]] != [new["cuts"][0]["id"]]
    assert an.shown_in(new["annotations"][-1], ids[0]) and not an.shown_in(new["annotations"][-1], b["id"])
    # into a copy of the project without that part, at the same place: the same pictures (ids aside)
    other = copy.deepcopy(spec); other["shots"] = [a, c]; other["annotations"] = [spec["annotations"][1]]; other["cuts"] = []
    new2, ids2 = T.imported(other, back, m, "same", False, after=a["id"], grid=ds.shape)
    names = {ids2[0]: b["id"], new2["cuts"][0]["id"]: spec["cuts"][0]["id"],
             new2["annotations"][-1]["id"]: spec["annotations"][0]["id"]}

    def keys(sp, pid):
        out = []
        for f in sb.build_plan(copy.deepcopy(sp), ds).frames:
            if f["part"] == pid:
                k = str(sb.state_key(f))
                for x, y in names.items():
                    k = k.replace(x, y)
                out.append(k)
        return out
    orig, copy_ = keys(spec, b["id"]), keys(new2, ids2[0])
    assert orig and orig == copy_
    with pytest.raises(UserError, match="not a TomoReveal parts file"):
        open(tmp_path / "bad.trparts", "w").write("{}"); T.read(str(tmp_path / "bad.trparts"))


def test_matching_and_positions():
    data = {"structures": {"a#1": {"name": "Vesicles", "colour": "#3399ff"}, "a#2": {"name": "ER", "colour": "#ff0000"},
                           "a#3": {"name": "Actin", "colour": "#00ff00"}}, "source": {"grid": [48, 320, 256]}}
    here = {"b#1": {"name": "vesicles", "colour": "#000000"}, "b#2": {"name": "membrane", "colour": "#f80508"}}
    assert T.match(data, here) == {"a#1": "b#1", "a#2": "b#2", "a#3": None}  # name, then colour, then left out
    piece = {"shots": [{"id": "p", "type": "slide", "from": 10, "to": 40, "waypoints": [{"point": [255.0, 0.0, 47.0]}],
                        "each": {"a#3": "hide", "a#1": "glass"}}], "annotations": [], "cuts": [], "models": []}
    r = T._renamed(piece, {"a#1": "b#1", "a#3": None})
    assert r["shots"][0]["each"] == {"b#1": "glass"}
    T.place_points(r, "scale", (48, 320, 256), (24, 160, 128))  # a half-size copy: the same places
    p = r["shots"][0]
    assert p["waypoints"][0]["point"] == pytest.approx([127.0, 0.0, 23.0]) and (p["from"], p["to"]) == (5, 20)
    q = {"shots": [{"id": "p", "type": "hold", "waypoints": [{"point": [50.0, 60.0, 10.0]}]}]}
    T.place_points(q, "clip", (48, 320, 256), (48, 320, 256), {"x": [40, 140]}, {"x": [100, 200]})
    assert q["shots"][0]["waypoints"][0]["point"] == pytest.approx([110.0, 60.0, 10.0])


def test_left_out_structures_and_clashing_models_and_damaged_files(tmp_path):
    """Review 2026-12-09: a left-out structure stayed where it was a value (a close-up's target), a model with an id
    already used here shared its structure key, and a damaged file gave a traceback."""
    piece = {"shots": [{"id": "p", "type": "focus", "target": {"class": "a#3", "component": 1},
                        "look": {"outline_only": ["a#3", "a#1"]}, "object_move": {"items": [{"structure": "a#3", "component": 2},
                                                                                             {"structure": "a#1", "component": 1}]}}]}
    r = T._renamed(piece, {"a#1": "b#1", "a#3": None})["shots"][0]
    assert "class" not in r["target"] and r["look"]["outline_only"] == ["b#1"]
    assert r["object_move"]["items"] == [{"structure": "b#1", "component": 1}]
    spec = {"shots": [{"id": "x", "type": "hold"}], "models": [{"id": "m1", "path": "/here/a.pdb"}]}
    data = {"format": T.FORMAT, "schema": 1, "source": {}, "structures": {},
            "parts": [{"id": "p", "type": "focus", "target": {"items": [{"structure": "model:m1#1", "component": None}]}}],
            "models": [{"id": "m1", "path": "/there/b.pdb"}]}
    out, ids = T.imported(spec, data, {}, positions="same")
    other = next(m for m in out["models"] if m["path"] == "/there/b.pdb")
    assert other["id"] != "m1" and len({m["id"] for m in out["models"]}) == 2
    assert out["shots"][1]["target"]["items"][0]["structure"] == f"model:{other['id']}#1"
    for bad in ({"format": T.FORMAT, "schema": "one", "parts": []}, {"format": T.FORMAT, "parts": [{"type": "hold"}]}):
        f = tmp_path / "bad.trparts"; f.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(UserError, match="damaged"):
            T.read(str(f))
    f.write_text(json.dumps({"format": T.FORMAT, "schema": 1, "parts": []}), encoding="utf-8")
    assert T.all_matched(T.read(str(f)), {}, (1, 1, 1)) is False
    f.write_text("{not json", encoding="utf-8")
    with pytest.raises(UserError) as e:
        T.read(str(f))
    assert "Error" not in str(e.value)


QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_in_the_window(window, tmp_path, monkeypatch):
    app, win, errors = window
    import tomoreveal.gui_trparts as gt
    shots = win.spec["shots"]; pid = shots[1]["id"]; n = len(shots)
    out = str(tmp_path / "w.trparts")
    monkeypatch.setattr(gt, "ask_export", lambda w, p: dict(first=shots[1]["id"], last=shots[2]["id"], path=out, look=False))
    assert gt.export(win, pid) == out and len(T.read(out)["parts"]) == 2
    monkeypatch.setattr(gt, "ask_file", lambda w: out)
    h0 = win.editor.history.pos
    ids = gt.import_file(win); pump(app)  # everything matches: no dialog
    assert len(ids) == 2 and len(win.spec["shots"]) == n + 2 and win.editor.history.pos == h0 + 1
    assert win.parts_panel.open_id == ids[0] or win.selected_part == ids[0]
    win.editor.undo(); pump(app); assert len(win.spec["shots"]) == n
    # another look in the file: the dialog asks; Cancel changes nothing
    d = T.read(out); d["look"] = {"look": {}, "style": {}}; T.write(out, d)
    asked = []
    monkeypatch.setattr(gt, "ask_import", lambda w, data, m: asked.append(m))
    assert gt.import_file(win) is None and asked and len(win.spec["shots"]) == n
    assert win.project.act_import_parts.toolTip()
    assert not errors, errors


def test_a_shifted_view_keeps_its_shift():
    """Plan fix3, M-01: a pan is a shift, not a place ("Relative to the clip box" with pan 0, 0, 0 gave 60, 0, 0)."""
    for pan, how, want in (([0.0, 0.0, 0.0], "clip", [0.0, 0.0, 0.0]), ([10.0, 4.0, 0.0], "clip", [20.0, 4.0, 0.0]), ([51.0, 0.0, 0.0], "scale", [25.4, 0.0, 0.0])):
        q = {"shots": [{"id": "p", "type": "overview", "view": {"pan": list(pan), "pivot": [50.0, 60.0, 10.0]}}]}
        T.place_points(q, how, (48, 320, 256), (48, 320, 128) if how == "scale" else (48, 320, 256), {"x": [40, 140]}, {"x": [20, 220]})
        assert q["shots"][0]["view"]["pan"] == pytest.approx(want)
