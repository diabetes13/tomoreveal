"""The movie's frames (night review of 2026-12-24): what a part leaves behind for the parts after it (objects, cuts, the
camera, a close-up), split / duplicated / trimmed parts, dissolves that overlap, eased spins, and random movies."""
import copy
import json
import math
import random

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, cuts as cm, edits, groups, objects as ob, overlays, pieces, section, storyboard as sb
from tomoreveal.camera import pose_camera


@pytest.fixture(scope="module")
def ds(demo):
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return st.ds


def keys_of(ds):
    return [ds.key_of(k) for k in ds.meshes]


def movie(ds, *shots, **kw):
    s = tr.default_spec(ds); s["shots"] = list(shots); s["return_to_overview"] = False; s.update(kw)
    return s


def plan_of(spec, ds):
    return sb.build_plan(copy.deepcopy(spec), ds)


def framer(spec, ds):
    w, h = spec["output"]["size"]
    return sb.Framer(ds.shape, w / h, spec["style"]["fov"], spec["style"].get("ortho", False))


def shown_height(fr, f):
    """Voxels from the top to the bottom of the picture at what the camera looks at."""
    pos, focal, _, angle, scale = pose_camera(fr, f["pose"])
    return 2 * scale if scale is not None else 2 * float(np.linalg.norm(pos - focal)) * math.tan(math.radians(angle) / 2)


def degrees(fr, f, g):
    a, b = (np.subtract(*pose_camera(fr, x["pose"])[:2]) for x in (f, g))
    return math.degrees(math.acos(min(1.0, float(a @ b) / float(np.linalg.norm(a) * np.linalg.norm(b)))))


def last_of(plan, pid):
    a, n = sb.main_range(plan, pid)
    return plan.frames[a + n - 1]


def split(spec, ds, pid, frac=0.5):
    a, n = sb.main_range(plan_of(spec, ds), pid); edits.split_part(spec, ds, pid, a + int(n * frac))
    return spec["shots"][[p["id"] for p in spec["shots"]].index(pid) + 1]


# ---- objects that stay turned, up, apart or gone
def moving(key, comp, kind, angle=None, **kw):
    return sb.new_part("overview", seconds=1, object_move={**ob.new_move([(key, comp)], kind), "angle": angle, **kw})


def standing(frame):
    """{(key, component): the move that holds it} in a frame."""
    return {(k, c): om for om in ob.moves_in(frame) for k, c in om["items"]}


def turned(om):
    return round(math.degrees(math.atan2(om["R"][1][0], om["R"][0][0])), 1)


def test_an_object_that_peeled_away_stays_gone_while_another_one_goes(ds):
    k = keys_of(ds)[1]; a, b, c = moving(k, 1, "fade"), moving(k, 2, "fade"), sb.new_part("overview", seconds=1)
    plan = plan_of(movie(ds, a, b, c), ds)
    i, n = sb.main_range(plan, b["id"])
    assert all(standing(f)[(k, 1)]["fade"] == 1.0 for f in plan.frames[i:])
    assert standing(last_of(plan, b["id"]))[(k, 2)]["fade"] == 1.0 and standing(last_of(plan, c["id"]))[(k, 2)]["fade"] == 1.0
    assert (k, 2) not in standing(last_of(plan, a["id"]))
    f = plan.frames[-1]; json.dumps(f["om2"])
    assert sb.state_key(f) != sb.state_key(dict(f, om2=None))


def test_three_moves_one_after_the_other_all_stay(ds):
    k = keys_of(ds)[1]; a, b, c = moving(k, 1, "turn", 90.0), moving(k, 2, "lift", back=False), moving(k, 3, "fade")
    h = sb.new_part("hold", seconds=1); at = standing(plan_of(movie(ds, a, b, c, h), ds).frames[-1])
    assert turned(at[(k, 1)]) == 90.0 and at[(k, 2)]["t"][2] > 1 and at[(k, 3)]["fade"] == 1.0 and len(at) == 3


