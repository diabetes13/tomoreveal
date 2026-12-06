# PLAN-3.7 survey (Phase 0.1)

Written on 2026-12-06 from the code at `e86c41d` (3.6.2; the commits after it on this branch change only the plan and
these files). Everything here was checked in the code; where it is a **lead**, Phase 1 or the phase named confirms it
with a test first.

## 1. The requests, the functions they change, and names that differ

**Names.** Every function, class and module the plan names exists under that name, with three differences:

| In the plan | In the code |
|---|---|
| `Renderer._slice_key` (code-notes, R24) | not a method: an attribute `Renderer._slice_key`, set in `Renderer` at `key = (k, tuple(con), inv, id(ds.tomo))`, read by the shadow keys and reset by `Studio` |
| `test_match_cropped_at_import` uses `match_template` (R26) | yes: `skimage.feature.match_template`, called from `matching.match_volume` |
| the 4.4 "frame key" | does not exist yet (new in 4.4). Today `storyboard.state_key` (what changes from frame to frame) and `encode.settings_hash` (all settings at once) |

The plan's other names (146 checked by script: `render.Renderer._use_surfaces`, `_comp_actor`, `_fx_mesh`, `_clipped`,
`_silhouette`, `annotate`; `volumes.Dataset.comp_mesh`, `surface`, `build_meshes`, `label_stats`, `load_volume`,
`clean_labels`, `FLAT`; `flat_membrane.flat_surface`; `project._load_into`, `SCHEMA`; `picture_looks._apply_baked_shadows`,
`_outlines_and_fade`; `look.BakedShadows`; `movie.MovieJob`, `movie_frames`, `render_movie`; `gui_render.movie_steps`;
`storyboard.HIDE_FADE`, `axis_turn_poses`, `_turn`, `clip_box`, `state_key`; `animations.closeup_animation`;
`annotations._solid_arrow`; `render.get_font`; `camera.pose_camera`; `edits.split_part`, `History`;
`gui_movie.PartsPanel.set`, `MovieEditor.record` / `commit`; `gui.Main.locked_part`, `schedule`, `thresholds_wanted`,
`set_thresholds`, `_wanted_params`, `swap_surfaces`, `ask_resume`; `encode.settings_hash`, `CHUNK_FRAMES`, `read_partial`,
`join`; `parts.flip_spec`, `bin_spec`, `merge_settings`; `frame_passes.PART_LOOK`; `picking._shown_args`) match. The window
class is `gui.Main` (made inside `build_gui`), the part list `gui_movie.PartsPanel`, the editor `gui_movie.MovieEditor`,
the timeline `gui_timeline.TimelineCanvas`, the File menu `gui_project.ProjectManager`.

**Leads checked in the code (not yet proven by a test):**
- R10: `project._load_into` restores `min_object_voxels`, `smoothing`, `soften`, `detail`, but **not `flat`**. Confirmed by reading.
- R26: `volumes.load_volume` does `a = np.array(m.data)` (a full copy). Confirmed.
- R26: the pip VTK used here runs its filters on one core: `vtkSMPTools().GetBackend()` is `Sequential`. The user's conda-forge VTK is still to check (`--diagnose` could print it; Phase 2).
- `cli.cmd_movie` exists, but makes a movie from data files and options, not from a saved project (R28 is still needed).

