"""The length of the whole movie (2026-12-24, no Qt): `fit_length` makes the parts longer or shorter together until the
movie has the length asked for. Flights between parts, pauses, video clips, cards and locked parts keep their own length."""
from .edits import part_locked, piece_of, stretch_times

LEAST = 0.5  # seconds: the shortest a part gets this way
KEEP = ("card", "clip")


def seconds_of(plan):
    return len(plan.frames) / float(plan.fps) if plan is not None and plan.fps else 0.0


def scalable(spec):
    """The parts whose length may change. Pieces of a split part share one motion: they are left alone."""
    return [p for p in spec.get("shots") or [] if p.get("on", True) and p.get("type") not in KEEP and not part_locked(p)
            and piece_of(p) is None and float(p.get("seconds") or 0.0) > 0]


def fit_length(spec, build, target):
    """Change the parts' seconds so that build(spec) (a movie plan) lasts about `target` seconds; returns the length
    reached. Nearly always exact to a frame or two; longer than asked when the parts are as short as they may be."""
    parts = scalable(spec); first = {p["id"]: float(p["seconds"]) for p in parts}
    if not parts:
        return seconds_of(build(spec))
    f = 1.0; got = seconds_of(build(spec)); best = (abs(got - target), 1.0, got)
    for _ in range(8):  # (groups, automatic flights and the shortest length make it not quite proportional)
        if abs(got - target) < 0.02:
            break
        shown = sum(max(LEAST, s * f) for s in first.values())
        f = max(1e-3, f * max(0.05, (shown + target - got) / shown))
        for p in parts:
            p["seconds"] = round(max(min(LEAST, first[p["id"]]), first[p["id"]] * f), 3)
        got = seconds_of(build(spec))
        if abs(got - target) < best[0]:
            best = (abs(got - target), f, got)
    for p in parts:
        p["seconds"] = round(max(min(LEAST, first[p["id"]]), first[p["id"]] * best[1]), 3)
    stretch_times(spec, first)  # 25 Dec 2026: arrows and text kept their old seconds: of 9 labels, 6 never came in a shorter movie
    return best[2]
