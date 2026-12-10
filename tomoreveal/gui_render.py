"""Making a movie in the window, from the press of Make movie to the last frame: first wait for what is still being made."""
import time
import traceback

from .common import UserError
from . import methods
from .gui_widgets import Worker, while_alive
from .movie import movie_frames
from .paths import missing_paths
from .storyboard import build_plan, left_out


def movie_steps(win, spec, path, resume=False):
    """All of making a movie as one generator, which is win.gen from the press to the end. It yields None while it waits for
    something its settings need, then (frames done, total, image) after every frame; win.job is the MovieJob once there is
    one. close() cancels. What is missing is read from the data, because the timers put themselves off while win.gen is set."""
    todo = win.thresholds_wanted(spec)
    if todo:
        win.thr_timer.stop(); win.set_thresholds(todo); win.thresholds_set()
    yield from _surfaces(win, spec)
    yield from _part_flats(win, spec)
    yield from _paths(win, spec)
    plan = build_plan(spec, win.st.ds); gone = left_out(spec, plan)
    what = ", ".join(f"{i} ({why})" for i, why in gone)
    if not any(f["part"] for f in plan.frames):
        raise UserError("No part of this movie can be drawn" + (f": {what}." if what else "."))
    if gone and not win.ask_left_out(f"{len(gone)} part{'s' if len(gone) > 1 else ''} will be left out: {what}. Make the movie anyway?"):
        return
    on, folder, gb = win.movie_cache_prefs()
    reuse = dict(dir=folder, limit_gb=gb) if on else None  # PLAN-3.7 16: Preferences ▸ Reuse unchanged parts
    job = win.job = movie_frames(win.st.ren, spec, path, resume=resume, plan=plan, sources=methods.sources(win.st), reuse=reuse)
    win.t0 = time.time(); win.progress.setMaximum(len(job)); win.progress.setValue(job.start)
    win.status_lbl.setText(f"Continuing after frame {job.start} ..." if job.start else "Starting ...")
    if reuse is not None:
        kept = job.writer.frames_kept()
        if kept:
            ids = [p["id"] for p in spec["shots"]]
            nums = [str(ids.index(p) + 1) for p in job.writer.reused_parts if p in ids]
            what = ("Part " if len(nums) == 1 else "Parts ") + ", ".join(nums) + (" is" if len(nums) == 1 else " are") if nums else "Some parts are"
            win.status_lbl.setText(f"{what} unchanged: their pieces are reused. Making the rest "
                                   f"({len(job) - kept} of {len(job)} frames) ...")
    try:
        yield from job
    except Exception as exc:  # the complete chunks stay: Make movie again offers to continue
        kept = job.close(keep=True)
        if not kept:
            raise
        text = str(exc) if isinstance(exc, UserError) else f"Making the movie failed: {exc}"
        if not isinstance(exc, UserError):
            traceback.print_exc()
        raise UserError(f"{text.rstrip('.')}. {kept} of {len(job)} frames are kept. Press Make movie to continue.") from exc
    finally:  # (a cancel or the end; nothing when it is closed already)
        job.close()


def _while_running(win, worker, text):
    while worker is not None and worker.isRunning():
        win.status_lbl.setText(text)
        yield None


def _surfaces(win, spec):
    """Wait until the surfaces of these settings are made, and swap them in. A cancelled movie stops a flat sheet."""
    try:
        yield from _surfaces_steps(win, spec)
    finally:
        w = win._surf_worker
        if w is not None and w.isRunning():  # the movie was cancelled: the sheet stops, the structure keeps its choice
            win._flat_cancel = True; win._flat_keep_choice = True


def _surfaces_steps(win, spec):
    asked = False
    while True:
        yield from _while_running(win, win._surf_worker, "Finishing the new surfaces ...")
        todo = surfaces_wanted(win, spec)
        if not todo:
            return win.swap_surfaces(spec)
        for key, _, ck in todo:
            made_for, why = win._surf_failed.get(key, (None, ""))
            if made_for == ck:  # it failed, now or before: it is made again only when its settings change
                name = (spec["classes"].get(key) or {}).get("name", key)
                raise UserError(f"The surface of {name} could not be made, so there is no movie: {why}")
        if asked:
            err = win._surf_worker.error if win._surf_worker is not None else None
            raise err or UserError("The new surfaces could not be made.")
        start_surfaces(win, todo, spec); asked = True


