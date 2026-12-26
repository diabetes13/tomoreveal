"""Plan fix3, E-24: a new threshold gives the objects of a score file other numbers; the settings follow in the same undo step,
so every close-up, path, move, arrow and fill goes on naming its own object."""
import copy

import numpy as np
import pytest

from tomoreveal import annotations as an, fills as F, objects as ob, project as pj, storyboard as sb

QtCore = pytest.importorskip("PySide6.QtCore")
from test_background import loaded, until  # noqa: E402
from test_lost_work import gate, quiet  # noqa: E402,F401 (fixture)
from test_navigate import pump, show_main, window  # noqa: E402,F401 (fixture)

SHAPE = (40, 120, 200)
AT = {"faint": (10, 20, 20), "big": (20, 60, 50), "small": (20, 60, 76), "weak": (20, 60, 150)}  # z, y, x


def scores(shift=0):
    """A faint ball that comes first (there below 0.45 only), a big and a small one that grow together below 0.4, and one of 0.7."""
    z, y, x = np.indices(SHAPE); s = np.zeros(SHAPE, np.float32)
    for (cz, cy, cx), r, v in ((AT["faint"], 5, .45), (AT["big"], 9, .95), (AT["small"], 6, .9), (AT["weak"], 7, .7)):
        d = np.sqrt((z - cz) ** 2 + (y - cy - shift) ** 2 + (x - cx) ** 2)
        s = np.maximum(s, np.where(d < r, v, 0) + np.where((d >= r) & (d < r + 9), v * .55 * (1 - (d - r) / 14), 0))
    return s.astype(np.float32)


@pytest.fixture
def own(window, tmp_path):
    from tomoreveal.volumes import write_mrc
    app, win, errors = window; paths = [str(tmp_path / f"{n}_scores.mrc") for n in ("cell", "other")]
    for p, shift in zip(paths, (0, 30)):
        write_mrc(p, scores(shift), 10.0)
    win.start_over(); loaded(app, win); win.load(paths=paths, features=paths); loaded(app, win); show_main(app, win)
    a, b = (next(c["key"] for c in win.st.ds.classes.values() if name in c["key"]) for name in ("cell_scores", "other_scores"))
    return app, win, errors, a, b


def slide(app, win, key, v):
    """The slider is moved and comes to rest."""
    if hasattr(win, "threshold"):
        win.threshold.moved(key, v); win.threshold.settle()
    else:  # (the code before E-24, on which these tests must fail)
        win._thr_changed(key, v); win.thr_timer.stop(); win._thr_settled(); win.editor.record_pending()
    pump(app)


def number(win, key, name):
    z, y, x = AT[name]; return win.st.ds.pick_component(win.st.ds.id_of(key), (x, y, z))


def object_at(win, key, n):
    """The name of object n, by where it is; None: not there, or not one object."""
    ds = win.st.ds
    try:
        sl = ds._comp_slices(ds.id_of(key), int(n))
    except (KeyError, TypeError):
        return None
    return "+".join(name for name, p in AT.items() if all(s.start <= q < s.stop for s, q in zip(sl, p)))


def closeups(win, key, names):
    ids = []
    for name in names:
        p = sb.new_part("focus", seconds=1); p["target"] = {"class": key, "component": number(win, key, name)}
        win.spec["shots"].append(p); ids.append(p["id"])
    win.editor.commit(); return ids


def shown(win, key, ids):
    return [object_at(win, key, next(p for p in win.spec["shots"] if p["id"] == i)["target"].get("component")) for i in ids]


def everything(win, key):
    """Six kinds of settings that name an object; the names of the objects they show."""
    p, q, m = (win.spec["shots"][i] for i in (-3, -2, -1)); s, t = (f["source"] for f in win.spec["fills"])
    return [object_at(win, key, n) for n in (p["target"].get("component"), q["source"]["items"][0]["component"],
            m["object_move"]["items"][0]["component"], win.spec["annotations"][0]["anchor"]["component"], s["a"][1], s["b"][1],
            *(t["objects"] if t["objects"] != "all" else [None]))]


def test_six_kinds_of_settings_keep_their_object(own):
    app, win, errors, key, _ = own
    slide(app, win, key, 0.4); n = {name: number(win, key, name) for name in ("big", "small", "weak")}
    a = sb.new_part("focus", seconds=1); a["target"] = {"class": key, "component": n["big"]}
    b = sb.new_part("path", source=dict(kind="follow", items=[{"structure": key, "component": n["big"]}]))
    c = sb.new_part("overview", seconds=1); c["object_move"] = ob.new_move([(key, n["small"])], kind="spin")
    win.spec["shots"] += [a, b, c]; win.spec["annotations"] = [an.new_arrow([1.0, 1, 1], structure=key, component=n["big"], label="x")]
    win.spec["fills"] = [F.new_fill({"kind": "between", "a": [key, n["big"]], "b": [key, n["small"]]}),
                         F.new_fill({"kind": "inside", "structures": [key], "objects": [n["small"], n["big"]]})]
    win.editor.commit(); quiet(app, win); want = everything(win, key); assert want == ["big", "big", "small", "big", "big", "small", "small", "big"]
    before = copy.deepcopy(win.spec); slide(app, win, key, 0.65); quiet(app, win)
    assert everything(win, key) == want and win.spec["shots"][-3]["target"]["component"] != n["big"]  # (the numbers did change)
    after = copy.deepcopy(win.spec); win.editor.undo(); assert win.spec == before and everything(win, key) == want
    win.editor.redo(); assert win.spec == after and everything(win, key) == want and not errors


