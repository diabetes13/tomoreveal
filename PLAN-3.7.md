# PLAN-3.7: TomoReveal 3.7 and later (index)

A phased plan for Claude Code. It follows PLAN-3.6.md and does not replace it. It brings together three documents into one order of work. This file is the index; each phase and each shared part has its own file in [`plan-3.7/`](plan-3.7/) (listed below).

| Source | What it holds | Request numbers here |
|---|---|---|
| **PLAN-3.7** (first version of this plan) | 25 user requests: bugs, camera, cutting, styles, text, models, export of parts | R1–R25 |
| **TomoReveal improvement plan** (5 Dec 2026) | Ideas from other apps: speed fixes, render cache, command-line rendering, methods text, slice averaging, web export, later ideas | R26–R35 |
| **TomoReveal: a smoother window** (1 Dec 2026) | 7 proposals to make the window feel fast, and later render speed-ups | R36–R43 |

Where two documents asked for the same thing, it is one step here, and the step names both requests. The plan was then checked three ways: against the code, against the three sources, and for hidden assumptions. What that changed is in [review-and-sources.md](plan-3.7/review-and-sources.md).

**Starting point:** `diabetes13/tomoreveal`, commit `e86c41d` ("3.6.2: version, README and change log"), `__version__ = "3.6.2"`. The notes on the code ([code-notes.md](plan-3.7/code-notes.md)) come from reading that commit. If your copy differs, Phase 0 reconciles the names.

**Releases** (suggested; the user can change this in Phase 0, question 18). Each release is a working app, so stopping after any of them leaves something useful:

| Release | Phases | What it brings |
|---|---|---|
| **3.7.0** | [0](plan-3.7/phase-00-survey-baseline-questions.md), [1](plan-3.7/phase-01-bug-fixes.md), [2](plan-3.7/phase-02-quick-speed-fixes.md), [3](plan-3.7/phase-03-long-jobs-flat-membranes.md), [4](plan-3.7/phase-04-smoother-window.md) | The bug fixes, flat membranes without crashes, quick speed fixes, a smoother window |
| **3.8.0** | [5](plan-3.7/phase-05-structure-order-legend.md), [6](plan-3.7/phase-06-locking.md), [7](plan-3.7/phase-07-split-anywhere.md), [8](plan-3.7/phase-08-methods-paragraph.md) | Structure order and the legend, removing structures, locking, split anywhere, a methods paragraph with every movie |
| **3.9.0** | [9](plan-3.7/phase-09-camera-moves.md), [10](plan-3.7/phase-10-cuts-and-reveals.md), [11](plan-3.7/phase-11-object-turns.md) | Camera turns around any axis, better path points, cuts and reveals, turning single objects |
| **3.10.0** | [12](plan-3.7/phase-12-surface-styles.md), [13](plan-3.7/phase-13-arrows-and-text.md) | Surface and mesh styles, colour by a measurement, filled shapes, fonts and styled text |
| **3.11.0** | [14](plan-3.7/phase-14-models.md), [15](plan-3.7/phase-15-export-import-parts.md) | Atomic models and maps, export and import of parts |
| **3.12.0** | [16](plan-3.7/phase-16-movie-cache.md), [17](plan-3.7/phase-17-command-line-cluster.md), [18](plan-3.7/phase-18-model-export.md) | Re-make only the changed parts of a movie, make movies on a cluster, 3D model export |

Items marked **Stretch** are done only after the core of their phase is accepted and the user asks for them. [stretch-and-later.md](plan-3.7/stretch-and-later.md) lists them all, with the ideas that have no phase yet.

---

## How to use this plan (for the user)

1. In the TomoReveal folder, make sure everything is committed, then start a branch: `git checkout -b release-3.7`.
2. Give Claude Code this file and say: *"Read PLAN-3.7.md. Do Phase 0 only, ask me the questions in 0.3, then stop."* For each phase, Claude Code reads this index, [rules.md](plan-3.7/rules.md), the phase's own file, and the notes on that phase's requests in [requests.md](plan-3.7/requests.md) and [code-notes.md](plan-3.7/code-notes.md).
3. After that, ask for **one phase at a time** ("Do Phase 1 of PLAN-3.7.md"). Some phases have **Stop** points inside them; Claude Code stops there too.
4. Each phase ends with a **hand-off** (see [rules.md](plan-3.7/rules.md)): what Claude Code checked itself, pictures for you to look at, and a short **User check** to do in the window. Claude Code can't see the window, your data, Windows, macOS, a graphics card or Spartan, so these checks are yours. Do them before asking for the next phase.
5. The order: bug fixes first, then speed and a smoother window, then new features, then faster and cluster rendering. This differs from the improvement plan (which put the render cache right after the quick fixes) on purpose: the bugs and the window affect every session, the render cache only long movies. Question 18 lets you change it.
6. To see where things stand at any time, open [progress.md](plan-3.7/progress.md): one status row per phase, and a short entry for each finished phase.

