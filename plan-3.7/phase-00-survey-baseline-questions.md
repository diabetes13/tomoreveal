# Phase 0: survey, baseline and questions

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.7.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**0.1 Survey.** Read the modules named in this plan and `docs/dev/camera-and-transforms.md`. Write `docs/dev/plan-3.7-survey.md`:
1. For each request (R1–R43): the functions you will change, and any name in this plan that does not match the code.
2. The long steps that still block the window (R41): surfaces, changing soften or detail, flat membranes, binning, loading, Explore. For each: how long it blocks on the demo data.
3. Where each new project key will have to be wired (flip, size, merge, frame key, lock guard).
4. `docs/dev/shortcuts.md`: every keyboard shortcut and where it works.

**0.2 Baseline.**
1. Run the full test suite; note the time and the peak memory.
2. Make `test_match_cropped_at_import` fit in memory (`match_template` pads the volume), so the suite runs on a 7 GB machine (R26, from the improvement plan's 0.4). This is a test change, not an app change.
3. Record the versions that pass the tests: `conda list --explicit > docs/dev/env-3.6.2.txt` (and the pip list). Later phases compare against it when something changes for no reason.
4. Add `tests/picture_compare.py` (see [rules.md](rules.md)).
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

[← Index](../PLAN-3.7.md) · [Index](../PLAN-3.7.md) · [Phase 1 →](phase-01-bug-fixes.md)