def test_trying_values_and_going_back_gives_the_old_objects(own):
    """Below 0.4 two objects are one; the way back separates them, also when something else was done in between."""
    app, win, errors, key, other = own
    slide(app, win, key, 0.6); ids = closeups(win, key, ("big", "small")); assert shown(win, key, ids) == ["big", "small"]

    def caption():
        win.spec["shots"][0]["caption"] = "typed"; win.editor.commit()
    for between in (lambda: None, caption, lambda: win.nav.apply(dict(win.nav.view(), azimuth=33.0)), lambda: slide(app, win, other, 0.55)):
        slide(app, win, key, 0.3); assert shown(win, key, ids) == ["big+small"] * 2
        text = win.msg_lbl.text(); assert "have become one object" in text and "Part" in text, text
        between(); pump(app); slide(app, win, key, 0.6)
        assert shown(win, key, ids) == ["big", "small"]
    assert win.spec["shots"][0]["caption"] == "typed" and not errors


def test_an_object_that_is_gone_is_named_and_comes_back(own):
    app, win, errors, key, _ = own
    slide(app, win, key, 0.6); ids = closeups(win, key, ("weak", "big"))
    slide(app, win, key, 0.8); assert shown(win, key, ids) == [None, "big"]
    text = win.msg_lbl.text(); assert "Part" in text and "is not there at this threshold" in text and "Undo" in text, text
    slide(app, win, key, 0.6); assert shown(win, key, ids) == ["weak", "big"]
    slide(app, win, key, 0.8); win.editor.undo(); assert shown(win, key, ids) == ["weak", "big"] and not errors


def test_a_deleted_closeup_comes_back_with_its_own_object(own):
    app, win, errors, key, _ = own
    slide(app, win, key, 0.6); ids = closeups(win, key, ("big", "small"))
    win.editor.delete(ids[1]); pump(app); slide(app, win, key, 0.4); win.editor.undo(); win.editor.undo(); pump(app)
    assert win.spec["classes"][key]["threshold"] == 0.6 and shown(win, key, ids) == ["big", "small"] and not errors


def test_a_locked_object_keeps_the_threshold(own):
    """D17: refused, and the locked thing is named; a locked part that shows a whole structure does not count."""
    app, win, errors, key, _ = own
    slide(app, win, key, 0.6); ids = closeups(win, key, ("big",)); win.editor.set_lock(ids[0]); pump(app)
    win.threshold.moved(key, 0.3); pump(app); win.threshold.settle()
    assert win.spec["classes"][key]["threshold"] == 0.6 and "is locked" in win.msg_lbl.text() and shown(win, key, ids) == ["big"]
    win.editor.set_lock(ids[0], on=False); win.parts_panel.part(ids[0])["target"] = {"class": key}; win.editor.commit(); win.editor.set_lock(ids[0])
    win.threshold.moved(key, 0.3); win.threshold.settle(); assert win.spec["classes"][key]["threshold"] == 0.3 and not errors


def test_an_autosave_does_not_wait_for_the_slider_and_a_save_does(own, tmp_path):
    app, win, errors, key, _ = own
    slide(app, win, key, 0.6); ids = closeups(win, key, ("big",)); pump(app); steps = win.editor.history.pos
    win.threshold.moved(key, 0.4); assert win.project.autosave_now()
    assert win.spec["classes"][key]["threshold"] == 0.6 and win.threshold.wait  # (number and threshold belong together in the file)
    path = str(tmp_path / "p.tomoreveal"); win.project.path = path; win.project.save(); d = pj.read_project(path)
    assert d["spec"]["classes"][key]["threshold"] == 0.4 and shown(win, key, ids) == ["big"] and win.editor.history.pos == steps + 1
    win.threshold.moved(key, 0.6); win.flip_volume(["x"]); loaded(app, win); quiet(app, win)
    assert win.spec["classes"][key]["threshold"] == 0.6 and not errors


def test_a_job_that_names_an_object_is_dropped_when_the_threshold_changes(own, monkeypatch, gate):
    app, win, errors, key, _ = own
    import tomoreveal.gui_clicks as gck
    import tomoreveal.gui_fills as gf
    slide(app, win, key, 0.6); seq = [dict(component=number(win, key, n), name=n, **{"class": key}) for n in ("big", "small")]
    with monkeypatch.context() as m:
        m.setattr(gck, "_pick", lambda w, fx, fy: seq.pop(0))
        win.clicks.start(gf.FillBetween()); pump(app); win.clicks.click(.4, .5); win.clicks.click(.6, .5)
    assert until(app, lambda: gate.started); slide(app, win, key, 0.4); gate.set(); quiet(app, win)
    assert not win.spec.get("fills") and "The fill was not added" in win.msg_lbl.text() and not errors, win.msg_lbl.text()
