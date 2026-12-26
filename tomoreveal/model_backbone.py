"""The backbone of an atomic model: one position per atom, one point per residue, and where a chain is broken. No Qt."""
import numpy as np

STEP_CA, STEP_P = 4.5, 8.0  # Å: neighbouring residues farther apart than this are not joined (protein; DNA and RNA)
BACKBONE = ("N", "CA", "C", "O", "P")


def one_position(model):
    """P-13: a residue with several positions (alternate locations) keeps the one with the most occupancy, as a whole (the
    first of equal ones); all of them drew false bonds. gemmi's own remove_alternative_conformations takes the first
    atom of each name, which can mix two positions and take the rarer one. Changes a gemmi Model in place; files
    without alternate locations are left alone."""
    for chain in model:
        by = {}
        for i, res in enumerate(chain):
            by.setdefault(str(res.seqid), []).append(i)
        gone = []
        for ids in by.values():
            share = {}  # position -> its occupancy, over every residue at this place (two kinds of residue can share it)
            for i in ids:
                for at in chain[i]:
                    if at.altloc != "\0":
                        share[at.altloc] = share.get(at.altloc, 0.0) + at.occ
            if not share:
                continue
            best = max(share, key=share.get)
            keep = next(i for i in ids if any(at.altloc == best for at in chain[i])); res = chain[keep]
            gone += [i for i in ids if i != keep and any(at.altloc != "\0" for at in chain[i])]
            have = {at.name for at in res if at.altloc in ("\0", best)}
            for j in reversed(range(len(res))):
                at = res[j]
                if at.altloc in ("\0", best):
                    continue
                if at.name in BACKBONE and at.name not in have:  # (only there in another position: the chain stays whole)
                    have.add(at.name); continue
                del res[j]
        for i in sorted(gone, reverse=True):
            del chain[i]


def point_of(res):
    """(the residue's point on the backbone (x, y, z) or None, whether it is a phosphorus): its Cα, or its P where it has
    none, also for modified nucleotides (their names have three letters: they were left out)."""
    here = None; p = False
    for at in res:
        if at.name == "CA":
            return (at.pos.x, at.pos.y, at.pos.z), False
        if at.name == "P":
            here, p = (at.pos.x, at.pos.y, at.pos.z), True
    return here, p


def runs(mf, i):
    """P-12: [(first, end)] of the unbroken stretches of chain i's backbone points: cut where neighbours are too far apart
    (residues missing from the file). A chain whose points usually lie farther apart (one point for several residues)
    is one stretch."""
    ca = np.asarray(mf.ca[i], float); n = len(ca)
    if n < 2:
        return [(0, n)] if n else []
    p = (mf.backbone[i] if i < len(mf.backbone) else {}).get("p"); p = np.zeros(n, bool) if p is None else np.asarray(p, bool)
    far = np.linalg.norm(np.diff(ca, axis=0), axis=1) / np.where(p[1:] | p[:-1], STEP_P, STEP_CA)
    if np.median(far) > 1.0:
        return [(0, n)]
    cut = [0, *(np.flatnonzero(far > 1.0) + 1), n]
    return [(int(a), int(b)) for a, b in zip(cut, cut[1:])]
