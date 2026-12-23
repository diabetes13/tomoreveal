"""The preview keeps the movie's plan while nothing changed (Studio.plan_frame), and makes a new one whenever the settings
or the data did."""
import copy

import tomoreveal as tr
from tomoreveal import storyboard as sb


def test_the_plan_is_kept_only_while_nothing_changed(studio):
    st, ds = studio, studio.ds; spec = tr.default_spec(ds); spec["shots"].append(sb.new_part("focus", seconds=1.0))
    a = st.plan_frame(spec, {"frame": 0})[0]
    b, i = st.plan_frame(copy.deepcopy(spec), {"frame": 12})
    assert b is a and i == 12
    for change in (lambda s: s["shots"][0].update(seconds=2.0), lambda s: s["view"].update(tilt=10.0),
                   lambda s: s.update(z_range=[2, 20]), lambda s: s["shots"].append(sb.new_part("hold"))):
        s = copy.deepcopy(spec); change(s); p = st.plan_frame(s, {"frame": 0})[0]
        assert p is not a and len(p.frames) == len(sb.build_plan(copy.deepcopy(s), ds).frames)
        assert repr(p.frames[-1]) == repr(sb.build_plan(copy.deepcopy(s), ds).frames[-1])
    a = st.plan_frame(spec, {"frame": 0})[0]
    old = ds.classes, ds.bbox, ds.vox
    try:  # the data changed under the same settings
        ds.bbox = dict(ds.bbox); assert st.plan_frame(spec, {"frame": 0})[0] is not a
        a = st.plan_frame(spec, {"frame": 0})[0]; ds.classes = dict(ds.classes); assert st.plan_frame(spec, {"frame": 0})[0] is not a
        a = st.plan_frame(spec, {"frame": 0})[0]; ds.vox = 3.21; assert st.plan_frame(spec, {"frame": 0})[0] is not a
    finally:
        ds.classes, ds.bbox, ds.vox = old
