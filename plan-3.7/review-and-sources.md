# What the review changed, and sources

*Part of [PLAN-3.7](../PLAN-3.7.md), the index.*

## What the review changed

The combined plan was checked three ways on 5 Dec 2026: against the code, against the three source documents, and for assumptions that would make steps much larger than they look. The main changes:

- **Releases:** one 3.7.0 at the very end became six smaller releases, the first right after the bug fixes and the smoother window.
- **Hand-offs:** Claude Code can't see the window, the user's data, Windows, macOS, graphics cards or Spartan, so every phase ends with pictures and a User check for the user.
- **Stretch items:** large one-line items (keyboard flying, any-angle reveals, insets, labels on structures, download by ID, particle lists, copy/paste between windows, the web page, volume rendering and others) are marked Stretch, not dropped.
- **Cuts:** every actor already uses all 6 clipping planes, and planes can't "keep the outside", so cuts now merge planes, draw wedges as two actors, and use CPU clipping for the rest.
- **Caches:** `state_key` only describes what moves, so the keys for kept frames (4.4) and movie pieces (16) now include every setting a frame reads, with a test that walks all settings.
- **Corrected facts:**
  - the R24 lead (which caches are really unguarded; the window makes movies through `MovieJob`);
  - R10 (also the "rest" mesh and project loading);
  - the outline copy (200,000 triangles, not 1.25 M);
  - `PartsPanel.set`;
  - `Renderer._clipped`;
  - the inward-wound surfaces;
  - the existing preview timer.
- **Name clashes avoided:** arrow style names, the per-part legend place, the slice axis key, and shortcuts (`S`, `Delete`, `Ctrl+Shift+S`).
- **New rules:**
  - safe saving for older versions (a `requires` list of new features, refused by versions that don't know them);
  - wiring new positions into flip and size changes;
  - one picture-comparison helper;
  - locking checked where edits are recorded.
- **Order:** the methods paragraph moved early, so later phases add their sentences; the per-part flat-sheet choice moved after Phase 3; the "how it goes" choices moved after cuts and object turns.

A fourth check (a code review of the plan's changes) then fixed ten more points:
- a damaged MRC file must still give a clear message (2.1);
- flat-sheet pieces must be closed for cut caps (1.2);
- undoing a lock must unlock (6.5);
- slide numbers along X or Y must follow flips and sizes, and the slice crop must go through `merge_settings` (10.2, 10.5);
- the wedge only fits on the GPU when the planes allow (10.1);
- the full 3.6.2 font search order, including matplotlib's font (13.2);
- `handoff/` must be added to `.gitignore` (Phase 0);
- continuing a stopped movie keeps working with reuse switched off (16.1);
- piece keys leave out part ids (16.6);
- the prepare job submits the Slurm array, because the number of pieces is only known then (17.2).

## Sources

From the improvement plan; these are the "how they behave" references for the no-copied-code rule.

- [Blender manual: render output, Overwrite and Placeholders](https://docs.blender.org/manual/en/4.1/render/output/properties/output.html)
- [DaVinci Resolve render cache (CineD)](https://www.cined.com/boost-davinci-resolve-performance/)
- [napari benchmarks with airspeed velocity](https://napari.github.io/dev/developers/contributing/performance/benchmarks.html)
- [IMOD 3dmod Slicer window](https://bio3d.colorado.edu/imod/betaDoc/3dmodHelp/slicer.html)
- [ChimeraX color command](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/color.html) and [Render by Attribute](https://plato.cgl.ucsf.edu/chimerax/docs/user/tools/render.html)
- Schmid et al. (2019) [3Dscript](https://doi.org/10.1038/s41592-019-0359-1), Nature Methods
- [ParaView Python trace (Kitware)](https://www.kitware.com/new-in-paraview-python-trace-on-the-fly/)
- [Neuroglancer JSON viewer state (Allen Institute primer)](https://alleninstitute.github.io/CCF-MAP/docs/neuroglancer_primer.html)
- [MolViewSpec (Nucleic Acids Research, 2025)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12230705/)
- [PyVista export_html](https://docs.pyvista.org/api/plotting/_autosummary/pyvista.plotter.export_html)
- [napari plugin manifest](https://napari.github.io/dev/plugins/technical_references/manifest.html)
