"""25 Dec 2026: the smaller points of the review with every skill (section D of its report), without the window."""
import copy
import gzip
import json
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, auto_labels as al, blender as BL, cards, cuts as cm, edits, encode, fills as F, look as lk, models as M, overlays as ov
from tomoreveal import project as pj, storyboard as sb, trparts as T
from test_blender import made  # noqa: F401 (fixture)


# ---- names
MEMBRANES = ("lysosomes", "Autophagosome", "phagophore", "amphisome", "multivesicular bodies", "lamellar body", "MVB", "peroxisomes", "caveolae", "TGN",
             "ERGIC", "endoplasmic reticulum", "clathrin-coated vesicle", "OM", "S-layer", "cristae", "exosomes")
NOT = ("membrane protein", "membrane-bound ribosomes", "vesicle coat", "ribosomes", "PG", "MT", "mitotic spindle", "proteasome", "actin", "carboxysomes")


def test_organelles_are_recognised_by_name():
    assert [n for n in MEMBRANES if not lk.membrane_name(n)] == [] and [n for n in NOT if lk.membrane_name(n)] == []
    inside = ("lysosomes", "autophagosomes", "MVBs", "liposome", "mito", "carboxysome", "nuclei", "ER", "dark vesciles")
    assert all(F.leaves_inside(n) for n in inside) and not any(F.leaves_inside(n) for n in ("phagophore", "mitochondrial ribosomes", "OM", "actin", "membrane protein"))


def test_new_structures_keep_what_their_name_says_and_older_ones_what_they_had():
    c = {"a": {"name": "lysosomes"}, "b": {"name": "membrane protein"}, "c": {"name": "actin"}, "d": {"name": "OM", "membrane": False}}; lk.mark_membranes(c)
    assert c["a"]["membrane"] is True and c["b"]["membrane"] is False and "membrane" not in c["c"] and c["d"]["membrane"] is False
    assert not lk.is_membrane({}, None, "lysosomes")  # (a project from before draws as it did)


def test_a_plain_names_file_is_read(tmp_path):
    from tomoreveal.volumes import sidecar_classes
    (tmp_path / "a.json").write_text(json.dumps({"1": "phagophore", "2": {"name": "ribosomes", "color": "#112233"}, "note": "x", "3": 7, "4": {"name": ["x"]}}))
    assert sidecar_classes(str(tmp_path / "a.mrc")) == {1: {"name": "phagophore"}, 2: {"name": "ribosomes", "color": "#112233"}, 4: {}}


# ---- fills
def _ring(shape, r0, r1, at=(0, 0), z=(0, None)):
    yy, xx = np.mgrid[:shape[1], :shape[2]]; d = np.hypot(yy - shape[1] / 2 - at[0], xx - shape[2] / 2 - at[1]); m = np.zeros(shape, bool)
    m[z[0]:z[1]] = (d >= r0) & (d < r1)
    return m, d


@pytest.mark.parametrize("off", (0, 6))
def test_the_gap_of_a_double_membrane(off):
    shape = (12, 160, 160); outer, d = _ring(shape, 60, 64); inner, di = _ring(shape, 42, 46, (off, 0)); gap = np.broadcast_to((d < 60) & (di >= 46), shape)
    for a, b in ((outer, inner), (inner, outer)):
        got = F.between(a, b, ~(outer | inner)); assert (got & gap).sum() > 0.97 * gap.sum() and not (got & ~gap).any()
    got = F.flood_slices(outer | inner, outer | inner, (80, 80 + 55, 6)); assert (got & gap).sum() > 0.97 * gap.sum() and not (got & ~gap).any()
    assert F.flood_slices(outer | inner, outer | inner, (2, 2, 6)) is None  # (outside both)


def test_two_sheets_side_by_side_are_filled_as_before():
    a = np.zeros((6, 80, 80), bool); b = a.copy(); a[:, 10:70, 20:23] = True; b[:, 10:70, 50:53] = True
    assert F._ring(a, b) is None; got = F.between(a, b, ~(a | b)); assert got[3, 40, 35] and not got[3, 40, 60]


