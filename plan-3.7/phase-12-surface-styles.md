# Phase 12: surface and mesh styles, colour by measurement (R6, R32)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.10.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the Style menu in the Structures panel; stills of mesh, mesh over surface and square mesh; colour by distance and by size with the colour key.

The user chose "no mesh" on 18 Nov 2026 and now asks for it, so add it. Per structure (Structures panel ▸ ⚙ ▸ Style) and per part:

1. **Mesh:** the surface's triangle edges only (wireframe), line width and colour.
2. **Mesh over surface:** a see-through surface with its mesh on top.
3. **Square mesh:** lines where the surface crosses evenly spaced planes along X, Y and Z (`vtkCutter` with a spacing in voxels or nm). This gives a clean grid look instead of triangles.
4. **Dots** (exists), **see-through** (exists), **glossy** (exists).
5. **Colour by (R6, R32):**
   - its own colour (as now);
   - height (Z);
   - distance to another structure (for example a membrane coloured where proteins touch it, within N nm);
   - curvature;
   - **a measurement of each object** (R32): size (volume, or diameter for vesicles). TomoReveal already finds separate objects; each object gets one colour from its value. Particle class and score come later, with particle lists (14, Stretch).

   Each uses a colour-blind-safe ramp by default, with a **colour key** overlay (a colour bar with the measurement's name and units, for example "vesicle diameter (nm)"). The measurement used is stated in the key and in the methods paragraph (Phase 8).
6. Styles go into presets (`gui_presets`) and per-part looks (`PART_LOOK`). Every style setting enters the frame key (4.4).
7. **Tests:** each style renders with software rendering; the outline and shadow rules still apply (mesh styles draw without baked shadows); colour by size gives the biggest object the top colour of the ramp.

**User check:** mesh and square-mesh styles; colour a membrane by distance to a protein; colour vesicles by size with a colour key.

---

[← Phase 11](phase-11-object-turns.md) · [Index](../PLAN-3.7.md) · [Phase 13 →](phase-13-arrows-and-text.md)
