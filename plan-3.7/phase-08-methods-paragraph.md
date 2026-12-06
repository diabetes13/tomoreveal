# Phase 8: methods paragraph and settings file with every movie (R29, about 2–3 days)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.8.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** a filled-in methods paragraph for the demo project (text only) before writing the template code.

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

**Then: release 3.8.0.** Do the [Release step](release-step.md) and go through the 3.8.0 checklist at the end of that file.

[← Phase 7](phase-07-split-anywhere.md) · [Index](../PLAN-3.7.md) · [Phase 9 →](phase-09-camera-moves.md)
