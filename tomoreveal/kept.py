"""Things worked out from a surface (soft shadows, paint texture, thickness ...), kept only as long as the surface itself.

A cut that moves makes new surfaces in every frame. The caches that held on to those surfaces grew by all of them (one
second of a movie of 6.5 M triangles took 11 GB, 24 Dec 2026). `Kept` holds what it was made from weakly: when a surface
is let go, what was worked out from it goes too, so nothing has to be counted and nothing in use is ever dropped."""
import weakref
from collections import deque


class Kept:
    """get(owners, extra) / put(owners, extra, value): owners are the objects a value was made from (surfaces, arrays,
    checked by identity: ids are reused), extra the settings. The value must not refer to its owners."""

    def __init__(self):
        self._d = {}; self._gone = deque()  # (keys whose owner went: taken out at the next call, never in the middle of one)

    def _tidy(self):
        while self._gone:
            key, ref = self._gone.popleft(); hit = self._d.get(key)
            if hit is not None and any(r is ref for r in hit[0]):
                del self._d[key]

    def get(self, owners, extra=None):
        self._tidy()
        hit = self._d.get((tuple(id(o) for o in owners), extra))
        return hit[1] if hit is not None and all(r() is o for r, o in zip(hit[0], owners)) else None

    def put(self, owners, extra, value):
        self._tidy()
        key = (tuple(id(o) for o in owners), extra); gone = self._gone
        self._d[key] = (tuple(weakref.ref(o, lambda ref, key=key: gone.append((key, ref))) for o in owners), value)
        return value

    def drop(self, unless):
        """Take out the values whose extra does not satisfy unless(extra)."""
        self._tidy()
        for key in [k for k in list(self._d) if not unless(k[1])]:
            self._d.pop(key, None)

    def __len__(self):
        self._tidy()
        return len(self._d)