| Request | Phase | Functions to change (start here) |
|---|---|---|
| R1 rotate objects on X/Y/Z | 9, 11 | `storyboard.axis_turn_poses`, `_turn`, `build_plan` (overview `ov`); `animations.closeup_animation`, `steady_framing`; `gui_movie.PartsPanel` (spin axis row) |
| R2 cut one object and turn it | 11 | `render.Renderer._comp_actor`, `_clipped`; actor user matrix in `Renderer`; `storyboard` focus branch |
| R3 reveal through the slices | 10 | `storyboard.clip_box`, `build_plan`; `render.Renderer.plane`, `cplanes` |
| R4 fly | 9 | `paths.points_poses`, `path_poses`, `steady_follow_poses`; `gui_paths` |
| R5 roll / turn / rock | 9 | `storyboard.axis_turn_poses`, `transitions.lerp_pose`, `camera.pose_camera` (bank = up vector) |
| R6 surface styles | 12 | `look.LOOKS`, `look_appearance`; `picture_looks`; `render.Renderer` actor properties; `gui_look` |
| R7 models | 14 | new module; `studio.Studio.add_files`, `volumes.Dataset`; `parts.flip_spec` / `bin_spec` |
| R8 path points | 9 | `gui_paths`, `gui.Main.on_click` (path editor branch), `picking` (`pick_point`, mixed into `Renderer`), `paths.points_poses` |
| R9 lock | 6 | `gui_movie.PartsPanel.set`, `MovieEditor.record` / `commit`; `gui_navigate.Navigator`; `gui_annotations`; `gui_overlays`; `gui_timeline.TimelineCanvas` commands; today's view lock `gui.Main.locked_part` |
| R10 flat sheets in the wrong parts | 1 | `render.Renderer._use_surfaces`, `_comp_actor`, `_fx_mesh`; `volumes.Dataset.comp_mesh`; `project._load_into` |
| R11 cropped slice | 10 | `render.Renderer` slice drawing (`_slice_key`, `img`), `storyboard.clip_box` |
| R12 filled shapes | 13 | `annotations._drawn`, `_solid_arrow`, `_Draw`; `gui_drawing`; `gui_annotations` |
| R13 fonts | 13 | `render.get_font`; `annotations._text`; `overlays.Painter` |
| R14 rotation axis | 9 | `storyboard.build_plan` (`ov`: refits every frame of a Z spin), `axis_turn_poses`; `gui_movie.PartsPanel` |
| R15 legend places | 5 | `render.Renderer.annotate` (legend rows), `overlays.place`, `anchor_for`, `set_item` |
| R16 legend gaps / order | 1, 5 | `render.Renderer.annotate` (`items["legend"]["fixed"]` rows, `sorted(self.actors)`); `gui.Main` struct grid |
| R17 structure order | 5 | `gui.Main` Structures panel (`struct_grid`, a `QGridLayout`), `render.Renderer.annotate`, `explore.structure_layers` |
| R18 split anywhere | 7 | `edits.split_part`, `_split_annotations`; `gui_movie.MovieEditor.split`, `split_closeup`; `gui_timeline.TimelineCanvas` (`S`) |
| R19 flat membranes slow / crash | 3 | `flat_membrane.flat_surface`; `volumes.surface`, `Dataset._mesh`; `gui.Main` surface worker (`_surf_worker`), `gui_render` worker |
| R20 show / hide transitions | 1 | `storyboard.HIDE_FADE` and the fades below it; `picture_looks._apply_baked_shadows`; depth peeling in `render.Renderer`; `picture_looks._outlines_and_fade` |
| R21 remove structures | 5 | `parts.class_spec`, `merge_settings`; `volumes.Dataset.classes`; `gui.Main` Structures panel |
| R22 clip some structures | 10 | `render.Renderer.cplanes`, `plane`, `_clipped` (CPU clipping) |
| R23 cut open | 10 | `render.Renderer._clipped`; close-up cut effect in `_fx_mesh` |
| R24 shadows spread | 1 | `picture_looks._apply_baked_shadows` (`act._ao_key` holds `id(f)`), `render.Renderer._slice_key` (`id(ds.tomo)`); shared `Studio.ren` between preview and `movie.movie_frames` |
| R25 export / import parts | 15 | `parts.merge_settings`, `flip_spec`, `bin_spec`; `project.read_project`, `migrate_project`; `edits.insert_part` |
| R26 quick speed | 0, 2 | `volumes.load_volume`, `volumes.surface` (`compute_normals(consistent_normals=True)`), VTK SMP backend; `tests/test_core.py::test_match_cropped_at_import` |
| R27 render cache | 16 | `encode.settings_hash`, `ChunkedWriter`, `read_partial`, `join`; `movie.movie_frames` |
| R28 command line / cluster | 17 | `cli.build_parser`, `main` (new `render` command); `project.load_into`; window-only steps to move out: `gui.Main.thresholds_wanted` / `set_thresholds`, `_wanted_params`, `swap_surfaces` |
| R29 methods paragraph | 8 | `movie.render_movie` / `MovieJob` (write next to the movie); `encode.output_paths` |
| R30 slice averaging | 10 | `render.Renderer` slice image (`_slice_key`), `explore.grey_slice` |
| R31 GLB export | 18 | `render.Renderer` actors → `pyvista` export; `gui_export` |
| R32 colour by measurement | 12 | `volumes.Dataset.label_stats`; `render.Renderer` scalars; legend in `annotate` |
| R33 slices at any angle | 10 | `render.Renderer` slice plane and image; assumes Z today (`_slice_key`, `img`) |
| R35 benchmarks | 0 | `benchmarks/` (added in Phase 0) |
| R36 rough while moving | 4.1 | `gui.Main.schedule`, `do_preview`; `gui_navigate.Navigator` drag; `render.Renderer.draw(aa=…)` |
| R37 newest request only | 4.2 | `gui.Main.schedule` (one `self.req`, one single-shot timer: partly there) |
| R38 simpler surfaces while moving | 4.3 | `render.Renderer._silhouette`, `volumes.Dataset` detail 2 surfaces |
| R39 keep drawn frames | 4.4 | new frame store; `storyboard.state_key`; `picking._shown_args`, `shown_rects`, `shown_path` |
| R40 effects off the main thread | 4.5 | `picture_looks._outlines_and_fade` (VTK id pass + NumPy) |
| R41 no freeze in long jobs | 3.2 | `gui.Main.run_job` (`gui_widgets.Worker`, a `QThread`), `_loaded` (renderer made on the main thread), surface worker in `gui_render` |
| R42 live 3D view | 4.7 | `gui_widgets` preview widget; overlays work on the 2D picture today |
| R43 faster final render | 17.3 | `encode.video_args`, `_codec_args`, `Pipe`; `movie.movie_frames` |

