# Hand-offs (PLAN-3.7)

Newest at the top. One entry at the end of every phase and every Stop.

## After 3.14.0: the six window items built ("Yes, as suggested", 2026-12-09)

Built on `free-rotation` with your answers (darker solid faces, Scale to this tomogram, each object apart, nothing
extra for any angle, inset with lines, one check list). Not released, tagged, merged or pushed. Your checklist:

1. **Drag a cut:** Structures step, select a cut (a box): drag one of its squares in the picture; Shift-drag moves the
   whole box. The X / Y / Z numbers follow; Ctrl+Z undoes the whole drag.
2. **Solid faces:** in the same cut, **Cut faces ▸ solid**: the opening is closed with a flat, slightly darker face.
3. **Export / import parts:** right-click a part ▸ **Export parts…**; open another project (or the same one) and
   **File ▸ Import parts…**. With another tomogram, check that the structures and positions are matched as you expect.
4. **Lift out / Explode:** a part's **Move an object ▸ Pick objects…**, then **lift out** (a vesicle rises, turns, and
   comes back with a shadow) or **explode** (pick a whole structure with Shift-click: its objects move apart).
5. **Inset:** a part's **More settings ▸ Slice crop**, draw a frame, tick **Inset**: a zoomed-in corner box (bottom right
   at first, because the legend is top right) with lines.
6. **Any angle:** a slide's **Slide along ▸ any angle**, then tilt / turn, or **Use the camera's direction**.

Left out, or different from the mock-ups: the any-angle plane is set by typing or from the camera, not yet by dragging
a handle in the picture; a lift turns only around Z; explode moves the objects of a whole structure through its
surface (one picture), and objects picked one by one each by their own; with an any-angle slide, the clip box's lower Z
face does not cut the structures. Default explode distance 0.6 × (at 1 ×, the outer vesicles of the demo left the
picture).

## After 3.14.0: the put-off items (2026-12-09)

