# Camera and transforms (audit for 3.6, phase 0.3)

State of `release-3.6` at `ff5d253` (3.5.0 plus "Outline these"). Every place that computes or converts a camera pose, projects
a 3D point to the picture, or transforms the data.

## The pose

One dict per frame, `frame["pose"]`:

| Key | Meaning | Set by |
|---|---|---|
| `c` | rotation centre / focal point (x, y, z voxels) | every framing below |
| `tilt`, `az` | turntable angles (°) around `Framer.u` and z | framings, `paths.tilt_az` for free cameras |
| `dist` | camera distance (perspective) | `Framer.fit_dir` |
| `scale` | half height of the picture in voxels (orthographic) | `Framer.fit_dir`: in-plane size only, **not** `dist·tan(fov/2)` |
| `pos`, `up` | free camera (paths, 3.5 wiggle, X/Y spins, free views) | `paths._pose`, `animations.turned_pose`, `storyboard.axis_turn_poses`, `ov` for a view with `rot` |
| `free` | the pose comes from a view with `rot` (free rotation): the arc of a flight lifts along its own up | `ov` |
| `fov` | own field of view (path points) | `paths.points_poses` |
| `wdir` | wiggle direction | `animations.turned_pose` |

## The view

`spec["view"]` (the main view) and `part["view"]` (a part's own view) are what the window edits; `build_plan` turns them
into poses.

| Key | Meaning | Missing means |
|---|---|---|
| `tilt`, `az` | turntable angles (°); with `rot`, the nearest turntable view (`orient.to_tilt_az`) for older readers | — |
| `zoom` | 0.3–8, relative to the fitted framing | 1 |
| `pan` | look-at offset (x, y, z voxels) | none |
| `rot` | free rotation: the orientation itself, quaternion `[w, x, y, z]` (`orient.stored`) | the turntable view of tilt and az (projects before 3.9.0) |
| `pivot` | free rotation: the turning centre the user set (double-click a structure), voxels; window only, the movie ignores it | the middle of the drawn structures in the clip box (`gui_turn.shown_middle`), or the picture's middle with `spec["pivot_mode"] == "picture"` |

Project keys: `spec["view_mode"]` "free" (new window projects; missing = upright turning at the old speeds) and
`spec["pivot_mode"]` "picture" (missing = turn around the middle of the segmentation).

## Views with a free orientation (free rotation, Phase 1)

`spec["view"]` and `part["view"]` may hold `rot`, a unit quaternion `[w, x, y, z]` (`tomoreveal/orient.py`) that turns the
camera's right, up and back (centre → camera) into the volume. Without `rot` a view is the turntable view of `tilt` and
`az`, exactly as before (golden plan, frames and motion unchanged). With it, `tilt` and `az` are still written as the
nearest turntable view (`orient.to_tilt_az`) for older readers and the browser version.

| Function | What |
|---|---|
| `orient.from_tilt_az(fr, t, a)` | exactly `Framer.axes(t, a)` as a quaternion |
| `orient.axes(q)` | (back, up) |
| `orient.turn(q, axis, deg)` | turned around the volume's "x" / "y" / "z" or any vector (`screen_axis(q, "right" / "up" / "back")` for the screen's) |
| `orient.slerp`, `angle_between` | the short way round |
| `orient.angles_xyz` / `from_angles_xyz` | the top view turned around X, then Y, then Z (for typed numbers) |
| `orient.view_axes(fr, view)`, `pose_axes(fr, pose)` | (back, up) of a view / a frame's pose, free or not |
| `orient.upright(back, up)` | the roll taken out (overview `keep_upright`: a Z spin of a rolled view) |

In `build_plan`, `ov(d, view, centre, steady, keep_upright)` turns a free view by `d` around the volume's Z and frames it
with `Framer.fit_dir`; a part view without its own `rot`, `tilt` or `az` takes the main view's. `axis_turn_poses` starts
from the pose's own camera. In the window, `set_view` / `set_part_view` take `rot`; left out, a new tilt or az (the
sliders) ends the free orientation (`gui.keep_free`); `Navigator.apply` passes the view's `rot` through and
`_lerp_view` slerps it.

### Turning with the mouse and keys (Phase 2)