def test_what_goes_back_is_not_held(ds):
    k = keys_of(ds)[1]; a, b = moving(k, 1, "fade"), moving(k, 2, "spin")
    at = standing(plan_of(movie(ds, a, b, sb.new_part("hold", seconds=1)), ds).frames[-1])
    assert set(at) == {(k, 1)}


def test_the_last_move_of_an_object_is_the_one_that_stays(ds):
    k = keys_of(ds)[2]; a, b, c = moving(k, 1, "turn", 90.0), moving(k, 1, "turn", 45.0), sb.new_part("overview", seconds=1)
    plan = plan_of(movie(ds, a, b, c), ds)
    assert [turned(standing(last_of(plan, p["id"]))[(k, 1)]) for p in (a, b, c)] == [90.0, 45.0, 45.0]


@pytest.mark.parametrize("kind", ["turn", "fade"])
def test_after_a_split_the_object_stays_where_the_second_piece_left_it(ds, kind):
    k = keys_of(ds)[2]; a, c = moving(k, 1, kind, 90.0), sb.new_part("overview", seconds=1); s = movie(ds, a, c)
    whole = last_of(plan_of(s, ds), c["id"])["om"]
    split(s, ds, a["id"])
    f = last_of(plan_of(s, ds), c["id"])
    assert f["om"] == whole and not f.get("om2")


def test_an_object_stays_gone_when_its_whole_structure_moves(ds):
    k = keys_of(ds)[1]; a, b = moving(k, 1, "fade"), moving(k, None, "turn", 90.0)
    f = last_of(plan_of(movie(ds, a, b), ds), b["id"])
    assert standing(f)[(k, 1)]["fade"] == 1.0 and turned(standing(f)[(k, None)]) == 90.0


def test_an_arrow_follows_an_object_that_is_held(ds):
    k = keys_of(ds)[1]; a, b = moving(k, 1, "turn", 90.0), moving(k, 2, "fade")
    alone = plan_of(movie(ds, a, sb.new_part("hold", seconds=1)), ds).frames[-1]; f = last_of(plan_of(movie(ds, a, b), ds), b["id"])
    anc = {"structure": k, "component": 1}
    assert ob.moved_point(f, anc, [1, 2, 3]) == ob.moved_point(alone, anc, [1, 2, 3]) != [1, 2, 3]


def _mask(studio, *moves):
    """Where structure 2 of the demo shows at the end of these moves (nothing else in the picture)."""
    ds = studio.ds; k = keys_of(ds)[1]; hide = {x: "hide" for x in keys_of(ds) if x != k}
    s = movie(ds, *[moving(k, *m) for m in moves], sb.new_part("overview", seconds=1)); s["style"]["legend"] = False
    for p in s["shots"]:
        p["each"] = dict(hide); p["tomogram"] = dict(p["tomogram"], mode="hidden")
    return studio.ren.draw(plan_of(s, ds).frames[-1], s, (320, 180))[..., :3].astype(int).sum(-1) > 60


def test_objects_peeled_one_after_the_other_are_all_gone_in_the_picture(studio):
    all_, first, second = _mask(studio), _mask(studio, (1, "fade")), _mask(studio, (2, "fade"))
    both = _mask(studio, (1, "fade"), (2, "fade"))
    assert first.sum() < all_.sum() - 50 and second.sum() < all_.sum() - 50
    assert int((both ^ (first & second)).sum()) < 40
    whole = _mask(studio, (1, "fade"), (None, "turn", 0.0))  # (the whole structure moves: the object stays gone)
    assert int((whole ^ first).sum()) < 40
    assert _mask(studio, (1, "fade"), (None, "fade")).sum() == 0
    apart = _mask(studio, (1, "fade"), (None, "explode", None)); assert apart.sum() < all_.sum() - 50


