"""2026-12-15 (handoff/model-closeup-plan.md step 3): ChimeraX-like looks of an atomic model: colour by chain, polymer,
rainbow, element, B-factor or hydrophobicity; chains highlighted (the others greyed or hidden); chain names in the legend."""
import copy

import numpy as np
import pytest

import tomoreveal as tr
from tomoreveal import models as M
from tomoreveal import storyboard as sb
from test_models import pdb, studio_with_model, write_pdb  # noqa: F401 (fixtures)
from test_tidy_panels import pump, window  # noqa: F401 (fixture)

pytest.importorskip("gemmi")


@pytest.fixture
def two_kinds(tmp_path):
    """Three chains: A and C alike (alanine), B another polymer (glycine), with B-factors rising along each chain."""
    path = write_pdb(str(tmp_path / "three.pdb"), chains=3, n=40)
    out = []
    for ln in open(path, encoding="utf-8").read().splitlines():
        if ln.startswith("ATOM"):
            if ln[21] == "B":
                ln = ln[:17] + "GLY" + ln[20:]
            ln = ln[:60] + "%6.2f" % (10.0 + int(ln[22:26])) + ln[66:]
        out.append(ln)
    open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    return path


def test_what_is_read_per_atom(two_kinds):
    mf = M.read(two_kinds)
    assert mf.chains == ["A", "B", "C"] and mf.entity == [0, 1, 0]
    assert set(mf.element) == {"C", "N"} and mf.bfac.min() == pytest.approx(11.0) and mf.bfac.max() == pytest.approx(50.0)
    assert mf.resfrac.min() == 0.0 and mf.resfrac.max() == 1.0


def test_copies_with_missing_residues_are_one_polymer():
    """2026-12-25: a protein whose ends are not built in every copy had several colours "by polymer" (the user's FlaA)."""
    names = ["ALA", "GLY", "SER", "LYS", "GLU", "VAL", "LEU"]
    whole = [(i, " ", names[(i * i) % 7]) for i in range(20, 120)]; other = [(i, " ", names[(i * 3 + 1) % 7]) for i in range(20, 120)]
    ends, middle = whole[12:], whole[:40] + whole[46:-4]
    assert M.same_proteins([tuple(whole), tuple(other), tuple(ends), tuple(middle), tuple(other[5:])]) == [0, 1, 0, 0, 1]
    assert M.same_proteins([tuple(whole[:50]), tuple(whole[50:])]) == [0, 1]  # (nothing in common: not known to be the same)


def test_every_colouring(two_kinds):
    mf = M.read(two_kinds); surf = M.drawn(mf, {})
    got = {}
    for _t, how in M.COLOURS:
        m = M.placed(surf, mf, {}, 10.0, look={"colour": how})
        got[how] = np.unique(m.point_data["model_rgb"], axis=0) if "model_rgb" in m.point_data else None
    assert got["one"] is None
    assert len(got["chain"]) == 3 and len(got["polymer"]) == 2 and len(got["rainbow"]) > 10
    assert len(got["element"]) == 2 and len(got["bfactor"]) > 10 and len(got["hydrophobic"]) == 2
    # the rainbow goes from blue at a chain's start to red at its end
    rgb = M.atom_colours(mf, "rainbow"); a = np.argmin(mf.resfrac); b = np.argmax(mf.resfrac)
    assert rgb[a][2] > rgb[a][0] and rgb[b][0] > rgb[b][2]


def test_highlighted_chains(two_kinds):
    mf = M.read(two_kinds); surf = M.drawn(mf, {})
    grey = M.placed(surf, mf, {}, 10.0, look={"chains": ["B"]})
    dim = grey.point_data["model_dim"]; ch = grey.point_data["chain"]
    assert (dim[ch == 1] == 0).all() and (dim[ch != 1] == M.OTHER_GREY).all() and "model_rgb" not in grey.point_data
    hid = M.placed(surf, mf, {}, 10.0, look={"chains": ["B"], "others": "hide", "colour": "chain"})
    assert set(np.unique(hid.point_data["chain"])) == {1} and 0 < hid.n_points < grey.n_points
    assert "model_dim" not in hid.point_data and "model_rgb" in hid.point_data
    every = M.placed(surf, mf, {}, 10.0, look={"chains": ["A", "B", "C"], "others": "hide"})  # (all ticked: as none)
    assert every.n_points == grey.n_points and "model_dim" not in every.point_data
    assert M.highlight_of({"chains": ["Q"]}, mf) == (None, None)


