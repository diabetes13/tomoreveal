# Stretch items and later ideas

*Part of [PLAN-3.7](../PLAN-3.7.md), the index.*

## Stretch items (in their phases; do only when the core is accepted and the user asks)

- 4.7: the live 3D view (and, from 4.6, the NVIDIA-only speed-up)
- 5.2.4: the legend outside the picture; labels on the structures
- 7.7: splitting paths and cards; the razor tool; split all lanes
- 9.3.8: snap; the 3-arrow handle; hover pictures
- 9.4.3: keyboard flying and recording (after 4.7)
- 10.1.5: dragging cut faces
- 10.2.5: reveal along any angle
- 10.5.2: the inset
- 11.5: lift out; explode
- 14.6: download by ID; particle lists; the 3-axis handle
- 15.4: copy and paste between windows; the video clip part
- 17.2.6: the render queue
- 17.3.3: NVENC; EGL
- 18.3: web page export

## Later: ideas with no phase yet

Kept here so they aren't lost. Each needs its own plan before work starts.

| Idea | Learned from | Notes |
|---|---|---|
| Volume rendering for dense features (R34) | several 3D apps | The cropped tomogram drawn as a see-through volume (GPU ray cast) with a contrast ramp, for granules or gold. Raw tomograms look foggy; needs graphics memory; can't be tested with software rendering; volumes don't write depth, so outlines and the depth fade need work |
| A full 2D slicer at any angle | a tomography slicer | Phase 10 shows other slices in 3D only; the 2D view, segmentation fill and scale bar all assume Z slices |
| Stereo 3D or VR | several 3D apps | Low priority |
| Write the movie as plain text, turned into timeline parts and back | 3Dscript for Fiji (Schmid et al. 2019, Nature Methods, [doi:10.1038/s41592-019-0359-1](https://doi.org/10.1038/s41592-019-0359-1)) | Needs a strict, documented grammar and clear errors (example below) |
| Pictures on each timeline part | video editors | Cache them and draw them in the background; can reuse the kept frames of 4.4 |
| Shareable project bundle: project file, small derived files and a list of the large data files, with relative paths | Neuroglancer's JSON state, MolViewSpec | Builds on the `.trparts` format of Phase 15 |
| Update notice: check GitHub Releases at start-up | — | Optional, asks first, silent when offline |
| Help: a TomoReveal tag on the image.sc forum, short video tutorials, a gallery of example movies with their project files | — | Not code |
| One-step installers that don't need Conda | ChimeraX, Blender, napari | Large |
| Plugins for readers, looks and exporters (napari-style manifests) | napari | Only once the core is stable |

Example movie script (a proposal; TomoReveal doesn't read it yet):

```text
0–6 s    sweep the slices, top to bottom
6–9 s    reveal membranes and vesicles
9–15 s   orbit 180°, gentle
15–20 s  close-up on vesicles, wiggle, background blur medium
20–23 s  end card "Synaptic vesicles"
```

**Left out on purpose**
- A curve editor like a 3D app's graph editor: the easing choices already cover most moves.
- Faster start-up: the window code already imports in 0.3–0.5 s.
- More picture effects: soft shadows, outlines, depth fade, see-through membranes, background blur, vignette and saved looks are already built in.
- A voxel-size warning: TomoReveal already warns when a header says 0 or 1 Å.
- 10.4.2: solid caps (closing the cut mask, about 5 s per structure on a big segmentation, in the background); the user chose "later" on 2026-12-08 and kept the pale tint (`CAP_WHITE` 0.6).
- **Phase 12 leftovers:** line width, colour and spacing per part (a part may change only the style kind and what the
  colours show); soft shadows on mesh lines; making very large meshes (millions of triangles) in the worker instead of
  on the window's thread; colour by particle class and score (with particle lists, Phase 14).
