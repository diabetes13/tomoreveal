# Phase 11: turning and cutting single objects (R1, R2, R20)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.9.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the **Move an object** settings; stills of an object turned in place and a cut piece; the *how it goes* choices (fade, shrink, sink, pop) with one still each.

1. **Object turn** (a part setting in close-ups, overviews and holds: **Move an object**): one or more structures or objects (picked as for close-ups) turn while everything else stays still. Use the 9.1 move kinds and axes; the centre is the object's centre by default. Implement with the actor's user transform (`vtkActor.SetUserMatrix`) for the structure or the object's own actor (`_comp_actor`). The object is drawn without its place in the structure's surface (the "rest" mesh of `_fx_mesh`, fixed for flat sheets in 1.2), so it isn't seen twice.
   - Baked soft shadows assume still surfaces. While an object turns, draw it without baked shadows and keep the still scene's shadows as they are; show the user (Stop) before trying anything costlier.
2. **Cut and turn (R2):** an object can be cut by a box or plane **attached to the object**, so the cut piece turns with its cut face showing. Use CPU clipping (`Renderer._clipped`), cached per (object, cut), made in the background (3.2), with the caps of 10.4.
3. **Arrows pinned to a turning object** follow it: transform the anchor by the same matrix each frame.
4. **How structures come and go (R20)** (per part, under the eye's settings and close-up "Other structures"): **fade** (default, 1.4), **shrink / grow** (scale towards the object's centre, with the user transform of 11.1), **sink into the slice** (a plane cut on that structure only, with the per-actor planes of 10.1), **pop** (as before, for people who want it).
5. **Stretch:** **lift out** (the object rises out of the tomogram, turns, and optionally goes back, with an optional shadow on the slice below it); **explode** (several structures move apart from the centre and back).
6. **Tests:** the poses of the rest of the scene are unchanged during an object turn; anchors follow; the cut is closed; each come-and-go style ends fully shown or fully gone.

**User check:** turn one object in place while the rest stays still; cut it and turn the cut piece; try shrink and sink.

---

**Then: release 3.9.0.** Do the [Release step](release-step.md) and go through the 3.9.0 checklist at the end of that file.

[← Phase 10](phase-10-cuts-and-reveals.md) · [Index](../PLAN-3.7.md) · [Phase 12 →](phase-12-surface-styles.md)