def test_the_vesicles_in_a_multivesicular_body_stay_empty():
    shape = (30, 90, 90); zz, yy, xx = np.mgrid[:30, :90, :90]
    ball = lambda c, r: (zz - c[0]) ** 2 + (yy - c[1]) ** 2 + (xx - c[2]) ** 2 < r * r  # noqa: E731
    mvb = _ring(shape, 36, 40)[0]; small = ball((15, 45, 45), 9) & ~ball((15, 45, 45), 6); occ = mvb | small
    m = np.broadcast_to(np.hypot(yy[0] - 45, xx[0] - 45) < 36, shape) & ~occ
    out = F.enclosed_within(m, mvb, occ); assert np.array_equal(out, ball((15, 45, 45), 6) & m)
    assert not F.enclosed_within(m & ~out, mvb, mvb).any() and F.new_fill({"kind": "inside"})["vesicles_out"]
    f = F.new_fill({"kind": "inside", "structures": ["a"]}); old = {k: v for k, v in f.items() if k != "vesicles_out"}; assert F.compute_key(f, 1) != F.compute_key(old, 1)


# ---- labels
@pytest.fixture
def labelled(studio):
    spec = tr.default_spec(studio.ds); p = sb.new_part("overview", motion="none", seconds=6); spec["shots"] = [p]; key = studio.ds.key_of(2)
    a = an.new_arrow([60.0, 60.0, 20.0], key, None, spec["classes"][key]["name"], parts=[p["id"]]); a["show"]["start"] = 1.0; al.renew(a)
    b = an.new_arrow([80.0, 60.0, 20.0], key, None, "mine", parts=[p["id"]]); spec["annotations"] = [a, b]
    return studio, spec, p, key


def test_labels_of_copied_and_split_parts_are_still_automatic(labelled):
    st, spec, p, key = labelled; edits.duplicate_part(spec, p["id"]); assert len(al.of_part(spec, None)) == 2 and len(an.items(spec)) == 4
    spec["shots"] = [q for q in spec["shots"] if q["id"] == p["id"]]; spec["annotations"] = spec["annotations"][:1]
    out = edits.split_part(spec, st.ds, p["id"], 90); assert len(spec["shots"]) == 2 and len(al.of_part(spec, None)) == len(an.items(spec)) == 2, out
    edits.join_parts(spec, st.ds, spec["shots"][0]["id"]) if edits.join_parts.__code__.co_argcount == 3 else edits.join_parts(spec, spec["shots"][0]["id"])
    assert len(spec["shots"]) == 1 and len(al.of_part(spec, None)) == len(an.items(spec)) == 1


def test_labels_take_a_new_name_and_go_with_their_part(labelled):
    st, spec, p, key = labelled; old = copy.deepcopy(spec); spec["classes"][key]["name"] = "Lysosomes"; al.follow(old, spec)
    assert [a["label"]["text"] for a in an.items(spec)] == ["Lysosomes", "mine"] and len(al.of_part(spec, None)) == 1
    locked = copy.deepcopy(old); locked["shots"][0]["lock"] = True; new = copy.deepcopy(locked); new["classes"][key]["name"] = "x"; al.follow(locked, new)
    assert new["annotations"][0]["label"]["text"] != "x"
    old = copy.deepcopy(spec); spec["shots"] = [sb.new_part("overview")]; al.follow(old, spec); assert [a["label"]["text"] for a in an.items(spec)] == ["mine"]


def test_every_structure_without_a_label_is_named(studio, needs_3d):
    spec = tr.default_spec(studio.ds); p = sb.new_part("overview", motion="none", seconds=3); spec["shots"] = [p]; plan = sb.build_plan(spec, studio.ds)
    got, no = al.label_part(studio.ren, spec, plan, p, most=1); want = {n for _, _, n in al.names(spec, studio.ds, p)}
    assert len(got) == 1 and set(no) | {got[0]["label"]["text"]} == want and al.MOST >= 8