`gui_turn.py` works on view dicts. `spec["view_mode"]` = "free" (new window projects) or missing = upright (older
projects). `turned(fr, v0, how, dx, dy, roll, ctrl, mode)`: always from the view at the start of the drag (no drift):
free = camera turned by `rotation(up, -0.4·dx) @ rotation(right, 0.4·dy)` (the screen's axes at the start); upright =
tilt + 0.25·dy (0..180, no stop at the side) and az − 0.35·dx, plain numbers. `how` "x" / "y" / "z" (key held) turns
around that axis of the tomogram by the mouse's movement across its picture; "roll" (a drag starting outside the ring
of `EDGE` = 0.4 picture heights, or R held) turns around the viewing direction by the angle the mouse sweeps around
the middle (`swept`). Ctrl snaps every angle to 15°. `free_view` stores the result as plain tilt and az when that is
the same view, else as `rot` plus the nearest tilt and az. Keys: `key_turn` (Shift+arrows, Ctrl+Shift+←/→),
`look_from` (`LOOKS`: 1 / 3 / 7, Ctrl+1 / 3 / 7), `half_turn` (5), `straightened` (View ▸ Straighten, right-click
menu). Glides: `Navigator.glide` gives both ends `rot` when one has it (`filled`), so `_lerp_view` slerps. A drag's
undo step is recorded at its release (`editor.record_pending` in `Navigator.release`).

### The turning centre (Phase 3)

The camera still looks at `c` = middle of the framed box + `view["pan"]`; the point the view **turns around** is apart
from it (`gui_turn.pivot_of`): `view["pivot"]` (voxels: a double-clicked structure, right-click ▸ Turn around here,
Rotate around …; C / Reset the centre removes it), else the middle of the structures drawn (`shown_middle`: their
`ds.bbox` inside the clip box; the clip box or tomogram without any). `spec["pivot_mode"]` = "picture" brings back
the old way (the look-at point). A turn of the orientation by `M` moves the look-at so the centre keeps its place in the
picture (`about`: pan += (I − M)(P − c0)) and keeps the camera's distance (the zoom makes up for the box's framing at
the new angle). Zooming towards the mouse and panning move only `pan`. A double-click picks structures only
(`ren.pick`); Alt + double-click on the slice uses the slice's point at the middle of the kept height. The movie does
not use `pivot`: spins turn around `c`, as before (Rotate around … still moves `c` too).

### The view cube, the box outline and typed angles (Phase 4)

