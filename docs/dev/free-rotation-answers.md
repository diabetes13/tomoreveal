# PLAN-free-rotation: the user's answers (2026-12-07)

1. **Left drag in new projects:** free, like a ball. Upright turning (the tomogram's Z stays up, no 85° stop, views from
   below allowed) is a choice in View. Old projects keep upright.
2. **What the view turns around:** the middle of what is shown (the clip box, or the whole tomogram). A double-click on a
   **structure** sets a point that stays until Reset the centre (key C). The slice never captures the centre.
3. **View cube:** yes, in the preview only, never in a movie; View ▸ View cube hides it.
4. **Version:** 3.9.0, one release together with PLAN-3.7 Phase 5 (structure order, legend places, removing structures).
   PLAN-3.7's later releases move up one number.

## Phase 0 findings (3.8.0 + PLAN-3.7 Phase 5, branch `free-rotation` from `plan-3.7-work` 1c55ea5)

`tests/test_free_view.py` (strict expected failures) confirms each point of the plan:

- A 480 px drag down from the top view ends at the side view (tilt clamped to 85° in `gui.on_drag`,
  `Navigator.apply`, the Shift+arrow keys and the Tilt slider, 0..85).
- No drag rolls: a drag at the top edge changes the viewing direction (it turns around Z) and never the roll.
- Zoom towards the mouse over the slice moved the rotation centre (= the focal point) 78 voxels towards the slice
  (z 23.5 → 13.4 after four wheel steps): `Navigator.zoom_at` moves `pan`.
- A double-click on the slice put the centre exactly on the bottom slice (z = 0): `Navigator.double` → `centre_on`
  with `picking.pick_point`, which makes the slice pickable.
- The wheel always goes through `Navigator.wheel` (zoom 0.3–8); `gui.on_wheel` (0.5–3) runs only without a navigator,
  but the Zoom slider stops at 0.5–3, so it cannot show a zoom above 3.

Names that differ from the plan: the window class is `gui.Main` (not `MainWindow`); 1 / 3 / 7, Home and F already exist
(`Navigator.key`, `look`, `home`, `fit_selected`); the right-click menu already has "Rotate around this …", which
moves `pan` like `centre_on`. `transitions.lerp_camera` and `camera_axes` exist as the plan says.
