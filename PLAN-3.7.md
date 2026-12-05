# PLAN-3.7.md: TomoReveal 3.7 and later, one combined plan

A phased plan for Claude Code. It follows PLAN-3.6.md and does not replace it. It brings together three documents into one order of work:

| Source | What it holds | Request numbers here |
|---|---|---|
| **PLAN-3.7** (first version of this file) | 25 user requests: bugs, camera, cutting, styles, text, models, export of parts | R1–R25 |
| **TomoReveal improvement plan** (5 Dec 2026) | Ideas from other apps: speed fixes, render cache, command-line rendering, methods text, slice averaging, web export, later ideas | R26–R35 |
| **TomoReveal: a smoother window** (1 Dec 2026) | 7 proposals to make the window feel fast, and later render speed-ups | R36–R43 |

Where two documents asked for the same thing, it is one step here, and the step names both requests. The plan was then checked three ways: against the code, against the three sources, and for hidden assumptions. What that changed is listed at the end ("What the review changed").

**Starting point:** `diabetes13/tomoreveal`, commit `e86c41d` ("3.6.2: version, README and change log"), `__version__ = "3.6.2"`. The notes on the code below come from reading that commit. If your copy differs, Phase 0 reconciles the names.

**Releases** (suggested; the user can change this in Phase 0, question 18). Each release is a working app, so stopping after any of them leaves something useful:

| Release | Phases | What it brings |
|---|---|---|
| **3.7.0** | 0–4 | The bug fixes, flat membranes without crashes, quick speed fixes, a smoother window |
| **3.8.0** | 5–8 | Structure order and the legend, removing structures, locking, split anywhere, a methods paragraph with every movie |
| **3.9.0** | 9–11 | Camera turns around any axis, better path points, cuts and reveals, turning single objects |
| **3.10.0** | 12–13 | Surface and mesh styles, colour by a measurement, filled shapes, fonts and styled text |
| **3.11.0** | 14–15 | Atomic models and maps, export and import of parts |
| **3.12.0** | 16–18 | Re-make only the changed parts of a movie, make movies on a cluster, 3D model export |

Items marked **Stretch** are done only after the core of their phase is accepted and the user asks for them. Section 19 lists them all, with the ideas that have no phase yet.

---

## How to use this plan (for the user)

1. In the TomoReveal folder, make sure everything is committed, then start a branch: `git checkout -b release-3.7`.
2. Give Claude Code this file and say: *"Read PLAN-3.7.md. Do Phase 0 only, ask me the questions in 0.3, then stop."*
3. After that, ask for **one phase at a time** ("Do Phase 1 of PLAN-3.7.md"). Some phases have **Stop** points inside them; Claude Code stops there too.
4. Each phase ends with a **hand-off** (see the rules): what Claude Code checked itself, pictures for you to look at, and a short **User check** to do in the window. Claude Code can't see the window, your data, Windows, macOS, a graphics card or Spartan, so these checks are yours. Do them before asking for the next phase.
5. The order: bug fixes first, then speed and a smoother window, then new features, then faster and cluster rendering. This differs from the improvement plan (which put the render cache right after the quick fixes) on purpose: the bugs and the window affect every session, the render cache only long movies. Question 18 lets you change it.

---

## Rules for Claude Code (read before any phase)

**Working**
- **Survey first, trust names second.** Function names and modules below are from commit `e86c41d`. Check them against the current code before changing anything; where they differ, follow the code and note the difference in the commit message. No line numbers are given on purpose.
- **One phase = one or more commits**, each with tests passing (`python -m pytest`). Never mix two phases in one commit. Stop at every **Stop** and at the end of each phase.
- **Measure before speeding up.** Speed steps (2.2, 2.3, Phase 3, Phase 4, 17.3) start by timing the thing on the demo data, and use the user's numbers where they sent some. Put the numbers before and after in `docs/dev/performance.md`. If a speed step doesn't help, say so and leave it out. Features are not dropped by this rule.
- **Hand-off at the end of every phase and every Stop**, in the chat and in `docs/dev/handoff.md` (newest at the top):
  1. what the tests and checks covered, and what they could not;
  2. pictures: before/after frames of the demo data as PNG contact sheets (and a short MP4 where motion matters) in `handoff/` in the repository folder, which Phase 0 adds to `.gitignore`, so it is never committed;
  3. the phase's **User check**, as exact steps;
  4. what to send back (numbers from `tomoreveal flat-bench` or `--diagnose`, a project file, a screen recording).
- **CLAUDE.md:** if the repository has one on this machine, update it yourself at the end of each phase (layout, conventions, pitfalls). Do not replace it wholesale.
- **Version:** bump it (`tomoreveal/common.py`, README "This is version …", `CHANGELOG.md`) only at a release (the Release step, after Phases 4, 8, 11, 13, 15 and 18).

**Older projects and pictures**
- **Older projects must play as before.** Every new setting is optional; a missing key means the 3.6.2 behaviour.
- **Golden tests** (`test_golden_plan.py`, `test_golden_frames.py`, `test_golden_motion.py`) must pass unchanged, except where a step says **"may change golden frames"**. Then: re-record them in a separate commit named like the earlier ones ("Golden frames re-recorded on Linux for …"), list in the hand-off and in the next change log what changes for old projects (as 3.6.0 did), and tell the user that `tests/golden_frames_win.npz` must be re-recorded on Windows by them.
- **Comparing pictures:** add one helper in Phase 0 (`tests/picture_compare.py`) that reports the mean difference, the 99.9th percentile and the number of changed pixels, and use it in every picture test. Expect exact equality only where the step is pure NumPy (same inputs, same machine). Never expect identical pixels across computers or graphics drivers. VTK draws later frames slightly differently after an anti-aliased (SSAA) frame (see `test_golden_frames.py`), so draw compared frames with the same anti-aliasing and in the same order.
- **The preview may change; the movie may not.** Phase 4 may draw a rougher picture while the user is moving. A still preview after the pause and every movie frame must stay as they were (within the golden tolerance).

**Project files**
- **New keys, never reused ones.** Check every proposed key against the existing ones first. Known clashes are named in the steps (for example arrow `style.fill`, `style.outline`, `style.head` already exist; `part["overlays"][name]` is a word, not a dictionary; `part["locked"]` stays "view locked").
- **Older versions must not play a newer project wrongly.** `project.py` refuses only a higher `SCHEMA` and ignores unknown keys, so 3.6.2 would silently play a 3.7 project wrong (split halves playing the whole motion, removed structures coming back, cuts gone). Save with `SCHEMA = 3` **only when the project uses a key that an older version would play wrong** (listed in each step that adds one); otherwise keep writing 2, so ordinary projects still open in 3.6.2.
- **Tests:** opening an old project and saving it adds no keys; a project's settings stay under about 1 MB (undo keeps up to 100 whole copies, `edits.History`); models, particle lists and pictures are stored as file references, never as data.
- **Positions follow flips and sizes.** Every new key that holds voxel positions, directions, slice numbers or structure keys (cuts, slice crop, slide numbers along `slice_axis`, turn centres and axes, path points, models, `order`, `removed`, legend places) must be handled in `parts.flip_spec`, `parts.bin_spec` and `parts.merge_settings`, with a test that flips and halves a project and checks the positions.

**Code**
- **Undo:** every user action added here is exactly one undo step (`edits.History`, which stores whole snapshots), including drags (one step at mouse release).
- **Cross-cutting rules for later phases:** from Phase 4 on, every new setting must change the frame key (extend the 4.4 test); from Phase 6 on, every new edit is checked by the lock guard (extend the 6.4 test); from Phase 1 on, structures that appear or go use the 1.4 fades.
- **Threads:** VTK and Qt widgets only on the main thread. Heavy NumPy/SciPy work goes to a worker; anything that can use many GB or crash goes to a **separate process** (Phase 3). Marching cubes and VTK filters hold Python's lock (`docs/dev/performance.md`), so a thread does not always keep the window free: test with the real work, never with a job that only sleeps.
- **Shortcuts:** Phase 0 writes `docs/dev/shortcuts.md`, a table of every key and where it works. Keys proposed here are suggestions; no key may do two things in one place (a test checks the table against the code). Existing keys include `S` (split, on the timeline), `Delete`/`Backspace` (delete the part, on the timeline), `Ctrl+S` / `Ctrl+Shift+S` (save / save as), the arrow keys and `Shift`+arrows, `F`, `Home`, `1`/`3`/`7`, `+`/`-`, `Shift+Z`.
- **No copied code.** Do not copy code or text from ChimeraX, Dragonfly, Amira, Blender, IMOD, PowerPoint, DaVinci Resolve or other apps named in this plan. Build features from how they behave. Do not use those product names in the window's labels; plain words only ("Turn", "Rock", "Cut open").
- **New app dependencies** only where a phase names one, from conda-forge, with a permissive or weak-copyleft licence, checked in Phase 0. Add them to `environment.yml`, `pyproject.toml` and the installers, and record the licence in the README's dependency list. Optional ones (trame for HTML export) must be truly optional: the app starts and works without them and says plainly what is missing; the README gives the command that installs them. Development tools (asv) are not app dependencies and do not go into the installers.
- **Plain language** in labels, tooltips (`help_texts.py`), messages and the change log, matching the existing style. New settings go into the existing "More" sections where they are not used often. Every drag on the picture has a typed equivalent.

---

## The requests

### From the user (R1–R25)

| # | What the user asked | Phase |
|---|---|---|
| R1 | Rotate / spin an object around X, Y and Z ("azimuth rotation for close-ups, and on other axes") | 9, 11 |
| R2 | Cut an object and rotate only that piece, around X, Y or Z | 11 |
| R3 | Cut the whole segmentation as in Dragonfly, so it looks like it is revealed through the slices (user can send an example) | 10 |
| R4 | Fly the camera | 9 (a flight path); flying with the keys: Stretch |
| R5 | Camera moves "roll", "turn" and "rock" | 9 |
| R6 | Surface and mesh styles for segmentations, as in ChimeraX | 12 |
| R7 | Import PDB, EMDB or other density models into the movie | 14 |
| R8 | Adding and editing camera path points is still bad | 9 |
| R9 | Lock a part of the scene so it can't be edited, with a toggle | 6 |
| R10 | Bug: flat sheets (flat membranes) show only in some parts, or in the wrong part | 1 (+ 3.3) |
| R11 | A zoomed-out slice that is also cropped | 10 |
| R12 | Arrows (and shapes) with solid fills | 13 |
| R13 | More text options: font, size, bold, italic, etc. | 13 |
| R14 | Choose the rotation axis for camera movement | 9 |
| R15 | Put the legend in other places / different places | 5 |
| R16 | Bug: hiding a structure leaves an empty row in the legend; let me reorder the legend | 1 + 5 |
| R17 | Change the order of the structures, which also changes the legend order | 5 |
| R18 | Split anything, not just the main parts: cut at any point of the movie | 7 |
| R19 | Making flat membranes takes too long and crashes the app | 3 |
| R20 | When something is shown and then removed, the transition looks bad | 1 (+ 11.4 for the choice of how it goes) |
| R21 | Remove structures (classes) completely | 5 |
| R22 | Cut (clip) only some structures | 10 |
| R23 | Reveal the inside (cut things open) | 10 |
| R24 | Bug: with the playhead in one part, a full movie gets that part's shadows all over | 1 |
| R25 | Make part of a movie here, export it, import it into another TomoReveal and continue editing | 15 |

