# Phase 7: split anything, anywhere (R18)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.8.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the design note (already a Stop), the split and join menu items, and the *Change both halves / Make this a part of its own* question.

Start with a short design note, `docs/dev/split.md`, and show it to the user (Stop) before the code.

1. **Model.** A split part plays a stretch of its original part's frames. Store `part["span"] = {"of": n, "from": i0, "to": i1}`: the original part's frame count and the frame range this half plays (frames are emitted with u = i/(n−1), inclusive at both ends, so fractions would repeat or drop the frame at the join). Missing means the whole part. A project that uses it lists `"span"` in `requires` (see the rules).
2. **Everything a half plays comes from the original part**, worked out over the original's whole length: progress and easing, steady framing, depth range for the depth fade, path smoothing, wiggle periods, motion blur. The second half gets no fly-in and no ramp of its own. `split_part` no longer sets `ease_end = "sudden"` on the first half.
3. **Editing a half:** its length can change (its frames play faster or slower). Changing any motion setting of a half asks: *"This part was split from a longer part. Change both halves / Make this a part of its own."* The second choice drops `span` and keeps the half's current start and end views.
4. **Split** (`edits.split_part`) works for slides, holds, overviews and close-ups. The two halves are joined by a cut with no transition, no pause between them, and the arrows and text carried over (the existing `_split_annotations`). Store `split_from` (the original id) so the halves can be joined again: right-click ▸ **Join with the next part** when they come from the same part and still fit together.
5. **Where you can't split:** inside a transition. The playhead snaps to the nearest end of the transition, with a note.
6. **Tools:** `S` on the timeline (exists) and **Split at the playhead** in the part's right-click menu. **Arrow/text bars** can also be split alone (right-click their bar ▸ Split here).
7. **Stretch:** splitting camera paths and cards; a **razor** tool that splits where you click; **Split all lanes** (also cuts arrow and text bars at the playhead).
8. **Tests:**
   - For every part type: the per-frame `state_key`s before and after a split are equal (exact and cheap), and two sample frames per part render the same (`picture_compare`).
   - Splitting twice and joining gives the original part.
   - Undo restores the original.
   - Old projects have no `span` and play as before.

**User check:** split a close-up and a spinning overview in the middle; the movie looks the same; join them again.

---

[← Phase 6](phase-06-locking.md) · [Index](../PLAN-3.7.md) · [Phase 8 →](phase-08-methods-paragraph.md)
