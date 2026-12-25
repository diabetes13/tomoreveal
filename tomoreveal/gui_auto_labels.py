"""Labels step ▸ Label automatically (25 Dec 2026): an arrow with its name to every structure a part, or the whole movie,
shows; the places are found by `auto_labels`. The labels are ordinary arrows. Pressing it again makes those anew that
nobody has changed; labels made or changed by hand stay as they are. One Undo step."""
from PySide6 import QtCore as QtC
from PySide6 import QtWidgets as QtW

from . import auto_labels as al
from . import edits

TIPS = {"part": "An arrow with its name to every structure the selected part shows, where there is room for the words",
        "all": "The same for every part of the movie (a few seconds for each part of a large segmentation)",
        "clear_part": "Take away the labels of the selected part that were made automatically and not changed since",
        "clear_all": "Take away every label that was made automatically and not changed since; your own stay"}


def button(win):
    """The button with its menu, for the Labels step."""
    b = QtW.QToolButton(); b.setText("Label automatically"); b.setPopupMode(QtW.QToolButton.InstantPopup)
    b.setProperty("variant", "tonal"); b.setToolTip("Name the structures with arrows that find their own place. They are "
                                                    "ordinary arrows: drag them, restyle them or delete them afterwards")
    m = QtW.QMenu(b); m.setToolTipsVisible(True); b.setMenu(m); b.acts = {}
    for key, text, fn in (("part", "This part", lambda: run(win, [win.selected_part])), ("all", "Every part", lambda: run(win)),
                          ("clear_part", "Remove the automatic labels of this part", lambda: clear(win, [win.selected_part])),
                          ("clear_all", "Remove all automatic labels", lambda: clear(win))):
        if key == "clear_part":
            m.addSeparator()
        a = m.addAction(text); a.setToolTip(TIPS[key]); a.triggered.connect(lambda _=False, fn=fn: fn()); b.acts[key] = a
    m.aboutToShow.connect(lambda: sync(win, b))
    return b


def _part(win, pid):
    return next((p for p in (win.spec or {}).get("shots", []) if p["id"] == pid), None)


def sync(win, b):
    """What can be chosen now, and why not in the tooltips."""
    can = win._can_edit() and win.st.ds is not None; p = _part(win, win.selected_part) if can else None
    on = {"part": p is not None and al.can_label(win.spec, win.st.ds, p) and not edits.part_locked(p),
          "all": can and any(al.can_label(win.spec, win.st.ds, q) for q in win.spec["shots"]),
          "clear_part": p is not None and bool(al.of_part(win.spec, p["id"])), "clear_all": can and bool(al.of_part(win.spec, None))}
    why = {"part": "Select a part on the timeline first" if p is None else "This part is locked" if edits.part_locked(p) else
           "This part shows no structures to name", "all": "No part shows structures to name",
           "clear_part": "This part has no automatic labels", "clear_all": "There are no automatic labels"}
    for key, a in b.acts.items():
        a.setEnabled(bool(on[key])); a.setToolTip(TIPS[key] if on[key] else why[key])


def _names(xs, most=3):
    return ", ".join(xs[:most]) + (f" and {len(xs) - most} more" if len(xs) > most else "")


