# PLAN-3.7.md: TomoReveal 3.7 and 3.8, one combined plan

A phased plan for Claude Code. It follows PLAN-3.6.md and does not replace it. It brings together three documents into one order of work:

| Source | What it holds | Request numbers here |
|---|---|---|
| **PLAN-3.7** (first version of this file) | 25 user requests: bugs, camera, cutting, styles, text, models, export of parts | R1–R25 |
| **TomoReveal improvement plan** (5 Dec 2026) | Ideas from other apps: speed fixes, render cache, command-line rendering, methods text, slice averaging, web export, later ideas | R26–R35 |
| **TomoReveal: a smoother window** (1 Dec 2026) | 7 proposals to make the window feel fast, and later render speed-ups | R36–R43 |

Where two documents asked for the same thing, it is one step here, and the step names both requests.

**Starting point:** `diabetes13/tomoreveal`, branch `main`, commit `e86c41d` ("3.6.2: version, README and change log"), `__version__ = "3.6.2"`. The notes on the code below come from reading that commit. If your copy differs, Phase 0 reconciles the names.

**Targets:** two releases (the user can change this in Phase 0, question 15):
- **3.7.0** = Phases 0–14: bug fixes, speed, a smoother window, and every user request R1–R25.
- **3.8.0** = Phases 15–19: render cache, command-line and split rendering, methods text, web export.

Section 21 lists ideas that have no phase yet.

---

## How to use this plan (for the user)

1. In the TomoReveal folder, make sure everything is committed, then start a branch: `git checkout -b release-3.7`.
2. Give Claude Code this file and say: *"Read PLAN-3.7.md. Do Phase 0 only, ask me the questions in 0.3, then stop."*
3. After that, ask for **one phase at a time** ("Do Phase 1 of PLAN-3.7.md"). Check the result in the window with the short checklist at the end of each phase before asking for the next one.
4. Phases are in order of importance: the bug fixes come first, then speed, then the window, then new features, so you get the most useful parts even if you stop halfway.

---

## Rules for Claude Code (read before any phase)

