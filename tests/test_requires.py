"""PLAN-3.7 Phase 5 (rules: "Older versions must not play a newer project wrongly"): a project lists the features it
needs (`requires`, schema 3); a project that needs a feature this version doesn't know is refused, by name; a project
that needs none is written exactly as before (schema 2, opens in 3.6.2)."""
import json

import pytest

import tomoreveal as tr
from tomoreveal import project as pj
from tomoreveal.common import UserError

STATE = dict(sources=[], tomogram_source=None, tomogram_auto=True, segmentation_enabled={})


def spec_of(demo):
    st = tr.Studio(headless=True)
    st.add_files([demo["tomogram"], demo["labels"]], log=lambda *a: None, make_renderer=False)
    return tr.default_spec(st.ds)


def test_a_project_without_new_features_is_written_as_before(demo):
    data = pj.make_project(STATE, spec_of(demo))
    assert data["schema"] == pj.PLAIN == 2 and "requires" not in data


def test_a_part_flat_sheet_is_required(demo):
    spec = spec_of(demo); spec["shots"][2].setdefault("look", {})["soften"] = 4
    data = pj.make_project(STATE, spec, extra={"requires": ["stale"]})
    assert data["schema"] == 3 and data["requires"] == ["part_flat_sheet"]
    again = pj.migrate_project(json.loads(json.dumps(data)))  # this version opens it
    assert again["requires"] == ["part_flat_sheet"]
    spec["shots"][2]["look"]["soften"] = 2  # not used any more: written as before, the old list dropped
    data = pj.make_project(STATE, spec, extra={"requires": ["part_flat_sheet"]})
    assert data["schema"] == 2 and "requires" not in data


def test_an_unknown_feature_is_refused_by_name(demo, tmp_path):
    spec = spec_of(demo); p = tmp_path / "new.tomoreveal"
    p.write_text(json.dumps(dict(format=pj.FORMAT, schema=3, spec=spec, sources=[], requires=["particle_lists"])))  # (PLAN-3.7 14 made "models" known)
    with pytest.raises(UserError, match=r"^This project uses particle lists, which needs a newer TomoReveal\. Please update"):
        pj.read_project(str(p))
    p.write_text(json.dumps(dict(format=pj.FORMAT, schema=3, spec=spec, sources=[],
                                 requires=["part_flat_sheet", "object_turns", "particle_lists"])))
    with pytest.raises(UserError, match=r"uses object turns and particle lists, which need a newer TomoReveal"):
        pj.read_project(str(p))


def test_every_feature_has_plain_words_and_a_test():
    for name, (words, used) in pj.FEATURES.items():
        assert words and "_" not in words and callable(used)
        assert used({}) is False and used({"shots": []}) is False