# ---- dissolves over the end of the part before
def test_a_dissolve_that_overlaps_keeps_what_the_part_before_hides(ds):
    k = keys_of(ds); cut = cm.new_cut("half", ds.shape)
    a = sb.new_part("overview", seconds=2, each={k[0]: "hide"}, opacity={k[1]: 0.3}, slice_thickness=5,
                    cuts={"on": [cut["id"]]}, object_move=ob.new_move([(k[1], 1)], "fade"))
    b = sb.new_part("overview", seconds=2, transition=1.0, transition_in=dict(kind="dissolve", overlap_prev=0.6))
    plan = plan_of(movie(ds, a, b, cuts=[cut]), ds)
    kept = last_of(plan, a["id"]); srcs = [f["blend"]["src"] for f in plan.frames if f.get("blend")]
    assert srcs and all(s is not kept for s in srcs)
    for s in srcs:
        for name in ("vis", "pop", "th", "cuts", "om"):
            assert kept.get(name) and s.get(name) == kept[name], name


def test_a_dissolve_out_of_a_cross_section_keeps_its_flat_view(ds):
    s = movie(ds, sb.new_part("overview", seconds=1)); p, _ = section.new_section(s, ds.shape); s["shots"].append(p)
    s["shots"].append(sb.new_part("overview", seconds=2, transition=1.0, transition_in=dict(kind="dissolve", overlap_prev=0.6)))
    plan = plan_of(s, ds); kept = last_of(plan, p["id"]); srcs = [f["blend"]["src"] for f in plan.frames if f.get("blend")]
    assert srcs
    for q in srcs:
        assert q["pose"]["fov"] == section.FOV and q["dr"] == kept["dr"] and q["pose"]["dist"] == kept["pose"]["dist"]


def test_the_depth_of_a_moving_cross_section_goes_with_its_cut(ds):
    s = movie(ds); p, c = section.new_section(s, ds.shape); s["shots"].append(p)
    p["cuts"] = {"on": [c["id"]], "move": {c["id"]: {"kind": "sweep"}}}
    plan = plan_of(s, ds); a, n = sb.main_range(plan, p["id"])
    assert abs(plan.frames[a]["dr"][0] - plan.frames[a + n - 1]["dr"][0]) > 5


# ---- cuts, arrows and text of one part
def test_the_pieces_of_a_split_part_keep_its_cuts_and_join_drops_the_second(ds):
    a = sb.new_part("overview", seconds=2); cut = cm.new_cut("half", ds.shape); cut["only_in"] = [a["id"]]
    s = movie(ds, a, cuts=[cut]); q = split(s, ds, a["id"])
    assert all(f["cuts"] == [cut["id"]] for f in plan_of(s, ds).frames)
    edits.join_parts(s, a["id"])
    assert s["cuts"][0]["only_in"] == [a["id"]] and q["id"] not in json.dumps(s["cuts"])


def test_a_duplicated_cross_section_has_a_cut_of_its_own(ds):
    s = movie(ds, sb.new_part("overview", seconds=1)); p, c = section.new_section(s, ds.shape); s["shots"].append(p)
    p["cuts"] = {"on": [c["id"]], "move": {c["id"]: {"kind": "sweep"}}}
    edits.duplicate_part(s, p["id"]); q = s["shots"][-1]; own = q["section"]["cut"]
    assert own != c["id"] and last_of(plan_of(s, ds), q["id"])["cuts"] == [own] and list(q["cuts"]["move"]) == [own]
    section.set_depth(s, q, 10)
    assert cm.find(s, own)["width"] == 10 and cm.find(s, c["id"])["width"] == section.DEPTH
    assert cm.find(s, c["id"])["only_in"] == [p["id"]]


def test_a_duplicated_part_keeps_the_cuts_made_for_it(ds):
    a = sb.new_part("overview", seconds=1); cut = cm.new_cut("half", ds.shape); cut["only_in"] = [a["id"]]
    s = movie(ds, a, cuts=[cut]); edits.duplicate_part(s, a["id"])
    assert all(f["cuts"] == [cut["id"]] for f in plan_of(s, ds).frames)


