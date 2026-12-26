"""What a structure is, by its name (25 Dec 2026, no Qt): which names are membranes, and which enclose a space of their own.
One place for the names of organelles, in the singular; plurals and spellings such as "lyso-some" are not needed here.

A name's last word decides: "membrane protein" and "membrane-bound ribosomes" are proteins, "clathrin-coated vesicle" is a
vesicle. An organelle can be both a membrane (its boundary is what was segmented) and enclose a space."""
import re

# bounded by a membrane, with a space inside that is not the cytosol around it
VESICULAR = ("vesicle", "vesicule", "endosome", "lysosome", "autophagosome", "amphisome", "autolysosome", "phagosome", "phagolysosome",
             "endolysosome", "autophagolysosome", "mitophagosome", "multivesicular body", "multi vesicular body", "lamellar body", "multilamellar body",
             "mvb", "mlb", "omv", "imv", "ilv", "ev", "liposome", "exosome", "ectosome", "peroxisome", "melanosome", "lipofuscin", "caveola",
             "caveolae", "vacuole", "macropinosome", "acrosome", "microsome", "magnetosome")
SHEETS = ("phagophore", "ergic", "tgn", "golgi", "endoplasmic reticulum", "reticulum")  # membranes whose space is no closed ball
ENCLOSES = ("mitochondrion", "mitochondria", "mito", "chloroplast", "carboxysome", "nucleus", "nuclei", "golgi", "ergic", "tgn",
            "endoplasmic reticulum", "er")  # (their inside is not the space around; they are often segmented as a whole)
PARTICLES = ("protein", "ribosome", "polysome", "synthase", "receptor", "channel", "transporter", "pump", "enzyme", "complex", "complexe",
             "proteasome", "particle", "coat", "antibody", "lipoprotein", "glycoprotein", "spike", "porin", "atpase")


def words(name):
    """The words of a name in the singular, small letters."""
    out = []
    for w in re.findall(r"[a-z]+", str(name or "").lower()):
        if len(w) > 3 and w.endswith("ies") and w != "species":
            w = w[:-3] + "y"
        elif len(w) > 2 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
            w = w[:-1]
        out.append(w)
    return out


def _has(ws, names):
    text = f" {' '.join(ws)} "
    return any(f" {n} " in text for n in names)


def particle(name):
    """A protein or another particle, whatever stands before it ("membrane protein")."""
    ws = words(name)
    return bool(ws) and ws[-1] in PARTICLES


def vesicular(name):
    """A vesicle or an organelle with one closed space inside: lysosome, autophagosome, multivesicular body ..."""
    return not particle(name) and _has(words(name), VESICULAR)


def membranous(name):
    """An organelle whose boundary is a membrane (names with "membrane" itself, OM, IM ... are in look.membrane_name)."""
    return not particle(name) and (_has(words(name), VESICULAR) or _has(words(name), SHEETS))


def encloses(name):
    """Whether what is inside it is not part of the space around the structures."""
    return not particle(name) and (_has(words(name), VESICULAR) or _has(words(name), ENCLOSES))