# ---- files from others
def test_only_pictures_go_into_a_parts_file(tmp_path):
    from PIL import Image
    note = tmp_path / "private.txt"; note.write_text("secret"); logo = tmp_path / "logo.png"; Image.new("RGB", (4, 4)).save(logo)
    card = sb.new_part("card"); card["background"] = {"kind": "image", "image": str(note)}; card["blocks"] = [{"kind": "image", "path": str(logo)}]
    data = dict(format=T.FORMAT, schema=T.SCHEMA, parts=[card], source={}); left = []; out = T.write(str(tmp_path / "a.trparts"), data, left)
    files = os.listdir(tmp_path / "a_files"); assert len(files) == 1 and files[0].endswith("logo.png") and left == [str(note)] and out.endswith(".trparts")


def test_a_far_too_large_picture_leaves_the_card_without_it(tmp_path, monkeypatch):
    from PIL import Image
    p = tmp_path / "big.png"; Image.new("RGB", (64, 64), "#ff0000").save(p); monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    im = cards.background({"kind": "image", "image": str(p), "color": "#102030"}, (32, 18)); assert im.getpixel((5, 5))[:3] == (16, 32, 48)


def test_a_compressed_map_is_measured_unpacked(tmp_path, monkeypatch):
    p = tmp_path / "m.mrc.gz"; h = np.zeros(256, "<i4"); h[:4] = (2000, 2000, 600, 2)
    with gzip.open(p, "wb") as f:
        f.write(h.tobytes() + bytes(1000))
    monkeypatch.setattr(M, "free_memory", lambda: 5e9)
    with pytest.raises(M.UserError, match="9.6 GB"):
        M.read(str(p))


@pytest.mark.parametrize("text", ('[]', '{"formats": 3}', '{"chunks_done": "many"}', '{"total": null, "chunks_done": 1}', '"x"', "{"))
def test_a_damaged_record_of_a_stopped_movie_is_none(tmp_path, text):
    out = str(tmp_path / "a.mp4"); open(encode._state_path(out), "w").write(text); assert encode.read_partial(out) is None


def test_a_part_is_never_longer_than_an_hour(studio):
    spec = tr.default_spec(studio.ds); spec["output"]["fps"] = 1; spec["shots"] = [sb.new_part("hold", seconds=2e6)]
    assert len(sb.build_plan(spec, studio.ds).frames) <= sb.LONGEST + 60


def test_a_skipped_file_is_replaced_only_by_a_new_one_of_its_name():
    e = lambda p: dict(key="labels:" + p, kind="labels", path=p)  # noqa: E731
    st = dict(sources=[e("/a/labels.mrc")], segmentation_enabled={}); lost = dict(sources=[e("/b/labels.mrc")], segmentation_enabled={}, tomogram_source=None, tomogram_auto=False)
    assert len(pj.with_skipped(st, lost, {"/a/labels.mrc"})["sources"]) == 2 and len(pj.with_skipped(st, lost, set())["sources"]) == 1


# ---- Blender
def test_what_blender_does_not_get_is_named(made):  # noqa: F811
    st, s, plan, folder, path = made; ds = st.ds; base = BL.left_behind(s, plan); key = ds.key_of(2)
    assert not any("height" in x or "dissolves" in x for x in base)
    s = copy.deepcopy(s); s["classes"][key]["style"] = {"kind": "mesh", "colour_by": {"by": "height"}}; s["shots"][1]["transition"] = 0.6; s["shots"][1]["transition_in"] = {"kind": "dissolve"}
    got = " / ".join(BL.left_behind(s, sb.build_plan(copy.deepcopy(s), ds))); assert "colours by height" in got and "dissolves" in got and "mesh" in got


@pytest.mark.parametrize("change", ({"colour": [0.5]}, {"middle": [1.0, 2.0]}, {"middle": [float("nan"), 1.0, 1.0]}))
def test_a_damaged_object_from_blender_is_refused(tmp_path, change):
    d = dict(what="objects", shape=[48, 300, 300], objects=[{**dict(name="a", file="a.ply", middle=[1.0, 2.0, 3.0], colour=[0.5, 0.5, 0.5]), **change}])
    (tmp_path / "a.ply").write_text("ply"); pytest.raises(M.UserError, BL.models_of_back, d, str(tmp_path), (48, 300, 300))
    pytest.raises(M.UserError, BL.models_of_back, dict(d, objects=5), str(tmp_path), (48, 300, 300))


