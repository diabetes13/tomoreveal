# Progress log

*Part of [PLAN-3.7](../PLAN-3.7.md), the index.*

Claude Code keeps this file up to date. At the end of every phase, and at every Stop, it does two things:
- updates the phase's row in the status table;
- adds a short entry at the top of the log.

It reads this file first in every new session, to see where things stand.

## Status

| Phase | Status | Last change | Notes |
|---|---|---|---|
| Plan | done | 6 Dec 2026 | Combined, reviewed five times, split into files, mock-ups and progress log added |
| [0](phase-00-survey-baseline-questions.md) Survey, baseline, questions | done (User check: graphics numbers after a restart) | 6 Dec 2026 | Answers in `docs/dev/plan-3.7-answers.md`; main (3.7.1) merged in; no CI (question 15); NVIDIA numbers after a restart |
| [1](phase-01-bug-fixes.md) Bug fixes | waiting for the User check | 6 Dec 2026 | 1.1–1.4 done; legend mock-up approved ("continue"); user check after a restart |
| [2](phase-02-quick-speed-fixes.md) Quick speed fixes | waiting for the User check | 6 Dec 2026 | 2.1–2.3 done; largest session opens in 6.4 s (was 10.0 s) |
| [3](phase-03-long-jobs-flat-membranes.md) Long jobs, flat membranes | waiting for the User check | 7 Dec 2026 | 3.1–3.3 done; flat sheets 1.7–2.1× faster, in a helper process; question 3.2.4 (three freezes left) asked |
| [4](phase-04-smoother-window.md) Smoother window | waiting for the User check | 7 Dec 2026 | 4.1, 4.2, 4.4, 4.5b done; 4.3 and 4.5 measured and left out; question 16: part A done (effects on the NVIDIA card, outline pass fix), part B not needed |
| Release 3.7.0 (as 3.8.0) | done (version 3.8.0 on `plan-3.7-work`; tag and merge into `main` when the user asks) | 7 Dec 2026 | Numbered 3.8.0 (3.7.0/3.7.1 already exist); user's checklist passed |
| [5](phase-05-structure-order-legend.md) Structure order, legend, remove | waiting for the User check | 7 Dec 2026 | 5.1–5.3 done on `plan-3.7-phase5` (worktree `../TomoReveal-phase5`); answers: menu only, select rows first, every label |
| [6](phase-06-locking.md) Locking | done (user check: "both work") | 7 Dec 2026 | Mock-ups approved ("go ahead"); parts, items, Lock all; one guard where undo steps are recorded; on `free-rotation` |
| [7](phase-07-split-anywhere.md) Split anywhere | done (user check: "both work") | 7 Dec 2026 | Design note and mock-ups approved ("go ahead"); `span`, join, bar split; on `free-rotation` |
| [8](phase-08-methods-paragraph.md) Methods paragraph | not started | | |
| Release 3.8.0 | not started | | |
| [9](phase-09-camera-moves.md) Camera moves, points | waiting for the User check | 8 Dec 2026 | Branch `plan-3.7-phase9` (worktree `../TomoReveal-phase9`); mock-ups approved ("Yes, as proposed"); 9.1–9.5 done; the user asked to go on without stopping and test later; one check list in `docs/dev/handoff.md` |
| [10](phase-10-cuts-and-reveals.md) Cuts and reveals | not started | | |
| [11](phase-11-object-turns.md) Object turns | not started | | |
| Release 3.9.0 | not started | | |
| [12](phase-12-surface-styles.md) Surface styles | done, user check waiting | | |
| [13](phase-13-arrows-and-text.md) Arrows and text | done, user check waiting | 9 Dec 2026 | |
| Release 3.10.0 | done as 3.12.0 | 9 Dec 2026 | Phases 12–13 |
| [14](phase-14-models.md) Models | done, user check waiting | 9 Dec 2026 | |
| [15](phase-15-export-import-parts.md) Export and import parts | done, user check waiting | 9 Dec 2026 | video clip parts (answer 9); `.trparts` later |
| Release 3.11.0 | done as 3.13.0 | 9 Dec 2026 | Phases 14–15 |
| [16](phase-16-movie-cache.md) Movie cache | not started | | |
| [17](phase-17-command-line-cluster.md) Command line, cluster | not started | | |
| [18](phase-18-model-export.md) 3D model export | not started | | |
| Release 3.12.0 | not started | | |

The status is one of these: **not started**, **in progress**, **waiting for mock-up approval**, **stopped at a Stop (waiting for the user)**, **waiting for the User check**, **done**, or **skipped** (with the reason).

## Log

Newest first. Keep each entry short: 5–10 lines. Details belong in the commit messages and in `docs/dev/handoff.md`.

Template:

```
### YYYY-MM-DD: Phase N (or N.x Stop): short title
- Done: what was built or fixed, in a few words each.
- Commits: first..last commit hashes.
- Tests: passed / failed (which), and anything not tested.
- Changed for old projects: none, or what (golden frames re-recorded?).
- Not done / moved: anything skipped, shrunk or turned into a Stretch, and why.
- User check: waiting / done (what the user said).
- Next: the next phase, or what is needed from the user first.
```

### 2026-12-09: the six put-off window items built ("Yes, as suggested")
- Done: 10.1.5 `cuts.handles` / `dragged`, `gui_cutdrag.py` (CutDrag in OverlayDrag); 10.4.2 `cap` "solid" (`Renderer._cap_kind`, flat unlit inner faces, `CAP_SOLID`), feature `solid_caps`; 15 `.trparts` (`trparts.py`, `gui_trparts.py`, `parts.rescale_spec` shared with `bin_spec`, `cuts.rescale_cuts`, `models.rescale_place`); 11.5 kinds lift / explode (`objects.lift_explode`, frames `om.t` / `om.shadow` / `om.ex`, `Renderer._exploded`, `_lifted_points`), feature `lift_explode`; 10.5.2 inset (`crop["inset"]`, `Renderer._inset_picture` / `_put_inset`), feature `inset`; 10.2.5 any angle (`slice_axis` "any" + `slice_angle`, `parts.slice_angle` / `plane_range` / `angle_of`, frames `ax` "any" + `an` + float `ak`, `Renderer._angle_slice`), feature `any_angle`.
- Tests: `test_cut_drag.py`, `test_solid_caps.py`, `test_trparts.py`, `test_lift_explode.py`, `test_inset.py`, `test_any_angle.py`.
- Not done: dragging the any-angle plane's handle; a lift turning around other axes.

