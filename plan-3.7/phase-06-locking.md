# Phase 6: locking (R9)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.8.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the padlock on a timeline bar and in the Movie tab heading, a greyed-out locked part, the padlock on a locked item in the preview, and the "Part 3 is locked" message.

0. **What a lock covers:** a part's own settings, its timing and length, and its arrows and text. Movie-wide settings (structure colours and styles, the Look tab, the structure order, removing a structure, flat-sheet settings) still apply to locked parts, as a master style applies to every slide. When such an edit changes how a locked part looks, the status bar says so: *"This also changes locked part 3."*
1. **Lock a part:** a padlock on each part's bar on the timeline and in its Movie tab heading (`part["lock"] = True`, new key; the old `part["locked"]` stays "view locked" and a locked part implies a locked view). A locked part's settings are greyed out. On the timeline it can't be moved, trimmed, split or deleted, and its arrows and text can't be edited. Moving the playhead through it and playing it work as usual.
2. **Lock an item:** arrows, text boxes, drawn shapes, the legend, the scale bar, captions and the title get **Lock** in their right-click menu (`a["lock"] = True` / `spec["overlays"][name]["lock"] = True`; check the overlay settings' shape first). A locked item can't be dragged or changed but can be selected (a small padlock shows on it in the preview, never in the movie).
3. **Lock everything:** Edit ▸ **Lock all parts** / **Unlock all**.
4. **One guard, where edits are recorded.** Many window edits change `spec` directly, so a check inside `edits.py` alone would miss them. Add `edits.locked_changes(old_spec, new_spec)`, which lists locked parts and items that differ, and call it where every edit is recorded (`MovieEditor.record` / `commit` and the other places that push to `edits.History`; find them all in the survey). If anything locked changed, put it back and say: *"Part 3 is locked. Click its padlock to change it."* Also grey out the controls, so the user rarely meets the message. Add `edits.ensure_editable(spec, part_id=None, item_id=None)` for the functions in `edits.py`, raising `UserError` with the same text.
5. **Undo:** `edits.History` stores whole snapshots, so an older edit can't be skipped on its own. Locking and unlocking are undo steps themselves. On undo and redo, restore the snapshot, with one exception: a part or item that is locked **both now and in the snapshot** keeps its current contents. The lock flag itself always comes from the snapshot, so undoing a lock unlocks, and redoing an unlock unlocks again.
6. **Tests:** every function in `edits.py` refuses a locked part; a simulated edit of each kind through the window code (part setter, timeline drag, annotation drag, overlay drag) leaves a locked part unchanged; undo past an older edit leaves a part that is still locked unchanged; undoing a lock unlocks the part.

**User check:** lock a part and try to change its own settings, timing, arrows and text every way you can; none of it changes. Change a structure's colour: the locked part follows, and the window says so. Lock a single arrow. Unlock both.

---

[← Phase 5](phase-05-structure-order-legend.md) · [Index](../PLAN-3.7.md) · [Phase 7 →](phase-07-split-anywhere.md)
