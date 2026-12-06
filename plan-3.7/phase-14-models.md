# Phase 14: atomic models and density maps (R7)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.11.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the open-model dialog, the placing steps (click, place on the surface, typed position), the model's settings, and a still of a model on a membrane.

The core opens files you have; download by ID and particle lists are Stretch (question 10). Write a short design note first (`docs/dev/models.md`) and show it to the user (Stop): how a model fits into code that assumes a structure is a label class.

1. **What can be opened:**
   - **Density maps:** `.mrc`, `.map`, `.ccp4` and `.map.gz` (mrcfile reads them; use the copy-free reading of 2.1). Maps larger than about 1 GB: warn and offer half size.
   - **Atomic models:** `.pdb`, `.cif` / `.mmcif`, read with **gemmi** (conda-forge, MPL-2.0; add it now to `environment.yml`, `pyproject.toml`, the installers and the README).
   - **Meshes:** `.obj`, `.stl`, `.ply`, `.vtk` (PyVista reads them), for example surfaces saved from ChimeraX.
   - These are added as **models**, never as tomograms or segmentations.
2. **Size, place and hand:** models are in Å; the tomogram has a voxel size (`overlays.voxel_size`, Å). Scale = model Å ÷ tomogram Å per voxel, also after Size: half/quarter. If the voxel size is unknown, ask for it (as for scale bars). **A model follows the tomogram's flip** (Flip mirrors the tomogram; a model that doesn't follow it becomes a mirror-image protein): test with a chiral model whose hand is known. Place a model by:
   - clicking a spot on a structure;
   - **Place on the surface:** the model's chosen axis follows the surface normal at that spot, for example a complex standing on a membrane;
   - typing position (voxels or nm) and rotation (X, Y, Z degrees).
3. **How it looks:**
   - **Atomic models:**
     - **molecular surface** (the default): Gaussian density of the atoms at a chosen resolution (for example 8 Å), computed with NumPy/SciPy on a grid in the background and drawn as a surface;
     - **backbone tube**: a smooth tube through the Cα atoms of each chain;
     - **atoms as balls**: with a limit, and a warning above about 200,000 atoms.
     - Colour by chain or one colour.
   - **Maps:** surface at a contour level (a slider, starting from a level that encloses a sensible volume) and the same smoothing as structures.
   - All surface styles of Phase 12 apply.
4. **In the movie:** a model behaves like a structure, with keys `model:<id>`: a legend row, an eye per part, the 1.4 fades, a close-up target, an arrow anchor, a cut target, an object to turn (Phase 11) with the Axis and Centre controls of 9.1. Shadows, framing, objects and close-ups work from voxels today, so **voxelise the model's surface into a cropped label mask** (with its offset in the tomogram) and let the existing code use it; list in the design note any place where that doesn't work.
5. **Project file:** `spec["models"]`: path plus relpath, size and fingerprint (as data files), never the model data. Models are found again like data files when a project moves. Wire into `flip_spec`, `bin_spec` and `merge_settings`. A project that uses it lists `"models"` in `requires` (see the rules). The methods paragraph names the model file.
6. **Stretch:**
   - **Download by ID:** File ▸ **Get a structure by ID…**: a PDB ID or an EMDB ID. Show the address and ask before connecting the first time. HTTPS with a timeout, cached in TomoReveal's folder (`models/`). Check the current download addresses of RCSB and EMDB when building it; test the download code only with a fake server. Store the source and ID in the project; add the credit line ("PDB 7K00", "EMD-1234") to the model's legend text; start a map's contour at the level stored with the EMDB entry.
   - **Particle lists:** place copies from CSV `x, y, z[, rot, tilt, psi]` (voxels or Å) and RELION `.star` (`rlnCoordinateX/Y/Z`, `rlnAngleRot/Tilt/Psi`). Conventions differ (RELION 3 and 5 coordinates, Dynamo's ZXZ angles, Warp; binning and flips), so support one program first, the one the user names, and test it against one known orientation from the user. Copies share one surface. Particle class and score feed "colour by a measurement" (Phase 12).
   - A 3-axis drag handle to place models.
7. **Tests:** Å → voxel scaling; a map's surface lands where its origin says; a small test PDB (written by the test, not downloaded) gives a surface; a flipped project mirrors the model's place, not its hand.

**User check:** open a PDB file and an EMDB map you have, place it on a membrane, give it a legend row; check its hand is right in a flipped tomogram.

---

[← Phase 13](phase-13-arrows-and-text.md) · [Index](../PLAN-3.7.md) · [Phase 15 →](phase-15-export-import-parts.md)