### 2026-12-09: the put-off items ("do all these")
- Done: setup warning (already fixed in 3.10.0); EGL for `tomoreveal render` without a screen (`render.card_without_screen`, `use_card_without_screen`, `no_screen`; test `test_without_a_screen`); NVENC measured, not adopted (performance.md).
- Stop: mock-ups `handoff/extras-mockups.md` (10.4.2 solid caps, 15 `.trparts`, 11.5 lift out / explode, 10.2.5 any angle, 10.5.2 inset, 10.1.5 dragging cut faces), six questions.

### 2026-12-09: Phase 18 left out
- The user does not need the export (web page or model file): "no they dont need it". PLAN-3.7 ends with Phase 17.

### 2026-12-09: Phase 17: command line and a faster final render (Stop for the user's check)
- Answers ("Yes, as suggested"): no Spartan; options as proposed; --data-folder else a message; processor-side speed-ups only.
- Done: `prepare.py` (thresholds_wanted, surface_params, part_flats_wanted, find_sources, open_project, make_ready; the window calls them), `cli.cmd_render` / `parts_wanted`, `encode.Pipe` sends frames from a thread; flying edges measured and not adopted.
- Tests: `tests/test_render_cli.py` (3). Full suite: 1186 passed, 7 skipped, 11 warnings in 1206.76s (0:20:06).
- Not done: the cluster part (answer 17), the render queue (several projects in one command instead), GPU encoding / EGL (the user tests later).
- Next: the user's check; Phase 18 (model export): ask the user again about the web page or model file first (answer 19).

### 2026-12-09: Phase 17 Stop: mock-ups (command line, faster final render)
- Done: `handoff/phase17-mockups.md`: `tomoreveal render` help and an example run, a faster final render (measured first); the cluster part dropped (answer 17). Four questions.
- Next: the user's answers, then build.

### 2026-12-09: Phase 16: make again only what changed (Stop for the user's check)
- Answers ("go ahead" = as suggested): off at first, 20 GB, own folder or chosen, pictures kept for --frames-dir.
- Done: `pieces.py` (layout, part_digests, context, piece_key, store: has / commit / prune / clear / usage); `movie._Pieces` (MovieJob(reuse=)), `encode.join_encoded`; Preferences ▸ Making movies, File ▸ Clear the movie cache…, Make movie texts (`gui_render.movie_steps`, `_render_done`).
- Tests: `tests/test_movie_pieces.py` (6). Full suite: see the commit.
- Changed for old projects: none (off by default; the chunk path is unchanged).
- Not done: a command-line switch; the plan's full walk-the-spec test (representative settings only).
- Next: the user's check; Phase 17 (command line and cluster), mock-ups first.