def run(win, pids=None):
    """Label these parts (None: every part). Returns how many labels were made, or None."""
    from .common import UserError
    from .gui_annotations import commit
    if win.spec is None or win.st.ds is None or win.st.ren is None:
        win.say("Load data first: the labels name its structures.", "err"); return None
    if not win.editor.free():
        win.say("Not while a movie is made or files are read. Try again when that is done.", "err"); return None
    win.stop_play(); win.clicks.end() if win.clicks.mode is not None else None
    shots = [p for p in win.spec["shots"] if pids is None or p["id"] in pids]
    locked = [p for p in shots if edits.part_locked(p)]; shots = [p for p in shots if not edits.part_locked(p)]
    spec = win.spec_for(); plan = win.editor.plan; ren = win.st.ren
    if plan is None or not any(al.can_label(spec, win.st.ds, p) for p in shots):
        win.say("Nothing to label here: " + ("the part is locked." if locked and not shots else "no structures are shown."), "err"); return None
    d = QtW.QProgressDialog("Finding places for the labels ...", "Cancel", 0, 100, win); d.setWindowTitle("Label automatically")
    d.setWindowModality(QtC.Qt.WindowModal); d.setMinimumDuration(500)

    def step(i, n):
        d.setMaximum(n); d.setValue(i); d.setLabelText(f"Labelling part {i + 1} of {n} ...")
        if d.wasCanceled():
            raise UserError("Cancelled: no labels were added.")
    old = ren.text_ref_h; ren.text_ref_h = None
    try:
        got, left = al.label(ren, spec, plan, [p["id"] for p in shots], step=step)
    except UserError as exc:
        win.say(str(exc), None if d.wasCanceled() else "err"); return None
    finally:
        ren.text_ref_h = old; d.reset(); d.deleteLater(); win.schedule(0)
    new = [a for labels in got.values() for a in labels]
    have = {a["id"] for pid in got for a in al.of_part(win.spec, pid)}  # those made before and not changed: made anew
    if not new and not have:
        none = sorted({x for _, xs in left for x in xs})
        win.say(f"No label was added. Hidden or no free place: {_names(none)}." if none else "No label was added: every structure has one already.", "ok"); return 0
    win.spec["annotations"] = [a for a in win.spec.get("annotations") or [] if not isinstance(a, dict) or a.get("id") not in have] + new
    commit(win, select=next((p["id"] for p in shots if got.get(p["id"])), None))
    n = sum(1 for v in got.values() if v)
    none = sorted({x for _, xs in left for x in xs})
    if not new:  # (those made before went, and nothing took their place)
        win.say("The automatic labels were removed. " + (f"No free place now for: {_names(none)}." if none else "Your own arrows already name these structures."),
                "ok", ("Undo", lambda: win.editor.undo())); return 0
    text = f"{len(new)} label{'s' if len(new) != 1 else ''} in {n} part{'s' if n != 1 else ''}. Drag any of them to change it."
    if left:
        text += f" In some parts not labelled (hidden, or no free place): {_names(none)}." if n > 1 else f" Not labelled (hidden, or no free place): {_names(none)}."
    if locked:
        text += f" {len(locked)} locked part{'s were' if len(locked) != 1 else ' was'} left as {'they are' if len(locked) != 1 else 'it is'}."
    first = next((p["id"] for p in shots if got.get(p["id"])), None)
    if first is not None:  # (every part: the first one with labels, so they are seen)
        _show(win, first, got[first])
    win.say(text, "ok", ("Undo", lambda: win.editor.undo()))
    return len(new)


def _show(win, pid, new):
    """The playhead to where the first of a part's new labels are all there (it may stand in another part)."""
    plan = win.timeline.canvas.plan; first = min(a["show"]["start"] for a in new); end = min((a["show"]["end"] or 1e9) for a in new)
    at = max(a["show"]["start"] for a in new if a["show"]["start"] <= max(first, end)) + 0.6
    fs = [(i, f["tp"]) for i, f in enumerate(plan.frames if plan is not None else []) if f.get("part") == pid and f.get("tp") is not None]
    if fs:
        i = next((i for i, tp in fs if tp >= at), fs[-1][0]); win.timeline.set_frame(i); win.req = {"frame": i}; win.schedule(0)


def clear(win, pids=None):
    """Take the untouched automatic labels of these parts away (None: all)."""
    from .gui_annotations import commit
    if win.spec is None or not win.editor.free():
        return 0
    gone = {a["id"] for pid in (pids if pids is not None else [None]) for a in al.of_part(win.spec, pid)}
    if not gone:
        win.say("There are no automatic labels to remove.", "ok"); return 0
    win.spec["annotations"] = [a for a in win.spec["annotations"] if not isinstance(a, dict) or a.get("id") not in gone]; commit(win)
    win.say(f"{len(gone)} automatic label{'s' if len(gone) != 1 else ''} removed.", "ok", ("Undo", lambda: win.editor.undo()))
    return len(gone)
