# Plan: picture effects on the graphics card, and a live 3D view while dragging (PLAN-3.7 4.6 / 4.7, R40 / R42)

Written 2026-12-07, after Phase 4, on the user's answer to question 16 ("Yes, plan them"). No code yet. Both parts
change **the window only**: movies, golden frames and projects stay exactly as they are.

## Where things stand (numbers in `performance.md`)

- Software rendering, demo, preview 960 × 540: a full Soft picture takes 0.10 s. VTK's drawing and reading the
  picture back is 0.07 s of it, the NumPy work after it (outlines, depth fade, background blur, vignette) is 0.026 s.
  Glass: 0.125 s, of which 0.036 s NumPy. At 1920 × 1080 the NumPy part is 0.12–0.15 s.
- Since Phase 4 a rough picture follows the mouse (Soft: 18 pictures a second in software) and the full one comes
  after a pause. The NumPy work happens only in full pictures.
- **Not measured yet: the user's NVIDIA card** (RTX 4070 SUPER). Its driver was updated without a restart, so the
  window draws on the processor until the computer restarts. On the card, VTK's part should drop to a few
  milliseconds. Then the NumPy part (26–36 ms) would be most of a full picture, and the rough picture may already
  reach 60 pictures a second.

**So both parts start with the same step 0, and each has a decision gate.**

## Step 0 (both): measure on the graphics card (after the restart; about 1 hour)

**Done 2026-12-07** (numbers in `performance.md`): two waits fixed on the way (the driver's wait for the screen refresh, the slice re-sent every picture). **Gate A passed** (NumPy 48–86 ms of a 0.11–0.17 s full picture on `fili_5_seg`). **Gate B not passed** (rough pictures 35–37 a second on `fili_5_seg`, Classic 62): part B is not built; caching the plan per camera change comes first.

1. Restart, then check `nvidia-smi` and Help ▸ Performance (it must name the NVIDIA card).
2. `python benchmarks/preview_moves.py` and `python benchmarks/preview_moves.py --size 2` on the demo, and the same
   moves on the user's largest session (S-layer in `fili_5_seg`) at the window's real preview size.
3. Write the numbers in `performance.md` next to the software ones: per look, VTK time, NumPy time, pictures a second
   while dragging, scrubbing and moving a slider.

**Gate A (effects):** go on with part A only if the NumPy work is more than a third of a full picture on the card,
or a full picture takes more than 0.1 s.
**Gate B (live view):** go on with part B only if dragging in Soft or Glass on the largest session stays under about
30 pictures a second with rough pictures.
The numbers and the gates are shown to the user before anything is built.

## Part A: picture effects on the graphics card (R40; about 2–3 days)

**Done 2026-12-07** (`performance.md`, "Part A done"). Measuring first found the outline pass re-sending the surfaces to the card, which cost more than the NumPy work; both are fixed. On `fili_5_seg` a full Soft picture takes 14 ms (was 163 ms) and dragging reaches 62 pictures a second, so part B is not needed.

**What:** the work done on the finished picture (outlines from the object-id picture and the depth buffer, depth fade,
background blur, vignette) runs on the NVIDIA card instead of NumPy, for the preview only. Movies keep NumPy, so
they stay exactly as they are; without an NVIDIA card nothing changes.

**How:**
1. **CuPy** (conda-forge `cupy` with `cuda-version` matching the driver) as an *optional* extra: not in
   `environment.yml`'s required list (macOS has no CUDA; on Windows it is untested). It is loaded on first use, and
   only when Help ▸ Performance sees an NVIDIA renderer and `cupy.cuda.runtime.getDeviceCount()` works. Ask the
   user before installing it.
2. `picture_looks.py`: the NumPy functions take an array module `xp` (`numpy` or `cupy`): `outline_edges`,
   `_outlines` (dilation, Gaussian via `cupyx.scipy.ndimage`), `_depth_fade`, `_background_blur`, `_apply_vignette`.
   The VTK steps (id pass, depth read-back) stay where they are, and their buffers are copied to the card once.
3. `Renderer.effects_on = "cpu" | "gpu"`; the window sets "gpu" around preview and playback draws (the same way it
   sets `rough`), never in `MovieJob`.
4. Preferences ▸ **Picture effects: on the processor / on the graphics card (NVIDIA)**, shown only when the card is
   usable; a failure (out of card memory, a driver error) falls back to the processor for the session, with one
   message.

**Tests:** CPU and GPU give pictures within 2 levels per colour on the demo in every look (the exact NumPy pixels are
kept for movies); a movie never uses the card; the fallback after an error. The GPU tests skip without CUDA through a
`needs_cuda` fixture (like `needs_3d`), so the suite still passes on this machine before the restart.

**Risks:** CuPy and CUDA versions must match the driver (the driver updates in the background on this computer); about
300 MB more on disk; the first use compiles kernels (a few seconds, once).

## Part B: a live 3D view while dragging (R42; about 1–2 weeks)

**What:** while the view is dragged (turn, move, zoom), the picture is a live VTK view drawn straight to the screen
by the card, at the card's full speed. On release, the exact picture comes back as today. Everything else (playback,
scrubbing, sliders, overlays, drawing tools) stays on the 2D picture.

