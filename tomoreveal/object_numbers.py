"""Object numbers (plan fix3, S-4): an object has the number it has in its file (full size, not flipped), whatever is shown.
file_labels gives the shown view of those numbers; carry finds an object again where the numbers do change (a new threshold, and
projects that an older version saved flipped or smaller: convert). No Qt."""
import numpy as np

THREE = np.ones((3, 3, 3), bool)
DEPTH = 32  # slices labelled at a time


def _numbered(inside, nz, take):
    """The numbers ndimage.label gives for the whole file, worked out in slabs joined at their borders, so the whole file is
    never held. take(z0, labels) -> what to keep of a slab, in slab numbers. Returns ({slab number: number}, [what was kept])."""
    from scipy import ndimage
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    outs, pairs, top, prev = [], [], 0, None
    for z0 in range(0, nz, DEPTH):
        lab, n = ndimage.label(inside(z0, z0 + DEPTH), structure=THREE); lab[lab > 0] += top
        if prev is not None and n:
            p = np.pad(prev, 1); a = lab[0]
            for dy in range(3):
                for dx in range(3):
                    q = p[dy:dy + a.shape[0], dx:dx + a.shape[1]]; t = (a > 0) & (q > 0)
                    if t.any():
                        pairs.append(np.unique(np.c_[q[t], a[t]], axis=0))
        outs.append(take(z0, lab)); prev = lab[-1].copy(); top += n
    e = np.vstack(pairs) if pairs else np.zeros((0, 2), int)
    _, c = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(top + 1, top + 1)), directed=False)
    first = np.full(c.max() + 1, top + 1); np.minimum.at(first, c, np.arange(top + 1))
    order = np.empty(len(first), np.int32); order[np.argsort(first)] = np.arange(len(first))
    return order[c], outs


def file_labels(inside, shape, view):
    """The labels ndimage.label gives for the whole file, at the voxels view (3 arrays of numbers, not falling) only.
    inside(z0, z1): the structure's voxels in those slices of the file."""
    zs, ys, xs = (np.asarray(v) for v in view)
    number, outs = _numbered(inside, shape[0], lambda z0, lab: lab[zs[(zs >= z0) & (zs < z0 + DEPTH)] - z0][:, ys][:, :, xs])
    return number[np.concatenate(outs)]


def file_facts(inside, shape):
    """[voxels, sum of x, sum of y, sum of z] (4, objects + 1) of every object of the file, by its number."""
    def take(z0, lab):
        v = np.nonzero(lab); n = lab[v]
        if not len(n):
            return np.zeros(0, int), np.zeros((4, 0))
        lo = int(n.min()); n = n - lo
        sums = [np.bincount(n), *(np.bincount(n, weights=v[a] + (z0 if a == 0 else 0)) for a in (2, 1, 0))]
        return lo + np.arange(len(sums[0])), np.array(sums, float)
    number, outs = _numbered(inside, shape[0], take)
    at = number[np.concatenate([i for i, _s in outs])]; sums = np.concatenate([s for _i, s in outs], axis=1)
    return np.array([np.bincount(at, weights=s, minlength=int(number.max()) + 1) for s in sums])


def facts(ds, key, ns):
    """{n: [voxels, [x, y, z] of its centre]} of these objects of a structure, in its file (full size, not flipped): what tells
    whether an object is the same one in another project (E-10). Numbers that are not there are left out."""
    k = ds.id_of(key); ns = sorted({int(n) for n in ns if int(n) > 0}); ds = ds.frozen()
    if k is None or not ns or ds.bbox.get(k) is None:
        return {}
    if ds._files.get(k) is None:
        lab, objs, counts = ds.components(k); got = {}
        for n in ns:
            if n <= len(objs) and objs[n - 1] is not None:
                v = np.nonzero(lab[objs[n - 1]] == n)
                got[n] = [int(counts[n]), [float(v[a].mean()) + objs[n - 1][a].start + ds.bbox[k][a].start for a in (2, 1, 0)]]
    else:
        inside, shape = ds.in_file(k); t = file_facts(inside, shape)
        got = {n: [int(t[0, n]), [float(t[a, n] / t[0, n]) for a in (1, 2, 3)]] for n in ns if n < t.shape[1] and t[0, n] > 0}
    return {n: [v, [round(x, 2) for x in c]] for n, (v, c) in got.items()}