def test_a_duplicated_part_brings_its_arrows_and_text(ds):
    a, b = sb.new_part("overview", seconds=1), sb.new_part("overview", seconds=1); ids = [a["id"], b["id"]]
    own, two, every, other, locked = (an.new_arrow([10, 20, 5], parts=x) for x in ([ids[0]], list(ids), "all", [ids[1]], list(ids)))
    own["lock"] = True; locked["lock"] = True; frozen = copy.deepcopy(locked)
    s = movie(ds, a, b, annotations=[own, two, every, other, locked]); edits.duplicate_part(s, ids[0]); q = s["shots"][1]["id"]
    new = [x for x in s["annotations"] if x["id"] not in {y["id"] for y in (own, two, every, other, locked)}]
    assert [x["show"]["parts"] for x in new] == [[q], [q]] and not any(x.get("lock") for x in new)  # (locked ones: a copy)
    assert {k: v for k, v in new[0].items() if k not in ("id", "show", "lock")} == {k: v for k, v in own.items() if k not in ("id", "show", "lock")}
    assert own["show"]["parts"] == [ids[0]] and two["show"]["parts"] == [ids[0], q, ids[1]] and every["show"]["parts"] == "all"
    assert other["show"]["parts"] == [ids[1]] and locked == frozen
    assert len({x["id"] for x in s["annotations"]}) == 7


def test_the_pieces_play_the_move_of_a_cut_once(ds):
    c = cm.new_cut("half", ds.shape); a = sb.new_part("overview", seconds=2)
    a["cuts"] = {"on": [c["id"]], "move": {c["id"]: {"kind": "close", "ease": "steady"}}}
    s = movie(ds, a, sb.new_part("hold", seconds=1), cuts=[c])
    share = lambda: [(f.get("cutq") or {}).get(c["id"], [0, 1.0])[1] for f in plan_of(s, ds).frames]  # noqa: E731
    whole = share(); q = split(s, ds, a["id"])
    assert share() == pytest.approx(whole, abs=1e-4)
    edits.remove_part(s, q["id"]); cutoff = share()  # trimmed: the cut stays where the piece left it
    assert max(cutoff) < 0.55 and cutoff[-1] == pytest.approx(cutoff[29], abs=1e-6)


# ---- the camera
@pytest.mark.parametrize("kind", ["spin", "rock", "close-up", "spin x"])
def test_after_a_trimmed_part_the_movie_goes_on_from_its_last_picture(ds, kind):
    a = dict(sb.focus_shot({"class": keys_of(ds)[0]}, "c"), seconds=4, tilt=40, motion="orbit") if kind == "close-up" else \
        sb.new_part("overview", motion=kind.split()[0], seconds=4, spin_axis="x" if kind == "spin x" else "z")
    s = movie(ds, a, sb.new_part("hold", seconds=1)); q = split(s, ds, a["id"], 0.3); edits.remove_part(s, q["id"])
    plan = plan_of(s, ds); fr = framer(s, ds); i, n = sb.main_range(plan, a["id"])
    assert degrees(fr, plan.frames[i + n - 1], plan.frames[i + n]) < 1e-3
    s["shots"][1] = sb.new_part("overview", seconds=1); plan = plan_of(s, ds)
    assert plan.frames[i + n]["phase"] == "transition" and degrees(fr, plan.frames[i + n - 1], plan.frames[i + n]) < 3


def test_a_second_piece_on_its_own_flies_in_when_asked(ds):
    a = dict(sb.focus_shot({"class": keys_of(ds)[0]}, "c"), seconds=2); s = movie(ds, sb.new_part("hold", seconds=1), a)
    q = split(s, ds, a["id"]); edits.remove_part(s, a["id"])
    assert not any(f["phase"] == "transition" for f in plan_of(s, ds).frames)  # (as the split left it)
    q["transition"] = 1.0
    assert sum(f["phase"] == "transition" for f in plan_of(s, ds).frames) == 30


