"""The settings on another grid of the same data (plan fix3, E-03): Open smaller. No Qt."""
import math

EPS = 1e-6


def cover(lo, hi, r, n, m):
    """The range of voxels lo..hi (both included) of an axis of n voxels, on the same axis with m voxels, r times finer: the
    whole voxels that hold it, so nothing of it is lost. An end at the edge stays at the edge. One voxel stays one."""
    a = 0 if lo <= 0 else m - 1 if lo == n - 1 else min(m - 1, math.floor(lo * r + EPS))
    if lo == hi:
        return a, a
    return a, max(a, m - 1 if hi >= n - 1 else min(m - 1, math.ceil((hi + 1) * r - EPS) - 1))


def ranger(r, old, new):
    """to_range(v, w, axis) for parts.rescale_spec: cover on that axis; v > w (a slide that runs downwards) stays so. old, new:
    the grids (z, y, x); None: not known, so no end counts as the edge."""
    many = 10 ** 9

    def size(shape, a):
        return many if shape is None else int(shape["zyx".index(a)])

    def to_range(v, w, a):
        lo, hi = cover(min(v, w), max(v, w), r, size(old, a), size(new, a))
        return [lo, hi] if v <= w else [hi, lo]
    return to_range


# ---- data of another size take the place of the old (E-13)

def same_factor(old, new):
    """The one factor between two grids (nz, ny, nx), as after binning the file, within one voxel on every side; None: the sizes do
    not fit one factor."""
    if min(old) < 1 or tuple(old) == tuple(new):
        return None
    m = max(range(3), key=lambda i: old[i])
    for r in [1 / k for k in range(2, 9)] + [float(k) for k in range(2, 9)] + [new[m] / old[m]]:
        if abs(r - 1) > 0.05 and all(abs(b - a * r) <= max(1.0, r) for a, b in zip(old, new)):
            return r
    return None


def _factor_words(r):
    k = round(1 / r)
    if r == 0.5:
        return "half as large"
    return f"1/{k} as large" if r < 1 and abs(r * k - 1) < 1e-9 else f"{r:.3g} times as large"


def follow(spec, defaults, files, shown):
    """The settings go on with data of another size; returns what to tell the user. defaults: default_spec() of the new data.
    files, shown: (grid before, grid now) of the files, and as shown. One factor on all sides (the same tomogram, binned):
    everything is scaled along, also a voxel size that was typed. Else what belonged to the old grid is reset, and the rest is kept."""
    import copy
    from .object_numbers import in_words, slots
    from .parts import bin_spec, merge_settings
    single = [at[:2] for at, key, _ns, _put in slots(spec) if not str(key).startswith("model:")]
    r = same_factor(*files) if None not in files else None
    if r is not None:
        bin_spec(spec, r, shown[1], shown[0]); own = (spec.get("data") or {}).get("voxel_size_nm")
        if own:
            spec["data"]["voxel_size_nm"] = round(float(own) / r, 6)  # (it belongs to one voxel of the old file)
        merge_settings(spec, defaults, same_grid=True)
        text = (f"The new data are {_factor_words(r)} on every side, so the places, ranges and object sizes in your settings were scaled "
                f"along{', and the voxel size you typed' if own else ''}.")
        return text + (f" Check {in_words(spec, single)}: objects may have other numbers in other files." if single else "")
    old = copy.deepcopy(spec); merge_settings(spec, defaults, same_grid=False); reset = _reset_words(old, spec)
    kept = [("part", p.get("id")) for p in spec.get("shots") or [] if p.get("waypoints") or p.get("region") or p.get("step_camera")]
    kept += [("ann", a.get("id")) for a in spec.get("annotations") or []
             if any(isinstance(q, dict) and q.get("xyz") is not None for q in [a.get("anchor"), a.get("pin")] + list(a.get("more") or []))]
    kept += [("fill", f.get("id")) for f in spec.get("fills") or [] if (f.get("source") or {}).get("kind") in ("points", "drawn")]
    kept = list(dict.fromkeys(kept + single)); sizes = [" × ".join(str(n) for n in reversed(q)) for q in shown]
    return (f"The new data have another size ({sizes[1]} voxels; before: {sizes[0]})." + (f" Reset: {', '.join(reset)}." if reset else "")
            + (f" Kept as they were, so check them: {in_words(spec, kept)}." if kept else "")) if reset or kept else ""


def _reset_words(old, new):
    """What merge_settings has reset, in words."""
    def parts(*names):
        return any(p.get(n) != q.get(n) for p, q in zip(old.get("shots") or [], new.get("shots") or []) for n in names)

    def of(field, name):
        return any((a or {}).get(name) != (b or {}).get(name) for a, b in zip(old.get(field) or [], new.get(field) or []))
    views = any(((p or {}).get(n)) != ((q or {}).get(n)) for p, q in zip(
        [old.get("view")] + [p.get("view") for p in old.get("shots") or []], [new.get("view")] + [p.get("view") for p in new.get("shots") or []])
        if isinstance(p, dict) and isinstance(q, dict) for n in ("pan", "pivot"))
    said = [("the clip box", old.get("clip") != new.get("clip")), ("the slice range", old.get("z_range") != new.get("z_range")),
            ("the places of the cuts", old.get("cuts") != new.get("cuts")), ("the places of the models", of("models", "place")),
            ("the first and last slice of the slides", parts("from", "to")), ("the regions of the slices", parts("slice_region", "slice_crop")),
            ("the turning centres and shifted views", views or parts("centre"))]
    return [text for text, yes in said if yes]
