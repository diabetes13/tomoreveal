# Phase 10: cuts, slices and reveals (R3, R11, R22, R23, R30, R33)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.9.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the Cuts panel; the reveal along X as a still; a wedge cut-away and a box cut on one structure only (faked stills); the slice crop (hide, dim, blur); the **Slice thickness** control.

## 10.1 Cuts as objects (R22)

1. New `spec["cuts"]`: a list of cuts, each `{"id", "name", "shape": "box" | "plane" | "slab" | "wedge", "box": {"x", "y", "z"}, "plane": {"point", "normal"}, "width", "angle", "applies_to": "all" | [structure keys], "keep": "inside" | "outside", "cap": "none" | "pale" | "solid", "show_frame": bool}`. A project that uses it lists `"cuts"` in `requires` (see the rules). Wire cuts into `flip_spec`, `bin_spec` and `merge_settings`.
2. The existing clip box becomes the implicit first cut ("the whole tomogram", applies to everything including the slice), so old projects are unchanged.
3. **Cut only some structures:** for example cut the outer membrane open and keep the proteins inside whole.
4. **How cuts are drawn.** Each actor's mapper gets its own planes (not the shared `Renderer.cplanes`), built from the cuts that apply to it. Mapper planes keep what is inside all of them, and there are at most 6 per mapper.
   - **Box, plane and slab cuts that keep the inside** are merged with the clip box into one set of planes. Planes that cut nothing (a box face outside the shown volume) are dropped. The reveal plane is merged with the clip box face on its own axis, as the z− face is today.
   - **A wedge cut-away** (everything except a wedge) is the union of two half-spaces. Draw the structure as **two actors**, each with a convex set of planes (keep side A; keep side B but not A). The wedge adds 1 plane to the first actor and 2 to the second, on top of the clip box and the reveal plane. So it works on the GPU, also while the wedge opens, **only when the planes still fit in 6** (for example when the clip box is the whole volume and its planes are dropped, and there is no reveal). Otherwise use CPU clipping as below. Outlines and baked shadows must treat the two actors as one structure. Test: a wedge alone, a wedge with a clip box, and a wedge during a reveal each draw correctly.
   - **"Keep outside" a box, and anything needing more than 6 planes:** cut the surface on the CPU (`Renderer._clipped`, `vtkClipClosedSurface`), cached per cut position. For still cuts this is done once in the background; for a moving cut, positions are cached as they are first drawn, and the part settings say *"This cut is slow to preview while it moves."*
   - Silhouette and outline actors get the same planes (3.4 rule).
5. **Cuts panel** (in the Look tab or the right-side panel): add, name, tick which structures each cut applies to, show its frame in the preview, typed numbers as the clip box has. **Stretch:** drag a cut's faces on the picture.
6. **Per part:** each part chooses which cuts are on (`part["cuts"] = {"on": [ids]}`) and can animate a cut from a start to an end position (10.2.2).

**Stop** after 10.1.

## 10.2 Reveals through the segmentation, slices along other axes (R3, R33)

Refine with the user's example (question 1). Build these as part settings on slides and a new preset **+ Add part ▸ Reveal ▸ …**:

1. **Reveal along X, Y or Z:** today's slide reveal works along Z. Add `part["slice_axis"] = "x" | "y" | "z"` (a new name, so it isn't confused with rotation axes): the grey slice is then an XZ or YZ section (take `ds.tomo[:, j, :]` / `[:, :, i]` as the texture), and the cut that keeps "what lies above" follows that axis. Slice numbers in the label follow the axis ("x 120/708"). The slide's slice numbers (`from`, `to`) then count along that axis, so `parts.flip_spec` (which today flips them only when Z is flipped) and `parts.bin_spec` (which today clamps them to the Z range) must read `slice_axis`. Test: a slide along X, flipped in X and opened at half size, reveals the same region.
2. **Moving cut walls:** any cut can move from a start to an end position over the part (box walls opening or closing, a plane sweeping, a slab moving), with easing.
3. **Revealed behind the slice:** structures appear only on the far side of the moving slice (as now) **or** only up to it, so the segmentation builds up slice by slice behind the grey slice.
4. **Other views:** slices along X and Y are shown **in the 3D movie and preview only**; the 2D view stays on Z and says so. A full 2D slicer is in [stretch-and-later.md](stretch-and-later.md).
5. **Stretch (R33): reveal along any angle.** A plane at any angle sweeps through the volume. The slice is resampled on that plane (`scipy.ndimage.map_coordinates`, cached per frame position, in a worker during preview); structures are cut with CPU clipping where the planes run out. Set the angle by typing, or by dragging the plane's normal handle in the preview.

## 10.3 Reveal the inside (R23)

1. **Cut open:** **+ Add part ▸ Close-up ▸ Cut it open**: a wedge (a quarter or an eighth cut away, angle adjustable) or a plane cut applied only to the chosen structure (for example the outer membrane of a cell or an organelle). The cut opens over the part (the wedge angle grows from 0), and what is inside stays whole. Uses the two-actor wedge of 10.1.4.
2. **Peel away:** a preset that fades the outer membrane away with the 1.4 fades, leaving the inside.

## 10.4 Caps on cut faces

1. **Pale inner face** (fast, also for moving cuts). Prototype first and show the user (Stop): surfaces are wound inwards (see `render.set_opacity`), so VTK's "back faces" are the outside, and baked shadows colour each vertex directly, which overrides a colour set on the faces. Try a second, solid-coloured actor for the inner side, or a backface property after checking which side VTK treats as back.
2. **Solid cap** (still cuts): rebuild the cut mask and close it (3.5 measured about 5 s on a large segmentation, so do it in the background (3.2) and cache it; show the pale face until it is ready).

## 10.5 Zoomed-out slice, cropped (R11; refine with question 6)

1. Per part: **Slice crop**: draw a rectangle (or type it). The slice is drawn only inside it; outside it is **hidden**, **dimmed** (set opacity) or **blurred**, with an optional outline in any colour. The camera stays where it is. Store `part["slice_crop"] = {"x": [a, b], "y": [a, b], "outside": "hide" | "dim" | "blur", "dim": 0.3, "outline": colour or None}`. Wire into `flip_spec`, `bin_spec` and `merge_settings` (which resets positions tied to the grid when the grid changes).
2. **Stretch:** an **inset**: a zoomed-in picture of the crop in a corner box with lines to the crop (a second render of every frame, composited like the layer movies).

## 10.6 Slice thickness (slice averaging, R30)

1. A **Slice thickness** setting (1, 3, 5, 7… slices; default 1 = as now) that shows the mean of the neighbouring slices, along the slice's own axis (10.2).
2. It works in the 2D view, the preview and movies. Per movie, with a per-part override.
3. Stored in the project and the settings file, and written in the methods paragraph ("slices were averaged over 5 slices, 8.8 nm").
4. A tooltip warns that it blurs detail along the slice's axis, and that figure legends should state the thickness.
5. Numbers from a test: averaging 5 slices of a 1440 × 1024 tomogram took 32 ms (one slice: 13 ms) and cut noise 2.24-fold. Cache averaged slices like the other slice textures.
6. **Tests:** an averaged slice matches `numpy.mean` over the same slices; thickness 1 gives the same pixels as 3.6.2.

**User check:** cut only the membrane and keep the proteins; a reveal along X; a box that opens over a part; a wedge cut that opens; a cropped slice in a zoomed-out view; a 5-slice average in the 2D view and in a movie.

---

[← Phase 9](phase-09-camera-moves.md) · [Index](../PLAN-3.7.md) · [Phase 11 →](phase-11-object-turns.md)
