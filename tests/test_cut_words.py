"""Fix set 5, batch 5 (W-14): texts say where the Cuts list is: in the Movie step."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_no_text_sends_you_to_the_wrong_step_for_a_cut():
    bad = []
    for p in glob.glob(os.path.join(ROOT, "tomoreveal", "*.py")) + [os.path.join(ROOT, "README.md")]:
        text = re.sub(r'"\s*\n\s*f?"', "", open(p, encoding="utf-8").read())  # (texts over several lines)
        for s in re.split(r"(?<=[.:;)])\s|\n", text):
            if "(Structures step before" in s:  # (gui_cuts' own history)
                continue
            if "Structures ▸ Cuts" in s or "Structures step, Cuts" in s or (p.endswith(".py") and "Structures step" in s and re.search(r"\b[Cc]uts?\b|\b[Bb]ox(es)?\b", s) and "outline boxes" not in s):
                bad.append((os.path.basename(p), s.strip()[:140]))
    assert not bad, bad
