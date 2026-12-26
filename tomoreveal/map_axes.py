"""The axis order of MRC files (plan fix3, P-03): the header says which axis (1 X, 2 Y, 3 Z) lies along the columns, rows and
sections. Maps opened as models are put in x, y, z order. A model keeps its file's order in "axes"; a map without it is from
a project made before that, when maps in another order were drawn mirrored or turned (`check`). No Qt."""
import os

import numpy as np

from .common import UserError

USUAL = [1, 2, 3]
FEATURE = ("maps stored in another axis order",  # an older version would draw them mirrored or turned
           lambda spec: any(isinstance(m, dict) and m.get("axes") not in (None, USUAL) for m in spec.get("models") or []))


def order_of(header):
    """([axis along columns, rows, sections], whether the header makes sense; if not, the usual order is taken)."""
    o = [int(header.mapc), int(header.mapr), int(header.maps)]
    return (o, True) if sorted(o) == USUAL else (list(USUAL), False)


def order_in(path):
    """The axis order of a map file (only its header is read); None when it can't be read."""
    import mrcfile
    try:
        with mrcfile.open(path, permissive=True, header_only=True) as f:
            return order_of(f.header)[0]
    except Exception:  # noqa: BLE001 (missing or damaged: whoever opens the map says so)
        return None


def read_map(path, half=False):
    """((array z, y, x; origin x, y, z in Å; Å per voxel x, y, z), a note or "") of a map file; half: every 2nd voxel."""
    import mrcfile
    with mrcfile.open(path, permissive=True) as f:  # (mrcfile opens .gz files too)
        a = f.data
        if a is None or a.ndim != 3:
            raise UserError(f"{os.path.basename(path)} is not a 3D map")
        vs = f.voxel_size; st = np.array([float(vs.x), float(vs.y), float(vs.z)])  # (the size and the origin are x, y, z already)
        if not np.all(st > 0):
            st = np.ones(3)
        h = f.header; o = np.array([float(h.origin.x), float(h.origin.y), float(h.origin.z)]); order, sensible = order_of(h)
        if not np.any(o):  # older maps: the start index times the voxel size
            start = dict(zip(order, (float(h.nxstart), float(h.nystart), float(h.nzstart))))
            o = np.array([start[i] for i in USUAL]) * st
        a = np.transpose(a, [2 - order.index(i) for i in (3, 2, 1)])
        notes = [] if sensible else ["axis order not in the file: taken as X, Y, Z"]
        if half:
            a = a[::2, ::2, ::2]; st = st * 2; notes.append("read at half size (a large map)")
        return (np.ascontiguousarray(a, np.float32), o, st), "; ".join(notes)


def tomogram_note(path, order):
    """What to say about a tomogram whose axes are in another order (it is shown as stored), or ""."""
    if order == USUAL:
        return ""
    return (f"{os.path.basename(path)} is stored in another axis order ({', '.join('XYZ'[i - 1] for i in order)}). It is shown as "
            "stored, so it can be mirrored or lie on its side. Save it in the order X, Y, Z to be sure.")


def check(spec):
    """Notes the axis order of maps that have none yet (settings from before P-03); those in another order lose their fits.
    Returns their names. A map whose file is missing is asked about the next time."""
    from .models import key_of, models_of
    turned = []
    for m in models_of(spec):
        if m.get("kind") != "map" or m.get("axes"):
            continue
        order = order_in(m.get("path") or "")
        if order is None:
            continue
        m["axes"] = order
        if order != USUAL:
            turned.append(m)
    keys = {key_of(m) for m in turned}
    places = [m.get("place") for m in turned] + [pl for p in spec.get("shots") or [] if isinstance(p, dict)
                                                 for k, pl in (p.get("model_place") or {}).items() if k in keys]
    for pl in places:
        if isinstance(pl, dict):
            pl.pop("fit", None)
    return [m.get("name") or os.path.basename(m["path"]) for m in turned]


def turned_note(names):
    who = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    return f"{who}: drawn mirrored or turned before, now the right way round. Fit or place again."
