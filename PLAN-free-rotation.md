# PLAN-free-rotation.md: turn the view freely, like a box in your hand

A stand-alone plan for Claude Code. It covers **one request only** and does not change or extend PLAN-3.7.md or any earlier plan. Put it in the repository root next to them.

**Starting point:** `diabetes13/tomoreveal`, branch `main`, commit `b3447e1` ("3.7.1: change log and version"), `__version__ = "3.7.1"`. Names below come from reading that commit; Phase 0 checks them against your copy.

**Version:** ask the user whether this ships as 3.7.2 or 3.8.0 (Phase 7).

---

## The request

> "Right now I can't move the segmentation around freely. It feels like it's stuck on a point on the axis on the bottom slice of the tomogram. How can we make it so that we can freely rotate it, turn it around in whatever way, like a box?"

## Why it feels stuck (read from the 3.7.1 code; Phase 0 confirms each point with a test)

1. **The view is a turntable, not a free turn.** A view is only `tilt`, `az`, `zoom` and `pan` (`spec["view"]`, `part["view"]`).
   - A left drag (`gui.MainWindow.on_drag`) changes `az` (a turn around the tomogram's **Z axis only**) and `tilt`.
   - `tilt` is clamped to **0–85°** there, and again in `gui_navigate.Navigator.apply` and in the key handler.
   - So you can never go past the side view, never see the tomogram from below or upside down, and never roll the picture. Every horizontal drag turns around the same vertical Z axis. That is the "stuck on an axis" feeling.
   - `storyboard.Framer.axes(tilt, az)` is the one place that turns tilt and az into a camera direction.
2. **The turning point drifts onto the slice.** The rotation centre is the middle of the framed box plus `view["pan"]`.
   - **Zoom towards the mouse** (`Navigator.zoom_at`) and **double-click** (`Navigator.double` → `centre_on`) move `pan` to the point under the mouse, found by `picking.point_under` / `pick_point`.
   - Those pick **the tomogram slice too**. After a reveal, the slice is usually the first or last slice, so the centre lands on the bottom slice and stays there. From then on everything turns around a point on the bottom slice.
3. **Two zoom ranges.** `gui.on_wheel` clamps zoom to 0.5–3, while `Navigator` clamps it to 0.3–8. Check which path the wheel uses; make one range.

What already helps: `camera.pose_camera` already supports **free cameras** (a pose with `pos` and `up`). Spins around X, Y or any vector (`storyboard._turn`, `axis_turn_poses`), camera paths and the wiggle already use this, and `transitions.lerp_camera` / `camera_axes` already blend free orientations the short way. Arrows, the scale bar and picking all project through `pose_camera`, so they will follow a free view without changes. The work is mainly in **how a view is stored and how the mouse changes it**.

---

## Rules for Claude Code

- Survey first; follow the code where names differ, and say so in the commit message. No line numbers.
- One phase = one or more commits with `python -m pytest` passing.
- **Old projects play exactly as before.** A view without the new key means today's turntable view. `test_golden_plan.py`, `test_golden_frames.py`, `test_golden_motion.py` must pass unchanged.
- One user action (a drag, a key press, a click on the view cube) = one undo step.
- VTK and Qt only on the main thread. Plain words in labels, tooltips (`help_texts.py`) and the change log, in the existing style.
- No code copied from other programs. Behaviour may follow common 3D viewers (a trackball, a view cube), with labels in plain words.
- Update CLAUDE.md (if present on this machine) and `docs/dev/camera-and-transforms.md` yourself.

---

## Phase 0: confirm the cause, ask three questions

1. **Tests that show the problem** (`tests/test_free_view.py`, marked expected-to-fail until later phases):
   - dragging down a long way stops at 85° (no view from below);
   - no drag gives a roll;
   - a zoom towards the mouse over the slice moves the rotation centre onto slice `k`;
   - a double-click on the slice moves the centre there.
2. **Ask the user** in one message, and write the answers to `docs/dev/free-rotation-answers.md`. Use the default where there's no answer.
   1. Should the left drag turn **freely, like a ball** (the default for new projects), with the old **upright** turning (the tomogram's Z stays up) as a choice in View? *Default: yes, free.*
   2. What should the view turn around: **the middle of what is shown** (the clip box), a **point you set** (double-click a structure), or the **middle of the picture**? *Default: the middle of what is shown, and a double-click on a structure sets a point that stays until reset.*
   3. Do you want a small **view cube** in a corner of the picture (click a face to look from that side, drag it to turn)? *Default: yes, in the preview only, never in the movie.*

---

## Phase 1: store a full orientation in a view

1. New module `tomoreveal/orient.py` with small, tested helpers that use unit quaternions `[w, x, y, z]` (no new dependency):
   - `from_tilt_az(fr, tilt, az)`: exactly the orientation that `Framer.axes` gives today;
   - `axes(q)` → (direction centre→camera, up);
   - `turn(q, axis, degrees)`: about the screen's or the volume's axes;
   - `slerp(a, b, u)`: the short way;
   - `to_tilt_az(fr, q)`: the nearest turntable view, for showing numbers;
   - `angles_xyz(q)` / `from_angles_xyz(...)`: turns about the volume's X, Y and Z, for typing.
2. A view may now hold **`rot`** (the quaternion). Missing `rot` means today's `tilt`/`az` view, so old projects are unchanged. When `rot` is set, `tilt` and `az` are still written (from `to_tilt_az`) so older readers and the browser version keep working roughly.
3. **Poses:** in `storyboard.build_plan` → `ov(...)`, and wherever a view becomes a pose (`view_framing`, the "View from here" and own views of slides, holds and overviews, close-up start angles), use `orient.axes(rot)` with `Framer.fit_dir` and produce a **free pose** (`pos`, `up`) when `rot` is present. Keep producing the tilt/az pose when it's absent.
4. **Turns in the movie on top of a free view:** a rock or spin (`axis_turn_poses`, and the 3.7 moves if present) starts from the free orientation: around Z/X/Y of the volume, or around the screen's up line, as chosen. Add the option **Keep the tomogram upright while it turns** for Z spins, so a tilted, rolled view can still spin around the tomogram's own Z axis.
5. **Transitions:** check that `transitions.lerp_camera` blends two free views the short way and never flips. Add a test: from a view seen from below to a top view, the picture turns at most a few degrees per frame.
6. **Tests:**
   - `from_tilt_az` → pose is identical to today's pose for a grid of tilt/az values;
   - an old project gives the same frames;
   - a view with `rot` round-trips through save and load.

---

## Phase 2: turning with the mouse like a ball

1. **Free turning** (`Navigator` and `gui.on_drag`): a virtual trackball.
   - A drag turns the scene around the **screen's** axes through the rotation centre. Horizontal movement turns around the screen's up-down line, vertical movement around its side-to-side line. Speed is about 0.4° per pixel, as now.
   - A drag that starts **near the edge** of the picture (outside about 80% of its height, centred) **rolls** it around the viewing direction. A faint ring shows this zone while the left button is held.
   - The turn is applied on top of the orientation at the start of the drag, so a long drag never drifts or flips, and the view can go anywhere: below, upside down, rolled. There are no clamps.
2. **Keys while dragging** (the existing pan with Shift and the right button stays as it is):
   - hold **X**, **Y** or **Z**: turn only around that axis of the tomogram;
   - hold **Ctrl**: snap to steps of 15°;
   - hold **R**: roll only.
3. **Keyboard** (extends the existing keys):
   - **Shift+arrows** turn 15° around the screen's axes (free, no 85° stop);
   - **Ctrl+Shift+←/→** roll by 15°;
   - **1 / 3 / 7** front, side and top; **Ctrl+1 / 3 / 7** back, other side, bottom;
   - **5** turns the view half way round (back to front);
   - **Home** returns to the main view.
4. **Upright turning stays available:** View ▸ **Turning: free (like a ball) / upright (the tomogram's Z stays up)**. Upright behaves like 3.7.1, but without the 85° stop and with views from below allowed. The setting is stored in the project (`spec["view_mode"]`); new projects use the user's answer to question 1, and old projects use upright.
5. **Straighten:** View ▸ **Straighten** (and in the right-click menu) turns the view to the nearest one with the tomogram's Z pointing up, down or along the screen, without changing which way you look by more than needed. This puts things right after free turning.
6. **Smooth:** while dragging, the preview draws at the quick size as now. On release, the full frame. The glide of keys and menu views uses `orient.slerp`.
7. **Tests:**
   - a drag of N px then −N px returns to the start orientation;
   - a long vertical drag passes the side view and reaches the bottom view;
   - an edge drag rolls without changing the viewing direction;
   - X/Y/Z-constrained drags change only that rotation;
   - each drag is one undo step.

---

## Phase 3: a clear rotation centre that doesn't wander

1. Separate the **rotation centre** (`view["pivot"]`, voxels) from **where the camera looks** (`pan`). A drag turns the camera around the pivot; panning moves both the camera and the look-at point but not the pivot, unless the user chooses "centre of the picture" (below).
2. **Choice** (View ▸ **Turn around**, and in the right-click menu, per the user's answer to question 2):
   - **the middle of what is shown** (default): the middle of the clip box, or of the whole tomogram; updated when the clip box changes;
   - **a point I set:** double-click a **structure**, or right-click ▸ **Turn around here**. It stays until **Reset the centre** (key **C**);
   - **the middle of the picture:** the point in the centre of the picture at the depth of what is there. The centre then follows panning.
3. **The slice no longer captures the centre.** Double-click and Turn around here pick **structures only**. Picking the slice needs Alt+double-click, and then the point is moved to the middle of the kept volume's height unless the user holds Alt. **Zoom towards the mouse** moves the camera towards the point under the mouse but **does not move the pivot**.
4. **Show it:** while dragging, the existing rotation-centre marker (`Navigator.marker`) is drawn at the pivot, plus a thin line along the current axis when X/Y/Z is held. It's never drawn in the movie.
5. **One zoom range** for the wheel, keys and slider (keep 0.3–8 unless tests show a reason otherwise).
6. **Tests:**
   - zoom towards the mouse over the slice leaves the pivot unchanged;
   - a double-click on the slice leaves it unchanged; a double-click on a structure moves it there;
   - Reset the centre returns to the middle of what is shown;
   - with "middle of the picture", panning moves the pivot.

---

## Phase 4: the box feel

1. **View cube** (if the user said yes):
   - A small cube in a corner of the **preview only** (never in the movie or the layer movies), with faces labelled **Top, Bottom, Front, Back, Left, Right**. They follow the tomogram's axes: Top = looking down Z, as the 1/3/7 keys do.
   - It turns with the view.
   - **Click** a face, edge or corner to glide to that view (26 views).
   - **Drag** the cube to turn freely, as in Phase 2.
   - Small **↺ ↻** buttons beside it roll by 90°, and **◀ ▶ ▲ ▼** turn by 90° around the screen's axes.
   - It sits in a corner that the legend and the orientation marker don't use, and it can be hidden with View ▸ **View cube**.
   - Draw it with Qt over the preview, like the other preview-only items (`paint_marker`, `paint_axis`); work out its orientation from the same camera as the picture (`camera.frame_axes`).
2. **Outline of the tomogram while turning:** a thin box around the tomogram (or the clip box) appears while you drag and fades out half a second after you let go, so you can see which way the volume lies. It's optional (View ▸ **Show the box while turning**) and never in the movie, unless the user ticks **Show the tomogram's box** in Labels, which already-existing movie options may offer.
3. **Type the angles:** where the view's Tilt and Turn sliders are (main view and parts with their own view), add **Turn around X / Y / Z** number boxes (degrees, about the tomogram's axes, applied in that order) and **Roll**. For a turntable view they show its tilt and az. Typing changes the view live, and Esc cancels, as other number boxes do.

---

## Phase 5: everything that uses a view

Go through every place that takes "the current view" and make it keep the full orientation:
- **Use this view for the selected part** (`Navigator.use_view`);
- **+ Add part ▸ View from here** and **One slice, zoomed in**;
- parts with their **own view** and **locked views** (a locked view keeps its `rot`);
- **close-up start angles**;
- **camera path points** added from the view;
- **Undo view change**;
- the **Fit** / **Fit the clip box** commands (keep the orientation and only refit the distance);
- **flip the volume** (`storyboard.flip_spec` must flip `rot` and `pivot` consistently, so a flipped project looks the same as a mirror image);
- **Size: half / quarter** (`bin_spec` scales `pivot`);
- **export and import of parts**, if present.

Each gets a test: free view in → same free view out.

---

## Phase 6: check by eye and by numbers

1. On the demo data, record a short screen capture: turn the tomogram upside down, roll it, look from below, set a centre on a structure, zoom towards the mouse over the slice, and confirm the centre stays.
2. Make a movie with an overview whose view is seen from below and rolled, followed by a close-up and a spin. Check:
   - the preview and the movie agree;
   - arrows stay pinned;
   - the scale bar stays right;
   - transitions turn smoothly (test: no more than 3° per frame at 30 fps in a 1 s flight between opposite views).
3. Run the whole test suite on software rendering (OSMesa) as CI does.

---

## Phase 7: documentation and release

- README, under moving around in the preview:
  - free turning, rolling, the keys, the view cube, the rotation centre and Straighten;
  - one picture from the demo data.
- `help_texts.py`: tooltips for every new control. Update the **?** keys list in the preview.
- `CHANGELOG.md`: start with **What older projects notice**: nothing in their movies; in the window they turn upright as before until View ▸ Turning is set to free.
- `docs/dev/camera-and-transforms.md`: add `rot` and `pivot` to the pose and view tables, and the new conversions.
- Version as the user chose (3.7.2 or 3.8.0) in `common.py`, the README line and the change log.

---

## Checklist for the user

- [ ] Drag down past the side: the tomogram turns over and you see it from below.
- [ ] Drag near the edge of the picture: the picture rolls.
- [ ] Hold X and drag: it turns only around the tomogram's X axis.
- [ ] Zoom with the wheel over the slice, then turn: it still turns around the middle, not around a point on the bottom slice.
- [ ] Double-click a structure, then turn: it turns around that structure. Press C: back to the middle.
- [ ] Click "Bottom" on the view cube, then use the roll buttons.
- [ ] View ▸ Straighten after a messy turn: Z is upright again.
- [ ] Make a movie from a free view: it matches the preview, and arrows stay on their structures.
- [ ] Open an old project: its movie is unchanged.
