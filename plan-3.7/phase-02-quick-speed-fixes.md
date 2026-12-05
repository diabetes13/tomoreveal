# Phase 2: quick speed fixes (R26, about 1 day)

*Part of [PLAN-3.7](../PLAN-3.7.md) · release 3.7.0 · read [rules.md](rules.md) first, and the notes on this phase's requests in [requests.md](requests.md) and [code-notes.md](code-notes.md).*

Small changes that make everything after them faster to test. Each one is its own commit, measured before and after.

| # | Task | Files | Done when |
|---|---|---|---|
| 2.1 | Read MRC files without the extra copy: open normally (not memory-mapped, so the file is closed and not locked on Windows) and keep `m.data` instead of `np.array(m.data)`. The file is opened with `permissive=True`, so `m.data` can be `None` for a truncated or damaged file: raise the same `UserError` ("expected a 3D volume") as now | `volumes.py` (`load_volume`) | Peak memory for loading a native-order float32 or int16 tomogram is about the file size (big-endian files and label cleaning still copy; say so in `performance.md`); nothing writes into the array afterwards (check: it is read-only); a test with a truncated file gets the clear message, not a crash |
| 2.2 | Skip the consistent-normals pass when making ordinary surfaces; keep it for flat sheets (merged pieces and decimation can flip faces) | `volumes.py` (`surface`) | A mesh-level test: the face arrays and normals equal the old ones on the test meshes (or every face's winding agrees with its neighbours); bump `surface_cache.VERSION` if cached meshes change; golden frames unchanged |
| 2.3 | Turn on VTK's threads (`VTK_SMP_BACKEND_IN_USE`, for example STDThread or TBB) at start-up, if the installed VTK runs on one core | app start-up | `--diagnose` and Help ▸ Performance show the backend in use and the number of threads |

**User check:** open your largest session and note the time and the memory, as in question 14; send both.

---

[← Phase 1](phase-01-bug-fixes.md) · [Index](../PLAN-3.7.md) · [Phase 3 →](phase-03-long-jobs-flat-membranes.md)
