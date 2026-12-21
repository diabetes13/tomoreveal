# Performance (3.6 baselines, phase 0.4)

User's machine: NVIDIA GeForce RTX 4070 SUPER (VTK `vtkXOpenGLRenderWindow`, "NVIDIA GeForce RTX 4070 SUPER/PCIe/SSE2"),
24 cores, 60 GB RAM. Measured on 2026-11-25 at `ff5d253`, files on the internal NVMe disk (in the page cache).

## Synthetic 1.5 GB volume (300 × 1250 × 1000 float32 + int16 labels, 3 structures, 2.2 M triangles)

| Step | Time |
|---|---|
| Load tomogram + labels + surfaces | 4.7 s (peak RSS 5.2 GB) |
| HD frame (1920 × 1080), Classic | 0.11 s |
| HD frame, Soft | 0.25 s |
| HD frame, Ceramic with see-through membranes | 0.13 s |
| Soft frame split | VTK render 0.13 s (2 renders: picture + object-id pass); outlines and depth fade (numpy) 0.13 s, of which outline edges 0.05 s |
| Slice change | none measurable (5 frames with a new slice each: 0.10 s per frame, as without) |

Phase 2.5 (slice as a texture) is therefore **skipped**: changing the slice costs less than 20 ms per frame on the GPU.

## The user's Dragonfly 2025 session (`Curated_v1.ORSSession`, 1.5 GB; 1024 × 1440 × 361, 16 structures)

`Studio.add_files`, cProfile, 30.6 s in total (the window took about 47 s with the renderer, soft shadows and the
first preview). Peak RSS 6.9 GB.

| Step | Time | Note |
|---|---|---|
| Surfaces of 15 structures (`build_meshes`, one after another) | **22.1 s** | marching cubes 8.9 s, VTK normals 7.1 s, Taubin smoothing 4.0 s, padding 1.1 s |
| `label_stats` (counts and boxes) | 4.2 s | `astype` copies 2.9 s, `find_objects` 1.1 s |
| Reading the session index (walking the 1,123 records) | 2.0 s | Dragonfly 2025 layout: decompresses every record once |
| Reading image and labels | 1.5 s | |

Biggest gains for phase 2: build the 15 surfaces in parallel (they are independent) and cache them on disk (the second
load of the same file would skip the 22 s); label counts without int copies (about 3 s); keeping the image as 16-bit
instead of float32 saves 1 GB.

## After phase 2 (2026-11-26), the same session file

| Step | Before | After |
|---|---|---|
| First opening | 30.6 s | 29.9 s (surfaces 24 s, made one after another) |
| **Opening it again** | 30.6 s | **6.2 s** (15 surfaces from the disk cache in 1.0 s) |
| Tomogram in memory | 2.1 GB (float32) | 1.06 GB (its own 16-bit type) |
| Label counts | 4.2 s, about 6 GB of temporary copies | chunked, on the native type |
| Soft preview frame (960 × 540), 27.8 M triangles | 0.60 s | 0.32 s with Detail ▸ half on the 4 largest structures (12.6 M triangles) |

