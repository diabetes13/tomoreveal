# Phase 17: movies from the command line and on a cluster; faster final render (R28, R43, 1–2 weeks)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.12.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

**Mock-ups first (Stop):** the command-line help text and an example run's output, before writing the code.

## 17.1 Command line

1. Move what the window does before a movie into a module without the window: score thresholds (`gui.thresholds_wanted` / `set_thresholds`), surface settings including flat sheets (`gui._wanted_params`, `swap_surfaces`). The window then calls the new module.
2. Add `tomoreveal render project.tomoreveal` to `cli.py` (and to the list of first words in `cli.main`). It loads the project, runs `build_plan` and renders without opening a window, writing the settings file and the methods paragraph (Phase 8).
3. **Test:** a project rendered from the command line equals the same project rendered by the window (raw frames).

## 17.2 Split across processes, on Spartan

1. `tomoreveal render project --prepare` builds every surface into the shared surface cache and writes the number of pieces N to a file next to the output (and prints it). Run it once before the array, so the array's tasks don't all build surfaces at the same time.
2. `--piece N` renders one piece (from the pieces of Phase 16). Pieces count **from 0**. In a Slurm job array submitted with `--array=0-(N−1)`, `N` is `$SLURM_ARRAY_TASK_ID`, so no claim files are needed. A piece number out of range stops with a clear message.
3. `--join` joins the finished pieces into the movie, and says which pieces are missing if any are.
4. Write an example Slurm script (`docs/examples/spartan_render.slurm`). The array's size must be fixed when it is submitted, but N is only known after `--prepare`, so the **prepare job itself submits** the job array (`sbatch --array=0-(N−1)`) and then the join job with a dependency on the array. Set `LP_NUM_THREADS` (software rendering threads) to `$SLURM_CPUS_PER_TASK`. Each task needs memory for the whole tomogram: say so in the script, with the number from `--prepare`. Software rendering (OSMesa) by default.
5. **Done when:** a project rendered in 4 pieces by 4 processes on one machine matches a single render (raw frames). Running it on Spartan is the user's check.
6. **Stretch:** a **render queue** (Movie ▸ **Add to render queue** writes to a queue file that `tomoreveal render --queue` works through, for example a talk version and a short version overnight).

## 17.3 Faster final render (R43)

Measure each one first; keep only those that help.

1. **Draw and encode at once:** encode in the FFmpeg process or a worker thread while the main thread draws the next frame.
2. **Faster surfaces:** VTK's Flying Edges (`vtkFlyingEdges3D`) and multi-threaded filters for building surfaces, if they give the same surfaces (compare meshes; if they don't, offer it as an option and bump `surface_cache.VERSION`).
3. **Stretch (needs hardware Claude Code doesn't have; the user tests):** GPU encoding with NVENC where the installed FFmpeg has it (the one from imageio-ffmpeg may not), with the CPU encoder as the fallback; GPU rendering without a window through EGL instead of OSMesa, where the VTK build and the computer support it (on Spartan this needs a GPU job).

**User check:** make a movie from the command line; if you use Spartan, run the example script there.

---

[← Phase 16](phase-16-movie-cache.md) · [Index](../PLAN-3.7.md) · [Phase 18 →](phase-18-model-export.md)