def same_object(a, b):
    """Whether two facts are of the same object (the centre to 0.01 voxel, and its rounding)."""
    return bool(a and b) and int(a[0]) == int(b[0]) and all(abs(float(x) - float(y)) < 0.015 for x, y in zip(a[1], b[1]))


def shown_labels(inside, shape, box, b, flip, stretch=None):
    """file_labels of the voxels in box (slices of what is shown: flipped in flip, drawn out by stretch (volumes.to_equal), every
    b-th voxel)."""
    from .volumes import equal_shape
    view, turned = [], []
    for i, (s, n, m) in enumerate(zip(box, shape, equal_shape(shape, stretch))):
        at = np.arange(s.start, s.stop) * b
        if m != n:
            at = np.minimum(((at + 0.5) * n / m).astype(int), n - 1)
        if "zyx"[i] in flip:
            at = (n - 1 - at)[::-1]; turned.append(i)
        view.append(at)
    return np.ascontiguousarray(np.flip(file_labels(inside, shape, view), turned))


def slots(spec):
    """Every place in the settings that names objects: ((kind, id, which place), structure key, [numbers], put(new numbers)).
    kind: "part", "ann" or "fill"."""
    def one(at, ref, field):
        if isinstance(ref, dict) and ref.get(field) is not None and ref.get("component") is not None:
            yield at, ref[field], [int(ref["component"])], lambda ns: ref.__setitem__("component", int(ns[0]))
    for p in spec.get("shots") or []:
        for name in ("target", "source", "object_move"):
            h = p.get(name) if isinstance(p, dict) else None
            if isinstance(h, dict):
                yield from one(("part", p.get("id"), name), h, "class")
                for i, it in enumerate(h.get("items") or []):
                    yield from one(("part", p.get("id"), name, i), it, "structure")
    for a in spec.get("annotations") or []:
        for i, anc in enumerate([a.get("anchor"), a.get("pin")] + list(a.get("more") or [])):
            yield from one(("ann", a.get("id"), i), anc, "structure")
    for f in spec.get("fills") or []:
        s = f.get("source") or {}
        for name in "ab":
            q = s.get(name)
            if isinstance(q, list) and len(q) == 2:
                yield ("fill", f.get("id"), name), q[0], [int(q[1])], lambda ns, q=q: q.__setitem__(1, int(ns[0]))
        if isinstance(s.get("objects"), list) and s.get("structures"):
            yield (("fill", f.get("id"), "objects"), s["structures"][0], [int(n) for n in s["objects"]],
                   lambda ns, s=s: s.__setitem__("objects", list(dict.fromkeys(int(n) for n in ns))))


def each(spec, change):
    """change(structure key, number) -> the new number, for every place in the settings that names an object."""
    for _at, key, ns, put in list(slots(spec)):
        put([change(key, n) for n in ns])


def named(spec):
    """{(structure key, number)} of the objects the settings name (models are one object: not here)."""
    return {(key, n) for _at, key, ns, _put in slots(spec) for n in ns if n > 0 and not str(key).startswith("model:")}


def there(ds, items):
    """The (structure key, number or None) of items that are there now."""
    out = []
    for key, n in items:
        k = ds.id_of(key)
        try:
            if k is not None and (k in ds._models or (ds.bbox.get(k) is not None and (n is None or ds._comp_slices(k, int(n))))):
                out.append((key, n))
        except KeyError:
            pass
    return out


def why_not_there(ds, items):
    """Why a close-up of these items can't be shown; "" without items."""
    if not items:
        return ""
    loaded = any(ds.id_of(key) is not None for key, _n in items)
    return "none of its objects is there at this size" if loaded else "structure not loaded"


