"""Plan fix3, E-17: the message after Export parts says what is not in the file."""
import tomoreveal as tr
from tomoreveal import fills as F, parts as pt, trparts as T


def test_what_the_file_does_not_hold(studio):
    ds = studio.ds; key = next(c["key"] for c in ds.classes.values() if c["name"] == "vesicles"); s = tr.default_spec(ds)
    a, b, c = (pt.window_part_defaults(pt.new_part(k, seconds=1.0), True) for k in ("overview", "slide_up", "overview")); s["shots"] = [a, b, c]
    notes = lambda *ps: T.export_notes(s, ds, [p["id"] for p in ps]); earlier = "To keep them, export those parts too."
    assert notes(a) == notes(a, b) == notes(a, b, c) == [] and [n.endswith(earlier) for n in notes(b)] == [True] == [n.endswith(earlier) for n in notes(c)]
    a["on"] = False; assert notes(b) == []; a["on"] = True  # (a part that is switched off does not play)
    f = F.new_fill({"kind": "inside", "structures": [key], "objects": "all"}); s["fills"] = [f]
    assert notes(a, b) == ["Fills are not exported. Make them again after importing."] and len(notes(b)) == 2
    b["each"] = {key: "hide"}; assert not any("Fills" in n for n in notes(b)); b.pop("each")
    f["on"] = False; assert len(notes(b)) == 1
