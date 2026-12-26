# Splitting parts (PLAN-3.7 Phase 7, R18): design note

State before this phase: `edits.split_part` splits slides and holds only. It cuts the slice range (`first["to"] = k`,
`second["from"] = "current"`) and gives the first half `ease_end = "sudden"`. Each half then plays its own motion from
the start, so a close-up or a spin can't be split without changing how it moves.

## Model

A split part plays a stretch of the frames of the part it came from:

- `part["span"] = {"of": n, "from": i0, "to": i1}`: the original part had `n` main frames (u = i/(n−1), both ends
  included), and this half plays frames `i0 … i1`. A missing `span` means the whole part, so older projects are
  unchanged. Frame numbers are used instead of fractions because the frames are inclusive at both ends: fractions would
  repeat or drop the frame at the join.
- `part["split_from"]`: the id of the part it came from. The first half keeps the original id and gets no
  `split_from`. The second half gets a new id and `split_from` = the original id. Splitting a half again splits its
  span, and the new piece keeps the same `split_from`.
- A project with a `span` lists `"span"` in `requires`. TomoReveal 3.8.0 refuses it by name instead of playing each half
  as a whole part.

## How a half plays (build_plan)

- Everything is worked out over the original's whole length: `n` = `span["of"]` for the motion (rock / spin angle,
  `axis_turner`, `closeup_animation` with wiggle periods and push, steady framing, start and end easing). Then
  `emit_main` emits only frames `i0 … i1`. A half's own length (`seconds`) sets how many frames it shows: equal to
  `i1 − i0 + 1` when split, so the two halves give exactly the original frames. A half made longer or shorter plays its
  stretch slower or faster (the same u values, resampled).
- The second half (`i0 > 0`) continues the part:
  - no flight, transition or pause into it (a cut of 0 s);
  - no new tomogram fade (the fade that began in the first half carries on);
  - the depth range of the depth fade is the original part's (`split_from`), so it doesn't jump at the join;
  - the slice where the original began (slides: its from / to; close-ups: the slice under the close-up) comes from the
    first half, remembered by `split_from` while the plan is built.
- Moving cuts (`cuts.frame_cuts`, since 2026-12-26) play their stretch too (`parts.span_u`, as turning objects do). After a
  half that stops half-way the cut stays there until the next part that moves it. Cuts limited to some parts take in the new
  half (`part_copies.came_from`, shared by every way to make a part from another one); a painted cross-section's cut and
  depth are shared by its halves.
- Arrows and text: `_split_annotations` as now (copies in the second half, times shifted).
- Its flight, pause and fade are left out only when the piece before it is really the one played before it. On its own (the
  first piece deleted, or another part between) it uses its own Transition and Tomogram settings again (2026-12-24).
- A piece that ends before the motion does hands on its last picture: with its next piece deleted (a trimmed part), what
  comes next goes on from there.
- Cuts limited to the part (`only_in`) are on in both pieces (`cuts.also_in`); a cut's move plays its stretch (`span_u`).
- Motion blur takes its neighbours from the frames around it, so it is the same at the join.
- `split_part` no longer sets `ease_end = "sudden"`.

**Check:** for every kind of part, the frames of the movie (their `state_key`s) are the same before and after a
split. Two sample frames per part are also drawn and compared.

## What can be split

Slides, holds, overviews (still, rock, spin around any axis) and close-ups (orbit, rock, wiggle, push, effects).
Camera paths and cards are a Stretch and stay as they are ("This kind of part can't be split yet").
In a transition: the playhead snaps to the nearest end of the transition, with a note ("Moved to the start of part 3:
a part can't be split during a camera flight.").

## Editing a half

- Its length changes freely (its stretch plays faster or slower), and so do its caption, tomogram setting and labels.
- A motion setting (camera movement, angle, axis, speed, zoom, tilt, wiggle, push, effect, view, target) asks first:
  "This part was split from a longer part." **Change both halves** applies it to every piece with the same
  `split_from` (and the original). **Make this a part of its own** drops `span` and `split_from` from this half,
  which then plays its whole motion from its start over its own length (as built: it does not keep the exact view
  it started on, for example a spin piece starts turning from the part's start view again; the other pieces keep
  their stretches).
- **Join with the next part** (right-click) is offered when the next part is the next piece of the same original:
  same `split_from` group, `span["to"] + 1 == next["span"]["from"]`, and nothing between them. The join gives one part
  with the joined span and the summed length (a whole span drops `span`), and its arrows and text are merged back.

## Undo, locks, flips

One undo step per split or join (as every edit). A locked half can't be split or joined (`ensure_editable`).
`span` holds frame numbers, not positions, so flips and half size don't touch it.