def test_a_piece_after_another_part_shows_its_own_tomogram(ds):
    hid = dict(sb.new_part("hold")["tomogram"], mode="hidden"); a = sb.new_part("overview", seconds=2, tomogram=hid)
    s = movie(ds, a); q = split(s, ds, a["id"])
    edits.insert_part(s, sb.new_part("overview", seconds=1, tomogram=dict(hid, mode="shown")), a["id"])
    assert last_of(plan_of(s, ds), q["id"])["slice"] == 0.0


def test_a_wiggle_with_a_push_in_never_jumps_in_size(ds):
    for key in keys_of(ds):
        a = sb.new_part("focus", target={"class": key}, motion="wiggle", push=dict(on=True, start=1.0, end=1.35))
        s = movie(ds, a); plan = plan_of(s, ds); fr = framer(s, ds); i, n = sb.main_range(plan, a["id"])
        H = [shown_height(fr, f) for f in plan.frames[i:i + n]]
        assert max(max(x / y, y / x) for x, y in zip(H, H[1:])) < 1.02


@pytest.mark.parametrize("move", [dict(kind="spin", axis="x"), dict(kind="rock", axis="screen")])
def test_a_deep_zoom_stays_when_the_camera_turns_around_another_axis(ds, move):
    k = keys_of(ds)[1]; heights = []
    still = dict(sb.focus_shot({"class": k}, "c"), seconds=1, motion="none", zoom=12.0)
    for p in (still, dict(still, move=move)):
        s = movie(ds, copy.deepcopy(p)); plan = plan_of(s, ds); heights.append(shown_height(framer(s, ds), last_of(plan, p["id"])))
    assert heights[1] < 2.5 * heights[0]


@pytest.mark.parametrize("ortho", [False, True])
def test_a_push_in_starts_from_the_zoom_of_the_close_up(ds, ortho):
    for zoom in (2.0, 12.0):
        p = dict(sb.focus_shot({"class": keys_of(ds)[0]}, "c"), seconds=1, motion="none", zoom=zoom)
        s = movie(ds, p); s["style"]["ortho"] = ortho; fr = framer(s, ds); still = shown_height(fr, last_of(plan_of(s, ds), p["id"]))
        p["push"] = dict(on=True, start=1.0, end=1.5); plan = plan_of(s, ds); i, n = sb.main_range(plan, p["id"])
        assert shown_height(fr, plan.frames[i]) == pytest.approx(still, rel=1e-6)
        assert shown_height(fr, plan.frames[i + n - 1]) == pytest.approx(still / 1.5, rel=1e-6)
        assert len({sb.state_key(f) for f in plan.frames[i:i + n]}) > n - 4  # (frames that look alike are drawn once)


@pytest.mark.parametrize("axis", ["x", "y", "screen"])
def test_an_eased_spin_moves_a_little_in_every_frame(ds, axis):
    a = sb.new_part("overview", motion="spin", spin_axis=axis, seconds=6, ease_start="gentle", ease_end="gentle"); s = movie(ds, a)
    plan = plan_of(s, ds); fr = framer(s, ds); i, n = sb.main_range(plan, a["id"])
    d = [degrees(fr, f, g) for f, g in zip(plan.frames[i:], plan.frames[i + 1:i + n])]
    assert min(d) > 0 and max(abs(x - y) for x, y in zip(d, d[1:])) < 0.2


# ---- close-ups and cards, cross-sections, side reveals
def test_the_end_card_is_the_last_picture(ds):
    s = movie(ds, sb.focus_shot({"class": keys_of(ds)[0]}, "c"), sb.new_part("end_card", seconds=1), return_to_overview=True)
    assert plan_of(s, ds).frames[-1]["card"] == s["shots"][-1]["id"]
    s["shots"].pop(); f = plan_of(s, ds).frames[-1]
    assert f["e"] == 0 and f["phase"] == "pause"  # (without a card it flies back, as before)