### From the improvement plan (R26–R35)

| # | Idea | Learned from | Effort (rough) | Phase |
|---|---|---|---|---|
| R26 | Quick speed fixes: no tomogram copy when reading MRC, faster normals, VTK threads, a test that fits in 7 GB | — | about 1 day | 0 (the test), 2 |
| R27 | Re-render only the parts of a movie that changed | a video editor's render cache | 1–2 weeks | 16 |
| R28 | Render a saved project from the command line, split across processes; a render queue | a 3D app's "placeholders" render farm | 1–2 weeks | 17 |
| R29 | A methods paragraph and a settings file next to every movie | command logs and Python traces in viewers | 2–3 days | 8 |
| R30 | Slice averaging (slice thickness) | a tomography slicer | 2–3 days | 10 |
| R31 | Export an interactive 3D web page (HTML) and a 3D model (GLB) | PyVista's HTML export | 3–5 days | 18 (GLB); HTML: Stretch |
| R32 | Colour by a measurement (size, class, score, distance to a membrane) with a colour key | a molecular viewer's colour by attribute | — | 12 |
| R33 | Slices at any angle | a tomography slicer | large | 10 (in 3D only; a 2D slicer: section 19) |
| R34 | Volume rendering for dense features | several 3D apps | large | Stretch (section 19) |
| R35 | Catch slowdowns before release: timed benchmark jobs | napari's benchmarks (asv) | — | 0 + every release |

### From "a smoother window" (R36–R43)

| # | Proposal | Fixes | Effort | Risk | Phase |
|---|---|---|---|---|---|
| R36 | Rough picture while moving, full picture when you stop | lag during camera drags, scrubbing, sliders | small | low | 4.1 |
| R37 | Draw only the newest request | picture trailing behind the mouse | small | low | 4.2 (partly exists) |
| R38 | Simpler surfaces while moving | slow drags on large segmentations | medium | low | 4.3 |
| R39 | Keep drawn frames for the timeline | re-scrubbing the same stretch | small | low | 4.4 |
| R40 | Picture effects off the main thread or on the GPU | Soft / Glass looks freezing the window | medium | medium (golden tests) | 4.5 |
| R41 | No window freeze during long jobs | waiting on surfaces, binning, loading | medium | low | 3.2 |
| R42 | Real-time 3D view while dragging | turning / zooming below 60 fps | large | medium | 4.7 (Stretch) |
| R43 | Faster final render: GPU encoding, GPU rendering without a window, faster surface filters, draw and encode at the same time | long movie renders | — | — | 17.3 |

The smoother-window document asked its reviewer three things. Is the order right? Yes, with one change: 3.2 (long jobs) comes before 4.1–4.2, because the flat-sheet work in Phase 3 needs it anyway. Are any of the proposals risky for the existing look or the golden tests? Only 4.5 (it must give the same pixels) and the anti-aliasing switch in 4.1 (see the rule on comparing pictures). Is anything missing? Yes: 4.1 and 4.2 partly exist already, and 4.4 must also update what clicks on the picture refer to.

---

## What the 3.6.2 code already does, and where the bugs and slow spots probably are

Read from commit `e86c41d` and checked again in the review. These are **leads to check, not facts**: Phase 1 confirms each bug with a failing test before fixing it, and the speed phases measure before changing anything.

### Bugs and requests

- **R10 (flat sheets in the wrong parts).**
  - `render.Renderer._use_surfaces(spec, level)` uses a part's own "Smoother membranes" level (`part["look"]["soften"]`, levels 0–3 in `frame_passes.PART_LOOK`) for every structure ticked "Treat as membrane" whose level differs from `ds.param(kk, "soften")`. A structure set to "flat sheet" has `soften == volumes.FLAT` (4), so **every part with its own smoothing replaces the flat sheet with an ordinary smoothed surface**. In movies `_use_surfaces` builds the surface synchronously.
  - `volumes.Dataset.comp_mesh` builds the **single objects in a close-up** with `flat` on that one connected piece, measuring the thickness per object. It is called synchronously from `Renderer._comp_actor` during drawing, so close-ups show a different (or missing) sheet and can freeze the window.
  - `Renderer._fx_mesh(kind="rest")` (see-through close-ups and the close-up cut effect) calls `surface(...)` with soften FLAT but without the structure's `flat=` settings, uses `ds.step`, skips the disk cache and runs on the main thread.
  - `project._load_into` restores `min_object_voxels`, `smoothing`, `soften` and `detail` but apparently not the flat settings, so a project opened without the window (and later the command line, Phase 17) may build default flat sheets.