def test_a_camera_from_blender_with_a_strange_rate_is_refused():
    d = dict(what="camera", shape=[48, 300, 300], unit=0.01, centre=[1, 1, 1], frames=[dict(matrix=np.eye(4)[:3].ravel().tolist(), fov=30.0)] * 3)
    assert BL.camera_part(dict(d, fps=30), (48, 300, 300))["type"] == "path"
    for fps in ("x", 1e-6, 0, None):
        pytest.raises(M.UserError, BL.camera_part, dict(d, fps=fps), (48, 300, 300))


# ---- motion and picture
def test_a_spin_with_a_push_in_only_comes_closer(studio):
    ds = studio.ds; spec = tr.default_spec(ds); p = sb.new_part("focus", seconds=4, target={"items": [{"structure": ds.key_of(1), "component": None}]})
    p["move"] = {"kind": "spin", "axis": "z", "turns": 1}; p["push"] = {"on": True, "start": 1.0, "end": 1.8}; spec["shots"] = [p]
    fr = [f["pose"] for f in sb.build_plan(spec, ds).frames if f["phase"] == "main"]; d = np.array([q["dist"] for q in fr]); assert (np.diff(d) <= 1e-3).all() and d[-1] < d[0]


def test_a_split_leaves_the_dissolve_of_a_cut_as_it_was(studio):
    ds = studio.ds; spec = tr.default_spec(ds); a, b = (sb.new_part("overview", motion="none", seconds=4) for _ in "ab"); spec["shots"] = [a, b]; b["transition"] = 0.0
    b["transition_in"] = {"kind": "flight"}; c = cm.new_cut("plane", ds.shape); c.update(soft=True, only_in=[b["id"]]); spec["cuts"] = [c]
    way = lambda s: [f.get("cutm") for f in sb.build_plan(copy.deepcopy(s), ds).frames if f.get("cutm") is not None]  # noqa: E731
    whole = way(spec); n = len(sb.build_plan(copy.deepcopy(spec), ds).frames); assert len(whole) > 6
    edits.split_part(spec, ds, b["id"], n - 120 + 5); assert way(spec) == whole


def test_the_slice_number_can_be_read_over_a_light_slice(studio, needs_3d):
    assert ov.DEFAULTS["slice_label"]["edge"] is False and ov.DEFAULTS["title"]["edge"] is False  # (older projects look as before)
    ds = studio.ds; spec = tr.default_spec(ds); spec["shots"] = [sb.new_part("slide_up", seconds=1)]; spec["view"]["tilt"] = 5; f = sb.build_plan(spec, ds).frames[5]; pics = []
    for edge in (False, True):
        ov.set_item(spec, "slice_label", edge=edge, x=0.5, y=0.5, anchor="middle-center"); img = studio.ren.draw(dict(f), spec, (640, 360)); r = studio.ren.last_rects["slice_label"]; assert r["shown"]
        x0, y0, x1, y1 = (int(v) for v in r["box"]); pics.append(np.asarray(img)[y0 - 2:y1 + 2, x0 - 2:x1 + 2, :3].astype(int))
    assert (pics[1].max(-1) < 40).sum() > (pics[0].max(-1) < 40).sum() + 30


def test_two_structures_that_look_alike_are_found(studio):
    from tomoreveal.gui_preflight import close_colours
    ds = studio.ds; spec = tr.default_spec(ds); keys = [ds.key_of(k) for k in ds.classes if not lk.is_membrane(spec, ds.key_of(k), ds.classes[k]["name"])][:2]
    if len(keys) < 2:
        pytest.skip("needs two structures")
    for k, c in zip([ds.key_of(q) for q in ds.classes], ("#0072b2", "#e69f00", "#009e73", "#cc79a7")):
        spec["classes"][k]["color"] = c
    assert close_colours(spec, ds) is None; spec["classes"][keys[0]]["color"] = "#0072b2"; spec["classes"][keys[1]]["color"] = "#0574b4"; assert close_colours(spec, ds) is not None