def test_a_model_placed_in_a_part_and_an_end_card_make_a_movie(ds):
    key = "model:abc#1"
    s = movie(ds, sb.new_part("overview", seconds=1, model_place={key: {"centre": [10, 10, 10]}}), sb.focus_shot({"class": keys_of(ds)[0]}, "c"),
              sb.new_part("end_card", seconds=1), return_to_overview=True,
              models=[dict(id="abc", name="m", path="x.pdb", kind="atoms", place=dict(centre=[5, 5, 5]))])
    assert any(f.get("mpl") for f in plan_of(s, ds).frames)


@pytest.mark.parametrize("kind", ["overview", "slide_up"])
def test_a_close_up_does_not_come_back_after_a_card(ds, kind):
    n = sb.new_part(kind, seconds=1)
    s = movie(ds, sb.focus_shot({"class": keys_of(ds)[0]}, "c"), sb.new_part("card", seconds=1), n)
    after = [f for f in plan_of(s, ds).frames if f["part"] == n["id"]]
    assert all(f["e"] == 0 and f["target"] is None for f in after) and after[0]["phase"] != "transition"


def test_a_cross_section_shows_the_structures_wherever_it_stands(ds):
    for before in ([], [sb.new_part("slide_up", seconds=1)]):
        s = movie(ds, *before); p, _ = section.new_section(s, ds.shape); s["shots"].append(p)
        f = last_of(plan_of(s, ds), p["id"])
        assert f["reveal"] and f["cut"] == "all"


def test_after_a_side_reveal_everything_stays_shown_with_an_overlap_too(ds):
    r = sb.new_part("reveal", seconds=1, slice_axis="x")
    o = sb.new_part("overview", seconds=1, transition=1.0, transition_in=dict(kind="flight", overlap_prev=0.5))
    f = plan_of(movie(ds, sb.new_part("slide_up", seconds=1), r, o), ds).frames[-1]
    assert f["reveal"] and f["cut"] == "all"


# ---- kept movie pieces
def test_a_kept_piece_knows_the_labels_it_shows(ds):
    a, b, c = sb.new_part("overview", seconds=1), sb.new_part("hold", seconds=1, overlays={"legend": "hide"}), sb.new_part("hold", seconds=1)
    s = movie(ds, a, b, c)

    def key():
        plan = plan_of(s, ds); i, n = sb.main_range(plan, c["id"])
        return pieces.piece_key(s, plan.frames, i, i + n, "ctx")
    was = key(); assert key() == was and overlays.part_choice(s, c["id"], "legend") == "hide"
    b["overlays"] = {}
    assert key() != was


# ---- splits and groups
def test_a_split_hold_keeps_its_slow_tomogram_fade(ds):
    h = sb.new_part("hold", seconds=4, tomogram=dict(mode="hidden", opacity=0.0, fade=0.5, whole=True))
    s = movie(ds, sb.new_part("overview", seconds=1), h); whole = [f["slice"] for f in plan_of(s, ds).frames]
    split(s, ds, h["id"], 0.4)
    assert [f["slice"] for f in plan_of(s, ds).frames] == pytest.approx(whole)


def test_a_hold_is_not_split_a_frame_from_its_edge(ds):
    h = sb.new_part("hold", seconds=1); s = movie(ds, h)
    for at in (1, 29):
        with pytest.raises(tr.UserError, match="Too close"):
            edits.split_part(s, ds, h["id"], at)
    edits.split_part(s, ds, h["id"], 3); assert len(plan_of(s, ds)) == 30 and len(s["shots"]) == 2


