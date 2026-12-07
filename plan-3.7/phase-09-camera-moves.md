# Phase 9: camera moves, rotation axes, flight paths, points (R1, R4, R5, R8, R14)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.9.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the Camera movement controls with **Axis** and **Centre** for close-ups; the points table; **+ Point from this view** and the other point buttons; the fly-through preset settings.

*Approved 2026-12-07 ("Yes, as proposed"): close-up "orbit around it" becomes Spin around Z; the points table is narrow (x, y, z, time to next, stop) with the selected point's look-at, zoom and field of view under it; defaults Turn 90°, Rock 25° / 30°, Bank 15°, Wobble 10°, 1 cycle. 9.3 follows the answer to question 3: draw on a slice first, then lift.*

## 9.1 One way to describe a turn

New module `tomoreveal/moves.py` with one function used by overviews **and** close-ups:

```
turn_poses(fr, base_pose, move, us, lo, hi) -> [pose]
move = {"kind": "turn" | "spin" | "rock" | "wobble" | "bank" | "none",
        "axis": "z" | "x" | "y" | "screen" | "screen_side" | "view" | "object" | [x, y, z],
        "turns": number of full turns (spin), "cycles": number (rock, wobble)}
```

The angle, centre, easing and steady size come from the part's **existing** keys (`angle`, `centre`, `ease_start`, `ease_end`, `steady_zoom`), with new values where needed (centre: "shown", "object", "volume" or a point). `"screen"` keeps its meaning (the screen's up-down line).

- **Turn:** turn by an angle (for example 90°) and stop.
- **Spin:** keep turning (the "roll" of molecular viewers), any number of turns.
- **Rock:** back and forth.
- **Wobble:** the axis circles slowly, like a coin settling.
- **Bank:** the picture tilts around the viewing direction (the aircraft roll), then comes back.
- **Axes:** the volume's Z (as today, the azimuth), X, Y; the screen's up-down line or side-to-side line; the viewing direction; the **object's own long axis** (from `ds.main_axis` of the close-up's target); or a custom direction (typed, or two clicks on the picture).
- **Centre:** the middle of what is shown, the object, the whole volume, or a clicked point.

Build it on `storyboard._turn` (it already rotates around any vector) and `axis_turn_poses`. Z turns keep refitting the distance per angle as now; other axes use one distance for all angles. Old keys (`motion`, `spin_axis`, `angle`) are read as a `move` when `move` is missing, so old projects play as before. **Tests:** `test_golden_motion` unchanged; each kind ends where it should (turn ends at the angle, rock and spin end where they began).

## 9.2 Close-ups turn around any axis (R1, R14)

Close-ups get the same Camera movement choices as overviews (orbit = spin around Z), with **Axis** and **Centre**. Keep "Keep zoom steady" working for every axis (fit over all angles reached, as `animations.steady_framing` does for Z). Wiggle stays as it is. **Stop** after 9.2.

## 9.3 Better points editing (R8; refine after the user's answer to question 3)

1. **Add from the view:** navigate to a nice view, then **+ Point from this view**. This is the main way to add points, like keyframes in a video editor. **Update point from this view** replaces the selected point. (Keys from the shortcut table, for example P and U if free.)
2. **Insert where you click on the path line** (between two points), not only after the selected one.
3. **Dragging:**
   - Dragging moves the point in the plane facing the camera, without jumping in depth.
   - Hold X, Y or Z while dragging to move along that axis only (only while a point is being dragged, so these keys keep their other uses).
   - Alt moves it in depth (towards or away from the camera).
4. **Select several** points (Ctrl+click, box select) to move, delete or set their speed together. Delete and Backspace delete the selected points while the picture has the keyboard focus (on the timeline they delete the part, as now).
5. **A points table** with typed x, y, z (voxels or nm), look-at, zoom, field of view, time to the next point (seconds) and "stop here". Typing changes the path live.
6. **Reverse**, **Even out speeds**, **Smooth the path** (more or less) buttons.
7. Each drag or edit is one undo step; the path is redrawn while dragging at a reduced size (the 4.1 draft) so it never lags.
8. **Stretch:** **snap** (points sit on the surface under the mouse); a 3-arrow handle on the selected point; hovering a point shows a small picture of the view from it.
9. **Tests:** inserting on a segment gives the right index; axis-constrained drags change one coordinate only; the table round-trips.

**Stop** after 9.3.

## 9.4 Flying the camera (R4)

1. **Fly-through** preset for paths: a straight or curved flight from outside into the volume, through a gap between structures. Option **Fade structures that the camera passes through** (their opacity follows their distance to the camera, using the 1.4 fades).
2. Flights are ordinary camera paths, so their points are edited as in 9.3.
3. **Stretch (after 4.7):** **Fly mode** in the preview: W/A/S/D or the arrow keys move, Q/E down and up, the mouse looks around while the right button is held, the wheel sets the speed, Shift moves faster, Esc leaves; Fly mode takes the keyboard while it is on. **● Record** stores the camera 30 times a second and turns it into a camera path part (type `path`, source kind `"flight"`), smoothed with the existing steadiness (`paths.steady_rail`, `gaussian_in_time`) so hand shake disappears.

## 9.5 Rotation axis everywhere (R14)

The overview, close-up and object turns (11.1) use the same Axis and Centre controls from 9.1, with **View ▸ Show rotation axis** (3.6) drawing whichever axis the selected part uses. Models (14) use them when they are built.

**User check:** a close-up spinning around X; a 90° turn around Y that stops; a rock and a bank; a fly-through; adding a point from the view and dragging it along Z only; typing a point's position.

---

[← Phase 8](phase-08-methods-paragraph.md) · [Index](../PLAN-3.7.md) · [Phase 10 →](phase-10-cuts-and-reveals.md)
