# The Release step (after Phases 4, 8, 11, 13, 15 and 18)

*Part of [PLAN-3.7](../PLAN-3.7.md), the index.*

**Prepared by Claude Code**

1. README: a section per new feature with one picture each, made from the demo data (as `docs/images` are now), not from user data or downloaded movies. For 3.7.0, a short "Faster window" section with the before and after numbers.
2. `help_texts.py`: tooltips for every new control.
3. A **draft** of the `CHANGELOG.md` entry, in the existing style, starting with **What older projects notice**. This includes every change that alters old movies (Phase 1's fixes do), so the user knows.
4. Update `docs/dev/camera-and-transforms.md` (moves, object transforms, models, cuts, slices along other axes) and `docs/dev/performance.md` where the release touched them.
5. Run the full test suite, the installer on Linux, and `tomoreveal --diagnose`.
6. **Stop.** Hand-off to the user, with the exact steps for 7–9.

**Checked by the user**

7. **Benchmarks:** run them on your own computer, the previous release and this one back to back (`asv continuous`). Timing noise is 10–30 %, so only a job more than 25 % slower needs a look; reasons go into `performance.md`.
8. Try the release on Windows (and macOS if available); re-record `tests/golden_frames_win.npz` on Windows if the golden frames changed.
9. Go through the release's manual checklist below.

If something fails, it goes back to the phase it belongs to (the progress log says which), and steps 5–9 are repeated.

**After the user says yes**

10. Version in `common.py`, README and change log (the draft becomes the entry).
11. A tag (`v3.x.0`) and the merge of the work branch into `main`, only when the user asks for it. Mark the release **done** in [progress.md](progress.md).

## Manual checklists for the user

### 3.7.0

- [ ] A movie made with the playhead in a close-up: no stray shadows in other parts.
- [ ] A flat membrane looks the same in every part and close-up; making it no longer freezes or crashes the window.
- [ ] Opening your largest session uses less memory than in 3.6.2; nothing long freezes the window.
- [ ] Turning the view in the Soft look follows the mouse; the full picture appears when you stop; scrubbing back over a stretch is instant.
- [ ] Hiding a structure in one part: its legend row closes up, and nearby shadows don't jump.

### 3.8.0

- [ ] Put structures in a new order; the legend follows. Put the legend in another place for one part only.
- [ ] Remove a structure completely, then bring it back.
- [ ] Lock a part: nothing in it can be changed. Lock a single arrow. Unlock both.
- [ ] Split a close-up and a spinning overview in the middle: the movie looks the same.
- [ ] Every movie has a settings file and a methods paragraph with no guessed values.

### 3.9.0

- [ ] A close-up spinning around X, a 90° turn around Y, a rock, a bank; a fly-through.
- [ ] Add a path point from the view; drag one along Z only; type a point's position.
- [ ] Cut only the outer membrane; a reveal along X; open a box over a part; a wedge cut-away.
- [ ] A cropped slice in a zoomed-out view; a 5-slice average.
- [ ] Turn one object in place while the rest stays still; cut it and turn the cut piece; let a structure shrink away and another sink into the slice.

### 3.10.0

- [ ] Mesh and square-mesh styles; colour a membrane by distance to a protein; colour vesicles by size with a colour key.
- [ ] A filled ellipse, a block arrow; a text box in another font, bold, with an italic species name.

### 3.11.0

- [ ] Open a PDB file and an EMDB map, place it on a membrane, give it a legend row; its hand is right in a flipped tomogram.
- [ ] Export two parts, import them into a new project with the same tomogram, and keep editing.

### 3.12.0

- [ ] Change one part's look and make the movie again: only that part is made again, and the movie looks the same.
- [ ] Make a movie from the command line; on Spartan, in pieces, then joined.
- [ ] Export a GLB file and open it in a viewer.
