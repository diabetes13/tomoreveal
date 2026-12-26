"""Fix set 5, batch 4 (E-04, E-05, E-28): a kept piece of a movie is used again only when it is still right, and an
unchanged movie always finds its pieces."""
import copy
import os

import pytest

import tomoreveal as tr
from tomoreveal import encode, pieces as P, storyboard as sb
from test_movie_pieces import keys, small, studio  # noqa: F401 (fixture)


def changed(spec, other, ds):
    """The numbers (from 0) of the parts whose pieces have other keys."""
    a, b = keys(spec, ds), keys(other, ds); ids = [p["id"] for p in spec["shots"]]
    return [i for i, pid in enumerate(ids) if any(a[k] != b[k] for k in a if k.startswith(pid + "@"))]


CAM = dict(c=[30, 30, 10], pos=[30, -200, 100], up=[0, 0, 1], scale=60.0)


def still():
    return sb.new_part("overview", motion="none", seconds=0.5)


def hold(step=False):
    p = sb.new_part("hold", seconds=0.5)
    return dict(p, step={"change": 0.2}, step_camera=copy.deepcopy(CAM)) if step else p


def halves(ds):
    from tomoreveal import edits
    spec = tr.default_spec(ds); p = still(); spec["shots"] = [p]; a, n = sb.main_range(sb.build_plan(copy.deepcopy(spec), ds), p["id"])
    edits.split_part(spec, ds, p["id"], a + n // 2)
    return spec["shots"]


ROWS = {"hold after a hold": lambda ds: [still(), hold(), hold()], "step after a step": lambda ds: [still(), hold(True), hold(True)],
        "two steps later": lambda ds: [still(), hold(True), hold(True), hold(True)], "hold after a step": lambda ds: [still(), hold(True), hold()],
        "hold after a second half": lambda ds: halves(ds) + [hold()]}


@pytest.mark.parametrize("name", ["legend", "scale_bar", "slice_label", "title"])
@pytest.mark.parametrize("row", list(ROWS))
def test_a_part_that_follows_the_labels_before_it_is_made_again(studio, row, name):
    ds = studio.ds; spec = small(ds); spec["shots"] = ROWS[row](ds); other = copy.deepcopy(spec); other["shots"][1]["overlays"] = {name: "hide"}
    assert changed(spec, other, ds) == list(range(1, len(spec["shots"])))  # (all after it go on with its choice)
    own = copy.deepcopy(spec); own["shots"][2]["overlays"] = {name: "show"}; both = copy.deepcopy(own)
    both["shots"][1]["overlays"] = {name: "hide"}
    assert 2 not in changed(own, both, ds) or row == "hold after a step"  # (a choice of its own; a hold glides over a step)


def test_a_dissolve_counts_what_the_part_before_it_shows(studio):
    """The last part dissolves from a Hold, which shows the labels of the Hold before it."""
    ds = studio.ds; spec = small(ds); last = dict(still(), transition=0.5, transition_in={"kind": "dissolve"}); spec["shots"] = [still(), hold(), hold(), last]
    other = copy.deepcopy(spec); other["shots"][1]["overlays"] = {"legend": "hide"}
    fr = sb.build_plan(copy.deepcopy(spec), ds).frames; assert any(f.get("blend") for f in fr if f["part"] == last["id"])
    assert changed(spec, other, ds) == [1, 2, 3]


def picture(path, colour, size=(40, 20)):
    from PIL import Image
    Image.new("RGB", size, colour).save(path)


@pytest.mark.parametrize("where", ["block", "background"])
def test_a_card_picture_replaced_under_the_same_name(studio, tmp_path, where):
    ds = studio.ds; logo = str(tmp_path / "logo.bmp"); picture(logo, "red"); spec = small(ds)
    card = sb.new_part("card", seconds=0.5)
    if where == "block":
        card["blocks"] = [dict(kind="image", path=logo, height=0.3)]
    else:
        card["background"] = dict(kind="image", image=logo)
    plain = copy.deepcopy(spec); k0, h0 = keys(plain, ds), encode.settings_hash(plain, ds)
    spec["shots"].append(card); k1, h1 = keys(spec, ds), encode.settings_hash(spec, ds)
    assert keys(spec, ds) == k1 and encode.settings_hash(spec, ds) == h1
    st = os.stat(logo); picture(logo, "blue"); os.utime(logo, (st.st_atime + 5, st.st_mtime + 5))  # (the same size: a later time)
    k2 = keys(spec, ds)
    assert [k for k in k1 if k1[k] != k2[k]] == [f"{card['id']}@0"]
    assert encode.settings_hash(spec, ds) != h1
    os.remove(logo); assert encode.settings_hash(spec, ds) != h1
    assert keys(plain, ds) == k0 and encode.settings_hash(plain, ds) == h0


def test_a_picture_that_the_card_does_not_use_counts_for_nothing(studio, tmp_path):
    ds = studio.ds; logo = str(tmp_path / "logo.bmp"); picture(logo, "red"); spec = small(ds); card = sb.new_part("card", seconds=0.5)
    card["background"] = dict(kind="color", color="#000000", image=logo); spec["shots"].append(card)
    k, h = keys(spec, ds), encode.settings_hash(spec, ds); picture(logo, "red", (90, 90))
    assert keys(spec, ds) == k and encode.settings_hash(spec, ds) == h


def test_continue_sees_another_clip_and_another_model(studio, tmp_path):
    ds = studio.ds; spec = small(ds); clip, model = str(tmp_path / "a.mp4"), str(tmp_path / "m.stl")
    for f in (clip, model):
        open(f, "wb").write(b"one")
    spec["shots"].append(dict(id="c1", type="clip", path=clip, seconds=1.0)); h = encode.settings_hash(spec, ds)
    open(clip, "wb").write(b"another"); h2 = encode.settings_hash(spec, ds); assert h2 != h
    spec["models"] = [dict(id="m1", path=model, kind="mesh")]; h3 = encode.settings_hash(spec, ds)
    open(model, "wb").write(b"another"); assert encode.settings_hash(spec, ds) != h3


# ---- E-28: FFmpeg's version

@pytest.fixture
def ffmpeg(monkeypatch, tmp_path):
    """A stand-in for FFmpeg's program file and its answers; calls: how often it was asked."""
    import imageio_ffmpeg
    exe = tmp_path / "ffmpeg.exe"; exe.write_bytes(b"one"); state = dict(answers=[], calls=0, exe=str(exe))

    def ask():
        state["calls"] += 1; a = state["answers"].pop(0) if state["answers"] else "8.1.2"
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", lambda: state["exe"]); monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_version", ask)
    getattr(encode, "_FFMPEG_VERSIONS", {}).clear()
    yield state
    getattr(encode, "_FFMPEG_VERSIONS", {}).clear()


