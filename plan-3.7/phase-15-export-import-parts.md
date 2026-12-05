# Phase 15: export and import parts (R25)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.11.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the Export parts dialog and the matching step for structures, positions and look.

1. **Export parts:** select parts on the timeline (Shift/Ctrl+click), then right-click ▸ **Export parts…** writes `name.trparts` (UTF-8 JSON):

   ```
   {"format": "tomoreveal-parts", "schema": 1, "app": "<version>",
    "source": {"project": name, "data": [file entries with fingerprints], "grid": [nz, ny, nx], "voxel_A": ..., "flip": ..., "bin": ...},
    "structures": {key: {"name", "colour"}}, "parts": [...], "annotations": [... only those shown in these parts ...],
    "cuts": [... used ...], "models": [... used ...], "look": {... only if "include the look" is ticked ...}}
   ```

   Card pictures are copied next to the file (`name_files/`), as card pictures are handled in projects.
2. **Import parts:** File ▸ **Import parts…** (or drag a `.trparts` onto the timeline). The parts go after the part under the playhead, with new ids.
3. **Matching step** (a dialog, skipped when everything matches):
   - **Structures:** each structure key in the file matched to one here, by key, then name, then colour; unmatched ones can be chosen from a list or left out.
   - **Positions:** the same tomogram at another size or flip is handled with the existing `parts.flip_spec`, `parts.bin_spec` and `parts.merge_settings` (that is why every new key is wired into them). A different tomogram: **keep voxel positions / scale to the new volume / relative to the clip box**, applied to camera points, arrows, cuts, slices (slice numbers scale with the axis length) and model places.
   - **Look:** keep this project's look, or take the file's.
4. **Stretch:** **copy and paste between windows** (Ctrl+C / Ctrl+V of selected parts, with the same JSON on the clipboard as `application/x-tomoreveal-parts` plus plain text); a **video clip part** (**+ Add part ▸ Video clip…**: a finished movie file in the timeline, read with imageio-ffmpeg, scaled to the movie's size, with transitions like any part, trimmed and split but not edited inside).
5. **Tests:** export then import into the same project gives the same per-frame keys; import onto a binned or flipped copy of the data puts the arrows on the same structures; unknown keys survive a round trip.

**User check:** export two parts, import them into a new project with the same tomogram, and keep editing.

---

**Then: release 3.11.0.** Do the [Release step](release-step.md) and go through the 3.11.0 checklist at the end of that file.

[← Phase 14](phase-14-models.md) · [Index](../PLAN-3.7.md) · [Phase 16 →](phase-16-movie-cache.md)
