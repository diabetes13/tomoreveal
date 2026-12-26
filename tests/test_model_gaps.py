"""Fix set 5, batch 4 (P-12, P-13): no tube or ribbon where residues are missing, modified nucleotides are part of the
chain, and a residue with two positions is drawn once."""
import numpy as np
import pytest

from tomoreveal import model_backbone as mb, model_detail as D, models as M
from test_models import write_pdb


def helix(path, n=60):
    """One real-sized helix along Z (neighbouring Cα 3.8 Å apart)."""
    out, i = [], 0
    for r in range(n):
        t = np.radians(100) * r
        for nm, el, d, up in (("N", "N", -0.4, -0.9), ("CA", "C", 0.0, 0.0), ("C", "C", 0.4, 0.9)):
            i += 1; out.append(f"ATOM  {i:5d}  {nm:<3s} ALA A{r + 1:4d}    {2.3 * np.cos(t + d):8.3f}{2.3 * np.sin(t + d):8.3f}{1.5 * r + up:8.3f}  1.00  0.00           {el}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out + ["END"]) + "\n")
    return str(path)


def without(src, dst, gone):
    """A copy of a PDB file without these residue numbers."""
    with open(src, encoding="utf-8") as f:
        lines = [x for x in f if not (x.startswith("ATOM") and int(x[22:26]) in gone)]
    with open(dst, "w", encoding="utf-8") as f:
        f.writelines(lines)
    return str(dst)


def z_of(mesh):
    return np.asarray(mesh.points)[:, 2]


@pytest.mark.parametrize("make", [lambda mf: M.drawn(mf, {"draw": "tube"}), D.cartoon], ids=["tube", "cartoon"])
def test_nothing_is_drawn_where_residues_are_missing(tmp_path, make):
    whole = helix(tmp_path / "whole.pdb"); gap = without(whole, tmp_path / "gap.pdb", range(26, 36))
    lo, hi = 1.5 * 24 + 3, 1.5 * 35 - 3  # (between residue 25 and 36, clear of the round ends)
    inside = lambda m: int(((z_of(m) > lo) & (z_of(m) < hi)).sum())  # noqa: E731
    assert inside(make(M.read(whole))) > 0
    g = make(M.read(gap)); assert inside(g) == 0
    f = g.faces.reshape(-1, 4)[:, 1:]; z = z_of(g)[f]; assert not ((z.min(1) < lo) & (z.max(1) > hi)).any()
    assert z_of(g).min() < 5 and z_of(g).max() > 80  # (both halves are there)


def test_a_chain_without_gaps_is_one_stretch(tmp_path):
    mf = M.read(write_pdb(str(tmp_path / "w.pdb"), chains=2, n=60)); far = np.linalg.norm(np.diff(mf.ca[0], axis=0), axis=1)
    assert mb.runs(mf, 0) == [(0, 60)] and far.max() > mb.STEP_CA  # (these made-up helices are drawn as before, too)
    mf = M.read(helix(tmp_path / "h.pdb")); assert mb.runs(mf, 0) == [(0, 60)] and len(list(D._stretches(mf))) == 1


def _line(points, p=None):
    class Fake:
        ca = [np.asarray(points, float)]; chains = ["A"]; file_ss = {}
        backbone = [dict(ox=np.full((len(points), 3), np.nan), num=np.arange(len(points)), ss=None, p=np.zeros(len(points), bool) if p is None else p)]
    return Fake


def test_where_a_chain_is_cut():
    x = np.r_[np.arange(10) * 3.8, 100.0, 200 + np.arange(2) * 3.8, 300 + np.arange(5) * 3.8]; P = np.c_[x, 0 * x, 0 * x]
    assert mb.runs(_line(P), 0) == [(0, 10), (10, 11), (11, 13), (13, 18)]
    assert [len(s[1]) for s in D._stretches(_line(P))] == [10, 5]  # (one residue between two gaps, and two: too short)
    y = np.r_[np.arange(6) * 6.5, 80 + np.arange(6) * 6.5]; Q = np.c_[y, 0 * y, 0 * y]
    assert mb.runs(_line(Q, np.ones(12, bool)), 0) == [(0, 6), (6, 12)]  # (DNA and RNA: farther apart)
    assert mb.runs(_line(P[:0]), 0) == [] and mb.runs(_line(P[:1]), 0) == [(0, 1)]


def test_helices_are_worked_out_before_the_cut():
    r = np.arange(20); ca = np.c_[2.3 * np.cos(np.radians(100) * r), 2.3 * np.sin(np.radians(100) * r), 1.5 * r]
    far = ca + [0, 0, 60.0]; mf = _line(np.vstack([ca, far])); ss = D.secondary(mf, 0)
    parts = list(D._stretches(mf)); assert len(parts) == 2 and "".join(s for p in parts for s in p[3]) == "".join(ss)
    assert "".join(ss).count("H") > 30


def test_modified_nucleotides_belong_to_the_chain(tmp_path):
    seq = ["G", "C", "2MG", "A", "PSU", "U", "H2U", "G", "C", "OMC", "A", "G", "5MU", "PSU", "C", "1MA", "G", "A", "C", "U"]
    out, i = [], 0
    for r, n in enumerate(seq):
        t = r * np.radians(32.7); p = np.array([8.7 * np.cos(t), 8.7 * np.sin(t), 2.8 * r])
        for nm, el, d in (("P", "P", 0.0), ("OP1", "O", 1.4), ("O5'", "O", -1.5), ("C4'", "C", -2.6)):
            i += 1; x, y, z = p * [1 + d / 9, 1 + d / 9, 1] + [0, 0, 0.2 * d]
            out.append(f"{'ATOM' if len(n) == 1 else 'HETATM':<6}{i:5d}  {nm:<3s} {n:>3s} A{r + 1:4d}    {x:8.3f}{y:8.3f}{z:8.3f}  1.00  0.00          {el:>2s}")
    path = tmp_path / "rna.pdb"; path.write_text("\n".join(out + ["END"]) + "\n", encoding="utf-8")
    mf = M.read(str(path)); assert len(mf.ca[0]) == 20 and mb.runs(mf, 0) == [(0, 20)] and mf.backbone[0]["p"].all()


ATOM = "ATOM  {:5d}  {:<3s}{:1s}{:3s} A{:4d}    {:8.3f}{:8.3f}{:8.3f}{:6.2f} 10.00          {:>2s}"


def _file(path, rows):
    path.write_text("\n".join([ATOM.format(i + 1, *r) for i, r in enumerate(rows)] + ["END"]) + "\n", encoding="utf-8"); return str(path)


def test_two_positions_of_a_residue_are_drawn_once(tmp_path):
    one = [("N", " ", "SER", 1, 0, 0, 0, 1.0, "N"), ("CA", " ", "SER", 1, 1.45, 0, 0, 1.0, "C"), ("C", " ", "SER", 1, 2.2, 1.3, 0, 1.0, "C")]
    side = [("CB", " ", "SER", 1, 2.0, -1.2, 0.6, 1.0, "C"), ("OG", " ", "SER", 1, 3.4, -1.2, 0.8, 1.0, "O")]
    rare = [(n, "A", *r, 0.3, e) for n, _a, *r, _o, e in side]
    often = [(n, "B", s, k, x + 0.4, y, z + 0.5, 0.7, e) for n, _a, s, k, x, y, z, _o, e in side]
    plain = M.read(_file(tmp_path / "plain.pdb", one + side)); two = M.read(_file(tmp_path / "two.pdb", one + rare + often))
    assert len(plain.atoms) == 5 and len(two.atoms) == 5
    assert np.allclose(two.atoms[3], [2.4, -1.2, 1.1], atol=1e-3) and np.allclose(two.atoms[4], [3.8, -1.2, 1.3], atol=1e-3)  # the likelier one
    assert D.sticks(two).n_cells == D.sticks(plain).n_cells  # (no bonds between the two)


def test_two_kinds_of_residue_at_one_place(tmp_path):
    rows = [("CA", "A", "GLY", 1, 0, 0, 0, 0.4, "C"), ("CA", "B", "ALA", 1, 0.2, 0, 0, 0.6, "C"), ("CB", "B", "ALA", 1, 0.9, 1.2, 0, 0.6, "C"),
            ("CA", " ", "GLY", 2, 3.8, 0, 0, 1.0, "C"), ("CA", " ", "GLY", 3, 7.6, 0, 0, 1.0, "C")]
    mf = M.read(_file(tmp_path / "mixed.pdb", rows)); assert len(mf.atoms) == 4 and len(mf.ca[0]) == 3 and mf.ca[0][0][0] == pytest.approx(0.2, abs=1e-3)


def test_the_backbone_stays_whole_when_an_atom_is_only_in_the_other_position(tmp_path):
    rows = [("CA", "A", "SER", 1, 0, 0, 0, 0.3, "C"), ("CB", "B", "SER", 1, 1.5, 0, 0, 0.7, "C"), ("CA", " ", "GLY", 2, 3.8, 0, 0, 1.0, "C")]
    mf = M.read(_file(tmp_path / "part.pdb", rows)); assert len(mf.ca[0]) == 2 and len(mf.atoms) == 3
