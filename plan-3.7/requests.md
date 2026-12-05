# The requests

*Part of [PLAN-3.7](../PLAN-3.7.md), the index.*

## From the user (R1–R25)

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

## From the improvement plan (R26–R35)

| # | Idea | Learned from | Effort (rough) | Phase |
|---|---|---|---|---|
| R26 | Quick speed fixes: no tomogram copy when reading MRC, faster normals, VTK threads, a test that fits in 7 GB | — | about 1 day | 0 (the test), 2 |
| R27 | Re-render only the parts of a movie that changed | a video editor's render cache | 1–2 weeks | 16 |
| R28 | Render a saved project from the command line, split across processes; a render queue | a 3D app's "placeholders" render farm | 1–2 weeks | 17 |
| R29 | A methods paragraph and a settings file next to every movie | command logs and Python traces in viewers | 2–3 days | 8 |
| R30 | Slice averaging (slice thickness) | a tomography slicer | 2–3 days | 10 |
| R31 | Export an interactive 3D web page (HTML) and a 3D model (GLB) | PyVista's HTML export | 3–5 days | 18 (GLB); HTML: Stretch |
| R32 | Colour by a measurement (size, class, score, distance to a membrane) with a colour key | a molecular viewer's colour by attribute | — | 12 |
| R33 | Slices at any angle | a tomography slicer | large | 10 (in 3D only; a 2D slicer: [stretch-and-later.md](stretch-and-later.md)) |
| R34 | Volume rendering for dense features | several 3D apps | large | Stretch ([stretch-and-later.md](stretch-and-later.md)) |
| R35 | Catch slowdowns before release: timed benchmark jobs | napari's benchmarks (asv) | — | 0 + every release |

## From "a smoother window" (R36–R43)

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
