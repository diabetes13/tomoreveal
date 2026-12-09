# Models in TomoReveal (PLAN-3.7 Phase 14, R7): design note

Status: built in Phase 14 (2026-12-09) as proposed; the user's answers: gemmi added, drawn from its own surface, one colour by default, placing by a click on a surface. Files only: no download by ID, no particle lists, no hand test
yet (answers to question 10, `docs/dev/plan-3.7-answers.md`).

## What a model is

A file the user already has, opened in the Data step as a **model** (never as the tomogram or a segmentation):

| Kind | Files | Read with | Drawn as |
|---|---|---|---|
| Atomic model | `.pdb`, `.cif`, `.mmcif` | gemmi (new dependency, conda-forge, MPL-2.0) | molecular surface (Gaussian density at a resolution, 8 Å by default), backbone tube (Cα of each chain), or atoms as balls (warning above about 200,000 atoms) |
| Density map | `.mrc`, `.map`, `.ccp4`, `.map.gz` | mrcfile (read-only, no copy) | surface at a contour level (slider), the structures' smoothing |
| Mesh | `.obj`, `.stl`, `.ply`, `.vtk` | PyVista | the mesh as it is (for example a surface saved from ChimeraX) |

Model coordinates are in Å. The tomogram's voxel size (`overlays.voxel_size`) turns them into voxels: scale = 1 ÷ (Å
per voxel), also after Open smaller (half / quarter). With an unknown voxel size TomoReveal asks for it first (as
the scale bar does).

## How it fits code that assumes a structure is a label class

Everything downstream (legend, eyes, fades, close-ups, arrows, cuts, object turns, framing, shadows, picking) works
on structure ids `k` with `ds.classes[k]`, `ds.bbox[k]`, `ds.mask(k, sl)` and `ds.meshes[k]`. A model becomes one
more structure, with two things kept apart:

1. **What is drawn:** the model's own fine surface (made at its own resolution, about 2 Å per grid step for atoms),
   placed in tomogram voxel coordinates (scale, rotation, position, flip). It is **not** made from voxels: at 10–20 Å
   per voxel a protein's surface would come out as a few blocks.
2. **What the rest of the code reads:** a **voxel mask** of that surface (filled, on the tomogram's grid), kept
   **cropped** with its offset, so a 100 Å complex in a 4 GB tomogram costs a few kB. `mask(k, sl)` reads it through the
   offset; `bbox[k]` is the crop's place in the grid. Framing, objects (`components`), baked shadows, the colour-by
   measurements of Phase 12 and the voxel parts of picking use it unchanged.

Keys: the source is `model:<id>` (id = 8 hex characters), the structure `model:<id>#1`, so `<source>#<label>`
parsing, `spec["classes"][key]`, `spec["order"]`, eyes per part and saved looks work as for structures. In
`Dataset.set_segmentation`, model sources come after the label and score sources (kind `"model"`, with `mesh`,
`mask`, `offset`); `_labels` gets a `(mask, 1, offset)` form read by `mask()`.

## Places where the voxel mask is not enough (to handle in the phase)

- `make_surface` / `_surface_of` / the surface disk cache / soften levels / flat sheets: a model's surface is its
  own; Smoother surface and Flat sheet are not offered for models (the map's contour has its own smoothing).
- `comp_mesh` (one object of a structure): a model is one object (or one per chain, later); its piece is its surface.
- Cuts on the GPU (the six planes) work on any surface; CPU cuts (`_cpu_cut`) too.
- Detail (half), Remove specks, Threshold rows: hidden for models.
- `matching.py`, `Studio.flip` / `bin`: the model's place is moved with the tomogram (a flip mirrors its **place**
  and **orientation** in the grid but never turns a protein into its mirror image: the model is turned, not
  mirrored; a test with a made-up chiral model checks this, the user's hand test comes later).
- Methods paragraph: names the model file and how it was drawn ("PDB file x.cif drawn as a molecular surface at
  8 Å resolution, placed by hand").

## Placing

- **Click a spot** in the preview: the model's middle goes there.
- **Place on the surface:** click a spot on a structure; the model's chosen axis (Z by default; X, Y or one of its
  chains' long axis) points along that surface's outward normal (from the structure's surface normals around the
  spot, averaged over about 3 voxels), and its base touches the surface.
- **Typed:** position (voxels or nm) and rotation about X, Y, Z (degrees), and a turn about its own axis.
- Each placement is one Undo step.

## Project file

`spec["models"] = [{id, name, path, relpath, size, fingerprint, kind, look {surface/tube/balls, resolution,
contour, colour by chain}, place {centre (voxels), rotation (quaternion), on {structure, point, axis}}}]`: never the
model data. Found again like data files (`project.resolve_sources` / `locate`) when a project moves. `flip_spec`,
`bin_spec`, `merge_settings` move the place. Feature `models` in `requires`.

## Not now

Download by ID (PDB / EMDB), particle lists (RELION `.star`, CSV), copies sharing one surface, a 3-axis drag
handle, the user's hand test. They stay in the plan's Stretch list.

## As built

- `models.py` (no Qt): `read` (cached), `field`, `drawn`, `placed` (winding matched to `volumes.surface` by the signed
  volume of a small sphere, `ref_winding`), `voxel_mask` (samples the field at the grid's voxel centres),
  `stand_on` / `put_at` / `normal_at`, `flip_place` (M R M), `bin_place`.
- `Studio.set_models(models, vox)` → `_model_parts` (each model's source made again only when its settings, the grid or
  the voxel size change; `model_notes` say why one is not shown) → `Dataset.set_segmentation` sources of kind
  `"model"` → `_models[k] = (crop, offset, mesh)`; `mask` / `make_surface` / `comp_mesh` / `surface_ready` read them.
- Chain colours: point array `model_rgb` on the placed mesh, used by `render_styles._colour_by` like colour-by colours.
- Project: `model_files` → source entries of kind `"model"` (`EXTRA_KINDS`, never loaded as data), `project_spec`
  rewrites moved paths; `flip_spec`, `bin_spec`, `merge_settings` (a new grid: the place goes back to the middle).
- Window (`gui_models.py`): `ModelsBox` (`win.models_box`, Data step), `add` (`ask_file`, replaced in tests),
  `sync` (in `build_controls`, also after undo: `st.set_models` in `run_job` when spec["models"] or the voxel size
  changed), `PlaceModel` click mode, `model_rows` (the Model section instead of Surface).
