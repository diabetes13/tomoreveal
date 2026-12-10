"""Smaller fixes from the review of 3.9.0 - 3.14.0 (REVIEW-free-rotation.md, section C)."""
import copy
import json

from tomoreveal import fonts
from tomoreveal import parts


def test_a_new_grid_forgets_the_turning_centre_and_pan():
    spec = {"classes": {}, "shots": [{"type": "overview", "id": "a1b2c3d4", "view": {"pivot": [1, 2, 3], "pan": [4, 5]}}],
            "view": {"pivot": [9, 9, 9], "pan": [1, 1], "rot": [1, 0, 0, 0]}}
    parts.merge_settings(spec, {"classes": {}}, same_grid=False)
    assert "pivot" not in spec["view"] and "pan" not in spec["view"] and spec["view"]["rot"] == [1, 0, 0, 0]
    assert "pivot" not in spec["shots"][0]["view"]
    kept = {"classes": {}, "shots": [], "view": {"pivot": [9, 9, 9]}}
    parts.merge_settings(kept, {"classes": {}}, same_grid=True)
    assert kept["view"]["pivot"] == [9, 9, 9]


def test_a_damaged_font_cache_is_scanned_again(tmp_path, monkeypatch):
    monkeypatch.setattr(fonts, "_cache_path", lambda: str(tmp_path / "fonts.json"))
    monkeypatch.setattr(fonts, "_TABLE", None)
    monkeypatch.setattr(fonts, "scan", lambda dirs: {"Some Font": {"regular": ["/nowhere.ttf", 0]}})
    (tmp_path / "fonts.json").write_text(json.dumps([]))
    assert fonts.table() == {"Some Font": {"regular": ["/nowhere.ttf", 0]}}
    monkeypatch.setattr(fonts, "_TABLE", {"Odd": {}})  # a family with no faces: the usual font, no crash
    fonts._CACHE.clear()
    assert fonts.face("Odd", 12.5)[0] is not None


def test_a_font_asked_for_while_the_scan_runs_does_not_wait(monkeypatch):
    monkeypatch.setattr(fonts, "_TABLE", None); fonts._CACHE.clear()
    import threading
    held, go = threading.Event(), threading.Event()

    def scan():  # another thread holds the lock, as the background scan does
        with fonts._LOCK:
            held.set(); go.wait(10)
    t = threading.Thread(target=scan); t.start(); held.wait(10)
    try:
        f, _ = fonts.face("Some Font", 14)
        assert f is not None and ("Some Font", 14, False, False) not in fonts._CACHE  # not remembered
    finally:
        go.set(); t.join()


def test_roll_alone_is_a_different_pose():
    import numpy as np
    from tomoreveal import storyboard as sb
    from tomoreveal.demo import make_demo  # noqa: F401 (the plan below needs no data)
    a = {"c": np.zeros(3), "tilt": 30.0, "az": 10.0, "dist": 100.0, "up": [0, 0, 1], "pos": [0, 0, 100]}
    b = copy.deepcopy(a); b["up"] = [0, 1, 0]
    from tomoreveal.transitions import same_camera_pose as same
    assert same(a, a) and not same(a, b)
    old = {k: v for k, v in a.items() if k not in ("up", "pos")}
    assert same(old, copy.deepcopy(old))


def test_spins_and_rocks_keep_one_speed():
    from tomoreveal.storyboard import new_part
    assert new_part("overview", motion="spin")["ease_end"] == "sudden"
    assert new_part("overview", motion="rock")["ease_start"] == "sudden"
    assert new_part("overview", motion="none")["ease_end"] == "gentle"
    assert new_part("overview", motion="spin", ease_end="gentle")["ease_end"] == "gentle"  # asked for: kept
