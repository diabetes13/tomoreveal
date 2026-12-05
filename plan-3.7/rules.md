# Rules for Claude Code (read before any phase)

*Part of [PLAN-3.7](../PLAN-3.7.md), the index.*

**Working**
- **Survey first, trust names second.** Function names and modules in this plan are from commit `e86c41d`. Check them against the current code before changing anything; where they differ, follow the code and note the difference in the commit message. No line numbers are given on purpose.
- **One phase = one or more commits**, each with tests passing (`python -m pytest`). Never mix two phases in one commit. Stop at every **Stop** and at the end of each phase.
- **Measure before speeding up.** Speed steps (2.2, 2.3, Phase 3, Phase 4, 17.3) start by timing the thing on the demo data, and use the user's numbers where they sent some. Put the numbers before and after in `docs/dev/performance.md`. If a speed step doesn't help, say so and leave it out. Features are not dropped by this rule.
- **Hand-off at the end of every phase and every Stop**, in the chat and in `docs/dev/handoff.md` (newest at the top):
  1. what the tests and checks covered, and what they could not;
  2. pictures: before/after frames of the demo data as PNG contact sheets (and a short MP4 where motion matters) in `handoff/` in the repository folder, which Phase 0 adds to `.gitignore`, so it is never committed;
  3. the phase's **User check**, as exact steps;
  4. what to send back (numbers from `tomoreveal flat-bench` or `--diagnose`, a project file, a screen recording).
- **Progress log:** read [progress.md](progress.md) at the start of every session. At the end of every phase and every Stop, update the phase's status row and add a short entry at the top of its log (5–10 lines, using the template there). Commit it with the phase's last commit.
- **CLAUDE.md:** if the repository has one on this machine, update it yourself at the end of each phase (layout, conventions, pitfalls). Do not replace it wholesale.
- **Version:** bump it (`tomoreveal/common.py`, README "This is version …", `CHANGELOG.md`) only at a release (the Release step in [release-step.md](release-step.md), after Phases 4, 8, 11, 13, 15 and 18).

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