def test_legend_rows(two_kinds):
    mf = M.read(two_kinds)
    assert M.legend_rows(mf, {"colour": "one"}) == []
    rows = M.legend_rows(mf, {"colour": "chain", "chain_names": {"B": "FlaB1", "Z": "nope"}, "chains": ["A", "B"]})
    assert [r[0] for r in rows] == ["chain A", "FlaB1"] and rows[0][1] != rows[1][1]
    rows = M.legend_rows(mf, {"colour": "polymer", "chain_names": {"C": "FlaA"}})
    assert [r[0] for r in rows] == ["FlaA", "chain B"]


def test_the_renderer_draws_highlights_and_lists_chains(studio_with_model):
    st, m = studio_with_model; ds = st.ds; key = M.key_of(m)
    spec = tr.default_spec(ds); spec["shots"] = [sb.new_part("overview", seconds=1.0)]
    f = sb.build_plan(copy.deepcopy(spec), ds).frames[-1]
    spec["models"] = [m]; plain = st.ren.draw(f, spec, (320, 180))
    m2 = dict(m, look=dict(m["look"], colour="chain", chains=["A"], legend_chains=True, chain_names={"A": "FlaB1"}))
    st.set_models([m2], ds.vox, log=lambda *a: None); spec["models"] = [m2]
    k = st.ds.id_of(key); assert "model_dim" in st.ds.meshes[k].point_data
    assert not np.array_equal(st.ren.draw(f, spec, (320, 180)), plain)
    rows = st.ren._model_legend(spec, [("helices", "#ffffff", 1.0)], [k])
    assert rows == [("FlaB1", M.CHAIN_COLOURS[0], 1.0)]


def test_the_chain_rows_in_the_window(window, two_kinds, monkeypatch):
    app, win, errs = window
    from PySide6 import QtCore
    from tomoreveal import gui_models as gm
    monkeypatch.setattr(gm, "ask_file", lambda w: two_kinds)

    def wait():
        if win.worker is not None and win.worker.isRunning():
            loop = QtCore.QEventLoop(); win.worker.finished.connect(loop.quit); loop.exec()
        pump(app, 30)
    win.show_step(win.STEP_MOVIE); pump(app); win.models_box.add_btn.click(); wait()
    if win.clicks.mode is not None:
        win.clicks.end()
    m = M.models_of(win.spec)[0]; key = M.key_of(m); mid = m["id"]
    win.show_step(win.STEP_STRUCTURES); win.select_structure(key); pump(app)
    tab = win._chain_table; assert tab.rowCount() == 3 and tab.toolTip()
    assert not win._legend_chains.isEnabled()
    h = win.editor.history.pos
    tab.item(1, 0).setCheckState(QtCore.Qt.Checked); wait()
    assert M.find(win.spec, mid)["look"]["chains"] == ["B"] and win.editor.history.pos == h + 1
    win.select_structure(key); pump(app)
    win._chain_table.item(1, 1).setText("FlaB1"); wait()
    assert M.find(win.spec, mid)["look"]["chain_names"] == {"B": "FlaB1"}
    win.select_structure(key); pump(app)
    j = win._others_cb.findData("hide"); win._others_cb.setCurrentIndex(j); win._others_cb.activated.emit(j); wait()
    assert M.find(win.spec, mid)["look"]["others"] == "hide"
    k = win.st.ds.id_of(key); assert set(np.unique(win.st.ds.meshes[k].point_data["chain"])) == {1}
    win.editor.undo(); wait()
    assert M.find(win.spec, mid)["look"].get("others", "grey") == "grey"
    win.select_structure(key); pump(app)
    win._chain_table.item(1, 0).setCheckState(QtCore.Qt.Unchecked); wait()
    assert "chains" not in M.find(win.spec, mid)["look"]
    page = win.inspector.pages["structure"]["page"]; assert page.minimumSizeHint().width() <= 360
    assert not errs, errs