- **R19 (slow, crashes).** `flat_membrane.flat_surface` runs in the window's Python worker threads. It computes a Hessian field per piece over the piece's whole bounding box (a big membrane's box can be most of the tomogram), then runs VTK filters (`clean`, `smooth_taubin`, `decimate_pro`, `compute_normals`) in that thread while the main thread draws. Likely crash causes: running out of memory on large or full-size data, or VTK work off the main thread. `docs/dev/performance.md` records that building surfaces in separate processes was tried in 3.6 and dropped (51 s instead of 21 s, and 8 workers once ran the machine out of memory): a separate process helps against crashes, not for speed.
- **R24 (shadows over the whole movie).**
  - The preview and the movie share **one** renderer (`Studio.ren`). The window makes movies through `gui_render.movie_steps` → `movie.movie_frames(win.st.ren, …)` (`MovieJob`); `render_movie` is used only by the command line and the web app. Estimates, thumbnails and Explore share the renderer too. The preview never draws during a movie.
  - Caches keyed by Python `id()` without an identity check: the `id(f)` part of `act._ao_key` in `picture_looks._apply_baked_shadows` (the factor array; `BakedShadows` keeps 3 shadow sets, so this can only fire after 3 or more other sets have rolled by between two uses of an actor: sporadic), and `id(ds.tomo)` in `Renderer._slice_key`.
  - Already guarded by an identity check, so not causes: `BakedShadows.factor`, the slice-shadow cache (`_shadow_src`), `_dots`, `_fx_meshes`, `_cut_cache`.
  - So the cause may also be other leftover renderer state. Reproducing it is the gate (1.1).
- **R16 (legend gaps).** In `Renderer.annotate`, the 3.6 "steady legend" (`legend.fixed`, on for new projects) keeps a row for every structure and only fades rows (alpha 0 when hidden in the part), so hidden structures leave holes. Rows are always in `sorted(self.actors)` order (structure number). There is no user order.
- **R20 (show/hide transitions).** Hiding a structure per part fades its opacity over 0.5 s (`HIDE_FADE` in `storyboard`). But (a) baked soft shadows count only actors that are visible, so the shadows of the neighbours **jump** when the fading structure's visibility changes; (b) depth peeling switches on or off the moment any structure becomes see-through, which can change the whole picture in one frame; (c) outlines come from the depth buffer, so they pop rather than fade. Possibly also the legend jump (R16).
- **R18.** `edits.split_part` refuses anything but slide and hold parts, and gives the first half `ease_end = "sudden"`.
- **R9.** `part["locked"]` only locks the part's **view** (`gui.locked_part`, `gui_movie`). The part setter is `PartsPanel.set` (`gui_movie.py`); edits are recorded through `MovieEditor.record` / `commit`; many window edits change `spec` directly (`gui_navigate`, `gui_annotations`, `gui_overlays`, the timeline).
- **R1 / R14.** Overviews can rock or spin around X, Y, Z or the screen's vertical (`part["spin_axis"]`, value `"screen"` for the screen; `storyboard.axis_turn_poses`, `_turn` with any vector). Z turns refit the distance per angle; `axis_turn_poses` uses one distance for all angles. Parts already have `ease_start`, `ease_end`, `angle`, `centre` and `steady_zoom`. Close-ups (`storyboard` focus branch, `animations.closeup_animation`) only orbit or rock around Z (azimuth).
- **R22.** There is one clip box (`spec["clip"]`, `storyboard.clip_box`). Every actor already uses **all 6 clipping planes** OpenGL allows: the box's x−, x+, y−, y+ and z+ faces (`Renderer.cplanes`) and the reveal plane (`Renderer.plane`), into which the box's z− face is merged. Mapper planes keep only what is inside **all** of them, so "keep outside a box" and a wedge cut-away cannot be made with them. CPU clipping exists: `Renderer._clipped` (`vtkClipClosedSurface`, cached), used by close-up cross-sections.
- **R12.** Arrows are already drawn as one filled shape (`annotations._solid_arrow`). Drawn shapes (`ellipse`, `rect`, `curve`, `freehand`, `line`) are strokes only, with no fill. Arrow `style` already has `fill` / `fill_opacity` (the label box colour), `outline` (on/off), `head` (head size) and `heads` (start, end or both).
- **R13.** Fonts come from `render.get_font(px, bold)`: regular or bold only, searched in order DejaVu Sans, Arial, Helvetica, matplotlib's own DejaVu Sans (if matplotlib is installed), then Pillow's own font. There is no font family, italic, underline or mixed styles.
- **R17.** The Structures panel is a grid of widgets (`QGridLayout` in `gui.py`), not a list view, so Qt's drag-to-reorder does not apply. `classes[key]["show"]` already hides a structure everywhere.
- **R33 / R11.** Slice drawing, the 2D view, segmentation fill and the scale bar all assume Z slices.
- **Camera model:** `docs/dev/camera-and-transforms.md` (written for 3.6) lists every place that makes or projects a pose. `camera.pose_camera` is the one writer of the VTK camera. Keep it that way.

### Speed

Numbers from the improvement plan came from a 2-core cloud computer using made-up data; time estimates are rough and assume one person working part-time. Numbers from the smoother-window document are from the 3.5 measurements. None of the window gains have been measured on real data.

- **Reading MRC (R26).** `volumes.load_volume` does `a = np.array(m.data)`, which copies the whole tomogram: 2.11 GB peak for a 1.06 GB file instead of 1.07 GB. Big-endian files and label cleaning (`clean_labels`) copy anyway.
- **Surface normals (R26).** Skipping the consistent-normals pass in `volumes.surface` measured 1.42 s → 0.20 s with the same result in tests. Cached surfaces store normals, and see-through surfaces cull faces by their winding.
- **VTK threads (R26).** pip wheels of VTK run their filters on one core by default (`VTK_SMP_BACKEND_IN_USE`). Check what the conda-forge VTK uses.
- **Test memory (R26).** `test_match_cropped_at_import` needs more than 6 GB because `match_template` pads the volume.
- **Preview frames (R36–R40).** Software rendering, demo data, 1920 × 1080: Classic look 0.07 s, Soft 0.22 s, Glass membranes 0.28 s. Most of the extra cost of Soft is the object-id pass for outlines plus NumPy picture work on the main thread (about 0.15 s per HD frame). `picture_looks._outlines_and_fade` mixes VTK work (the id pass, depth-buffer reads) with NumPy work.
- **What the window already does.** The preview is drawn off-screen, read back as an image and shown; overlays, path markers and drawing tools work on that 2D picture. `schedule()` restarts one single-shot timer with one pending request (`self.req`), and drags already draw quick frames at 2/3 size. Playback drops to half size when slow. Outlines use a thinned-out copy of surfaces above 200,000 triangles (`_silhouette`), made on the spot. "Detail: half" surfaces exist and are cached. Surfaces are built in the background (`_surf_worker`).
- **Movie rendering (R27, R28).** `encode.py` fingerprints all settings at once (`settings_hash`) and writes chunks of `CHUNK_FRAMES = 300` frames; a movie can be continued after a stop (`encode.read_partial`, the window's `ask_resume`, `tests/test_movie_continue.py`); `encode.join` already joins chunks. `storyboard.state_key` describes only what moves from frame to frame; `movie.py` uses it to skip drawing a frame identical to the one before. The command line can't render a saved project; `cli.main` treats an unknown first word as a file to open in the window. Score thresholds and surface settings for a project are worked out in the window code (`gui.thresholds_wanted` / `set_thresholds`, `gui._wanted_params`, `swap_surfaces`).
- **Tests and environment.** Tests run with `QT_QPA_PLATFORM=offscreen` and software rendering. There is no CI. `environment.yml` pins Python 3.11 and no other versions. The README marks Windows and macOS as not tested yet. `psutil` is not a dependency.

---

## Phase 0: survey, baseline and questions

**0.1 Survey.** Read the modules named in this plan and `docs/dev/camera-and-transforms.md`. Write `docs/dev/plan-3.7-survey.md`:
1. For each request (R1–R43): the functions you will change, and any name in this plan that does not match the code.
2. The long steps that still block the window (R41): surfaces, changing soften or detail, flat membranes, binning, loading, Explore. For each: how long it blocks on the demo data.
3. Where each new project key will have to be wired (flip, size, merge, frame key, lock guard).
4. `docs/dev/shortcuts.md`: every keyboard shortcut and where it works.

**0.2 Baseline.**
1. Run the full test suite; note the time and the peak memory.
2. Make `test_match_cropped_at_import` fit in memory (`match_template` pads the volume), so the suite runs on a 7 GB machine (R26, from the improvement plan's 0.4). This is a test change, not an app change.
3. Record the versions that pass the tests: `conda list --explicit > docs/dev/env-3.6.2.txt` (and the pip list). Later phases compare against it when something changes for no reason.
4. Add `tests/picture_compare.py` (see the rules).
5. Add `handoff/` to `.gitignore` (it isn't there yet), then record a short reference movie of the demo data (`tomoreveal demo`) into `handoff/`, so later phases can be compared by eye.
6. Run `tomoreveal --diagnose`, and time one preview frame in each look (Classic, Soft, Glass) step by step with the code behind Help ▸ Performance (find the function in the survey).
7. **Benchmarks (R35).** Add a few timed jobs with airspeed velocity (`asv`, a development tool only) in `benchmarks/`, set to use the existing environment (`environment_type: existing`): load the demo data, build surfaces, draw one preview frame in each look, a 60-frame movie, a flat sheet. Run them once now as the baseline.
8. Check the licences of every new dependency named in this plan (psutil, gemmi, trame-vtk, trame-pyvista, nest_asyncio2, asv; for Stretch items: CuPy, an FFmpeg build with NVENC, a VTK build with EGL) and write them in the survey file.
9. **CI:** if the user agrees (question 15), add a GitHub Actions job that runs the tests on Linux with software rendering.

**0.3 Ask the user these questions** in one message, numbered. When the user replies, write the answers to `docs/dev/plan-3.7-answers.md` before starting Phase 1. Where the user doesn't answer, use the default given.

*Requests*

1. **(R3)** Please send the Dragonfly example (a screen recording or pictures). What should move: a cutting plane sweeping through the segmentation, the clip box walls closing or opening, or the segmentation appearing slice by slice behind the grey slice? Along Z only, or also X, Y or an angle? *Default: all three, along Z, X and Y; any angle as a Stretch.*
2. **(R5)** By "roll", do you mean (a) a continuous turn, as in ChimeraX (the object keeps turning), or (b) tilting the picture around the viewing direction, as a plane banks? *Default: both, named **Spin** and **Bank**.*
3. **(R8)** What is still bad about adding and editing points: adding in the right place, dragging, depth (points going too far or too near), selecting, deleting, timing, or the path shape? Please describe one case. *Default: the core set in 9.3.*
4. **(R4)** Flying with the keyboard and mouse (like a game) needs the window to draw at least 20–30 pictures a second; today it draws 3–14 a second, so it would feel jerky until the live 3D view (4.7) exists. Is a **flight path** enough for now (you place a few points, or pick "fly through", and TomoReveal makes a smooth flight), with keyboard flying later? *Default: yes, the flight path now; keyboard flying as a Stretch after 4.7.*
5. **(R9)** What should a lock cover: a whole part of the timeline (all its settings, its arrows and text, its length), single items (an arrow, a text box, the legend), or both? *Default: both.*
6. **(R11)** "Zoomed-out slice but cropped": (a) the slice cut down to a rectangle you draw while the camera stays zoomed out (the rest hidden, dimmed or blurred), or (b) a zoomed-in inset (picture in picture) shown next to the zoomed-out view? *Default: (a); (b) as a Stretch.*
7. **(R20)** Which "shown and then removed" looks bad: the eye that hides a structure in one part, a close-up hiding the other structures, or something else? What goes wrong: a pop, shadows jumping, outlines flashing, or the legend jumping? *Default: fix all four.*
8. **(R24)** Which shadows spread: soft shadows in the creases, shadows on the slice, or shadows between structures (the real ones)? Which part was the playhead in? If you still have a project where it happens, please send it. *Default: test all three.*
9. **(R25)** Is the exported part for the same tomogram (another project, or another computer) or for a different tomogram? Should a finished movie of another tomogram also be placeable on the timeline as a video clip? *Default: same tomogram, or the same tomogram at another size or flip; a video clip as a Stretch.*
10. **(R7)** Should TomoReveal open only files you already have, or also download a structure by its ID (PDB, EMDB) from the internet? Do you have particle lists (positions from subtomogram averaging), and from which program (RELION 3 or 5, Dynamo, Warp)? Is your tomogram flipped (mirrored) in TomoReveal, and do you have one model whose correct hand you know, to test with? *Default: files only first; download and particle lists as Stretch.*
11. **(R2)** When one object is cut and turned, should it turn **in place** (everything else stays still), or **lift out** of the tomogram first and turn beside it? *Default: in place; lift out as a Stretch.*

*The window (the open questions of "a smoother window")*

12. **(R36)** While you drag, is a rough picture fine (plain look, no outlines), or should it keep the outlines? How long should the window wait after you stop before drawing the full picture? *Default: plain look without outlines, full picture 150 ms after you stop; both can be changed in Preferences.*
13. Which actions feel slow to you on a real session: turning the view, scrubbing, changing a setting, opening a session, Explore, playback? *Default: measure all of them on the demo data.*
14. **Your computers, please:** which operating systems you use TomoReveal on, the graphics card and memory (RAM) of each, and the size of your largest session. On the computer you use most, with 3.6.2: open your largest session and note how long it takes and how much memory TomoReveal uses (Task Manager on Windows, Activity Monitor on macOS, System Monitor on Linux), and type `tomoreveal --diagnose` in a terminal and send what it prints. *Default: Linux numbers from the demo data only.*

*Testing, releases and rendering*

15. May Claude Code add an automatic test run on GitHub (Linux only) for every push? On a private repository this uses some of your free GitHub minutes. Who will try each release on Windows and macOS, and re-record the Windows test pictures when they change? *Default: yes to the automatic Linux tests; you try Windows (and macOS if you have one) at each release.*
16. **(R40, R42)** Two possible extras for the window, decided after Phase 4 when the numbers are in: an extra speed-up that works only on NVIDIA graphics cards, and a live 3D view while dragging (smoothest, but the most work, because arrows, path points and drawing tools work on the flat picture today). *Default: decide after 4.6.*
17. **(R28)** Will you make movies on Spartan? Does Spartan give you graphics cards for jobs, or only processors? *Default: processors only, with graphics cards as a Stretch.*
18. Releases: six smaller releases as in the table at the top, or fewer bigger ones? Should the faster-rendering phases (16–17) come before the new features? *Default: six releases, in the order given.*
19. **(R31)** Do you want an interactive web page of the 3D scene (needs extra packages), or is a 3D model file (GLB, opens in many viewers and in PowerPoint) enough? *Default: the GLB file; the web page as a Stretch.*

**Acceptance:** survey file, shortcut table, answers file, the benchmark baseline, the picture helper, tests green. No changes to the app's code in Phase 0.

**User check:** answer the questions; send the numbers of question 14.

---

## Phase 1: bug fixes (R10, R16 gaps, R20, R24)

Each fix: first a failing test that shows the bug, then the fix, then a passing test. If a bug can't be reproduced, stop and ask the user for a project that shows it (question 8). **May change golden frames** (1.2 and 1.4 change how some old movies look; that is the point of the fixes).

### 1.1 Shadows from one part spread over the movie (R24)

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

### 1.2 Flat sheets only in some parts (R10)

1. **Tests** (`tests/test_flat_parts_37.py`): a membrane set to flat sheet must be drawn flat (check `field_data["thickness"]` on the shown mesh) in (a) a part with its own "Smoother membranes" level, (b) a close-up of the whole structure, (c) a close-up of single objects of it, (d) a part after a part with its own smoothing, (e) a see-through close-up and a close-up cut (the "rest" and "outward" meshes of `_fx_mesh`), (f) a project saved and opened again without the window, (g) a close-up cut of one flat-sheet object has a closed cap on its cut face.
2. **Rule:** a structure set to flat sheet stays a flat sheet in every part. A part's own "Smoother membranes" applies only to membranes that are not flat. (A per-part choice "flat sheet" comes in 3.3, once flat sheets are safe to make.)
3. **Objects in focus:** do not rebuild a flat sheet per object. Cut the object's part out of the structure's flat sheet: keep the triangles within (thickness + 2 voxels) of the object's voxels (distance transform of the object mask, sampled at the vertices). Cache the result per (structure surface version, object). It must never run on the main thread during drawing: if it isn't ready, draw the object's normal surface and swap when ready, as `_use_surfaces` does with `surfaces_pending`. The "rest" mesh (`_fx_mesh`) is the sheet minus those triangles, made the same way. Keeping triangles leaves an **open** patch with ragged edges, but the close-up cut effect clips with `vtkClipClosedSurface` (`Renderer._clipped`), which needs a closed surface to make its cap. So for the cut effects, close the cut-out piece (clip the sheet by the object's region and cap the edges), or keep a closed per-object surface for them.
4. **Project files:** save and restore the structure's flat settings with the other surface settings in `project._load_into` (check first where they are stored).
5. **Acceptance:** tests pass.

**User check:** a flat membrane looks the same in the overview, in close-ups, in see-through close-ups and in parts with their own smoothing.

### 1.3 Legend gaps (R16, first half)

1. When a structure is hidden **in a part** (eye) or **in the whole movie**, its legend row goes away and the rows below **close the gap**. In the steady legend (`fixed`), the remaining rows slide up smoothly over the same 0.5 s as the structure's fade, and the box shrinks smoothly. No jump.
2. Close-ups keep their 3.6 behaviour (the other rows fade to faint) unless those structures are **hidden** there; hidden ones also close the gap.
3. New legend setting **Empty rows: close the gap (default for new projects) / keep the place** (old projects: keep the place, so their movies don't change).
4. **Tests:** row layout of a legend with the middle row hidden in a part: no gap at the part's middle, smooth positions over the fade frames; an old project keeps its layout.

### 1.4 Showing and removing structures smoothly (R20)

Applies to every way a structure appears or goes that exists now: the per-part eye, close-ups that hide the others, and the "Each structure: hidden" setting. Later phases (11.4, 14) use the same fades for objects and models.

1. **Shadows:** while structures fade, blend the baked soft shadows of the two sets (with and without them): `factor = (1 − w)·factor_without + w·factor_with`, where w is their opacity. Structures that fade at the same time (the usual case: a part change) are blended together as one group. Structures that fade at different times are blended one group after the other. Cache both sets; never switch in one frame.
2. **Outlines:** fade a structure's outline with its opacity (outline alpha × opacity) instead of drawing it fully until it vanishes.
3. **Depth peeling:** don't switch peeling on and off at the instant one structure becomes slightly see-through. Keep it on for the whole fade when peeling works on this graphics card, and turn it off only at a frame where nothing changes.
4. **Tests:** brightness of a neighbouring structure changes by less than 3 levels between consecutive frames during a hide; no frame-to-frame jump in total picture brightness larger than at a cut.

**User check:** make a movie with the playhead in a close-up and check the other parts' shadows; hide a structure in one part and look at the legend and the shadows near it.

---

## Phase 2: quick speed fixes (R26, about 1 day)

Small changes that make everything after them faster to test. Each one is its own commit, measured before and after.

| # | Task | Files | Done when |
|---|---|---|---|
| 2.1 | Read MRC files without the extra copy: open normally (not memory-mapped, so the file is closed and not locked on Windows) and keep `m.data` instead of `np.array(m.data)`. The file is opened with `permissive=True`, so `m.data` can be `None` for a truncated or damaged file: raise the same `UserError` ("expected a 3D volume") as now | `volumes.py` (`load_volume`) | Peak memory for loading a native-order float32 or int16 tomogram is about the file size (big-endian files and label cleaning still copy; say so in `performance.md`); nothing writes into the array afterwards (check: it is read-only); a test with a truncated file gets the clear message, not a crash |
| 2.2 | Skip the consistent-normals pass when making ordinary surfaces; keep it for flat sheets (merged pieces and decimation can flip faces) | `volumes.py` (`surface`) | A mesh-level test: the face arrays and normals equal the old ones on the test meshes (or every face's winding agrees with its neighbours); bump `surface_cache.VERSION` if cached meshes change; golden frames unchanged |
| 2.3 | Turn on VTK's threads (`VTK_SMP_BACKEND_IN_USE`, for example STDThread or TBB) at start-up, if the installed VTK runs on one core | app start-up | `--diagnose` and Help ▸ Performance show the backend in use and the number of threads |

**User check:** open your largest session and note the time and the memory, as in question 14; send both.

---

## Phase 3: long jobs without freezing; flat membranes crash-free and faster (R19, R41)

**May change golden frames** (only if the demo data has a flat sheet: 3.1.4 changes flat-sheet geometry slightly). Update `test_flat*` expectations in the same commit as the change, with the reason.

### 3.1 Flat membranes in their own process (R19)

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

### 3.2 Long jobs in the background (R41)

1. **Building surfaces, changing soften or detail, flat sheets:** run in the background (the existing `_surf_worker`, or the child of 3.1). The old picture stays on screen and usable: you can turn the view, scrub and edit. A part that needs the new surfaces shows the old ones until they are ready, as `surfaces_pending` already does.
2. **Loading and binning:** the window keeps repainting and shows progress with Cancel, but **edits are blocked** until they finish (editing while the data changes under it is how earlier versions got data races).
3. Only one job of each kind at a time; a newer request for the same thing replaces the older one (dragging the soften slider three times makes one surface, not three).
4. If the survey finds other blocking steps, list them with an estimate in the hand-off and ask before moving them.
5. **Test:** while the real surface builder runs on the demo data, a timer in the test measures how long the Qt event loop is blocked. If marching cubes holds Python's lock so long that a thread doesn't help, move that step to the child of 3.1 and say so in `performance.md`.

### 3.3 Flat sheets per part (R10, second half)

Add **"flat sheet"** to the per-part choices (`PART_LOOK["soften"]`), so a part can ask for flat sheets on all its membranes (each structure's own flat settings, or the defaults). The sheets are made through 3.1, never while a movie frame is drawn: a movie waits for them before it starts, with progress.

**Acceptance:** on the demo data, no step of the survey list freezes the window for more than 0.2 s; the tests of 3.1.7 pass; flat-bench shows each step's time and memory.

**User check:** make a flat sheet on your largest session; send the flat-bench numbers. The target is at least 2× faster than 3.6.2 without freezing; if it isn't, the reason must be in `performance.md`.

---

## Phase 4: a smoother window (R36–R40, R42)

The window feels slow mainly because every small action (dragging the camera, scrubbing the timeline, moving a slider) draws a full-quality frame. Draw a rough picture while the user is moving and the full picture once they stop. **Only the preview changes; movies and golden frames are untouched.**

**First:** read what exists (`schedule()`, quick frames at 2/3 size during drags) and measure, on the demo data, the time of a preview frame in each look while dragging, scrubbing and moving a slider, and how far the picture trails behind the mouse. Build on the existing code rather than beside it.

**Targets** (demo data, software rendering, the window's normal preview size): a draft frame in at most 0.1 s; at most one frame waiting at any time; the event loop never blocked for more than 0.15 s while dragging; scrubbing back over frames just watched at 30 frames a second or more.

### 4.1 Rough picture while moving, full picture when you stop (R36)

1. While the mouse button is held (camera drag, overlay drag, timeline scrub, slider drag), draw the **draft**: the Classic look with no anti-aliasing, at the existing quick size (about 0.07 s instead of 0.2–0.3 s).
2. About 150 ms after the user stops (Preferences ▸ **Full picture after: 150 ms**), draw the full look once.
3. Preferences ▸ **While moving: rough picture (default) / rough picture with outlines / full picture** (answer to question 12).
4. Switching between draft and full must not throw away the shadow caches. Because VTK draws slightly differently after an anti-aliased frame, the golden tests must draw in their fixed order and never after a draft.
5. **Tests:** a still preview after the pause equals the full preview frame (`picture_compare`, same machine); a movie never uses the draft.

### 4.2 Draw only the newest request (R37)

The preview already keeps one pending request with a restarting timer. Check every path that draws (scrubbing, sliders, overlay drags, playback) goes through it; where one doesn't, route it there. **Test:** feed 30 requests while a slow frame draws; only the first and the last are drawn.

### 4.3 Simpler surfaces while moving (R38)

Only if the measurements show triangle count is the slow part. While moving, draw the "Detail: half" surfaces (they exist and are cached) for structures above about 2 million triangles, and switch back when the mouse stops. Make the half-detail copies in the background (3.2) the first time.

### 4.4 Keep drawn frames for the timeline (R39)

1. Keep recently drawn preview frames in memory. Cap the memory (Preferences ▸ **Frames kept: 500 MB**, about 80 full-HD frames or several hundred at preview size) and drop the oldest first.
2. **The key must cover everything a frame shows:** `state_key`, the settings of the part(s) the frame reads (and of the part before it, in a transition), the movie-wide settings (the spec without its list of parts: colours, the Look tab, overlays, styles), the preview size and anti-aliasing, `preview_part`, `hide_overlay`, and the version tokens of 1.1 for surfaces and data. Never `id()`.
3. A frame taken from the store must also restore what clicks on the picture refer to (`picking._shown_args`, `shown_rects`, `shown_path`), or clicks are answered for the wrong frame.
4. **Test ("walk the spec"):** for every setting in a project (walk the settings tree), change it and check that the keys of the affected frames change and the others don't. Every later phase that adds a setting extends this test.

### 4.5 Picture effects off the main thread (R40)

VTK drawing must stay on the main thread, but the NumPy work after it (outlines, background blur, vignette, depth fade in `picture_looks.py`) does not. Read all buffers on the main thread (the picture, the depth buffer, the object-id pass, the camera's clipping range), then process copies in a background thread so the window keeps answering. **Pixel output must match today's exactly** on the same machine (pure NumPy on the same inputs). Check the main thread is really free while the thread works; if the work holds Python's lock, say so and keep it on the main thread.

### 4.6 Measure again, and ask

Repeat the measurements; write them in `performance.md`, before and after, per action. Show them to the user and ask question 16 again: the NVIDIA-only speed-up for picture effects (preview only, NumPy as the fallback) and the live 3D view (4.7).

### 4.7 Real-time 3D view while dragging (R42, Stretch)

Only if the user asks after 4.6. Embed a live VTK view (`QVTKRenderWindowInteractor`) that turns and zooms at full GPU speed while dragging, then switches to the exact rendered picture when the user stops. Overlays, path markers and drawing tools work on the 2D picture today: they must either be hidden while the live view is shown, or drawn on top of it. Write a separate plan in `docs/dev/` before writing code. Keyboard flying (9.4.3) builds on this.

**User check:** turn the view in the Soft look on your largest session; scrub back and forth over a part you just watched; drag the soften slider.

---

## Release 3.7.0

Do the **Release step** (section 20). Release 3.7.0 = Phases 0–4.

---

## Phase 5: structure order, legend places, removing structures (R15, R16 order, R17, R21)

### 5.1 One order for the structures (R17)

1. New `spec["order"]`: a list of structure keys. Missing: today's order (structure number). New keys go at the end. Wire into `merge_settings`.
2. Structures panel (a grid of widgets, so no drag-and-drop): right-click ▸ **Move up / Move down / Move to top / Move to bottom**, and a small **Sort** menu: by name, by size (voxels), by the order in the segmentation file (as now).
3. Everything that lists structures uses this order: the legend, menus, close-up lists and the "Outline these" lists. Add `parts.structure_order(spec, ds)` and use it everywhere `sorted(self.actors)` or the class number order is used for display. **Drawing order and ids don't change.**
4. One undo step per reorder.

### 5.2 Legend order and places (R15, R16)

1. **Legend order:** by default the legend follows the structures' order. Legend settings ▸ **Order: as the Structures panel / my own order**, with a small list with Move up/down buttons and tick boxes (a structure can be left out of the legend without hiding it).
2. **Per-part place:** each part can override the legend's position, anchor, size and columns. Store it in a **new** key, `part["overlay_place"]["legend"] = {"x", "y", "anchor", "size", "columns"}`; `part["overlays"]["legend"]` stays the word "default", "show" or "hide" (`overlays.part_choice`). Add a new control **Changes apply to: this part / the whole movie** next to the legend settings; on "this part", moving the legend on the preview stores the override. When the place changes between parts, the legend glides over the transition (or cuts at a cut).
3. **Quick places:** a menu with the 9 anchors.
4. **Stretch:** **outside the picture** (a left or right strip; the 3D picture is drawn narrower, which changes the framing, so the camera would jump between parts with and without the strip). **Labels on the structures** (each name next to its structure with a leader line, placed so labels don't overlap and don't jump from frame to frame; the existing callout layout moves labels per frame, so this needs its own design).
5. **Tests:** order respected; a per-part legend place draws there and only there; old projects draw as before.

### 5.3 Remove a structure completely (R21)

1. Structures panel ▸ right-click ▸ **Remove from this project…** (also several selected). Unlike hiding (`classes[key]["show"]`), a removed structure goes from the panel, the legend, the menus and every part, no surface is made for it, and it does not count for shadows or framing.
2. Stored as `spec["removed"] = [keys]`; the files are never changed. A **Removed (3)** row at the bottom of the panel lists them, with **Bring back**. A project with removed structures saves with `SCHEMA = 3`. Wire into `merge_settings`.
3. What used it:
   - Close-ups whose only target was removed stay in the timeline, marked "nothing to show", and are skipped, as for unloaded structures today.
   - Arrows pinned to it become pinned to their 3D spot.
   - Camera paths that follow it keep their worked-out line.
   - The removal dialog lists these before you confirm.
4. One undo step. **Tests:** removing and bringing back gives the same movie; removed structures never get a surface.

**User check:** use Move up/down to reorder structures and see the legend follow; put the legend in another place for one part only; remove a structure, then bring it back.

---

## Phase 6: locking (R9)

1. **Lock a part:** a padlock on each part's bar on the timeline and in its Movie tab heading (`part["lock"] = True`, new key; the old `part["locked"]` stays "view locked" and a locked part implies a locked view). A locked part's settings are greyed out. On the timeline it can't be moved, trimmed, split or deleted, and its arrows and text can't be edited. Moving the playhead through it and playing it work as usual.
2. **Lock an item:** arrows, text boxes, drawn shapes, the legend, the scale bar, captions and the title get **Lock** in their right-click menu (`a["lock"] = True` / `spec["overlays"][name]["lock"] = True`; check the overlay settings' shape first). A locked item can't be dragged or changed but can be selected (a small padlock shows on it in the preview, never in the movie).
3. **Lock everything:** Edit ▸ **Lock all parts** / **Unlock all**.
4. **One guard, where edits are recorded.** Many window edits change `spec` directly, so a check inside `edits.py` alone would miss them. Add `edits.locked_changes(old_spec, new_spec)`, which lists locked parts and items that differ, and call it where every edit is recorded (`MovieEditor.record` / `commit` and the other places that push to `edits.History`; find them all in the survey). If anything locked changed, put it back and say: *"Part 3 is locked. Click its padlock to change it."* Also grey out the controls, so the user rarely meets the message. Add `edits.ensure_editable(spec, part_id=None, item_id=None)` for the functions in `edits.py`, raising `UserError` with the same text.
5. **Undo:** `edits.History` stores whole snapshots, so an older edit can't be skipped on its own. Locking and unlocking are undo steps themselves. On undo and redo, restore the snapshot, with one exception: a part or item that is locked **both now and in the snapshot** keeps its current contents. The lock flag itself always comes from the snapshot, so undoing a lock unlocks, and redoing an unlock unlocks again.
6. **Tests:** every function in `edits.py` refuses a locked part; a simulated edit of each kind through the window code (part setter, timeline drag, annotation drag, overlay drag) leaves a locked part unchanged; undo past an older edit leaves a part that is still locked unchanged; undoing a lock unlocks the part.

**User check:** lock a part and try to change it every way you can; the movie is unchanged. Lock a single arrow. Unlock both.

---

## Phase 7: split anything, anywhere (R18)

Start with a short design note, `docs/dev/split.md`, and show it to the user (Stop) before the code.

1. **Model.** A split part plays a stretch of its original part's frames. Store `part["span"] = {"of": n, "from": i0, "to": i1}`: the original part's frame count and the frame range this half plays (frames are emitted with u = i/(n−1), inclusive at both ends, so fractions would repeat or drop the frame at the join). Missing means the whole part. A project with `span` saves with `SCHEMA = 3`.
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

## Phase 8: methods paragraph and settings file with every movie (R29, about 2–3 days)

Moved before the new features so every later phase adds its own sentence.

1. Next to `movie.mp4`, write `movie_settings.json`: the project's settings, the TomoReveal version, input file names and checksums.
2. Also write `movie_methods.txt` from a template, filling in only real values:

   > Movies were made with TomoReveal [version]. The tomogram ([x × y × z] voxels, [voxel size] Å per voxel) was shown as [slice style]. Surfaces were made from [segmentation file] by marching cubes, with [n] smoothing steps and softening level [s][; membranes were drawn as flat sheets [thickness] nm thick]. Movies were rendered at [width × height] pixels and [fps] frames per second and encoded as [codec].

3. Leave a blank, not a guess, for any value that is missing. Leave out a bracketed sentence whose feature isn't used.
4. Later phases add their sentences when they land: slice averaging (10.6), colour by a measurement (12), models (14).
5. The command line (Phase 17) writes them too.
6. **Done when:** every bracket is filled from the project, and a test checks the text against a known project.

**User check:** make a short movie and read the methods paragraph; is every value right?

---

## Release 3.8.0

Do the **Release step** (section 20). Release 3.8.0 = Phases 5–8.

---

## Phase 9: camera moves, rotation axes, flight paths, points (R1, R4, R5, R8, R14)

### 9.1 One way to describe a turn

New module `tomoreveal/moves.py` with one function used by overviews **and** close-ups:

```
turn_poses(fr, base_pose, move, us, lo, hi) -> [pose]
move = {"kind": "turn" | "spin" | "rock" | "wobble" | "bank" | "none",
        "axis": "z" | "x" | "y" | "screen" | "screen_side" | "view" | "object" | [x, y, z],
        "turns": number of full turns (spin), "cycles": number (rock, wobble)}
```

The angle, centre, easing and steady size come from the part's **existing** keys (`angle`, `centre`, `ease_start`, `ease_end`, `steady_zoom`), with new values where needed (centre: "shown", "object", "volume" or a point). `"screen"` keeps its meaning (the screen's up-down line).

- **Turn:** turn by an angle (for example 90°) and stop.
- **Spin:** keep turning (the "roll" of molecular viewers), any number of turns.
- **Rock:** back and forth.
- **Wobble:** the axis circles slowly, like a coin settling.
- **Bank:** the picture tilts around the viewing direction (the aircraft roll), then comes back.
- **Axes:** the volume's Z (as today, the azimuth), X, Y; the screen's up-down line or side-to-side line; the viewing direction; the **object's own long axis** (from `ds.main_axis` of the close-up's target); or a custom direction (typed, or two clicks on the picture).
- **Centre:** the middle of what is shown, the object, the whole volume, or a clicked point.

Build it on `storyboard._turn` (it already rotates around any vector) and `axis_turn_poses`. Z turns keep refitting the distance per angle as now; other axes use one distance for all angles. Old keys (`motion`, `spin_axis`, `angle`) are read as a `move` when `move` is missing, so old projects play as before. **Tests:** `test_golden_motion` unchanged; each kind ends where it should (turn ends at the angle, rock and spin end where they began).

### 9.2 Close-ups turn around any axis (R1, R14)

Close-ups get the same Camera movement choices as overviews (orbit = spin around Z), with **Axis** and **Centre**. Keep "Keep zoom steady" working for every axis (fit over all angles reached, as `animations.steady_framing` does for Z). Wiggle stays as it is. **Stop** after 9.2.

### 9.3 Better points editing (R8; refine after the user's answer to question 3)

1. **Add from the view:** navigate to a nice view, then **+ Point from this view**. This is the main way to add points, like keyframes in a video editor. **Update point from this view** replaces the selected point. (Keys from the shortcut table, for example P and U if free.)
2. **Insert where you click on the path line** (between two points), not only after the selected one.
3. **Dragging:**
   - Dragging moves the point in the plane facing the camera, without jumping in depth.
   - Hold X, Y or Z while dragging to move along that axis only (only while a point is being dragged, so these keys keep their other uses).
   - Alt moves it in depth (towards or away from the camera).
4. **Select several** points (Ctrl+click, box select) to move, delete or set their speed together. Delete and Backspace delete the selected points while the picture has the keyboard focus (on the timeline they delete the part, as now).
5. **A points table** with typed x, y, z (voxels or nm), look-at, zoom, field of view, time to the next point (seconds) and "stop here". Typing changes the path live.
6. **Reverse**, **Even out speeds**, **Smooth the path** (more or less) buttons.
7. Each drag or edit is one undo step; the path is redrawn while dragging at a reduced size (the 4.1 draft) so it never lags.
8. **Stretch:** **snap** (points sit on the surface under the mouse); a 3-arrow handle on the selected point; hovering a point shows a small picture of the view from it.
9. **Tests:** inserting on a segment gives the right index; axis-constrained drags change one coordinate only; the table round-trips.

**Stop** after 9.3.

### 9.4 Flying the camera (R4)

1. **Fly-through** preset for paths: a straight or curved flight from outside into the volume, through a gap between structures. Option **Fade structures that the camera passes through** (their opacity follows their distance to the camera, using the 1.4 fades).
2. Flights are ordinary camera paths, so their points are edited as in 9.3.
3. **Stretch (after 4.7):** **Fly mode** in the preview: W/A/S/D or the arrow keys move, Q/E down and up, the mouse looks around while the right button is held, the wheel sets the speed, Shift moves faster, Esc leaves; Fly mode takes the keyboard while it is on. **● Record** stores the camera 30 times a second and turns it into a camera path part (type `path`, source kind `"flight"`), smoothed with the existing steadiness (`paths.steady_rail`, `gaussian_in_time`) so hand shake disappears.

### 9.5 Rotation axis everywhere (R14)

The overview, close-up and object turns (11.1) use the same Axis and Centre controls from 9.1, with **View ▸ Show rotation axis** (3.6) drawing whichever axis the selected part uses. Models (14) use them when they are built.

**User check:** a close-up spinning around X; a 90° turn around Y that stops; a rock and a bank; a fly-through; adding a point from the view and dragging it along Z only; typing a point's position.

---

## Phase 10: cuts, slices and reveals (R3, R11, R22, R23, R30, R33)

### 10.1 Cuts as objects (R22)

1. New `spec["cuts"]`: a list of cuts, each `{"id", "name", "shape": "box" | "plane" | "slab" | "wedge", "box": {"x", "y", "z"}, "plane": {"point", "normal"}, "width", "angle", "applies_to": "all" | [structure keys], "keep": "inside" | "outside", "cap": "none" | "pale" | "solid", "show_frame": bool}`. A project with cuts saves with `SCHEMA = 3`. Wire cuts into `flip_spec`, `bin_spec` and `merge_settings`.
2. The existing clip box becomes the implicit first cut ("the whole tomogram", applies to everything including the slice), so old projects are unchanged.
3. **Cut only some structures:** for example cut the outer membrane open and keep the proteins inside whole.
4. **How cuts are drawn.** Each actor's mapper gets its own planes (not the shared `Renderer.cplanes`), built from the cuts that apply to it. Mapper planes keep what is inside all of them, and there are at most 6 per mapper.
   - **Box, plane and slab cuts that keep the inside** are merged with the clip box into one set of planes. Planes that cut nothing (a box face outside the shown volume) are dropped. The reveal plane is merged with the clip box face on its own axis, as the z− face is today.
   - **A wedge cut-away** (everything except a wedge) is the union of two half-spaces. Draw the structure as **two actors**, each with a convex set of planes (keep side A; keep side B but not A). The wedge adds 1 plane to the first actor and 2 to the second, on top of the clip box and the reveal plane. So it works on the GPU, also while the wedge opens, **only when the planes still fit in 6** (for example when the clip box is the whole volume and its planes are dropped, and there is no reveal). Otherwise use CPU clipping as below. Outlines and baked shadows must treat the two actors as one structure. Test: a wedge alone, a wedge with a clip box, and a wedge during a reveal each draw correctly.
   - **"Keep outside" a box, and anything needing more than 6 planes:** cut the surface on the CPU (`Renderer._clipped`, `vtkClipClosedSurface`), cached per cut position. For still cuts this is done once in the background; for a moving cut, positions are cached as they are first drawn, and the part settings say *"This cut is slow to preview while it moves."*
   - Silhouette and outline actors get the same planes (3.4 rule).
5. **Cuts panel** (in the Look tab or the right-side panel): add, name, tick which structures each cut applies to, show its frame in the preview, typed numbers as the clip box has. **Stretch:** drag a cut's faces on the picture.
6. **Per part:** each part chooses which cuts are on (`part["cuts"] = {"on": [ids]}`) and can animate a cut from a start to an end position (10.2.2).

**Stop** after 10.1.

### 10.2 Reveals through the segmentation, slices along other axes (R3, R33)

Refine with the user's example (question 1). Build these as part settings on slides and a new preset **+ Add part ▸ Reveal ▸ …**:

1. **Reveal along X, Y or Z:** today's slide reveal works along Z. Add `part["slice_axis"] = "x" | "y" | "z"` (a new name, so it isn't confused with rotation axes): the grey slice is then an XZ or YZ section (take `ds.tomo[:, j, :]` / `[:, :, i]` as the texture), and the cut that keeps "what lies above" follows that axis. Slice numbers in the label follow the axis ("x 120/708"). The slide's slice numbers (`from`, `to`) then count along that axis, so `parts.flip_spec` (which today flips them only when Z is flipped) and `parts.bin_spec` (which today clamps them to the Z range) must read `slice_axis`. Test: a slide along X, flipped in X and opened at half size, reveals the same region.
2. **Moving cut walls:** any cut can move from a start to an end position over the part (box walls opening or closing, a plane sweeping, a slab moving), with easing.
3. **Revealed behind the slice:** structures appear only on the far side of the moving slice (as now) **or** only up to it, so the segmentation builds up slice by slice behind the grey slice.
4. **Other views:** slices along X and Y are shown **in the 3D movie and preview only**; the 2D view stays on Z and says so. A full 2D slicer is in section 19.
5. **Stretch (R33): reveal along any angle.** A plane at any angle sweeps through the volume. The slice is resampled on that plane (`scipy.ndimage.map_coordinates`, cached per frame position, in a worker during preview); structures are cut with CPU clipping where the planes run out. Set the angle by typing, or by dragging the plane's normal handle in the preview.

### 10.3 Reveal the inside (R23)

1. **Cut open:** **+ Add part ▸ Close-up ▸ Cut it open**: a wedge (a quarter or an eighth cut away, angle adjustable) or a plane cut applied only to the chosen structure (for example the outer membrane of a cell or an organelle). The cut opens over the part (the wedge angle grows from 0), and what is inside stays whole. Uses the two-actor wedge of 10.1.4.
2. **Peel away:** a preset that fades the outer membrane away with the 1.4 fades, leaving the inside.

### 10.4 Caps on cut faces

1. **Pale inner face** (fast, also for moving cuts). Prototype first and show the user (Stop): surfaces are wound inwards (see `render.set_opacity`), so VTK's "back faces" are the outside, and baked shadows colour each vertex directly, which overrides a colour set on the faces. Try a second, solid-coloured actor for the inner side, or a backface property after checking which side VTK treats as back.
2. **Solid cap** (still cuts): rebuild the cut mask and close it (3.5 measured about 5 s on a large segmentation, so do it in the background (3.2) and cache it; show the pale face until it is ready).

### 10.5 Zoomed-out slice, cropped (R11; refine with question 6)

1. Per part: **Slice crop**: draw a rectangle (or type it). The slice is drawn only inside it; outside it is **hidden**, **dimmed** (set opacity) or **blurred**, with an optional outline in any colour. The camera stays where it is. Store `part["slice_crop"] = {"x": [a, b], "y": [a, b], "outside": "hide" | "dim" | "blur", "dim": 0.3, "outline": colour or None}`. Wire into `flip_spec`, `bin_spec` and `merge_settings` (which resets positions tied to the grid when the grid changes).
2. **Stretch:** an **inset**: a zoomed-in picture of the crop in a corner box with lines to the crop (a second render of every frame, composited like the layer movies).

### 10.6 Slice thickness (slice averaging, R30)

1. A **Slice thickness** setting (1, 3, 5, 7… slices; default 1 = as now) that shows the mean of the neighbouring slices, along the slice's own axis (10.2).
2. It works in the 2D view, the preview and movies. Per movie, with a per-part override.
3. Stored in the project and the settings file, and written in the methods paragraph ("slices were averaged over 5 slices, 8.8 nm").
4. A tooltip warns that it blurs detail along the slice's axis, and that figure legends should state the thickness.
5. Numbers from a test: averaging 5 slices of a 1440 × 1024 tomogram took 32 ms (one slice: 13 ms) and cut noise 2.24-fold. Cache averaged slices like the other slice textures.
6. **Tests:** an averaged slice matches `numpy.mean` over the same slices; thickness 1 gives the same pixels as 3.6.2.

**User check:** cut only the membrane and keep the proteins; a reveal along X; a box that opens over a part; a wedge cut that opens; a cropped slice in a zoomed-out view; a 5-slice average in the 2D view and in a movie.

---

## Phase 11: turning and cutting single objects (R1, R2, R20)

1. **Object turn** (a part setting in close-ups, overviews and holds: **Move an object**): one or more structures or objects (picked as for close-ups) turn while everything else stays still. Use the 9.1 move kinds and axes; the centre is the object's centre by default. Implement with the actor's user transform (`vtkActor.SetUserMatrix`) for the structure or the object's own actor (`_comp_actor`). The object is drawn without its place in the structure's surface (the "rest" mesh of `_fx_mesh`, fixed for flat sheets in 1.2), so it isn't seen twice.
   - Baked soft shadows assume still surfaces. While an object turns, draw it without baked shadows and keep the still scene's shadows as they are; show the user (Stop) before trying anything costlier.
2. **Cut and turn (R2):** an object can be cut by a box or plane **attached to the object**, so the cut piece turns with its cut face showing. Use CPU clipping (`Renderer._clipped`), cached per (object, cut), made in the background (3.2), with the caps of 10.4.
3. **Arrows pinned to a turning object** follow it: transform the anchor by the same matrix each frame.
4. **How structures come and go (R20)** (per part, under the eye's settings and close-up "Other structures"): **fade** (default, 1.4), **shrink / grow** (scale towards the object's centre, with the user transform of 11.1), **sink into the slice** (a plane cut on that structure only, with the per-actor planes of 10.1), **pop** (as before, for people who want it).
5. **Stretch:** **lift out** (the object rises out of the tomogram, turns, and optionally goes back, with an optional shadow on the slice below it); **explode** (several structures move apart from the centre and back).
6. **Tests:** the poses of the rest of the scene are unchanged during an object turn; anchors follow; the cut is closed; each come-and-go style ends fully shown or fully gone.

**User check:** turn one object in place while the rest stays still; cut it and turn the cut piece; try shrink and sink.

---

## Release 3.9.0

Do the **Release step** (section 20). Release 3.9.0 = Phases 9–11.

---

## Phase 12: surface and mesh styles, colour by measurement (R6, R32)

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
   - **a measurement of each object** (R32): size (volume, or diameter for vesicles). TomoReveal already finds separate objects; each object gets one colour from its value. Particle class and score come later, with particle lists (14, Stretch).

   Each uses a colour-blind-safe ramp by default, with a **colour key** overlay (a colour bar with the measurement's name and units, for example "vesicle diameter (nm)"). The measurement used is stated in the key and in the methods paragraph (Phase 8).
6. Styles go into presets (`gui_presets`) and per-part looks (`PART_LOOK`). Every style setting enters the frame key (4.4).
7. **Tests:** each style renders with software rendering; the outline and shadow rules still apply (mesh styles draw without baked shadows); colour by size gives the biggest object the top colour of the ramp.

**User check:** mesh and square-mesh styles; colour a membrane by distance to a protein; colour vesicles by size with a colour key.

---

## Phase 13: arrows, shapes and text (R12, R13)

### 13.1 Fills (R12)

1. Drawn ellipses and rectangles get **Fill**: none, or a colour (colour wheel) with its own opacity, plus the outline's colour and width separately.
2. New arrow shape **Block arrow**: a wide body with a big head, filled, with its own outline colour. Curved and freehand arrows can also be drawn as filled bodies (the stroke widened into a polygon).
3. **Arrowheads:** triangle (as now), open V, concave (swept back), round dot, bar. Start, end or both already exist (`heads`); head size already exists (`head`).
4. Stored in `a["style"]` with **new names**, because `fill`, `fill_opacity`, `outline` and `head` already mean other things: `shape_fill`, `shape_fill_opacity`, `outline_colour`, `outline_width`, `head_shape`.

### 13.2 Text (R13)

1. **Fonts:** list the fonts installed on the computer, found once in the background and cached in TomoReveal's folder. Scan the usual folders:
   - Linux: `/usr/share/fonts`, `~/.local/share/fonts`, `~/.fonts`
   - macOS: `/System/Library/Fonts`, `/Library/Fonts`, `~/Library/Fonts`
   - Windows: `%WINDIR%\Fonts`, `%LOCALAPPDATA%\Microsoft\Windows\Fonts`

   Read each font's family and style with Pillow (`ImageFont.truetype(...).getname()`), including every face of `.ttc` collections (by index). Group regular, bold, italic and bold italic files per family; a family without an italic file gets a slanted regular. Replace `render.get_font(px, bold)` with `fonts.get(family, px, bold, italic)`. If a project's font is missing on another computer, use the 3.6.2 search order and say so once: copy `render.get_font`'s whole list (DejaVu Sans, Arial, Helvetica, then matplotlib's own DejaVu Sans when matplotlib is installed, then Pillow's font). Leaving out the matplotlib step would change text on computers without system fonts, and with it the golden frames. Drawing stays with Pillow, so movies made without a window (Phase 17) look the same. **Do not bundle fonts** except ones under the SIL Open Font Licence, and only if the user asks.
2. **Options:**
   - family, size (points of the picture height, as today), bold, italic, underline, strike-through
   - colour, outline colour and width (text stroke), soft shadow
   - letter spacing, line spacing, alignment
   - box options (exist), padding, corner roundness
3. **Mixed styles in one text:** a small toolbar above the text field (B, I, x², x₂) styles the selected words, for example a species name such as *Selenomonas sputigena* in italic or nm² with a superscript. Store the text as **styled pieces** (`"runs": [{"text", "b", "i", "sup", "sub"}]`), not as visible marks typed in the text, so "~50 nm" and significance stars (`*`) stay as typed. Draw piece by piece with the right font for each, with line wrapping across pieces. Items without `runs` draw exactly as before.
4. **Where:** text boxes, arrow labels, captions, the title, cards, the legend (its rows and title, so species names can be italic), the colour key (Phase 12) and the scale bar label.
5. **Tests:** pieces round-trip through save and load; a missing font falls back without an error; old projects draw the same pixels (same default font); a `.ttc` file lists all its faces.

**User check:** a filled ellipse, a block arrow; a text box in another font, bold, with an italic species name; open the project on another computer without that font.

---

## Release 3.10.0

Do the **Release step** (section 20). Release 3.10.0 = Phases 12–13.

---

## Phase 14: atomic models and density maps (R7)

The core opens files you have; download by ID and particle lists are Stretch (question 10). Write a short design note first (`docs/dev/models.md`) and show it to the user (Stop): how a model fits into code that assumes a structure is a label class.

1. **What can be opened:**
   - **Density maps:** `.mrc`, `.map`, `.ccp4` and `.map.gz` (mrcfile reads them; use the copy-free reading of 2.1). Maps larger than about 1 GB: warn and offer half size.
   - **Atomic models:** `.pdb`, `.cif` / `.mmcif`, read with **gemmi** (conda-forge, MPL-2.0; add it now to `environment.yml`, `pyproject.toml`, the installers and the README).
   - **Meshes:** `.obj`, `.stl`, `.ply`, `.vtk` (PyVista reads them), for example surfaces saved from ChimeraX.
   - These are added as **models**, never as tomograms or segmentations.
2. **Size, place and hand:** models are in Å; the tomogram has a voxel size (`overlays.voxel_size`, Å). Scale = model Å ÷ tomogram Å per voxel, also after Size: half/quarter. If the voxel size is unknown, ask for it (as for scale bars). **A model follows the tomogram's flip** (Flip mirrors the tomogram; a model that doesn't follow it becomes a mirror-image protein): test with a chiral model whose hand is known. Place a model by:
   - clicking a spot on a structure;
   - **Place on the surface:** the model's chosen axis follows the surface normal at that spot, for example a complex standing on a membrane;
   - typing position (voxels or nm) and rotation (X, Y, Z degrees).
3. **How it looks:**
   - **Atomic models:**
     - **molecular surface** (the default): Gaussian density of the atoms at a chosen resolution (for example 8 Å), computed with NumPy/SciPy on a grid in the background and drawn as a surface;
     - **backbone tube**: a smooth tube through the Cα atoms of each chain;
     - **atoms as balls**: with a limit, and a warning above about 200,000 atoms.
     - Colour by chain or one colour.
   - **Maps:** surface at a contour level (a slider, starting from a level that encloses a sensible volume) and the same smoothing as structures.
   - All surface styles of Phase 12 apply.
4. **In the movie:** a model behaves like a structure, with keys `model:<id>`: a legend row, an eye per part, the 1.4 fades, a close-up target, an arrow anchor, a cut target, an object to turn (Phase 11) with the Axis and Centre controls of 9.1. Shadows, framing, objects and close-ups work from voxels today, so **voxelise the model's surface into a cropped label mask** (with its offset in the tomogram) and let the existing code use it; list in the design note any place where that doesn't work.
5. **Project file:** `spec["models"]`: path plus relpath, size and fingerprint (as data files), never the model data. Models are found again like data files when a project moves. Wire into `flip_spec`, `bin_spec` and `merge_settings`. A project with models saves with `SCHEMA = 3`. The methods paragraph names the model file.
6. **Stretch:**
   - **Download by ID:** File ▸ **Get a structure by ID…**: a PDB ID or an EMDB ID. Show the address and ask before connecting the first time. HTTPS with a timeout, cached in TomoReveal's folder (`models/`). Check the current download addresses of RCSB and EMDB when building it; test the download code only with a fake server. Store the source and ID in the project; add the credit line ("PDB 7K00", "EMD-1234") to the model's legend text; start a map's contour at the level stored with the EMDB entry.
   - **Particle lists:** place copies from CSV `x, y, z[, rot, tilt, psi]` (voxels or Å) and RELION `.star` (`rlnCoordinateX/Y/Z`, `rlnAngleRot/Tilt/Psi`). Conventions differ (RELION 3 and 5 coordinates, Dynamo's ZXZ angles, Warp; binning and flips), so support one program first, the one the user names, and test it against one known orientation from the user. Copies share one surface. Particle class and score feed "colour by a measurement" (Phase 12).
   - A 3-axis drag handle to place models.
7. **Tests:** Å → voxel scaling; a map's surface lands where its origin says; a small test PDB (written by the test, not downloaded) gives a surface; a flipped project mirrors the model's place, not its hand.

**User check:** open a PDB file and an EMDB map you have, place it on a membrane, give it a legend row; check its hand is right in a flipped tomogram.

---

## Phase 15: export and import parts (R25)

1. **Export parts:** select parts on the timeline (Shift/Ctrl+click), then right-click ▸ **Export parts…** writes `name.trparts` (UTF-8 JSON):

   ```
   {"format": "tomoreveal-parts", "schema": 1, "app": "<version>",
    "source": {"project": name, "data": [file entries with fingerprints], "grid": [nz, ny, nx], "voxel_A": ..., "flip": ..., "bin": ...},
    "structures": {key: {"name", "colour"}}, "parts": [...], "annotations": [... only those shown in these parts ...],
    "cuts": [... used ...], "models": [... used ...], "look": {... only if "include the look" is ticked ...}}
   ```

   Card pictures are copied next to the file (`name_files/`), as card pictures are handled in projects.
2. **Import parts:** File ▸ **Import parts…** (or drag a `.trparts` onto the timeline). The parts go after the part under the playhead, with new ids.
3. **Matching step** (a dialog, skipped when everything matches):
   - **Structures:** each structure key in the file matched to one here, by key, then name, then colour; unmatched ones can be chosen from a list or left out.
   - **Positions:** the same tomogram at another size or flip is handled with the existing `parts.flip_spec`, `parts.bin_spec` and `parts.merge_settings` (that is why every new key is wired into them). A different tomogram: **keep voxel positions / scale to the new volume / relative to the clip box**, applied to camera points, arrows, cuts, slices (slice numbers scale with the axis length) and model places.
   - **Look:** keep this project's look, or take the file's.
4. **Stretch:** **copy and paste between windows** (Ctrl+C / Ctrl+V of selected parts, with the same JSON on the clipboard as `application/x-tomoreveal-parts` plus plain text); a **video clip part** (**+ Add part ▸ Video clip…**: a finished movie file in the timeline, read with imageio-ffmpeg, scaled to the movie's size, with transitions like any part, trimmed and split but not edited inside).
5. **Tests:** export then import into the same project gives the same per-frame keys; import onto a binned or flipped copy of the data puts the arrows on the same structures; unknown keys survive a round trip.

**User check:** export two parts, import them into a new project with the same tomogram, and keep editing.

---

## Release 3.11.0

Do the **Release step** (section 20). Release 3.11.0 = Phases 14–15.

---

## Phase 16: re-make only the changed parts of a movie (R27, 1–2 weeks)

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

## Phase 17: movies from the command line and on a cluster; faster final render (R28, R43, 1–2 weeks)

### 17.1 Command line

1. Move what the window does before a movie into a module without the window: score thresholds (`gui.thresholds_wanted` / `set_thresholds`), surface settings including flat sheets (`gui._wanted_params`, `swap_surfaces`). The window then calls the new module.
2. Add `tomoreveal render project.tomoreveal` to `cli.py` (and to the list of first words in `cli.main`). It loads the project, runs `build_plan` and renders without opening a window, writing the settings file and the methods paragraph (Phase 8).
3. **Test:** a project rendered from the command line equals the same project rendered by the window (raw frames).

### 17.2 Split across processes, on Spartan

1. `tomoreveal render project --prepare` builds every surface into the shared surface cache and writes the number of pieces N to a file next to the output (and prints it). Run it once before the array, so the array's tasks don't all build surfaces at the same time.
2. `--piece N` renders one piece (from the pieces of Phase 16). Pieces count **from 0**. In a Slurm job array submitted with `--array=0-(N−1)`, `N` is `$SLURM_ARRAY_TASK_ID`, so no claim files are needed. A piece number out of range stops with a clear message.
3. `--join` joins the finished pieces into the movie, and says which pieces are missing if any are.
4. Write an example Slurm script (`docs/examples/spartan_render.slurm`). The array's size must be fixed when it is submitted, but N is only known after `--prepare`, so the **prepare job itself submits** the job array (`sbatch --array=0-(N−1)`) and then the join job with a dependency on the array. Set `LP_NUM_THREADS` (software rendering threads) to `$SLURM_CPUS_PER_TASK`. Each task needs memory for the whole tomogram: say so in the script, with the number from `--prepare`. Software rendering (OSMesa) by default.
5. **Done when:** a project rendered in 4 pieces by 4 processes on one machine matches a single render (raw frames). Running it on Spartan is the user's check.
6. **Stretch:** a **render queue** (Movie ▸ **Add to render queue** writes to a queue file that `tomoreveal render --queue` works through, for example a talk version and a short version overnight).

### 17.3 Faster final render (R43)

Measure each one first; keep only those that help.

1. **Draw and encode at once:** encode in the FFmpeg process or a worker thread while the main thread draws the next frame.
2. **Faster surfaces:** VTK's Flying Edges (`vtkFlyingEdges3D`) and multi-threaded filters for building surfaces, if they give the same surfaces (compare meshes; if they don't, offer it as an option and bump `surface_cache.VERSION`).
3. **Stretch (needs hardware Claude Code doesn't have; the user tests):** GPU encoding with NVENC where the installed FFmpeg has it (the one from imageio-ffmpeg may not), with the CPU encoder as the fallback; GPU rendering without a window through EGL instead of OSMesa, where the VTK build and the computer support it (on Spartan this needs a GPU job).

**User check:** make a movie from the command line; if you use Spartan, run the example script there.

---

## Phase 18: 3D model export (R31)

1. File ▸ Export ▸ **3D model (GLB)**: the scene as shown in the current part: structures, their colours and styles, models, cuts as clipped surfaces, the slice as a textured plane. Arrows and text are left out (the dialog says so). Use the glTF export that comes with VTK/PyVista (check it in the survey; no new packages).
2. Reduce triangles first, with a choice of detail level, in the background with a progress bar. In a test, 6.0 M → 0.3 M triangles took 57–88 s; GLB 9.6 MB.
3. **Stretch:** **Web page (HTML)** export (HTML 7.6 MB in the same test). It needs extra packages (trame-pyvista, trame-vtk, nest_asyncio2) as an optional install, with a clear message if they're missing.
4. **Risk:** reducing triangles loses fine detail; journals differ on 3D supplements.
5. **Done when:** an exported GLB opens in a viewer with the same colours as in the app (the user's check).

---

## Release 3.12.0

Do the **Release step** (section 20). Release 3.12.0 = Phases 16–18.

---

## 19. Stretch items and later ideas

### Stretch items (in their phases; do only when the core is accepted and the user asks)

- 4.7: the live 3D view (and, from 4.6, the NVIDIA-only speed-up)
- 5.2.4: the legend outside the picture; labels on the structures
- 7.7: splitting paths and cards; the razor tool; split all lanes
- 9.3.8: snap; the 3-arrow handle; hover pictures
- 9.4.3: keyboard flying and recording (after 4.7)
- 10.1.5: dragging cut faces
- 10.2.5: reveal along any angle
- 10.5.2: the inset
- 11.5: lift out; explode
- 14.6: download by ID; particle lists; the 3-axis handle
- 15.4: copy and paste between windows; the video clip part
- 17.2.6: the render queue
- 17.3.3: NVENC; EGL
- 18.3: web page export

### Later: ideas with no phase yet

Kept here so they aren't lost. Each needs its own plan before work starts.

| Idea | Learned from | Notes |
|---|---|---|
| Volume rendering for dense features (R34) | several 3D apps | The cropped tomogram drawn as a see-through volume (GPU ray cast) with a contrast ramp, for granules or gold. Raw tomograms look foggy; needs graphics memory; can't be tested with software rendering; volumes don't write depth, so outlines and the depth fade need work |
| A full 2D slicer at any angle | a tomography slicer | Phase 10 shows other slices in 3D only; the 2D view, segmentation fill and scale bar all assume Z slices |
| Stereo 3D or VR | several 3D apps | Low priority |
| Write the movie as plain text, turned into timeline parts and back | 3Dscript for Fiji (Schmid et al. 2019, Nature Methods, [doi:10.1038/s41592-019-0359-1](https://doi.org/10.1038/s41592-019-0359-1)) | Needs a strict, documented grammar and clear errors (example below) |
| Pictures on each timeline part | video editors | Cache them and draw them in the background; can reuse the kept frames of 4.4 |
| Shareable project bundle: project file, small derived files and a list of the large data files, with relative paths | Neuroglancer's JSON state, MolViewSpec | Builds on the `.trparts` format of Phase 15 |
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

## 20. The Release step (after Phases 4, 8, 11, 13, 15 and 18)

1. README: a section per new feature with one picture each, made from the demo data (as `docs/images` are now), not from user data or downloaded movies. For 3.7.0, a short "Faster window" section with the before and after numbers.
2. `help_texts.py`: tooltips for every new control.
3. `CHANGELOG.md`, in the existing style, starting with **What older projects notice**. This includes every change that alters old movies (Phase 1's fixes do), so the user knows.
4. Update `docs/dev/camera-and-transforms.md` (moves, object transforms, models, cuts, slices along other axes) and `docs/dev/performance.md` where the release touched them.
5. **Benchmarks:** the user runs them on their own computer, the previous release and this one back to back (`asv continuous`). Timing noise is 10–30 %, so only a job more than 25 % slower needs a look; reasons go into `performance.md`.
6. Version in `common.py`, README and change log.
7. Run the full test suite, the installer on Linux, and `tomoreveal --diagnose`.
8. **Hand-off to the user:** try the release on Windows (and macOS if available), re-record `tests/golden_frames_win.npz` on Windows if the golden frames changed, and go through the release's manual checklist below.

---

## Manual checklists for the user

### 3.7.0

- [ ] A movie made with the playhead in a close-up: no stray shadows in other parts.
- [ ] A flat membrane looks the same in every part and close-up; making it no longer freezes or crashes the window.
- [ ] Opening your largest session uses less memory than in 3.6.2; nothing long freezes the window.
- [ ] Turning the view in the Soft look follows the mouse; the full picture appears when you stop; scrubbing back over a stretch is instant.
- [ ] Hiding a structure in one part: its legend row closes up, and nearby shadows don't jump.

### 3.8.0

- [ ] Put structures in a new order; the legend follows. Put the legend in another place for one part only.
- [ ] Remove a structure completely, then bring it back.
- [ ] Lock a part: nothing in it can be changed. Lock a single arrow. Unlock both.
- [ ] Split a close-up and a spinning overview in the middle: the movie looks the same.
- [ ] Every movie has a settings file and a methods paragraph with no guessed values.

### 3.9.0

- [ ] A close-up spinning around X, a 90° turn around Y, a rock, a bank; a fly-through.
- [ ] Add a path point from the view; drag one along Z only; type a point's position.
- [ ] Cut only the outer membrane; a reveal along X; open a box over a part; a wedge cut-away.
- [ ] A cropped slice in a zoomed-out view; a 5-slice average.
- [ ] Turn one object in place while the rest stays still; cut it and turn the cut piece; let a structure shrink away and another sink into the slice.

### 3.10.0

- [ ] Mesh and square-mesh styles; colour a membrane by distance to a protein; colour vesicles by size with a colour key.
- [ ] A filled ellipse, a block arrow; a text box in another font, bold, with an italic species name.

### 3.11.0

- [ ] Open a PDB file and an EMDB map, place it on a membrane, give it a legend row; its hand is right in a flipped tomogram.
- [ ] Export two parts, import them into a new project with the same tomogram, and keep editing.

### 3.12.0

- [ ] Change one part's look and make the movie again: only that part is made again, and the movie looks the same.
- [ ] Make a movie from the command line; on Spartan, in pieces, then joined.
- [ ] Export a GLB file and open it in a viewer.

---

## Sources

From the improvement plan; these are the "how they behave" references for the no-copied-code rule.

- [Blender manual: render output, Overwrite and Placeholders](https://docs.blender.org/manual/en/4.1/render/output/properties/output.html)
- [DaVinci Resolve render cache (CineD)](https://www.cined.com/boost-davinci-resolve-performance/)
- [napari benchmarks with airspeed velocity](https://napari.github.io/dev/developers/contributing/performance/benchmarks.html)
- [IMOD 3dmod Slicer window](https://bio3d.colorado.edu/imod/betaDoc/3dmodHelp/slicer.html)
- [ChimeraX color command](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/color.html) and [Render by Attribute](https://plato.cgl.ucsf.edu/chimerax/docs/user/tools/render.html)
- Schmid et al. (2019) [3Dscript](https://doi.org/10.1038/s41592-019-0359-1), Nature Methods
- [ParaView Python trace (Kitware)](https://www.kitware.com/new-in-paraview-python-trace-on-the-fly/)
- [Neuroglancer JSON viewer state (Allen Institute primer)](https://alleninstitute.github.io/CCF-MAP/docs/neuroglancer_primer.html)
- [MolViewSpec (Nucleic Acids Research, 2025)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12230705/)
- [PyVista export_html](https://docs.pyvista.org/api/plotting/_autosummary/pyvista.plotter.export_html)
- [napari plugin manifest](https://napari.github.io/dev/plugins/technical_references/manifest.html)

---

## What the review changed

The combined plan was checked three ways on 5 Dec 2026: against the code, against the three source documents, and for assumptions that would make steps much larger than they look. The main changes:

- **Releases:** one 3.7.0 at the very end became six smaller releases, the first right after the bug fixes and the smoother window.
- **Hand-offs:** Claude Code can't see the window, the user's data, Windows, macOS, graphics cards or Spartan, so every phase ends with pictures and a User check for the user.
- **Stretch items:** large one-line items (keyboard flying, any-angle reveals, insets, labels on structures, download by ID, particle lists, copy/paste between windows, the web page, volume rendering and others) are marked Stretch, not dropped.
- **Cuts:** every actor already uses all 6 clipping planes, and planes can't "keep the outside", so cuts now merge planes, draw wedges as two actors, and use CPU clipping for the rest.
- **Caches:** `state_key` only describes what moves, so the keys for kept frames (4.4) and movie pieces (16) now include every setting a frame reads, with a test that walks all settings.
- **Corrected facts:**
  - the R24 lead (which caches are really unguarded; the window makes movies through `MovieJob`);
  - R10 (also the "rest" mesh and project loading);
  - the outline copy (200,000 triangles, not 1.25 M);
  - `PartsPanel.set`;
  - `Renderer._clipped`;
  - the inward-wound surfaces;
  - the existing preview timer.
- **Name clashes avoided:** arrow style names, the per-part legend place, the slice axis key, and shortcuts (`S`, `Delete`, `Ctrl+Shift+S`).
- **New rules:**
  - safe saving for older versions (`SCHEMA = 3` only when needed);
  - wiring new positions into flip and size changes;
  - one picture-comparison helper;
  - locking checked where edits are recorded.
- **Order:** the methods paragraph moved early, so later phases add their sentences; the per-part flat-sheet choice moved after Phase 3; the "how it goes" choices moved after cuts and object turns.

A fourth check (a code review of the plan's changes) then fixed ten more points:
- a damaged MRC file must still give a clear message (2.1);
- flat-sheet pieces must be closed for cut caps (1.2);
- undoing a lock must unlock (6.5);
- slide numbers along X or Y must follow flips and sizes, and the slice crop must go through `merge_settings` (10.2, 10.5);
- the wedge only fits on the GPU when the planes allow (10.1);
- the full 3.6.2 font search order, including matplotlib's font (13.2);
- `handoff/` must be added to `.gitignore` (Phase 0);
- continuing a stopped movie keeps working with reuse switched off (16.1);
- piece keys leave out part ids (16.6);
- the prepare job submits the Slurm array, because the number of pieces is only known then (17.2).
