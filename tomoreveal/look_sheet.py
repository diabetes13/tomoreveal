"""Reference sheet of every look (PLAN-looks Phase 0): the same view of the data in each look, and the same scene turned
by 20 degrees (to see that patterns stay on the structures), as one picture with names. Hidden command
`tomoreveal look-sheet <files or project> --out sheet.png [--size WxH] [--looks a,b]`. No Qt."""
import copy

import numpy as np

TURN = 20.0  # degrees between the two columns


def sheet_frame(spec, ds):
    """The frame of the sheet: a little into the first overview's turn (else the middle of the movie)."""
    from .storyboard import build_plan
    plan = build_plan(spec, ds)
    ov = next((p for p in spec["shots"] if p.get("type") == "overview"), None)
    frames = [f for f in plan.frames if ov is not None and f.get("part") == ov["id"] and f["phase"] == "main"]
    return dict(frames[len(frames) // 8] if frames else plan.frames[len(plan.frames) // 2])


def turned(s, deg=TURN):
    """The same frame with the camera turned `deg` degrees about the scene's vertical axis."""
    s = dict(s); pose = dict(s["pose"])
    if "pos" in pose and "focal" in pose:  # a free pose: turn the camera position about the focal point (z up)
        a = np.radians(deg); f = np.asarray(pose["focal"], float); d = np.asarray(pose["pos"], float) - f
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        pose["pos"] = list(f + R @ d)
        if "up" in pose:
            pose["up"] = list(R @ np.asarray(pose["up"], float))
    else:
        pose["az"] = float(pose.get("az", 0.0)) + deg
    s["pose"] = pose
    return s


def make_sheet(ren, spec, ds, size=(640, 360), looks=None, aa="fxaa", log=print):
    """(PIL image, [look names]): one row per look, columns = the view and the view turned by TURN degrees."""
    from PIL import Image, ImageDraw
    from . import look as lk
    from .render import get_font
    names = dict((v, n) for n, v in lk.LOOKS + lk.OLD_LOOKS)
    looks = [x for x in (looks or [v for _, v in lk.LOOKS])]
    unknown = [x for x in looks if x not in names]
    if unknown:
        from .common import UserError
        raise UserError(f"unknown look: {', '.join(unknown)} (choose from {', '.join(names)})")
    W, H = size; pad = 34
    s0 = sheet_frame(spec, ds); s1 = turned(s0)
    sheet = Image.new("RGB", (2 * W, len(looks) * (H + pad)), "white")
    d = ImageDraw.Draw(sheet); font = get_font(18)
    for i, name in enumerate(looks):
        sp = copy.deepcopy(spec); lk.apply_look(sp, name)
        y = i * (H + pad)
        d.text((8, y + 7), f"{names[name]}   ({name})", fill=(20, 20, 20), font=font)
        d.text((W + 8, y + 7), f"turned {TURN:g}\N{DEGREE SIGN}", fill=(90, 90, 90), font=font)
        for j, s in enumerate((s0, s1)):
            ren.reset_frame_state()
            img = ren.draw(s, sp, size, aa=aa)
            sheet.paste(Image.fromarray(np.asarray(img)[..., :3]), (j * W, y + pad))
        log(f"  {names[name]}")
    return sheet, looks
