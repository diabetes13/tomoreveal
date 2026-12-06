# Phase 3: long jobs without freezing; flat membranes crash-free and faster (R19, R41)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.7.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the flat-sheet progress and Cancel, the out-of-memory message, and the *Make it at half size / Make it anyway / Cancel* question.

**May change golden frames** (only if the demo data has a flat sheet: 3.1.4 changes flat-sheet geometry slightly). Update `test_flat*` expectations in the same commit as the change, with the reason.

## 3.1 Flat membranes in their own process (R19)

1. **Measure first.** Add `tomoreveal flat-bench <files> --structure NAME` (hidden command; add it to the list of first words in `cli.main`): time and peak memory of each step (pieces, Hessian field, fine-grid surface, smoothing, decimation, normals). Run it on the demo data; ask the user to run it on their largest session (hand-off). Put the numbers in `docs/dev/performance.md`.
2. **Separate process, for safety.** The goal is that a crash or out-of-memory never takes the window down; speed comes from 3.1.4.
   - One helper process started with the `spawn` method (`multiprocessing.get_context("spawn").Process` with a `Pipe`), kept alive between jobs so it does not import NumPy, SciPy and VTK again each time. Not `ProcessPoolExecutor`: it can't stop a running job, and a dead worker breaks the whole pool.
   - The child imports only what it needs (NumPy, SciPy, scikit-image, VTK): put its code in a module whose import doesn't pull in the window (check what `tomoreveal/__init__.py` imports).
   - Pass the mask by a temporary `.npy` file in TomoReveal's own folder (memory-mapped), never next to the data. Return vertices and faces as arrays; build the PyVista mesh on the main side.
   - On Linux, set the child's `oom_score_adj` to 1000, so that when memory runs out the system stops the child, not the window.
   - If the child dies, the window stays alive, starts a new child for the next job, and says: *"The flat sheet for 'membrane' could not be made (the computer ran out of memory). Try Size: half, or Fill gaps: small."*
   - Test that it starts from the Windows shortcut (`pythonw.exe`): hand-off to the user.
3. **Before starting**, estimate the memory from the piece sizes. If it is more than 60% of free memory, ask: *Make it at half size / Make it anyway / Cancel*. Free memory comes from `psutil` (new dependency, BSD licence; check in Phase 0).
4. **Less work:**
   - Work in `float32` everywhere (Hessian, Gaussian derivatives).
   - Compute the field only in a band around the membrane (the closed mask dilated by thickness + 4σ), tile by tile with a halo of 4σ (SciPy's Gaussian filters reach 4σ by default, `truncate=4.0`; a smaller halo leaves seams).
   - Skip the fine grid outside that band.
   - Pieces in parallel in the child only when the memory estimate allows.
   - Decimate before Taubin smoothing where the triangle count is large.
5. **Progress and cancel:** "flat sheet: piece 3 of 12", a Cancel button. Cancelling ends the child at once (`terminate()`), and a new one is started for the next job.
6. **Cache:** keep using `surface_cache` (bump `surface_cache.VERSION`, since the result changes).
7. **Tests:** a child killed with SIGKILL in the middle of a job leaves the window working and the next job succeeds; on Linux, a child with a small memory limit (`resource.setrlimit`, set after its imports) fails cleanly with the message.

## 3.2 Long jobs in the background (R41)

1. **Building surfaces, changing soften or detail, flat sheets:** run in the background (the existing `_surf_worker`, or the child of 3.1). The old picture stays on screen and usable: you can turn the view, scrub and edit. A part that needs the new surfaces shows the old ones until they are ready, as `surfaces_pending` already does.
2. **Loading and binning:** the window keeps repainting and shows progress with Cancel, but **edits are blocked** until they finish (editing while the data changes under it is how earlier versions got data races).
3. Only one job of each kind at a time; a newer request for the same thing replaces the older one (dragging the soften slider three times makes one surface, not three).
4. If the survey finds other blocking steps, list them with an estimate in the hand-off and ask before moving them.
5. **Test:** while the real surface builder runs on the demo data, a timer in the test measures how long the Qt event loop is blocked. If marching cubes holds Python's lock so long that a thread doesn't help, move that step to the child of 3.1 and say so in `performance.md`.

## 3.3 Flat sheets per part (R10, second half)

Add **"flat sheet"** to the per-part choices (`PART_LOOK["soften"]`), so a part can ask for flat sheets on all its membranes (each structure's own flat settings, or the defaults). The sheets are made through 3.1, never while a movie frame is drawn: a movie waits for them before it starts, with progress. 3.6.2 doesn't know this per-part value: a project that uses it lists `"part_flat_sheet"` in `requires` once Phase 5 adds the list (until then, 3.7.0 saves it as an ordinary key; note this in the 3.7.0 change log).

**Acceptance:** on the demo data, no step of the survey list freezes the window for more than 0.2 s; the tests of 3.1.7 pass; flat-bench shows each step's time and memory.

**User check:** make a flat sheet on your largest session; send the flat-bench numbers. The target is at least 2× faster than 3.6.2 without freezing; if it isn't, the reason must be in `performance.md`.

---

[← Phase 2](phase-02-quick-speed-fixes.md) · [Index](../PLAN-3.7.md) · [Phase 4 →](phase-04-smoother-window.md)
