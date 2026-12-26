"""The threshold slider of a score file (plan fix3, E-24). Its value reaches the settings when the slider rests, together with the
new numbers of the objects that the settings name, as one undo step: the settings never hold a new threshold with old numbers."""
import numpy as np
from PySide6 import QtCore as QtC

from .edits import locked_things, what_is
from .object_numbers import carry, slots


def same_place(old, ds, k):
    """(old labels, labels now) of structure k where its old and its new box overlap. old: (box, labels)."""
    box, lab = old; now = ds.bbox.get(k)
    if now is None:
        return lab, np.zeros_like(lab)
    both = [slice(max(a.start, b.start), max(a.start, b.start, min(a.stop, b.stop))) for a, b in zip(box, now)]
    return tuple(v[tuple(slice(s.start - o.start, s.stop - o.start) for s, o in zip(both, at))]
                 for v, at in ((lab, box), (ds.components(k)[0], now)))


class Home:
    """One structure before the slider's first movement: which object each place in the settings named, and the objects."""

    def __init__(self, spec, ds, key):
        self.names = {at: list(ns) for at, q, ns, _put in slots(spec) if q == key}; self.left = None; k = ds.id_of(key)
        self.objects = (ds.bbox[k], ds.components(k)[0]) if self.names and ds.bbox.get(k) is not None else None

    def state(self, spec, key):
        return (spec["classes"][key].get("threshold"), {at: list(ns) for at, q, ns, _put in slots(spec) if q == key})

    def carried(self, ds, key):
        """{number at home: number now}; 0: not there."""
        old = {n for ns in self.names.values() for n in ns}
        pair = same_place(self.objects, ds, ds.id_of(key)) if self.objects is not None else None
        return {n: carry(*pair, n) if pair is not None and n > 0 else 0 for n in old}


class ThresholdSlider:
    """win.threshold."""

    def __init__(self, win):
        self.win = win; self.wait = {}  # structure key -> the value of a slider that does not rest yet
        self.home = {}  # structure key -> Home, while nothing but the slider has changed its named objects or its threshold

    def forget(self):
        self.wait, self.home = {}, {}

    def value(self, key, now):
        """What the slider shows."""
        return self.wait.get(key, now)

    def locked(self, key):
        """(kind, id) of the first locked thing that names an object of this structure, or None."""
        named = {at[:2] for at, q, _ns, _put in slots(self.win.spec) if q == key}
        return next(((kind, i) for kind, i in locked_things(self.win.spec) if (kind, i) in named), None)

    def moved(self, key, v):
        """The slider: its value waits until it rests (thr_timer). D17: a locked thing keeps its object, so the slider goes back."""
        no = self.locked(key)
        if no:
            self.wait.pop(key, None); self.win.editor.refused(*no); QtC.QTimer.singleShot(0, self.win, self.win.build_controls); return
        self.wait[key] = v; self.win.thr_timer.start()

    def settle(self):
        """The slider rests, or something needs the settings now. The numbers are looked up from where the slider started (Home), so
        trying values and going back gives exactly the old objects."""
        w = self.win; w.thr_timer.stop()
        if w.spec is None:
            self.forget(); return
        if w.busy or w.gen is not None:  # (a job or a movie needs the data as they are)
            if self.wait or w.thresholds_wanted(w.spec):
                w.thr_timer.start()
            return
        ds = w.st.ds; wait, self.wait = self.wait, {}
        wait = {k: v for k, v in wait.items() if ds.id_of(k) is not None and v != w.spec["classes"][k].get("threshold")}
        if not wait:
            if w._sync_thresholds():  # (Undo, or a project just opened: number and threshold came together)
                w.build_controls(); w.schedule(0)
            return
        w.editor.record_pending(); w._sync_thresholds(); lost, one = [], []
        for key, v in wait.items():
            home = self.home.get(key)
            if home is None or home.left != home.state(w.spec, key):
                home = self.home[key] = Home(w.spec, ds, key)
            w.set_thresholds([(key, v)]); w.spec["classes"][key]["threshold"] = v; new = home.carried(ds, key)
            for at, q, _ns, put in list(slots(w.spec)):
                if q == key:
                    put([new[n] for n in home.names[at]])
            home.left = home.state(w.spec, key)
            for at, ns in home.names.items():
                (lost if any(n > 0 and not new[n] for n in ns) else []).append(at[:2])
                if any(n != m and new[n] and new[n] == new[m] for n in ns for m in new):
                    one.append(at[:2])
        w.editor.record(); text = "Threshold updated."
        if lost:
            text += f" An object in {self.who(lost)} is not there at this threshold. Undo brings it back."
        if one:
            text += f" Objects in {self.who(one)} have become one object. Undo separates them."
        w.say(text, "err" if lost or one else "ok"); w.build_controls(); w.schedule(0)

    def who(self, places):
        from .object_numbers import in_words
        return in_words(self.win.spec, places)