- **Survey first, trust names second.** Function names and modules below are from commit `e86c41d`. Check them against the current code before changing anything; where they differ, follow the code and note the difference in the commit message. No line numbers are given on purpose.
- **Measure before speeding up.** Every speed step (Phases 2, 3, 4, 15, 16) starts by timing the thing on the demo data and, where the user has given one, on a real session. Put the numbers before and after in `docs/dev/performance.md`. If a step doesn't help, say so and leave it out.
- **One phase = one or more commits**, each with tests passing (`python -m pytest`). Never mix two phases in one commit.
- **Older projects must play as before.** Every new setting is optional; a missing key means the 3.6.2 behaviour. `test_golden_plan.py`, `test_golden_frames.py` and `test_golden_motion.py` must pass unchanged unless a step below says a bug fix is allowed to change them, and then the change log must say what changes for old projects (as 3.6.0 did).
- **The preview may change; the movie may not.** Window speed-ups (Phase 4) may draw a rougher picture while the user is moving, but a still preview and every movie frame must be the same pixels as before.
- **Project files:** bump `project.SCHEMA` only if a stored value changes meaning. Add new keys rather than reusing old ones (for example the existing `part["locked"]` stays "view locked"; whole-part locking uses a new key).
- **Undo:** every user action added here is exactly one undo step (`edits.History`), including drags (one step at mouse release).
- **Threads:** VTK and Qt widgets only on the main thread. Heavy numpy/scipy work goes to a worker; anything that can use many GB or crash goes to a **separate process** (see Phase 3).
- **No copied code.** Do not copy code or text from ChimeraX, Dragonfly, Amira, Blender, IMOD, PowerPoint, DaVinci Resolve or other apps named in this plan (their licences do not allow it, or don't fit). Build features from how they behave. Do not use those product names in the window's labels; plain words only ("Turn", "Rock", "Cut open").
- **New dependencies** only where a phase names one, from conda-forge, with a permissive or weak-copyleft licence. Optional ones (CuPy, trame) must be truly optional: the app starts and works without them and says plainly what is missing. Add them to `environment.yml`, `pyproject.toml` and the installers, and record the licence in the README's dependency list. Check each licence in Phase 0.
- **Plain language** in labels, tooltips (`help_texts.py`), messages and the change log, matching the existing style.
- **CLAUDE.md:** if the repository has one on this machine, update it yourself at the end of each phase (layout, conventions, pitfalls). Do not replace it wholesale.
- **Version:** bump it (`tomoreveal/common.py`, README "This is version …", `CHANGELOG.md`) only in the release phases (14 and 19).

---

## The requests

### From the user (R1–R25)

| # | What the user asked | Phase |
|---|---|---|
| R1 | Rotate / spin an object around X, Y and Z ("azimuth rotation for close-ups, and on other axes") | 8 |
| R2 | Cut an object and rotate only that piece, around X, Y or Z | 9 |
| R3 | Cut the whole segmentation as in Dragonfly, so it looks like it is revealed through the slices (user can send an example) | 10 |
| R4 | Fly the camera | 8 |
| R5 | Camera moves "roll", "turn" and "rock" | 8 |
| R6 | Surface and mesh styles for segmentations, as in ChimeraX | 11 |
| R7 | Import PDB, EMDB or other density models into the movie | 13 |
| R8 | Adding and editing camera path points is still bad | 8 |
| R9 | Lock a part of the scene so it can't be edited, with a toggle | 6 |
| R10 | Bug: flat sheets (flat membranes) show only in some parts, or in the wrong part | 1 |
| R11 | A zoomed-out slice that is also cropped | 10 |
| R12 | Arrows (and shapes) with solid fills | 12 |
| R13 | More text options: font, size, bold, italic, etc. | 12 |
| R14 | Choose the rotation axis for camera movement | 8 |
| R15 | Put the legend in other places / different places | 5 |
| R16 | Bug: hiding a structure leaves an empty row in the legend; let me reorder the legend | 1 + 5 |
| R17 | Change the order of the structures, which also changes the legend order | 5 |
| R18 | Split anything, not just the main parts: cut at any point of the movie | 7 |
| R19 | Making flat membranes takes too long and crashes the app | 3 |
| R20 | When something is shown and then removed, the transition looks bad | 1 |
| R21 | Remove structures (classes) completely | 5 |
| R22 | Cut (clip) only some structures | 10 |
| R23 | Reveal the inside (cut things open) | 10 |
| R24 | Bug: with the playhead in one part, a full movie gets that part's shadows all over | 1 |
| R25 | Make part of a movie here, export it, import it into another TomoReveal and continue editing | 14 |

### From the improvement plan (R26–R35)

| # | Idea | Learned from | Phase |
|---|---|---|---|
| R26 | Quick speed fixes: no tomogram copy when reading MRC, faster normals, VTK threads, a test that fits in 7 GB | — | 2 |
| R27 | Re-render only the parts of a movie that changed | a video editor's render cache | 15 |
| R28 | Render a saved project from the command line, split across processes; a render queue | a 3D app's "placeholders" render farm | 16 |
| R29 | A methods paragraph and a settings file next to every movie | command logs and Python traces in viewers | 17 |
| R30 | Slice averaging (slice thickness) | a tomography slicer | 10 |
| R31 | Export an interactive 3D web page (HTML) and a 3D model (GLB) | PyVista's HTML export | 18 |
| R32 | Colour by a measurement (size, class, score, distance to a membrane) with a colour key | a molecular viewer's colour by attribute | 11 |
| R33 | Slices at any angle | a tomography slicer | 10 |
| R34 | Volume rendering for dense features | several 3D apps | 11 |
| R35 | Catch slowdowns before release: timed benchmark jobs | napari's benchmarks (asv) | 0 + every release |

### From "a smoother window" (R36–R43)

| # | Proposal | Fixes | Phase |
|---|---|---|---|
| R36 | Rough picture while moving, full picture when you stop | lag during camera drags, scrubbing, sliders | 4 |
| R37 | Draw only the newest request | picture trailing behind the mouse | 4 |
| R38 | Simpler surfaces while moving | slow drags on large segmentations | 4 |
| R39 | Keep drawn frames for the timeline | re-scrubbing the same stretch | 4 |
| R40 | Picture effects off the main thread or on the GPU | Soft / Glass looks freezing the window | 4 |
| R41 | No window freeze during long jobs | waiting on surfaces, binning, loading | 3 |
| R42 | Real-time 3D view while dragging (optional, only if still slow) | turning / zooming below 60 fps | 4.7 |
| R43 | Faster final render: GPU encoding, GPU rendering without a window, faster surface filters, draw and encode at the same time | long movie renders | 16 |

---

## What the 3.6.2 code already does, and where the bugs and slow spots probably are

Read from commit `e86c41d`, plus the measurements in the two speed documents. These are **leads to check, not facts**: Phase 1 confirms each bug with a failing test before fixing it, and the speed phases measure before changing anything.

### Bugs and requests

- **R10 (flat sheets in the wrong parts).** `render.Renderer._use_surfaces(spec, level)` uses a part's own "Smoother membranes" level (`part["look"]["soften"]`, levels 0–3 in `frame_passes.PART_LOOK`) for every structure ticked "Treat as membrane" whose level differs from `ds.param(kk, "soften")`. A structure set to "flat sheet" has `soften == volumes.FLAT` (4), so **every part with its own smoothing replaces the flat sheet with an ordinary smoothed surface**. Also, `volumes.Dataset.comp_mesh` builds the **single objects in a close-up** with `flat` on that one connected piece. It is called synchronously from `Renderer._comp_actor` during drawing, so close-ups show a different (or missing) sheet and can freeze the window.
- **R19 (slow, crashes).** `flat_membrane.flat_surface` runs in the window's Python worker threads. It computes a Hessian field per piece over the piece's whole bounding box (a big membrane's box can be most of the tomogram), then runs VTK filters (`clean`, `smooth_taubin`, `decimate_pro`, `compute_normals`) in that thread while the main thread draws. Likely crash causes: running out of memory on large or full-size data, or VTK work off the main thread. The `comp_mesh` path above repeats the work on the main thread.
- **R24 (shadows over the whole movie).** The preview and the movie share **one** `Renderer` (`Studio.ren`; `render_movie(self.ren, …)`). Several caches are keyed by Python `id()` of arrays: `act._ao_key = (id(mesh), colour, id(f))` in `picture_looks._apply_baked_shadows`, `BakedShadows._factor` keyed by `id(mesh)`, and `_shadow_key` / `_shadow_src` for slice shadows. Python reuses an `id()` once an object is freed, and `BakedShadows` frees old factor arrays when its last 3 shadow sets roll over. So a stale shadow colouring from the part last shown in the preview can be kept for other parts. Other leftover renderer state from the preview frame is also possible.
- **R16 (legend gaps).** In `Renderer.annotate`, the 3.6 "steady legend" (`legend.fixed`, on for new projects) keeps a row for every structure and only fades rows (alpha 0 when hidden in the part), so hidden structures leave holes. Rows are always in `sorted(self.actors)` order (structure number). There is no user order.
- **R20 (show/hide transitions).** Hiding a structure per part fades its opacity over 0.5 s (`HIDE_FADE` in `storyboard`). But (a) baked soft shadows count only actors that are visible, so the shadows of the neighbours **jump** when the fading structure's visibility changes; (b) depth peeling switches on or off the moment any structure becomes see-through, which can change the whole picture in one frame; (c) outlines come from the depth buffer, so they pop rather than fade. Possibly also the legend jump (R16).
- **R18.** `edits.split_part` refuses anything but slide and hold parts.
- **R9.** `part["locked"]` only locks the part's **view** (`gui.locked_part`, `gui_movie`).
- **R1 / R14.** Overviews can rock or spin around X, Y, Z or the screen's vertical (`part["spin_axis"]`, `storyboard.axis_turn_poses`, `_turn` with any vector). Close-ups (`storyboard` focus branch, `animations.closeup_animation`) only orbit or rock around Z (azimuth).
- **R22.** There is one clip box (`spec["clip"]`, `storyboard.clip_box`). It is applied to the slice and every actor through the same shared planes (`Renderer.cplanes`, 5 planes, plus `Renderer.plane` for the reveal cut): 6 planes per mapper, the most OpenGL mappers support.
- **R12.** Arrows are already drawn as one filled shape (`annotations._solid_arrow`). Drawn shapes (`ellipse`, `rect`, `curve`, `freehand`, `line`) are strokes only, with no fill.
- **R13.** Fonts come from `render.get_font(px, bold)`: DejaVuSans or Arial, regular or bold only. There is no font family, italic, underline or mixed styles.
- **R33 / R11.** Slice drawing, the 2D view, segmentation fill and the scale bar all assume Z slices. Slices along X, Y or any angle (Phase 10) touch all of them.
- **Camera model:** `docs/dev/camera-and-transforms.md` (written for 3.6) lists every place that makes or projects a pose. `camera.pose_camera` is the one writer of the VTK camera. Keep it that way.

### Speed

- **Reading MRC (R26).** `volumes.load_volume` does `a = np.array(m.data)`, which copies the whole tomogram: 2.11 GB peak for a 1.06 GB file instead of 1.07 GB. On Windows the copy-free version must not leave the file locked.
- **Surface normals (R26).** Skipping the consistent-normals pass in `volumes.surface` measured 1.42 s → 0.20 s with the same result in tests. It must be checked against the golden frames.
- **VTK threads (R26).** pip wheels of VTK run their filters on one core by default (`VTK_SMP_BACKEND_IN_USE`). Check what the conda-forge VTK uses.
- **Test memory (R26).** `test_match_cropped_at_import` needs more than 6 GB because `match_template` pads the volume.
- **Preview frame times (R36–R40)**, from the 3.5 measurements: software rendering, demo data, 1920 × 1080. Classic look 0.07 s, Soft 0.22 s, Glass membranes 0.28 s. Most of the extra cost of Soft is the object-id pass for outlines plus NumPy picture work on the main thread (about 0.15 s per HD frame). The window already draws the 3D picture on the GPU. None of the window gains have been measured on real data yet.
- **The window's picture.** The preview is drawn off-screen, read back as an image and shown. Overlays, path markers and drawing tools work on that 2D picture. Playback already drops to half size when slow. A decimated copy of large surfaces exists for outlines (1.25 M triangles). Surfaces are built in the background (`_surf_worker`), but some long steps may still block the window.
- **Movie rendering (R27, R28).** Any edit starts the movie again from frame 1, because `encode.py` fingerprints all settings at once (`settings_hash`) and cuts the movie into chunks of `CHUNK_FRAMES = 300` frames. `movie.py` already builds a `state_key` for each frame. The command line only makes simple movies from data files; it can't render a saved project.

---

## Phase 0: survey, baseline and questions

**0.1 Survey.** Read the modules named in this plan and `docs/dev/camera-and-transforms.md`. Write `docs/dev/plan-3.7-survey.md`: for each request (R1–R43), the functions you will change, and any name in this plan that does not match the code. Also list which long steps still block the window (R41): surfaces, changing soften or detail, flat membranes, binning, loading, Explore.

**0.2 Baseline.**
1. Run the full test suite and note the time and the peak memory.
2. Record a short reference movie of the demo data (`tomoreveal demo`), so later phases can be compared by eye.
3. Run `tomoreveal --diagnose` and Help ▸ Performance, and note the time of each step of one preview frame in each look (Classic, Soft, Glass).
4. **Benchmarks (R35).** Add a few timed jobs with airspeed velocity (`asv`, a development tool only, not an app dependency) in `benchmarks/`: load the demo data, build surfaces, draw one preview frame in each look, a 60-frame movie, a flat sheet. Run them once now as the baseline. They are run again before each release (Phases 14 and 19) on the same computer and compared.
5. Check the licences of every new dependency named in this plan (gemmi, CuPy, trame-vtk, trame-pyvista, nest_asyncio2, asv, imageio-ffmpeg) and write them in the survey file.

**0.3 Ask the user these questions** in one message, numbered, and keep the answers in `docs/dev/plan-3.7-answers.md`. Where the user doesn't answer, use the default given.

*Requests*

1. **(R3)** Please send the Dragonfly example (a screen recording or pictures). What should move: a cutting plane sweeping through the segmentation, the clip box walls closing or opening, or the segmentation appearing slice by slice behind the grey slice? Along Z only, or also X, Y or an angle? *Default: build all three, Z, X and Y, plus a free angle.*
2. **(R5)** By "roll", do you mean (a) a continuous turn, as in ChimeraX (the object keeps turning), or (b) tilting the picture around the viewing direction, as a plane banks? *Default: both, named **Spin** and **Bank**.*
3. **(R8)** What is still bad about adding and editing points: adding in the right place, dragging, depth (points going too far or too near), selecting, deleting, timing, or the path shape? Please describe one case. *Default: the whole set in Phase 8.4.*
4. **(R9)** What should a lock cover: a whole part of the timeline (all its settings, its arrows and text, its length), single items (an arrow, a text box, the legend), or both? *Default: both.*
5. **(R11)** "Zoomed-out slice but cropped": (a) the slice cut down to a rectangle you draw while the camera stays zoomed out (the rest hidden, dimmed or blurred), or (b) a zoomed-in inset (picture in picture) shown next to the zoomed-out view? *Default: (a), with (b) as an option.*
6. **(R20)** Which "shown and then removed" looks bad: the eye that hides a structure in one part, a close-up hiding the other structures, or something else? What goes wrong: a pop, shadows jumping, outlines flashing, or the legend jumping? *Default: fix all four.*
7. **(R24)** Which shadows spread: soft shadows in the creases, shadows on the slice, or shadows between structures (the real ones)? Which part was the playhead in? *Default: test all three.*
8. **(R25)** Is the exported part for the same tomogram (another project, or another computer) or for a different tomogram? Should a finished movie of another tomogram also be placeable on the timeline as a video clip? *Default: same-or-different, with a matching step; video clip as an optional extra (14.5).*
9. **(R7)** May TomoReveal download a structure by its ID (PDB, EMDB) from the internet, or only open files you already have? Do you have particle lists (positions from subtomogram averaging) to place copies with? *Default: files first; download by ID as an option that asks before connecting; particle lists as an optional extra (13.6).*
10. **(R2)** When one object is cut and turned, should it turn **in place** (everything else stays still), or **lift out** of the tomogram first and turn beside it? *Default: both (Phase 9).*

*The window (the open questions of "a smoother window")*

11. **(R36)** While you drag, is a rough Classic-look picture fine, or should the rough picture keep the outlines? How long should the window wait after you stop before drawing the full picture? *Default: Classic look without outlines, full picture 150 ms after you stop; both can be changed in Preferences.*
12. **(R40)** May TomoReveal use CuPy (NVIDIA graphics cards only) as an optional speed-up for picture effects? *Default: no. Move the effects to a background thread with NumPy first; add CuPy later only if the numbers show it is still needed.*
13. **(R42)** A live 3D view while dragging is the smoothest, but it is the most work, because the arrows, path points and drawing tools all work on the 2D picture today. Should it be built? *Default: only if the window still feels slow after Phase 4.1–4.6.*
14. Which actions feel slow to you on a real session: turning the view, scrubbing, changing a setting, opening a session, Explore, playback? Please send the output of `tomoreveal --diagnose` from that computer. *Default: measure all of them on the demo data and on the largest session you can share.*

*Releases and rendering*

15. Release 3.7.0 after Phase 14 and 3.8.0 after Phase 19 (as planned), or one big release at the end? *Default: two releases.*
16. **(R28)** Will you render on Spartan (a Slurm cluster)? Does it have graphics cards (for rendering without a window on the GPU, EGL), or CPUs only (OSMesa)? *Default: write the Slurm example for CPUs, with EGL as an option.*
17. **(R31)** Should the web page export be built (it needs extra packages, made an optional install)? Which journal or site will you share it on? *Default: build it, as an optional install.*

**Acceptance:** survey file, answers file, the benchmark baseline, tests green. No changes to the app's code in Phase 0 (the benchmark jobs are not app code).

---

## Phase 1: bug fixes (R10, R16 gaps, R20, R24)

Each fix: first a failing test that shows the bug, then the fix, then a passing test.

### 1.1 Shadows from one part spread over the movie (R24)

1. **Reproduce in a test** (`tests/test_render_state_37.py`): on the demo data, make two parts with different effects (A: soft shadows strong, with one structure hidden in that part; B: shadows "none", all shown). Draw a preview frame of part A, then render the full movie with the same renderer; render the same movie with a fresh renderer. Frames must match (same tolerance as the golden frame tests). Repeat for slice shadows and real shadows (skip real shadows where the self-test says they are unavailable).
2. **Fix the causes found.** At least:
   - Replace `id()`-based cache keys in `picture_looks._apply_baked_shadows`, `look.BakedShadows` and the slice-shadow cache with values that can't be reused: a counter stored on each mesh (`mesh.field_data["tr_version"]` or a dict keyed by a monotonically increasing token) and a version number per shadow set.
   - At the start of `render_movie` (and of each layer movie), reset per-frame renderer state: `_shadow_key`, `_shadow_src`, actors' `_ao_key` / `_ao_mesh`, `_soften_now`, the current surfaces (`_shown`), `_vig`, the light key, peeling state. Add `Renderer.reset_frame_state()` and call it from preview → movie and movie → preview switches.
3. **Acceptance:** the new tests pass; a movie made with the playhead anywhere equals a movie made after a fresh start.

These version tokens are also the keys Phase 4 (kept frames) and Phase 15 (render cache) build on, so make them a small shared helper.

### 1.2 Flat sheets only in some parts (R10)

1. **Tests** (`tests/test_flat_parts_37.py`): a membrane set to flat sheet must be drawn flat (check `field_data["thickness"]` on the shown mesh) in (a) a part with its own "Smoother membranes" level, (b) a close-up of the whole structure, (c) a close-up of single objects of it, (d) a part after a part with its own smoothing.
2. **Rule:** a structure set to flat sheet stays a flat sheet in every part. A part's own "Smoother membranes" applies only to membranes that are not flat. Add **"flat sheet"** to the per-part choices (`PART_LOOK["soften"]`), so a part can also ask for flat sheets on all its membranes (it uses each structure's own flat settings, or the defaults).
3. **Objects in focus:** do not rebuild a flat sheet per object. Cut the object's part out of the structure's flat sheet: keep the triangles within (thickness + 2 voxels) of the object's voxels (distance transform of the object mask, sampled at the vertices), and cache the result per (structure surface version, object). It must never run on the main thread during drawing. If it isn't ready, draw the object's normal surface and swap when ready, as `_use_surfaces` does with `surfaces_pending`.
4. **Acceptance:** tests pass; in the window, a flat membrane looks the same in the overview, in close-ups and in parts with their own smoothing.

### 1.3 Legend gaps (R16, first half)

1. When a structure is hidden **in a part** (eye) or **in the whole movie**, its legend row goes away and the rows below **close the gap**. In the steady legend (`fixed`), the remaining rows slide up smoothly over the same 0.5 s as the structure's fade, and the box shrinks smoothly. No jump.
2. Close-ups keep their 3.6 behaviour (the other rows fade to faint) unless those structures are **hidden** there; hidden ones also close the gap.
3. New legend setting **Empty rows: close the gap (default for new projects) / keep the place** (old projects: keep the place, so their movies don't change).
4. **Tests:** row layout of a legend with the middle row hidden in a part: no gap at the part's middle, smooth positions over the fade frames.

### 1.4 Showing and removing structures smoothly (R20)

Apply to every way a structure appears or goes: the per-part eye, close-ups that hide the others, the "Each structure: hidden" setting, removing a model (Phase 13), and objects going (Phase 9).

1. **Shadows:** while a structure fades, blend the baked soft shadows of the two sets (with and without it): `factor = (1 − w)·factor_without + w·factor_with`, where w is its opacity. Cache both sets; never switch in one frame.
2. **Outlines:** fade a structure's outline with its opacity (outline alpha × opacity) instead of drawing it fully until it vanishes.
3. **Depth peeling:** don't switch peeling on and off at the instant one structure becomes slightly see-through. Keep it on for the whole fade when peeling works on this graphics card, and turn it off only at a frame where nothing changes.
4. **Choice of how it goes** (per part, under the eye's settings and close-up "Other structures"): **fade** (default), **shrink / grow** (scale towards the object's centre), **sink into the slice** (a cutting plane moves through it), **pop** (as now, for people who want it).
5. **Tests:** brightness of a neighbouring structure changes by less than 3 levels between consecutive frames during a hide; no frame-to-frame jump in total picture brightness larger than at a cut.

**Phase 1 checklist for the user:** make a movie with the playhead in a close-up and check the other parts' shadows; check a flat membrane in every part; hide a structure in one part and look at the legend and the shadows near it.

---

## Phase 2: quick speed fixes (R26, about 1 day)

Small changes that make everything after them faster to test. Each one is its own commit, measured before and after.

| # | Task | Files | Done when |
|---|---|---|---|
| 2.1 | Read MRC files without copying the whole tomogram (memory-map, or read into one array, instead of `np.array(m.data)`) | `volumes.py` (`load_volume`) | Peak memory for loading is about the file size; on Windows the file is not left locked (test: open, then rename the file) |
| 2.2 | Skip the consistent-normals pass when making surfaces | `volumes.py` (`surface`) | Golden frames unchanged; the surface step is faster. If the golden frames change, keep the pass and write down why in `performance.md` |
| 2.3 | Turn on VTK's threads (`VTK_SMP_BACKEND_IN_USE`, for example STDThread or TBB) at start-up, if the installed VTK runs on one core | app start-up | Help ▸ Performance and `--diagnose` show the backend in use and the number of threads |
| 2.4 | Make `test_match_cropped_at_import` fit in memory (`match_template` pads the volume) | `matching.py` or the test | The full test suite runs on a 7 GB CI runner |

**Phase 2 checklist:** open your largest session and note the memory and the time to open it, compared with 3.6.2.

---

## Phase 3: long jobs without freezing; flat membranes fast and crash-free (R19, R41)

### 3.1 Flat membranes in their own process (R19)

1. **Measure first.** Add `tomoreveal flat-bench <files> --structure NAME` (hidden command): time and peak memory of each step (pieces, Hessian field, fine-grid surface, smoothing, decimation, normals) on the user's data. Put the numbers in `docs/dev/performance.md`.
2. **Separate process.** Make flat sheets in a child process (`concurrent.futures.ProcessPoolExecutor` with the `spawn` context; one worker by default, two if the computer has 32 GB or more). Pass the mask by a temporary `.npy` file in TomoReveal's own folder (memory-mapped), never next to the data. Return vertices and faces as arrays; build the PyVista mesh on the main side. If the child dies (out of memory, segfault), the window stays alive and says: *"The flat sheet for 'membrane' could not be made (the computer ran out of memory). Try Size: half, or Fill gaps: small."*
3. **Before starting**, estimate the memory from the piece sizes. If it is more than 60% of free memory, ask: *Make it at half size / Make it anyway / Cancel*.
4. **Less work:**
   - Work in `float32` everywhere (Hessian, Gaussian derivatives).
   - Compute the field only in a band around the membrane (the closed mask dilated by thickness + 3σ), tile by tile with a halo of 3σ, not over the whole bounding box.
   - Skip the fine grid outside that band.
   - Pieces in parallel in the child process when memory allows.
   - Decimate before Taubin smoothing where the triangle count is large.
5. **Progress and cancel:** "flat sheet: piece 3 of 12", a Cancel button. Cancelling kills the child process at once.
6. **Cache:** keep using `surface_cache` (bump `surface_cache.VERSION` if the result changes).

### 3.2 Every long job in the background (R41)

1. Take the list of blocking steps from the Phase 0 survey (building surfaces, changing soften or detail, binning, loading big sessions, Explore). Move each one to a worker thread (numpy, scipy) or to the child process of 3.1 (anything that can use many GB), with the same progress bar and Cancel.
2. While a job runs, the old picture stays on screen and stays usable: you can turn the view, scrub and edit other parts. A part that needs the new surfaces shows the old ones (or a "making surfaces…" note) until they are ready, as `surfaces_pending` already does.
3. Only one job of each kind at a time; a newer request for the same thing replaces the older one (for example dragging the soften slider three times makes one surface, not three).
4. **Test:** a fake slow job (sleeps in the worker) never blocks the Qt event loop for more than 100 ms (a timer in the test checks it).

**Acceptance:** on the user's largest session the flat sheet is made without the window freezing, at least 2× faster than 3.6.2 (or the reason why not is in `performance.md`); a forced out-of-memory in the child (test: a tiny memory limit with `resource.setrlimit` on Linux) leaves the window working; no step from the survey list freezes the window.

---

## Phase 4: a smoother window (R36–R40, R42)

The window feels slow mainly because every small action (dragging the camera, scrubbing the timeline, moving a slider) draws a full-quality frame. Draw a rough picture while the user is moving and the full picture once they stop. **Only the preview changes; movies and golden frames are untouched.**

Start by measuring (from Phase 0.2 and question 14): the time of a preview frame in each look while dragging, scrubbing and moving a slider, and how far the picture trails behind the mouse. Do 4.1 and 4.2 together; then 4.3 and 4.4 as the numbers show; then 4.5. 4.7 only if needed.

### 4.1 Rough picture while moving, full picture when you stop (R36)

1. While the mouse button is held (camera drag, overlay drag, timeline scrub, slider drag), draw the **draft**: the Classic look with no anti-aliasing, possibly at half size (about 0.07 s instead of 0.2–0.3 s). Reuse the half-size code that playback already has.
2. About 150 ms after the user stops (Preferences ▸ **Full picture after: 150 ms**), draw the full look once.
3. Preferences ▸ **While moving: rough picture (default) / rough picture with outlines / full picture** (answer to question 11).
4. **Test:** a still preview after the pause equals the full preview frame pixel for pixel; a movie render never uses the draft.

### 4.2 Draw only the newest request (R37)

The mouse sends about 30 moves a second; at 0.2 s a frame, requests queue up and the picture lags behind. Keep **one** pending request: a newer one replaces the older one, so the picture always shows where the mouse is now. **Test:** feed 30 requests while a slow frame draws; only the first and the last are drawn.

### 4.3 Simpler surfaces while moving (R38)

Large segmentations can have millions of triangles. While moving, draw a decimated copy (one already exists for outlines at 1.25 M triangles; reuse it) and switch back when the mouse stops. VTK's level-of-detail actors can do the switch, or swap the mapper's input directly. The decimated copy is made in the background (Phase 3.2) and cached with the surface.

### 4.4 Keep drawn frames for the timeline (R39)

Keep the last few hundred preview frames in memory, keyed by frame number and the frame's `state_key` plus the version tokens of 1.1 (never `id()`). Going back over a stretch just watched is then instant. Cap the memory (Preferences ▸ **Frames kept: 500 MB**) and drop the oldest first. Any edit that changes a frame's key makes that frame redraw. **Test:** change one part's look; frames of other parts are still reused, frames of that part are drawn again.

### 4.5 Picture effects off the main thread (R40)

VTK drawing must stay on the main thread, but the NumPy work after it (outlines, background blur, vignette, depth fade in `picture_looks.py`) does not. Move it to a background thread so the window keeps answering while it runs. **Pixel output must match today's exactly**, so the golden tests pass. Only if the numbers after this still show these effects as the slow step, and the user said yes to question 12, add an optional CuPy path (NVIDIA only) with NumPy as the fallback and the same pixels within the golden-test tolerance.

### 4.6 Measure again

Repeat the Phase 4 measurements and write them in `performance.md`, before and after, per action.

### 4.7 Real-time 3D view while dragging (R42, optional)

Only if the window still feels slow after 4.1–4.6 and the user said yes to question 13. Embed a live VTK view (`QVTKRenderWindowInteractor`) that turns and zooms at full GPU speed while dragging, then switches to the exact rendered picture when the user stops. The overlays, path markers and drawing tools work on the 2D picture today: they must either be hidden while the live view is shown, or drawn on top of it. Plan this step separately in `docs/dev/` before writing code.

**Phase 4 checklist:** turn the view in the Soft look on your largest session; scrub back and forth over a part you just watched; drag the soften slider.

---

## Phase 5: structure order, legend places, removing structures (R15, R16 order, R17, R21)

### 5.1 One order for the structures (R17)

1. New `spec["order"]`: a list of structure keys. Missing: today's order (structure number). New keys go at the end.
2. Structures panel: drag rows to reorder (Qt `InternalMove`), plus right-click ▸ **Move to top / Move to bottom**, and a small **Sort** menu: by name, by size (voxels), by the order in the file (Dragonfly), as now.
3. Everything that lists structures uses this order: the legend, menus, close-up lists and the "Outline these" lists. Add `parts.structure_order(spec, ds)` and use it everywhere `sorted(self.actors)` or the class number order is used for display. **Drawing order and ids don't change.**
4. One undo step per reorder.

### 5.2 Legend order and places (R15, R16)

1. **Legend order:** by default the legend follows the structures' order. Legend settings ▸ **Order: as the Structures panel / my own order**, with a small list where rows can be dragged and ticked on or off (a structure can be left out of the legend without hiding it).
2. **Per-part place:** each part can override the legend's position, anchor, size and columns (`part["overlays"]["legend"]` today holds show/hide only; extend it with `x`, `y`, `anchor`, `size`, `columns`). Moving the legend on the preview while **"Changes apply to: this part / the whole movie"** is on "this part" stores the override. When the place changes between parts, the legend glides over the transition (or cuts at a cut).
3. **Quick places:** a menu with the 9 anchors, plus **outside the picture** (left or right strip: the 3D picture is drawn narrower and the legend sits in the strip).
4. **Labels on the structures** (optional legend style): instead of a box, each structure's name next to it with a thin leader line, placed automatically so labels don't overlap (reuse the callout layout of `annotations`). Pinned in 3D, so they follow the camera.
5. **Tests:** order respected; a per-part legend place draws there and only there; old projects draw as before.

### 5.3 Remove a structure completely (R21)

1. Structures panel ▸ right-click ▸ **Remove from this project…** (also several selected). It goes from the panel, the legend, the menus and every part. No surface is made for it and it does not count for shadows or framing.
2. Stored as `spec["removed"] = [keys]`; the files are never changed. A **Removed (3)** row at the bottom of the panel lists them, with **Bring back**.
3. What used it:
   - Close-ups whose only target was removed stay in the timeline, marked "nothing to show", and are skipped, as for unloaded structures today.
   - Arrows pinned to it become pinned to their 3D spot.
   - Camera paths that follow it keep their worked-out line.
   - The removal dialog lists these before you confirm.
4. One undo step. **Tests:** removing and bringing back gives the same movie; removed structures never get a surface.

---

## Phase 6: locking (R9)

1. **Lock a part:** a padlock on each part's bar on the timeline and in its Movie tab heading (`part["lock"] = True`, new key; the old `part["locked"]` stays "view locked" and a locked part implies a locked view). A locked part's settings are greyed out. On the timeline it can't be moved, trimmed, split or deleted, and its arrows and text can't be edited. Moving the playhead through it and playing it work as usual.
2. **Lock an item:** arrows, text boxes, drawn shapes, the legend, the scale bar, captions and the title get **Lock** in their right-click menu (`a["lock"] = True` / `overlays[name]["lock"] = True`). A locked item can't be dragged or changed but can be selected (a small padlock shows on it in the preview, never in the movie).
3. **Lock everything:** Edit ▸ **Lock all parts** / **Unlock all**.
4. **One guard:** add `edits.ensure_editable(spec, part_id=None, item_id=None)`, raising `UserError("Part 3 is locked. Click its padlock to change it.")`. Call it in every edit function in `edits.py` and in every GUI setter (`MovieEditor.set`, timeline drags, the annotation editor, the overlay drags, click modes). A test walks all edit functions with a locked part and expects each to refuse.
5. Locking and unlocking are undo steps; undo of an older edit that would change a locked part is skipped with a note, as view-undo already does.
6. **Acceptance:** with a part locked, nothing in the window can change it, and the movie is unchanged.

---

## Phase 7: split anything, anywhere (R18)

1. **Model.** Every part can play a stretch of its own motion: `part["span"] = [a, b]`, fractions (0–1) of the original part's main phase time. Missing means `[0, 1]`. Everything that is a function of the part's progress u (slide position, spin angle, rock, close-up animations, wiggle, push-in, path progress, card fades, the tomogram fade, look blends) reads the global time `t_parent = a + (b − a)·t_local` and applies **the original part's easing to t_parent**. A split part then plays exactly the same frames as before the split.
2. **Split** (`edits.split_part`) works for slides, holds, overviews, close-ups, camera paths and cards. The two halves are joined by a cut with no transition, no pause between them, and the arrows and text carried over (the existing `_split_annotations`). Store `split_from` (the original id) so the halves can be joined again: right-click ▸ **Join with the next part** when they come from the same part and still fit together.
3. **Where you can't split:** inside a transition. The playhead snaps to the nearest end of the transition, with a note.
4. **Tools:** **S** or Ctrl+B splits at the playhead. A **razor** tool on the timeline (B) splits where you click, like a video editor. **Split all lanes** (Shift+S) also cuts arrow and text bars at the playhead into two items.
5. **Arrow/text bars** can also be split alone (right-click their bar ▸ Split here).
6. **Tests:**
   - For every part type: rendering before and after a split gives identical frames (golden-style comparison on the demo data).
   - Splitting twice and joining gives the original part.
   - Undo restores the original.
   - Old projects have no `span` and play as before.

---

## Phase 8: camera moves, rotation axes, flying, points (R1, R4, R5, R8, R14)

### 8.1 One way to describe a turn

New module `tomoreveal/moves.py` with one function used by overviews **and** close-ups:

```
turn_poses(fr, base_pose, move, us, lo, hi) -> [pose]
move = {"kind": "turn" | "spin" | "rock" | "wobble" | "bank" | "none",
        "axis": "z" | "x" | "y" | "screen_up" | "screen_side" | "view" | "object" | [x, y, z],
        "centre": "shown" | "object" | "volume" | [x, y, z],
        "angle": degrees (turn: total; rock / wobble: amplitude; bank: tilt),
        "turns": number of full turns (spin), "cycles": number (rock, wobble),
        "ease_start": ..., "ease_end": ..., "steady_size": bool}
```

- **Turn:** turn by an angle (for example 90°) and stop.
- **Spin:** keep turning (the "roll" of molecular viewers), any number of turns.
- **Rock:** back and forth.
- **Wobble:** the axis circles slowly, like a coin settling.
- **Bank:** the picture tilts around the viewing direction (the aircraft roll), then comes back.
- **Axes:** the volume's Z (as today, the azimuth), X, Y; the screen's up-down line or side-to-side line; the viewing direction; the **object's own long axis** (`ds.main_axis`); or a custom direction (typed, or two clicks on the picture).
- **Centre:** the middle of what is shown, the object, the whole volume, or a clicked point.

Build it on `storyboard._turn` (it already rotates around any vector) and `axis_turn_poses` (one distance for all angles). Old keys (`motion`, `spin_axis`, `angle`) are read as a `move` when `move` is missing, so old projects play as before. **Tests:** `test_golden_motion` unchanged; each kind ends where it should (turn ends at the angle, rock and spin end where they began).

### 8.2 Close-ups turn around any axis (R1, R14)

Close-ups get the same Camera movement choices as overviews (orbit = spin around Z), with **Axis** and **Centre**. Keep "Keep zoom steady" working for every axis (fit over all angles reached, as `animations.steady_framing` does for Z). Wiggle stays as it is.

### 8.3 Fly the camera (R4)

1. **Fly mode** in the preview (button **Fly**, or F2):
   - W/A/S/D or the arrow keys move.
   - Q/E move down and up.
   - The mouse looks around while the right button is held.
   - The wheel sets the speed.
   - Shift moves faster.
   - Esc leaves.

   Fly mode uses the draft picture of Phase 4.1 while moving.
2. **Record a flight:** while flying, **● Record** stores the camera 30 times a second. On stop it becomes a **camera path** part (type `path`, source kind `"flight"`), smoothed with the existing steadiness (`paths.steady_rail`, `gaussian_in_time`) so hand shake disappears, with the recorded timing. Its points can then be edited as a path through points.
3. **Fly-through** preset for paths: a straight or curved flight from outside into the volume, through a gap between structures, with an option **Fade structures that the camera passes through** (opacity follows the distance to the camera).

### 8.4 Better points editing (R8; refine after the user's answer to question 3)

1. **Add from the view:** navigate to a nice view, then **+ Point from this view** (or P). This is the main way to add points, like keyframes in a video editor. **Update point from this view** (U) replaces the selected point.
2. **Insert where you click on the path line** (between two points), not only after the selected one.
3. **Dragging:**
   - Dragging moves the point in the plane facing the camera, without jumping in depth.
   - Hold X, Y or Z while dragging to move along that axis only.
   - Alt moves it in depth (towards or away from the camera).
   - A small 3-arrow handle on the selected point lets you drag along each axis.
4. **Snap** (toggle): new or dragged points sit on the surface under the mouse, at a set distance from it.
5. **Select several** points (Ctrl+click, box select) to move, delete or set their speed together. Delete and Backspace delete.
6. **A points table** with typed x, y, z (voxels or nm), look-at, zoom, field of view, time to the next point (seconds) and "stop here". Typing changes the path live.
7. **Thumbnails:** hovering a point shows a small picture of the view from it (drawn in the background with the draft look, cached).
8. **Reverse**, **Even out speeds**, **Smooth the path** (more or less) buttons.
9. Each drag or edit is one undo step; the path is redrawn while dragging at a reduced size so it never lags.
10. **Tests:** inserting on a segment gives the right index; axis-constrained drags change one coordinate only; the table round-trips.

### 8.5 Rotation axis everywhere (R14)

The overview, close-up, object turns (Phase 9) and model turns (Phase 13) all use the same Axis and Centre controls from 8.1, with **View ▸ Show rotation axis** (3.6) drawing whichever axis the selected part uses.

**Phase 8 checklist:** a close-up spinning around X; a 90° turn around Y that stops; a recorded flight that comes out smooth; adding a point from the view and dragging it along Z only.

---

## Phase 9: turning and cutting single objects (R1, R2)

1. **Object turn** (a part setting in close-ups, overviews and holds: **Move an object**): one or more structures or objects (picked as for close-ups) turn while everything else stays still. Use the 8.1 move kinds and axes; the centre is the object's centre by default. Implement with the actor's user transform (`vtkActor.SetUserMatrix`) for the structure or the object's own actor (`_comp_actor`). The object is drawn without its place in the structure's surface (the "rest" mesh, as see-through close-ups already do), so it isn't seen twice.
2. **Lift out:** the object rises out of the tomogram (along the view's up or the slice normal, by a distance you choose), turns, and optionally goes back. Optional shadow on the slice below it (reuse slice shadows).
3. **Cut and turn (R2):** an object can be cut by a box or plane **attached to the object**, so the cut piece turns with its cut face showing. Use CPU clipping (`clip_closed_surface`, as close-up cross-sections already do), cached per (object, cut), made in the background (Phase 3.2), with a cap on the cut face (Phase 10.4).
4. **Arrows pinned to a turning object** follow it: transform the anchor by the same matrix each frame.
5. **Explode** (idea offered after 3.4): several structures move apart from the centre and back.
6. **Tests:** the poses of the rest of the scene are unchanged during an object turn; anchors follow; the cut is closed.

---

## Phase 10: slices, cutting and revealing (R3, R11, R22, R23, R30, R33)

### 10.1 Cuts as objects (R22)

1. New `spec["cuts"]`: a list of cuts, each `{"id", "name", "shape": "box" | "plane" | "slab" | "wedge", "box": {"x", "y", "z"}, "plane": {"point", "normal"}, "width", "applies_to": "all" | [structure keys], "keep": "inside" | "outside", "cap": "none" | "pale" | "solid", "show_frame": bool}`.
2. The existing clip box becomes the implicit first cut ("the whole tomogram", applies to everything including the slice), so old projects are unchanged.
3. **Cut only some structures:** for example cut the outer membrane open and keep the proteins inside whole.
4. **Implementation:** give each actor's mapper its own clipping planes (not the shared `Renderer.cplanes`), built from the cuts that apply to it. Keep at most 6 planes per mapper (the OpenGL limit). When more are needed, cut the surface on the CPU for still cuts (cached), and say in the part settings when a moving cut has to drop to a simpler shape. Silhouette and outline actors get the same planes (3.4 rule).
5. **Cuts panel** (in the Look tab or the right-side panel): add, name, tick which structures each cut applies to, show its frame in the preview, drag its faces on the picture, typed numbers as the clip box has.
6. **Per part:** each part chooses which cuts are on (`part["cuts"] = {"on": [ids]}`) and can animate a cut from a start to an end position (10.2).

### 10.2 Reveals through the segmentation, slices along any axis (R3, R33)

Refine with the user's example (question 1). Build these as part settings on slides and a new preset **+ Add part ▸ Reveal ▸ …**:

1. **Reveal along X, Y or Z:** today's slide reveal works along Z. Add `part["axis"] = "x" | "y" | "z"`: the grey slice is then an XZ or YZ section (take `ds.tomo[:, j, :]` / `[:, :, i]` as the texture), and the cut that keeps "what lies above" follows that axis. Slice numbers in the label follow the axis ("x 120/708").
2. **Reveal along any angle (R33):** a plane at any angle sweeps through the volume. The slice is resampled on that plane (`scipy.ndimage.map_coordinates`, cached per frame position, in a worker during preview). Set the angle by typing, or by dragging the plane's normal handle in the preview.
3. **Moving cut walls:** any cut can move from a start to an end position over the part (box walls opening or closing, a plane sweeping, a slab moving), with easing.
4. **Revealed behind the slice:** structures appear only on the far side of the moving slice (as now) **or** only up to it, so the segmentation builds up slice by slice behind the grey slice.
5. **The rest of the app and other axes:** the 2D view, the segmentation fill and the scale bar assume Z slices today. In this phase, slices along X, Y and any angle are shown **in the 3D movie and preview only**; the 2D view stays on Z and says so. A full 2D slicer at any angle is a later item (section 20).

### 10.3 Reveal the inside (R23)

1. **Cut open:** **+ Add part ▸ Close-up ▸ Cut it open**: a wedge (a quarter or an eighth cut away, angle adjustable) or a plane cut applied only to the chosen structure (for example the outer membrane of a cell or an organelle). The cut opens over the part (the wedge angle grows from 0), and what is inside stays whole.
2. **Peel away:** the outer membrane fades or shrinks away, leaving the inside (offered after 3.4).
3. Combine with 1.4 fades and the close-up "Each structure" settings.

### 10.4 Caps on cut faces

1. **Pale inner face** (fast, also for moving cuts): back faces drawn in a lighter shade of the structure's colour (backface property; 3.5 already uses this idea).
2. **Solid cap** (still cuts): rebuild the cut mask and close it (3.5 measured about 5 s on a large segmentation, so do it in the background (Phase 3.2) and cache it; show the pale face until it is ready).

### 10.5 Zoomed-out slice, cropped (R11; refine with question 5)

1. Per part: **Slice crop**: draw a rectangle (or type it). The slice is drawn only inside it; outside it is **hidden**, **dimmed** (set opacity) or **blurred**, with an optional outline in any colour. The camera stays where it is. Store `part["slice_crop"] = {"x": [a, b], "y": [a, b], "outside": "hide" | "dim" | "blur", "dim": 0.3, "outline": colour or None}`.
2. Optional **inset:** a zoomed-in picture of the crop, drawn in a corner box with lines to the crop (rendered as a second view of the same frame and composited, like the layer movies). Drawn in the movie and in the labels layer.

### 10.6 Slice thickness (slice averaging, R30)

1. A **Slice thickness** setting (1, 3, 5, 7… slices; default 1 = as now) that shows the mean of the neighbouring slices, along the slice's own axis (10.2). For a slice at an angle, average along its normal.
2. It works in the 2D view, the preview and movies. Per movie, with a per-part override.
3. Stored in the project and the settings file (Phase 17), and written in the methods paragraph ("slices were averaged over 5 slices, 8.8 nm").
4. A tooltip warns that it blurs detail along the slice's axis, and that figure legends should state the thickness.
5. Numbers from a test: averaging 5 slices of a 1440 × 1024 tomogram took 32 ms (one slice: 13 ms) and cut noise 2.24-fold. Cache averaged slices like the other slice textures.
6. **Tests:** an averaged slice matches `numpy.mean` over the same slices; thickness 1 gives the same pixels as 3.6.2.

**Phase 10 checklist:** cut only the membrane and keep the proteins; a reveal along X; a box that opens over a part; a wedge cut that opens; a cropped slice in a zoomed-out view; a 5-slice average in the 2D view and in a movie.

---

## Phase 11: surface and mesh styles, colour by measurement (R6, R32, R34)

The user chose "no mesh" on 18 Nov 2026 and now asks for it, so add it. Per structure (Structures panel ▸ ⚙ ▸ Style) and per part:

1. **Mesh:** the surface's triangle edges only (wireframe), line width and colour.
2. **Mesh over surface:** a see-through surface with its mesh on top.
3. **Square mesh:** lines where the surface crosses evenly spaced planes along X, Y and Z (`vtkCutter` with a spacing in voxels or nm). This gives a clean grid look instead of triangles.
4. **Dots** (exists), **see-through** (exists), **glossy** (exists).
5. **Colour by (R6, R32):**
   - its own colour (as now);
   - height (Z);
   - distance to another structure (for example a membrane coloured where proteins touch it, within N nm);
   - curvature;
   - **a measurement of each object** (R32): size (volume, or diameter for vesicles), and, where the data has them, particle class or score. TomoReveal already finds separate objects. Each object gets one colour from its value.

   Each uses a colour ramp, with a **colour key** overlay (a colour bar with the measurement's name and units, for example "vesicle diameter (nm)"). The measurement used is stated in the key and in the methods paragraph (Phase 17).
6. **Tomogram as a volume (R34)** (optional, behind the GPU self-test): the cropped tomogram drawn as a see-through volume (VTK GPU ray cast) instead of a slice, with a contrast ramp, for dense features such as granules or gold. Raw tomograms look foggy this way, so offer a preset ramp that shows only the densest voxels. Off by default and disabled on software rendering; warn when the volume is larger than the graphics card's memory and offer Size: half.
7. Styles go into presets (`gui_presets`) and per-part looks (`PART_LOOK`).
8. **Tests:** each style renders on OSMesa; the outline and shadow rules still apply (mesh styles draw without baked shadows); colour by size gives the biggest object the top colour of the ramp.

---

## Phase 12: arrows, shapes and text (R12, R13)

### 12.1 Fills (R12)

1. Drawn ellipses and rectangles get **Fill**: none, or a colour (colour wheel) with its own opacity, plus the outline's colour and width separately.
2. New arrow shape **Block arrow**: a wide body with a big head, filled, with its own outline colour. Curved and freehand arrows can also be drawn as filled bodies (the stroke widened into a polygon).
3. **Arrowheads:** triangle (as now), open V, concave (swept back), round dot, bar; at the start, end or both; head size separate from line width.
4. Stored in `a["style"]`: `fill`, `fill_opacity`, `outline`, `outline_width`, `head`, `head_size`.

### 12.2 Text (R13)

1. **Fonts:** list the fonts installed on the computer, found once (in the background, Phase 3.2) and cached in TomoReveal's folder. Scan the usual folders:
   - Linux: `/usr/share/fonts`, `~/.local/share/fonts`, `~/.fonts`
   - macOS: `/System/Library/Fonts`, `/Library/Fonts`, `~/Library/Fonts`
   - Windows: `%WINDIR%\Fonts`, `%LOCALAPPDATA%\Microsoft\Windows\Fonts`

   Read each font's family and style with Pillow (`ImageFont.truetype(...).getname()`). Replace `render.get_font(px, bold)` with `fonts.get(family, px, bold, italic)`. If a project's font is missing on another computer, use DejaVu Sans and say so once. **Do not bundle fonts** except ones under the SIL Open Font Licence, if any are added at all.
2. **Options:**
   - family, size (points of the picture height, as today), bold, italic, underline, strike-through
   - colour, outline colour and width (text stroke), soft shadow
   - letter spacing, line spacing, alignment
   - box options (exist), padding, corner roundness
3. **Mixed styles in one text:** a simple markup typed in the text: `*italic*`, `**bold**`, `^super^`, `~sub~`. This is useful for species names such as *Selenomonas sputigena* and units such as nm^2^. A small toolbar above the text field (B, I, x², x₂) inserts it. Draw word by word with the right font for each run.
4. **Where:** text boxes, arrow labels, captions, the title, cards, the legend (its rows and title, so species names can be italic), the colour key (Phase 11) and the scale bar label.
5. **Markup only where wanted:** markup is on for items made in 3.7 and off for older items (a tick box turns it on), so an old text with a literal `*` never turns italic.
6. **Tests:** markup parses (unbalanced markers are drawn as typed); a missing font falls back without an error; old projects draw the same pixels (same default font).

---

## Phase 13: atomic models and density maps (R7)

1. **What can be opened:**
   - **Density maps:** `.mrc`, `.map`, `.ccp4` and `.map.gz` (mrcfile reads them; use the copy-free reading of Phase 2.1).
   - **Atomic models:** `.pdb`, `.cif` / `.mmcif`, read with **gemmi** (conda-forge; licence MPL-2.0, checked in Phase 0 and added to the README).
   - **Meshes:** `.obj`, `.stl`, `.ply`, `.vtk` (PyVista reads them), for example surfaces saved from ChimeraX.
   - These are added as **models**, never as tomograms or segmentations.
2. **By ID (optional, see question 9):** File ▸ **Get a structure by ID…**: a PDB ID or an EMDB ID. Show the address and ask before connecting the first time. Download over HTTPS with a timeout and cache the file in TomoReveal's folder (`models/`). Check the current download addresses of RCSB and EMDB at build time; don't hard-code them without a test. Store the source and ID in the project. Add the data's licence and credit line ("PDB 7K00", "EMD-1234") to the model's legend text and README notes.
3. **Size and place:** models are in Å; the tomogram has a voxel size (`overlays.voxel_size`, Å). Scale = model Å ÷ tomogram Å per voxel, also after Size: half/quarter. If the voxel size is unknown, ask for it (as for scale bars). Place a model by:
   - clicking a spot on a structure;
   - **Place on the surface:** the model's chosen axis follows the surface normal at that spot, for example a complex standing on a membrane;
   - dragging with a 3-axis handle;
   - typing position (voxels or nm) and rotation (X, Y, Z degrees).
4. **How it looks:**
   - **Atomic models:**
     - **molecular surface** (the default): Gaussian density of the atoms at a chosen resolution (for example 8 Å), computed with numpy/scipy on a grid (in the background, Phase 3.2) and drawn as a surface;
     - **atoms as balls**: with a limit, and a warning above about 200,000 atoms;
     - **backbone tube**: a smooth tube through the Cα atoms of each chain.
     - Colour by chain or one colour.
   - **Maps:** surface at a contour level (a slider, starting from the level stored with the EMDB entry when downloaded, else a level that encloses a sensible volume) and the same smoothing as structures.
   - All surface styles of Phase 11 apply.
5. **In the movie:** a model behaves like a structure, with keys `model:<id>`. It has a legend row and an eye per part, and can be a close-up target, an arrow anchor, a cut target and an object to turn (Phase 9). It also gets a **fly in / grow in / fade in** appearance per part. Several copies of one model (`instances`) share one surface.
6. **Particle lists (optional, see question 9):** place copies from a list: CSV `x, y, z[, rot, tilt, psi]` in voxels or Å, and RELION `.star` (`rlnCoordinateX/Y/Z`, `rlnAngleRot/Tilt/Psi`). Note the Euler convention (ZYZ) in the help text and test it against one known orientation. This puts a subtomogram average back into the tomogram, which earlier plans left out because it needs particle lists. Particle class and score from the list feed "colour by a measurement" (Phase 11, R32).
7. **Project file:** `spec["models"]`: path plus relpath, size and fingerprint (as data files), never the model data. Models are found again like data files when a project moves.
8. **Tests:** Å → voxel scaling; a map's surface lands where its origin says; a small bundled test PDB (written by the test, not downloaded) gives a surface; the download code is tested with a fake server only.

---

## Phase 14: export and import parts (R25), then release 3.7.0

### 14.1 Export and import parts

1. **Export parts:** select parts on the timeline (Shift/Ctrl+click), then right-click ▸ **Export parts…** writes `name.trparts` (UTF-8 JSON):

   ```
   {"format": "tomoreveal-parts", "schema": 1, "app": "3.7.0",
    "source": {"project": name, "data": [file entries with fingerprints], "grid": [nz, ny, nx], "voxel_A": ..., "flip": ..., "bin": ...},
    "structures": {key: {"name", "colour"}}, "parts": [...], "annotations": [... only those shown in these parts ...],
    "cuts": [... used ...], "models": [... used ...], "look": {... only if "include the look" is ticked ...}}
   ```

   Card pictures are copied next to the file (`name_files/`), as card pictures are handled in projects.
2. **Import parts:** File ▸ **Import parts…** (or drag a `.trparts` onto the timeline). The parts go after the part under the playhead, with new ids.
3. **Matching step** (a dialog, skipped when everything matches):
   - **Structures:** each structure key in the file matched to one here, by key, then name, then colour; unmatched ones can be chosen from a list or left out.
   - **Positions:** same grid → kept as they are. Different grid → **keep voxel positions / scale to the new volume / relative to the clip box**. This applies to camera points, arrows, cuts, slices (slice numbers scale with the axis length) and model places.
   - **Look:** keep this project's look, or take the file's.
4. **Copy and paste between windows:** Ctrl+C / Ctrl+V of selected parts uses the same JSON on the clipboard (MIME type `application/x-tomoreveal-parts`, plus plain text), so two TomoReveal windows can share parts directly.
5. **Video clip part (optional, see question 8):** **+ Add part ▸ Video clip…** puts a finished movie file (for example the movie of another tomogram) into the timeline, read with imageio-ffmpeg, scaled to the movie's size, with transitions like any part. It can be trimmed and split but not edited inside.
6. **Tests:** export then import into the same project gives the same frames; import onto a binned or flipped copy of the data puts the arrows on the same structures; unknown keys survive a round trip.

### 14.2 Release 3.7.0

1. README: a section per new feature with one picture each, made from the demo data (as `docs/images` are now), not from user data or downloaded movies. A short "Faster window" section with the before and after numbers.
2. `help_texts.py`: tooltips for every new control.
3. `CHANGELOG.md` 3.7.0, in the existing style, starting with **What older projects notice**. This includes any bug fix that changes old movies (Phase 1 fixes may), so the user knows.
4. Update `docs/dev/camera-and-transforms.md` (moves, object transforms, models, cuts, slices along other axes) and `docs/dev/performance.md`.
5. Run the benchmarks (Phase 0.2) and compare with the baseline. No job may be more than 10% slower without a reason in the change log.
6. Version 3.7.0 in `common.py`, README and change log.
7. Run the full test suite, the installer on Linux, and `tomoreveal --diagnose`.

**Phase 14 checklist:** the manual checklist for 3.7 at the end of this file.

---

## Phase 15: re-render only what changed (R27)

Why: today any edit starts the movie again from frame 1, because `encode.py` fingerprints all settings at once (`settings_hash`).

1. Cut the movie into pieces **at part boundaries** on the timeline, not every 300 frames (`CHUNK_FRAMES`). A longer part then doesn't shift and invalidate every later piece. Very long parts are cut again into pieces of at most 300 frames, counted from the part's start. Transitions belong to the piece of the part they lead into.
2. Key each piece by a hash of the per-frame descriptions it holds (`movie.py` already builds a `state_key` for each frame), plus the output settings (size, fps, codec, layers), the data fingerprints, and the version tokens of Phase 1.1. Never `id()`.
3. Keep finished pieces in a cache folder in TomoReveal's folder, reuse the ones whose key matches, render only the rest, then join them with FFmpeg (stream copy, no re-encode). Every piece must start on a key frame and use the same encoder settings, so stream copy works; if a join fails, re-encode the joined movie and say so.
4. Menu: **Clear render cache**, and a size limit in Preferences (oldest pieces removed first).
5. Phase 7's split parts and Phase 14's imported parts must give the same keys as the parts they came from where their frames are the same.
6. **Risk and test:** every setting that changes a frame must be in the key, or stale frames slip through. Add a test that changes each setting in the project in turn (walk the spec) and checks that the key of the affected pieces changes, and only theirs.
7. **Done when:** changing one part's look re-renders only that part, and the output is the same as a full render (frame by frame, after decoding).

---

## Phase 16: render from the command line, split across processes; faster final render (R28, R43)

### 16.1 Command line and pieces (R28)

1. Add `tomoreveal render project.tomoreveal` to `cli.py`. It loads the project, runs `build_plan` and renders without opening a window. Today the command line only makes simple movies from data files.
2. Add `--pieces 3-5`, using the pieces from Phase 15. Each process writes an empty placeholder file to claim a piece, so many processes can share one output folder safely (claim with an atomic create; a stale claim older than a set time can be taken over).
3. Add `--join`, which joins the finished pieces into the movie.
4. Write an example Spartan Slurm script (`docs/examples/spartan_render.slurm`): a job array plus a final join job that waits for it. CPU (OSMesa) by default, EGL as an option (question 16).
5. **Render queue:** the window can add projects to a queue file (Movie ▸ **Add to render queue**) that the command line works through (`tomoreveal render --queue`), for example a talk version and a short version overnight.
6. **Risk:** each process loads the data and builds surfaces itself, so memory and start-up time repeat. Use the surface cache (`surface_cache`) shared on disk, so only the first process builds surfaces. Each process needs off-screen rendering (OSMesa or EGL).
7. **Done when:** a project rendered in 4 pieces on 4 processes matches a single render.

### 16.2 Faster final render (R43)

Measure each one first; keep only those that help.

1. **GPU encoding:** FFmpeg NVENC where available, with the CPU encoder as the fallback. The choice is shown in the movie dialog and in `--diagnose`. Golden tests use the CPU encoder.
2. **GPU rendering without a window:** EGL instead of OSMesa for command-line movies, where the VTK build and the computer support it; OSMesa as the fallback.
3. **Faster surfaces:** VTK's Flying Edges (`vtkFlyingEdges3D`) and multi-threaded filters for building surfaces, if they give the same surfaces (check the golden frames; if they don't, offer it as an option and bump `surface_cache.VERSION`).
4. **Draw and encode at once:** a pipeline that draws the next frame while the current one is encoded (encoding in a worker thread or the FFmpeg process; drawing stays on the main thread).

---

## Phase 17: methods paragraph and settings file with every movie (R29, about 2–3 days)

1. Next to `movie.mp4`, write `movie_settings.json`: the project's settings, the TomoReveal version, input file names and checksums.
2. Also write `movie_methods.txt` from a template, filling in only real values:

   > Movies were made with TomoReveal [version]. The tomogram ([x × y × z] voxels, [voxel size] Å per voxel) was shown as [slice style][, with slices averaged over [n] slices]. Surfaces were made from [segmentation file] by marching cubes, with [n] smoothing steps and softening level [s][; membranes were drawn as flat sheets [thickness] nm thick]. [Models: PDB [id] / EMD-[id], placed from [particle list].] [Structures were coloured by [measurement].] Movies were rendered at [width × height] pixels and [fps] frames per second and encoded as [codec].

3. Leave a blank, not a guess, for any value that is missing. Leave out a bracketed sentence whose feature isn't used.
4. The command line (Phase 16) writes them too.
5. **Done when:** every bracket is filled from the project, and a test checks the text against a known project.

---

## Phase 18: interactive 3D web page and 3D model export (R31, about 3–5 days)

1. File ▸ Export ▸ **Web page (HTML)** and **3D model (GLB)**.
2. Reduce triangles first, with a choice of detail level, in the background (Phase 3.2) with a progress bar. In a test, 6.0 M → 0.3 M triangles took 57–88 s; HTML 7.6 MB, GLB 9.6 MB.
3. The extra packages (trame-pyvista, trame-vtk, nest_asyncio2) are an optional install (`tomoreveal[web]`, and a tick box in the installers), with a clear message if they're missing.
4. Export the scene as shown in the current part: structures, their colours and styles, models, cuts as clipped surfaces, the slice as a textured plane. Arrows and text are left out (say so in the dialog).
5. **Risk:** reducing triangles loses fine detail; journals differ on HTML supplements.
6. **Done when:** an exported page opens in a browser with the same colours as in the app.

---

## Phase 19: release 3.8.0

As Phase 14.2: README sections, tooltips, `CHANGELOG.md` 3.8.0 (starting with **What older projects notice**), `docs/dev/performance.md` with the render numbers, benchmarks compared with 3.7.0, version 3.8.0, full test suite, installer on Linux, `tomoreveal --diagnose`, and the Slurm example run once on Spartan if the user can.

---

## 20. Later: ideas with no phase yet

Kept here so they aren't lost. Each needs its own plan before work starts.

| Idea | Learned from | Notes |
|---|---|---|
| A full 2D slicer at any angle | a tomography slicer | Phase 10 shows such slices in 3D only; the 2D view, segmentation fill and scale bar all assume Z slices |
| Stereo 3D or VR | several 3D apps | Low priority |
| Write the movie as plain text, turned into timeline parts and back | 3Dscript for Fiji (Schmid et al. 2019, Nature Methods, [doi:10.1038/s41592-019-0359-1](https://doi.org/10.1038/s41592-019-0359-1)) | Needs a strict, documented grammar and clear errors (example below) |
| Pictures on each timeline part | video editors | Cache them and draw them in the background; can reuse the kept frames of Phase 4.4 |
| Shareable project bundle: project file, small derived files and a list of the large data files, with relative paths | Neuroglancer's JSON state, MolViewSpec | Builds on the `.trparts` format of Phase 14 |
| Update notice: check GitHub Releases at start-up | — | Optional, asks first, silent when offline |
| Help: a TomoReveal tag on the image.sc forum, short video tutorials, a gallery of example movies with their project files | — | Not code |
| One-step installers that don't need Conda | ChimeraX, Blender, napari | Large |
| Plugins for readers, looks and exporters (napari-style manifests) | napari | Only once the core is stable |

Example movie script (a proposal; TomoReveal doesn't read it yet):

```text
0–6 s    sweep the slices, top to bottom
6–9 s    reveal membranes and vesicles
9–15 s   orbit 180°, gentle
15–20 s  close-up on vesicles, wiggle, background blur medium
20–23 s  end card "Synaptic vesicles"
```

**Left out on purpose**
- A curve editor like a 3D app's graph editor: the easing choices already cover most moves.
- Faster start-up: the window code already imports in 0.3–0.5 s.
- More picture effects: soft shadows, outlines, depth fade, see-through membranes, background blur, vignette and saved looks are already built in.
- A voxel-size warning: TomoReveal already warns when a header says 0 or 1 Å.

---

## Manual checklist for the user

### After 3.7.0 (Phase 14)

- [ ] A movie made with the playhead in a close-up: no stray shadows in other parts.
- [ ] A flat membrane looks the same in every part and close-up; making it no longer freezes or crashes the window.
- [ ] Opening your largest session uses less memory than in 3.6.2; nothing long freezes the window.
- [ ] Turning the view in the Soft look follows the mouse; the full picture appears when you stop; scrubbing back over a stretch is instant.
- [ ] Hiding a structure in one part: its legend row closes up, and nearby shadows don't jump.
- [ ] Drag structures into a new order; the legend follows. Put the legend in another place for one part only.
- [ ] Remove a structure completely, then bring it back.
- [ ] Lock a part: nothing in it can be changed. Unlock it.
- [ ] Split a close-up and a spinning overview in the middle: the movie looks the same.
- [ ] A close-up spinning around X, a 90° turn around Y, a rock, a bank; record a flight.
- [ ] Add a path point from the view; drag one along Z only; type a point's position.
- [ ] Turn one object in place while the rest stays still; cut it and turn the cut piece.
- [ ] Cut only the outer membrane; a reveal along X; open a box over a part; a wedge cut-away.
- [ ] A cropped slice in a zoomed-out view; a 5-slice average.
- [ ] Mesh and square-mesh styles; colour a membrane by distance to a protein; colour vesicles by size with a colour key.
- [ ] A filled ellipse, a block arrow; a text box in another font, bold, with an italic species name.
- [ ] Open a PDB file and an EMDB map, place it on a membrane, give it a legend row.
- [ ] Export two parts, import them into a new project with the same tomogram, and keep editing.

### After 3.8.0 (Phase 19)

- [ ] Change one part's look and render again: only that part is drawn again, and the movie matches a full render.
- [ ] Render a saved project from the command line, in pieces on Spartan, and join them.
- [ ] Every movie has a settings file and a methods paragraph with no guessed values.
- [ ] Export a web page and open it in a browser.
