# Hand-offs (PLAN-3.7)

Newest at the top. One entry at the end of every phase and every Stop.

## Phase 0: survey, baseline and questions (2026-12-06)

**What was done.** Survey (`docs/dev/plan-3.7-survey.md`), shortcut table (`docs/dev/shortcuts.md`) with a test,
picture helper (`tests/picture_compare.py`), benchmarks (`benchmarks/`, asv, plus `window_stalls.py` and
`frame_steps.py`), package versions (`docs/dev/env-3.6.2.txt`), baseline numbers (`docs/dev/performance.md`),
a lighter `test_match_cropped_at_import`, `handoff/` in `.gitignore`. No app code changed.

**1. What the checks covered, and what they could not**
- Ran on a Linux cloud computer: 4 cores, 15 GB, no graphics card (software rendering), pip packages (conda could not be
  reached from there). Not tested: Windows, macOS, a graphics card, conda-forge's VTK, the user's own data.
- Test suite (782 tests) in two halves: everything passed except
  - `test_export.py::test_estimates_are_close`: the file-size estimate was 35.01 % off, the limit is 35 %. Likely the
    video encoder version of this computer's `imageio-ffmpeg`. Fails alone too.
  - `test_part_style.py::test_slow_playback_shows_evenly_spaced_frames`: a timing test; software drawing on 4 cores is
    too slow for it. Fails alone too.
  - `test_parts_panel.py::test_closeup_structure_dropdown` failed once in a whole run and passed alone and in the next
    whole run: a flaky test, to watch.
  - Skipped: 9 (Windows-only and similar).
  These three were not changed. If they pass on the user's computer, they are this computer's; if not, Phase 1 looks.
- **The whole suite in one process needs more than 13 GB** and was stopped twice by the 15 GB limit. The plan's goal
  "the suite runs on a 7 GB computer" (R26) is met for the one test it named (6.5 GB → 2.0 GB), not for the whole suite.
- The R19 crash did not happen on the demo (also at 8 × its voxels). Reproducing it needs the user's data.

**2. Pictures** (in `handoff/`, not committed)
- `phase0-reference-3.6.2.mp4`: the demo movie made by 3.6.2 at 960 × 540 (637 frames), to compare later phases by eye.
- `phase0-reference-3.6.2-sheet.png`: 12 frames of it.

**3. User check**
- Answer the 19 questions (sent in the chat; the answers go to `docs/dev/plan-3.7-answers.md`).
- On your computer, with the `tomoreveal` conda environment active and the 3.6.2 code:
  1. `python -m pytest` and note whether the three tests above fail there too, how long it takes, and whether it
     finishes (memory).
  2. `conda list --explicit > docs/dev/env-3.6.2-conda.txt`.
  3. The numbers of question 14.

**4. What to send back:** the answers; the output of `tomoreveal --diagnose`; the test result line; the conda list file.
