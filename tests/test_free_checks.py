"""PLAN-free-rotation Phase 6: checks by numbers on a movie seen from below and rolled (an overview, a close-up and
a spin): flights turn smoothly, arrows stay pinned, the scale bar keeps its length, and the movie's frames are the
preview's pictures."""
import copy
import os

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import annotations as an, orient, overlays as ov
from tomoreveal import storyboard as sb
from tomoreveal.camera import frame_axes

SIZE = (320, 180)


def framer(ds):
    return sb.Framer(ds.shape, 16 / 9)


def from_below_rolled(fr):
    q = orient.turn(orient.from_tilt_az(fr, 0, 0), "x", 140)
    return orient.turn(q, orient.screen_axis(q, "back"), 25)


def free_view(fr, q, **kw):
    t, a = orient.to_tilt_az(fr, q)
    return dict(tilt=t, az=a, zoom=1.0, rot=orient.stored(q), **kw)


def rot_of_pose(fr, pose):
    _, d, up, _ = frame_axes(fr, pose)
    return orient.from_axes(-np.asarray(d), np.asarray(up))


def step_angles(fr, frames):
    qs = [rot_of_pose(fr, f["pose"]) for f in frames]
    return np.array([orient.angle_between(a, b) for a, b in zip(qs, qs[1:])])


def test_a_flight_between_opposite_free_views_turns_smoothly(demo):
    """180 degrees in a 1 s flight at 30 fps averages 6 degrees a frame; the turn eases in and out (smooth01, peak 1.5
    times the average) along the shortest way, with no jump or flip."""
    st = tr.Studio(headless=True); st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    spec = tr.default_spec(st.ds); fr = framer(st.ds); q = from_below_rolled(fr)
    q2 = orient.turn(q, orient.screen_axis(q, "up"), 180)
    a = sb.new_part("overview", seconds=1.0, auto_flight=False); a["view"] = free_view(fr, q)
    b = sb.new_part("overview", seconds=1.0, auto_flight=False, transition=1.0); b["view"] = free_view(fr, q2)
    spec["shots"] = [a, b]; plan = sb.build_plan(spec, st.ds)
    seg = next(g for g in plan.segments if g.get("transition") == f"{b['id']}:in")
    assert 28 <= seg["count"] <= 32
    lo = seg["start"] - 1; hi = seg["start"] + seg["count"]
    steps = step_angles(fr, plan.frames[lo:hi + 1])
    assert sum(steps) == pytest.approx(180, abs=0.5)  # the shortest way, no detour
    moving = int((steps > 1e-6).sum())
    assert max(steps) <= 1.5 * 180 / moving + 0.3  # no jump: never faster than the eased middle (smooth01)
    assert all(abs(x - y) <= 6 * 180 / moving ** 2 + 0.1 for x, y in zip(steps, steps[1:]))  # gently: as smooth01 (6 / n² at most)
    for f in (plan.frames[lo], plan.frames[hi]):
        assert orient.angle_between(rot_of_pose(fr, f["pose"]), q if f is plan.frames[lo] else q2) < 1e-3


@pytest.fixture
def free_movie(studio):
    """An overview from below and rolled (still), a close-up of a structure, an overview spinning; an arrow pinned on
    the structure and a scale bar."""
    ds = studio.ds; fr = framer(ds); q = from_below_rolled(fr)
    spec = tr.default_spec(ds); spec["view"] = free_view(fr, q)
    spec["style"].update(legend=False, slice_label=False, bg="#000000")
    key = ds.key_of(next(iter(ds.meshes)))
    m = ds.meshes[next(iter(ds.meshes))]; P = np.asarray(m.points[len(m.points) // 2], float)
    still = sb.new_part("overview", seconds=1.0)
    close = sb.new_part("focus", seconds=1.5, target={"class": key})
    spin = sb.new_part("overview", seconds=1.5, motion="spin")
    spec["shots"] = [still, close, spin]
    spec["annotations"] = [an.new_arrow(P, structure=key)]
    ov.set_show(spec, "scale_bar", True); ov.set_item(spec, "scale_bar", length_nm=50, label=False)
    spec["output"].update(size=list(SIZE), aa=False, fps=30)
    return spec, P


def test_arrows_stay_pinned_and_the_scale_bar_keeps_its_length(studio, free_movie):
    spec, P = free_movie; ren = studio.ren; ds = studio.ds; fr = framer(ds)
    plan = sb.build_plan(copy.deepcopy(spec), ds)
    assert not plan.problems, plan.problems
    aid = spec["annotations"][0]["id"]; checked = 0; bars = 0
    for f in plan.frames[::7]:
        img = ren.draw(f, spec, SIZE)
        (fx, fy), front = ren.project(P)
        mine = an.project(fr, f["pose"], P, SIZE[0] / SIZE[1])
        assert np.allclose([fx, fy], mine[:2], atol=2e-3)  # VTK's camera is the plan's free pose
        r = ren.last_rects.get(f"anntip:{aid}")
        if r and r.get("shown") and front:
            x0, y0, x1, y1 = r["box"]
            assert abs((x0 + x1) / 2 - fx * SIZE[0]) <= 1.5 and abs((y0 + y1) / 2 - fy * SIZE[1]) <= 1.5
            checked += 1
        sbr = ren.last_rects.get("scale_bar")
        if sbr and sbr.get("shown"):
            _, foc, right, _, _ = ren.camera_frame()
            (ax, _), _ = ren.project(foc); (bx, _), _ = ren.project(foc + right * 50 * 10 / ds.vox)
            expect = abs(bx - ax) * SIZE[0]
            x0, y0, x1, y1 = sbr["box"]
            row = img[int(y1) - 1, int(x0):int(x1) + 1].astype(int).sum(1) > 600  # the bar is white
            assert abs(row.sum() - expect) <= 0.03 * expect + 1.5, (row.sum(), expect)
            bars += 1
    assert checked >= 5 and bars >= 5


def test_the_movie_frames_are_the_preview_pictures(studio, free_movie, tmp_path):
    spec, _ = free_movie; ren = studio.ren
    out = str(tmp_path / "free.mp4"); frames_dir = str(tmp_path / "frames")
    tr.render_movie(ren, copy.deepcopy(spec), out, frames_dir=frames_dir, poster=False)
    assert os.path.getsize(out) > 0
    from PIL import Image
    plan = sb.build_plan(copy.deepcopy(spec), studio.ds)
    for i in range(0, len(plan.frames), 11):
        movie = np.asarray(Image.open(os.path.join(frames_dir, f"frame_{i:05d}.png")).convert("RGB"), int)
        ren.reset_frame_state()
        prev = ren.draw(plan.frames[i], spec, SIZE, preview=True)[..., :3].astype(int)
        assert np.abs(movie - prev).mean() < 1.0, i