Tried and dropped: building surfaces in threads (no gain: marching cubes and VTK hold Python's lock) and in separate
processes (51 s instead of 21 s, and 8 workers on large structures ran the machine out of memory once).
The GPU spends about 0.25 s per pass on 28 M triangles, and Soft looks draw two passes (picture + object outlines): the
number of triangles is what to reduce (Detail, or Data ▸ Size ▸ half).

## PLAN-3.7 baseline (Phase 0, 2026-12-06, 3.6.2 code)

Linux cloud computer: 4 cores, 15 GB, no graphics card (Mesa llvmpipe software rendering, VTK 9.7.2 from pip, Python
3.11). Demo data. These are the numbers later phases compare against on **this** kind of computer; the user's own
numbers (question 14) are the ones that matter for the window.

**Benchmarks** (`asv run --python=same`, `benchmarks/benchmarks.py`; surfaces built without the disk cache):

| Job | Time |
|---|---|
| Load the demo and build its surfaces | 0.46 s (peak memory 315 MB) |
| Build every surface again | 0.39 s |
| The demo membrane as a flat sheet | 9.3 s |
| One 960 × 540 preview frame, Classic / Soft / Glass membranes | 0.090 s / 0.202 s / 0.354 s |
| A 60-frame movie, 640 × 360, drawn and encoded | 6.6 s |

**Where one 1920 × 1080 frame's time goes** (`benchmarks/frame_steps.py`, the code behind Help ▸ Performance):

| Step | Classic | Soft | Glass membranes |
|---|---|---|---|
| drawing the 3D scene | (in "everything else", see below) | | |
| object outlines pass | 0.000 s | 0.075 s | 0.086 s |
| reading the picture back | 0.006 s | 0.013 s | 0.016 s |
| outlines, depth fade, blur (processor) | 0.000 s | 0.274 s | 0.384 s |
| legend, arrows and text | 0.016 s | 0.018 s | 0.020 s |
| everything else (includes the 3D drawing) | 0.107 s | 0.173 s | 0.380 s |
| **whole frame** | **0.129 s** | **0.478 s** | **0.801 s** |

`diagnose.frame_steps` finds no profiled function named `Render` with VTK 9.7, so the 3D drawing shows as 0 and is
counted in "everything else". Soft and Glass spend most of their extra time in the NumPy picture work on the main thread
(0.27–0.38 s), which is what Phase 4.5 targets.

**Window freezes** (`benchmarks/window_stalls.py`): see `docs/dev/plan-3.7-survey.md`, section 2.

**VTK threads (R26):** the pip VTK here runs its filters on one core (`vtkSMPTools().GetBackend()` = `Sequential`).

**Test suite:** 782 tests (with the 7 added in Phase 0). In one process it grows past 13 GB and was stopped by this computer's 15 GB limit, twice
(near test 733 of 782). In two halves: 15 min and 8.7 GB peak, then 9 min and 6.1 GB peak. `test_match_cropped_at_import`
alone needed 6.5 GB and 45 s before Phase 0, 2.0 GB and 8 s after (a smaller piece of the demo; test change only).
The growth over the whole suite is still to find (sessions kept by session-wide fixtures are the first lead).

## PLAN-3.7 Phase 2: quick speed fixes (2026-12-06, on 3.7.1 + Phase 1)

The user's computer: AMD Ryzen 9 9900X (12 cores, 24 threads), 60 GB, Linux, conda-forge VTK 9.6.2. Each number is one
run in a fresh process with an empty surface cache (`TOMOREVEAL_DATA_DIR` set to a new folder).

**2.1 Reading MRC without the copy** (`volumes._read_volume`: `m.data` kept, read-only, instead of `np.array(m.data)`)

| File | Before: peak memory | After |
|---|---|---|
| 250 × 720 × 720 float32 (0.52 GB) | 1.05 GB | 0.55 GB |
| 250 × 720 × 720 int16 (0.26 GB) | 0.55 GB | 0.29 GB |

Big-endian files still make one copy (into the computer's byte order), and so does label cleaning (`clean_labels`).

**2.2 + 2.3 Surfaces: no consistent-normals pass, VTK on all cores** (the 7 surfaces of `sele7_segmentation`, 9.6 M
triangles, `volumes.surface` alone)

| VTK backend | With the normals pass | Without |
|---|---|---|
| Sequential (as installed) | 7.73 s | 5.75 s |
| STDThread (24 threads) | 5.89 s | 4.23 s |
| TBB | 5.92 s | 4.20 s |

The faces and normals are identical without the pass (tests on four shapes and the demo), so cached surfaces stay
valid and `surface_cache.VERSION` is unchanged. Marching cubes (scikit-image, one core) is most of what is left.

**Opening a session** (read + surfaces, no drawing; question 14's numbers before)

| Session | Before | After |
|---|---|---|
| sele7_segmentation (1.8 GB) | 10.0 s, 2.54 GB | 6.4 s, 2.23 GB |
| fili_5_seg (1.6 GB) | 8.7 s, 2.05 GB | 5.6 s, 2.05 GB |
| montage_tomo (1.0 GB) | 4.5 s, 1.14 GB | 3.4 s, 1.26 GB |

The threads are switched on where VTK is first used (`diagnose.use_threads`, from `volumes.surface` and `Renderer`),
not at `import tomoreveal`: switching at import loaded VTK at once (+0.19 GB before any file was read).

## PLAN-3.7 Phase 3 baseline (2026-12-06, on Phase 2): flat sheets and window freezes

`tomoreveal flat-bench` (3.1.1) on the user's computer (Ryzen 9 9900X, 60 GB), one process, empty surface cache.
"Peak (NumPy)" is the largest NumPy memory within the step (tracemalloc); the last column of "total" is the whole process.

| Session / structure | Box (voxels) | Pieces | Total | Field (Hessian) | Surface (fine grid) | Decimation | Peak (process) |
|---|---|---|---|---|---|---|---|
| fili_5_seg / Slayer | 511 × 720 × 250 | 190 | 152 s | 26.5 s, 5.0 GB | 89.9 s | 31.4 s | 6.2 GB |
| fili_5_seg / IM | 511 × 720 × 250 | 140 | 36.5 s | 12.2 s, 2.8 GB | 14.9 s | 6.2 s | 3.6 GB |
| montage_tomo / actual membrane | 708 × 1078 × 68 | 7 | 16.7 s | 7.1 s, 1.8 GB | 6.0 s | 1.9 s | 2.2 GB |
| demo / membrane | 145 × 320 × 48 | 2 | 3.6 s | 0.8 s | 1.7 s | 0.9 s | 0.5 GB |

The fine-grid surface (`_field_tiles`: a KD-tree query per fine voxel of each tile, then marching cubes) is most of the
time on large membranes; then the Hessian field over each piece's whole box, then decimation.

Window freezes before Phase 3 (`benchmarks/window_stalls.py`, software rendering; the script now opens 3.7's Slices
view instead of the Explore tab). A preview draw alone is about 0.11 s at ×1 and 0.5 s at ×2 in software.

| Step | ×1: longest freeze / took | ×2 (8 × the voxels) |
|---|---|---|
| Open the tomogram and labels (surfaces made) | 0.32 s / 0.77 s | 1.73 s / 3.17 s |
| Smoother surface: vesicles to 'more' | 0.12 s / 0.80 s | 0.56 s / 2.45 s |
| Detail: membrane to half | 0.11 s / 0.73 s | 0.52 s / 1.46 s |
| Flat sheet: membrane | 0.46 s / 4.25 s | 2.18 s / 34.2 s |
| Size: half | 0.13 s / 0.96 s | 0.51 s / 6.22 s |
| Size: full again | 0.30 s / 0.43 s | 1.95 s / 2.18 s |
| Slices: 5 slices on in 3D | 0.44 s / 1.45 s | 2.35 s / 7.41 s |

## PLAN-3.7 Phase 3 done (2026-12-07): flat sheets in a helper process, long jobs in the background

`tomoreveal flat-bench` again, same computer, empty surface cache (the bench runs in one process; the window makes the
sheet in the helper process, whose time is the same plus about 1 s to start it the first time).

| Session / structure | Before | After | Field | Surface | Decimation | Peak (process) |
|---|---|---|---|---|---|---|
| fili_5_seg / Slayer | 152 s | **72 s** (2.1×) | 26.5 → 12.4 s | 89.9 → 23.8 s | 31.4 → 31.4 s | 6.2 → 6.3 GB |
| fili_5_seg / IM | 36.5 s | **21.6 s** (1.7×) | 12.2 → 5.5 s | 14.9 → 6.5 s | 6.2 → 6.2 s | 3.6 → 3.7 GB |
| montage_tomo / actual membrane | 16.7 s | **9.5 s** (1.8×) | 7.1 → 3.2 s | 6.0 → 3.3 s | 1.9 → 2.0 s | 2.2 → 2.3 GB |
| demo / membrane | 3.6 s | **2.1 s** | 0.8 → 0.5 s | 1.7 → 0.6 s | 0.9 → 0.9 s | 0.5 GB |

What made it faster: the Hessian field of the pieces in 3 threads (SciPy's filters let go of Python's lock), KD-tree
queries on every core (`workers=-1`), and merging the fine-grid points in NumPy instead of VTK's `clean`.

**Why the target (2× on every membrane) is met only on the largest one:** decimation is now the largest step and did
not change. It is VTK's `decimate_pro`, which keeps Python's lock, so threads give nothing; VTK's quadric decimation
was tried and was slower; running the pieces in several processes would multiply the memory (each needs its piece's
field). On smaller membranes decimation is a third of the time, so they reach 1.7–1.8×. Memory is unchanged: the
peak is the field of the largest piece, which is needed whole.

Window freezes after Phase 3 (`benchmarks/window_stalls.py`, software rendering; files in `handoff/`):

| Step | ×1 before → after (longest freeze) | ×2 before → after |
|---|---|---|
| Open the tomogram and labels | 0.32 → 0.33 s | 1.73 → 1.80 s |
| Smoother surface: vesicles to 'more' | 0.12 → 0.12 s | 0.56 → 0.56 s |
| Detail: membrane to half | 0.11 → 0.11 s | 0.52 → 0.50 s |
| **Flat sheet: membrane** | **0.46 → 0.16 s** | **2.18 → 0.80 s** |
| Size: half | 0.13 → 0.13 s | 0.51 → 0.45 s |
| Size: full again | 0.30 → 0.31 s | 1.95 → 1.97 s |
| Slices: 5 slices on in 3D | 0.44 → 0.44 s | 2.35 → 2.32 s |

The freezes left in the surface steps are one preview draw (0.11 s at ×1, 0.5 s at ×2 in software rendering), which
Phase 4 (rough picture while moving) addresses. The swap of new surfaces into the picture no longer draws an extra
frame (PyVista's `add_mesh` / `remove_actor` with `render=False`): `tests/test_long_jobs_37.py` measures 0.05 s (was
0.21 s). Three steps still freeze above 0.2 s at ×1 and are not moved yet (3.2.4: asked first, see the hand-off):
opening (the renderer is made and the surfaces put in on the window's thread), Size: full again (the data is binned
back and surfaces swapped), and slices in 3D (the slice planes are drawn on the window's thread).

## PLAN-3.7 Phase 4 baseline (2026-12-07): the preview while moving

`benchmarks/preview_moves.py` (demo, off-screen window 1500 × 950, preview 608 × 342, software rendering). A 16 ms timer
plays the mouse for one second; "frames" = pictures drawn during the move, "worst gap" = longest time the window did not
answer, "trail" = average age of the mouse position a picture shows, "settle" = time from letting go to the last picture.

| Look | Frame (full) | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle | Scrub | Zoom slider |
|---|---|---|---|---|---|---|
| classic | 0.054 s | 0.052 s | 0.053 s | 18 / 0.09 / 0.05 / 0.09 s | 0 / 0.06 / nan / 0.05 s | 0 / 0.06 / nan / 0.16 s |
| soft | 0.100 s | 0.091 s | 0.053 s | 11 / 0.14 / 0.09 / 0.14 s | 0 / 0.11 / nan / 0.09 s | 0 / 0.10 / nan / 0.21 s |
| glass | 0.238 s | 0.201 s | 0.053 s | 5 / 0.34 / 0.20 / 0.29 s | 0 / 0.19 / nan / 0.17 s | 0 / 0.17 / nan / 0.27 s |
| ceramic | 0.058 s | 0.057 s | 0.052 s | 17 / 0.10 / 0.06 / 0.10 s | 0 / 0.06 / nan / 0.05 s | 0 / 0.06 / nan / 0.16 s |
| xray | 0.162 s | 0.142 s | 0.053 s | 7 / 0.25 / 0.15 / 0.25 s | 0 / 0.17 / nan / 0.16 s | 0 / 0.17 / nan / 0.27 s |

Scrubbing and the zoom slider draw nothing while they move (the preview timer is restarted at every step), then one
picture when they stop. Dragging draws the full look at 2/3 size: the slower looks fall to 5–7 pictures a second.

## PLAN-3.7 Phase 4 done (2026-12-07): rough pictures while moving, kept frames, the three freezes

`benchmarks/preview_moves.py` after (same set-up as the baseline). "Frame (full)" and "Quick" now mostly show frames
kept from earlier draws (4.4: 0.008 s); "Draft" is the Classic rough picture drawn each time.

| Look | Frame (full) | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle | Scrub | Zoom slider |
|---|---|---|---|---|---|---|
| classic | 0.008 s | 0.008 s | 0.052 s | 19 / 0.09 / 0.05 / 0.09 s | 18 / 0.09 / 0.05 / 0.09 s | 18 / 0.10 / 0.05 / 0.24 s |
| soft | 0.008 s | 0.008 s | 0.052 s | 18 / 0.14 / 0.05 / 0.14 s | 17 / 0.14 / 0.06 / 0.14 s | 17 / 0.15 / 0.06 / 0.29 s |
| glass | 0.009 s | 0.008 s | 0.053 s | 9 / 0.33 / 0.11 / 0.33 s | 8 / 0.33 / 0.13 / 0.33 s | 7 / 0.31 / 0.14 / 0.44 s |
| ceramic | 0.059 s | 0.009 s | 0.053 s | 18 / 0.10 / 0.05 / 0.10 s | 17 / 0.10 / 0.06 / 0.10 s | 17 / 0.11 / 0.06 / 0.25 s |
| xray | 0.008 s | 0.008 s | 0.054 s | 10 / 0.26 / 0.10 / 0.26 s | 10 / 0.26 / 0.10 / 0.26 s | 9 / 0.26 / 0.11 / 0.40 s |

Pictures shown while moving, before → after (one second of mouse, 16 ms steps):

| Look | Drag | Scrub | Zoom slider |
|---|---|---|---|
| Soft | 11 → 18 | 0 → 17 | 0 → 17 |
| Glass | 5 → 9 | 0 → 8 | 0 → 7 |
| X-ray | 7 → 10 | 0 → 10 | 0 → 9 |

Glass and X-ray rough pictures stay near 0.08–0.10 s: everything in them is see-through (depth peeling; fewer peels
did not help). "Classic look" in Preferences draws them in 0.05 s.

Window freezes (`benchmarks/window_stalls.py`, longest freeze, ×1 / ×2):

| Step | Before Phase 4 | After |
|---|---|---|
| Open the tomogram and labels | 0.33 / 1.80 s | 0.26 / 0.83 s |
| First preview after opening | 0.11 / 0.50 s | 0.12 / 0.52 s |
| Size: full again | 0.31 / 1.97 s | 0.20 / 1.00 s |
| Slices: 5 slices on in 3D | 0.44 / 2.32 s | 0.18 / 1.01 s |

What changed (4.5b): soft shadows (occupancy, blur, sampling at every vertex) are worked out in the window's worker
and the picture is drawn without them meanwhile, then again with them (movies always wait for them); the Slices view
works out the movie's frames once per setting instead of at every slice, draws rough pictures while stepping and uses
the preview's smoothing instead of always Fast (SSAA in software rendering). What is left is one full picture and, when
opening, making the 3D view (both on the window's thread by VTK's rule).

**4.5 (picture effects off the window's thread): measured, not done.** The NumPy work after VTK draws (outlines,
depth fade, blur, vignette) is 26 ms (Soft) to 36 ms (Glass) of a 0.10–0.13 s picture at 960 × 540, and 0.12–0.15 s at
1920 × 1080 (movies, which are not interactive). Since 4.1 the full picture is drawn only once the mouse stops, so a
thread would save about 30 ms after a pause, for a large change to how a picture is drawn. Left out; asked.

## On the NVIDIA card (2026-12-07, after the restart; question 16, step 0)

RTX 4070 SUPER, driver 595.112, X11; `preview_moves.py --gpu --window 1900x1060` (preview 1008 × 567). Measuring first
found two waits that had nothing to do with the card's speed, both fixed (pictures identical, checked pixel by pixel):

1. **The driver waited for the screen's refresh** (60 Hz) before every off-screen picture: a Classic picture could
   never take less than about 17 ms. `Renderer.__init__` now sets `__GL_SYNC_TO_VBLANK=0` (a value the user set stays;
   other drivers ignore it). Turning off VTK's buffer swap instead gave **wrong pictures** (another buffer was read).
2. **The slice was sent to the card again for every picture:** PyVista's `origin` setter marks the image changed even
   for the same value. Now set only when the slice number changes. Classic, demo ×2: 22 ms → 2.3 ms per picture.

| `Renderer.draw`, 1008 × 567, demo | Before | No refresh wait | And the slice fix |
|---|---|---|---|
| Classic ×1 | 18 ms | 7 ms | 2.5 ms |
| Classic ×2 | | 22 ms | 2.3 ms |
| Soft ×1 | 53 ms | 35 ms | 31 ms |
| Glass ×1 | 53 ms | 41 ms | 37 ms |
| X-ray ×1 | 68 ms | 47 ms | 41 ms |

The window afterwards, demo ×1 (the mouse asks for at most about 62 pictures a second):

| Look | Frame (full) | of it NumPy | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle | Scrub | Zoom slider |
|---|---|---|---|---|---|---|---|
| classic | 0.011 s | 0.000 s | 0.010 s | 0.009 s | 57 / 0.05 / 0.01 / 0.02 s | 57 / 0.07 / 0.01 / 0.02 s | 60 / 0.04 / 0.01 / 0.17 s |
| soft | 0.046 s | 0.026 s | 0.013 s | 0.012 s | 62 / 0.07 / 0.01 / 0.05 s | 55 / 0.07 / 0.01 / 0.05 s | 60 / 0.06 / 0.01 / 0.21 s |
| glass | 0.056 s | 0.034 s | 0.017 s | 0.012 s | 57 / 0.09 / 0.02 / 0.07 s | 57 / 0.07 / 0.02 / 0.07 s | 57 / 0.08 / 0.02 / 0.21 s |
| ceramic | 0.023 s | 0.006 s | 0.016 s | 0.013 s | 58 / 0.06 / 0.01 / 0.03 s | 58 / 0.04 / 0.01 / 0.00 s | 60 / 0.04 / 0.01 / 0.19 s |
| xray | 0.060 s | 0.039 s | 0.017 s | 0.011 s | 52 / 0.11 / 0.02 / 0.08 s | 58 / 0.09 / 0.02 / 0.07 s | 54 / 0.09 / 0.02 / 0.22 s |

Demo ×2 (8 × the voxels, 2.6 M triangles):

| Look | Frame (full) | of it NumPy | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle | Scrub | Zoom slider |
|---|---|---|---|---|---|---|---|
| classic | 0.011 s | 0.000 s | 0.013 s | 0.010 s | 63 / 0.04 / 0.01 / 0.02 s | 57 / 0.06 / 0.01 / 0.03 s | 54 / 0.05 / 0.02 / 0.18 s |
| soft | 0.090 s | 0.044 s | 0.020 s | 0.018 s | 49 / 0.09 / 0.02 / 0.08 s | 43 / 0.10 / 0.02 / 0.08 s | 47 / 0.07 / 0.02 / 0.21 s |
| glass | 0.118 s | 0.052 s | 0.040 s | 0.021 s | 31 / 0.12 / 0.03 / 0.11 s | 43 / 0.10 / 0.02 / 0.07 s | 47 / 0.08 / 0.02 / 0.23 s |
| ceramic | 0.017 s | 0.004 s | 0.011 s | 0.010 s | 61 / 0.05 / 0.01 / 0.03 s | 48 / 0.07 / 0.02 / 0.04 s | 47 / 0.06 / 0.02 / 0.20 s |
| xray | 0.113 s | 0.046 s | 0.035 s | 0.013 s | 36 / 0.08 / 0.03 / 0.07 s | 55 / 0.08 / 0.02 / 0.07 s | 47 / 0.09 / 0.02 / 0.22 s |

**Gate A (picture effects on the card): passed.** The NumPy work is 26–52 ms of a 46–118 ms full picture (half or
more in Soft, Glass and X-ray); VTK's own part is now a few milliseconds.
The user's largest session (`fili_5_seg`, with the S-layer; all its structures), same window:

| Look | Frame (full) | of it NumPy | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle | Scrub | Zoom slider |
|---|---|---|---|---|---|---|---|
| classic | 0.012 s | 0.000 s | 0.011 s | 0.011 s | 62 / 0.04 / 0.01 / 0.02 s | 61 / 0.05 / 0.01 / 0.03 s | 40 / 0.10 / 0.02 / 0.20 s |
| soft | 0.163 s | 0.080 s | 0.020 s | 0.019 s | 35 / 0.19 / 0.03 / 0.12 s | 31 / 0.20 / 0.03 / 0.12 s | 39 / 0.10 / 0.02 / 0.00 s |
| glass | 0.169 s | 0.086 s | 0.025 s | 0.020 s | 36 / 0.19 / 0.03 / 0.12 s | 31 / 0.19 / 0.03 / 0.09 s | 52 / 0.11 / 0.02 / 0.25 s |
| xray | 0.112 s | 0.048 s | 0.045 s | 0.013 s | 37 / 0.10 / 0.03 / 0.09 s | 36 / 0.10 / 0.02 / 0.09 s | 40 / 0.11 / 0.02 / 0.24 s |

**Gate A (picture effects on the card): passed**, more clearly on real data: the NumPy work is 48–86 ms of a 0.11–0.17 s
full picture.
**Gate B (live 3D view): not passed, so not built.** Rough pictures follow a drag at 35–37 a second in Soft, Glass and
X-ray (Classic 62), above the 30 a second the plan set; the trail behind the mouse is 0.03 s. A rough picture itself
takes 0.020–0.045 s; much of the rest of each drag step is the movie plan worked out again for every camera change
(`storyboard.build_plan`, about 14 ms at demo ×2), which can be cached and is cheaper than a live view.


## Part A done (2026-12-07): picture effects on the card, a cheaper outline pass, a cheaper plan

Three changes, measured before and after on the card (`fili_5_seg`, 9 M triangles, preview 1008 × 567):

1. **The outline pass re-sent every surface to the card.** Profiling one Soft picture: VTK's `Render` took 46 ms for
   the picture and 41 ms for the flat-colour id pass, but the id pass alone took 2 ms. Switching each surface's colour
   array off (for the pass) and back on made VTK send all 9 M triangles to the card again, twice a picture (about 60 ms
   per switch; colour, opacity and lighting changes are cheap). The pass now swaps in a mapper and property of its own
   per actor (`PictureLooks._id_look`: same surface, same clipping planes, made once). Both draws: about 2 ms. Pictures
   identical, pixel by pixel, in all 9 looks (54 frames, software and the card).
2. **The effects on the card (CuPy):** outlines, depth fade, background blur and vignette for pictures on the screen
   (`gpu_effects.py`; Preferences ▸ Picture effects). Movies keep NumPy. On the demo the card's pictures equal NumPy's
   exactly in every look and part; an HD Glass picture's effects: 0.137 s → 0.020 s.
3. **The movie plan rebuilt for every camera change:** `build_plan` at demo ×2 7.2 ms → 3.6 ms (the Bezier ease kept per
   exact input, `np.cross` written out in `Framer.fit_dir`; golden plan unchanged).

One Soft picture, `fili_5_seg`, `Renderer.show`: 0.120 s → 0.034 s (outline pass) → 0.014 s (effects on the card).
The window afterwards (`preview_moves.py --gpu --window 1900x1060`, same session; before: the table above):

| Look | Frame (full) | of it NumPy | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle | Scrub | Zoom slider |
|---|---|---|---|---|---|---|---|
| classic | 0.009 s | 0.000 s | 0.007 s | 0.007 s | 62 / 0.03 / 0.01 / 0.02 s | 63 / 0.03 / 0.01 / 0.02 s | 51 / 0.10 / 0.01 / 0.16 s |
| soft | 0.014 s | 0.004 s | 0.008 s | 0.008 s | 62 / 0.04 / 0.01 / 0.02 s | 49 / 0.11 / 0.01 / 0.06 s | 55 / 0.10 / 0.01 / 0.22 s |
| glass | 0.015 s | 0.007 s | 0.008 s | 0.007 s | 62 / 0.04 / 0.01 / 0.02 s | 49 / 0.11 / 0.01 / 0.06 s | 55 / 0.10 / 0.01 / 0.21 s |
| xray | 0.027 s | 0.006 s | 0.019 s | 0.007 s | 45 / 0.11 / 0.02 / 0.05 s | 46 / 0.05 / 0.02 / 0.05 s | 48 / 0.06 / 0.02 / 0.21 s |

Dragging now gets a picture for nearly every mouse move (62 a second in Classic, Soft and Glass; X-ray 45), and the full
picture after a drag takes 14–27 ms, so part B (a live 3D view) is not needed.

For the release notes, 3.7.1 (`main`, b3447e1) measured the same way on the card and the same session (the benchmark
copied over; 3.7.1 has no kept frames, and its scrub and slider draws aren't counted by it):

| Look | Frame (full) | of it NumPy | Quick (2/3) | Draft (Classic, no AA, 2/3) | Drag: frames / worst gap / trail / settle |
|---|---|---|---|---|---|
| classic | 0.050 s | 0.000 s | 0.050 s | 0.050 s | 17 / 0.07 / 0.06 / 0.06 s |
| soft | 0.301 s | 0.135 s | 0.317 s | 0.067 s | 4 / 0.35 / 0.31 / 0.34 s |
| glass | 0.300 s | 0.139 s | 0.284 s | 0.067 s | 4 / 0.35 / 0.30 / 0.35 s |
| xray | 0.117 s | 0.050 s | 0.084 s | 0.050 s | 11 / 0.15 / 0.09 / 0.15 s |

## Release step 7 for 3.8.0 (2026-12-07): the benchmark jobs, 3.7.1 against this branch

`benchmarks/compare_checkouts.py` (the jobs of `benchmarks.py`, timed directly; asv with the existing environment timed
the installed copy twice and showed no change, so it can't compare checkouts here). Demo, software rendering, medians:

| Job | 3.7.1 (`main`) | 3.8.0 draft (`plan-3.7-work`) | Ratio |
|---|---|---|---|
| Load with surfaces | 0.195 s | 0.125 s | 0.64 |
| Build surfaces | 0.174 s | 0.104 s | 0.60 |
| Flat sheet | 3.74 s | 2.20 s | 0.59 |
| Preview frame, Classic | 0.045 s | 0.042 s | 0.93 |
| Preview frame, Soft | 0.094 s | 0.084 s | 0.89 |
| Preview frame, Glass | 0.153 s | 0.138 s | 0.90 |
| Movie, 60 frames | 2.92 s | 2.66 s | 0.91 |

Nothing is slower.

### Release step for PLAN-3.7 Phases 6–9 (2026-12-08)

`benchmarks/compare_checkouts.py`, 3.9.0 (dc0e00f) against `free-rotation` 4311d4c, demo, software rendering, medians:

| Job | 3.9.0 | Phases 6–9 | Ratio |
|---|---|---|---|
| Load with surfaces | 0.119 s | 0.116 s | 0.97 |
| Build surfaces | 0.103 s | 0.103 s | 1.00 |
| Flat sheet | 2.08 s | 2.11 s | 1.01 |
| Preview frame, Classic | 0.041 s | 0.041 s | 1.00 |
| Preview frame, Soft | 0.084 s | 0.085 s | 1.01 |
| Preview frame, Glass | 0.138 s | 0.138 s | 1.00 |
| Movie, 60 frames | 2.68 s | 2.70 s | 1.01 |

Nothing is slower (all within timing noise). Locks, splits, camera moves and the methods files add no cost to drawing.

### Release step for PLAN-3.7 Phases 10–11 (2026-12-08)

`benchmarks/compare_checkouts.py`, 3.10.0 (950fd35) against `free-rotation` (Phases 10–11), demo, software rendering,
medians of the second of two rounds:

| Job | 3.10.0 | Phases 10–11 | Ratio |
|---|---|---|---|
| Load with surfaces | 0.120 s | 0.119 s | 0.99 |
| Build surfaces | 0.104 s | 0.104 s | 1.00 |
| Flat sheet | 2.17 s | 2.19 s | 1.01 |
| Preview frame, Classic | 0.041 s | 0.041 s | 1.00 |
| Preview frame, Soft | 0.083 s | 0.084 s | 1.01 |
| Preview frame, Glass | 0.139 s | 0.140 s | 1.01 |
| Movie, 60 frames | 2.69 s | 2.69 s | 1.00 |

Nothing is slower. Cuts, side sections, slice crops and thickness and object moves cost only where they are used
(plans without them have no new frame keys).

### Phase 12: mesh styles and colour by a measurement (2026-12-08)

Made once per surface and setting, then kept (24 per renderer, checked by identity); a wavy sheet of 1.87 million
triangles (600 × 600 × 200 grid), software, one core:

| Step | Time |
|---|---|
| Square mesh lines, every 8 voxels | 0.74 s |
| Triangle mesh (quadric clustering to 8 voxels) | 0.75 s |
| Mean curvature (smoothed, averaged over neighbours) | 0.81 s |
| Distance to another structure (nearest point) | 0.29 s |
| Hiding the far lines, per frame (464 638 segments) | 0.006 s |

Structures without a Phase 12 style draw as before (the only new work per frame is one check per actor). A surface of
9 million triangles would take a few seconds once when its style is chosen; the window draws it on the main thread
(as Dots always has).

### Release 3.12.0 (PLAN-3.7 Phases 12–13, 2026-12-09)

`benchmarks/compare_checkouts.py`, 3.11.0 (d443c37) against `free-rotation` (Phases 12–13), demo, software rendering,
medians of the second of two rounds:

| Job | 3.11.0 | 3.12.0 | Ratio |
|---|---|---|---|
| Load with surfaces | 0.120 s | 0.118 s | 0.98 |
| Build surfaces | 0.105 s | 0.104 s | 0.99 |
| Flat sheet | 2.15 s | 2.17 s | 1.01 |
| Preview frame, Classic | 0.042 s | 0.041 s | 0.98 |
| Preview frame, Soft | 0.084 s | 0.083 s | 0.99 |
| Preview frame, Glass | 0.139 s | 0.139 s | 1.00 |
| Movie, 60 frames | 2.70 s | 2.71 s | 1.00 |

Nothing is slower. Mesh styles, colours by a measurement and the new text drawing cost only where they are used.

### Release 3.13.0 (PLAN-3.7 Phases 14–15, 2026-12-09)

`benchmarks/compare_checkouts.py`, 3.12.0 (9efa3d9) against `free-rotation` (Phases 14–15), demo, software rendering,
medians of the second of two rounds:

| Job | 3.12.0 | 3.13.0 | Ratio |
|---|---|---|---|
| Load with surfaces | 0.117 s | 0.123 s | 1.05 (0.97 in the first round) |
| Build surfaces | 0.106 s | 0.105 s | 0.99 |
| Flat sheet | 2.09 s | 2.15 s | 1.03 (1.00 in the first round) |
| Preview frame, Classic | 0.041 s | 0.041 s | 1.00 |
| Preview frame, Soft | 0.084 s | 0.085 s | 1.01 |
| Preview frame, Glass | 0.139 s | 0.138 s | 0.99 |
| Movie, 60 frames | 2.70 s | 2.71 s | 1.01 |

Nothing is slower beyond the noise between rounds. Models and clips cost only where they are used (clip frames were not timed
here).

### PLAN-3.7 Phase 17.3: a faster final render (2026-12-09)

Demo, 1920 × 1080, an overview spinning for 3 s (105 frames), whole movie time (`movie_frames`):

| | Graphics card (RTX 4070 SUPER) | Processor (llvmpipe) |
|---|---|---|
| Drawing | 0.88 s | 6.65 s |
| Handing frames to FFmpeg | 0.22 s | 0.22 s |
| Joining | 0.36 s | 0.36 s |
| Total before | 1.54 s | 7.32 s |
| Total with frames sent from a thread (kept) | 1.39 s (−10 %) | 6.95 s (−5 %) |

**Surfaces:** VTK's `vtkFlyingEdges3D` contoured a 300 × 400 × 400 test mask in 0.13 s against 0.53 s for
scikit-image's marching cubes, but with other triangles (2,906,006 against 2,906,274), so every surface and movie
would change a little. Surfaces are made once and kept on disk (`surface_cache`), so the gain is only on the first
load: not adopted. **On the graphics card** (NVENC encoding, drawing without a window through EGL): left for when the
user can check the movies (answer 4 of the Phase 17 mock-ups).

### After Phase 17: the graphics card for the command line (2026-12-09)

- **Encoding on the card (NVENC)**: FFmpeg here has `h264_nvenc`, but 300 HD frames took 1.04 s against 0.86 s with
  x264 (4K: 3.47 s against 3.07 s), and the files were 1.5–2.1 × larger at a similar quality. Encoding (about 3 ms per HD
  frame) already runs while the next frame is drawn: not adopted.
- **Drawing on the card without a window (EGL)**: 8 ms per HD frame, the same as with a window (7 ms), against about
  60 ms on the processor. Adopted for `tomoreveal render` when there is no display (`render.card_without_screen`, a
  self-test in a separate process; `use_card_without_screen`).

## PLAN-looks Phase 0: speed baseline, a 60-frame spin (2026-12-17)

`benchmarks/looks_spin.py` on `fili_5_seg` (5 structures, 9.0 M triangles; the plan's "1.7 M vertices" figure is
older), the default movie's first overview turn, 60 frames at 1920 × 1080, movie anti-aliasing (SSAA), after one
warm-up frame. Branch `release-looks` (= `free-rotation` 2aeeb1c). Mean per frame (median / slowest in the JSON):

| Look | RTX 4070 SUPER (EGL) | Software (llvmpipe, OSMesa) |
|---|---|---|
| Classic | 11 ms | 0.81 s |
| Soft | 130 ms | 2.42 s |
| Soft on black | 43 ms | 1.69 s |
| Ceramic | 44 ms | 1.69 s |
| Ceramic with see-through membranes | 47 ms | 1.69 s |
| Glass membranes | 155 ms | 2.45 s |
| Illustration | 157 ms | 2.45 s |
| On the tomogram | 106 ms | 2.40 s |
| X-ray | 255 ms | 6.43 s |

The budget for a new look is Soft + 40 ms = **170 ms** on the card. Soft costs about 85 ms more than Soft on black
there: that is the outline pass (id pass + NumPy edges), which movies run with NumPy, not CuPy.

## PLAN-looks Phase 2: shared shading code (2026-12-17)

Same spin as Phase 0 (`benchmarks/looks_spin.py`, `fili_5_seg`, RTX 4070 SUPER via EGL), median of 3 runs, before →
after the one colour composer (`shading.vertex_colours`) and the shader hook: Soft 127.2 → 128.2 ms, Ceramic
43.1 → 42.6 ms, Classic 11.4 → 11.4 ms (allowed: 5 % or 3 ms). Light in steps by shader replacement costs about
1 ms on the card and nothing measurable in software; see `looks-survey.md`, "Phase 2.3 trial".

## PLAN-looks Phase 3: Cel shading (2026-12-17)

Same spin (`benchmarks/looks_spin.py --looks soft,cel`, `fili_5_seg`, 60 frames at 1920 × 1080, SSAA), three runs on
the RTX 4070 SUPER (EGL), mean per frame: Soft 133.1 / 135.7 / 134.2 ms, Cel shading 168.7 / 168.6 / 166.7 ms: about
**+34 ms**, inside the 40 ms allowance. The light in steps itself costs about 1 ms (Phase 2 trial); the rest is probably the
medium outline drawn 1.6 times thicker round the outside (wider dilation in the NumPy outline pass; not measured apart) and outlines
between touching structures. Software (llvmpipe): Soft 2.39 s, Cel shading 2.41 s.

## PLAN-looks Phase 4: Cartoon (2026-12-17)

Same spin (`--looks soft,cartoon`), three runs on the RTX 4070 SUPER, mean per frame: Soft 138.0 / 137.5 / 139.3 ms,
Cartoon 147.2 / 149.7 / 141.6 ms: **+4 to +12 ms** (no soft shadows to bake; thick outline, wider round the outside).
Software: Soft 2.42 s, Cartoon 2.31 s.

## PLAN-looks Phase 5: Clay with colour (2026-12-17)

Same spin (`--looks soft,clay`), three runs on the RTX 4070 SUPER, mean per frame: Soft 128.0 / 129.0 / 128.6 ms, Clay
with colour 73.7 / 74.5 / 73.9 ms: **about 55 ms faster** than Soft (no outline pass; the floor shadow is made once and
kept). Software: Soft 2.45 s, Clay 1.76 s.

## PLAN-looks Phase 6: Pastel poster (2026-12-19)

Same spin (`--looks soft,pastel_poster`), three runs on the RTX 4070 SUPER, median per frame: Soft 131.2 / 132.3 /
135.0 ms, Pastel poster 169.2 / 164.8 / 166.6 ms: **about 34 ms over Soft** (budget 40 ms). The extra time is the
outline pass with touching structures (`between`) and the thicker silhouettes. Software: Soft 2.54 s, Pastel poster
2.44 s.

## PLAN-looks Phase 7: Shiny (2026-12-19)

Same spin (`--looks soft,shiny`), three runs on the RTX 4070 SUPER, median per frame: Soft 127.0 / 126.8 / 127.4 ms,
Shiny 43.3 / 43.4 / 43.6 ms: **about 84 ms faster** than Soft (no outline pass, no screen-space shadows; the material
is a few lines in the fragment shader, no texture). Software: Soft 2.42 s, Shiny 1.71 s.

## PLAN-looks Phase 11, stage A: filling the Look gallery (2026-12-19)

fili_5_seg, window offscreen, the gallery's pictures drawn one per timer tick (twice each): 3.14 (`main` ceb572b),
9 looks: 15.6 / 15.7 s (1.75 s per look); stage A, 13 looks: 23.3 / 23.4 s (1.80 s per look). The plan's limit is the
3.14 time plus 50 % (23.55 s): just inside. Each further look adds about 1.8 s; stage B must draw the slow looks last
and only the tiles on screen first (done: `_draw_next` takes a visible tile first).

## PLAN-looks Phase 8: Painted (2026-12-21)

montage_tomo, `benchmarks/looks_spin.py --looks soft,painted`, RTX 4070 SUPER, 1920 × 1080 (SSAA): Soft 127.8 ms,
Painted first 218.7 ms (+91 ms, over the 40 ms budget). Each part switched off in turn: touching structures' outlines
(`between`) 48 ms, darker paint at the edges 26 ms (a distance map at half size), paper grain 11 ms, wobble 2 ms.
Changes: Painted draws no lines between touching structures (the darker edges mark them), and the darker edges are a
blur of the edges at half size instead of a distance map. After: **Soft 127.5 ms, Painted 160.7 ms (+33 ms)**.
Software (OSMesa): Soft 1.22 s, Painted 1.42 s.

The paint texture is made once per surface (4.5 M points: a hashed lattice took 1.14 s, a 64³ table looked up takes
0.46 s). Gallery (fili_5_seg, offscreen, twice): 14 looks 26.2 / 26.0 s, 1.85 s per look; the per-look cost did not
change, the extra look did. Over the 23.55 s limit: making each tile cheaper is still to do.

### PLAN-looks Phase 10: fills (2026-12-21)

montage_tomo, cross-section part, 1920 × 1080, NVIDIA RTX 4070 SUPER, five fills (the inside of ER, dark and light
vesicles, membranes): 176 ms without fills. The first try drew each face as a whole RGBA plane: 336 ms, because the
alpha channel made the whole picture see-through (VTK's translucent pass). Faces as opaque cells of the filled pixels
only (rebuilt when the face's picture changes): **202 ms (+26 ms)**. Filled ("Always") surfaces: 205 ms, 5.2 s for the
first picture (marching cubes of each fill). Working out the five fills: 3.2 s the first time (241 objects; the disk
cache afterwards). Gallery per tile on fili_5_seg (each look): Soft 2.2 s, Painted 2.1–2.6 s, Classic 0.8 s; the
common cost per look is not in the paint passes (not found yet).

## PLAN-looks stage C: Warm–cool and Wax (2026-12-21)

montage_tomo (9 structures, 3.5 M triangles), `benchmarks/looks_spin.py --looks soft,warmcool,wax`, 60 frames at
1920 × 1080 (SSAA), mean per frame. Warm–cool first drew lines between touching structures (`between`): 216.7 ms,
62 ms over Soft (budget 40 ms); switching settings off one at a time showed those lines cost about 60 ms, so Warm–cool
draws none (colours and the warm / cool light part touching structures).

| Look | RTX 4070 SUPER (EGL) | Software (llvmpipe, 10 frames) |
|---|---|---|
| Soft | 153.6 ms | 1.22 s |
| Warm–cool | 137.3 ms | 1.20 s |
| Wax | 57.0 ms | 0.89 s |

Wax's glow needs the thickness behind every surface point, made once per surface in the window's worker (with the
soft shadows) and kept: 4.2 s for all 1.7 M points of montage_tomo (medians 3–4 voxels: nearly everything there is a
thin wall, so nearly everything glows).
