# Phase 1: bug fixes (R10, R16 gaps, R20, R24)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.7.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the legend while a middle row closes its gap (three stills: before, during, after); the new legend setting **Empty rows** in its menu.

Each fix: first a failing test that shows the bug, then the fix, then a passing test. If a bug can't be reproduced, stop and ask the user for a project that shows it (question 8). **May change golden frames** (1.2 and 1.4 change how some old movies look; that is the point of the fixes).

## 1.1 Shadows from one part spread over the movie (R24)

1. **Reproduce in a test** (`tests/test_render_state_37.py`). On the demo data, make two parts with different effects (A: soft shadows strong, with one structure hidden in that part; B: shadows "none", all shown).
   - Draw a preview frame of part A, then draw sample frames of every part with the same renderer, as `MovieJob` would.
   - Draw the same frames with a fresh renderer, with the same anti-aliasing and in the same order.
   - Compare the shadow colouring arrays (`ao_rgb`) and slice textures directly, and the pictures with `picture_compare`. The golden tolerance (mean below 2 at 320 × 180) is too loose to catch a stray shadow.
   - Repeat for slice shadows and real shadows (skip real shadows where the self-test says they are unavailable).
   - Also run a preview → Explore → thumbnail → movie order, since those share the renderer.
2. **Fix the causes found.** At least:
   - Replace the unguarded `id()` keys (the factor array in `_ao_key`, `id(ds.tomo)` in `_slice_key`) with version tokens that are never reused. Reuse `volumes.new_version()` as the token helper.
   - Add `Renderer.reset_frame_state()`: `_shadow_key`, `_shadow_src`, actors' `_ao_key` / `_ao_mesh`, `_soften_now`, the current surfaces (`_shown`), `_vig`, the light key, peeling state. Call it in `MovieJob.__init__`, in `render_movie`, and when the preview takes the renderer back after a movie, Explore or thumbnails.
3. **Acceptance:** the new tests pass; frames drawn after any other use of the renderer equal frames from a fresh one.

## 1.2 Flat sheets only in some parts (R10)

1. **Tests** (`tests/test_flat_parts_37.py`): a membrane set to flat sheet must be drawn flat (check `field_data["thickness"]` on the shown mesh) in (a) a part with its own "Smoother membranes" level, (b) a close-up of the whole structure, (c) a close-up of single objects of it, (d) a part after a part with its own smoothing, (e) a see-through close-up and a close-up cut (the "rest" and "outward" meshes of `_fx_mesh`), (f) a project saved and opened again without the window, (g) a close-up cut of one flat-sheet object has a closed cap on its cut face.
2. **Rule:** a structure set to flat sheet stays a flat sheet in every part. A part's own "Smoother membranes" applies only to membranes that are not flat. (A per-part choice "flat sheet" comes in 3.3, once flat sheets are safe to make.)
3. **Objects in focus:** do not rebuild a flat sheet per object. Cut the object's part out of the structure's flat sheet: keep the triangles within (thickness + 2 voxels) of the object's voxels (distance transform of the object mask, sampled at the vertices). Cache the result per (structure surface version, object). It must never run on the main thread during drawing: if it isn't ready, draw the object's normal surface and swap when ready, as `_use_surfaces` does with `surfaces_pending`. The "rest" mesh (`_fx_mesh`) is the sheet minus those triangles, made the same way. Keeping triangles leaves an **open** patch with ragged edges, but the close-up cut effect clips with `vtkClipClosedSurface` (`Renderer._clipped`), which needs a closed surface to make its cap. So for the cut effects, close the cut-out piece (clip the sheet by the object's region and cap the edges), or keep a closed per-object surface for them.
4. **Project files:** save and restore the structure's flat settings with the other surface settings in `project._load_into` (check first where they are stored).
5. **Acceptance:** tests pass.

**User check:** a flat membrane looks the same in the overview, in close-ups, in see-through close-ups and in parts with their own smoothing.

## 1.3 Legend gaps (R16, first half)

1. When a structure is hidden **in a part** (eye) or **in the whole movie**, its legend row goes away and the rows below **close the gap**. In the steady legend (`fixed`), the remaining rows slide up smoothly over the same 0.5 s as the structure's fade, and the box shrinks smoothly. No jump.
2. Close-ups keep their 3.6 behaviour (the other rows fade to faint) unless those structures are **hidden** there; hidden ones also close the gap.
3. New legend setting **Empty rows: close the gap (default for new projects) / keep the place** (old projects: keep the place, so their movies don't change).
4. **Tests:** row layout of a legend with the middle row hidden in a part: no gap at the part's middle, smooth positions over the fade frames; an old project keeps its layout.

## 1.4 Showing and removing structures smoothly (R20)

Applies to every way a structure appears or goes that exists now: the per-part eye, close-ups that hide the others, and the "Each structure: hidden" setting. Later phases (11.4, 14) use the same fades for objects and models.

1. **Shadows:** while structures fade, blend the baked soft shadows of the two sets (with and without them): `factor = (1 − w)·factor_without + w·factor_with`, where w is their opacity. Structures that fade at the same time (the usual case: a part change) are blended together as one group. Structures that fade at different times are blended one group after the other. Cache both sets; never switch in one frame.
2. **Outlines:** fade a structure's outline with its opacity (outline alpha × opacity) instead of drawing it fully until it vanishes.
3. **Depth peeling:** don't switch peeling on and off at the instant one structure becomes slightly see-through. Keep it on for the whole fade when peeling works on this graphics card, and turn it off only at a frame where nothing changes.
4. **Tests:** brightness of a neighbouring structure changes by less than 3 levels between consecutive frames during a hide; no frame-to-frame jump in total picture brightness larger than at a cut.

**User check:** make a movie with the playhead in a close-up and check the other parts' shadows; hide a structure in one part and look at the legend and the shadows near it.

---

[← Phase 0](phase-00-survey-baseline-questions.md) · [Index](../PLAN-3.7.md) · [Phase 2 →](phase-02-quick-speed-fixes.md)
