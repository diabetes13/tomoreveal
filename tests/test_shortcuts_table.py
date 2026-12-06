"""docs/dev/shortcuts.md lists every key the window handles (PLAN-3.7 rules: no key may do two things in one place)."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
TABLE = ROOT / "docs" / "dev" / "shortcuts.md"

# How a Qt key name is written in the table's Key column.
SHOWN = {"Left": "←", "Right": "→", "Up": "↑", "Down": "↓", "Plus": "+", "Equal": "=", "Minus": "-", "Underscore": "_",
         "Escape": "Esc", "PageDown": "Page Down", "PageUp": "Page Up", "Space": "Space", "Delete": "Delete",
         "Backspace": "Backspace", "Home": "Home", "End": "End"}


def rows():
    out = []
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0] not in ("Key", "---"):
            out.append(dict(key=cells[0], place=cells[1], what=cells[2], code=cells[3]))
    return out


def test_table_has_rows():
    assert len(rows()) > 20


def test_every_handled_key_is_in_the_table():
    table = rows()
    missing = []
    for path in sorted((ROOT / "tomoreveal").glob("gui*.py")):
        module = path.stem
        mine = [r for r in table if f"`{module}." in r["code"] or f"`{module}`" in r["code"]]
        keys = " ".join(r["key"] for r in mine)
        for name in sorted(set(re.findall(r"Qt\.Key_(\w+)", path.read_text(encoding="utf-8")))):
            shown = SHOWN.get(name, name)
            if shown not in keys:
                missing.append(f"{module}: Key_{name} (written as {shown!r})")
        for seq in re.findall(r'QKeySequence\("([^"]+)"\)', path.read_text(encoding="utf-8")):
            if f"`{seq}`" not in keys:
                missing.append(f"{module}: {seq}")
    assert not missing, "keys handled in the code but not in docs/dev/shortcuts.md: " + ", ".join(missing)


def test_no_key_twice_in_one_place():
    seen = {}
    for r in rows():
        k = (r["key"], r["place"])
        assert k not in seen, f"{r['key']} is listed twice for {r['place']}: {seen[k]!r} and {r['what']!r}"
        seen[k] = r["what"]