### 2026-12-09: Fixes after 3.13.0 (the user's first try)
- Done: Back to the middle button (`CentreChip`), a model's Shown in parts (`gui_models.parts_button`), fly-through fades smooth / eased at the ends / legend rows kept (`flythrough.fade_frames`, frames `near`), a part's Tomogram row in plain words (`parts.tomo_change`; the user's reminder of 2026-12-07, done).
- Tests: `tests/test_user_fixes_313.py`, `test_flythrough.py` (+2 checks). Full suite: see the commit.
- Next: Phase 16 mock-ups (the user said "go to the next steps").

### 2026-12-09: Release 3.13.0 (Phases 14–15; the plan's "3.11.0")
- Done on "Release them": README pictures 37 (models) and 38 (clips), CHANGELOG 3.13.0, version 3.13.0, benchmarks against 3.12.0 (nothing slower beyond noise). Not tagged, merged or pushed.
- Next: the user's checks; Phase 16 (movie cache), mock-ups first, when the user says.

### 2026-12-09: Phase 15: clips (Stop for the user's check)
- Answers (2026-12-09, "Yes, as suggested"): any movie file; fit by default, fill as a choice; labels hidden on clips by default; own speed only; `.trparts` later.
- Done: `clips.py` (probe, Reader, placed, frame_at, new_clip, split_at, notes), `gui_clips.py` (add, clip_rows, ask_export, clip_spec, export); clip parts through the card path in `build_plan` (`clip_t`, `clip_hide`), drawn in `Renderer.draw_card`; annotations on clips; split / join; project `clip_files` (kind "clip"), feature `clips`; methods `_clip_words`; timeline filmstrip and trim (`trimming` / `trimmed`); Add part entries; README, CHANGELOG.
- Tests: `tests/test_clips.py` (7). Full suite: see the commit.
- Changed for old projects: none.
- Not done: selecting several blocks for an export (a from / to choice in the dialog instead); `.trparts` (later, the user's answer); speeds other than 1×.
- Next: the user's check; the release step for Phases 14–15 on the user's word; Phase 16.

### 2026-12-09: Phase 15 Stop: mock-ups (clips)
- Done: following answer 9 (a clip = a finished piece of video on the timeline is the main feature), pictures `handoff/phase15-timeline.png` (a clip part with frame pictures and trim ends) and `phase15-fit-fill.png`; Export as a clip dialog, Video clip part and its settings, five questions in `handoff/phase15-mockups.md`.
- Tests: none changed (no code changed).
- Next: the user's answers (any movie file, fit or fill, labels on clips, speed, re-editable parts now or later), then build.

### 2026-12-09: Phase 14: models (Stop for the user's check)
- Answers (2026-12-09, "Yes, as suggested"): gemmi installed and added; drawn from its own surface; one colour by default; placed by a click on a surface; tests with a made-up file until the user sends an example.
- Done: `models.py`, `gui_models.py`; Studio / Dataset model sources; project files, flip / bin / merge; methods sentence; feature `models`; README Models section, Supported files row; `environment.yml` and `pyproject.toml` list gemmi.
- Tests: `tests/test_models.py` (9: looks, Å → voxels and the mask, a map's origin, standing on a surface, a flip keeps the hand, a model as a structure, notes, project / flip / methods, adding and placing in the window with undo); `test_requires` now uses a future feature name. Full suite: see the commit.
- Changed for old projects: none.
- Not done: a real PDB / EMDB file (the user sends one later); download by ID, particle lists, a drag handle (Stretch); Smoother surface and Flat sheet are not offered for models.
- Next: the user's check, then Phase 15.

### 2026-12-09: Phase 14 Stop: design note and mock-ups
- Done: `docs/dev/models.md` (a model = one more structure: drawn from its own fine surface, a cropped voxel mask with its offset for framing, objects, shadows, picking; keys `model:<id>#1`; places where the mask is not enough). Pictures of a made-up trimer: `handoff/phase14-looks.png`, `phase14-on-membrane.png`, `phase14-fine-vs-voxels.png`; layouts and five questions in `handoff/phase14-mockups.md`.
- Tests: none changed (no code changed).
- Next: the user's answers (gemmi, drawn surface vs voxels, colour, placing, an example file), then build Phase 14.

### 2026-12-09: Release 3.12.0 (Phases 12–13; the plan's "3.10.0")
- Done on the user's "release": README text and pictures 34–36, change log 3.12.0, version 3.12.0, benchmarks against 3.11.0 (nothing slower).
- Tests: full suite with real data, see the commit.
- User check: the Phase 12 and 13 steps in `docs/dev/handoff.md`; not tagged, merged or pushed.
- Next: Phase 14 (models), mock-ups first, when the user says.

### 2026-12-09: Phase 13: arrows, shapes and text (Stop for the user's check)
- Done: 13.1 fills for ellipses and rectangles (colour, opacity), Block arrow (sized by width and head, own edge), arrowheads triangle / open V / concave / round dot / bar, curved and freehand arrows as a filled body that tapers to the head. 13.2 fonts (`fonts.py`: the computer's fonts found once, cached in TomoReveal's folder; FontBox = TomoReveal's own font, the common ones, "More fonts…" with a search box; a missing font falls back and the window says so once); styled words (`textruns.py`, `gui_richtext.RichText`: B / I / x² / x₂ on the selected words) in text boxes, arrow labels, captions, the title, cards and structure names (legend); whole-text underline, strike, outline, shadow, letter and line spacing, box padding and corners; feature `text_styles`.
- Tests: `tests/test_text_styles.py` (13); window tests moved to the new text field; full suite: see the commit.
- Changed for old projects: none (texts without a font or styled words take the old drawing; golden files unchanged).
- Not done: Ubuntu's bold face is not found (its file says "Regular"; falls back to a heavier face or the regular one); styled words in the scale bar and colour key (font only).
- User check: waiting (steps in `docs/dev/handoff.md`).
- Next: the release step after the check.

### 2026-12-09: Phase 13 Stop: mock-ups
- Done: pictures over a demo frame (`handoff/phase13-fills.png`, `phase13-heads.png`, `phase13-text.png`): filled ellipse and box, block arrow, filled curved arrow, five arrowheads; a text box in another font with an italic species name, superscript and subscript; a caption with outline and shadow; an italic legend row. Layout and four questions in `handoff/phase13-mockups.md`.
- Answers (2026-12-09): fonts = a short list of common fonts plus "More fonts…"; italic words in the structure's Name field; block arrow sized by width and head; filled curved arrows taper.
- Next: build Phase 13, then the release step.

### 2026-12-08: Phase 12: surface and mesh styles, colour by a measurement (Stop for the user's check)
- Done: Style kinds Mesh, Mesh over surface, Square mesh (`surface_styles.py`, `render_styles.py`: line actors, far lines and inner walls of hollow objects left out); Colour by height, distance to another structure, curvature, size of each object (diameter / volume), ramps viridis / cividis / magma, reversed; colour key label (under the legend); methods sentence; per-part styles (`part["look"]["styles"]`, Style of row); saved looks keep styles by name; half size scales spacing; feature `surface_styles`.
- Mock-up answers (2026-12-08): back lines hidden; spacing about 1/12 of a typical object (2–16 voxels); distance to the nearest surface; one colour key item; mesh styles without soft shadows.
- Tests: `tests/test_surface_styles.py` (10); full suite: see the commit.
- Changed for old projects: none (golden files unchanged).
- Not done: line settings per part (only kind and colour-by kind); soft shadows on mesh lines; particle class and score (Phase 14).
- User check: waiting (steps in `docs/dev/handoff.md`).
- Next: Phase 13 (arrows and text) after the check.

### 2026-12-08: Phase 12 Stop: mock-ups
- Done: pictures from the demo (`handoff/phase12-mesh.png`, `phase12-mesh-all.png`, `phase12-colour-by.png`): mesh, mesh over a see-through surface, square mesh (3 nm close, 8 nm on the whole scene); colour by height, distance to particles, curvature, size of each vesicle, with a colour key. Layout of the Style section and five questions in `handoff/phase12-mockups.md`.
- Found: a real surface has too many triangles to read as a mesh (the styles draw a thinned copy); lines closer than about 8 nm run together in a whole-scene view.
- User check: waiting (the five questions).
- Next: build Phase 12 after the answers.

### 2026-12-08: 3.11.0 released (the plan's "3.9.0", Phases 10–11): done
- The user said "release it" before going through the checklist (they test later). Version 3.11.0 in `common.py`, README and the change log. Not tagged, merged or pushed (only when asked).

### 2026-12-08: Release step for Phases 10–11 (the plan's "3.9.0"): Stop
- Done: steps 1–6 (README pictures 32, 33; change log draft; `camera-and-transforms.md` object moves; full suite with real data; Linux installer and `--diagnose`; benchmarks against 3.10.0, nothing slower). `test_a_path_that_fails_is_left_out_with_its_reason` now waits for the path instead of a fixed second.
- User check: steps 8–9 (checklist in `docs/dev/handoff.md`), version (proposed 3.11.0).
- Next: on "release": version, README and change log; tag and merge only when asked.

### 2026-12-08: 10.4 answers
- The user kept the pale tint as it is (60 % towards white) and chose solid caps "later" (moved to `stretch-and-later.md`). 10.4 is done as the pale-inside version.

### 2026-12-08: Phase 11 Stop: turning and cutting single objects
- The user answered the mock-ups "Yes, as proposed" (a section in a part's settings; no baked shadows while turning; one "how it goes" per part).
- Done: `objects.py` (`move_of`, `new_move`, `frame_moves` → frames `om`, a turn held until another part moves the same objects; `moved_point`; `frame_goes` → `vgo`, `go_amounts`); `Renderer._apply_object_moves` / `_reset_moves` / `_om_clipped` (user matrices, rest mesh, plane cut fixed to the objects, pale caps; shrink = matrix, sink = own z plane, pop); `picture_looks` skips moving actors' baked shadows; annotations follow; `gui_objects.py` (`object_rows`, `go_row`), `gui_clicks.MoveObjects` / `TurnObject`, Close-up ▸ Turn an object…; features `object_moves`, `go_styles`; `flip_spec` / `bin_spec` / `merge_settings`, the window's `_object_refs`.
- Commits: this entry's commit (on `free-rotation`).
- Tests: new `tests/test_objects.py`; full suite (see the commit).
- Changed for old projects: none (frames get `om` / `vgo` only when used).
- Not done / moved: a box fixed to the object; cutting in the background (quick for one object); "how it goes" for a close-up's Other structures; 11.5 lift out / explode (Stretch).
- User check: waiting.
- Next: the release step for the plan's 3.9.0, after the user's check and the two 10.4 questions.

### 2026-12-08: Phase 11 Stop: mock-ups
- The user put off the 10.4 questions again ("let's do this later go on to the next one").
- Done: text mock-ups `handoff/phase11-mockups.md` (A Move an object settings, B cut and turn, C how structures come and go) and faked demo pictures `phase11-turn.png`, `phase11-cut-turn.png`, `phase11-come-go.png`. No code changed.
- Commits: this entry's commit (on `free-rotation`).
- Tests: none needed (no code changed).
- Changed for old projects: none.
- User check: the three questions in the mock-ups.
- Next: 11.1 (object turn) on the user's answers.

### 2026-12-08: Phase 10.6 Stop: slice thickness (Phase 10 done)
- Done: `parts.thickness_of` / `mean_slice`, frames `th`, the Renderer's slice and sections, the Slices view ("5-slice average"), the methods text; Look step ▸ Slice thickness (with nm), a part's More settings ▸ Slice thickness; Slice crop moved under More settings too; feature "slice_thickness".
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_slice_thickness.py` (4).
- Changed for old projects: none (golden plan and frames unchanged).
- Not done / moved: averaged slices are worked out each time the slice changes (no cache beyond the current slice; 5 slices of 1440 × 1024 took 32 ms in the plan's measurement).
- User check: waiting (with 10.1–10.5; Phase 10's list in `plan-3.7/phase-10-cuts-and-reveals.md`).
- Next: the two 10.4 questions (pale tint, solid caps), then Phase 11 on the user's yes.

### 2026-12-08: Phase 10.5 Stop: a region of the slice, slice crop
- The user put off the 10.4 questions (tint, solid caps): "ask me them later, move to the next step now".
- Done: D1 close-up part of a region of the slice (`part["slice_region"]`, `ov(box=)`, `gui_clicks.SliceRegion` / `slice_rect`, Close-up ▸ a region of the slice I draw…, region rows); D2 slice crop in any part (`part["slice_crop"]`, frames `crop`, hide via the slice's planes, dim / blur via `render.crop_outside`, outline actor; crop rows, `gui_clicks.SliceCrop`); features "slice_region", "slice_crop"; flips, half size, another grid.
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_slice_region.py` (7).
- Changed for old projects: none (golden plan and frames unchanged).
- Not done / moved: the inset (Stretch); the crop is drawn on the Z slice only (not on X / Y sections).
- User check: waiting (with 10.1–10.4).
- Next: 10.6 (slice thickness) on the user's yes; then the 10.4 questions.

### 2026-12-08: Phase 10.4 Stop: pale cut faces prototype
- Done: `cut["cap"]` "pale": `Renderer._apply_caps` (inner actors: same mesh and planes, back faces culled, pale tint, no baked shadows; the structure's actor culls front faces), not on see-through structures, hidden in the id pass (with the X / Y sections, left out of it in 10.2 by mistake); Cut faces row in a cut's settings.
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_cut_open.py::test_pale_inner_faces`, `tests/test_cuts.py` (Cut faces row).
- Changed for old projects: none.
- Not done / moved: 10.4.2 solid caps (waiting for the user's answer to the prototype).
- User check: waiting (picture `handoff/phase10-caps.png`).
- Next: on the user's answer: solid caps (10.4.2), or 10.5 (slice close-up part).

### 2026-12-08: Phase 10.3 Stop: cut it open, peel away
- Done: `cuts.open_cut` (quarter / eighth / plane facing the camera, limited to a box `within`), `only_in`; objects in focus cut like their structure (`Renderer._cut_object`, the see-through rest too); a moving wedge opens from its middle; + Add part ▸ Close-up ▸ Cut it open… / Peel away… and a Cut it open… button in a close-up's settings (`MovieEditor.cut_open`, `peel_away`, `gui_movie.ask_cut_open`); `part["peel"]` (slow fade in `part_visibility`), `requires` "peel".
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_cut_open.py` (5).
- Changed for old projects: none (golden plan and frames unchanged).
- Not done / moved: the plan's two-actor wedge on the graphics card: all six OpenGL planes are in use, so wedges stay on the processor (a moving wedge is cut again each frame: fine on the demo, slower on very large surfaces); cut faces stay open until 10.4 (caps); a cut "already open" is not copied with Duplicate (only_in names the original part).
- User check: waiting (with 10.1 and 10.2).
- Next: 10.4 (caps on cut faces: the pale face prototype first, Stop) on the user's yes.

### 2026-12-08: Phase 10.2 Stop: reveals along X / Y, moving cuts, Reveal presets
- Done: `part["slice_axis"]` (slides along X or Y: frames `ax` / `ak`, side section actors, reveal plane along the axis, label "x k/n", arrows revealed along the axis, timeline tooltip); `flip_spec` / `bin_spec` read it; `requires` "slice_axis"; moving cuts (`part["cuts"]["move"]`, frames `cutq`, `cuts.moved` / `start_of`, custom starts follow flips and sizes); + Add a part ▸ Reveal (slide back, wall along X / Y, walls close in, a box opens); Slide along row; Moves rows; the Slices view says it stays on Z.
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_reveals.py` (6).
- Changed for old projects: none (frames get `ax`, `ak`, `cutq` only when used; golden plan and frames unchanged).
- Not done / moved: 10.2.3 "structures build up behind the slice" (only up to it) and 10.2.5 any angle (Stretch); slice shadows and the on-slice scale bar on side sections; the box frame drawn in the preview shows a moving cut where it is now only when the cut is not selected.
- User check: waiting (with 10.1's).
- Next: 10.3 (cut it open, peel away) on the user's yes.

### 2026-12-08: Phase 10.1 Stop: cuts as objects
- Mock-ups approved ("Yes, as proposed": cuts list in the Structures step; slice region: both, the close-up part first; reveals: the three presets first).
- Done: `cuts.py` (model, which are on, box/plane merging, processor cuts, wedge faces, flips, half size, another grid), frames `cuts`, `requires` "cuts"; Renderer own planes per structure (boxes merge with the clip box), processor cuts in `_use_surfaces`; window `gui_cuts.py` (Cuts list, the cut's inspector page, Cuts in this part, dashed frames in the preview).
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_cuts.py` (11).
- Changed for old projects: none (frames get `cuts` only when there are cuts; golden plan and frames unchanged).
- Not done / moved: the two-actor wedge on the graphics card (for 10.3, where wedges open); objects in focus, flat-sheet pieces and soft shadows are not cut yet; locking a cut; dragging a cut's faces (Stretch).
- User check: waiting.
- Next: 10.2 (reveals along X / Y / Z, moving cut walls) on the user's yes.

### 2026-12-08: Phase 10 Stop: mock-ups
- Done: text mock-ups `handoff/phase10-mockups.md` (A cuts list in the Structures step + a cut's settings; B reveal by moving clip box walls along X / Y / Z, slice riding on the wall; C cut it open, peel away; D slice close-up: D1 its own close-up part per answer 6, D2 crop in place per the plan; E slice thickness) and faked demo pictures `phase10-cuts.png`, `phase10-reveal-x.png`, `phase10-slice-closeup.png`, `phase10-thickness.png`. No code changed.
- Commits: this entry's commit (on `free-rotation`).
- Tests: none needed (no code changed).
- Changed for old projects: none.
- Noticed while faking the pale cut face: with the surfaces wound inwards, VTK's back faces are the outside (as the plan warned): the pale colour must go on the front faces and the structure's colour on the back faces.
- User check: waiting (three questions at the end of the mock-ups).
- Next: 10.1 (cuts as objects) on the user's answers, then Stop.

### 2026-12-08: Release 3.10.0 (the plan's "3.8.0": Phases 6–9)
- Done: the user said "go for it"; version 3.10.0 in `common.py`, README and change log; `pyproject.toml` writes the licence as an SPDX string (`license = "MIT"`, `license-files`, setuptools >= 77), so the build warning is gone.
- Commits: this entry's commit (on `free-rotation`).
- Tests: 1091 passed, 7 skipped, plus `test_methods.py` again after one fix (it looked for "10.0" anywhere, which the version 3.10.0 now contains; it now looks for "10.0 Å").
- Not done: the user's checklist (they will test later); tag `v3.10.0`, merge into `main` and push wait for the user's request; the tomogram fade wording stays for later.
- Next: Phase 10 (cuts, slices and reveals: mock-ups first).

### 2026-12-08: Release step for Phases 6–9 (the plan's "3.8.0"): Stop
- Done: Phase 9 brought into `free-rotation`; README pictures 29–31 from the demo; change log draft (what older projects notice); full suite, Linux installer in a temporary home, `--diagnose`; benchmark jobs 3.9.0 vs this branch (nothing slower).
- Commits: this entry's commit (on `free-rotation`).
- Tests: 1092 passed, 7 skipped.
- Changed for old projects: as under "What older projects notice" in the draft change log (no movie changes).
- Not done / moved: version number, tag and merge wait for the user; no Windows or macOS to try. Noticed: on the demo the fly-through "through the widest gap" flies at z = 9 of 48, so the lower half of the picture shows the empty space below the thin volume (correct, may look odd). The setuptools warning about `project.license` as a table (must change before 2027-02-18) is left for a later fix.
- User check: waiting (checklist in `docs/dev/handoff.md`; the user said they will test later).
- Next: on the user's yes, the version (proposed 3.10.0); then Phase 10.

### 2026-12-08: Phase 9.5: rotation axis everywhere (Phase 9 done)
- Done: `moves.part_axis`; View ▸ Show rotation axis draws the axis of every move of overviews and close-ups (ring along the line of sight); one check list for 9.1–9.5 in `docs/dev/handoff.md`.
- Commits: this entry's commit (Phase 9: 8ac13b0, 948b9e0, 04b644f and this one, on `plan-3.7-phase9`).
- Tests: new `test_axis_line.py` (9); full suite 1092 passed, 7 skipped.
- Changed for old projects: none.
- Not done / moved: models (Phase 14) will use the same rows when they are built.
- User check: waiting (the whole list).
- Next: the user's checks of Phase 9; then Phase 10 (cuts and reveals).

### 2026-12-08: Phase 9.4: fly-through
- Done: `flythrough.py` (widest gap from coarse distance maps of the shown structures, `flight_points`, `fade_frames`); + Add part ▸ Camera path ▸ Fly-through... (`MovieEditor.add_flythrough`, dialog `gui_movie.ask_flythrough`, replaced in `conftest.py`); "Fade structures the camera passes through" on every path through points (`part["fade_near"]`, requires `fade_near`).
- Commits: this entry's commit.
- Tests: new `test_flythrough.py` (8); full suite 1084 passed, 7 skipped.
- Changed for old projects: none.
- Not done / moved: "a point I click" for start / through / end (the points can be dragged afterwards); Fly mode with the keys stays a Stretch.
- Next: 9.5 (the rotation axis drawn for every part).

### 2026-12-08: Phase 9.3: editing camera path points
- The user asked (through the other session) to carry on with 9.3–9.5 without stopping; checks later, all in one list.
- Done: `path_edit.py` (insert on the line, drags facing the camera / along X, Y, Z / in depth, reverse, even speeds, smooth, height); `gui_points.py` (table x / y / z / to next / stop in voxels or nm, the selected point's settings, + Point from this view P, Update U, Delete, Ctrl+click several, the "+" on the line); shortcuts table.
- Changed for users: a dragged point moves facing the camera (was: parallel to the slice; Alt was up and down, now nearer or further).
- Commits: this entry's commit.
- Tests: new `test_path_points.py`; `test_waypoints.py` expects the new drag plane; full suite 1076 passed, 7 skipped.
- Changed for old projects: none (no new keys; paths play as before).
- Not done / moved: box select (Ctrl+click instead); the Stretch items (snap onto surfaces, 3-arrow handle, hover picture).
- Next: 9.4 (fly-through).

### 2026-12-07: Phase 9.1 + 9.2 Stop: camera moves around any axis
- Mock-ups approved: "Yes, as proposed" (close-up orbit shown as Spin around Z; narrow points table; defaults Turn 90°, Rock 25°/30°, Bank 15°, Wobble 10°, 1 cycle).
- Done: `moves.py` (Turn, Spin, Rock, Wobble, Bank; any axis; clicked centre; one distance off Z); overviews and close-ups use it; window rows Camera movement / Axis / Centre / How far / How many (`gui_moves.py`), `PartsPanel.set_many` (one Undo step); requires `camera_moves`, `turn_centre_point`; flips, half size, new grid.
- Fixed in passing: a split part's second piece chose its own scale bar length (Phase 7).
- Commits: this entry's commit (branch `plan-3.7-phase9`).
- Tests: new `test_moves.py` (27), `test_moves_window.py` (4), split test + 7 kinds; full suite 1058 passed, 7 skipped.
- Changed for old projects: none (golden plan, motion, frames unchanged; older keys drawn by the old code).
- Not done / moved: View ▸ Show rotation axis for the new axes is 9.5.
- User check: waiting (steps in `docs/dev/handoff.md`).
- Next: 9.3 (points editing) on the user's yes.

### 2026-12-07: Phase 9 Stop: mock-ups
- Done: text mock-ups (Camera movement with Axis / Centre, five kinds, points table and buttons, fly-through) and a demo picture of the kinds, in `handoff/`.
- Commits: this entry's commit (branch `plan-3.7-phase9`).
- Tests: none needed (no code changed).
- Changed for old projects: none.
- User check: waiting (three questions at the end of `handoff/phase9-mockups.md`).
- Next: 9.1 and 9.2 on the user's yes, then Stop.

### 2026-12-07: Phase 8: methods paragraph and settings file
- Mock-up: the filled-in demo paragraph (text only); the user said "Yes, build it".
- Done: `tomoreveal/methods.py` (`sources`, `paragraph`, `settings_record`, `write`); `MovieJob._finish` writes `name_settings.json` and `name_methods.txt` next to the first movie file (`sources=` from the window, the command line and the browser version); the window's Replace? question lists them; the done page names the methods file.
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_methods.py` (5): the demo paragraph word for word, blanks for unknown values, the paragraph follows the movie (see-through slice, no slide, hidden tomogram, formats / codec / size), structures that differ named, flat sheets' thickness, removed structures left out, a real movie writes both files (checksums = `project.fingerprint`).
- Changed for old projects: none (movies and golden files unchanged; two more files beside each movie).
- Not done / moved: later phases add their sentences (slice averaging 10.6, colour by a measurement 12, models 14); the command line's own Phase 17 work.
- User check: waiting (make a short movie and read `name_methods.txt`: is every value right?).
- Next: the release step (the plan's "3.8.0"; the version number to agree with the user, since 3.9.0 is taken by free rotation).

### 2026-12-07: Phase 7: split anything, anywhere
- Design note `docs/dev/split.md` and mock-ups approved ("go ahead").
- Done: `part["span"]` / `split_from`; `build_plan` works a piece's motion out over its original (frame count and length) and emits its stretch, the next piece carries on (cut, no fade, original's depth range, slice where it began); split for slides, holds, overviews, close-ups; join; snap out of flights; Change both halves / Make this a part of its own; arrow bar Split here; `requires` "span".
- Commits: this entry's commit (on `free-rotation`).
- Tests: `tests/test_split_anywhere.py` (16): every frame identical before and after a split (10 kinds, Soft look), drawn frames equal, split twice + join = original, window split / ask / undo / join, flight snap.
- Changed for old projects: none (golden plan, motion, frames unchanged).
- Not done / moved: camera paths and cards stay unsplittable (Stretch, as planned). "Make this a part of its own" plays its motion from the start over its own length rather than keeping the exact view it started on.
- User check: waiting.
- Next: Phase 8 (methods paragraph), then release (the plan's "3.8.0").

### 2026-12-07: Phase 6: locking
- Mock-ups: a padlock on the timeline block and above the part's settings, greyed settings, a padlock beside a locked label, the "Part 3 is locked" message; the user said "go ahead".
- Done: `part["lock"]`, `a["lock"]`, `spec["overlays"][name]["lock"]`; `edits.locked_changes` / `put_back` in `MovieEditor._push` (record and commit, the only two places that push undo steps); `keep_locked` on undo / redo; `ensure_editable` in remove / move / set / split; timeline, part list, arrows, labels, Edit ▸ Lock all / Unlock all; "This also changes locked part N" for movie-wide edits.
- Commits: this entry's commit (on `free-rotation`, after release 3.9.0's commit).
- Tests: `tests/test_locks.py` (9); full suite at the commit.
- Changed for old projects: none (no locks; older versions ignore the keys, which never change a movie, so no `requires`).
- Not done / moved: nothing. Locking an overview gives it its own view (as "Lock the view" did), so its name becomes "View from here".
- User check: waiting.
- Next: Phase 7 (split anywhere) on the user's go-ahead.

### 2026-12-07: Phase 5: structure order, legend places, removing structures
- Done: one order for the structures (menu, Alt+↑/↓, Sort); legend order of its own and left-out names; a part's own place for every label, gliding over transitions; remove structures (several selected) and Bring back; four new `requires` features.
- Commits: this entry's commit (branch `plan-3.7-phase5`).
- Tests: full suite (see the commit); new `test_order_remove_places.py`, `test_phase5_window.py`.
- Changed for old projects: none (golden plan, frames, motion unchanged).
- User's answers to the mock-ups: right-click menu only; select rows first; Changes apply to: this part for every label.
- User check: waiting (see `docs/dev/handoff.md`).
- Next: merge `plan-3.7-phase5` into `plan-3.7-work` after the check; then Phase 6 (locking).

### 2026-12-07: Phase 5 Stop: requires list, mock-ups
- Done: worktree brought up to 3.8.0; project files list needed features (`requires`, schema 3 only then; unknown ones refused by name); first feature `part_flat_sheet`.
- Commits: this entry's commit.
- Tests: full suite (see the commit); new `tests/test_requires.py`.
- Changed for old projects: none (written as schema 2 unless a part uses flat sheets).
- User check: waiting (mock-ups and three questions in `handoff/phase5-mockups.md`).
- Next: build 5.1–5.3 on the user's answer.

### 2026-12-07: Release 3.8.0 (the plan's 3.7.0)
- Done: the user went through the checklist ("All good, release"); version 3.8.0 in `common.py`, README and change log.
- Commits: this entry's commit.
- Not done: tag `v3.8.0` and the merge into `main` wait for the user's request; nothing pushed.
- Next: Phase 5 (worktree `../TomoReveal-phase5`, branch `plan-3.7-phase5`, made from an older commit: bring it up to date first).

### 2026-12-07: Release step for 3.7.0 (drafted as 3.8.0): Stop
- Done: README (Faster window, measured numbers, Preferences picture), draft change log, `--diagnose` effects line, Linux installer run in a temporary home, benchmark jobs 3.7.1 vs this branch (`benchmarks/compare_checkouts.py`: nothing slower).
- Commits: 50b9964 to this entry's commit.
- Tests: 916 passed, 7 skipped.
- Changed for old projects: as listed under "What older projects notice" in the draft change log (Phase 1 fixes).
- Not done / moved: version number, tag and merge wait for the user; no Windows or macOS to try.
- User check: waiting (checklist in `docs/dev/handoff.md`).
- Next: on the user's yes, version 3.8.0; then Phase 5.

### 2026-12-07: Question 16, part A: picture effects on the graphics card
- Done: outline pass no longer re-sends the surfaces to the card (own mappers); outlines, depth fade, blur and vignette on the NVIDIA card with CuPy for the screen only (Preferences ▸ Picture effects); movie plan per camera change 2× faster.
- Commits: this entry's commit.
- Tests: full suite (see the commit); new `tests/test_gpu_effects_37.py`, `needs_cuda` fixture.
- Changed for old projects: none (movies keep NumPy; all looks pixel-identical).
- Numbers: `fili_5_seg` full Soft picture 0.163 → 0.014 s; dragging 35 → 62 pictures a second.
- Not done / moved: part B (live 3D view) not needed; Slices 3D keeps NumPy.
- User check: waiting (see `docs/dev/handoff.md`).
- Next: the user's check, then the release of 3.7.0.

### 2026-12-07: Question 16, step 0 on the NVIDIA card
- Done: measured after the restart; fixed the driver's wait for the screen refresh and the slice re-sent to the card every picture (pictures identical; Classic ×2 22 → 2.3 ms).
- Commits: bca5d60 and this entry's commit.
- Tests: 906 passed, 9 skipped (sessions' drive unmounted for that run).
- Gates: A (effects on the card) passed; B (live 3D view) not passed: rough pictures 35–37 a second on `fili_5_seg`.
- Next: the user's go-ahead for part A (CuPy, asked before installing) and for caching the plan per camera change; then the 3.7.0 release step.

### 2026-12-07: Phase 4: a smoother window
- Done: rough picture while moving ("same look"), newest request only, Edit ▸ Preferences…, kept frames (scrubbing back is instant), soft shadows in the background, Slices 3D rough while stepping.
- Commits: this entry's commit.
- Tests: 906 passed, 7 skipped (full); new `test_preview_moves_37.py`, `test_frame_store_37.py`.
- Changed for old projects: none (preview only; movies and golden frames unchanged).
- Not done / moved: 4.3 (triangles are not the slow part on the demo), 4.5 (26–36 ms per preview picture, drawn only after a pause); 4.7 waits for question 16.
- User check: waiting (see `docs/dev/handoff.md`).
- Next: question 16 and the user check, then the 3.7.0 release step.

### 2026-12-07: Phase 4 Stop: measured, mock-ups
- Done: `benchmarks/preview_moves.py` (frame times per look; drag, scrub and slider moves); mock-ups of the rough picture (three kinds) and the Preferences dialog.
- Commits: this entry's commit.
- Found: scrubbing and sliders draw no picture until they stop; dragging in Glass draws 5 pictures a second.
- Next: the user's choice of rough picture and approval of the Preferences dialog, then 4.1–4.5b.

### 2026-12-07: Phase 3: long jobs and flat membranes
- Done: 3.1 flat sheets in a helper process (progress, Cancel, memory question, plain out-of-memory message; 1.7–2.1× faster); 3.2 Cancel for loading and binning, newer requests replace older ones, no extra frame when surfaces swap in; 3.3 "flat sheet" per part (preview waits in the background, Make movie waits with progress).
- Commits: this entry's commit.
- Tests: 889 passed, 7 skipped (full), then 27 passed in the files changed after it.
- Changed for old projects: none (the per-part choice is new; flat sheets are made again once, under a new cache tag).
- Not done / moved: 2× on every membrane (decimation unchanged, reason in `performance.md`); three freezes above 0.2 s left, asked (3.2.4).
- User check: waiting (see `docs/dev/handoff.md`); the PARb session path is still to come.
- Next: the answer to 3.2.4, then Phase 4 (mock-ups first).

### 2026-12-06: Phase 3 Stop: measured, mock-ups
- Done: `tomoreveal flat-bench` (hidden; `flat_surface(mark=)`), run on the demo and three of the user's membranes; window-freeze baseline at ×1 and ×2 (`window_stalls.py` now opens 3.7's Slices view).
- Commits: this entry's commit.
- Tests: 868 passed, 7 skipped.
- Numbers: `docs/dev/performance.md` (S-layer: 152 s, 6.2 GB; the fine-grid surface is 90 s of it).
- Next: the user's answer on the three mock-ups (progress + Cancel, out-of-memory message, half-size question), then 3.1–3.3.

### 2026-12-06: Phase 2: quick speed fixes
- Done: 2.1 MRC read once, read-only (peak = file size); 2.2 no consistent-normals pass for ordinary surfaces (same faces); 2.3 VTK threads (STDThread, 24) where VTK is first used, shown in `--diagnose` and Help ▸ Performance.
- Commits: `0c68ddb`, `4b833ed`, `7031195`, and this entry's commit.
- Tests: 867 passed, 7 skipped (full run, 14 min, peak 17.9 GB in one process).
- Numbers: `docs/dev/performance.md` (largest session 10.0 s → 6.4 s; 0.52 GB MRC 1.05 → 0.55 GB).
- Changed for old projects: none (identical surfaces; golden files pass).
- User check: waiting (open the largest session in the window: time and memory).
- Next: Phase 3 (long jobs without freezing; flat membranes crash-free) on the user's go-ahead.

### 2026-12-06: Phase 1 done: legend closes its gap
- Done: 1.3: hidden rows give up their place over the fade (`overlays` legend `empty_rows` "close" / "keep"; new window projects "close"); the leaving row fades faster than its place closes. Legend page: "Empty rows".
- User's answer on the mock-up: "continue" (build as shown).
- Commits: this entry's commit (after `4a61c9e`).
- Tests: 858 passed, 7 skipped. Tried in the window (off-screen): the Movie step's eye hid the vesicles in part 3; pictures in `handoff/phase1-window-legend-*.png`.
- Changed for old projects: none (old projects keep "keep the place").
- User check: waiting (see `docs/dev/handoff.md`).
- Next: Phase 2 (quick speed fixes) on the user's go-ahead.

### 2026-12-06: Phase 1 Stop: shadows, flat sheets, fades; legend mock-up
- Done: 1.1 identity checks + `reset_frame_state` (movie start, preview after other pictures); 1.2 flat sheets kept in every part, objects cut out of the sheet (worker in the window), flat settings in projects; 1.4 shadows and outlines blended while structures fade.
- Commits: this entry's commit.
- Tests: 854 passed, 7 skipped (full run). R24 was not reproduced on the demo; the plan's minimum fixes are in.
- Changed for old projects: only frames inside a fade (shadows and outlines go gradually); golden files unchanged.
- Not done: 1.3 (legend gap), waiting for the mock-up; depth peeling (1.4.3) needed no change in software rendering.
- User check: waiting (see `docs/dev/handoff.md`).
- Next: the user's answer on the legend mock-up, then 1.3.

### 2026-12-06: Phase 0: answers written, 3.7.1 merged in
- Done: branch brought to the user's computer as `plan-3.7-work`; `main` (3.7.1) merged in with no conflicts; shortcut table gained the 3.7 Edit menu keys; answers to 18 of 19 questions in `docs/dev/plan-3.7-answers.md` (19 to be asked again before Phase 18); `docs/dev/env-3.7.1-conda.txt`.
- Commits: `ca9674b` (merge) to this entry's commit.
- Tests: 838 passed, 7 skipped in one run (14 min) on the user's computer; the three tests that failed in the cloud pass here.
- Changed for old projects: none.
- Plan changes from the answers: reveal = clip box walls (X, Y, Z; any angle advanced); paths drawn on a slice, then lifted; R25 = a finished clip into another session; object turns get a chosen axis; no Spartan; no GitHub CI, Claude Code also tries the real window.
- Not done: graphics numbers (`--diagnose`, `window_stalls.py`) wait for a restart: the NVIDIA driver was updated in the background.
- Next: after the restart, the graphics numbers; then Phase 1 on the user's go-ahead.

### 2026-12-06: Phase 0 Stop: survey and baseline done, questions asked
- Done: survey (`docs/dev/plan-3.7-survey.md`), shortcut table + test, picture helper, asv benchmarks, window-freeze and frame-step scripts, package versions, baseline in `docs/dev/performance.md`, reference movie in `handoff/`.
- Commits: `7214f64` to this entry's commit.
- Tests: 782 in two halves; 2 fail on this computer only (file-size estimate 35.01 % vs 35 %, a playback timing test), 1 flaky. The whole suite in one process needs more than 13 GB.
- Changed for old projects: none (no app code changed). `test_match_cropped_at_import` uses a smaller piece of the demo (6.5 GB → 2.0 GB).
- Found: undo keys work only on the timeline; Help ▸ Performance shows 0 s for the 3D drawing with VTK 9.7; project open misses the flat-sheet settings (R10 lead); opening, full size again and Explore 3D freeze the window up to 4 s at 8 × the demo.
- Not done: CI (waits for question 15); the user's conda list and own numbers.
- User check: waiting (answers, `--diagnose`, tests on the user's computer).
- Next: write the answers to `docs/dev/plan-3.7-answers.md`, then Phase 1.

### 2026-12-05: Plan: combined, reviewed and split
- Done: three documents merged into one plan, R1–R43.
- Reviews: three reviewer agents (against the code, against the sources, for hidden assumptions) and a code review of the plan. Their findings were checked and the plan fixed.
- Split into an index (`PLAN-3.7.md`) and one file per phase in `plan-3.7/`.
- Then: `progress.md` added, mock-ups before anything visible, and a fifth check (falsifier) fixed the old-version guard (a `requires` list), the lock's scope, the release approval point, the rule on older projects, and a wrong reference.
- Commits: `246b3b5` to the latest plan commit on `claude/keen-ptolemy-5hps50`.
- No app code changed.
- Next: Phase 0 (survey, baseline, the 19 questions).