def missing(spec, ds):
    """The named objects of loaded structures that are not there now (too small at this size)."""
    return [q for q in sorted(named(spec)) if ds.id_of(q[0]) is not None and not there(ds, [q])]


def names_in(spec, objects):
    """[(kind, id)] of the parts, arrows and fills that name one of objects: {(structure key, number)}."""
    objects = set(objects)
    return list(dict.fromkeys(at[:2] for at, key, ns, _put in slots(spec) if any((key, n) in objects for n in ns)))


def in_words(spec, places):
    """Parts, arrows and fills ((kind, id)) in words, for a message."""
    from .edits import what_is
    fills = {f.get("id"): f.get("name") for f in spec.get("fills") or []}
    who = [f"the fill \"{fills.get(i) or 'Fill'}\"" if k == "fill" else what_is(spec, k, i) for k, i in dict.fromkeys(places)]
    who = [{"This arrow": "an arrow", "This text box": "a text box", "This shape": "a shape", "That part": "a part"}.get(w, w)
           for w in dict.fromkeys(who)]; who = list(dict.fromkeys(who))
    return ", ".join(who[:-1]) + " and " + who[-1] if len(who) > 1 else "".join(who)


def size_words(ds, key, n):
    """An object's size for its settings, or that it is not there."""
    k = ds.id_of(key)
    return f"{int(ds.components(k)[2][int(n)]):,} voxels" if n and there(ds, [(key, n)]) else "not there at this size"


def carry(old, new, n):
    """The number in new (labels) of object n of old, on the same voxels: the one that shares most of them; 0: none."""
    h = np.bincount(new[old == n], minlength=1); h[0] = 0
    return int(h.argmax())


def convert(st, data, mapping, log=print):
    """A project that an older version saved flipped or smaller: its numbers are those of the data as shown. Changes data["spec"]
    to the file's numbers. Returns the keys of the structures that are not there to be asked: their objects get number 0."""
    from scipy import ndimage
    from .project import OBJECT_NUMBERS, remap
    from .volumes import Dataset
    spec = data.get("spec") or {}
    if not (st.flip or st.bin > 1 or st.stretch) or OBJECT_NUMBERS in (data.get("requires") or []) or not named(spec):
        return []
    log("finding the objects of this older project ...")
    wanted = {}
    for key, n in named(spec):
        wanted.setdefault(remap(key, mapping), {})[n] = 0
    known = set()
    for s, part, shape in st.parts_of([k.rsplit("#", 1)[0] for k in wanted], log):
        ds = Dataset(); ds.flip, ds.stretch = st.flip, st.stretch; ds.set_segmentation([part], shape=shape)
        for k, c in ds.classes.items():
            if c["key"] in wanted and ds.bbox.get(k) is not None:
                known.add(c["key"]); new = ds.components(k)[0]
                old = ndimage.label(ds.mask(k, ds.bbox[k]), structure=THREE)[0]
                wanted[c["key"]] = {n: carry(old, new, n) for n in wanted[c["key"]]}
    each(spec, lambda key, n: n if str(key).startswith("model:") else wanted.get(remap(key, mapping), {}).get(n, 0))
    return sorted(set(wanted) - known)


def only_there(spec, ds):
    """spec with only the objects that are there now, in close-ups, camera paths and moving parts (E-26). Copies of the parts
    concerned; one with none left stays as it is, and is left out or stands still with its reason."""
    out = []
    for p in spec.get("shots") or []:
        for name in ("target", "source", "object_move"):
            h = p.get(name) if isinstance(p, dict) else None; its = h.get("items") if isinstance(h, dict) else None
            if isinstance(its, list) and len(its) > 1:
                ok = [it for it in its if isinstance(it, dict) and there(ds, [(it.get("structure"), it.get("component"))])]
                if ok and len(ok) < len(its):
                    p = {**p, name: {**h, "items": ok}}
        out.append(p)
    return {**spec, "shots": out}