@pytest.mark.parametrize("answers", [[""], ["", ""], [OSError("busy")]])
def test_an_empty_answer_is_asked_again(ffmpeg, answers):
    want = P.versions()["ffmpeg"]; assert want == "8.1.2"
    getattr(encode, "_FFMPEG_VERSIONS", {}).clear(); ffmpeg["answers"] = list(answers)
    assert P.versions()["ffmpeg"] == want


def test_asked_once_per_program_file(ffmpeg):
    assert [P.versions()["ffmpeg"] for _ in range(4)] == ["8.1.2"] * 4 and ffmpeg["calls"] == 1
    open(ffmpeg["exe"], "wb").write(b"another file"); ffmpeg["answers"] = ["9.0"]
    assert P.versions()["ffmpeg"] == "9.0" and ffmpeg["calls"] == 2


def test_no_answer_at_all_gives_the_file_and_the_same_every_time(ffmpeg):
    ffmpeg["answers"] = [""] * 6; a, b = P.versions()["ffmpeg"], P.versions()["ffmpeg"]
    assert a == b and a and "ffmpeg.exe" in str(a) and ffmpeg["calls"] == 6
    assert P.versions()["ffmpeg"] == "8.1.2"  # (it answers now: kept from here on)


def test_no_ffmpeg_is_as_before(monkeypatch):
    import imageio_ffmpeg

    def none():
        raise RuntimeError("No ffmpeg exe could be found.")
    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", none); monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_version", none)
    assert P.versions()["ffmpeg"] is None
