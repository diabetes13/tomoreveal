# Phase 18: 3D model export (R31)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.12.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the GLB export dialog with its detail levels.

1. File ▸ Export ▸ **3D model (GLB)**: the scene as shown in the current part: structures, their colours and styles, models, cuts as clipped surfaces, the slice as a textured plane. Arrows and text are left out (the dialog says so). Use the glTF export that comes with VTK/PyVista (check it in the survey; no new packages).
2. Reduce triangles first, with a choice of detail level, in the background with a progress bar. In a test, 6.0 M → 0.3 M triangles took 57–88 s; GLB 9.6 MB.
3. **Stretch:** **Web page (HTML)** export (HTML 7.6 MB in the same test). It needs extra packages (trame-pyvista, trame-vtk, nest_asyncio2) as an optional install, with a clear message if they're missing.
4. **Risk:** reducing triangles loses fine detail; journals differ on 3D supplements.
5. **Done when:** an exported GLB opens in a viewer with the same colours as in the app (the user's check).

---

**Then: release 3.12.0.** Do the [Release step](release-step.md) and go through the 3.12.0 checklist at the end of that file.

[← Phase 17](phase-17-command-line-cluster.md) · [Index](../PLAN-3.7.md) · [Stretch items and later ideas →](stretch-and-later.md)
