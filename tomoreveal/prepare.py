"""What has to be ready before a movie is made, without the window (PLAN-3.7 Phase 17.1): a project opened into a Studio,
score thresholds, each structure's surface settings (smoother surfaces, flat sheets, detail), models placed, the flat
sheets parts ask for. The window calls the same functions (gui.thresholds_wanted, gui._wanted_params,
gui_render.part_flats_wanted); `tomoreveal render` calls `open_project` and `make_ready`. No Qt."""
import os

from .common import UserError


def thresholds_wanted(spec, ds):
    """(structure key, threshold) of the score structures whose threshold in the settings is not the data's."""
    todo = []
    for k in ds.scores if spec is not None else ():
        try:
            v = min(0.99, max(0.01, float(spec["classes"][ds.key_of(k)]["threshold"])))
        except (KeyError, TypeError, ValueError):
            continue
        if abs(v - ds.classes[k]["threshold"]) > 1e-9:
            todo.append((ds.key_of(k), v))
    return todo


def surface_params(spec, ds, key):
    """The surface settings of one structure in these settings (speck size, smoothing, smoother level, detail, flat)."""
    from .flat_membrane import key as flat_key
    sc = (spec.get("classes") or {}).get(key, {})
    return dict(min_object_voxels=int(sc.get("min_object_voxels", 0) or 0),
                smoothing=int(sc["smoothing"]) if sc.get("smoothing") is not None else ds.smooth,
                soften=int(sc.get("soften", 0) or 0), detail=2 if sc.get("detail") == 2 else 1, flat=flat_key(sc.get("flat")))


def part_flats_wanted(ren, spec, plan):
    """(structure number) of the membranes a part draws as flat sheets (3.7 3.3) that are not made yet."""
    from .volumes import FLAT
    ds = ren.ds; out = set()
    for f in plan.frames:
        for lk in (f.get("lk"), f.get("lkfrom")):
            if lk and lk.get("soften") == FLAT:
                out.update(k for k in ren.actors if ren._membrane(spec, k) and ds.param(k, "soften") != FLAT)
    return sorted(k for k in out if not ds.surface_ready(k, FLAT))


def find_sources(data, path, folders=()):
    """resolve_sources, then the files still missing (or changed) looked for by name in `folders` (--data-folder):
    one with the same size and fingerprint is used."""
    from . import project as pj
    res = pj.resolve_sources(data, path)
    for r in res:
        if r["status"] == "ok" or not r["entry"].get("path"):
            continue
        for d in folders or ():
            cand = pj._search(os.path.basename(r["entry"]["path"]), os.path.abspath(os.path.expanduser(d)))
            if cand and pj.check(r["entry"], cand) == "ok":
                r["path"], r["status"] = cand, "ok"; break
    return res


def open_project(path, folders=(), headless=True, log=print):
    """(Studio, spec, data) of a saved project, loaded as the window opens it. Files that can't be found or have changed
    stop it with a plain message (the window asks; here nothing can be asked)."""
    from . import project as pj
    from .map_axes import turned_note
    from .storyboard import default_spec, merge_settings
    from .studio import Studio
    data = pj.read_project(path)
    res = find_sources(data, os.path.abspath(path), folders)
    bad = [r for r in res if r["status"] != "ok"]
    if bad:
        r = bad[0]; name = os.path.basename(r["entry"].get("path") or "a file")
        where = os.path.dirname(r["entry"].get("path") or "")
        what = "can't be found" if r["status"] == "missing" else "is not the same file any more (its size or contents changed)"
        more = f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""
        raise UserError(f"{name}{more} {what}" + (f" (it was in {where})" if where and r["status"] == "missing" else "")
                        + ". Use --data-folder to say where it is now.")
    if not any(r.get("path") for r in res if r["entry"].get("kind") not in pj.EXTRA_KINDS):
        raise UserError("The project has no data files.")
    st = Studio(headless=headless)
    pj.load_into(st, data, res, log=log)
    sp = pj.project_spec(data, res)
    if data.get(pj.TURNED_MAPS):
        log(turned_note(data.pop(pj.TURNED_MAPS)))
    if not sp:
        raise UserError(f"{os.path.basename(path)} has no movie settings.")
    spec = merge_settings(sp, default_spec(st.ds), same_grid=True)
    return st, spec, data


def make_ready(st, spec, log=print):
    """Everything the movie of these settings needs, in the order the window does it: models placed, thresholds, each
    structure's surface, the renderer, the flat sheets parts ask for. Camera paths are worked out by the movie itself."""
    from . import models as M
    from .overlays import voxel_size
    from .storyboard import build_plan
    ds = st.ds
    if M.models_of(spec) or st.models:
        st.set_models(M.models_of(spec), voxel_size(spec, ds), log=log, make_renderer=False); ds = st.ds
        for mid, why in (st.model_notes or {}).items():
            log(f"Model not shown: {(M.find(spec, mid) or {}).get('name', 'a model')}: {why}")
    for key, v in thresholds_wanted(spec, ds):
        st.set_threshold(key, v)
    gone = set(spec.get("removed") or [])
    for k, c in list(ds.classes.items()):
        if c["key"] in gone:
            continue
        want = surface_params(spec, ds, c["key"])
        if any(ds.param(k, n) != v for n, v in want.items()):
            st.set_structure_params(c["key"], **want)
    st.ensure_renderer()
    from .volumes import FLAT
    for k in part_flats_wanted(st.ren, spec, build_plan(spec, st.ds)):
        log(f"Flat sheet for {st.ds.classes[k]['name']} ...")
        st.ds.make_surface(k, FLAT)
    return st