from .prepare import part_flats_wanted  # noqa: E402 (PLAN-3.7 17.1: moved, still imported from here)


def _part_flats(win, spec):
    """A movie waits for the flat sheets its parts ask for: made in the helper process, never while a frame is drawn,
    with progress; cancelling the movie stops them."""
    from . import flat_process as fp
    from .volumes import FLAT
    yield from _while_running(win, win._surf_worker, "Finishing the new surfaces ...")
    ren, ds = win.st.ren, win.st.ds
    todo = part_flats_wanted(ren, spec, build_plan(spec, ds))
    if not todo:
        return
    win._flat_cancel = False; text = ["Making the flat sheets the movie needs ..."]

    def work(log):
        for i, k in enumerate(todo):
            name = ds.classes[k]["name"]; pre = f"Flat sheet for {name}" + (f" ({i + 1} of {len(todo)})" if len(todo) > 1 else "")
            log(pre + " ...")
            with fp.watch(progress=lambda t, pre=pre: log(f"{pre}: " + t.replace("Making the flat sheet: ", "")),
                          cancelled=lambda: win._flat_cancel, name=name):
                ds.make_surface(k, FLAT)
        return True
    w = win._surf_worker = Worker(work); w.log.connect(while_alive(win, lambda t: text.__setitem__(0, t))); w.start()
    try:
        while w.isRunning():
            win.status_lbl.setText(text[0])
            yield None
    finally:
        if w.isRunning():  # the movie was cancelled: the helper is ended at once
            win._flat_cancel = True; w.wait()
    if w.error is not None:
        raise w.error if isinstance(w.error, UserError) else UserError(f"The flat sheets could not be made: {w.error}")


def _paths(win, spec):
    """Wait until every path of these settings is worked out. (One that can't be is a part that is left out.)"""
    for asked in (False, True):
        yield from _while_running(win, win._path_worker, "Finishing the camera path ...")
        if not asked and missing_paths(spec, win.st.ds):
            win._compute_paths(spec)


def surfaces_wanted(win, spec):
    """(structure key, settings, cache key) of the surfaces that are drawn and have still to be made with these settings."""
    ds = win.st.ds; out = []; gone = set(spec.get("removed") or [])
    for c in (win.info or {}).get("structures", []):
        if c["key"] in gone:  # 5.3: removed structures get no surface
            continue
        k, want = c["id"], win._wanted_params(c, spec)
        if any(ds.param(k, n) != v for n, v in want.items()) and ds.needs_surface(k, want):
            out.append((c["key"], want, ds._cache_key(k, params=want)))
    return out


FLAT_TAG = "\x00flat\x00"  # a worker's log line that is a flat sheet's progress: FLAT_TAG + key + "\x00" + text


def _name(win, key):
    return (win.spec["classes"].get(key) or {}).get("name") or next(
        (c["name"] for c in (win.info or {}).get("structures", []) if c["key"] == key), "this structure")


def _undo_flat(win, key):
    """Surface goes back to what it was (a cancelled or failed flat sheet, 3.7 3.1)."""
    ds = win.st.ds; k = ds.id_of(key)
    if k is None or key not in win.spec["classes"]:
        return
    sc = win.spec["classes"][key]
    sc["soften"] = ds.param(k, "soften")
    win.sync_surface_controls()
    if getattr(win, "editor", None) is not None:  # its own undo step, so Undo does not start the long job again
        win.editor.record()


