"""Plan fix3, S-1: the one runner of work in the background, and the progress line that stands beside a problem (rule 10)."""
import sys
import threading
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore")
from test_navigate import pump, window  # noqa: E402,F401 (fixture)


def until(app, fn, sec=60):
    t = time.time()
    while not fn() and time.time() - t < sec:
        app.processEvents(); time.sleep(0.005)
    return fn()


def loaded(app, win):
    assert until(app, lambda: not win.busy and not (win.worker is not None and win.worker.isRunning())); pump(app)


def job(win, name, kind="fit", said="The fit"):
    """A job that ends when its gate opens and then writes its name into the settings."""
    gate = threading.Event()
    win.background.ask(kind, lambda: lambda cancelled: gate.wait(30),
                       lambda _r: (win.spec.setdefault("probe", []).append(name), win.editor.commit()), said=said)
    return gate


def there(win):
    return (win.spec or {}).get("probe") or []


def test_a_result_is_added_and_the_next_one_waits_its_turn(window):
    app, win, errors = window
    a = job(win, "a"); b = job(win, "b"); assert win.background.busy("fit") and len(win.background.waiting["fit"]) == 1
    b.set(); pump(app); assert there(win) == []
    a.set(); assert until(app, lambda: not win.background.busy("fit")); assert there(win) == ["a", "b"]
    # kinds do not wait for each other; a job that is no longer needed or that fails lets the next one start
    c = job(win, "c"); d = job(win, "d", kind="fill"); d.set(); assert until(app, lambda: "d" in there(win)); c.set()
    got = []
    win.background.ask("fit", lambda: None, got.append)
    win.background.ask("fit", lambda: lambda cancelled: 1 / 0, got.append)
    win.background.ask("fit", lambda: lambda cancelled: 5, got.append)
    assert until(app, lambda: len(got) == 2) and isinstance(got[0], ZeroDivisionError) and got[1] == 5
    assert not errors, errors


@pytest.mark.parametrize("what, added", [("flip", False), ("flip that fails", True), ("half size", False), ("new", False)])
def test_what_happens_to_a_result_when_the_data_change(window, monkeypatch, what, added):
    app, win, errors = window
    gate = job(win, "x"); late = job(win, "late")
    if what == "new":
        win.start_over()
    elif what == "half size":
        win.bin_volume(2)
    else:
        if what == "flip that fails":
            def bad(*a, **k):
                time.sleep(0.2); raise RuntimeError("no memory")
            monkeypatch.setattr(win.st, "set_flip", bad)
        win.flip_volume(["z"])
    if what != "new":
        assert win.busy
    gate.set(); late.set(); win.background.now["fit"].worker.wait()
    loaded(app, win); assert until(app, lambda: not win.background.busy("fit")); pump(app)
    assert there(win) == (["x", "late"] if added else [])
    if not added:
        assert "The fit was not added" in win.msg_lbl.text()
    assert not errors, errors


def test_a_result_waits_for_a_movie_and_for_data(window, demo):
    app, win, errors = window
    gate = job(win, "movie"); win.gen = object(); gate.set(); win.background.wait(); late = job(win, "asked during it")
    assert there(win) == [] and "fit" not in win.background.now
    win.gen = None; win._rendering(False); late.set()
    assert until(app, lambda: there(win) == ["movie", "asked during it"])
    gate = job(win, "no data")
    for _ in range(6):
        i = win.st.info(); keys = [s["key"] for s in i["segmentation_sources"]] + ["file:" + f for f in win.st.tomo_files]
        if not keys:
            break
        win.remove_source(keys[0]); loaded(app, win)
    assert win.spec is None
    gate.set(); win.background.wait(); assert win.background.busy("fit")
    win.load(paths=[demo["tomogram"], demo["labels"]]); loaded(app, win)
    assert "no data" in there(win) and not errors, errors


def test_a_result_that_fails_does_not_stop_the_others(window):
    app, win, errors = window
    win.gen = object(); win.background.ready = []
    got = []
    win.background.ask("fit", lambda: lambda c: 1, lambda r: 1 / 0); win.background.ask("fill", lambda: lambda c: 2, got.append)
    win.gen = None; win.background.go_on(); win.background.wait()
    assert until(app, lambda: got == [2]) and len(errors) == 1 and isinstance(errors[0], ZeroDivisionError)


def test_closing_waits_for_a_job_and_delivers_nothing(window):
    app, win, errors = window
    got = []; stopped = []

    def work(cancelled):
        while not cancelled():
            time.sleep(0.01)
        time.sleep(0.3); stopped.append(1)
    win.background.ask("fill", lambda: work, got.append); win.background.ask("fill", lambda: work, got.append)
    w = win.background.now["fill"].worker
    win.close(); assert w.isFinished() and stopped == [1]
    pump(app); assert not got and not errors, errors


def test_a_progress_line_stands_after_a_problem_and_leaves_it(window):
    app, win, errors = window
    snack = win.snack; text = "Too small to be shown at this size: an object in Part 4."; calls = []
    win.say(text, "err"); win.working.show("fill", "Making the fills ...", lambda: calls.append(1))
    assert snack.label.text() == text + " Making the fills ..." and snack.action.text() == "Cancel" and not snack.action.isHidden()
    win.working.show("path", "working out the camera path ..."); win.working.end("path")
    assert snack.label.text() == text + " Making the fills ..."
    win.working.end("fill"); assert snack.label.text() == text and snack.action.isHidden() and snack.isVisible()
    # a problem said while the work goes on, with a button of its own
    win.working.show("fill", "Making the fills ...", lambda: calls.append(1))
    win.say("Part 2 is locked.", "err", ("Unlock", lambda: calls.append(2)))
    assert [b.text() for b in [snack.action, *snack.more]] == ["Unlock", "Cancel"]
    snack.more[0].click(); assert calls == [1]
    win.working.end("fill"); assert snack.isHidden(), "a message that was closed does not come back"
    # any other message is replaced by the line, as before
    win.say("Added.", "ok"); win.working.show("fill", "Making the fills ..."); assert snack.label.text() == "Making the fills ..."
    win.say(""); assert snack.label.text() == "Making the fills ..."
    win.working.end("fill"); assert snack.isHidden() and not errors, errors


def test_a_job_that_follows_by_itself_keeps_a_problem_on_show(window):
    """Rule 10: placing the models again after a load wiped "The fill was not added" within a second."""
    app, win, errors = window
    def work(log):
        log("Placing the model ..."); time.sleep(0.2); return win.st.info()
    win.say("The fill was not added.", "err"); win.run_job(work, "Placing the model ..."); pump(app)
    assert win.msg_lbl.text() == "The fill was not added. Placing the model ..."
    loaded(app, win); assert win.msg_lbl.text() == "The fill was not added."
    win.set_busy(True); assert win.msg_lbl.text() == "The fill was not added."; win.set_busy(False)  # (a job without a text)
    win.say("Saved.", "ok"); win.run_job(work, "Placing the model ..."); pump(app); assert win.msg_lbl.text() == "Placing the model ..."
    loaded(app, win); assert not win.snack.isVisible() and not errors