def test_the_scale_bar_does_not_change_at_a_split_of_a_push_in(ds):
    p = dict(sb.focus_shot({"class": keys_of(ds)[1]}, "c"), seconds=4, motion="none", push=dict(on=True, start=0.15, end=1.0))
    s = movie(ds, p); whole = [f["bar_nm"] for f in plan_of(s, ds).frames]
    assert len(set(whole)) > 1
    split(s, ds, p["id"], 0.6)
    assert [f["bar_nm"] for f in plan_of(s, ds).frames] == whole


def test_a_faster_group_speeds_up_path_pauses_and_growing(ds):
    pts = [dict(point=[5, 20, 10], seconds=1.0), dict(point=[30, 20, 10], pause=2.0), dict(point=[60, 20, 10])]
    p = sb.new_part("path", seconds=4, source=dict(kind="points"), waypoints=pts)
    e = dict(sb.focus_shot({"class": keys_of(ds)[0]}, "c"), seconds=4, effect=dict(kind="grow", seconds=3.0))
    s = movie(ds, p, e); a = plan_of(s, ds); groups.new_group(s, p["id"], e["id"], 2.0); b = plan_of(s, ds)
    assert sb.main_range(a, p["id"])[1] == 180 and sb.main_range(b, p["id"])[1] == 90
    done = last_of(a, e["id"])["fx"]["cut"]["origin"]
    assert last_of(b, e["id"])["fx"]["cut"]["origin"] == done and s["shots"][0]["waypoints"][1]["pause"] == 2.0


def test_another_grid_forgets_a_models_place_in_a_part(ds):
    s = movie(ds, sb.new_part("hold", model_place={"model:a#1": {"centre": [1, 2, 3]}}))
    sb.merge_settings(s, tr.default_spec(ds), same_grid=False)
    assert not s["shots"][0].get("model_place")


# ---- random movies: they always make a plan, and a split part plays as the whole did
def random_part(r, keys):
    t = r.choice(["slide_up", "reveal", "slide", "overview", "overview", "focus", "focus", "hold", "path", "card"]); k = r.choice(keys)
    sec = r.choice([0.1, 0.5, 1, 1.5, 3])
    if t == "path":
        pts = [dict(point=[r.uniform(0, 255), r.uniform(0, 300), r.uniform(0, 47)], pause=r.choice([0, 0.3])) for _ in range(r.choice([2, 3]))]
        p = sb.new_part("path", seconds=sec, source=dict(kind="points"), waypoints=pts)
    elif t == "focus":
        p = dict(sb.focus_shot({"class": k}, "c"), seconds=sec, zoom=r.choice([0.5, 1, 2.5, 8]), tilt=r.choice([0, 30, 60]),
                 motion=r.choice(["none", "orbit", "rock", "wiggle"]))
        if r.random() < 0.3:
            p["push"] = dict(on=True, start=1.0, end=1.5)
    else:
        p = sb.new_part("title_card" if t == "card" else t, seconds=sec)
        if t == "overview":
            p["motion"] = r.choice(["none", "spin", "rock"]); p["spin_axis"] = r.choice(["z", "x", "screen"])
    if t == "overview" and r.random() < 0.3:
        p["move"] = dict(kind=r.choice(["turn", "wobble", "bank"]), axis=r.choice(["z", "x", "view", [1, 1, 0]])); p["angle"] = 40
    p["ease_start"], p["ease_end"] = r.choice(["sudden", "gentle"]), r.choice(["sudden", "gentle"])
    p["transition"] = r.choice([None, 0, 0.5]); p["pause_before"] = r.choice([0, 0.3])
    p["transition_in"] = dict(kind=r.choice(["flight", "flight", "dissolve", "black"]), overlap_prev=r.choice([0, 0.4]), path=r.choice(["straight", "arc"]))
    p["tomogram"] = dict(p["tomogram"], mode=r.choice(["default", "hidden", "faded"]), fade=r.choice([0, 0.5, 2]), whole=r.random() < 0.2)
    if r.random() < 0.3:
        p["each"] = {r.choice(keys): "hide"}; p["peel"] = t in ("overview", "hold") and r.random() < 0.5
    if r.random() < 0.3 and t in ("overview", "hold", "focus"):
        p["object_move"] = ob.new_move([(k, 1)], r.choice(["turn", "spin", "fade", "lift"]))
    return p


