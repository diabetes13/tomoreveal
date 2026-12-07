# Phase 5: structure order, legend places, removing structures (R15, R16 order, R17, R21)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.8.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**First (no mock-up needed):** add the `requires` list and the refusal message described in [rules.md](rules.md) (Older versions must not play a newer project wrongly), with its test.

**User's answers to the mock-ups (2026-12-07):** reorder from the right-click menu only (no ↑ ↓ buttons in a
structure's settings); remove several by **selecting several rows first** (Ctrl- and Shift-click), not ticks in the
dialog; **Changes apply to: this part** works for **every label** (legend, slice number, scale bar, title, captions,
orientation marker), not the legend only.

**Mock-ups first (Stop):** the Structures panel's right-click menu (Move up/down/top/bottom, Sort, Remove…, the **Removed (3)** row and Bring back); the legend's order list; **Changes apply to: this part / the whole movie**; the 9-anchor menu; the removal dialog listing what used the structure.

## 5.1 One order for the structures (R17)

1. New `spec["order"]`: a list of structure keys. Missing: today's order (structure number). New keys go at the end. Wire into `merge_settings`.
2. Structures panel (a grid of widgets, so no drag-and-drop): right-click ▸ **Move up / Move down / Move to top / Move to bottom**, and a small **Sort** menu: by name, by size (voxels), by the order in the segmentation file (as now).
3. Everything that lists structures uses this order: the legend, menus, close-up lists and the "Outline these" lists. Add `parts.structure_order(spec, ds)` and use it everywhere `sorted(self.actors)` or the class number order is used for display. **Drawing order and ids don't change.**
4. One undo step per reorder.

## 5.2 Legend order and places (R15, R16)

1. **Legend order:** by default the legend follows the structures' order. Legend settings ▸ **Order: as the Structures panel / my own order**, with a small list with Move up/down buttons and tick boxes (a structure can be left out of the legend without hiding it).
2. **Per-part place (every label, user's answer):** each part can override any label's position, anchor and size (and the legend's columns). Store it in a **new** key, `part["overlay_place"][name] = {"x", "y", "anchor", "size"(, "columns")}` for name in `overlays.NAMES`; `part["overlays"]["legend"]` stays the word "default", "show" or "hide" (`overlays.part_choice`). Add a new control **Changes apply to: this part / the whole movie** next to the legend settings; on "this part", moving the legend on the preview stores the override. When the place changes between parts, the legend glides over the transition (or cuts at a cut).
3. **Quick places:** a menu with the 9 anchors.
4. **Stretch:** **outside the picture** (a left or right strip; the 3D picture is drawn narrower, which changes the framing, so the camera would jump between parts with and without the strip). **Labels on the structures** (each name next to its structure with a leader line, placed so labels don't overlap and don't jump from frame to frame; the existing callout layout moves labels per frame, so this needs its own design).
5. **Tests:** order respected; a per-part legend place draws there and only there; old projects draw as before.

## 5.3 Remove a structure completely (R21)

1. Structures panel ▸ right-click ▸ **Remove from this project…** (also several selected: Ctrl- and Shift-click select several rows first; the dialog lists the selected ones, no ticks). Unlike hiding (`classes[key]["show"]`), a removed structure goes from the panel, the legend, the menus and every part, no surface is made for it, and it does not count for shadows or framing.
2. Stored as `spec["removed"] = [keys]`; the files are never changed. A **Removed (3)** row at the bottom of the panel lists them, with **Bring back**. A project that uses it lists `"removed"` in `requires` (see the rules). Wire into `merge_settings`.
3. What used it:
   - Close-ups whose only target was removed stay in the timeline, marked "nothing to show", and are skipped, as for unloaded structures today.
   - Arrows pinned to it become pinned to their 3D spot.
   - Camera paths that follow it keep their worked-out line.
   - The removal dialog lists these before you confirm.
4. One undo step. **Tests:** removing and bringing back gives the same movie; removed structures never get a surface.

**User check:** use Move up/down to reorder structures and see the legend follow; put the legend in another place for one part only; remove a structure, then bring it back.

---

[← Phase 4](phase-04-smoother-window.md) · [Index](../PLAN-3.7.md) · [Phase 6 →](phase-06-locking.md)