## 2. Long steps that block the window (R41)

Measured with `benchmarks/window_stalls.py` (new): a 10 ms timer on the window's thread; the longest gap between two of
its runs is how long the window was frozen. Demo data, window off-screen, software rendering (llvmpipe) on a 4-core
cloud computer, no surface disk cache.

| Step | Demo: longest freeze | Demo: took | Demo ×2 (8 × voxels): longest freeze | ×2: took |
|---|---|---|---|---|
| Open the tomogram and labels (surfaces made) | 0.96 s | 2.64 s | **3.56 s** | 8.66 s |
| First preview after opening | 0.23 s | 0.28 s | 0.89 s | 0.94 s |
| Smoother surface: vesicles to "more" | 0.24 s | 1.24 s | 0.98 s | 6.43 s |
| Detail: membrane to half | 0.23 s | 0.95 s | 0.93 s | 2.90 s |
| Detail: membrane back to full (surface kept) | 0.24 s | 0.92 s | 0.93 s | 2.47 s |
| Flat sheet: membrane | 0.30 s | 11.2 s | 1.45 s | **81.6 s** |
| Size: half | 0.29 s | 2.03 s | 0.84 s | 16.3 s |
| Size: full again | 0.62 s | 0.88 s | **3.95 s** | 4.46 s |
| Explore: open the tab, 10 slices on (2D) | 0.01 s | 0.10 s | 0.02 s | 0.14 s |
| Explore: 5 slices on in 3D | 1.06 s | 3.31 s | **4.30 s** | 13.3 s |

What this says:
- The long work itself already runs in worker threads: the surface steps take seconds, but freeze the window for
  about one preview frame each (the redraw on the main thread). The freezes that grow with the data are **opening**,
  **going back to full size** and **Explore in 3D**. Opening and changing size make the renderer and the actors on the
  main thread after the worker (`gui.Main._loaded`); Explore in 3D draws each slice on the main thread with no rough
  picture first (Phase 4).
- The flat sheet does not freeze the window here, but it is slow (82 s at 8 × the voxels, against 6 s for a
  "more" smoothed surface) and holds Python's lock while it works, so the window answers late. The crash of R19 did not
  happen on this data and this computer; Phase 3 needs the user's own data (question 14) to reproduce it.
- Numbers from the user's computer with a graphics card will differ: drawing is faster there, surface work about the same.
- An earlier run of this script seemed to hang at "Size: half". It was waiting for the answer to "restore the
  autosave?" left by a run that had been stopped. The script now uses a data folder of its own, as the tests do.

Another finding: Help ▸ Performance ▸ "Time one movie frame" (`diagnose.frame_steps`) shows **0.000 s** for
"drawing the 3D scene" with VTK 9.7 (it looks for a profiled function named `Render`, which this VTK does not report
under that name), so the drawing time ends up in "everything else". See `docs/dev/performance.md`. To fix in Phase 2 or 4.

## 3. Where each new project key has to be wired

Every new key goes through the same places. The table is the checklist for Phases 5–15 (rules: *positions follow flips
and sizes*, *every new setting changes the frame key*, *every new edit passes the lock guard*, *requires*).

