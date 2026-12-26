"""What a flip of the shown volume, or another grid, does to the places of models (plan fix3, P-16, D18). No Qt.

A flip of two axes is a turn: the model turns along exactly. A flip of one or three axes makes the volume a mirror image,
which a model can't become (a protein keeps its hand), so the model is also mirrored across one axis of its own, S: square
to the axis it stands on, else its shortest main direction, so that a flat model still lies in its object and a long one
along its filament. S is kept ("mirror", in the model's place) while the volume is a mirror image; the next such flip takes
the same S away again, so flipping back is exact. Meanwhile a fitted model counts as placed: it was fitted into the mirror
image of what is shown."""
import numpy as np

AXES = "xyz"


def _square_to(a):
    a = np.asarray(a, float); s = np.eye(3)[int(np.argmin(np.abs(a)))]; s = s - a * (a @ s)
    return [float(v) for v in s / np.linalg.norm(s)]


def shortest_axis(mf, look=None):
    """The model's shortest main direction (unit vector in its own frame), from the points inside its surface."""
    from .models import field
    g, lo, step, level = field(mf, look); inside = np.argwhere(g >= level)
    if len(inside) < 3:
        return [1.0, 0.0, 0.0]
    pts = lo + inside[:, ::-1] * step; _w, v = np.linalg.eigh(np.cov(pts.T))
    return [float(x) for x in v[:, 0] / np.linalg.norm(v[:, 0])]


def mirror_axis(m):
    """The axis of the model that a flip of one or three axes mirrors it across: the one of the flip before, if any."""
    from .models import axis_vector, read
    place = m.get("place") or {}; kept = place.get("mirror") if place else m.get("mirror")
    if kept:
        return kept
    on = place.get("on")
    if isinstance(on, dict) and on.get("structure"):
        return _square_to(axis_vector(on.get("axis")))
    try:
        return shortest_axis(read(m["path"]), m.get("look") or {})
    except Exception:  # noqa: BLE001 (its file is missing or damaged)
        return [1.0, 0.0, 0.0]


def _moved(place, point):
    """The place with its points moved. A fit keeps its mark; its other choices belong to the old grid."""
    out = dict(place)
    if out.get("centre") is not None:
        out["centre"] = point(out["centre"])
    for name in ("on", "fit"):
        if isinstance(out.get(name), dict) and out[name].get("point") is not None:
            out[name] = dict(out[name], point=point(out[name]["point"]))
    if isinstance(out.get("fit"), dict):
        out["fit"] = dict(out["fit"], fits=[], chosen=0)
    return out


def flip_place(place, axes, shape, own=None):
    """A place after a flip of the shown grid (axes in "x", "y", "z"; shape z, y, x). own: the model's axis to mirror it
    across (mirror_axis), for one or three axes."""
    if not place or not axes:
        return place
    from . import orient
    idx = [AXES.index(a) for a in axes]; size = shape[::-1]; F = np.eye(3); S = np.eye(3)
    for i in idx:
        F[i, i] = -1.0
    if len(idx) % 2:
        n = np.asarray(own or place.get("mirror") or [1.0, 0.0, 0.0], float); S = S - 2 * np.outer(n, n)
    out = _moved(place, lambda p: [round(size[i] - 1 - float(v) if i in idx else float(v), 3) for i, v in enumerate(p)])
    if out.get("rot") is not None:
        out["rot"] = [round(float(v), 6) for v in orient.from_matrix(F @ orient.matrix(out["rot"]) @ S)]
    return out


def flip_models(spec, axes, shape):
    """Every model's places (in the movie and in parts) after a flip."""
    from .models import key_of
    axes = tuple(axes); own = {}
    for m in spec.get("models") or []:
        if not isinstance(m, dict) or not m.get("id"):
            continue
        n = own[key_of(m)] = mirror_axis(m) if len(axes) % 2 else None
        if m.get("place"):
            m.pop("mirror", None); m["place"] = flip_place(m["place"], axes, shape, n)
        if n is not None:  # (a model never placed has only places in parts: S is kept with the model)
            at = m.get("place") or m
            if at.pop("mirror", None) is None:
                at["mirror"] = [float(v) for v in n]
    for p in spec.get("shots") or []:
        if isinstance(p.get("model_place"), dict):
            p["model_place"] = {k: flip_place(v, axes, shape, own.get(k)) if isinstance(v, dict) else v
                                for k, v in p["model_place"].items()}


def rescale_place(place, to_point):
    """A model's place with its points moved (parts.rescale_spec: Open smaller, another tomogram)."""
    return _moved(place, lambda p: [round(float(v), 3) for v in to_point(p)]) if place else place


def bin_place(place, r):
    """Open smaller: positions times r (r = old bin / new bin)."""
    return rescale_place(place, lambda p: [float(v) * r for v in p])


def fitted(place):
    """The fit's facts while they hold; None for a model that was not fitted, or was fitted into the mirror image."""
    f = (place or {}).get("fit")
    return f if isinstance(f, dict) and not place.get("mirror") else None


def mirrored_note(name):
    return f"The volume is the mirror image of the one {name} was fitted in. Fit it again."


def mirrored_notes(spec, axes):
    """What to say after a flip of these axes about the fitted models."""
    from .models import models_of
    return [mirrored_note(m.get("name") or "the model") for m in models_of(spec)
            if len(axes) % 2 and (m.get("place") or {}).get("fit") and m["place"].get("mirror")]
