# Phase 4: a smoother window (R36–R40, R42)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.7.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the two new Preferences settings (**While moving**, **Full picture after**, **Frames kept**); a draft frame next to a full frame of the demo data.

The window feels slow mainly because every small action (dragging the camera, scrubbing the timeline, moving a slider) draws a full-quality frame. Draw a rough picture while the user is moving and the full picture once they stop. **Only the preview changes; movies and golden frames are untouched.**

**First:** read what exists (`schedule()`, quick frames at 2/3 size during drags) and measure, on the demo data, the time of a preview frame in each look while dragging, scrubbing and moving a slider, and how far the picture trails behind the mouse. Build on the existing code rather than beside it.

**Targets** (demo data, software rendering, the window's normal preview size): a draft frame in at most 0.1 s; at most one frame waiting at any time; the event loop never blocked for more than 0.15 s while dragging; scrubbing back over frames just watched at 30 frames a second or more.

## 4.1 Rough picture while moving, full picture when you stop (R36)

1. While the mouse button is held (camera drag, overlay drag, timeline scrub, slider drag), draw the **draft**: the Classic look with no anti-aliasing, at the existing quick size (about 0.07 s instead of 0.2–0.3 s).
2. About 150 ms after the user stops (Preferences ▸ **Full picture after: 150 ms**), draw the full look once.
3. Preferences ▸ **While moving: rough picture (default) / rough picture with outlines / full picture** (answer to question 12).
4. Switching between draft and full must not throw away the shadow caches. Because VTK draws slightly differently after an anti-aliased frame, the golden tests must draw in their fixed order and never after a draft.
5. **Tests:** a still preview after the pause equals the full preview frame (`picture_compare`, same machine); a movie never uses the draft.

## 4.2 Draw only the newest request (R37)

The preview already keeps one pending request with a restarting timer. Check every path that draws (scrubbing, sliders, overlay drags, playback) goes through it; where one doesn't, route it there. **Test:** feed 30 requests while a slow frame draws; only the first and the last are drawn.

## 4.3 Simpler surfaces while moving (R38)

Only if the measurements show triangle count is the slow part. While moving, draw the "Detail: half" surfaces (they exist and are cached) for structures above about 2 million triangles, and switch back when the mouse stops. Make the half-detail copies in the background (3.2) the first time.

## 4.4 Keep drawn frames for the timeline (R39)

1. Keep recently drawn preview frames in memory. Cap the memory (Preferences ▸ **Frames kept: 500 MB**, about 80 full-HD frames or several hundred at preview size) and drop the oldest first.
2. **The key must cover everything a frame shows:** `state_key`, the settings of the part(s) the frame reads (and of the part before it, in a transition), the movie-wide settings (the spec without its list of parts: colours, the Look tab, overlays, styles), the preview size and anti-aliasing, `preview_part`, `hide_overlay`, and the version tokens of 1.1 for surfaces and data. Never `id()`.
3. A frame taken from the store must also restore what clicks on the picture refer to (`picking._shown_args`, `shown_rects`, `shown_path`), or clicks are answered for the wrong frame.
4. **Test ("walk the spec"):** for every setting in a project (walk the settings tree), change it and check that the keys of the affected frames change and the others don't. Every later phase that adds a setting extends this test.

## 4.5 Picture effects off the main thread (R40)

VTK drawing must stay on the main thread, but the NumPy work after it (outlines, background blur, vignette, depth fade in `picture_looks.py`) does not. Read all buffers on the main thread (the picture, the depth buffer, the object-id pass, the camera's clipping range), then process copies in a background thread so the window keeps answering. **Pixel output must match today's exactly** on the same machine (pure NumPy on the same inputs). Check the main thread is really free while the thread works; if the work holds Python's lock, say so and keep it on the main thread.

## 4.5b The three freezes left from Phase 3 (3.2.4; the user said "do them in Phase 4", 2026-12-07)

Measured with `benchmarks/window_stalls.py` after Phase 3 (demo ×1 / ×2): opening data 0.33 / 1.80 s, **Size: full
again** 0.31 / 1.97 s, **slices shown in 3D** 0.44 / 2.32 s. Move each off the window's thread or into short pieces:
1. **Opening:** the renderer must be made on the main thread, but the surfaces can go in a few per timer tick, with the
   loading progress still showing; the first picture appears when they are in.
2. **Size: full again:** bin in the background like loading (progress, Cancel, edits blocked meanwhile; 3.2.2), then swap
   the surfaces in without an extra draw.
3. **Slices in 3D:** prepare the slice pictures (NumPy) in a worker; only the VTK step stays on the main thread.
**Target:** each step under 0.2 s at ×1, apart from the one preview draw (Phase 4's rough picture covers that).
**Test:** `window_stalls.py` numbers before and after in `performance.md`; a test per step with the 10 ms timer.

## 4.6 Measure again, and ask

Repeat the measurements; write them in `performance.md`, before and after, per action. Show them to the user and ask question 16 again: the NVIDIA-only speed-up for picture effects (preview only, NumPy as the fallback) and the live 3D view (4.7).

## 4.7 Real-time 3D view while dragging (R42, Stretch)

Only if the user asks after 4.6. Embed a live VTK view (`QVTKRenderWindowInteractor`) that turns and zooms at full GPU speed while dragging, then switches to the exact rendered picture when the user stops. Overlays, path markers and drawing tools work on the 2D picture today: they must either be hidden while the live view is shown, or drawn on top of it. Write a separate plan in `docs/dev/` before writing code. Keyboard flying (9.4.3) builds on this.

**User check:** turn the view in the Soft look on your largest session; scrub back and forth over a part you just watched; drag the soften slider.

---

**Then: release 3.7.0.** Do the [Release step](release-step.md) and go through the 3.7.0 checklist at the end of that file.

[← Phase 3](phase-03-long-jobs-flat-membranes.md) · [Index](../PLAN-3.7.md) · [Phase 5 →](phase-05-structure-order-legend.md)