**How:**
1. **A second, on-screen view** (`vtkmodules.qt.QVTKRenderWindowInteractor`, works with PySide6 here) stacked with
   the `Preview` label on the stage (`QStackedLayout`): shown on the press of a camera drag, hidden on release. The
   off-screen `Renderer` is unchanged and still makes every exact picture.
2. **Its own actors on the same surfaces:** new mappers on the same `PolyData` objects (no copy in memory). They use
   the baked soft shadows already stored on each surface ("ao_rgb"), the colours, opacity, see-through settings, the
   slice as a textured plane, and the same 6 clipping planes (the clip box and the reveal cut). They are made once
   per data and updated when surfaces swap (`ds.meshes`, the window's `_params_ready`). OpenGL buffers can't be shared
   between the two windows, so the card holds each surface twice; check memory on the largest session.
3. **The camera:** `Navigator.move` already computes the new view; the live view gets its pose from
   `camera.pose_camera(framer, pose)` (the same function as the exact picture, so the switch on release doesn't jump),
   then `Render()`. No VTK interactor style: the Navigator keeps its keys and mouse rules.
4. **Only simple frames:** overview, slide, hold and view parts without close-up effects, dissolves or cards. Anything
   else (close-ups with wiggle or cuts, flat pieces, a part with its own look) keeps the rough picture of Phase 4.
5. **Overlays:** the legend, scale bar, captions, arrows, path markers and the orientation marker are hidden while
   the live view shows (a native OpenGL view can't have Qt widgets painted over it), and come back with the exact
   picture on release. The rotation-centre marker can be a small VTK sphere in the live view.
6. Preferences ▸ While moving gains **live 3D view (graphics card)**, offered only on a GPU renderer (never in
   software rendering, where it would be slower than the rough picture).

**Tests:** the logic is tested off-screen with a software render window (the live view made, actors in step with the
data, the pose identical to the exact picture's camera, hidden on release, simple frames only, never in movies); the
real card is checked by hand on the user's computer (a short checklist in the hand-off). Measure with
`preview_moves.py` before and after.

**Risks:** native GL widgets on Linux (X11 vs Wayland; the user's desktop needs checking); the card's driver mismatch
breaks it until a restart (then fall back to rough pictures with a message); keeping two sets of actors in step is
where bugs would hide (a test compares the actor lists after every kind of change); twice the card memory for surfaces.

**Later:** keyboard flying and recording (9.4.3) build on this view.

## Order

1. The restart, then step 0 and the two gates (shown to the user).
2. Part A if gate A passes (smaller, and it helps every full picture).
3. Part B if gate B passes, starting with a one-day spike: the live view on the demo with plain actors, to check
   speed, the switch on release and the desktop, before building the rest.
4. Each part ends like a phase: tests, numbers before and after, hand-off, user check.

Until the restart, the release of 3.7.0 can go ahead without them (they are Stretch items).