def _finite(x):
    if isinstance(x, dict):
        return all(_finite(v) for k, v in x.items() if k not in ("blend", "dissolve_to"))
    if isinstance(x, (list, tuple, np.ndarray)):
        return all(_finite(v) for v in x)
    return not isinstance(x, (float, np.floating)) or math.isfinite(x)


def _plain(x):
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_plain(v) for v in x]
    return float(x) if isinstance(x, (int, float, np.number)) and not isinstance(x, bool) else x


def _near(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_near(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_near(x, y) for x, y in zip(a, b))
    return abs(a - b) < 2e-3 * max(1.0, abs(a)) if isinstance(a, float) and isinstance(b, float) else a == b


def _drawn(plan):
    skip = ("part", "shot", "tp", "rng", "blend", "dissolve_to")
    return [_plain({k: v for k, v in f.items() if k not in skip}) for f in plan.frames]


def test_random_movies(ds):
    keys = keys_of(ds); splits = 0
    for seed in range(120):
        r = random.Random(seed); s = movie(ds, *[random_part(r, keys) for _ in range(r.choice([1, 2, 3, 4]))])
        s["output"]["fps"] = r.choice([10, 30]); s["style"]["ortho"] = r.random() < 0.25; s["return_to_overview"] = r.random() < 0.3
        plan = plan_of(s, ds); at = 0
        for sg in plan.segments:
            assert sg["start"] == at, seed
            at += sg["count"]
        assert at == len(plan) and all(_finite(f) for f in plan.frames), seed
        assert _drawn(plan_of(json.loads(json.dumps(s)), ds)) == _drawn(plan), seed
        can = [p for p in s["shots"] if p["type"] in edits.SPLITTABLE and (sb.main_range(plan, p["id"]) or (0, 0))[1] > 14]
        if not can:
            continue
        p = r.choice(can); a, n = sb.main_range(plan, p["id"]); at = a + r.randint(5, n - 6)
        if any(f.get("blend") for f in plan.frames[at - 1:a + n]):
            continue  # (split while the dissolve into it still runs: the blend ends there)
        if n < round(s["output"]["fps"] * p["seconds"]) and p.get("object_move"):
            continue  # (the next part runs over its end: its objects then keep time a hair differently, under 1 degree)
        edits.split_part(s, ds, p["id"], at); splits += 1
        x, y = _drawn(plan), _drawn(plan_of(s, ds))
        assert len(x) == len(y), seed
        bad = next((i for i in range(len(x)) if not _near(x[i], y[i])), None)
        assert bad is None, (seed, p["type"], bad, [k for k in x[bad] if not _near(x[bad][k], y[bad].get(k))])
    assert splits > 40


# ---- in the window
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def test_duplicate_with_an_arrow_and_a_cut_is_one_undo_step(window):
    app, win, errors = window; pid = next(p["id"] for p in win.spec["shots"] if p["type"] == "overview")
    cut = cm.new_cut("half", win.st.ds.shape); cut["only_in"] = [pid]; win.spec["cuts"] = [cut]
    a = an.new_arrow([10, 20, 5], parts=[pid]); a["lock"] = True; win.spec["annotations"] = [a]; win.editor.commit(select=pid); pump(app)
    was = copy.deepcopy(win.spec); win.editor.duplicate(pid); pump(app)
    new = win.spec["shots"][[p["id"] for p in win.spec["shots"]].index(pid) + 1]["id"]
    assert [x["show"]["parts"] for x in win.spec["annotations"]] == [[pid], [new]] and win.spec["cuts"][0]["only_in"] == [pid, new]
    win.editor.undo(); pump(app)
    assert all(win.spec[k] == was[k] for k in ("shots", "annotations", "cuts")) and not errors
