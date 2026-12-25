"""A contact sheet (2026-12-24): one page with a picture of every part of the movie, numbered, with its name (or caption)
and its time, for a supplementary figure, a colleague, or as an overview of a long movie (no Qt)."""
import copy
import math

import numpy as np

SHOWN_AT = {"slide": 0.5, "overview": 0.5, "focus": 0.75, "hold": 0.6, "path": 0.5, "card": 0.5, "clip": 0.5}


def frames_of(plan, spec):
    """[(part, frame number)]: the frame that stands for each part in the movie (a card in full, a close-up arrived)."""
    from .storyboard import main_range
    out = []
    for p in spec.get("shots") or []:
        r = main_range(plan, p.get("id")) if p.get("on", True) else None
        if r is not None:
            out.append((p, r[0] + min(r[1] - 1, int(SHOWN_AT.get(p["type"], 0.5) * r[1]))))
    return out


def columns(n):
    return 1 if n == 1 else 2 if n in (2, 4) else 3 if n <= 9 else 4


def draw(ren, spec, plan, ds, width=3000, step=None):
    """The sheet as an RGB array `width` pixels wide. step(i, n) is called before each picture (it may raise to stop)."""
    from PIL import Image, ImageDraw
    from .gui_photo import with_arrows
    from .overlays import one_line
    from .parts import part_name
    from .render import get_font
    rows = frames_of(plan, spec); n = len(rows); spec = copy.deepcopy(spec)
    if not n:
        from .common import UserError
        raise UserError("The movie has no parts to show.")
    cols = columns(n); gap = int(width * 0.012); w = (width - gap * (cols + 1)) // cols // 2 * 2
    ow, oh = spec.get("output", {}).get("size", [1920, 1080]); h = int(round(w * oh / ow)) // 2 * 2
    px = max(12, int(w * 0.036)); font, small = get_font(px, True), get_font(int(px * 0.85), False); label = int(px * 2.9)
    page = Image.new("RGB", (width, gap + int(math.ceil(n / cols)) * (h + label + gap)), "#ffffff"); d = ImageDraw.Draw(page)
    for i, (p, f) in enumerate(rows):
        if step is not None:
            step(i, n)
        ren.reset_frame_state()
        img = ren.draw(with_arrows(plan.frames[f], spec), spec, (w, h), aa="ssaa" if w <= 2000 else "fxaa")
        x = gap + (i % cols) * (w + gap); y = gap + (i // cols) * (h + label + gap)
        page.paste(Image.fromarray(np.ascontiguousarray(img[..., :3])), (x, y)); d.rectangle((x, y, x + w - 1, y + h - 1), outline="#c8ccd2")
        head = f"{i + 1}  " + one_line((p.get("caption") or "").strip() or part_name(p, spec, ds))
        while len(head) > 4 and d.textlength(head, font=font) > w:
            head = head[:-2].rstrip("…") + "…"
        d.text((x, y + h + int(px * 0.35)), head, fill="#15181c", font=font)
        t = f / float(plan.fps); d.text((x, y + h + int(px * 1.6)), f"{int(t // 60)}:{t % 60:04.1f}", fill="#5a6068", font=small)
    ren.reset_frame_state()
    return np.asarray(page)