You said "do all these". Done: the setup warning (already fixed in 3.10.0); `tomoreveal render` without a screen now
draws on the graphics card (EGL, 8 ms instead of about 60 per HD frame); NVENC measured and left out. Mock-ups of the
six window items (solid cut faces, export / import parts, lift out and explode, reveal along any angle, the inset,
dragging a cut's faces): `handoff/extras-mockups.md`, with six questions. **User check (EGL):** over ssh, or with
`env -u DISPLAY`, run `tomoreveal render your_project.tomoreveal --quality draft`: the Drawing line says your card
"(without a screen)".

## Release 3.14.0 (2026-12-09): Phases 16–17 and the fixes from your first try

Set on `free-rotation` on your word ("Release them"); not tagged, merged or pushed. Your checklist:

1. **Back to the middle:** double-click a structure, turn, then click the button beside the view cube. It turns around the middle again.
2. **Model in some parts:** a model's **Shown in** list. Untick a part, and the model is gone there only.
3. **Tomogram row:** in a part's settings, the line says what the tomogram does; try **Change**.
4. **Fly-through:** no flicker as structures fade near the camera, no jump at the end, the legend stays still.
5. **Reuse:** Edit ▸ Preferences ▸ Making movies ▸ Reuse unchanged parts. Make a movie, change one part's caption, make it again: the end says how many frames were reused, and the movie plays the same apart from that part.
6. **Command line:** `PYTHONPATH=. python -m tomoreveal render your_project.tomoreveal --quality draft` in `TomoReveal-phase5`; compare with Make movie.

## Phase 18 left out (2026-12-09)

You said the export (web page or model file) isn't needed, so PLAN-3.7 ends with Phase 17.

## Phase 17: the movie of a saved project from the command line; a faster final render (2026-12-09)

**What was built** (branch `free-rotation`), with your answers (no Spartan; the options as proposed; moved files
from next to the project and `--data-folder`, else a message; processor-side speed-ups only):
- `tomoreveal render project.tomoreveal [more projects]` with `-o`, `--quality`, `--format`, `--parts`, `--reuse`,
  `--frames-dir`, `--data-folder`, `--headless` (`cli.cmd_render`). What the window does before a movie is now in
  `prepare.py` (thresholds, each structure's surface settings, models, flat sheets parts ask for, opening a project
  without the window); the window calls the same functions.
- Frames go to FFmpeg from a thread (`encode.Pipe`): about 10 % faster with your card, 5 % on the processor.
- VTK's faster surfaces: measured, not adopted (other triangles; surfaces are kept on disk anyway). Numbers in
  `docs/dev/performance.md`.

**Checks.** `tests/test_render_cli.py` (3): `--parts`, the same frames as Make movie in the window, a moved data
folder and its message. Tried on your autosaved movie (parts 5–6, draft, your card): 630 frames in 63 s.
Full suite: 1186 passed, 7 skipped, 11 warnings in 1206.76s (0:20:06).

**User check:** `PYTHONPATH=. python -m tomoreveal render your_project.tomoreveal --quality draft` in
`TomoReveal-phase5`, and play the movie beside one made with Make movie.

## Phase 17 Stop: mock-ups of the command line (2026-12-09)

Spartan is left out (your answer 17). Layouts and four questions in `handoff/phase17-mockups.md`: `tomoreveal render
project.tomoreveal` (help text and an example run), and a faster final render measured first. No code changed.

## Phase 16: make again only what changed (2026-12-09)

**What was built** (branch `free-rotation`), with the suggested answers: off at first; 20 GB kept; TomoReveal's own
folder or one you choose; with `--frames-dir` (command line) the pictures of reused pieces are kept too.
- **Edit ▸ Preferences ▸ Making movies**: Reuse unchanged parts of a movie, Pieces kept (5 / 20 / 50 GB / no limit,
  in use, Clear now), Folder (Choose folder…, Default). **File ▸ Clear the movie cache…**.
- A movie is cut into pieces at part boundaries (a transition belongs to the part it leads into; long parts every
  300 frames from the part's start). Each piece is encoded alone and kept under a key of everything that changes its
  pictures (`pieces.py`: frames with part ids replaced by the parts' settings, the part before a transition, the
  arrows and text shown, the next frame with motion blur; the movie-wide settings, output, data fingerprint, model and
  clip files, versions of TomoReveal / pictures / surfaces / VTK / FFmpeg, processor or graphics card). Reused pieces
  are joined with stream copy (encoded again only if that fails, and it says so).
- Each piece is drawn as if it were the first (the renderer's frame state is reset), so a movie with reused pieces
  matches one made from the start frame for frame (checked).
- The Make movie page: "Parts 1 and 3 are unchanged: their pieces are reused. Making the rest (212 of 1855 frames)";
  at the end "… · 212 frames made, 1643 reused".
- With the preference off nothing changes (the 300-frame chunks and Continue, as before). With it on, a stopped movie
  goes on from its finished pieces.

**Checks.** `tests/test_movie_pieces.py` (6): layout, keys change only where pictures change (and not with other
ids), reuse gives the same frames, a stopped movie goes on, size limit and clear, the window (Preferences, Clear the
movie cache, Make movie twice). Full suite: 1186 passed, 7 skipped, 11 warnings in 1206.76s (0:20:06).

**Not covered.** Only software rendering and the demo; no long movie timed yet; the command line has no switch for
it (window only).

**User check:** Preferences ▸ tick Reuse unchanged parts; Make movie; change one part's look (or a caption); Make
movie again: the page says which parts are reused, and it takes a fraction of the time; play both movies.

## After 3.13.0: fixes from your first try (2026-12-09)

**What you asked.** A way back after double-clicking a turning centre; a model in some parts only; glitches in the
fly-through and labels; then the Tomogram fade wording (approved mock-up `handoff/tomofade-mockups.md`).

**What was done** (branch `free-rotation`):
- **Back to the middle** button beside the view cube while the view turns around a double-clicked point (also the
  message's action, and C as before). `gui_viewcube.CentreChip` (`win.centre_chip`).
- **Shown in** in a model's settings: the movie's parts with a tick each (= its eye per part, `part["each"]`); All
  parts is one Undo step. `gui_models.parts_button`.
- **Fly-through** (found in your autosaved movie, part 5): the fades near the camera flickered (up to about 20 % per
  frame, from the coarse distance map read at the nearest point): now read smoothly and smoothed over 0.15 s (at most
  about 6 % per frame in your movie); the vesicles were still a third faded on the last frame and came back at once:
  a fade now eases out over 0.6 s (and in, before the part); the legend no longer closes the rows of structures only
  faded for the camera (frames `near`).
- **Tomogram row**: "as in the Look step (shown)", Change: over the first … s / over the whole part, and one line
  (`parts.tomo_change`), the Change row greyed when it can't act.

**Checks.** `tests/test_user_fixes_313.py` (4), two new fly-through tests, `test_models` checks the Shown in row.
Full suite: 1186 passed, 7 skipped, 11 warnings in 1206.76s (0:20:06).

**Not found.** Other label glitches than the legend rows: if you saw something else (a label jumping, overlapping,
or wrong in one part), tell me which part and where.

## Release 3.13.0 (PLAN-3.7 Phases 14–15): on "Release them" (2026-12-09)

**What was done.** Branch `free-rotation` (worktree `TomoReveal-phase5`). README: two pictures from the demo
(`37-models.png`: a made-up model on the membrane; `38-clips.png`: an overview exported as a clip and added to
another movie); `CHANGELOG.md` 3.13.0 (movies unchanged; projects with a model or a clip can't be opened by 3.12.0 or
older); version 3.13.0; benchmarks against 3.12.0: nothing slower beyond the noise (`performance.md`). Full suite with
your sessions folder: see the commit message. Not tagged, merged or pushed.

**Your checklist** (`PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`, and once with your own data):
the Phase 14 and Phase 15 check steps below, Ctrl+Z after each change, and save, close and open the project. Send a
real PDB / EMDB file when you have one.

**Still to raise:** make a part's **Tomogram fade** setting clearer (your earlier reminder).

## Phase 15: clips (2026-12-09)

**What was built.** Branch `free-rotation` (worktree `TomoReveal-phase5`), with your answers (any movie file; fit
by default, fill as a choice; this movie's labels hidden on clips by default; the clip's own speed; re-editable parts
later).
- **Right-click a part ▸ Export as a clip…**: parts from … to … (one part by default), file, quality (as Make movie /
  draft), with or without labels. Made like a movie (Make movie page: progress, Cancel), H.264 at CRF 12, plus
  `name.clip.json` (TomoReveal version, project, parts, size, fps, voxel size, labels).
- **+ Add a part ▸ Video clip…** (also in the timeline's + Add part menu): a clip part as long as the file.
  Settings: File (size, fps, length; Choose another…), Use from / to, Fit, Labels, Fades (in, out, then cut /
  dissolve / fade to black), Duration, Caption.
- Timeline: small pictures of the clip's frames on its block, yellow ends; drag the left end for a later start (the
  end stays), the right end for a shorter part (never past the file's end). One Undo step each.
- Split / Join work on clips. Projects keep the path (found again when moved), feature `clips`. Methods sentence.

**Changed from the mock-up.** The parts of an export are chosen in the dialog (from part … to part …), not by
selecting several blocks with Shift / Ctrl: the timeline has no multi-select yet.

**Checks.** `tests/test_clips.py` (7 tests, a made-up clip whose yellow stripe grows each frame, so the frame shown
can be read back): probe and reading frames, fit / fill, own speed and a later start, labels hidden or shown and
arrows on top, split and join, project / feature / methods, the window (add, settings within 360 px with tooltips,
trim drag, undo, export with its note). Full suite: 1186 passed, 7 skipped, 11 warnings in 1206.76s (0:20:06). Picture: `handoff/phase15-window.png`.

**Not covered.** Only made-up clips and software rendering; a long clip (minutes) or a 4K one not tried. Frame
pictures on the timeline are read with FFmpeg as the block is drawn (three per paint).

**User check (in the window, demo or your data):**
1. Right-click part 3 ▸ Export as a clip…, keep the defaults, Export; look at the file and `*.clip.json`.
2. + Add a part ▸ Video clip…, choose that file (or any video); play it; try Fit ▸ fill and Labels ▸ show.
3. Drag the clip block's yellow left end to the right; Split it at the playhead; Ctrl+Z after each.
4. Make movie; read the methods file's last sentence.

## Phase 15 Stop: mock-ups of clips (2026-12-09)

Following your answer 9, the main feature is a **clip**: a finished piece of video made in one session and put on
the timeline of another. Pictures in `handoff/`: `phase15-timeline.png`, `phase15-fit-fill.png`; layouts and
questions in `handoff/phase15-mockups.md`. No code changed.

**Questions for you:** any movie file or only TomoReveal's; fit or fill; this movie's labels on clips; speed
choices; re-editable parts (`.trparts`) now, later or not at all.

## Phase 14: models (2026-12-09)

**What was built.** Branch `free-rotation` (worktree `TomoReveal-phase5`), with your answers (gemmi added, drawn
from its own surface, one colour by default, placed by a click on a surface).
- Data step ▸ **Models ▸ + Add model…**: PDB / mmCIF, maps (MRC, MAP, CCP4, .map.gz) and meshes (OBJ, STL, PLY, VTK).
  Then click a structure: the model stands on its surface (Shift-click: just put it there; Esc: it stays in the middle).
- It is a structure: Structures row (under its file name), legend, eyes, close-ups, arrows, cuts, turns, styles.
- Its settings (Structures step ▸ **Model**): Draw as (molecular surface at a resolution, backbone tube, atoms as
  balls), Contour (maps), Colours (one / by chain), Place by a click… (axis up, turn), Position, Rotation, Remove.
- Flip / Open at move it; a flip never mirrors the model. Projects keep its path; the methods file names it.
- gemmi was installed into your `tomoreveal` environment (only gemmi, 4.2 MB) and is in `environment.yml`.

**Checks.** `tests/test_models.py` (9 tests, a made-up 2-chain right-handed helix model written by the test).
Full suite: 1186 passed, 7 skipped, 11 warnings in 1206.76s (0:20:06). Pictures from the demo with a made-up trimer: `handoff/phase14-window.png`
(a close-up of the model standing on the membrane, coloured by chain, its settings),
`handoff/phase14-window-data.png` (the Models list and the click banner).

**Not covered.** No real PDB or EMDB file yet (send one when you have it); only software rendering. Maps larger
than 1 GB are read at half size (not tried on a real one).

**User check (in the window, demo or your data):**
1. Data step ▸ + Add model…, choose a PDB / mmCIF file; click on a membrane: it stands on it.
2. Structures step, select it: try Draw as, Colours ▸ by chain, Z up / X up, a turn of 90°.
3. Add a close-up of it; hide it with its eye in one part; Flip X in the Data step: it moves, and its hand stays.
4. Save, close and open the project; Ctrl+Z after each change.

## Phase 14 Stop: design note and mock-ups of models (2026-12-09)

Design note `docs/dev/models.md`; pictures of a made-up trimer (not a real protein) in `handoff/`:
`phase14-looks.png`, `phase14-on-membrane.png`, `phase14-fine-vs-voxels.png`; layouts and questions in
`handoff/phase14-mockups.md`. No code changed.

**Questions for you:** may gemmi be installed and added; drawn from its own surface or from voxels; one colour or by
chain by default; placing by a click on a surface; an example file when you have one.

## Release 3.12.0 (PLAN-3.7 Phases 12–13): on "release" (2026-12-09)

**What was done.** Branch `free-rotation` (worktree `TomoReveal-phase5`). README: the new settings (mesh styles,
colour by, colour key, shapes and arrows, styled words, fonts) and three pictures from the demo
(`34-surface-styles.png`, `35-colour-by.png`, `36-arrows-text.png`); `CHANGELOG.md` 3.12.0 with **What older projects
notice** first (movies unchanged; projects using the new settings can't be opened by 3.11.0 or older); version
3.12.0; benchmarks against 3.11.0: nothing slower (`performance.md`). Full suite with your sessions folder: see the
commit message. Not tagged, merged or pushed.

**Your checklist** (`PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`, and once with your own data):
the Phase 12 and Phase 13 check steps below, then Ctrl+Z after each change, and save, close and open the project.

**Still to raise:** make a part's **Tomogram fade** setting clearer (your earlier reminder).

## Phase 13: arrows, shapes and text (2026-12-09)

**What was built.** Branch `free-rotation` (worktree `TomoReveal-phase5`).
- Labels step, an ellipse or rectangle's settings ▸ **Fill**: a colour (colour wheel) and how solid it is (35 % by
  default); the line keeps its own colour.
- An arrow's **Shape ▸ Block arrow**: a wide body and a big head, sized by the arrow's width and head settings, with
  an edge (thin, none, black, white or any colour). **Head**: triangle (as before), open V, concave, round dot, bar.
- A curved or freehand arrow's **Body ▸ filled body**: one shape that widens from the tail to a big head.
- Text boxes, arrow labels, captions (part settings), the title (Labels step) and card texts: select words and press
  **B / I / x² / x₂** (or Ctrl+B / Ctrl+I) to style only those words; the structure's **Name** field (Structures step)
  does the same, so the legend shows *S. sputigena* in italic.
- **Font**: TomoReveal's own font, the common fonts on this computer, and **More fonts…** (every font, with a search
  box). Also on the legend, captions, title, slice number, scale bar and colour key (Labels step, each item's
  settings). A project opened on a computer without that font uses TomoReveal's own and says so once.
- Text settings for the whole text: bold, italic, underline, strike-through, outline, shadow; **More text settings**:
  letter and line spacing, and for text boxes the padding and how round the corners are.

**Checks.** `tests/test_text_styles.py` (13 tests: styled pieces must spell the text, layout of superscripts, lines
and spacing, fonts grouped by family and every face of a .ttc file, a missing font falls back and is named, the font
table kept in TomoReveal's folder, the project feature and save / load, old texts draw the same pixels and each new
option changes them, title / caption / legend / labels, fills / block arrows / heads / filled bodies, the taper,
cards, the window rows within 360 px and one Undo per change, italic words in a structure's name). Full suite: see
the commit message. Pictures from the demo: `handoff/phase13-shapes-done.png`, `handoff/phase13-text-done.png`,
`handoff/phase13-window.png`.

**Not covered.** Only the demo data, software rendering. Ubuntu's bold face is not recognised (its file calls itself
"Regular"). Scale bar and colour key take a font, not styled words.

**User check (in the window, demo or your data):**
1. Labels step ▸ + Add text. In its settings, type "Cell wall of Selenomonas sputigena", select the species name and
   press I: the picture shows it in italic. Choose a font, then More fonts… and search for one.
2. Structures step, select a structure, select part of its Name and press I: the legend follows.
3. Draw ▸ Ellipse, then Fill ▸ filled: a see-through colour inside. Draw ▸ Curved, then Body ▸ filled body.
4. + Add arrow, Shape ▸ Block arrow, Edge ▸ white edge; on another arrow try each Head.
5. Edit ▸ Undo after each change: one step back each time. Save, close and open the project: everything is kept.

## Phase 13 Stop: mock-ups of fills, arrowheads and text (2026-12-09)

Pictures (a demo frame with Pillow drawing on top; nothing in TomoReveal changed) in `handoff/`: `phase13-fills.png`,
`phase13-heads.png`, `phase13-text.png`; layout and questions in `handoff/phase13-mockups.md`. No code changed.

**Questions for you:** every installed font with a search box, or a short list; italic words in the structure's
Name field for the legend; block arrow size from width and head, or separate settings; filled curved arrows tapering
or even.

## Phase 12: surface and mesh styles, colour by a measurement (2026-12-08)

**What was built.** Branch `free-rotation` (worktree `TomoReveal-phase5`).
- A structure's settings (Structures step, right) ▸ Style: three new kinds, **Mesh**, **Mesh over surface** and
  **Square mesh**, with line width, line colour, spacing ("auto" = about a twelfth of a typical object) and, for mesh
  over surface, how solid the surface is. Lines on the far side, and on the inner wall of hollow objects such as
  vesicles, are left out, so a mesh reads as a solid shape.
- **Colour by**: height (Z), distance to another structure (within N nm), curvature, or the size of each object
  (diameter or volume); ramps viridis, cividis or magma, reversible. The colours also go under the soft shadows.
- **Colour key**: a new item in the Labels step, under the legend by default, one bar per coloured structure with
  the measurement and units. The methods file says what the colours show, for example "Colours of vesicles show the
  diameter of each object (25–55 nm, viridis colour ramp)".
- A part's settings ▸ Look and effects in this part ▸ **Style of** [structure] [style] [colours]: a style in one part
  only (for example a mesh in a close-up); it blends in at the part's start.
- Saved looks (Look step ▸ My looks) keep the structures' styles by name.

**Checks.** `tests/test_surface_styles.py` (10 tests: square-mesh lines on their planes, far and inner lines left
out, each measurement's values, the biggest object gets the top colour, mesh styles drawn and put back, no shadows
or outline on mesh lines and colours under the shadows, part styles and the project feature, methods text, saved
looks, half size, the window rows within 360 px and one Undo). Full suite: 1186 passed, 7 skipped, 11 warnings in 1206.76s (0:20:06). Pictures from
the demo: `handoff/phase12-styles.png`, `handoff/phase12-colour-by.png`.

**Not covered.** Only the demo data and a made-up surface of 1.9 million triangles (about 0.8 s once per style). Not
looked at on your NVIDIA card or your sessions. Line width and colour are per structure, not per part.

**User check (in the window, demo or your data):**
1. Structures step, select vesicles, Style ▸ Mesh: the vesicles are drawn as lines, the far side hidden. Try Mesh over
   surface and Square mesh, and change the spacing.
2. Select the membrane, Colour by ▸ distance to… ▸ to: a protein structure, within 10–20 nm: the membrane is bright
   where the proteins are close; a colour key appears under the legend.
3. Select vesicles, Colour by ▸ size of each object: each vesicle one colour, the biggest yellow; the key says
   "vesicles: diameter (nm)".
4. Make a short movie and read the `_methods.txt` beside it.

## Phase 12 Stop: mock-ups of surface styles and colour by a measurement (2026-12-08)

Pictures (demo data, faked with plain PyVista; nothing in TomoReveal changed) in `handoff/`: `phase12-mesh.png`,
`phase12-mesh-all.png`, `phase12-colour-by.png`; the Style section's layout and the questions in
`handoff/phase12-mockups.md`. No code changed, no tests run.

**Questions for you:** back lines of a mesh hidden or shown; square-mesh spacing following the structure's size or
fixed; distance measured to the other structure's surface or its objects' middles; one colour key item or one per
structure; mesh styles without soft shadows.

## Release step for PLAN-3.7 Phases 10–11 (the plan's "3.9.0"): Stop (2026-12-08)

**What was prepared (steps 1–6).** Branch `free-rotation` (worktree `TomoReveal-phase5`).
1. README: pictures from the demo: `32-cuts-reveals.png` (a quarter cut out of a vesicle, pale inside; a wall
   sweeping along X; a slice crop dimmed outside with a 5-slice average) and `33-object-turns.png` (a filament turned
   90° while the rest stays; a vesicle cut in half turning with its inside; the membrane sinking into the slice). The
   text for every feature was written in the phases.
2. Tooltips: every new control has one (the window-wide tooltip test passes).
3. `CHANGELOG.md`: the draft entry, **What older projects notice** first (movies unchanged; projects using the new
   settings can't be opened by 3.10.0 or older). The version is filled in when you say yes.
4. `camera-and-transforms.md`: a new section "Moving single objects" (and "How structures come and go");
   `performance.md`: the table below.
5. Full suite with your sessions folder as `TOMOREVEAL_TEST_DATA`, on its own outside the app: 1132 passed, 7 skipped, 1
   failed: `test_a_path_that_fails_is_left_out_with_its_reason` waited a fixed second for a camera path that took
   longer on a busy computer (it had failed this way before). The window was right; the test now waits for the path
   to finish. Final full run before the commit: see the commit message. Linux installer in a temporary home folder:
   installed, `--version` and `--diagnose` from the installed copy name your RTX 4070 SUPER; the 5 GB test install is
   deleted again.

**Step 7, done for you:** benchmark jobs, 3.10.0 against this branch: nothing slower (every job within 1 %).

**Step 8:** no Windows or macOS to try; the golden frames did not change, so `golden_frames_win.npz` stays.

**Step 9, your checklist** (`PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`, and once with your own data):
- [ ] Cut only the outer membrane (Structures ▸ Cuts); a reveal along X (+ Add a part ▸ Reveal); open a box over a
      part; a wedge cut-away (Close-up ▸ Cut it open…), with Cut faces "pale inside".
- [ ] Close-up ▸ a region of the slice I draw…; a Slice crop in a zoomed-out view; Look ▸ Slice thickness 5.
- [ ] Close-up ▸ Turn an object…: it turns in place while the rest stays still; set Cut it to "cut in half" and play;
      on an overview, hide the membrane and set Hidden ones go by to shrink, then sink.
- [ ] Ctrl+Z after each: one step back.

**Decide:** the version number. The plan calls this "3.9.0", but 3.9.0 and 3.10.0 are taken; proposed **3.11.0**.
And the reminder you asked for earlier: make a part's **Tomogram fade** setting clearer (now, or in a later release).

**Send back:** "release" (with the version), or what failed (it goes back to its phase).

## Phase 11 Stop: turning and cutting single objects (2026-12-08)

**What was done.** On `free-rotation`, as proposed in the mock-ups: `objects.py` (`part["object_move"]`, frames `om`;
`part["go"]`, frames `vgo`), the renderer (actor user matrices, the structure drawn without the moving objects, a cut
plane fixed to them with pale insides, shrink / sink / pop, no baked shadows while moving), arrows following
(`objects.moved_point`), and the window: a part's **Move an object** rows (Pick objects… click mode, move, axis, angle
or turns, cut in half facing the camera, speed), **Hidden ones go by**, and **+ Add a part ▸ Close-up ▸ Turn an
object…**. Features `object_moves`, `go_styles`; flips, "Open smaller" and another grid move the centre, own axis and
cut. Tests: `tests/test_objects.py`.

**Try.** Demo: + Add a part ▸ Close-up ▸ Turn an object…, click a filament: it spins while the rest stays. In its
settings set Move to "turn", Cut it to "cut in half"; play. On an overview, hide the membrane (eye) and set Hidden ones
go by to shrink, then sink.

**Not done.** A box fixed to the object (only a plane), a cut made in the background (it is quick for one object), the
choice inside a close-up's Other structures (close-ups keep their fade), lift out / explode (Stretch 11.5).

**Send back.** "Yes" (then the release step for the plan's 3.9.0), or what looks wrong. (10.4 answered: the pale tint
stays; solid caps later.)

## Phase 11 Stop: mock-ups (2026-12-08)

**What was done.** `handoff/phase11-mockups.md` with three pictures from the demo (faked with plain PyVista, no code
changed): one filament turning in place while everything else stays (`phase11-turn.png`); a hollow vesicle cut in half,
the piece turning with its cut shell pale (`phase11-cut-turn.png`); a structure going by fade, shrink, sink into the
slice and pop, each half way (`phase11-come-go.png`).

**Questions.** (1) "Move an object" as a section in a part's settings, plus + Add a part ▸ Close-up ▸ Turn an object…,
rather than a part type of its own? (2) Objects drawn without soft baked shadows while they turn: fine for now? (3)
"How it goes" (fade / shrink / sink / pop): one choice per part, or per structure in a part?

**Send back.** Answers, or "as proposed" (a section; no shadows while turning; one choice per part).

## Phase 10.6 Stop: slice thickness; Phase 10 done (2026-12-08)

**What was done.** On `free-rotation`: **Look step ▸ Tomogram slice ▸ Slice thickness** (1, or the mean of 3, 5, 7, 9
neighbouring slices, with the thickness in nm), in the Slices view ("5-slice average"), the preview and movies, along
the slice's own axis; a part's **More settings ▸ Slice thickness** (as the movie, or its own); the methods text states
it. Picture: `handoff/phase10-thickness-done.png` (demo, slice 25: 1 slice and 5 averaged).

**Checked.** `tests/test_slice_thickness.py`: the mean matches NumPy (edges, X and Y too) and has less noise; frames carry
it only when used, per part; the methods wording; the drawn slice is the mean, and thickness 1 gives exactly the old
picture; the window: the Look step choice (one Undo step), a part's own, the part page within 360 px.

**User check (all of Phase 10).** `PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`: the lists of 10.1–10.5
below, then Look step ▸ Slice thickness ▸ 5 slices: the slice gets smoother in the preview and the Slices view.

**Send back.** "Yes", or what looks wrong. Then the two 10.4 questions: is the pale tint right, and should solid caps
come now or later?

## Phase 10.5 Stop: a region of the slice, slice crop (2026-12-08)

**What was done.** On `free-rotation`: **+ Add a part ▸ Close-up ▸ a region of the slice I draw…** (draw a frame on the
slice: a part that flies in so that region fills the picture, from the top, structures hidden, scale bar; settings:
slice, region typed or drawn again, show the whole slice) and **Slice crop** in any part (outside the frame the slice is
hidden, dimmed or blurred; optional white / amber / black outline; the camera stays). Details:
`docs/dev/camera-and-transforms.md` ("A region of the slice, slice crop").

**Checked.** `tests/test_slice_region.py`: the region fills the picture and is much closer than the whole slice; flips,
half size and another grid; the drawn region's corners are inside the picture; dim and blur change only the outside;
a crop is only in its part; hide uses the slice's planes, the outline shows in its colour, and without a crop the
slice is exactly as before; the window: draw a region (one Undo step), type it, a too-small frame is refused, choose a
crop (asks for a frame), outline, back to the whole slice.

**User check.** `PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`:
1. Movie step ▸ + Add a part ▸ Close-up ▸ **a region of the slice I draw…**: drag a frame on the slice. Play the part.
2. Select another part ▸ **Slice crop** ▸ outside dimmed: draw a frame; try amber outline, then outside blurred.
3. Ctrl+Z after each.

**Send back.** "Yes" (then 10.6, slice thickness), or what looks wrong. The 10.4 questions (tint, solid caps) come
after Phase 10.

## Phase 10.4 Stop: pale cut faces, a prototype (2026-12-08)

**What was done.** On `free-rotation`: a cut's settings have **Cut faces**: **open (as cut)** or **pale inside**. Pale
inside draws what the cut opens, seen from inside the material, in a pale tint of the structure's colour, quick and
also while the cut moves. Picture: `handoff/phase10-caps.png` (one vesicle opened by a quarter, open and pale, in the
Classic and Soft looks).

**What it shows.** Our surfaces are wound inwards, so the inside of the material is what VTK calls front faces: a
second actor draws only those, without the baked shadows (which colour each point and would cover the tint). On a hollow
vesicle the pale part is the cut shell; the lumen wall inside keeps its own colour (it is a real surface). Not on
see-through structures.

**Checked.** `tests/test_cut_open.py::test_pale_inner_faces`, the Cut faces row in `tests/test_cuts.py`; golden frames
unchanged.

**Questions.** (1) Is the pale tint right (60 % towards white), or another (cream, a darker shade, a colour you choose)?
(2) Solid caps (10.4.2: the cut closed with a flat face, worked out in the background, about 5 s on a big segmentation)
now, or later?

**User check.** `PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`: + Add a part ▸ Close-up ▸ Cut it open… ▸
vesicles; then Structures step ▸ Cuts ▸ the new cut ▸ Cut faces ▸ pale inside.

**Send back.** Answers to the two questions.

## Phase 10.3 Stop: cut it open, peel away (2026-12-08)

**What was done.** On `free-rotation`: **+ Add a part ▸ Close-up ▸ Cut it open…** (a quarter, the top quarter or the
near half of a structure cut away on the side facing the camera, opening while the part plays or already open), the
same as a **Cut it open…** button in a close-up's settings (only the objects in focus are opened), and **Peel away…**
(a structure fades away slowly over a part). Objects in focus are now cut like their structure. Details:
`docs/dev/camera-and-transforms.md` ("Cut it open, peel away").

**Checked.** `tests/test_cut_open.py`: the wedge faces the camera and stays in its box; the eighth and the plane; a plane
sweeps in from the near edge of its box; flips, half size and a new grid move or drop the box; "already open" is only
in its part; a peel fades evenly over the whole part (and without it, at once); one vesicle is cut while the others
keep every point, and the object shares its structure's planes; the window: Cut it open (new part, one Undo step), the
close-up's button (already open, only there), Peel away, the part page within 360 px, undo.

**Not done.** The plan's two-actor wedge on the graphics card: all six OpenGL clipping planes are already in use, so
wedges stay on the processor (cut again every frame while they open; quick on the demo, slower on very large
surfaces). The cut faces stay open (hollow) until 10.4.

**User check.** `PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`:
1. Movie step ▸ + Add a part ▸ Close-up ▸ **Cut it open…** ▸ membrane, a quarter, while the part plays. Play it.
2. Add a close-up of one vesicle (Close-up ▸ an object I click), then its **Cut it open…** button: only that vesicle opens.
3. + Add a part ▸ Close-up ▸ **Peel away…** ▸ membrane: it fades away over the part.
4. Ctrl+Z after each.

**Send back.** "Yes" (then 10.4, a prototype of pale cut faces, with a Stop), or what looks wrong.

## Phase 10.2 Stop: reveals along X / Y, moving cuts (2026-12-08)

**What was done.** On `free-rotation`: a slide can move **along X or Y** (a side section of the tomogram sweeps across
and the structures appear behind it; label "x 120/256"); a cut can **move** during a part (grows, closes in, sweeps
in, or from a start you set; gently or steadily); **+ Add a part ▸ Reveal** has slide back, a wall sweeping along X or
Y, walls closing in, a box opening. The Slices view stays on Z and says so. Details: `docs/dev/camera-and-transforms.md`
("Moving cuts and sections along X or Y").

**Checked.** `tests/test_reveals.py`: frames of a slide along X count along X and leave the Z slice alone; "current"
goes on along the axis; a flip in X and half size keep the same section; a moving cut waits, moves (steadily: even
steps) and stays; grow / sweep / wedge starts; a start set by hand follows flips, sizes and a new grid; the drawn
section is exactly the tomogram's YZ section and the planes go back to Z afterwards; walls closing in leave the first
frame as without cuts and cut the membrane at the end; the window: the Reveal menu, one Undo step for walls closing
in, the part page within 360 px. Golden plan and frames unchanged.

**User check.** `PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`:
1. Movie step ▸ + Add a part ▸ Reveal ▸ **A wall sweeps along X**. Play it: a grey side section sweeps across, the
   structures appear behind it, top-left reads "x …/256".
2. + Add a part ▸ Reveal ▸ **Walls close in**: the walls close in during that part and stay closed after it. Try
   **Moves** ▸ Steadily, and Structures step ▸ Cuts ▸ the new cut ▸ X from/to to change where they stop.
3. + Add a part ▸ Reveal ▸ **A box opens**: a hole grows through the middle.
4. Slices button: the note says these slices are along Z only.
5. Ctrl+Z after each.

**Send back.** "Yes" (then 10.3, cut it open and peel away), or what looks wrong.

## Phase 10.1 Stop: cuts as objects (2026-12-08)

**What was done.** On `free-rotation`: Structures step ▸ **Cuts** (the clip box first, then your cuts; **+ Add cut**:
box, plane, slab, wedge); click a cut for its settings on the right (what it cuts, what it keeps, where it is, a dashed
frame in the preview); a part's **Cuts in this part**. Boxes are as quick as the clip box; the others are cut once on
the processor. Details: `docs/dev/camera-and-transforms.md` ("Cuts").

**Checked.** `tests/test_cuts.py`: boxes and axis planes merge into the clip box planes; flips (every combination)
keep each wedge, box and plane on the same places; half size and a new grid; frames carry cuts only when there are
some; a box on the membrane only leaves the vesicles; a wedge and a keep-outside box leave no surface inside them; the
picture without cuts is exactly as before; the window: add, change, switch off in a part, delete, undo, redo.

**User check.** `PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`:
1. Structures step ▸ + Add cut ▸ Box. Untick Everything, tick **membrane**; X: untick whole, 0 to 120. The front
   membrane goes, the rest stays.
2. + Add cut ▸ Wedge: tick **vesicles** only: a quarter of the middle vesicle is cut away. Try Angle 45° and turned 90°.
3. Select a part ▸ **Cuts in this part**: untick the box: in that part the membrane is whole.
4. Ctrl+Z after each.

**Send back.** "Yes" (then 10.2, reveals), or what looks wrong.

## Phase 10 Stop: mock-ups (2026-12-08)

**What was done.** Mock-ups only, on `free-rotation`: `handoff/phase10-mockups.md` (text layouts) and four pictures faked
from the demo's real surfaces and slices: `phase10-cuts.png` (as now; a box cut on the membrane only; a quarter cut away
from every vesicle; the same with pale cut faces), `phase10-reveal-x.png` (a wall sweeping along X with the slice on it),
`phase10-slice-closeup.png` (a region of the slice: as its own close-up part, or cropped in place with the outside
hidden, dimmed or blurred), `phase10-thickness.png` (one slice against a 5-slice average). No code changed.

**User check.** Read the mock-ups and answer the three questions at the end:
1. Cuts list in the Structures step, or in the Data step next to Keep only a part?
2. Slice close-up: its own close-up part (D1), crop in place (D2), or both?
3. Reveal: the three presets first, or also "structures build up behind the slice" now?

**Send back.** "Yes" or changes, and the three answers.

## Release step for PLAN-3.7 Phases 6–9 (the plan's "3.8.0"): Stop (2026-12-08)

**What was prepared (steps 1–6).** Branch `free-rotation` (worktree `TomoReveal-phase5`), Phase 9 brought in (4311d4c).
1. README: pictures from the demo for the new features: `29-lock-split.png` (a locked part and a split overview),
   `30-camera-moves.png` (a close-up spinning around X with its axis line), `31-fly-through.png` (four moments of a
   fly-through, through the middle). The text for every feature was already there from the phases.
2. Tooltips: every new control has one (the window-wide tooltip test passes).
3. `CHANGELOG.md`: the draft entry, **What older projects notice** first (movies unchanged; two more files beside each
   movie; path points now drag on the plane facing you). The version is filled in when you say yes.
4. `camera-and-transforms.md` already has Camera moves and path points / fly-through / axis (Phase 9);
   `performance.md`: the new table below.
5. Full suite 1092 passed, 7 skipped (run on its own, outside the app). Linux installer in a temporary home folder
   (nothing in your real `~/.local`): installed, `tomoreveal --version` and `--diagnose` from the installed copy name
   your RTX 4070 SUPER; the 4 GB test install is deleted again.

**Step 7, done for you:** benchmark jobs, 3.9.0 against this branch: nothing slower (every job within 1 %). Table in
`performance.md`.

**Step 8:** no Windows or macOS to try; the golden frames did not change, so `golden_frames_win.npz` stays.

**Step 9, your checklist** (`PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase5`, and once with your own data):
- [ ] Lock a part: nothing in it can be changed. Lock a single arrow. Unlock both (Edit ▸ Unlock all).
- [ ] Split a close-up and a spinning overview in the middle: the movie looks the same. Join them again.
- [ ] Make a movie: `name_methods.txt` and `name_settings.json` beside it; every value right, nothing guessed.
- [ ] A close-up spinning around X, a 90° turn around Y, a rock, a bank, a wobble; View ▸ Show rotation axis.
- [ ] A path: + Point from this view (P), drag a point along Z only (hold Z), type a point's position.
- [ ] + Add part ▸ Camera path ▸ Fly-through... (try "the widest gap" and "the middle").
- [ ] Ctrl+Z after each: one step back.
- The detailed Phase 9 steps are in the next section.

**Decide:** the version number. The plan calls this "3.8.0", but 3.8.0 and 3.9.0 are taken; proposed **3.10.0**. And
the reminder you asked for: make a part's **Tomogram fade** setting clearer (now, or in a later release).

**Send back:** "release" (with the version), or what failed (it goes back to its phase).

## Phase 9: camera moves, points, fly-through, axis line: everything to check (2026-12-08)

**What was done.** On `plan-3.7-phase9` (worktree `../TomoReveal-phase9`): 9.1 + 9.2 (8ac13b0, merged into
`free-rotation` as 65c2460), 9.3 path points (948b9e0), 9.4 fly-through (04b644f), 9.5 the axis line (this commit).
The user asked to build 9.3–9.5 without stopping and to check everything later; this is that list.

**Checked by the tests.** 9.1/9.2 as below. 9.3 (`test_path_points.py`): the segment of a line sample, inserting
between neighbours (zoom undone), drags facing the camera keep the depth, drags along X / Y / Z change one
coordinate, moving a camera or a look, reverse (twice = the same), even speeds, smoothing (ends stay), height,
the table round trip; window: typing z and a time (one Undo step each), P after the selected point, U, Delete of two
selected points and one Undo, Reverse, Ctrl+click several. `test_waypoints.py` drags on the new plane. 9.4
(`test_flythrough.py`): the gap has at least as much room as the middle (front, side, top), flights start outside
and end inside or out, a curve comes down, a straight one is a line, every point looks ahead, it plays through the
front face, fading only with the option, only in that part, gone while the camera is inside a structure, nothing far
outside, the feature, the window preset and Cancel. 9.5 (`test_axis_line.py`): the axis of X / Y / Z / own
directions, bank and screen axes from the part's camera, the object's axis, an orbit, none for still / wiggle / hold;
the window finds the selected close-up's axis and paints. Full suite at each commit (9.3: 1076, 9.4: 1084, 9.5: 1092 passed, 7 skipped).
**Not checked:** how a long fly-through looks on real data, fading of large structures (a whole membrane fades when
the camera nears any piece of it), the feel of dragging points with the mouse on the user's screen.

**Pictures** (`handoff/`): `phase9-moves.png` / `.mp4` and `phase9-window-closeup.png` (9.1/9.2),
`phase9-points.png` and `phase9-points-window.png` (the points table), `phase9-flythrough.png` / `.mp4` (with and
without fading), `phase9-axis-line.png`.

**User check** (`PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase9`; Ctrl+Z after each step should undo
exactly that step):
1. **Close-up spinning around X**: add a close-up of a vesicle; Camera movement **spin (orbit around it)**, Axis
   **X**; play: the camera goes over and under it and comes back.
2. **A 90° turn around Y that stops**: select the Overview; **turn by an angle, then stop**, Axis **Y**, How far 90°;
   play: it turns over and stops; the next part starts from there.
3. **Rock, bank and wobble** on the Overview: each ends where it began (bank: the picture tilts and comes back).
4. **Centre ▸ a point I click…**, click a vesicle: the turn goes around it. **Axis ▸ my own direction…** ▸ **Click
   two points**: the turn goes around the line through them.
5. **View ▸ Show rotation axis**: the dashed yellow line follows the part at the playhead or the selected part
   (a ring for Bank).
6. **Points**: + Add part ▸ Camera path ▸ Camera path through points. Move around in the preview, press **P** (or
   **+ Point from this view**) three times from different views. Type a z in the table: the path changes at once.
   Click the line between two points (a **+** shows): a point is put there.
7. **Dragging**: drag a numbered point: it moves facing you; hold **Z** while dragging: it moves up and down only;
   hold **Alt**: nearer or further. Ctrl+click two points and drag one: both move. Press **Delete**: both go.
8. **Reverse**, **Even out speeds**, **Smooth the path** (try the slider), **Height** of the selected points.
9. **Fly-through**: + Add part ▸ Camera path ▸ **Fly-through...** (from the front, the widest gap, out the other
   side, gentle curve, fading on); play it; untick **Fade structures the camera passes through** and play again.

**Send back.** "All good", or the numbers of the steps that look wrong (a screen recording helps for 7 and 9).

## Phase 9.1 + 9.2 Stop: camera moves around any axis (2026-12-07)

**What was done.** Branch `plan-3.7-phase9` (worktree `../TomoReveal-phase9`). Overviews and close-ups have the same
Camera movement: still, Turn (by an angle, then stop), Spin (whole turns, either way), Rock, Wobble, Bank (close-ups
also Wiggle; their orbit is Spin around Z). Axis: Z, X, Y, the screen's up-down or side-to-side line, the viewing
direction, the close-up object's own long axis, or a direction of your own (x / y / z, or Click two points). Centre:
the middle of what is shown, the whole tomogram, the close-up's objects, or a point you click. How far, How many,
Start gently (close-ups too). Model: `tomoreveal/moves.py`, `docs/dev/camera-and-transforms.md` ("Camera moves").

**Checked.** `tests/test_moves.py`: older keys read as moves and written back with the older keys (frames identical);
a turn ends at its angle around Y, X, the side line and a direction of one's own (exact rotation), and a Z turn's next
part starts there; spin (2 turns, the other way), rock (2 swings), wobble (Z, view, 3 cycles) and bank end where they
began; bank keeps the camera and rolls exactly 15°; wobble leans exactly 10° and starts calmly; one distance off Z,
steady Z turns; a clicked centre; close-up spin around X (direction's x part fixed, one distance, a whole turn), turn
around the object's axis, rock with push-in, Z turn with a gentle start; flips / half size / new grid; frame key;
`requires`. `tests/test_split_anywhere.py`: seven new kinds play identically split in three. Window
(`tests/test_moves_window.py`): one Undo step for a kind (with its angle and easing), Axis, spin written with the
older keys, close-up axis X, wiggle, clicked centre, a locked part refuses. Golden plan / motion / frames unchanged.
Not checked: how the moves look over a long time on real data (by eye only on the demo, `handoff/phase9-moves.mp4`);
the axis line in the preview (9.5).

**Pictures.** `handoff/phase9-moves.png` (five frames each: close-up spin around X, overview turn 90° around Y, rock
around the side line, bank 15°, wobble 10°), `handoff/phase9-moves.mp4` (the same, played), `handoff/phase9-window-closeup.png`
(the new rows of a close-up with a direction of its own and a clicked centre).

**User check.** `PYTHONPATH=. python -m tomoreveal demo` in `TomoReveal-phase9`:
1. Movie step, Add a part ▸ close-up of a vesicle. Camera movement **spin (orbit around it)**, Axis **X**: play it; the
   camera goes over and under the vesicle and comes back.
2. Select the Overview: Camera movement **turn by an angle, then stop**, Axis **Y**, How far 90°. Play: it turns over
   and stops; the next part starts from there.
3. Overview: **rock**, then **bank** (How far 15°): the picture tilts and comes back. Then **wobble**.
4. Centre ▸ **a point I click…**, click a vesicle: the spin goes around it.
5. Ctrl+Z after each: one step back each time.

**Send back.** "Yes" (then 9.3, points), or what looks wrong (a screen recording helps).

## Phase 9 Stop: mock-ups (2026-12-07)

**What was done.** Mock-ups only, on branch `plan-3.7-phase9` (worktree `../TomoReveal-phase9`): `handoff/phase9-mockups.md`
(text layouts: Camera movement with Axis and Centre for overviews and close-ups; the kinds Turn / Spin / Rock / Wobble /
Bank; the points section following the answer to question 3 (draw on a slice, then lift); + Point from this view (P),
Update from this view (U), insert on the line, X/Y/Z/Alt drags; the fly-through settings) and
`handoff/phase9-moves-mockup.png` (the five kinds and the axis choices drawn over a demo frame). No code changed.

**Checked.** Keys P and U are free (`docs/dev/shortcuts.md`); X/Y/Z held keep their turning meaning except while a
point is dragged.

**User check.** Read the mock-ups; answer the three questions at the end (close-up "orbit" → Spin; narrow points table;
default angles).

**Send back.** "Yes" or changes.

## Phase 8: methods paragraph and settings file (2026-12-07)

**1. What was done**
- Every movie writes `name_methods.txt` and `name_settings.json` beside it (`tomoreveal/methods.py`, called from
  `MovieJob._finish`). The paragraph follows the approved mock-up; unknown values are `____`.

**2. Pictures:** none (text only).

**3. User check**
- Make a short movie of your own data (Make movie ▸ A quick look) and open `name_methods.txt` in the movie's folder:
  is every value right (grid, voxel size, how the slice was shown, segmentation file, smoothing, size, frame rate, codec)?

**4. What to send back:** any value that is wrong or missing, and any sentence you'd word differently.

## Phase 7: split anything, anywhere (2026-12-07)

**What was done.** Design: `docs/dev/split.md`. A split piece plays a stretch of its original's frames
(`part["span"] = {of, from, to}`, the second piece's `split_from` = the original id): its motion (spin, rock, X/Y
turns, orbit, wiggle, push, easing, steady framing) is worked out over the original's frame count and length, and the
next piece carries on with no flight, pause or tomogram fade, the original's depth-fade range and the slice where the
original began. Split works for slides, holds, overviews and close-ups (S, the Split button, right-click ▸ Split at the
playhead); inside a camera flight the playhead first moves to its nearest end. Right-click ▸ Join with the next part.
A motion setting of a piece asks Change both halves / Make this a part of its own. Arrow and text bars: right-click ▸
Split here. A project with pieces requires "span" (3.9.0 refuses it by name).

**Checked.** For slide, hold, still / spin / rock / X-spin overviews and orbit / rock / wiggle / push close-ups (Soft
look): every frame's state is the same before and after a split and after splitting the second piece again; drawn
frames equal; split twice + join twice = the original part and its arrows; cards refused; window: split a spin, ask
both / own, undo, join, flight snap. Golden plan / motion / frames unchanged. Not checked: splitting in a movie with
overlapping transitions by eye (the tests cover a transition overlapping a piece's start through the window's own
overviews only).

**User check.** 1. Add a close-up and make the overview spin. 2. Put the playhead in the middle of the close-up, press
S; then in the middle of the spin, press S. 3. Play: the movie looks the same as before. 4. Change the second spin
piece's angle: answer Change both halves. 5. Right-click the first piece ▸ Join with the next part. 6. Undo.

**Send back.** Any jump at a join; anything that played differently after a split.

## Phase 6: locking (2026-12-07)

**What was done.** A part, an arrow / text box / shape, or a label can be locked. A locked part: padlock above its
settings (settings greyed), on its timeline block (striped; click to unlock) and in its list line; right-click ▸
Lock / Unlock; it can't be moved, trimmed, split, deleted or switched off, its view is locked, and arrows shown only in
it are locked with it. Items: right-click ▸ Lock / Unlock; selected but never dragged; a padlock beside them in the
preview only. Edit ▸ Lock all parts / Unlock all. One guard: `MovieEditor._push` (record and commit) compares with
the last undo step and puts back anything locked that changed (`edits.locked_changes` / `put_back`), with "Part 3 is
locked. Click its padlock to change it." and Unlock. Undo / redo keep what is locked both now and in the step
(`edits.keep_locked`). Movie-wide changes still apply and say "This also changes locked part 3."

**Checked.** `tests/test_locks.py`: every edit function refuses a locked part; the guard puts back parts, own and
part-locked arrows, labels, deleted parts in their place; undo keeps locked settings, undoing a lock unlocks; in the
window the part setter, switch, delete, move, resize (live and release), timeline edge drag, arrow drag and legend drag
leave locked things unchanged; Lock all / undo / redo. Looked at the window off screen (demo): padlocks, greyed
settings, the message. Not checked: every one of the many settings rows by hand (the guard catches what the greying
misses).

**User check.** 1. Select part 3, click **Lock this part**: its settings grey out, its block is striped with a padlock.
2. Try to drag its block, its right edge, press Delete, Split, change its tomogram or caption: nothing changes, a
message says it is locked. 3. Change a structure's colour (Structures step): part 3 follows and the window says so.
4. Right-click an arrow ▸ Lock, try to drag it. 5. Edit ▸ Unlock all. 6. Edit ▸ Undo a few times: the locks come and go
with their steps.

**Send back.** What felt wrong or surprising; anything that still changed in a locked part.

## Phase 5: structure order, legend places, removing structures (2026-12-07)

**What was done** (with the user's answers to the mock-ups: right-click menu only; select rows first; every label).
5.1 One order for the structures (`spec["order"]`, `parts.structure_order`): right-click ▸ Move up / down / to top / to
bottom, Alt+↑ / Alt+↓, Sort all (name, size, file). The panel, the legend, the close-up / path / part menus and lists
follow it; drawing order and ids don't change. 5.2 The legend's own order (`overlays.legend["own_order"]`) and names
left out of it (`left_out`); every label can have a place of its own in a part (`part["overlay_place"][name]`:
x, y, anchor, size, columns), set with **Changes apply to: this part** (drag, Place, Size, Reset, the picture's
right-click menu), gliding over transitions (frames `ovp` / `ovpfrom` / `ovpq`, only when a part has one). 5.3 Remove
from this project (`spec["removed"]`; several selected with Ctrl / Shift): no surface, no actor, not in any list or
the legend, close-ups of it skipped ("nothing to show"), arrows keep their spot; Removed (n) ▸ Bring back (surface
made again in the background); the dialog lists what used it. All four are listed in `requires`.

**1. Checks.** Full suite (see the commit). New: `tests/test_order_remove_places.py` (order, legend order, the drawn
legend in its order, a part's place and the glide, removing and bringing back gives the same picture, no surface while
removed, a close-up of a removed structure skipped, flips / halves / merges keep the keys, `requires`),
`tests/test_phase5_window.py` (menu moves and sort with undo, Alt+↑, two selected removed and brought back with undo,
what the dialog lists, legend order list, a part's own place from the inspector and a drag). Golden plan, frames and
motion unchanged. Tried in the window off-screen (software rendering): pictures below.

**Differences from the plan.** `parts.structure_order` lives in `parts.py` (the plan named `parts`, as it is). A
removed structure reads as switched off through `class_spec`, so every "shown" check (drawing, shadows, legend, Slices
view, close-ups) leaves it out without new code there; its own settings stay for Bring back. Moving a structure
in the file's order again removes the `order` setting (an older version then opens the project).

**2. Pictures:** `handoff/phase5-structures-order-removed.png` (particles moved to the top, vesicles removed, the
Removed row open), `handoff/phase5-labels-this-part.png` (part 3's own legend place, Changes apply to: this part,
Place, Order: my own order).

**3. User check:** right-click a structure ▸ Move to top, and see the legend follow; Ctrl-click two structures,
right-click ▸ Remove 2 structures, then Removed ▸ Bring back one; select a part, Labels ▸ Legend ▸ Changes apply to:
this part ▸ Place: Bottom left, and play across into that part (give it a transition to see the glide).

**4. What to send back:** anything that looks wrong, and whether Removed should also offer "Bring back all".

## Phase 5 Stop: mock-ups (2026-12-07)

**What was done.** The worktree `../TomoReveal-phase5` (branch `plan-3.7-phase5`) was brought up to 3.8.0. Then the
phase's first step, which needs no mock-up: project files list the features they need (`"requires"`, schema 3 only
then); a project that needs a feature this version doesn't know is refused by name ("This project uses cuts, which
needs a newer TomoReveal."). Projects that use no new feature are written exactly as before (schema 2, open in 3.6.2).
The first feature listed: a part's flat sheets (Phase 3). Then the mock-ups.

**1. Checks.** New `tests/test_requires.py`; full suite (see the commit).

**2. Pictures (in `handoff/`):** `phase5-mockups.md` (the right-click menu, the Removed row, the removal dialog, the
legend's settings with Changes apply to, Place and Order, the 9 places, the steps for one part's own place),
`phase5-mockup-legend-place.png` (part 3 with its own legend place), `phase5-now-structures.png`,
`phase5-now-legend.png` (today's window).

**3. User check:** read the mock-ups and answer their three questions.

**4. What to send back:** yes, or what to change.

## Release step: 3.8.0 (PLAN-3.7's first release, "3.7.0" in the plan) — Stop (2026-12-07)

**Numbering.** The plan calls this release 3.7.0, but 3.7.0 and 3.7.1 are already out (the redesign and its fixes),
so it is drafted as **3.8.0**. The version in `common.py`, the README and the change log stays 3.7.1 until your yes.

**What was prepared (steps 1–5).**
1. README: **Faster window** section (with `docs/images/27-preferences.png` from the demo and numbers measured on
   your card and session: 3.7.1 against now), Cancel for loading and flat sheets, a part's flat sheets, the legend's
   Empty rows, the optional CuPy install, troubleshooting.
2. Tooltips: every new control has one (the window-wide tooltip test passes).
3. `CHANGELOG.md`: a **draft** 3.8.0 entry, starting with **What older projects notice** (fades take their shadows
   and outlines along; flat sheets in close-ups; no shadows left over from another part; legends of older projects keep
   their rows in place).
4. `performance.md`: 3.7.1 measured on the card for comparison; `camera-and-transforms.md` needs nothing (no camera
   changes in this release).
5. Full suite 916 passed, 7 skipped. The Linux installer ran into a temporary home folder (nothing in your real
   `~/.local`): installed, launcher works, `--diagnose` from the installed copy names your NVIDIA card. `--diagnose`
   now also says where the picture effects go (the card with CuPy, or the processor).

**Step 7, done for you:** the benchmark jobs, 3.7.1 against this branch, on your computer (asv here can only time the
installed copy, so `benchmarks/compare_checkouts.py` times each checkout directly). Nothing is slower; loading,
surfaces and flat sheets take about 0.6 times as long, frames and movies about 0.9 times. Table in `performance.md`.
**asv** (0.6.6, a developer tool) is now installed in the `tomoreveal` environment.

**Step 8:** no Windows or macOS to try (your answer to question 15). The golden frames did not change, so
`tests/golden_frames_win.npz` stays.

**Step 9, your checklist** (in the window, on your own data):
- [ ] A movie made with the playhead in a close-up: no stray shadows in other parts.
- [ ] A flat membrane looks the same in every part and close-up; making it no longer freezes or crashes the window
      (try Cancel once).
- [ ] Opening your largest session takes less time and memory than in 3.7.1; nothing long freezes the window.
- [ ] Turning the view in the Soft and Glass looks follows the mouse; the full picture appears at once when you stop;
      scrubbing back over a stretch is instant.
- [ ] Hiding a structure in one part: its legend row closes up, and nearby shadows don't jump.
- [ ] Edit ▸ Preferences ▸ Picture effects: switch between the graphics card and the processor; the pictures look
      the same.

**What to send back:** a yes, or what failed. On your yes: version 3.8.0 in `common.py`, README and change log (the
draft becomes the entry). The tag and the merge into `main` only when you ask for them.

**Not done, for later:** `pyproject.toml`'s licence is written in a form setuptools will stop accepting after
2027-02-18 (a warning during the install); a one-line change when we next touch packaging.

## Question 16, part A: picture effects on the graphics card (2026-12-07)

**What was done.** After the restart, the full picture on the NVIDIA card was measured step by step. The biggest cost
was not the NumPy work but the outline pass: it made VTK send every surface to the card again, twice a picture. It now
has its own mappers (pictures identical, pixel by pixel). The outlines, depth fade, background blur and vignette of
pictures on the screen (preview and playback) now run on the card with CuPy; movies keep NumPy. The movie plan worked
out for every camera change takes half the time. New row in **Edit ▸ Preferences…**: *Picture effects: on the graphics
card (NVIDIA) / on the processor*, shown only when the window draws on an NVIDIA card and CuPy is installed. If the card
fails, the processor takes over for the session with one message.

**Installed:** `cupy-core` 14.2 and `cuda-nvrtc` 13.5 from conda-forge in the `tomoreveal` environment (about 100 MB,
not in `environment.yml`: optional). Without them nothing changes.

**1. Checks.** Full suite (see the commit). New: `tests/test_gpu_effects_37.py` (the id pass leaves the surfaces' own
mappers alone, a movie never uses the card, the card's pictures equal NumPy's within 2 levels in every look (they are
equal), playback uses the card, a failure falls back once, the Preferences row). GPU tests skip without CUDA through
the new `needs_cuda` fixture.

**Numbers** (`fili_5_seg`, the card): a full Soft picture 0.163 s → 0.014 s; Glass 0.169 → 0.015 s; X-ray 0.112 →
0.027 s; dragging 35 → 62 pictures a second (X-ray 45). Details: `docs/dev/performance.md`, "Part A done".

**Differences from the plan.** Part B (a live 3D view while dragging) is not built: dragging already gets a picture
for nearly every mouse move. The Slices view's 3D picture keeps NumPy.

**3. User check:** open `fili_5_seg`, choose Soft and Glass, turn the view and let go: the full picture should come
back almost at once. Edit ▸ Preferences ▸ Picture effects: switch to the processor and back, and compare.

**4. What to send back:** whether the window now keeps up on your largest session, and anything that looks different
between the two Picture effects choices.

## Phase 4: a smoother window (2026-12-07)

**What was done.** 4.1 while you drag the view, scrub the timeline or move the camera sliders, the picture is a quick
rough one in your look (same colours and see-through membranes; no outlines, depth fade, screen shadows or smoothing,
2/3 size), and the full picture comes 150 ms after the mouse stops (the option the user chose: "same look" by default).
A look setting being dragged keeps its full look at 2/3 size. 4.2 only the newest request is drawn (one quick picture
per turn of the event loop). New **Edit ▸ Preferences…**: While moving (same look / Classic look / full picture), Full
picture after (150 ms), Frames kept (500 MB). 4.4 frames already drawn are kept: scrubbing back, or playing a part
again, shows them at once; a click on a kept frame is answered for that frame. 4.5b soft shadows are worked out in the
background (the first picture shows the structures without them for a moment), and the Slices view in 3D draws rough
pictures while stepping, works out the movie's frames once, and uses the preview's smoothing.

**1. Checks.** 906 passed, 7 skipped (full suite). New: `tests/test_preview_moves_37.py` (rough picture, unchanged full
picture after it, movies never rough, scrubbing, only the newest of 30 requests, look settings keep their look, a drag
that pauses, shadows in the background, Slices 3D), `tests/test_frame_store_37.py` (walk the spec: every setting changes
the key of the frames that read it and only those; size, smoothing and helpers in the key; other data or surfaces never
shown; memory limit; a frame drawn while something was still being made is not kept; scrubbing back draws nothing and
shows exactly the same pixels; clicks after a kept frame). Two older tests make drawing fail on purpose and now turn
kept frames off first. Tried in the window off-screen: pictures below. Numbers: `docs/dev/performance.md`.

**Differences from the plan.** 4.1's draft is "same look" by default (the user's choice), not the Classic look.
4.3 (simpler surfaces while moving) not done: on the demo the time is not in triangles but in see-through layers and
the work after drawing. 4.5 (picture effects in a thread) measured and left out: 26–36 ms of a preview picture, drawn
only once the mouse stops (see `performance.md`). 4.5b: the slice pictures were not the slow part of Slices in 3D; the
fixes are the ones above. Opening still freezes 0.26 s on the demo (making the 3D view must stay on the window's thread).

**2. Pictures:** `handoff/phase4-rough-and-full.png` (Glass: rough picture while scrubbing, left; full picture after
stopping, right), `handoff/phase4-preferences.png`; numbers in `handoff/preview-moves-demo-after.txt`,
`handoff/window-freezes-demo-x1-phase4.txt`, `-x2-phase4.txt`.

**3. User check:** turn the view in the Soft and Glass looks on your largest session; scrub back and forth over a part
you just watched; drag the zoom slider; step through slices in 3D. Try Edit ▸ Preferences ▸ While moving: Classic look.

**4. What to send back:** whether the picture keeps up with the mouse, and question 16: after the restart, do you want
the NVIDIA-only speed-up for picture effects and a live 3D view while dragging (4.7, a separate plan first)?

## Phase 3: long jobs and flat membranes (2026-12-07)

**What was done.** 3.1 flat sheets are made in a helper process (a crash or running out of memory can't close the
window; the message says what to try), with progress, a clock and Cancel in the structure's settings, and the question
"half size / anyway / cancel" when a sheet may need more than 60 % of the free memory; flat sheets are 1.7–2.1× faster
(field in threads, KD-tree on every core, points merged in NumPy). 3.2 loading and binning show progress with Cancel
(nothing changes when cancelled); a newer surface request replaces a running flat sheet; swapping new surfaces into the
picture no longer draws an extra frame. 3.3 a part may draw its membranes as flat sheets (Movie step ▸ a part ▸ Look
and effects in this part ▸ Smoother membranes: **flat sheet**); the preview shows the usual surface until they are
ready, and Make movie waits for them with progress (its check list says so first).

**1. Checks.** 889 passed, 7 skipped (full suite), then the files changed since: 27 passed. New tests:
`test_flat_process_37.py` (helper, memory limit, Cancel, a crash), `test_flat_window_37.py` (progress, Cancel, failure,
half size), `test_long_jobs_37.py` (Cancel loading, newer request, the window answers while surfaces are made),
`test_part_flat_37.py` (per part: preview, close-ups, command line, Make movie waits, Cancel while it waits, progress).
Tried in the window off-screen (software rendering): pictures below. Numbers: `docs/dev/performance.md`.

**Differences from the plan.** No psutil (free memory read from the system directly). Flat sheets got a new cache tag
instead of a new cache version, so ordinary surfaces kept on disk stay valid. Decimation is unchanged (quadric was
slower; VTK keeps Python's lock), which is why only the largest membrane reaches 2×. A part's flat sheet uses the
structure's own flat settings and does not ask the memory question (a sheet too big ends with the out-of-memory
message; the usual surface stays).

**For the 3.7.0 change log:** projects that use "flat sheet" in a part keep it as an ordinary setting; 3.6.2 opens
them and draws the part's membranes as before (Phase 5 adds `"part_flat_sheet"` to `requires`).

**Question (3.2.4).** Three steps still freeze the window above 0.2 s on the demo (×1 / ×2 the size):
- opening data: 0.33 / 1.80 s (the 3D view is set up on the window's thread); about half a day to put the surfaces in
  over several moments;
- Size: full again: 0.31 / 1.97 s; a few hours (bin in the background like loading, edits blocked);
- slices shown in 3D: 0.44 / 2.32 s; a few hours (slice pictures prepared in the background).
Move them now, in Phase 4, or leave them?

**2. Pictures:** `handoff/phase3-part-flat-sheet.png` (left: the part's sheets being made, usual surface shown, Cancel;
right: ready), `-making.png`, `-ready.png`; freezes `handoff/window-freezes-demo-after.txt`, `-x2-after.txt`.

**3. User check:** on your largest session, Structures step ▸ a membrane ▸ Surface: flat sheet. Watch the progress,
keep turning the view meanwhile, try Cancel once, then let it finish. Then a part ▸ Smoother membranes: flat sheet,
and Make movie.

**4. What to send back:** the time it said ("Flat sheet for … ready (N s)"), whether the window stayed usable, and
your answer to the question above.

## Phase 2: quick speed fixes (2026-12-06)

**What was done.** 2.1 MRC files are read once and kept read-only (no copy); 2.2 ordinary surfaces skip the
consistent-normals pass (faces and normals identical); 2.3 VTK's filters use all cores (STDThread), switched on where
VTK is first used. Numbers before and after: `docs/dev/performance.md`.

**1. Checks.** 867 passed, 7 skipped (full suite). New: `tests/test_speed_37.py` (peak memory of a read, read-only,
big-endian, a cut-off file's message, identical surfaces on four shapes and the demo, the thread backend). Measured on
the user's computer without drawing. Not measured: drawing on the graphics card (needs the restart).

**2. Pictures:** none (nothing looks different).

**3. User check:** open your largest session in the window and note the time and the memory (System Monitor), as in
question 14. Help ▸ Performance now shows "VTK threads".

**4. What to send back:** those two numbers.

## Phase 1 done: the legend closes its gap (2026-12-06)

**What was done.** 1.3 (R16, first half): when a structure is hidden in a part, its legend row fades and its place
closes over the same 0.5 s; the box shrinks with it. Legend setting **Empty rows**: close the gap (new projects) / keep
the place (older projects, so their movies don't change). Close-ups: rows of hidden structures close too; greyed
ones stay faint in their place, as in 3.6.

**1. Checks.** 858 passed, 7 skipped (full suite). New: `tests/test_legend_37.py` (box height shrinks a little each
frame, closed in the part's middle; "keep" and old projects unchanged; new window projects get "close"). Tried in the
window (off-screen, software): the Movie step's eye hid the vesicles in part 3, no errors.

**2. Pictures:** `handoff/phase1-window-legend-before.png`, `-during.png`, `-after.png`, `-crops.png`.

**3. User check:** in a new project, select a part, hide a structure with its eye, play across the part's start: the
rows below slide up. Open an older project: its legend keeps its rows in place (Labels step ▸ Legend ▸ Empty rows).

## Phase 1 Stop: three fixes done, legend mock-up (2026-12-06)

**What was done.** 1.1, 1.2 and 1.4 of Phase 1. 1.3 (the legend closing its gap) waits for the mock-up's approval.
- **1.1 Shadows spreading (R24).** Not reproduced on the demo in a plain "preview, then movie" order, so the plan's
  minimum was built: the two caches keyed by `id()` now also check the object itself (soft-shadow colours:
  `picture_looks._apply_baked_shadows`; the slice texture: `Renderer._slice_src`), and `Renderer.reset_frame_state()`
  clears what frames leave behind. It runs when a movie starts (`MovieJob`) and when the preview takes the renderer back
  after other pictures (`PreviewPicking.show`). Names differ from the plan: `volumes.new_version()` was not needed.
- **1.2 Flat sheets (R10).** A part's own "Smoother membranes" no longer replaces a flat sheet. Objects in a close-up
  are cut out of the structure's sheet (`Dataset.flat_piece`: the sheet's triangles within thickness + 2 voxels of the
  object, cut edges closed so the close-up cut has a cap), and so is the rest (see-through close-ups). In the window
  the piece is made in the worker (`Renderer.pieces_pending`); the object's ordinary surface shows meanwhile. Projects
  opened without the window keep the flat settings (`project._load_into`).
- **1.4 Smooth show and hide (R20).** While a structure fades out or in (the eye per part, a close-up hiding the
  others), its soft shadows on the others and its outline are blended between "with it" and "without it"
  (`look.presence`). Depth peeling needed no change: it is already on for the whole fade (measured, software only).

**1. What the checks covered, and what they could not**
- Tests: 854 passed, 7 skipped (the full suite, 14 minutes, on the user's computer, software rendering). New:
  `test_render_state_37.py`, `test_flat_parts_37.py`, `test_fades_37.py`. The fade tests fail with the blending switched
  off (checked).
- Golden frames, plan and motion: unchanged (they hold no fading frames).
- Not checked: the graphics card (its driver needs a restart), the user's real data, R24 as the user saw it.

**2. Pictures** (in `handoff/`): `phase1-legend-mockup.png` (whole frames) and `phase1-legend-mockup-crops.png`
(the legend larger). Top row: 3.7.1 now. Bottom row: proposed (drawn with Pillow over real frames).

**3. User check** (after the restart, in the window, on your own data):
1. Put the playhead in a part with strong shadows or a hidden structure, make the whole movie, and look at the other
   parts' shadows.
2. Set a membrane to flat sheet. Look at it in an overview, a close-up of one membrane, a see-through close-up and a
   part with its own "Smoother membranes".
3. Hide a structure in one part with the eye and watch the shadows and outlines next to it as the part changes.

**4. What to send back:** a project where shadows still spread (if they do), and your answer on the legend mock-up.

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
