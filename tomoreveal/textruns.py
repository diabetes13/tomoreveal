"""Text with styled pieces and a chosen font (PLAN-3.7 13.2, R13), drawn with Pillow.

A text keeps its plain "text" (as before, so older versions show it) and may have "runs": [{"text", "b", "i", "sup",
"sub"}] whose texts join to exactly that text (else the runs are ignored: the text was changed elsewhere). Marks are
never typed into the text, so "~50 nm" and significance stars stay as typed. Lines break at the newlines of the text,
also inside a piece.

`Block(text, runs, family, px, ...)` lays the text out; `Block.draw(img, x, y, fill, ...)` draws it onto a PIL RGBA
image (x, y: the top left of the block). Texts without runs, font or options never come here: they keep their old code.
"""
import math

KEYS = ("b", "i", "sup", "sub")


def pieces(text, runs):
    """The styled pieces of a text: its runs when they spell the text, else the whole text plain."""
    text = str(text or "")
    if isinstance(runs, list) and runs and all(isinstance(r, dict) for r in runs) and "".join(str(r.get("text", "")) for r in runs) == text:
        return [dict({k: bool(r.get(k)) for k in KEYS}, text=str(r.get("text", ""))) for r in runs if r.get("text")]
    return [dict(text=text, b=False, i=False, sup=False, sub=False)] if text else []


def styled(runs):
    """True when some piece is styled (bold, italic, superscript or subscript)."""
    return isinstance(runs, list) and any(isinstance(r, dict) and any(r.get(k) for k in KEYS) for r in runs)


def clean(runs):
    """Runs as stored: neighbouring pieces of the same style joined, empty ones and false flags left out."""
    out = []
    for r in runs or []:
        t = str(r.get("text", ""))
        if not t:
            continue
        st = {k: True for k in KEYS if r.get(k)}
        if out and {k: True for k in KEYS if out[-1].get(k)} == st:
            out[-1]["text"] += t
        else:
            out.append(dict(text=t, **st))
    return out


def plain(runs):
    return "".join(str(r.get("text", "")) for r in runs or [])


class Block:
    def __init__(self, text, runs=None, family=None, px=16, bold=False, italic=False, letter=0.0, line=1.25,
                 underline=False, strike=False):
        from PIL import Image, ImageDraw
        from .fonts import face
        self.px, self.letter, self.underline, self.strike = float(px), float(letter or 0.0), bool(underline), bool(strike)
        self._m = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        lines = [[]]
        for p in pieces(text, runs):
            parts = p["text"].split("\n")
            for j, t in enumerate(parts):
                if j:
                    lines.append([])
                if t:
                    small = p["sup"] or p["sub"]
                    sz = self.px * (0.66 if small else 1.0)
                    sz = round(sz * 4) / 4
                    f, slant = face(family, sz if sz != int(sz) else int(sz), bold or p["b"], italic or p["i"])
                    rise = -self.px * 0.36 if p["sup"] else self.px * 0.18 if p["sub"] else 0.0
                    lines[-1].append(dict(text=t, font=f, slant=slant, rise=rise, w=self._len(t, f)))
        self.lines = lines
        base, _ = face(family, int(round(self.px)), bold, italic)
        asc, desc = base.getmetrics(); self.asc, self.desc = asc, desc
        self.step = self.px * float(line or 1.25)
        self.widths = [sum(p["w"] for p in ln) for ln in lines]
        self.width = max(self.widths or [0])
        self.height = self.step * (len(lines) - 1) + asc + desc

    def _len(self, t, f):
        if not self.letter:
            return self._m.textlength(t, font=f)
        return sum(self._m.textlength(c, font=f) for c in t) + self.letter * self.px * max(0, len(t) - 1)

    def draw(self, img, x, y, fill, align="left", box_w=None, stroke=0, stroke_fill=None, shadow=None):
        """Draw onto the RGBA image img with the block's top left at (x, y); box_w: the width to align within.
        shadow: None or (opacity 0..1, blur px): a soft dark shadow under the text."""
        from PIL import Image, ImageFilter
        if shadow:
            sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
            off = max(1.0, self.px * 0.08)
            self._draw(sh, x + off, y + off, (0, 0, 0, int(255 * shadow[0])), align, box_w, 0, None)
            sh = sh.filter(ImageFilter.GaussianBlur(max(0.5, shadow[1])))
            img.alpha_composite(sh)
        self._draw(img, x, y, fill, align, box_w, stroke, stroke_fill)

    def _draw(self, img, x, y, fill, align, box_w, stroke, stroke_fill):
        from PIL import ImageDraw
        d = ImageDraw.Draw(img); W = box_w if box_w is not None else self.width
        kw = dict(stroke_width=int(round(stroke)), stroke_fill=stroke_fill) if stroke and stroke_fill is not None else {}
        for i, (ln, w) in enumerate(zip(self.lines, self.widths)):
            cx = x + ((W - w) / 2 if align == "center" else (W - w) if align == "right" else 0)
            base = y + i * self.step + self.asc
            x0 = cx
            for p in ln:
                if p["slant"]:
                    self._slanted(img, cx, base + p["rise"], p, fill, kw)
                elif self.letter:
                    xx = cx
                    for c in p["text"]:
                        d.text((xx, base + p["rise"]), c, font=p["font"], fill=fill, anchor="ls", **kw)
                        xx += self._m.textlength(c, font=p["font"]) + self.letter * self.px
                else:
                    d.text((cx, base + p["rise"]), p["text"], font=p["font"], fill=fill, anchor="ls", **kw)
                cx += p["w"]
            t = max(1, int(round(self.px * 0.07)))
            if self.underline and w:
                d.line([(x0, base + self.px * 0.12), (x0 + w, base + self.px * 0.12)], fill=fill, width=t)
            if self.strike and w:
                d.line([(x0, base - self.px * 0.3), (x0 + w, base - self.px * 0.3)], fill=fill, width=t)

    def _slanted(self, img, x, base, p, fill, kw):
        """A piece in a family without an italic face: the upright face, slanted by 12 degrees."""
        from PIL import Image, ImageDraw
        k = math.tan(math.radians(12)); pad = int(self.px)
        w = int(p["w"] + 2 * pad + self.px * k); h = int(self.px * 2 + 2 * pad)
        sub = Image.new("RGBA", (w, h), (0, 0, 0, 0)); by = pad + self.px * 1.2
        ImageDraw.Draw(sub).text((pad, by), p["text"], font=p["font"], fill=fill, anchor="ls", **kw)
        sub = sub.transform(sub.size, Image.AFFINE, (1, k, -k * by, 0, 1, 0), resample=Image.BICUBIC)
        X, Y = int(math.floor(x - pad)), int(math.floor(base - by))
        if -X >= w or -Y >= h:  # (wholly off the left or the top: nothing to draw, and Pillow raised an error)
            return
        img.alpha_composite(sub, dest=(max(0, X), max(0, Y)), source=(max(0, -X), max(0, -Y)))