`gui_viewcube.ViewCube` is a child widget of the preview (never drawn into a frame), placed by `Preview._rescale` in the
first corner the legend, the orientation marker and the scale bar leave free (`corner`). It reads the shown frame's
camera (`camera.frame_axes` of `ren._shown_args`), so painting never draws. Faces (`faces`): Top / Bottom = ±Z, Front /
Back / Right / Left = the directions of `gui_turn.LOOKS` (keys 1, Ctrl+1, 3, Ctrl+3). A click picks a face, or an edge
or corner beyond `EDGE` of the face's half width (26 directions) → `Navigator.look_along`; the buttons →
`Navigator.turn_by` (±90°); a drag → `Main.on_drag` like the preview. `gui_turn.paint_box` draws the clip box or
tomogram (`box_edges`) while a turn's marker shows (`Navigator.last_turn`). Typed angles: `gui_turn.angles_of` =
(X, Y, Z) from `orient.angles_xyz` and the roll (clockwise from the tomogram's Z up); `with_angles` sets them;
`gui_viewcube.AngleRow` in Main view and in a part's own view writes through `gui_turn.write_view`, turning around the
turning centre. QSettings `nav/view_cube`, `nav/box_turning` (View menu).

### Everything that copies a view (Phase 5)

`orient.free_keys(view)` = the `rot` and `pivot` to copy along with tilt, az and zoom: Use this view for the selected
part (`Navigator.use_view`: overviews, slides, holds; a close-up gets `part["view"]["rot"]`), + Add part ▸ View from
here (`MovieEditor.add("view")`), Lock the view (`PartsPanel.lock`), "own view" (`_view_rows`). Close-ups with
`view["rot"]`: `fp` frames along the free axes turned by the orbit / rock angle around Z (steady: fitted over 36
angles), poses carry `free`, `up` and `wdir` (so a push-in moves the camera along it); `animations.turned_pose`, the
push-in fit and a section facing the viewer use `orient.pose_axes` for free poses. `Navigator.fit_box` →
`view_framing(..., rot=)`; `home` keeps the orientation. `flip_spec` / `bin_spec` move `pivot` like a point (the
orientation stays, as tilt and az always did). Path points from the view keep position and look-at (a roll is not
kept: paths make their own up).

In a close-up (`Navigator.closeup_here`: the playhead's part is a focus part and a change would go to the main view)
the wheel, `+` / `-` and Ctrl + right drag do not zoom (it changed the main view, and the preview jumped back to it);
`refuse_zoom` says the close-up's zoom is in its settings.

### Checks (Phase 6)

`tests/test_free_checks.py` on a movie seen from below and rolled (still overview, close-up, spin):
- a 1 s flight between opposite free views turns 180° the shortest way, eased like `smooth01` (peak 1.5 times the
  average, the speed changing by at most 6/n² of the turn per frame). The plan's "at most 3° per frame" cannot hold
  for 180° in 30 frames (6° on average): the test checks smoothness instead;
- VTK's camera projects a point where `annotations.project` does (free poses), the arrow's tip sits on its anchor and
  the 50 nm scale bar is 50 nm at the focal point, every 7th frame;
- the movie's frames (PNG) equal the preview pictures (`draw(..., preview=True)`), mean difference under 1.
By eye (demo, window off screen): upside down, rolled, from below, a centre double-clicked on a structure, three wheel
steps towards the mouse over the slice: the centre stays the same point and does not move on screen (0.0 px) in a 45°
turn or roll afterwards. The suite runs on software rendering (OSMesa / llvmpipe) whenever `DISPLAY` is unset.

## Camera moves (PLAN-3.7 Phase 9)

`tomoreveal/moves.py`. A part's move is `{"kind", "axis", "turns", "cycles"}` (`move_of`): kinds none / turn / spin /
rock / wobble / bank (close-ups also keep `motion == "wiggle"`), axes z / x / y / screen / screen_side / view / object
or a direction `[x, y, z]`. Older parts have no `part["move"]`: `move_of` reads `motion` and `spin_axis` (a close-up's
orbit = spin around Z), and `build_plan` draws them with exactly the code it always used. `stored(part, move)` writes a
move older versions know (spin or rock, one turn or swing, around Z / X / Y / screen; close-up spin or rock around Z)
with the older keys only, anything else as `move` (project feature `camera_moves`). The angle (`angle_of`, defaults
Turn 90°, Rock 25° / 30°, Bank 15°, Wobble 10°), centre, easing and steady size come from the part's own keys;
`part["centre"]` may be a clicked point `[x, y, z]` (feature `turn_centre_point`; moved by `flip_spec` / `bin_spec`,
dropped by `merge_settings` on a new grid; a direction of one's own is flipped by `flip_spec`).

| Function | What |
|---|---|
| `angle_fn(move, ang)` | u → degrees (turn a·u, spin 360·turns·u, rock and bank a·sin 2πcu) |
| `axis_vector(axis, back, up, object_axis)` | the axis as a vector from the camera at the start (`screen_side` = up × back) |
| `rotation_fn(move, ang, axis)` | u → 3×3; Wobble = a turn by a·env(u) around a line square to the axis that circles c times (smootherstep envelope over 20 % at each end) |
| `Rotator(fr, p0, rot, lo, hi, centre, margin, free)` | poses around p0's centre at **one** distance fitted over 49 samples (like `axis_turn_poses`); `free=True` (close-ups) adds `free` and `wdir`, so a push-in moves along the turned direction |
| `turn_poses(...)` | the plan's API: the poses of a move at given u |

In `build_plan`: overviews with a move around Z (turn, spin, rock) use `ov` with the angle function (refit per angle, or
`steady_zoom` sampled over 73 angles); any other axis and every wobble go through `Rotator`. Close-ups: Z moves use
`fp(angle)` (steady over 73 angles of the move), others `Rotator(margin=1.0, free=True)`, both after
`with_start_ease`; `closeup_animation(..., turn=)` takes the pose function so wiggle-free effects (push, highlight,
section) still combine. A Turn leaves `pose[0]` at its last frame (the next part flies from the turned view); every
other move leaves it at its start pose. Split pieces: everything is worked out over `n = span["of"]`, as before.
Window: `gui_moves.move_rows` (rows Camera movement, Axis, Centre, How far, How many), `set_move` (one Undo step through
`PartsPanel.set_many`), click modes `TurnCentre` and `AxisPoints` (two points: the direction and their middle as centre).

### Path points, fly-through, the axis line (Phase 9.3–9.5)

- `path_edit.py` (no Qt) and `gui_points.py`: a waypoint is a stored view (`pos` + `focal`) or a clicked point
  (`point`); the table shows `pos` or `point` (`where` / `set_where`). A click on the drawn line maps the nearest 2D
  sample back to the 3D line (`Renderer._path3d`, sub-sampled by `len // 400`) and its segment (`SAMPLES` = 40 per
  segment of `paths.catmull_rom`); the new point's stored camera undoes the zoom it inherits. Drags: `drag_target`
  = the plane through the drawn point facing the camera, or the line along X / Y / Z (`Navigator.held`), measured
  from the previous mouse position (no jump at the press); Alt moves along the camera direction by the mouse's
  height times `world_per_height`. Several selected points (`win._path_sel` + `win._path_more`, kept as the dicts
  themselves) move by the same delta.
- `flythrough.py`: coarse grid (block maximum, at most 2 M cells) per structure, `distance_transform_edt` of the
  free space (cached on the dataset, checked by identity of the data and its box). The gap = the line along the
  flight direction with the largest least room over the stretch flown, in the middle 60 % across. `fade_frames`
  writes frames `"vis"` (hidden 0..1 by structure key, the same field as hiding per part) with a smoothstep between
  `FADE_NEAR`·far and far = `FADE_FAR` × the box diagonal, after `part_visibility`.
- `moves.part_axis(fr, part, pose, ds)`: (centre, axis, kind) from the part's first main frame's pose;
  `gui_navigate.rotation_axis` (part at the playhead, else the selected part) and `paint_axis` (a ring when the
  line is shorter than 6 px; shortened until both ends are in front of the camera).

## Cuts (PLAN-3.7 Phase 10.1)

`spec["cuts"]` (model and words in `cuts.py`): box / plane / slab / wedge, `applies_to` "all" or structure keys plus
"slice", `keep` inside / outside. Frames carry `cuts` (ids on in their part, `part["cuts"] = {"on": [...]}`) only when
the movie has cuts, so older plans are unchanged; `state_key` includes them.

How they are drawn (`Renderer`):
- **On the graphics card:** a box that keeps its inside, and a plane across X, Y or Z, only tighten the six planes every
  surface already uses (clip box x−, x+, y−, y+, z+ and the reveal plane merged with z−). A structure with such a cut
  gets its own six `vtkPlane`s (`_own_planes`; `act._shared_pc` keeps the shared collection to go back to), its outline
  actor takes the same collection, and the id pass copies it. The slice takes box cuts that apply to it (4 planes).
  A box side left at the whole range cuts nothing (no half-voxel trim of surfaces that reach the grid's edge).
- **On the processor:** keep-outside boxes, planes at an angle, slabs and wedges: `vtkClipPolyData` with an implicit
  function that is negative inside the cut's shape (`vtkBox`; a `vtkPlane`; `vtkImplicitBoolean` of two planes,
  intersection for slabs and wedges up to 180°, union beyond), `InsideOut` when the inside is kept. Done in
  `_use_surfaces`, so `mesh_of(k)` (shadows, outlines, picking) is the cut surface; kept per surface and cut
  (`_cpu_cut_cache`, identity-checked). No caps yet (10.4).
- A wedge is `(point, n1, n2)` from `cuts.wedge_planes`: faces at `start` and `start + angle` around its axis.
  `flip_cuts` mirrors points, normals and wedge angles; `tests/test_cuts.py` checks every point keeps its side.

Not cut (yet): objects in focus of a close-up (their own actors), flat-sheet pieces, and the soft shadows (worked out
from the whole structures). The plan's two-actor wedge on the graphics card waits for 10.3, where a wedge opens over a
part.

### Moving cuts and sections along X or Y (10.2)

`part["cuts"]["move"] = {cut id: {kind grow / close / sweep / custom, ease gentle / steady, from (custom)}}`.
`cuts.frame_cuts` gives frames `cutq = {cut id: [part id, q]}`: q = 0 before the first part that moves the cut, the
part's main frames go 0 → 1 (pauses and the flight in hold the ends), and frames after it carry nothing (the cut's own
settings). `cuts.active(spec, s, grid)` returns `moved(cut, start_of(cut, move, grid), q)`. Grow / close / sweep starts
are worked out from the cut each time (so editing the cut moves the start too); only a custom `from` holds positions
(`flip_cuts`, `bin_cuts` through `_with_starts`; another grid turns it into grow / sweep).

A slide with `part["slice_axis"]` "x" or "y" (`parts.slice_axis`) emits frames with `ax` and `ak` (the section's
number along the axis) and its own `reveal` / `cut`; `k` (the Z slice) is untouched and not drawn meanwhile. The
Renderer turns the reveal plane to face that axis (`_axis_planes`); that axis's lower clip face, which the reveal plane
always covers, takes the lower Z face, so the 6 planes stay 6 (`_own_planes` copies normals from the shared planes).
The section is a second image actor per axis (`side_actors`, texture `tomo[:, :, i]` / `tomo[:, j, :]`, 4 planes of its
own). After a side slide that showed structures the next parts go on with `reveal` True and `cut` "all". Slice
shadows and the on-slice scale bar are left out for sections; the depth fade knows the section (`_slice_at`).

### Cut it open, peel away (10.3)

`cuts.open_cut(kind, keys, lo, hi, towards, grid)`: a wedge (quarter: 90° around Z, its middle facing `towards`, the
direction from the middle to the camera of the part from `Framer.axes(tilt, az)`; eighth: the same with `within` z
from the middle up) or a plane through the middle with normal `-towards` (keeps the far side). `cut["within"]` (a box
like `box`) limits a cut: `on_gpu` is False, `_cpu_cut` combines the shape with the box (`vtkImplicitBoolean`:
intersection when the shape goes, difference box − shape when the inside is kept); sweeps start from that box's
corners; flips and sizes move it, another grid drops it. `cut["only_in"] = [part ids]`: on only in those parts
("already open"). A moving wedge grows from its middle (`start_of` moves `start` by half the angle).

Objects in focus (`comp_actors`) are cut like their structure: `Renderer._cut_object` keeps the uncut surface as
`act._whole`, applies the processor cuts (cached per (k, cid)), and gives the actor its structure actor's plane
collection; the see-through "rest" surface is cut too.

Peel away: an overview with `each = {key: "hide"}` and `peel` True; `part_visibility` ramps those structures from
where the part before left them to hidden over the part's main frames (then the usual HIDE_FADE smoothing).

### Pale inner faces (10.4; solid caps later)

`cut["cap"] == "pale"` on a cut that applies to a structure: `Renderer._apply_caps` (after baked shadows) gives that
structure's actor (and its objects in focus) a second actor, `inner_actors[k]` or `[(k, cid)]`, with the same input
mesh and plane collection, scalars off (baked shadows would colour it), back faces culled, colour
`col + (1 - col) * CAP_WHITE`; the structure's own actor culls its front faces. Our surfaces are wound inwards, so the
faces seen from inside the material are VTK's front faces. Not for see-through structures (they cull front faces
already and would show their far walls). Inner actors are hidden in the id pass (the structure's actor draws both
faces there, so no outline appears inside the opening). On a hollow shell (a vesicle) the pale part is the cut
material; the lumen wall keeps its colour. Solid caps (closing the cut mask) are 10.4.2.

### A region of the slice, slice crop (10.5)

D1: a slide with `part["slice_region"] = {"x": [a, b], "y": [a, b]}` (`parts.slice_region`) is framed on that
rectangle at its first slice: `build_plan`'s `ov(..., box=(lo, hi))` fits the box instead of the volume's (the part's
own view: tilt 0, the main az, zoom 1; `pan` and `zoom` of that view still apply). Made by `gui_clicks.SliceRegion`
(`slice_rect`: the drawn frame's corners on the Z slice through `Renderer.to_plane`), with `overlays.scale_bar` "show".

D2: `part["slice_crop"] = {x, y, outside hide / dim / blur, dim, outline}` (`parts.slice_crop`) → frames `crop` (only
that part's). Hide tightens the slice actor's own four planes (`_sync_cut_planes`, with the cuts on the slice); dim
and blur change the slice picture outside the frame (`render.crop_outside`: towards the background's grey, or a
Gaussian of 1.2 % of the slice), cached in the slice texture key; `outline` is a line actor (`crop_actor`) just
above the slice, hidden in the id pass. Both keys follow `flip_spec` / `bin_spec` and are dropped on another grid.

### Slice thickness (10.6)

`spec["style"]["slice_thickness"]` (odd, missing = 1) and `part["slice_thickness"]` (None = the movie's), read with
`parts.thickness_of`. Frames get `th` only when some thickness is not 1. `parts.mean_slice(arr, k, n, axis)` is the
mean of the n slices centred on k (fewer at the edges; n = 1 returns the slice itself, so nothing changes). Used by
the Renderer's Z slice (texture key) and X / Y sections, and by `explore.grey_slice` (the Slices view, the movie's
value). `methods._tomogram_words` states it, with nm when the voxel size is known.

## Moving single objects (PLAN-3.7 Phase 11)

- `part["object_move"]` (`objects.move_of`): items (structure key + component, or None = the whole structure), a move
  (the kinds and `rotation_fn` of Phase 9, axes X / Y / Z or a direction), an angle, a centre (default: the middle of
  `ds.targets_box` of the items), an optional cut `{"normal"}` and an ease (gentle = `smooth01` for turn and spin).
- `objects.frame_moves` gives the part's frames `om` = {items, R (3×3), c, cut}; before the main phase R is the start,
  after it the end. A **turn** keeps its end R in the following frames until another part moves the same objects.
  While other objects move, the moves still held are in `om2` (a list, oldest first); `objects.moves_in(frame)` gives them all.
  The camera is never touched: plans differ from the same plan without the move only by `om`.
- The renderer turns actors, not meshes: `objects.matrix(R, c)` as the VTK user matrix of the object's own actor
  (`_comp_actor`) and its outline actor; the structure shows its `_fx_mesh(k, cids, "rest")`, so the object is not seen
  twice. A whole structure turns its own actor. `_reset_moves` clears every matrix at the start of each draw.
- The cut is in the object's own (unturned) frame: `_om_clipped` clips the unturned mesh with `vtkClipPolyData`
  (plane through c, keeping the side the normal points to; cached per object, mesh, centre and normal), then the matrix
  turns the piece, so the cut face turns with it. Its inside is pale (`act._om_cut` → `_apply_caps`).
- Points pinned to a moving object (arrow anchors, pointers) go through `objects.moved_point(s, anchor, xyz)` =
  R·(xyz − c) + c.
- Moving actors carry `_moving`; baked soft shadows skip them (they assume still surfaces).
- Flips: the centre is flipped like any point, an own axis and the cut normal change sign on the flipped axes
  (`flip_spec`); "Open smaller" scales the centre; another grid forgets a clicked centre (`merge_settings`). The
  window re-finds the components by a voxel, like close-up targets (`_object_refs`).

### How structures come and go (11.4)

`part["go"]` (shrink / sink / pop; missing = fade) → `objects.frame_goes` gives frames `vgo` = {key: style} while a
structure's `vis` is between 0 and 1 (the style of the part that hides it). `go_amounts(style, v)`: shrink = a user
matrix scaling about the structure's middle; sink = its own top clip plane lowered to its bottom (`_own_planes`); pop
= gone at half way. Each ends fully shown (v = 0) or fully gone (v = 1).

## Computing poses

| Where | What | Repeats? |
|---|---|---|
| `storyboard.Framer.__init__` | base axes: up = −x (landscape, tall tomogram) or +y; from the **picture** shape | deliberate (Q4: keep) |
| `Framer.axes(tilt, az)` | direction centre → camera, and up | the one conversion of tilt/az |
| `Framer.fit` / `fit_dir` | centre = middle of the box, `dist` and `scale` that just frame it | — |
| `storyboard.build_plan` → `ov(d, view)` (≈ line 590) | overview / slide / hold pose: `fit` + zoom + `view["pan"]` | **refits every frame of a Z spin or rock** → distance pumps (R14) |
| `storyboard.main_box` | framing box: clip box when "Fit the view" is on, else the whole volume | centre far from the kept part when Fit is off (R2) |
| `storyboard.view_framing` | zoom and pan that frame a box, relative to the main view | used by Navigator `fit_box` |
| `storyboard.axis_turn_poses` | X/Y spins: one distance for every angle | already steady |
| `animations.steady_framing` | close-ups: one distance over the angles reached | already steady |
| `animations.closeup_animation` (≈ line 109) | push-in / keeps objects in frame (`fit` again) | — |
| `animations.turned_pose` | 3.5 wiggle: turns the view direction, gives `pos`/`up` | — |
| `paths._pose` | path camera → pose (`tilt_az`) | sets `scale = dist·tan(fov/2)`: differs from `fit_dir`'s rule; only matters for **orthographic path parts** |
| `paths.path_poses`, `steady_follow_poses`, `points_poses` | camera paths | use the movie's Framer |
| `transitions.lerp_pose` | between two poses; az the short way unless `d_az` | the one blend |
| `transitions.lerp_camera` | between poses with `pos` (free views, X/Y spins, paths): the orientation slerps the short way | free flights |
| `gui_navigate.Navigator` | mouse drag / pan / wheel / centre / fit box: edits `spec["view"]` (tilt, az, zoom, pan, rot, pivot) or `part["view"]`; turns go through `gui_turn.turned` and `about` (the pivot keeps its place on screen) | changes the **view**, never a pose; `_lerp_view` for gliding |
| `gui_paths` (line 47) | camera of the frame shown, for adding path points | movie's shape: OK |

## Writing the VTK camera

Only `render.py` ≈ 325–334 (`draw`): it builds a `Framer` with the **drawn** picture's shape and sets focal point,
position, up, parallel scale or view angle. The shadow self-test (`shadows.py:42`) sets its own fixed camera.

## Projecting 3D to the picture

| Where | Used for | Agrees with the renderer? |
|---|---|---|
| `annotations.project` | arrows, text pointers | yes (numpy copy of the same camera) |
| `overlays.px_per_voxel` + `render.py` ≈ 794 | scale bar length | yes |
| `picking.PreviewPicking.project` | mouse queries on the last frame | uses VTK's own camera: yes |
| `render.py` 405 and 413 (`Framer(self.shape, 16/9, 30.0)`) | path line drawn in the preview | **no** for portrait or square movies, and ignores the movie's field of view and orthographic setting |

## Data transforms

| Transform | Where | Note |
|---|---|---|
| flips, binning, crop of an original file to match a session | `matching.apply_match` at load | once, on arrays |
| flip the volume (3.5) | `Studio._flipped` / `set_flip` (views of arrays), `storyboard.flip_spec` (moves points in the spec), window `_refind_objects` | spec and data flipped together |
| clip box | `storyboard.clip_box` → framing (`main_box`, `build_plan`), clipping planes (`render.py` ≈ 251), explore (`explore.py:70`, `gui_explore.py:236`), annotations (`annotations.py:215`), Navigator `fit_box` | one function, read in several places: consistent |
| slice range | `spec["z_range"]` and the clip box's z in `build_plan` | — |
| voxel size | `ds.voxel` → scale bar, nm read-outs | — |

## Findings

1. **Redundancies are small.** There is one pose format, one blend (`lerp_pose`), one conversion of tilt/az
   (`Framer.axes`) and one writer of the VTK camera. A new camera model is not needed (as the revised plan says).
2. **Bug:** the preview's path line uses a fixed 16/9 picture and 30° field of view (`render.py` 405, 413). Fix in 1.6.
3. **Inconsistency:** `paths._pose` derives `scale` from `dist·tan(fov/2)` while every other pose uses `fit_dir`'s
   in-plane rule (about 21 % different). Only orthographic camera paths are affected. Note for 1.6; do not change old
   movies without asking.
4. **Distance pumping (R14):** Z spins and rocks refit every frame in `ov()`. X/Y spins and close-ups already keep one
   distance. Fix in 1.1 with `steady_framing`.
5. **Rotation centre (R2):** with "Fit the view" off, the centre is the whole volume's middle. Fix in 1.2 (`centre`).
6. **Spin after a drag (R11):** a drag only changes tilt/az/pan of the view; Z spins add `d` to az and come back to the
   start. X/Y spins turn around the *volume's* axes, which after a drag are no longer horizontal or vertical on screen:
   the likely cause. Fix in 1.3 (`spin_axis: "screen"`), after reproducing it on the user's project.
