# Phase 16: re-make only the changed parts of a movie (R27, 1–2 weeks)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.12.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the new Preference, **Clear the movie cache**, and what the movie dialog says when it reuses pieces.

Why: today any edit starts the movie again from frame 1, because `encode.py` fingerprints all settings at once (`settings_hash`). A stale piece in a published movie is worse than a slow render, so this is **opt-in at first** (Preferences ▸ **Reuse unchanged parts of a movie**).

1. **It takes over "continue a stopped movie"** (`encode.read_partial`, `ask_resume`): a stopped movie is just a movie whose later pieces aren't made yet. The piece store is **always** used to continue a stopped movie with the same settings, as now, whatever the preference says; the preference only switches on reusing pieces **after edits**. So nobody loses the 3.6 ability to continue an interrupted movie. Update `tests/test_movie_continue.py`, and keep its current cases passing with the preference off.
2. Cut the movie into pieces **at part boundaries**, not every 300 frames (`CHUNK_FRAMES`), so a longer part doesn't shift and invalidate every later piece. Very long parts are cut again into pieces of at most 300 frames, counted from the part's start. A transition belongs to the piece of the part it leads into, so changing a part also re-makes the transitions next to it.
3. **Key each piece** by a hash of, for every frame in it: `state_key`; the settings of every part the frame reads (including the part before it, in a transition); the next frame's key when motion blur is on. Plus, once per piece: the movie-wide settings (the spec without its parts), the output settings (size, fps, codec, layers, transparent frames), the data fingerprints, `encode.PICTURE_VERSION`, `surface_cache.VERSION`, the TomoReveal, VTK and FFmpeg versions, the encoder, and the renderer type (software or graphics card). No in-memory tokens and no `id()`.
4. Keep finished pieces in a cache folder in TomoReveal's folder, reuse the ones whose key matches, render only the rest, then join them with the existing `encode.join` (stream copy, no re-encode). Every piece starts on a key frame with the same encoder settings. If a join fails, re-encode the joined movie and say so. The frames folder (`frames_dir`) and the poster picture are made for cached pieces too.
5. Menu: **Clear the movie cache**, and a size limit in Preferences (oldest pieces removed first).
6. **Splits and imports:** the key leaves out a part's bookkeeping (its `id`, `split_from` and its place on the timeline) and reads only what changes the pictures. After a split, only the pieces of the split part are made again; the other parts' pieces keep their keys. Imported parts (Phase 15) get new ids, so leaving out the id lets them give the same keys as in their own project when their frames are the same.
7. **Tests:**
   - The 4.4 walk-the-spec test, extended to piece keys: each setting changes the keys of the affected pieces, and only theirs.
   - Changing one part's look re-makes only that part and the transitions next to it.
   - The result equals a render with an empty cache: compare the raw frames (`frames_dir`), not the decoded movie (lossy encoding with different piece layouts never matches exactly).

**User check:** change one part's look in a long movie and make it again; it should take a fraction of the time and look the same.

---

[← Phase 15](phase-15-export-import-parts.md) · [Index](../PLAN-3.7.md) · [Phase 17 →](phase-17-command-line-cluster.md)