def flat_sizes(win, todo, spec=None):
    """Before flat sheets are made (3.7 3.1.3): when one may need more than 60 % of the free memory, ask: half size,
    anyway, or cancel. Returns the todo list to make (half size changes that structure's settings)."""
    from . import flat_process as fp
    from .flat_membrane import key as flat_key, settings
    from .volumes import FLAT
    ds = win.st.ds; out = []
    for key, want, ck in todo:
        k = ds.id_of(key); flat = settings(want.get("flat"))
        if k is None or int(want.get("soften", 0)) != FLAT or flat["half"] or ds.bbox.get(k) is None:
            out.append((key, want, ck)); continue
        box = [s.stop - s.start for s in ds.bbox[k]]; tb = fp.too_big(box)
        if tb is None:
            out.append((key, want, ck)); continue
        ans = win.project.ask_flat_size(_name(win, key), tb[0], tb[1], fp.estimate(box, half=True))
        if ans == "cancel":
            _undo_flat(win, key)
            if spec is not None:  # Make movie: its copy of the settings still asks for the sheet
                raise UserError(f"The movie was stopped: the flat sheet for {_name(win, key)} was not made.")
            continue
        if ans == "half":
            flat["half"] = True; win.spec["classes"][key]["flat"] = flat; win.editor.record()
            if spec is not None and key in spec["classes"]:  # and the movie's copy, so it waits for this one
                spec["classes"][key]["flat"] = dict(flat)
            want = dict(want, flat=flat_key(flat)); ck = ds._cache_key(k, params=want)
        out.append((key, want, ck))
    return out


def start_surfaces(win, todo, spec=None):
    """Make these surfaces in a worker thread; the window swaps them in when they are ready (unless a movie waits for them).
    Flat sheets (3.7 3.1): made in the helper process, with progress and Cancel in the structure's settings; a failed or
    cancelled one puts Surface back to what it was."""
    from . import flat_process as fp
    from .volumes import FLAT
    todo = flat_sizes(win, todo, spec)
    if not todo:
        return win._params_ready()
    ds = win.st.ds; win.say("Making the new surfaces ..."); win._flat_cancel = False; win._flat_superseded = set()
    win._flat_cancel_keys = set()  # Cancel in one structure's settings stops that sheet only
    win._flat_keep_choice = False
    win._surf_todo = todo
    names = {key: _name(win, key) for key, _, _ in todo}

    def work(log):
        why, undo, done_flat = "", [], []
        for key, want, ck in todo:
            flat = int(want.get("soften", 0)) == FLAT; t0 = time.monotonic()
            try:
                if flat:
                    log(FLAT_TAG + key + "\x00" + "Making the flat sheet ...")
                with fp.watch(progress=(lambda text, key=key: log(FLAT_TAG + key + "\x00" + text)) if flat else None,
                              cancelled=lambda key=key: win._flat_cancel or key in win._flat_cancel_keys,
                              name=names[key]):
                    ds.make_surface(key, params=want)
                if flat:
                    done_flat.append((names[key], time.monotonic() - t0))
            except (fp.Cancelled, fp.FlatFailed) as exc:  # Surface goes back; nothing is remembered as failed
                why = str(exc); undo.append(key)
            except Exception as exc:  # the others are made all the same; this one when its settings change
                traceback.print_exc(); why = f"{type(exc).__name__}: {exc}"; win._surf_failed[key] = (ck, why)
            finally:
                if flat:
                    log(FLAT_TAG + key + "\x00")
        return why, undo, done_flat

    def done(res):
        why, undo, done_flat = res
        win._surf_todo = None
        if getattr(win, "_flat_keep_choice", False):  # stopped by a cancelled movie: Surface stays as chosen (made later)
            win._flat_keep_choice = False; undo = []; why = ""
        newer = getattr(win, "_flat_superseded", None) or set()
        if newer:  # stopped for a newer request: that one starts next, nothing to undo for it
            win._flat_superseded = set()
            if set(undo) <= newer:
                why = ""
            undo = [k for k in undo if k not in newer]
        for key in undo:
            _undo_flat(win, key)
        if win.gen is None or not why:  # Make movie says it itself
            if why:
                win.say(why, "err")
            elif done_flat:
                win.say("; ".join(f"Flat sheet for {n} ready ({t:.0f} s)" for n, t in done_flat), "ok")
            else:
                win.say(None)
        win._params_ready()

    def progress(line):
        if line.startswith(FLAT_TAG):
            key, _, text = line[len(FLAT_TAG):].partition("\x00")
            win.flat_progress(key, text or None)
    win._surf_worker = Worker(work); win._surf_worker.done.connect(while_alive(win, done))
    win._surf_worker.log.connect(while_alive(win, progress)); win._surf_worker.start()