---

## The files

**Read for every phase**

| File | What it holds |
|---|---|
| [rules.md](plan-3.7/rules.md) | Rules for Claude Code: working, hand-offs, older projects and pictures, project files, code |
| [requests.md](plan-3.7/requests.md) | The requests R1–R43, where each is handled, and the answers to the smoother-window review questions |
| [code-notes.md](plan-3.7/code-notes.md) | What the 3.6.2 code already does, and where the bugs and slow spots probably are |

**The phases**

| Phase | What | Release |
|---|---|---|
| [Phase 0](plan-3.7/phase-00-survey-baseline-questions.md) | Survey, baseline and questions | 3.7.0 |
| [Phase 1](plan-3.7/phase-01-bug-fixes.md) | Bug fixes (R10, R16 gaps, R20, R24) | 3.7.0 |
| [Phase 2](plan-3.7/phase-02-quick-speed-fixes.md) | Quick speed fixes (R26, about 1 day) | 3.7.0 |
| [Phase 3](plan-3.7/phase-03-long-jobs-flat-membranes.md) | Long jobs without freezing; flat membranes crash-free and faster (R19, R41) | 3.7.0 |
| [Phase 4](plan-3.7/phase-04-smoother-window.md) | A smoother window (R36–R40, R42) | 3.7.0 |
| [Phase 5](plan-3.7/phase-05-structure-order-legend.md) | Structure order, legend places, removing structures (R15, R16 order, R17, R21) | 3.8.0 |
| [Phase 6](plan-3.7/phase-06-locking.md) | Locking (R9) | 3.8.0 |
| [Phase 7](plan-3.7/phase-07-split-anywhere.md) | Split anything, anywhere (R18) | 3.8.0 |
| [Phase 8](plan-3.7/phase-08-methods-paragraph.md) | Methods paragraph and settings file with every movie (R29, about 2–3 days) | 3.8.0 |
| [Phase 9](plan-3.7/phase-09-camera-moves.md) | Camera moves, rotation axes, flight paths, points (R1, R4, R5, R8, R14) | 3.9.0 |
| [Phase 10](plan-3.7/phase-10-cuts-and-reveals.md) | Cuts, slices and reveals (R3, R11, R22, R23, R30, R33) | 3.9.0 |
| [Phase 11](plan-3.7/phase-11-object-turns.md) | Turning and cutting single objects (R1, R2, R20) | 3.9.0 |
| [Phase 12](plan-3.7/phase-12-surface-styles.md) | Surface and mesh styles, colour by measurement (R6, R32) | 3.10.0 |
| [Phase 13](plan-3.7/phase-13-arrows-and-text.md) | Arrows, shapes and text (R12, R13) | 3.10.0 |
| [Phase 14](plan-3.7/phase-14-models.md) | Atomic models and density maps (R7) | 3.11.0 |
| [Phase 15](plan-3.7/phase-15-export-import-parts.md) | Export and import parts (R25) | 3.11.0 |
| [Phase 16](plan-3.7/phase-16-movie-cache.md) | Re-make only the changed parts of a movie (R27, 1–2 weeks) | 3.12.0 |
| [Phase 17](plan-3.7/phase-17-command-line-cluster.md) | Movies from the command line and on a cluster; faster final render (R28, R43, 1–2 weeks) | 3.12.0 |
| [Phase 18](plan-3.7/phase-18-model-export.md) | 3D model export (R31) | 3.12.0 |

**At the end, and for reference**

| File | What it holds |
|---|---|
| [release-step.md](plan-3.7/release-step.md) | The Release step (after Phases 4, 8, 11, 13, 15 and 18) and the user's checklist for each release |
| [stretch-and-later.md](plan-3.7/stretch-and-later.md) | All Stretch items, ideas with no phase yet, and what was left out on purpose |
| [review-and-sources.md](plan-3.7/review-and-sources.md) | What the reviews changed, and the sources of the ideas |
| [progress.md](plan-3.7/progress.md) | **Where things stand:** a status row per phase and a short log entry for each finished phase or Stop, written by Claude Code |