| Place | What it does | Code |
|---|---|---|
| Flip | moves points, boxes and slice numbers when the volume is flipped | `parts.flip_spec` (its `pt`, `offset` helpers) |
| Size | scales them for "Open smaller" | `parts.bin_spec` (its `pt` helper, clamped to the new grid) |
| Merge | keeps settings when the data changes; drops grid-bound ones on a new grid | `parts.merge_settings` (`same_grid=False` branch) |
| Older settings | fills in missing keys | `parts.migrate_spec`, `project.migrate_project` |
| Frame key | decides whether a frame must be drawn again | `storyboard.state_key` today; the 4.4 frame key after Phase 4 |
| Movie fingerprint | decides whether a stopped movie can be continued | `encode.settings_hash` (covers the whole spec: new keys are in it without work) |
| Lock guard | refuses edits to locked parts | new in Phase 6; edit paths: `PartsPanel.set`, `MovieEditor.record` / `commit`, `Navigator` (view edits), `gui_annotations.commit`, `gui_overlays`, `TimelineCanvas` commands |
| `requires` | refuses projects in versions that don't know a feature | new in Phase 5, in `project.py` where it writes `schema=SCHEMA` (today: always) |
| Project without the window | the command line and `project._load_into` must restore the key too | `project._load_into` (today misses `flat`) |

| New key (phase) | Flip | Size | Merge | Frame key | Lock | `requires` |
|---|---|---|---|---|---|---|
| `order` (5) | – | – | keep keys still loaded | yes | movie-wide (status note) | – |
| `removed` (5) | – | – | keep | yes | movie-wide | `removed` |
| legend place (5) | – (screen position) | – | keep | yes | movie-wide | – |
| part lock (6) | – | – | keep | no (not drawn) | – | – |
| span / `split_from` (7) | – | – | keep | yes | guarded | `span` |
| path points (9) | yes | yes | drop on a new grid | yes | guarded | – |
| turn axis and centre (9, 11) | yes (axis sign too) | centre yes | drop centre on a new grid | yes | guarded | – |
| cuts (10) | yes (planes: point and normal) | yes | drop on a new grid | yes | guarded | `cuts` |
| slice crop, `slice_axis`, thickness (10) | yes | yes | drop on a new grid | yes | guarded | with cuts |
| surface styles (12) | – | – | keep | yes | guarded | – |
| `shape_fill`, fonts (13) | – | – | keep | yes | guarded | – |
| models (14) | yes (and the hand) | yes | keep the file reference | yes | guarded | `models` |
| `part_flat_sheet` (3) | – | – | keep | yes | guarded | `part_flat_sheet` |

## 4. Keyboard shortcuts

In `docs/dev/shortcuts.md`, checked against the code by `tests/test_shortcuts_table.py`. One finding: **undo and redo
keys work only while the timeline has the focus**, although the buttons' tooltips name them.

## 5. Licences of the new dependencies (0.2 step 8)

Read from each package's own metadata (the wheel's `METADATA`), 2026-12-06.

| Package | Version seen | Licence | Use | Note |
|---|---|---|---|---|
| psutil | 7.2.2 | BSD-3-Clause | Phase 3 (memory checks) | permissive |
| gemmi | 0.7.5 | MPL-2.0 (or LGPL-3.0) | Phase 14 (models) | weak copyleft: fine as an unchanged dependency |
| trame | 4.0.0 | Apache-2.0 | HTML export (Stretch, optional) | permissive |
| trame-vtk | 2.11.17 | BSD | HTML export (Stretch, optional) | permissive |
| trame-pyvista | 0.3.6 | MIT | HTML export (Stretch, optional) | permissive |
| nest_asyncio2 | 1.7.4 | BSD | HTML export (Stretch, optional) | permissive |
| asv | 0.6.6 | BSD-3-Clause | benchmarks (development tool only) | not an app dependency |
| CuPy (`cupy-cuda12x`) | 14.2.0 | MIT | Stretch (4.6) | needs NVIDIA's CUDA libraries, which have their own NVIDIA licence: optional only |
| FFmpeg with NVENC | – | LGPL-2.1+ (GPL with x264) | Stretch (17.3) | NVENC itself needs no `--enable-nonfree`; the NVIDIA headers are MIT. TomoReveal already uses x264 (GPL) through `imageio-ffmpeg`, so nothing changes |
| VTK with EGL | – | BSD-3-Clause | Stretch (17.3) | EGL comes from the graphics driver |

Not checked here: whether each is on conda-forge under the same name (conda is not reachable from this computer). The
user can check with `conda search -c conda-forge gemmi psutil trame trame-vtk trame-pyvista nest-asyncio2`.
